"""Test filing-lagged institutional ownership changes from SEC 13F data."""

from __future__ import annotations

import json
import os
import sqlite3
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
ANNUAL_PATH = os.path.join(EXTERNAL, "sec_annual_fundamentals_v1.json")
DB_PATH = os.path.join(EXTERNAL, "sec_13f_holdings_v1.sqlite")
DETAILS_PATH = os.path.join(DEMO, "head_pit_details.json")
LOG_PATH = os.path.join(DEMO, "experiment_log.json")
REPORT_JSON = os.path.join(DEMO, "institutional_13f_v1.json")
REPORT_MD = os.path.join(DEMO, "institutional_13f_v1.md")
PROTOCOL = "sec-13f-institutional-ownership-change-v1"
TOP_N, COSTS, BLOCK = 20, (10, 25), 6
AVAILABILITY_LAG_DAYS = 45
MODELS = ("institutional_value_flow", "manager_breadth_change")
LABELS = {
    "institutional_value_flow": "Price-adjusted institutional-value flow",
    "manager_breadth_change": "Change in reporting-manager breadth",
}
SPLITS = (
    ("development", "2014-08-01", "2021-12-31"),
    ("validation", "2022-01-01", "2023-12-31"),
    ("holdout", "2024-01-01", "2026-12-31"),
    ("all", "1900-01-01", "2999-12-31"),
)


def holdings_snapshot(db: sqlite3.Connection, signal_date: str) -> tuple[str | None, str | None, dict, dict]:
    """Aggregate only reports actually filed before signal, with 45-day aging."""
    cutoff = (pd.Timestamp(signal_date) - pd.Timedelta(days=AVAILABILITY_LAG_DAYS)).date().isoformat()
    periods = [row[0] for row in db.execute(
        "SELECT DISTINCT report_period FROM holdings WHERE report_period <= ? AND filed_date < ? ORDER BY report_period",
        (cutoff, signal_date),
    )]
    if len(periods) < 2:
        return None, None, {}, {}
    current_period, previous_period = periods[-1], periods[-2]

    def aggregate(period: str) -> dict[str, tuple[float, float, int]]:
        rows = db.execute(
            "SELECT issuer_cik, SUM(shares), SUM(value_thousands), SUM(manager_count) "
            "FROM holdings WHERE report_period=? AND filed_date < ? GROUP BY issuer_cik",
            (period, signal_date),
        )
        return {cik: (float(shares or 0.0), float(value or 0.0), int(managers or 0))
                for cik, shares, value, managers in rows}

    return current_period, previous_period, aggregate(current_period), aggregate(previous_period)


def _prices_at_or_before(prices: pd.DataFrame, date: str) -> pd.Series:
    position = prices.index.searchsorted(pd.Timestamp(date), side="right") - 1
    if position < 0:
        return pd.Series(dtype=float)
    return prices.iloc[position]


def ownership_scores(names: list[str], cik_by_name: dict[str, str], current: dict,
                     previous: dict, current_period: str, previous_period: str,
                     current_prices: pd.Series, previous_prices: pd.Series) -> dict[str, np.ndarray]:
    scores = {model: np.zeros(len(names), dtype=float) for model in MODELS}
    for index, name in enumerate(names):
        cik = cik_by_name.get(name)
        if cik is None:
            continue
        cur_shares, cur_value, cur_managers = current.get(cik, (0.0, 0.0, 0))
        prev_shares, prev_value, prev_managers = previous.get(cik, (0.0, 0.0, 0))
        price_now = current_prices.get(name)
        price_before = previous_prices.get(name)
        if cur_value > 0 and prev_value > 0 and price_now and price_before:
            expected_prior_value = prev_value * price_now / price_before
            if expected_prior_value > 0:
                flow = (cur_value - expected_prior_value) / expected_prior_value
                scores["institutional_value_flow"][index] = float(np.clip(flow, -5.0, 5.0))
        elif cur_value > 0 and prev_value <= 0:
            scores["institutional_value_flow"][index] = 1.0
        if prev_managers > 0:
            breadth = (cur_managers - prev_managers) / prev_managers
        else:
            breadth = 1.0 if cur_managers > 0 else 0.0
        scores["manager_breadth_change"][index] = float(np.clip(breadth, -5.0, 5.0))
    return scores


