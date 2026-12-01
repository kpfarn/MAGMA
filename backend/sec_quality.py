"""Point-in-time SEC filing quality signal versus the price-only baseline.

Annual profitability/cash-flow values are extracted from SEC CompanyFacts and
keyed by filing date. At each historical rebalance, only filings with
``filed <= signal_date`` are eligible. The experiment never uses today's
fundamentals to backfill earlier dates.
"""

from __future__ import annotations

import json
import os
import pickle
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import requests

try:  # flat imports when run from backend/
    from head_pit_eval import paired_comparison, return_summary
    from sandbox_eval import deflated_sharpe, empty_log, factor_alpha, seed_trials
    from security_master import asset_id, normalize_symbol
except ImportError:  # package import
    from .head_pit_eval import paired_comparison, return_summary
    from .sandbox_eval import deflated_sharpe, empty_log, factor_alpha, seed_trials
    from .security_master import asset_id, normalize_symbol


ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
EXTERNAL = os.path.join(ROOT, "data", "external")
FOLD_CACHE = os.path.join(DEMO, "future_link_v2_cache.pkl")
FACTS_CACHE = os.path.join(EXTERNAL, "sec_annual_fundamentals_v1.json")
REPORT_JSON = os.path.join(DEMO, "sec_quality_v1.json")
REPORT_MD = os.path.join(DEMO, "sec_quality_v1.md")
LOG_PATH = os.path.join(DEMO, "experiment_log.json")
PROTOCOL = "sec-filed-annual-quality-v1"
TOP = 20
MIN_INDEX = 30
MAX_STALENESS_DAYS = 550
COSTS_BPS = (10, 25)
SPLITS = (
    ("development", "2014-08-01", "2021-12-31"),
    ("validation", "2022-01-01", "2023-12-31"),
    ("holdout", "2024-01-01", "2026-12-31"),
)
MODELS = (
    "momentum_126_skip21",
    "quality_only",
    "quality_momentum_equal_blend",
    "low_volatility",
    "low_downside_frequency",
)
FUNDAMENTAL_METRICS = ("roa", "operating_margin", "cashflow_assets", "gross_profit_assets", "revenue_growth")
FACT_TAGS = {
    "revenue": (
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "Revenues",
        "SalesRevenueNet",
        "SalesRevenueGoodsNet",
    ),
    "operating_income": ("OperatingIncomeLoss", "OperatingIncomeLossContinuingOperations"),
    "net_income": ("NetIncomeLoss", "ProfitLoss"),
    "cashflow": ("NetCashProvidedByUsedInOperatingActivities",),
    "gross_profit": ("GrossProfit",),
    "assets": ("Assets",),
}
FLOW_FIELDS = ("revenue", "operating_income", "net_income", "cashflow", "gross_profit")
SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"


def _items_for_tag(facts: dict, tag: str) -> list[dict]:
    fact = facts.get("us-gaap", {}).get(tag, {})
    units = fact.get("units", {})
    return list(units.get("USD", []))


def _annual_flow_item(items: list[dict], accession: str, end: str) -> float | None:
    candidates = []
    for item in items:
        if item.get("accn") != accession or item.get("end") != end:
            continue
        if item.get("form") not in ("10-K", "10-K/A") or not item.get("start"):
            continue
        try:
            duration = (pd.Timestamp(item["end"]) - pd.Timestamp(item["start"])).days
        except (KeyError, ValueError, TypeError):
            continue
        if 300 <= duration <= 400:
            candidates.append(item)
    if not candidates:
        return None
    candidates.sort(key=lambda item: (item.get("filed", ""), item.get("fy", 0)))
    return float(candidates[-1]["val"])


def _instant_item(items: list[dict], accession: str, end: str) -> float | None:
    candidates = [
        item for item in items
        if item.get("accn") == accession
        and item.get("end") == end
        and item.get("form") in ("10-K", "10-K/A")
        and not item.get("start")
    ]
    if not candidates:
        return None
    candidates.sort(key=lambda item: item.get("filed", ""))
    return float(candidates[-1]["val"])


