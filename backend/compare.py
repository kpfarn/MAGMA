import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from config import TICKERS
from yfin import download_ticker

OUT = "data/compare.png"

figure, chart = plt.subplots(figsize=(12, 7))
for ticker in TICKERS:
    close = download_ticker(ticker)["Close"]
    rebased = close / close.iloc[0] * 100
    chart.plot(rebased, label=ticker, lw=1.2)
chart.legend(ncol=5, fontsize=8)
chart.axhline(100, color="gray", ls=":", lw=1)
chart.set_title("all ten rebased to 100")
figure.autofmt_xdate()
figure.tight_layout()
figure.savefig(OUT, dpi=100)
print(f"->  {OUT}")