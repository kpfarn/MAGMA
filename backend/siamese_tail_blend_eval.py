"""Test whether the top-decile Siamese signal adds value as a momentum overlay."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import numpy as np

try:
    from head_pit_eval import block_summary
    from siamese_top_tail_eval import (
        CONFIRM_SEEDS, DETAILS_PATH, _delta_summary, net_path, walk_forward,
    )
except ImportError:
    from .head_pit_eval import block_summary
    from .siamese_top_tail_eval import (
        CONFIRM_SEEDS, DETAILS_PATH, _delta_summary, net_path, walk_forward,
    )

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
REPORT_JSON = os.path.join(DEMO, "siamese_tail_blend_v1.json")
REPORT_MD = os.path.join(DEMO, "siamese_tail_blend_v1.md")
SEARCH_SEEDS = (20261241, 20261242, 20261243)
WEIGHTS = (0.0, 0.25, 0.5, 0.75, 1.0)
DEV_END = "2021-12-31"
SPLITS = (("validation", "2022-01-01", "2023-12-31"),
          ("holdout", "2024-01-01", "2026-12-31"))
COSTS = (10, 25)
BLOCK = 6


def blend_predictions(predictions: list[dict], weight: float) -> list[dict]:
    return [
        {**row, "score": (weight * np.asarray(row["score"], dtype=float)
                           + (1.0 - weight) * np.asarray(row["momentum"], dtype=float)).tolist()}
        for row in predictions
    ]


def run() -> dict:
    if not os.path.exists(DETAILS_PATH):
        raise SystemExit("Missing cached PIT scores; run make method-search first")
    with open(DETAILS_PATH) as handle:
        folds = json.load(handle)["folds"]

    development_paths = {weight: [] for weight in WEIGHTS}
    for seed in SEARCH_SEEDS:
        predictions = walk_forward(folds, "top10_vs_rest", seed, stop_date=DEV_END)
        momentum = net_path(predictions, "momentum", 10)
        for weight in WEIGHTS:
            model = net_path(blend_predictions(predictions, weight), "score", 10)
            development_paths[weight].append((model - momentum).tolist())

    development = {}
    for index, weight in enumerate(WEIGHTS):
        summary = _delta_summary(development_paths[weight], 99001 + index)
        development[str(weight)] = {
            "mean_delta_vs_momentum": summary["mean"],
            "ci95": summary["ci95"],
            "positive_seeds": summary["seeds_positive"],
            "seed_means": summary["seed_means"],
        }
    selected_weight = max(WEIGHTS, key=lambda value: development[str(value)]["mean_delta_vs_momentum"])

    prediction_runs = [walk_forward(folds, "top10_vs_rest", seed) for seed in CONFIRM_SEEDS]
    locked = {}
    for split, start, end in SPLITS:
        indices = [i for i, row in enumerate(prediction_runs[0]) if start <= row["date"] <= end]
        locked[split] = {"folds": len(indices), "costs": {}}
        for cost in COSTS:
            delta_paths, hit_delta_paths = [], []
            seed_results = []
            for seed, raw in zip(CONFIRM_SEEDS, prediction_runs):
                mixed = blend_predictions(raw, selected_weight)
                portfolio = net_path(mixed, "score", cost)[indices]
                momentum = net_path(raw, "momentum", cost)[indices]
                delta_paths.append((portfolio - momentum).tolist())
                model_hits, momentum_hits = [], []
                for i in indices:
                    actual = set(np.argsort(-np.asarray(raw[i]["forward"]), kind="stable")[:10])
                    model_top = set(np.argsort(-np.asarray(mixed[i]["score"]), kind="stable")[:10])
                    momentum_top = set(np.argsort(-np.asarray(raw[i]["momentum"]), kind="stable")[:10])
                    model_hits.append(len(actual & model_top) / 10)
                    momentum_hits.append(len(actual & momentum_top) / 10)
                hit_delta_paths.append((np.asarray(model_hits) - np.asarray(momentum_hits)).tolist())
                seed_results.append({
                    "seed": seed,
                    "delta_vs_momentum": float(np.mean(portfolio - momentum)),
                    "model_top10_precision": float(np.mean(model_hits)),
                    "momentum_top10_precision": float(np.mean(momentum_hits)),
                })
            delta = _delta_summary(delta_paths, 100001 + cost + len(locked))
            hit = _delta_summary(hit_delta_paths, 101001 + cost + len(locked))
            locked[split]["costs"][str(cost)] = {
                **delta,
                "top10_precision_delta": hit["mean"],
                "top10_precision_ci95": hit["ci95"],
                "seed_results": seed_results,
            }

    return {
        "protocol": "siamese-top-tail-momentum-overlay-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "training_target": "next-fold top-decile membership; shared encoder and antisymmetric pair comparator",
        "blend_definition": "weight * Siamese Borda win-rate + (1-weight) * momentum percentile",
        "development_selection": {
            "metric": "top-20 net monthly return difference vs momentum at 10 bps",
            "weights": list(WEIGHTS),
            "seeds": list(SEARCH_SEEDS),
            "selected_weight": selected_weight,
            "results": development,
        },
        "locked_evaluation": {
            "selected_weight": selected_weight,
            "seeds": list(CONFIRM_SEEDS),
            "splits": locked,
        },
        "caveat": "Selected on development only; all later historical periods have prior research exposure and are not a fresh prospective test.",
    }


def _pct(value: float) -> str:
    return f"{value:+.2%}"


def markdown(payload: dict) -> str:
    choice = payload["development_selection"]
    lines = [
        "# Siamese top-decile signal as a momentum overlay",
        "",
        "The preceding test found top-decile identification skill but no clear return edge. "
        "This experiment blends the frozen top-decile pairwise score with the existing momentum "
        "percentile. Blend weight is chosen on development only; validation/holdout use the same "
        "frozen weight and 10 additional seeds.",
        "",
        "## Development blend selection",
        "",
        "| Siamese weight | Mean Δ top-20 return vs momentum / month | 95% block CI | Positive seeds |",
        "|---:|---:|---:|---:|",
    ]
    for weight in choice["weights"]:
        row = choice["results"][str(weight)]
        lo, hi = row["ci95"]
        lines.append(
            f"| {weight:.2f} | {_pct(row['mean_delta_vs_momentum'])} "
            f"| [{_pct(lo)}, {_pct(hi)}] | {row['positive_seeds']}/{len(choice['seeds'])} |"
        )
    lines.extend([
        "",
        f"Selected weight: **{choice['selected_weight']:.2f}** by development mean net return difference.",
        "",
        "## Frozen later-fold results",
        "",
        "| Split | Folds | Cost | Δ net return vs momentum / month (95% block CI) | Top-10 hit-rate Δ (95% block CI) | Positive seeds |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    for split, result in payload["locked_evaluation"]["splits"].items():
        for cost in COSTS:
            row = result["costs"][str(cost)]
            lo, hi = row["ci95"]
            hlo, hhi = row["top10_precision_ci95"]
            lines.append(
                f"| {split} | {result['folds']} | {cost} bps | {_pct(row['mean'])} "
                f"([{_pct(lo)}, {_pct(hi)}]) | {_pct(row['top10_precision_delta'])} "
                f"([{_pct(hlo)}, {_pct(hhi)}]) | {row['seeds_positive']}/{len(payload['locked_evaluation']['seeds'])} |"
            )
    lines.extend([
        "",
        "## Readout",
        "",
        "The return interval is the decision metric; top-decile hit rate is secondary. "
        "A hit-rate improvement without return improvement is a ranking signal, not yet "
        "a tradable alpha signal. Historical later folds are not prospective confirmation.",
        "",
        "Generated by `make siamese-tail-blend`.",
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
    print(f"Siamese tail blend: selected w={payload['development_selection']['selected_weight']:.2f}; "
          f"validation Δ {payload['locked_evaluation']['splits']['validation']['costs']['10']['mean']:+.2%}/month")
    print(f"Wrote {os.path.relpath(REPORT_MD, ROOT)}")


if __name__ == "__main__":
    main()
