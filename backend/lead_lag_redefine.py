"""Lead-lag re-definition after the tie/liquidity artifact.

The first Stage-A pass appeared to find a positive ``reverse_pagerank`` signal,
but inspection showed that PageRank has many tied low values and the top-10 was
falling back to the first names in the dollar-volume-sorted universe.  That is a
mega-cap/liquidity portfolio, not a lagger portfolio.

This pass fixes the selection mechanics and tests economically meaningful
leader/lagger definitions:

- every score gets a tiny seeded jitter so exact ties do not resolve by name
  order;
- isolated nodes (no in or out edges) are excluded;
- laggards are represented by incoming edge strength / authority and by the
  leader-return catch-up gap, not by low PageRank;
- diagnostics report the basket's average dollar-volume percentile, beta and
  cross-sectional IC so a size/liquidity effect is visible.

Directions: residual-return graph, tail-conditioned graph, downside-conditioned
graph, rank graph, volume graph.  Fixed evaluation: off-GSB weekly dates, top-10,
21-session hold, 20 bps round trip.

Run from backend/:

    ../venv/bin/python lead_lag_redefine.py
"""

from __future__ import annotations

import argparse
import json
import os
import pickle

import numpy as np
import pandas as pd

try:  # flat imports when run from backend/
    import buy_screener as bs
    import frequent_signal as fs
    import graph_variants as gv
    import lead_lag_search as lls
    import novel_gap_methods as ngm
    import timed_stock_signal as ts
    from formulas import pagerank
    from head_pit_eval import corr, forward_targets, load_dollar_volume
    from panel import load_market_data
except ImportError:  # package import
    from . import buy_screener as bs
    from . import frequent_signal as fs
    from . import graph_variants as gv
    from . import lead_lag_search as lls
    from . import novel_gap_methods as ngm
    from . import timed_stock_signal as ts
    from .formulas import pagerank
    from .head_pit_eval import corr, forward_targets, load_dollar_volume
    from .panel import load_market_data

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
REPORT_JSON = os.path.join(DEMO, "lead_lag_redefine.json")
REPORT_MD = os.path.join(DEMO, "lead_lag_redefine.md")
CACHE_PATH = os.path.join(ROOT, ".local", "lead_lag_redefine_records.pkl")

PROTOCOL = "lead-lag-redefine-v1"
DIRECTIONS = ("resid", "tail", "downside", "rank", "volume")
SCORES = (
    "pagerank", "out_strength", "out_degree", "net_lead", "hits_hub",
    "in_strength", "in_degree", "hits_auth", "reverse_pagerank",
    "catchup_1", "catchup_5", "catchup_21", "catchup_vol", "catchup_above20",
    "peer_momentum_21", "leader_momentum_5", "leader_reversal_21",
    "follower_reversal_21",
)
TOP_N = fs.TOP_N
HORIZON = fs.HORIZON
COST = fs.ROUND_TRIP_COST
STEP = fs.STEP
START = fs.START
SEED = 20261128
WINDOW = 126
LAG = 3
TOP_K = 3


def _direction_panels(window: pd.DataFrame, volume_window: pd.DataFrame,
                      rank_window: pd.DataFrame, direction: str):
    if direction == "resid":
        market = window.mean(axis=1)
        beta = window.apply(lambda s: s.cov(market) / market.var())
        panel = window - np.outer(market.to_numpy(float), beta.to_numpy(float))
        panel = pd.DataFrame(panel, index=window.index, columns=window.columns)
        return panel
    if direction == "rank":
        return rank_window
    if direction == "volume":
        return volume_window
    return window


def _scores(A: np.ndarray, names: list[str], logret: pd.DataFrame, prices: pd.DataFrame,
            p: int, rng: np.random.Generator) -> dict[str, pd.Series]:
    base = lls.graph_scores(A, names, logret, prices, p)
    valid = (A.sum(axis=0) + A.sum(axis=1)) > 0
    out = {}
    for key, score in base.items():
        score = score.where(valid)
        out[key] = score + pd.Series(rng.normal(0.0, 1e-6, len(score)), index=names)
    return out


