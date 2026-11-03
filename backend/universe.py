"""Point-in-time S&P 500 membership, for a survivorship-bias-free universe.

Wikipedia keeps one revision per edit, so an old revision lists the index as it
was on that date, including companies that have since been removed.
"""

import io
import json
import os
import time
import urllib.request

import pandas as pd

try:  # flat imports when run from inside backend/
    from security_master import normalize_symbol
except ImportError:  # package import: python -m backend.universe
    from .security_master import normalize_symbol

UA = {"User-Agent": "Mozilla/5.0 (capstone-research)"}
TITLE = "List%20of%20S%26P%20500%20companies"
CACHE = os.path.join(os.path.dirname(__file__), "..", "data", "universe")


def _get(url: str) -> str:
    """GET with backoff, since Wikipedia answers bursts with 429."""
    for attempt in range(5):
        try:
            request = urllib.request.Request(url, headers=UA)
            return urllib.request.urlopen(request, timeout=30).read().decode("utf-8")
        except OSError as error:
            if getattr(error, "code", 0) != 429 or attempt == 4:
                raise
            time.sleep(5 * (attempt + 1))


def revision_on(date: str):
    """Id of the last revision made on or before `date` (yyyy-mm-dd)."""
    query = (
        "https://en.wikipedia.org/w/api.php?action=query&prop=revisions"
        f"&titles={TITLE}&rvlimit=1&rvdir=older&rvstart={date}T00:00:00Z&rvprop=ids|timestamp&format=json"
    )
    pages = json.loads(_get(query))["query"]["pages"]
    revisions = next(iter(pages.values())).get("revisions", [])
    return revisions[0]["revid"] if revisions else None


def _symbols(html: str) -> set:
    """Tickers from the constituent table (first table with a ticker column)."""
    for table in pd.read_html(io.StringIO(html)):
        column = next((c for c in table.columns if "ticker" in str(c).lower() or "symbol" in str(c).lower()), None)
        if column:
            return {normalize_symbol(s) for s in table[column].dropna()}
    return set()


def constituents_on(date: str) -> set:
    """Tickers in the index as of `date` (yyyy-mm-dd)."""
    revision = revision_on(date)
    if revision is None:
        return set()
    return _symbols(_get(f"https://en.wikipedia.org/w/index.php?oldid={revision}"))


def membership() -> pd.DataFrame:
    """The cached date,ticker membership timeline."""
    frame = pd.read_csv(os.path.join(CACHE, "membership.csv"), parse_dates=["date"])
    frame["ticker"] = frame["ticker"].map(normalize_symbol)
    frame = frame.drop_duplicates(["date", "ticker"]).sort_values(["date", "ticker"])
    return frame


def quarter_dates(start: str, end: str, months: int = 3) -> list:
    """Snapshot dates every `months` months from `start` to `end`."""
    year, month = int(start[:4]), int(start[5:7])
    dates = []
    while f"{year:04d}-{month:02d}-01" <= end:
        dates.append(f"{year:04d}-{month:02d}-01")
        month += months
        if month > 12:
            year, month = year + 1, month - 12
    return dates


def snapshot(date: str) -> set:
    """Constituents on `date`, cached on disk after the first fetch."""
    path = os.path.join(CACHE, f"{date}.json")
    if os.path.exists(path):
        with open(path) as handle:
            return set(json.load(handle))
    members = constituents_on(date)
    os.makedirs(CACHE, exist_ok=True)
    with open(path, "w") as handle:
        json.dump(sorted(members), handle)
    time.sleep(1.5)
    return members


def build(start="2013-01-01", end="2026-10-01", months=3) -> int:
    """Write date,ticker membership rows; return how many were written."""
    rows = [(d, t) for d in quarter_dates(start, end, months) for t in snapshot(d)]
    os.makedirs(CACHE, exist_ok=True)
    with open(os.path.join(CACHE, "membership.csv"), "w") as handle:
        handle.write("date,ticker\n")
        handle.writelines(f"{d},{t}\n" for d, t in rows)
    return len(rows)


if __name__ == "__main__":
    print(build())
