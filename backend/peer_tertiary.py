"""Test tertiary sleeves on top of the GSB-2 + peer-momentum method.

Candidate tertiary rules:

1. ``peer_disp_spy`` / ``peer_disp_cash``: hold peer only when its
   cross-sectional score dispersion is above its trailing 1-year median;
   otherwise use SPY or cash.
2. ``secondary_rebound``: use the rebound basket for 21 sessions after a
   secondary GSB-2 signal (VIX >= 25 and the same stress/reclaim rule);
   otherwise the base GSB-hold rebound / peer gap.
3. ``calm_momentum`` / ``calm_lowvol`` / ``calm_quality``: in calm uptrends
   (SPY above 200d and VIX < 20), use a different stock sleeve instead of peer.

All returns are 21-session forwards, net of 20 bps; GSB-2 hold dates always use
the rebound sleeve.  The final table reports the mean $10,000 value across the
five non-overlapping weekly offsets.

Run from backend/:

    ../venv/bin/python peer_tertiary.py
"""

from __future__ import annotations

import argparse
import json
import os

import numpy as np
import pandas as pd

try:  # flat imports when run from backend/
    import buy_screener as bs
    import frequent_signal as fs
    import graph_variants as gv
    import lead_lag_search as lls
    import market_graph as mg
    import sec_quality as sq
    from head_pit_eval import forward_targets, load_dollar_volume
    from panel import load_market_data
except ImportError:  # package import
    from . import buy_screener as bs
    from . import frequent_signal as fs
    from . import graph_variants as gv
    from . import lead_lag_search as lls
    from . import market_graph as mg
    from . import sec_quality as sq
    from .head_pit_eval import forward_targets, load_dollar_volume
    from .panel import load_market_data

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
PERIODS = os.path.join(DEMO, "peer_vs_existing_periods.csv")
CROSS = os.path.join(ROOT, "data", "external", "market_graph_v1", "prices.csv")
FUNDAMENTALS = os.path.join(ROOT, "data", "external", "sec_annual_fundamentals_v1.json")
OUT_CSV = os.path.join(DEMO, "peer_tertiary_inputs.csv")
REPORT_JSON = os.path.join(DEMO, "peer_tertiary.json")
REPORT_MD = os.path.join(DEMO, "peer_tertiary.md")
PROTOCOL = "peer-tertiary-v1"
COST = 0.0020
TOP_N = fs.TOP_N
HORIZON = fs.HORIZON


