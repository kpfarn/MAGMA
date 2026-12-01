"""Config robustness for the one clean lead-lag sign.

After fixing the PageRank tie/liquidity artifact, the only definition positive
in development, validation and holdout is ``downside__peer_momentum_21``:
leader-weighted 21-session returns on a graph conditioned on leader down days.

This script tests that signal across graph windows, lags and top-k values, with
a shuffled-score placebo and own-momentum controls. It keeps the same off-GSB
weekly, top-10, 21-session, 20 bps evaluation.

Run from backend/:

    ../venv/bin/python lead_lag_peer_robust.py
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
    from head_pit_eval import corr, forward_targets, load_dollar_volume
    from panel import load_market_data
except ImportError:  # package import
    from . import buy_screener as bs
    from . import frequent_signal as fs
    from . import graph_variants as gv
    from . import lead_lag_search as lls
    from . import novel_gap_methods as ngm
    from . import timed_stock_signal as ts
    from .head_pit_eval import corr, forward_targets, load_dollar_volume
    from .panel import load_market_data

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
REPORT_JSON = os.path.join(DEMO, "lead_lag_peer_robust.json")
REPORT_MD = os.path.join(DEMO, "lead_lag_peer_robust.md")
CACHE_PATH = os.path.join(ROOT, ".local", "lead_lag_peer_robust.pkl")

PROTOCOL = "lead-lag-peer-robust-v1"
CONFIGS = (
    (63, 3, 3),
    (126, 2, 3),
    (126, 3, 3),
    (126, 5, 3),
    (126, 3, 5),
    (252, 3, 3),
)
SCORES = (
    "peer_momentum_21",
    "shuffled_peer_momentum_21",
    "own_momentum_21",
    "own_reversal_21",
    "net_lead",
    "in_strength",
    "catchup_5",
)
TOP_N = fs.TOP_N
HORIZON = fs.HORIZON
COST = fs.ROUND_TRIP_COST
STEP = fs.STEP
START = fs.START
SEED = 20261129


def _config_name(window, lag, top_k):
    return f"w{window}_l{lag}_k{top_k}"


def _scores(A, names, logret, prices, p, rng):
    base = lls.graph_scores(A, names, logret, prices, p)
    r21 = logret[names].iloc[p - 20 : p + 1].sum()
    base["own_momentum_21"] = r21
    base["own_reversal_21"] = -r21
    base["shuffled_peer_momentum_21"] = pd.Series(
        rng.permutation(base["peer_momentum_21"].to_numpy()), index=names
    )
    valid = (A.sum(axis=0) + A.sum(axis=1)) > 0
    return {
        key: score.where(valid) + pd.Series(rng.normal(0.0, 1e-6, len(score)), index=names)
        for key, score in base.items()
    }


def _record(p, date, strategy, forward_picks, ew, spy, regime, score, universe, dv_pct, beta):
    basket = float(forward_picks.mean())
    gross = basket - ew
    common = score.index.intersection(universe.index)
    ic = corr(score.loc[common].to_numpy(float), universe.loc[common].to_numpy(float)) if len(common) > 2 else np.nan
    return {
        "grid": p, "date": str(date.date()), "strategy": strategy, "fraction": 1.0,
        "basket_return": basket, "ew_return": float(ew), "spy_return": float(spy),
        "gross_excess_ew": float(gross), "excess_ew": float(gross - COST),
        "hit": float(gross > 0), "regime": regime, "ic": float(ic),
        "avg_dv_pct": float(dv_pct.reindex(forward_picks.index).mean()),
        "avg_beta": float(beta.reindex(forward_picks.index).mean()),
    }


def build_records(data, cross, timing, max_dates=None):
    prices, members = data["prices"], data["members"]
    total_returns = data["total_loss_returns"]
    logret = np.log(prices.where(prices > 0)).diff()
    dollar_volume = load_dollar_volume(prices)
    rng = np.random.default_rng(SEED)
    start_pos = max(bs.BETA_WINDOW, int(prices.index.searchsorted(pd.Timestamp(START))))
    positions = list(range(start_pos, len(prices.index), STEP))
    if max_dates is not None:
        positions = positions[:max_dates]
    records = []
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
        long_window = logret[names].iloc[p - 251 : p + 1]
        market = long_window.mean(axis=1)
        beta = long_window.apply(lambda s: s.cov(market) / market.var())
        dv = dollar_volume[names].iloc[p - 125 : p + 1].mean()
        dv_pct = dv.rank(pct=True)

        for window, lag, top_k in CONFIGS:
            panel = logret[names].iloc[p - window + 1 : p + 1]
            lead, strength = lls.lead_matrix_conditional(panel, lag, "downside")
            A = gv.sparse_graph(lead, strength, None, top_k=top_k, margin=0.05, min_t=2.5)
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
                    p, date, f"{_config_name(window, lag, top_k)}__{score_name}",
                    forward, ew_return, spy_return, regime, score, universe, dv_pct, beta,
                ))

        rebound = bs.rebound_scores(logret.iloc[p - 251 : p + 1], prices, names, p)
        rebound_picks = rebound.dropna().sort_values(ascending=False, kind="stable").head(TOP_N).index.tolist()
        if len(rebound_picks) >= 3:
            records.append(_record(p, date, "rebound10", universe.reindex(rebound_picks).dropna(),
                                   ew_return, spy_return, regime, rebound, universe, dv_pct, beta))
        pool = [name for name in names if pd.notna(rebound.get(name))]
        random_picks = list(rng.choice(pool, size=min(TOP_N, len(pool)), replace=False)) if pool else []
        if len(random_picks) >= 3:
            records.append(_record(p, date, "random10", universe.reindex(random_picks).dropna(),
                                   ew_return, spy_return, regime, pd.Series(0.0, index=names),
                                   universe, dv_pct, beta))
    return records


def _paired(records, a, b):
    rows_a = {r["date"]: r for r in records if r["strategy"] == a}
    rows_b = {r["date"]: r for r in records if r["strategy"] == b}
    common = sorted(set(rows_a) & set(rows_b))
    values = np.array([rows_a[d]["excess_ew"] - rows_b[d]["excess_ew"] for d in common])
    lo, hi = ngm._block_ci(values, np.random.default_rng(SEED + 1)) if len(values) else (np.nan, np.nan)
    return {"n": len(values), "mean_pct": round(100 * float(values.mean()), 3) if len(values) else None,
            "ci95_pct": [round(100 * lo, 3), round(100 * hi, 3)]}


def evaluate(records):
    off = [r for r in records if r["regime"] == "off"]
    strategies = sorted({r["strategy"] for r in off if r["strategy"] not in ("rebound10", "random10")})
    out = {}
    for strategy in strategies:
        rows = [r for r in off if r["strategy"] == strategy]
        summary = fs.summarize(off, strategy)
        ic = pd.Series({r["date"]: r["ic"] for r in rows if np.isfinite(r["ic"])}).sort_index()
        values = np.array([r["excess_ew"] for r in rows])
        pool = summary["pooled"]
        out[strategy] = {
            "summary": summary,
            "ic_mean": round(float(ic.mean()), 4) if len(ic) else None,
            "ic_t": round(float(ic.mean() / (ic.std(ddof=1) / np.sqrt(len(ic)))), 2) if len(ic) > 2 else None,
            "avg_dv_pct": round(float(np.mean([r["avg_dv_pct"] for r in rows])), 3),
            "avg_beta": round(float(np.mean([r["avg_beta"] for r in rows])), 3),
            "minus_random": _paired(off, strategy, "random10"),
            "pooled_50bps_pct": round(float(100 * (values.mean() - 0.003)), 3) if len(values) else None,
        }
    for benchmark in ("rebound10", "random10"):
        out[benchmark] = {"summary": fs.summarize(off, benchmark)}
    ranked = sorted(strategies, key=lambda n: out[n]["summary"]["pooled"].get("mean_net_excess_ew_pct") or -99, reverse=True)
    return {"results": out, "ranked": ranked}


def markdown(payload):
    res = payload["results"]
    lines = [
        "# Lead-lag peer-momentum robustness",
        "",
        f"Protocol `{PROTOCOL}` · generated {payload['generated_at']} · data through {payload['data_end']}.",
        "",
        "`downside` graph, off-GSB only, top-10, 21-session hold, 20 bps round trip. "
        "Ties are jittered, isolated nodes excluded. `DV%`/`beta` are basket diagnostics; "
        "`50bps` is the pooled mean after an additional 30 bps.",
        "",
        "| Definition | Dev % | Val % | Hold % | Pooled % | t | IC | IC t | 50bps % | DV% | Beta | vs random |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name in payload["ranked"]:
        row = res[name]
        s = row["summary"]
        splits = s["splits"]
        diff = row["minus_random"]
        lines.append(
            f"| `{name}` | {_fmt((splits.get('development') or {}).get('mean_net_excess_ew_pct'))} | "
            f"{_fmt((splits.get('validation') or {}).get('mean_net_excess_ew_pct'))} | "
            f"{_fmt((splits.get('holdout') or {}).get('mean_net_excess_ew_pct'))} | "
            f"{_fmt(s['pooled'].get('mean_net_excess_ew_pct'))} | {_fmt(s['pooled'].get('t_nonoverlap'))} | "
            f"{_fmt(row['ic_mean'])} | {_fmt(row['ic_t'])} | {_fmt(row['pooled_50bps_pct'])} | "
            f"{_fmt(row['avg_dv_pct'])} | {_fmt(row['avg_beta'])} | {_fmt(diff['mean_pct'])} |"
        )
    lines.extend([
        "",
        "## Benchmarks",
        "",
        f"- rebound10: {_fmt(res['rebound10']['summary']['pooled']['mean_net_excess_ew_pct'])}%.",
        f"- random10: {_fmt(res['random10']['summary']['pooled']['mean_net_excess_ew_pct'])}%.",
        "",
        "## Read",
        "",
        payload["read"],
        "",
    ])
    return "\n".join(lines)


def _fmt(value):
    return "–" if value is None else f"{value:.3f}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-dates", type=int, default=None)
    parser.add_argument("--rebuild", action="store_true")
    args = parser.parse_args()
    if os.path.exists(CACHE_PATH) and args.max_dates is None and not args.rebuild:
        with open(CACHE_PATH, "rb") as handle:
            records = pickle.load(handle)["records"]
    else:
        cross, timing = ts._timing_frame()
        data = load_market_data(include_outcomes=True)
        timing = timing.reindex(data["prices"].index).ffill()
        records = build_records(data, cross, timing, max_dates=args.max_dates)
        if args.max_dates is None:
            with open(CACHE_PATH, "wb") as handle:
                pickle.dump({"records": records}, handle)

    evaluation = evaluate(records)
    res = evaluation["results"]
    ranked = evaluation["ranked"]
    base = "w126_l3_k3__peer_momentum_21"
    base_row = res.get(base)
    survivors = [
        name for name in ranked
        if all((res[name]["summary"]["splits"].get(split) or {}).get("mean_net_excess_ew_pct", -9) > 0
               for split in ("development", "validation", "holdout"))
    ]
    placebo = [name for name in ranked if "shuffled" in name]
    read = (
        f"The base cell is {_fmt(base_row['summary']['pooled']['mean_net_excess_ew_pct'])}% pooled "
        f"(t {_fmt(base_row['summary']['pooled']['t_nonoverlap'])}, IC {_fmt(base_row['ic_mean'])}, "
        f"IC t {_fmt(base_row['ic_t'])}) with DV% {_fmt(base_row['avg_dv_pct'])} and beta "
        f"{_fmt(base_row['avg_beta'])}. {len(survivors)} of the {len(ranked)} config/score rows are "
        "positive in all three splits. The shuffled-score rows are the placebo; own-momentum rows "
        "are the non-graph control. The signal is a weak sign, not a validated gap filler."
    )
    payload = {
        "protocol": PROTOCOL,
        "generated_at": pd.Timestamp.now(tz="UTC").isoformat(),
        "data_end": max(r["date"] for r in records if r["strategy"] == "rebound10"),
        "configs": [{"window": w, "lag": l, "top_k": k} for w, l, k in CONFIGS],
        "scores": list(SCORES),
        "results": res,
        "ranked": ranked,
        "read": read,
    }
    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, default=str)
    with open(REPORT_MD, "w", encoding="utf-8") as handle:
        handle.write(markdown(payload))

    print(f"{'definition':42s} {'dev':>8s} {'val':>8s} {'hold':>8s} {'pooled':>8s} {'t':>6s} {'IC':>7s} {'ICt':>6s} {'50bp':>7s} {'DV%':>6s}")
    for name in ranked:
        row = res[name]
        s = row["summary"]["splits"]
        print(f"{name:42s} {_fmt((s.get('development') or {}).get('mean_net_excess_ew_pct')):>8s} "
              f"{_fmt((s.get('validation') or {}).get('mean_net_excess_ew_pct')):>8s} "
              f"{_fmt((s.get('holdout') or {}).get('mean_net_excess_ew_pct')):>8s} "
              f"{_fmt(row['summary']['pooled'].get('mean_net_excess_ew_pct')):>8s} "
              f"{_fmt(row['summary']['pooled'].get('t_nonoverlap')):>6s} {_fmt(row['ic_mean']):>7s} "
              f"{_fmt(row['ic_t']):>6s} {_fmt(row['pooled_50bps_pct']):>7s} {_fmt(row['avg_dv_pct']):>6s}")


if __name__ == "__main__":
    main()
