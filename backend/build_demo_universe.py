"""Build the 100-name demo universe and its close-price file.

Selection: the 100 most liquid current S&P 500 members by average dollar volume
over the last 126 trading days, requiring at least five years of price history.
This is a current snapshot, not a point-in-time membership screen.

Writes:
    data/demo/closes100.csv
    data/demo/universe100.json
"""

import json
import os

import pandas as pd

try:  # flat imports when run from inside backend/
    from panel import load_market_data
except ImportError:  # package import: python -m backend.build_demo_universe
    from .panel import load_market_data

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "..", "data")
RAW = os.path.join(DATA, "raw")
DEMO = os.path.join(DATA, "demo")

TOP_N = 100
LIQUIDITY_WINDOW = 126
MIN_ROWS = 1260


def read_raw(ticker: str) -> pd.DataFrame:
    path = os.path.join(RAW, f"{ticker}.csv")
    return pd.read_csv(path, index_col=0, skiprows=[1, 2], parse_dates=True)


def main() -> None:
    market = load_market_data()
    members = market["members_all"]
    adjusted_closes = market["prices"]
    current = members.iloc[-1]
    current = current[current].index.tolist()

    candidates = []
    for ticker in current:
        if ticker not in adjusted_closes.columns:
            continue
        path = os.path.join(RAW, f"{ticker}.csv")
        if not os.path.exists(path):
            # Older caches may only contain an aliased ticker file; the panel
            # has already resolved the identity and adjusted price history.
            path = None
        try:
            frame = read_raw(ticker) if path else pd.DataFrame()
        except Exception:
            frame = pd.DataFrame()
        if len(frame) < MIN_ROWS or not {"Close", "Volume"}.issubset(frame.columns):
            continue
        tail = frame.tail(LIQUIDITY_WINDOW)
        dollar_volume = float((tail["Close"] * tail["Volume"]).mean())
        candidates.append({
            "ticker": ticker,
            "dollar_volume": dollar_volume,
            "rows": int(len(frame)),
            "last": frame.index[-1],
        })

    latest = max(row["last"] for row in candidates)
    candidates = [row for row in candidates if row["last"] >= latest - pd.Timedelta(days=10)]
    candidates.sort(key=lambda row: row["dollar_volume"], reverse=True)
    if len(candidates) < TOP_N:
        raise SystemExit(f"only {len(candidates)} eligible tickers; need {TOP_N}")

    selected = candidates[:TOP_N]
    tickers = [row["ticker"] for row in selected]

    closes = adjusted_closes[tickers].sort_index()
    closes = closes.ffill(limit=3).dropna().tail(MIN_ROWS)
    if len(closes) < LIQUIDITY_WINDOW:
        raise SystemExit(f"only {len(closes)} common price rows after alignment")

    os.makedirs(DEMO, exist_ok=True)
    closes.index.name = "Date"
    closes.to_csv(os.path.join(DEMO, "closes100.csv"))

    payload = {
        "as_of": closes.index[-1].date().isoformat(),
        "selection": (
            f"{TOP_N} most liquid current S&P 500 members by "
            f"{LIQUIDITY_WINDOW}-day average dollar volume"
        ),
        "count": len(tickers),
        "tickers": tickers,
        "top_10": [
            {
                "ticker": row["ticker"],
                "avg_dollar_volume_b": round(row["dollar_volume"] / 1e9, 2),
            }
            for row in selected[:10]
        ],
    }
    with open(os.path.join(DEMO, "universe100.json"), "w") as handle:
        json.dump(payload, handle, indent=2)

    print(f"wrote {os.path.join(DEMO, 'closes100.csv')} {closes.shape}")
    print(f"wrote {os.path.join(DEMO, 'universe100.json')}")
    print("top 10:", ", ".join(row["ticker"] for row in selected[:10]))


if __name__ == "__main__":
    main()
