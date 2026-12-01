"""Prospective, append-only ledger for the frozen Siamese top-decile signal."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

try:
    from formulas import log_returns
    from head_pit_eval import (
        forward_targets, load_dollar_volume, make_link_examples, make_snapshots,
        percentile, populate_snapshot_scores,
    )
    from panel import load_market_data
    from siamese_eval import FEATURES, WARMUP_FOLDS, feature_matrix
    from siamese_pairwise import PairwiseSiamese
    from siamese_top_tail_eval import (
        BATCH_SIZE, CONFIRM_SEEDS, ONLINE_EPOCHS, TOP_LABELS, TRAIN_PAIRS,
        WARMUP_EPOCHS, preference_pairs,
    )
except ImportError:
    from .formulas import log_returns
    from .head_pit_eval import (
        forward_targets, load_dollar_volume, make_link_examples, make_snapshots,
        percentile, populate_snapshot_scores,
    )
    from .panel import load_market_data
    from .siamese_eval import FEATURES, WARMUP_FOLDS, feature_matrix
    from .siamese_pairwise import PairwiseSiamese
    from .siamese_top_tail_eval import (
        BATCH_SIZE, CONFIRM_SEEDS, ONLINE_EPOCHS, TOP_LABELS, TRAIN_PAIRS,
        WARMUP_EPOCHS, preference_pairs,
    )

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
LEDGER_PATH = os.path.join(DEMO, "siamese_tail_forward_v2.json")
REPORT_PATH = os.path.join(DEMO, "siamese_tail_forward_v2.md")
PROTOCOL = "siamese-top-decile-forward-v2"
UNIVERSE_SIZE = 100
WINDOW = 126
HORIZON = 21
EVERY = 21
MIN_TRAIN = 12
TOP_N = 10
COSTS_BPS = (10, 25)
MAX_PANEL_AGE_DAYS = 0
MIN_SIGNALS_FOR_INFERENCE = 60
SCENARIOS = 20
MAX_LAG = 3
DECAY = 0.5
ALPHA = 0.65
TOP_K = 3
L2 = 1.0
MARGIN = 0.05
MIN_T = 2.5
LINK_MODEL = "logistic"


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_hash(value) -> str:
    return sha256_bytes(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=True).encode())


def source_hash() -> str:
    paths = (
        __file__,
        os.path.join(os.path.dirname(__file__), "siamese_pairwise.py"),
        os.path.join(os.path.dirname(__file__), "siamese_top_tail_eval.py"),
        os.path.join(os.path.dirname(__file__), "siamese_eval.py"),
        os.path.join(os.path.dirname(__file__), "head_pit_eval.py"),
        os.path.join(os.path.dirname(__file__), "panel.py"),
        os.path.join(os.path.dirname(__file__), "formulas.py"),
        os.path.join(os.path.dirname(__file__), "diffusion.py"),
        os.path.join(os.path.dirname(__file__), "future_link.py"),
        os.path.join(os.path.dirname(__file__), "head_ablation.py"),
        os.path.join(os.path.dirname(__file__), "pagerank.py"),
    )
    return canonical_hash({os.path.basename(path): sha256_file(path) for path in paths})


def protocol_config() -> dict:
    return {
        "protocol": PROTOCOL,
        "features": list(FEATURES),
        "target": "next-fold top-10 return decile vs all other names",
        "shared_encoder": {"input": len(FEATURES), "embedding": 12, "activation": "tanh"},
        "antisymmetric_comparator": {"input": "[difference, abs(difference), product]", "hidden": 16, "activation": "tanh"},
        "optimizer": {"name": "Adam", "learning_rate": 0.002, "weight_decay": 0.001},
        "training": {
            "warmup_folds": WARMUP_FOLDS, "warmup_epochs": WARMUP_EPOCHS,
            "online_epochs": ONLINE_EPOCHS, "pairs_per_epoch": TRAIN_PAIRS,
            "batch_size": BATCH_SIZE,
        },
        "ensemble_seeds": list(CONFIRM_SEEDS),
        "selection": {"top_n": TOP_N, "portfolio": "equal-weight long-only", "costs_bps": list(COSTS_BPS)},
        "label": {"horizon_sessions": HORIZON, "non_overlapping": True},
        "point_in_time_features": {
            "universe_size": UNIVERSE_SIZE, "window": WINDOW, "every": EVERY,
            "min_train": MIN_TRAIN, "link_model": LINK_MODEL, "top_k": TOP_K,
            "margin": MARGIN, "min_t": MIN_T, "max_lag": MAX_LAG,
            "scenarios": SCENARIOS, "decay": DECAY, "alpha": ALPHA, "l2": L2,
        },
        "code_sha256": source_hash(),
    }


def pair_borda(model: PairwiseSiamese, features: np.ndarray) -> np.ndarray:
    left, right = np.triu_indices(len(features), k=1)
    logits = model.predict_pairs(features[left], features[right])
    probability = 1.0 / (1.0 + np.exp(-np.clip(logits, -40.0, 40.0)))
    wins = np.zeros(len(features), dtype=float)
    np.add.at(wins, left, probability)
    np.add.at(wins, right, 1.0 - probability)
    return wins / max(1, len(features) - 1)


def train_ensemble(training_folds: list[dict]) -> tuple[list[PairwiseSiamese], str]:
    if len(training_folds) <= WARMUP_FOLDS:
        raise SystemExit(f"Need more than {WARMUP_FOLDS} fully matured training folds")
    models = []
    for seed in CONFIRM_SEEDS:
        model = PairwiseSiamese(len(FEATURES), embedding=12, hidden=16,
                                seed=seed, learning_rate=0.002, weight_decay=0.001)
        for index, fold in enumerate(training_folds):
            x = feature_matrix(fold)
            y = np.asarray(fold["forward_return"], dtype=float)
            winners, losers = preference_pairs(y, "top10_vs_rest")
            model.fit_pairs(
                x, winners, losers, seed=seed + index,
                epochs=WARMUP_EPOCHS if index < WARMUP_FOLDS else ONLINE_EPOCHS,
                pairs_per_epoch=TRAIN_PAIRS, batch_size=BATCH_SIZE,
            )
        models.append(model)
    return models, canonical_hash(training_folds)


def basket_turnover(current: list[str], previous: list[str] | None) -> float:
    if previous is None:
        return 1.0
    return 2.0 * (1.0 - len(set(current) & set(previous)) / len(current))


def settle_pending(ledger: dict, total_returns: pd.DataFrame) -> int:
    settled = 0
    for prediction in ledger["predictions"]:
        if prediction.get("settlement") is not None:
            continue
        stamp = pd.Timestamp(prediction["signal_date"])
        position = total_returns.index.get_indexer([stamp])[0]
        if position < 0:
            raise RuntimeError(f"Signal date {stamp.date()} missing from refreshed return panel")
        target = forward_targets(total_returns, prediction["names"], position, HORIZON)
        if target is None:
            continue
        name_index = {name: i for i, name in enumerate(prediction["names"])}
        realized = np.asarray(target["return"], dtype=float)
        actual_top_indices = np.argsort(-realized, kind="stable")[:TOP_LABELS]
        actual_top = {prediction["names"][i] for i in actual_top_indices}
        hit_rates, gross_returns, net_returns = {}, {}, {}
        for key, basket_key in (("siamese", "siamese_top10"), ("momentum", "momentum_top10")):
            held = prediction["top_names"][basket_key]
            hit_rates[key] = len(actual_top & set(held)) / TOP_LABELS
            gross_returns[key] = float(np.mean([realized[name_index[name]] for name in held]))
            net_returns[key] = {
                str(cost): gross_returns[key] - prediction["turnover"][key] * cost / 10000.0
                for cost in COSTS_BPS
            }
        end_position = position + HORIZON
        ledger_prediction = {
            "end_date": total_returns.index[end_position].date().isoformat(),
            "realized_top10": [prediction["names"][i] for i in actual_top_indices],
            "top10_hit_rate": hit_rates,
            "gross_return": gross_returns,
            "net_return": net_returns,
            "settled_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        prediction["settlement"] = ledger_prediction
        settled += 1
    return settled


def _rank_map(names: list[str], values: np.ndarray) -> dict[str, float]:
    return {name: float(values[index]) for index, name in enumerate(names)}


def _score_latest(prices, membership, logret, total_returns, dollar_volume):
    graph_args = {"max_lag": MAX_LAG, "top_k": TOP_K, "margin": MARGIN,
                  "min_t": MIN_T, "top_n": 20}
    snapshots = make_snapshots(
        prices, logret, membership, dollar_volume,
        universe_size=UNIVERSE_SIZE, window=WINDOW, horizon=HORIZON,
        every=EVERY, graph_args=graph_args, include_latest=True,
    )
    if not snapshots:
        raise SystemExit("No eligible point-in-time snapshots in refreshed market panel")
    examples = make_link_examples(snapshots)
    index = len(snapshots) - 1
    if index < MIN_TRAIN:
        raise SystemExit(f"Need at least {MIN_TRAIN} completed graph transitions")
    latest = snapshots[index]
    position = int(latest["position"])
    names = latest["names"]
    window_returns = logret.iloc[position - WINDOW + 1:position + 1].reindex(columns=names)
    raw = populate_snapshot_scores(
        latest, snapshots, examples, index, window_returns,
        horizon=HORIZON, scenarios=SCENARIOS, max_lag=MAX_LAG,
        decay=DECAY, alpha=ALPHA, top_k=TOP_K, l2=L2, every=EVERY,
        include_future_link=True, sandbox=True, link_model=LINK_MODEL,
    )
    scores = {key: percentile(raw[key]) for key in FEATURES}
    newest = {
        "date": latest["date"].date().isoformat(),
        "names": list(names),
        "scores": {key: values.tolist() for key, values in scores.items()},
    }

    # Build training rows from this refreshed PIT panel, retaining only labels
    # whose full 21-session outcome has matured by the signal date.
    training_folds = []
    for row_index, snapshot in enumerate(snapshots[:index]):
        if row_index < MIN_TRAIN:
            continue
        row_position = int(snapshot["position"])
        target = forward_targets(total_returns, snapshot["names"], row_position, HORIZON)
        if target is None or row_position + HORIZON > position:
            continue
        row_names = list(snapshot["names"])
        row_window = logret.iloc[row_position - WINDOW + 1:row_position + 1].reindex(columns=row_names)
        row_raw = populate_snapshot_scores(
            snapshot, snapshots, examples, row_index, row_window,
            horizon=HORIZON, scenarios=SCENARIOS, max_lag=MAX_LAG,
            decay=DECAY, alpha=ALPHA, top_k=TOP_K, l2=L2, every=EVERY,
            include_future_link=True, sandbox=True, link_model=LINK_MODEL,
        )
        training_folds.append({
            "date": snapshot["date"].date().isoformat(),
            "names": row_names,
            "scores": {key: percentile(row_raw[key]).tolist() for key in FEATURES},
            "forward_return": np.asarray(target["return"], dtype=float).tolist(),
        })
    if training_folds and training_folds[-1]["date"] >= newest["date"]:
        raise RuntimeError("training labels overlap the signal date")
    return newest, training_folds


def _prefix_hash(folds: list[dict], through: str) -> str:
    prefix = [fold for fold in folds if fold["date"] <= through]
    if not prefix or prefix[-1]["date"] != through:
        raise SystemExit("Previously locked training cutoff is absent from refreshed PIT history")
    return canonical_hash(prefix)


def settle_and_append(latest: dict, training_folds: list[dict], models: list[PairwiseSiamese],
                      total_returns: pd.DataFrame, config: dict) -> tuple[dict, str, int]:
    config_hash = canonical_hash(config)
    if os.path.exists(LEDGER_PATH):
        with open(LEDGER_PATH) as handle:
            ledger = json.load(handle)
        if ledger.get("protocol") != PROTOCOL or ledger.get("config_sha256") != config_hash:
            raise SystemExit("Siamese forward ledger is locked to another config/code hash; start a new protocol, do not overwrite it")
        cutoff = ledger.get("initial_training_through")
        if _prefix_hash(training_folds, cutoff) != ledger.get("initial_training_prefix_sha256"):
            raise SystemExit("Previously locked training history changed; preserve this ledger and investigate before starting a new protocol")
    else:
        cutoff = training_folds[-1]["date"]
        ledger = {
            "protocol": PROTOCOL,
            "config": config,
            "config_sha256": config_hash,
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "initial_training_through": cutoff,
            "initial_training_data_sha256": canonical_hash(training_folds),
            "initial_training_prefix_sha256": _prefix_hash(training_folds, cutoff),
            "predictions": [],
        }

    settled_count = settle_pending(ledger, total_returns)
    signal_date = latest["date"]
    if any(item["signal_date"] == signal_date for item in ledger["predictions"]):
        message = f"Signal {signal_date} is already recorded; no duplicate added."
        return ledger, message, settled_count
    if any(item.get("settlement") is None for item in ledger["predictions"]):
        message = "A prior signal is still pending its 21-session outcome; no overlapping signal added."
        return ledger, message, settled_count
    if ledger["predictions"]:
        prior = pd.Timestamp(ledger["predictions"][-1]["signal_date"])
        positions = total_returns.index.get_indexer([prior, pd.Timestamp(signal_date)])
        if np.any(positions < 0) or positions[1] - positions[0] < HORIZON:
            message = "Fewer than 21 new sessions since the prior signal; no signal added."
            return ledger, message, settled_count

    x = feature_matrix(latest)
    ensemble_scores = np.mean([pair_borda(model, x) for model in models], axis=0)
    names = latest["names"]
    name_order = np.argsort(-ensemble_scores, kind="stable")
    momentum_values = np.asarray(latest["scores"]["momentum_126_skip21"], dtype=float)
    momentum_order = np.argsort(-momentum_values, kind="stable")
    chosen = {
        "siamese_top10": [names[i] for i in name_order[:TOP_N]],
        "momentum_top10": [names[i] for i in momentum_order[:TOP_N]],
    }
    previous = ledger["predictions"][-1] if ledger["predictions"] else None
    turnover = {
        "siamese": basket_turnover(chosen["siamese_top10"], previous["top_names"]["siamese_top10"] if previous else None),
        "momentum": basket_turnover(chosen["momentum_top10"], previous["top_names"]["momentum_top10"] if previous else None),
    }
    ledger["predictions"].append({
        "signal_date": signal_date,
        "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "training_through": training_folds[-1]["date"],
        "training_folds": len(training_folds),
        "training_data_sha256": canonical_hash(training_folds),
        "names": names,
        "feature_scores": {key: _rank_map(names, np.asarray(values, dtype=float))
                           for key, values in latest["scores"].items()},
        "ensemble_score": _rank_map(names, ensemble_scores),
        "top_names": chosen,
        "turnover": turnover,
        "settlement": None,
    })
    message = f"Locked prospective top-decile Siamese signal for {signal_date}."
    return ledger, message, settled_count


def report_markdown(ledger: dict) -> str:
    settled = [row for row in ledger["predictions"] if row.get("settlement") is not None]
    lines = [
        "# Siamese top-decile prospective test",
        "",
        f"Protocol `{ledger['protocol']}`; config SHA-256 `{ledger['config_sha256']}`.",
        f"Signals: {len(ledger['predictions'])}; settled: {len(settled)}; pending: {len(ledger['predictions']) - len(settled)}.",
        f"Frozen first training cutoff: {ledger['initial_training_through']}.",
        "",
        "This append-only test compares the frozen 10-seed top-decile Siamese ensemble with "
        "same-date 10-stock momentum. Predictions are locked before the next 21-session return "
        "window is settled. At least 60 non-overlapping settled signals are required for inference.",
        "",
        "| Signal date | Training through | Status | Siamese / momentum top-10 hit | Net return @10 bps (Siamese / momentum) |",
        "|---|---|---|---:|---:|",
    ]
    for row in ledger["predictions"]:
        settlement = row.get("settlement")
        if settlement is None:
            lines.append(f"| {row['signal_date']} | {row['training_through']} | Pending | — | — |")
        else:
            lines.append(
                f"| {row['signal_date']} | {row['training_through']} | Settled | "
                f"{settlement['top10_hit_rate']['siamese']:.2f} / {settlement['top10_hit_rate']['momentum']:.2f} | "
                f"{settlement['net_return']['siamese']['10']:+.2%} / "
                f"{settlement['net_return']['momentum']['10']:+.2%} |"
            )
    lines.extend(["", "## Paired confirmatory readout", ""])
    if len(settled) < MIN_SIGNALS_FOR_INFERENCE:
        lines.append(
            f"Inference withheld: {len(settled)}/{MIN_SIGNALS_FOR_INFERENCE} required non-overlapping signals have settled."
        )
    else:
        for cost in COSTS_BPS:
            return_delta = [
                row["settlement"]["net_return"]["siamese"][str(cost)]
                - row["settlement"]["net_return"]["momentum"][str(cost)]
                for row in settled
            ]
            hit_delta = [
                row["settlement"]["top10_hit_rate"]["siamese"]
                - row["settlement"]["top10_hit_rate"]["momentum"]
                for row in settled
            ]
            r = block_summary(return_delta, seed=120001 + cost, block=6)
            h = block_summary(hit_delta, seed=121001 + cost, block=6)
            lines.append(
                f"- {cost} bps: paired monthly net-return difference {r['mean']:+.2%} "
                f"(95% CI {r['ci95'][0]:+.2%} to {r['ci95'][1]:+.2%}); "
                f"top-10 hit-rate difference {h['mean']:+.3f} "
                f"(95% CI {h['ci95'][0]:+.3f} to {h['ci95'][1]:+.3f})."
            )
    lines.extend([
        "",
        "No model, target, seed set, cost, or portfolio size may be changed after the first signal. "
        "A change requires a new protocol and separate ledger. Market-impact, shorting, and tax "
        "costs are excluded; this is a research test, not an investment recommendation.",
        "",
        "Refresh price/panel data before every run. The runner refuses stale panels, changed code/config, "
        "changed locked training history, and overlapping pending labels.",
    ])
    return "\n".join(lines) + "\n"


def main() -> None:
    market = load_market_data(include_outcomes=True)
    prices = market["prices"].sort_index()
    prices.index = pd.to_datetime(prices.index)
    latest_date = prices.index[-1].normalize()
    age_days = (pd.Timestamp.now().normalize() - latest_date).days
    if age_days > MAX_PANEL_AGE_DAYS:
        raise SystemExit(
            f"Latest market panel date {latest_date.date()} is {age_days} days old; "
            "the v2 prospective protocol requires a same-day post-close panel so the signal "
            "is locked before its outcome window starts. Refresh prices/panel and rerun. No ledger was written."
        )

    membership = market["members_all"].reindex(index=prices.index).fillna(False).astype(bool)
    logret = pd.DataFrame({name: log_returns(prices[name]) for name in prices.columns}, index=prices.index)
    total_returns = market["total_loss_returns"].reindex(index=prices.index)
    dollar_volume = load_dollar_volume(prices)
    latest, training_folds = _score_latest(prices, membership, logret, total_returns, dollar_volume)
    models, _ = train_ensemble(training_folds)
    config = protocol_config()
    ledger, message, settled_count = settle_and_append(latest, training_folds, models, total_returns, config)
    os.makedirs(DEMO, exist_ok=True)
    with open(LEDGER_PATH, "w") as handle:
        json.dump(ledger, handle, indent=2)
        handle.write("\n")
    with open(REPORT_PATH, "w") as handle:
        handle.write(report_markdown(ledger))
    print(message)
    print(f"Newly settled: {settled_count}; total signals: {len(ledger['predictions'])}")
    print(f"Wrote {LEDGER_PATH}\nWrote {REPORT_PATH}")


if __name__ == "__main__":
    main()
