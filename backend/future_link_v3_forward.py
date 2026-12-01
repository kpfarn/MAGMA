"""Prospective, frozen-model comparison of the v3 baseline and graph stack.

The first run locks model artifacts and a point-in-time signal. Later runs settle
that signal after 21 sessions and record another only after the prior horizon is
complete. The panel must be refreshed before each run; no historical holdout is
relabelled as prospective data.
"""

from __future__ import annotations

import hashlib
import json
import os
import pickle
from datetime import datetime, timezone

import numpy as np
import pandas as pd

try:  # flat imports when run from backend/
    import future_link_v2 as v3
    from formulas import log_returns
    from head_pit_eval import (
        block_bootstrap_mean,
        forward_targets,
        leg_turnover,
        load_dollar_volume,
        make_link_examples,
        make_snapshots,
    )
    from panel import load_market_data
except ImportError:  # package import
    from . import future_link_v2 as v3
    from .formulas import log_returns
    from .head_pit_eval import (
        block_bootstrap_mean,
        forward_targets,
        leg_turnover,
        load_dollar_volume,
        make_link_examples,
        make_snapshots,
    )
    from .panel import load_market_data


ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
CACHE = os.path.join(DEMO, "future_link_v2_cache.pkl")
LEDGER = os.path.join(DEMO, "future_link_v3_forward.json")
REPORT = os.path.join(DEMO, "future_link_v3_forward.md")
PROTOCOL = "future-link-v3-forward-baseline-control-v1"
UNIVERSE_SIZE = 100
WINDOW = 126
HORIZON = 21
EVERY = 21
TOP = 20
TOP_K = 3
MIN_T = 2.5
MARGIN = 0.05
MAX_LAG = 3
RIDGE_ALPHA = 10.0
COSTS_BPS = (10, 25)
MIN_SIGNALS_FOR_INFERENCE = 60
MODEL_KEYS = ("baseline_only", "baseline_plus_graph")


def sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def json_model(value):
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, dict):
        return {key: json_model(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_model(item) for item in value]
    if isinstance(value, np.generic):
        return value.item()
    return value


def decode_model(value):
    """Restore arrays in the persisted ridge model artifacts."""
    if isinstance(value, dict):
        return {key: decode_model(item) for key, item in value.items()}
    if isinstance(value, list):
        return np.asarray(value, dtype=float)
    return value


def current_config(cache_sha256: str, train_through: str) -> dict:
    return {
        "protocol": PROTOCOL,
        "cache_sha256": cache_sha256,
        "train_through": train_through,
        "universe_size": UNIVERSE_SIZE,
        "window": WINDOW,
        "horizon": HORIZON,
        "rebalance_every": EVERY,
        "top_n": TOP,
        "top_k": TOP_K,
        "min_t": MIN_T,
        "margin": MARGIN,
        "max_lag": MAX_LAG,
        "edge_model": "ridge",
        "edge_ridge_alpha": RIDGE_ALPHA,
        "return_model": "ridge_residual_stack",
        "return_ridge_alpha": RIDGE_ALPHA,
        "costs_bps": list(COSTS_BPS),
    }


def config_hash(config: dict) -> str:
    serialized = json.dumps(config, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode()).hexdigest()


def top_names(scores: np.ndarray, names: list[str]) -> list[str]:
    order = np.argsort(-np.asarray(scores), kind="stable")[:TOP]
    return [names[index] for index in order]


def settle_predictions(ledger: dict, total_returns: pd.DataFrame) -> int:
    settled_count = 0
    for prediction in ledger["predictions"]:
        if prediction.get("settlement") is not None:
            continue
        stamp = pd.Timestamp(prediction["signal_date"])
        position = total_returns.index.get_indexer([stamp])[0]
        if position < 0:
            raise RuntimeError(f"Signal date {stamp.date()} is missing from the refreshed panel")
        targets = forward_targets(total_returns, prediction["names"], position, HORIZON)
        if targets is None:
            continue
        name_index = {name: index for index, name in enumerate(prediction["names"])}
        gross = {}
        net = {}
        for model in MODEL_KEYS:
            held = prediction["top_names"][model]
            gross_return = float(np.mean([targets["return"][name_index[name]] for name in held]))
            gross[model] = gross_return
            net[model] = {
                str(bps): gross_return - prediction["turnover"][model] * bps / 10000.0
                for bps in COSTS_BPS
            }
        prediction["settlement"] = {
            "end_date": total_returns.index[position + HORIZON].date().isoformat(),
            "gross_return": gross,
            "net_return": net,
            "settled_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        settled_count += 1
    return settled_count


def report_markdown(ledger: dict) -> str:
    settled = [row for row in ledger["predictions"] if row.get("settlement") is not None]
    pending = len(ledger["predictions"]) - len(settled)
    lines = [
        "# Future-link v3 prospective: baseline-only vs graph stack",
        "",
        f"Protocol `{ledger['protocol']}`; config SHA-256 `{ledger['config_sha256']}`.",
        f"Frozen training cache through {ledger['config']['train_through']}.",
        f"Signals: {len(ledger['predictions'])}; settled: {len(settled)}; pending: {pending}.",
        "",
        "Both models use the same frozen training data, point-in-time universe, "
        "top-20 long-only construction, and turnover-based costs. The baseline-only "
        "model is the graph stack with its graph residual omitted.",
        "",
        "| Model | Net mean @10 bps | Net mean @25 bps |",
        "|---|---:|---:|",
    ]
    for model in MODEL_KEYS:
        values = {
            str(bps): [row["settlement"]["net_return"][model][str(bps)] for row in settled]
            for bps in COSTS_BPS
        }
        means = [float(np.mean(values[str(bps)])) if settled else None for bps in COSTS_BPS]
        lines.append(
            f"| {model} | {means[0]:+.2%}/signal | {means[1]:+.2%}/signal |"
            if settled else f"| {model} | pending | pending |"
        )

    differences = {
        str(bps): [
            row["settlement"]["net_return"]["baseline_plus_graph"][str(bps)]
            - row["settlement"]["net_return"]["baseline_only"][str(bps)]
            for row in settled
        ]
        for bps in COSTS_BPS
    }
    lines.extend([
        "",
        "## Paired graph increment",
        "",
        "Difference is baseline + graph minus baseline-only on the same signal dates. "
        "Inference is withheld until at least 60 non-overlapping settled signals.",
        "",
        "| Cost | Signals | Mean difference | 95% block-bootstrap CI | p (positive) |",
        "|---:|---:|---:|---:|---:|",
    ])
    for offset, bps in enumerate(COSTS_BPS):
        values = differences[str(bps)]
        if values:
            stats = block_bootstrap_mean(values, seed=4700 + offset, block=12)
            ci = stats["ci95"]
            pvalue = f"{stats['p_positive']:.3f}" if len(values) >= MIN_SIGNALS_FOR_INFERENCE else "withheld"
            lines.append(
                f"| {bps} bps | {len(values)} | {stats['mean']:+.2%} | "
                f"[{ci[0]:+.2%}, {ci[1]:+.2%}] | {pvalue} |"
            )
        else:
            lines.append(f"| {bps} bps | 0 | pending | pending | withheld |")
    lines.extend([
        "",
        "This ledger is prospective and append-only. A signal is recorded only after "
        "the prior 21-session outcome is complete; the model artifacts and training "
        "cache hash are locked at the first signal. Fewer than 60 signals are "
        "descriptive only.",
        "",
        "| Signal date | Baseline-only top 20 | Baseline + graph top 20 | Status |",
        "|---|---|---|---|",
    ])
    for row in ledger["predictions"]:
        status = "settled" if row.get("settlement") is not None else "pending"
        lines.append(
            f"| {row['signal_date']} | {', '.join(row['top_names']['baseline_only'])} | "
            f"{', '.join(row['top_names']['baseline_plus_graph'])} | {status} |"
        )
    return "\n".join(lines) + "\n"


def write_ledger(ledger: dict) -> None:
    os.makedirs(DEMO, exist_ok=True)
    with open(LEDGER, "w") as handle:
        json.dump(ledger, handle, indent=2)
    with open(REPORT, "w") as handle:
        handle.write(report_markdown(ledger))


def main() -> None:
    if not os.path.exists(CACHE):
        raise SystemExit(f"Missing training cache {CACHE}; run `make future-link-v3` first.")
    cache_sha = sha256_file(CACHE)
    with open(CACHE, "rb") as handle:
        rows = pickle.load(handle)
    if not rows:
        raise SystemExit("The training cache is empty")

    market = load_market_data(include_outcomes=True)
    prices = market["prices"].sort_index()
    prices.index = pd.to_datetime(prices.index)
    latest = prices.index[-1].normalize()
    age_days = (pd.Timestamp.now().normalize() - latest).days
    if age_days > 7:
        raise SystemExit(
            f"Latest panel date is {latest.date()} ({age_days} days stale); refresh prices and panel before recording a prospective signal."
        )
    membership = market["members_all"].reindex(index=prices.index).fillna(False).astype(bool)
    logret = pd.DataFrame(
        {name: log_returns(prices[name]) for name in prices.columns}, index=prices.index
    )
    total_returns = market["total_loss_returns"].reindex(index=prices.index)
    dollar_volume = load_dollar_volume(prices)
    graph_args = {
        "max_lag": MAX_LAG, "top_k": TOP_K, "margin": MARGIN,
        "min_t": MIN_T, "top_n": TOP,
    }
    snapshots = make_snapshots(
        prices, logret, membership, dollar_volume,
        universe_size=UNIVERSE_SIZE, window=WINDOW, horizon=HORIZON,
        every=EVERY, graph_args=graph_args, include_latest=True,
    )
    if not snapshots or snapshots[-1]["date"].normalize() != latest:
        raise SystemExit("Could not construct the latest point-in-time graph")
    index = len(snapshots) - 1
    if index < 12:
        raise SystemExit("Insufficient completed graph transitions")
    examples = make_link_examples(snapshots)
    snapshot = snapshots[-1]
    signal_date = latest.date().isoformat()

    training_rows = [row for row in rows if row["date"] < signal_date]
    if len(training_rows) < 30:
        raise SystemExit("Need at least 30 completed return folds in the training cache")
    train_through = training_rows[-1]["date"]
    if signal_date <= train_through:
        raise SystemExit(
            f"Latest signal date {signal_date} is not after the frozen training cutoff {train_through}"
        )
    config = current_config(cache_sha, train_through)
    digest = config_hash(config)

    if os.path.exists(LEDGER):
        with open(LEDGER) as handle:
            ledger = json.load(handle)
        if ledger.get("protocol") != PROTOCOL or ledger.get("config_sha256") != digest:
            raise SystemExit(
                "The prospective ledger is locked to another cache/config. Preserve it and start a new protocol/version."
            )
        edge_models = decode_model(ledger["models"]["edge"])
        stack_model = decode_model(ledger["models"]["return_stack"])
    else:
        edge_train = [item for item in examples[:index] if item["sessions"] == EVERY]
        if not edge_train:
            raise SystemExit("No completed 21-session transitions are available for the edge model")
        retention, formation = v3.train_edge_models(edge_train, "ridge", RIDGE_ALPHA)
        edge_models = {"retention": retention, "formation": formation}
        stack_model = v3.fit_residual_stack(
            [row["features"] for row in training_rows],
            [row["forward"] for row in training_rows],
            alpha=RIDGE_ALPHA,
        )
        ledger = {
            "protocol": PROTOCOL,
            "config": config,
            "config_sha256": digest,
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "models": {
                "edge": json_model(edge_models),
                "return_stack": json_model(stack_model),
            },
            "predictions": [],
        }

    settled_count = settle_predictions(ledger, total_returns)
    existing = next((row for row in ledger["predictions"] if row["signal_date"] == signal_date), None)
    message = f"Signal {signal_date} is already locked; no duplicate added." if existing else ""
    if not existing and any(row.get("settlement") is None for row in ledger["predictions"]):
        message = "A prior signal is pending its full 21-session outcome; no overlapping signal added."
    if not existing and not message and ledger["predictions"]:
        previous_date = pd.Timestamp(ledger["predictions"][-1]["signal_date"])
        previous_position = logret.index.get_indexer([previous_date])[0]
        latest_position = len(logret.index) - 1
        if previous_position < 0 or latest_position - previous_position < HORIZON:
            message = "Fewer than 21 new sessions since the last signal; no signal added."

    if not existing and not message:
        prediction, _ = v3.weighted_adjacency(
            snapshot, edge_models["retention"], edge_models["formation"], "ridge", TOP_K
        )
        position = snapshot["position"]
        window_returns = logret.iloc[position - WINDOW + 1 : position + 1].reindex(columns=snapshot["names"])
        features = v3.direct_features(snapshot, window_returns, prediction, TOP_K)
        scores = {
            "baseline_only": v3.predict_baseline_only(stack_model, features),
            "baseline_plus_graph": v3.predict_residual_stack(stack_model, features),
        }
        top = {model: top_names(scores[model], snapshot["names"]) for model in MODEL_KEYS}
        turnover = {}
        for model in MODEL_KEYS:
            current_weights = {name: 1.0 / TOP for name in top[model]}
            if ledger["predictions"]:
                old_names = ledger["predictions"][-1]["top_names"][model]
                previous_weights = {name: 1.0 / TOP for name in old_names}
                turnover[model] = leg_turnover(current_weights, previous_weights)
            else:
                turnover[model] = 1.0
        ledger["predictions"].append({
            "signal_date": signal_date,
            "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "names": list(snapshot["names"]),
            "scores": {
                model: {name: float(scores[model][i]) for i, name in enumerate(snapshot["names"])}
                for model in MODEL_KEYS
            },
            "top_names": top,
            "turnover": turnover,
            "settlement": None,
        })
        message = f"Locked prospective matched-control signal for {signal_date}."

    write_ledger(ledger)
    print(message)
    print(f"Newly settled signals: {settled_count}; total settled: {sum(row.get('settlement') is not None for row in ledger['predictions'])}")
    print(f"Wrote {LEDGER}\nWrote {REPORT}")


if __name__ == "__main__":
    main()
