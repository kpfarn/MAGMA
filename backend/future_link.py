"""Future-link head: historical link prediction and Δ PageRank.

The shared backbone gives us one trailing lead-lag graph at a time. This head
asks what links form and break in the next monthly graph:

    1. Build the trailing 126-day graph at monthly anchors.
    2. Split each transition into two prediction tasks:
       - retention: which current edges survive?
       - formation: which currently absent pairs become edges?
    3. Fit walk-forward L2 logistic models on structural features
       (persistence, common neighbours, two-hop paths, degrees, PageRank).
    4. Train on all observed transitions, select a future graph with the
       historical retention/formation counts, and compare it with the current
       graph.
    5. Δ PageRank = PageRank(future graph) - PageRank(current graph).

Both graphs are treated as unweighted topologies here, so Δ PageRank isolates
link formation and deletion rather than a change in edge-weight scale. This is
a first research version on the current 100-name liquidity snapshot, not a
validated strategy.

Run from backend/:

    ../venv/bin/python future_link.py
    ../venv/bin/python future_link.py --min-t 2.5 --top 10 --every 21

Writes data/demo/future_link.json and data/demo/future_link.md.
"""

import argparse
import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

try:  # optional nonlinear link model; logistic remains the default
    import lightgbm as lgb
except ImportError:  # pragma: no cover - environment dependent
    lgb = None

try:  # flat imports when run from inside backend/
    from formulas import log_returns, pagerank
    from pagerank import build_graph
except ImportError:  # package import: python -m backend.future_link
    from .formulas import log_returns, pagerank
    from .pagerank import build_graph

DEMO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "demo")
CLOSES = os.path.join(DEMO, "closes100.csv")
REPORT_JSON = os.path.join(DEMO, "future_link.json")
REPORT_MD = os.path.join(DEMO, "future_link.md")

FEATURES = [
    "edge",
    "weight",
    "reverse_edge",
    "log_out_degree",
    "log_in_degree",
    "cosine_leaders",
    "adamic_adar_leaders",
    "cosine_followers",
    "adamic_adar_followers",
    "log_two_hop",
    "pagerank_leader",
    "pagerank_follower",
    "persistence_3",
    "weight_delta",
]
FORMATIONS = ["adamic_adar_leaders", "adamic_adar_followers"]


def monthly_snapshots(
    returns: pd.DataFrame,
    window: int = 126,
    max_lag: int = 3,
    top_k: int = 3,
    margin: float = 0.05,
    min_t: float = 2.5,
    every: int = 21,
) -> list:
    """Trailing lead-lag graphs at monthly anchors, ending at the latest date."""
    dates = list(returns.index[window - 1 :: every])
    if not dates or dates[-1] != returns.index[-1]:
        dates.append(returns.index[-1])

    snapshots = []
    names = None
    for date in dates:
        panel = returns.loc[:date].iloc[-window:]
        if len(panel) < window:
            continue
        adjacency, graph_names = build_graph(
            panel,
            window=window,
            max_lag=max_lag,
            top_k=top_k,
            margin=margin,
            min_t=min_t,
        )
        if names is None:
            names = graph_names
        elif graph_names != names:
            raise SystemExit("demo panel names changed between snapshots; rebuild closes100.csv")
        snapshots.append(
            {
                "date": date,
                "adjacency": adjacency,
                "pagerank": pagerank(adjacency),
            }
        )
    if len(snapshots) < 3:
        raise SystemExit("not enough monthly snapshots for link prediction")
    return snapshots


