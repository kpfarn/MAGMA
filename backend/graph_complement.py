"""Graph complement to GSB-2 on a fresh universe (protocol ``graph-complement-v1``).

GSB-2 stays the primary timing rule.  On weekly grid dates when its raw trigger
is off ("not ready"), this module tests one graph method:

- ``pr_fresh``: PageRank on the stock lead-lag graph (126-session window, lag 3,
  top-3 edges, all connections), top 10 by PageRank.

Universe: the names ranked **201–400** by trailing dollar volume.  The earlier
graph and screener tests all used the top 200, so this is a new cross-section.
It is not a new time period.  The 2024–26 holdout is already spent, so the
forward ledger is the only fully clean test.

Pre-registered rules:

1. Selection window: 2014-08-01 → 2023-12-31.  The holdout is reported only.
2. Net of 20 bps round trip, 21-session holds, excess over the equal-weight
   universe, block bootstrap by 5 weekly points at 95%.
3. Validated only if (V1) selection mean net excess has a lower bound above zero
   and (V2) it beats the random-10 placebo drawn from the same universe on the
   same dates, paired, with a lower bound above zero.

Run from backend/:

    ../venv/bin/python graph_complement.py
"""

from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

try:
    import buy_screener as bs
    import frequent_signal as fs
    import graph_variants as gv
    import timed_stock_signal as ts
    import validate_pr_within as vpw
    from formulas import pagerank
    from head_pit_eval import forward_targets, load_dollar_volume
    from panel import load_market_data
except ImportError:
    from . import buy_screener as bs
    from . import frequent_signal as fs
    from . import graph_variants as gv
    from . import timed_stock_signal as ts
    from . import validate_pr_within as vpw
    from .formulas import pagerank
    from .head_pit_eval import forward_targets, load_dollar_volume
    from .panel import load_market_data

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
REPORT_JSON = os.path.join(DEMO, "graph_complement.json")

PROTOCOL = "graph-complement-v1"
SEED = 20260527
STEP = fs.STEP
HORIZON = fs.HORIZON
TOP_N = fs.TOP_N
RANK_LO, RANK_HI = 200, 400
WINDOW = 126
LAG = 3
TOP_K = 3
SELECTION = vpw.SELECTION
HOLDOUT = vpw.HOLDOUT
BLOCK = vpw.BLOCK
BOOT_REPS = 2000
TAIL = 0.025


def _fresh_universe(p: int, prices: pd.DataFrame, members: pd.DataFrame, logret: pd.DataFrame, dollar_volume: pd.DataFrame) -> list[str] | None:
    date = prices.index[p]
    active = members.loc[date].reindex(prices.columns).fillna(False).astype(bool)
    valid = logret.iloc[p - WINDOW + 1 : p + 1].notna().all(axis=0)
    dollar = dollar_volume.iloc[p - WINDOW + 1 : p + 1].mean(axis=0)
    eligible = active & valid & dollar.notna() & (dollar > 0)
    if eligible.sum() < RANK_HI:
        return None
    ranked = dollar[eligible].sort_values(ascending=False, kind="stable").index.tolist()
    return ranked[RANK_LO:RANK_HI]


def build_records(data: dict, cross: pd.DataFrame, timing: pd.DataFrame) -> list[dict]:
    prices, members = data["prices"], data["members"]
    total_returns = data["total_loss_returns"]
    logret = np.log(prices.where(prices > 0)).diff()
    dollar_volume = load_dollar_volume(prices)
    timing = timing.reindex(prices.index)
    rng = np.random.default_rng(SEED)

    start_pos = max(bs.BETA_WINDOW, int(prices.index.searchsorted(pd.Timestamp(fs.START))))
    records: list[dict] = []
    for p in range(start_pos, len(prices.index), STEP):
        date = prices.index[p]
        raw = timing.loc[date, "raw_signal"]
        if pd.isna(raw) or bool(raw):
            continue
        names = _fresh_universe(p, prices, members, logret, dollar_volume)
        if names is None:
            continue
        targets = forward_targets(total_returns, names, p, HORIZON)
        spy_return = ts._spy_return(cross, date, HORIZON)
        if targets is None or spy_return is None:
            continue
        universe = pd.Series(targets["return"], index=names)
        ew_return = float(universe.mean())

        window_returns = logret[names].iloc[p - WINDOW + 1 : p + 1]
        lead, strength = gv.lead_matrix(window_returns, LAG)
        A = gv.sparse_graph(lead, strength, None, top_k=TOP_K)
        scores = pd.Series(pagerank(A), index=names)
        picks = {
            "pr_fresh": scores.sort_values(ascending=False, kind="stable").head(TOP_N).index.tolist(),
            "random10": [str(x) for x in rng.choice(names, size=TOP_N, replace=False)],
        }
        for strategy, chosen in picks.items():
            forward = universe.reindex(chosen).dropna()
            if forward.empty:
                continue
            basket_return = float(forward.mean())
            gross = basket_return - ew_return
            records.append({
                "grid": p,
                "date": str(date.date()),
                "strategy": strategy,
                "gross_excess_ew": gross,
                "excess_ew": gross - fs.ROUND_TRIP_COST,
                "basket_return": basket_return,
                "ew_return": ew_return,
                "spy_return": float(spy_return),
                "hit": float(gross > 0),
                "fraction": 1.0,
            })
    return records


