"""Test a filing-dated post-earnings-drift proxy against 6–1 momentum."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

try:
    import sec_quarterly_earnings as quarterly
    from formulas import log_returns
    from head_pit_eval import block_summary, load_dollar_volume, return_summary
    from momentum_horizon_eval import build_point_in_time_details
    from panel import load_market_data
except ImportError:
    from . import sec_quarterly_earnings as quarterly
    from .formulas import log_returns
    from .head_pit_eval import block_summary, load_dollar_volume, return_summary
    from .momentum_horizon_eval import build_point_in_time_details
    from .panel import load_market_data

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
EXTERNAL = os.path.join(ROOT, "data", "external")
FACTS_PATH = os.path.join(EXTERNAL, "sec_quarterly_fundamentals_v1.json")
ETF_PATH = os.path.join(EXTERNAL, "sector_etf_adjusted_close.csv")
DETAILS_PATH = os.path.join(DEMO, "head_pit_details.json")
LOG_PATH = os.path.join(DEMO, "experiment_log.json")
REPORT_JSON = os.path.join(DEMO, "sec_pead_v1.json")
REPORT_MD = os.path.join(DEMO, "sec_pead_v1.md")
PROTOCOL = "sec-post-filing-drift-proxy-v1"
TOP_N, MIN_NAMES, MAX_EVENT_AGE = 20, 20, 60
COSTS, BLOCK = (10, 25), 6
MODELS = ("sue", "reaction", "pead_equal_rank")
LABELS = {
    "sue": "Standardized quarterly earnings-change proxy",
    "reaction": "Post-filing market-adjusted reaction",
    "pead_equal_rank": "Equal-rank earnings × reaction",
}
SPLITS = (
    ("development", "2014-08-01", "2021-12-31"),
    ("validation", "2022-01-01", "2023-12-31"),
    ("holdout", "2024-01-01", "2026-12-31"),
    ("all", "1900-01-01", "2999-12-31"),
)


def _percentile(values: np.ndarray) -> np.ndarray:
    return pd.Series(values).rank(pct=True, method="average").to_numpy(dtype=float)


def post_filing_reaction(company: dict | None, name: str, signal_date: str,
                         daily: pd.DataFrame, market_return: pd.Series) -> tuple[float, str | None]:
    history = quarterly.quarterly_history_asof(company, signal_date)
    yoy = quarterly.quarter_yoy(history)
    if not yoy:
        return np.nan, None
    filing_date = yoy[-1]["filed"]
    age = (pd.Timestamp(signal_date) - pd.Timestamp(filing_date)).days
    if age < 0 or age > MAX_EVENT_AGE:
        return np.nan, None
    response_position = daily.index.searchsorted(pd.Timestamp(filing_date), side="right")
    if response_position <= 0 or response_position >= len(daily.index):
        return np.nan, None
    response_date = daily.index[response_position]
    if response_date >= pd.Timestamp(signal_date) or name not in daily:
        return np.nan, None
    stock_return = daily.iloc[response_position][name]
    index_return = market_return.iloc[response_position]
    if not np.isfinite(stock_return) or not np.isfinite(index_return):
        return np.nan, None
    return float(stock_return - index_return), response_date.date().isoformat()


def score_rows(details: list[dict], companies: dict, daily: pd.DataFrame,
               market_return: pd.Series) -> tuple[list[dict], dict]:
    folds, coverages = [], []
    for fold in details:
        date, names = fold["date"], list(fold["names"])
        sue, reaction = np.full(len(names), np.nan), np.full(len(names), np.nan)
        event_dates = {}
        for index, name in enumerate(names):
            features = quarterly.signal_features(companies.get(name), date)
            sue[index] = features["standardized_earnings_change"]
            reaction[index], event_date = post_filing_reaction(
                companies.get(name), name, date, daily, market_return,
            )
            if event_date:
                event_dates[name] = event_date
        valid = np.isfinite(sue) & np.isfinite(reaction)
        eligible = np.flatnonzero(valid)
        if len(eligible) < MIN_NAMES:
            continue
        sue_rank, reaction_rank = _percentile(sue), _percentile(reaction)
        folds.append({
            "date": date,
            "names": names,
            "eligible": eligible,
            "scores": {
                "sue": sue_rank,
                "reaction": reaction_rank,
                "pead_equal_rank": 0.5 * sue_rank + 0.5 * reaction_rank,
                "momentum": np.asarray(fold["scores"]["momentum_126_skip21"], dtype=float),
            },
            "forward": np.asarray(fold["forward_return"], dtype=float),
            "coverage": len(eligible),
            "event_dates": event_dates,
        })
        coverages.append(len(eligible))
    return folds, {"median_names": float(np.median(coverages)) if coverages else 0,
                   "minimum_names": min(coverages) if coverages else 0}


def _turnover(current: set[str], previous: set[str] | None) -> float:
    return 1.0 if previous is None else 2.0 * (1.0 - len(current & previous) / TOP_N)


def evaluate_rows(rows: list[dict], seed: int) -> dict:
    previous = {model: None for model in (*MODELS, "momentum")}
    returns = {model: {str(cost): [] for cost in COSTS} for model in previous}
    excess = {model: {str(cost): [] for cost in COSTS} for model in previous}
    paired = {model: {str(cost): [] for cost in COSTS} for model in MODELS}
    for fold in rows:
        eligible, names, forward = fold["eligible"], fold["names"], fold["forward"]
        universe = float(forward[eligible].mean())
        fold_net = {}
        for model in (*MODELS, "momentum"):
            score = fold["scores"][model]
            chosen = eligible[np.argsort(-score[eligible], kind="stable")[:TOP_N]]
            holdings = {names[index] for index in chosen}
            turnover = _turnover(holdings, previous[model])
            previous[model] = holdings
            gross = float(forward[chosen].mean())
            fold_net[model] = {}
            for cost in COSTS:
                key = str(cost)
                value = gross - turnover * cost / 10000.0
                returns[model][key].append(value)
                excess[model][key].append(value - universe)
                fold_net[model][key] = value
        for model in MODELS:
            for cost in COSTS:
                key = str(cost)
                paired[model][key].append(fold_net[model][key] - fold_net["momentum"][key])
    summary = {
        model: {str(cost): return_summary(returns[model][str(cost)], seed=seed + cost)
                for cost in COSTS}
        for model in returns
    }
    tests = {
        model: {str(cost): block_summary(paired[model][str(cost)], seed=seed + 100 + cost,
                                         block=BLOCK) for cost in COSTS}
        for model in MODELS
    }
    return {"n": len(rows), "summary": summary, "tests": tests, "net_excess": excess}


def evaluate(folds: list[dict], seed: int) -> dict:
    output = {}
    for split_index, (split, start, end) in enumerate(SPLITS):
        rows = [fold for fold in folds if start <= fold["date"] <= end]
        if rows:
            output[split] = evaluate_rows(rows, seed + split_index * 100)
    return output


def register_trials(results: dict, n: int) -> int:
    if not os.path.exists(LOG_PATH):
        return 0
    with open(LOG_PATH) as handle:
        log = json.load(handle)
    trials = log.setdefault("trials", [])
    known = {item.get("id") for item in trials}
    for model in ("reaction", "pead_equal_rank"):
        identifier = f"{PROTOCOL}:{model}"
        full = results.get("all")
        if identifier in known or not full:
            continue
        values = np.asarray(full["net_excess"][model]["10"], dtype=float)
        sd = float(values.std(ddof=1)) if len(values) > 1 else 0.0
        trials.append({"id": identifier, "family": PROTOCOL, "scope": PROTOCOL,
                       "model": model, "label": LABELS[model], "folds": n,
                       "sharpe": float(values.mean() / sd) if sd > 0 else 0.0,
                       "mean_excess": float(values.mean()) if len(values) else 0.0})
        known.add(identifier)
    with open(LOG_PATH, "w") as handle:
        json.dump(log, handle, indent=2)
        handle.write("\n")
    return len(trials)


def markdown(payload: dict) -> str:
    lines = [
        "# SEC filing-date earnings drift proxy",
        "",
        f"Protocol `{PROTOCOL}`; {payload['folds']} matched 100-name folds; "
        f"{payload['wide_folds']} 200-name folds; {payload['trials']} logged trials.",
        "An event is used only after its 10-Q/10-K filing date and after the next trading session's market-adjusted return is observed. Same-day data are excluded. Signal combines standardized year-over-year net-income-margin change with the first post-filing stock return relative to SPY.",
        "Top 20 equal-weight, next 21-session return, costs 10/25 bps. Matched momentum uses the same eligible names and dates.",
        "",
        "| Cohort | Split | Signal | Folds | Candidate CAGR | Sharpe | Δ vs momentum/mo (95% CI) | p+ |",
        "|---|---|---|---:|---:|---:|---:|---:|",
    ]
    for cohort, results in (("100 names", payload["results"]), ("200 names", payload["wide_results"])):
        for split in ("development", "validation", "holdout", "all"):
            section = results.get(split)
            if not section:
                continue
            for model in MODELS:
                candidate = section["summary"][model]["10"]
                test = section["tests"][model]["10"]
                ci = test["ci95"]
                lines.append(
                    f"| {cohort} | {split} | {LABELS[model]} | {section['n']} | "
                    f"{candidate['cagr']:+.2%} | {candidate['sharpe']:+.2f} | "
                    f"{test['mean']:+.2%} ([{ci[0]:+.2%}, {ci[1]:+.2%}]) | {test['p_one_sided']:.3f} |"
                )
    lines.extend([
        "",
        "## Limits",
        "",
        "This is a filing-based proxy, not consensus earnings surprise. It is a fixed exploratory test on previously inspected dates. Any development/validation survivor still requires a new prospective ledger; holdout-only gains do not count.",
        "",
        "Generated files: `data/demo/sec_pead_v1.json`, `data/demo/sec_pead_v1.md`.",
    ])
    return "\n".join(lines) + "\n"


def main() -> None:
    for path in (FACTS_PATH, ETF_PATH, DETAILS_PATH):
        if not os.path.exists(path):
            raise SystemExit("Run sec-quarterly-earnings and method-search first")
    with open(FACTS_PATH) as handle:
        companies = json.load(handle).get("companies", {})
    with open(DETAILS_PATH) as handle:
        details = json.load(handle)["folds"]
    market = load_market_data(include_outcomes=True)
    prices = market["prices"].sort_index()
    prices.index = pd.to_datetime(prices.index)
    daily = log_returns(prices)
    etf = pd.read_csv(ETF_PATH, index_col=0, parse_dates=True)
    market_return = log_returns(etf["SPY"])
    market_return = market_return.reindex(daily.index)
    folds, coverage = score_rows(details, companies, daily, market_return)
    results = evaluate(folds, seed=83001)
    wide_details = build_point_in_time_details(
        prices, daily, market["members_all"].reindex(index=prices.index).fillna(False).astype(bool),
        load_dollar_volume(prices), market["total_loss_returns"].reindex(index=prices.index),
        200, details[0]["date"], details[-1]["date"],
    )
    wide_folds, wide_coverage = score_rows(wide_details, companies, daily, market_return)
    wide_results = evaluate(wide_folds, seed=83101)
    trials = register_trials(results, len(folds))
    payload = {
        "protocol": PROTOCOL,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "folds": len(folds),
        "wide_folds": len(wide_folds),
        "coverage": coverage,
        "wide_coverage": wide_coverage,
        "results": results,
        "wide_results": wide_results,
        "trials": trials,
    }
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2)
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown(payload))
    print(f"SEC PEAD proxy: 100 folds={len(folds)}; 200 folds={len(wide_folds)}; trial count={trials}")
    for split in ("development", "validation", "holdout"):
        section = results.get(split)
        if section:
            test = section["tests"]["pead_equal_rank"]["10"]
            print(f"{split}: Δ {test['mean']:+.2%}/mo, p+ {test['p_one_sided']:.3f}")
    print(f"Wrote {os.path.relpath(REPORT_MD, ROOT)}")


if __name__ == "__main__":
    main()
