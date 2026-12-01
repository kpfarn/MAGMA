"""Test standard 3-1 and 12-1 momentum horizons against the 6-1 baseline.

This is a fixed, historical factor comparison, not a model search. Signal
windows end 21 sessions before each rebalance; all strategies use the exact
same point-in-time names and forward returns on a 252-day-complete cohort.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

try:  # flat imports when run from backend/
    from formulas import log_returns
    from head_pit_eval import block_summary, forward_targets, load_dollar_volume, percentile, return_summary
    from panel import load_market_data
except ImportError:  # package import
    from .formulas import log_returns
    from .head_pit_eval import block_summary, forward_targets, load_dollar_volume, percentile, return_summary
    from .panel import load_market_data


ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
DETAILS_PATH = os.path.join(DEMO, "head_pit_details.json")
LOG_PATH = os.path.join(DEMO, "experiment_log.json")
REPORT_JSON = os.path.join(DEMO, "momentum_horizon_v1.json")
REPORT_MD = os.path.join(DEMO, "momentum_horizon_v1.md")
PROTOCOL = "fixed-cross-sectional-momentum-horizons-v1"
TOP_N = 20
SKIP = 21
WINDOW = 126
HORIZON = 21
EVERY = 21
COSTS = (10, 25)
BOOTSTRAP_BLOCK = 6
MODELS = {
    "momentum_63_skip21": {"lookback": 63, "label": "3–1 momentum"},
    "momentum_126_skip21": {"lookback": 126, "label": "6–1 momentum (control)"},
    "momentum_252_skip21": {"lookback": 252, "label": "12–1 momentum"},
    "near_52_week_high": {"lookback": 252, "label": "52-week-high strength", "kind": "high"},
}
NEW_SIGNALS = tuple(model for model in MODELS if model != "momentum_126_skip21")
SPLITS = (
    ("development", "2014-08-01", "2021-12-31"),
    ("validation", "2022-01-01", "2023-12-31"),
    ("holdout", "2024-01-01", "2026-12-31"),
    ("all", "1900-01-01", "2999-12-31"),
)


def momentum_signal(daily_log_returns: pd.DataFrame, names: list[str], position: int,
                    lookback: int, skip: int = SKIP) -> np.ndarray:
    """Trailing cumulative log return ending ``skip`` sessions before position."""
    start = position - lookback + 1
    stop = position - skip + 1  # exclusive; includes t-skip, excludes t-skip+1..t
    if start < 0 or stop - start != lookback - skip:
        return np.full(len(names), np.nan)
    history = daily_log_returns.iloc[start:stop].reindex(columns=names)
    values = history.to_numpy(dtype=float)
    valid = np.isfinite(values).all(axis=0)
    scores = np.full(len(names), np.nan)
    scores[valid] = values[:, valid].sum(axis=0)
    return scores


def high_signal(adjusted_close: pd.DataFrame, names: list[str], position: int,
                lookback: int = 252) -> np.ndarray:
    """Current adjusted close divided by its trailing one-year high."""
    start = position - lookback + 1
    if start < 0:
        return np.full(len(names), np.nan)
    window = adjusted_close.iloc[start : position + 1].reindex(columns=names).to_numpy(dtype=float)
    valid = np.isfinite(window).all(axis=0) & (window[-1] > 0)
    scores = np.full(len(names), np.nan)
    if valid.any():
        scores[valid] = window[-1, valid] / np.max(window[:, valid], axis=0)
    return scores


def score_folds(details: list[dict], daily_log_returns: pd.DataFrame,
                adjusted_close: pd.DataFrame) -> tuple[list[dict], dict]:
    scored = []
    coverage = []
    baseline_parity_errors = []
    for fold in details:
        date = pd.Timestamp(fold["date"])
        if date not in daily_log_returns.index:
            continue
        position = daily_log_returns.index.get_loc(date)
        if not isinstance(position, (int, np.integer)):
            raise ValueError(f"Duplicate price date {date.date()}")
        names = list(fold["names"])
        scores = {}
        for key, spec in MODELS.items():
            if spec.get("kind") == "high":
                scores[key] = high_signal(adjusted_close, names, position, spec["lookback"])
            else:
                scores[key] = momentum_signal(daily_log_returns, names, position, spec["lookback"])
        common = np.logical_and.reduce([np.isfinite(value) for value in scores.values()])
        common_indices = np.flatnonzero(common)
        if len(common_indices) < 2 * TOP_N:
            continue

        # Guard against silently evaluating a different definition of the
        # established 126-21 control than the original walk-forward screen.
        original = np.asarray(fold["scores"]["momentum_126_skip21"], dtype=float)
        rebuilt_rank = percentile(scores["momentum_126_skip21"])
        parity = common & np.isfinite(original)
        if parity.any():
            delta = rebuilt_rank[parity] - original[parity]
            baseline_parity_errors.append(float(np.max(np.abs(delta))))

        forward = np.asarray(fold["forward_return"], dtype=float)
        if forward.shape != (len(names),) or not np.isfinite(forward[common]).all():
            continue
        scored.append({
            "date": date.date().isoformat(),
            "names": names,
            "eligible_indices": common_indices,
            "scores": scores,
            "forward_return": forward,
        })
        coverage.append(len(common_indices))
    if not scored:
        raise SystemExit("No complete folds were available for the matched momentum comparison")
    if baseline_parity_errors and max(baseline_parity_errors) > 1e-8:
        raise ValueError(
            "Rebuilt 126-21 scores differ from the saved baseline; refusing to compare incompatible signals"
        )
    return scored, {
        "median_eligible_names": float(np.median(coverage)),
        "minimum_eligible_names": int(min(coverage)),
        "maximum_eligible_names": int(max(coverage)),
        "max_126_21_parity_error": max(baseline_parity_errors, default=None),
    }


def build_point_in_time_details(prices: pd.DataFrame, daily_log_returns: pd.DataFrame,
                                membership: pd.DataFrame, dollar_volume: pd.DataFrame,
                                total_returns: pd.DataFrame, universe_size: int,
                                start_date: str, end_date: str) -> list[dict]:
    """Rebuild the evaluator's liquidity/PIT universe without fitting any graph."""
    details = []
    stop = len(daily_log_returns) - HORIZON
    for position in range(WINDOW - 1, stop, EVERY):
        date = daily_log_returns.index[position]
        date_text = date.date().isoformat()
        if date_text < start_date or date_text > end_date:
            continue
        start = position - WINDOW + 1
        history = daily_log_returns.iloc[start : position + 1]
        active = membership.loc[date].reindex(prices.columns).fillna(False).astype(bool)
        valid_history = history.notna().all(axis=0)
        dollar_volume_window = dollar_volume.iloc[start : position + 1]
        average_dollar_volume = dollar_volume_window.mean(axis=0)
        eligible = active & valid_history & average_dollar_volume.notna() & (average_dollar_volume > 0)
        candidates = average_dollar_volume[eligible].sort_values(ascending=False, kind="stable")
        names = candidates.head(universe_size).index.tolist()
        if len(names) < 2 * TOP_N:
            continue
        target = forward_targets(total_returns, names, position, HORIZON)
        if target is None:
            continue
        baseline = momentum_signal(daily_log_returns, names, position, 126)
        details.append({
            "date": date.date().isoformat(),
            "names": names,
            "scores": {"momentum_126_skip21": percentile(baseline)},
            "forward_return": target["return"],
        })
    return details


