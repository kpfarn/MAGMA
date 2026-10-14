import pandas as pd
import numpy as np

#simple moving average
def sma(data, window):
    return data.rolling(window).mean()

#exponential moving average
def ema(data, window):
    k = 2 / (window + 1)
    values = data.to_numpy()
    result = np.empty(len(values))
    result[0] = values[0]
    for i in range(1, len(values)):
        result[i] = values[i] * k + result[i - 1] * (1 - k)
    return pd.Series(result, index=data.index)

#relative strength index
def rsi(data, window=14):
    delta = data.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.rolling(window).mean()
    avg_loss = loss.rolling(window).mean()
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))

def returns(data):
    return data.pct_change()

def momentum(data, window=20):
    return data.pct_change(periods=window)

def log_returns(data):
    return np.log(data / data.shift(1))


def pagerank(adjacency, damping=0.85, tol=1e-10, max_iter=100):
    """Power iteration PageRank on a non-negative N x N matrix."""
    A = np.asarray(adjacency, dtype=float)
    n = A.shape[0]
    row = A.sum(axis=1)
    P = np.zeros_like(A)
    np.divide(A, row[:, None], out=P, where=row[:, None] != 0)
    P[row == 0] = 1.0 / n
    r = np.ones(n) / n
    for _ in range(max_iter):
        r_new = (1 - damping) / n + damping * (P.T @ r)
        if np.abs(r_new - r).sum() < tol:
            return r_new
        r = r_new
    return r