def _record(p: int, date: pd.Timestamp, strategy: str, forward_picks: pd.Series,
            ew: float, spy: float, regime: str, score: pd.Series, forward: pd.Series,
            dv_pct: pd.Series, beta: pd.Series) -> dict:
    basket = float(forward_picks.mean())
    gross = basket - ew
    common = score.index.intersection(forward.index)
    ic = corr(score.loc[common].to_numpy(float), forward.loc[common].to_numpy(float)) if len(common) > 2 else np.nan
    return {
        "grid": p, "date": str(date.date()), "strategy": strategy,
        "fraction": 1.0, "basket_return": basket, "ew_return": float(ew),
        "spy_return": float(spy), "gross_excess_ew": float(gross),
        "excess_ew": float(gross - COST), "hit": float(gross > 0), "regime": regime,
        "ic": float(ic),
        "avg_dv_pct": float(dv_pct.reindex(forward_picks.index).mean()),
        "avg_beta": float(beta.reindex(forward_picks.index).mean()),
    }


def build_records(data: dict, cross: pd.DataFrame, timing: pd.DataFrame,
                  max_dates: int | None = None, stride: int = 1) -> list[dict]:
    prices, members = data["prices"], data["members"]
    total_returns = data["total_loss_returns"]
    logret = np.log(prices.where(prices > 0)).diff()
    dollar_volume = load_dollar_volume(prices)
    volume = np.log((dollar_volume / prices.replace(0, np.nan)).where(lambda x: x > 0)).diff()
    rng = np.random.default_rng(SEED)

    start_pos = max(bs.BETA_WINDOW, int(prices.index.searchsorted(pd.Timestamp(START))))
    positions = list(range(start_pos, len(prices.index), STEP))[::max(1, stride)]
    if max_dates is not None:
        positions = positions[:max_dates]
    records: list[dict] = []
    for p in positions:
        date = prices.index[p]
        names = fs._universe(p, prices, members, logret, dollar_volume)
        if names is None:
            continue
        targets = forward_targets(total_returns, names, p, HORIZON)
        spy_return = ts._spy_return(cross, date, HORIZON)
        if targets is None or spy_return is None:
            continue
        universe = pd.Series(targets["return"], index=names)
        ew_return = float(universe.mean())
        raw = timing.loc[date, "raw_signal"]
        regime = "gsb" if pd.notna(raw) and bool(raw) else "off"

        window = logret[names].iloc[p - WINDOW + 1 : p + 1]
        long_window = logret[names].iloc[p - 251 : p + 1]
        market = long_window.mean(axis=1)
        beta = long_window.apply(lambda s: s.cov(market) / market.var())
        dv = dollar_volume[names].iloc[p - 125 : p + 1].mean()
        dv_pct = dv.rank(pct=True)
        volume_window = volume[names].iloc[p - WINDOW + 1 : p + 1].fillna(0.0)
        rank_window = window.rank(axis=0)

        for direction in DIRECTIONS:
            panel = _direction_panels(window, volume_window, rank_window, direction)
            if direction in ("tail", "downside"):
                lead, strength = lls.lead_matrix_conditional(panel, LAG, direction)
            else:
                lead, strength = lls.lead_matrix_pair(panel, panel, LAG)
            A = gv.sparse_graph(lead, strength, None, top_k=TOP_K, margin=0.05, min_t=2.5)
            if A.sum() <= 0:
                continue
            scores = _scores(A, names, logret, prices, p, np.random.default_rng(SEED + p))
            for score_name in SCORES:
                score = scores[score_name]
                picks = score.dropna().sort_values(ascending=False, kind="stable").head(TOP_N).index.tolist()
                if len(picks) < 3:
                    continue
                forward = universe.reindex(picks).dropna()
                if len(forward) < 3:
                    continue
                records.append(_record(
                    p, date, f"{direction}__{score_name}", forward, ew_return,
                    spy_return, regime, score, universe, dv_pct, beta,
                ))

        rebound = bs.rebound_scores(logret.iloc[p - 251 : p + 1], prices, names, p)
        rebound_picks = rebound.dropna().sort_values(ascending=False, kind="stable").head(TOP_N).index.tolist()
        if len(rebound_picks) >= 3:
            records.append(_record(
                p, date, "rebound10", universe.reindex(rebound_picks).dropna(),
                ew_return, spy_return, regime, rebound, universe, dv_pct, beta,
            ))
        pool = [name for name in names if pd.notna(rebound.get(name))]
        random_picks = list(rng.choice(pool, size=min(TOP_N, len(pool)), replace=False)) if pool else []
        if len(random_picks) >= 3:
            records.append(_record(
                p, date, "random10", universe.reindex(random_picks).dropna(),
                ew_return, spy_return, regime, pd.Series(0.0, index=names), universe, dv_pct, beta,
            ))
    return records


