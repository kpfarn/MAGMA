import os

import pandas as pd
from fastapi import FastAPI

from yfin import download_ticker
from config import TICKERS

app = FastAPI()
DATA = os.path.join(os.path.dirname(__file__), "..", "data", "raw")


def load(ticker: str) -> pd.DataFrame:
    path = os.path.join(DATA, f"{ticker}.csv")
    return pd.read_csv(path, index_col=0, skiprows=[1, 2])

@app.get("/analyze")
def analyze(tickers: str = ",".join(TICKERS)) -> dict:
    out = {}
    for ticker in tickers.split(","):
        ticker = ticker.strip().upper()
        data = load(ticker)
        out[ticker] = {
            "rows": len(data),
            "last_date": str(data.index[-1]),
            "last_close": round(float(data["Close"].iloc[-1]), 2),
        }
    return out