def pair_features(
    adjacency: np.ndarray,
    history: list,
    previous: np.ndarray | None,
    node_features: np.ndarray | None = None,
) -> np.ndarray:
    """One feature vector per directed (follower, leader) pair.

    ``history`` is a list of recent binary adjacency matrices ending with the
    current graph; the last three are used for edge persistence. When
    ``node_features`` is supplied (one row per node), follower and leader
    characteristics are appended so the link model can learn formation patterns
    that depend on firm state rather than topology alone.
    """
    binary = (adjacency > 0).astype(float)
    n = binary.shape[0]
    out_degree = binary.sum(axis=1)
    in_degree = binary.sum(axis=0)
    rank = pagerank(adjacency)

    denominator = np.outer(out_degree, out_degree)
    common_leaders = binary @ binary.T
    cosine_leaders = np.zeros((n, n))
    np.divide(common_leaders, np.sqrt(denominator), out=cosine_leaders, where=denominator > 0)

    denominator = np.outer(in_degree, in_degree)
    common_followers = binary.T @ binary
    cosine_followers = np.zeros((n, n))
    np.divide(
        common_followers,
        np.sqrt(denominator),
        out=cosine_followers,
        where=denominator > 0,
    )

    leader_weight = np.zeros(n)
    follower_weight = np.zeros(n)
    np.divide(1.0, np.log1p(in_degree), out=leader_weight, where=in_degree > 0)
    np.divide(1.0, np.log1p(out_degree), out=follower_weight, where=out_degree > 0)
    adamic_leaders = (binary * leader_weight[None, :]) @ binary.T
    adamic_followers = (binary * follower_weight[:, None]).T @ binary
    two_hop = binary @ binary

    recent = [snapshot > 0 for snapshot in history[-3:]]
    persistence = np.mean(recent, axis=0).astype(float)
    delta = adjacency - previous if previous is not None else np.zeros_like(adjacency)

    columns = [
        binary,
        adjacency,
        binary.T,
        np.broadcast_to(np.log1p(out_degree)[:, None], (n, n)),
        np.broadcast_to(np.log1p(in_degree)[None, :], (n, n)),
        cosine_leaders,
        adamic_leaders,
        cosine_followers,
        adamic_followers,
        np.log1p(two_hop),
        np.broadcast_to(rank[None, :], (n, n)),
        np.broadcast_to(rank[:, None], (n, n)),
        persistence,
        delta,
    ]
    if node_features is not None:
        node = np.nan_to_num(np.asarray(node_features, dtype=float), nan=0.0, posinf=0.0, neginf=0.0)
        if node.shape[0] == n:
            for column in range(node.shape[1]):
                columns.append(np.broadcast_to(node[:, column][:, None], (n, n)))
                columns.append(np.broadcast_to(node[:, column][None, :], (n, n)))
    return np.stack(columns, axis=-1)


def build_examples(snapshots: list) -> tuple:
    """Flatten every monthly transition into off-diagonal, directed pairs."""
    examples = []
    off_diagonal = ~np.eye(snapshots[0]["adjacency"].shape[0], dtype=bool)
    for index in range(len(snapshots) - 1):
        current = snapshots[index]
        following = snapshots[index + 1]
        history = [item["adjacency"] > 0 for item in snapshots[max(0, index - 4) : index + 1]]
        previous = snapshots[index - 1]["adjacency"] if index else None
        features = pair_features(
            current["adjacency"], history, previous, current.get("node_features")
        )
        current_edge = (current["adjacency"] > 0)[off_diagonal]
        next_edge = (following["adjacency"] > 0)[off_diagonal]
        examples.append(
            {
                "date": current["date"],
                "next_date": following["date"],
                "features": features[off_diagonal],
                "current_edge": current_edge,
                "next_edge": next_edge,
                "current_edges": int(current_edge.sum()),
                "next_edges": int(next_edge.sum()),
                "retained_edges": int((current_edge & next_edge).sum()),
                "new_edges": int((~current_edge & next_edge).sum()),
            }
        )
    return examples, off_diagonal


