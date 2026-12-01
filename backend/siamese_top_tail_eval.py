"""Search portfolio-aware pair targets on development, then freeze one for validation."""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone

import numpy as np

try:
    from head_pit_eval import block_summary, corr
    from siamese_eval import DETAILS_PATH, TOP_N, WARMUP_FOLDS, feature_matrix
    from siamese_pairwise import PairwiseSiamese
except ImportError:
    from .head_pit_eval import block_summary, corr
    from .siamese_eval import DETAILS_PATH, TOP_N, WARMUP_FOLDS, feature_matrix
    from .siamese_pairwise import PairwiseSiamese

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
REPORT_JSON = os.path.join(DEMO, "siamese_top_tail_v1.json")
REPORT_MD = os.path.join(DEMO, "siamese_top_tail_v1.md")
SEARCH_SEEDS = (20261221, 20261222, 20261223)
CONFIRM_SEEDS = tuple(range(20261231, 20261241))
MODES = ("uniform", "large_margin", "top20_vs_rest", "top20_vs_bottom20", "top10_vs_rest")
TRAIN_PAIRS = 1024
WARMUP_EPOCHS = 8
ONLINE_EPOCHS = 4
BATCH_SIZE = 256
TOP_LABELS = 10
TOP_N = 20
COSTS = (10, 25)
BLOCK = 6
DEV_END = "2021-12-31"
VALIDATION = ("2022-01-01", "2023-12-31")
HOLDOUT = ("2024-01-01", "2026-12-31")


def preference_pairs(returns: np.ndarray, mode: str) -> tuple[np.ndarray, np.ndarray]:
    y = np.asarray(returns, dtype=float)
    n = len(y)
    i, j = np.triu_indices(n, k=1)
    valid = np.isfinite(y[i]) & np.isfinite(y[j]) & (y[i] != y[j])
    i, j = i[valid], j[valid]
    winners = np.where(y[i] > y[j], i, j)
    losers = np.where(y[i] > y[j], j, i)
    if mode == "uniform":
        return winners, losers
    if mode == "large_margin":
        gap = np.abs(y[i] - y[j])
        selected = gap >= np.quantile(gap, 0.70)
        return winners[selected], losers[selected]

    eligible = np.flatnonzero(np.isfinite(y))
    order = eligible[np.argsort(y[eligible], kind="stable")]
    if mode == "top20_vs_rest":
        positive = order[-20:]
        negative = order[:-20]
    elif mode == "top10_vs_rest":
        positive = order[-TOP_LABELS:]
        negative = order[:-TOP_LABELS]
    elif mode == "top20_vs_bottom20":
        positive, negative = order[-20:], order[:20]
    else:
        raise ValueError(f"unknown pair-target mode: {mode}")
    left, right = np.meshgrid(positive, negative, indexing="ij")
    return left.ravel(), right.ravel()


def walk_forward(folds: list[dict], mode: str, seed: int, *, stop_date: str | None = None) -> list[dict]:
    model = PairwiseSiamese(7, embedding=12, hidden=16, seed=seed,
                            learning_rate=0.002, weight_decay=0.001)
    predictions = []
    for index, fold in enumerate(folds):
        if stop_date and fold["date"] > stop_date:
            break
        x = feature_matrix(fold)
        y = np.asarray(fold["forward_return"], dtype=float)
        winners, losers = preference_pairs(y, mode)
        if index < WARMUP_FOLDS:
            model.fit_pairs(x, winners, losers, seed=seed + index,
                            epochs=WARMUP_EPOCHS, pairs_per_epoch=TRAIN_PAIRS,
                            batch_size=BATCH_SIZE)
            continue

        left, right = np.triu_indices(len(y), k=1)
        logits = model.predict_pairs(x[left], x[right])
        valid = np.isfinite(y[left]) & np.isfinite(y[right]) & (y[left] != y[right])
        direct_accuracy = float(np.mean((logits[valid] > 0) + 0.5 * (logits[valid] == 0))
                                if valid.any() else 0.5)
        probability = 1.0 / (1.0 + np.exp(-np.clip(logits, -40.0, 40.0)))
        borda = np.zeros(len(y), dtype=float)
        np.add.at(borda, left, probability)
        np.add.at(borda, right, 1.0 - probability)
        borda /= max(1, len(y) - 1)
        predicted_top = np.argsort(-borda, kind="stable")[:TOP_LABELS]
        actual_top = np.argsort(-y, kind="stable")[:TOP_LABELS]
        predictions.append({
            "date": fold["date"], "names": list(fold["names"]),
            "score": borda.tolist(),
            "momentum": np.asarray(fold["scores"]["momentum_126_skip21"], dtype=float).tolist(),
            "forward": y.tolist(),
            "rank_ic": corr(borda, y),
            "direct_pair_accuracy": direct_accuracy,
            "top10_precision": len(set(predicted_top) & set(actual_top)) / TOP_LABELS,
        })
        model.fit_pairs(x, winners, losers, seed=seed + index,
                        epochs=ONLINE_EPOCHS, pairs_per_epoch=TRAIN_PAIRS,
                        batch_size=BATCH_SIZE)
    return predictions


