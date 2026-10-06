import yfinance as yf
import os
import pandas as pd
from config import TICKERS, PERIOD, INTERVAL 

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

def download_all():
    os.makedirs(DATA_FOLDER, exist_ok=True)

    for ticker in TICKERS:
        data = download_ticker(ticker)
        file_name = DATA_FOLDER + "/" + ticker + ".csv"
        data.to_csv(file_name)

if __name__ == "__main__":
    download_all()