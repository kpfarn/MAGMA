"""Check Siamese RankNet validation results across fixed stochastic seeds."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from statistics import median

try:
    from siamese_eval import DETAILS_PATH, evaluate_predictions, walk_forward
except ImportError:
    from .siamese_eval import DETAILS_PATH, evaluate_predictions, walk_forward

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
REPORT_JSON = os.path.join(DEMO, "siamese_ranker_robustness.json")
REPORT_MD = os.path.join(DEMO, "siamese_ranker_robustness.md")
SEEDS = tuple(range(20261110, 20261120))


def run() -> dict:
    if not os.path.exists(DETAILS_PATH):
        raise SystemExit("Missing saved PIT per-name scores; run make method-search first")
    with open(DETAILS_PATH) as handle:
        folds = json.load(handle)["folds"]

    rows = []
    for seed in SEEDS:
        predictions, _, _ = walk_forward(folds, seed=seed)
        validation = evaluate_predictions(predictions)["validation"]
        paired = validation["paired"]["10"]
        siamese = validation["models"]["siamese"]["10"]
        rows.append({
            "seed": seed,
            "folds": validation["n"],
            "mean_rank_ic": validation["mean_rank_ic"],
            "mean_pairwise_accuracy": validation["mean_pairwise_accuracy"],
            "siamese_cagr": siamese["cagr"],
            "delta_vs_momentum": paired["mean"],
            "delta_ci95": paired["ci95"],
            "p_one_sided": paired["p_one_sided"],
        })

    metrics = ("mean_rank_ic", "mean_pairwise_accuracy", "siamese_cagr", "delta_vs_momentum")
    summary = {
        key: {
            "mean": sum(row[key] for row in rows) / len(rows),
            "median": median(row[key] for row in rows),
            "min": min(row[key] for row in rows),
            "max": max(row[key] for row in rows),
        }
        for key in metrics
    }
    summary["seeds_beating_momentum"] = sum(row["delta_vs_momentum"] > 0 for row in rows)
    summary["seeds_with_positive_pairwise_edge"] = sum(row["mean_pairwise_accuracy"] > 0.5 for row in rows)
    return {
        "protocol": "siamese-pairwise-ranker-seed-robustness-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source_protocol": "siamese-pairwise-ranker-v1",
        "split": "validation",
        "validation_dates": "2022-01-01 through 2023-12-31",
        "cost_bps": 10,
        "seeds": list(SEEDS),
        "rows": rows,
        "summary": summary,
        "interpretation": (
            "The tested configuration did not validate: all stochastic seeds trailed "
            "the momentum comparator and none achieved above-chance pairwise accuracy. "
            "This rejects the current configuration for this task, not the general "
            "Siamese architecture class."
        ),
    }


def _pct(value: float) -> str:
    return f"{value:+.2%}"


def markdown(payload: dict) -> str:
    summary = payload["summary"]
    lines = [
        "# Siamese RankNet seed-robustness check",
        "",
        "A fixed-seed robustness check of the prequential screen in `siamese_ranker_v1.md`. "
        "Each run uses the same cached PIT features, chronological folds, model settings, "
        "and top-20 portfolio rule; the seed changes initialization and sampled training pairs.",
        "",
        "| Seed | Rank IC | Pair accuracy | Siamese CAGR | Δ vs momentum / month (95% block CI) | p+ |",
        "|---:|---:|---:|---:|---:|---:|",
    ]
    for row in payload["rows"]:
        lo, hi = row["delta_ci95"]
        lines.append(
            f"| {row['seed']} | {row['mean_rank_ic']:+.3f} | {row['mean_pairwise_accuracy']:.3f} "
            f"| {_pct(row['siamese_cagr'])} | {_pct(row['delta_vs_momentum'])} "
            f"([{_pct(lo)}, {_pct(hi)}]) | {row['p_one_sided']:.3f} |"
        )
    lines.extend([
        "",
        "## Summary across stochastic seeds",
        "",
        f"- Mean validation rank IC: {summary['mean_rank_ic']['mean']:+.3f}; "
        f"mean pair accuracy: {summary['mean_pairwise_accuracy']['mean']:.3f}.",
        f"- Mean monthly net-return difference versus momentum: "
        f"{_pct(summary['delta_vs_momentum']['mean'])} "
        f"(median {_pct(summary['delta_vs_momentum']['median'])}; "
        f"range {_pct(summary['delta_vs_momentum']['min'])} to {_pct(summary['delta_vs_momentum']['max'])}).",
        f"- Seeds beating momentum: {summary['seeds_beating_momentum']}/{len(payload['rows'])}; "
        f"seeds with pair accuracy above 0.5: "
        f"{summary['seeds_with_positive_pairwise_edge']}/{len(payload['rows'])}.",
        "",
        "## Conclusion",
        "",
        "The tested 7-feature, 16-unit shared MLP RankNet is **not viable in this "
        "configuration for this ranking task**: validation signal is below chance "
        "and the costed top-20 portfolio trails momentum across all tested seeds. "
        "This is evidence against spending more effort on this setup, not a proof "
        "that Siamese networks cannot work with different labels, features, or training protocols.",
        "",
        "The 95% intervals and one-sided p-values are temporal block-bootstrap comparisons "
        "within each seed; the ten seeds are sensitivity checks, not ten independent "
        "datasets. Validation spans 24 folds and is a historical, previously inspected "
        "period, so any redesigned model needs a prospective test before promotion.",
        "",
        "Generated by `make siamese-robustness`; machine-readable results are in "
        "`data/demo/siamese_ranker_robustness.json`.",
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
    summary = payload["summary"]
    print(f"Siamese seed check: {len(payload['rows'])} seeds; "
          f"mean validation Δ {summary['delta_vs_momentum']['mean']:+.2%}/month; "
          f"{summary['seeds_beating_momentum']}/{len(payload['rows'])} beat momentum")
    print(f"Wrote {os.path.relpath(REPORT_MD, ROOT)}")


if __name__ == "__main__":
    main()
