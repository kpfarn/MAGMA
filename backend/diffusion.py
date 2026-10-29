"""Diffusion head: directed return cascade across 20 shock scenarios.

This is a **beta graph proxy**, not a calibrated return forecast. It asks a
simple question: when the market experiences large cross-sectional return
shocks, how do those moves cascade from leaders to followers over the directed
lead-lag graph, and which stocks come out with the most consistent diffused
return distribution?

Method:
    1. Build the trailing 126-day directed lead-lag graph.
    2. Take the 20 largest cross-sectional shock days (by L2 return norm) in
       that window as empirical shock scenarios.
    3. Propagate each scenario's return vector across the reverse lead-lag
       graph (leader -> follower) for ``max_lag`` hops with geometric decay,
       blending the direct shock and the multi-hop network cascade.
    4. Summarize each stock's 20-scenario return distribution (mean, volatility,
       10th/90th percentiles, positive hit rate, signal-to-noise) into a
       diffusion confidence score in [0, 1].

Run from backend/:

    ../venv/bin/python diffusion.py
    ../venv/bin/python diffusion.py --min-t 2.5 --scenarios 20 --top 10

Writes data/demo/diffusion.json and data/demo/diffusion.md.
"""

import argparse
import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

try:  # flat imports when run from inside backend/
    from formulas import log_returns, pagerank
    from pagerank import build_graph
except ImportError:  # package import: python -m backend.diffusion
    from .formulas import log_returns, pagerank
    from .pagerank import build_graph

DEMO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "demo")
CLOSES = os.path.join(DEMO, "closes100.csv")
REPORT_JSON = os.path.join(DEMO, "diffusion.json")
REPORT_MD = os.path.join(DEMO, "diffusion.md")


def select_shock_scenarios(returns: pd.DataFrame, scenarios: int = 20) -> pd.DataFrame:
    """Pick the largest cross-sectional return shock days in the window."""
    count = min(max(scenarios, 2), len(returns))
    norms = np.linalg.norm(returns.values, axis=1)
    chosen = returns.index[np.argsort(norms)[-count:]].sort_values()
    return returns.loc[chosen]


def diffuse_scenarios(
    adjacency: np.ndarray,
    scenario_returns: np.ndarray,
    steps: int = 3,
    decay: float = 0.5,
    alpha: float = 0.65,
) -> tuple[np.ndarray, np.ndarray]:
    """Propagate scenario return vectors from leaders to followers.

    The graph convention is A[follower, leader] = lead strength. Multiplying a
    scenario return vector on the right by A.T pushes each leader's move into
    its followers; higher powers of A.T propagate the move across multi-hop
    chains up to ``steps`` lags.
    """
    n = adjacency.shape[0]
    cascade = np.zeros_like(scenario_returns, dtype=float)
    operator = np.eye(n)
    reverse = adjacency.T  # leader -> follower
    for hop in range(1, max(steps, 1) + 1):
        operator = operator @ reverse
        cascade += (decay ** (hop - 1)) * (scenario_returns @ operator)

    diffused = (1.0 - alpha) * scenario_returns + alpha * cascade
    return diffused, cascade


def summarize_distribution(
    scenario_returns: np.ndarray,
    diffused: np.ndarray,
    cascade: np.ndarray,
) -> dict[str, np.ndarray]:
    """Distribution statistics and [0, 1] confidence score for every stock."""
    mean_return = diffused.mean(axis=0)
    std_return = diffused.std(axis=0, ddof=1)
    direct_mean = scenario_returns.mean(axis=0)
    direct_std = scenario_returns.std(axis=0, ddof=1)
    cascade_mean = cascade.mean(axis=0)
    p10 = np.percentile(diffused, 10, axis=0)
    p90 = np.percentile(diffused, 90, axis=0)
    positive_rate = (diffused > 0).mean(axis=0)

    snr = np.divide(
        mean_return,
        std_return,
        out=np.zeros_like(mean_return),
        where=std_return > 0,
    )
    direct_snr = np.divide(
        direct_mean,
        direct_std,
        out=np.zeros_like(direct_mean),
        where=direct_std > 0,
    )

    snr_span = float(snr.max() - snr.min())
    snr_norm = (snr - snr.min()) / snr_span if snr_span > 0 else np.full_like(snr, 0.5)
    raw_confidence = 0.6 * snr_norm + 0.4 * positive_rate
    conf_span = float(raw_confidence.max() - raw_confidence.min())
    confidence = (
        (raw_confidence - raw_confidence.min()) / conf_span
        if conf_span > 0
        else np.full_like(raw_confidence, 0.5)
    )
    return {
        "mean_return": mean_return,
        "std_return": std_return,
        "direct_return": direct_mean,
        "cascade_return": cascade_mean,
        "p10": p10,
        "p90": p90,
        "positive_rate": positive_rate,
        "snr": snr,
        "direct_snr": direct_snr,
        "confidence": confidence,
    }


