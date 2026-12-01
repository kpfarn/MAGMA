"""Filing-dated SEC earnings-acceleration signals versus 6-1 momentum.

This local-data experiment uses only annual CompanyFacts already cached by the
SEC-quality screen. It is not analyst-consensus surprise: changes in reported
growth/profitability are point-in-time proxies. A filing dated on the signal
date is excluded because CompanyFacts does not provide filing time-of-day.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

try:  # flat imports when run from backend/
    from head_pit_eval import block_summary, return_summary
except ImportError:  # package import
    from .head_pit_eval import block_summary, return_summary


ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
FUNDAMENTALS_PATH = os.path.join(ROOT, "data", "external", "sec_annual_fundamentals_v1.json")
DETAILS_PATH = os.path.join(DEMO, "head_pit_details.json")
LOG_PATH = os.path.join(DEMO, "experiment_log.json")
REPORT_JSON = os.path.join(DEMO, "sec_earnings_acceleration_v1.json")
REPORT_MD = os.path.join(DEMO, "sec_earnings_acceleration_v1.md")
PROTOCOL = "sec-filed-annual-acceleration-v1"
TOP_N = 20
COSTS = (10, 25)
MIN_NAMES = 40
MAX_STALENESS_DAYS = 550
BOOTSTRAP_BLOCK = 6
SIGNALS = {
    "revenue_growth_acceleration": "Revenue-growth acceleration",
    "operating_margin_change": "Operating-margin improvement",
    "roa_change": "Earnings/assets improvement",
}
SPLITS = (
    ("development", "2014-08-01", "2021-12-31"),
    ("validation", "2022-01-01", "2023-12-31"),
    ("holdout", "2024-01-01", "2026-12-31"),
    ("all", "1900-01-01", "2999-12-31"),
)


def annual_history_asof(company: dict | None, signal_date: str) -> list[dict]:
    """One latest available filing per fiscal year-end, strictly before signal."""
    if not company:
        return []
    point = pd.Timestamp(signal_date)
    by_end: dict[pd.Timestamp, dict] = {}
    for row in company.get("records", []):
        try:
            filed = pd.Timestamp(row["filed"])
            end = pd.Timestamp(row["end"])
        except (KeyError, ValueError, TypeError):
            continue
        if filed >= point or end >= point:
            continue
        previous = by_end.get(end)
        if previous is None or pd.Timestamp(row["filed"]) > pd.Timestamp(previous["filed"]):
            by_end[end] = row
    history = [by_end[end] for end in sorted(by_end)]
    if not history or (point - pd.Timestamp(history[-1]["filed"])).days > MAX_STALENESS_DAYS:
        return []
    return history


def acceleration_features(company: dict | None, signal_date: str) -> dict[str, float]:
    history = annual_history_asof(company, signal_date)
    missing = {key: np.nan for key in SIGNALS}
    if len(history) < 2:
        return missing
    current, prior = history[-1], history[-2]
    current_revenue, prior_revenue = current.get("revenue"), prior.get("revenue")
    if (
        current_revenue is None or prior_revenue is None
        or current_revenue <= 0 or prior_revenue <= 0
    ):
        return missing

    current_growth = current_revenue / prior_revenue - 1.0
    result = dict(missing)
    if len(history) >= 3:
        earlier_revenue = history[-3].get("revenue")
        if earlier_revenue is not None and earlier_revenue > 0:
            prior_growth = prior_revenue / earlier_revenue - 1.0
            result["revenue_growth_acceleration"] = current_growth - prior_growth

    current_operating = current.get("operating_income")
    prior_operating = prior.get("operating_income")
    if current_operating is not None and prior_operating is not None:
        result["operating_margin_change"] = (
            current_operating / current_revenue - prior_operating / prior_revenue
        )

    current_income, current_assets = current.get("net_income"), current.get("assets")
    prior_income, prior_assets = prior.get("net_income"), prior.get("assets")
    if (
        current_income is not None and prior_income is not None
        and current_assets is not None and prior_assets is not None
        and current_assets > 0 and prior_assets > 0
    ):
        result["roa_change"] = current_income / current_assets - prior_income / prior_assets
    return result


def matched_signal_rows(details: list[dict], companies: dict) -> dict[str, list[dict]]:
    by_signal = {key: [] for key in SIGNALS}
    for fold in details:
        date = fold["date"]
        names = list(fold["names"])
        features = {
            signal: np.full(len(names), np.nan, dtype=float)
            for signal in SIGNALS
        }
        for index, name in enumerate(names):
            values = acceleration_features(companies.get(name), date)
            for signal in SIGNALS:
                features[signal][index] = values[signal]
        baseline = np.asarray(fold["scores"]["momentum_126_skip21"], dtype=float)
        forward = np.asarray(fold["forward_return"], dtype=float)
        for signal in SIGNALS:
            eligible = np.flatnonzero(
                np.isfinite(features[signal]) & np.isfinite(baseline) & np.isfinite(forward)
            )
            if len(eligible) < MIN_NAMES:
                continue
            by_signal[signal].append({
                "date": date,
                "names": names,
                "eligible": eligible,
                "signal": features[signal],
                "momentum": baseline,
                "forward": forward,
            })
    return by_signal


def _turnover(chosen: set[str], previous: set[str] | None) -> float:
    return 1.0 if previous is None else 2.0 * (1.0 - len(chosen & previous) / TOP_N)


def model_returns(rows: list[dict], *, seed: int) -> dict:
    models = ["candidate", "matched_momentum"]
    previous: dict[str, set[str] | None] = {model: None for model in models}
    output = {
        model: {str(cost): [] for cost in COSTS}
        for model in models
    }
    net_excess = {model: {str(cost): [] for cost in COSTS} for model in models}
    differences = {str(cost): [] for cost in COSTS}
    coverage = []
    for row in rows:
        names, eligible, forward = row["names"], row["eligible"], row["forward"]
        universe_mean = float(np.mean(forward[eligible]))
        picked = {}
        for model, score in (("candidate", row["signal"]), ("matched_momentum", row["momentum"])):
            chosen_indices = eligible[np.argsort(-score[eligible], kind="stable")[:TOP_N]]
            chosen_names = {names[index] for index in chosen_indices}
            traded = _turnover(chosen_names, previous[model])
            previous[model] = chosen_names
            picked[model] = float(np.mean(forward[chosen_indices]))
            for cost in COSTS:
                net = picked[model] - traded * cost / 10000.0
                output[model][str(cost)].append(net)
                net_excess[model][str(cost)].append(net - universe_mean)
        coverage.append(len(eligible))
        for cost in COSTS:
            differences[str(cost)].append(
                output["candidate"][str(cost)][-1] - output["matched_momentum"][str(cost)][-1]
            )

    summary = {}
    for model in models:
        summary[model] = {
            str(cost): return_summary(output[model][str(cost)], seed=seed + cost)
            for cost in COSTS
        }
    paired = {
        str(cost): block_summary(
            differences[str(cost)], seed=seed + 100 + cost, block=BOOTSTRAP_BLOCK,
        )
        for cost in COSTS
    }
    return {
        "n": len(rows),
        "median_coverage": float(np.median(coverage)) if coverage else 0.0,
        "minimum_coverage": int(min(coverage)) if coverage else 0,
        "summary": summary,
        "net_excess": net_excess,
        "paired_difference_vs_momentum": paired,
    }


def evaluate(by_signal: dict[str, list[dict]]) -> dict:
    result = {}
    for signal_index, (signal, rows) in enumerate(by_signal.items()):
        signal_result = {}
        for split_index, (split, start, end) in enumerate(SPLITS):
            selected = [row for row in rows if start <= row["date"] <= end]
            if selected:
                signal_result[split] = model_returns(
                    selected, seed=29001 + signal_index * 100 + split_index * 10,
                )
        result[signal] = signal_result
    return result


def register_trials(results: dict, by_signal: dict[str, list[dict]]) -> int:
    if not os.path.exists(LOG_PATH):
        return 0
    with open(LOG_PATH) as handle:
        log = json.load(handle)
    trials = log.setdefault("trials", [])
    known = {row.get("id") for row in trials}
    for signal in SIGNALS:
        identifier = f"{PROTOCOL}:{signal}"
        if identifier in known:
            continue
        all_result = results[signal].get("all")
        if not all_result:
            continue
        values = np.asarray(all_result["net_excess"]["candidate"]["10"], dtype=float)
        std = float(values.std(ddof=1)) if len(values) > 1 else 0.0
        trials.append({
            "id": identifier,
            "family": PROTOCOL,
            "scope": PROTOCOL,
            "model": signal,
            "label": SIGNALS[signal],
            "folds": all_result["n"],
            "sharpe": float(values.mean() / std) if std > 0 else 0.0,
            "mean_excess": float(values.mean()) if len(values) else 0.0,
        })
        known.add(identifier)
    with open(LOG_PATH, "w") as handle:
        json.dump(log, handle, indent=2)
        handle.write("\n")
    return len(trials)


def _pct(value: float | None) -> str:
    return "—" if value is None else f"{value:+.2%}"


def markdown(payload: dict) -> str:
    lines = [
        "# SEC annual earnings-acceleration screen",
        "",
        f"Protocol `{PROTOCOL}`; cached SEC annual filings; {payload['source_companies']} companies "
        f"available; {payload['trial_count']} historical trials logged.",
        "Signals are selected only from filings with `filed < signal date`; same-day filings are excluded. "
        "Annual filings older than 550 days and amended/future filings not yet available are excluded.",
        "This is not analyst-consensus earnings surprise: these are filing-dated changes in reported metrics.",
        "Each signal is ranked only among names with that feature; the matched momentum control uses the exact same names and dates.",
        "Costs: 10 and 25 bps per dollar of long-side turnover; equal-weight top 20; paired six-fold block bootstrap.",
        "",
        "## Matched returns",
        "",
        "| Signal | Split | Folds | Median coverage | Candidate CAGR | Sharpe | Max DD | vs matched momentum/mo (95% CI) | p+ |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for signal, label in SIGNALS.items():
        for split in ("development", "validation", "holdout", "all"):
            item = payload["results"].get(signal, {}).get(split)
            if not item:
                continue
            candidate = item["summary"]["candidate"]["10"]
            difference = item["paired_difference_vs_momentum"]["10"]
            ci = difference["ci95"]
            p = "—" if difference["p_one_sided"] is None else f"{difference['p_one_sided']:.3f}"
            lines.append(
                f"| {label} | {split} | {item['n']} | {item['median_coverage']:.0f} | "
                f"{_pct(candidate['cagr'])} | {candidate['sharpe']:+.2f} | "
                f"{_pct(candidate['max_drawdown'])} | {_pct(difference['mean'])} "
                f"([{_pct(ci[0])}, {_pct(ci[1])}]) | {p} |"
            )
    lines.extend([
        "",
        "## Readout",
        "",
        "Historical results are exploratory: prior project work has inspected the shared dates, the candidate family is now logged, and a positive retrospective result would require a new locked prospective test. Do not promote a signal from holdout-only performance or choose among these metrics after seeing the table.",
        "",
        "For a genuine consensus surprise/revision signal, point-in-time analyst estimates are needed. This repository does not currently contain that history; substituting present-day estimates would leak future information.",
        "",
        "Generated files: `data/demo/sec_earnings_acceleration_v1.json`, `data/demo/sec_earnings_acceleration_v1.md`.",
    ])
    return "\n".join(lines) + "\n"


def main() -> None:
    for path in (FUNDAMENTALS_PATH, DETAILS_PATH):
        if not os.path.exists(path):
            raise SystemExit(f"Missing {path}; run make sec-quality and make method-search first")
    with open(FUNDAMENTALS_PATH) as handle:
        cache = json.load(handle)
    with open(DETAILS_PATH) as handle:
        details = json.load(handle)["folds"]
    by_signal = matched_signal_rows(details, cache.get("companies", {}))
    results = evaluate(by_signal)
    trial_count = register_trials(results, by_signal)
    payload = {
        "protocol": PROTOCOL,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source_companies": len(cache.get("companies", {})),
        "folds": len(details),
        "signals": SIGNALS,
        "costs_bps": list(COSTS),
        "results": results,
        "trial_count": trial_count,
        "sources": [os.path.relpath(FUNDAMENTALS_PATH, ROOT), os.path.relpath(DETAILS_PATH, ROOT)],
    }
    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2)
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown(payload))
    print(f"SEC earnings acceleration: {trial_count} trials logged")
    for signal, label in SIGNALS.items():
        print(label)
        for split in ("development", "validation", "holdout"):
            item = results[signal].get(split)
            if not item:
                print(f"  {split}: insufficient filing coverage")
                continue
            test = item["paired_difference_vs_momentum"]["10"]
            print(
                f"  {split}: n={item['n']} coverage~{item['median_coverage']:.0f}; "
                f"delta {test['mean']:+.2%}/mo, p+ {test['p_one_sided']:.3f}"
            )
    print(f"Wrote {os.path.relpath(REPORT_MD, ROOT)}")


if __name__ == "__main__":
    main()