def fit_logistic(features: np.ndarray, labels: np.ndarray, l2: float = 1.0) -> dict:
    """L2 logistic regression with balanced class weights (Newton/IRLS)."""
    features = np.nan_to_num(features, nan=0.0, posinf=0.0, neginf=0.0)
    mean = features.mean(axis=0)
    scale = features.std(axis=0)
    scale[scale == 0] = 1.0
    X = (features - mean) / scale
    X = np.column_stack([np.ones(len(X)), X])
    y = labels.astype(float)

    positives = max(float(y.sum()), 1.0)
    negatives = max(float(len(y) - y.sum()), 1.0)
    weights = np.where(y > 0, len(y) / (2 * positives), len(y) / (2 * negatives))

    beta = np.zeros(X.shape[1])
    ridge = np.eye(X.shape[1]) * l2
    ridge[0, 0] = 0.0

    def objective(parameters: np.ndarray) -> float:
        z = X @ parameters
        probability = np.clip(1.0 / (1.0 + np.exp(-np.clip(z, -40, 40))), 1e-9, 1 - 1e-9)
        log_likelihood = np.sum(
            weights * (y * np.log(probability) + (1 - y) * np.log(1 - probability))
        )
        return -log_likelihood / len(y) + 0.5 * l2 * float(parameters[1:] @ parameters[1:])

    current = objective(beta)
    for _ in range(40):
        z = X @ beta
        probability = np.clip(1.0 / (1.0 + np.exp(-np.clip(z, -40, 40))), 1e-6, 1 - 1e-6)
        gradient = X.T @ (weights * (probability - y)) / len(y) + ridge @ beta

        variance = weights * probability * (1.0 - probability)
        hessian = (X * variance[:, None]).T @ X / len(y) + ridge
        hessian += np.eye(len(beta)) * 1e-9
        step = np.linalg.solve(hessian, gradient)

        # Backtracking keeps Newton from overshooting when the classes are
        # imbalanced and a full step saturates the sigmoid.
        alpha = 1.0
        for _ in range(20):
            candidate = beta - alpha * step
            value = objective(candidate)
            if np.isfinite(value) and value <= current:
                break
            alpha *= 0.5
        if alpha < 1e-6:
            break
        beta = candidate
        current = value
        if np.max(np.abs(alpha * step)) < 1e-7:
            break

    # The balanced class weights put the effective prior at 50/50. Shift the
    # intercept so predict_proba returns probabilities on the observed base
    # rate; ranking and AUC/AP are unchanged by this monotone shift.
    prior = np.clip(positives / (positives + negatives), 1e-6, 1 - 1e-6)
    beta[0] += float(np.log(prior / (1.0 - prior)))
    return {"mean": mean, "scale": scale, "beta": beta}


def fit_lightgbm(
    features: np.ndarray, labels: np.ndarray, l2: float = 1.0,
    *, num_leaves: int = 15, rounds: int = 80,
) -> dict:
    """Gradient-boosted pairwise link classifier.

    The logistic model is linear in the pair features; this model can learn
    interactions between topology and firm state. ``l2`` maps to LightGBM's
    ``lambda_l2`` so the same regularisation knob is used by both models.
    """
    if lgb is None:
        raise RuntimeError("lightgbm is not installed")
    x = np.nan_to_num(np.asarray(features, dtype=float), nan=0.0, posinf=0.0, neginf=0.0)
    y = np.asarray(labels, dtype=float)
    positives = float(y.sum())
    negatives = float(len(y) - positives)
    if positives <= 0 or negatives <= 0:
        return {"mean": np.zeros(x.shape[1]), "scale": np.ones(x.shape[1]), "beta": np.zeros(x.shape[1] + 1)}
    params = {
        "objective": "binary",
        "metric": "binary_logloss",
        "num_leaves": num_leaves,
        "learning_rate": 0.06,
        "min_data_in_leaf": 20,
        "feature_fraction": 0.8,
        "bagging_fraction": 0.8,
        "bagging_freq": 1,
        "lambda_l2": max(float(l2), 0.0),
        "verbosity": -1,
        "num_threads": 1,
        "seed": 17,
        "deterministic": True,
        "force_row_wise": True,
    }
    booster = lgb.train(params, lgb.Dataset(x, label=y), num_boost_round=rounds)
    return {
        "kind": "lightgbm",
        "booster": booster,
        "mean": np.zeros(x.shape[1]),
        "scale": np.ones(x.shape[1]),
        "beta": np.zeros(x.shape[1] + 1),
    }


def fit_link_model(features: np.ndarray, labels: np.ndarray, l2: float, kind: str) -> dict:
    """Fit the requested link model while preserving the logistic default."""
    if kind == "lightgbm":
        return fit_lightgbm(features, labels, l2)
    return fit_logistic(features, labels, l2)


def predict_proba(model: dict, features: np.ndarray) -> np.ndarray:
    features = np.nan_to_num(features, nan=0.0, posinf=0.0, neginf=0.0)
    if model.get("kind") == "lightgbm":
        return model["booster"].predict(features)
    X = (features - model["mean"]) / model["scale"]
    X = np.column_stack([np.ones(len(X)), X])
    z = X @ model["beta"]
    return 1.0 / (1.0 + np.exp(-np.clip(z, -40, 40)))