def portfolio_returns(folds: list[dict]) -> dict:
    previous: dict[str, set[str] | None] = {model: None for model in MODELS}
    returns = {model: {str(cost): [] for cost in COSTS} for model in MODELS}
    excess = {model: {str(cost): [] for cost in COSTS} for model in MODELS}
    turnovers = {model: [] for model in MODELS}
    for fold in folds:
        eligible = fold["eligible_indices"]
        forward = fold["forward_return"]
        universe_return = float(forward[eligible].mean())
        names = fold["names"]
        for model in MODELS:
            order = eligible[np.argsort(-fold["scores"][model][eligible], kind="stable")]
            chosen = order[:TOP_N]
            holdings = {names[index] for index in chosen}
            old = previous[model]
            turnover = 1.0 if old is None else 2.0 * (1.0 - len(holdings & old) / TOP_N)
            previous[model] = holdings
            turnovers[model].append(turnover)
            gross_return = float(forward[chosen].mean())
            for cost in COSTS:
                net = gross_return - turnover * cost / 10000.0
                returns[model][str(cost)].append(net)
                excess[model][str(cost)].append(net - universe_return)
    return {"returns": returns, "excess": excess, "turnover": turnovers}


def _select_dates(folds: list[dict], start: str, end: str) -> list[dict]:
    return [fold for fold in folds if start <= fold["date"] <= end]


