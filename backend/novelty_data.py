"""Cache long-history cross-asset data for the novelty lab.

The production GSB-2 panel starts in 2007 because HYG and UUP did.  That is
enough for a lot of things, but it excludes the dot-com bust and the 1990s
stress cycles.  This module downloads liquid ETF proxies plus older mutual-fund
and index proxies so the timing rule can be re-read on a much longer sample.

Everything is cached under ``data/external/novelty_lab`` so the lab is
reproducible and does not depend on the network at run time.

Run from backend/::

    ../venv/bin/python novelty_data.py --refresh

The cached files are:

- ``prices.csv``      wide adjusted-close panel (ETF / fund / index proxies)
- ``spy_ohlcv.csv``   SPY adjusted OHLCV for overnight, volume and breadth work
- ``macro.csv``       FRED daily/monthly macro series
- ``manifest.json``   source, date range and row counts
"""

from __future__ import annotations

import argparse
import io
import json
import os
import time
from datetime import datetime, timezone

import pandas as pd
import requests

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = os.path.join(ROOT, "data", "external", "novelty_lab")
RAW = os.path.join(OUT, "raw")

# Liquid ETFs, older mutual funds, futures and indices.  The fund/index rows
# exist so a 1990s or 1980s proxy graph can be built without pretending the
# modern ETFs existed.
YAHOO = (
    # modern cross-asset graph + validation assets
    "SPY", "XLK", "XLF", "XLV", "XLY", "XLP", "XLE", "XLI", "XLB", "XLU",
    "HYG", "LQD", "TLT", "GLD", "UUP",
    "QQQ", "IWM", "DIA", "SMH", "XBI", "KRE",
    # international / global breadth
    "EFA", "EEM", "EWJ", "EWU", "EWZ", "FXI", "ILF", "EPP", "VGK", "VPL",
    # other asset classes
    "JNK", "EMB", "IEF", "SHY", "TIP", "DBC", "GSG", "CPER",
    # long-history mutual-fund proxies
    "VWEHX", "VWESX", "VUSTX", "VFICX", "VFITX", "VBMFX",
    # volatility, rates, equity indices
    "^VIX", "^VIX3M", "^VVIX", "^SKEW", "^TNX", "^IRX", "^FVX", "^TYX",
    "^GSPC", "^SP500TR", "^RUT", "^NDX", "^DJI", "^XAU", "^HUI", "^MOVE", "^OVX",
    # FX / commodities
    "DX-Y.NYB", "GC=F", "HG=F", "CL=F",
)

FRED = (
    "DGS10", "DGS2", "DGS3MO", "T10Y2Y", "T10Y3M", "DTWEXBGS",
    "VIXCLS", "USREC", "CFNAI", "UNRATE", "CPIAUCSL", "INDPRO", "PAYEMS",
    "UMCSENT",
)

START = "1980-01-01"


def _safe_name(ticker: str) -> str:
    return ticker.replace("^", "IDX_").replace("=", "_").replace(".", "_")


def _download_one(ticker: str) -> pd.DataFrame | None:
    """Download one ticker, with a small retry loop, and cache the raw frame."""
    import yfinance as yf

    cache = os.path.join(RAW, f"{_safe_name(ticker)}.csv")
    if os.path.exists(cache):
        frame = pd.read_csv(cache, index_col=0, parse_dates=True)
        return frame if len(frame) else None

    for attempt in range(3):
        try:
            frame = yf.download(
                ticker, start=START, progress=False, auto_adjust=True,
                threads=False, actions=False,
            )
            if frame is None or len(frame) == 0:
                raise ValueError("empty download")
            if isinstance(frame.columns, pd.MultiIndex):
                frame.columns = [c[0] for c in frame.columns]
            frame = frame[~frame.index.duplicated(keep="last")].sort_index()
            frame.index.name = "Date"
            frame.to_csv(cache, float_format="%.6f")
            return frame
        except Exception as exc:  # noqa: BLE001 - network is best effort
            if attempt == 2:
                print(f"  ! {ticker}: {exc}")
                return None
            time.sleep(1.5 * (attempt + 1))
    return None


def _download_yahoo() -> pd.DataFrame:
    os.makedirs(RAW, exist_ok=True)
    closes = {}
    for i, ticker in enumerate(YAHOO, 1):
        frame = _download_one(ticker)
        if frame is None or "Close" not in frame.columns:
            continue
        close = pd.to_numeric(frame["Close"], errors="coerce")
        closes["VIX" if ticker == "^VIX" else ticker] = close.where(close > 0)
        if i % 10 == 0:
            print(f"  yahoo {i}/{len(YAHOO)}")
    panel = pd.concat(closes, axis=1, sort=True).sort_index()
    panel.index.name = "Date"
    return panel


