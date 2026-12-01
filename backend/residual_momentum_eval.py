"""Test one fixed stock-specific (factor-residual) momentum signal.

Estimate stock exposures from 252 trailing sessions, then accumulate the next
231 daily residual returns (ending 21 sessions before rebalance). The exposure
window does not overlap the residual-momentum measurement window. Compare the
top-20 long-only portfolio with 6–1 momentum on the exact same eligible names.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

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
DETAILS_PATH = os.path.join(DEMO, "head_pit_details.json")
ETF_PATH = os.path.join(ROOT, "data", "external", "sector_etf_adjusted_close.csv")
LOG_PATH = os.path.join(DEMO, "experiment_log.json")
REPORT_JSON = os.path.join(DEMO, "residual_momentum_v2.json")
REPORT_MD = os.path.join(DEMO, "residual_momentum_v2.md")
PROTOCOL = "market-sector-residual-momentum-v2"
FACTOR_COLUMNS = ("SPY", "XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY")
TOP_N = 20
ESTIMATION_WINDOW = 252
MOMENTUM_WINDOW = 231
SKIP = 21
COSTS = (10, 25)
BLOCK = 6
SPLITS = (
    ("development", "2014-08-01", "2021-12-31"),
    ("validation", "2022-01-01", "2023-12-31"),
    ("holdout", "2024-01-01", "2026-12-31"),
    ("all", "1900-01-01", "2999-12-31"),
)


def residual_momentum_scores(stock_returns: pd.DataFrame, factor_returns: pd.DataFrame,
                             names: list[str], position: int) -> np.ndarray:
    """Past-only factor betas; residual returns start after the fit window."""
    momentum_stop = position - SKIP + 1
    momentum_start = momentum_stop - MOMENTUM_WINDOW
    train_stop = momentum_start
    train_start = train_stop - ESTIMATION_WINDOW
    if train_start < 0 or momentum_stop - momentum_start != MOMENTUM_WINDOW:
        return np.full(len(names), np.nan)
    train_x = factor_returns.iloc[train_start:train_stop].to_numpy(dtype=float)
    score_x = factor_returns.iloc[momentum_start:momentum_stop].to_numpy(dtype=float)
    train_y = stock_returns.iloc[train_start:train_stop].reindex(columns=names).to_numpy(dtype=float)
    score_y = stock_returns.iloc[momentum_start:momentum_stop].reindex(columns=names).to_numpy(dtype=float)
    if not np.isfinite(train_x).all() or not np.isfinite(score_x).all():
        return np.full(len(names), np.nan)
    valid = np.isfinite(train_y).all(axis=0) & np.isfinite(score_y).all(axis=0)
    scores = np.full(len(names), np.nan)
    if not valid.any():
        return scores
    design = np.column_stack([np.ones(len(train_x)), train_x])
    score_design = np.column_stack([np.ones(len(score_x)), score_x])
    coefficients, *_ = np.linalg.lstsq(design, train_y[:, valid], rcond=1e-10)
    residuals = score_y[:, valid] - score_design @ coefficients
    scores[valid] = residuals.sum(axis=0)
    return scores


def make_scored_folds(details: list[dict], stock_returns: pd.DataFrame,
                      factor_returns: pd.DataFrame) -> tuple[list[dict], dict]:
    folds, counts = [], []
    for source in details:
        date = pd.Timestamp(source["date"])
        if date not in stock_returns.index:
            continue
        pos = stock_returns.index.get_loc(date)
        if not isinstance(pos, (int, np.integer)):
            raise ValueError(f"Duplicate price date {date.date()}")
        names = list(source["names"])
        score = residual_momentum_scores(stock_returns, factor_returns, names, pos)
        momentum = np.asarray(source["scores"]["momentum_126_skip21"], dtype=float)
        forward = np.asarray(source["forward_return"], dtype=float)
        eligible = np.flatnonzero(np.isfinite(score) & np.isfinite(momentum) & np.isfinite(forward))
        if len(eligible) < 2 * TOP_N:
            continue
        folds.append({"date": source["date"], "names": names, "eligible": eligible,
                      "score": score, "momentum": momentum, "forward": forward})
        counts.append(len(eligible))
    if not folds:
        raise SystemExit("No folds have sufficient history for residual momentum")
    return folds, {"median_names": float(np.median(counts)), "minimum_names": min(counts),
                   "maximum_names": max(counts)}


def portfolio_returns(folds: list[dict]) -> dict:
    previous = {"candidate": None, "momentum": None}
    returns = {model: {str(cost): [] for cost in COSTS} for model in previous}
    excess = {model: {str(cost): [] for cost in COSTS} for model in previous}
    paired = {str(cost): [] for cost in COSTS}
    for fold in folds:
        eligible, names, forward = fold["eligible"], fold["names"], fold["forward"]
        universe_return = float(forward[eligible].mean())
        fold_net = {}
        for model, score in (("candidate", fold["score"]), ("momentum", fold["momentum"])):
            chosen = eligible[np.argsort(-score[eligible], kind="stable")[:TOP_N]]
            holdings = {names[i] for i in chosen}
            turnover = 1.0 if previous[model] is None else 2.0 * (1.0 - len(holdings & previous[model]) / TOP_N)
            previous[model] = holdings
            gross = float(forward[chosen].mean())
            fold_net[model] = {}
            for cost in COSTS:
                key = str(cost)
                net = gross - turnover * cost / 10000.0
                returns[model][key].append(net)
                excess[model][key].append(net - universe_return)
                fold_net[model][key] = net
        for cost in COSTS:
            key = str(cost)
            paired[key].append(fold_net["candidate"][key] - fold_net["momentum"][key])
    return {"returns": returns, "excess": excess, "paired": paired}


def evaluate(folds: list[dict], *, seed: int) -> dict:
    result = {}
    for split_index, (split, start, end) in enumerate(SPLITS):
        selected = [fold for fold in folds if start <= fold["date"] <= end]
        if not selected:
            continue
        series = portfolio_returns(selected)
        result[split] = {"n": len(selected), "models": {}, "paired": {}}
        for model in ("candidate", "momentum"):
            result[split]["models"][model] = {}
            for cost in COSTS:
                key = str(cost)
                path = return_summary(series["returns"][model][key], seed=seed + split_index + cost)
                excess = block_summary(series["excess"][model][key], seed=seed + split_index + cost + 100)
                result[split]["models"][model][key] = {
                    **path, "mean_excess": excess["mean"],
                    "excess_path": series["excess"][model][key],
                }
        for cost in COSTS:
            key = str(cost)
            result[split]["paired"][key] = block_summary(
                series["paired"][key], seed=seed + split_index * 10 + cost, block=BLOCK,
            )
    return result


def markdown(payload: dict) -> str:
    lines = [
        "# Sector-residual momentum screen",
        "",
        f"Protocol `{PROTOCOL}`; {payload['folds']} matched folds "
        f"({payload['start']} → {payload['end']}); median universe {payload['coverage']['median_names']:.0f} names.",
        "Betas to SPY plus 9 long-history sector ETFs are fit on the preceding 252 sessions. XLC and XLRE are excluded because their price histories start later. Stock-specific residual returns are accumulated over the next 231 sessions, skipping the most recent 21. The fit and scored windows do not overlap.",
        "Top-20 long-only; costs are 10/25 bps per dollar turnover. Momentum is matched on the same names/dates.",
        "",
        "| Split | Folds | Candidate CAGR | Sharpe | Δ vs 6–1/mo (95% CI) | p+ |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for split in ("development", "validation", "holdout", "all"):
        row = payload["results"].get(split)
        if not row:
            continue
        stats, test = row["models"]["candidate"]["10"], row["paired"]["10"]
        ci = test["ci95"]
        lines.append(
            f"| {split} | {row['n']} | {stats['cagr']:+.2%} | {stats['sharpe']:+.2f} | "
            f"{test['mean']:+.2%} ([{ci[0]:+.2%}, {ci[1]:+.2%}]) | {test['p_one_sided']:.3f} |"
        )
    wide = payload.get("wide", {})
    if wide:
        lines.extend(["", "## 200-name breadth check", "",
                      "| Split | Folds | Candidate CAGR | Sharpe | Δ vs 6–1/mo (95% CI) | p+ |",
                      "|---|---:|---:|---:|---:|---:|"])
        for split in ("development", "validation", "holdout", "all"):
            row = wide.get("results", {}).get(split)
            if not row:
                continue
            stats, test = row["models"]["candidate"]["10"], row["paired"]["10"]
            ci = test["ci95"]
            lines.append(
                f"| {split} | {row['n']} | {stats['cagr']:+.2%} | {stats['sharpe']:+.2f} | "
                f"{test['mean']:+.2%} ([{ci[0]:+.2%}, {ci[1]:+.2%}]) | {test['p_one_sided']:.3f} |"
            )
    lines.extend([
        "", "## Interpretation limits", "",
        "This is one fixed hypothesis, not a parameter sweep. Historical dates are contaminated by prior project work; only development/validation can screen it, and any survivor needs a fresh prospective ledger. The factor residual is a proxy, not a canonical industry-neutral factor portfolio.",
        "", "Generated files: `data/demo/residual_momentum_v2.json`, `data/demo/residual_momentum_v2.md`.",
    ])
    return "\n".join(lines) + "\n"


def register_trial(result: dict, folds: list[dict]) -> int:
    if not os.path.exists(LOG_PATH):
        return 0
    with open(LOG_PATH) as handle:
        log = json.load(handle)
    trials = log.setdefault("trials", [])
    identifier = f"{PROTOCOL}:residual_12_1"
    if not any(row.get("id") == identifier for row in trials):
        values = np.asarray(result["all"]["models"]["candidate"]["10"]["excess_path"], dtype=float)
        std = float(values.std(ddof=1)) if len(values) > 1 else 0.0
        trials.append({
            "id": identifier, "family": PROTOCOL, "scope": PROTOCOL,
            "model": "sector_residual_momentum_12_1", "label": "SPY/sector residual 12-1 momentum (stable factors)",
            "folds": len(folds), "sharpe": float(values.mean() / std) if std > 0 else 0.0,
            "mean_excess": float(values.mean()) if len(values) else 0.0,
        })
        with open(LOG_PATH, "w") as handle:
            json.dump(log, handle, indent=2)
            handle.write("\n")
    return len(trials)


def main() -> None:
    if not os.path.exists(DETAILS_PATH) or not os.path.exists(ETF_PATH):
        raise SystemExit("Need method-search fold scores and cached sector ETF prices")
    with open(DETAILS_PATH) as handle:
        details = json.load(handle)["folds"]
    market = load_market_data(include_outcomes=True)
    prices = market["prices"].sort_index()
    prices.index = pd.to_datetime(prices.index)
    daily = pd.DataFrame({name: log_returns(prices[name]) for name in prices.columns}, index=prices.index)
    etf = pd.read_csv(ETF_PATH, index_col=0, parse_dates=True).sort_index()
    factors = log_returns(etf.reindex(columns=FACTOR_COLUMNS))
    folds, coverage = make_scored_folds(details, daily, factors)
    result = evaluate(folds, seed=55001)
    wide_details = build_point_in_time_details(
        prices, daily, market["members_all"].reindex(index=prices.index).fillna(False).astype(bool),
        load_dollar_volume(prices), market["total_loss_returns"].reindex(index=prices.index),
        200, folds[0]["date"], folds[-1]["date"],
    )
    wide_folds, wide_coverage = make_scored_folds(wide_details, daily, factors)
    wide_result = evaluate(wide_folds, seed=55101)
    trial_count = register_trial(result, folds)
    payload = {
        "protocol": PROTOCOL, "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "folds": len(folds), "start": folds[0]["date"], "end": folds[-1]["date"],
        "coverage": coverage, "results": result, "trial_count": trial_count,
        "wide": {"folds": len(wide_folds), "coverage": wide_coverage, "results": wide_result},
    }
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2)
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown(payload))
    print(f"Residual momentum: {len(folds)} folds; 200-name folds={len(wide_folds)}; trial count={trial_count}")
    for split in ("development", "validation", "holdout"):
        row = result.get(split)
        if row:
            test = row["paired"]["10"]
            print(f"{split}: Δ {test['mean']:+.2%}/mo, p+ {test['p_one_sided']:.3f}")
    print(f"Wrote {os.path.relpath(REPORT_MD, ROOT)}")


if __name__ == "__main__":
    main()