def evaluate(folds: list[dict], *, seed: int = 17301) -> dict:
    results = {}
    for split_index, (split, start, end) in enumerate(SPLITS):
        selected = _select_dates(folds, start, end)
        if not selected:
            continue
        series = portfolio_returns(selected)
        results[split] = {"n": len(selected), "models": {}, "vs_6_1": {}}
        for model in MODELS:
            results[split]["models"][model] = {}
            for cost in COSTS:
                key = str(cost)
                path = return_summary(series["returns"][model][key], seed=seed + split_index)
                excess = block_summary(
                    series["excess"][model][key], seed=seed + split_index + cost,
                    block=BOOTSTRAP_BLOCK,
                )
                results[split]["models"][model][key] = {
                    **path,
                    "mean_excess": excess["mean"],
                    "excess_ci95": excess["ci95"],
                    "excess_p_one_sided": excess["p_one_sided"],
                    "mean_turnover": float(np.mean(series["turnover"][model])),
                }
        for candidate_index, model in enumerate(NEW_SIGNALS):
            results[split]["vs_6_1"][model] = {}
            for cost in COSTS:
                key = str(cost)
                differences = np.asarray(series["returns"][model][key]) - np.asarray(
                    series["returns"]["momentum_126_skip21"][key]
                )
                results[split]["vs_6_1"][model][key] = block_summary(
                    differences.tolist(),
                    seed=seed + 100 + split_index * 10 + candidate_index * 2 + COSTS.index(cost),
                    block=BOOTSTRAP_BLOCK,
                )
    return results


def _pct(value: float | None) -> str:
    return "—" if value is None else f"{value:+.2%}"