def build_report(
    names: list[str],
    stats: dict[str, np.ndarray],
    pagerank_scores: np.ndarray,
    scenario_frame: pd.DataFrame,
    top: int,
) -> dict:
    """Package per-stock diffusion confidence and scenario metadata."""
    pr_span = float(pagerank_scores.max() - pagerank_scores.min())
    pr_norm = (
        (pagerank_scores - pagerank_scores.min()) / pr_span
        if pr_span > 0
        else np.zeros_like(pagerank_scores)
    )
    pr_rank = pd.Series(pr_norm, index=names).rank(ascending=False, method="min")

    scores = []
    for index, ticker in enumerate(names):
        scores.append({
            "ticker": ticker,
            "confidence": round(float(stats["confidence"][index]), 4),
            "mean_return": round(float(stats["mean_return"][index]), 6),
            "std_return": round(float(stats["std_return"][index]), 6),
            "direct_return": round(float(stats["direct_return"][index]), 6),
            "cascade_return": round(float(stats["cascade_return"][index]), 6),
            "p10": round(float(stats["p10"][index]), 6),
            "p90": round(float(stats["p90"][index]), 6),
            "positive_rate": round(float(stats["positive_rate"][index]), 4),
            "snr": round(float(stats["snr"][index]), 4),
            "pagerank": round(float(pr_norm[index]), 4),
            "pagerank_rank": int(pr_rank[ticker]),
        })

    scores.sort(key=lambda row: (-row["confidence"], -row["snr"], -row["mean_return"]))
    for rank, row in enumerate(scores, 1):
        row["rank"] = rank

    lowest = sorted(scores, key=lambda row: (row["confidence"], row["snr"], row["mean_return"]))
    for rank, row in enumerate(lowest, 1):
        row["low_rank"] = rank

    scenario_rows = []
    market = scenario_frame.mean(axis=1)
    norms = np.linalg.norm(scenario_frame.values, axis=1)
    for index, date in enumerate(scenario_frame.index):
        row_values = scenario_frame.iloc[index]
        leader_ticker = str(row_values.abs().idxmax())
        scenario_rows.append({
            "date": date.date().isoformat(),
            "market_return": round(float(market.iloc[index]), 6),
            "shock_norm": round(float(norms[index]), 4),
            "largest_mover": leader_ticker,
            "largest_move": round(float(row_values[leader_ticker]), 6),
        })

    return {
        "scores": scores,
        "highest_confidence": scores[:top],
        "lowest_confidence": lowest[:top],
        "shock_scenarios": scenario_rows,
    }


