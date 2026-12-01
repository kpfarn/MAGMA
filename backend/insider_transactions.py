"""Download/filter the SEC's quarterly, as-filed Insider Transactions sets."""

from __future__ import annotations

import gzip
import json
import os
import re
import time
import zipfile
import io
from datetime import datetime, timezone

import pandas as pd
import requests

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
EXTERNAL = os.path.join(ROOT, "data", "external")
ANNUAL_CIK_PATH = os.path.join(EXTERNAL, "sec_annual_fundamentals_v1.json")
CACHE_PATH = os.path.join(EXTERNAL, "sec_insider_transactions_v1.json.gz")
SOURCE_PAGE = "https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets"
PERIOD_START = (2013, 1)
PROTOCOL = "sec-as-filed-insider-transactions-v1"


def parse_period_zip(content: bytes, target_ciks: set[str], period: str) -> list[dict]:
    """Retain non-derivative open-market common-stock buys and sells."""
    archive = zipfile.ZipFile(io.BytesIO(content))
    required = {"ACCESSION_NUMBER", "FILING_DATE", "DOCUMENT_TYPE", "ISSUERCIK", "AFF10B5ONE"}
    submissions = pd.read_csv(
        archive.open("SUBMISSION.tsv"), sep="\t",
        usecols=lambda column: column in required,
        dtype={"ACCESSION_NUMBER": str, "DOCUMENT_TYPE": str, "ISSUERCIK": str},
    )
    if "AFF10B5ONE" not in submissions:
        submissions["AFF10B5ONE"] = None
    else:
        submissions["AFF10B5ONE"] = submissions["AFF10B5ONE"].astype("string")
    submissions["ISSUERCIK"] = submissions["ISSUERCIK"].str.replace(r"\D", "", regex=True).str.zfill(10)
    submissions = submissions[
        submissions["ISSUERCIK"].isin(target_ciks) & submissions["DOCUMENT_TYPE"].eq("4")
    ].copy()
    if submissions.empty:
        return []
    submissions["FILING_DATE"] = pd.to_datetime(submissions["FILING_DATE"], format="%d-%b-%Y", errors="coerce")
    submissions = submissions.dropna(subset=["FILING_DATE"])
    transactions = pd.read_csv(
        archive.open("NONDERIV_TRANS.tsv"), sep="\t",
        usecols=["ACCESSION_NUMBER", "NONDERIV_TRANS_SK", "SECURITY_TITLE", "TRANS_FORM_TYPE",
                 "TRANS_CODE", "TRANS_DATE", "TRANS_SHARES", "TRANS_PRICEPERSHARE",
                 "TRANS_ACQUIRED_DISP_CD"],
        dtype={"ACCESSION_NUMBER": str, "TRANS_FORM_TYPE": str, "TRANS_CODE": str},
        low_memory=False,
    )
    accessions = set(submissions["ACCESSION_NUMBER"])
    transactions = transactions[
        transactions["ACCESSION_NUMBER"].isin(accessions)
        & transactions["TRANS_FORM_TYPE"].eq("4")
        & transactions["TRANS_CODE"].isin(("P", "S"))
        & transactions["TRANS_ACQUIRED_DISP_CD"].isin(("A", "D"))
        & transactions["SECURITY_TITLE"].str.contains("common", case=False, na=False)
    ].copy()
    if transactions.empty:
        return []
    transactions["TRANS_SHARES"] = pd.to_numeric(transactions["TRANS_SHARES"], errors="coerce")
    transactions["TRANS_PRICEPERSHARE"] = pd.to_numeric(transactions["TRANS_PRICEPERSHARE"], errors="coerce")
    transactions = transactions.dropna(subset=["TRANS_SHARES", "TRANS_PRICEPERSHARE"])
    transactions = transactions[(transactions["TRANS_SHARES"] > 0) & (transactions["TRANS_PRICEPERSHARE"] > 0)]
    merged = transactions.merge(submissions, on="ACCESSION_NUMBER", how="inner")
    events = []
    for row in merged.itertuples(index=False):
        try:
            transaction_date = pd.to_datetime(row.TRANS_DATE, format="%d-%b-%Y", errors="coerce")
            transaction_date = None if pd.isna(transaction_date) else transaction_date.date().isoformat()
        except (TypeError, ValueError):
            transaction_date = None
        flag = None if pd.isna(row.AFF10B5ONE) else str(row.AFF10B5ONE).strip().lower()
        plan = None if flag in (None, "", "nan", "<na>") else flag in ("1", "1.0", "true")
        events.append({
            "cik": row.ISSUERCIK,
            "filing_date": row.FILING_DATE.date().isoformat(),
            "transaction_date": transaction_date,
            "code": row.TRANS_CODE,
            "value": float(row.TRANS_SHARES * row.TRANS_PRICEPERSHARE),
            "accession": row.ACCESSION_NUMBER,
            "transaction_id": str(row.NONDERIV_TRANS_SK),
            "plan_10b5_1": plan,
            "period": period,
        })
    return events


