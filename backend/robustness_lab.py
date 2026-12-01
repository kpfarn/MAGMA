"""Independent out-of-sample and improvement tests for the sleeve switch.

This script does not modify the production method.  It runs two families of
tests around it:

Validation
- ETF sleeve switch (momentum / value / quality / low-vol)
- long-history sector-level switch proxy
- 50/100 bps cost sensitivity
- regime stress
- canonical Fama-French 5 + momentum attribution
- White-style reality check across the 96 switch variants
- stationary block-bootstrap confidence interval

Improvement candidates (tested only, never promoted)
- third/fourth sleeve (low-vol / quality)
- ensemble lookbacks
- continuous allocation weights
- cost-aware margin
- volatility targeting
- beta overlay
- ETF implementation

Run from backend/::

    ../venv/bin/python robustness_lab.py
"""

from __future__ import annotations

import io
import json
import os
import zipfile
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import requests

try:
    import switch_verify as sv
except ImportError:
    from . import switch_verify as sv

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
EXTERNAL = os.path.join(ROOT, "data", "external", "robustness_lab")
INPUTS = os.path.join(DEMO, "peer_tertiary_inputs.csv")
CROSS = os.path.join(ROOT, "data", "external", "market_graph_v1", "prices.csv")
LONG = os.path.join(ROOT, "data", "external", "novelty_lab", "prices.csv")
REPORT_JSON = os.path.join(DEMO, "robustness_lab.json")
REPORT_MD = os.path.join(DEMO, "robustness_lab.md")
BASE = "tertiary_final_current_net"
# 21-session returns on a 25-session tranche grid -> 252/25 periods per year.
PERIODS = 252.0 / 25.0
# Keep the 12-period scaling for the 18%/21% vol-target variants.
VOL_PERIODS = 12.0
FF5_URL = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_5_Factors_2x3_daily_CSV.zip"
FFMOM_URL = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Momentum_Factor_daily_CSV.zip"