def rankdata(values: np.ndarray) -> np.ndarray:
    """Average ranks (1-based) with ties handled, without a scipy dependency."""
    order = np.argsort(values, kind="mergesort")
    sorted_values = values[order]
    ranks = np.empty(len(values), dtype=float)
    start = 0
    while start < len(values):
        end = start + 1
        while end < len(values) and sorted_values[end] == sorted_values[start]:
            end += 1
        ranks[order[start:end]] = 0.5 * (start + 1 + end)
        start = end
    return ranks


def auc_score(labels: np.ndarray, scores: np.ndarray) -> float:
    positives = float(labels.sum())
    negatives = float(len(labels) - positives)
    if positives == 0 or negatives == 0:
        return float("nan")
    ranks = rankdata(scores)
    return float((ranks[labels > 0].sum() - positives * (positives + 1) / 2) / (positives * negatives))


def average_precision(labels: np.ndarray, scores: np.ndarray) -> float:
    positives = float(labels.sum())
    if positives == 0:
        return float("nan")
    order = np.argsort(-scores, kind="mergesort")
    ordered = labels[order]
    cumulative = np.cumsum(ordered)
    precision = cumulative / np.arange(1, len(ordered) + 1)
    return float((precision * ordered).sum() / positives)


def precision_at(labels: np.ndarray, scores: np.ndarray, k: int) -> tuple:
    """Precision and recall for the top-k scored pairs."""
    if k <= 0:
        return 0.0, 0.0
    order = np.argsort(-scores, kind="mergesort")[:k]
    hits = float(labels[order].sum())
    total = float(labels.sum())
    return hits / k, hits / total if total else 0.0


def task_metrics(
    features: np.ndarray,
    labels: np.ndarray,
    baseline: np.ndarray,
    model: dict,
) -> dict:
    probability = predict_proba(model, features)
    positives = int(labels.sum())
    model_precision, model_recall = precision_at(labels, probability, positives)
    base_precision, base_recall = precision_at(labels, baseline, positives)
    return {
        "positives": positives,
        "base_rate": round(float(labels.mean()), 4) if len(labels) else 0.0,
        "auc": round(auc_score(labels, probability), 4),
        "average_precision": round(average_precision(labels, probability), 4),
        "precision_at_e": round(float(model_precision), 4),
        "recall_at_e": round(float(model_recall), 4),
        "baseline_auc": round(auc_score(labels, baseline), 4),
        "baseline_average_precision": round(average_precision(labels, baseline), 4),
        "baseline_precision_at_e": round(float(base_precision), 4),
        "baseline_recall_at_e": round(float(base_recall), 4),
    }


def evaluate_fold(examples: list, index: int, retention: dict, formation: dict) -> dict:
    example = examples[index]
    current = example["current_edge"]
    following = example["next_edge"]
    weight = example["features"][:, FEATURES.index("weight")]
    structural = sum(
        example["features"][:, FEATURES.index(name)] for name in FORMATIONS
    )

    retained = following[current]
    formed = following[~current]
    return {
        "date": example["date"].date().isoformat(),
        "next_date": example["next_date"].date().isoformat(),
        "horizon_days": int(np.busday_count(example["date"].date(), example["next_date"].date())),
        "current_edges": example["current_edges"],
        "next_edges": example["next_edges"],
        "retained_edges": example["retained_edges"],
        "new_edges": example["new_edges"],
        "retention": task_metrics(
            example["features"][current], retained, weight[current], retention
        ),
        "formation": task_metrics(
            example["features"][~current], formed, structural[~current], formation
        ),
    }


def walk_forward(examples: list, min_train: int, l2: float) -> list:
    folds = []
    for index in range(min_train, len(examples)):
        train = examples[:index]
        retention_features = np.concatenate(
            [example["features"][example["current_edge"]] for example in train]
        )
        retention_labels = np.concatenate(
            [example["next_edge"][example["current_edge"]] for example in train]
        )
        formation_features = np.concatenate(
            [example["features"][~example["current_edge"]] for example in train]
        )
        formation_labels = np.concatenate(
            [example["next_edge"][~example["current_edge"]] for example in train]
        )
        folds.append(
            evaluate_fold(
                examples,
                index,
                fit_logistic(retention_features, retention_labels, l2=l2),
                fit_logistic(formation_features, formation_labels, l2=l2),
            )
        )
    return folds


