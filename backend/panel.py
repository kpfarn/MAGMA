"""Point-in-time, security-normalized market data panel.

The legacy ``closes.csv``/``members.csv`` pair is retained for older demo
consumers. The canonical outputs use stable asset IDs and explicitly separate
observed adjusted returns from the total-loss-on-death sensitivity overlay.
"""

import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

try:  # flat imports when run from inside backend/
    from universe import membership
    from security_master import RECOVERED_SHARE_CLASS_SYMBOLS, TICKER_ALIASES, aliases, asset_id, canonicalize_membership, normalize_symbol
except ImportError:  # package import: python -m backend.panel
    from .universe import membership
    from .security_master import RECOVERED_SHARE_CLASS_SYMBOLS, TICKER_ALIASES, aliases, asset_id, canonicalize_membership, normalize_symbol

RAW = os.path.join(os.path.dirname(__file__), "..", "data", "raw")
PANEL = os.path.join(os.path.dirname(__file__), "..", "data", "panel")


def closes(tickers) -> pd.DataFrame:
    """Close prices for `tickers` on a shared date index."""
    series = {}
    for ticker in tickers:
        path = os.path.join(RAW, f"{ticker}.csv")
        if not os.path.exists(path):
            continue
        frame = pd.read_csv(path, index_col=0, skiprows=[1, 2], parse_dates=True)
        series[ticker] = frame["Close"]
    return pd.DataFrame(series).sort_index()


def mask(dates, tickers, snaps) -> pd.DataFrame:
    """True where a ticker was in the index, on the given daily dates."""
    stamps = sorted(snaps)
    columns = {ticker: i for i, ticker in enumerate(tickers)}
    flags = np.zeros((len(dates), len(tickers)), dtype=bool)
    for i, stamp in enumerate(stamps):
        end = stamps[i + 1] if i + 1 < len(stamps) else dates[-1] + pd.Timedelta(days=1)
        rows = np.flatnonzero((dates >= stamp) & (dates < end))
        for ticker in snaps[stamp]:
            if ticker in columns:
                flags[rows, columns[ticker]] = True
    return pd.DataFrame(flags, index=dates, columns=tickers)


def snapshots(frame) -> dict:
    """Snapshot date -> set of tickers in the index on that date."""
    return {
        stamp: set(frame.loc[frame["date"] == stamp, "ticker"])
        for stamp in frame["date"].drop_duplicates()
    }


def read_adjusted_close(path: str) -> pd.Series:
    """Read the Close field from a yfinance ``auto_adjust=True`` cache file."""
    frame = pd.read_csv(path, index_col=0, skiprows=[1, 2], parse_dates=True)
    if "Close" not in frame.columns:
        # Also accept a plain single-header CSV produced by a yfinance version
        # that omits the ticker metadata rows.
        frame = pd.read_csv(path, index_col=0, parse_dates=True)
    if "Close" not in frame.columns:
        raise ValueError(f"{path}: expected an auto-adjusted Close column")
    close = pd.to_numeric(frame["Close"], errors="coerce")
    close = close[~close.index.duplicated(keep="last")].sort_index()
    return close.where(close > 0).rename(os.path.basename(path).removesuffix(".csv"))


def canonical_prices(tickers, raw_dir: str = RAW, membership_rows: pd.DataFrame | None = None) -> tuple[pd.DataFrame, dict]:
    """Read adjusted closes once per asset, preferring the canonical cache file."""
    grouped = {}
    for ticker in tickers:
        grouped.setdefault(asset_id(ticker), []).append(normalize_symbol(ticker))
    first_member = {}
    reviewed_renames = {current for current, _ in TICKER_ALIASES.values()} | RECOVERED_SHARE_CLASS_SYMBOLS
    if membership_rows is not None:
        canonical_members = canonicalize_membership(membership_rows)
        first_member = canonical_members.groupby("asset_id")["date"].min().to_dict()
    series, provenance = {}, {}
    for canonical, symbols in sorted(grouped.items()):
        candidates = [canonical] + sorted(set(symbols) - {canonical})
        selected = None
        selected_path = None
        for symbol in candidates:
            path = os.path.join(raw_dir, f"{symbol}.csv")
            if os.path.exists(path):
                try:
                    selected = read_adjusted_close(path)
                    start = first_member.get(canonical)
                    if (
                        start is not None
                        and selected.index[0] > start + pd.Timedelta(days=10)
                        and canonical not in reviewed_renames
                    ):
                        # A recycled Yahoo symbol can return a fresh company's
                        # history. Reject it rather than attaching it to the
                        # earlier security that used the same ticker.
                        selected = None
                        continue
                    selected_path = path
                    break
                except (OSError, ValueError, pd.errors.ParserError):
                    continue
        if selected is None:
            continue
        selected.name = canonical
        series[canonical] = selected
        metadata_path = os.path.join(raw_dir, f"{os.path.basename(selected_path)[:-4]}.meta.json")
        source_meta = {}
        if os.path.exists(metadata_path):
            try:
                with open(metadata_path) as handle:
                    source_meta = json.load(handle)
            except (OSError, json.JSONDecodeError):
                source_meta = {}
        provenance[canonical] = {
            "price_file": os.path.basename(selected_path),
            "source_symbol": os.path.basename(selected_path)[:-4],
            "adjustment_status": (
                "verified_auto_adjusted" if source_meta.get("auto_adjust") is True
                else "legacy_adjustment_unverified"
            ),
            "source": source_meta.get("source", "legacy Yahoo Finance cache"),
        }
    if not series:
        return pd.DataFrame(), provenance
    return pd.concat(series, axis=1).sort_index(), provenance