def markdown(payload: dict) -> str:
    lines = [
        "# Fixed momentum-horizon comparison",
        "",
        f"Protocol `{PROTOCOL}`; {payload['folds']} matched monthly folds "
        f"({payload['start']} → {payload['end']}); top {TOP_N} equal-weight long-only.",
        "",
        "Fixed signals: 3–1 (63 sessions, skip 21), 6–1 control (126, skip 21), "
        "conventional 12–1 (252, skip 21), and current price relative to its trailing "
        "52-week high. All use the same 252-session-complete "
        "names, forward returns, rebalance dates, and costs. No lookback/weight search was run.",
        f"Median matched names: {payload['coverage']['median_eligible_names']:.0f} "
        f"({payload['coverage']['minimum_eligible_names']}–{payload['coverage']['maximum_eligible_names']}); "
        f"rebuilt 6–1 score max absolute parity error: {payload['coverage']['max_126_21_parity_error']:.2e}.",
        "Costs: 10 and 25 bps per dollar of long-side turnover; paired six-fold moving-block intervals.",
        "",
        "## Net portfolio results",
        "",
        "| Split | Folds | Signal | CAGR @10bp | Sharpe @10bp | Max DD @10bp | Excess vs matched universe/mo | Turnover |",
        "|---|---:|---|---:|---:|---:|---:|---:|",
    ]
    for split in ("development", "validation", "holdout", "all"):
        section = payload["results"].get(split)
        if not section:
            continue
        for model, spec in MODELS.items():
            stats = section["models"][model]["10"]
            lines.append(
                f"| {split} | {section['n']} | {spec['label']} | {_pct(stats['cagr'])} | "
                f"{stats['sharpe']:+.2f} | {_pct(stats['max_drawdown'])} | "
                f"{_pct(stats['mean_excess'])} | {stats['mean_turnover']:.2f}x |"
            )
    lines.extend([
        "",
        "## Paired return difference vs the 6–1 control",
        "",
        "Positive differences favor the alternative horizon. These are nominal retrospective intervals; all historical outcomes have been inspected in prior work.",
        "",
        "| Split | Candidate | Cost | Mean difference/mo | 95% CI | One-sided p |",
        "|---|---|---:|---:|---:|---:|",
    ])
    for split in ("development", "validation", "holdout", "all"):
        section = payload['results'].get(split)
        if not section:
            continue
        for model in NEW_SIGNALS:
            for cost in COSTS:
                test = section["vs_6_1"][model][str(cost)]
                ci = test["ci95"]
                p = "—" if test["p_one_sided"] is None else f"{test['p_one_sided']:.3f}"
                lines.append(
                    f"| {split} | {MODELS[model]['label']} | {cost} bps | {_pct(test['mean'])} | "
                    f"[{_pct(ci[0])}, {_pct(ci[1])}] | {p} |"
                )
    wide = payload.get("wide_results")
    if wide:
        lines.extend([
            "",
            "## 200-name breadth check",
            "",
            f"Same fixed signals on {wide['folds']} 200-name PIT folds; median complete-history coverage "
            f"{wide['coverage']['median_eligible_names']:.0f} names. No model was refit.",
            "",
            "| Split | Signal | CAGR @10bp | Sharpe | Max DD | Difference vs 6–1/mo (95% CI) |",
            "|---|---|---:|---:|---:|---:|",
        ])
        for split in ("development", "validation", "holdout", "all"):
            section = wide["results"].get(split)
            if not section:
                continue
            for model, spec in MODELS.items():
                stats = section["models"][model]["10"]
                if model == "momentum_126_skip21":
                    difference = "control"
                else:
                    delta = section["vs_6_1"][model]["10"]
                    ci = delta["ci95"]
                    difference = f"{_pct(delta['mean'])} ([{_pct(ci[0])}, {_pct(ci[1])}])"
                lines.append(
                    f"| {split} | {spec['label']} | {_pct(stats['cagr'])} | {stats['sharpe']:+.2f} | "
                    f"{_pct(stats['max_drawdown'])} | {difference} |"
                )
    lines.extend([
        "",
        "## Readout limits and next step",
        "",
        "The development/validation rows are the relevant retrospective screen; the 2024–2026 holdout is already contaminated by earlier project experiments. The 12–1 and 52-week-high signals are fixed literature-based pivots; 3–1 is a reference, not a parameter sweep. None is a new blind test. Any promising candidate must be frozen in a separate prospective ledger and compared against the existing 6–1 baseline without overlapping 21-session outcomes.",
        "",
        "This test uses observed adjusted-price returns and selected 100/200-name PIT cohorts. It does not establish capacity or account for market impact, tax, or delisting outcomes beyond the supplied fold labels.",
        "",
        "Generated files: `data/demo/momentum_horizon_v1.json`, `data/demo/momentum_horizon_v1.md`.",
    ])
    return "\n".join(lines) + "\n"


