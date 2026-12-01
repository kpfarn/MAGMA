"""Conditional, stability-filtered return graph and matched baseline test.

Unlike the v2/v3 lead-lag network, edges here are regularized multivariate VAR
coefficients after removing latent common-return factors. A directed edge is kept
only when its positive sign appears in the full window and both half-windows.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

try:  # flat imports when run from backend/
    import future_link_v2 as v3
    from formulas import log_returns, pagerank
    from head_ablation import resilience_scores
    from head_pit_eval import (
        baseline_scores,
        evaluate,
        forward_targets,
        load_dollar_volume,
        make_snapshots,
        paired_comparison,
        summarize_records,
    )
    from panel import load_market_data
    from sandbox_eval import deflated_sharpe, empty_log, factor_alpha, seed_trials
except ImportError:  # package import
    from . import future_link_v2 as v3
    from .formulas import log_returns, pagerank
    from .head_ablation import resilience_scores
    from .head_pit_eval import (
        baseline_scores,
        evaluate,
        forward_targets,
        load_dollar_volume,
        make_snapshots,
        paired_comparison,
        summarize_records,
    )
    from .panel import load_market_data
    from .sandbox_eval import deflated_sharpe, empty_log, factor_alpha, seed_trials


ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
REPORT_JSON = os.path.join(DEMO, "conditional_graph_v4.json")
REPORT_MD = os.path.join(DEMO, "conditional_graph_v4.md")
LOG_PATH = os.path.join(DEMO, "experiment_log.json")
PROTOCOL = "conditional-pca-var-stable-v1"
UNIVERSE_SIZE = 100
WINDOW = 126
HORIZON = 21
EVERY = 21
MIN_TRAIN = 30
TOP = 20
TOP_K = 3
N_FACTORS = 5
RIDGE_ALPHA = 50.0
COSTS_BPS = (10, 25)
MODEL_KEYS = (
    "conditional_baseline", "conditional_graph", "momentum_126_skip21",
    "low_volatility", "low_downside_frequency",
)
SPLITS = (
    ("development", "2014-08-01", "2021-12-31"),
    ("validation", "2022-01-01", "2023-12-31"),
    ("holdout", "2024-01-01", "2026-12-31"),
)
GRAPH_FEATURES = np.array([*range(10), 13])
BASELINE_FEATURES = np.array([10, 11, 12])


def factor_residuals(returns: np.ndarray, n_factors: int = N_FACTORS) -> np.ndarray:
    """Remove the leading common return components using trailing-window PCA."""
    values = np.asarray(returns, dtype=float)
    centered = values - values.mean(axis=0, keepdims=True)
    factor_count = min(max(int(n_factors), 0), max(min(centered.shape) - 1, 0))
    if factor_count == 0:
        return centered
    left, singular, right = np.linalg.svd(centered, full_matrices=False)
    common = (left[:, :factor_count] * singular[:factor_count]) @ right[:factor_count]
    return centered - common


def fit_var_coefficients(returns: np.ndarray, alpha: float = RIDGE_ALPHA,
                         n_factors: int = N_FACTORS) -> np.ndarray:
    """Fit a standardized multi-output ridge VAR(3), returning source→target betas."""
    residual = factor_residuals(returns, n_factors=n_factors)
    n_days, n_assets = residual.shape
    max_lag = 3
    if n_days <= max_lag + 3 or n_assets < 2:
        return np.zeros((n_assets, n_assets), dtype=float)
    target = residual[max_lag:]
    predictors = np.concatenate(
        [residual[max_lag - lag : n_days - lag] for lag in range(1, max_lag + 1)],
        axis=1,
    )
    x_mean = predictors.mean(axis=0)
    x_scale = predictors.std(axis=0, ddof=1)
    x_scale[~np.isfinite(x_scale) | (x_scale == 0)] = 1.0
    x = (predictors - x_mean) / x_scale
    y_mean = target.mean(axis=0)
    y_scale = target.std(axis=0, ddof=1)
    y_scale[~np.isfinite(y_scale) | (y_scale == 0)] = 1.0
    y = (target - y_mean) / y_scale

    # Dual ridge keeps the solve in sample-space (roughly 120x120), even though
    # there are three lagged predictors per asset.
    gram = x @ x.T + float(alpha) * np.eye(len(x))
    coefficients = x.T @ np.linalg.solve(gram, y)
    lag_betas = coefficients.reshape(max_lag, n_assets, n_assets)
    # Average lag contributions to obtain one directional source→target weight.
    return lag_betas.mean(axis=0)


def conditional_adjacency(returns: np.ndarray, *, top_k: int = TOP_K,
                          alpha: float = RIDGE_ALPHA,
                          n_factors: int = N_FACTORS) -> tuple[np.ndarray, dict]:
    """Build a positive, directed adjacency from stable conditional VAR links.

    A[target, source] is the source's standardized predictive coefficient for
    the target. Positive links must agree in the full trailing window and both
    contiguous halves; each target retains at most ``top_k`` sources.
    """
    values = np.asarray(returns, dtype=float)
    n_assets = values.shape[1]
    if len(values) < 24:
        return np.zeros((n_assets, n_assets)), {"stable_edges": 0, "density": 0.0}
    midpoint = len(values) // 2
    full = fit_var_coefficients(values, alpha=alpha, n_factors=n_factors)
    first = fit_var_coefficients(values[:midpoint], alpha=alpha, n_factors=n_factors)
    second = fit_var_coefficients(values[midpoint:], alpha=alpha, n_factors=n_factors)

    # Coefficient matrices are [source, target]. Convert to graph convention
    # A[follower/target, leader/source]. The minimum is a conservative stability
    # weight: an edge is only as strong as its weakest of the three estimates.
    stable = np.minimum(np.minimum(full, first), second).T
    np.fill_diagonal(stable, 0.0)
    stable[stable <= 0] = 0.0
    adjacency = np.zeros_like(stable)
    for target in range(n_assets):
        candidates = np.flatnonzero(stable[target] > 0)
        if len(candidates) > top_k:
            candidates = candidates[np.argsort(-stable[target, candidates], kind="stable")[:top_k]]
        adjacency[target, candidates] = stable[target, candidates]
    return adjacency, {
        "stable_edges": int(np.count_nonzero(adjacency)),
        "density": float(np.count_nonzero(adjacency) / max(n_assets * (n_assets - 1), 1)),
    }


def node_features(adjacency: np.ndarray, window_returns: pd.DataFrame,
                  horizon: int = HORIZON) -> np.ndarray:
    """Graph descriptors plus the same baseline features used by the v3 control."""
    names = list(window_returns.columns)
    base = baseline_scores(window_returns, horizon=horizon)
    momentum = np.asarray(base["momentum_126_skip21"], dtype=float)
    low_vol = np.asarray(base["low_volatility"], dtype=float)
    low_down = np.asarray(base["low_downside_frequency"], dtype=float)
    row_strength = adjacency.sum(axis=1)
    col_strength = adjacency.sum(axis=0)
    out_degree = (adjacency > 0).sum(axis=0).astype(float)
    in_degree = (adjacency > 0).sum(axis=1).astype(float)
    leaders = np.argsort(-pagerank(adjacency), kind="stable")[:10]
    links_to_leaders = adjacency[:, leaders].sum(axis=1)
    neighbour_momentum = adjacency @ momentum / (row_strength + 1e-9)
    neighbour_risk = adjacency @ (-low_vol) / (row_strength + 1e-9)
    residual = factor_residuals(window_returns.to_numpy(dtype=float))
    recent_residual = residual[-horizon:].sum(axis=0) if len(residual) >= horizon else residual.sum(axis=0)
    neighbour_residual = adjacency @ recent_residual / (row_strength + 1e-9)
    resilience = resilience_scores(adjacency, window_returns)
    return np.column_stack([
        pagerank(adjacency), col_strength, row_strength, out_degree, in_degree,
        links_to_leaders, neighbour_momentum, neighbour_risk,
        neighbour_residual, np.log1p(in_degree + out_degree),
        momentum, low_vol, low_down, resilience,
    ])


def markdown(payload: dict) -> str:
    lines = [
        "# Conditional predictive graph v4",
        "",
        f"Protocol `{PROTOCOL}`; {payload['folds']} scored folds "
        f"({payload['start']} → {payload['end']}), up to {UNIVERSE_SIZE} PIT names.",
        "",
        "## Fixed architecture",
        "",
        "- Remove the top five trailing-window PCA return factors before graph fitting.",
        "- Fit a standardized ridge VAR(3) with alpha 50 in dual/sample space.",
        "- Keep positive source→target coefficients only when their sign is positive in "
        "the full window and both contiguous halves; retain at most three links per target.",
        "- Predict returns with the same walk-forward baseline + graph-residual stack and "
        "compare it with the exact baseline-only control.",
        "- Same 100-name PIT universe, 126-session graph window, 21-session outcome, "
        "top-20 long-only portfolio, and 10/25 bps long turnover costs.",
        "",
        "## Paired results",
        "",
        "Difference is graph stack minus its matched baseline-only control. p-values are "
        "one-sided 12-month moving-block bootstrap tests; the historical holdout has "
        "already been inspected and is exploratory.",
        "",
        "| Split | Folds | Stable edges/graph | Baseline vs momentum/mo | Graph vs momentum/mo | Graph increment/mo (95% CI; p+) |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name in ("development", "validation", "holdout", "all"):
        row = payload["comparisons"][name]
        ci = row["graph_minus_baseline"]["ci95"]
        edge_count = payload["edge_summary"][name]
        lines.append(
            f"| {name} | {row['graph_minus_baseline']['n']} | {edge_count:.1f} | "
            f"{row['baseline_vs_momentum']['mean']:+.2%} (p {row['baseline_vs_momentum']['p_positive']:.3f}) | "
            f"{row['graph_vs_momentum']['mean']:+.2%} (p {row['graph_vs_momentum']['p_positive']:.3f}) | "
            f"{row['graph_minus_baseline']['mean']:+.2%} "
            f"([{ci[0]:+.2%}, {ci[1]:+.2%}]; p+ {row['graph_minus_baseline']['p_positive']:.3f}) |"
        )
    lines.extend([
        "",
        "## Portfolio and promotion diagnostics",
        "",
        "| Model | Holdout net CAGR | Holdout net Sharpe | Max drawdown | Style alpha t | DSR |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    for model, label in (("conditional_baseline", "Baseline only"), ("conditional_graph", "Baseline + conditional graph")):
        segment = payload["segments"]["holdout"][model]
        alpha = payload["alpha"][model]["alpha_t"]
        dsr = payload["dsr"][model]["dsr"]
        lines.append(
            f"| {label} | {segment['net_cagr']:+.2%} | {segment['net_sharpe']:+.2f} | "
            f"{segment['net_max_drawdown']:+.2%} | {alpha:+.2f} | {dsr:.3f} |"
        )
    lines.extend([
        "",
        "## Interpretation guardrails",
        "",
        "This single fixed-spec experiment is not a blind test: prior graph and return "
        "experiments have inspected overlapping dates. Do not promote from the holdout. "
        "A positive holdout result must be followed by a separate prospective ledger "
        "before claiming that conditional links add value.",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    market = load_market_data(include_outcomes=True)
    prices = market["prices"].sort_index()
    prices.index = pd.to_datetime(prices.index)
    membership = market["members_all"].reindex(index=prices.index).fillna(False).astype(bool)
    logret = pd.DataFrame(
        {name: log_returns(prices[name]) for name in prices.columns}, index=prices.index
    )
    total_returns = market["total_loss_returns"].reindex(index=prices.index)
    dollar_volume = load_dollar_volume(prices)
    graph_args = {
        "max_lag": 3, "top_k": TOP_K, "margin": 0.05,
        "min_t": 2.5, "top_n": TOP,
    }
    snapshots = make_snapshots(
        prices, logret, membership, dollar_volume,
        universe_size=UNIVERSE_SIZE, window=WINDOW, horizon=HORIZON,
        every=EVERY, graph_args=graph_args,
    )
    if len(snapshots) <= MIN_TRAIN:
        raise SystemExit(f"Need more than {MIN_TRAIN} point-in-time snapshots")
    # Keep the established graph examples solely for parity with evaluator's
    # interface; no v2 link labels or scores enter this experiment.
    rows = []
    for index in range(12, len(snapshots)):
        snapshot = snapshots[index]
        position = snapshot["position"]
        targets = forward_targets(total_returns, snapshot["names"], position, HORIZON)
        if targets is None:
            continue
        window_returns = logret.iloc[position - WINDOW + 1 : position + 1].reindex(columns=snapshot["names"])
        adjacency, diagnostics = conditional_adjacency(
            window_returns.to_numpy(dtype=float), top_k=TOP_K,
            alpha=RIDGE_ALPHA, n_factors=N_FACTORS,
        )
        features = node_features(adjacency, window_returns, HORIZON)
        snapshot["adjacency"] = adjacency
        snapshot["scores"] = {}
        rows.append({
            "snapshot_index": index,
            "features": features,
            "forward": np.asarray(targets["return"], dtype=float),
            "adjacency_edges": diagnostics["stable_edges"],
        })
        print(
            f"conditional graph {snapshot['date'].date()} "
            f"({diagnostics['stable_edges']} stable edges)", flush=True,
        )

    model_records = []
    for row_index, row in enumerate(rows):
        snapshot_index = row["snapshot_index"]
        if snapshot_index < MIN_TRAIN or row_index < 12:
            continue
        history = rows[:row_index]
        model = v3.fit_residual_stack(
            [item["features"] for item in history],
            [item["forward"] for item in history],
            alpha=10.0,
        )
        scores = {
            "conditional_baseline": v3.predict_baseline_only(model, row["features"]),
            "conditional_graph": v3.predict_residual_stack(model, row["features"]),
        }
        snapshot = snapshots[snapshot_index]
        position = snapshot["position"]
        window_returns = logret.iloc[position - WINDOW + 1 : position + 1].reindex(columns=snapshot["names"])
        baseline = baseline_scores(window_returns, HORIZON)
        scores["momentum_126_skip21"] = baseline["momentum_126_skip21"]
        scores["low_volatility"] = baseline["low_volatility"]
        scores["low_downside_frequency"] = baseline["low_downside_frequency"]
        snapshot["scores"].update(scores)
        model_records.append({
            "date": snapshot["date"].date().isoformat(),
            "snapshot_index": snapshot_index,
            "features": row["features"],
            "forward": row["forward"],
            "scores": scores,
            "adjacency_edges": row["adjacency_edges"],
        })

    if not model_records:
        raise SystemExit("No walk-forward model records were generated")
    records = evaluate(
        snapshots, [], total_returns,
        top_n=TOP, horizon=HORIZON, min_train=MIN_TRAIN,
        window=WINDOW, scenarios=20, max_lag=3, decay=0.5,
        alpha=0.65, top_k=TOP_K, l2=1.0, costs_bps=list(COSTS_BPS),
        model_keys=MODEL_KEYS,
    )
    if not records:
        raise SystemExit("No evaluation records were produced")
    parts = v3.split_records(records)
    comparisons = {}
    comparison_sets = [*parts.items(), ("all", records)]
    for offset, (name, subset) in enumerate(comparison_sets):
        comparisons[name] = {
            "baseline_vs_momentum": paired_comparison(
                subset, "conditional_baseline", "momentum_126_skip21",
                "net_top_return", "10", seed=53000 + offset * 3,
            ),
            "graph_vs_momentum": paired_comparison(
                subset, "conditional_graph", "momentum_126_skip21",
                "net_top_return", "10", seed=53001 + offset * 3,
            ),
            "graph_minus_baseline": paired_comparison(
                subset, "conditional_graph", "conditional_baseline",
                "net_top_return", "10", seed=53002 + offset * 3,
            ),
        }
    summary = summarize_records(records, list(COSTS_BPS), model_keys=MODEL_KEYS)
    log = json.load(open(LOG_PATH)) if os.path.exists(LOG_PATH) else empty_log()
    log = seed_trials(log)
    trial_id = "conditional_graph_v4:conditional_pca_var_stable"
    known = {trial["id"] for trial in log["trials"]}
    if trial_id not in known:
        values = np.asarray([
            row["models"]["conditional_graph"]["net_top_excess"]["10"] for row in records
        ])
        log["trials"].append({
            "id": trial_id,
            "family": "conditional_graph_v4",
            "scope": "conditional_graph_v4",
            "model": "conditional_graph",
            "label": "PCA-residualized stable ridge VAR graph + baseline",
            "folds": len(values),
            "sharpe": float(values.mean() / values.std(ddof=1)) if len(values) > 2 and values.std(ddof=1) > 0 else 0.0,
            "mean_excess": float(values.mean()),
        })
    trial_sharpes = [float(trial["sharpe"]) for trial in log["trials"]]
    holdout = parts["holdout"]
    dsr = {
        model: deflated_sharpe(
            np.asarray([row["models"][model]["net_top_excess"]["10"] for row in holdout]),
            trial_sharpes,
        )
        for model in ("conditional_baseline", "conditional_graph")
    }
    alpha = {
        model: factor_alpha(holdout, model)
        for model in ("conditional_baseline", "conditional_graph")
    }
    segments = {
        split: {
            model: v3.segment_metrics(rows, model, seed=54000 + m_index * 10 + s_index)
            for m_index, model in enumerate(("conditional_baseline", "conditional_graph"))
        }
        for s_index, (split, rows) in enumerate(parts.items())
    }
    edge_summary = {
        "development": float(np.mean([
            row["adjacency_edges"] for row in model_records if row["date"] <= "2021-12-31"
        ])),
        "validation": float(np.mean([
            row["adjacency_edges"] for row in model_records if "2022-01-01" <= row["date"] <= "2023-12-31"
        ])),
        "holdout": float(np.mean([
            row["adjacency_edges"] for row in model_records if row["date"] >= "2024-01-01"
        ])),
        "all": float(np.mean([row["adjacency_edges"] for row in model_records])),
    }
    payload = {
        "protocol": PROTOCOL,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "folds": len(records),
        "start": records[0]["date"],
        "end": records[-1]["date"],
        "universe": UNIVERSE_SIZE,
        "parameters": {
            "window": WINDOW, "horizon": HORIZON, "top_n": TOP,
            "top_k": TOP_K, "n_factors": N_FACTORS,
            "ridge_alpha": RIDGE_ALPHA, "costs_bps": list(COSTS_BPS),
        },
        "comparisons": comparisons,
        "edge_summary": edge_summary,
        "segments": segments,
        "alpha": alpha,
        "dsr": dsr,
        "trial_count": len(log["trials"]),
        "summary": summary,
        "records": records,
    }
    os.makedirs(DEMO, exist_ok=True)
    with open(LOG_PATH, "w") as handle:
        json.dump(log, handle, indent=2)
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2)
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown(payload))
    print(f"Conditional graph v4: {len(records)} folds; {len(log['trials'])} logged trials")
    for split in ("development", "validation", "holdout", "all"):
        row = comparisons[split]["graph_minus_baseline"]
        print(f"  {split:<12} graph minus baseline {row['mean']:+.2%}/mo (p+ {row['p_positive']:.3f})")
    print(f"Wrote {REPORT_MD}\nWrote {REPORT_JSON}")


if __name__ == "__main__":
    main()