def membership_frame(daily_dates: pd.DatetimeIndex, membership_rows: pd.DataFrame) -> pd.DataFrame:
    """Expand quarterly source membership into a daily mask keyed by asset ID."""
    canonical = canonicalize_membership(membership_rows)
    daily_assets = {
        date: set(rows["asset_id"]) for date, rows in canonical.groupby("date", sort=True)
    }
    all_assets = sorted(canonical["asset_id"].unique())
    flags = mask(daily_dates, all_assets, daily_assets)
    flags.columns.name = None
    return flags


def exit_events(
    daily_dates: pd.DatetimeIndex,
    prices: pd.DataFrame,
    membership_rows: pd.DataFrame,
) -> pd.DataFrame:
    """Describe membership exits; never conflate an index exit with a death."""
    canonical = canonicalize_membership(membership_rows)
    stamps = sorted(canonical["date"].drop_duplicates())
    latest = stamps[-1]
    rows = []
    for asset, history in canonical.groupby("asset_id", sort=True):
        first_member = history["date"].min()
        last_member = history["date"].max()
        next_stamps = [stamp for stamp in stamps if stamp > last_member]
        exit_snapshot = next_stamps[0] if next_stamps else pd.NaT
        first_price = prices[asset].first_valid_index() if asset in prices else None
        last_price = prices[asset].last_valid_index() if asset in prices else None
        partial_history = (
            first_price is not None
            and first_price > first_member + pd.Timedelta(days=10)
        )
        active = last_member == latest
        if active:
            fresh = (
                last_price is not None
                and last_price >= daily_dates[-1] - pd.Timedelta(days=10)
            )
            status = (
                "current_unpriceable" if not fresh
                else "current_partial_history" if partial_history
                else "current_priceable"
            )
            outcome_date = pd.NaT
        else:
            expected_exit = exit_snapshot if pd.notna(exit_snapshot) else last_member
            near_exit = (
                last_price is not None
                and last_price >= expected_exit - pd.Timedelta(days=10)
            )
            status = (
                "unpriceable_exit" if not near_exit
                else "partial_history_index_exit" if partial_history
                else "priceable_index_exit"
            )
            outcome_date = pd.NaT
            if status == "unpriceable_exit":
                position = daily_dates.searchsorted(expected_exit)
                if position < len(daily_dates):
                    outcome_date = daily_dates[position]
        symbols = sorted(history["symbol"].unique())
        rows.append({
            "asset_id": asset,
            "symbols": "|".join(symbols),
            "first_member": first_member,
            "last_member_snapshot": last_member,
            "exit_snapshot": exit_snapshot,
            "first_price": first_price,
            "last_price": last_price,
            "status": status,
            "outcome_date": outcome_date,
            "assumed_return": -1.0 if status == "unpriceable_exit" and pd.notna(outcome_date) else np.nan,
        })
    return pd.DataFrame(rows)


