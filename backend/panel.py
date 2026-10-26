"""Point-in-time price panel and index membership masks."""

import os

import numpy as np
import pandas as pd

try:  # flat imports when run from inside backend/
    from universe import membership
except ImportError:  # package import: python -m backend.panel
    from .universe import membership

RAW = os.path.join(os.path.dirname(__file__), "..", "data", "raw")
PANEL = os.path.join(os.path.dirname(__file__), "..", "data", "panel")


def closes(tickers) -> pd.DataFrame:
    """Close prices for `tickers` on a shared date index."""
    series = {}
    for ticker in tickers:
        path = os.path.join(RAW, f"{ticker}.csv")
        if not os.path.exists(path):
            continue
        frame = pd.read_csv(path, index_col=0, skiprows=[1, 2], parse_dates=True)
        series[ticker] = frame["Close"]
    return pd.DataFrame(series).sort_index()


def mask(dates, tickers, snaps) -> pd.DataFrame:
    """True where a ticker was in the index, on the given daily dates."""
    stamps = sorted(snaps)
    columns = {ticker: i for i, ticker in enumerate(tickers)}
    flags = np.zeros((len(dates), len(tickers)), dtype=bool)
    for i, stamp in enumerate(stamps):
        end = stamps[i + 1] if i + 1 < len(stamps) else dates[-1] + pd.Timedelta(days=1)
        rows = np.flatnonzero((dates >= stamp) & (dates < end))
        for ticker in snaps[stamp]:
            if ticker in columns:
                flags[rows, columns[ticker]] = True
    return pd.DataFrame(flags, index=dates, columns=tickers)


def snapshots(frame) -> dict:
    """Snapshot date -> set of tickers in the index on that date."""
    return {
        stamp: set(frame.loc[frame["date"] == stamp, "ticker"])
        for stamp in frame["date"].drop_duplicates()
    }


def deaths(prices, frame) -> pd.DataFrame:
    """Names that stopped trading while still in the index, or vanished."""
    rows = []
    for ticker, member in frame.groupby("ticker")["date"]:
        series = prices[ticker].dropna() if ticker in prices else prices.iloc[:0]
        last = series.index[-1] if not series.empty else None
        if last is None or last < member.max() - pd.Timedelta(days=10):
            rows.append((ticker, last, member.max()))
    return pd.DataFrame(rows, columns=["ticker", "last_price", "index_exit"])


def build():
    """Write the closes panel, the membership mask, and the delisting list."""
    frame = membership()
    tickers = sorted(frame["ticker"].unique())
    prices = closes(tickers)
    os.makedirs(PANEL, exist_ok=True)
    prices.to_csv(os.path.join(PANEL, "closes.csv"))
    mask(prices.index, prices.columns, snapshots(frame)).to_csv(
        os.path.join(PANEL, "members.csv")
    )
    gone = deaths(prices, frame)
    gone.to_csv(os.path.join(PANEL, "delisted.csv"), index=False)
    return prices, gone


if __name__ == "__main__":
    print(build()[0].shape)
