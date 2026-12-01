"""Walk-forward Siamese RankNet screen on cached point-in-time stock features."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import numpy as np

try:
    from head_pit_eval import block_summary, corr, return_summary
    from siamese_ranker import SiameseRanker
except ImportError:
    from .head_pit_eval import block_summary, corr, return_summary
    from .siamese_ranker import SiameseRanker

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
DETAILS_PATH = os.path.join(DEMO, "head_pit_details.json")
LOG_PATH = os.path.join(DEMO, "experiment_log.json")
REPORT_JSON = os.path.join(DEMO, "siamese_ranker_v1.json")
REPORT_MD = os.path.join(DEMO, "siamese_ranker_v1.md")
PROTOCOL = "siamese-pairwise-ranker-v1"
FEATURES = (
    "momentum_126_skip21", "low_volatility", "low_downside_frequency",
    "future_link_expected", "pagerank", "resilience", "diffusion",
)
WARMUP_FOLDS = 24
HIDDEN = 16
LEARNING_RATE = 0.003
WEIGHT_DECAY = 0.001
PAIRS_PER_FOLD = 512
PRETRAIN_EPOCHS = 4
ONLINE_EPOCHS = 2
BATCH_SIZE = 256
TOP_N = 20
COSTS = (10, 25)
BLOCK = 6
SPLITS = (
    ("development", "2014-08-01", "2021-12-31"),
    ("validation", "2022-01-01", "2023-12-31"),
    ("holdout", "2024-01-01", "2026-12-31"),
    ("all", "1900-01-01", "2999-12-31"),
)


def feature_matrix(fold: dict) -> np.ndarray:
    columns = [np.asarray(fold["scores"][name], dtype=float) for name in FEATURES]
    matrix = np.column_stack(columns)
    # Cached scores are point-in-time percentiles in [0,1]. Center/scale without
    # fitting on future labels or cross-fold statistics.
    matrix = 2.0 * matrix - 1.0
    return np.nan_to_num(matrix, nan=0.0, posinf=0.0, neginf=0.0)


def walk_forward(details: list[dict], *, seed: int = 20261110) -> tuple[list[dict], list[dict], SiameseRanker]:
    if len(details) <= WARMUP_FOLDS:
        raise ValueError(f"Need more than {WARMUP_FOLDS} folds to warm up the ranker")
    ranker = SiameseRanker(len(FEATURES), hidden=HIDDEN, seed=seed,
                           learning_rate=LEARNING_RATE, weight_decay=WEIGHT_DECAY)
    predictions, train_log = [], []
    for index, fold in enumerate(details):
        features = feature_matrix(fold)
        forward = np.asarray(fold["forward_return"], dtype=float)
        if index < WARMUP_FOLDS:
            update = ranker.fit_fold(
                features, forward, seed=seed + index,
                epochs=PRETRAIN_EPOCHS, pairs_per_fold=PAIRS_PER_FOLD, batch_size=BATCH_SIZE,
            )
            train_log.append({"date": fold["date"], **update})
            continue
        scores = ranker.predict(features)
        pair_i, pair_j = np.triu_indices(len(forward), k=1)
        pair_difference = scores[pair_i] - scores[pair_j]
        return_difference = forward[pair_i] - forward[pair_j]
        valid_pairs = np.isfinite(return_difference) & np.isfinite(pair_difference) & (return_difference != 0)
        accuracy = float(np.mean((pair_difference[valid_pairs] * return_difference[valid_pairs] > 0)
                                 + 0.5 * (pair_difference[valid_pairs] == 0))) if valid_pairs.any() else 0.5
        predictions.append({
            "date": fold["date"], "names": list(fold["names"]),
            "score": scores.tolist(),
            "momentum": np.asarray(fold["scores"]["momentum_126_skip21"], dtype=float).tolist(),
            "forward": forward.tolist(),
            "rank_ic": corr(scores, forward),
            "pairwise_accuracy": accuracy,
        })
        # The current 21-session label is not used until after its prediction;
        # it matures before the next non-overlapping rebalance.
        update = ranker.fit_fold(
            features, forward, seed=seed + index,
            epochs=ONLINE_EPOCHS, pairs_per_fold=PAIRS_PER_FOLD, batch_size=BATCH_SIZE,
        )
        train_log.append({"date": fold["date"], **update})
    return predictions, train_log, ranker


def evaluate_predictions(predictions: list[dict]) -> dict:
    previous = {"siamese": None, "momentum": None}
    series = {
        model: {str(cost): [] for cost in COSTS}
        for model in previous
    }
    excess = {model: {str(cost): [] for cost in COSTS} for model in previous}
    paired = {str(cost): [] for cost in COSTS}
    ics, pair_accuracies = [], []
    for row in predictions:
        names = row["names"]
        forward = np.asarray(row["forward"], dtype=float)
        siamese_score = np.asarray(row["score"], dtype=float)
        momentum_score = np.asarray(row["momentum"], dtype=float)
        ics.append(row["rank_ic"])
        pair_accuracies.append(row["pairwise_accuracy"])
        fold_net = {}
        for model, score in (("siamese", siamese_score), ("momentum", momentum_score)):
            chosen = np.argsort(-score, kind="stable")[:TOP_N]
            holdings = {names[index] for index in chosen}
            turnover = 1.0 if previous[model] is None else 2.0 * (1.0 - len(holdings & previous[model]) / TOP_N)
            previous[model] = holdings
            gross = float(np.mean(forward[chosen]))
            fold_net[model] = {}
            for cost in COSTS:
                key = str(cost)
                value = gross - turnover * cost / 10000.0
                series[model][key].append(value)
                excess[model][key].append(value - float(np.mean(forward)))
                fold_net[model][key] = value
        for cost in COSTS:
            key = str(cost)
            paired[key].append(fold_net["siamese"][key] - fold_net["momentum"][key])
    results = {}
    for split, start, end in SPLITS:
        indices = [i for i, row in enumerate(predictions) if start <= row["date"] <= end]
        if not indices:
            continue
        results[split] = {"n": len(indices), "models": {}, "paired": {},
                          "mean_rank_ic": float(np.mean([ics[i] for i in indices])),
                          "mean_pairwise_accuracy": float(np.mean([pair_accuracies[i] for i in indices]))}
        for model in series:
            results[split]["models"][model] = {}
            for cost in COSTS:
                key = str(cost)
                values = [series[model][key][i] for i in indices]
                exp = [excess[model][key][i] for i in indices]
                ex_summary = block_summary(exp, seed=73001 + len(results) + cost, block=BLOCK)
                results[split]["models"][model][key] = {
                    **return_summary(values, seed=73101 + len(results) + cost),
                    "mean_excess": ex_summary["mean"],
                    "excess_path": [excess[model][key][i] for i in indices],
                }
        for cost in COSTS:
            key = str(cost)
            results[split]["paired"][key] = block_summary(
                [paired[key][i] for i in indices], seed=74001 + len(results) + cost, block=BLOCK,
            )
    return results


def register_trial(payload: dict) -> int:
    if not os.path.exists(LOG_PATH):
        return 0
    with open(LOG_PATH) as handle:
        log = json.load(handle)
    trials = log.setdefault("trials", [])
    identifier = f"{PROTOCOL}:shared_mlp_pairwise"
    all_rows = payload.get("all")
    values = np.asarray(all_rows["models"]["siamese"]["10"]["excess_path"], dtype=float) if all_rows else np.array([])
    sd = float(values.std(ddof=1)) if len(values) > 1 else 0.0
    trial_data = {"id": identifier, "family": PROTOCOL, "scope": PROTOCOL,
                  "model": "shared_mlp_pairwise", "label": "Siamese RankNet over existing graph/factor scores",
                  "folds": all_rows["n"] if all_rows else 0,
                  "sharpe": float(values.mean() / sd) if len(values) > 1 and sd > 0 else 0.0,
                  "mean_excess": float(values.mean()) if len(values) else 0.0}
    existing = next((row for row in trials if row.get("id") == identifier), None)
    if existing is None:
        trials.append(trial_data)
        changed = True
    elif existing.get("folds", 0) == 0:
        existing.update(trial_data)
        changed = True
    else:
        return len(trials)
    if changed:
        with open(LOG_PATH, "w") as handle:
            json.dump(log, handle, indent=2)
            handle.write("\n")
    return len(trials)


def _pct(value: float | None) -> str:
    return "—" if value is None else f"{value:+.2%}"


def markdown(payload: dict) -> str:
    lines = [
        "# Walk-forward Siamese RankNet screen",
        "",
        f"Protocol `{PROTOCOL}`; {payload['oos_folds']} out-of-sample folds "
        f"after {WARMUP_FOLDS} online warm-up folds; top {TOP_N} long-only.",
        f"Architecture: shared MLP encoder ({len(FEATURES)} rank features → {HIDDEN} tanh units → scalar score), "
        "pairwise logistic loss. The same encoder scores both names in each training pair.",
        f"Online schedule: {PRETRAIN_EPOCHS} epochs per warm-up fold, then predict before updating "
        f"{ONLINE_EPOCHS} epochs on the completed current fold; {PAIRS_PER_FOLD} sampled within-fold pairs/update.",
        "No CUDA/PyTorch dependency: the network has a small parameter count and is trained with NumPy on CPU.",
        "Inputs are saved point-in-time percentile scores; labels are subsequent 21-session returns. Costs: 10/25 bps.",
        "",
        "| Split | Folds | Siamese CAGR | Sharpe | Rank IC | Pair accuracy | Δ vs 6–1/mo (95% CI) | p+ |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for split in ("development", "validation", "holdout", "all"):
        row = payload["results"].get(split)
        if not row:
            continue
        stats = row["models"]["siamese"]["10"]
        test = row["paired"]["10"]
        ci = test["ci95"]
        lines.append(
            f"| {split} | {row['n']} | {_pct(stats['cagr'])} | {stats['sharpe']:+.2f} | "
            f"{row['mean_rank_ic']:+.3f} | {row['mean_pairwise_accuracy']:.3f} | "
            f"{_pct(test['mean'])} ([{_pct(ci[0])}, {_pct(ci[1])}]) | {test['p_one_sided']:.3f} |"
        )
    lines.extend([
        "",
        "## Validity readout",
        "",
        "This is a prequential screen: each prediction uses only earlier completed 21-session labels, then the model updates after the current label matures. Development metrics are training-period diagnostics; validation is the main historical generalization check. The historical holdout has been inspected by prior research and is not a new blind test.",
        "",
        "The test asks whether a shared nonlinear ranking function over existing scores improves a costed top-20 portfolio. A positive rank metric alone is not success; incremental net returns must also be positive in validation and later confirmed prospectively.",
        "",
        "Generated files: `data/demo/siamese_ranker_v1.json`, `data/demo/siamese_ranker_v1.md`.",
    ])
    return "\n".join(lines) + "\n"


def main() -> None:
    if not os.path.exists(DETAILS_PATH):
        raise SystemExit("Missing saved PIT per-name scores; run make method-search first")
    with open(DETAILS_PATH) as handle:
        details = json.load(handle)["folds"]
    predictions, training_log, ranker = walk_forward(details)
    results = evaluate_predictions(predictions)
    payload = {
        "protocol": PROTOCOL,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "features": list(FEATURES),
        "config": {
            "warmup_folds": WARMUP_FOLDS, "hidden_units": HIDDEN,
            "learning_rate": LEARNING_RATE, "weight_decay": WEIGHT_DECAY,
            "pairs_per_fold": PAIRS_PER_FOLD, "pretrain_epochs": PRETRAIN_EPOCHS,
            "online_epochs": ONLINE_EPOCHS, "batch_size": BATCH_SIZE,
            "top_n": TOP_N, "costs_bps": list(COSTS),
        },
        "oos_folds": len(predictions),
        "start": predictions[0]["date"],
        "end": predictions[-1]["date"],
        "results": results,
        "predictions": predictions,
        "training_log": training_log,
        "final_weights": {key: value.tolist() for key, value in ranker.params.items()},
    }
    payload["trial_count"] = register_trial(results)
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2)
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown(payload))
    print(f"Siamese RankNet: {payload['oos_folds']} OOS folds, {payload['trial_count']} trials logged")
    for split in ("development", "validation", "holdout"):
        row = payload["results"].get(split)
        if row:
            test = row["paired"]["10"]
            print(f"{split}: Δ {test['mean']:+.2%}/mo, p+ {test['p_one_sided']:.3f}, "
                  f"pair accuracy {row['mean_pairwise_accuracy']:.3f}")
    print(f"Wrote {os.path.relpath(REPORT_MD, ROOT)}")


if __name__ == "__main__":
    main()
