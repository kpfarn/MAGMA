"""Validation of the within-sector PageRank candidate (protocol ``pr-within-validation-v1``).

``pr_within`` (graph_variants.py) ranked stocks by PageRank on a graph whose
edges are restricted to same-sector pairs.  It looked positive in validation
and holdout but negative in development.  This module tests it harder, with
four rules fixed before running:

1. **Selection window.** Development + validation (2014-08-01 → 2023-12-31) is
   the only window used to judge the candidate.  The holdout is reported but
   does not decide anything.
2. **Sensitivity grid.** Graph window ∈ {63, 126, 252}, lag ∈ {2, 3, 5},
   top-k ∈ {3, 5}, basket size 10, plus size 20 at the base graph.  A candidate
   that works only at one cell is a fluke.
3. **Placebo.** The same graph and PageRank with sector labels shuffled across
   names on every date.  The shuffle keeps group sizes and removes any real
   sector structure.  If the placebo does as well, the sector connections are not
   the source of the signal.
4. **Stress.** Block-bootstrap intervals (blocks of 5 weekly grid points) and
   cost stress at 10, 20 and 50 bps round trip.

Pre-registered verdict (all on development + validation):

- V1: base cell (126, 3, 3, n=10) net-of-20 bps mean excess has a 95% block-bootstrap
  lower bound above zero.
- V2: at least two thirds of the 18 within-sector cells are positive.
- V3: within-sector beats the shuffled-label placebo in the base cell, in the
  paired per-date difference, with a bootstrap lower bound above zero.
- V4: base cell stays positive at 50 bps round trip.

Run from backend/:

    ../venv/bin/python validate_pr_within.py
"""

from __future__ import annotations

import itertools
import json
import os

import numpy as np
import pandas as pd

try:
    import buy_screener as bs
    import frequent_signal as fs
    import graph_variants as gv
    import timed_stock_signal as ts
    from formulas import pagerank
    from head_pit_eval import forward_targets, load_dollar_volume
    from panel import load_market_data
except ImportError:
    from . import buy_screener as bs
    from . import frequent_signal as fs
    from . import graph_variants as gv
    from . import timed_stock_signal as ts
    from .formulas import pagerank
    from .head_pit_eval import forward_targets, load_dollar_volume
    from .panel import load_market_data

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
REPORT_JSON = os.path.join(DEMO, "pr_within_validation.json")

PROTOCOL = "pr-within-validation-v1"
SEED = 20260525
STEP = fs.STEP
HORIZON = fs.HORIZON
WINDOWS = (63, 126, 252)
LAGS = (2, 3, 5)
TOP_KS = (3, 5)
BASE = (126, 3, 3, 10)
SELECTION = ("2014-08-01", "2023-12-31")
HOLDOUT = ("2024-01-01", "2026-12-31")
BLOCK = 5
BOOT_REPS = 2000
COST_STRESS = (0.0010, 0.0020, 0.0050)


def _name(conn: str, window: int, lag: int, top_k: int, size: int) -> str:
    return f"{conn}_w{window}_l{lag}_k{top_k}_n{size}"


def _configs() -> list[tuple[str, str, int, int, int, int]]:
    out = []
    for conn in ("within", "shuffled", "all"):
        for window, lag, top_k in itertools.product(WINDOWS, LAGS, TOP_KS):
            out.append((_name(conn, window, lag, top_k, 10), conn, window, lag, top_k, 10))
    out.append((_name("within", 126, 3, 3, 20), "within", 126, 3, 3, 20))
    out.append((_name("shuffled", 126, 3, 3, 20), "shuffled", 126, 3, 3, 20))
    return out


CONFIGS = _configs()


