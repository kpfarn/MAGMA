"""Cache daily prices for the universe, checking symbol identity.

Yahoo recycles tickers (FRCB was First Republic Bank in 2013 and is a different
company today), so a history is trusted only if it covers its index period.
"""

import os
import time
import json
from datetime import datetime, timezone

import pandas as pd
import yfinance as yf

try:  # flat imports when run from inside backend/
    from universe import membership
    from security_master import TICKER_ALIASES, asset_id
except ImportError:  # package import: python -m backend.prices
    from .universe import membership
    from .security_master import TICKER_ALIASES, asset_id

RAW = os.path.join(os.path.dirname(__file__), "..", "data", "raw")
REVIEWED_RENAME_ASSETS = {asset_id(current) for current, _ in TICKER_ALIASES.values()}


def covers(path: str, entry, latest) -> bool:
    """True when a cached file reaches the entry date and runs to the present."""
    try:
        frame = pd.read_csv(path, index_col=0, skiprows=[1, 2], parse_dates=True)
    except Exception:
        return False
    if frame.empty:
        return False
    return (
        frame.index[0] <= entry + pd.Timedelta(days=10)
        and frame.index[-1] >= latest - pd.Timedelta(days=10)
    )


def download(entries=None, force=False) -> dict:
    """Download adjusted prices once per security, resolving ticker aliases.

    Yahoo's ``auto_adjust=True`` makes the ``Close`` field split/dividend
    adjusted. Metadata is written beside newly downloaded files; legacy cache
    files without metadata remain explicitly unverified by the panel builder.
    """
    frame = membership()
    entries = entries or frame.groupby("ticker")["date"].min().to_dict()
    by_asset = {}
    for symbol, entry in entries.items():
        key = asset_id(symbol)
        by_asset[key] = min(pd.Timestamp(entry), pd.Timestamp(by_asset.get(key, entry)))
    latest = frame["date"].max()
    os.makedirs(RAW, exist_ok=True)
    status = {}
    for ticker, entry in by_asset.items():
        path = os.path.join(RAW, f"{ticker}.csv")
        metadata_path = os.path.join(RAW, f"{ticker}.meta.json")
        if os.path.exists(path) and not force:
            if covers(path, entry, latest):
                status[ticker] = "cached"
                continue
            # For reviewed same-issuer ticker changes, a current-symbol quote
            # cache can be valid from the rename onward despite not reaching
            # the issuer's earlier membership date. Keep it but report the gap.
            if ticker in REVIEWED_RENAME_ASSETS:
                try:
                    cached = pd.read_csv(path, index_col=0, skiprows=[1, 2], parse_dates=True)
                    if not cached.empty and cached.index[-1] >= latest - pd.Timedelta(days=10):
                        status[ticker] = "cached_partial_history"
                        continue
                except Exception:
                    pass
        try:
            data = yf.download(ticker, start=entry, auto_adjust=True, progress=False,
                               threads=False)
        except Exception:
            status[ticker] = "missing"
            continue
        starts_late = not data.empty and data.index[0] > entry + pd.Timedelta(days=10)
        recycled = starts_late and ticker not in REVIEWED_RENAME_ASSETS
        if data.empty or recycled:
            status[ticker] = "missing" if data.empty else "recycled"
            continue
        data.to_csv(path)
        with open(metadata_path, "w") as handle:
            json.dump({
                "asset_id": ticker,
                "query_symbol": ticker,
                "source": "Yahoo Finance via yfinance",
                "auto_adjust": True,
                "price_field": "Close",
                "partial_history": bool(starts_late),
                "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "start": data.index.min().date().isoformat(),
                "end": data.index.max().date().isoformat(),
            }, handle, indent=2)
        status[ticker] = "partial_history" if starts_late else "ok"
        time.sleep(0.3)
    return status


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="redownload even covered cached histories")
    args = parser.parse_args()
    results = download(force=args.force)
    for state in ("ok", "partial_history", "cached", "cached_partial_history", "missing", "recycled"):
        count = sum(value == state for value in results.values())
        print(f"{state}: {count}")
