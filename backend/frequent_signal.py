"""Higher-frequency stock buy-signal research (protocol ``frequent-signal-v1``).

GSB-2 fires about three times a year.  This module asks whether a stock-level
buy signal can fire every week while keeping a positive excess return over the
point-in-time equal-weight universe, net of costs.

Candidate families (all use trailing data only, evaluated on a weekly grid over
the same 200-name point-in-time universe as the buy screener):

- ``rebound_always``: top-10 rebound score every week (maximum frequency).
- ``rebound_stress_gate``: rebound top-10 when absorption percentile >= 0.5.
- ``rebound_spy_reclaim``: rebound top-10 when SPY is above its 20-day average.
- ``rev5_above200``: top-10 by 5-session reversal among names above their
  200-day average, every week.
- ``blend_rank``: equal-rank blend of 84-session reversal, 84-session
  drawdown and 5-session reversal, top-10, every week.
- ``stress_scaled_rebound`` (novel): rebound top-10 with a deployed fraction
  ``clip((absorption_pct - 0.5) / 0.5, 0, 1)``, so the signal is continuous.
- ``random10`` (placebo): ten random eligible names every week.

Each entry is scored as the 21-session close-to-close return of the basket
minus the equal-weight universe, times the deployed fraction, net of a 20 bps
round trip per entry.  Splits follow the project convention.  The holdout has
already been inspected in earlier protocols, so this is not a blind test.

Run from backend/:

    ../venv/bin/python frequent_signal.py
"""

from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

try:
    import buy_screener as bs
    import timed_stock_signal as ts
    from head_pit_eval import forward_targets, load_dollar_volume
    from panel import load_market_data
except ImportError:
    from . import buy_screener as bs
    from . import timed_stock_signal as ts
    from .head_pit_eval import forward_targets, load_dollar_volume
    from .panel import load_market_data

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
REPORT_JSON = os.path.join(DEMO, "frequent_signal.json")

PROTOCOL = "frequent-signal-v1"
START = "2014-08-01"
STEP = 5
HORIZON = 21
TOP_N = 10
ROUND_TRIP_COST = 0.0020
SPLITS = bs.SPLITS
STRATEGIES = (
    "rebound_always",
    "rebound_stress_gate",
    "rebound_spy_reclaim",
    "rev5_above200",
    "blend_rank",
    "stress_scaled_rebound",
    "random10",
)
SEED = 20260523


def _top(scores: pd.Series, n: int = TOP_N) -> list[str]:
    return scores.dropna().sort_values(ascending=False, kind="stable").head(n).index.tolist()


def _universe(p: int, prices: pd.DataFrame, members: pd.DataFrame, logret: pd.DataFrame, dollar_volume: pd.DataFrame) -> list[str] | None:
    date = prices.index[p]
    active = members.loc[date].reindex(prices.columns).fillna(False).astype(bool)
    window_history = logret.iloc[p - bs.WINDOW + 1 : p + 1]
    valid = window_history.notna().all(axis=0)
    dollar = dollar_volume.iloc[p - bs.WINDOW + 1 : p + 1].mean(axis=0)
    eligible = active & valid & dollar.notna() & (dollar > 0)
    if eligible.sum() < 2 * bs.TOP_N:
        return None
    return dollar[eligible].sort_values(ascending=False, kind="stable").head(bs.PRIMARY_UNIVERSE).index.tolist()


