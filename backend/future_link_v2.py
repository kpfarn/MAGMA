"""Future-link v2: predict edge *weights*, then learn the return bridge directly.

This is an experimental branch module. It keeps the point-in-time universe,
lead-lag graph, monthly cadence, and cost model from ``head_pit_eval`` but
changes the two weakest parts of the original design:

1. The link target is the next graph's continuous correlation weight, not a
   binary edge. Retention and formation are separate ridge/LightGBM regressors.
2. The return signal is a direct walk-forward cross-sectional model over
   graph-derived node features (expected centrality, degree, centrality change,
   links to top leaders, neighbour momentum) instead of PageRank alone.

Run from backend/::

    ../venv/bin/python future_link_v2.py

Writes data/demo/future_link_v2.{md,json}.
"""

from __future__ import annotations

import argparse
import json
import os
import pickle
from datetime import datetime, timezone

import numpy as np
import pandas as pd

try:  # flat imports when run from backend/
    from formulas import log_returns, pagerank
    from head_ablation import resilience_scores
    from head_pit_eval import (
        baseline_scores,
        block_summary,
        evaluate,
        forward_targets,
        load_dollar_volume,
        make_link_examples,
        make_snapshots,
        paired_comparison,
        percentile,
        return_summary,
        summarize_records,
    )
    from panel import load_market_data
    from sandbox_eval import deflated_sharpe, empty_log, factor_alpha, seed_trials
except ImportError:  # package import
    from .formulas import log_returns, pagerank
    from .head_ablation import resilience_scores
    from .head_pit_eval import (
        baseline_scores,
        block_summary,
        evaluate,
        forward_targets,
        load_dollar_volume,
        make_link_examples,
        make_snapshots,
        paired_comparison,
        percentile,
        return_summary,
        summarize_records,
    )
    from .panel import load_market_data
    from .sandbox_eval import deflated_sharpe, empty_log, factor_alpha, seed_trials

try:
    import lightgbm as lgb
except ImportError:  # pragma: no cover
    lgb = None

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
REPORT_JSON = os.path.join(DEMO, "future_link_v2.json")
REPORT_MD = os.path.join(DEMO, "future_link_v2.md")
LOG_PATH = os.path.join(DEMO, "experiment_log.json")

SPLITS = (
    ("development", "2014-08-01", "2021-12-31"),
    ("validation", "2022-01-01", "2023-12-31"),
    ("holdout", "2024-01-01", "2026-12-31"),
)
COST = "10"
MIN_EFFECT = 0.0030
MAX_P = 0.05
MIN_DSR = 0.95
MIN_ALPHA_T = 1.645
MODEL_KEYS = (
    "fl_v2_weight_ridge_pr",
    "fl_v2_weight_ridge_top3",
    "fl_v2_weight_lgbm_pr",
    "fl_v2_weight_ridge_delta",
    "fl_v2_direct_ridge",
    "fl_v2_direct_ridge_roll",
    "fl_v2_direct_ridge_rank",
    "fl_v2_direct_ridge_roll_rank",
    "fl_v2_direct_lgbm",
    "fl_v2_direct_lgbm_roll",
    "momentum_126_skip21",
    "low_volatility",
    "low_downside_frequency",
    "pagerank",
    "resilience",
)
BASELINE_KEYS = ("momentum_126_skip21", "low_volatility", "low_downside_frequency", "pagerank", "resilience")
CANDIDATES = tuple(key for key in MODEL_KEYS if key not in BASELINE_KEYS)
DIRECT_SPECS = {
    "ridge": {"kind": "ridge", "rolling": 0, "rank": False},
    "ridge_roll": {"kind": "ridge", "rolling": 48, "rank": False},
    "ridge_rank": {"kind": "ridge", "rolling": 0, "rank": True},
    "ridge_roll_rank": {"kind": "ridge", "rolling": 48, "rank": True},
    "lgbm": {"kind": "lightgbm", "rolling": 0, "rank": False},
    "lgbm_roll": {"kind": "lightgbm", "rolling": 48, "rank": False},
}
LABELS = {
    "fl_v2_weight_ridge_pr": "Edge weight ridge → PageRank",
    "fl_v2_weight_ridge_top3": "Edge weight ridge → PageRank (top-3)",
    "fl_v2_weight_lgbm_pr": "Edge weight LightGBM → PageRank",
    "fl_v2_weight_ridge_delta": "Edge weight ridge Δ PageRank",
    "fl_v2_direct_ridge": "Direct return ridge",
    "fl_v2_direct_ridge_roll": "Direct return ridge (rolling 48)",
    "fl_v2_direct_ridge_rank": "Direct return ridge (rank target)",
    "fl_v2_direct_ridge_roll_rank": "Direct return ridge (rolling, rank)",
    "fl_v2_direct_lgbm": "Direct return LightGBM",
    "fl_v2_direct_lgbm_roll": "Direct return LightGBM (rolling 48)",
    "momentum_126_skip21": "Momentum (126d, skip 21d)",
    "low_volatility": "Low volatility",
    "low_downside_frequency": "Low downside frequency",
    "pagerank": "Current PageRank",
    "resilience": "Resilience",
}


