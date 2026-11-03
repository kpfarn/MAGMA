"""Long-only recommendation backtest and candidate report.

This is the first product-oriented check: take the existing walk-forward
LambdaRank scores, hold the top N names equal-weight, and compare with the
point-in-time equal-weight index. It writes a small JSON/Markdown report; it
does not claim the candidates are validated buy advice.

Run from backend/:

    ../venv/bin/python recommend.py
    ../venv/bin/python recommend.py --top 10 --every 21
    ../venv/bin/python recommend.py --refresh   # recompute the ranker scores

The first run trains the walk-forward ranker (~4 min) and caches the daily
scores in data/demo/ranker_scores.csv. Later runs reuse the cache.
"""

import argparse
import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

try:  # flat imports when run from inside backend/
    from backtest import information_coefficient, load, metrics
    from delisting import apply_drag, equal_weight as delisting_equal_weight
    from ranker import build, walk_forward
except ImportError:  # package import: python -m backend.recommend
    from .backtest import information_coefficient, load, metrics
    from .delisting import apply_drag, equal_weight as delisting_equal_weight
    from .ranker import build, walk_forward

DEMO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "demo")
SCORES = os.path.join(DEMO, "ranker_scores.csv")
REPORT_JSON = os.path.join(DEMO, "recommendations.json")
REPORT_MD = os.path.join(DEMO, "recommendations.md")


def load_scores(closes, members, refresh=False, every=21) -> pd.DataFrame:
    """Load cached walk-forward scores, or build them once."""
    if not refresh and os.path.exists(SCORES):
        scores = pd.read_csv(SCORES, index_col=0, parse_dates=True)
        if scores.shape == closes.shape and scores.columns.equals(closes.columns):
            print(f"loaded cached scores: {scores.shape}", flush=True)
            return scores

    print("building features and walk-forward scores (first run ~4 min)...", flush=True)
    X, y = build(closes, members)
    scores = walk_forward(X, y, every=every)
    os.makedirs(DEMO, exist_ok=True)
    scores.to_csv(SCORES)
    print(f"wrote {os.path.abspath(SCORES)}", flush=True)
    return scores


def target_weights(scores, members, top=20) -> pd.DataFrame:
    """Equal-weight the top-N names by score, using members only."""
    usable = scores.where(members)
    ranks = usable.rank(axis=1, ascending=False)
    selected = (ranks <= top).astype(float)
    total = selected.sum(axis=1).replace(0, np.nan)
    return selected.div(total, axis=0).fillna(0.0)


def hold(weights, every=21) -> pd.DataFrame:
    """Keep weights steady between monthly rebalances."""
    step = weights.index[::every]
    return weights.reindex(step).reindex(weights.index).ffill()


def simulate_long(closes, scores, members, top=20, every=21, cost=5e-4):
    """Daily long-only returns net of turnover cost, plus weights and turnover."""
    active = scores.dropna(how="all").index
    if active.empty:
        raise SystemExit("no walk-forward scores available")
    start = active[0]
    scores = scores.loc[start:]
    members = members.loc[scores.index]
    weights = hold(target_weights(scores, members, top), every)
    daily = closes.pct_change().loc[scores.index]
    gross = (weights.shift(1) * daily).sum(axis=1)
    turnover = weights.diff().abs().sum(axis=1)
    returns = gross - turnover * cost
    return returns, weights, turnover


def equal_weight(closes, members) -> pd.Series:
    """Point-in-time equal-weight index return."""
    daily = closes.pct_change()
    held = members.shift(1).astype(float)
    return (held * daily).sum(axis=1) / held.sum(axis=1)


def summary(name: str, returns: pd.Series, weights=None, turnover=None) -> dict:
    m = metrics(returns)
    out = {
        "name": name,
        "start": returns.index[0].date().isoformat(),
        "end": returns.index[-1].date().isoformat(),
        **{key: round(float(value), 6) for key, value in m.items()},
    }
    if weights is not None:
        held = (weights > 0).sum(axis=1)
        out["avg_positions"] = round(float(held[held > 0].mean()), 2)
    if turnover is not None:
        out["annual_turnover"] = round(float(turnover.mean() * 252), 4)
    return out


