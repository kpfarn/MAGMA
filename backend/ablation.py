"""Graph-feature ablation on the packaged 100-name demo.

Three models on identical walk-forward folds:

    baseline        classic factors only
    graph_augmented classic factors + monthly lead-lag graph features
    graph_only      graph features only

Each is scored with the existing LambdaRank harness and traded long-only:
top 20 equal-weight, monthly rebalance, 5 bps turnover cost. The benchmark is
the point-in-time equal-weight index on the same 100 names.

This is a first pass on the current 100-name liquidity snapshot. Membership is
point-in-time, but the choice of the 100 names is not. Treat the result as a
screen, not a validated product.

Run from backend/:

    ../venv/bin/python ablation.py
    ../venv/bin/python ablation.py --min-t 2.5 --top 20 --every 21
"""

import argparse
import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

try:  # flat imports when run from inside backend/
    from backtest import information_coefficient
    from formulas import pagerank
    from pagerank import build_graph
    from ranker import build, walk_forward
    from recommend import equal_weight, monthly_hit_rate, simulate_long, summary
except ImportError:  # package import: python -m backend.ablation
    from .backtest import information_coefficient
    from .formulas import pagerank
    from .pagerank import build_graph
    from .ranker import build, walk_forward
    from .recommend import equal_weight, monthly_hit_rate, simulate_long, summary

DEMO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "demo")
PANEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "panel")
REPORT_JSON = os.path.join(DEMO, "ablation.json")
REPORT_MD = os.path.join(DEMO, "ablation.md")

GRAPH_FEATURES = [
    "graph_pagerank",
    "graph_pagerank_rank",
    "graph_lead",
    "graph_follow",
    "graph_net",
    "graph_in_degree",
    "graph_out_degree",
]


def load_demo() -> tuple:
    """100-name closes plus point-in-time membership for those names."""
    closes = pd.read_csv(os.path.join(DEMO, "closes100.csv"), index_col=0, parse_dates=True)
    members = pd.read_csv(os.path.join(PANEL, "members.csv"), index_col=0, parse_dates=True)
    members = members.reindex(closes.index).ffill().fillna(False).astype(bool)
    members = members.reindex(columns=closes.columns, fill_value=False)
    return closes, members


def graph_panel(closes, members, window=126, max_lag=3, top_k=3,
                margin=0.05, min_t=2.5, every=21) -> pd.DataFrame:
    """Monthly graph features, forward-filled to daily, masked to members."""
    returns = np.log(closes / closes.shift(1))
    dates = closes.index[window::every]
    rows = {}
    for n, date in enumerate(dates, 1):
        active = members.loc[date]
        names = active[active].index.tolist()
        if len(names) < 10:
            continue
        R = returns.loc[:date, names].iloc[-window:].dropna()
        if len(R) < window:
            continue
        A, graph_names = build_graph(
            R, window=window, max_lag=max_lag, top_k=top_k,
            margin=margin, min_t=min_t,
        )
        scores = pagerank(A)
        lead = A.sum(axis=0)
        follow = A.sum(axis=1)
        frame = pd.DataFrame(
            {
                "graph_pagerank": scores,
                "graph_pagerank_rank": pd.Series(scores, index=graph_names).rank(pct=True),
                "graph_lead": lead,
                "graph_follow": follow,
                "graph_net": lead - follow,
                "graph_in_degree": (A > 0).sum(axis=0),
                "graph_out_degree": (A > 0).sum(axis=1),
            },
            index=graph_names,
        )
        rows[date] = frame
        if n % 10 == 0:
            print(f"  graph date {n}/{len(dates)} ({date.date()})", flush=True)

    if not rows:
        raise SystemExit("no graph dates produced")

    features = {}
    for name in GRAPH_FEATURES:
        wide = pd.DataFrame({date: frame[name] for date, frame in rows.items()}).T
        wide = wide.reindex(closes.index).ffill()
        features[name] = wide.stack()

    full = pd.MultiIndex.from_product(
        [closes.index, closes.columns], names=["date", "ticker"]
    )
    graph = pd.DataFrame(features).reindex(full)
    mask = members.stack()
    mask.index.names = ["date", "ticker"]
    return graph.where(mask.reindex(graph.index))


