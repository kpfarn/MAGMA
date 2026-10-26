import yfinance as yf
import os
import pandas as pd
try:  # flat imports when run from inside backend/
    from config import TICKERS, PERIOD, INTERVAL
except ImportError:  # package import: python -m backend.yfin
    from .config import TICKERS, PERIOD, INTERVAL

DATA_FOLDER = "data/raw"

def download_ticker(symbol: str, period: str = PERIOD, interval: str = INTERVAL) -> pd.DataFrame:
    data = yf.download(
        symbol,
        period=period,
        interval=interval,
        auto_adjust=True,
        progress=False,
        threads=False,
    )

    if isinstance(data.columns, pd.MultiIndex):
        data.columns = data.columns.get_level_values(0)

    required_columns = [
        "Open",
        "High",
        "Low",
        "Close",
        "Volume",
    ]

    data = data[required_columns].copy()
    data = data.dropna(subset=["Close"])
    return data

def download_all(start: str = "2013-01-01"):
    """Download full daily history for the demo tickers.

    Keeps yfinance's multi-row header so panel.py/pagerank.py can read the
    files with `skiprows=[1, 2]`.
    """
    os.makedirs(DATA_FOLDER, exist_ok=True)

    for ticker in TICKERS:
        data = yf.download(
            ticker,
            start=start,
            auto_adjust=True,
            progress=False,
            threads=False,
        )
        if data.empty:
            continue
        data.to_csv(os.path.join(DATA_FOLDER, f"{ticker}.csv"))

if __name__ == "__main__":
    download_all()