# ---------------------------------------------------------------------------
# Edge-weight models
# ---------------------------------------------------------------------------

def fit_ridge(features: np.ndarray, target: np.ndarray, alpha: float = 10.0) -> dict:
    x = np.nan_to_num(np.asarray(features, dtype=float), nan=0.0, posinf=0.0, neginf=0.0)
    y = np.nan_to_num(np.asarray(target, dtype=float), nan=0.0, posinf=0.0, neginf=0.0)
    if len(y) == 0:
        return {"constant": 0.0}
    if len(y) < 2 or float(y.std()) == 0.0:
        return {"constant": float(y.mean())}
    mean = x.mean(axis=0)
    scale = x.std(axis=0)
    scale[~np.isfinite(scale) | (scale == 0)] = 1.0
    z = (x - mean) / scale
    z = np.column_stack([np.ones(len(z)), z])
    gram = z.T @ z
    penalty = np.eye(gram.shape[0]) * float(alpha)
    penalty[0, 0] = 0.0
    beta = np.linalg.solve(gram + penalty, z.T @ y)
    return {"mean": mean, "scale": scale, "beta": beta}


def predict_ridge(model: dict, features: np.ndarray) -> np.ndarray:
    if "constant" in model:
        return np.full(len(features), float(model["constant"]))
    x = np.nan_to_num(np.asarray(features, dtype=float), nan=0.0, posinf=0.0, neginf=0.0)
    z = (x - model["mean"]) / model["scale"]
    z = np.column_stack([np.ones(len(z)), z])
    return z @ model["beta"]


def fit_lgbm(features: np.ndarray, target: np.ndarray, rounds: int = 60, leaves: int = 15) -> dict:
    if lgb is None:
        raise RuntimeError("lightgbm is not installed")
    x = np.nan_to_num(np.asarray(features, dtype=float), nan=0.0, posinf=0.0, neginf=0.0)
    y = np.nan_to_num(np.asarray(target, dtype=float), nan=0.0, posinf=0.0, neginf=0.0)
    if len(y) == 0:
        return {"constant": 0.0}
    if len(y) < 2 or float(y.std()) == 0.0:
        return {"constant": float(y.mean())}
    params = {
        "objective": "regression",
        "metric": "l2",
        "num_leaves": leaves,
        "learning_rate": 0.06,
        "min_data_in_leaf": 20,
        "feature_fraction": 0.8,
        "bagging_fraction": 0.8,
        "bagging_freq": 1,
        "lambda_l2": 1.0,
        "verbosity": -1,
        "num_threads": 1,
        "seed": 23,
        "deterministic": True,
        "force_row_wise": True,
    }
    return {"booster": lgb.train(params, lgb.Dataset(x, label=y), num_boost_round=rounds)}


def predict_model(model: dict, features: np.ndarray) -> np.ndarray:
    if "booster" in model:
        x = np.nan_to_num(np.asarray(features, dtype=float), nan=0.0, posinf=0.0, neginf=0.0)
        return model["booster"].predict(x)
    return predict_ridge(model, features)