def net_path(predictions: list[dict], score_key: str, cost: int, top_n: int = TOP_N) -> np.ndarray:
    previous = None
    path = []
    for row in predictions:
        idx = np.argsort(-np.asarray(row[score_key]), kind="stable")[:top_n]
        holdings = {row["names"][i] for i in idx}
        turnover = 1.0 if previous is None else 2.0 * (1.0 - len(holdings & previous) / top_n)
        previous = holdings
        path.append(float(np.mean(np.asarray(row["forward"])[idx])) - turnover * cost / 10000.0)
    return np.asarray(path)


def long_short_path(predictions: list[dict], score_key: str, cost: int, leg_n: int = TOP_LABELS) -> np.ndarray:
    previous_long, previous_short = None, None
    path = []
    for row in predictions:
        scores = np.asarray(row[score_key], dtype=float)
        long_idx = np.argsort(-scores, kind="stable")[:leg_n]
        short_idx = np.argsort(scores, kind="stable")[:leg_n]
        long_names = {row["names"][i] for i in long_idx}
        short_names = {row["names"][i] for i in short_idx}
        turnover_long = 1.0 if previous_long is None else 2.0 * (1.0 - len(long_names & previous_long) / leg_n)
        turnover_short = 1.0 if previous_short is None else 2.0 * (1.0 - len(short_names & previous_short) / leg_n)
        previous_long, previous_short = long_names, short_names
        returns = np.asarray(row["forward"], dtype=float)
        spread = float(np.mean(returns[long_idx]) - np.mean(returns[short_idx]))
        path.append(spread - cost * (turnover_long + turnover_short) / 10000.0)
    return np.asarray(path, dtype=float)


def _delta_summary(paths: list[list[float]], seed: int) -> dict:
    matrix = np.asarray(paths, dtype=float)
    mean_by_fold = matrix.mean(axis=0)
    result = block_summary(mean_by_fold.tolist(), seed=seed, block=BLOCK)
    seed_means = matrix.mean(axis=1)
    return {
        "mean": result["mean"],
        "ci95": result["ci95"],
        "p_positive": result["p_one_sided"],
        "seeds_positive": int(np.sum(seed_means > 0)),
        "seed_means": seed_means.tolist(),
        "fold_mean_path": mean_by_fold.tolist(),
    }


def ensemble_predictions(prediction_runs: list[list[dict]]) -> list[dict]:
    combined = []
    for index, rows in enumerate(zip(*prediction_runs)):
        record = dict(rows[0])
        score = np.mean([np.asarray(row["score"], dtype=float) for row in rows], axis=0)
        forward = np.asarray(record["forward"], dtype=float)
        predicted_top = np.argsort(-score, kind="stable")[:TOP_LABELS]
        actual_top = np.argsort(-forward, kind="stable")[:TOP_LABELS]
        record["score"] = score.tolist()
        record["rank_ic"] = corr(score, forward)
        record["top10_precision"] = len(set(predicted_top) & set(actual_top)) / TOP_LABELS
        combined.append(record)
    return combined