def summarize(folds: list) -> dict:
    summary = {"folds": len(folds)}
    for task in ("retention", "formation"):
        for key in (
            "auc",
            "average_precision",
            "precision_at_e",
            "recall_at_e",
            "baseline_auc",
            "baseline_average_precision",
            "baseline_precision_at_e",
            "baseline_recall_at_e",
            "base_rate",
        ):
            values = np.array([fold[task][key] for fold in folds], dtype=float)
            values = values[np.isfinite(values)]
            summary[f"{task}_{key}_mean"] = round(float(values.mean()), 4) if len(values) else None
            summary[f"{task}_{key}_std"] = round(float(values.std(ddof=0)), 4) if len(values) else None
        summary[f"{task}_precision_lift"] = (
            round(summary[f"{task}_precision_at_e_mean"] / summary[f"{task}_base_rate_mean"], 4)
            if summary[f"{task}_precision_at_e_mean"] and summary[f"{task}_base_rate_mean"]
            else None
        )
    return summary


def select_future_graph(
    current: np.ndarray,
    retention: np.ndarray,
    formation: np.ndarray,
    target_retained: int,
    target_new: int,
    top_k: int,
) -> np.ndarray:
    """Pick the most likely surviving current edges and the most likely new links."""
    off_diagonal = ~np.eye(len(current), dtype=bool)
    current_index = np.argwhere((current > 0) & off_diagonal)

    retained = sorted(
        current_index.tolist(),
        key=lambda pair: retention[pair[0], pair[1]],
        reverse=True,
    )[:target_retained]

    selected = np.zeros_like(current, dtype=bool)
    for i, j in retained:
        selected[i, j] = True

    # The current graph has at most top_k leaders per follower; carry the same
    # convention into the forecast. New links only fill the remaining slots,
    # then the strongest candidates across followers are taken up to target_new.
    candidates = []
    for i in range(len(current)):
        slots = top_k - int(selected[i].sum())
        if slots <= 0:
            continue
        available = (current[i] == 0)
        available[i] = False
        keep = np.flatnonzero(available)
        keep = keep[np.argsort(-formation[i, keep])[:slots]]
        candidates.extend((i, j) for j in keep)
    candidates.sort(key=lambda pair: formation[pair[0], pair[1]], reverse=True)
    for i, j in candidates[:target_new]:
        selected[i, j] = True
    return selected


