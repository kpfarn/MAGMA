"""Complement to GSB-2: a stock method for the periods when GSB-2 is off.

GSB-2 stays the primary timing rule.  This module tests whether a stock
method can add entries on weekly grid dates when the GSB-2 raw stress trigger is
off (``raw_signal`` false).  Those are the "market not ready" dates.

Three methods, chosen from families not yet tested in this project and fixed
before running:

- ``lowvol``: 252-session low realised volatility, top 10 (defensive anomaly).
- ``resmom``: 11-month residual momentum (cross-sectionally demeaned daily
  returns summed over sessions -252..-21, divided by their standard deviation),
  top 10.
- ``high52``: nearness to the trailing 252-session high (George–Hwang), top 10.

``random10`` is the placebo on the same off-grid dates.

Rules (fixed before running):

1. Selection window: development + validation (2014-08-01 → 2023-12-31).  The
   holdout (2024-2026) is reported, not used to choose.
2. Net of 20 bps round trip, 21-session holds, excess over the equal-weight
   universe, block bootstrap by 5 weekly points.
3. Three methods are tested, so the bootstrap interval uses the Bonferroni
   level: 98.33% two-sided (tails 0.83%).
4. A method is validated only if (V1) its selection mean net excess has a
   lower bound above zero, and (V2) it beats the random placebo on the same
   dates in paired differences, with a lower bound above zero.

Run from backend/:

    ../venv/bin/python complement_methods.py
"""

from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

try:
    import buy_screener as bs
    import frequent_signal as fs
    import timed_stock_signal as ts
    import validate_pr_within as vpw
    from head_pit_eval import forward_targets, load_dollar_volume
    from panel import load_market_data
except ImportError:
    from . import buy_screener as bs
    from . import frequent_signal as fs
    from . import timed_stock_signal as ts
    from . import validate_pr_within as vpw
    from .head_pit_eval import forward_targets, load_dollar_volume
    from .panel import load_market_data

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
REPORT_JSON = os.path.join(DEMO, "complement_methods.json")

PROTOCOL = "complement-methods-v1"
SEED = 20260526
STEP = fs.STEP
HORIZON = fs.HORIZON
TOP_N = fs.TOP_N
SELECTION = vpw.SELECTION
HOLDOUT = vpw.HOLDOUT
METHODS = ("lowvol", "resmom", "high52", "random10")
BLOCK = vpw.BLOCK
BOOT_REPS = 2000
TAIL = 0.05 / 3 / 2


def _scores(p: int, names: list[str], prices: pd.DataFrame, logret: pd.DataFrame) -> dict[str, pd.Series]:
    window = logret[names].iloc[p - 251 : p + 1]
    lowvol = -window.std(ddof=1)
    demeaned = window.sub(window.mean(axis=1), axis=0)
    resid = demeaned.iloc[:-21].sum()
    resid_sd = demeaned.iloc[:-21].std(ddof=1)
    resmom = resid / resid_sd.where(resid_sd > 0)
    high52 = prices.iloc[p][names] / prices.iloc[p - 251 : p + 1][names].max()
    return {"lowvol": lowvol, "resmom": resmom, "high52": high52}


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
        names = fs._universe(p, prices, members, logret, dollar_volume)
        if names is None:
            continue
        targets = forward_targets(total_returns, names, p, HORIZON)
        spy_return = ts._spy_return(cross, date, HORIZON)
        if targets is None or spy_return is None:
            continue
        universe = pd.Series(targets["return"], index=names)
        ew_return = float(universe.mean())
        scores = _scores(p, names, prices, logret)
        picks = {method: scores[method].dropna().sort_values(ascending=False, kind="stable").head(TOP_N).index.tolist()
                 for method in ("lowvol", "resmom", "high52")}
        pool = [name for name in names if pd.notna(scores["lowvol"].get(name))]
        picks["random10"] = [str(x) for x in rng.choice(pool, size=min(TOP_N, len(pool)), replace=False)]
        for method in METHODS:
            forward = universe.reindex(picks[method]).dropna()
            if forward.empty:
                continue
            basket_return = float(forward.mean())
            gross = basket_return - ew_return
            records.append({
                "grid": p,
                "date": str(date.date()),
                "strategy": method,
                "gross_excess_ew": gross,
                "excess_ew": gross - fs.ROUND_TRIP_COST,
                "basket_return": basket_return,
                "ew_return": ew_return,
                "spy_return": float(spy_return),
                "hit": float(gross > 0),
                "fraction": 1.0,
            })
    return records


def _bootstrap_interval(values: np.ndarray, rng: np.random.Generator) -> tuple[float, float]:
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


def _pair_values(records: list[dict], method: str, span: tuple[str, str]) -> pd.Series:
    rows = {r["date"]: r["excess_ew"] for r in records if r["strategy"] == method and span[0] <= r["date"] <= span[1]}
    return pd.Series(rows, dtype=float).sort_index()


def evaluate(records: list[dict]) -> dict:
    rng = np.random.default_rng(SEED + 1)
    out: dict = {}
    placebo_sel = _pair_values(records, "random10", SELECTION)
    for method in METHODS:
        sel = _pair_values(records, method, SELECTION)
        hold = _pair_values(records, method, HOLDOUT)
        lo, hi = _bootstrap_interval(sel.to_numpy(), rng) if len(sel) else (np.nan, np.nan)
        common = sel.index.intersection(placebo_sel.index)
        diff = (sel.loc[common] - placebo_sel.loc[common]).to_numpy() if len(common) else np.array([])
        d_lo, d_hi = _bootstrap_interval(diff, rng) if len(diff) else (np.nan, np.nan)
        by_grid = {}
        for r in records:
            if r["strategy"] == method and SELECTION[0] <= r["date"] <= SELECTION[1]:
                by_grid[r["grid"]] = r["excess_ew"]
        t = fs._t_nonoverlap(by_grid)
        out[method] = {
            "selection": {
                "n": int(len(sel)),
                "mean_pct": round(100 * float(sel.mean()), 3) if len(sel) else None,
                "ci_bonf_pct": [round(100 * lo, 3), round(100 * hi, 3)],
                "t_nonoverlap": None if t is None else round(float(t), 2),
            },
            "holdout": {
                "n": int(len(hold)),
                "mean_pct": round(100 * float(hold.mean()), 3) if len(hold) else None,
            },
            "minus_random_selection_pct": {
                "mean_pct": round(100 * float(diff.mean()), 3) if len(diff) else None,
                "ci_bonf_pct": [round(100 * d_lo, 3), round(100 * d_hi, 3)],
            },
        }
        if method != "random10":
            out[method]["validated"] = bool(lo > 0 and d_lo > 0)
    return out


def main() -> None:
    cross, timing = ts._timing_frame()
    data = load_market_data(include_outcomes=True)
    records = build_records(data, cross, timing)
    results = evaluate(records)
    payload = {
        "protocol": PROTOCOL,
        "active_when": "GSB-2 raw_signal is false (not-ready dates)",
        "selection_window": SELECTION,
        "holdout_window": HOLDOUT,
        "methods": results,
        "entries": len(records),
    }
    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, default=str)

    print(f"not-ready entries={len(records)}")
    for method in METHODS:
        block = results[method]
        print(f"{method:9s} sel n={block['selection']['n']:4d} mean={block['selection']['mean_pct']}% "
              f"CI={block['selection']['ci_bonf_pct']} t={block['selection']['t_nonoverlap']} | "
              f"hold={block['holdout']['mean_pct']}% | vs-random sel={block['minus_random_selection_pct']} "
              f"validated={block.get('validated')}")


if __name__ == "__main__":
    main()
