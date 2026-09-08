import yfinance as yf


def get_stock_quote(symbol: str) -> dict:
    ticker = yf.Ticker(symbol)
    info = ticker.fast_info

    return {
        "symbol": symbol.upper(),
        "last_price": info.get("lastPrice"),
        "previous_close": info.get("previousClose"),
        "day_high": info.get("dayHigh"),
        "day_low": info.get("dayLow"),
        "volume": info.get("lastVolume"),
    }

if __name__ == "__main__":
    result = get_stock_quote("AAPL")
    print("Result:")
    print(result)