def extract_annual_facts(payload: dict) -> list[dict]:
    """Compact annual 10-K observations without losing filing timestamps."""
    facts = payload.get("facts", {})
    annual_revenue_rows = []
    for tag in FACT_TAGS["revenue"]:
        for item in _items_for_tag(facts, tag):
            if item.get("form") not in ("10-K", "10-K/A") or not item.get("start"):
                continue
            try:
                duration = (pd.Timestamp(item["end"]) - pd.Timestamp(item["start"])).days
            except (KeyError, ValueError, TypeError):
                continue
            if 300 <= duration <= 400 and item.get("accn") and item.get("filed"):
                annual_revenue_rows.append((tag, item))

    groups = {}
    for tag, item in annual_revenue_rows:
        key = (item["accn"], item["end"], item["filed"])
        group = groups.setdefault(key, {})
        # Preserve tag priority declared in FACT_TAGS if a filing exposes aliases.
        priority = FACT_TAGS["revenue"].index(tag)
        if "revenue_priority" not in group or priority < group["revenue_priority"]:
            group["revenue"] = float(item["val"])
            group["revenue_priority"] = priority

    records = []
    for (accession, end, filed), group in groups.items():
        record = {"accn": accession, "end": end, "filed": filed, "revenue": group["revenue"]}
        for field in FLOW_FIELDS:
            if field == "revenue":
                continue
            record[field] = None
            for tag in FACT_TAGS[field]:
                value = _annual_flow_item(_items_for_tag(facts, tag), accession, end)
                if value is not None:
                    record[field] = value
                    break
        record["assets"] = None
        for tag in FACT_TAGS["assets"]:
            value = _instant_item(_items_for_tag(facts, tag), accession, end)
            if value is not None:
                record["assets"] = value
                break
        records.append(record)
    records.sort(key=lambda row: (row["end"], row["filed"], row["accn"]))
    return records


def ticker_cik_map(user_agent: str) -> dict[str, int]:
    response = requests.get(
        SEC_TICKERS_URL,
        headers={"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"},
        timeout=30,
    )
    response.raise_for_status()
    data = response.json()
    return {
        asset_id(normalize_symbol(row["ticker"])): int(row["cik_str"])
        for row in data.values()
    }