def regression_pairs(examples: list[dict], formation: bool, seed: int,
                     max_rows: int = 40000) -> tuple[np.ndarray, np.ndarray]:
    """Rows for edge-weight regression with 10:1 zero-weight negatives.

    Retention predicts the next weight of current edges (0 if dropped);
    formation predicts the next weight of currently absent pairs (0 if never
    formed). Sampling non-edges keeps both tasks tractable and comparable to the
    original classifier's balancing.
    """
    rng = np.random.default_rng(seed)
    xs, ys = [], []
    for example in examples:
        mask = ~example["current_edge"] if formation else example["current_edge"]
        x = example["features"][mask]
        y = example["next_weight"][mask]
        positives = np.flatnonzero(y > 0)
        negatives = np.flatnonzero(y <= 0)
        if not len(positives):
            continue
        if len(negatives):
            keep = rng.choice(negatives, min(len(negatives), 10 * len(positives)), replace=False)
            chosen = np.concatenate([positives, keep])
        else:
            chosen = positives
        xs.append(x[chosen])
        ys.append(y[chosen])
    if not xs:
        return np.empty((0, 1)), np.empty(0)
    features = np.concatenate(xs).astype(float)
    target = np.concatenate(ys).astype(float)
    if len(target) > max_rows:
        index = rng.choice(len(target), max_rows, replace=False)
        features, target = features[index], target[index]
    return features, target


def train_edge_models(examples: list[dict], kind: str, alpha: float) -> tuple[dict, dict]:
    retention_x, retention_y = regression_pairs(examples, formation=False, seed=101)
    formation_x, formation_y = regression_pairs(examples, formation=True, seed=202)
    if kind == "lightgbm":
        return fit_lgbm(retention_x, retention_y), fit_lgbm(formation_x, formation_y)
    return fit_ridge(retention_x, retention_y, alpha=alpha), fit_ridge(formation_x, formation_y, alpha=alpha)


def weighted_adjacency(snapshot: dict, retention: dict, formation: dict,
                       kind: str, top_k: int) -> tuple[np.ndarray, np.ndarray]:
    names = snapshot["names"]
    n = len(names)
    current = snapshot["adjacency"]
    off = ~np.eye(n, dtype=bool)
    features = snapshot["pair_features"]
    flat = features.reshape(n * n, -1)
    retention_mask = ((current > 0) & off).ravel()
    formation_mask = ((current <= 0) & off).ravel()
    prediction = np.zeros((n, n), dtype=float)
    prediction.ravel()[retention_mask] = predict_model(retention, flat[retention_mask])
    prediction.ravel()[formation_mask] = predict_model(formation, flat[formation_mask])
    prediction = np.clip(np.nan_to_num(prediction, nan=0.0, posinf=0.0, neginf=0.0), 0.0, None)
    np.fill_diagonal(prediction, 0.0)
    sparse = np.zeros_like(prediction)
    for row in range(n):
        keep = np.argsort(-prediction[row], kind="stable")[:top_k]
        sparse[row, keep] = prediction[row, keep]
    return prediction, sparse


# ---------------------------------------------------------------------------
# Direct return bridge
# ---------------------------------------------------------------------------

def zscore(features: np.ndarray) -> np.ndarray:
    x = np.asarray(features, dtype=float)
    mean = np.nanmean(x, axis=0)
    scale = np.nanstd(x, axis=0)
    scale[~np.isfinite(scale) | (scale == 0)] = 1.0
    return np.nan_to_num((x - mean) / scale, nan=0.0, posinf=0.0, neginf=0.0)


def direct_features(snapshot: dict, window_returns: pd.DataFrame, prediction: np.ndarray,
                    top_k: int) -> np.ndarray:
    current = snapshot["adjacency"]
    current_pr = pagerank(current)
    expected_pr = pagerank(prediction)
    delta_pr = expected_pr - current_pr
    expected_in = prediction.sum(axis=0)
    expected_out = prediction.sum(axis=1)
    current_in = (current > 0).sum(axis=0)
    current_out = (current > 0).sum(axis=1)
    top_leaders = np.argsort(-current_pr, kind="stable")[:10]
    links_to_top = prediction[:, top_leaders].sum(axis=1)
    base = baseline_scores(window_returns, horizon=snapshot.get("horizon", 21))
    momentum = np.asarray(base["momentum_126_skip21"], dtype=float)
    low_vol = np.asarray(base["low_volatility"], dtype=float)
    low_down = np.asarray(base["low_downside_frequency"], dtype=float)
    neighbour_momentum = prediction @ momentum / (prediction.sum(axis=1) + 1e-9)
    neighbour_risk = prediction @ (-low_vol) / (prediction.sum(axis=1) + 1e-9)
    resilience = resilience_scores(current, window_returns)
    return np.column_stack([
        current_pr, expected_pr, delta_pr, expected_in, expected_out,
        current_in, current_out, links_to_top, neighbour_momentum,
        neighbour_risk, momentum, low_vol, low_down, resilience,
    ])