def _save(cache: dict) -> None:
    os.makedirs(EXTERNAL, exist_ok=True)
    cache["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    temp_path = CACHE_PATH + ".tmp"
    with gzip.open(temp_path, "wt", encoding="utf-8") as handle:
        json.dump(cache, handle, separators=(",", ":"))
    os.replace(temp_path, CACHE_PATH)


def _periods_from_page(user_agent: str) -> list[tuple[str, str]]:
    response = requests.get(SOURCE_PAGE, headers={"User-Agent": user_agent}, timeout=45)
    response.raise_for_status()
    links = re.findall(r'href=["\']([^"\']*_form345\.zip)', response.text, flags=re.IGNORECASE)
    periods = {}
    for link in links:
        match = re.search(r"/(\d{4})q([1-4])_form345\.zip$", link, flags=re.IGNORECASE)
        if not match:
            continue
        year, quarter = int(match.group(1)), int(match.group(2))
        if (year, quarter) >= PERIOD_START:
            period = f"{year}q{quarter}"
            periods[period] = requests.compat.urljoin(SOURCE_PAGE, link)
    return sorted(periods.items())


def load_or_fetch(target_ciks: set[str], user_agent: str) -> dict:
    if os.path.exists(CACHE_PATH):
        with gzip.open(CACHE_PATH, "rt", encoding="utf-8") as handle:
            cache = json.load(handle)
    else:
        cache = {"protocol": PROTOCOL, "source": SOURCE_PAGE, "periods": [], "events": [],
                 "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    done = set(cache.get("periods", []))
    periods = _periods_from_page(user_agent)
    for index, (period, url) in enumerate(periods, start=1):
        if period in done:
            continue
        response = None
        for attempt in range(4):
            try:
                candidate = requests.get(url, headers={"User-Agent": user_agent}, timeout=90)
                candidate.raise_for_status()
                response = candidate
                break
            except requests.RequestException:
                if attempt < 3:
                    time.sleep(1 + attempt)
        if response is None:
            print(f"Could not retrieve insider dataset {period}; leaving it for retry", flush=True)
            continue
        events = parse_period_zip(response.content, target_ciks, period)
        cache["events"].extend(events)
        cache.setdefault("periods", []).append(period)
        done.add(period)
        if len(done) % 4 == 0 or index == len(periods):
            _save(cache)
            print(f"Processed {period}: {len(events)} transactions; total={len(cache['events'])}", flush=True)
        time.sleep(0.13)
    cache["events"].sort(key=lambda row: (row["filing_date"], row["cik"], row["accession"], row["transaction_id"]))
    _save(cache)
    return cache


def main() -> None:
    if not os.path.exists(ANNUAL_CIK_PATH):
        raise SystemExit("Run make sec-quality first to build the SEC issuer CIK map")
    with open(ANNUAL_CIK_PATH) as handle:
        companies = json.load(handle).get("companies", {})
    cik_to_asset = {
        str(int(row["cik"])).zfill(10): name
        for name, row in companies.items() if row.get("cik")
    }
    user_agent = os.environ.get("SEC_USER_AGENT", "CapstoneResearch/1.0")
    cache = load_or_fetch(set(cik_to_asset), user_agent)
    print(f"Cached {len(cache['events'])} Form 4 transactions for {len(cik_to_asset)} issuer CIKs")
    print(f"Wrote {CACHE_PATH}")


if __name__ == "__main__":
    main()