def _download_spy_ohlcv() -> pd.DataFrame:
    """SPY adjusted OHLCV, used for overnight, volume and breadth tests."""
    import yfinance as yf

    cache = os.path.join(OUT, "spy_ohlcv.csv")
    if os.path.exists(cache):
        return pd.read_csv(cache, index_col=0, parse_dates=True)
    frame = yf.download(
        "SPY", start=START, progress=False, auto_adjust=True, threads=False,
        actions=False,
    )
    if isinstance(frame.columns, pd.MultiIndex):
        frame.columns = [c[0] for c in frame.columns]
    frame = frame[~frame.index.duplicated(keep="last")].sort_index()
    frame.index.name = "Date"
    frame.to_csv(cache, float_format="%.6f")
    return frame


def _fred_series(series: str) -> pd.Series | None:
    cache = os.path.join(RAW, f"FRED_{series}.csv")
    if os.path.exists(cache):
        frame = pd.read_csv(cache, index_col=0, parse_dates=True)
        return frame.iloc[:, 0] if len(frame) else None
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}"
    for attempt in range(3):
        try:
            response = requests.get(url, timeout=30)
            response.raise_for_status()
            frame = pd.read_csv(io.StringIO(response.text), index_col=0, parse_dates=True)
            frame.index.name = "Date"
            frame.to_csv(cache, float_format="%.6f")
            return frame.iloc[:, 0] if len(frame) else None
        except Exception as exc:  # noqa: BLE001
            if attempt == 2:
                print(f"  ! FRED {series}: {exc}")
                return None
            time.sleep(1.5 * (attempt + 1))
    return None


def _download_fred() -> pd.DataFrame:
    series = {}
    for i, name in enumerate(FRED, 1):
        values = _fred_series(name)
        if values is not None:
            series[name] = pd.to_numeric(values, errors="coerce")
        if i % 5 == 0:
            print(f"  fred {i}/{len(FRED)}")
    if not series:
        return pd.DataFrame()
    frame = pd.concat(series, axis=1, sort=True).sort_index()
    frame.index.name = "Date"
    return frame


def refresh() -> None:
    os.makedirs(OUT, exist_ok=True)
    print("downloading Yahoo panel ...")
    prices = _download_yahoo()
    print("downloading SPY OHLCV ...")
    ohlcv = _download_spy_ohlcv()
    print("downloading FRED series ...")
    macro = _download_fred()

    prices.to_csv(os.path.join(OUT, "prices.csv"), float_format="%.6f")
    macro.to_csv(os.path.join(OUT, "macro.csv"), float_format="%.6f")
    manifest = {
        "schema_version": 1,
        "name": "novelty_lab",
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "Yahoo Finance via yfinance (auto_adjust=True); FRED fredgraph.csv",
        "start": str(prices.index.min().date()),
        "end": str(prices.index.max().date()),
        "prices_rows": int(len(prices)),
        "prices_columns": list(prices.columns),
        "spy_ohlcv_rows": int(len(ohlcv)),
        "macro_columns": list(macro.columns),
        "notes": (
            "Long-history ETF/fund/index proxies for exploratory timing tests. "
            "VWEHX/VWESX/VUSTX are mutual-fund NAV proxies for HY/IG/Treasury "
            "total returns before the modern ETFs. ^GSPC/^SP500TR extend the "
            "market back before SPY. Treat pre-2007 results as proxy-based."
        ),
    }
    with open(os.path.join(OUT, "manifest.json"), "w") as handle:
        json.dump(manifest, handle, indent=2)
    print(f"wrote {OUT}/prices.csv ({len(prices)} rows, {len(prices.columns)} cols)")
    print(f"wrote {OUT}/spy_ohlcv.csv ({len(ohlcv)} rows)")
    print(f"wrote {OUT}/macro.csv ({len(macro)} rows, {len(macro.columns)} cols)")


def load() -> dict[str, pd.DataFrame]:
    """Load the cached panel, SPY OHLCV and macro frame."""
    prices = pd.read_csv(os.path.join(OUT, "prices.csv"), index_col=0, parse_dates=True)
    ohlcv = pd.read_csv(os.path.join(OUT, "spy_ohlcv.csv"), index_col=0, parse_dates=True)
    macro = pd.read_csv(os.path.join(OUT, "macro.csv"), index_col=0, parse_dates=True)
    for frame in (prices, ohlcv, macro):
        frame.index.name = "Date"
    return {"prices": prices.sort_index(), "ohlcv": ohlcv.sort_index(), "macro": macro.sort_index()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="download and cache the data")
    args = parser.parse_args()
    if args.refresh:
        refresh()
    else:
        data = load()
        print(
            f"prices {data['prices'].shape} {data['prices'].index.min().date()} "
            f"to {data['prices'].index.max().date()}"
        )
        print(
            f"ohlcv {data['ohlcv'].shape} {data['ohlcv'].index.min().date()} "
            f"to {data['ohlcv'].index.max().date()}"
        )
        print(
            f"macro {data['macro'].shape} {data['macro'].index.min().date()} "
            f"to {data['macro'].index.max().date()}"
        )


if __name__ == "__main__":
    main()
