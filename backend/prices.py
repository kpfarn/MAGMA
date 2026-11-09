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


def covers(path: str, entry, latest, stale_days: int = 7) -> bool:
    """True when a cached file reaches the entry date and runs to the present."""
    try:
        frame = pd.read_csv(path, index_col=0, skiprows=[1, 2], parse_dates=True)
    except Exception:
        return False
    if frame.empty:
        return False
    return (
        frame.index[0] <= entry + pd.Timedelta(days=10)
        and frame.index[-1] >= latest - pd.Timedelta(days=stale_days)
    )


def read_cached(path: str) -> pd.DataFrame:
    """Read a yfinance cache using the repository's three-row header format."""
    frame = pd.read_csv(path, index_col=0, skiprows=[1, 2], parse_dates=True)
    frame.index = pd.to_datetime(frame.index)
    return frame.loc[~frame.index.duplicated(keep="last")].sort_index()


def normalize_download(data: pd.DataFrame, ticker: str) -> pd.DataFrame:
    """Normalize yfinance's single-ticker result to flat OHLCV columns."""
    result = data.copy()
    if isinstance(result.columns, pd.MultiIndex):
        ticker_levels = [level for level in range(result.columns.nlevels) if ticker in result.columns.get_level_values(level)]
        if ticker_levels:
            result = result.xs(ticker, axis=1, level=ticker_levels[-1], drop_level=True)
        if isinstance(result.columns, pd.MultiIndex):
            result.columns = result.columns.get_level_values(0)
    result.columns = [str(column) for column in result.columns]
    result.index = pd.to_datetime(result.index)
    if getattr(result.index, "tz", None) is not None:
        result.index = result.index.tz_localize(None)
    return result.loc[~result.index.duplicated(keep="last")].sort_index()


def completed_sessions(data: pd.DataFrame) -> pd.DataFrame:
    """Drop a possibly partial current-day bar from a daily download."""
    result = data.copy()
    index = pd.to_datetime(result.index)
    if getattr(index, "tz", None) is not None:
        index = index.tz_localize(None)
    result.index = index
    today = pd.Timestamp.now().normalize()
    return result.loc[result.index.normalize() < today]


def write_cached(path: str, ticker: str, frame: pd.DataFrame) -> None:
    """Write a merged cache in yfinance-compatible Price/Ticker/Date form."""
    result = frame.copy().sort_index()
    result.columns = pd.MultiIndex.from_arrays(
        [result.columns, [ticker] * len(result.columns)], names=["Price", "Ticker"]
    )
    result.index.name = "Date"
    result.to_csv(path)


def merge_tail(path: str, ticker: str, update: pd.DataFrame) -> pd.DataFrame:
    """Merge fresh observations into an existing cache without replacing history."""
    cached = read_cached(path)
    fresh = normalize_download(update, ticker)
    combined = pd.concat([cached, fresh])
    combined = combined.loc[~combined.index.duplicated(keep="last")].sort_index()
    write_cached(path, ticker, combined)
    return combined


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
    # Membership snapshots update quarterly, but price freshness must track
    # current time as well or an old daily cache can be mistaken for current.
    last_complete_day = pd.Timestamp.now().normalize() - pd.Timedelta(days=1)
    latest = max(pd.Timestamp(frame["date"].max()), last_complete_day)
    os.makedirs(RAW, exist_ok=True)
    status = {}
    for ticker, entry in by_asset.items():
        path = os.path.join(RAW, f"{ticker}.csv")
        metadata_path = os.path.join(RAW, f"{ticker}.meta.json")
        if os.path.exists(path) and not force:
            if covers(path, entry, latest):
                status[ticker] = "cached"
                continue
            try:
                cached = read_cached(path)
            except (OSError, ValueError, pd.errors.ParserError):
                cached = pd.DataFrame()
            if not cached.empty and cached.index[0] <= entry + pd.Timedelta(days=10):
                try:
                    with open(metadata_path) as handle:
                        source_meta = json.load(handle)
                except (OSError, json.JSONDecodeError):
                    source_meta = {}
                if source_meta.get("auto_adjust") is not True:
                    # Never mix a newly adjusted tail into a legacy cache whose
                    # historical adjustment mode cannot be proven.
                    status[ticker] = "stale_cache_unverified_adjustment"
                    continue
                # Refresh only the missing tail: do not redownload/replace years
                # of cached history merely because the last quote is stale.
                try:
                    data = yf.download(
                        ticker,
                        start=cached.index[-1] + pd.Timedelta(days=1),
                        auto_adjust=True,
                        progress=False,
                        threads=False,
                    )
                except Exception:
                    status[ticker] = "stale_cache_download_failed"
                    continue
                data = completed_sessions(data)
                if data.empty:
                    status[ticker] = "stale_cache_no_new_rows"
                    continue
                combined = merge_tail(path, ticker, data)
                source_meta.update({
                    "asset_id": ticker,
                    "query_symbol": ticker,
                    "source": "Yahoo Finance via yfinance",
                    "auto_adjust": True,
                    "price_field": "Close",
                    "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "start": combined.index.min().date().isoformat(),
                    "end": combined.index.max().date().isoformat(),
                })
                with open(metadata_path, "w") as handle:
                    json.dump(source_meta, handle, indent=2)
                status[ticker] = "updated_tail"
                time.sleep(0.3)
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
        data = completed_sessions(data)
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
    for state in ("ok", "partial_history", "cached", "updated_tail", "stale_cache_no_new_rows", "stale_cache_download_failed", "stale_cache_unverified_adjustment", "cached_partial_history", "missing", "recycled"):
        count = sum(value == state for value in results.values())
        print(f"{state}: {count}")
