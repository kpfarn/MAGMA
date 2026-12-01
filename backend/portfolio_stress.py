"""Risk-focused comparison of frozen portfolio scores on matched PIT folds.

This is an evaluation-only report: it reads saved fold returns and does not
refit signals, change graph construction, or select weights. Models are joined
by signal date before comparing drawdown and left-tail behavior.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import numpy as np


ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
HEADS_PATH = os.path.join(DEMO, "head_pit_eval.json")
QUALITY_PATH = os.path.join(DEMO, "sec_quality_v1.json")
REGIME_PATH = os.path.join(DEMO, "regime_switch.json")
COHORT_PATHS = {
    "100 names": os.path.join(DEMO, "head_pit_eval.json"),
    "100 names, buffer 10": os.path.join(DEMO, "head_pit_eval_buffer10.json"),
    "200 names": os.path.join(DEMO, "head_pit_eval_200.json"),
}
REPORT_JSON = os.path.join(DEMO, "portfolio_stress.json")
REPORT_MD = os.path.join(DEMO, "portfolio_stress.md")
FORWARD_PATH = os.path.join(DEMO, "head_pit_forward_v4.json")
PROTOCOL = "matched-pit-left-tail-diagnostics-v1"
MODELS = (
    "momentum_126_skip21",
    "future_link_expected",
    "low_volatility",
    "low_downside_frequency",
    "resilience",
    "quality_only",
    "quality_momentum_equal_blend",
)
COHORT_MODELS = (
    "momentum_126_skip21",
    "future_link_expected",
    "low_volatility",
    "low_downside_frequency",
)
SPLITS = (
    ("development", "2016-02-02", "2021-12-31"),
    ("validation", "2022-01-01", "2023-12-31"),
    ("holdout", "2024-01-01", "2026-12-31"),
    ("all", "1900-01-01", "2999-12-31"),
)
COHORT_SPLITS = (
    ("development", "2014-08-01", "2021-12-31"),
    ("validation", "2022-01-01", "2023-12-31"),
    ("holdout", "2024-01-01", "2026-12-31"),
    ("all", "1900-01-01", "2999-12-31"),
)
COSTS = (10, 25)
BLOCK_LENGTH = 6
BOOTSTRAP_SAMPLES = 4000
LABELS = {
    "momentum_126_skip21": "Momentum",
    "future_link_expected": "Future-link expected PR",
    "low_volatility": "Low volatility",
    "low_downside_frequency": "Low downside frequency",
    "resilience": "Resilience",
    "quality_only": "SEC quality",
    "quality_momentum_equal_blend": "Quality + momentum",
}
COHORT_LABELS = {
    "momentum_126_skip21": "Momentum",
    "future_link_expected": "Future-link expected PR",
    "low_volatility": "Low volatility",
    "low_downside_frequency": "Low downside frequency",
}


def load_json(path: str) -> dict:
    with open(path) as handle:
        return json.load(handle)


def prospective_status(path: str = FORWARD_PATH) -> dict | None:
    if not os.path.exists(path):
        return None
    predictions = load_json(path).get("predictions", [])
    settled = sum(prediction.get("settlement") is not None for prediction in predictions)
    return {"signals": len(predictions), "settled": settled, "pending": len(predictions) - settled}


def _net_return(model: dict, cost: int) -> float | None:
    value = model.get("net_top_return")
    if isinstance(value, dict):
        value = value.get(str(cost))
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if np.isfinite(value) else None


def matched_folds(heads: dict, quality: dict, regime: dict) -> list[dict]:
    """Join only complete records with identical signal dates across reports."""
    indexed = []
    for payload in (heads, quality, regime):
        indexed.append({row["date"]: row for row in payload["records"]})
    dates = sorted(set.intersection(*(set(item) for item in indexed)))
    rows = []
    for date in dates:
        head, quality_row, regime_row = (item[date] for item in indexed)
        models = {**head["models"], **quality_row["models"]}
        if not all(key in models for key in MODELS):
            continue
        if not all(_net_return(models[key], COSTS[0]) is not None for key in MODELS):
            continue
        rows.append({
            "date": date,
            "universe_return": float(quality_row["universe_return"]),
            "risk_on": bool(regime_row["risk_on"]),
            "returns": {
                key: {str(cost): _net_return(models[key], cost) for cost in COSTS}
                for key in MODELS
            },
        })
    return rows


def path_stats(values: list[float]) -> dict:
    returns = np.asarray(values, dtype=float)
    if not len(returns):
        return {"n": 0}
    wealth = np.cumprod(1.0 + returns)
    peaks = np.maximum.accumulate(np.concatenate(([1.0], wealth)))[1:]
    drawdowns = wealth / peaks - 1.0
    tail_count = max(1, int(np.ceil(0.10 * len(returns))))
    ordered = np.sort(returns)
    cutoff = float(np.quantile(returns, 0.10))
    tail = ordered[:tail_count]
    downside = returns[returns < 0]
    return {
        "n": int(len(returns)),
        "mean_monthly": float(returns.mean()),
        "cagr": float(wealth[-1] ** (12.0 / len(returns)) - 1.0) if np.all(1 + returns > 0) else None,
        "annualized_volatility": float(returns.std(ddof=1) * np.sqrt(12.0)) if len(returns) > 1 else 0.0,
        "sharpe": float(returns.mean() / returns.std(ddof=1) * np.sqrt(12.0)) if len(returns) > 1 and returns.std(ddof=1) > 0 else None,
        "max_drawdown": float(drawdowns.min()),
        "var_10": cutoff,
        "expected_shortfall_10": float(tail.mean()),
        "worst_month": float(returns.min()),
        "downside_mean": float(downside.mean()) if len(downside) else 0.0,
    }


def paired_tail_comparison(
    candidate: list[float], baseline: list[float], *, seed: int,
    samples: int = BOOTSTRAP_SAMPLES, block: int = BLOCK_LENGTH,
) -> dict:
    """Paired block-bootstrap differences; positive ES means a better tail."""
    candidate_values = np.asarray(candidate, dtype=float)
    baseline_values = np.asarray(baseline, dtype=float)
    if len(candidate_values) != len(baseline_values) or not len(candidate_values):
        raise ValueError("paired samples must have equal, non-zero lengths")
    rng = np.random.default_rng(seed)
    starts = rng.integers(
        0, len(candidate_values), size=(samples, int(np.ceil(len(candidate_values) / block)))
    )
    offsets = np.arange(block)
    sampled = ((starts[:, :, None] + offsets) % len(candidate_values)).reshape(samples, -1)
    sampled = sampled[:, : len(candidate_values)]
    sampled_candidate = candidate_values[sampled]
    sampled_baseline = baseline_values[sampled]
    mean_differences = np.mean(sampled_candidate - sampled_baseline, axis=1)
    tail_count = max(1, int(np.ceil(0.10 * len(candidate_values))))
    candidate_tails = np.sort(sampled_candidate, axis=1)[:, :tail_count]
    baseline_tails = np.sort(sampled_baseline, axis=1)[:, :tail_count]
    es_differences = candidate_tails.mean(axis=1) - baseline_tails.mean(axis=1)
    observed_mean = float(np.mean(candidate_values - baseline_values))
    observed_es = float(
        np.sort(candidate_values)[:tail_count].mean() - np.sort(baseline_values)[:tail_count].mean()
    )
    return {
        "n": int(len(candidate_values)),
        "mean_monthly_difference": observed_mean,
        "mean_difference_ci95": np.quantile(mean_differences, [0.025, 0.975]).tolist(),
        "expected_shortfall_10_difference": observed_es,
        "expected_shortfall_difference_ci95": np.quantile(es_differences, [0.025, 0.975]).tolist(),
    }


def _split_rows(rows: list[dict], start: str, end: str) -> list[dict]:
    return [row for row in rows if start <= row["date"] <= end]


def evaluate(rows: list[dict]) -> dict:
    results = {}
    for split_index, (split_name, start, end) in enumerate(SPLITS):
        subset = _split_rows(rows, start, end)
        if not subset:
            continue
        results[split_name] = {"n": len(subset), "models": {}, "paired_vs_momentum": {}}
        momentum = {
            str(cost): [row["returns"]["momentum_126_skip21"][str(cost)] for row in subset]
            for cost in COSTS
        }
        for model in MODELS:
            results[split_name]["models"][model] = {
                str(cost): path_stats([row["returns"][model][str(cost)] for row in subset])
                for cost in COSTS
            }
        for index, model in enumerate(MODELS):
            if model == "momentum_126_skip21":
                continue
            for cost in COSTS:
                candidate = [row["returns"][model][str(cost)] for row in subset]
                results[split_name]["paired_vs_momentum"][f"{model}@{cost}"] = paired_tail_comparison(
                    candidate, momentum[str(cost)], seed=31415 + split_index * 100 + index * 2 + COSTS.index(cost),
                )
        for cohort_name, selector in (
            ("spy_risk_off", lambda row: not row["risk_on"]),
            ("negative_universe", lambda row: row["universe_return"] < 0),
            ("universe_below_minus_3pct", lambda row: row["universe_return"] <= -0.03),
        ):
            cohort = [row for row in subset if selector(row)]
            results[split_name][cohort_name] = {
                "n": len(cohort),
                "models": {
                    model: path_stats([row["returns"][model]["10"] for row in cohort])
                    for model in MODELS
                },
            }
    return results


def evaluate_cohorts(reports: dict[str, dict], *, bootstrap_samples: int = BOOTSTRAP_SAMPLES) -> dict:
    """Check the same fixed rankings on the 100, buffered-100, and 200 cohorts."""
    indexed = {
        cohort: {row["date"]: row for row in report["records"]}
        for cohort, report in reports.items()
    }
    dates = sorted(set.intersection(*(set(rows) for rows in indexed.values())))
    cohort_results = {}
    for cohort_index, cohort in enumerate(reports):
        cohort_rows = []
        for date in dates:
            record = indexed[cohort][date]
            if not all(model in record["models"] for model in COHORT_MODELS):
                continue
            model_rows = record["models"]
            if not all(
                _net_return(model_rows[model], cost) is not None
                for model in COHORT_MODELS
                for cost in COSTS
            ):
                continue
            cohort_rows.append({
                "date": date,
                "returns": {
                    model: {str(cost): _net_return(model_rows[model], cost) for cost in COSTS}
                    for model in COHORT_MODELS
                },
            })
        sections = {}
        for split_index, (split, start, end) in enumerate(COHORT_SPLITS):
            subset = _split_rows(cohort_rows, start, end)
            if not subset:
                continue
            sections[split] = {
                "n": len(subset),
                "models": {
                    model: {
                        str(cost): path_stats([row["returns"][model][str(cost)] for row in subset])
                        for cost in COSTS
                    }
                    for model in COHORT_MODELS
                },
            }
            if split == "all":
                baseline_by_cost = {
                    cost: [row["returns"]["momentum_126_skip21"][str(cost)] for row in subset]
                    for cost in COSTS
                }
                sections[split]["paired_vs_momentum"] = {}
                for model_index, model in enumerate(COHORT_MODELS):
                    if model == "momentum_126_skip21":
                        continue
                    sections[split]["paired_vs_momentum"][model] = {}
                    for cost_index, cost in enumerate(COSTS):
                        candidate = [row["returns"][model][str(cost)] for row in subset]
                        sections[split]["paired_vs_momentum"][model][str(cost)] = paired_tail_comparison(
                            candidate,
                            baseline_by_cost[cost],
                            seed=42100 + cohort_index * 100 + model_index * 2 + cost_index,
                            samples=bootstrap_samples,
                        )
        cohort_results[cohort] = {
            "folds": len(cohort_rows),
            "start": cohort_rows[0]["date"] if cohort_rows else None,
            "end": cohort_rows[-1]["date"] if cohort_rows else None,
            "splits": sections,
        }
    return cohort_results


def _pct(value: float | None) -> str:
    return "—" if value is None else f"{value:+.2%}"


def markdown(payload: dict) -> str:
    lines = [
        "# Matched point-in-time portfolio stress diagnostics",
        "",
        f"Protocol `{PROTOCOL}`; {payload['folds']} matched monthly folds "
        f"({payload['start']} → {payload['end']}).",
        "",
        "Evaluation only: no signals were refit, no graph architecture changed, and no weights were selected.",
        "All strategies are compared on the exact intersection of SEC-quality, three-head, and regime-switch report dates.",
        "Costs are taken from each frozen report (10/25 bps per dollar of long turnover); stress-period rows use 10 bps.",
        "",
        "## Matched 10 bps results",
        "",
        "| Split | Model | CAGR | Sharpe | Max DD | ES 10% | Worst fold |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for split in ("development", "validation", "holdout", "all"):
        data = payload["results"].get(split)
        if not data:
            continue
        for model in MODELS:
            stats = data["models"][model]["10"]
            lines.append(
                f"| {split} | {LABELS[model]} | {_pct(stats['cagr'])} | "
                f"{stats['sharpe']:+.2f} | {_pct(stats['max_drawdown'])} | "
                f"{_pct(stats['expected_shortfall_10'])} | {_pct(stats['worst_month'])} |"
            )
    lines.extend([
        "",
        "## Full-period paired differences vs momentum",
        "",
        "Positive mean difference favors candidate returns; positive ES difference means a less-negative lower 10% tail.",
        "Intervals are paired six-fold moving-block bootstrap 95% CIs for descriptive risk summaries; these historical comparisons were not preregistered.",
        "",
        "| Model | Cost | Mean return difference (CI) | ES 10% difference (CI) |",
        "|---|---:|---:|---:|",
    ])
    all_results = payload["results"].get("all", {})
    for model in MODELS:
        if model == "momentum_126_skip21":
            continue
        for cost in COSTS:
            comparison = all_results.get("paired_vs_momentum", {}).get(f"{model}@{cost}")
            if not comparison:
                continue
            mean_ci, es_ci = comparison["mean_difference_ci95"], comparison["expected_shortfall_difference_ci95"]
            lines.append(
                f"| {LABELS[model]} | {cost} bps | {_pct(comparison['mean_monthly_difference'])} "
                f"([{_pct(mean_ci[0])}, {_pct(mean_ci[1])}]) | "
                f"{_pct(comparison['expected_shortfall_10_difference'])} "
                f"([{_pct(es_ci[0])}, {_pct(es_ci[1])}]) |"
            )
    lines.extend(["", "## Stress cohorts", ""])
    for cohort in ("spy_risk_off", "negative_universe", "universe_below_minus_3pct"):
        lines.extend([f"### {cohort.replace('_', ' ').title()}", "", "| Split | Folds | Model | Mean return | ES 10% |", "|---|---:|---|---:|---:|"])
        for split in ("development", "validation", "holdout", "all"):
            section = payload["results"].get(split, {}).get(cohort)
            if not section:
                continue
            for model in ("momentum_126_skip21", "future_link_expected", "low_volatility", "low_downside_frequency", "resilience", "quality_only", "quality_momentum_equal_blend"):
                stats = section["models"][model]
                lines.append(f"| {split} | {section['n']} | {LABELS[model]} | {_pct(stats.get('mean_monthly'))} | {_pct(stats.get('expected_shortfall_10'))} |")
        lines.append("")
    lines.extend([
        "## Universe and turnover-buffer robustness",
        "",
        "Same four frozen rankings, evaluated on each report's own point-in-time eligible cohort. The main comparison is 10 bps; 25 bps is cost sensitivity. Paired bootstrap intervals compare each candidate with momentum within the same dates and cohort.",
        "",
        "| Cohort | Split | Folds | Model | CAGR | Sharpe | Max DD | ES 10% |",
        "|---|---|---:|---|---:|---:|---:|---:|",
    ])
    for cohort, result in payload.get("cohort_robustness", {}).items():
        for split in ("development", "validation", "holdout", "all"):
            section = result["splits"].get(split)
            if not section:
                continue
            for model in COHORT_MODELS:
                stats = section["models"][model]["10"]
                lines.append(
                    f"| {cohort} | {split} | {section['n']} | {COHORT_LABELS[model]} | "
                    f"{_pct(stats['cagr'])} | {stats['sharpe']:+.2f} | "
                    f"{_pct(stats['max_drawdown'])} | {_pct(stats['expected_shortfall_10'])} |"
                )
    lines.extend([
        "",
        "### All-period tail improvement vs momentum",
        "",
        "| Cohort | Candidate | Cost | Mean return difference (95% CI) | ES 10% improvement (95% CI) |",
        "|---|---|---:|---:|",
    ])
    for cohort, result in payload.get("cohort_robustness", {}).items():
        comparisons = result["splits"].get("all", {}).get("paired_vs_momentum", {})
        for model, comparison in comparisons.items():
            for cost, cost_comparison in comparison.items():
                mean_ci = cost_comparison["mean_difference_ci95"]
                es_ci = cost_comparison["expected_shortfall_difference_ci95"]
                lines.append(
                    f"| {cohort} | {COHORT_LABELS[model]} | {cost} bps | "
                    f"{_pct(cost_comparison['mean_monthly_difference'])} "
                    f"([{_pct(mean_ci[0])}, {_pct(mean_ci[1])}]) | "
                    f"{_pct(cost_comparison['expected_shortfall_10_difference'])} "
                    f"([{_pct(es_ci[0])}, {_pct(es_ci[1])}]) |"
                )
    lines.extend([
        "",
        "## Interpretation limits",
        "",
        "These are retrospective diagnostics on previously inspected calendar dates, not a new holdout. Tail estimates are noisy, especially in the 2022–2023 validation window and conditional stress subsets. A lower expected shortfall or drawdown is not evidence of positive alpha; do not use this report to select a new blend. The prospective locked tests remain the route to confirmation.",
        "",
        f"Generated files: `data/demo/portfolio_stress.json`, `data/demo/portfolio_stress.md`.",
    ])
    forward = payload.get("prospective_ledger")
    if forward:
        lines[-2:-2] = [
            f"The existing locked prospective ledger currently has {forward['settled']} settled and "
            f"{forward['pending']} pending signals out of {forward['signals']}; its protocol requires "
            "60 non-overlapping signals before inference. The low-downside and momentum comparators "
            "are already included there, so do not alter that frozen protocol."
        ]
    return "\n".join(lines) + "\n"


def main() -> None:
    missing = [path for path in (HEADS_PATH, QUALITY_PATH, REGIME_PATH, *COHORT_PATHS.values()) if not os.path.exists(path)]
    if missing:
        raise SystemExit(
            "Missing required reports; run heads-eval-pit, heads-eval-pit-buffer, "
            "heads-eval-pit-wide, sec-quality, and regime-switch first: " + ", ".join(missing)
        )
    rows = matched_folds(load_json(HEADS_PATH), load_json(QUALITY_PATH), load_json(REGIME_PATH))
    if len(rows) < 24:
        raise SystemExit(f"Only {len(rows)} complete matched folds; expected at least 24")
    results = evaluate(rows)
    cohort_reports = {cohort: load_json(path) for cohort, path in COHORT_PATHS.items()}
    cohort_results = evaluate_cohorts(cohort_reports)
    payload = {
        "protocol": PROTOCOL,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "folds": len(rows),
        "start": rows[0]["date"],
        "end": rows[-1]["date"],
        "block_length": BLOCK_LENGTH,
        "bootstrap_samples": BOOTSTRAP_SAMPLES,
        "costs_bps": list(COSTS),
        "models": list(MODELS),
        "results": results,
        "cohort_robustness": cohort_results,
        "prospective_ledger": prospective_status(),
        "sources": [os.path.relpath(path, ROOT) for path in (HEADS_PATH, QUALITY_PATH, REGIME_PATH, *COHORT_PATHS.values())],
    }
    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2)
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown(payload))
    print(f"Matched {len(rows)} folds; wrote {os.path.relpath(REPORT_MD, ROOT)}")
    all_results = results["all"]
    for model in MODELS:
        item = all_results["models"][model]["10"]
        print(f"{LABELS[model]:28} CAGR {_pct(item['cagr']):>8} Sharpe {item['sharpe']:+.2f} "
              f"maxDD {_pct(item['max_drawdown']):>8} ES10 {_pct(item['expected_shortfall_10']):>8}")


if __name__ == "__main__":
    main()