def _pair(records: list[dict], strategy: str, span: tuple[str, str]) -> pd.Series:
    rows = {r["date"]: r["excess_ew"] for r in records if r["strategy"] == strategy and span[0] <= r["date"] <= span[1]}
    return pd.Series(rows, dtype=float).sort_index()


def _interval(values: np.ndarray, rng: np.random.Generator) -> tuple[float, float]:
    n = len(values)
    if n < 2 * BLOCK:
        return float("nan"), float("nan")
    n_blocks = int(np.ceil(n / BLOCK))
    starts_max = n - BLOCK
    means = np.empty(BOOT_REPS)
    for i in range(BOOT_REPS):
        starts = rng.integers(0, starts_max + 1, size=n_blocks)
        means[i] = np.concatenate([values[s : s + BLOCK] for s in starts])[:n].mean()
    return float(np.quantile(means, TAIL)), float(np.quantile(means, 1 - TAIL))


def evaluate(records: list[dict]) -> dict:
    rng = np.random.default_rng(SEED + 1)
    pr = _pair(records, "pr_fresh", SELECTION)
    placebo = _pair(records, "random10", SELECTION)
    hold = _pair(records, "pr_fresh", HOLDOUT)
    lo, hi = _interval(pr.to_numpy(), rng) if len(pr) else (np.nan, np.nan)
    common = pr.index.intersection(placebo.index)
    diff = (pr.loc[common] - placebo.loc[common]).to_numpy() if len(common) else np.array([])
    d_lo, d_hi = _interval(diff, rng) if len(diff) else (np.nan, np.nan)
    by_grid = {r["grid"]: r["excess_ew"] for r in records if r["strategy"] == "pr_fresh" and SELECTION[0] <= r["date"] <= SELECTION[1]}
    t = fs._t_nonoverlap(by_grid)
    result = {
        "selection": {
            "n": int(len(pr)),
            "mean_pct": round(100 * float(pr.mean()), 3) if len(pr) else None,
            "ci95_pct": [round(100 * lo, 3), round(100 * hi, 3)],
            "t_nonoverlap": None if t is None else round(float(t), 2),
        },
        "holdout": {
            "n": int(len(hold)),
            "mean_pct": round(100 * float(hold.mean()), 3) if len(hold) else None,
            "reporting_only": True,
        },
        "minus_random_selection_pct": {
            "mean_pct": round(100 * float(diff.mean()), 3) if len(diff) else None,
            "ci95_pct": [round(100 * d_lo, 3), round(100 * d_hi, 3)],
        },
    }
    result["V1_ci_lower_above_zero"] = bool(lo > 0)
    result["V2_beats_random_ci_lower_above_zero"] = bool(d_lo > 0)
    result["validated"] = bool(result["V1_ci_lower_above_zero"] and result["V2_beats_random_ci_lower_above_zero"])
    return result


def main() -> None:
    cross, timing = ts._timing_frame()
    data = load_market_data(include_outcomes=True)
    records = build_records(data, cross, timing)
    result = evaluate(records)
    payload = {
        "protocol": PROTOCOL,
        "universe_rank": [RANK_LO, RANK_HI],
        "active_when": "GSB-2 raw_signal is false",
        "selection_window": SELECTION,
        "holdout_window": HOLDOUT,
        "entries": len(records),
        "result": result,
    }
    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, default=str)
    print(f"entries={len(records)}")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