def build_rows(details: list[dict], db: sqlite3.Connection, cik_by_name: dict[str, str],
               prices: pd.DataFrame) -> dict[str, list[dict]]:
    output = {model: [] for model in MODELS}
    for fold in details:
        date, names = fold["date"], list(fold["names"])
        current_period, previous_period, current, previous = holdings_snapshot(db, date)
        if current_period is None:
            continue
        current_prices = _prices_at_or_before(prices, current_period)
        previous_prices = _prices_at_or_before(prices, previous_period)
        scores = ownership_scores(names, cik_by_name, current, previous,
                                  current_period, previous_period, current_prices, previous_prices)
        momentum = np.asarray(fold["scores"]["momentum_126_skip21"], dtype=float)
        forward = np.asarray(fold["forward_return"], dtype=float)
        eligible = np.flatnonzero(np.isfinite(momentum) & np.isfinite(forward))
        if len(eligible) < 2 * TOP_N:
            continue
        for model in MODELS:
            output[model].append({"date": date, "names": names, "eligible": eligible,
                                  "score": scores[model], "momentum": momentum, "forward": forward,
                                  "report_period": current_period})
    return output


def _turnover(current: set[str], previous: set[str] | None) -> float:
    return 1.0 if previous is None else 2.0 * (1.0 - len(current & previous) / TOP_N)


def evaluate_rows(rows: list[dict], seed: int) -> dict:
    previous = {model: None for model in ("candidate", "momentum")}
    net = {model: {str(cost): [] for cost in COSTS} for model in previous}
    excess = {model: {str(cost): [] for cost in COSTS} for model in previous}
    paired = {str(cost): [] for cost in COSTS}
    for row in rows:
        eligible, names, forward = row["eligible"], row["names"], row["forward"]
        universe = float(forward[eligible].mean())
        fold_net = {}
        for model, score in (("candidate", row["score"]), ("momentum", row["momentum"])):
            # Momentum breaks ties when no change in reported institutional ownership.
            order = np.lexsort((-row["momentum"][eligible], -score[eligible]))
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
        for cost in COSTS:
            key = str(cost)
            paired[key].append(fold_net["candidate"][key] - fold_net["momentum"][key])
    summary = {model: {str(cost): return_summary(net[model][str(cost)], seed=seed + cost)
                       for cost in COSTS} for model in net}
    tests = {str(cost): block_summary(paired[str(cost)], seed=seed + 100 + cost, block=BLOCK)
             for cost in COSTS}
    return {"n": len(rows), "summary": summary, "tests": tests, "net_excess": excess}


def evaluate(rows_by_model: dict[str, list[dict]], seed: int) -> dict:
    result = {}
    for model_index, (model, rows) in enumerate(rows_by_model.items()):
        result[model] = {}
        for split_index, (split, start, end) in enumerate(SPLITS):
            selected = [row for row in rows if start <= row["date"] <= end]
            if selected:
                result[model][split] = evaluate_rows(selected, seed + model_index * 100 + split_index * 10)
    return result


