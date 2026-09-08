import yfinance as yf

import pandas as pd
from config import TICKERS, PERIOD, INTERVAL 


def download_ticker(symbol: str) -> pd.DataFrame:
    data = yf.download(
        symbol,
        period=PERIOD,
        interval=INTERVAL,
        auto_adjust=True,
        progress=False,
        threads=False,
    )

if __name__ == "__main__":
    result = get_stock_quote("AAPL")
    print("Result:")
    print(result)