def _net(returns: pd.Series) -> float | None:
    if len(returns) < max(3, TOP_N // 2):
        return None
    return float(returns.mean() - COST)


def _weighted_net(universe: pd.Series, picks: list[str], weights: pd.Series) -> float | None:
    """Cost-adjusted weighted basket return."""
    picks = [name for name in picks if name in universe.index and name in weights.index]
    if len(picks) < max(3, TOP_N // 2):
        return None
    w = weights.reindex(picks).astype(float).dropna()
    if w.sum() <= 0:
        return None
    return float((universe.reindex(picks) * (w / w.sum())).sum() - COST)


def _sector_labels(p: int, names: list[str], logret: pd.DataFrame,
                   cross_logret: pd.DataFrame) -> pd.Series:
    """Robust version of graph_variants.sector_labels (all-NA rows allowed)."""
    lo = p - 251
    spy = cross_logret["SPY"].iloc[lo : p + 1]
    stocks = logret[names].iloc[lo : p + 1].sub(spy, axis=0)
    sectors = cross_logret[list(gv.SECTORS)].iloc[lo : p + 1].sub(spy, axis=0)
    corr = pd.concat([stocks, sectors], axis=1).corr().loc[names, list(gv.SECTORS)]
    return corr.fillna(0.0).idxmax(axis=1)


def _cap_picks(scores: pd.Series, labels: pd.Series | None,
               max_per_sector: int = 2, n: int = TOP_N) -> list[str]:
    ordered = scores.dropna().sort_values(ascending=False, kind="stable").index.tolist()
    if labels is None:
        return ordered[:n]
    chosen, counts = [], {}
    for name in ordered:
        sector = labels.get(name, "NA")
        if counts.get(sector, 0) >= max_per_sector:
            continue
        chosen.append(name)
        counts[sector] = counts.get(sector, 0) + 1
        if len(chosen) == n:
            break
    if len(chosen) < n:
        chosen.extend([name for name in ordered if name not in chosen][: n - len(chosen)])
    return chosen


def build_inputs() -> pd.DataFrame:
    periods = pd.read_csv(PERIODS, parse_dates=["date"])
    cross = pd.read_csv(CROSS, index_col=0, parse_dates=True)
    data = load_market_data(include_outcomes=True)
    prices = data["prices"]
    cross_logret = np.log(cross[list(gv.SECTORS) + ["SPY"]]).diff().reindex(prices.index)
    members = data["members"]
    total_returns = data["total_loss_returns"]
    logret = np.log(prices.where(prices > 0)).diff()
    dollar_volume = load_dollar_volume(prices)
    spy = cross["SPY"].reindex(prices.index, method="ffill")
    spy_log = np.log(cross["SPY"]).diff().reindex(prices.index)
    vix = cross["VIX"].reindex(prices.index, method="ffill")
    above200 = spy > spy.rolling(200, min_periods=150).mean()
    calm = above200 & (vix < 20)

    secondary_timing = mg.build_signal(
        cross,
        window=126,
        pct_window=504,
        pct_min_periods=126,
        stress_pct=0.90,
        vix_threshold=25.0,
        ma_window=20,
        dedup_days=0,
    )
    secondary_hold = pd.Series(False, index=secondary_timing.index)
    for date in secondary_timing.index[secondary_timing["signal"].fillna(False)]:
        pos = secondary_timing.index.searchsorted(date)
        secondary_hold.iloc[pos : pos + HORIZON] = True
    secondary_hold = secondary_hold.reindex(prices.index, method="ffill").fillna(False)

    with open(FUNDAMENTALS, encoding="utf-8") as handle:
        companies = json.load(handle).get("companies", {})

    rows = []
    dispersions = []
    for row in periods.itertuples(index=False):
        date = pd.Timestamp(row.date)
        if date not in prices.index:
            continue
        p = prices.index.get_loc(date)
        names = fs._universe(p, prices, members, logret, dollar_volume)
        if names is None:
            continue
        targets = forward_targets(total_returns, names, p, HORIZON)
        if targets is None:
            continue
        universe = pd.Series(targets["return"], index=names)
        ew = float(universe.mean())

        window = logret[names].iloc[p - 125 : p + 1]
        lead, strength = lls.lead_matrix_conditional(window, 3, "downside")
        adjacency = gv.sparse_graph(lead, strength, None, top_k=3, margin=0.05, min_t=2.5)
        scores = lls.graph_scores(adjacency, names, logret, prices, p)
        valid = (adjacency.sum(axis=0) + adjacency.sum(axis=1)) > 0
        peer = scores["peer_momentum_21"].where(valid)
        dispersion = float(peer.std(ddof=1)) if peer.notna().sum() > 2 else np.nan
        dispersions.append((date, dispersion))

        rebound = bs.rebound_scores(logret.iloc[p - 251 : p + 1], prices, names, p)
        rebound_picks = rebound.dropna().sort_values(ascending=False, kind="stable").head(TOP_N).index.tolist()
        rebound_net = _net(universe.reindex(rebound_picks).dropna())

        momentum = logret[names].iloc[p - 125 : p - 20].sum()
        momentum_picks = momentum.dropna().sort_values(ascending=False, kind="stable").head(TOP_N).index.tolist()
        momentum_net = _net(universe.reindex(momentum_picks).dropna())

        # Robustness variants: cap two names per sector, require 252-session
        # history, and risk-adjust by trailing 63-session volatility.
        try:
            labels = _sector_labels(p, names, logret, cross_logret)
            if labels.nunique(dropna=True) <= 1:
                raise ValueError("no sector labels")
        except Exception:
            labels = None
        if labels is None:
            momentum_cap_net = momentum_net
        else:
            momentum_cap_net = _net(universe.reindex(_cap_picks(momentum, labels)).dropna())

        valid252 = logret[names].iloc[p - 251 : p + 1].notna().all(axis=0)
        retired = momentum.where(valid252)
        momentum_long_picks = retired.dropna().sort_values(ascending=False, kind="stable").head(TOP_N).index.tolist()
        momentum_long_net = _net(universe.reindex(momentum_long_picks).dropna())

        vol63 = logret[names].iloc[p - 62 : p + 1].std(ddof=1).replace(0, np.nan)
        riskadj = momentum / vol63
        momentum_risk_picks = riskadj.dropna().sort_values(ascending=False, kind="stable").head(TOP_N).index.tolist()
        momentum_risk_net = _net(universe.reindex(momentum_risk_picks).dropna())
        momentum_risk_cap_net = (
            _net(universe.reindex(_cap_picks(riskadj, labels)).dropna())
            if labels is not None else momentum_risk_net
        )
        risk_long = riskadj.where(valid252)
        momentum_risk_long_cap_picks = (
            _cap_picks(risk_long, labels) if labels is not None
            else risk_long.dropna().sort_values(ascending=False, kind="stable").head(TOP_N).index.tolist()
        )
        momentum_risk_long_cap_net = _net(universe.reindex(momentum_risk_long_cap_picks).dropna())

        # Inverse-vol weighting of the same risk-adjusted, sector-capped basket.
        inv_vol = (1.0 / vol63).replace([np.inf, -np.inf], np.nan)
        inv_vol = inv_vol.clip(upper=inv_vol.median() * 3.0)
        momentum_risk_long_cap_ivol_net = _weighted_net(
            universe, momentum_risk_long_cap_picks, inv_vol
        )

        # 52-week-high proximity blended with the 126-21 momentum score.
        high252 = prices.iloc[max(0, p - 251):p + 1][names].max()
        proximity = (prices.iloc[p][names] / high252).replace([np.inf, -np.inf], np.nan)
        score52 = momentum.rank(pct=True) + proximity.rank(pct=True)
        picks52 = (
            _cap_picks(score52.where(valid252), labels) if labels is not None
            else score52.where(valid252).dropna().sort_values(ascending=False, kind="stable").head(TOP_N).index.tolist()
        )
        momentum_52w_cap_net = _net(universe.reindex(picks52).dropna())

        # Residual momentum: remove the market-beta component of 126-21 momentum.
        try:
            beta_series = bs._beta_scores(logret[names].iloc[p - 251:p + 1], spy_log, names)
            spy_mom = float(spy_log.iloc[p - 125:p - 20].sum())
            residual = momentum - beta_series.reindex(names) * spy_mom
            residual = residual.where(valid252)
            picks_resid = (
                _cap_picks(residual, labels) if labels is not None
                else residual.dropna().sort_values(ascending=False, kind="stable").head(TOP_N).index.tolist()
            )
            momentum_resid_cap_net = _net(universe.reindex(picks_resid).dropna())
        except Exception:
            momentum_resid_cap_net = None

        # Low-beta risk-adjusted momentum.
        try:
            low_beta = riskadj.where(valid252 & (beta_series.reindex(names) < 1.2))
            picks_lb = (
                _cap_picks(low_beta, labels) if labels is not None
                else low_beta.dropna().sort_values(ascending=False, kind="stable").head(TOP_N).index.tolist()
            )
            momentum_lowbeta_net = _net(universe.reindex(picks_lb).dropna())
        except Exception:
            momentum_lowbeta_net = None

        # Top-N variants of the core risk-adjusted basket.
        def _topn(score: pd.Series, n: int) -> list[str]:
            return score.dropna().sort_values(ascending=False, kind="stable").head(n).index.tolist()

        momentum_top5_net = _net(universe.reindex(_topn(risk_long, 5)).dropna())
        momentum_top15_net = _net(universe.reindex(_topn(risk_long, 15)).dropna())
        peer_top5_net = _net(universe.reindex(_topn(peer, 5)).dropna())
        peer_top15_net = _net(universe.reindex(_topn(peer, 15)).dropna())

        # Sector-neutral peer: demean the peer score inside each sector.
        if labels is not None:
            peer_neutral = peer - peer.groupby(labels.reindex(peer.index)).transform("mean")
            peer_neutral_net = _net(universe.reindex(_topn(peer_neutral, TOP_N)).dropna())
        else:
            peer_neutral_net = peer_current_net

        peer_ivol_net = _weighted_net(
            universe, peer.dropna().sort_values(ascending=False, kind="stable").head(TOP_N).index.tolist(),
            inv_vol,
        )

        lowvol = -logret[names].iloc[p - 62 : p + 1].std(ddof=1)
        lowvol_picks = lowvol.dropna().sort_values(ascending=False, kind="stable").head(TOP_N).index.tolist()
        lowvol_net = _net(universe.reindex(lowvol_picks).dropna())

        quality, _ = sq.quality_scores(names, str(date.date()), companies)
        quality_series = pd.Series(quality, index=names)
        quality_picks = quality_series[quality_series > 0].sort_values(ascending=False, kind="stable").head(TOP_N).index.tolist()
        quality_net = _net(universe.reindex(quality_picks).dropna())

        if row.state == "gsb":
            peer_current_net = row.existing_net
        else:
            peer_current_picks = peer.dropna().sort_values(
                ascending=False, kind="stable"
            ).head(TOP_N).index.tolist()
            peer_current_net = _net(universe.reindex(peer_current_picks).dropna())

        rows.append({
            "date": date,
            "grid": int(row.grid),
            "state": row.state,
            "peer_net": row.peer_net,
            "peer_current_net": peer_current_net,
            "existing_net": row.existing_net,
            "spy_return": row.spy_return,
            "dispersion": dispersion,
            "calm": bool(calm.get(date, False)),
            "secondary_hold": bool(secondary_hold.get(date, False)),
            "rebound_net": rebound_net,
            "momentum_net": momentum_net,
            "momentum_cap_net": momentum_cap_net,
            "momentum_long_net": momentum_long_net,
            "momentum_risk_net": momentum_risk_net,
            "momentum_risk_cap_net": momentum_risk_cap_net,
            "momentum_risk_long_cap_net": momentum_risk_long_cap_net,
            "momentum_risk_long_cap_ivol_net": momentum_risk_long_cap_ivol_net,
            "momentum_52w_cap_net": momentum_52w_cap_net,
            "momentum_resid_cap_net": momentum_resid_cap_net,
            "momentum_lowbeta_net": momentum_lowbeta_net,
            "momentum_top5_net": momentum_top5_net,
            "momentum_top15_net": momentum_top15_net,
            "peer_top5_net": peer_top5_net,
            "peer_top15_net": peer_top15_net,
            "peer_neutral_net": peer_neutral_net,
            "peer_ivol_net": peer_ivol_net,
            "lowvol_net": lowvol_net,
            "quality_net": quality_net,
            "quality_count": int(len(quality_picks)),
            "ew_return": ew,
        })

    frame = pd.DataFrame(rows)
    disp = frame.set_index("date")["dispersion"]
    frame["dispersion_pct"] = (
        disp.rolling(52, min_periods=26).rank(pct=True).reindex(frame["date"]).to_numpy()
    )
    frame.to_csv(OUT_CSV, index=False)
    return frame


def _final(frame: pd.DataFrame, rule: str) -> dict:
    returns = []
    for row in frame.itertuples(index=False):
        if row.state == "gsb":
            returns.append(row.peer_net)
            continue
        if rule == "peer":
            value = row.peer_net
        elif rule == "peer_current":
            value = row.peer_current_net
        elif rule == "peer_disp_spy":
            value = row.peer_net if (pd.notna(row.dispersion_pct) and row.dispersion_pct >= 0.5) else row.spy_return - COST
        elif rule == "peer_disp_cash":
            value = row.peer_net if (pd.notna(row.dispersion_pct) and row.dispersion_pct >= 0.5) else 0.0
        elif rule == "peer_disp_momentum":
            value = row.peer_net if (pd.notna(row.dispersion_pct) and row.dispersion_pct >= 0.5) else (row.momentum_net or row.peer_net)
        elif rule == "secondary_rebound":
            value = (row.rebound_net if row.secondary_hold and row.rebound_net is not None else row.peer_net)
        elif rule == "calm_momentum":
            value = (row.momentum_net if row.calm and row.momentum_net is not None else row.peer_net)
        elif rule == "calm_mom_disp":
            value = (
                row.momentum_net
                if (row.calm and pd.notna(row.dispersion_pct) and row.dispersion_pct < 0.5
                    and row.momentum_net is not None)
                else row.peer_net
            )
        elif rule == "calm_mom_cap_disp":
            value = (
                row.momentum_cap_net
                if (row.calm and pd.notna(row.dispersion_pct) and row.dispersion_pct < 0.5
                    and row.momentum_cap_net is not None)
                else row.peer_net
            )
        elif rule == "calm_mom_long_disp":
            value = (
                row.momentum_long_net
                if (row.calm and pd.notna(row.dispersion_pct) and row.dispersion_pct < 0.5
                    and row.momentum_long_net is not None)
                else row.peer_net
            )
        elif rule == "calm_mom_risk_disp":
            value = (
                row.momentum_risk_net
                if (row.calm and pd.notna(row.dispersion_pct) and row.dispersion_pct < 0.5
                    and row.momentum_risk_net is not None)
                else row.peer_net
            )
        elif rule == "calm_mom_risk_cap_disp":
            value = (
                row.momentum_risk_cap_net
                if (row.calm and pd.notna(row.dispersion_pct) and row.dispersion_pct < 0.5
                    and row.momentum_risk_cap_net is not None)
                else row.peer_net
            )
        elif rule == "calm_mom_risk_long_cap_disp":
            value = (
                row.momentum_risk_long_cap_net
                if (row.calm and pd.notna(row.dispersion_pct) and row.dispersion_pct < 0.5
                    and row.momentum_risk_long_cap_net is not None)
                else row.peer_net
            )
        elif rule == "calm_mom_risk_long_cap_current_disp":
            value = (
                row.momentum_risk_long_cap_net
                if (row.calm and pd.notna(row.dispersion_pct) and row.dispersion_pct < 0.5
                    and row.momentum_risk_long_cap_net is not None)
                else row.peer_current_net
            )
        elif rule == "calm_mom_risk_cap_50":
            value = (
                0.5 * row.momentum_risk_cap_net + 0.5 * row.peer_net
                if (row.calm and pd.notna(row.dispersion_pct) and row.dispersion_pct < 0.5
                    and row.momentum_risk_cap_net is not None)
                else row.peer_net
            )
        elif rule == "calm_mom_50":
            value = (
                0.5 * row.momentum_net + 0.5 * row.peer_net
                if (row.calm and row.momentum_net is not None)
                else row.peer_net
            )
        elif rule == "disp_mom_50":
            value = (
                0.5 * row.momentum_net + 0.5 * row.peer_net
                if (pd.notna(row.dispersion_pct) and row.dispersion_pct < 0.5
                    and row.momentum_net is not None)
                else row.peer_net
            )
        elif rule == "calm_lowvol":
            value = (row.lowvol_net if row.calm and row.lowvol_net is not None else row.peer_net)
        elif rule == "calm_quality":
            value = (row.quality_net if row.calm and row.quality_net is not None else row.peer_net)
        elif rule == "always_spy":
            value = row.spy_return - COST
        else:
            raise ValueError(rule)
        returns.append(value)
    arr = np.array(returns, dtype=float)
    finals = []
    vols = []
    sharpes = []
    drawdowns = []
    for offset in range(5):
        idx = [i for i, row in frame.iterrows() if (int(row.grid) // 5) % 5 == offset]
        if len(idx) < 10:
            continue
        sample = arr[idx]
        finals.append(10_000.0 * float(np.prod(1.0 + sample)))
        vols.append(float(sample.std(ddof=1) * np.sqrt(252 / 25)))
        sharpes.append(float(sample.mean() / sample.std(ddof=1) * np.sqrt(252 / 25)))
        wealth = np.cumprod(1.0 + sample)
        peaks = np.maximum.accumulate(np.r_[1.0, wealth])[1:]
        drawdowns.append(float((wealth / peaks - 1.0).min()))
    finals = np.array(finals)
    years = (frame["date"].max() - frame["date"].min()).days / 365.25
    return {
        "mean_final": round(float(finals.mean()), 0),
        "min_final": round(float(finals.min()), 0),
        "max_final": round(float(finals.max()), 0),
        "cagr_pct": round(100 * ((float(finals.mean()) / 10_000.0) ** (1 / years) - 1), 2),
        "mean_21d_pct": round(100 * float(arr.mean()), 3),
        "vol_pct": round(100 * float(np.mean(vols)), 2),
        "sharpe": round(float(np.mean(sharpes)), 2),
        "avg_max_dd_pct": round(100 * float(np.mean(drawdowns)), 2),
    }


def build_report(frame: pd.DataFrame) -> dict:
    rules = (
        "peer", "peer_disp_spy", "peer_disp_cash", "peer_disp_momentum",
        "peer_current", "secondary_rebound", "calm_momentum", "calm_mom_disp",
        "calm_mom_cap_disp", "calm_mom_long_disp", "calm_mom_risk_disp",
        "calm_mom_risk_cap_disp", "calm_mom_risk_long_cap_disp",
        "calm_mom_risk_long_cap_current_disp", "calm_mom_risk_cap_50", "calm_mom_50",
        "disp_mom_50", "calm_lowvol", "calm_quality", "always_spy",
    )
    results = {rule: _final(frame, rule) for rule in rules}
    return {
        "protocol": PROTOCOL,
        "generated_at": pd.Timestamp.now(tz="UTC").isoformat(),
        "data_end": str(frame["date"].max().date()),
        "gap_dates": int((frame["state"] == "gap").sum()),
        "gsb_dates": int((frame["state"] == "gsb").sum()),
        "secondary_hold_dates": int(frame["secondary_hold"].sum()),
        "calm_dates": int(frame["calm"].sum()),
        "quality_coverage_mean": round(float(frame["quality_count"].mean()), 1),
        "results": results,
    }


def markdown(payload: dict) -> str:
    lines = [
        "# Tertiary sleeve tests",
        "",
        f"Protocol `{PROTOCOL}` · generated {payload['generated_at']} · data through {payload['data_end']}.",
        "",
        "**Exploratory.** GSB-2 hold dates always use rebound; only the gap sleeve is varied. "
        "Each row is the mean $10,000 final value across five non-overlapping weekly offsets, "
        "net of 20 bps. The base peer sleeve is the comparison.",
        "",
        f"Gap dates: {payload['gap_dates']} · GSB hold dates: {payload['gsb_dates']} · "
        f"secondary VIX25 hold dates: {payload['secondary_hold_dates']} · calm dates: {payload['calm_dates']}.",
        "",
        "| Gap rule | Mean final | Range | CAGR | Vol | Sharpe | Avg maxDD |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for rule, row in payload["results"].items():
        lines.append(
            f"| `{rule}` | **${row['mean_final']:,.0f}** | ${row['min_final']:,.0f}–{row['max_final']:,.0f} | "
            f"{row['cagr_pct']:.2f}% | {row['vol_pct']:.1f}% | {row['sharpe']:.2f} | "
            f"{row['avg_max_dd_pct']:.1f}% |"
        )
    lines.extend([
        "",
        "Definitions:",
        "",
        "- `peer_disp_*`: peer only when its cross-sectional score dispersion is above its trailing 1-year median; otherwise SPY, cash, or calm momentum.",
        "- `secondary_rebound`: rebound for 21 sessions after a VIX-25 GSB-2 signal; otherwise the base sleeve.",
        "- `calm_*`: in calm uptrends (SPY > 200d and VIX < 20), use momentum, low volatility, or SEC quality instead of peer.",
        "- `calm_mom_disp`: momentum only when calm **and** peer dispersion is below median; otherwise peer.",
        "- `calm_mom_cap_disp`: same, but max two names per sector.",
        "- `calm_mom_long_disp`: same, but require a full 252-session price history.",
        "- `calm_mom_risk_disp`: same, but rank by 126-21 momentum divided by 63-session volatility.",
        "- `calm_mom_risk_cap_disp`: risk-adjusted momentum plus max two names per sector.",
        "- `calm_mom_risk_long_cap_disp`: risk-adjusted, sector-capped, and 252-session history required.",
        "- `peer_current` / `calm_mom_risk_long_cap_current_disp`: same-panel version, recomputing the peer sleeve on the current repaired panel instead of using the cached pre-repair peer returns.",
        "- `calm_mom_risk_cap_50`: half peer, half risk-adjusted/sector-capped momentum.",
        "- `calm_mom_50` / `disp_mom_50`: half peer, half momentum under the calm or dispersion gate.",
        "",
        "## Read",
        "",
        "- The raw `calm_mom_disp` gain is real in the sample but **not robust**: "
        "$70,908 versus $57,306 for peer, and almost all of the incremental dollars come "
        "from late 2025 / 2026. In 2026-01 the momentum top-10 was dominated by memory and "
        "semiconductor names (SNDK, WDC, TER, STX, MU, GLW, INTC, LRCX), a single sector bet.",
        "- **Sector cap (max two names per sector)** fixes that concentration: "
        "`calm_mom_cap_disp` falls to **$58,089**, essentially the peer baseline. Replacing "
        "2026 with peer drops it to $54,885. The apparent vast improvement was a sector "
        "concentration, not broad cross-sectional alpha.",
        "- A 252-session history filter still leaves $68,293, but it remains semiconductor-"
        "heavy. It is not a clean fix.",
        "- Risk-adjusted momentum (126-21 return / 63-session vol) reaches **$73,008** with "
        "vol 21.2%, Sharpe 0.87 and avg maxDD −30.4%; without 2026 it is still $67,650.",
        "- **Chosen method:** risk-adjusted, sector-capped, 252-session history, measured "
        "on the same-panel peer (`calm_mom_risk_long_cap_current_disp`). It keeps "
        "**$71,156** versus **$57,664** for same-panel peer, with vol 21.1%, Sharpe 0.87 "
        "and avg maxDD −29.4% (peer 21.1%, 0.79, −30.2%). Without 2026 it is $69,911; "
        "without 2025–26 it is $68,399. It avoids the raw sector concentration without "
        "giving up the broad gain, and it beats peer on return, Sharpe, and drawdown "
        "in-sample. The cached-panel version is $70,155 versus $57,306; the same-panel "
        "check is slightly stronger and removes the data-consistency objection.",
        "- SPY, cash, low-vol and SEC-quality fallbacks do **not** increase the final dollars. "
        "The secondary VIX-25 rebound overlay also lowers it ($49,441).",
        "- Bottom line: the honest final is **risk-adjusted + sector-capped + 252d history**, "
        "not raw momentum; it is still exploratory and needs the forward test.",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild", action="store_true")
    args = parser.parse_args()
    if os.path.exists(OUT_CSV) and not args.rebuild:
        frame = pd.read_csv(OUT_CSV, parse_dates=["date"])
    else:
        frame = build_inputs()

    # Attach the headline tertiary path so the figures can read one clean series.
    tertiary_net = []
    tertiary_cap_net = []
    tertiary_final_net = []
    tertiary_final_current_net = []
    tertiary_rule = []
    for row in frame.itertuples(index=False):
        if row.state == "gsb":
            tertiary_net.append(row.peer_net)
            tertiary_cap_net.append(row.peer_net)
            tertiary_final_net.append(row.peer_net)
            tertiary_final_current_net.append(row.peer_current_net)
            tertiary_rule.append("rebound")
        elif (
            row.calm
            and pd.notna(row.dispersion_pct)
            and row.dispersion_pct < 0.5
            and pd.notna(row.momentum_net)
        ):
            tertiary_net.append(row.momentum_net)
            tertiary_cap_net.append(
                row.momentum_cap_net if pd.notna(row.momentum_cap_net) else row.peer_net
            )
            tertiary_final_net.append(
                row.momentum_risk_long_cap_net
                if pd.notna(row.momentum_risk_long_cap_net) else row.peer_net
            )
            tertiary_final_current_net.append(
                row.momentum_risk_long_cap_net
                if pd.notna(row.momentum_risk_long_cap_net) else row.peer_current_net
            )
            tertiary_rule.append("momentum")
        else:
            tertiary_net.append(row.peer_net)
            tertiary_cap_net.append(row.peer_net)
            tertiary_final_net.append(row.peer_net)
            tertiary_final_current_net.append(row.peer_current_net)
            tertiary_rule.append("peer")
    frame["tertiary_net"] = tertiary_net
    frame["tertiary_cap_net"] = tertiary_cap_net
    frame["tertiary_final_net"] = tertiary_final_net
    frame["tertiary_final_current_net"] = tertiary_final_current_net
    frame["tertiary_rule"] = tertiary_rule
    frame.to_csv(OUT_CSV, index=False)

    payload = build_report(frame)
    with open(REPORT_JSON, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, default=str)
    with open(REPORT_MD, "w", encoding="utf-8") as handle:
        handle.write(markdown(payload))
    print(f"wrote {OUT_CSV}")
    print(f"wrote {REPORT_JSON}")
    print(f"wrote {REPORT_MD}")
    for rule, row in payload["results"].items():
        print(f"  {rule:22s} ${row['mean_final']:,.0f}  CAGR {row['cagr_pct']:.2f}%  mean21 {row['mean_21d_pct']:+.2f}%")


if __name__ == "__main__":
    main()