def build_report(
    names: list,
    current: np.ndarray,
    future: np.ndarray,
    retention: np.ndarray,
    formation: np.ndarray,
    top: int,
) -> dict:
    current_binary = (current > 0).astype(float)
    rank_now = pagerank(current_binary)
    rank_future = pagerank(future.astype(float))
    delta = rank_future - rank_now

    now_order = pd.Series(rank_now, index=names).rank(ascending=False, method="min")
    future_order = pd.Series(rank_future, index=names).rank(ascending=False, method="min")

    new_links = []
    at_risk = []
    for i, follower in enumerate(names):
        for j, leader in enumerate(names):
            if i == j:
                continue
            if future[i, j] and current_binary[i, j] == 0:
                new_links.append(
                    {
                        "follower": follower,
                        "leader": leader,
                        "probability": round(float(formation[i, j]), 4),
                        "leader_rank": int(now_order[leader]),
                        "common_leaders": int(
                            ((current_binary[i] > 0) & (current_binary[j] > 0)).sum()
                        ),
                    }
                )
            elif not future[i, j] and current_binary[i, j] > 0:
                at_risk.append(
                    {
                        "follower": follower,
                        "leader": leader,
                        "probability": round(float(retention[i, j]), 4),
                        "weight": round(float(current[i, j]), 4),
                    }
                )

    new_links.sort(key=lambda row: row["probability"], reverse=True)
    at_risk.sort(key=lambda row: (row["probability"], -row["weight"]))

    scores = []
    for index, ticker in enumerate(names):
        gained = int((future[index] & (current_binary[index] == 0)).sum())
        lost = int(((current_binary[index] > 0) & ~future[index]).sum())
        kept = int((future[index] & (current_binary[index] > 0)).sum())
        followers_gained = int((future[:, index] & (current_binary[:, index] == 0)).sum())
        followers_lost = int(((current_binary[:, index] > 0) & ~future[:, index]).sum())
        scores.append(
            {
                "ticker": ticker,
                "pagerank_now": round(float(rank_now[index]), 6),
                "pagerank_future": round(float(rank_future[index]), 6),
                "delta": round(float(delta[index]), 6),
                "delta_pp": round(float(delta[index] * 100), 4),
                "rank_now": int(now_order[ticker]),
                "rank_future": int(future_order[ticker]),
                "rank_change": int(now_order[ticker] - future_order[ticker]),
                "links_kept": kept,
                "links_gained": gained,
                "links_lost": lost,
                "followers_gained": followers_gained,
                "followers_lost": followers_lost,
            }
        )

    rising = sorted(scores, key=lambda row: row["delta"], reverse=True)
    for rank, row in enumerate(rising, 1):
        row["rise_rank"] = rank
    falling = sorted(scores, key=lambda row: row["delta"])
    for rank, row in enumerate(falling, 1):
        row["fall_rank"] = rank

    return {
        "scores": scores,
        "most_rising": rising[:top],
        "most_falling": falling[:top],
        "top_new_links": new_links[:top],
        "links_at_risk": at_risk[:top],
        "current_edges": int((current_binary > 0).sum()),
        "predicted_edges": int(future.sum()),
        "kept_edges": int((future & (current_binary > 0)).sum()),
        "predicted_new_edges": int((future & (current_binary == 0)).sum()),
        "predicted_lost_edges": int((~future & (current_binary > 0)).sum()),
    }


