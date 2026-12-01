"""Point-in-time SEC insider-buy flow screen versus 6–1 momentum."""

from __future__ import annotations

import bisect
import gzip
import json
import os
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

try:
    from formulas import log_returns
    from head_pit_eval import block_summary, load_dollar_volume, return_summary
    from momentum_horizon_eval import build_point_in_time_details
    from panel import load_market_data
except ImportError:
    from .formulas import log_returns
    from .head_pit_eval import block_summary, load_dollar_volume, return_summary
    from .momentum_horizon_eval import build_point_in_time_details
    from .panel import load_market_data

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
EXTERNAL = os.path.join(ROOT, "data", "external")
INSIDER_PATH = os.path.join(EXTERNAL, "sec_insider_transactions_v1.json.gz")
ANNUAL_PATH = os.path.join(EXTERNAL, "sec_annual_fundamentals_v1.json")
DETAILS_PATH = os.path.join(DEMO, "head_pit_details.json")
LOG_PATH = os.path.join(DEMO, "experiment_log.json")
REPORT_JSON = os.path.join(DEMO, "insider_signals_v1.json")
REPORT_MD = os.path.join(DEMO, "insider_signals_v1.md")
PROTOCOL = "sec-insider-open-market-flow-v1"
TOP_N, WINDOW_DAYS, MIN_NAMES = 20, 180, 40
COSTS, BLOCK = (10, 25), 6
SIGNALS = {
    "buy_flow_adv": "Open-market buys / 63-day dollar volume",
    "net_flow_adv": "Net buys less sells / 63-day dollar volume",
    "net_filing_count": "Net buy/sell filing count",
}
SPLITS = (
    ("development", "2014-08-01", "2021-12-31"),
    ("validation", "2022-01-01", "2023-12-31"),
    ("holdout", "2024-01-01", "2026-12-31"),
    ("all", "1900-01-01", "2999-12-31"),
)


def index_events(events: list[dict]) -> dict[str, tuple[list[str], list[dict]]]:
    grouped: dict[str, list[dict]] = {}
    for row in events:
        grouped.setdefault(row["cik"], []).append(row)
    indexed = {}
    for cik, rows in grouped.items():
        ordered = sorted(rows, key=lambda item: item["filing_date"])
        indexed[cik] = ([row["filing_date"] for row in ordered], ordered)
    return indexed


def insider_features(indexed: dict, cik: str | None, signal_date: str, average_dollar_volume: float) -> dict[str, float]:
    """Aggregate filings disclosed in the 180 calendar days before signal."""
    zero = {key: 0.0 for key in SIGNALS}
    if not cik or cik not in indexed or not np.isfinite(average_dollar_volume) or average_dollar_volume <= 0:
        return zero
    dates, rows = indexed[cik]
    cutoff = (pd.Timestamp(signal_date) - pd.Timedelta(days=WINDOW_DAYS)).date().isoformat()
    left, right = bisect.bisect_left(dates, cutoff), bisect.bisect_left(dates, signal_date)
    buys, sells = 0.0, 0.0
    buy_accessions, sell_accessions = set(), set()
    for row in rows[left:right]:
        if row.get("plan_10b5_1") is True:
            continue
        value = float(row.get("value", 0.0))
        if row["code"] == "P":
            buys += value
            buy_accessions.add(row["accession"])
        elif row["code"] == "S":
            sells += value
            sell_accessions.add(row["accession"])
    scale = average_dollar_volume * 63.0
    return {
        "buy_flow_adv": buys / scale,
        "net_flow_adv": (buys - sells) / scale,
        "net_filing_count": float(len(buy_accessions) - len(sell_accessions)),
    }


def build_rows(details: list[dict], indexed: dict, cik_by_name: dict,
               dollar_volume: pd.DataFrame) -> dict[str, list[dict]]:
    output = {key: [] for key in SIGNALS}
    for fold in details:
        date, names = fold["date"], list(fold["names"])
        pos = dollar_volume.index.get_indexer([pd.Timestamp(date)])[0]
        if pos < 62:
            continue
        adv = dollar_volume.iloc[pos - 62 : pos + 1].mean(axis=0).reindex(names)
        scores = {key: np.zeros(len(names), dtype=float) for key in SIGNALS}
        for i, name in enumerate(names):
            values = insider_features(indexed, cik_by_name.get(name), date, float(adv.iloc[i]))
            for key in SIGNALS:
                scores[key][i] = values[key]
        momentum = np.asarray(fold["scores"]["momentum_126_skip21"], dtype=float)
        forward = np.asarray(fold["forward_return"], dtype=float)
        eligible = np.flatnonzero(np.isfinite(momentum) & np.isfinite(forward))
        if len(eligible) < MIN_NAMES:
            continue
        for key in SIGNALS:
            output[key].append({"date": date, "names": names, "eligible": eligible,
                                "score": scores[key], "momentum": momentum, "forward": forward})
    return output