def canonical_panel(prices: pd.DataFrame, membership_rows: pd.DataFrame) -> dict:
    """Build actual returns, full PIT membership, and explicitly imputed outcomes."""
    prices = prices.sort_index().copy()
    prices.index = pd.to_datetime(prices.index)
    prices = prices.loc[~prices.index.duplicated(keep="last")]
    prices = prices.reindex(sorted(prices.columns), axis=1)
    members = membership_frame(prices.index, membership_rows)
    assets = sorted(set(members.columns) | set(prices.columns))
    members = members.reindex(columns=assets, fill_value=False).astype(bool)
    observed_returns = prices.pct_change(fill_method=None)
    exits = exit_events(prices.index, prices, membership_rows)

    total_returns = observed_returns.reindex(columns=assets)
    missing_member = members & total_returns.isna()
    total_returns = total_returns.mask(missing_member, 0.0)
    imputed = missing_member.copy()
    for row in exits.itertuples(index=False):
        if row.status == "unpriceable_exit" and pd.notna(row.outcome_date):
            total_returns.loc[row.outcome_date, row.asset_id] = -1.0
            imputed.loc[row.outcome_date, row.asset_id] = True
    return {
        "adjusted_close": prices,
        "members": members,
        "returns": observed_returns,
        "total_loss_returns": total_returns,
        "return_imputed": imputed,
        "exit_events": exits,
    }


def asset_master(membership_rows: pd.DataFrame, prices: pd.DataFrame, provenance: dict) -> pd.DataFrame:
    canonical = canonicalize_membership(membership_rows)
    rows = []
    for asset in sorted(set(canonical["asset_id"]) | set(prices.columns)):
        history = canonical[canonical["asset_id"] == asset]
        series = prices[asset].dropna() if asset in prices else pd.Series(dtype=float)
        source = provenance.get(asset, {})
        rows.append({
            "asset_id": asset,
            "symbols": "|".join(sorted(history["symbol"].unique())),
            "first_member": history["date"].min() if not history.empty else pd.NaT,
            "last_member_snapshot": history["date"].max() if not history.empty else pd.NaT,
            "first_price": series.index.min() if not series.empty else pd.NaT,
            "last_price": series.index.max() if not series.empty else pd.NaT,
            "price_rows": int(series.size),
            "price_file": source.get("price_file"),
            "source_symbol": source.get("source_symbol"),
            "adjustment_status": source.get("adjustment_status", "unpriceable"),
            "source": source.get("source"),
        })
    return pd.DataFrame(rows)


def load_market_data(panel_dir: str = PANEL, include_outcomes: bool = False) -> dict:
    """Load canonical observed data; optionally include larger imputation files."""
    canonical_path = os.path.join(panel_dir, "adjusted_close.csv")
    if not os.path.exists(canonical_path):
        prices = pd.read_csv(os.path.join(panel_dir, "closes.csv"), index_col=0, parse_dates=True)
        members = pd.read_csv(os.path.join(panel_dir, "members.csv"), index_col=0, parse_dates=True).fillna(False).astype(bool)
        returns = prices.pct_change(fill_method=None)
        return {
            "prices": prices,
            "members": members.reindex(columns=prices.columns, fill_value=False),
            "members_all": members,
            "returns": returns,
            "total_loss_returns": returns,
            "return_imputed": pd.DataFrame(False, index=prices.index, columns=prices.columns),
            "exit_events": pd.DataFrame(),
            "canonical": False,
        }

    def wide(name, parse_dates=True):
        return pd.read_csv(os.path.join(panel_dir, name), index_col=0, parse_dates=parse_dates)

    prices = wide("adjusted_close.csv")
    members_all = wide("membership_all.csv").astype(bool)
    observed_returns = wide("returns.csv")
    if include_outcomes:
        total_returns = wide("returns_total_loss.csv")
        imputed = wide("returns_imputed.csv").fillna(False).astype(bool)
        events = pd.read_csv(os.path.join(panel_dir, "exit_events.csv"), parse_dates=[
            "first_member", "last_member_snapshot", "exit_snapshot", "first_price", "last_price", "outcome_date",
        ])
    else:
        total_returns = None
        imputed = None
        events = pd.DataFrame()
    priceable_members = members_all.reindex(columns=prices.columns, fill_value=False).astype(bool)
    return {
        "prices": prices,
        "members": priceable_members,
        "members_all": members_all,
        "returns": observed_returns,
        "total_loss_returns": total_returns,
        "return_imputed": imputed,
        "exit_events": events,
        "canonical": True,
    }