def markdown_report(payload: dict) -> str:
    validation = payload["validation"]
    lines = [
        f"# Future link — {payload['as_of']}",
        "",
        f"Universe: **{payload['universe']} names**; {payload['snapshots']} monthly graph "
        f"snapshots, {payload['transitions']} observed transitions.  ",
        f"Graph: trailing {payload['window']}d, `min_t={payload['min_t']}`, "
        f"`top_k={payload['top_k']}`, monthly (`{payload['every']}` trading days).  ",
        "Prediction: next monthly graph from walk-forward L2 logistic retention and "
        "formation models.  ",
        "Δ PageRank compares unweighted current and predicted topologies.",
        "",
        "## Link-prediction validation",
        "",
        "| Task | Metric | Model | Baseline |",
        "|---|---|---:|---:|",
        f"| Retention | ROC AUC | {validation['retention_auc_mean']:.3f} | "
        f"{validation['retention_baseline_auc_mean']:.3f} |",
        f"| Retention | Average precision | {validation['retention_average_precision_mean']:.3f} | "
        f"{validation['retention_baseline_average_precision_mean']:.3f} |",
        f"| Retention | Precision @ E | {validation['retention_precision_at_e_mean']:.3f} | "
        f"{validation['retention_baseline_precision_at_e_mean']:.3f} |",
        f"| Formation | ROC AUC | {validation['formation_auc_mean']:.3f} | "
        f"{validation['formation_baseline_auc_mean']:.3f} |",
        f"| Formation | Average precision | {validation['formation_average_precision_mean']:.3f} | "
        f"{validation['formation_baseline_average_precision_mean']:.3f} |",
        f"| Formation | Precision @ E | {validation['formation_precision_at_e_mean']:.3f} | "
        f"{validation['formation_baseline_precision_at_e_mean']:.3f} |",
        "",
        "E is the number of surviving current edges (retention) or new links "
        "(formation) in the next graph. Baselines are current lead strength for "
        "retention and Adamic-Adar for formation.",
        "",
        "## Next graph",
        "",
        f"Current graph **{payload['current_edges']} edges** → predicted future graph "
        f"**{payload['predicted_edges']} edges**: {payload['kept_edges']} kept, "
        f"{payload['predicted_new_edges']} new, {payload['predicted_lost_edges']} dropped. "
        f"Target counts from validation: {payload['target_retained']} retained, "
        f"{payload['target_new']} new.",
        "",
        "### Most rising Δ PageRank",
        "",
        "| Rise | Ticker | Rank now → future | Δ PageRank | Leaders + / − | Followers + / − |",
        "|---:|---|---:|---:|---:|---:|",
    ]
    for row in payload["most_rising"]:
        lines.append(
            f"| {row['rise_rank']} | {row['ticker']} | {row['rank_now']} → "
            f"{row['rank_future']} | {row['delta_pp']:+.3f} pp | "
            f"+{row['links_gained']} / −{row['links_lost']} | "
            f"+{row['followers_gained']} / −{row['followers_lost']} |"
        )
    lines.extend([
        "",
        "### Most falling Δ PageRank",
        "",
        "| Fall | Ticker | Rank now → future | Δ PageRank | Leaders + / − | Followers + / − |",
        "|---:|---|---:|---:|---:|---:|",
    ])
    for row in payload["most_falling"]:
        lines.append(
            f"| {row['fall_rank']} | {row['ticker']} | {row['rank_now']} → "
            f"{row['rank_future']} | {row['delta_pp']:+.3f} pp | "
            f"+{row['links_gained']} / −{row['links_lost']} | "
            f"+{row['followers_gained']} / −{row['followers_lost']} |"
        )
    lines.extend([
        "",
        "### Top predicted new links",
        "",
        "| Follower | Leader | Probability | Leader rank |",
        "|---|---|---:|---:|",
    ])
    for row in payload["top_new_links"]:
        lines.append(
            f"| {row['follower']} | {row['leader']} | {row['probability']:.3f} | "
            f"{row['leader_rank']} |"
        )
    lines.extend([
        "",
        "### Current links most at risk",
        "",
        "| Follower | Leader | Retention probability | Current weight |",
        "|---|---|---:|---:|",
    ])
    for row in payload["links_at_risk"]:
        lines.append(
            f"| {row['follower']} | {row['leader']} | {row['probability']:.3f} | "
            f"{row['weight']:.3f} |"
        )
    for title, key in (("Retention drivers", "retention_drivers"),
                       ("Formation drivers", "formation_drivers")):
        lines.extend([
            "",
            f"## {title}",
            "",
            "Standardized logistic coefficients (positive = more likely):",
            "",
            "| Feature | Coefficient |",
            "|---|---:|",
        ])
        for row in payload[key]:
            lines.append(f"| {row['feature']} | {row['coefficient']:+.3f} |")
    lines.extend([
        "",
        "## Caveat",
        "",
        payload["caveat"],
        "",
    ])
    return "\n".join(lines)