def _paired(records: list[dict], a: str, b: str) -> dict:
    rows_a = {r["date"]: r for r in records if r["strategy"] == a}
    rows_b = {r["date"]: r for r in records if r["strategy"] == b}
    common = sorted(set(rows_a) & set(rows_b))
    values = np.array([rows_a[d]["excess_ew"] - rows_b[d]["excess_ew"] for d in common], dtype=float)
    lo, hi = ngm._block_ci(values, np.random.default_rng(SEED + 1)) if len(values) else (np.nan, np.nan)
    return {"n": len(values), "mean_pct": round(100 * float(values.mean()), 3) if len(values) else None,
            "ci95_pct": [round(100 * lo, 3), round(100 * hi, 3)]}


def evaluate(records: list[dict]) -> dict:
    off = [r for r in records if r["regime"] == "off"]
    strategies = sorted({r["strategy"] for r in off if r["strategy"] not in ("rebound10", "random10")})
    out = {}
    for strategy in strategies:
        rows = [r for r in off if r["strategy"] == strategy]
        summary = fs.summarize(off, strategy)
        ic = pd.Series({r["date"]: r["ic"] for r in rows if np.isfinite(r["ic"])}).sort_index()
        out[strategy] = {
            "summary": summary,
            "ic_mean": round(float(ic.mean()), 4) if len(ic) else None,
            "ic_t": round(float(ic.mean() / (ic.std(ddof=1) / np.sqrt(len(ic)))), 2) if len(ic) > 2 else None,
            "avg_dv_pct": round(float(np.mean([r["avg_dv_pct"] for r in rows])), 3),
            "avg_beta": round(float(np.mean([r["avg_beta"] for r in rows])), 3),
            "minus_random": _paired(off, strategy, "random10"),
        }
    for benchmark in ("rebound10", "random10"):
        out[benchmark] = {"summary": fs.summarize(off, benchmark)}
    ranked = sorted(
        strategies,
        key=lambda name: out[name]["summary"]["pooled"].get("mean_net_excess_ew_pct") or -99,
        reverse=True,
    )
    return {"results": out, "ranked": ranked}


