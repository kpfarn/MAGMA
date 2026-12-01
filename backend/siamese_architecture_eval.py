"""Capacity and task-transfer tests for a genuinely pair-conditioned Siamese net."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import numpy as np

try:
    from head_pit_eval import block_summary, corr
    from siamese_eval import (
        BATCH_SIZE, DETAILS_PATH, FEATURES, TOP_N, WARMUP_FOLDS,
        evaluate_predictions, feature_matrix,
    )
    from siamese_pairwise import PairwiseSiamese
    from siamese_ranker import SiameseRanker
except ImportError:
    from .head_pit_eval import block_summary, corr
    from .siamese_eval import (
        BATCH_SIZE, DETAILS_PATH, FEATURES, TOP_N, WARMUP_FOLDS,
        evaluate_predictions, feature_matrix,
    )
    from .siamese_pairwise import PairwiseSiamese
    from .siamese_ranker import SiameseRanker

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
REPORT_JSON = os.path.join(DEMO, "siamese_architecture_v1.json")
REPORT_MD = os.path.join(DEMO, "siamese_architecture_v1.md")
SEEDS = (20261201, 20261202, 20261203)
MARKET_PAIRS_PER_EPOCH = 1024
MARKET_PRETRAIN_EPOCHS = 8
MARKET_ONLINE_EPOCHS = 4


def _cycle_data(seed: int, per_class: int, nuisance: int = 5) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    labels = np.repeat(np.arange(3), per_class)
    features = np.zeros((len(labels), 3 + nuisance), dtype=float)
    features[np.arange(len(labels)), labels] = 1.0
    features[:, 3:] = rng.normal(size=(len(labels), nuisance))
    return features, labels


def _cycle_pairs(labels: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    groups = [np.flatnonzero(labels == group) for group in range(3)]
    # Rock-paper-scissors: 0 beats 1, 1 beats 2, 2 beats 0.
    oriented = []
    for winner, loser in ((0, 1), (1, 2), (2, 0)):
        left, right = np.meshgrid(groups[winner], groups[loser], indexing="ij")
        oriented.append(np.column_stack((left.ravel(), right.ravel())))
    pairs = np.concatenate(oriented)
    return pairs[:, 0], pairs[:, 1]


def synthetic_cycle_test() -> list[dict]:
    """Hold out every item; test whether the comparator can learn intransitivity."""
    rows = []
    for seed in SEEDS:
        train_x, train_y = _cycle_data(seed, per_class=100)
        test_x, test_y = _cycle_data(seed + 100, per_class=50)
        winners, losers = _cycle_pairs(train_y)
        test_winners, test_losers = _cycle_pairs(test_y)

        pair_model = PairwiseSiamese(
            train_x.shape[1], embedding=12, hidden=16, seed=seed,
            learning_rate=0.003, weight_decay=0.0001,
        )
        for epoch in range(20):
            pair_model.fit_pairs(
                train_x, winners, losers, seed=seed + epoch,
                epochs=1, pairs_per_epoch=4096, batch_size=256,
            )
        pair_logits = pair_model.predict_pairs(test_x[test_winners], test_x[test_losers])

        scalar = SiameseRanker(
            train_x.shape[1], hidden=16, seed=seed,
            learning_rate=0.003, weight_decay=0.0001,
        )
        for epoch in range(50):
            rng = np.random.default_rng(seed + epoch)
            selected = rng.choice(len(winners), size=4096, replace=False)
            for start in range(0, len(selected), 256):
                batch = selected[start:start + 256]
                scalar._batch_update(train_x, winners[batch], losers[batch])
        left_score = scalar.predict(test_x[test_winners])
        right_score = scalar.predict(test_x[test_losers])
        scalar_delta = left_score - right_score

        rows.append({
            "seed": seed,
            "heldout_items": int(len(test_x)),
            "heldout_pairs": int(len(test_winners)),
            "pair_comparator_accuracy": float(np.mean(pair_logits > 0)),
            "pair_comparator_swap_error": float(np.max(np.abs(
                pair_model.predict_pairs(test_x[test_winners[:100]], test_x[test_losers[:100]])
                + pair_model.predict_pairs(test_x[test_losers[:100]], test_x[test_winners[:100]])
            ))),
            "scalar_ranknet_accuracy": float(np.mean((scalar_delta > 0) + 0.5 * (scalar_delta == 0))),
        })
    return rows


def market_walk_forward(folds: list[dict], seed: int) -> tuple[list[dict], list[dict]]:
    if len(folds) <= WARMUP_FOLDS:
        raise ValueError(f"Need more than {WARMUP_FOLDS} folds")
    model = PairwiseSiamese(len(FEATURES), embedding=12, hidden=16, seed=seed,
                            learning_rate=0.002, weight_decay=0.001)
    predictions, train_log = [], []
    for index, fold in enumerate(folds):
        features = feature_matrix(fold)
        forward = np.asarray(fold["forward_return"], dtype=float)
        if index < WARMUP_FOLDS:
            update = model.fit_fold(
                features, forward, seed=seed + index,
                epochs=MARKET_PRETRAIN_EPOCHS, pairs_per_fold=MARKET_PAIRS_PER_EPOCH,
                batch_size=BATCH_SIZE,
            )
            train_log.append({"date": fold["date"], **update})
            continue

        left, right = np.triu_indices(len(forward), k=1)
        logits = model.predict_pairs(features[left], features[right])
        valid = np.isfinite(forward[left]) & np.isfinite(forward[right]) & (forward[left] != forward[right])
        direct_accuracy = float(np.mean((logits[valid] > 0) + 0.5 * (logits[valid] == 0))) if valid.any() else 0.5

        # Convert pairwise probabilities into expected-win-rate (Borda) scores
        # solely for top-N portfolio construction; retain direct pair accuracy.
        probabilities = 1.0 / (1.0 + np.exp(-np.clip(logits, -40.0, 40.0)))
        borda = np.zeros(len(forward), dtype=float)
        np.add.at(borda, left, probabilities)
        np.add.at(borda, right, 1.0 - probabilities)
        borda /= max(1, len(forward) - 1)
        predictions.append({
            "date": fold["date"], "names": list(fold["names"]),
            "score": borda.tolist(),
            "momentum": np.asarray(fold["scores"]["momentum_126_skip21"], dtype=float).tolist(),
            "forward": forward.tolist(),
            "rank_ic": corr(borda, forward),
            "pairwise_accuracy": direct_accuracy,
            "direct_pairwise_accuracy": direct_accuracy,
        })
        update = model.fit_fold(
            features, forward, seed=seed + index,
            epochs=MARKET_ONLINE_EPOCHS, pairs_per_fold=MARKET_PAIRS_PER_EPOCH,
            batch_size=BATCH_SIZE,
        )
        train_log.append({"date": fold["date"], **update})
    return predictions, train_log


def scalar_walk_forward(folds: list[dict], seed: int) -> list[dict]:
    """Matched-budget scalar RankNet control for the pair-conditioned model."""
    model = SiameseRanker(len(FEATURES), hidden=16, seed=seed,
                          learning_rate=0.002, weight_decay=0.001)
    predictions = []
    for index, fold in enumerate(folds):
        features = feature_matrix(fold)
        forward = np.asarray(fold["forward_return"], dtype=float)
        if index < WARMUP_FOLDS:
            model.fit_fold(
                features, forward, seed=seed + index,
                epochs=MARKET_PRETRAIN_EPOCHS, pairs_per_fold=MARKET_PAIRS_PER_EPOCH,
                batch_size=BATCH_SIZE,
            )
            continue
        scores = model.predict(features)
        i, j = np.triu_indices(len(forward), k=1)
        return_difference = forward[i] - forward[j]
        score_difference = scores[i] - scores[j]
        valid = np.isfinite(return_difference) & (return_difference != 0)
        accuracy = float(np.mean((score_difference[valid] * return_difference[valid] > 0)
                                 + 0.5 * (score_difference[valid] == 0))) if valid.any() else 0.5
        predictions.append({
            "date": fold["date"], "names": list(fold["names"]),
            "score": scores.tolist(),
            "momentum": np.asarray(fold["scores"]["momentum_126_skip21"], dtype=float).tolist(),
            "forward": forward.tolist(),
            "rank_ic": corr(scores, forward),
            "pairwise_accuracy": accuracy,
        })
        model.fit_fold(
            features, forward, seed=seed + index,
            epochs=MARKET_ONLINE_EPOCHS, pairs_per_fold=MARKET_PAIRS_PER_EPOCH,
            batch_size=BATCH_SIZE,
        )
    return predictions


def _validation_net_path(predictions: list[dict], key: str) -> list[float]:
    previous: set[str] | None = None
    path = []
    for row in predictions:
        if not ("2022-01-01" <= row["date"] <= "2023-12-31"):
            continue
        chosen = np.argsort(-np.asarray(row[key]), kind="stable")[:TOP_N]
        holdings = {row["names"][index] for index in chosen}
        turnover = 1.0 if previous is None else 2.0 * (1.0 - len(holdings & previous) / TOP_N)
        previous = holdings
        path.append(float(np.mean(np.asarray(row["forward"])[chosen])) - turnover * 10 / 10000.0)
    return path


def market_test(folds: list[dict]) -> list[dict]:
    rows = []
    for seed in SEEDS:
        predictions, _ = market_walk_forward(folds, seed)
        scalar_predictions = scalar_walk_forward(folds, seed)
        results = evaluate_predictions(predictions)
        validation = results["validation"]
        paired = validation["paired"]["10"]
        scalar_results = evaluate_predictions(scalar_predictions)["validation"]
        comparator_path = _validation_net_path(predictions, "score")
        scalar_path = _validation_net_path(scalar_predictions, "score")
        pair_vs_scalar = block_summary(
            [pair - scalar for pair, scalar in zip(comparator_path, scalar_path)],
            seed=81001 + seed, block=6,
        )
        rows.append({
            "seed": seed,
            "folds": validation["n"],
            "direct_pairwise_accuracy": validation["mean_pairwise_accuracy"],
            "scalar_ranknet_pair_accuracy": scalar_results["mean_pairwise_accuracy"],
            "mean_rank_ic": validation["mean_rank_ic"],
            "delta_vs_momentum": paired["mean"],
            "delta_ci95": paired["ci95"],
            "delta_vs_scalar": pair_vs_scalar["mean"],
            "delta_vs_scalar_ci95": pair_vs_scalar["ci95"],
            "p_one_sided": paired["p_one_sided"],
        })
    return rows


def run() -> dict:
    synthetic = synthetic_cycle_test()
    market = []
    if os.path.exists(DETAILS_PATH):
        with open(DETAILS_PATH) as handle:
            folds = json.load(handle)["folds"]
        market = market_test(folds)
    return {
        "protocol": "siamese-pairwise-comparator-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "architecture": "shared 7→12 tanh encoder; antisymmetrized comparator over [z_left-z_right, abs(diff), z_left*z_right]",
        "synthetic_cycle": {
            "rule": "class 0 beats 1, class 1 beats 2, class 2 beats 0; five nuisance features",
            "split": "disjoint train/test items; test contains 150 items and all cross-class pairs",
            "seeds": synthetic,
            "mean_pair_comparator_accuracy": float(np.mean([r["pair_comparator_accuracy"] for r in synthetic])),
            "mean_scalar_ranknet_accuracy": float(np.mean([r["scalar_ranknet_accuracy"] for r in synthetic])),
            "scalar_ranknet_accuracy_upper_bound": 2.0 / 3.0,
            "max_swap_error": float(max(r["pair_comparator_swap_error"] for r in synthetic)),
        },
        "market": {
            "split": "chronological validation (2022–2023); predict before each fold update",
            "validation_folds": market[0]["folds"] if market else 0,
            "training_schedule": {
                "warmup_folds": WARMUP_FOLDS,
                "warmup_epochs": MARKET_PRETRAIN_EPOCHS,
                "online_epochs": MARKET_ONLINE_EPOCHS,
                "sampled_pairs_per_epoch": MARKET_PAIRS_PER_EPOCH,
                "top_n": TOP_N,
                "cost_bps": 10,
                "portfolio_score": "mean predicted pairwise win probability (Borda) across the universe",
            },
            "seeds": market,
            "mean_direct_pairwise_accuracy": float(np.mean([r["direct_pairwise_accuracy"] for r in market])) if market else None,
            "mean_rank_ic": float(np.mean([r["mean_rank_ic"] for r in market])) if market else None,
            "mean_delta_vs_momentum": float(np.mean([r["delta_vs_momentum"] for r in market])) if market else None,
            "mean_delta_vs_scalar_ranknet": float(np.mean([r["delta_vs_scalar"] for r in market])) if market else None,
            "seeds_beating_scalar_ranknet": sum(r["delta_vs_scalar"] > 0 for r in market),
            "seeds_beating_momentum": sum(r["delta_vs_momentum"] > 0 for r in market),
        },
        "interpretation": (
            "The comparator's capacity is demonstrated if it learns the held-out cyclic task, "
            "which a scalar ranker cannot represent. Market results separately test transfer "
            "to the available stock-return labels and are not inferred from the synthetic task."
        ),
    }


def _pct(value: float) -> str:
    return f"{value:+.2%}"


def markdown(payload: dict) -> str:
    synthetic = payload["synthetic_cycle"]
    lines = [
        "# Siamese architecture capacity and transfer test",
        "",
        "This is deliberately not a rerun of the scalar RankNet setup. It tests a true "
        "shared-encoder comparator whose preference depends on both items together, "
        "and separates representational capacity from market-label transfer.",
        "",
        "## Controlled capacity test: cyclic preference",
        "",
        "The oracle rule is 0 > 1, 1 > 2, 2 > 0 with five independent nuisance features. "
        "Train/test items are disjoint. Since this preference is intransitive, no scalar "
        "score assigned to each item can satisfy all three class comparisons.",
        "",
        "| Seed | Held-out pair accuracy: comparator | Scalar RankNet | Swap-symmetry error |",
        "|---:|---:|---:|---:|",
    ]
    for row in synthetic["seeds"]:
        lines.append(
            f"| {row['seed']} | {row['pair_comparator_accuracy']:.3f} "
            f"| {row['scalar_ranknet_accuracy']:.3f} | {row['pair_comparator_swap_error']:.2e} |"
        )
    lines.extend([
        "",
        f"Mean held-out accuracy: **{synthetic['mean_pair_comparator_accuracy']:.3f}** for the "
        f"pair comparator versus **{synthetic['mean_scalar_ranknet_accuracy']:.3f}** for scalar RankNet "
        f"(the scalar architecture's theoretical ceiling is 0.667). "
        "The comparator enforces exact preference reversal when pair order is swapped.",
        "",
        "## Transfer test: chronological stock folds",
        "",
        "The same model family is trained prequentially on prior matured returns, then used "
        "to predict each 2022–2023 validation fold before updating. Pairwise probabilities "
        "are aggregated as expected-win-rate (Borda) scores for the costed top-20 portfolio.",
        "",
        "| Seed | Pair accuracy (Siamese / scalar) | Rank IC | Δ vs momentum / month (95% block CI) | Δ vs scalar / month (95% block CI) | p+ |",
        "|---:|---:|---:|---:|---:|---:|",
    ])
    for row in payload["market"]["seeds"]:
        lo, hi = row["delta_ci95"]
        scalar_lo, scalar_hi = row["delta_vs_scalar_ci95"]
        lines.append(
            f"| {row['seed']} | {row['direct_pairwise_accuracy']:.3f} / {row['scalar_ranknet_pair_accuracy']:.3f} "
            f"| {row['mean_rank_ic']:+.3f} | {_pct(row['delta_vs_momentum'])} "
            f"([{_pct(lo)}, {_pct(hi)}]) | {_pct(row['delta_vs_scalar'])} "
            f"([{_pct(scalar_lo)}, {_pct(scalar_hi)}]) | {row['p_one_sided']:.3f} |"
        )
    market = payload["market"]
    if market["seeds"]:
        lines.extend([
            "",
            f"Across {len(market['seeds'])} seeds, mean direct pair accuracy was "
            f"{market['mean_direct_pairwise_accuracy']:.3f}; mean monthly return difference "
            f"was {_pct(market['mean_delta_vs_momentum'])}; "
            f"mean return difference versus the matched scalar RankNet was "
            f"{_pct(market['mean_delta_vs_scalar_ranknet'])}. The comparator beat scalar "
            f"RankNet in {market['seeds_beating_scalar_ranknet']}/{len(market['seeds'])} seeds "
            f"and momentum in {market['seeds_beating_momentum']}/{len(market['seeds'])} seeds.",
        ])
    lines.extend([
        "",
        "## Readout",
        "",
        "A strong cyclic-task result establishes that a shared-encoder Siamese comparator "
        "can learn pair-conditioned structure that scalar RankNet cannot. It does **not** "
        "establish that stock-return preferences contain that structure. The chronological "
        "market test is the task-transfer check; its conclusion should be read from the table, "
        "not borrowed from the synthetic result. The historical validation period was "
        "previously inspected, and prospective confirmation is still required.",
        "",
        "Generated by `make siamese-architecture`; see the JSON for complete results.",
    ])
    return "\n".join(lines) + "\n"


def main() -> None:
    if not os.path.exists(DETAILS_PATH):
        raise SystemExit("Missing cached PIT per-name scores; run make method-search first")
    payload = run()
    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown(payload))
    print(f"Siamese comparator: synthetic {payload['synthetic_cycle']['mean_pair_comparator_accuracy']:.3f}; "
          f"market Δ {payload['market']['mean_delta_vs_momentum']:+.2%}/month")
    print(f"Wrote {os.path.relpath(REPORT_MD, ROOT)}")


if __name__ == "__main__":
    main()
