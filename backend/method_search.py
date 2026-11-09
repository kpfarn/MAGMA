"""Search signal/portfolio tweaks on saved per-fold scores, then gate the holdout.

The search runs only on the development and validation windows. The holdout is
read once for the selected candidate. Because the same folds have now been used
for model development, a passing holdout is still exploratory; it is not a
substitute for the locked prospective ledger.

Input is the JSON written by::

    head_pit_eval.py --sandbox --dump-scores data/demo/head_pit_details.json

Usage::

    python method_search.py --details ../data/demo/head_pit_details.json
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone

import numpy as np

try:  # flat imports when run from backend/
    from head_pit_eval import block_summary, corr, momentum_residual, return_summary
    from sandbox_eval import deflated_sharpe, empty_log, seed_trials
except ImportError:  # package import
    from .head_pit_eval import block_summary, corr, momentum_residual, return_summary
    from .sandbox_eval import deflated_sharpe, empty_log, seed_trials

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
LOG_PATH = os.path.join(DEMO, "experiment_log.json")
REPORT_JSON = os.path.join(DEMO, "method_search.json")
REPORT_MD = os.path.join(DEMO, "method_search.md")

SPLITS = (
    ("development", "2014-08-01", "2021-12-31"),
    ("validation", "2022-01-01", "2023-12-31"),
    ("holdout", "2024-01-01", "2026-12-31"),
)
COST_BPS = 10.0
MIN_EFFECT = 0.0030
MAX_P = 0.05
MIN_DSR = 0.95
MIN_ALPHA_T = 1.645
BLEND_WEIGHTS = tuple(round(value, 1) for value in np.arange(0.1, 1.0, 0.1))


def split_folds(folds: list[dict]) -> dict[str, list[dict]]:
    return {
        name: [fold for fold in folds if start <= fold["date"] <= end]
        for name, start, end in SPLITS
    }


def candidate_signals(fold: dict, folds: list[dict] | None = None, index: int = 0) -> dict[str, np.ndarray]:
    """Signal variants available from one fold's stored percentile scores."""
    scores = fold["scores"]
    fl = np.asarray(scores["future_link"], dtype=float)
    fle = np.asarray(scores["future_link_expected"], dtype=float)
    momentum = np.asarray(scores["momentum_126_skip21"], dtype=float)
    fl_resid = momentum_residual(fl, momentum)
    fle_resid = momentum_residual(fle, momentum)
    candidates = {
        "future_link": fl,
        "future_link_expected": fle,
        "future_link_momentum_resid": fl_resid,
        "future_link_expected_momentum_resid": fle_resid,
        "future_link_expected_resid_plus_momentum": 0.5 * percentile(fle_resid) + 0.5 * momentum,
        "future_link_expected_x_momentum": fle * (0.5 + 0.5 * momentum),
        "future_link_expected_tilt": momentum + 0.25 * (fle - 0.5),
        "future_link_expected_risk_averse": fle + 0.2 * np.asarray(scores["low_volatility"], dtype=float),
        "future_link_expected_risk_seeking": fle - 0.2 * np.asarray(scores["low_volatility"], dtype=float),
        "future_link_expected_plus_resilience": fle + 0.2 * np.asarray(scores["resilience"], dtype=float),
    }
    for weight in BLEND_WEIGHTS:
        candidates[f"blend_fl_expected_{weight:.1f}"] = weight * fle + (1.0 - weight) * momentum
    if folds is not None:
        for model, short in (("future_link_expected", "exp"), ("future_link", "fl")):
            source = fle if model == "future_link_expected" else fl
            for lookback in (6, 12):
                for scale in (0.15, 0.3):
                    weight = regime_weight(folds, index, model, lookback, scale)
                    candidates[f"regime_{short}_l{lookback}_s{scale}"] = weight * source + (1.0 - weight) * momentum
    return candidates


def regime_weight(folds: list[dict], index: int, model: str, lookback: int, scale: float) -> float:
    """Past-only blend weight from trailing realized rank IC.

    A weight of 0.5 is neutral; positive trailing IC tilts toward the signal and
    negative IC tilts toward momentum.
    """
    start = max(0, index - lookback)
    values = []
    for prior in range(start, index):
        scores = np.asarray(folds[prior]["scores"][model], dtype=float)
        forward = np.asarray(folds[prior]["forward_return"], dtype=float)
        values.append(corr(scores, forward))
    ic = float(np.mean(values)) if values else 0.0
    return float(np.clip(0.5 + ic / scale, 0.0, 1.0))