def evaluate(name, scores, closes, members, common, benchmark, forward, top, every, cost):
    """Metrics for one score frame on a fixed common date range."""
    returns, weights, turnover = simulate_long(
        closes, scores, members, top=top, every=every, cost=cost
    )
    returns = returns.loc[common]
    weights = weights.loc[common]
    turnover = turnover.loc[common]
    strategy = summary(name, returns, weights, turnover)
    ic = information_coefficient(
        scores.loc[common], forward.loc[common], members.loc[common]
    )
    return {
        "strategy": strategy,
        "excess_ann": round(float(strategy["ann"] - benchmark["ann"]), 6),
        "hit_rate": round(monthly_hit_rate(returns, benchmark["returns"]), 6),
        "ic_mean": round(float(ic["mean"]), 6),
        "ic_median": round(float(ic["median"]), 6),
    }


def markdown_report(payload: dict) -> str:
    lines = [
        f"# Graph-feature ablation — {payload['as_of']}",
        "",
        f"Universe: **{payload['universe']} names** (current liquidity snapshot; "
        f"{payload['members_at_as_of']} members at as-of).  ",
        f"Graph: trailing {payload['window']}d, monthly, `min_t={payload['min_t']}`, "
        f"`top_k={payload['top_k']}`, `margin={payload['margin']}`.  ",
        f"Trade: top {payload['top_n']} equal-weight, rebalance every "
        f"{payload['rebalance_days']} days, {payload['cost_bps']} bps cost.  ",
        f"Window: {payload['start']} → {payload['end']}.",
        "",
        "## Long-only result",
        "",
        "| Model | Ann | Vol | Sharpe | Max DD | Excess vs EW | IC |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for key in ("baseline", "graph_augmented", "graph_only"):
        model = payload["models"][key]
        s = model["strategy"]
        lines.append(
            f"| {s['name']} | {s['ann']:.2%} | {s['vol']:.2%} | {s['sharpe']:.2f} | "
            f"{s['maxdd']:.2%} | {model['excess_ann']:+.2%} | {model['ic_mean']:+.4f} |"
        )
    b = payload["benchmark"]
    lines.extend([
        f"| {b['name']} | {b['ann']:.2%} | {b['vol']:.2%} | {b['sharpe']:.2f} | "
        f"{b['maxdd']:.2%} | — | — |",
        "",
        "## Caveat",
        "",
        payload["caveat"],
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top", type=int, default=20)
    parser.add_argument("--every", type=int, default=21)
    parser.add_argument("--cost", type=float, default=5e-4)
    parser.add_argument("--window", type=int, default=126)
    parser.add_argument("--max-lag", type=int, default=3)
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--margin", type=float, default=0.05)
    parser.add_argument("--min-t", type=float, default=2.5)
    parser.add_argument("--min-train", type=int, default=2000,
                        help="minimum training rows per fold (default 2000 for 100 names)")
    parser.add_argument("--refresh-graph", action="store_true",
                        help="rebuild the monthly graph-feature cache")
    args = parser.parse_args()

    closes, members = load_demo()
    print(f"universe {len(closes.columns)} names, {closes.index[0].date()} -> "
          f"{closes.index[-1].date()}", flush=True)

    expected = len(closes) * len(closes.columns)
    graph_cache = os.path.join(
        DEMO,
        f"graph_features_{args.window}_{args.max_lag}_{args.top_k}_"
        f"{args.margin}_{args.min_t}_{args.every}.csv",
    )
    if os.path.exists(graph_cache) and not args.refresh_graph:
        graph = pd.read_csv(graph_cache, index_col=[0, 1])
        graph.index = pd.MultiIndex.from_arrays(
            [pd.to_datetime(graph.index.get_level_values(0)), graph.index.get_level_values(1)],
            names=["date", "ticker"],
        )
        if graph.shape != (expected, len(GRAPH_FEATURES)) or list(graph.columns) != GRAPH_FEATURES:
            print("graph cache does not match the current universe; rebuilding", flush=True)
            graph = graph_panel(
                closes, members, window=args.window, max_lag=args.max_lag,
                top_k=args.top_k, margin=args.margin, min_t=args.min_t, every=args.every,
            )
            graph.to_csv(graph_cache)
        else:
            print(f"loaded graph cache: {graph.shape}", flush=True)
    else:
        print("building monthly graph features...", flush=True)
        graph = graph_panel(
            closes, members, window=args.window, max_lag=args.max_lag,
            top_k=args.top_k, margin=args.margin, min_t=args.min_t, every=args.every,
        )
        graph.to_csv(graph_cache)
    first = graph.dropna(how="all").index.get_level_values("date").min()
    print(f"first graph date: {first.date()}", flush=True)

    X, y = build(closes, members, horizon=21)
    keep = X.index.get_level_values("date") >= first
    X = X[keep]
    y = y[keep]
    graph = graph.reindex(X.index)

    print("fitting baseline...", flush=True)
    scores_baseline = walk_forward(X, y, every=args.every, min_train=args.min_train)
    print("fitting graph-augmented...", flush=True)
    scores_aug = walk_forward(
        pd.concat([X, graph], axis=1), y, every=args.every, min_train=args.min_train
    )
    print("fitting graph-only...", flush=True)
    scores_only = walk_forward(graph, y, every=args.every, min_train=args.min_train)

    models = {
        "baseline": scores_baseline,
        "graph_augmented": scores_aug,
        "graph_only": scores_only,
    }
    raw = {}
    common = None
    for key, scores in models.items():
        returns, weights, turnover = simulate_long(
            closes, scores, members, top=args.top, every=args.every, cost=args.cost
        )
        raw[key] = (returns, weights, turnover)
        dates = returns.dropna().index
        common = dates if common is None else common.intersection(dates)

    benchmark = equal_weight(closes, members)
    common = common.intersection(benchmark.dropna().index).sort_values()
    benchmark_returns = benchmark.loc[common]
    benchmark_summary = summary("Equal-weight index", benchmark_returns)
    benchmark_summary["returns"] = benchmark_returns

    forward = closes.shift(-21) / closes - 1
    results = {}
    for key, scores in models.items():
        returns, weights, turnover = raw[key]
        results[key] = evaluate(
            key, scores, closes, members, common, benchmark_summary,
            forward, args.top, args.every, args.cost,
        )
        # Replace the generic model id with a readable label.
        results[key]["strategy"]["name"] = {
            "baseline": "Baseline (classic)",
            "graph_augmented": "Classic + graph",
            "graph_only": "Graph only",
        }[key]

    latest = scores_aug.dropna(how="all").iloc[-1]
    latest = latest.where(members.loc[latest.name]).dropna().sort_values(ascending=False)
    latest_scores = {
        ticker: round(float(score), 6) for ticker, score in latest.items()
    }
    latest_candidates = [
        {"rank": index, "ticker": ticker, "score": round(float(score), 6)}
        for index, (ticker, score) in enumerate(latest.items(), 1)
    ]

    benchmark_summary.pop("returns")
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "as_of": common[-1].date().isoformat(),
        "start": common[0].date().isoformat(),
        "end": common[-1].date().isoformat(),
        "universe": int(len(closes.columns)),
        "members_at_as_of": int(members.loc[common[-1]].sum()),
        "window": args.window,
        "max_lag": args.max_lag,
        "top_k": args.top_k,
        "margin": args.margin,
        "min_t": args.min_t,
        "top_n": args.top,
        "rebalance_days": args.every,
        "cost_bps": round(args.cost * 1e4, 2),
        "benchmark": benchmark_summary,
        "models": results,
        "latest": {
            "as_of": latest.name.date().isoformat(),
            "model": "Classic + graph",
            "scores": latest_scores,
            "candidates": latest_candidates[:20],
        },
        "caveat": (
            "First pass on the current 100-name liquidity snapshot with "
            "point-in-time membership. The selection of the 100 names is not "
            "point-in-time, the sample starts in 2021, and the graph features "
            "are monthly. This is a screen, not investment advice."
        ),
    }

    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2)
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown_report(payload))

    print(f"\nwindow {payload['start']} -> {payload['end']}")
    for key in ("baseline", "graph_augmented", "graph_only"):
        model = results[key]
        s = model["strategy"]
        print(f"  {s['name']:<20} ann {s['ann']:>7.2%}  sharpe {s['sharpe']:>5.2f}  "
              f"maxDD {s['maxdd']:>7.2%}  excess {model['excess_ann']:+.2%}  "
              f"IC {model['ic_mean']:+.4f}")
    b = benchmark_summary
    print(f"  {b['name']:<20} ann {b['ann']:>7.2%}  sharpe {b['sharpe']:>5.2f}  "
          f"maxDD {b['maxdd']:>7.2%}")
    print(f"\nwrote {os.path.abspath(REPORT_JSON)}")
    print(f"wrote {os.path.abspath(REPORT_MD)}")


if __name__ == "__main__":
    main()