def markdown(payload: dict) -> str:
    res = payload["results"]
    lines = [
        "# Lead-lag definitions after removing the tie/liquidity artifact",
        "",
        f"Protocol `{PROTOCOL}` · generated {payload['generated_at']} · data through {payload['data_end']}.",
        "",
        "Off-GSB only, top-10, 21-session hold, 20 bps round trip. Exact score ties are "
        "broken by seeded jitter; isolated nodes are excluded. `DV%` is the average "
        "dollar-volume percentile of the basket; `beta` is trailing 252-session beta; "
        "`IC` is the mean cross-sectional rank IC.",
        "",
        "| Definition | Dev % | Val % | Hold % | Pooled % | t | IC | IC t | DV% | Beta | vs random |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name in payload["ranked"][:40]:
        row = res[name]
        s = row["summary"]
        splits = s["splits"]
        diff = row["minus_random"]
        lines.append(
            f"| `{name}` | {_fmt((splits.get('development') or {}).get('mean_net_excess_ew_pct'))} | "
            f"{_fmt((splits.get('validation') or {}).get('mean_net_excess_ew_pct'))} | "
            f"{_fmt((splits.get('holdout') or {}).get('mean_net_excess_ew_pct'))} | "
            f"{_fmt(s['pooled'].get('mean_net_excess_ew_pct'))} | {_fmt(s['pooled'].get('t_nonoverlap'))} | "
            f"{_fmt(row['ic_mean'])} | {_fmt(row['ic_t'])} | {_fmt(row['avg_dv_pct'])} | "
            f"{_fmt(row['avg_beta'])} | {_fmt(diff['mean_pct'])} |"
        )
    positives = [
        name for name in payload["ranked"]
        if all((res[name]["summary"]["splits"].get(split) or {}).get("mean_net_excess_ew_pct", -9) > 0
               for split in ("development", "validation", "holdout"))
    ]
    lines.extend([
        "",
        "## Benchmarks",
        "",
        f"- rebound10: {_fmt(res['rebound10']['summary']['pooled']['mean_net_excess_ew_pct'])}% "
        f"(t {_fmt(res['rebound10']['summary']['pooled']['t_nonoverlap'])}).",
        f"- random10: {_fmt(res['random10']['summary']['pooled']['mean_net_excess_ew_pct'])}% "
        f"(t {_fmt(res['random10']['summary']['pooled']['t_nonoverlap'])}).",
        "",
        "## Read",
        "",
        f"- Definitions positive in all three splits: "
        f"{', '.join(f'`{name}`' for name in positives) if positives else 'none'}.",
        "- A positive cell with high `DV%` is a warning, not a result: it may be a "
        "mega-cap/liquidity exposure rather than a lead-lag signal. The `in_strength`, "
        "`hits_auth` and `catchup_*` rows are the economically meaningful lagger "
        "definitions; `reverse_pagerank` is retained only as a diagnostic.",
        "",
    ])
    return "\n".join(lines)


def _fmt(value) -> str:
    return "–" if value is None else f"{value:.3f}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-dates", type=int, default=None)
    parser.add_argument("--stride", type=int, default=1)
    parser.add_argument("--rebuild", action="store_true")
    args = parser.parse_args()

    if os.path.exists(CACHE_PATH) and args.max_dates is None and not args.rebuild:
        with open(CACHE_PATH, "rb") as handle:
            records = pickle.load(handle)["records"]
    else:
        cross, timing = ts._timing_frame()
        data = load_market_data(include_outcomes=True)
        timing = timing.reindex(data["prices"].index).ffill()
        records = build_records(data, cross, timing, max_dates=args.max_dates, stride=args.stride)
        if args.max_dates is None:
            with open(CACHE_PATH, "wb") as handle:
                pickle.dump({"records": records, "stride": args.stride}, handle)

    evaluation = evaluate(records)
    res = evaluation["results"]
    payload = {
        "protocol": PROTOCOL,
        "generated_at": pd.Timestamp.now(tz="UTC").isoformat(),
        "data_end": max(r["date"] for r in records if r["strategy"] == "rebound10"),
        "rules": {"regime": "off-GSB", "window": WINDOW, "lag": LAG,
                  "top_k": TOP_K, "top_n": TOP_N, "horizon": HORIZON, "cost": COST},
        "directions": list(DIRECTIONS),
        "scores": list(SCORES),
        "results": res,
        "ranked": evaluation["ranked"],
    }
    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, default=str)
    with open(REPORT_MD, "w", encoding="utf-8") as handle:
        handle.write(markdown(payload))

    print(f"{'definition':38s} {'dev':>8s} {'val':>8s} {'hold':>8s} {'pooled':>8s} {'t':>6s} {'IC':>7s} {'DV%':>6s} {'beta':>6s}")
    for name in evaluation["ranked"][:40]:
        row = res[name]
        s = row["summary"]["splits"]
        print(f"{name:38s} {_fmt((s.get('development') or {}).get('mean_net_excess_ew_pct')):>8s} "
              f"{_fmt((s.get('validation') or {}).get('mean_net_excess_ew_pct')):>8s} "
              f"{_fmt((s.get('holdout') or {}).get('mean_net_excess_ew_pct')):>8s} "
              f"{_fmt(row['summary']['pooled'].get('mean_net_excess_ew_pct')):>8s} "
              f"{_fmt(row['summary']['pooled'].get('t_nonoverlap')):>6s} "
              f"{_fmt(row['ic_mean']):>7s} {_fmt(row['avg_dv_pct']):>6s} {_fmt(row['avg_beta']):>6s}")


if __name__ == "__main__":
    main()