def build_records(data: dict, cross: pd.DataFrame, timing: pd.DataFrame) -> list[dict]:
    prices, members = data["prices"], data["members"]
    total_returns = data["total_loss_returns"]
    logret = np.log(prices.where(prices > 0)).diff()
    cross_logret = np.log(cross.reindex(prices.index)).diff()
    dollar_volume = load_dollar_volume(prices)
    rng = np.random.default_rng(SEED)

    start_pos = max(bs.BETA_WINDOW, int(prices.index.searchsorted(pd.Timestamp(fs.START))))
    records: list[dict] = []
    for p in range(start_pos, len(prices.index), STEP):
        names = fs._universe(p, prices, members, logret, dollar_volume)
        if names is None:
            continue
        targets = forward_targets(total_returns, names, p, HORIZON)
        date = prices.index[p]
        spy_return = ts._spy_return(cross, date, HORIZON)
        if targets is None or spy_return is None:
            continue
        universe = pd.Series(targets["return"], index=names)
        ew_return = float(universe.mean())

        labels_all = gv.sector_labels(p, names, logret, cross_logret).to_numpy(dtype=object)
        shuffled_all = labels_all.copy()
        rng.shuffle(shuffled_all)
        lead_cache: dict[tuple[int, int], tuple] = {}

        for name, conn, window, lag, top_k, size in CONFIGS:
            valid = logret[names].iloc[p - window + 1 : p + 1].notna().all(axis=0)
            sub = [n for n in names if valid[n]]
            if len(sub) < 2 * size:
                continue
            idx = [names.index(n) for n in sub]
            key = (window, lag)
            if key not in lead_cache:
                lead_cache[key] = gv.lead_matrix(logret[sub].iloc[p - window + 1 : p + 1], lag)
            lead, strength = lead_cache[key]
            if conn == "all":
                mask = None
            else:
                source = labels_all if conn == "within" else shuffled_all
                labels = pd.Series(source[idx], index=sub).to_numpy(dtype=object)
                mask = labels[:, None] == labels[None, :]
            A = gv.sparse_graph(lead, strength, mask, top_k=top_k)
            scores = pd.Series(pagerank(A), index=sub)
            picks = scores.sort_values(ascending=False, kind="stable").head(size).index.tolist()
            forward = universe.reindex(picks).dropna()
            if forward.empty:
                continue
            basket_return = float(forward.mean())
            gross = basket_return - ew_return
            records.append({
                "grid": p,
                "date": str(date.date()),
                "strategy": name,
                "gross_excess_ew": gross,
                "excess_ew": gross - fs.ROUND_TRIP_COST,
                "basket_return": basket_return,
                "ew_return": ew_return,
                "spy_return": float(spy_return),
                "hit": float(gross > 0),
                "fraction": 1.0,
            })
    return records


def _series(records: list[dict], strategy: str) -> pd.Series:
    rows = [(r["date"], r["gross_excess_ew"]) for r in records if r["strategy"] == strategy]
    return pd.Series(dict(rows), dtype=float).sort_index()


def _in(dates: pd.Index, span: tuple[str, str]) -> pd.Index:
    return dates[(dates >= span[0]) & (dates <= span[1])]


def _block_bootstrap(values: np.ndarray, rng: np.random.Generator) -> tuple[float, float]:
    n = len(values)
    if n < BLOCK * 2:
        return float("nan"), float("nan")
    starts_max = n - BLOCK
    n_blocks = int(np.ceil(n / BLOCK))
    means = np.empty(BOOT_REPS)
    for i in range(BOOT_REPS):
        starts = rng.integers(0, starts_max + 1, size=n_blocks)
        sample = np.concatenate([values[s : s + BLOCK] for s in starts])[:n]
        means[i] = sample.mean()
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def _cell(series: pd.Series, span: tuple[str, str], rng: np.random.Generator, cost: float) -> dict:
    dates = _in(series.index, span)
    values = series.loc[dates].to_numpy() - cost
    if len(values) == 0:
        return {"n": 0}
    lo, hi = _block_bootstrap(values, rng)
    return {
        "n": int(len(values)),
        "mean_pct": round(100 * float(values.mean()), 3),
        "ci95_pct": [round(100 * lo, 3), round(100 * hi, 3)],
        "hit": round(float(np.mean(values > 0)), 3),
    }


