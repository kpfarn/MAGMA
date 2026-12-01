"""Expanded prequential comparison of pairwise and scalar Siamese rankers."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import numpy as np

try:
    from head_pit_eval import block_summary
    from siamese_architecture_eval import market_walk_forward, scalar_walk_forward
    from siamese_eval import DETAILS_PATH, TOP_N
except ImportError:
    from .head_pit_eval import block_summary
    from .siamese_architecture_eval import market_walk_forward, scalar_walk_forward
    from .siamese_eval import DETAILS_PATH, TOP_N

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
REPORT_JSON = os.path.join(DEMO, "siamese_evidence_v1.json")
REPORT_MD = os.path.join(DEMO, "siamese_evidence_v1.md")
SEEDS = tuple(range(20261210, 20261220))
COSTS = (10, 25)
BLOCK = 6
SPLITS = (
    ("development", "2016-01-01", "2021-12-31"),
    ("validation", "2022-01-01", "2023-12-31"),
    ("holdout", "2024-01-01", "2026-12-31"),
    ("all", "1900-01-01", "2999-12-31"),
)


def _net_path(predictions: list[dict], score_key: str, cost_bps: int) -> np.ndarray:
    previous: set[str] | None = None
    returns = []
    for row in predictions:
        scores = np.asarray(row[score_key], dtype=float)
        chosen = np.argsort(-scores, kind="stable")[:TOP_N]
        holdings = {row["names"][index] for index in chosen}
        turnover = 1.0 if previous is None else 2.0 * (1.0 - len(holdings & previous) / TOP_N)
        previous = holdings
        gross = float(np.mean(np.asarray(row["forward"], dtype=float)[chosen]))
        returns.append(gross - turnover * cost_bps / 10000.0)
    return np.asarray(returns, dtype=float)


def _split_indices(predictions: list[dict], start: str, end: str) -> list[int]:
    return [i for i, row in enumerate(predictions) if start <= row["date"] <= end]


def run() -> dict:
    if not os.path.exists(DETAILS_PATH):
        raise SystemExit("Missing cached PIT per-name scores; run make method-search first")
    with open(DETAILS_PATH) as handle:
        folds = json.load(handle)["folds"]

    by_split: dict[str, dict[str, dict[str, list[list[float]]]]] = {
        split: {str(cost): {"vs_scalar": [], "vs_momentum": []} for cost in COSTS}
        for split, _, _ in SPLITS
    }
    seed_rows = []
    split_metrics: dict[str, dict[str, list[dict]]] = {
        split: {str(cost): [] for cost in COSTS} for split, _, _ in SPLITS
    }
    split_fold_count = {}

    for seed in SEEDS:
        pair_predictions, _ = market_walk_forward(folds, seed)
        scalar_predictions = scalar_walk_forward(folds, seed)
        if [r["date"] for r in pair_predictions] != [r["date"] for r in scalar_predictions]:
            raise RuntimeError("Pairwise and scalar predictions have mismatched folds")

        pair_paths = {cost: _net_path(pair_predictions, "score", cost) for cost in COSTS}
        scalar_paths = {cost: _net_path(scalar_predictions, "score", cost) for cost in COSTS}
        momentum_paths = {cost: _net_path(pair_predictions, "momentum", cost) for cost in COSTS}

        overall = {}
        for split, start, end in SPLITS:
            indices = _split_indices(pair_predictions, start, end)
            if not indices:
                continue
            split_fold_count[split] = len(indices)
            pair_accuracy = float(np.mean([pair_predictions[i]["direct_pairwise_accuracy"] for i in indices]))
            scalar_accuracy = float(np.mean([scalar_predictions[i]["pairwise_accuracy"] for i in indices]))
            rank_ic = float(np.mean([pair_predictions[i]["rank_ic"] for i in indices]))
            for cost in COSTS:
                key = str(cost)
                pair_scalar = pair_paths[cost][indices] - scalar_paths[cost][indices]
                pair_momentum = pair_paths[cost][indices] - momentum_paths[cost][indices]
                by_split[split][key]["vs_scalar"].append(pair_scalar.tolist())
                by_split[split][key]["vs_momentum"].append(pair_momentum.tolist())
                split_metrics[split][key].append({
                    "seed": seed,
                    "pair_accuracy": pair_accuracy,
                    "scalar_accuracy": scalar_accuracy,
                    "rank_ic": rank_ic,
                    "mean_pair_return": float(np.mean(pair_paths[cost][indices])),
                    "mean_scalar_return": float(np.mean(scalar_paths[cost][indices])),
                    "mean_momentum_return": float(np.mean(momentum_paths[cost][indices])),
                    "delta_vs_scalar": float(np.mean(pair_scalar)),
                    "delta_vs_momentum": float(np.mean(pair_momentum)),
                })
                if split == "all" and cost == 10:
                    overall = {
                        "pair_accuracy": pair_accuracy,
                        "scalar_accuracy": scalar_accuracy,
                        "rank_ic": rank_ic,
                        "delta_vs_scalar_10bps": float(np.mean(pair_scalar)),
                        "delta_vs_momentum_10bps": float(np.mean(pair_momentum)),
                    }
        seed_rows.append({"seed": seed, **overall})

    summaries = {}
    for split, _, _ in SPLITS:
        if split not in split_fold_count:
            continue
        summaries[split] = {"folds": split_fold_count[split], "costs": {}}
        for cost in COSTS:
            key = str(cost)
            metrics = split_metrics[split][key]
            seed_mean_scalar = np.asarray(by_split[split][key]["vs_scalar"], dtype=float)
            seed_mean_momentum = np.asarray(by_split[split][key]["vs_momentum"], dtype=float)
            # Resample temporal blocks after averaging stochastic runs at each fold;
            # seeds quantify optimization sensitivity, not independent observations.
            temporal_scalar = seed_mean_scalar.mean(axis=0)
            temporal_momentum = seed_mean_momentum.mean(axis=0)
            scalar_test = block_summary(temporal_scalar.tolist(), seed=90001 + cost + len(summaries), block=BLOCK)
            momentum_test = block_summary(temporal_momentum.tolist(), seed=91001 + cost + len(summaries), block=BLOCK)
            summaries[split]["costs"][key] = {
                "pair_accuracy": float(np.mean([r["pair_accuracy"] for r in metrics])),
                "scalar_pair_accuracy": float(np.mean([r["scalar_accuracy"] for r in metrics])),
                "mean_rank_ic": float(np.mean([r["rank_ic"] for r in metrics])),
                "mean_return_difference_vs_scalar": scalar_test["mean"],
                "ci95_vs_scalar": scalar_test["ci95"],
                "p_positive_vs_scalar": scalar_test["p_one_sided"],
                "mean_return_difference_vs_momentum": momentum_test["mean"],
                "ci95_vs_momentum": momentum_test["ci95"],
                "p_positive_vs_momentum": momentum_test["p_one_sided"],
                "seeds_beating_scalar": sum(r["delta_vs_scalar"] > 0 for r in metrics),
                "seeds_beating_momentum": sum(r["delta_vs_momentum"] > 0 for r in metrics),
                "seed_mean_differences_vs_scalar": [r["delta_vs_scalar"] for r in metrics],
                "seed_mean_differences_vs_momentum": [r["delta_vs_momentum"] for r in metrics],
                "mean_pair_return": float(np.mean([r["mean_pair_return"] for r in metrics])),
                "mean_scalar_return": float(np.mean([r["mean_scalar_return"] for r in metrics])),
                "mean_momentum_return": float(np.mean([r["mean_momentum_return"] for r in metrics])),
            }

    return {
        "protocol": "siamese-pairwise-evidence-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dates": {"first_oos": pair_predictions[0]["date"], "last_oos": pair_predictions[-1]["date"]},
        "architecture_protocol": "Frozen from siamese-architecture-v1; no validation-driven retuning",
        "comparison": "Pair-conditioned shared encoder vs scalar RankNet; same folds, seeds, pair samples, epochs, hidden width, and optimizer budget",
        "seeds": list(seed_rows),
        "seed_count": len(SEEDS),
        "fold_block_months": BLOCK,
        "folds_per_split": split_fold_count,
        "summaries": summaries,
        "interpretation": (
            "Fold-block confidence intervals use the seed-averaged paired monthly return differences. "
            "Seeds are optimizer-sensitivity runs and are not counted as independent market observations. "
            "All historical periods have been inspected previously, so this is stronger historical "
            "evidence, not a blind prospective test."
        ),
    }


def _pct(value: float) -> str:
    return f"{value:+.2%}"


def markdown(payload: dict) -> str:
    lines = [
        "# Expanded Siamese market evidence test",
        "",
        f"Frozen prequential protocol over {payload['dates']['first_oos']}–{payload['dates']['last_oos']}: "
        f"{payload['seed_count']} paired random seeds, matching the pair comparator and scalar RankNet "
        "on folds, pair samples, epochs, hidden width, and optimizer budget. Top-20 equal-weight portfolios; "
        "10/25 bps costs. No tuning was done on these results.",
        "",
        "The reported 95% intervals resample six-fold temporal blocks after averaging the paired "
        "return differences across seeds. Seeds are not treated as extra independent market samples.",
        "",
        "## Paired portfolio results",
        "",
        "| Split | Folds | Cost | Pair accuracy (pair/scalar) | Rank IC | Δ vs scalar / month (95% CI) | Δ vs momentum / month (95% CI) | Seeds beat scalar / momentum |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for split in ("development", "validation", "holdout", "all"):
        section = payload["summaries"].get(split)
        if not section:
            continue
        for cost in COSTS:
            row = section["costs"][str(cost)]
            lo_s, hi_s = row["ci95_vs_scalar"]
            lo_m, hi_m = row["ci95_vs_momentum"]
            lines.append(
                f"| {split} | {section['folds']} | {cost} bps | "
                f"{row['pair_accuracy']:.3f} / {row['scalar_pair_accuracy']:.3f} | {row['mean_rank_ic']:+.3f} | "
                f"{_pct(row['mean_return_difference_vs_scalar'])} ([{_pct(lo_s)}, {_pct(hi_s)}]) | "
                f"{_pct(row['mean_return_difference_vs_momentum'])} ([{_pct(lo_m)}, {_pct(hi_m)}]) | "
                f"{row['seeds_beating_scalar']}/{payload['seed_count']} / "
                f"{row['seeds_beating_momentum']}/{payload['seed_count']} |"
            )
    all_10 = payload["summaries"]["all"]["costs"]["10"]
    lines.extend([
        "",
        "## Interpretation",
        "",
        f"Across all OOS folds, mean direct pair accuracy was {all_10['pair_accuracy']:.3f} "
        f"(scalar control {all_10['scalar_pair_accuracy']:.3f}). The pairwise model's mean "
        f"monthly difference was {_pct(all_10['mean_return_difference_vs_scalar'])} versus scalar RankNet "
        f"and {_pct(all_10['mean_return_difference_vs_momentum'])} versus momentum.",
        "",
        "Treat validation and holdout rows as historical replication, not fresh confirmation: the "
        "project's earlier experiments already inspected these periods. This run answers whether the "
        "pairwise architecture has shown reproducible historical value under the frozen protocol; "
        "only new prospective folds can establish out-of-time value.",
        "",
        "Generated by `make siamese-evidence`; the JSON contains per-seed and split-level statistics.",
    ])
    return "\n".join(lines) + "\n"


def main() -> None:
    payload = run()
    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown(payload))
    summary = payload["summaries"]["all"]["costs"]["10"]
    print(f"Siamese evidence: {payload['seed_count']} seeds, {payload['folds_per_split']['all']} OOS folds; "
          f"Δ vs scalar {summary['mean_return_difference_vs_scalar']:+.2%}/month, "
          f"Δ vs momentum {summary['mean_return_difference_vs_momentum']:+.2%}/month")
    print(f"Wrote {os.path.relpath(REPORT_MD, ROOT)}")


if __name__ == "__main__":
    main()