def _write_canonical_panel(membership_rows: pd.DataFrame) -> dict:
    tickers = sorted(membership_rows["ticker"].map(normalize_symbol).unique())
    prices, provenance = canonical_prices(tickers, membership_rows=membership_rows)
    if prices.empty:
        raise SystemExit("No usable adjusted price files found; run prices.py first")
    data = canonical_panel(prices, membership_rows)
    os.makedirs(PANEL, exist_ok=True)
    data["adjusted_close"].to_csv(os.path.join(PANEL, "adjusted_close.csv"))
    data["members"].to_csv(os.path.join(PANEL, "membership_all.csv"))
    data["returns"].to_csv(os.path.join(PANEL, "returns.csv"))
    data["total_loss_returns"].to_csv(os.path.join(PANEL, "returns_total_loss.csv"))
    data["return_imputed"].to_csv(os.path.join(PANEL, "returns_imputed.csv"))
    data["exit_events"].to_csv(os.path.join(PANEL, "exit_events.csv"), index=False)
    asset_master(membership_rows, data["adjusted_close"], provenance).to_csv(
        os.path.join(PANEL, "asset_master.csv"), index=False
    )
    alias_rows = canonicalize_membership(membership_rows)[["symbol", "asset_id"]].drop_duplicates()
    alias_rows["relationship"] = "membership_symbol"
    static_aliases = aliases()
    alias_rows = pd.concat([alias_rows, static_aliases], ignore_index=True).drop_duplicates(
        ["symbol", "asset_id", "relationship"]
    )
    alias_rows.to_csv(os.path.join(PANEL, "ticker_aliases.csv"), index=False)
    manifest = {
        "schema_version": 2,
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "first_date": data["adjusted_close"].index.min().date().isoformat(),
        "last_date": data["adjusted_close"].index.max().date().isoformat(),
        "price_field": "Close",
        "price_adjustment": "Yahoo Finance yfinance auto_adjust=True; legacy cache files without sidecars are adjustment-unverified",
        "membership_source": "quarterly cached S&P 500 snapshots; membership is forward-filled between snapshots",
        "missing_price_members": int((
            data["members"]
            & data["adjusted_close"].reindex(columns=data["members"].columns).isna()
        ).sum().sum()),
        "assets": int(len(data["members"].columns)),
        "priceable_assets": int(data["adjusted_close"].notna().any().sum()),
        "synthetic_death_returns": int((data["return_imputed"] & data["total_loss_returns"].eq(-1)).sum().sum()),
        "files": ["adjusted_close.csv", "membership_all.csv", "returns.csv", "returns_total_loss.csv", "returns_imputed.csv", "exit_events.csv", "asset_master.csv", "ticker_aliases.csv"],
    }
    with open(os.path.join(PANEL, "manifest.json"), "w") as handle:
        json.dump(manifest, handle, indent=2)
    return manifest


def build_canonical_only() -> dict:
    """Build v2 outputs without rewriting legacy panel CSVs."""
    return _write_canonical_panel(membership())


def deaths(prices, frame) -> pd.DataFrame:
    """Names that stopped trading while still in the index, or vanished."""
    rows = []
    for ticker, member in frame.groupby("ticker")["date"]:
        series = prices[ticker].dropna() if ticker in prices else prices.iloc[:0]
        last = series.index[-1] if not series.empty else None
        if last is None or last < member.max() - pd.Timedelta(days=10):
            rows.append((ticker, last, member.max()))
    return pd.DataFrame(rows, columns=["ticker", "last_price", "index_exit"])


def build():
    """Write legacy-compatible files plus the canonical versioned market panel."""
    frame = membership()
    tickers = sorted(frame["ticker"].unique())
    prices = closes(tickers)
    os.makedirs(PANEL, exist_ok=True)
    prices.to_csv(os.path.join(PANEL, "closes.csv"))
    mask(prices.index, prices.columns, snapshots(frame)).to_csv(
        os.path.join(PANEL, "members.csv")
    )
    gone = deaths(prices, frame)
    gone.to_csv(os.path.join(PANEL, "delisted.csv"), index=False)
    manifest = _write_canonical_panel(frame)
    return prices, gone, manifest


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--canonical-only", action="store_true", help="write v2 outputs without touching legacy panel CSVs")
    args = parser.parse_args()
    if args.canonical_only:
        manifest = build_canonical_only()
        print(f"canonical {manifest['priceable_assets']} priceable / {manifest['assets']} assets · {manifest['last_date']}")
    else:
        prices, gone, manifest = build()
        print(f"legacy {prices.shape} · canonical {manifest['priceable_assets']} priceable / {manifest['assets']} assets")
        print(f"{len(gone)} unpriceable/stale legacy symbols · panel through {manifest['last_date']}")