def percentile(values: np.ndarray) -> np.ndarray:
    order = np.argsort(values, kind="stable")
    ranks = np.empty(len(values), dtype=float)
    ranks[order] = np.arange(len(values), dtype=float)
    if len(values) <= 1:
        return np.zeros_like(ranks)
    return ranks / (len(values) - 1)


def portfolio_returns(folds: list[dict], signal_name: str, top_n: int) -> tuple[list[float], list[float]]:
    """Sequential equal-weight top-N net returns and net excess vs the universe."""
    previous: set[str] = set()
    net_returns: list[float] = []
    net_excess: list[float] = []
    for fold_index, fold in enumerate(folds):
        if signal_name == "momentum_126_skip21":
            signals = np.asarray(fold["scores"]["momentum_126_skip21"], dtype=float)
        else:
            signals = candidate_signals(fold, folds=folds, index=fold_index)[signal_name]
        names = fold["names"]
        forward = np.asarray(fold["forward_return"], dtype=float)
        order = np.argsort(-signals, kind="stable")
        chosen = order[:top_n]
        holdings = {names[index] for index in chosen}
        turnover = len(holdings - previous) / top_n
        previous = holdings
        gross = float(forward[chosen].mean())
        universe = float(forward.mean())
        cost = turnover * COST_BPS / 10000.0
        net_returns.append(gross - cost)
        net_excess.append(gross - universe - cost)
    return net_returns, net_excess


def factor_long_short(folds: list[dict], model: str, top_n: int) -> list[float]:
    values = []
    for fold in folds:
        signal = np.asarray(fold["scores"][model], dtype=float)
        forward = np.asarray(fold["forward_return"], dtype=float)
        order = np.argsort(-signal, kind="stable")
        values.append(float(forward[order[:top_n]].mean() - forward[order[-top_n:]].mean()))
    return values


def factor_alpha(folds: list[dict], excess: list[float], top_n: int) -> dict:
    y = np.asarray(excess, dtype=float)
    factors = {
        "market": np.asarray([float(np.mean(fold["forward_return"])) for fold in folds], dtype=float),
        "momentum": np.asarray(factor_long_short(folds, "momentum_126_skip21", top_n), dtype=float),
        "low_vol": np.asarray(factor_long_short(folds, "low_volatility", top_n), dtype=float),
        "low_downside": np.asarray(factor_long_short(folds, "low_downside_frequency", top_n), dtype=float),
    }
    design = np.column_stack([np.ones(len(y))] + [factors[name] for name in factors])
    beta, _, rank, _ = np.linalg.lstsq(design, y, rcond=None)
    residual = y - design @ beta
    dof = max(len(y) - rank, 1)
    sigma2 = float(residual @ residual) / dof
    covariance = sigma2 * np.linalg.pinv(design.T @ design)
    se = float(np.sqrt(max(covariance[0, 0], 1e-18)))
    total = float(((y - y.mean()) ** 2).sum())
    r2 = 1.0 - float(residual @ residual) / total if total > 0 else 0.0
    return {"alpha": float(beta[0]), "alpha_t": float(beta[0] / se), "r_squared": float(r2)}


def evaluate_signal(folds: list[dict], signal_name: str, top_n: int, seed: int) -> dict:
    net, excess = portfolio_returns(folds, signal_name, top_n)
    path = return_summary(net, seed=seed)
    test = block_summary(excess, seed=seed + 1, block=6)
    return {
        "folds": len(folds),
        "net_cagr": path["cagr"],
        "net_sharpe": path["sharpe"],
        "net_max_drawdown": path["max_drawdown"],
        "net_excess_mean": test["mean"],
        "net_excess_p1": test["p_one_sided"],
        "_net": net,
        "_excess": excess,
    }


def incremental(folds: list[dict], signal_name: str, top_n: int, seed: int) -> dict:
    _, candidate_excess = portfolio_returns(folds, signal_name, top_n)
    _, momentum_excess = portfolio_returns(folds, "momentum_126_skip21", top_n)
    differences = np.asarray(candidate_excess) - np.asarray(momentum_excess)
    return block_summary(differences.tolist(), seed=seed, block=6)