def monthly_hit_rate(returns: pd.Series, benchmark: pd.Series) -> float:
    """Share of calendar months the strategy beats the benchmark."""
    monthly = (1 + returns).resample("ME").prod() - 1
    bench = (1 + benchmark).resample("ME").prod() - 1
    both = pd.concat([monthly, bench], axis=1).dropna()
    if both.empty:
        return 0.0
    return float((both.iloc[:, 0] > both.iloc[:, 1]).mean())


def markdown_report(payload: dict) -> str:
    strategy = payload["backtest"]["strategy"]
    benchmark = payload["backtest"]["benchmark"]
    lines = [
        f"# Long-only candidates — {payload['as_of']}",
        "",
        f"Model: **{payload['model']}**<br>",
        f"Universe: {payload['universe']} names, {payload['members_at_as_of']} members at as-of<br>",
        f"Rule: top {payload['top_n']} equal-weight, rebalance every "
        f"{payload['rebalance_days']} trading days, {payload['cost_bps']} bps turnover cost.<br>",
        f"Backtest window: {strategy['start']} → {strategy['end']}.",
        "",
        "## Backtest",
        "",
        "| Strategy | Ann | Vol | Sharpe | Max DD |",
        "|---|---:|---:|---:|---:|",
        f"| {strategy['name']} | {strategy['ann']:.2%} | {strategy['vol']:.2%} | "
        f"{strategy['sharpe']:.2f} | {strategy['maxdd']:.2%} |",
        f"| {benchmark['name']} | {benchmark['ann']:.2%} | {benchmark['vol']:.2%} | "
        f"{benchmark['sharpe']:.2f} | {benchmark['maxdd']:.2%} |",
        "",
        f"Delisting adjustment: **{payload['delisting']['death_events']} unpriceable "
        f"index exits** are charged as total losses "
        f"(benchmark drag {payload['delisting']['drag_ann']:+.2%} annualized). "
        f"Pre-drag strategy Sharpe: "
        f"**{payload['backtest'].get('strategy_raw', {}).get('sharpe', 0):.2f}**.",
        "",
        f"Excess annual return: **{payload['backtest']['excess_ann']:+.2%}**",
        "",
        f"Monthly hit rate vs benchmark: **{payload['backtest']['hit_rate']:.1%}**",
        "",
        f"Mean IC: **{payload['backtest']['ic_mean']:+.4f}** "
        f"(median {payload['backtest']['ic_median']:+.4f})",
        "",
        f"Avg positions: **{strategy.get('avg_positions', 0):.1f}** · "
        f"annual turnover: **{strategy.get('annual_turnover', 0):.1f}x**",
        "",
        "## Candidates",
        "",
        "| # | Ticker | Score |",
        "|---:|---|---:|",
    ]
    for row in payload["candidates"]:
        lines.append(f"| {row['rank']} | {row['ticker']} | {row['score']:.4f} |")
    lines.extend([
        "",
        "## Caveat",
        "",
        "These are research candidates from a point-in-time walk-forward model, "
        "not investment advice. Scores are the latest walk-forward fold and may "
        "lag the panel end. The long-only result must beat the benchmark out of "
        "sample after costs before it is presented as a buy list.",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top", type=int, default=20, help="names to hold (default 20)")
    parser.add_argument("--every", type=int, default=21, help="rebalance days (default 21)")
    parser.add_argument("--cost", type=float, default=5e-4, help="turnover cost (default 5 bps)")
    parser.add_argument("--refresh", action="store_true", help="recompute cached ranker scores")
    args = parser.parse_args()
    if args.top < 1 or args.every < 1:
        raise SystemExit("--top and --every must be positive")

    closes, members = load()
    members = members.astype(bool)
    scores = load_scores(closes, members, refresh=args.refresh, every=args.every)

    strategy_raw, weights, turnover = simulate_long(
        closes, scores, members, top=args.top, every=args.every, cost=args.cost
    )
    benchmark, drag, delisting_info = delisting_equal_weight(closes, members)
    strategy = apply_drag(strategy_raw, drag)
    common = strategy.dropna().index.intersection(benchmark.dropna().index)
    strategy = strategy.loc[common]
    strategy_raw = strategy_raw.loc[common]
    benchmark = benchmark.loc[common]

    forward = closes.shift(-21) / closes - 1
    ic = information_coefficient(scores.loc[common], forward.loc[common], members.loc[common])
    strategy_summary = summary(f"Top {args.top} long-only", strategy, weights, turnover)
    raw_summary = summary(f"Top {args.top} long-only (pre-drag)", strategy_raw)
    benchmark_summary = summary("Equal-weight index", benchmark)
    excess_ann = strategy_summary["ann"] - benchmark_summary["ann"]

    last = scores.dropna(how="all").index[-1]
    row = scores.loc[last].where(members.loc[last]).dropna().sort_values(ascending=False)
    candidates = [
        {"rank": i, "ticker": ticker, "score": round(float(score), 6)}
        for i, (ticker, score) in enumerate(row.head(args.top).items(), 1)
    ]

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "as_of": last.date().isoformat(),
        "model": "LambdaRank walk-forward (classic factors)",
        "universe": int(len(closes.columns)),
        "members_at_as_of": int(members.loc[last].sum()),
        "top_n": args.top,
        "rebalance_days": args.every,
        "cost_bps": round(args.cost * 1e4, 2),
        "backtest": {
            "strategy": strategy_summary,
            "strategy_raw": raw_summary,
            "benchmark": benchmark_summary,
            "excess_ann": round(float(excess_ann), 6),
            "hit_rate": round(monthly_hit_rate(strategy, benchmark), 6),
            "ic_mean": round(float(ic["mean"]), 6),
            "ic_median": round(float(ic["median"]), 6),
        },
        "delisting": delisting_info,
        "candidates": candidates,
        "caveat": (
            "Research candidates from a point-in-time walk-forward model, not "
            "investment advice. Scores are the latest walk-forward fold and may "
            "lag the panel end. The benchmark and strategy include a total-loss "
            "drag for unpriceable index exits; because the strategy cannot hold "
            "those names, its excess return remains an upper bound. Validate out "
            "of sample after costs before presenting as a buy list."
        ),
    }

    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2)
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown_report(payload))

    print(f"\nlong-only backtest: {strategy_summary['start']} -> {strategy_summary['end']}")
    print(f"  {strategy_summary['name']:<22} ann {strategy_summary['ann']:>7.2%}  "
          f"sharpe {strategy_summary['sharpe']:>5.2f}  maxDD {strategy_summary['maxdd']:>7.2%}")
    print(f"  {raw_summary['name']:<22} ann {raw_summary['ann']:>7.2%}  "
          f"sharpe {raw_summary['sharpe']:>5.2f}  maxDD {raw_summary['maxdd']:>7.2%}")
    print(f"  {benchmark_summary['name']:<22} ann {benchmark_summary['ann']:>7.2%}  "
          f"sharpe {benchmark_summary['sharpe']:>5.2f}  maxDD {benchmark_summary['maxdd']:>7.2%}")
    print(f"  delisting drag {delisting_info['drag_ann']:+.2%} annualized · "
          f"{delisting_info['death_events']} total-loss exits")
    print(f"  excess ann {excess_ann:+.2%}  hit rate {payload['backtest']['hit_rate']:.1%}  "
          f"IC {payload['backtest']['ic_mean']:+.4f}")
    print(f"\ntop {args.top} as of {payload['as_of']}:")
    for row in candidates:
        print(f"  {row['rank']:>2}. {row['ticker']:<6} {row['score']:.4f}")
    print(f"\nwrote {os.path.abspath(REPORT_JSON)}")
    print(f"wrote {os.path.abspath(REPORT_MD)}")


if __name__ == "__main__":
    main()
