"""Fixed SEC asset-growth and accrual-factor tests versus 6–1 momentum."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

try:
    from head_pit_eval import block_summary, load_dollar_volume, return_summary
    from momentum_horizon_eval import build_point_in_time_details
    from panel import load_market_data
    from sec_earnings_acceleration import annual_history_asof
except ImportError:
    from .head_pit_eval import block_summary, load_dollar_volume, return_summary
    from .momentum_horizon_eval import build_point_in_time_details
    from .panel import load_market_data
    from .sec_earnings_acceleration import annual_history_asof

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
EXTERNAL = os.path.join(ROOT, "data", "external")
DETAILS_PATH = os.path.join(DEMO, "head_pit_details.json")
FACTS_PATH = os.path.join(EXTERNAL, "sec_annual_fundamentals_v1.json")
LOG_PATH = os.path.join(DEMO, "experiment_log.json")
REPORT_JSON = os.path.join(DEMO, "sec_investment_signals_v1.json")
REPORT_MD = os.path.join(DEMO, "sec_investment_signals_v1.md")
PROTOCOL = "sec-conservative-investment-accruals-v1"
TOP_N, MIN_NAMES, COSTS, BLOCK = 20, 40, (10, 25), 6
SIGNALS = {"low_asset_growth": "Conservative asset growth", "low_accruals": "Low accruals / high cash conversion"}
SPLITS = (
    ("development", "2014-08-01", "2021-12-31"),
    ("validation", "2022-01-01", "2023-12-31"),
    ("holdout", "2024-01-01", "2026-12-31"),
    ("all", "1900-01-01", "2999-12-31"),
)


def filing_signals(company: dict | None, date: str) -> dict[str, float]:
    missing = {key: np.nan for key in SIGNALS}
    history = annual_history_asof(company, date)
    if len(history) < 2:
        return missing
    current, prior = history[-1], history[-2]
    assets, prior_assets = current.get("assets"), prior.get("assets")
    if assets is None or prior_assets is None or assets <= 0 or prior_assets <= 0:
        return missing
    result = dict(missing)
    result["low_asset_growth"] = -(assets / prior_assets - 1.0)
    cashflow, income = current.get("cashflow"), current.get("net_income")
    average_assets = (assets + prior_assets) / 2.0
    if cashflow is not None and income is not None and average_assets > 0:
        result["low_accruals"] = (cashflow - income) / average_assets
    return result


def scored_rows(details: list[dict], companies: dict) -> dict[str, list[dict]]:
    output = {key: [] for key in SIGNALS}
    for fold in details:
        names, date = list(fold["names"]), fold["date"]
        forward = np.asarray(fold["forward_return"], dtype=float)
        momentum = np.asarray(fold["scores"]["momentum_126_skip21"], dtype=float)
        scores = {key: np.full(len(names), np.nan) for key in SIGNALS}
        for index, name in enumerate(names):
            values = filing_signals(companies.get(name), date)
            for key in SIGNALS:
                scores[key][index] = values[key]
        for key in SIGNALS:
            eligible = np.flatnonzero(np.isfinite(scores[key]) & np.isfinite(momentum) & np.isfinite(forward))
            if len(eligible) >= MIN_NAMES:
                output[key].append({"date": date, "names": names, "eligible": eligible,
                                    "score": scores[key], "momentum": momentum, "forward": forward})
    return output


def _turnover(current: set[str], previous: set[str] | None) -> float:
    return 1.0 if previous is None else 2.0 * (1.0 - len(current & previous) / TOP_N)


def evaluate_rows(rows: list[dict], seed: int) -> dict:
    previous = {model: None for model in ("candidate", "momentum")}
    net = {model: {str(cost): [] for cost in COSTS} for model in previous}
    excess = {model: {str(cost): [] for cost in COSTS} for model in previous}
    paired = {str(cost): [] for cost in COSTS}
    coverage = []
    for row in rows:
        names, eligible, forward = row["names"], row["eligible"], row["forward"]
        universe = float(forward[eligible].mean())
        fold_net = {}
        for model, score in (("candidate", row["score"]), ("momentum", row["momentum"])):
            selected = eligible[np.argsort(-score[eligible], kind="stable")[:TOP_N]]
            holdings = {names[index] for index in selected}
            turnover = _turnover(holdings, previous[model])
            previous[model] = holdings
            gross = float(forward[selected].mean())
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
        coverage.append(len(eligible))
    summary = {model: {str(cost): return_summary(net[model][str(cost)], seed=seed + cost) for cost in COSTS}
               for model in net}
    tests = {str(cost): block_summary(paired[str(cost)], seed=seed + cost + 100, block=BLOCK) for cost in COSTS}
    return {"n": len(rows), "median_coverage": float(np.median(coverage)) if coverage else 0,
            "summary": summary, "paired": tests, "net_excess": excess}


def evaluate(rows_by_signal: dict, seed: int) -> dict:
    results = {}
    for model_index, (model, rows) in enumerate(rows_by_signal.items()):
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


def _append_results(lines: list[str], results: dict, cohort: str) -> None:
    lines.extend([f"## {cohort}", "", "| Signal | Split | Folds | Median names | CAGR | Sharpe | Δ vs momentum/mo (95% CI) | p+ |",
                  "|---|---|---:|---:|---:|---:|---:|---:|"])
    for model, label in SIGNALS.items():
        for split in ("development", "validation", "holdout", "all"):
            row = results.get(model, {}).get(split)
            if not row:
                continue
            stats, test = row["summary"]["candidate"]["10"], row["paired"]["10"]
            ci = test["ci95"]
            lines.append(f"| {label} | {split} | {row['n']} | {row['median_coverage']:.0f} | "
                         f"{stats['cagr']:+.2%} | {stats['sharpe']:+.2f} | "
                         f"{test['mean']:+.2%} ([{ci[0]:+.2%}, {ci[1]:+.2%}]) | {test['p_one_sided']:.3f} |")


def markdown(payload: dict) -> str:
    lines = ["# SEC conservative-investment factor screen", "",
             f"Protocol `{PROTOCOL}`; {payload['companies']} SEC companies; {payload['trials']} trials logged.",
             "Asset growth is the negative year-over-year asset change; low accruals is operating cash flow minus net income over average assets. Both use only filings dated strictly before signal day; latest filing age is capped at 550 days.",
             "Equal-weight top 20; compare with 6–1 momentum on exactly the same names/dates; 10/25 bps turnover costs.", ""]
    _append_results(lines, payload["results"], "100-name cohort")
    _append_results(lines, payload["wide_results"], "200-name cohort")
    lines.extend(["", "## Limits", "",
                  "Exploratory historical screen on previously inspected dates. A holdout-only result is not promotable; a development/validation survivor needs a separately frozen prospective test.",
                  "", "Generated files: `data/demo/sec_investment_signals_v1.json`, `data/demo/sec_investment_signals_v1.md`."])
    return "\n".join(lines) + "\n"


def main() -> None:
    if not os.path.exists(DETAILS_PATH) or not os.path.exists(FACTS_PATH):
        raise SystemExit("Run make method-search and make sec-quality first")
    with open(DETAILS_PATH) as handle:
        details = json.load(handle)["folds"]
    with open(FACTS_PATH) as handle:
        companies = json.load(handle)["companies"]
    results = evaluate(scored_rows(details, companies), 71001)
    market = load_market_data(include_outcomes=True)
    prices = market["prices"].sort_index()
    prices.index = pd.to_datetime(prices.index)
    daily = pd.DataFrame({name: np.log(prices[name] / prices[name].shift(1)) for name in prices.columns}, index=prices.index)
    wide = build_point_in_time_details(
        prices, daily, market["members_all"].reindex(index=prices.index).fillna(False).astype(bool),
        load_dollar_volume(prices), market["total_loss_returns"].reindex(index=prices.index),
        200, details[0]["date"], details[-1]["date"],
    )
    wide_results = evaluate(scored_rows(wide, companies), 72001)
    trial_count = register_trials(results)
    payload = {"protocol": PROTOCOL, "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "companies": len(companies), "results": results, "wide_results": wide_results, "trials": trial_count}
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2)
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown(payload))
    print(f"SEC investment screen: {trial_count} trials logged")
    for signal, label in SIGNALS.items():
        row = results.get(signal, {}).get("validation")
        if row:
            test = row["paired"]["10"]
            print(f"{label}: validation delta {test['mean']:+.2%}/mo, p+ {test['p_one_sided']:.3f}")
    print(f"Wrote {os.path.relpath(REPORT_MD, ROOT)}")


if __name__ == "__main__":
    main()
