"""Stable security identifiers and reviewed ticker aliases.

The source membership history is ticker-based while Yahoo's cached price files
use the current quote symbol. These mappings join same-security ticker changes
without pretending that mergers or share classes are the same instrument.
"""

from __future__ import annotations

import pandas as pd

# Old symbol -> (current Yahoo symbol, effective date of the new symbol).
# These are ticker changes for the same listed issuer, not acquisition mappings.
TICKER_ALIASES = {
    "FB": ("META", "2022-06-09"),
    "PCLN": ("BKNG", "2018-02-27"),
    "WLTW": ("WTW", "2022-01-10"),
    "ANTM": ("ELV", "2022-06-28"),
}

# Cached membership snapshots were previously mangled from BRK.B/BF.B to
# BRKB/BFB. These are share-class symbols, not ticker changes or new issuers.
RECOVERED_SHARE_CLASS_SYMBOLS = {"BRK-B", "BF-B"}


def normalize_symbol(symbol: str) -> str:
    """Normalize index symbols to Yahoo's quote-symbol convention."""
    value = str(symbol).strip().upper().replace(".", "-")
    value = value.replace(" ", "")
    # The original scraper removed periods before Yahoo normalization. Recover
    # its two S&P share-class symbols from the cached membership artifact.
    return {"BRKB": "BRK-B", "BFB": "BF-B"}.get(value, value)


def asset_id(symbol: str) -> str:
    """Return the stable current quote symbol for a ticker's security."""
    value = normalize_symbol(symbol)
    # Resolve chains defensively if another alias is added later.
    visited = set()
    while value in TICKER_ALIASES and value not in visited:
        visited.add(value)
        value = TICKER_ALIASES[value][0]
    return value


def aliases() -> pd.DataFrame:
    """Versioned alias table suitable for saving with a generated panel."""
    rows = []
    for old, (current, effective) in TICKER_ALIASES.items():
        rows.append({
            "symbol": old,
            "asset_id": asset_id(current),
            "valid_from": None,
            "valid_to": (pd.Timestamp(effective) - pd.Timedelta(days=1)).date().isoformat(),
            "relationship": "same_issuer_ticker_change",
            "source": "manual reviewed mapping",
        })
    symbols = {asset_id(current) for current, _ in TICKER_ALIASES.values()}
    rows.extend({
        "symbol": symbol,
        "asset_id": symbol,
        "valid_from": None,
        "valid_to": None,
        "relationship": "canonical_symbol",
        "source": "Yahoo Finance quote symbol",
    } for symbol in sorted(symbols))
    return pd.DataFrame(rows)


def canonicalize_membership(frame: pd.DataFrame) -> pd.DataFrame:
    """Add normalized symbol and stable asset ID columns to long membership."""
    result = frame.copy()
    result["symbol"] = result["ticker"].map(normalize_symbol)
    result["asset_id"] = result["symbol"].map(asset_id)
    result["date"] = pd.to_datetime(result["date"])
    return result.drop_duplicates(["date", "asset_id"])