def fit_direct(features: list[np.ndarray], targets: list[np.ndarray], kind: str,
               alpha: float = 10.0) -> dict:
    x = np.vstack([zscore(row) for row in features])
    y = np.concatenate(targets)
    if kind == "lightgbm":
        return fit_lgbm(x, y, rounds=80, leaves=15)
    return fit_ridge(x, y, alpha=alpha)


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------

def split_records(records: list[dict]) -> dict[str, list[dict]]:
    return {
        name: [record for record in records if start <= record["date"] <= end]
        for name, start, end in SPLITS
    }


def segment_metrics(records: list[dict], model: str, seed: int) -> dict:
    excess = np.asarray([record["models"][model]["net_top_excess"][COST] for record in records])
    path = return_summary(
        [record["models"][model]["net_top_return"][COST] for record in records], seed=seed
    )
    test = block_summary(excess.tolist(), seed=seed + 1, block=6)
    pair = paired_comparison(records, model, "momentum_126_skip21", "net_top_excess", COST, seed + 2)
    return {
        "folds": len(records),
        "net_cagr": path["cagr"],
        "net_sharpe": path["sharpe"],
        "net_max_drawdown": path["max_drawdown"],
        "net_excess_mean": test["mean"],
        "net_excess_p1": test["p_one_sided"],
        "vs_momentum_mean": pair["mean"],
        "vs_momentum_p1": pair["p_positive"],
    }


def _fmt_pct(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:+.2f}%"


def _fmt_p(value: float | None) -> str:
    if value is None:
        return "—"
    return "<0.001" if value < 0.001 else f"{value:.3f}"


