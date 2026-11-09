"""Causal resilience head: market-shock exposure on the lead-lag graph.

This is a **beta graph proxy**, not a causal estimate. It asks a simple
question: if the market gets hit, which stocks absorb the shock directly and
through their lead-lag neighbours?

Method:
    1. Build the usual trailing 126-day directed lead-lag graph.
    2. Weight a synthetic market-shock node by each stock's positive beta.
    3. Run personalized PageRank from that market node on the reverse graph
       (leader -> follower), so the mass that reaches a stock is its shock
       exposure.
    4. Rank stocks by exposure; low exposure = resilient.

The lead-lag graph is correlational, so this is a research screen, not
identified causal effect. It is intentionally kept separate from the
classic+graph ranker.

Run from backend/:

    ../venv/bin/python resilience.py
    ../venv/bin/python resilience.py --min-t 2.5 --top 10

Writes data/demo/resilience.json and data/demo/resilience.md.
"""

import argparse
import json
import os
from datetime import datetime, timezone

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import numpy as np
import pandas as pd

try:  # flat imports when run from inside backend/
    from formulas import log_returns, pagerank
    from pagerank import build_graph
except ImportError:  # package import: python -m backend.resilience
    from .formulas import log_returns, pagerank
    from .pagerank import build_graph

DEMO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "demo")
CLOSES = os.path.join(DEMO, "closes100.csv")
REPORT_JSON = os.path.join(DEMO, "resilience.json")
REPORT_MD = os.path.join(DEMO, "resilience.md")


def market_beta(returns: pd.DataFrame) -> pd.Series:
    """Beta to the equal-weight market return over the same window."""
    market = returns.mean(axis=1)
    market_var = float(market.var())
    if market_var <= 0 or len(returns) < 2:
        return pd.Series(0.0, index=returns.columns)
    values = returns.to_numpy(dtype=float)
    if np.isfinite(values).all():
        centered = values - values.mean(axis=0, keepdims=True)
        m_centered = (market.to_numpy(dtype=float) - float(market.mean()))[:, None]
        cov = (centered * m_centered).sum(axis=0) / (len(returns) - 1)
        return pd.Series(cov / market_var, index=returns.columns)
    return returns.apply(lambda series: series.cov(market) / market_var)


def market_shock_exposure(
    adjacency: np.ndarray,
    betas: np.ndarray,
    damping: float = 0.85,
    baseline_seed: float = 0.05,
    max_iter: int = 1000,
    tol: float = 1e-13,
) -> np.ndarray:
    """Personalized PageRank from a beta-weighted market-shock seed.

    The graph convention is A[follower, leader] = lead strength. For a shock,
    we walk the reverse direction (leader -> follower), so mass flows from the
    market-sensitive names to the stocks that follow them.
    """
    n = len(betas)
    seed = np.maximum(betas, 0.0) + baseline_seed
    total = seed.sum()
    if total <= 0:
        seed = np.ones(n) / n
    else:
        seed = seed / total

    # Node 0 is the synthetic market-shock node; nodes 1..n are stocks.
    transition = np.zeros((n + 1, n + 1))
    transition[0, 1:] = seed

    reverse = adjacency.T  # leader -> follower
    row_sums = reverse.sum(axis=1)
    for i in range(n):
        if row_sums[i] > 0:
            transition[i + 1, 1:] = reverse[i] / row_sums[i]

    row_sums = transition.sum(axis=1)
    walk = np.zeros_like(transition)
    np.divide(
        transition,
        row_sums[:, None],
        out=walk,
        where=row_sums[:, None] != 0,
    )
    walk[row_sums == 0] = 1.0 / (n + 1)

    teleport = np.zeros(n + 1)
    teleport[0] = 1.0
    rank = np.ones(n + 1) / (n + 1)
    for _ in range(max_iter):
        updated = (1.0 - damping) * teleport + damping * (walk.T @ rank)
        if np.abs(updated - rank).sum() < tol:
            rank = updated
            break
        rank = updated

    exposure = rank[1:]
    return exposure / exposure.sum()