def load_or_fetch_company_facts(names: set[str], user_agent: str) -> tuple[dict, dict]:
    os.makedirs(EXTERNAL, exist_ok=True)
    if os.path.exists(FACTS_CACHE):
        with open(FACTS_CACHE) as handle:
            cache = json.load(handle)
        cik_by_ticker = {key: int(value) for key, value in cache["cik_by_ticker"].items()}
    else:
        cik_by_ticker = ticker_cik_map(user_agent)
        cache = {
            "schema": PROTOCOL,
            "source": "SEC EDGAR CompanyFacts API; annual us-gaap facts only",
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "cik_by_ticker": cik_by_ticker,
            "companies": {},
            "unavailable": [],
        }
    companies = cache.setdefault("companies", {})
    unavailable = set(cache.setdefault("unavailable", []))
    missing_tickers = sorted(name for name in names if name not in cik_by_ticker)
    for name in missing_tickers:
        unavailable.add(name)
    request_headers = {"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"}
    fetched = 0
    for name in sorted(names):
        if name in companies or name in unavailable:
            continue
        cik = cik_by_ticker.get(name)
        if cik is None:
            unavailable.add(name)
            continue
        url = SEC_FACTS_URL.format(cik=cik)
        response = None
        for attempt in range(4):
            try:
                response = requests.get(url, headers=request_headers, timeout=60)
                if response.status_code in (403, 429, 500, 502, 503, 504):
                    time.sleep(1.0 * (attempt + 1))
                    continue
                response.raise_for_status()
                break
            except requests.RequestException:
                if attempt == 3:
                    response = None
                else:
                    time.sleep(1.0 * (attempt + 1))
        if response is None or response.status_code != 200:
            unavailable.add(name)
            print(f"SEC facts unavailable for {name}; leaving its signal neutral", flush=True)
        else:
            try:
                records = extract_annual_facts(response.json())
                companies[name] = {"cik": cik, "records": records}
                if not records:
                    unavailable.add(name)
            except (ValueError, KeyError, TypeError) as error:
                unavailable.add(name)
                print(f"Could not parse SEC facts for {name}: {error}", flush=True)
        fetched += 1
        if fetched % 10 == 0:
            cache["unavailable"] = sorted(unavailable)
            cache["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            with open(FACTS_CACHE, "w") as handle:
                json.dump(cache, handle, separators=(",", ":"))
            print(f"Fetched SEC facts for {fetched}/{len(names)} missing companies", flush=True)
        # SEC fair-access limit is 10 requests/second; leave a margin.
        time.sleep(0.13)
    cache["unavailable"] = sorted(unavailable)
    cache["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with open(FACTS_CACHE, "w") as handle:
        json.dump(cache, handle, separators=(",", ":"))
    return companies, cache


def fundamentals_asof(company: dict | None, date: str) -> dict[str, float | None]:
    """Latest annual filing available by date, excluding future and stale filings."""
    empty = {metric: None for metric in FUNDAMENTAL_METRICS}
    if not company:
        return empty
    signal_date = pd.Timestamp(date)
    available = []
    for row in company.get("records", []):
        try:
            filed = pd.Timestamp(row["filed"])
            end = pd.Timestamp(row["end"])
        except (KeyError, ValueError, TypeError):
            continue
        if filed <= signal_date and end <= signal_date and (signal_date - filed).days <= MAX_STALENESS_DAYS:
            available.append((end, filed, row))
    if not available:
        return empty
    available.sort(key=lambda item: (item[0], item[1]))
    current_end = available[-1][0]
    current = [row for end, _, row in available if end == current_end][-1]
    prior_end = max((end for end, _, _ in available if end < current_end), default=None)
    prior = None
    if prior_end is not None:
        prior = [row for end, _, row in available if end == prior_end][-1]
    assets = current.get("assets")
    revenue = current.get("revenue")
    out = dict(empty)
    if assets is not None and assets > 0:
        if current.get("net_income") is not None:
            out["roa"] = current["net_income"] / assets
        if current.get("cashflow") is not None:
            out["cashflow_assets"] = current["cashflow"] / assets
        if current.get("gross_profit") is not None:
            out["gross_profit_assets"] = current["gross_profit"] / assets
    if revenue is not None and revenue > 0 and current.get("operating_income") is not None:
        out["operating_margin"] = current["operating_income"] / revenue
    if (
        prior is not None and prior.get("revenue") is not None and prior["revenue"] > 0
        and revenue is not None
    ):
        out["revenue_growth"] = revenue / prior["revenue"] - 1.0
    return out


def cross_section_zscore(values: np.ndarray) -> np.ndarray:
    x = np.asarray(values, dtype=float)
    valid = np.isfinite(x)
    out = np.zeros_like(x)
    if valid.sum() < 2:
        return out
    low, high = np.quantile(x[valid], [0.02, 0.98])
    clipped = np.clip(x[valid], low, high)
    scale = clipped.std(ddof=1)
    if not np.isfinite(scale) or scale == 0:
        return out
    out[valid] = (clipped - clipped.mean()) / scale
    return out


def quality_scores(names: list[str], date: str, companies: dict) -> tuple[np.ndarray, dict]:
    values = np.full((len(names), len(FUNDAMENTAL_METRICS)), np.nan, dtype=float)
    for i, name in enumerate(names):
        found = fundamentals_asof(companies.get(name), date)
        values[i] = [found[metric] if found[metric] is not None else np.nan for metric in FUNDAMENTAL_METRICS]
    z = np.column_stack([cross_section_zscore(values[:, i]) for i in range(values.shape[1])])
    counts = np.isfinite(values).sum(axis=1)
    score = np.divide(
        np.nansum(np.where(np.isfinite(values), z, np.nan), axis=1),
        counts,
        out=np.zeros(len(names), dtype=float),
        where=counts > 0,
    )
    diagnostics = {
        "covered_companies": int((counts > 0).sum()),
        "coverage_fraction": float((counts > 0).mean()),
        "metric_coverage": {metric: int(np.isfinite(values[:, j]).sum()) for j, metric in enumerate(FUNDAMENTAL_METRICS)},
    }
    return score, diagnostics


def turnover(current: list[str], previous: list[str] | None) -> float:
    a = {name: 1.0 / TOP for name in current}
    b = {name: 1.0 / TOP for name in previous or []}
    return float(sum(abs(a.get(name, 0.0) - b.get(name, 0.0)) for name in set(a) | set(b)))


def markdown(payload: dict) -> str:
    lines = [
        "# SEC filing-quality stock selection",
        "",
        f"Protocol `{PROTOCOL}`; {payload['folds']} folds "
        f"({payload['start']} → {payload['end']}), {payload['companies_fetched']} SEC company records.",
        "Each annual fundamental is used only after its SEC `filed` date; filings older than "
        f"{MAX_STALENESS_DAYS} days are treated as missing. Missing company data receives a neutral quality score.",
        "",
        "Quality is the equal-weight cross-sectional z-score of ROA, operating margin, "
        "operating cash flow/assets, gross profit/assets, and annual revenue growth. "
        "The blended rank is a fixed 50/50 blend of standardized 126-day momentum and quality.",
        "",
        "## Matched results",
        "",
        "| Split | Coverage | Quality+momentum vs momentum/mo | 95% CI | p+ | Quality-only vs momentum/mo |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for split in ("development", "validation", "holdout", "all"):
        row = payload["comparisons"][split]
        blend = row["quality_momentum_minus_momentum"]
        quality = row["quality_minus_momentum"]
        ci = blend["ci95"]
        lines.append(
            f"| {split} | {payload['coverage'][split]['mean_fraction']:.1%} "
            f"({payload['coverage'][split]['median_covered']:.0f}/100 median) | "
            f"{blend['mean']:+.2%} | [{ci[0]:+.2%}, {ci[1]:+.2%}] | "
            f"{blend['p_positive']:.3f} | {quality['mean']:+.2%} (p+ {quality['p_positive']:.3f}) |"
        )
    lines.extend([
        "",
        "## Holdout portfolio diagnostics",
        "",
        "| Model | Net CAGR | Net Sharpe | Max drawdown | Style alpha t | DSR |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    for model, label in (
        ("momentum_126_skip21", "Momentum baseline"),
        ("quality_only", "SEC quality only"),
        ("quality_momentum_equal_blend", "50/50 quality + momentum"),
    ):
        stats = payload["segments"]["holdout"][model]
        lines.append(
            f"| {label} | {stats['cagr']:+.2%} | {stats['sharpe']:+.2f} | "
            f"{stats['max_drawdown']:+.2%} | {payload['alpha'][model]['alpha_t']:+.2f} | "
            f"{payload['dsr'][model]['dsr']:.3f} |"
        )
    lines.extend([
        "",
        f"Available point-in-time data covered {payload['coverage']['all']['mean_fraction']:.1%} "
        "of names on average. See the JSON for per-date coverage and trial ledger details.",
        "",
        "This is a retrospective factor test on a holdout inspected by earlier research. "
        "It is exploratory and not a blind validation or investment recommendation.",
        "",
    ])
    return "\n".join(lines)


def evaluate_rows(rows: list[dict], companies: dict) -> tuple[list[dict], dict]:
    records = []
    previous = {model: None for model in MODELS}
    coverage = {}
    for row in rows:
        if int(row.get("index", 0)) < MIN_INDEX:
            continue
        names = list(row["names"])
        date = row["date"]
        features = np.asarray(row["features"], dtype=float)
        quality, quality_diag = quality_scores(names, date, companies)
        momentum = cross_section_zscore(features[:, 10])
        scores = {
            "momentum_126_skip21": features[:, 10],
            "quality_only": quality,
            "quality_momentum_equal_blend": 0.5 * momentum + 0.5 * quality,
            "low_volatility": features[:, 11],
            "low_downside_frequency": features[:, 12],
        }
        forward = np.asarray(row["forward"], dtype=float)
        universe_mean = float(forward.mean())
        model_results = {}
        for model, score in scores.items():
            top = np.argsort(-score, kind="stable")[:TOP]
            bottom = np.argsort(score, kind="stable")[:TOP]
            held = [names[i] for i in top]
            gross = float(forward[top].mean())
            bottom_mean = float(forward[bottom].mean())
            traded = turnover(held, previous[model])
            previous[model] = held
            model_results[model] = {
                "top_return": gross,
                "bottom_return": bottom_mean,
                "top_bottom_return": gross - bottom_mean,
                "top_excess": gross - universe_mean,
                "long_turnover": traded,
                "net_top_return": {str(bps): gross - traded * bps / 10000.0 for bps in COSTS_BPS},
                "net_top_excess": {
                    str(bps): gross - universe_mean - traded * bps / 10000.0 for bps in COSTS_BPS
                },
            }
        records.append({
            "date": date,
            "n_names": len(names),
            "universe_return": universe_mean,
            "quality_coverage": quality_diag,
            "models": model_results,
        })
        coverage[date] = quality_diag
    return records, coverage


def main() -> None:
    user_agent = os.environ.get("SEC_USER_AGENT", "CapstoneResearch/1.0")
    with open(FOLD_CACHE, "rb") as handle:
        rows = pickle.load(handle)
    names = {name for row in rows for name in row.get("names", [])}
    companies, sec_cache = load_or_fetch_company_facts(names, user_agent)
    records, coverage_by_date = evaluate_rows(rows, companies)
    if not records:
        raise SystemExit("No SEC quality evaluation records were generated")

    parts = {
        split: [row for row in records if start <= row["date"] <= end]
        for split, start, end in SPLITS
    }
    comparisons = {}
    comparisons_sets = [*parts.items(), ("all", records)]
    for offset, (split, subset) in enumerate(comparisons_sets):
        comparisons[split] = {
            "quality_momentum_minus_momentum": paired_comparison(
                subset, "quality_momentum_equal_blend", "momentum_126_skip21",
                "net_top_return", "10", seed=8100 + offset * 2,
            ),
            "quality_minus_momentum": paired_comparison(
                subset, "quality_only", "momentum_126_skip21",
                "net_top_return", "10", seed=8101 + offset * 2,
            ),
        }
    segments = {
        split: {
            model: return_summary(
                [row["models"][model]["net_top_return"]["10"] for row in subset],
                seed=8200 + split_index * 10 + model_index,
            )
            for model_index, model in enumerate(MODELS)
        }
        for split_index, (split, subset) in enumerate({**parts, "all": records}.items())
    }
    coverage = {}
    for split, subset in {**parts, "all": records}.items():
        fractions = [row["quality_coverage"]["coverage_fraction"] for row in subset]
        covered = [row["quality_coverage"]["covered_companies"] for row in subset]
        coverage[split] = {
            "mean_fraction": float(np.mean(fractions)) if fractions else 0.0,
            "median_covered": float(np.median(covered)) if covered else 0.0,
        }

    log = json.load(open(LOG_PATH)) if os.path.exists(LOG_PATH) else empty_log()
    log = seed_trials(log)
    known = {item["id"] for item in log["trials"]}
    for identifier, model, label in (
        ("sec_quality_v1:quality_only", "quality_only", "SEC annual quality"),
        ("sec_quality_v1:quality_momentum", "quality_momentum_equal_blend", "SEC quality + momentum"),
    ):
        if identifier in known:
            continue
        values = np.asarray([row["models"][model]["net_top_excess"]["10"] for row in records])
        log["trials"].append({
            "id": identifier, "family": "sec_quality_v1", "scope": "sec_quality_v1",
            "model": model, "label": label, "folds": len(values),
            "sharpe": float(values.mean() / values.std(ddof=1)) if len(values) > 2 and values.std(ddof=1) > 0 else 0.0,
            "mean_excess": float(values.mean()),
        })
    trial_sharpes = [float(item["sharpe"]) for item in log["trials"]]
    holdout = parts["holdout"]
    alpha = {
        model: factor_alpha(holdout, model)
        for model in ("momentum_126_skip21", "quality_only", "quality_momentum_equal_blend")
    }
    dsr = {
        model: deflated_sharpe(
            np.asarray([row["models"][model]["net_top_excess"]["10"] for row in holdout]),
            trial_sharpes,
        )
        for model in ("momentum_126_skip21", "quality_only", "quality_momentum_equal_blend")
    }
    payload = {
        "protocol": PROTOCOL,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "folds": len(records), "start": records[0]["date"], "end": records[-1]["date"],
        "companies_requested": len(names),
        "companies_fetched": len(companies),
        "unavailable_companies": sec_cache.get("unavailable", []),
        "comparisons": comparisons,
        "segments": segments,
        "coverage": coverage,
        "alpha": alpha,
        "dsr": dsr,
        "trial_count": len(log["trials"]),
        "records": records,
        "coverage_by_date": coverage_by_date,
    }
    os.makedirs(DEMO, exist_ok=True)
    with open(LOG_PATH, "w") as handle:
        json.dump(log, handle, indent=2)
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2)
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown(payload))
    print(f"SEC quality test: {len(records)} folds; {len(companies)}/{len(names)} companies; {len(log['trials'])} trials")
    for split, comparison in comparisons.items():
        result = comparison["quality_momentum_minus_momentum"]
        print(f"  {split:<12} quality blend minus momentum {result['mean']:+.2%}/mo (p+ {result['p_positive']:.3f})")
    print(f"Wrote {REPORT_MD}\nWrote {REPORT_JSON}")


if __name__ == "__main__":
    main()
