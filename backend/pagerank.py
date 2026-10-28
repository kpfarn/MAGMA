"""Lead-lag network scoring (see docs/pagerank.md).

build_graph turns a panel of returns into a directed graph of who-leads-whom,
then rank_tickers scores every ticker with PageRank. Convention B:
A[follower, leader] = lead strength, so a high score means many other stocks
follow this one, i.e. it is a leader.
"""

import os

import numpy as np
import pandas as pd

try:  # flat imports when run from inside backend/
    from config import TICKERS
    from formulas import log_returns, pagerank
except ImportError:  # package import: python -m backend.pagerank
    from .config import TICKERS
    from .formulas import log_returns, pagerank

DATA = os.path.join(os.path.dirname(__file__), "..", "data", "raw")


def build_graph(returns, window=126, max_lag=3, top_k=3, margin=0.05, min_t=2.5, residualize=True):
    """Weighted adjacency of the lead-lag graph plus the ticker order.

    The lagged correlation matrices are computed in one matrix product per lag
    instead of a Python loop over every pair. This is numerically equivalent to
    the old pairwise ``np.corrcoef`` loop but roughly two orders of magnitude
    faster on a 100-name panel, which makes monthly graph snapshots practical
    for the future-link head.
    """
    R = returns.iloc[-window:].dropna()
    if residualize:
        market = R.mean(axis=1)
        beta = R.apply(lambda s: s.cov(market) / market.var())
        R = R - np.outer(market.values, beta.values)
    X = R.values.astype(float)
    n = X.shape[1]
    lead = np.zeros((n, n))
    strength = np.zeros((n, n))
    for k in range(1, max_lag + 1):
        if k > len(X) - 2:
            break
        a, b = X[:-k], X[k:]
        length = len(a)
        a_centered = a - a.mean(axis=0)
        b_centered = b - b.mean(axis=0)
        a_std = a_centered.std(axis=0, ddof=1)
        b_std = b_centered.std(axis=0, ddof=1)
        denominator = np.outer(a_std, b_std) * (length - 1)
        corr = np.zeros((n, n))
        np.divide(
            a_centered.T @ b_centered,
            denominator,
            out=corr,
            where=denominator != 0,
        )
        with np.errstate(divide="ignore", invalid="ignore"):
            t_stat = corr * np.sqrt((length - 2) / (1 - corr ** 2))
        # 0/0 becomes NaN (skip); an exact +1 correlation is a valid infinite
        # t-stat and keeps the same behaviour as the old pairwise loop.
        t_stat = np.nan_to_num(t_stat, nan=0.0, posinf=np.inf, neginf=0.0)
        better = t_stat > strength
        strength[better] = t_stat[better]
        lead[better] = corr[better]
    # A[follower, leader] = lead strength. The pair test is directional, so the
    # transpose assignment is intentional: a strong i -> j lead becomes edge j -> i.
    A = np.zeros((n, n))
    keep = (strength > min_t) & (lead > lead.T + margin)
    np.fill_diagonal(keep, False)
    A.T[keep] = lead[keep]
    for row in A:
        nonzero = np.flatnonzero(row)
        if len(nonzero) > top_k:
            row[nonzero[np.argsort(row[nonzero])[:-top_k]]] = 0
    return A, list(R.columns)


def rank_tickers(returns, **kwargs):
    """Map ticker -> PageRank score in [0, 1], where 1 is the strongest leader."""
    A, tickers = build_graph(returns, **kwargs)
    scores = pagerank(A)
    span = scores.max() - scores.min()
    scores = (scores - scores.min()) / span if span > 0 else scores * 0
    return dict(zip(tickers, scores)), A


def load_returns(tickers=TICKERS):
    """Log returns panel (dates x tickers) from the cached price history."""
    closes = {}
    for ticker in tickers:
        frame = pd.read_csv(f"{DATA}/{ticker}.csv", index_col=0, skiprows=[1, 2], parse_dates=True)
        closes[ticker] = log_returns(frame["Close"])
    return pd.DataFrame(closes).dropna()


if __name__ == "__main__":
    scores, _ = rank_tickers(load_returns())
    print("    TICKER   SCORE   LEADER")
    for ticker, score in sorted(scores.items(), key=lambda kv: -kv[1]):
        print(f"    {ticker:<6} {score:6.3f}")