def candidate_picks(
    p: int,
    prices: pd.DataFrame,
    members: pd.DataFrame,
    logret: pd.DataFrame,
    dollar_volume: pd.DataFrame,
    timing: pd.DataFrame,
    rng: np.random.Generator,
) -> dict[str, tuple[list[str], float]] | None:
    """Return ``{strategy: (picks, deployed_fraction)}`` at position ``p``.

    A strategy with no entry on this date maps to an empty pick list.
    """
    names = _universe(p, prices, members, logret, dollar_volume)
    if names is None or p < bs.BETA_WINDOW:
        return None

    history = logret.iloc[p - bs.BETA_WINDOW + 1 : p + 1]
    window_history = history.iloc[-bs.WINDOW:]
    rebound = bs.rebound_scores(history, prices, names, p)
    reversal5 = -window_history[names].iloc[-5:].sum()
    reversal84 = -history[names].iloc[-84:].sum()
    drawdown84 = -(
        prices.iloc[p][names] / prices.iloc[p - 83 : p + 1][names].max() - 1.0
    )
    above200 = prices.iloc[p][names] > prices.iloc[p - 199 : p + 1][names].mean()
    blend = (
        reversal84.rank(pct=True) + drawdown84.rank(pct=True) + reversal5.rank(pct=True)
    ).where(prices.iloc[p][names] > prices.iloc[p - 19 : p + 1][names].mean())

    date = prices.index[p]
    state = timing.loc[date]
    absorption = float(state["absorption_pct"]) if pd.notna(state["absorption_pct"]) else np.nan
    spy_reclaim = bool(state["above_ma"]) if pd.notna(state["above_ma"]) else False

    rebound_picks = _top(rebound)
    stress_fraction = float(np.clip((absorption - 0.5) / 0.5, 0.0, 1.0)) if np.isfinite(absorption) else 0.0
    random_pool = [name for name in names if pd.notna(rebound.get(name))]
    random_picks = list(rng.choice(random_pool, size=min(TOP_N, len(random_pool)), replace=False)) if random_pool else []
    stress_gate = np.isfinite(absorption) and absorption >= 0.5

    def gated(picks: list[str], on: bool) -> tuple[list[str], float]:
        return (picks, 1.0) if on else ([], 0.0)

    return {
        "rebound_always": gated(rebound_picks, True),
        "rebound_stress_gate": gated(rebound_picks, stress_gate),
        "rebound_spy_reclaim": gated(rebound_picks, spy_reclaim),
        "rev5_above200": gated(_top(reversal5.where(above200)), True),
        "blend_rank": gated(_top(blend), True),
        "stress_scaled_rebound": (rebound_picks, stress_fraction) if stress_fraction > 0 else ([], 0.0),
        "random10": gated([str(x) for x in random_picks], True),
    }


def build_records(data: dict, cross: pd.DataFrame, timing: pd.DataFrame) -> tuple[list[dict], dict]:
    prices, members = data["prices"], data["members"]
    total_returns = data["total_loss_returns"]
    logret = np.log(prices.where(prices > 0)).diff()
    dollar_volume = load_dollar_volume(prices)
    timing = timing.reindex(prices.index)
    rng = np.random.default_rng(SEED)

    start_pos = max(bs.BETA_WINDOW, int(prices.index.searchsorted(pd.Timestamp(START))))
    positions = list(range(start_pos, len(prices.index), STEP))
    records: list[dict] = []
    for p in positions:
        picks = candidate_picks(p, prices, members, logret, dollar_volume, timing, rng)
        if picks is None:
            continue
        date = prices.index[p]
        targets = forward_targets(total_returns, _universe(p, prices, members, logret, dollar_volume), p, HORIZON)
        spy_return = ts._spy_return(cross, date, HORIZON)
        if targets is None or spy_return is None:
            continue
        universe = pd.Series(targets["return"], index=_universe(p, prices, members, logret, dollar_volume))
        ew_return = float(universe.mean())
        for strategy, (names, fraction) in picks.items():
            if not names:
                continue
            forward = universe.reindex(names).dropna()
            if forward.empty:
                continue
            basket_return = float(forward.mean())
            records.append({
                "grid": p,
                "date": str(date.date()),
                "strategy": strategy,
                "fraction": fraction,
                "basket_return": basket_return,
                "ew_return": ew_return,
                "spy_return": float(spy_return),
                "excess_ew": fraction * (basket_return - ew_return) - fraction * ROUND_TRIP_COST,
                "gross_excess_ew": fraction * (basket_return - ew_return),
                "hit": float(basket_return > ew_return),
            })

    last_p = len(prices.index) - 1
    current = candidate_picks(last_p, prices, members, logret, dollar_volume, timing, rng) or {}
    current_out = {
        strategy: {"date": str(prices.index[last_p].date()), "picks": names, "fraction": fraction}
        for strategy, (names, fraction) in current.items()
    }
    return records, current_out