def markdown(payload: dict) -> str:
    lines = [
        "# Future-link v2 — edge weights and a direct return bridge",
        "",
        f"Generated {payload['generated_at']}; {payload['folds']} folds "
        f"({payload['start']} → {payload['end']}), up to {payload['universe']} names, "
        f"top {payload['top_n']}, {payload['cost_bps']:.0f} bps long-side cost.",
        "",
        "## What this version uses",
        "",
        "- **Edge target:** next-month lead-lag correlation weight (continuous), not a binary edge.",
        "- **Edge models:** separate retention and formation regressors. Ridge is the primary model; "
        "LightGBM is a secondary nonlinear check. Training is walk-forward on completed transitions.",
        "- **Weighted forecast graph:** predicted retention + formation weights. Scores use "
        "PageRank of the weighted graph, a top-3 sparsified variant, and the weighted Δ PageRank.",
        "- **Direct return bridge:** walk-forward cross-sectional ridge/LightGBM on graph-derived "
        "node features: expected PageRank, centrality change, expected in/out degree, current "
        "degree, weight to top-10 leaders, neighbour momentum/risk, momentum, low-vol, "
        "low-downside, and resilience.",
        "- **Unchanged:** point-in-time universe, 126-session graph, 21-session horizon, top-20 "
        "equal-weight long-only, 10/25 bps costs.",
        "",
        "**Not used in this pass:** sector/supply-chain/news graphs, GNNs, a new universe or "
        "horizon, long-short/sector-neutral portfolios, or borrow/impact costs.",
        "",
        "## Gate results",
        "",
        f"Promotion requires holdout incremental net excess vs momentum ≥ {MIN_EFFECT:+.2%}/mo, "
        f"one-sided p < {MAX_P}, deflated Sharpe ≥ {MIN_DSR}, style-neutral alpha t ≥ {MIN_ALPHA_T}, "
        "and positive development/validation.",
        "",
        "| Candidate | Dev vs momentum | Val vs momentum | Holdout vs momentum | p1 | Alpha t | DSR | Verdict |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for item in payload["candidates"]:
        d, v, h = item["segments"]["development"], item["segments"]["validation"], item["segments"]["holdout"]
        lines.append(
            f"| {item['label']} | {_fmt_pct(d['vs_momentum_mean'])} | {_fmt_pct(v['vs_momentum_mean'])} | "
            f"{_fmt_pct(h['vs_momentum_mean'])} | {_fmt_p(h['vs_momentum_p1'])} | "
            f"{item['alpha']['alpha_t']:+.2f} | {item['dsr']['dsr']:.3f} | **{item['verdict']}** |"
        )
    lines.extend([
        "",
        "## Split detail",
        "",
        "| Candidate | Split | Net CAGR | Net Sharpe | Max DD | Net excess/mo | p1 | vs momentum/mo | p1 |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for item in payload["candidates"]:
        for name in ("development", "validation", "holdout"):
            row = item["segments"][name]
            lines.append(
                f"| {item['label']} | {name} | {row['net_cagr']:+.2%} | {row['net_sharpe']:+.2f} | "
                f"{row['net_max_drawdown']:+.2%} | {row['net_excess_mean']:+.2%} | "
                f"{_fmt_p(row['net_excess_p1'])} | {row['vs_momentum_mean']:+.2%} | "
                f"{_fmt_p(row['vs_momentum_p1'])} |"
            )
    lines.extend([
        "",
        "## Verdict",
        "",
        payload["verdict_text"],
        "",
        "## Caveats",
        "",
        "- This is a retrospective search on folds that have already been inspected; a pass is exploratory.",
        "- The 200-name cohort is not re-scored here.",
        "- The lead-lag graph is correlational; edge weights are not causal effects.",
        "- Borrow, impact, and tax costs are omitted.",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--universe-size", type=int, default=100)
    parser.add_argument("--window", type=int, default=126)
    parser.add_argument("--horizon", type=int, default=21)
    parser.add_argument("--every", type=int, default=21)
    parser.add_argument("--min-train", type=int, default=12)
    parser.add_argument("--top", type=int, default=20)
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--min-t", type=float, default=2.5)
    parser.add_argument("--margin", type=float, default=0.05)
    parser.add_argument("--max-lag", type=int, default=3)
    parser.add_argument("--scenarios", type=int, default=20)
    parser.add_argument("--decay", type=float, default=0.5)
    parser.add_argument("--alpha", type=float, default=0.65)
    parser.add_argument("--l2", type=float, default=1.0)
    parser.add_argument("--ridge-alpha", type=float, default=10.0)
    parser.add_argument("--direct-min-train", type=int, default=30)
    parser.add_argument("--edge-models", default="ridge,lightgbm")
    parser.add_argument("--direct-models", default="ridge,lightgbm")
    parser.add_argument("--cache", default="")
    parser.add_argument("--reuse-cache", action="store_true")
    parser.add_argument("--tag", default="", help="suffix for report, cache, and trial ids")
    args = parser.parse_args()
    suffix = f"_{args.tag}" if args.tag else ""
    report_json = os.path.join(DEMO, f"future_link_v2{suffix}.json")
    report_md = os.path.join(DEMO, f"future_link_v2{suffix}.md")
    cache_path = args.cache or os.path.join(DEMO, f"future_link_v2{suffix}_cache.pkl")
    trial_prefix = f"future_link_v2{':' + args.tag if args.tag else ''}"

    market = load_market_data(include_outcomes=True)
    prices = market["prices"].sort_index()
    prices.index = pd.to_datetime(prices.index)
    membership = market["members_all"].reindex(index=prices.index).fillna(False).astype(bool)
    logret = pd.DataFrame(
        {name: log_returns(prices[name]) for name in prices.columns},
        index=prices.index,
    )
    total_returns = market["total_loss_returns"].reindex(index=prices.index)
    dollar_volume = load_dollar_volume(prices)
    graph_args = {
        "max_lag": args.max_lag, "top_k": args.top_k, "margin": args.margin,
        "min_t": args.min_t, "top_n": args.top,
    }
    snapshots = make_snapshots(
        prices, logret, membership, dollar_volume,
        universe_size=args.universe_size, window=args.window,
        horizon=args.horizon, every=args.every, graph_args=graph_args,
    )
    examples = make_link_examples(snapshots)
    if len(snapshots) <= args.min_train:
        raise SystemExit("not enough snapshots")

    edge_kinds = [kind.strip() for kind in args.edge_models.split(",") if kind.strip()]
    direct_kinds = [kind.strip() for kind in args.direct_models.split(",") if kind.strip()]

    rows: list[dict] = []
    if args.reuse_cache and os.path.exists(cache_path):
        with open(cache_path, "rb") as handle:
            rows = pickle.load(handle)
        print(f"reused edge-score cache {cache_path} ({len(rows)} folds)", flush=True)
    else:
        for index in range(args.min_train, len(snapshots)):
            snapshot = snapshots[index]
            position = snapshot["position"]
            targets = forward_targets(total_returns, snapshot["names"], position, args.horizon)
            if targets is None:
                continue
            window_returns = logret.iloc[position - args.window + 1 : position + 1].reindex(columns=snapshot["names"])
            train = [item for item in examples[:index] if item["sessions"] == args.every]
            if not train:
                continue
            current = snapshot["adjacency"]
            base = baseline_scores(window_returns, args.horizon)
            scores = {
                "momentum_126_skip21": np.asarray(base["momentum_126_skip21"], dtype=float),
                "low_volatility": np.asarray(base["low_volatility"], dtype=float),
                "low_downside_frequency": np.asarray(base["low_downside_frequency"], dtype=float),
                "pagerank": pagerank(current),
                "resilience": resilience_scores(current, window_returns),
            }
            features = None
            for kind in edge_kinds:
                tag = "lgbm" if kind == "lightgbm" else kind
                retention, formation = train_edge_models(train, kind, args.ridge_alpha)
                prediction, sparse = weighted_adjacency(snapshot, retention, formation, kind, args.top_k)
                scores[f"fl_v2_weight_{tag}_pr"] = pagerank(prediction)
                scores[f"fl_v2_weight_{tag}_delta"] = pagerank(prediction) - pagerank(current)
                if kind == "ridge":
                    scores["fl_v2_weight_ridge_top3"] = pagerank(sparse)
                if features is None:
                    features = direct_features(snapshot, window_returns, prediction, args.top_k)
            if features is not None:
                rows.append({
                    "index": index, "date": snapshot["date"].date().isoformat(),
                    "names": list(snapshot["names"]),
                    "forward": np.asarray(targets["return"], dtype=float),
                    "features": features, "scores": scores,
                })
            print(f"scored {snapshot['date'].date()} ({len(rows)} folds)", flush=True)
        if cache_path:
            with open(cache_path, "wb") as handle:
                pickle.dump(rows, handle)
            print(f"wrote edge-score cache {cache_path}", flush=True)

    if not rows:
        raise SystemExit("no evaluable folds")

    # Older caches predate the names field; recover it from the snapshots so
    # long-short diagnostics do not require a full edge rerun.
    names_by_date = {snapshot["date"].date().isoformat(): list(snapshot["names"]) for snapshot in snapshots}
    for row in rows:
        if "names" not in row:
            row["names"] = names_by_date.get(row["date"], [])

    # Direct return bridge: train only on earlier folds. Rolling variants use a
    # fixed lookback so they can adapt to regime changes.
    for position, row in enumerate(rows):
        if row["index"] < args.direct_min_train or position < 12:
            continue
        for name, spec in DIRECT_SPECS.items():
            if spec["kind"] not in direct_kinds:
                continue
            if spec["rolling"]:
                history = rows[max(0, position - spec["rolling"]) : position]
            else:
                history = rows[:position]
            x_hist = [item["features"] for item in history]
            y_hist = [
                percentile(item["forward"]) if spec["rank"] else item["forward"]
                for item in history
            ]
            model = fit_direct(x_hist, y_hist, spec["kind"], alpha=args.ridge_alpha)
            prediction = predict_model(model, zscore(row["features"]))
            row["scores"][f"fl_v2_direct_{name}"] = np.asarray(prediction, dtype=float)
        print(f"direct {row['date']} ({position + 1}/{len(rows)})", flush=True)

    if cache_path:
        with open(cache_path, "wb") as handle:
            pickle.dump(rows, handle)
        print(f"wrote score cache {cache_path}", flush=True)

    available = [
        key for key in MODEL_KEYS
        if all(key in row["scores"] for row in rows if row["index"] >= args.direct_min_train)
    ]
    for row in rows:
        snapshots[row["index"]]["scores"] = row["scores"]
    records = evaluate(
        snapshots, examples, total_returns, top_n=args.top, horizon=args.horizon,
        min_train=args.direct_min_train, window=args.window, scenarios=args.scenarios,
        max_lag=args.max_lag, decay=args.decay, alpha=args.alpha,
        top_k=args.top_k, l2=args.l2, costs_bps=[10, 25], model_keys=tuple(available),
    )
    if not records:
        raise SystemExit("no evaluation records")
    summary = summarize_records(records, [10, 25], model_keys=tuple(available))
    parts = split_records(records)

    log = json.load(open(LOG_PATH)) if os.path.exists(LOG_PATH) else empty_log()
    log = seed_trials(log)
    known = {trial["id"] for trial in log["trials"]}
    for key in available:
        identifier = f"{trial_prefix}:{key}"
        if identifier in known:
            continue
        values = np.asarray([record["models"][key]["net_top_excess"][COST] for record in records])
        log["trials"].append({
            "id": identifier, "family": "future_link_v2", "scope": "future_link_v2",
            "model": key, "label": LABELS.get(key, key), "folds": len(values),
            "sharpe": float(values.mean() / values.std(ddof=1)) if len(values) > 2 and values.std(ddof=1) > 0 else 0.0,
            "mean_excess": float(values.mean()),
        })
    trial_sharpes = [float(trial["sharpe"]) for trial in log["trials"]]

    candidates = []
    for offset, key in enumerate(available):
        if key not in CANDIDATES:
            continue
        segments = {}
        for name, _, _ in SPLITS:
            subset = parts[name]
            segments[name] = segment_metrics(subset, key, seed=22000 + offset * 10) if len(subset) > 2 else None
        holdout = parts["holdout"]
        alpha_result = factor_alpha(holdout, key)
        dsr = deflated_sharpe(
            np.asarray([record["models"][key]["net_top_excess"][COST] for record in holdout]),
            trial_sharpes,
        )
        checks = {
            "effect": segments["holdout"]["vs_momentum_mean"] >= MIN_EFFECT,
            "p_value": segments["holdout"]["vs_momentum_p1"] < MAX_P,
            "deflated_sharpe": dsr["dsr"] >= MIN_DSR,
            "factor_alpha": alpha_result["alpha_t"] >= MIN_ALPHA_T and alpha_result["alpha"] > 0,
            "sign_consistency": (
                segments["development"]["vs_momentum_mean"] > 0
                and segments["validation"]["vs_momentum_mean"] > 0
            ),
        }
        failed = [name for name, passed in checks.items() if not passed]
        candidates.append({
            "model": key, "label": LABELS.get(key, key), "segments": segments,
            "alpha": alpha_result, "dsr": dsr, "checks": checks,
            "failed_checks": failed, "verdict": "pass" if not failed else "fail",
        })

    passed = [item for item in candidates if item["verdict"] == "pass"]
    if passed:
        verdict = "PASS: " + ", ".join(item["label"] for item in passed)
    else:
        verdict = "FAIL: no v2 candidate clears the gate on the holdout."
    result = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "tag": args.tag,
        "folds": len(records), "start": records[0]["date"], "end": records[-1]["date"],
        "universe": args.universe_size, "top_n": args.top, "cost_bps": 10,
        "available_models": available,
        "candidates": candidates,
        "summary": summary,
        "records": records,
        "trial_count": len(log["trials"]),
        "verdict_text": verdict,
        "caveat": "Retrospective experimental branch; holdout has been inspected. Not confirmatory.",
    }
    os.makedirs(DEMO, exist_ok=True)
    with open(LOG_PATH, "w") as handle:
        json.dump(log, handle, indent=2)
    with open(report_json, "w") as handle:
        json.dump(result, handle, indent=2)
    with open(report_md, "w") as handle:
        handle.write(markdown(result))

    print(f"Future-link v2: {len(records)} folds; {len(log['trials'])} logged trials")
    for item in candidates:
        holdout = item["segments"]["holdout"]
        print(
            f"  {item['label']:<42} holdout vs momentum {holdout['vs_momentum_mean']:+.2%}/mo "
            f"(p {holdout['vs_momentum_p1']:.3f}) DSR {item['dsr']['dsr']:.3f} {item['verdict'].upper()}"
        )
    print(verdict)
    print(f"Wrote {report_md}\nWrote {report_json}")


if __name__ == "__main__":
    main()
