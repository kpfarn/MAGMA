import os
import time
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from formulas import rsi
from yfin import download_ticker

TICKERS = ["NVDA", "TSLA"]
OUT = "data/watch.png"
PERIOD, INTERVAL = "5d", "1m"
GREEN, RED, OFF = "\033[32m", "\033[31m", "\033[0m"

while True:
    os.system("clear")
    print(f"{time.strftime('%H:%M:%S')}    TICKER   PRICE    TODAY    RSI   SIGNAL")
    figure, charts = plt.subplots(2, 1, figsize=(10, 8))
    for ticker, chart in zip(TICKERS, charts):
        close = download_ticker(ticker, period=PERIOD, interval=INTERVAL)["Close"]
        daily = download_ticker(ticker)["Close"]
        recent = close[close.index >= close.index.max().normalize()]
        change = (recent.iloc[-1] / recent.iloc[0] - 1) * 100
        value = rsi(daily).iloc[-1]
        signal = "SELL" if value >= 70 else "BUY" if value <= 30 else "HOLD"
        sig_color = RED if signal == "SELL" else GREEN if signal == "BUY" else OFF
        color = RED if len(recent) > 1 and recent.iloc[-1] < recent.iloc[-2] else GREEN
        print(f"        {ticker:<6} {color}{recent.iloc[-1]:>7.2f}{OFF} {change:+6.2f}% {value:5.1f}  {sig_color}{signal}{OFF}")
        chart.plot(recent, marker="o", markersize=3)
        chart.set_title(f"{ticker} {recent.iloc[-1]:.2f}  today {change:+.2f}%  {signal}")
    figure.autofmt_xdate()
    figure.savefig(OUT, dpi=100)
    plt.close(figure)
    time.sleep(60)