def run(*, confirm_only: bool = False) -> dict:
    if not os.path.exists(DETAILS_PATH):
        raise SystemExit("Missing cached PIT scores; run make method-search first")
    with open(DETAILS_PATH) as handle:
        folds = json.load(handle)["folds"]

    if confirm_only:
        if not os.path.exists(REPORT_JSON):
            raise SystemExit("Run make siamese-tail first to select a target on development")
        with open(REPORT_JSON) as handle:
            previous_report = json.load(handle)
        development = previous_report["selection"]["development_results"]
        selected_mode = previous_report["selection"]["selected_mode"]
        search_seeds = previous_report["selection"]["search_seeds"]
    else:
        development = {}
        for mode_index, mode in enumerate(MODES):
            deltas, diagnostics = [], []
            for seed in SEARCH_SEEDS:
                predictions = walk_forward(folds, mode, seed, stop_date=DEV_END)
                pair = net_path(predictions, "score", 10)
                momentum = net_path(predictions, "momentum", 10)
                deltas.append((pair - momentum).tolist())
                diagnostics.append({
                    "seed": seed,
                    "direct_pair_accuracy": float(np.mean([row["direct_pair_accuracy"] for row in predictions])),
                    "rank_ic": float(np.mean([row["rank_ic"] for row in predictions])),
                    "top10_precision": float(np.mean([row["top10_precision"] for row in predictions])),
                    "delta_vs_momentum": float(np.mean(pair - momentum)),
                })
            summary = _delta_summary(deltas, 95001 + mode_index)
            development[mode] = {
                "folds": len(deltas[0]),
                "mean_delta_vs_momentum": summary["mean"],
                "ci95_vs_momentum": summary["ci95"],
                "seeds_beating_momentum": summary["seeds_positive"],
                "seed_results": diagnostics,
            }
        selected_mode = max(MODES, key=lambda mode: development[mode]["mean_delta_vs_momentum"])
        search_seeds = SEARCH_SEEDS

    prediction_runs = []
    for seed in CONFIRM_SEEDS:
        prediction_runs.append(walk_forward(folds, selected_mode, seed))
    ensemble_run = ensemble_predictions(prediction_runs)
    split_results = {}
    for split, date_range in (("validation", VALIDATION), ("holdout", HOLDOUT)):
        start, end = date_range
        indices = [i for i, row in enumerate(prediction_runs[0]) if start <= row["date"] <= end]
        if not indices:
            continue
        hit_deltas, model_hits, momentum_hits_by_seed = [], [], []
        for predictions in prediction_runs:
            model_hit = np.asarray([predictions[i]["top10_precision"] for i in indices])
            momentum_hit = []
            for i in indices:
                actual = set(np.argsort(-np.asarray(predictions[i]["forward"]), kind="stable")[:TOP_LABELS])
                momentum_top = set(np.argsort(-np.asarray(predictions[i]["momentum"]), kind="stable")[:TOP_LABELS])
                momentum_hit.append(len(actual & momentum_top) / TOP_LABELS)
            model_hits.append(model_hit.tolist())
            momentum_hits_by_seed.append(momentum_hit)
            hit_deltas.append((model_hit - np.asarray(momentum_hit)).tolist())
        mean_model_hit = np.asarray(model_hits, dtype=float).mean(axis=0)
        mean_momentum_hit = np.asarray(momentum_hits_by_seed, dtype=float).mean(axis=0)
        hit_vs_momentum = _delta_summary(hit_deltas, 97001 + len(split_results))
        hit_vs_random = block_summary((mean_model_hit - 0.10).tolist(), seed=98001 + len(split_results), block=BLOCK)
        long_short = {}
        for cost in COSTS:
            pair_paths = [long_short_path(predictions, "score", cost)[indices].tolist()
                          for predictions in prediction_runs]
            momentum_paths = [long_short_path(predictions, "momentum", cost)[indices].tolist()
                              for predictions in prediction_runs]
            pair_summary = _delta_summary(pair_paths, 98501 + cost + len(split_results))
            vs_momentum = _delta_summary(
                [(np.asarray(pair) - np.asarray(momentum)).tolist()
                 for pair, momentum in zip(pair_paths, momentum_paths)],
                98601 + cost + len(split_results),
            )
            long_short[str(cost)] = {
                "pair_spread": pair_summary,
                "delta_vs_momentum": vs_momentum,
            }
        split_results[split] = {
            "folds": len(indices),
            "top10_hit_rate": {
                "model": float(mean_model_hit.mean()),
                "momentum": float(mean_momentum_hit.mean()),
                "random_reference": 0.10,
                "delta_vs_momentum": hit_vs_momentum["mean"],
                "ci95_vs_momentum": hit_vs_momentum["ci95"],
                "delta_vs_random": hit_vs_random["mean"],
                "ci95_vs_random": hit_vs_random["ci95"],
            },
            "long_short": long_short,
            "costs": {},
        }
        for cost in COSTS:
            for portfolio_n in (10, 20):
                pair_deltas = []
                per_seed = []
                for seed, predictions in zip(CONFIRM_SEEDS, prediction_runs):
                    pair = net_path(predictions, "score", cost, portfolio_n)
                    momentum = net_path(predictions, "momentum", cost, portfolio_n)
                    pair_deltas.append((pair - momentum)[indices].tolist())
                    momentum_hits = []
                    for i in indices:
                        actual = set(np.argsort(-np.asarray(predictions[i]["forward"]), kind="stable")[:TOP_LABELS])
                        momentum_top = set(np.argsort(-np.asarray(predictions[i]["momentum"]), kind="stable")[:TOP_LABELS])
                        momentum_hits.append(len(actual & momentum_top) / TOP_LABELS)
                    per_seed.append({
                        "seed": seed,
                        "delta_vs_momentum": float(np.mean((pair - momentum)[indices])),
                        "pair_accuracy": float(np.mean([predictions[i]["direct_pair_accuracy"] for i in indices])),
                        "rank_ic": float(np.mean([predictions[i]["rank_ic"] for i in indices])),
                        "top10_precision": float(np.mean([predictions[i]["top10_precision"] for i in indices])),
                        "momentum_top10_precision": float(np.mean(momentum_hits)),
                    })
                delta = _delta_summary(pair_deltas, 96001 + cost + portfolio_n + len(split_results))
                split_results[split]["costs"][f"{cost}_top{portfolio_n}"] = {
                    **delta,
                    "pair_accuracy": float(np.mean([r["pair_accuracy"] for r in per_seed])),
                    "mean_rank_ic": float(np.mean([r["rank_ic"] for r in per_seed])),
                    "top10_precision": float(np.mean([r["top10_precision"] for r in per_seed])),
                    "momentum_top10_precision": float(np.mean([r["momentum_top10_precision"] for r in per_seed])),
                    "seed_results": per_seed,
                }
        ensemble_hit_path = [ensemble_run[i]["top10_precision"] for i in indices]
        momentum_hit_path = []
        for i in indices:
            actual = set(np.argsort(-np.asarray(ensemble_run[i]["forward"]), kind="stable")[:TOP_LABELS])
            momentum_top = set(np.argsort(-np.asarray(ensemble_run[i]["momentum"]), kind="stable")[:TOP_LABELS])
            momentum_hit_path.append(len(actual & momentum_top) / TOP_LABELS)
        ensemble_hit_delta = np.asarray(ensemble_hit_path) - np.asarray(momentum_hit_path)
        hit_summary = block_summary(ensemble_hit_delta.tolist(), seed=102001 + len(split_results), block=BLOCK)
        split_results[split]["ensemble"] = {
            "top10_hit_rate": float(np.mean(ensemble_hit_path)),
            "momentum_top10_hit_rate": float(np.mean(momentum_hit_path)),
            "delta_top10_hit_rate": hit_summary["mean"],
            "ci95_top10_hit_rate": hit_summary["ci95"],
            "rank_ic": float(np.mean([ensemble_run[i]["rank_ic"] for i in indices])),
            "costs": {},
        }
        for cost in COSTS:
            for portfolio_n in (10, 20):
                pair_path = net_path(ensemble_run, "score", cost, portfolio_n)[indices]
                momentum_path = net_path(ensemble_run, "momentum", cost, portfolio_n)[indices]
                summary = block_summary(
                    (pair_path - momentum_path).tolist(),
                    seed=103001 + cost + portfolio_n + len(split_results),
                    block=BLOCK,
                )
                split_results[split]["ensemble"]["costs"][f"{cost}_top{portfolio_n}"] = {
                    "delta_vs_momentum": summary["mean"],
                    "ci95_vs_momentum": summary["ci95"],
                    "p_positive_vs_momentum": summary["p_one_sided"],
                }

    return {
        "protocol": "siamese-portfolio-tail-target-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "selection": {
            "metric": "development top-20 net monthly return difference vs momentum at 10 bps",
            "candidate_modes": list(MODES),
            "search_seeds": list(search_seeds),
            "selected_mode": selected_mode,
            "development_results": development,
        },
        "locked_evaluation": {
            "selected_mode": selected_mode,
            "seeds": list(CONFIRM_SEEDS),
            "warmup_epochs": WARMUP_EPOCHS,
            "online_epochs": ONLINE_EPOCHS,
            "pairs_per_epoch": TRAIN_PAIRS,
            "portfolio": "Borda top-20, equal weight, 10/25 bps",
            "splits": split_results,
        },
        "caveat": (
            "The strategy was selected using development outcomes. Validation was not used to select "
            "among these five target modes, but these historical periods have appeared in earlier "
            "project research and are not a pristine holdout."
        ),
    }


