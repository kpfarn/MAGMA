"""Filing-dated quarterly earnings surprise proxies from SEC CompanyFacts.

SEC consensus estimates are not in this repository. These fixed signals use
reported quarterly XBRL and explicitly remain earnings-surprise *proxies*.
"""

from __future__ import annotations

import json
import os
import time
from bisect import bisect_left, bisect_right
from datetime import date, datetime, timezone

import numpy as np
import pandas as pd
import requests

try:
    from head_pit_eval import block_summary, return_summary
except ImportError:
    from .head_pit_eval import block_summary, return_summary

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
EXTERNAL = os.path.join(ROOT, "data", "external")
ANNUAL_PATH = os.path.join(EXTERNAL, "sec_annual_fundamentals_v1.json")
QUARTERLY_PATH = os.path.join(EXTERNAL, "sec_quarterly_fundamentals_v1.json")
DETAILS_PATH = os.path.join(DEMO, "head_pit_details.json")
LOG_PATH = os.path.join(DEMO, "experiment_log.json")
REPORT_JSON = os.path.join(DEMO, "sec_quarterly_earnings_v2.json")
REPORT_MD = os.path.join(DEMO, "sec_quarterly_earnings_v2.md")
SEC_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{:010d}.json"
PROTOCOL = "sec-quarterly-earnings-surprise-proxy-v2"
TOP_N, MIN_NAMES, MAX_FILING_AGE = 20, 40, 220
COSTS, BLOCK = (10, 25), 6
MIN_PRIOR_SURPRISES, MAX_PRIOR_SURPRISES = 4, 8
FORM_TYPES = {"10-Q", "10-Q/A", "10-K", "10-K/A"}
TAGS = {
    "revenue": ("RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet", "SalesRevenueGoodsNet"),
    "operating_income": ("OperatingIncomeLoss", "OperatingIncomeLossContinuingOperations"),
    "net_income": ("NetIncomeLoss", "ProfitLoss"),
    "assets": ("Assets",),
}
SIGNALS = {
    "standardized_earnings_change": "Standardized quarterly earnings-margin surprise proxy",
    "revenue_growth_acceleration": "Quarterly revenue-growth acceleration",
    "operating_margin_change": "Quarterly operating-margin change",
}
SPLITS = (
    ("development", "2014-08-01", "2021-12-31"),
    ("validation", "2022-01-01", "2023-12-31"),
    ("holdout", "2024-01-01", "2026-12-31"),
    ("all", "1900-01-01", "2999-12-31"),
)


def extract_quarterly_facts(payload: dict) -> list[dict]:
    """Keep direct 60–130 day flow facts and instant quarter-end assets."""
    facts = payload.get("facts", {}).get("us-gaap", {})
    groups: dict[tuple, dict] = {}
    priority_seen: dict[tuple, int] = {}
    for metric, tags in TAGS.items():
        for priority, tag in enumerate(tags):
            items = facts.get(tag, {}).get("units", {}).get("USD", [])
            for item in items:
                if item.get("form") not in FORM_TYPES or not item.get("filed") or not item.get("accn") or not item.get("end"):
                    continue
                if metric == "assets":
                    if item.get("start"):
                        continue
                else:
                    if not item.get("start"):
                        continue
                    days = (pd.Timestamp(item["end"]) - pd.Timestamp(item["start"])).days
                    if not 60 <= days <= 130:
                        continue
                key = (item["accn"], item["end"], item["filed"])
                group = groups.setdefault(key, {
                    "accn": item["accn"], "end": item["end"], "filed": item["filed"],
                    "form": item["form"], "fp": item.get("fp"), "fy": item.get("fy"),
                })
                rank_key = (*key, metric)
                if rank_key not in priority_seen or priority < priority_seen[rank_key]:
                    group[metric] = float(item["val"])
                    priority_seen[rank_key] = priority
    rows = [row for row in groups.values() if row.get("revenue") is not None and row.get("net_income") is not None]
    return sorted(rows, key=lambda row: (row["end"], row["filed"], row["accn"]))