def build_report(
    adjacency: np.ndarray,
    names: list,
    betas: pd.Series,
    exposure: np.ndarray,
    pagerank_scores: np.ndarray,
    top: int,
) -> dict:
    """Package scores and the two ends of the resilience ranking."""
    span = float(exposure.max() - exposure.min())
    resilience = 1.0 - (exposure - exposure.min()) / span if span > 0 else np.ones_like(exposure)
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
            "beta": round(float(betas[ticker]), 4),
            "exposure": round(float(exposure[index]), 6),
            "resilience": round(float(resilience[index]), 4),
            "pagerank": round(float(pr_norm[index]), 4),
            "pagerank_rank": int(pr_rank[ticker]),
        })

    # Tie-break equal exposure by beta: lower beta is more resilient.
    scores.sort(key=lambda row: (row["exposure"], row["beta"]))
    for rank, row in enumerate(scores, 1):
        row["rank"] = rank

    fragile = sorted(scores, key=lambda row: (-row["exposure"], -row["beta"]))
    for rank, row in enumerate(fragile, 1):
        row["fragile_rank"] = rank

    return {
        "scores": scores,
        "most_resilient": scores[:top],
        "most_fragile": fragile[:top],
    }


def markdown_report(payload: dict) -> str:
    lines = [
        f"# Causal resilience (beta) — {payload['as_of']}",
        "",
        f"Universe: **{payload['universe']} names**; graph window "
        f"{payload['window']}d, `min_t={payload['min_t']}`, "
        f"{payload['graph_edges']} directed edges.<br>",
        "Method: beta-weighted market-shock seed → personalized PageRank on the "
        "reverse lead-lag graph → shock exposure. Lower exposure = more resilient.<br>",
        f"Beta/exposure correlation: **{payload['beta_exposure_corr']:+.2f}** "
        "(the graph adds information beyond beta).",
        "",
        "## Most resilient",
        "",
        "| Rank | Ticker | Beta | Shock exposure | Resilience |",
        "|---:|---|---:|---:|---:|",
    ]
    for row in payload["most_resilient"]:
        lines.append(
            f"| {row['rank']} | {row['ticker']} | {row['beta']:+.2f} | "
            f"{row['exposure']:.2%} | {row['resilience']:.2f} |"
        )
    lines.extend([
        "",
        "## Most fragile",
        "",
        "| Fragile rank | Ticker | Beta | Shock exposure | Resilience |",
        "|---:|---|---:|---:|---:|",
    ])
    for row in payload["most_fragile"]:
        lines.append(
            f"| {row['fragile_rank']} | {row['ticker']} | {row['beta']:+.2f} | "
            f"{row['exposure']:.2%} | {row['resilience']:.2f} |"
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
    parser.add_argument("--damping", type=float, default=0.85)
    parser.add_argument("--baseline-seed", type=float, default=0.05)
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
    betas = market_beta(window_returns)
    exposure = market_shock_exposure(
        adjacency,
        betas.values,
        damping=args.damping,
        baseline_seed=args.baseline_seed,
    )
    pagerank_scores = pagerank(adjacency)
    report = build_report(
        adjacency, names, betas, exposure, pagerank_scores, args.top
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
        "damping": args.damping,
        "baseline_seed": args.baseline_seed,
        "graph_edges": int((adjacency > 0).sum()),
        "beta_exposure_corr": round(
            float(np.corrcoef(betas.values, exposure)[0, 1]), 4
        ),
        "method": (
            "Beta-weighted market-shock seed → personalized PageRank on the "
            "reverse lead-lag graph → shock exposure. Lower exposure is more "
            "resilient."
        ),
        "caveat": (
            "Graph proxy, not causal identification. The lead-lag graph is "
            "correlational, the shock seed is a beta approximation, and there "
            "is no DAG/do-calculus here. This is a research ranking, not a "
            "buy list or a validated strategy."
        ),
        **report,
    }

    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2)
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown_report(payload))

    print(f"window {payload['as_of']} · {payload['universe']} names · "
          f"{payload['graph_edges']} edges · corr {payload['beta_exposure_corr']:+.2f}")
    print(f"wrote {os.path.abspath(REPORT_JSON)}")
    print(f"wrote {os.path.abspath(REPORT_MD)}")
    print("\nmost resilient:")
    for row in payload["most_resilient"]:
        print(f"  {row['rank']:>2} {row['ticker']:<6} beta {row['beta']:+.2f}  "
              f"exposure {row['exposure']:.2%}")
    print("\nmost fragile:")
    for row in payload["most_fragile"]:
        print(f"  {row['fragile_rank']:>2} {row['ticker']:<6} beta {row['beta']:+.2f}  "
              f"exposure {row['exposure']:.2%}")


if __name__ == "__main__":
    main()