def register_trials(results: dict) -> int:
    if not os.path.exists(LOG_PATH):
        return 0
    with open(LOG_PATH) as handle:
        log = json.load(handle)
    trials = log.setdefault("trials", [])
    known = {row.get("id") for row in trials}
    for model, label in LABELS.items():
        identifier = f"{PROTOCOL}:{model}"
        full = results.get(model, {}).get("all")
        if identifier in known or not full:
            continue
        values = np.asarray(full["net_excess"]["candidate"]["10"], dtype=float)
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
    lines = ["# SEC 13F institutional ownership-change screen", "",
             f"Protocol `{PROTOCOL}`; {payload['folds']} 100-name and {payload['wide_folds']} 200-name folds; "
             f"{payload['manager_issuer_rows']:,} aggregated 13F issuer-report records; {payload['trials']} trials logged.",
             "As-filed original 13F-HR submissions only (amendments excluded); filings are used strictly after filing date. "
             "A 45-day report-period lag is required. Issuer names are normalized to the SEC ticker/CIK list; unmatched names are omitted.",
             "Signals are changes in reported institutional positions, not analyst recommendations. Dollar-flow change is adjusted for issuer price return; costs are 10/25 bps.", "",
             "| Cohort | Split | Signal | Folds | Candidate CAGR | Sharpe | Δ vs momentum/mo (95% CI) | p+ |",
             "|---|---|---|---:|---:|---:|---:|---:|"]
    for cohort, results in (("100 names", payload["results"]), ("200 names", payload["wide_results"])):
        for model, label in LABELS.items():
            for split in ("development", "validation", "holdout", "all"):
                row = results.get(model, {}).get(split)
                if not row:
                    continue
                candidate, test = row["summary"]["candidate"]["10"], row["tests"]["10"]
                ci = test["ci95"]
                lines.append(f"| {cohort} | {split} | {label} | {row['n']} | "
                             f"{candidate['cagr']:+.2%} | {candidate['sharpe']:+.2f} | "
                             f"{test['mean']:+.2%} ([{ci[0]:+.2%}, {ci[1]:+.2%}]) | {test['p_one_sided']:.3f} |")
    lines.extend(["", "## Limits", "",
                  "13F captures long institutional holdings, is filed with a delay, and omits short positions. Name mapping and late-report coverage can be incomplete. This is an exploratory screen on previously inspected return dates; holdout-only performance is not promotable.",
                  "", "Generated files: `data/demo/institutional_13f_v1.json`, `data/demo/institutional_13f_v1.md`."])
    return "\n".join(lines) + "\n"


def main() -> None:
    if not os.path.exists(DB_PATH) or not os.path.exists(ANNUAL_PATH) or not os.path.exists(DETAILS_PATH):
        raise SystemExit("Run make institutional-13f, make sec-quality, and make method-search first")
    with open(ANNUAL_PATH) as handle:
        annual = json.load(handle)
    cik_by_name = {name: str(int(row["cik"])).zfill(10)
                   for name, row in annual.get("companies", {}).items() if row.get("cik")}
    with open(DETAILS_PATH) as handle:
        details = json.load(handle)["folds"]
    market = load_market_data(include_outcomes=True)
    prices = market["prices"].sort_index()
    prices.index = pd.to_datetime(prices.index)
    dollar_volume = load_dollar_volume(prices)
    db = sqlite3.connect(DB_PATH)
    base_rows = build_rows(details, db, cik_by_name, prices)
    results = evaluate(base_rows, 101001)
    daily = pd.DataFrame({name: log_returns(prices[name]) for name in prices.columns}, index=prices.index)
    wide = build_point_in_time_details(
        prices, daily, market["members_all"].reindex(index=prices.index).fillna(False).astype(bool),
        dollar_volume, market["total_loss_returns"].reindex(index=prices.index),
        200, details[0]["date"], details[-1]["date"],
    )
    wide_rows = build_rows(wide, db, cik_by_name, prices)
    wide_results = evaluate(wide_rows, 102001)
    manager_rows = db.execute("SELECT COUNT(*) FROM holdings").fetchone()[0]
    db.close()
    trials = register_trials(results)
    fold_count = next(iter(results.values())).get("all", {}).get("n", 0)
    wide_fold_count = next(iter(wide_results.values())).get("all", {}).get("n", 0)
    payload = {"protocol": PROTOCOL, "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "folds": fold_count, "wide_folds": wide_fold_count, "manager_issuer_rows": manager_rows,
               "results": results, "wide_results": wide_results, "trials": trials}
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2)
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown(payload))
    print(f"13F ownership screen: folds100={fold_count}, folds200={wide_fold_count}, {manager_rows:,} records")
    for model, label in LABELS.items():
        row = results.get(model, {}).get("validation")
        if row:
            test = row["tests"]["10"]
            print(f"{label}: validation Δ {test['mean']:+.2%}/mo, p+ {test['p_one_sided']:.3f}")
    print(f"Wrote {os.path.relpath(REPORT_MD, ROOT)}")


if __name__ == "__main__":
    main()