def _save_cache(cache: dict) -> None:
    os.makedirs(EXTERNAL, exist_ok=True)
    cache["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with open(QUARTERLY_PATH, "w") as handle:
        json.dump(cache, handle, separators=(",", ":"))


def load_or_fetch(annual: dict, user_agent: str) -> dict:
    if os.path.exists(QUARTERLY_PATH):
        with open(QUARTERLY_PATH) as handle:
            cache = json.load(handle)
    else:
        cache = {"protocol": PROTOCOL, "companies": {}, "unavailable": [],
                 "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    companies = cache.setdefault("companies", {})
    unavailable = set(cache.setdefault("unavailable", []))
    pending = [(name, int(row["cik"])) for name, row in sorted(annual.get("companies", {}).items())
               if name not in companies and row.get("cik")]
    headers = {"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"}
    for index, (name, cik) in enumerate(pending, 1):
        response = None
        for attempt in range(4):
            try:
                candidate = requests.get(SEC_URL.format(cik), headers=headers, timeout=45)
                if candidate.status_code in (403, 429, 500, 502, 503, 504):
                    time.sleep(attempt + 1)
                    continue
                candidate.raise_for_status()
                response = candidate
                break
            except requests.RequestException:
                if attempt < 3:
                    time.sleep(attempt + 1)
        try:
            rows = extract_quarterly_facts(response.json()) if response is not None else []
        except (ValueError, TypeError, KeyError):
            rows = []
        if rows:
            companies[name] = {"cik": cik, "records": rows}
            unavailable.discard(name)
        else:
            unavailable.add(name)
        if index % 10 == 0 or index == len(pending):
            cache["unavailable"] = sorted(unavailable)
            _save_cache(cache)
            print(f"Fetched quarterly SEC facts {index}/{len(pending)}", flush=True)
        time.sleep(0.13)  # below SEC's 10 requests/second limit
    cache["unavailable"] = sorted(unavailable)
    _save_cache(cache)
    return cache


def quarterly_history_asof(company: dict | None, signal_date: str) -> list[dict]:
    if not company:
        return []
    point = date.fromisoformat(signal_date)
    latest_by_end = {}
    for row in company.get("records", []):
        try:
            filed_text, end_text = row["filed"], row["end"]
        except (KeyError, TypeError, ValueError):
            continue
        if filed_text >= signal_date or end_text >= signal_date:
            continue
        old = latest_by_end.get(end_text)
        if old is None or filed_text > old["filed"]:
            latest_by_end[end_text] = row
    history = [latest_by_end[end] for end in sorted(latest_by_end)]
    if not history or (point - date.fromisoformat(history[-1]["filed"])).days > MAX_FILING_AGE:
        return []
    return history


def quarter_yoy(history: list[dict]) -> list[dict]:
    """Join each reported quarter to the closest same-period quarter a year ago."""
    result = []
    ends = [date.fromisoformat(row["end"]).toordinal() for row in history]
    for index, current in enumerate(history):
        end = ends[index]
        target = end - 365
        left = bisect_left(ends, target - 35, 0, index)
        right = bisect_right(ends, target + 35, 0, index)
        if left == right:
            continue
        prior_index = min(range(left, right), key=lambda candidate: abs(ends[candidate] - target))
        prior = history[prior_index]
        revenue, prior_revenue = current.get("revenue"), prior.get("revenue")
        if revenue is None or prior_revenue is None or revenue <= 0 or prior_revenue <= 0:
            continue
        item = {"end": current["end"], "filed": current["filed"],
                "revenue_yoy": revenue / prior_revenue - 1.0}
        net, prior_net = current.get("net_income"), prior.get("net_income")
        assets, prior_assets = current.get("assets"), prior.get("assets")
        if (net is not None and prior_net is not None and assets is not None and prior_assets is not None
                and assets > 0 and prior_assets > 0):
            item["earnings_roa_change"] = net / assets - prior_net / prior_assets
        if net is not None and prior_net is not None:
            item["earnings_margin_change"] = net / revenue - prior_net / prior_revenue
        operating, prior_operating = current.get("operating_income"), prior.get("operating_income")
        if operating is not None and prior_operating is not None:
            item["margin_change"] = operating / revenue - prior_operating / prior_revenue
        result.append(item)
    return result


def signal_features(company: dict | None, signal_date: str) -> dict[str, float]:
    missing = {key: np.nan for key in SIGNALS}
    yoy = quarter_yoy(quarterly_history_asof(company, signal_date))
    if not yoy:
        return missing
    current = yoy[-1]
    result = dict(missing)
    prior_growth = next((row["revenue_yoy"] for row in reversed(yoy[:-1])), None)
    if prior_growth is not None:
        result["revenue_growth_acceleration"] = current["revenue_yoy"] - prior_growth
    result["operating_margin_change"] = current.get("margin_change", np.nan)
    current_change = current.get("earnings_margin_change")
    past_changes = [
        row["earnings_margin_change"] for row in yoy[:-1]
        if row.get("earnings_margin_change") is not None and np.isfinite(row["earnings_margin_change"])
    ][-MAX_PRIOR_SURPRISES:]
    if current_change is not None and len(past_changes) >= MIN_PRIOR_SURPRISES:
        scale = float(np.std(past_changes, ddof=1))
        if np.isfinite(scale) and scale > 0:
            result["standardized_earnings_change"] = float(np.clip(current_change / scale, -8.0, 8.0))
    return result


def matched_rows(details: list[dict], companies: dict) -> dict[str, list[dict]]:
    rows_by_signal = {key: [] for key in SIGNALS}
    for fold in details:
        names, date = list(fold["names"]), fold["date"]
        forward = np.asarray(fold["forward_return"], dtype=float)
        momentum = np.asarray(fold["scores"]["momentum_126_skip21"], dtype=float)
        scores = {key: np.full(len(names), np.nan) for key in SIGNALS}
        for index, name in enumerate(names):
            features = signal_features(companies.get(name), date)
            for key in SIGNALS:
                scores[key][index] = features[key]
        for key in SIGNALS:
            eligible = np.flatnonzero(np.isfinite(scores[key]) & np.isfinite(momentum) & np.isfinite(forward))
            if len(eligible) >= MIN_NAMES:
                rows_by_signal[key].append({
                    "date": date, "names": names, "eligible": eligible,
                    "signal": scores[key], "momentum": momentum, "forward": forward,
                })
    return rows_by_signal


def _turnover(current: set[str], previous: set[str] | None) -> float:
    return 1.0 if previous is None else 2.0 * (1.0 - len(current & previous) / TOP_N)


def evaluate_rows(rows: list[dict], seed: int) -> dict:
    previous = {model: None for model in ("candidate", "momentum")}
    net = {model: {str(cost): [] for cost in COSTS} for model in previous}
    excess = {model: {str(cost): [] for cost in COSTS} for model in previous}
    differences = {str(cost): [] for cost in COSTS}
    coverage = []
    for row in rows:
        names, eligible, forward = row["names"], row["eligible"], row["forward"]
        universe_mean = float(forward[eligible].mean())
        fold_returns = {}
        for model, score in (("candidate", row["signal"]), ("momentum", row["momentum"])):
            chosen = eligible[np.argsort(-score[eligible], kind="stable")[:TOP_N]]
            holdings = {names[i] for i in chosen}
            turnover = _turnover(holdings, previous[model])
            previous[model] = holdings
            gross = float(forward[chosen].mean())
            fold_returns[model] = {}
            for cost in COSTS:
                key = str(cost)
                value = gross - turnover * cost / 10000.0
                net[model][key].append(value)
                excess[model][key].append(value - universe_mean)
                fold_returns[model][key] = value
        for cost in COSTS:
            key = str(cost)
            differences[key].append(fold_returns["candidate"][key] - fold_returns["momentum"][key])
        coverage.append(len(eligible))
    summaries = {
        model: {str(cost): return_summary(net[model][str(cost)], seed=seed + cost) for cost in COSTS}
        for model in net
    }
    paired = {
        str(cost): block_summary(differences[str(cost)], seed=seed + 100 + cost, block=BLOCK)
        for cost in COSTS
    }
    return {
        "n": len(rows), "median_coverage": float(np.median(coverage)) if coverage else 0,
        "summary": summaries, "net_excess": excess, "paired": paired,
    }


def evaluate(rows_by_signal: dict[str, list[dict]]) -> dict:
    results = {}
    for model_index, (model, rows) in enumerate(rows_by_signal.items()):
        results[model] = {}
        for split_index, (split, start, end) in enumerate(SPLITS):
            selected = [row for row in rows if start <= row["date"] <= end]
            if selected:
                results[model][split] = evaluate_rows(selected, 49001 + model_index * 100 + split_index * 10)
    return results


def register_trials(results: dict) -> int:
    if not os.path.exists(LOG_PATH):
        return 0
    with open(LOG_PATH) as handle:
        log = json.load(handle)
    trials = log.setdefault("trials", [])
    known = {row.get("id") for row in trials}
    for model, label in SIGNALS.items():
        identifier = f"{PROTOCOL}:{model}"
        all_result = results.get(model, {}).get("all")
        if identifier in known or not all_result:
            continue
        values = np.asarray(all_result["net_excess"]["candidate"]["10"], dtype=float)
        sd = float(values.std(ddof=1)) if len(values) > 1 else 0.0
        trials.append({
            "id": identifier, "family": PROTOCOL, "scope": PROTOCOL,
            "model": model, "label": label, "folds": all_result["n"],
            "sharpe": float(values.mean() / sd) if sd > 0 else 0.0,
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
        "# SEC quarterly earnings-surprise proxy screen", "",
        f"Protocol `{PROTOCOL}`; {payload['companies_fetched']} companies with quarterly facts; "
        f"{payload['trial_count']} historical trials logged.",
        "Only direct 60–130 day XBRL flows filed strictly before the signal date are used. "
        "Same-day filings, YTD-derived quarters, and quarter 4 estimates are excluded. "
        f"Latest filing older than {MAX_FILING_AGE} days is missing.",
        "The earnings feature is a standardized year-over-year net-income-margin change, not analyst consensus.",
        "Momentum is compared on exactly the same names and dates; top 20 equal weight; costs 10/25 bps.",
        "",
        "| Signal | Split | Folds | Median names | Candidate CAGR | Sharpe | Δ vs momentum/mo (95% CI) | p+ |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for model, label in SIGNALS.items():
        for split in ("development", "validation", "holdout", "all"):
            row = payload["results"].get(model, {}).get(split)
            if not row:
                continue
            candidate = row["summary"]["candidate"]["10"]
            test = row["paired"]["10"]
            ci = test["ci95"]
            p = "—" if test["p_one_sided"] is None else f"{test['p_one_sided']:.3f}"
            lines.append(
                f"| {label} | {split} | {row['n']} | {row['median_coverage']:.0f} | "
                f"{_pct(candidate['cagr'])} | {candidate['sharpe']:+.2f} | "
                f"{_pct(test['mean'])} ([{_pct(ci[0])}, {_pct(ci[1])}]) | {p} |"
            )
    lines.extend([
        "", "## Interpretation limits", "",
        "These shared historical dates have been inspected in prior project work. This is an exploratory rejection screen; no holdout-only winner is promotable. Any positive development/validation result would require a separately frozen prospective test.",
        "",
        "The repository has no historical analyst estimate/revision data. These filing-based features are proxies, not consensus earnings surprises.",
        "",
        "Generated files: `data/demo/sec_quarterly_earnings_v2.json`, `data/demo/sec_quarterly_earnings_v2.md`.",
    ])
    return "\n".join(lines) + "\n"


def main() -> None:
    if not os.path.exists(ANNUAL_PATH) or not os.path.exists(DETAILS_PATH):
        raise SystemExit("Need cached SEC CIKs and fold scores; run make sec-quality and make method-search first")
    with open(ANNUAL_PATH) as handle:
        annual = json.load(handle)
    with open(DETAILS_PATH) as handle:
        details = json.load(handle)["folds"]
    user_agent = os.environ.get("SEC_USER_AGENT", "CapstoneResearch/1.0")
    cache = load_or_fetch(annual, user_agent)
    rows = matched_rows(details, cache.get("companies", {}))
    results = evaluate(rows)
    trial_count = register_trials(results)
    payload = {
        "protocol": PROTOCOL,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "companies_fetched": len(cache.get("companies", {})),
        "unavailable_companies": len(cache.get("unavailable", [])),
        "signals": SIGNALS,
        "results": results,
        "trial_count": trial_count,
        "sources": [os.path.relpath(QUARTERLY_PATH, ROOT), os.path.relpath(DETAILS_PATH, ROOT)],
    }
    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2)
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown(payload))
    print(f"Quarterly filing signals: {len(cache.get('companies', {}))} companies; {trial_count} trials")
    for model, label in SIGNALS.items():
        print(label)
        for split in ("development", "validation", "holdout"):
            item = results.get(model, {}).get(split)
            if not item:
                print(f"  {split}: insufficient point-in-time coverage")
                continue
            test = item["paired"]["10"]
            print(f"  {split}: n={item['n']} names~{item['median_coverage']:.0f}; "
                  f"Δ={test['mean']:+.2%}/mo p+={test['p_one_sided']:.3f}")
    print(f"Wrote {os.path.relpath(REPORT_MD, ROOT)}")


if __name__ == "__main__":
    main()