def _turnover(current: set[str], previous: set[str] | None) -> float:
    return 1.0 if previous is None else 2.0 * (1.0 - len(current & previous) / TOP_N)


def evaluate_rows(rows: list[dict], seed: int) -> dict:
    previous = {model: None for model in (*SIGNALS, "momentum")}
    net = {model: {str(cost): [] for cost in COSTS} for model in previous}
    excess = {model: {str(cost): [] for cost in COSTS} for model in previous}
    paired = {model: {str(cost): [] for cost in COSTS} for model in SIGNALS}
    for fold in rows:
        eligible, names, forward = fold["eligible"], fold["names"], fold["forward"]
        universe = float(forward[eligible].mean())
        fold_net = {}
        for model in (*SIGNALS, "momentum"):
            score = fold["score"] if model in SIGNALS else fold["momentum"]
            # Insider information is primary. Use momentum only to break ties
            # for issuers with identical/zero disclosed trading activity.
            order = np.lexsort((-fold["momentum"][eligible], -score[eligible]))
            chosen = eligible[order[:TOP_N]]
            holdings = {names[index] for index in chosen}
            turnover = _turnover(holdings, previous[model])
            previous[model] = holdings
            gross = float(forward[chosen].mean())
            fold_net[model] = {}
            for cost in COSTS:
                key = str(cost)
                value = gross - turnover * cost / 10000.0
                net[model][key].append(value)
                excess[model][key].append(value - universe)
                fold_net[model][key] = value
        for model in SIGNALS:
            for cost in COSTS:
                key = str(cost)
                paired[model][key].append(fold_net[model][key] - fold_net["momentum"][key])
    summary = {
        model: {str(cost): return_summary(net[model][str(cost)], seed=seed + cost) for cost in COSTS}
        for model in net
    }
    tests = {
        model: {str(cost): block_summary(paired[model][str(cost)], seed=seed + 100 + cost, block=BLOCK)
                for cost in COSTS}
        for model in SIGNALS
    }
    return {"n": len(rows), "summary": summary, "tests": tests, "net_excess": excess}


def evaluate(rows_by_model: dict, seed: int) -> dict:
    results = {}
    for model_index, (model, rows) in enumerate(rows_by_model.items()):
        results[model] = {}
        for split_index, (split, start, end) in enumerate(SPLITS):
            selected = [row for row in rows if start <= row["date"] <= end]
            if selected:
                results[model][split] = evaluate_rows(selected, seed + model_index * 100 + split_index * 10)
    return results


def register_trials(results: dict) -> int:
    if not os.path.exists(LOG_PATH):
        return 0
    with open(LOG_PATH) as handle:
        log = json.load(handle)
    trials = log.setdefault("trials", [])
    known = {item.get("id") for item in trials}
    for model, label in SIGNALS.items():
        identifier = f"{PROTOCOL}:{model}"
        full = results.get(model, {}).get("all")
        if identifier in known or not full:
            continue
        values = np.asarray(full["net_excess"][model]["10"], dtype=float)
        sd = float(values.std(ddof=1)) if len(values) > 1 else 0.0
        trials.append({"id": identifier, "family": PROTOCOL, "scope": PROTOCOL,
                       "model": model, "label": label, "folds": full["n"],
                       "sharpe": float(values.mean() / sd) if sd > 0 else 0.0,
                       "mean_excess": float(values.mean()) if len(values) else 0.0})
        known.add(identifier)
    with open(LOG_PATH, "w") as handle:
        json.dump(log, handle, indent=2)
        handle.write("\n")
    return len(trials)