def validate(records: list[dict]) -> dict:
    rng = np.random.default_rng(SEED + 1)
    names = [c[0] for c in CONFIGS]
    cells: dict[str, dict] = {}
    series_cache = {name: _series(records, name) for name in names}
    for name in names:
        s = series_cache[name]
        sel = _in(s.index, SELECTION)
        cells[name] = {
            "selection": _cell(s, SELECTION, rng, fs.ROUND_TRIP_COST),
            "holdout": _cell(s, HOLDOUT, rng, fs.ROUND_TRIP_COST),
            "selection_cost_stress_pct": {
                f"{round(c * 1e4)}bps": round(100 * float((s.loc[sel] - c).mean()), 3) for c in COST_STRESS
            },
            "selection_t_nonoverlap": None,
        }
        by_grid = {}
        for row in records:
            if row["strategy"] == name and SELECTION[0] <= row["date"] <= SELECTION[1]:
                by_grid[row["grid"]] = row["excess_ew"]
        t = fs._t_nonoverlap(by_grid)
        cells[name]["selection_t_nonoverlap"] = None if t is None else round(float(t), 2)

    within_base = [name for name in names if name.startswith("within_w") and name.endswith("_n10")]
    grid_names = [name for name in within_base]
    positive = [cells[n]["selection"]["mean_pct"] > 0 for n in grid_names if cells[n]["selection"].get("n")]
    base_name = _name("within", *BASE)

    diffs = {}
    for name in grid_names:
        shuffled_name = name.replace("within_", "shuffled_", 1)
        within = series_cache[name]
        placebo = series_cache[shuffled_name]
        common = within.index.intersection(placebo.index)
        common = _in(common, SELECTION)
        delta = (within.loc[common] - placebo.loc[common]).to_numpy()
        lo, hi = _block_bootstrap(delta, rng) if len(delta) else (float("nan"), float("nan"))
        diffs[name] = {
            "mean_pct": round(100 * float(delta.mean()), 3) if len(delta) else None,
            "ci95_pct": [round(100 * lo, 3), round(100 * hi, 3)],
            "n": int(len(delta)),
        }

    base_cell = cells[base_name]
    verdict = {
        "V1_base_ci_lower_above_zero": bool(base_cell["selection"]["ci95_pct"][0] > 0),
        "V2_two_thirds_cells_positive": bool(sum(positive) >= int(np.ceil(2 * len(grid_names) / 3))),
        "V3_beats_shuffled_in_base": bool(diffs[base_name]["ci95_pct"][0] > 0),
        "V4_base_positive_at_50bps": bool(base_cell["selection_cost_stress_pct"]["50bps"] > 0),
    }
    verdict["validated"] = all(verdict.values())
    return {
        "cells": cells,
        "grid_selection_positive": f"{sum(positive)}/{len(positive)}",
        "within_minus_shuffled": diffs,
        "base": base_name,
        "verdict": verdict,
    }


def yearly(records: list[dict], name: str) -> dict:
    s = _series(records, name)
    years = pd.Index(s.index).str.slice(0, 4)
    return {year: round(100 * float(s[years == year].mean() - fs.ROUND_TRIP_COST), 3) for year in sorted(set(years))}


def main() -> None:
    cross, timing = ts._timing_frame()
    data = load_market_data(include_outcomes=True)
    records = build_records(data, cross, timing)
    result = validate(records)
    result["by_year_base"] = yearly(records, result["base"])
    payload = {
        "protocol": PROTOCOL,
        "selection_window": SELECTION,
        "holdout_window": HOLDOUT,
        "block_sessions": BLOCK * STEP,
        "bootstrap_reps": BOOT_REPS,
        "cells_tested": len(CONFIGS),
        **result,
    }
    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, default=str)

    base = result["base"]
    b = result["cells"][base]
    print(f"base {base}")
    print(f"  selection mean net20 {b['selection']['mean_pct']}%  CI95 {b['selection']['ci95_pct']}  n={b['selection']['n']}  t={b['selection_t_nonoverlap']}")
    print(f"  holdout   mean net20 {b['holdout']['mean_pct']}%  CI95 {b['holdout']['ci95_pct']}  (reporting only)")
    print(f"  cost stress selection: {b['selection_cost_stress_pct']}")
    print(f"  within minus shuffled (base): {result['within_minus_shuffled'][base]}")
    print(f"  grid cells positive in selection: {result['grid_selection_positive']}")
    print(f"  by year: {result['by_year_base']}")
    print(f"  verdict: {result['verdict']}")
    print("\ncells (selection mean net20 / CI95 / holdout mean):")
    for name in [c[0] for c in CONFIGS if c[1] == "within"]:
        cell = result["cells"][name]
        print(f"  {name:24s} {cell['selection']['mean_pct']:7.3f}  {cell['selection']['ci95_pct']}  hold {cell['holdout']['mean_pct']}")


if __name__ == "__main__":
    main()