def register_trials(results: dict, folds: list[dict]) -> int:
    if not os.path.exists(LOG_PATH):
        return 0
    with open(LOG_PATH) as handle:
        log = json.load(handle)
    trials = log.setdefault("trials", [])
    known = {item.get("id") for item in trials}
    added = 0
    series = portfolio_returns(folds)
    for model in NEW_SIGNALS:
        identifier = f"{PROTOCOL}:{model}"
        if identifier in known:
            continue
        values = np.asarray(series["excess"][model]["10"], dtype=float)
        std = float(values.std(ddof=1)) if len(values) > 1 else 0.0
        trials.append({
            "id": identifier,
            "family": PROTOCOL,
            "scope": PROTOCOL,
            "model": model,
            "label": MODELS[model]["label"],
            "folds": len(folds),
            "sharpe": float(values.mean() / std) if std > 0 else 0.0,
            "mean_excess": float(values.mean()),
        })
        added += 1
    if added:
        with open(LOG_PATH, "w") as handle:
            json.dump(log, handle, indent=2)
            handle.write("\n")
    return len(trials)


def main() -> None:
    if not os.path.exists(DETAILS_PATH):
        raise SystemExit("Missing saved per-fold scores; run make method-search first to build head_pit_details.json")
    with open(DETAILS_PATH) as handle:
        details = json.load(handle)["folds"]
    market = load_market_data()
    prices = market["prices"].sort_index()
    prices.index = pd.to_datetime(prices.index)
    daily = log_returns(prices)
    folds, coverage = score_folds(details, daily, prices)
    results = evaluate(folds)
    trial_count = register_trials(results, folds)
    full_market = load_market_data(include_outcomes=True)
    full_prices = full_market["prices"].sort_index()
    full_prices.index = pd.to_datetime(full_prices.index)
    full_daily = pd.DataFrame({name: log_returns(full_prices[name]) for name in full_prices.columns}, index=full_prices.index)
    members = full_market["members_all"].reindex(index=full_prices.index).fillna(False).astype(bool)
    dollar_volume = load_dollar_volume(full_prices)
    wide_details = build_point_in_time_details(
        full_prices,
        full_daily,
        members,
        dollar_volume,
        full_market["total_loss_returns"].reindex(index=full_prices.index),
        200,
        folds[0]["date"],
        folds[-1]["date"],
    )
    wide_folds, wide_coverage = score_folds(wide_details, full_daily, full_prices)
    wide_results = evaluate(wide_folds, seed=18301)
    payload = {
        "protocol": PROTOCOL,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "folds": len(folds),
        "start": folds[0]["date"],
        "end": folds[-1]["date"],
        "top_n": TOP_N,
        "skip_sessions": SKIP,
        "costs_bps": list(COSTS),
        "coverage": coverage,
        "results": results,
        "wide_results": {
            "folds": len(wide_folds),
            "start": wide_folds[0]["date"],
            "end": wide_folds[-1]["date"],
            "coverage": wide_coverage,
            "results": wide_results,
        },
        "trial_count": trial_count,
        "sources": [os.path.relpath(DETAILS_PATH, ROOT), "data/panel/adjusted_close.csv"],
    }
    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2)
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown(payload))
    print(f"Momentum horizons: {len(folds)} folds; trial ledger now has {trial_count} entries")
    for split in ("development", "validation", "holdout"):
        print(f"{split:12}", end="")
        section = results.get(split, {})
        for model in MODELS:
            stats = section.get("models", {}).get(model, {}).get("10", {})
            diff = section.get("vs_6_1", {}).get(model, {}).get("10", {})
            print(f"  {MODELS[model]['label']}: CAGR {_pct(stats.get('cagr'))}, "
                  f"Sharpe {stats.get('sharpe', float('nan')):+.2f}, "
                  f"vs 6-1 {_pct(diff.get('mean'))}", end="")
        print()
    print(f"Wrote {os.path.relpath(REPORT_MD, ROOT)}")


if __name__ == "__main__":
    main()