def markdown(payload: dict) -> str:
    lines = [
        "# SEC insider-purchase signal screen", "",
        f"Protocol `{PROTOCOL}`; {payload['folds']} 100-name and {payload['wide_folds']} 200-name PIT folds; "
        f"{payload['event_count']} filtered open-market transactions; {payload['trials']} trials logged.",
        "Source is the SEC's quarterly as-filed Insider Transactions Data Sets (Form 4). Only non-derivative common-stock transaction codes P/S are included. Filings are available strictly after filing date; lookback is 180 calendar days. Transactions flagged as 10b5-1 are excluded where the data set supplies that flag; older blank flags remain unknown.",
        "Insider dollar flow is divided by 63-day average dollar volume from adjusted close × reported volume. Momentum breaks ties for equal insider scores; costs 10/25 bps. Volume split-adjustment remains a known proxy limitation.",
        "",
        "| Cohort | Split | Signal | Folds | Candidate CAGR | Sharpe | Δ vs momentum/mo (95% CI) | p+ |",
        "|---|---|---|---:|---:|---:|---:|---:|",
    ]
    for cohort, results in (("100 names", payload["results"]), ("200 names", payload["wide_results"])):
        for model, label in SIGNALS.items():
            for split in ("development", "validation", "holdout", "all"):
                section = results.get(model, {}).get(split)
                if not section:
                    continue
                candidate = section["summary"][model]["10"]
                test = section["tests"][model]["10"]
                ci = test["ci95"]
                lines.append(f"| {cohort} | {split} | {label} | {section['n']} | "
                             f"{candidate['cagr']:+.2%} | {candidate['sharpe']:+.2f} | "
                             f"{test['mean']:+.2%} ([{ci[0]:+.2%}, {ci[1]:+.2%}]) | {test['p_one_sided']:.3f} |")
    lines.extend(["", "## Limits", "",
                  "This is exploratory and uses historical dates previously inspected by other project work. A signal must improve in development and validation and survive the wider cohort before a new prospective ledger is warranted. These are insider-flow predictors, not analyst revisions.",
                  "", "Generated files: `data/demo/insider_signals_v1.json`, `data/demo/insider_signals_v1.md`."])
    return "\n".join(lines) + "\n"


def main() -> None:
    for path in (INSIDER_PATH, ANNUAL_PATH, DETAILS_PATH):
        if not os.path.exists(path):
            raise SystemExit("Run make insider-transactions, make sec-quality, and make method-search first")
    with gzip.open(INSIDER_PATH, "rt", encoding="utf-8") as handle:
        insider_cache = json.load(handle)
    with open(ANNUAL_PATH) as handle:
        annual = json.load(handle)
    with open(DETAILS_PATH) as handle:
        details = json.load(handle)["folds"]
    cik_by_name = {name: str(int(row["cik"])).zfill(10)
                   for name, row in annual.get("companies", {}).items() if row.get("cik")}
    events_by_cik = index_events(insider_cache.get("events", []))
    market = load_market_data(include_outcomes=True)
    prices = market["prices"].sort_index()
    prices.index = pd.to_datetime(prices.index)
    dollar_volume = load_dollar_volume(prices)
    base_rows = build_rows(details, events_by_cik, cik_by_name, dollar_volume)
    results = evaluate(base_rows, 91001)
    daily = pd.DataFrame({name: log_returns(prices[name]) for name in prices.columns}, index=prices.index)
    wide = build_point_in_time_details(
        prices, daily, market["members_all"].reindex(index=prices.index).fillna(False).astype(bool),
        dollar_volume, market["total_loss_returns"].reindex(index=prices.index),
        200, details[0]["date"], details[-1]["date"],
    )
    wide_rows = build_rows(wide, events_by_cik, cik_by_name, dollar_volume)
    wide_results = evaluate(wide_rows, 92001)
    trials = register_trials(results)
    payload = {"protocol": PROTOCOL, "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "folds": next(iter(results.values())).get("all", {}).get("n", 0),
               "wide_folds": next(iter(wide_results.values())).get("all", {}).get("n", 0),
               "event_count": len(insider_cache.get("events", [])), "trials": trials,
               "results": results, "wide_results": wide_results}
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2)
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown(payload))
    print(f"Insider signal screen: {len(insider_cache['events'])} transactions; {trials} trials")
    for model, label in SIGNALS.items():
        row = results.get(model, {}).get("validation")
        if row:
            test = row["tests"][model]["10"]
            print(f"{label}: validation Δ {test['mean']:+.2%}/mo, p+ {test['p_one_sided']:.3f}")
    print(f"Wrote {os.path.relpath(REPORT_MD, ROOT)}")


if __name__ == "__main__":
    main()
