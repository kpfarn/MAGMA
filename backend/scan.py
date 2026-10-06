import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from config import TICKERS
from formulas import rsi
from yfin import download_ticker

GREEN, RED, OFF = "\033[32m", "\033[31m", "\033[0m"
OUT = "data/scan.png"

rows = []
for ticker in TICKERS:
    close = download_ticker(ticker)["Close"]
    change = (close.iloc[-1] / close.iloc[-2] - 1) * 100
    value = rsi(close).iloc[-1]
    signal = "SELL" if value >= 70 else "BUY" if value <= 30 else "HOLD"
    rows.append((change, ticker, close.iloc[-1], value, signal))
rows.sort(reverse=True)

print(f"    TICKER   PRICE    TODAY    RSI   SIGNAL")
names, changes, colors = [], [], []
for change, ticker, last, value, signal in rows:
    names.append(ticker)
    changes.append(change)
    colors.append("tab:green" if change >= 0 else "tab:red")
    text = GREEN if change >= 0 else RED
    print(f"    {ticker:<6} {last:>7.2f} {text}{change:+6.2f}%{OFF} {value:5.1f}  {signal}")

figure, chart = plt.subplots(figsize=(10, 6))
chart.barh(names, changes, color=colors)
chart.invert_yaxis()
chart.set_title("today % - all ten")
figure.tight_layout()
figure.savefig(OUT, dpi=100)
print(f"\n->  {OUT}")