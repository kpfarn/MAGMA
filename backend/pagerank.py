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
    """Weighted adjacency of the lead-lag graph plus the ticker order."""
    R = returns.iloc[-window:].dropna()
    if residualize:
        market = R.mean(axis=1)
        beta = R.apply(lambda s: s.cov(market) / market.var())
        R = R - np.outer(market.values, beta.values)
    X = R.values
    n = X.shape[1]
    lead = np.zeros((n, n))
    strength = np.zeros((n, n))
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            for k in range(1, max_lag + 1):
                if k > len(X) - 2:
                    break
                a, b = X[:-k, i], X[k:, j]
                if a.std() == 0 or b.std() == 0:
                    continue
                corr = np.corrcoef(a, b)[0, 1]
                t = corr * np.sqrt((len(a) - 2) / (1 - corr ** 2))
                if t > strength[i, j]:
                    strength[i, j] = t
                    lead[i, j] = corr
    A = np.zeros((n, n))
    for i in range(n):
        for j in range(n):
            if i != j and strength[i, j] > min_t and lead[i, j] > lead[j, i] + margin:
                A[j, i] = lead[i, j]
    for row in A:
        keep = np.flatnonzero(row)
        if len(keep) > top_k:
            row[keep[np.argsort(row[keep])[:-top_k]]] = 0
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