def _t_nonoverlap(values_by_grid: dict[int, float]) -> float | None:
    """Average t across the five non-overlapping offsets of the weekly grid.

    A 21-session horizon on a 5-session grid overlaps by about 4 observations, so
    each offset keeps every fifth grid point (a 25-session gap, no overlap).
    """
    t_values = []
    for offset in range(5):
        series = [value for grid, value in sorted(values_by_grid.items()) if (grid // STEP) % 5 == offset]
        if len(series) >= 5:
            arr = np.asarray(series, dtype=float)
            sd = arr.std(ddof=1)
            if sd > 0:
                t_values.append(arr.mean() / (sd / np.sqrt(len(arr))))
    return float(np.mean(t_values)) if t_values else None


def summarize(records: list[dict], strategy: str) -> dict:
    rows = [row for row in records if row["strategy"] == strategy]
    out: dict = {"splits": {}}
    years = (pd.Timestamp(SPLITS[-1][2]) - pd.Timestamp(SPLITS[0][1])).days / 365.25
    for name, start, end in SPLITS:
        block = [row for row in rows if start <= row["date"] <= end]
        if not block:
            out["splits"][name] = None
            continue
        by_grid = {row["grid"]: row["excess_ew"] for row in block}
        span_years = (pd.Timestamp(end) - pd.Timestamp(start)).days / 365.25
        out["splits"][name] = {
            "entries": len(block),
            "entries_per_year": round(len(block) / span_years, 2),
            "mean_net_excess_ew_pct": round(100 * float(np.mean([r["excess_ew"] for r in block])), 3),
            "mean_gross_excess_ew_pct": round(100 * float(np.mean([r["gross_excess_ew"] for r in block])), 3),
            "mean_excess_spy_pct": round(100 * float(np.mean([r["basket_return"] - r["spy_return"] for r in block])), 3),
            "hit_rate": round(float(np.mean([r["hit"] for r in block])), 3),
            "t_nonoverlap": None if _t_nonoverlap(by_grid) is None else round(_t_nonoverlap(by_grid), 2),
        }
    all_by_grid = {row["grid"]: row["excess_ew"] for row in rows}
    out["pooled"] = {
        "entries": len(rows),
        "entries_per_year": round(len(rows) / years, 2) if rows else 0.0,
        "mean_net_excess_ew_pct": round(100 * float(np.mean([r["excess_ew"] for r in rows])), 3) if rows else None,
        "t_nonoverlap": None if _t_nonoverlap(all_by_grid) is None else round(_t_nonoverlap(all_by_grid), 2),
    }
    return out


def promotion_check(summary: dict) -> dict:
    splits = summary["splits"]
    dev, val, hold = splits.get("development"), splits.get("validation"), splits.get("holdout")
    positive_all = all(block is not None and block["mean_net_excess_ew_pct"] > 0 for block in (dev, val, hold))
    frequent = summary["pooled"]["entries_per_year"] >= 12.0
    significant = (summary["pooled"]["t_nonoverlap"] or 0.0) >= 2.0
    return {
        "net_positive_all_splits": positive_all,
        "entries_per_year_at_least_12": frequent,
        "pooled_t_at_least_2": significant,
        "promote": bool(positive_all and frequent and significant),
    }


def main() -> None:
    cross, timing = ts._timing_frame()
    data = load_market_data(include_outcomes=True)
    records, current = build_records(data, cross, timing)
    summaries = {strategy: summarize(records, strategy) for strategy in STRATEGIES}
    checks = {strategy: promotion_check(summaries[strategy]) for strategy in STRATEGIES}

    payload = {
        "protocol": PROTOCOL,
        "step_sessions": STEP,
        "horizon_sessions": HORIZON,
        "top_n": TOP_N,
        "round_trip_cost": ROUND_TRIP_COST,
        "summaries": summaries,
        "promotion": checks,
        "current": current,
    }
    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, default=str)

    print(f"{'strategy':24s} {'ent/yr':>7s} {'net ex-EW dev':>14s} {'val':>8s} {'hold':>8s} {'pooled t':>9s} {'hit':>6s} promote")
    for strategy in STRATEGIES:
        s = summaries[strategy]
        dev = s["splits"]["development"]["mean_net_excess_ew_pct"]
        val = s["splits"]["validation"]["mean_net_excess_ew_pct"]
        hold = s["splits"]["holdout"]["mean_net_excess_ew_pct"]
        hit = np.mean([r["hit"] for r in records if r["strategy"] == strategy])
        print(
            f"{strategy:24s} {s['pooled']['entries_per_year']:7.1f} {dev:14.3f} {val:8.3f} {hold:8.3f} "
            f"{s['pooled']['t_nonoverlap']!s:>9s} {hit:6.2f} {checks[strategy]['promote']}"
        )
    print("\ncurrent:")
    for strategy, block in current.items():
        print(f"  {strategy:24s} {block['date']} frac={block['fraction']:.2f} {block['picks']}")


if __name__ == "__main__":
    main()