def markdown_report(payload: dict) -> str:
    lines = [
        f"# Graph diffusion (beta) — {payload['as_of']}",
        "",
        f"Universe: **{payload['universe']} names**; graph window "
        f"{payload['window']}d, `min_t={payload['min_t']}`, "
        f"{payload['graph_edges']} directed edges.  ",
        f"Scenarios: **{payload['scenarios']} largest cross-sectional shock days** "
        f"in the trailing window, propagated {payload['max_lag']} hops (`decay={payload['decay']}`, "
        f"`alpha={payload['alpha']}`).  ",
        f"Direct/diffused SNR correlation: **{payload['direct_confidence_corr']:+.2f}** "
        "(the directed cascade shifts rankings beyond raw shock returns).",
        "",
        "## Highest diffusion confidence",
        "",
        "| Rank | Ticker | Confidence | Mean diffused | Cascade impulse | Positive scenarios | SNR |",
        "|---:|---|---:|---:|---:|---:|---:|",
    ]
    for row in payload["highest_confidence"]:
        lines.append(
            f"| {row['rank']} | {row['ticker']} | {row['confidence']:.2f} | "
            f"{row['mean_return']:+.2%} | {row['cascade_return']:+.2%} | "
            f"{row['positive_rate']:.0%} | {row['snr']:+.2f} |"
        )
    lines.extend([
        "",
        "## Lowest diffusion confidence",
        "",
        "| Low rank | Ticker | Confidence | Mean diffused | Cascade impulse | Positive scenarios | SNR |",
        "|---:|---|---:|---:|---:|---:|---:|",
    ])
    for row in payload["lowest_confidence"]:
        lines.append(
            f"| {row['low_rank']} | {row['ticker']} | {row['confidence']:.2f} | "
            f"{row['mean_return']:+.2%} | {row['cascade_return']:+.2%} | "
            f"{row['positive_rate']:.0%} | {row['snr']:+.2f} |"
        )
    lines.extend([
        "",
        "## Caveat",
        "",
        payload["caveat"],
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--window", type=int, default=126)
    parser.add_argument("--max-lag", type=int, default=3)
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--margin", type=float, default=0.05)
    parser.add_argument("--min-t", type=float, default=2.5)
    parser.add_argument("--scenarios", type=int, default=20)
    parser.add_argument("--decay", type=float, default=0.5)
    parser.add_argument("--alpha", type=float, default=0.65)
    parser.add_argument("--top", type=int, default=10)
    args = parser.parse_args()

    closes = pd.read_csv(CLOSES, index_col=0, parse_dates=True)
    returns = pd.DataFrame(
        {ticker: log_returns(closes[ticker]) for ticker in closes.columns}
    ).dropna()
    window_returns = returns.iloc[-args.window:].dropna()

    adjacency, names = build_graph(
        window_returns,
        window=args.window,
        max_lag=args.max_lag,
        top_k=args.top_k,
        margin=args.margin,
        min_t=args.min_t,
    )
    window_returns = window_returns[names]
    scenario_frame = select_shock_scenarios(window_returns, scenarios=args.scenarios)
    diffused, cascade = diffuse_scenarios(
        adjacency,
        scenario_frame.values,
        steps=args.max_lag,
        decay=args.decay,
        alpha=args.alpha,
    )
    stats = summarize_distribution(scenario_frame.values, diffused, cascade)
    pagerank_scores = pagerank(adjacency)
    report = build_report(
        names, stats, pagerank_scores, scenario_frame, args.top
    )

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "as_of": window_returns.index[-1].date().isoformat(),
        "universe": len(names),
        "window": args.window,
        "max_lag": args.max_lag,
        "top_k": args.top_k,
        "margin": args.margin,
        "min_t": args.min_t,
        "scenarios": len(scenario_frame),
        "decay": args.decay,
        "alpha": args.alpha,
        "graph_edges": int((adjacency > 0).sum()),
        "direct_confidence_corr": round(
            float(np.corrcoef(stats["direct_snr"], stats["confidence"])[0, 1]), 4
        ),
        "mean_positive_rate": round(float(stats["positive_rate"].mean()), 4),
        "method": (
            "20 empirical shock scenarios -> multi-hop directed diffusion on "
            "the reverse lead-lag graph -> scenario return distribution -> "
            "confidence score."
        ),
        "caveat": (
            "Graph proxy, not a calibrated return distribution. Shock "
            "scenarios are historical high-dispersion days from the trailing "
            "window, and propagation is linear over correlational lead-lag "
            "edges. Treat the confidence score as a research ranking, not a "
            "buy list."
        ),
        **report,
    }

    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2)
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown_report(payload))

    print(
        f"window {payload['as_of']} · {payload['universe']} names · "
        f"{payload['graph_edges']} edges · {payload['scenarios']} scenarios · "
        f"corr {payload['direct_confidence_corr']:+.2f}"
    )
    print(f"wrote {os.path.abspath(REPORT_JSON)}")
    print(f"wrote {os.path.abspath(REPORT_MD)}")
    print("\nhighest confidence:")
    for row in payload["highest_confidence"]:
        print(
            f"  {row['rank']:>2} {row['ticker']:<6} conf {row['confidence']:.2f}  "
            f"mean {row['mean_return']:+.2%}  cascade {row['cascade_return']:+.2%}  "
            f"pos {row['positive_rate']:.0%}"
        )
    print("\nlowest confidence:")
    for row in payload["lowest_confidence"]:
        print(
            f"  {row['low_rank']:>2} {row['ticker']:<6} conf {row['confidence']:.2f}  "
            f"mean {row['mean_return']:+.2%}  cascade {row['cascade_return']:+.2%}  "
            f"pos {row['positive_rate']:.0%}"
        )


if __name__ == "__main__":
    main()