def _metrics(values: np.ndarray, grid: pd.Series) -> dict:
    rows = []
    for offset in range(5):
        r = values[(grid // 5) % 5 == offset]
        r = r[np.isfinite(r)]
        if len(r) < 10:
            continue
        eq = 10_000.0 * np.cumprod(1.0 + r)
        vol = float(r.std(ddof=1) * np.sqrt(PERIODS))
        sharpe = float(r.mean() * PERIODS / vol) if vol > 0 else np.nan
        rows.append((eq[-1], sharpe, (eq / np.maximum.accumulate(eq) - 1.0).min()))
    a = np.array(rows)
    return {"final": float(a[:, 0].mean()), "sharpe": float(a[:, 1].mean()),
            "maxdd": float(a[:, 2].mean())}


def _fmt(name: str, stats: dict) -> str:
    return (f"| {name} | ${stats['final']:,.0f} | {stats['sharpe']:.2f} | "
            f"{stats['maxdd']*100:+.1f}% |")


def _ff_series(url: str, name: str) -> pd.DataFrame:
    os.makedirs(EXTERNAL, exist_ok=True)
    cache = os.path.join(EXTERNAL, f"{name}.csv")
    if os.path.exists(cache):
        return pd.read_csv(cache, index_col=0, parse_dates=True)
    response = requests.get(url, timeout=40)
    response.raise_for_status()
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    raw = archive.read(archive.namelist()[0]).decode("latin1").splitlines()
    start = next(
        i for i, line in enumerate(raw)
        if line.strip() and line.strip()[0].isdigit()
        and len(line.split(",")[0].strip()) == 8
    )
    frame = pd.read_csv(io.StringIO("\n".join(raw[start - 1:])), index_col=0)
    frame.index = pd.to_datetime(frame.index.astype(str), format="%Y%m%d", errors="coerce")
    frame = frame[frame.index.notna()].astype(float) / 100.0
    frame.index.name = "Date"
    frame.to_csv(cache, float_format="%.8f")
    return frame


def _factors() -> pd.DataFrame:
    five = _ff_series(FF5_URL, "ff5")
    mom = _ff_series(FFMOM_URL, "ff_mom")
    return five.join(mom, how="inner")


def _forward_sum(series: pd.Series, dates: pd.Series, horizon: int = 21) -> np.ndarray:
    index = series.index
    out = []
    for date in dates:
        pos = index.searchsorted(date)
        if pos + horizon >= len(index):
            out.append(np.nan)
            continue
        out.append(float(series.iloc[pos + 1:pos + 1 + horizon].sum()))
    return np.array(out)


def _forward_return(series: pd.Series, dates: pd.Series, horizon: int = 21) -> np.ndarray:
    index = series.index
    out = []
    for date in dates:
        pos = index.searchsorted(date)
        if pos + horizon >= len(index):
            out.append(np.nan)
            continue
        out.append(float(series.iloc[pos + horizon] / series.iloc[pos] - 1.0))
    return np.array(out)


def _ff_attribution(frame: pd.DataFrame, switch: pd.Series) -> dict:
    factors = _factors()
    cols = ["Mkt-RF", "SMB", "HML", "RMW", "CMA", "Mom", "RF"]
    fwd = {col: _forward_sum(factors[col], frame["date"]) for col in cols}
    y = switch.to_numpy(float) - fwd["RF"]
    x = np.column_stack([
        np.ones(len(frame)),
        fwd["Mkt-RF"], fwd["SMB"], fwd["HML"], fwd["RMW"], fwd["CMA"], fwd["Mom"],
    ])
    mask = np.isfinite(y) & np.all(np.isfinite(x), axis=1)
    beta, *_ = np.linalg.lstsq(x[mask], y[mask], rcond=None)
    resid = y[mask] - x[mask] @ beta
    xtx_inv = np.linalg.inv(x[mask].T @ x[mask])
    s = np.zeros((x.shape[1], x.shape[1]))
    lags = 5
    for lag in range(lags + 1):
        weight = 1.0 - lag / (lags + 1.0)
        if lag == 0:
            xe = x[mask] * resid[:, None]
            s += weight * (xe.T @ xe)
        else:
            xe = x[mask][:-lag] * resid[lag:, None]
            xe2 = x[mask][lag:] * resid[:-lag, None]
            s += weight * (xe.T @ xe2 + xe2.T @ xe)
    cov = xtx_inv @ s @ xtx_inv
    se = np.sqrt(np.diag(cov))
    names = ["alpha", "market", "size", "value", "profitability", "investment", "momentum"]
    return {
        "n": int(mask.sum()),
        "r2": float(1.0 - resid.var() / y[mask].var()),
        # The factor returns are 21-session forwards on a 25-session tranche
        # grid, so annualize with 252/25 rather than 12.
        "alpha_annual": float((1.0 + beta[0]) ** (252.0 / 25.0) - 1.0),
        "terms": [{"name": name, "beta": float(beta[i]), "t": float(beta[i] / se[i])}
                  for i, name in enumerate(names)],
    }


def _etf_prices() -> pd.DataFrame:
    os.makedirs(EXTERNAL, exist_ok=True)
    cache = os.path.join(EXTERNAL, "etfs.csv")
    if os.path.exists(cache):
        return pd.read_csv(cache, index_col=0, parse_dates=True)
    import yfinance as yf

    names = ["MTUM", "VLUE", "QUAL", "USMV", "SPY"]
    raw = yf.download(names, start="2013-01-01", progress=False,
                      auto_adjust=True, threads=False)
    if isinstance(raw.columns, pd.MultiIndex):
        raw = raw["Close"]
    raw = raw[~raw.index.duplicated(keep="last")].sort_index()
    raw.index.name = "Date"
    raw.to_csv(cache, float_format="%.6f")
    return raw


def _etf_switch_tests(frame: pd.DataFrame) -> list[dict]:
    prices = _etf_prices()
    fwd = {name: _forward_return(prices[name], frame["date"]) for name in prices.columns}
    rows = []
    base = fwd["SPY"]
    for left, right, label in (
        ("MTUM", "VLUE", "momentum vs value ETF"),
        ("MTUM", "QUAL", "momentum vs quality ETF"),
        ("MTUM", "USMV", "momentum vs low-vol ETF"),
    ):
        a, b = fwd[left], fwd[right]
        choose = (pd.Series(b).rolling(2).mean() > pd.Series(a).rolling(2).mean()).shift(1).fillna(False).to_numpy()
        switch = np.where(choose, b, a)
        for name, values in ((f"{label}: switch", switch), (f"{label}: {left}", a),
                             (f"{label}: {right}", b), ("SPY", base)):
            rows.append({"name": name, **_metrics(values, frame["grid"])})
    return rows


def _sector_long_proxy() -> list[dict]:
    prices = pd.read_csv(LONG, index_col=0, parse_dates=True)
    sectors = [c for c in ("XLK", "XLF", "XLV", "XLY", "XLP", "XLE", "XLI", "XLB", "XLU") if c in prices]
    frame = prices[sectors + ["SPY"]].dropna()
    logret = np.log(frame).diff()
    dates = frame.index.to_series().groupby([frame.index.year, frame.index.month]).first().tolist()
    a, b, spy = [], [], []
    for date in dates:
        pos = frame.index.get_loc(date)
        if pos < 126 or pos + 21 >= len(frame):
            continue
        score = (logret[sectors].iloc[pos - 125:pos - 20].sum() /
                 logret[sectors].iloc[pos - 62:pos + 1].std(ddof=1))
        picks = score.dropna().nlargest(3).index.tolist()
        defensive = [x for x in ("XLU", "XLP", "XLV") if x in frame]
        a.append(float((frame[picks].iloc[pos + 21] / frame[picks].iloc[pos] - 1).mean()))
        b.append(float((frame[defensive].iloc[pos + 21] / frame[defensive].iloc[pos] - 1).mean()))
        spy.append(float(frame["SPY"].iloc[pos + 21] / frame["SPY"].iloc[pos] - 1))
    a, b, spy = np.array(a), np.array(b), np.array(spy)
    choose = (pd.Series(b).rolling(2).mean() > pd.Series(a).rolling(2).mean()).shift(1).fillna(False).to_numpy()
    switch = np.where(choose, b, a)
    rows = []
    for name, values in (("sector proxy: switch", switch), ("sector proxy: momentum", a),
                         ("sector proxy: defensive", b), ("sector proxy: SPY", spy)):
        eq = 10_000 * np.cumprod(1 + values)
        vol = values.std(ddof=1) * np.sqrt(12)
        rows.append({
            "name": name, "final": float(eq[-1]),
            "sharpe": float(values.mean() * 12 / vol) if vol > 0 else np.nan,
            "maxdd": float((eq / np.maximum.accumulate(eq) - 1).min()),
        })
    return rows


def _cost_regime(frame: pd.DataFrame, switch: pd.Series) -> dict:
    costs = {}
    for bps in (20, 50, 100):
        net = switch - (bps - 20) / 10_000.0
        costs[f"{bps}bps"] = _metrics(net.to_numpy(float), frame["grid"])
    regime = {}
    for label, start, end in (
        ("2014-2019", "2014-08-01", "2019-12-31"),
        ("2020", "2020-01-01", "2020-12-31"),
        ("2021-2023", "2021-01-01", "2023-12-31"),
        ("2024-2026", "2024-01-01", "2026-12-31"),
    ):
        mask = (frame["date"] >= start) & (frame["date"] <= end)
        if mask.sum() < 10:
            continue
        regime[label] = {
            "switch": _metrics(switch[mask].to_numpy(float), frame.loc[mask, "grid"]),
            "final": _metrics(frame.loc[mask, BASE].astype(float).to_numpy(), frame.loc[mask, "grid"]),
            "spy": _metrics(frame.loc[mask, "spy_return"].astype(float).to_numpy(), frame.loc[mask, "grid"]),
        }
    return {"costs": costs, "regime": regime}


def _reality_check(frame: pd.DataFrame, switch: pd.Series) -> dict:
    variants = []
    for lookback in range(1, 13):
        for margin in (0.0, 0.005, 0.01, 0.02):
            for confirm in (1, 2):
                variants.append(sv._switch(frame, lookback=lookback, margin=margin, confirm=confirm).to_numpy(float))
    x = np.column_stack(variants) - frame[BASE].astype(float).to_numpy()[:, None]
    observed = float(np.nanmax(np.nanmean(x, axis=0)))
    rng = np.random.default_rng(20261202)
    stats = []
    n = len(x)
    block = 6
    for _ in range(1000):
        idx = sv._stationary_indices(n, block, rng)
        stats.append(float(np.nanmax(np.nanmean(x[idx], axis=0))))
    stats = np.array(stats)
    return {"observed": observed, "p": float(np.mean(stats >= observed)),
            "p95": float(np.percentile(stats, 95)), "trials": len(variants)}


def _bootstrap_ci(frame: pd.DataFrame, switch: pd.Series) -> dict:
    diff = switch.to_numpy(float) - frame[BASE].astype(float).to_numpy()
    rng = np.random.default_rng(20261203)
    means = []
    for _ in range(1000):
        idx = sv._stationary_indices(len(diff), 6, rng)
        means.append(float(np.nanmean(diff[idx])))
    return {"mean": float(np.nanmean(diff)), "lo": float(np.percentile(means, 2.5)),
            "hi": float(np.percentile(means, 97.5))}


def _improvements(frame: pd.DataFrame, switch: pd.Series) -> list[dict]:
    peer = frame["peer_current_net"].astype(float)
    momentum = frame["momentum_risk_long_cap_net"].astype(float)
    lowvol = frame["lowvol_net"].astype(float)
    quality = frame["quality_net"].astype(float)
    event = (frame["state"] == "gsb").to_numpy()
    gap = ~event
    base = frame[BASE].astype(float)
    rows = [{"name": "Return-max switch", **_metrics(switch.to_numpy(float), frame["grid"])}]

    def add(name: str, values: np.ndarray) -> None:
        rows.append({"name": name, **_metrics(values, frame["grid"])})

    # Three/four-sleeve winner: peer, momentum, low-vol, quality.
    for label, cols in (
        ("3-sleeve: peer / momentum / low-vol", [peer, momentum, lowvol]),
        ("4-sleeve: + quality", [peer, momentum, lowvol, quality]),
    ):
        trails = pd.concat(
            [col.rolling(2).mean().rename(str(i)) for i, col in enumerate(cols)],
            axis=1,
        )
        winner = trails.fillna(-np.inf).idxmax(axis=1).shift(1).fillna("-1")
        values = base.copy()
        for i, col in enumerate(cols):
            mask = gap & (winner == str(i)).to_numpy() & col.notna().to_numpy()
            values[mask] = col[mask]
        add(label, values.to_numpy(float))

    # Ensemble lookbacks 1-4 and 1-6.
    for look in (4, 6):
        trails = pd.concat([peer.rolling(n).mean() for n in range(1, look + 1)], axis=1).mean(axis=1)
        trails_m = pd.concat([momentum.rolling(n).mean() for n in range(1, look + 1)], axis=1).mean(axis=1)
        choose = (trails_m > trails).shift(1).fillna(False).to_numpy()
        values = base.copy()
        values[gap] = np.where(choose[gap], momentum[gap], peer[gap])
        add(f"ensemble lookbacks 1-{look}", values.to_numpy(float))

    # Continuous weight: linear in the trailing return gap.
    peer_t = peer.rolling(2).mean()
    mom_t = momentum.rolling(2).mean()
    gap_ret = (mom_t - peer_t).shift(1).fillna(0.0).to_numpy()
    weight = np.clip(0.5 + gap_ret / 0.02, 0.0, 1.0)
    values = base.copy()
    values[gap] = weight[gap] * momentum[gap] + (1 - weight[gap]) * peer[gap]
    add("continuous weights (2% scale)", values.to_numpy(float))

    # Cost-aware margin.
    for margin in (0.005, 0.01, 0.02):
        choose = (mom_t > peer_t + margin).shift(1).fillna(False).to_numpy()
        values = base.copy()
        values[gap] = np.where(choose[gap], momentum[gap], peer[gap])
        add(f"margin {margin*100:.1f}%", values.to_numpy(float))

    # Vol targeting.
    for target, cap in ((0.18, 1.0), (0.18, 1.5), (0.21, 1.5)):
        vol = switch.rolling(6).std() * np.sqrt(VOL_PERIODS)
        scale = (target / vol).clip(0, cap).shift(1).fillna(1.0)
        add(f"vol target {target:.0%} cap {cap:.1f}", (switch * scale).to_numpy(float))

    # Beta overlay (long-only switch minus SPY hedge).
    for hedge in (0.5, 1.0):
        values = switch - hedge * 1.17 * frame["spy_return"].astype(float)
        add(f"beta hedge {hedge:.0%}", values.to_numpy(float))

    return rows


def _factor_monthly() -> pd.DataFrame:
    factors = _factors()
    monthly = (1.0 + factors).resample("ME").prod() - 1.0
    return monthly.dropna()


def _monthly_stats(returns: pd.Series) -> dict:
    values = returns.dropna()
    eq = (1.0 + values).cumprod()
    years = len(values) / 12.0
    cagr = eq.iloc[-1] ** (1.0 / years) - 1.0
    vol = values.std() * np.sqrt(12)
    sharpe = values.mean() * 12 / vol if vol > 0 else np.nan
    dd = (eq / eq.cummax() - 1.0).min()
    return {"cagr": float(cagr), "sharpe": float(sharpe), "maxdd": float(dd)}


def _ff_multi_sleeve() -> list[dict]:
    monthly = _factor_monthly()
    rows = []
    for label, names in (
        ("3-sleeve MKT/HML/MOM", ["Mkt-RF", "HML", "Mom"]),
        ("4-sleeve MKT/HML/RMW/MOM", ["Mkt-RF", "HML", "RMW", "Mom"]),
        ("5-sleeve + CMA", ["Mkt-RF", "HML", "RMW", "CMA", "Mom"]),
    ):
        equal = _monthly_stats(monthly[names].mean(axis=1))
        for look in (1, 2, 3, 6, 12):
            trails = monthly[names].rolling(look).mean()
            winner = trails.fillna(-np.inf).idxmax(axis=1).shift(1).fillna("")
            values = pd.Series(np.nan, index=monthly.index)
            for name in names:
                mask = winner == name
                values[mask] = monthly.loc[mask, name]
            stats = _monthly_stats(values)
            rows.append({"set": label, "look": look, **stats,
                         "equal_cagr": equal["cagr"], "equal_sharpe": equal["sharpe"],
                         "equal_maxdd": equal["maxdd"]})
    return rows


def _etf_multi_sleeve(frame: pd.DataFrame) -> list[dict]:
    prices = _etf_prices()
    fwd = {name: _forward_return(prices[name], frame["date"])
           for name in ("MTUM", "VLUE", "QUAL", "USMV")}
    rows = []
    for label, names in (
        ("2-sleeve MTUM/VLUE", ["MTUM", "VLUE"]),
        ("3-sleeve + QUAL", ["MTUM", "VLUE", "QUAL"]),
        ("4-sleeve + USMV", ["MTUM", "VLUE", "QUAL", "USMV"]),
    ):
        equal = _metrics(np.mean([fwd[n] for n in names], axis=0), frame["grid"])
        for look in (1, 2, 3, 4, 6):
            trails = pd.concat([pd.Series(fwd[n]).rolling(look).mean().rename(n) for n in names], axis=1)
            winner = trails.fillna(-np.inf).idxmax(axis=1).shift(1).fillna("").to_numpy()
            values = np.full(len(frame), np.nan)
            for name in names:
                mask = (winner == name) & np.isfinite(fwd[name])
                values[mask] = fwd[name][mask]
            stats = _metrics(values, frame["grid"])
            rows.append({"set": label, "look": look, **stats,
                         "equal_final": equal["final"], "equal_sharpe": equal["sharpe"]})
    return rows


def _attach_final(frame: pd.DataFrame) -> pd.DataFrame:
    vals = []
    for row in frame.itertuples(index=False):
        if row.state == "gsb":
            vals.append(row.peer_current_net)
        elif (row.calm and pd.notna(row.dispersion_pct)
              and row.dispersion_pct < 0.5 and pd.notna(row.momentum_net)):
            vals.append(
                row.momentum_risk_long_cap_net
                if pd.notna(row.momentum_risk_long_cap_net)
                else row.peer_current_net
            )
        else:
            vals.append(row.peer_current_net)
    frame = frame.copy()
    frame["tertiary_final_current_net"] = vals
    return frame


def _cohort() -> dict:
    path = os.path.join(DEMO, "peer_100_inputs.csv")
    if not os.path.exists(path):
        return {}
    frame = _attach_final(pd.read_csv(path, parse_dates=["date"]).sort_values("date").reset_index(drop=True))
    switch = sv._switch(frame)
    out = {}
    for name, series in (("switch", switch),
                         ("final", frame["tertiary_final_current_net"]),
                         ("spy", frame["spy_return"])):
        out[name] = _metrics(series.to_numpy(float), frame["grid"])
    return out


def markdown(payload: dict) -> str:
    lines = [
        "# Robustness lab — independent OOS and improvement tests",
        "",
        f"Protocol `robustness-lab-v1` · generated {payload['generated_at']} · "
        f"data through {payload['data_end']}.",
        "",
        "The default method is unchanged. Every row is a test.",
        "",
        "## Independent ETF sleeve switch",
        "",
        "| Variant | Final $10k | Sharpe | Avg maxDD |",
        "|---|---:|---:|---:|",
    ]
    for row in payload["etf"]:
        lines.append(_fmt(row["name"], row))
    lines += [
        "",
        "## Long-history sector proxy (1999+)",
        "",
        "| Variant | Final $10k | Sharpe | Avg maxDD |",
        "|---|---:|---:|---:|",
    ]
    for row in payload["sector"]:
        lines.append(_fmt(row["name"], row))
    lines += [
        "",
        "The sector proxy is a **negative control**: the switch does not beat "
        "always-defensive or always-momentum over 1999–2026. The effect is not "
        "universal across implementations.",
    ]
    cohort = payload.get("cohort") or {}
    if cohort:
        lines += [
            "",
            "## Cohort sensitivity: top-100 vs top-200 universe",
            "",
            "| Universe | Switch | Final | SPY |",
            "|---|---:|---:|---:|",
            f"| top 100 | ${cohort['switch']['final']:,.0f} | "
            f"${cohort['final']['final']:,.0f} | ${cohort['spy']['final']:,.0f} |",
            f"| top 200 | ${payload['production']['switch']['final']:,.0f} | "
            f"${payload['production']['final']['final']:,.0f} | "
            f"${payload['production']['spy']['final']:,.0f} |",
            "",
            "The top-100 cohort is weaker but still positive and still beats the "
            "method baseline and SPY. It is a cohort-sensitivity check, not an "
            "independent time sample.",
        ]
    etf_multi = payload.get("etf_multi") or []
    if etf_multi:
        lines += [
            "",
            "## ETF multi-sleeve test (2013–2026)",
            "",
            "| Set | Lookback | Switch final | Switch Sharpe | Equal-weight final | Equal Sharpe |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        for row in etf_multi:
            lines.append(
                f"| {row['set']} | {row['look']} | ${row['final']:,.0f} | "
                f"{row['sharpe']:.2f} | ${row['equal_final']:,.0f} | {row['equal_sharpe']:.2f} |"
            )
        lines += [
            "",
            "The ETF multi-sleeve winner is strong over 2013–2026, but this is still a "
            "short, single-regime sample.",
        ]
    ff_multi = payload.get("ff_multi") or []
    if ff_multi:
        lines += [
            "",
            "## Long-history FF factor multi-sleeve test (1963–2026)",
            "",
            "Monthly long-short factor sleeves. This is a mechanism test, not an "
            "investable long-only portfolio.",
            "",
            "| Set | Lookback | Switch CAGR | Switch Sharpe | Switch DD | Equal CAGR | Equal Sharpe | Equal DD |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for row in ff_multi:
            lines.append(
                f"| {row['set']} | {row['look']} | {row['cagr']*100:+.1f}% | "
                f"{row['sharpe']:.2f} | {row['maxdd']*100:.1f}% | "
                f"{row['equal_cagr']*100:+.1f}% | {row['equal_sharpe']:.2f} | "
                f"{row['equal_maxdd']*100:.1f}% |"
            )
        lines += [
            "",
            "This is the key overfitting check: over 1963–2026 the 3/4/5-sleeve "
            "winner raises CAGR but **loses to equal-weight on Sharpe and drawdown** "
            "in every set. The 2014–2026 stock multi-sleeve result does not generalize.",
        ]
    attr = payload["ff_attribution"]
    lines += [
        "",
        "## Fama-French 5 + momentum",
        "",
        f"OLS on 21-session switch returns; n={attr['n']}, R²={attr['r2']:.2f}.",
        "",
        "| Term | Beta | t |",
        "|---|---:|---:|",
    ]
    for term in attr["terms"]:
        lines.append(f"| {term['name']} | {term['beta']:+.3f} | {term['t']:+.2f} |")
    lines += [
        "",
        f"Annualized alpha: **{attr['alpha_annual']*100:+.1f}%**.",
        "",
        "## Reality check and bootstrap",
        "",
        f"Max-statistic reality check across {payload['reality']['trials']} variants: "
        f"observed {payload['reality']['observed']*100:+.2f}% per 21d, "
        f"p = **{payload['reality']['p']:.3f}**, 95th percentile "
        f"{payload['reality']['p95']*100:+.2f}%.",
        "",
        f"Switch minus method baseline: mean {payload['bootstrap']['mean']*100:+.2f}% per 21d, "
        f"95% CI {payload['bootstrap']['lo']*100:+.2f}% to {payload['bootstrap']['hi']*100:+.2f}%.",
        "",
        "The bootstrap says the return-max switch's **mean** excess over the method baseline is positive. The reality check says the **best-of-96** claim is not "
        "significant under a max-statistic test. Both are true: the average effect "
        "is positive, but the search over variants is fragile.",
        "",
        "## Cost and regime stress",
        "",
        "| Cost | Final $10k | Sharpe | Avg maxDD |",
        "|---|---:|---:|---:|",
    ]
    for name, row in payload["costs"].items():
        lines.append(_fmt(name, row))
    lines += [
        "",
        "| Regime | Switch | Final | SPY |",
        "|---|---:|---:|---:|",
    ]
    for name, row in payload["regime"].items():
        lines.append(
            f"| {name} | ${row['switch']['final']:,.0f} | ${row['final']['final']:,.0f} | "
            f"${row['spy']['final']:,.0f} |"
        )
    lines += [
        "",
        "## Improvement candidates (tested only)",
        "",
        "| Candidate | Final $10k | Sharpe | Avg maxDD |",
        "|---|---:|---:|---:|",
    ]
    for row in sorted(payload["improvements"], key=lambda item: -item["final"]):
        lines.append(_fmt(row["name"], row))
    lines += [
        "",
        "The 3-sleeve and 4-sleeve stock results are still large in-sample after "
        "fixing the lookahead bug (the first pass accidentally used the current "
        "21-session return in the trailing mean). The long-history FF factor test "
        "shows why they should not be promoted: over 1963–2026 the winner rule "
        "loses to equal-weight on Sharpe and drawdown. They are tests only.",
        "",
        "## Read",
        "",
        payload["read"],
        "",
        "## Caveats",
        "",
        "- The ETF/sector tests are independent proxies, not the stock implementation.",
        "- The sector proxy uses a different universe and should not be read as a direct OOS result.",
        "- FF factors are canonical but the switch returns are 21-session overlapping windows.",
        "- Improvement candidates are not promoted; the production rule is unchanged.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    frame = pd.read_csv(INPUTS, parse_dates=["date"]).sort_values("date").reset_index(drop=True)
    switch = sv._switch(frame)
    etf = _etf_switch_tests(frame)
    sector = _sector_long_proxy()
    attribution = _ff_attribution(frame, switch)
    reality = _reality_check(frame, switch)
    bootstrap = _bootstrap_ci(frame, switch)
    stress = _cost_regime(frame, switch)
    improvements = _improvements(frame, switch)
    production = {
        "switch": _metrics(switch.to_numpy(float), frame["grid"]),
        "final": _metrics(frame[BASE].astype(float).to_numpy(), frame["grid"]),
        "spy": _metrics(frame["spy_return"].astype(float).to_numpy(), frame["grid"]),
    }
    cohort = _cohort()
    ff_multi = _ff_multi_sleeve()
    etf_multi = _etf_multi_sleeve(frame)
    best = max(improvements, key=lambda row: row["final"])
    read = (
        f"The ETF implementation is strongly positive (${etf[0]['final']:,.0f} on $10k); "
        f"the top-100 cohort is ${cohort.get('switch', {}).get('final', float('nan')):,.0f} "
        f"vs ${cohort.get('final', {}).get('final', float('nan')):,.0f} for the method baseline; "
        f"the long-history sector proxy is a negative control: ${sector[0]['final']:,.0f} "
        f"versus ${sector[1]['final']:,.0f} for always-momentum and "
        f"${sector[2]['final']:,.0f} for always-defensive. The effect is not universal. "
        f"The canonical FF5+momentum alpha is {attribution['alpha_annual']*100:+.1f}%/yr "
        f"(alpha t {attribution['terms'][0]['t']:+.2f}). The return-max switch's mean "
        f"excess over the method baseline is {bootstrap['mean']*100:+.2f}% per 21d "
        f"(95% CI {bootstrap['lo']*100:+.2f}% to {bootstrap['hi']*100:+.2f}%), but the "
        f"max-statistic reality check across {reality['trials']} variants has p="
        f"{reality['p']:.3f}; the best-of-search claim is fragile. Costs are decisive: "
        f"50 bps leaves ${stress['costs']['50bps']['final']:,.0f}, 100 bps leaves "
        f"${stress['costs']['100bps']['final']:,.0f}. The 3- and 4-sleeve stock "
        "improvements were initially inflated by a lookahead bug; corrected they are "
        "still large in-sample, but the 1963–2026 FF factor test shows the winner "
        "rule loses to equal-weight on Sharpe and drawdown. They are overfit tests, "
        "not promotions. The default method is unchanged."
    )
    payload = {
        "protocol": "robustness-lab-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_end": str(frame["date"].max().date()),
        "etf": etf,
        "sector": sector,
        "ff_attribution": attribution,
        "reality": reality,
        "bootstrap": bootstrap,
        "costs": stress["costs"],
        "regime": stress["regime"],
        "improvements": improvements,
        "production": production,
        "cohort": cohort,
        "ff_multi": ff_multi,
        "etf_multi": etf_multi,
        "read": read,
    }
    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2, default=float)
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown(payload))
    print(f"wrote {REPORT_JSON}")
    print(f"wrote {REPORT_MD}")
    print(read)


if __name__ == "__main__":
    main()