def coefficients(model: dict) -> list:
    values = model["beta"][1:]
    order = np.argsort(-np.abs(values))
    return [
        {"feature": FEATURES[index], "coefficient": round(float(values[index]), 4)}
        for index in order
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--window", type=int, default=126)
    parser.add_argument("--max-lag", type=int, default=3)
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--margin", type=float, default=0.05)
    parser.add_argument("--min-t", type=float, default=2.5)
    parser.add_argument("--every", type=int, default=21)
    parser.add_argument("--min-train", type=int, default=12)
    parser.add_argument("--l2", type=float, default=1.0)
    parser.add_argument("--top", type=int, default=10)
    args = parser.parse_args()

    closes = pd.read_csv(CLOSES, index_col=0, parse_dates=True)
    returns = pd.DataFrame(
        {ticker: log_returns(closes[ticker]) for ticker in closes.columns}
    ).dropna()

    snapshots = monthly_snapshots(
        returns,
        window=args.window,
        max_lag=args.max_lag,
        top_k=args.top_k,
        margin=args.margin,
        min_t=args.min_t,
        every=args.every,
    )
    names = list(closes.columns)
    examples, off_diagonal = build_examples(snapshots)
    min_train = min(max(args.min_train, 6), len(examples) - 1)
    folds = walk_forward(examples, min_train, args.l2)
    validation = summarize(folds)

    retention_features = np.concatenate(
        [example["features"][example["current_edge"]] for example in examples]
    )
    retention_labels = np.concatenate(
        [example["next_edge"][example["current_edge"]] for example in examples]
    )
    formation_features = np.concatenate(
        [example["features"][~example["current_edge"]] for example in examples]
    )
    formation_labels = np.concatenate(
        [example["next_edge"][~example["current_edge"]] for example in examples]
    )
    retention_model = fit_logistic(retention_features, retention_labels, l2=args.l2)
    formation_model = fit_logistic(formation_features, formation_labels, l2=args.l2)

    current = snapshots[-1]["adjacency"]
    history = [item["adjacency"] > 0 for item in snapshots[-5:]]
    previous = snapshots[-2]["adjacency"]
    current_features = pair_features(current, history, previous)
    retention = np.zeros_like(current)
    formation = np.zeros_like(current)
    current_mask = (current > 0) & off_diagonal
    formation_mask = (~current_mask) & off_diagonal
    retention[current_mask] = predict_proba(retention_model, current_features[current_mask])
    formation[formation_mask] = predict_proba(formation_model, current_features[formation_mask])

    target_retained = int(np.median([fold["retained_edges"] for fold in folds]))
    target_new = int(np.median([fold["new_edges"] for fold in folds]))
    future = select_future_graph(
        current, retention, formation, target_retained, target_new, args.top_k
    )
    report = build_report(
        names, current, future, retention, formation, args.top
    )

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "as_of": snapshots[-1]["date"].date().isoformat(),
        "universe": len(names),
        "snapshots": len(snapshots),
        "transitions": len(examples),
        "window": args.window,
        "max_lag": args.max_lag,
        "top_k": args.top_k,
        "margin": args.margin,
        "min_t": args.min_t,
        "every": args.every,
        "min_train": min_train,
        "l2": args.l2,
        "target_retained": target_retained,
        "target_new": target_new,
        "method": (
            "Walk-forward L2 logistic retention and formation models on monthly "
            "lead-lag graph snapshots; predict the next graph and score Δ "
            "PageRank between unweighted current and predicted topologies."
        ),
        "caveat": (
            "Graph proxy, not a validated signal. Historical validation uses "
            "overlapping trailing windows, so next-month links are highly "
            "persistent and the task is easier than an independent "
            "out-of-sample test. The 100-name universe is a current liquidity "
            "snapshot, the lead-lag graph is correlational, and the predicted "
            "graph is a topology forecast rather than a buy list."
        ),
        "validation": validation,
        "retention_drivers": coefficients(retention_model),
        "formation_drivers": coefficients(formation_model),
        **report,
    }

    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2)
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown_report(payload))

    print(
        f"{payload['as_of']} · {payload['universe']} names · "
        f"{payload['snapshots']} snapshots · {payload['transitions']} transitions"
    )
    print(
        f"retention AUC {validation['retention_auc_mean']:.3f} vs "
        f"{validation['retention_baseline_auc_mean']:.3f}; "
        f"formation AUC {validation['formation_auc_mean']:.3f} vs "
        f"{validation['formation_baseline_auc_mean']:.3f}"
    )
    print(
        f"retention precision@E {validation['retention_precision_at_e_mean']:.3f} vs "
        f"{validation['retention_baseline_precision_at_e_mean']:.3f}; "
        f"formation precision@E {validation['formation_precision_at_e_mean']:.3f} vs "
        f"{validation['formation_baseline_precision_at_e_mean']:.3f}"
    )
    print(
        f"graph: {payload['current_edges']} → {payload['predicted_edges']} edges "
        f"({payload['kept_edges']} kept, {payload['predicted_new_edges']} new, "
        f"{payload['predicted_lost_edges']} dropped)"
    )
    print(f"wrote {os.path.abspath(REPORT_JSON)}")
    print(f"wrote {os.path.abspath(REPORT_MD)}")
    print("\nmost rising Δ PageRank:")
    for row in payload["most_rising"]:
        print(
            f"  {row['rise_rank']:>2} {row['ticker']:<6} "
            f"{row['rank_now']:>3} → {row['rank_future']:>3}  "
            f"{row['delta_pp']:+.3f} pp"
        )
    print("\ntop predicted new links:")
    for row in payload["top_new_links"]:
        print(
            f"  {row['follower']:<6} → {row['leader']:<6} "
            f"p={row['probability']:.3f} shared leaders={row['common_leaders']}"
        )


if __name__ == "__main__":
    main()
