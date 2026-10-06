import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import sys
sys.path.insert(0, "/home/kpfarn/capstone/capstone/backend")
import pandas as pd
from formulas import sma, ema, rsi

t = sys.argv[1] if len(sys.argv) > 1 else "NVDA"
d = pd.read_csv(f"data/raw/{t}.csv", index_col=0, skiprows=[1, 2], parse_dates=True)

fig, (a, b) = plt.subplots(2, 1, figsize=(10, 6), sharex=True, height_ratios=[3, 1])
a.plot(d.index, d["Close"], label=f"{t} close", lw=1)
a.plot(d.index, sma(d["Close"], 50), label="SMA50", lw=1)
a.plot(d.index, ema(d["Close"], 200), label="EMA200", lw=1)
a.legend(); a.set_ylabel("price"); a.set_title(f"{t} - 5y")
b.plot(d.index, rsi(d["Close"]), color="purple", lw=0.8)
b.axhline(70, ls=":", c="r"); b.axhline(30, ls=":", c="g"); b.set_ylim(0, 100); b.set_ylabel("RSI14")
fig.tight_layout()
fig.savefig(f"/tmp/opencode/{t}.png", dpi=110)
print("wrote /tmp/opencode/%s.png" % t)