def _pct(value: float) -> str:
    return f"{value:+.2%}"


def markdown(payload: dict) -> str:
    selection = payload["selection"]
    locked = payload["locked_evaluation"]
    lines = [
        "# Siamese portfolio-tail target experiment",
        "",
        "The prior pairwise model trained on uniformly sampled winner/loser pairs, although "
        "the actual decision is the top-20 portfolio. This experiment changes the training "
        "target to emphasize portfolio membership, selecting among five fixed target rules "
        "on development folds only, then running the selected target on later chronological folds.",
        "",
        "## Development search (selection set)",
        "",
        "| Pair target | Mean Δ vs momentum / month | 95% block CI | Seeds positive |",
        "|---|---:|---:|---:|",
    ]
    for mode in selection["candidate_modes"]:
        row = selection["development_results"][mode]
        lo, hi = row["ci95_vs_momentum"]
        lines.append(
            f"| {mode} | {_pct(row['mean_delta_vs_momentum'])} "
            f"| [{_pct(lo)}, {_pct(hi)}] | {row['seeds_beating_momentum']}/{len(selection['search_seeds'])} |"
        )
    lines.extend([
        "",
        f"Selected **{selection['selected_mode']}** by highest mean development net return difference "
        "at 10 bps. This selection is exploratory and its interval is not selection-adjusted.",
        "",
        "## Frozen target on later folds",
        "",
        "The chosen mode was fixed before this evaluation; the model predicts each fold before "
        "updating on its matured labels. Top-20 portfolio returns are paired against momentum.",
        "",
        "| Split | Folds | Portfolio / cost | Pair accuracy | Rank IC | Top-10 hit rate (model / momentum) | Δ vs momentum / month (95% block CI) | Positive seeds |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for split, row in locked["splits"].items():
        for cost in COSTS:
            for portfolio_n in (10, 20):
                values = row["costs"][f"{cost}_top{portfolio_n}"]
                lo, hi = values["ci95"]
                lines.append(
                    f"| {split} | {row['folds']} | top-{portfolio_n} / {cost} bps | {values['pair_accuracy']:.3f} "
                    f"| {values['mean_rank_ic']:+.3f} | {values['top10_precision']:.3f} / "
                    f"{values['momentum_top10_precision']:.3f} "
                    f"| {_pct(values['mean'])} ([{_pct(lo)}, {_pct(hi)}]) "
                f"| {values['seeds_positive']}/{len(locked['seeds'])} |"
            )
    lines.extend([
        "",
        "## Frozen 10-seed ensemble",
        "",
        "This averages Borda scores across the ten pre-specified confirmation seeds; it is a "
        "candidate for deployment, evaluated separately from the per-seed mean above.",
        "",
        "| Split | Ensemble top-10 hit rate (momentum) | Hit-rate Δ (95% CI) | Top-10 return Δ @10 bps (95% CI) | Top-20 return Δ @10 bps (95% CI) |",
        "|---|---:|---:|---:|---:|",
    ])
    for split, result in locked["splits"].items():
        ensemble = result["ensemble"]
        hit_lo, hit_hi = ensemble["ci95_top10_hit_rate"]
        top10 = ensemble["costs"]["10_top10"]
        top20 = ensemble["costs"]["10_top20"]
        lo10, hi10 = top10["ci95_vs_momentum"]
        lo20, hi20 = top20["ci95_vs_momentum"]
        lines.append(
            f"| {split} | {ensemble['top10_hit_rate']:.3f} ({ensemble['momentum_top10_hit_rate']:.3f}) "
            f"| {_pct(ensemble['delta_top10_hit_rate'])} ([{_pct(hit_lo)}, {_pct(hit_hi)}]) "
            f"| {_pct(top10['delta_vs_momentum'])} ([{_pct(lo10)}, {_pct(hi10)}]) "
            f"| {_pct(top20['delta_vs_momentum'])} ([{_pct(lo20)}, {_pct(hi20)}]) |"
        )
    lines.extend([
        "",
        "## Top-decile identification",
        "",
        "| Split | Model top-10 hit rate | Momentum top-10 hit rate | Random rate | Model − momentum (95% CI) | Model − random (95% CI) |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    for split, row in locked["splits"].items():
        hit = row["top10_hit_rate"]
        lo_m, hi_m = hit["ci95_vs_momentum"]
        lo_r, hi_r = hit["ci95_vs_random"]
        lines.append(
            f"| {split} | {hit['model']:.3f} | {hit['momentum']:.3f} | {hit['random_reference']:.3f} "
            f"| {_pct(hit['delta_vs_momentum'])} ([{_pct(lo_m)}, {_pct(hi_m)}]) "
            f"| {_pct(hit['delta_vs_random'])} ([{_pct(lo_r)}, {_pct(hi_r)}]) |"
                )
    lines.extend([
        "",
        "## Long-short cross-sectional spread",
        "",
        "| Split | Cost | Pairwise model net spread / month (95% CI) | Δ spread vs momentum (95% CI) |",
        "|---|---:|---:|---:|",
    ])
    for split, row in locked["splits"].items():
        for cost in COSTS:
            values = row["long_short"][str(cost)]
            lo, hi = values["pair_spread"]["ci95"]
            dlo, dhi = values["delta_vs_momentum"]["ci95"]
            lines.append(
                f"| {split} | {cost} bps | {_pct(values['pair_spread']['mean'])} "
                f"([{_pct(lo)}, {_pct(hi)}]) | {_pct(values['delta_vs_momentum']['mean'])} "
                f"([{_pct(dlo)}, {_pct(dhi)}]) |"
            )
    lines.extend([
        "",
        "## Readout",
        "",
        "The top-10 hit-rate diagnostic measures whether the model's ten highest-scored names "
        "are actually among that fold's ten best realized returns. Its confidence interval is "
        "bootstrapped over temporal blocks after averaging seeds; it is a predictive-ranking "
        "diagnostic, not a tradable-return result.",
        "",
        "The development search uses five related target variants, so its best row is expected "
        "to be optimistic. Evidence comes from whether that frozen choice transfers to validation "
        "and holdout, not from the selected development score. All calendar periods have prior "
        "research exposure; even a positive result needs a prospective locked evaluation.",
        "",
        "Generated by `make siamese-tail`; JSON includes per-seed returns and fold paths.",
    ])
    return "\n".join(lines) + "\n"


def _json_default(value):
    if isinstance(value, set):
        return sorted(value)
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(f"cannot serialize {type(value).__name__}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--confirm-only", action="store_true",
                        help="Reuse the prior development-selected target and rerun later folds")
    args = parser.parse_args()
    payload = run(confirm_only=args.confirm_only)
    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2, default=_json_default)
        handle.write("\n")
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown(payload))
    selected = payload["selection"]["selected_mode"]
    val = payload["locked_evaluation"]["splits"]["validation"]["costs"]["10_top10"]
    print(f"Siamese tail target: selected {selected}; validation top-10 Δ {val['mean']:+.2%}/month "
          f"({val['seeds_positive']}/{len(CONFIRM_SEEDS)} positive seeds)")
    print(f"Wrote {os.path.relpath(REPORT_MD, ROOT)}")


if __name__ == "__main__":
    main()
