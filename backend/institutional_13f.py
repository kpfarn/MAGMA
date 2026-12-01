"""Filter SEC bulk Form 13F datasets to portfolio issuers of interest."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import time
import unicodedata
import io
from datetime import datetime, timezone

import pandas as pd
import requests

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
EXTERNAL = os.path.join(ROOT, "data", "external")
ANNUAL_PATH = os.path.join(EXTERNAL, "sec_annual_fundamentals_v1.json")
DB_PATH = os.path.join(EXTERNAL, "sec_13f_holdings_v1.sqlite")
PAGE = "https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets"
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
PROTOCOL = "sec-as-filed-13f-holdings-v1"
START_PERIOD = (2018, 3)
STOP_DATE = "2026-09-30"
LEGAL_WORDS = {"INC", "INCORPORATED", "CORP", "CORPORATION", "CO", "COMPANY", "LTD", "LIMITED", "LLC", "LP", "PLC", "THE"}


def normalize_name(value: str) -> str:
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode().upper()
    text = re.sub(r"[^A-Z0-9]+", " ", text.replace("&", " AND "))
    return " ".join(word for word in text.split() if word not in LEGAL_WORDS)


def issuer_name_map(annual_cache: dict, user_agent: str) -> dict[str, str]:
    response = requests.get(TICKERS_URL, headers={"User-Agent": user_agent}, timeout=40)
    response.raise_for_status()
    target_ciks = {str(int(row["cik"])).zfill(10) for row in annual_cache.get("companies", {}).values() if row.get("cik")}
    names: dict[str, set[str]] = {}
    for row in response.json().values():
        cik = str(int(row["cik_str"])).zfill(10)
        if cik in target_ciks:
            names.setdefault(normalize_name(row["title"]), set()).add(cik)
    # Never guess when two issuers normalize to the same text.
    return {name: next(iter(ciks)) for name, ciks in names.items() if len(ciks) == 1}


def _period_key(filename: str) -> tuple[str, datetime] | None:
    quarter = re.search(r"/(\d{4})q([1-4])_form13f\.zip$", filename, re.I)
    if quarter:
        year, q = int(quarter.group(1)), int(quarter.group(2))
        month = 1 + 3 * (q - 1)
        return f"{year}q{q}", datetime(year, month, 1)
    dated = re.search(r"/(\d{2})([a-z]{3})(\d{4})-\d{2}[a-z]{3}\d{4}_form13f\.zip$", filename, re.I)
    if dated:
        start = datetime.strptime("".join(dated.groups()), "%d%b%Y")
        return os.path.basename(filename).removesuffix("_form13f.zip"), start
    return None


def archive_list(user_agent: str) -> list[tuple[str, str]]:
    response = requests.get(PAGE, headers={"User-Agent": user_agent}, timeout=40)
    response.raise_for_status()
    links = re.findall(r'href=["\']([^"\']*_form13f\.zip)', response.text, re.I)
    items = []
    for link in links:
        parsed = _period_key(link)
        if parsed and (parsed[1].year, parsed[1].month) >= START_PERIOD and parsed[1].date().isoformat() <= STOP_DATE:
            items.append((parsed[0], requests.compat.urljoin(PAGE, link)))
    return sorted(items, key=lambda item: item[0])


def connect(path: str = DB_PATH) -> sqlite3.Connection:
    os.makedirs(EXTERNAL, exist_ok=True)
    db = sqlite3.connect(path)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=NORMAL")
    db.execute("CREATE TABLE IF NOT EXISTS processed_archives (archive TEXT PRIMARY KEY, processed_at TEXT)")
    db.execute("""CREATE TABLE IF NOT EXISTS holdings (
        report_period TEXT, filed_date TEXT, issuer_cik TEXT,
        shares REAL, value_thousands REAL, manager_count INTEGER,
        PRIMARY KEY(report_period, filed_date, issuer_cik))""")
    db.execute("CREATE INDEX IF NOT EXISTS holdings_period_filed ON holdings(report_period, filed_date)")
    db.execute("CREATE INDEX IF NOT EXISTS holdings_issuer_period ON holdings(issuer_cik, report_period)")
    return db


def _archive_member(archive, filename: str):
    """SEC archives transitioned from flat members to one directory per period."""
    expected = filename.lower()
    candidates = [
        name for name in archive.namelist()
        if name.lower() == expected or name.lower().endswith("/" + expected)
    ]
    if len(candidates) != 1:
        raise KeyError(f"Expected one {filename} member; found {candidates[:3]}")
    return archive.open(candidates[0])


def _normalize_series(series: pd.Series) -> pd.Series:
    value = series.fillna("").astype("string").str.upper().str.replace("&", " AND ", regex=False)
    value = value.str.replace(r"[^A-Z0-9]+", " ", regex=True)
    value = value.str.replace(r"\b(?:INC|INCORPORATED|CORP|CORPORATION|CO|COMPANY|LTD|LIMITED|LLC|LP|PLC|THE)\b", " ", regex=True)
    return value.str.replace(r"\s+", " ", regex=True).str.strip()


def ingest_archive(content: bytes, archive_name: str, name_to_cik: dict[str, str], db: sqlite3.Connection) -> int:
    """Filter one bulk ZIP and persist aggregated manager×issuer positions."""
    import zipfile

    archive = zipfile.ZipFile(io.BytesIO(content))
    submissions = pd.read_csv(
        _archive_member(archive, "SUBMISSION.tsv"), sep="\t",
        usecols=["ACCESSION_NUMBER", "FILING_DATE", "SUBMISSIONTYPE", "CIK", "PERIODOFREPORT"],
        dtype={"ACCESSION_NUMBER": str, "SUBMISSIONTYPE": str, "CIK": str},
    )
    submissions = submissions[submissions["SUBMISSIONTYPE"].eq("13F-HR")].copy()
    submissions["manager_cik"] = submissions["CIK"].str.replace(r"\D", "", regex=True).str.zfill(10)
    submissions["filed_date"] = pd.to_datetime(submissions["FILING_DATE"], format="%d-%b-%Y", errors="coerce")
    submissions["report_period"] = pd.to_datetime(submissions["PERIODOFREPORT"], format="%d-%b-%Y", errors="coerce")
    submissions = submissions.dropna(subset=["filed_date", "report_period"])
    metadata = submissions[["ACCESSION_NUMBER", "manager_cik", "filed_date", "report_period"]]
    records = []
    reader = pd.read_csv(
        _archive_member(archive, "INFOTABLE.tsv"), sep="\t",
        usecols=["ACCESSION_NUMBER", "NAMEOFISSUER", "TITLEOFCLASS", "CUSIP", "VALUE", "SSHPRNAMT", "SSHPRNAMTTYPE", "PUTCALL"],
        dtype={"ACCESSION_NUMBER": str, "CUSIP": str, "SSHPRNAMTTYPE": str},
        chunksize=500_000, low_memory=False,
    )
    for chunk in reader:
        chunk = chunk[chunk["ACCESSION_NUMBER"].isin(set(metadata["ACCESSION_NUMBER"]))]
        if chunk.empty:
            continue
        chunk = chunk[
            chunk["PUTCALL"].isna()
            & chunk["SSHPRNAMTTYPE"].eq("SH")
            & chunk["TITLEOFCLASS"].str.contains(r"COM|CL\s?[A-Z]|CLASS", case=False, na=False)
        ].copy()
        if chunk.empty:
            continue
        chunk["issuer_cik"] = _normalize_series(chunk["NAMEOFISSUER"]).map(name_to_cik)
        chunk = chunk.dropna(subset=["issuer_cik"])
        if chunk.empty:
            continue
        chunk["shares"] = pd.to_numeric(chunk["SSHPRNAMT"], errors="coerce")
        chunk["value_thousands"] = pd.to_numeric(chunk["VALUE"], errors="coerce")
        chunk = chunk.dropna(subset=["shares", "value_thousands"])
        chunk = chunk[(chunk["shares"] >= 0) & (chunk["value_thousands"] >= 0)]
        grouped = chunk.groupby(["ACCESSION_NUMBER", "issuer_cik"], as_index=False).agg(
            shares=("shares", "sum"), value_thousands=("value_thousands", "sum"),
        )
        grouped = grouped.merge(metadata, on="ACCESSION_NUMBER", how="inner")
        daily_totals = grouped.groupby(["report_period", "filed_date", "issuer_cik"], as_index=False).agg(
            shares=("shares", "sum"), value_thousands=("value_thousands", "sum"),
            manager_count=("manager_cik", "nunique"),
        )
        records.extend(
            (row.report_period.date().isoformat(), row.filed_date.date().isoformat(), row.issuer_cik,
             float(row.shares), float(row.value_thousands), int(row.manager_count))
            for row in daily_totals.itertuples(index=False)
        )
    with db:
        db.executemany(
            "INSERT INTO holdings VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(report_period, filed_date, issuer_cik) DO UPDATE SET "
            "shares=holdings.shares+excluded.shares, "
            "value_thousands=holdings.value_thousands+excluded.value_thousands, "
            "manager_count=holdings.manager_count+excluded.manager_count",
            records,
        )
        db.execute("INSERT OR REPLACE INTO processed_archives VALUES (?, ?)",
                   (archive_name, datetime.now(timezone.utc).isoformat(timespec="seconds")))
    return len(records)


def fetch_all(user_agent: str) -> tuple[sqlite3.Connection, dict[str, str]]:
    if not os.path.exists(ANNUAL_PATH):
        raise SystemExit("Run make sec-quality first to get the PIT issuer CIK map")
    with open(ANNUAL_PATH) as handle:
        annual = json.load(handle)
    target_ciks = {str(int(row["cik"])).zfill(10) for row in annual.get("companies", {}).values() if row.get("cik")}
    tickers_response = requests.get(TICKERS_URL, headers={"User-Agent": user_agent}, timeout=40)
    tickers_response.raise_for_status()
    title_groups: dict[str, set[str]] = {}
    for row in tickers_response.json().values():
        cik = str(int(row["cik_str"])).zfill(10)
        if cik in target_ciks:
            title_groups.setdefault(normalize_name(row["title"]), set()).add(cik)
    name_to_cik = {name: next(iter(ciks)) for name, ciks in title_groups.items() if len(ciks) == 1}
    db = connect()
    done = {row[0] for row in db.execute("SELECT archive FROM processed_archives")}
    archives = [(name, url) for name, url in archive_list(user_agent) if name not in done]
    for index, (name, url) in enumerate(archives, start=1):
        response = None
        for attempt in range(4):
            try:
                candidate = requests.get(url, headers={"User-Agent": user_agent}, timeout=180)
                candidate.raise_for_status()
                response = candidate
                break
            except requests.RequestException:
                if attempt < 3:
                    time.sleep(attempt + 1)
        if response is None:
            print(f"Failed 13F archive {name}; will retry next run", flush=True)
            continue
        count = ingest_archive(response.content, name, name_to_cik, db)
        print(f"Filtered {name}: {count:,} manager/issuer rows ({index}/{len(archives)})", flush=True)
        time.sleep(0.13)
    return db, name_to_cik


def main() -> None:
    user_agent = os.environ.get("SEC_USER_AGENT", "CapstoneResearch/1.0")
    db, name_to_cik = fetch_all(user_agent)
    archives, rows = db.execute("SELECT COUNT(*) FROM processed_archives").fetchone()[0], db.execute("SELECT COUNT(*) FROM holdings").fetchone()[0]
    print(f"Cached {archives} quarterly SEC 13F archives, {rows:,} target manager/issuer rows, "
          f"{len(name_to_cik)} exact issuer-name mappings.")
    print(f"Database: {DB_PATH}")
    db.close()


if __name__ == "__main__":
    main()
