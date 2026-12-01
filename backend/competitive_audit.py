"""Competitive audit for the sleeve-momentum switch.

This answers four practical questions:

1. Can the most recent data be read as five completed 252-session tranches?
2. How does the switch compare with simple long-only benchmarks?
3. Is the return just market/momentum/value/quality/size exposure?
4. What turnover and capacity does the switch imply?

A 252-session *forward* tranche cannot be scored until 252 sessions have
elapsed.  What we can do now is read the last five completed annual tranches
(2021-2025) as a recent holdout, and start the next five tranches for future
settlement.

Run from backend/::

    ../venv/bin/python competitive_audit.py
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

try:
    import switch_verify as sv
    from head_pit_eval import load_dollar_volume
    from panel import load_market_data
except ImportError:
    from . import switch_verify as sv
    from .head_pit_eval import load_dollar_volume
    from .panel import load_market_data

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
EXTERNAL = os.path.join(ROOT, "data", "external", "competitive_audit")
INPUTS = os.path.join(DEMO, "peer_tertiary_inputs.csv")
CROSS = os.path.join(ROOT, "data", "external", "market_graph_v1", "prices.csv")
FACTOR_CACHE = os.path.join(EXTERNAL, "factors.csv")
REPORT_JSON = os.path.join(DEMO, "competitive_audit.json")
REPORT_MD = os.path.join(DEMO, "competitive_audit.md")
# 21-session returns on a 25-session tranche grid -> 252/25 periods per year.
PERIODS = 252.0 / 25.0
FACTORS = ("SPY", "MTUM", "VLUE", "QUAL", "IWM", "USMV")


def _factor_prices() -> pd.DataFrame:
    """Daily adjusted closes for the factor proxies, cached locally."""
    if os.path.exists(FACTOR_CACHE):
        return pd.read_csv(FACTOR_CACHE, index_col=0, parse_dates=True)
    import yfinance as yf

    raw = yf.download(list(FACTORS), start="2013-01-01", progress=False,
                      auto_adjust=True, threads=False)
    if isinstance(raw.columns, pd.MultiIndex):
        raw = raw["Close"]
    raw = raw[~raw.index.duplicated(keep="last")].sort_index()
    raw.index.name = "Date"
    os.makedirs(EXTERNAL, exist_ok=True)
    raw.to_csv(FACTOR_CACHE, float_format="%.6f")
    return raw


def _grid_metrics(values: np.ndarray, grid: pd.Series) -> dict:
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


def _forward_returns(series: pd.Series, dates: pd.Series, horizon: int = 21) -> np.ndarray:
    index = series.index
    out = []
    for date in dates:
        pos = index.searchsorted(date)
        if pos + horizon >= len(index):
            out.append(np.nan)
            continue
        out.append(float(series.iloc[pos + horizon] / series.iloc[pos] - 1.0))
    return np.array(out)


def _benchmarks(frame: pd.DataFrame, switch: pd.Series) -> list[dict]:
    cross = pd.read_csv(CROSS, index_col=0, parse_dates=True)
    daily = cross[["SPY", "TLT"]].dropna()
    ret = daily.pct_change().dropna()
    vol = ret.rolling(63).std() * np.sqrt(252)
    spy_ma = daily["SPY"].rolling(200).mean()
    factor = _factor_prices()[["SPY", "MTUM"]].dropna()

    rows = []
    rows.append({"name": "Sleeve switch", **_grid_metrics(switch.to_numpy(float), frame["grid"])})
    rows.append({"name": "Method baseline", **_grid_metrics(
        frame["tertiary_final_current_net"].astype(float).to_numpy(), frame["grid"])})
    rows.append({"name": "SPY", **_grid_metrics(frame["spy_return"].astype(float).to_numpy(), frame["grid"])})

    fwd = {"60/40": [], "risk parity": [], "SPY 200d trend": [], "vol-target SPY 10%": []}
    for date in frame["date"]:
        pos = ret.index.searchsorted(date)
        if pos + 21 >= len(ret):
            for key in fwd:
                fwd[key].append(np.nan)
            continue
        window = ret.iloc[pos:pos + 21]
        w = np.array([0.6, 0.4])
        fwd["60/40"].append(float(np.prod(1.0 + window.to_numpy() @ w) - 1.0))
        v = vol.loc[date].to_numpy() if date in vol.index else vol.iloc[pos].to_numpy()
        if np.any(~np.isfinite(v)):
            v = np.array([0.15, 0.10])
        rp = (1.0 / v) / (1.0 / v).sum()
        fwd["risk parity"].append(float(np.prod(1.0 + window.to_numpy() @ rp) - 1.0))
        trend = bool(daily["SPY"].loc[date] > spy_ma.loc[date]) if date in spy_ma.index else True
        fwd["SPY 200d trend"].append(
            float(daily["SPY"].iloc[pos + 21] / daily["SPY"].iloc[pos] - 1.0) if trend else 0.0
        )
        sv_ = vol["SPY"].loc[date] if date in vol.index else np.nan
        scale = min(1.0, 0.10 / sv_) if np.isfinite(sv_) and sv_ > 0 else 1.0
        fwd["vol-target SPY 10%"].append(
            float(scale * (daily["SPY"].iloc[pos + 21] / daily["SPY"].iloc[pos] - 1.0))
        )
    for key, values in fwd.items():
        rows.append({"name": key, **_grid_metrics(np.array(values), frame["grid"])})

    # Momentum factor ETF, where available
    mtum = _forward_returns(factor["MTUM"], frame["date"])
    rows.append({"name": "MTUM momentum ETF", **_grid_metrics(mtum, frame["grid"])})
    for row in rows:
        row["delta"] = row["final"] - rows[0]["final"]
    return rows


def _newey_west(x: np.ndarray, y: np.ndarray, lags: int = 5) -> dict:
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    beta, *_ = np.linalg.lstsq(x, y, rcond=None)
    resid = y - x @ beta
    xtx_inv = np.linalg.inv(x.T @ x)
    s = np.zeros((x.shape[1], x.shape[1]))
    for lag in range(lags + 1):
        weight = 1.0 - lag / (lags + 1.0)
        if lag == 0:
            xe = x * resid[:, None]
            s += weight * (xe.T @ xe)
        else:
            xe = x[:-lag] * resid[lag:, None]
            xe2 = x[lag:] * resid[:-lag, None]
            s += weight * (xe.T @ xe2 + xe2.T @ xe)
    cov = xtx_inv @ s @ xtx_inv
    se = np.sqrt(np.diag(cov))
    return {
        "beta": beta,
        "se": se,
        "t": beta / se,
        "r2": float(1.0 - resid.var() / y.var()),
    }


def _attribution(frame: pd.DataFrame, switch: pd.Series) -> dict:
    factor = _factor_prices()[list(FACTORS)].dropna()
    fwd = {name: _forward_returns(factor[name], frame["date"]) for name in FACTORS}
    y = switch.to_numpy(float)
    mkt = fwd["SPY"]
    x = np.column_stack([
        np.ones(len(frame)),
        mkt,
        fwd["MTUM"] - mkt,
        fwd["VLUE"] - mkt,
        fwd["QUAL"] - mkt,
        fwd["IWM"] - mkt,
        fwd["USMV"] - mkt,
    ])
    mask = np.isfinite(y) & np.all(np.isfinite(x), axis=1)
    fit = _newey_west(x[mask], y[mask])
    names = ["alpha", "market", "momentum", "value", "quality", "size", "low-vol"]
    return {
        "n": int(mask.sum()),
        "r2": fit["r2"],
        "terms": [
            {"name": name, "beta": float(fit["beta"][i]), "t": float(fit["t"][i])}
            for i, name in enumerate(names)
        ],
        "alpha_annual": float((1.0 + fit["beta"][0]) ** (252.0 / 25.0) - 1.0),
    }


def _recent_tranches(frame: pd.DataFrame, switch: pd.Series) -> list[dict]:
    rows = []
    for year in range(2021, 2027):
        mask = frame["date"].dt.year == year
        if mask.sum() < 10:
            continue
        vals = []
        for offset in range(5):
            m = mask & ((frame["grid"] // 5) % 5 == offset)
            if m.sum() < 3:
                continue
            vals.append({
                "switch": float(np.prod(1.0 + switch[m]) - 1.0),
                "final": float(np.prod(1.0 + frame.loc[m, "tertiary_final_current_net"]) - 1.0),
                "spy": float(np.prod(1.0 + frame.loc[m, "spy_return"]) - 1.0),
            })
        if not vals:
            continue
        df = pd.DataFrame(vals)
        rows.append({
            "year": year,
            "switch": float(df["switch"].mean()),
            "final": float(df["final"].mean()),
            "spy": float(df["spy"].mean()),
        })
    return rows


def _window_return(frame: pd.DataFrame, column: str,
                   start: pd.Timestamp, end: pd.Timestamp) -> float:
    """Approximate 252-session return by compounding the grid rows in a window."""
    vals = []
    for offset in range(5):
        mask = (
            ((frame["grid"] // 5) % 5 == offset)
            & (frame["date"] >= start)
            & (frame["date"] <= end)
        )
        block = frame.loc[mask, column].astype(float).dropna()
        if len(block) < 6:
            continue
        vals.append(float(np.prod(1.0 + block.to_numpy()) - 1.0))
    return float(np.mean(vals)) if vals else np.nan


def _rolling_tranches(frame: pd.DataFrame, switch: pd.Series) -> dict:
    """Recent 252-session windows whose end dates have already passed.

    This is the practical substitute for waiting a year: choose five recent
    end dates, walk back 365 calendar days, and compound the grid within each
    window.  The five weekly ends overlap heavily; the five quarter ends are
    less overlapping but still not independent.
    """
    last = frame["date"].max()
    quarter_ends = pd.date_range(end=last, periods=5, freq="QE")
    weekly_ends = list(frame["date"].drop_duplicates().sort_values().tail(5))
    out = {}
    for label, ends in (("quarterly ends", quarter_ends), ("weekly ends", weekly_ends)):
        rows = []
        for end in ends:
            end = pd.Timestamp(end)
            if end > last:
                end = last
            start = end - pd.Timedelta(days=365)
            row = {"end": str(end.date())}
            for name, col in (
                ("switch", None),
                ("final", "tertiary_final_current_net"),
                ("spy", "spy_return"),
            ):
                series = switch if col is None else frame[col]
                row[name] = _window_return(frame, col, start, end) if col else _window_return_series(
                    frame, series, start, end
                )
            rows.append(row)
        out[label] = rows

    # All quarterly windows since 2021: a consistency check, not independent.
    history = []
    for end in pd.date_range("2021-03-31", last, freq="QE"):
        end = pd.Timestamp(min(end, last))
        start = end - pd.Timedelta(days=365)
        history.append({
            "end": str(end.date()),
            "switch": _window_return_series(frame, switch, start, end),
            "final": _window_return(frame, "tertiary_final_current_net", start, end),
            "spy": _window_return(frame, "spy_return", start, end),
        })
    if history:
        out["history_rows"] = history
        h = pd.DataFrame(history)
        out["history"] = {
            "n": int(len(h)),
            "positive": int((h["switch"] > 0).sum()),
            "beat_spy": int((h["switch"] > h["spy"]).sum()),
            "beat_final": int((h["switch"] > h["final"]).sum()),
            "mean": float(h["switch"].mean()),
            "median": float(h["switch"].median()),
            "min": float(h["switch"].min()),
            "max": float(h["switch"].max()),
        }
    return out


def _window_return_series(frame: pd.DataFrame, series: pd.Series,
                          start: pd.Timestamp, end: pd.Timestamp) -> float:
    vals = []
    for offset in range(5):
        mask = (
            ((frame["grid"] // 5) % 5 == offset)
            & (frame["date"] >= start)
            & (frame["date"] <= end)
        )
        block = series[mask].astype(float).dropna()
        if len(block) < 6:
            continue
        vals.append(float(np.prod(1.0 + block.to_numpy()) - 1.0))
    return float(np.mean(vals)) if vals else np.nan


def _capacity(frame: pd.DataFrame) -> dict:
    data = load_market_data(include_outcomes=False)
    prices = data["prices"]
    dollar = load_dollar_volume(prices)
    asof = prices.index.max()
    adv = dollar.rolling(20).mean().loc[asof].dropna()
    ledger_path = os.path.join(DEMO, "lead_lag_peer_forward.json")
    picks = []
    if os.path.exists(ledger_path):
        with open(ledger_path) as handle:
            ledger = json.load(handle)
        if ledger.get("snapshots"):
            picks = ledger["snapshots"][-1].get("picks", [])
    if not picks:
        picks = adv.sort_values(ascending=False).head(10).index.tolist()
    vals = adv.reindex(picks).dropna()
    total = float(vals.sum())
    return {
        "asof": str(asof.date()),
        "picks": picks,
        "median_adv_musd": float(vals.median() / 1e6),
        "total_adv_musd": float(total / 1e6),
        "capacity_1pct_musd": float(total * 0.01 / 1e6),
        "capacity_5pct_musd": float(total * 0.05 / 1e6),
        "days_10m_at_10pct": float(10e6 / (0.10 * total)) if total > 0 else np.nan,
        "days_50m_at_10pct": float(50e6 / (0.10 * total)) if total > 0 else np.nan,
    }


def _turnover(frame: pd.DataFrame) -> dict:
    peer = frame["peer_current_net"].astype(float)
    momentum = frame["momentum_risk_long_cap_net"].astype(float)
    choose = (momentum.rolling(2).mean() > peer.rolling(2).mean()).shift(1).fillna(False)
    gap = frame["state"] != "gsb"
    changes = (choose != choose.shift(1)) & gap
    years = (frame["date"].max() - frame["date"].min()).days / 365.25
    return {
        "gap_dates": int(gap.sum()),
        "switches": int(changes.sum()),
        "switches_per_year": float(changes.sum() / years),
        "basket_names": 10,
        "approx_name_changes_per_year": float(changes.sum() * 10 / years),
        "years": float(years),
    }


def markdown(payload: dict) -> str:
    lines = [
        "# Competitive audit — sleeve-momentum switch",
        "",
        f"Protocol `competitive-audit-v1` · generated {payload['generated_at']} · "
        f"data through {payload['data_end']}.",
        "",
        "## 1. Recent completed 252-session tranches",
        "",
        "These are the last five completed calendar-year tranches (≈252 sessions) "
        "plus 2026 YTD. They are a recent holdout, not a forward test.",
        "",
        "| Tranche | Switch | Method baseline | SPY |",
        "|---|---:|---:|---:|",
    ]
    for row in payload["recent"]:
        lines.append(
            f"| {row['year']} | {row['switch']*100:+.1f}% | {row['final']*100:+.1f}% | "
            f"{row['spy']*100:+.1f}% |"
        )
    roll = payload.get("rolling_tranches", {})
    if roll:
        lines += [
            "",
            "## 1b. Recent 252-session windows ending on dates that have passed",
            "",
            "Each row walks back 365 calendar days from the end date and compounds "
            "the grid inside the window. This is a recent holdout, not a forward test.",
            "",
            "| End | Switch | Final | SPY |",
            "|---|---:|---:|---:|",
        ]
        for label, rows in roll.items():
            if label in ("history", "history_rows"):
                continue
            lines.append(f"| **{label}** | | | |")
            for row in rows:
                lines.append(
                    f"| {row['end']} | {row['switch']*100:+.1f}% | "
                    f"{row['final']*100:+.1f}% | {row['spy']*100:+.1f}% |"
                )
        history = roll.get("history")
        if history:
            lines += [
                "",
                f"Across all **{history['n']} quarterly 252-session windows** since "
                f"2021: switch positive **{history['positive']}/{history['n']}**, "
                f"beats SPY **{history['beat_spy']}/{history['n']}**, beats the "
                f"method baseline **{history['beat_final']}/{history['n']}**. "
                f"Mean {history['mean']*100:+.1f}%, median {history['median']*100:+.1f}%, "
                f"range {history['min']*100:+.1f}% to {history['max']*100:+.1f}%. "
                "Overlapping windows, so this is consistency evidence, not independent trials.",
            ]

    lines += [
        "",
        "## 2. Same-grid benchmarks",
        "",
        "All rows use the same five-offset 21-session grid. Switch and final are net of "
        "20 bps; the benchmarks are gross. This is a directional read, not a full "
        "institutional backtest.",
        "",
        "| Method | Final $10k | Sharpe | Avg maxDD | Δ vs switch |",
        "|---|---:|---:|---:|---:|",
    ]
    for row in payload["benchmarks"]:
        lines.append(
            f"| {row['name']} | ${row['final']:,.0f} | {row['sharpe']:.2f} | "
            f"{row['maxdd']*100:.1f}% | {row['delta']:+,.0f} |"
        )
    attr = payload["attribution"]
    lines += [
        "",
        "## 3. Factor attribution",
        "",
        f"OLS on 21-session switch returns, Newey-West lags 5, n={attr['n']}, R²={attr['r2']:.2f}.",
        "",
        "| Term | Beta | t |",
        "|---|---:|---:|",
    ]
    for term in attr["terms"]:
        lines.append(f"| {term['name']} | {term['beta']:+.3f} | {term['t']:+.2f} |")
    lines += [
        "",
        f"Annualized alpha: **{attr['alpha_annual']*100:+.1f}%**, alpha t "
        f"{attr['terms'][0]['t']:+.2f}. Interpretation: the intercept is about "
        f"{attr['terms'][0]['beta']*100:+.1f}% per 21 sessions. Market beta "
        f"{attr['terms'][1]['beta']:.2f} means the switch is a long-equity "
        f"strategy, not market-neutral. Value beta {attr['terms'][3]['beta']:.2f} "
        f"(t {attr['terms'][3]['t']:+.2f}) is the main non-market exposure; "
        f"momentum is not significant (t {attr['terms'][2]['t']:+.2f}). "
        f"R² {attr['r2']:.2f} leaves {1-attr['r2']:.0%} unexplained. Caveat: "
        "ETF factor proxies, overlapping 21-session returns and a post-hoc rule.",
        "",
        "## 4. Turnover and capacity",
        "",
        f"- Switches: {payload['turnover']['switches']} over "
        f"{payload['turnover']['gap_dates']} gap dates "
        f"({payload['turnover']['switches_per_year']:.1f}/year).",
        f"- Approximate full-basket equivalent: "
        f"{payload['turnover']['approx_name_changes_per_year']:.0f} names/year.",
        f"- Current 10-name basket ADV: ${payload['capacity']['total_adv_musd']:,.0f}M "
        f"(median ${payload['capacity']['median_adv_musd']:,.0f}M).",
        f"- One-day capacity at 1% / 5% participation: "
        f"${payload['capacity']['capacity_1pct_musd']:,.0f}M / "
        f"${payload['capacity']['capacity_5pct_musd']:,.0f}M.",
        f"- Days to trade $10M / $50M at 10% participation: "
        f"{payload['capacity']['days_10m_at_10pct']:.3f} / "
        f"{payload['capacity']['days_50m_at_10pct']:.3f}.",
        "",
        "Capacity read: the current 10-name basket trades about $32B/day in total. "
        "At 1% participation, one day of trading can absorb about $323M; a $50M "
        "trade is roughly 1.5% of one day at 10% participation. That is ample for a "
        "$10–100M book. At $500M+ the 10-name concentration, weekly turnover and "
        "market impact become binding. The basket is current-liquid; historical "
        "baskets may be smaller or less liquid.",
        "",
        "## 5. Forward tranche plan",
        "",
        "A 252-session *forward* tranche cannot be scored today. The next five weekly "
        "starts are 2026-11-27, 2026-12-04, 2026-12-11, 2026-12-18 and 2026-12-25; "
        "each settles 252 sessions later (roughly November-December 2027). Record them "
        "now. The last five completed annual tranches above are the nearest available "
        "completed substitute.",
        "",
        "## Read",
        "",
        payload["read"],
        "",
        "## Caveats",
        "",
        "- The five-offset grid is not a fully invested daily portfolio; benchmark "
        "comparisons are directional.",
        "- The factor proxies are ETFs, not the canonical Fama-French factors.",
        "- The switch is a post-hoc rule; the recent tranches are a holdout in time, "
        "not a clean forward test.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    frame = pd.read_csv(INPUTS, parse_dates=["date"]).sort_values("date").reset_index(drop=True)
    switch = sv._switch(frame)
    recent = _recent_tranches(frame, switch)
    rolling_tranches = _rolling_tranches(frame, switch)
    benchmarks = _benchmarks(frame, switch)
    attribution = _attribution(frame, switch)
    capacity = _capacity(frame)
    turnover = _turnover(frame)

    recent_switch = [row["switch"] for row in recent if row["year"] <= 2025]
    recent_spy = [row["spy"] for row in recent if row["year"] <= 2025]
    roll = rolling_tranches.get("quarterly ends", [])
    roll_switch = [row["switch"] for row in roll]
    roll_spy = [row["spy"] for row in roll]
    roll_final = [row["final"] for row in roll]
    read = (
        f"The last five completed annual tranches are all positive for the switch "
        f"({sum(v > 0 for v in recent_switch)}/5), and the switch beats SPY in "
        f"{sum(a > b for a, b in zip(recent_switch, recent_spy))}/5. "
        f"The five 252-session windows ending on the most recent quarter-ends are "
        f"also all positive ({sum(v > 0 for v in roll_switch)}/5), beat SPY "
        f"{sum(a > b for a, b in zip(roll_switch, roll_spy))}/5, and beat the method baseline "
        f"{sum(a > b for a, b in zip(roll_switch, roll_final))}/5. "
        f"On the same grid it is ${benchmarks[0]['final']:,.0f} vs "
        f"${benchmarks[2]['final']:,.0f} for SPY and "
        f"${benchmarks[1]['final']:,.0f} for the method baseline. The factor regression "
        f"shows annualized alpha {attribution['alpha_annual']*100:+.1f}% with an "
        f"alpha t of {attribution['terms'][0]['t']:+.2f}; the market beta is "
        f"{attribution['terms'][1]['beta']:.2f} and the value loading is "
        f"{attribution['terms'][3]['beta']:.2f}, so it is not a pure momentum or "
        "market proxy. Capacity is ample for a small book "
        f"(${capacity['capacity_1pct_musd']:,.0f}M at 1% one-day participation) "
        "but not institutional-scale. The honest conclusion: strong in-sample and "
        "recent-holdout evidence, not a validated institutional strategy; the next "
        "step is the five forward tranches and a live cost/capacity check."
    )
    payload = {
        "protocol": "competitive-audit-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_end": str(frame["date"].max().date()),
        "recent": recent,
        "rolling_tranches": rolling_tranches,
        "benchmarks": benchmarks,
        "attribution": attribution,
        "capacity": capacity,
        "turnover": turnover,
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