def candidate_names(folds: list[dict]) -> list[str]:
    return sorted(candidate_signals(folds[0], folds=folds, index=0))


def clean(metrics: dict) -> dict:
    return {key: value for key, value in metrics.items() if not key.startswith("_")}


def markdown(payload: dict) -> str:
    lines = [
        "# Future-link method search",
        "",
        f"Generated {payload['generated_at']}; {payload['folds']} folds "
        f"({payload['start']} → {payload['end']}), top {payload['top_n']}, "
        f"{payload['cost_bps']:.0f} bps on long-side turnover.",
        "",
        "The search uses development and validation only. The holdout is read once for "
        "the selected candidate. Because these folds drove the selection, any holdout pass "
        "is exploratory and cannot replace the locked prospective ledger.",
        "",
        "## Selected candidate",
        "",
        f"**{payload['selected']}** — selected by validation incremental net excess versus momentum.",
        "",
        "| Split | Folds | Net CAGR | Net Sharpe | Net excess/mo | p1 | vs momentum/mo | p1 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name in ("development", "validation", "holdout"):
        item = payload["selected_detail"][name]
        lines.append(
            f"| {name} | {item['folds']} | {item['net_cagr']:+.2%} | {item['net_sharpe']:+.2f} | "
            f"{item['net_excess_mean']:+.2%} | {item['net_excess_p1']:.3f} | "
            f"{item['vs_momentum_mean']:+.2%} | {item['vs_momentum_p1']:.3f} |"
        )
    alpha = payload["selected_alpha"]
    dsr = payload["selected_dsr"]
    lines.extend([
        "",
        f"Holdout style-neutral alpha: **{alpha['alpha']:+.2%}/mo** (t {alpha['alpha_t']:+.2f}, "
        f"R² {alpha['r_squared']:.2f}). Deflated Sharpe: **{dsr['dsr']:.3f}** "
        f"across {dsr['trials']} logged trials.",
        "",
        f"**Gate verdict: {payload['verdict'].upper()}**"
        + (f" — failed: {', '.join(payload['failed_checks'])}" if payload["failed_checks"] else ""),
        "",
        "## Top candidates on validation",
        "",
        "| Candidate | Dev vs momentum | Val vs momentum |",
        "|---|---:|---:|"
    ])
    for row in payload["leaderboard"]:
        lines.append(
            f"| {row['name']} | {row['development']:+.2%} | {row['validation']:+.2%} |"
        )
    lines.extend([
        "",
        "## Limitations",
        "",
        "- No sector data, so sector neutrality is not tested.",
        "- The 200-name cohort is not re-scored in this search; a pass here still needs the wide-cohort check.",
        "- Every candidate in the leaderboard is a trial and is counted in the deflated Sharpe.",
        "- The fixed 21-session horizon and top-20 basket are retained; this is a signal/selection search, not a new architecture.",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--details", default=os.path.join(DEMO, "head_pit_details.json"))
    parser.add_argument("--top", type=int, default=20)
    parser.add_argument("--tag", default="", help="suffix for the report and trial ids, e.g. lgbm")
    args = parser.parse_args()
    suffix = f"_{args.tag}" if args.tag else ""
    report_json = os.path.join(DEMO, f"method_search{suffix}.json")
    report_md = os.path.join(DEMO, f"method_search{suffix}.md")
    trial_prefix = f"method_search{':' + args.tag if args.tag else ''}"

    with open(args.details) as handle:
        details = json.load(handle)
    folds = details["folds"]
    parts = split_folds(folds)
    names = candidate_names(folds)

    log = json.load(open(LOG_PATH)) if os.path.exists(LOG_PATH) else empty_log()
    log = seed_trials(log)

    # Score every candidate on development and validation only.
    scored = {}
    for offset, name in enumerate(names):
        development = incremental(parts["development"], name, args.top, seed=12000 + offset)
        validation = incremental(parts["validation"], name, args.top, seed=13000 + offset)
        scored[name] = {"development": development, "validation": validation}
        if all(trial["id"] != f"{trial_prefix}:{name}" for trial in log["trials"]):
            net, excess = portfolio_returns(folds, name, args.top)
            log["trials"].append({
                "id": f"{trial_prefix}:{name}",
                "family": "method_search",
                "scope": "head_pit_details",
                "model": name,
                "label": name,
                "folds": len(net),
                "sharpe": float(np.mean(net) / np.std(net, ddof=1)) if len(net) > 2 and np.std(net, ddof=1) > 0 else 0.0,
                "mean_excess": float(np.mean(excess)),
            })

    def selection_key(name: str) -> tuple[float, float]:
        return (scored[name]["validation"]["mean"], scored[name]["development"]["mean"])

    eligible = [
        name for name in names
        if scored[name]["development"]["mean"] > 0 and scored[name]["validation"]["mean"] > 0
    ]
    pool = eligible or names
    selected = max(pool, key=selection_key)

    # Single holdout read for the selected candidate.
    holdout_incremental = incremental(parts["holdout"], selected, args.top, seed=14000)
    holdout_metrics = evaluate_signal(parts["holdout"], selected, args.top, seed=15000)
    holdout_alpha = factor_alpha(parts["holdout"], holdout_metrics["_excess"], args.top)
    dsr = deflated_sharpe(np.asarray(holdout_metrics["_excess"]), [float(t["sharpe"]) for t in log["trials"]])

    detail = {}
    for offset, (name, _, _) in enumerate(SPLITS):
        metrics = evaluate_signal(parts[name], selected, args.top, seed=16000 + offset)
        pair = incremental(parts[name], selected, args.top, seed=17000 + offset)
        detail[name] = {**clean(metrics), "vs_momentum_mean": pair["mean"], "vs_momentum_p1": pair["p_one_sided"]}

    checks = {
        "effect": holdout_incremental["mean"] >= MIN_EFFECT,
        "p_value": holdout_incremental["p_one_sided"] < MAX_P,
        "deflated_sharpe": dsr["dsr"] >= MIN_DSR,
        "factor_alpha": holdout_alpha["alpha_t"] >= MIN_ALPHA_T and holdout_alpha["alpha"] > 0,
        "sign_consistency": detail["development"]["vs_momentum_mean"] > 0 and detail["validation"]["vs_momentum_mean"] > 0,
    }
    failed = [key for key, passed in checks.items() if not passed]

    leaderboard = []
    for name in names:
        leaderboard.append({
            "name": name,
            "development": scored[name]["development"]["mean"],
            "validation": scored[name]["validation"]["mean"],
        })
    leaderboard.sort(key=lambda row: row["validation"], reverse=True)

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "protocol": "head-method-search-v1",
        "tag": args.tag,
        "folds": len(folds), "start": folds[0]["date"], "end": folds[-1]["date"],
        "top_n": args.top, "cost_bps": COST_BPS,
        "selected": selected,
        "selected_detail": detail,
        "selected_alpha": holdout_alpha,
        "selected_dsr": dsr,
        "checks": checks,
        "failed_checks": failed,
        "verdict": "pass" if not failed else "fail",
        "leaderboard": leaderboard,
        "trial_count": len(log["trials"]),
        "caveat": "Selection was made on these folds; the holdout is exploratory, not confirmatory.",
    }
    os.makedirs(DEMO, exist_ok=True)
    with open(LOG_PATH, "w") as handle:
        json.dump(log, handle, indent=2)
    with open(report_json, "w") as handle:
        json.dump(payload, handle, indent=2)
    with open(report_md, "w") as handle:
        handle.write(markdown(payload))

    print(f"Method search: {len(names)} candidates, {len(folds)} folds, top {args.top}")
    print(f"  selected {selected}")
    for name in ("development", "validation", "holdout"):
        item = detail[name]
        print(f"  {name:<12} vs momentum {item['vs_momentum_mean']:+.2%}/mo (p {item['vs_momentum_p1']:.3f})")
    print(f"  holdout alpha {holdout_alpha['alpha']:+.2%}/mo (t {holdout_alpha['alpha_t']:+.2f})  DSR {dsr['dsr']:.3f}")
    print(f"  verdict {payload['verdict'].upper()} {failed}")
    print(f"Wrote {report_md}\nWrote {report_json}")


if __name__ == "__main__":
    main()
