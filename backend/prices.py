"""Cache daily prices for the universe, checking symbol identity.

Yahoo recycles tickers (FRCB was First Republic Bank in 2013 and is a different
company today), so a history is trusted only if it covers its index period.
"""

import os
import time

import pandas as pd
import yfinance as yf

try:  # flat imports when run from inside backend/
    from universe import membership
except ImportError:  # package import: python -m backend.prices
    from .universe import membership

RAW = os.path.join(os.path.dirname(__file__), "..", "data", "raw")


def covers(path: str, entry, latest) -> bool:
    """True when a cached file reaches the entry date and runs to the present."""
    try:
        frame = pd.read_csv(path, index_col=0, skiprows=[1, 2], parse_dates=True)
    except Exception:
        return False
    if frame.empty:
        return False
    return (
        frame.index[0] <= entry + pd.Timedelta(days=10)
        and frame.index[-1] >= latest - pd.Timedelta(days=10)
    )


def download(entries=None, force=False) -> dict:
    """Download and cache each ticker; returns {ticker: status}."""
    frame = membership()
    entries = entries or frame.groupby("ticker")["date"].min().to_dict()
    latest = frame["date"].max()
    os.makedirs(RAW, exist_ok=True)
    status = {}
    for ticker, entry in entries.items():
        path = os.path.join(RAW, f"{ticker}.csv")
        if os.path.exists(path) and not force and covers(path, entry, latest):
            status[ticker] = "cached"
            continue
        try:
            data = yf.download(ticker, start=entry, auto_adjust=True, progress=False,
                               threads=False)
        except Exception:
            status[ticker] = "missing"
            continue
        recycled = not data.empty and data.index[0] > entry + pd.Timedelta(days=10)
        if data.empty or recycled:
            status[ticker] = "missing" if data.empty else "recycled"
            continue
        data.to_csv(path)
        status[ticker] = "ok"
        time.sleep(0.3)
    return status
