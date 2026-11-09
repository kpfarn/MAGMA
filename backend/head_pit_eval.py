"""Point-in-time evaluation of the return and risk roles of the three graph heads.

At every 21-trading-day anchor this script selects the most liquid eligible
then-current S&P constituents from a trailing adjusted-close × reported-volume
proxy. Graphs and scores use only trailing observations. Link-prediction
training uses only completed historical graph transitions. Returns, realized
volatility, drawdown, and downside labels are measured over the following 21
sessions.

The report is built around the investable long-only question: equal-weight top
20, with CAGR, volatility, Sharpe, max drawdown, excess over the same-date
equal-weight universe, one-sided t-tests, bootstrap intervals, and costs. The
long-short spread is retained as a ranking diagnostic. Future link is scored
three ways (Δ PageRank, expected PageRank, and a blend) so turnover and cost
differences are visible. A cross-cohort table compares the 100-name,
100-name-with-buffer, and 200-name runs when their reports exist.

Writes data/demo/head_pit_eval.{json,md,csv}, .local/heads_pit_equity.png, and
.local/heads_resilience_future_link.png. This is a research screen, not a blind holdout:
earlier head reports used some of these calendar dates, and cached
membership/price provenance has limits.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats as scipy_stats

try:  # flat imports when run from backend/
    from diffusion import diffuse_scenarios, select_shock_scenarios, summarize_distribution
    from future_link import (
        fit_link_model,
        fit_logistic,
        pair_features,
        predict_proba,
        rankdata,
        select_future_graph,
    )
    from head_ablation import resilience_scores
    from panel import PANEL, load_market_data
    from formulas import log_returns, pagerank
    from pagerank import build_graph
except ImportError:  # package import
    from .diffusion import diffuse_scenarios, select_shock_scenarios, summarize_distribution
    from .future_link import (
        fit_link_model,
        fit_logistic,
        pair_features,
        predict_proba,
        rankdata,
        select_future_graph,
    )
    from .head_ablation import resilience_scores
    from .panel import PANEL, load_market_data
    from .formulas import log_returns, pagerank
    from .pagerank import build_graph

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
RAW = os.path.join(ROOT, "data", "raw")
REPORT_STEM = os.path.join(ROOT, "data", "demo", "head_pit_eval")
FORWARD_PATH = os.path.join(ROOT, "data", "demo", "head_pit_forward_v4.json")
LOCAL = os.path.join(ROOT, ".local")
SHOWCASE_CHART_NAME = "heads_resilience_future_link.png"
HEADS = ("resilience", "future_link", "diffusion")
FUTURE_LINK_VARIANTS = ("future_link", "future_link_expected", "future_link_blend")
BASELINES = ("momentum_126_skip21", "low_volatility", "low_downside_frequency")
FORWARD_MODEL_KEYS = HEADS + BASELINES
MODEL_KEYS = (
    "future_link",
    "future_link_expected",
    "future_link_blend",
    "resilience",
    "diffusion",
    "pagerank",
    "future_link_diffusion",
    "future_link_resilience",
    "all_equal",
    "method_map",
    "momentum_126_skip21",
    "low_volatility",
    "low_downside_frequency",
)
SANDBOX_MODEL_KEYS = (
    "future_link_momentum_resid",
    "future_link_expected_momentum_resid",
)
SANDBOX_LABELS = {
    "future_link_momentum_resid": "Future link (Δ) − momentum",
    "future_link_expected_momentum_resid": "Future link (expected) − momentum",
}
MODEL_LABELS = {
    "future_link": "Future link (Δ PageRank)",
    "future_link_expected": "Future link (expected PR)",
    "future_link_blend": "Future link (Δ + expected)",
    "resilience": "Resilience",
    "diffusion": "Diffusion",
    "pagerank": "Current PageRank",
    "future_link_diffusion": "Future link + Diffusion",
    "future_link_resilience": "Future link + Resilience",
    "all_equal": "All three (equal)",
    "method_map": "All three (0.5/0.3/0.2)",
    "momentum_126_skip21": "Momentum (126d, skip 21d)",
    "low_volatility": "Low volatility",
    "low_downside_frequency": "Low downside frequency",
}
FORWARD_PROTOCOL = "three-head-forward-v4"
FORWARD_COSTS_BPS = (10, 25)
MIN_FORWARD_SIGNALS = 60
FORWARD_DEFAULTS = {
    "universe_size": 100, "window": 126, "horizon": 21, "every": 21,
    "min_train": 12, "top": 20, "min_t": 2.5, "top_k": 3,
    "margin": 0.05, "max_lag": 3, "scenarios": 20,
    "decay": 0.5, "alpha": 0.65, "l2": 1.0,
}


def load_dollar_volume(prices: pd.DataFrame) -> pd.DataFrame:
    """Build canonical price x volume histories without using future rows."""
    master_path = os.path.join(PANEL, "asset_master.csv")
    master = pd.read_csv(master_path) if os.path.exists(master_path) else pd.DataFrame()
    source_by_asset = dict(zip(master.get("asset_id", []), master.get("source_symbol", [])))
    series_by_asset: dict[str, pd.Series] = {}
    for asset in prices.columns:
        symbol = source_by_asset.get(asset)
        path = os.path.join(RAW, f"{symbol}.csv") if isinstance(symbol, str) and symbol else ""
        if not path or not os.path.exists(path):
            continue
        try:
            frame = pd.read_csv(path, index_col=0, skiprows=[1, 2], parse_dates=True)
            if not {"Close", "Volume"}.issubset(frame.columns):
                continue
            volume = pd.to_numeric(frame["Volume"], errors="coerce")
            close = pd.to_numeric(frame["Close"], errors="coerce")
            volume.index = pd.to_datetime(volume.index)
            close.index = pd.to_datetime(close.index)
            volume = volume[~volume.index.duplicated(keep="last")].sort_index()
            close = close[~close.index.duplicated(keep="last")].sort_index()
            raw_dollar_volume = close * volume
            series_by_asset[asset] = raw_dollar_volume.reindex(prices.index)
        except (OSError, ValueError, KeyError, pd.errors.ParserError):
            continue
    return pd.DataFrame(series_by_asset, index=prices.index).reindex(columns=prices.columns, fill_value=np.nan).astype(float)


def node_feature_matrix(panel: pd.DataFrame, horizon: int) -> np.ndarray:
    """Cross-sectionally standardized firm-state features for link prediction.

    Momentum excludes the most recent ``horizon`` sessions; volatility and
    downside frequency use the full trailing window; recent return is the last
    ``horizon`` sessions. These are the H3 characteristics added to the link
    formation model.
    """
    length = len(panel)
    momentum = panel.iloc[:-horizon].sum() if length > horizon else panel.sum()
    recent = panel.iloc[-horizon:].sum() if length >= horizon else panel.sum()
    volatility = panel.std()
    downside = (panel < 0).mean()
    values = np.column_stack([
        momentum.to_numpy(dtype=float),
        recent.to_numpy(dtype=float),
        -volatility.to_numpy(dtype=float),
        -downside.to_numpy(dtype=float),
    ])
    mean = np.nanmean(values, axis=0)
    scale = np.nanstd(values, axis=0)
    scale[~np.isfinite(scale) | (scale == 0)] = 1.0
    return np.nan_to_num((values - mean) / scale, nan=0.0, posinf=0.0, neginf=0.0)


def make_snapshots(
    prices: pd.DataFrame,
    logret: pd.DataFrame,
    membership: pd.DataFrame,
    dollar_volume: pd.DataFrame,
    *,
    universe_size: int,
    window: int,
    horizon: int,
    every: int,
    graph_args: dict,
    include_latest: bool = False,
) -> list[dict]:
    """Select and score the universe independently at each historical date."""
    snapshots = []
    last_start = len(logret) - horizon
    stop = len(logret) if include_latest else last_start
    positions = list(range(window - 1, stop, every))
    if include_latest and len(logret) >= window:
        latest_position = len(logret) - 1
        if not positions or positions[-1] != latest_position:
            positions.append(latest_position)
    for position in positions:
        date = logret.index[position]
        start = position - window + 1
        history = logret.iloc[start : position + 1]
        active = membership.loc[date].reindex(prices.columns).fillna(False).astype(bool)
        valid_history = history.notna().all(axis=0)
        dv = dollar_volume.iloc[start : position + 1].mean(axis=0)
        eligible = active & valid_history & dv.notna() & (dv > 0)
        candidates = dv[eligible].sort_values(ascending=False, kind="stable")
        names = candidates.head(universe_size).index.tolist()
        if len(names) < 2 * graph_args["top_n"]:
            continue
        panel = history[names]
        adjacency, graph_names = build_graph(panel, window=window, **{
            key: value for key, value in graph_args.items() if key != "top_n"
        })
        if graph_names != names:
            raise RuntimeError("Graph builder changed the point-in-time asset order")
        snapshots.append({
            "date": date,
            "position": position,
            "names": names,
            "adjacency": adjacency,
            "node_features": node_feature_matrix(panel, horizon),
            "mean_dollar_volume": float(candidates.loc[names].mean()),
            "n_pit_members": int(active.sum()),
            "n_eligible": int(eligible.sum()),
        })
    return snapshots


def align_adjacency(snapshot: dict, names: list[str]) -> np.ndarray:
    """Reindex one dated graph into another date's point-in-time asset order."""
    aligned = np.zeros((len(names), len(names)), dtype=float)
    target = {name: i for i, name in enumerate(names)}
    source_indices, target_indices = [], []
    for source_index, name in enumerate(snapshot["names"]):
        if name in target:
            source_indices.append(source_index)
            target_indices.append(target[name])
    if source_indices:
        aligned[np.ix_(target_indices, target_indices)] = snapshot["adjacency"][np.ix_(source_indices, source_indices)]
    return aligned


def make_link_examples(snapshots: list[dict]) -> list[dict]:
    """Form transition labels only for assets present in both PIT universes."""
    examples = []
    for index in range(len(snapshots) - 1):
        current, following = snapshots[index], snapshots[index + 1]
        names = current["names"]
        history = [
            align_adjacency(item, names) > 0
            for item in snapshots[max(0, index - 2) : index + 1]
        ]
        previous = align_adjacency(snapshots[index - 1], names) if index else None
        features = pair_features(
            current["adjacency"], history, previous, current.get("node_features")
        )
        current["pair_features"] = features
        next_adjacency = align_adjacency(following, names)
        common = np.asarray([name in set(following["names"]) for name in names])
        pair_mask = np.outer(common, common) & ~np.eye(len(names), dtype=bool)
        current_edge = (current["adjacency"] > 0)[pair_mask]
        next_edge = (next_adjacency > 0)[pair_mask]
        examples.append({
            "sessions": int(following["position"] - current["position"]),
            "features": features[pair_mask].astype(np.float32),
            "current_edge": current_edge,
            "next_edge": next_edge,
            "current_weight": current["adjacency"][pair_mask].astype(np.float32),
            "next_weight": next_adjacency[pair_mask].astype(np.float32),
            "retained_edges": int((current_edge & next_edge).sum()),
            "new_edges": int((~current_edge & next_edge).sum()),
        })
    # The final snapshot has no following transition but still needs pair
    # features when it is scored at the latest date.
    if snapshots:
        final = snapshots[-1]
        names = final["names"]
        history = [
            align_adjacency(item, names) > 0
            for item in snapshots[max(0, len(snapshots) - 3) :]
        ]
        previous = align_adjacency(snapshots[-2], names) if len(snapshots) > 1 else None
        final["pair_features"] = pair_features(
            final["adjacency"], history, previous, final.get("node_features")
        )
    return examples


def balanced_training(examples: list[dict], formation: bool, seed: int) -> tuple[np.ndarray, np.ndarray]:
    """Use a deterministic 10:1 sample, capped to keep rolling fits tractable."""
    rng = np.random.default_rng(seed)
    feature_parts, label_parts = [], []
    for example in examples:
        edge = example["current_edge"]
        label = example["next_edge"]
        mask = ~edge if formation else edge
        x, y = example["features"][mask], label[mask]
        positive, negative = np.flatnonzero(y), np.flatnonzero(~y)
        if len(positive) == 0 or len(negative) == 0:
            continue
        keep_negative = rng.choice(negative, min(len(negative), 10 * len(positive)), replace=False)
        selected = np.concatenate([positive, keep_negative])
        feature_parts.append(x[selected])
        label_parts.append(y[selected])
    if not feature_parts:
        return np.empty((0, 14), dtype=float), np.empty(0, dtype=bool)
    features = np.concatenate(feature_parts).astype(float)
    labels = np.concatenate(label_parts)
    positive, negative = np.flatnonzero(labels), np.flatnonzero(~labels)
    # The graph universe is reselected monthly, so accumulated pair examples
    # grow quickly. A deterministic cap limits each rolling logistic fit while
    # retaining positives and the class-balanced 10:1 negative ratio.
    positive = rng.choice(positive, min(len(positive), 2500), replace=False)
    negative = rng.choice(negative, min(len(negative), 10 * len(positive)), replace=False)
    selected = np.concatenate([positive, negative])
    return features[selected], labels[selected]


def future_link_scores_bundle(
    snapshots: list[dict],
    examples: list[dict],
    index: int,
    *,
    top_k: int,
    l2: float,
    every: int = 21,
    link_model: str = "logistic",
) -> dict[str, np.ndarray]:
    """Predict next-step graph topology and return Δ PageRank, expected-graph PR, and blend."""
    train = [item for item in examples[:index] if item["sessions"] == every]
    names = snapshots[index]["names"]
    current = snapshots[index]["adjacency"]
    offdiag = ~np.eye(len(names), dtype=bool)
    x_ret, y_ret = balanced_training(train, formation=False, seed=1000 + index)
    x_form, y_form = balanced_training(train, formation=True, seed=2000 + index)
    if not len(y_ret) or not len(y_form) or y_ret.all() or y_form.all():
        base_pr = pagerank(current)
        return {
            "future_link": base_pr,
            "future_link_expected": base_pr,
            "future_link_blend": percentile(base_pr),
        }
    retention_model = fit_link_model(x_ret, y_ret, l2, link_model)
    formation_model = fit_link_model(x_form, y_form, l2, link_model)
    if "pair_features" in snapshots[index]:
        features = snapshots[index]["pair_features"]
    else:
        feature_history = [
            align_adjacency(item, names) > 0
            for item in snapshots[max(0, index - 2) : index + 1]
        ]
        previous = align_adjacency(snapshots[index - 1], names) if index else None
        features = pair_features(
            current, feature_history, previous, snapshots[index].get("node_features")
        )
    current_mask = (current > 0) & offdiag
    formation_mask = (current <= 0) & offdiag
    retention = np.zeros_like(current)
    formation = np.zeros_like(current)
    retention[current_mask] = predict_proba(retention_model, features[current_mask])
    formation[formation_mask] = predict_proba(formation_model, features[formation_mask])
    retained_target = int(np.median([item["retained_edges"] for item in train]))
    new_target = int(np.median([item["new_edges"] for item in train]))
    forecast = select_future_graph(current, retention, formation, retained_target, new_target, top_k)
    delta_pr = pagerank(forecast.astype(float)) - pagerank((current > 0).astype(float))
    expected_pr = pagerank(retention + formation)
    blend_pr = 0.5 * percentile(delta_pr) + 0.5 * percentile(expected_pr)
    return {
        "future_link": delta_pr,
        "future_link_expected": expected_pr,
        "future_link_blend": blend_pr,
    }


def future_link_score(snapshots: list[dict], examples: list[dict], index: int, *, top_k: int, l2: float, every: int = 21, link_model: str = "logistic") -> np.ndarray:
    """Predict a graph one step ahead using only transitions completed by date t."""
    return future_link_scores_bundle(
        snapshots, examples, index, top_k=top_k, l2=l2, every=every, link_model=link_model
    )["future_link"]


def percentile(values: np.ndarray) -> np.ndarray:
    return pd.Series(np.nan_to_num(values, nan=0.0, posinf=0.0, neginf=0.0)).rank(pct=True).to_numpy()


def momentum_residual(values: np.ndarray, momentum: np.ndarray) -> np.ndarray:
    """Residual of a signal after removing its linear momentum component.

    This is the pre-registered sandbox hypothesis H2: if future link is only
    repackaging 126-day momentum, its residual should carry no return information.
    """
    y = np.asarray(values, dtype=float)
    x = np.asarray(momentum, dtype=float)
    x = x - x.mean()
    y = y - y.mean()
    denominator = float(x @ x)
    beta = float(x @ y) / denominator if denominator > 0 else 0.0
    return y - beta * x


def populate_snapshot_scores(
    snapshot: dict,
    snapshots: list[dict],
    examples: list[dict],
    index: int,
    window_returns: pd.DataFrame,
    *,
    horizon: int,
    scenarios: int,
    max_lag: int,
    decay: float,
    alpha: float,
    top_k: int,
    l2: float,
    every: int,
    include_future_link: bool = True,
    sandbox: bool = False,
    link_model: str = "logistic",
) -> dict[str, np.ndarray]:
    """Compute raw and composite scores for all evaluated methods at one snapshot."""
    adjacency = snapshot["adjacency"]
    res_raw = resilience_scores(adjacency, window_returns)
    scen_frame = select_shock_scenarios(window_returns, scenarios=scenarios)
    diffused, cascade = diffuse_scenarios(
        adjacency, scen_frame.values, steps=max_lag, decay=decay, alpha=alpha,
    )
    dif_raw = summarize_distribution(scen_frame.values, diffused, cascade)["confidence"]
    pr_raw = pagerank(adjacency)
    scores: dict[str, np.ndarray] = {
        "resilience": res_raw,
        "diffusion": dif_raw,
        "pagerank": pr_raw,
    }
    scores.update(baseline_scores(window_returns, horizon))
    if include_future_link:
        fl_bundle = future_link_scores_bundle(
            snapshots, examples, index, top_k=top_k, l2=l2, every=every,
            link_model=link_model,
        )
        scores.update(fl_bundle)
        p_fl = percentile(scores["future_link"])
        p_res = percentile(res_raw)
        p_dif = percentile(dif_raw)
        scores["future_link_diffusion"] = 0.5 * p_fl + 0.5 * p_dif
        scores["future_link_resilience"] = 0.5 * p_fl + 0.5 * p_res
        scores["all_equal"] = (p_fl + p_res + p_dif) / 3.0
        scores["method_map"] = 0.5 * p_res + 0.3 * p_fl + 0.2 * p_dif
    if sandbox and include_future_link:
        p_mom = percentile(scores["momentum_126_skip21"])
        for source, target in (
            ("future_link", "future_link_momentum_resid"),
            ("future_link_expected", "future_link_expected_momentum_resid"),
        ):
            scores[target] = momentum_residual(percentile(scores[source]), p_mom)
    return scores


def select_baskets(
    score: np.ndarray,
    names: list[str],
    top_n: int,
    *,
    buffer: int = 0,
    previous: tuple[dict[str, float], dict[str, float]] | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Select equal-weight long/short baskets with an optional rank hysteresis.

    Existing longs are retained while they remain in the top ``top_n + buffer``
    ranks; existing shorts are retained while they remain in the corresponding
    bottom ranks. Vacancies are filled from the current ranking. A zero buffer
    is exactly the original top/bottom selection rule.
    """
    if buffer < 0:
        raise ValueError("rebalance buffer must be non-negative")
    high_to_low = np.argsort(-score, kind="stable")
    low_to_high = np.argsort(score, kind="stable")
    if buffer == 0 or previous is None:
        return high_to_low[:top_n], low_to_high[:top_n]

    long_previous, short_previous = previous
    long_rank = {names[index]: rank for rank, index in enumerate(high_to_low)}
    short_rank = {names[index]: rank for rank, index in enumerate(low_to_high)}
    keep_limit = top_n + buffer

    selected_longs = [
        index for index in high_to_low
        if names[index] in long_previous and long_rank[names[index]] < keep_limit
    ][:top_n]
    long_set = set(selected_longs)
    selected_longs.extend(
        index for index in high_to_low if index not in long_set
    )
    selected_longs = selected_longs[:top_n]
    long_set = set(selected_longs)

    selected_shorts = [
        index for index in low_to_high
        if names[index] in short_previous
        and short_rank[names[index]] < keep_limit
        and index not in long_set
    ][:top_n]
    short_set = set(selected_shorts)
    selected_shorts.extend(
        index for index in low_to_high
        if index not in long_set and index not in short_set
    )
    selected_shorts = selected_shorts[:top_n]
    return np.asarray(selected_longs, dtype=int), np.asarray(selected_shorts, dtype=int)


def baseline_scores(window_returns: pd.DataFrame, horizon: int) -> dict[str, np.ndarray]:
    """Simple, point-in-time comparators for return, volatility, and downside."""
    momentum_history = window_returns.iloc[:-horizon] if len(window_returns) > horizon else window_returns.iloc[:0]
    return {
        "momentum_126_skip21": momentum_history.sum(axis=0).to_numpy(dtype=float),
        "low_volatility": -window_returns.std(axis=0, ddof=1).to_numpy(dtype=float),
        "low_downside_frequency": -(window_returns < 0).mean(axis=0).to_numpy(dtype=float),
    }


def forward_targets(total_returns: pd.DataFrame, names: list[str], position: int, horizon: int) -> dict | None:
    window = total_returns.iloc[position + 1 : position + 1 + horizon].reindex(columns=names)
    if len(window) < horizon:
        return None
    # A missing observation while an unpriceable member is held is explicitly
    # treated as flat by the panel contract; these names are not scored here.
    values = window.to_numpy(dtype=float)
    values = np.nan_to_num(values, nan=0.0, posinf=0.0, neginf=-1.0)
    values = np.clip(values, -1.0, None)
    forward = np.prod(1.0 + values, axis=0) - 1.0
    volatility = np.std(values, axis=0, ddof=1)
    wealth = np.cumprod(1.0 + values, axis=0)
    peaks = np.maximum.accumulate(np.vstack([np.ones((1, len(names))), wealth]), axis=0)[1:]
    drawdown = np.min(np.divide(wealth, peaks, out=np.zeros_like(wealth), where=peaks > 0) - 1.0, axis=0)
    return {"return": forward, "volatility": volatility, "drawdown": drawdown}


def corr(x: np.ndarray, y: np.ndarray) -> float:
    """Spearman rank correlation without a scipy dependency."""
    a = np.asarray(x, dtype=float)
    b = np.asarray(y, dtype=float)
    mask = np.isfinite(a) & np.isfinite(b)
    if mask.sum() < 2:
        return 0.0
    ra = rankdata(a[mask])
    rb = rankdata(b[mask])
    ra = ra - ra.mean()
    rb = rb - rb.mean()
    denominator = np.sqrt(float(ra @ ra) * float(rb @ rb))
    return float(ra @ rb / denominator) if denominator > 0 else 0.0


def evaluate(snapshots: list[dict], examples: list[dict], total_returns: pd.DataFrame, *, top_n: int, horizon: int, min_train: int, window: int, scenarios: int, max_lag: int, decay: float, alpha: float, top_k: int, l2: float, costs_bps: list[float], rebalance_buffer: int = 0, model_keys: tuple[str, ...] = MODEL_KEYS, details_sink: list[dict] | None = None) -> list[dict]:
    """Score every evaluated method on identical monthly folds.

    Each record carries both the long-only top-N basket (the investable
    question) and the long-short diagnostic. Costed series are stored per
    basis-point level so the report can show net returns rather than only the
    cost-free long-short spread.
    """
    records = []
    previous_holdings = {model: None for model in model_keys}
    for index in range(min_train, len(snapshots)):
        snapshot = snapshots[index]
        date = snapshot["date"]
        position = total_returns.index.get_loc(date)
        targets = forward_targets(total_returns, snapshot["names"], position, horizon)
        if targets is None:
            continue
        raw_scores = snapshot["scores"]
        scores = {model: percentile(raw_scores[model]) for model in model_keys}
        n = len(snapshot["names"])
        if n < 2 * top_n:
            continue
        fwd, vol, drawdown = targets["return"], targets["volatility"], targets["drawdown"]
        universe_mean = float(fwd.mean())
        records_by_head = {}
        for model in model_keys:
            score = scores[model]
            top, bottom = select_baskets(
                score, snapshot["names"], top_n, buffer=rebalance_buffer,
                previous=previous_holdings[model],
            )
            top_mean, bottom_mean = float(fwd[top].mean()), float(fwd[bottom].mean())
            long_names = {snapshot["names"][i]: 1 / top_n for i in top}
            short_names = {snapshot["names"][i]: -1 / top_n for i in bottom}
            # Long and short sleeves are tracked separately so overlapping names
            # cannot cancel their traded notional.
            long_prev, short_prev = previous_holdings[model] or ({}, {})
            long_turn = sum(abs(long_names.get(name, 0) - long_prev.get(name, 0)) for name in set(long_names) | set(long_prev))
            short_turn = sum(abs(short_names.get(name, 0) - short_prev.get(name, 0)) for name in set(short_names) | set(short_prev))
            gross_turn = long_turn + short_turn
            previous_holdings[model] = (long_names, short_names)
            cost_amounts = {str(bps): long_turn * bps / 10000 for bps in costs_bps}
            records_by_head[model] = {
                "return_ic": corr(score, fwd),
                "top_bottom_return": top_mean - bottom_mean,
                "top_excess": top_mean - universe_mean,
                "resilience_vol_ic": corr(score, -vol),
                "drawdown_improvement_ic": corr(score, -drawdown),
                "downside_ic": corr(score, -(fwd < 0).astype(float)),
                "downside_spread": float((fwd[bottom] < 0).mean() - (fwd[top] < 0).mean()),
                "top_return": top_mean,
                "bottom_return": bottom_mean,
                "universe_return": universe_mean,
                "top_hit": float(top_mean > universe_mean),
                "long_turnover": long_turn,
                "short_turnover": short_turn,
                "gross_turnover": gross_turn,
                "net_top_bottom": {str(bps): top_mean - bottom_mean - gross_turn * bps / 10000 for bps in costs_bps},
                "net_top_return": {str(bps): top_mean - cost_amounts[str(bps)] for bps in costs_bps},
                "net_top_excess": {str(bps): top_mean - universe_mean - cost_amounts[str(bps)] for bps in costs_bps},
            }
        records.append({
            "date": date.date().isoformat(),
            "n_names": n,
            "n_pit_members": snapshot["n_pit_members"],
            "n_eligible": snapshot["n_eligible"],
            "universe_return": universe_mean,
            "models": records_by_head,
        })
        if details_sink is not None:
            details_sink.append({
                "date": date.date().isoformat(),
                "names": list(snapshot["names"]),
                "scores": {model: scores[model].tolist() for model in model_keys},
                "forward_return": fwd.tolist(),
                "volatility": vol.tolist(),
                "drawdown": drawdown.tolist(),
            })
    return records


def _circular_block_index(n: int, block: int, reps: int, rng: np.random.Generator) -> np.ndarray:
    """Vectorized circular moving-block resampling indices of shape (reps, n)."""
    full_blocks, remainder = divmod(n, block)
    starts = rng.integers(0, n, size=(reps, full_blocks + (1 if remainder else 0)))
    offsets = np.arange(block)
    index = (starts[:, :, None] + offsets).reshape(reps, -1)
    if remainder:
        index = index[:, : full_blocks * block + remainder]
    return index % n


def block_summary(values: list[float], *, seed: int, reps: int = 3000, block: int = 6) -> dict:
    """Mean with a moving-block bootstrap interval and one- and two-sided p-values."""
    x = np.asarray(values, dtype=float)
    x = x[np.isfinite(x)]
    if not len(x):
        return {
            "mean": None, "std": None, "t": None, "ci95": [None, None], "n": 0,
            "p_one_sided": None, "p_two_sided": None,
        }
    mean = float(x.mean())
    std = float(x.std(ddof=1)) if len(x) > 1 else 0.0
    t = mean / (std / np.sqrt(len(x))) if std > 0 else 0.0
    n = len(x)
    # Student-t p-values are the primary inferential statement; the bootstrap
    # interval is reported alongside because monthly returns are fat-tailed.
    if n > 1:
        p_two_sided = float(2.0 * scipy_stats.t.sf(abs(t), df=n - 1))
        p_one_sided = float(scipy_stats.t.sf(t, df=n - 1))
    else:
        p_two_sided = p_one_sided = None
    rng = np.random.default_rng(seed)
    index = _circular_block_index(n, min(block, n), min(reps, max(200, 20 * n)), rng)
    draws = x[index].mean(axis=1)
    low, high = np.quantile(draws, [0.025, 0.975])
    return {
        "mean": mean, "std": std, "t": float(t), "ci95": [float(low), float(high)], "n": int(n),
        "p_one_sided": p_one_sided, "p_two_sided": p_two_sided,
    }


def return_summary(values: list[float], *, seed: int, periods: int = 12, block: int = 6) -> dict:
    """Return-path statistics: CAGR, annualized vol/Sharpe, drawdown, hit rate.

    ``periods`` is the number of folds per year (12 for monthly rebalancing).
    ``values`` are per-fold simple returns, so compounding them is exact.
    """
    x = np.asarray(values, dtype=float)
    x = x[np.isfinite(x)]
    base = block_summary(list(x), seed=seed, block=block)
    if not len(x):
        return {
            **base, "cagr": None, "ann_vol": None, "sharpe": None,
            "max_drawdown": None, "hit_rate": None, "cumulative": None, "wealth": [],
        }
    wealth = np.cumprod(1.0 + x)
    cumulative = float(wealth[-1] - 1.0)
    years = len(x) / periods
    cagr = float((wealth[-1]) ** (1.0 / years) - 1.0) if wealth[-1] > 0 else -1.0
    ann_vol = float(x.std(ddof=1) * np.sqrt(periods)) if len(x) > 1 else 0.0
    sharpe = float(x.mean() / x.std(ddof=1) * np.sqrt(periods)) if len(x) > 1 and x.std(ddof=1) > 0 else 0.0
    peaks = np.maximum.accumulate(np.concatenate([[1.0], wealth]))
    drawdown = wealth / peaks[1:] - 1.0
    return {
        **base,
        "cagr": cagr,
        "ann_vol": ann_vol,
        "sharpe": sharpe,
        "max_drawdown": float(drawdown.min()),
        "hit_rate": float((x > 0).mean()),
        "cumulative": cumulative,
        "wealth": [float(value) for value in wealth],
    }


def summarize_records(records: list[dict], costs_bps: list[float], model_keys: tuple[str, ...] = MODEL_KEYS) -> dict:
    """Per-model role metrics plus investable long-only return paths."""
    metrics = (
        "return_ic", "top_bottom_return", "top_excess", "top_return", "bottom_return",
        "universe_return", "top_hit", "resilience_vol_ic",
        "drawdown_improvement_ic", "downside_ic", "downside_spread", "gross_turnover",
    )
    summary = {}
    for h_index, model in enumerate(model_keys):
        summary[model] = {}
        for m_index, metric in enumerate(metrics):
            vals = [record["models"][model][metric] for record in records]
            summary[model][metric] = block_summary(vals, seed=2100 + h_index * 100 + m_index)
        # Long-only top-N path: the primary "what would I have earned" answer.
        summary[model]["long_only"] = return_summary(
            [record["models"][model]["top_return"] for record in records],
            seed=5100 + h_index,
        )
        summary[model]["long_short"] = return_summary(
            [record["models"][model]["top_bottom_return"] for record in records],
            seed=6100 + h_index,
        )
        # The equal-weight universe is identical across models; compute once
        # per model for a like-for-like paired excess comparison.
        summary[model]["excess_path"] = return_summary(
            [record["models"][model]["top_excess"] for record in records],
            seed=7100 + h_index,
        )
        summary[model]["net_top_return"] = {
            str(bps): return_summary(
                [record["models"][model]["net_top_return"][str(bps)] for record in records],
                seed=8100 + h_index * 10 + int(bps),
            ) for bps in costs_bps
        }
        summary[model]["net_top_excess"] = {
            str(bps): return_summary(
                [record["models"][model]["net_top_excess"][str(bps)] for record in records],
                seed=9100 + h_index * 10 + int(bps),
            ) for bps in costs_bps
        }
        summary[model]["net_top_bottom"] = {
            str(bps): return_summary(
                [record["models"][model]["net_top_bottom"][str(bps)] for record in records],
                seed=4100 + h_index * 100 + int(bps),
            ) for bps in costs_bps
        }
    summary["_universe"] = return_summary(
        [record["universe_return"] for record in records],
        seed=3100,
    )
    return summary


def paired_comparison(records: list[dict], model: str, baseline: str, metric: str, cost_key: str | None, seed: int) -> dict:
    """Paired fold-level difference (model minus baseline) with a one-sided test."""
    differences = []
    for record in records:
        model_value = record["models"][model][metric]
        baseline_value = record["models"][baseline][metric]
        if cost_key is not None:
            model_value = model_value[cost_key]
            baseline_value = baseline_value[cost_key]
        differences.append(model_value - baseline_value)
    return block_bootstrap_mean(differences, seed=seed, block=12)


def one_sample_comparison(records: list[dict], model: str, metric: str, cost_key: str | None, seed: int) -> dict:
    """One-sided test that a model's own fold-level series is positive."""
    values = []
    for record in records:
        value = record["models"][model][metric]
        if cost_key is not None:
            value = value[cost_key]
        values.append(value)
    return block_bootstrap_mean(values, seed=seed, block=12)


def historical_baseline_comparisons(records: list[dict]) -> dict:
    """Paired, fold-level improvements over baselines and the raw graph.

    Return claims are tested on the long-only, costed top-N excess path because
    that is the actual investable question. The long-short spread is kept as a
    diagnostic. Holm correction is applied within each claim family so multiple
    future-link variants cannot inflate significance.
    """
    specs = {
        "future_link_vs_momentum": (
            "future_link", "momentum_126_skip21", "net_top_excess", "10", "return",
        ),
        "future_link_expected_vs_momentum": (
            "future_link_expected", "momentum_126_skip21", "net_top_excess", "10", "return",
        ),
        "future_link_blend_vs_momentum": (
            "future_link_blend", "momentum_126_skip21", "net_top_excess", "10", "return",
        ),
        "future_link_vs_pagerank": (
            "future_link", "pagerank", "net_top_excess", "10", "return",
        ),
        "resilience_vs_low_volatility": (
            "resilience", "low_volatility", "resilience_vol_ic", None, "risk",
        ),
        "diffusion_vs_low_downside": (
            "diffusion", "low_downside_frequency", "downside_spread", None, "risk",
        ),
    }
    raw = {}
    families: dict[str, list[str]] = {}
    for offset, (key, (model, baseline, metric, cost_key, family)) in enumerate(specs.items()):
        raw[key] = paired_comparison(records, model, baseline, metric, cost_key, seed=7300 + offset)
        families.setdefault(family, []).append(key)
    # One-sample claims: does the head itself clear zero? These answer the
    # "is there a real return here" question instead of only relative ranking.
    samples = {
        "future_link_excess_vs_zero": ("future_link", "net_top_excess", "10", "return"),
        "future_link_expected_excess_vs_zero": ("future_link_expected", "net_top_excess", "10", "return"),
        "resilience_vol_ic_vs_zero": ("resilience", "resilience_vol_ic", None, "risk"),
        "diffusion_downside_vs_zero": ("diffusion", "downside_spread", None, "risk"),
    }
    for offset, (key, (model, metric, cost_key, family)) in enumerate(samples.items()):
        raw[key] = one_sample_comparison(records, model, metric, cost_key, seed=8300 + offset)
        families.setdefault(family, []).append(key)
    for family, keys in families.items():
        adjusted = holm_adjust({key: raw[key]["p_positive"] for key in keys})
        for key in keys:
            raw[key]["holm_adjusted_p"] = adjusted[key]
            raw[key]["family"] = family
    return raw


def make_equity_chart(records: list[dict], costs_bps: list[float], path: str) -> None:
    """Cumulative growth of the investable long-only baskets after costs."""
    primary = str(costs_bps[0])
    dates = pd.to_datetime([record["date"] for record in records])
    series = {"Equal-weight universe": ([r["universe_return"] for r in records], "#94a3b8", 1.4)}
    palette = {
        "future_link": "#3b82f6",
        "future_link_expected": "#22c55e",
        "future_link_blend": "#a855f7",
        "momentum_126_skip21": "#f59e0b",
    }
    for model, color in palette.items():
        series[MODEL_LABELS[model]] = (
            [r["models"][model]["net_top_return"][primary] for r in records], color, 2.0,
        )
    plt.rcParams.update({
        "figure.facecolor": "#0b0f14", "axes.facecolor": "#121821",
        "axes.edgecolor": "#243040", "axes.labelcolor": "#e6edf3",
        "text.color": "#e6edf3", "xtick.color": "#8b9bb0", "ytick.color": "#8b9bb0",
        "grid.color": "#1e2937", "font.family": "DejaVu Sans",
    })
    fig, ax = plt.subplots(figsize=(12, 6))
    for label, (values, color, width) in series.items():
        wealth = np.cumprod(1.0 + np.asarray(values, dtype=float))
        ax.plot(dates, wealth, label=label, color=color, linewidth=width)
    ax.set_yscale("log")
    ax.axhline(1.0, color="#8b9bb0", linestyle="--", linewidth=0.8)
    ax.set_ylabel(f"Growth of $1 (net of {costs_bps[0]} bps on long turnover)")
    ax.set_title("Point-in-time long-only top-20 baskets", fontsize=14, fontweight="bold")
    ax.grid(alpha=0.3)
    ax.legend(frameon=False, fontsize=9)
    fig.tight_layout()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.savefig(path, dpi=170, facecolor=fig.get_facecolor())
    plt.close(fig)


def make_head_showcase_chart(
    records: list[dict], summary: dict, costs_bps: list[float], path: str
) -> None:
    """Equity paths plus the return/risk role metrics for the headline heads.

    The top panel shows real net-of-cost long-only growth. The bottom panels
    separate the head roles: future link for return rank, resilience for
    volatility and drawdown risk. Baselines are included so the comparison is
    not flattering by omission.
    """
    primary = str(costs_bps[0])
    dates = pd.to_datetime([record["date"] for record in records])
    equity = {
        "_universe": ("Equal-weight universe", "#94a3b8", "-", 2.0),
        "future_link": (MODEL_LABELS["future_link"], "#3b82f6", "-", 2.2),
        "future_link_expected": (MODEL_LABELS["future_link_expected"], "#22c55e", "-", 2.2),
        "resilience": (MODEL_LABELS["resilience"], "#f97316", "-", 2.2),
        "momentum_126_skip21": (MODEL_LABELS["momentum_126_skip21"], "#f59e0b", "--", 1.4),
    }

    def wealth(model: str) -> np.ndarray:
        if model == "_universe":
            values = [record["universe_return"] for record in records]
        else:
            values = [record["models"][model]["net_top_return"][primary] for record in records]
        return np.cumprod(1.0 + np.asarray(values, dtype=float))

    role_rows = (
        ("future_link", "Future link (Δ)", "head"),
        ("future_link_expected", "Future link (exp)", "head"),
        ("resilience", MODEL_LABELS["resilience"], "risk"),
        ("momentum_126_skip21", "Momentum", "baseline"),
        ("low_volatility", "Low vol", "baseline"),
        ("low_downside_frequency", "Low downside", "baseline"),
    )
    colors = {"head": "#3b82f6", "risk": "#f97316", "baseline": "#64748b"}

    plt.rcParams.update({
        "figure.facecolor": "#0b0f14", "axes.facecolor": "#121821",
        "axes.edgecolor": "#243040", "axes.labelcolor": "#e6edf3",
        "text.color": "#e6edf3", "xtick.color": "#8b9bb0", "ytick.color": "#8b9bb0",
        "grid.color": "#1e2937", "font.family": "DejaVu Sans",
    })
    fig = plt.figure(figsize=(16, 11.5))
    grid = fig.add_gridspec(2, 3, height_ratios=[1.3, 1.0], hspace=0.55, wspace=0.42)

    ax = fig.add_subplot(grid[0, :])
    for model, (label, color, style, width) in equity.items():
        ax.plot(dates, wealth(model), label=label, color=color, linestyle=style, linewidth=width)
    ax.set_yscale("log")
    ax.axhline(1.0, color="#8b9bb0", linestyle=":", linewidth=0.8)
    ax.set_ylabel(f"Growth of $1 (net of {costs_bps[0]} bps on long turnover)")
    ax.tick_params(axis="y", labelsize=8)
    ax.set_title(
        f"A. Real point-in-time long-only top-20 baskets — {len(records)} monthly folds, "
        f"{records[0]['date']} → {records[-1]['date']}",
        fontsize=14, fontweight="bold", loc="left",
    )
    ax.grid(alpha=0.28)
    ax.legend(frameon=False, fontsize=9.5, ncol=5, loc="upper left")

    def bar_panel(axis, metric: str, title: str, subtitle: str) -> None:
        labels, values, cols, tstats = [], [], [], []
        for model, label, kind in role_rows:
            item = summary[model]
            node = {
                "return_ic": item["return_ic"],
                "vol_ic": item["resilience_vol_ic"],
                "dd_ic": item["drawdown_improvement_ic"],
            }[metric]
            labels.append(label)
            values.append(node["mean"])
            tstats.append(node["t"])
            cols.append(colors[kind])
        y = np.arange(len(labels))[::-1]
        axis.barh(y, values, color=cols, height=0.6)
        axis.axvline(0, color="#8b9bb0", linewidth=0.9)
        axis.set_yticks(y)
        axis.set_yticklabels(labels, fontsize=9.5)
        span = max(abs(min(values)), abs(max(values)), 1e-9)
        axis.set_xlim(-span * 1.75, span * 1.75)
        for yi, value, tstat in zip(y, values, tstats):
            if abs(value) < span * 0.02:
                axis.text(value, yi + 0.32, f"{value:+.3f} (t {tstat:+.2f})",
                          va="bottom", ha="center", fontsize=8, color="#cbd5e1")
                continue
            right = value > 0
            axis.text(
                value + (span * 0.06 if right else -span * 0.06), yi,
                f"{value:+.3f}\n(t {tstat:+.2f})",
                va="center", ha="left" if right else "right",
                fontsize=8, color="#cbd5e1", linespacing=1.15,
            )
        axis.text(0, 1.18, title, transform=axis.transAxes, fontsize=12, fontweight="bold", va="bottom")
        axis.text(0, 1.05, subtitle, transform=axis.transAxes, fontsize=8.5, color="#8b9bb0", va="bottom")
        axis.grid(axis="x", alpha=0.25)
        axis.tick_params(axis="x", labelsize=8)
        for spine in ("top", "right"):
            axis.spines[spine].set_visible(False)

    bar_panel(fig.add_subplot(grid[1, 0]), "return_ic", "B. Return IC",
              "Positive = predicts next-21d return rank")
    bar_panel(fig.add_subplot(grid[1, 1]), "vol_ic", "C. Volatility-risk IC",
              "Positive = ranks future realized volatility")
    bar_panel(fig.add_subplot(grid[1, 2]), "dd_ic", "D. Drawdown-improvement IC",
              "Positive = ranks smaller future drawdowns")

    fig.suptitle("Resilience vs future link — real point-in-time data, not synthetic",
                 fontsize=17, fontweight="bold", x=0.01, ha="left", y=0.985)
    fig.text(
        0.01, 0.012,
        "Blue = return head, orange = risk head, grey = baselines. Resilience is a volatility-risk "
        "ranking; it does not beat equal-weight long-only returns. Future link is a weak, "
        "cohort-sensitive return signal. Not investment advice.",
        fontsize=8.5, color="#8b9bb0", ha="left", va="bottom",
    )
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.savefig(path, dpi=170, facecolor=fig.get_facecolor(), bbox_inches="tight")
    plt.close(fig)


def robustness_rows(payload: dict, primary_cost: str) -> list[dict]:
    """Load sibling PIT reports so the conclusion is shown across cohort sizes.

    Only reports with the same window, horizon, and basket size are comparable;
    the 100-name, 100-name-with-buffer, and 200-name runs are the intended set.
    """
    import glob

    rows = []
    for path in sorted(glob.glob(os.path.join(ROOT, "data", "demo", "head_pit_eval*.json"))):
        if os.path.abspath(path) == os.path.abspath(os.path.join(ROOT, payload["json_path"])):
            continue
        try:
            with open(path) as handle:
                other = json.load(handle)
        except (OSError, json.JSONDecodeError):
            continue
        if (
            other.get("window") != payload["window"]
            or other.get("horizon") != payload["horizon"]
            or other.get("top_n") != payload["top_n"]
            or primary_cost not in other.get("summary", {}).get("future_link", {}).get("net_top_excess", {})
        ):
            continue
        summary = other["summary"]
        rows.append({
            "label": f"{other['universe_size']} names"
                     + (f" · buffer {other['rebalance_buffer']}" if other.get("rebalance_buffer") else ""),
            "folds": other["folds"],
            "start": other["start"],
            "end": other["end"],
            "universe_cagr": summary["_universe"]["cagr"],
            "models": {
                model: {
                    "net_cagr": summary[model]["net_top_return"][primary_cost]["cagr"],
                    "net_sharpe": summary[model]["net_top_return"][primary_cost]["sharpe"],
                    "net_excess": summary[model]["net_top_excess"][primary_cost]["mean"],
                    "p_one_sided": summary[model]["net_top_excess"][primary_cost]["p_one_sided"],
                }
                for model in FUTURE_LINK_VARIANTS
            },
        })
    return rows


def _fmt_p(value: float | None) -> str:
    if value is None:
        return "—"
    if value < 0.001:
        return "<0.001"
    return f"{value:.3f}"


def _return_row(label: str, item: dict, excess: dict | None, hit: float | None) -> str:
    excess_text = "—" if excess is None else f"{excess['mean']:+.2%}"
    excess_t = "—" if excess is None else f"{excess['t']:+.2f}"
    excess_p = "—" if excess is None else _fmt_p(excess["p_one_sided"])
    hit_text = "—" if hit is None else f"{hit:.0%}"
    return (
        f"| {label} | {item['cagr']:+.2%} | {item['ann_vol']:.2%} | {item['sharpe']:+.2f} | "
        f"{item['max_drawdown']:.2%} | {excess_text} | {excess_t} | {excess_p} | {hit_text} |"
    )


def markdown(payload: dict) -> str:
    summary = payload["summary"]
    costs = payload["costs_bps"]
    primary_cost = str(costs[0])
    universe = summary["_universe"]
    lines = [
        f"# Point-in-time three-head evaluation — {payload['as_of']}", "",
        f"**{payload['folds']} non-overlapping monthly folds**, {payload['start']} → {payload['end']}; "
        f"up to {payload['universe_size']} names per date; {payload['horizon']}-session holding period; "
        f"median {payload['median_names']} evaluated names ({payload['min_names']}–{payload['max_names']}).", "",
        f"Portfolio rule: equal-weight **top {payload['top_n']}** long-only (the primary return question) and the same "
        f"top/bottom {payload['top_n']} long-short diagnostic; rank buffer {payload['rebalance_buffer']} names; "
        f"costs at {', '.join(f'{bps} bps' for bps in costs)} per dollar traded.", "",
        "Significance convention: `p1` is a one-sided Student-t p-value for the mean being positive across the "
        f"{payload['folds']} folds. Because folds are non-overlapping 21-session windows they are close to independent; "
        "the 95% interval is a moving-block bootstrap and may be wider for fat-tailed months.", "",
        "## A. Long-only returns (primary)", "",
        f"Each row buys the model's top {payload['top_n']} names equal-weight and compares with the equal-weight "
        "universe on the same date. `Excess` is top-basket return minus that date's mean eligible return. "
        "The last column is the share of folds that beat equal-weight.", "",
        "| Model | CAGR | Ann. vol | Sharpe | Max DD | Mean excess/mo | t | p1 | Beat EW |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        _return_row("Equal-weight universe", universe, None, None),
    ]
    for model in MODEL_KEYS:
        lines.append(_return_row(
            MODEL_LABELS[model],
            summary[model]["long_only"],
            summary[model]["excess_path"],
            summary[model]["top_hit"]["mean"],
        ))
    lines.extend([
        "", f"### After {costs[0]} bps cost per dollar of long-side turnover", "",
        "| Model | Net CAGR | Net Sharpe | Net mean excess/mo | 95% CI | t | p1 | Annual turnover |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for model in MODEL_KEYS:
        net = summary[model]["net_top_return"][primary_cost]
        net_excess = summary[model]["net_top_excess"][primary_cost]
        lines.append(
            f"| {MODEL_LABELS[model]} | {net['cagr']:+.2%} | {net['sharpe']:+.2f} | "
            f"{net_excess['mean']:+.2%} | [{net_excess['ci95'][0]:+.2%}, {net_excess['ci95'][1]:+.2%}] | "
            f"{net_excess['t']:+.2f} | {_fmt_p(net_excess['p_one_sided'])} | "
            f"{summary[model]['gross_turnover']['mean']:.2f}x |"
        )
    lines.extend([
        "", "![Long-only equity curves](../../.local/heads_pit_equity.png)", "",
        f"![Resilience and future-link roles](../../.local/{SHOWCASE_CHART_NAME})", "",
        "*Real PIT folds: future link is the return head; resilience is the volatility-risk head.*", "",
        "## B. Long-short diagnostic", "",
        "Gross and costed top-minus-bottom spreads. The short leg is not assumed implementable (borrow, locate, and "
        "short-sale constraints are omitted), so treat this as a ranking diagnostic rather than a portfolio.", "",
        f"| Model | Gross mean/mo | Gross Sharpe | t | p1 | Net @ {costs[0]} bps | Net Sharpe | p1 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for model in MODEL_KEYS:
        gross = summary[model]["long_short"]
        net = summary[model]["net_top_bottom"][primary_cost]
        lines.append(
            f"| {MODEL_LABELS[model]} | {gross['mean']:+.2%} | {gross['sharpe']:+.2f} | "
            f"{gross['t']:+.2f} | {_fmt_p(gross['p_one_sided'])} | {net['mean']:+.2%} | "
            f"{net['sharpe']:+.2f} | {_fmt_p(net['p_one_sided'])} |"
        )
    lines.extend([
        "", "## C. Predictive and risk metrics", "",
        "| Model | Return IC (t) | Vol-risk IC | DD-improvement IC | Downside spread | Turnover |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    for model in MODEL_KEYS:
        item = summary[model]
        lines.append(
            f"| {MODEL_LABELS[model]} | {item['return_ic']['mean']:+.3f} ({item['return_ic']['t']:+.2f}) | "
            f"{item['resilience_vol_ic']['mean']:+.3f} | {item['drawdown_improvement_ic']['mean']:+.3f} | "
            f"{item['downside_spread']['mean']:+.2%} | {item['gross_turnover']['mean']:.2f}x |"
        )
    future_variants = payload.get("future_link_variants", [])
    if future_variants:
        lines.extend([
            "", "## D. Future-link method variants", "",
            "The same retention/formation models are used three ways:", "",
            "- **Δ PageRank:** PageRank of the selected next graph minus PageRank of the current graph.",
            "- **Expected PR:** PageRank of the probability-weighted edge matrix (`retention + formation`). "
            "This is smoother and trades far less, so it pays lower costs.",
            "- **Δ + expected blend:** average of the two percentile ranks.",
            "",
            "| Variant | Net CAGR | Net Sharpe | Net excess/mo | t | p1 | Turnover |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ])
        for model in future_variants:
            net = summary[model]["net_top_return"][primary_cost]
            net_excess = summary[model]["net_top_excess"][primary_cost]
            lines.append(
                f"| {MODEL_LABELS[model]} | {net['cagr']:+.2%} | {net['sharpe']:+.2f} | "
                f"{net_excess['mean']:+.2%} | {net_excess['t']:+.2f} | {_fmt_p(net_excess['p_one_sided'])} | "
                f"{summary[model]['gross_turnover']['mean']:.2f}x |"
            )
    comparisons = payload["baseline_comparisons"]
    comparison_labels = {
        "future_link_excess_vs_zero": ("Future link, net long-only excess @ 10 bps (vs zero)", True),
        "future_link_expected_excess_vs_zero": ("Future link expected PR, net long-only excess @ 10 bps (vs zero)", True),
        "future_link_vs_momentum": ("Future link − momentum, net long-only excess @ 10 bps", True),
        "future_link_expected_vs_momentum": ("Future link expected PR − momentum, net long-only excess @ 10 bps", True),
        "future_link_blend_vs_momentum": ("Future link blend − momentum, net long-only excess @ 10 bps", True),
        "future_link_vs_pagerank": ("Future link − current PageRank, net long-only excess @ 10 bps", True),
        "resilience_vol_ic_vs_zero": ("Resilience volatility-risk IC (vs zero)", False),
        "resilience_vs_low_volatility": ("Resilience − low-vol baseline, volatility-risk IC", False),
        "diffusion_downside_vs_zero": ("Diffusion downside spread (vs zero)", True),
        "diffusion_vs_low_downside": ("Diffusion − low-downside baseline, downside spread", True),
    }
    lines.extend([
        "", "## E. Paired tests against baselines", "",
        "Paired fold-level differences use the same dates. `p1 raw` is a one-sided bootstrap test of mean > 0; "
        "`Holm p` corrects within the return family and within the risk family. Rows labelled `(vs zero)` test whether "
        "the head itself clears zero, which is the direct question for a return claim. Bootstrap p-values can differ "
        "slightly from the Student-t values in section A because they resample 12-fold blocks. Noise dominates: a high "
        "p-value means the data cannot distinguish the method from the baseline, not that the method was harmful.", "",
        "| Comparison | Mean difference [95% CI] | p1 raw | Holm p |",
        "|---|---:|---:|---:|",
    ])
    for key, (label, percent) in comparison_labels.items():
        item = comparisons.get(key)
        if item is None:
            continue
        formatter = ".2%" if percent else ".3f"
        lines.append(
            f"| {label} | {format(item['mean'], f'+{formatter}')} "
            f"[{format(item['ci95'][0], f'+{formatter}')}, {format(item['ci95'][1], f'+{formatter}')}] | "
            f"{_fmt_p(item.get('p_positive'))} | {_fmt_p(item.get('holm_adjusted_p'))} |"
        )
    fl = summary["future_link"]
    fl_net = summary["future_link"]["net_top_excess"][primary_cost]
    siblings = payload.get("robustness", [])
    if siblings:
        parts = [
            f"{row['label']}: {row['models']['future_link']['net_excess']:+.2%}/mo "
            f"(p1 {_fmt_p(row['models']['future_link']['p_one_sided'])})"
            for row in siblings
        ]
        current_positive = fl_net["mean"] > 0
        replicates = current_positive and all(
            row["models"]["future_link"]["net_excess"] > 0 for row in siblings
        )
        robust_line = (
            "- **Robustness:** " + "; ".join(parts) + ". "
            + ("The sign is consistent across these cohorts, which strengthens the result."
               if replicates else
               "The sign does not survive every cohort, so the edge is cohort-specific rather than durable.")
        )
    else:
        robust_line = ""
    if siblings:
        lines.extend([
            "", "## F. Robustness across cohorts", "",
            "The same code and dates on other eligible-cohort sizes, read from sibling reports. A result that only "
            "appears at one cohort size is a selection artifact, not a durable edge.", "",
            "| Run | Folds | EW CAGR | Future link net CAGR / Sharpe | Net excess/mo (p1) | Expected PR net CAGR / Sharpe | Net excess/mo (p1) |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ])
    current_row = {
        "label": f"{payload['universe_size']} names"
                 + (f" · buffer {payload['rebalance_buffer']}" if payload.get("rebalance_buffer") else "")
                 + " (this run)",
        "folds": payload["folds"],
        "universe_cagr": universe["cagr"],
        "models": {
            model: {
                "net_cagr": summary[model]["net_top_return"][primary_cost]["cagr"],
                "net_sharpe": summary[model]["net_top_return"][primary_cost]["sharpe"],
                "net_excess": summary[model]["net_top_excess"][primary_cost]["mean"],
                "p_one_sided": summary[model]["net_top_excess"][primary_cost]["p_one_sided"],
            }
            for model in FUTURE_LINK_VARIANTS
        },
    }
    for row in ([current_row] + siblings) if siblings else []:
        fl_row = row["models"]["future_link"]
        exp_row = row["models"]["future_link_expected"]
        lines.append(
            f"| {row['label']} | {row['folds']} | {row['universe_cagr']:+.2%} | "
            f"{fl_row['net_cagr']:+.2%} / {fl_row['net_sharpe']:+.2f} | "
            f"{fl_row['net_excess']:+.2%} ({_fmt_p(fl_row['p_one_sided'])}) | "
            f"{exp_row['net_cagr']:+.2%} / {exp_row['net_sharpe']:+.2f} | "
            f"{exp_row['net_excess']:+.2%} ({_fmt_p(exp_row['p_one_sided'])}) |"
        )
    lines.extend([
        "", "## Readout", "",
        f"- **Future link long-only:** gross CAGR {fl['long_only']['cagr']:+.2%} "
        f"(Sharpe {fl['long_only']['sharpe']:+.2f}); net of {costs[0]} bps, CAGR "
        f"{summary['future_link']['net_top_return'][primary_cost]['cagr']:+.2%} "
        f"(Sharpe {summary['future_link']['net_top_return'][primary_cost]['sharpe']:+.2f}). "
        f"Mean net excess over equal-weight is {fl_net['mean']:+.2%}/mo (t {fl_net['t']:+.2f}, "
        f"p1 {_fmt_p(fl_net['p_one_sided'])}).",
        f"- **Equal-weight benchmark:** CAGR {universe['cagr']:+.2%}, Sharpe {universe['sharpe']:+.2f}, "
        f"max drawdown {universe['max_drawdown']:.2%}. A model below this line did not beat simply holding the "
        "eligible universe.",
        *([robust_line] if robust_line else []),
        f"- **Resilience:** vol-risk IC {summary['resilience']['resilience_vol_ic']['mean']:+.3f}, "
        f"drawdown-improvement IC {summary['resilience']['drawdown_improvement_ic']['mean']:+.3f}, "
        f"net long-only Sharpe {summary['resilience']['net_top_return'][primary_cost]['sharpe']:+.2f}. "
        "It is a risk ranking, not a return signal.",
        f"- **Diffusion:** downside spread {summary['diffusion']['downside_spread']['mean']:+.2%}, "
        f"net long-only Sharpe {summary['diffusion']['net_top_return'][primary_cost]['sharpe']:+.2f}. "
        "Its return contribution is not distinguishable from zero here.",
        "- Costs are charged on long-side turnover for the long-only rows and on both legs for the long-short rows. "
        "Market impact, borrow, taxes, and capacity are omitted, so the long-short net numbers remain optimistic.",
        "- Do not select blend weights from this report; the weight grid belongs to `heads-eval-expanded`.",
        "", "## Design and caveats", "",
        f"At each date, the universe is reselected from then-current S&P membership using a trailing 126-session "
        f"adjusted-close × reported-volume proxy. The scoreable set requires {payload['window']} complete trailing "
        f"return observations; median scoreable coverage was {payload['median_coverage']:.1%} of then-current members. "
        f"The test then takes up to {payload['universe_size']} of those eligible names by this liquidity proxy. "
        "Cached historical closes may be split-adjusted while volume is not, so the proxy can mis-rank names around "
        "splits. Graph construction uses observed returns only. Forward labels use the canonical total-loss-on-death "
        "panel where available; unpriceable names cannot receive graph scores, so results apply to liquid, priceable "
        "constituents rather than the entire index.", "",
        f"Costs are charged at {', '.join(f'{bps} bps' for bps in costs)} per dollar traded. The uncertainty "
        "intervals use a six-fold moving-block bootstrap. The t-tests assume fold means are approximately independent; "
        "non-overlapping windows make that reasonable but do not correct for cross-sectional dependence within a month.", "",
        "**This is not a blind holdout.** Earlier reports already examined overlapping dates, and source membership is "
        "quarterly. Treat the results as a stronger retrospective screen, not as proof of investable alpha. A genuinely "
        "confirmatory test needs new future data or a holdout whose outcomes remain unseen during model/design decisions.", "",
        f"Generated files: `{payload['json_path']}`, `{payload['markdown_path']}`, `{payload['csv_path']}`.", "",
    ])
    return "\n".join(lines)


def forward_config(args) -> dict:
    """Immutable prospective-test settings; changing them starts a new protocol."""
    return {
        "protocol": FORWARD_PROTOCOL,
        "universe_size": args.universe_size,
        "window": args.window,
        "horizon": args.horizon,
        "every": args.every,
        "min_train": args.min_train,
        "top_n": args.top,
        "min_t": args.min_t,
        "top_k": args.top_k,
        "margin": args.margin,
        "max_lag": args.max_lag,
        "scenarios": args.scenarios,
        "decay": args.decay,
        "alpha": args.alpha,
        "l2": args.l2,
        "costs_bps": list(FORWARD_COSTS_BPS),
        "negative_sampling": "max 2500 positive pairs and up to 10x negatives per walk-forward fit",
    }


def forward_scores(snapshot: dict, snapshots: list[dict], examples: list[dict], index: int, logret: pd.DataFrame, args) -> dict[str, np.ndarray]:
    """Compute only the current prediction; prior dates train the link head."""
    names = snapshot["names"]
    position = logret.index.get_loc(snapshot["date"])
    window_returns = logret.iloc[position - args.window + 1 : position + 1].reindex(columns=names)
    raw = {
        "resilience": resilience_scores(snapshot["adjacency"], window_returns),
        "future_link": future_link_score(snapshots, examples, index, top_k=args.top_k, l2=args.l2, every=args.every),
    }
    scenarios = select_shock_scenarios(window_returns, scenarios=args.scenarios)
    diffused, cascade = diffuse_scenarios(
        snapshot["adjacency"], scenarios.values, steps=args.max_lag,
        decay=args.decay, alpha=args.alpha,
    )
    raw["diffusion"] = summarize_distribution(scenarios.values, diffused, cascade)["confidence"]
    raw.update(baseline_scores(window_returns, args.horizon))
    return {head: percentile(raw[head]) for head in FORWARD_MODEL_KEYS}


def leg_turnover(current: dict[str, float], previous: dict[str, float]) -> float:
    return float(sum(abs(current.get(name, 0.0) - previous.get(name, 0.0)) for name in set(current) | set(previous)))


def settle_forward_predictions(ledger: dict, total_returns: pd.DataFrame, horizon: int) -> int:
    """Settle matured, previously locked signal records; leave the rest pending."""
    settled_count = 0
    for prediction in ledger["predictions"]:
        if prediction.get("settlement") is not None:
            continue
        # Exclude every session whose close might have been known when the
        # prediction was actually logged, not merely when the panel ended.
        after_date = pd.Timestamp(prediction.get("label_start_after", prediction["recorded_at"][:10]))
        position = int(total_returns.index.searchsorted(after_date, side="right") - 1)
        if position < 0:
            continue
        targets = forward_targets(total_returns, prediction["names"], position, horizon)
        if targets is None:
            continue
        names = prediction["names"]
        fwd = targets["return"]
        result = {}
        for head in FORWARD_MODEL_KEYS:
            score_map = prediction["scores"][head]
            scores = np.asarray([score_map[name] for name in names], dtype=float)
            top = prediction["top_names"][head]
            bottom = prediction["bottom_names"][head]
            top_index = np.asarray([names.index(name) for name in top], dtype=int)
            bottom_index = np.asarray([names.index(name) for name in bottom], dtype=int)
            top_mean = float(fwd[top_index].mean())
            bottom_mean = float(fwd[bottom_index].mean())
            result[head] = {
                "return_ic": corr(scores, fwd),
                "volatility_risk_ic": corr(scores, -targets["volatility"]),
                "drawdown_improvement_ic": corr(scores, -targets["drawdown"]),
                "downside_ic": corr(scores, -(fwd < 0).astype(float)),
                "top_minus_bottom": top_mean - bottom_mean,
                "top_excess": top_mean - float(fwd.mean()),
                "downside_spread": float((fwd[bottom_index] < 0).mean() - (fwd[top_index] < 0).mean()),
                "net_top_minus_bottom": {
                    str(bps): top_mean - bottom_mean - prediction["turnover"][head]["gross"] * bps / 10000
                    for bps in FORWARD_COSTS_BPS
                },
            }
        end_date = total_returns.index[position + horizon]
        prediction["settlement"] = {
            "settled_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "label_start": total_returns.index[position + 1].date().isoformat(),
            "label_end": end_date.date().isoformat(),
            "metrics": result,
        }
        settled_count += 1
    return settled_count


def block_bootstrap_mean(values: list[float], *, seed: int, block: int = 12, reps: int = 5000) -> dict:
    """Circular moving-block interval and one-sided bootstrap test of mean > 0."""
    x = np.asarray(values, dtype=float)
    x = x[np.isfinite(x)]
    if not len(x):
        return {"mean": None, "ci95": [None, None], "p_positive": None, "n": 0}
    mean = float(x.mean())
    rng = np.random.default_rng(seed)
    index = _circular_block_index(len(x), min(block, len(x)), reps, rng)
    boot = x[index].mean(axis=1)
    centered = x - mean
    null_boot = centered[index].mean(axis=1)
    low, high = np.quantile(boot, [0.025, 0.975])
    p_positive = (int(np.sum(null_boot >= mean)) + 1) / (reps + 1)
    return {"mean": mean, "ci95": [float(low), float(high)], "p_positive": float(p_positive), "n": int(len(x))}


def holm_adjust(p_values: dict[str, float | None]) -> dict[str, float | None]:
    valid = sorted((p, key) for key, p in p_values.items() if p is not None)
    adjusted = {key: None for key in p_values}
    running = 0.0
    count = len(valid)
    for rank, (p, key) in enumerate(valid):
        running = max(running, min(1.0, (count - rank) * p))
        adjusted[key] = running
    return adjusted


def forward_primary_summary(ledger: dict) -> dict | None:
    settled = [item["settlement"]["metrics"] for item in ledger["predictions"] if item.get("settlement") is not None]
    if len(settled) < MIN_FORWARD_SIGNALS:
        return None
    future = block_bootstrap_mean(
        [item["future_link"]["net_top_minus_bottom"]["10"] - item["momentum_126_skip21"]["net_top_minus_bottom"]["10"] for item in settled], seed=811,
    )
    resilience_vol = block_bootstrap_mean(
        [item["resilience"]["volatility_risk_ic"] - item["low_volatility"]["volatility_risk_ic"] for item in settled], seed=812,
    )
    # Prespecified non-inferiority margin: drawdown-improvement IC no worse than -0.01.
    resilience_drawdown = block_bootstrap_mean(
        [item["resilience"]["drawdown_improvement_ic"] + 0.01 for item in settled], seed=813,
    )
    diffusion = block_bootstrap_mean(
        [item["diffusion"]["downside_spread"] - item["low_downside_frequency"]["downside_spread"] for item in settled], seed=814,
    )
    raw_p = {
        "future_link_net10": future["p_positive"],
        "resilience_joint": max(resilience_vol["p_positive"], resilience_drawdown["p_positive"]),
        "diffusion_downside": diffusion["p_positive"],
    }
    adjusted = holm_adjust(raw_p)
    return {
        "n": len(settled), "future_link_vs_momentum_net10": future,
        "resilience_volatility": resilience_vol,
        "resilience_drawdown_noninferiority": resilience_drawdown,
        "diffusion_vs_low_downside": diffusion,
        "raw_p": raw_p, "holm_adjusted_p": adjusted,
    }


def write_forward_markdown(ledger: dict, path: str) -> None:
    predictions = ledger["predictions"]
    settled = [item for item in predictions if item.get("settlement") is not None]
    pending = [item for item in predictions if item.get("settlement") is None]
    lines = [
        "# Prospective three-head holdout", "",
        f"Protocol: `{ledger['protocol']}`; SHA-256 `{ledger['config_sha256']}`.",
        f"Locked signals: **{len(predictions)}** ({len(settled)} settled, {len(pending)} pending).", "",
        "This file is append-only at the prediction level. Scores and basket membership are stored before the 21-session outcome window matures; "
        "settlements are added only after the full horizon is present in the refreshed panel.", "",
        f"Do not interpret a small number of settlements as evidence. The protocol requires at least {MIN_FORWARD_SIGNALS} non-overlapping signals and corrected uncertainty "
        "before any head is considered supported; see `backend/HEAD_PIT_PROTOCOL.md`.", "",
        "| Signal date | Status | Head | Return IC | Gross top−bottom | Net @ 10 bps | Net @ 25 bps | Downside spread |",
        "|---|---|---|---:|---:|---:|---:|---:|",
    ]
    for prediction in predictions:
        if prediction.get("settlement") is None:
            for head in FORWARD_MODEL_KEYS:
                lines.append(f"| {prediction['signal_date']} | Pending | {MODEL_LABELS[head]} | — | — | — | — | — |")
            continue
        metrics = prediction["settlement"]["metrics"]
        for head in FORWARD_MODEL_KEYS:
            item = metrics[head]
            lines.append(
                f"| {prediction['signal_date']} | Settled | {MODEL_LABELS[head]} | "
                f"{item['return_ic']:+.3f} | {item['top_minus_bottom']:+.2%} | "
                f"{item['net_top_minus_bottom']['10']:+.2%} | {item['net_top_minus_bottom']['25']:+.2%} | "
                f"{item['downside_spread']:+.2%} |"
            )
    lines.extend([
        "", "## Frozen test", "",
        f"Universe: up to {ledger['config']['universe_size']} then-current members selected by the trailing adjusted-close × reported-volume proxy; "
        f"graph window {ledger['config']['window']} sessions; {ledger['config']['horizon']}-session horizon; "
        f"top/bottom baskets of {ledger['config']['top_n']}; costs of 10/25 bps per traded dollar.", "",
        "The 21-session gap rule prevents overlapping prediction horizons. Do not change the config, model, or score definitions during this holdout. "
        "If a change is necessary, start a separately named protocol and do not combine results.", "",
        "Market-impact, borrow, and tax costs are omitted; volume proxy has split-adjustment caveats. This is a research test, not an investment recommendation.", "",
    ])
    aggregate = forward_primary_summary(ledger)
    lines.extend(["## Confirmatory readout", ""])
    if aggregate is None:
        lines.extend([
            f"Only {len(settled)} signals have settled; **no inferential conclusion is allowed yet**. The frozen protocol requires at least {MIN_FORWARD_SIGNALS} non-overlapping signals.",
            "",
        ])
    else:
        lines.extend([
            "Values are paired graph-minus-baseline differences. Intervals are 12-signal circular moving-block bootstrap 95% CIs; one-sided tests are Holm-adjusted across the three claims.", "",
            "| Primary claim | Mean [95% CI] | Holm-adjusted p | Decision at 0.05 |",
            "|---|---:|---:|---|",
        ])
        rows = [
            ("Future link − momentum, net spread @ 10 bps", aggregate["future_link_vs_momentum_net10"], "future_link_net10", True),
            ("Resilience − low-vol, with drawdown guard", aggregate["resilience_volatility"], "resilience_joint", False),
            ("Diffusion − low-downside baseline", aggregate["diffusion_vs_low_downside"], "diffusion_downside", True),
        ]
        for label, item, key, percent in rows:
            p_adj = aggregate["holm_adjusted_p"][key]
            decision = "supported" if p_adj is not None and p_adj < 0.05 else "not supported"
            formatter = ".2%" if percent else ".3f"
            lines.append(
                f"| {label} | {format(item['mean'], f'+{formatter}')} "
                f"[{format(item['ci95'][0], f'+{formatter}')}, {format(item['ci95'][1], f'+{formatter}')}] | "
                f"{p_adj:.4f} | {decision} |"
            )
        dd = aggregate["resilience_drawdown_noninferiority"]
        lines.extend([
            "", f"Resilience drawdown non-inferiority uses the frozen margin of -0.01 IC; mean(IC + 0.01) = {dd['mean']:+.4f} "
            f"[{dd['ci95'][0]:+.4f}, {dd['ci95'][1]:+.4f}].", "",
        ])
    with open(path, "w") as handle:
        handle.write("\n".join(lines))


def run_forward_only(args, prices: pd.DataFrame, membership: pd.DataFrame, logret: pd.DataFrame, total_returns: pd.DataFrame, dollar_volume: pd.DataFrame, graph_args: dict) -> None:
    """Log the current eligible signal and settle prior predictions when mature."""
    latest = logret.index[-1].normalize()
    today = pd.Timestamp.now().normalize()
    age_days = (today - latest).days
    if age_days > 7:
        raise SystemExit(
            f"Latest panel date is {latest.date()} ({age_days} days stale). Refresh prices and panel before recording a prospective signal."
        )
    snapshots = make_snapshots(
        prices, logret, membership, dollar_volume,
        universe_size=args.universe_size, window=args.window, horizon=args.horizon,
        every=args.every, graph_args=graph_args, include_latest=True,
    )
    if not snapshots or snapshots[-1]["date"].normalize() != latest:
        raise SystemExit("Could not build a point-in-time graph for the latest panel date")
    index = len(snapshots) - 1
    if index < args.min_train:
        raise SystemExit(f"Need {args.min_train} completed transitions before recording a signal")
    examples = make_link_examples(snapshots)
    scores = forward_scores(snapshots[-1], snapshots, examples, index, logret, args)
    config = forward_config(args)
    config_text = json.dumps(config, sort_keys=True, separators=(",", ":"))
    config_hash = hashlib.sha256(config_text.encode()).hexdigest()

    if os.path.exists(FORWARD_PATH):
        with open(FORWARD_PATH) as handle:
            ledger = json.load(handle)
        if ledger.get("protocol") != FORWARD_PROTOCOL or ledger.get("config_sha256") != config_hash:
            raise SystemExit(
                f"Forward ledger is locked to a different protocol/config. Preserve it and start a new ledger; do not overwrite it."
            )
    else:
        ledger = {
            "protocol": FORWARD_PROTOCOL,
            "config": config,
            "config_sha256": config_hash,
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "predictions": [],
        }

    settled_count = settle_forward_predictions(ledger, total_returns, args.horizon)
    signal_date = latest.date().isoformat()
    existing = next((item for item in ledger["predictions"] if item["signal_date"] == signal_date), None)
    message = ""
    if existing is not None:
        message = f"Signal {signal_date} is already locked; no duplicate added."
    elif any(item.get("settlement") is None for item in ledger["predictions"]):
        message = "A prior signal is still pending its full outcome window; no overlapping signal added."
    elif ledger["predictions"]:
        previous_date = pd.Timestamp(ledger["predictions"][-1]["signal_date"])
        previous_pos = logret.index.get_indexer([previous_date])[0]
        latest_pos = len(logret.index) - 1
        if previous_pos < 0 or latest_pos - previous_pos < args.horizon:
            message = f"Only {latest_pos - previous_pos if previous_pos >= 0 else 0} new sessions since the last signal; wait for {args.horizon} to keep horizons non-overlapping."
    if not existing and not message:
        names = snapshots[-1]["names"]
        recorded_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        top_names, bottom_names, turnovers = {}, {}, {}
        for head in FORWARD_MODEL_KEYS:
            order = np.argsort(-scores[head])
            top_names[head] = [names[i] for i in order[:args.top]]
            bottom_names[head] = [names[i] for i in order[-args.top:]]
            current_long = {name: 1 / args.top for name in top_names[head]}
            current_short = {name: -1 / args.top for name in bottom_names[head]}
            previous = ledger["predictions"][-1] if ledger["predictions"] else None
            if previous is None:
                long_turnover = short_turnover = 1.0
            else:
                old_long = {name: 1 / args.top for name in previous["top_names"][head]}
                old_short = {name: -1 / args.top for name in previous["bottom_names"][head]}
                long_turnover = leg_turnover(current_long, old_long)
                short_turnover = leg_turnover(current_short, old_short)
            turnovers[head] = {"long": long_turnover, "short": short_turnover, "gross": long_turnover + short_turnover}
        ledger["predictions"].append({
            "signal_date": signal_date,
            "recorded_at": recorded_at,
            "label_start_after": recorded_at[:10],
            "panel_last_date": prices.index[-1].date().isoformat(),
            "n_pit_members": snapshots[-1]["n_pit_members"],
            "n_eligible": snapshots[-1]["n_eligible"],
            "names": names,
            "scores": {head: {name: float(scores[head][i]) for i, name in enumerate(names)} for head in FORWARD_MODEL_KEYS},
            "top_names": top_names,
            "bottom_names": bottom_names,
            "turnover": turnovers,
            "settlement": None,
        })
        message = f"Locked prospective signal for {signal_date} ({len(names)} names)."
    os.makedirs(os.path.dirname(FORWARD_PATH), exist_ok=True)
    with open(FORWARD_PATH, "w") as handle:
        json.dump(ledger, handle, indent=2)
    markdown_path = os.path.splitext(FORWARD_PATH)[0] + ".md"
    write_forward_markdown(ledger, markdown_path)
    print(message)
    print(f"Newly settled signals: {settled_count}; total pending: {sum(item.get('settlement') is None for item in ledger['predictions'])}")
    print(f"Wrote {FORWARD_PATH}\nWrote {markdown_path}")


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--universe-size", type=int, default=100)
    parser.add_argument("--window", type=int, default=126)
    parser.add_argument("--horizon", type=int, default=21)
    parser.add_argument("--every", type=int, default=21)
    parser.add_argument("--min-train", type=int, default=12)
    parser.add_argument("--top", type=int, default=20)
    parser.add_argument("--min-t", type=float, default=2.5)
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--margin", type=float, default=0.05)
    parser.add_argument("--max-lag", type=int, default=3)
    parser.add_argument("--scenarios", type=int, default=20)
    parser.add_argument("--decay", type=float, default=0.5)
    parser.add_argument("--alpha", type=float, default=0.65)
    parser.add_argument("--l2", type=float, default=1.0)
    parser.add_argument("--costs-bps", type=int, nargs="+", default=[10, 25])
    parser.add_argument(
        "--rebalance-buffer", type=int, default=0,
        help="retain existing basket names while they remain within this many ranks beyond top/bottom (historical only)",
    )
    parser.add_argument("--forward-only", action="store_true", help="record a locked prospective signal and settle matured predictions")
    parser.add_argument(
        "--sandbox", action="store_true",
        help="also score pre-registered sandbox variants and write data/demo/head_pit_sandbox.json",
    )
    parser.add_argument(
        "--dump-scores", default="",
        help="write per-fold named signal scores and forward returns to this JSON path",
    )
    parser.add_argument(
        "--link-model", choices=("logistic", "lightgbm"), default="logistic",
        help="pairwise link classifier for future link (default: logistic)",
    )
    args = parser.parse_args()

    if args.rebalance_buffer < 0:
        raise SystemExit("--rebalance-buffer must be non-negative")
    if args.forward_only:
        if args.rebalance_buffer != 0:
            raise SystemExit("The locked prospective protocol does not allow a rebalance buffer; start a separately versioned protocol.")
        changed = [key for key, value in FORWARD_DEFAULTS.items() if getattr(args, key) != value]
        if changed or tuple(args.costs_bps) != FORWARD_COSTS_BPS:
            raise SystemExit(
                "Prospective protocol settings are frozen. Use default arguments; for a changed model/config, create a separately versioned protocol and ledger."
            )

    market = load_market_data(include_outcomes=True)
    prices = market["prices"].sort_index()
    prices.index = pd.to_datetime(prices.index)
    membership = market["members_all"].reindex(index=prices.index).fillna(False).astype(bool)
    logret = pd.DataFrame({name: log_returns(prices[name]) for name in prices.columns}, index=prices.index)
    total_returns = market["total_loss_returns"].reindex(index=prices.index)
    if args.forward_only:
        latest = prices.index[-1].normalize()
        age_days = (pd.Timestamp.now().normalize() - latest).days
        if age_days > 7:
            raise SystemExit(
                f"Latest panel date is {latest.date()} ({age_days} days stale). Refresh prices and panel before recording a prospective signal."
            )
    dollar_volume = load_dollar_volume(prices)
    model_keys = tuple(MODEL_KEYS) + (SANDBOX_MODEL_KEYS if args.sandbox else ())
    graph_args = {
        "max_lag": args.max_lag, "top_k": args.top_k,
        "margin": args.margin, "min_t": args.min_t,
        "top_n": args.top,
    }
    if args.forward_only:
        run_forward_only(args, prices, membership, logret, total_returns, dollar_volume, graph_args)
        return
    snapshots = make_snapshots(
        prices, logret, membership, dollar_volume,
        universe_size=args.universe_size, window=args.window,
        horizon=args.horizon, every=args.every, graph_args=graph_args,
    )
    if len(snapshots) <= args.min_train:
        raise SystemExit(f"Only {len(snapshots)} eligible point-in-time snapshots; need more than --min-train={args.min_train}")

    examples = make_link_examples(snapshots)
    # Head scores are computed from point-in-time snapshots. Link scores at t
    # train on examples[:t], whose next graph was observable by the current date.
    for index, snapshot in enumerate(snapshots):
        if index < args.min_train:
            continue
        names = snapshot["names"]
        date = snapshot["date"]
        position = logret.index.get_loc(date)
        window_returns = logret.iloc[position - args.window + 1 : position + 1].reindex(columns=names)
        snapshot["scores"] = populate_snapshot_scores(
            snapshot, snapshots, examples, index, window_returns,
            horizon=args.horizon, scenarios=args.scenarios, max_lag=args.max_lag,
            decay=args.decay, alpha=args.alpha, top_k=args.top_k, l2=args.l2,
            every=args.every, include_future_link=True,
            sandbox=args.sandbox, link_model=args.link_model,
        )

    details: list[dict] | None = [] if args.dump_scores else None
    records = evaluate(
        snapshots, examples, total_returns, top_n=args.top, horizon=args.horizon,
        min_train=args.min_train, window=args.window, scenarios=args.scenarios,
        max_lag=args.max_lag, decay=args.decay, alpha=args.alpha,
        top_k=args.top_k, l2=args.l2, costs_bps=args.costs_bps,
        rebalance_buffer=args.rebalance_buffer, model_keys=model_keys,
        details_sink=details,
    )
    if not records:
        raise SystemExit("No eligible point-in-time evaluation folds")
    if args.dump_scores and details is not None:
        dump_path = os.path.abspath(args.dump_scores)
        os.makedirs(os.path.dirname(dump_path), exist_ok=True)
        with open(dump_path, "w") as handle:
            json.dump({
                "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "horizon": args.horizon, "top_n": args.top,
                "costs_bps": args.costs_bps,
                "folds": details,
            }, handle)
        print(f"Wrote per-fold scores {dump_path}")
    summary = summarize_records(records, args.costs_bps, model_keys=model_keys)
    if args.sandbox:
        sandbox_path = os.path.join(ROOT, "data", "demo", "head_pit_sandbox.json")
        payload = {
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "protocol": "head-sandbox-v1",
            "universe_size": args.universe_size,
            "folds": len(records), "start": records[0]["date"], "end": records[-1]["date"],
            "window": args.window, "horizon": args.horizon, "every": args.every,
            "min_train": args.min_train, "top_n": args.top, "costs_bps": args.costs_bps,
            "rebalance_buffer": args.rebalance_buffer,
            "link_model": args.link_model,
            "sandbox_models": list(SANDBOX_MODEL_KEYS),
            "summary": summary, "records": records,
            "caveat": "Sandbox variants are exploratory and must be judged on the pre-registered holdout split.",
        }
        with open(sandbox_path, "w") as handle:
            json.dump(payload, handle, indent=2)
        print(f"Sandbox records: {len(records)} folds; wrote {sandbox_path}")
        return
    comparisons = historical_baseline_comparisons(records)
    equity_chart = os.path.join(LOCAL, "heads_pit_equity.png")
    make_equity_chart(records, args.costs_bps, equity_chart)
    showcase_chart = os.path.join(LOCAL, SHOWCASE_CHART_NAME)
    make_head_showcase_chart(records, summary, args.costs_bps, showcase_chart)
    coverage = [record["n_eligible"] / record["n_pit_members"] for record in records]
    as_of = snapshots[-1]["date"].date().isoformat()
    report_stem = REPORT_STEM if args.universe_size == 100 else f"{REPORT_STEM}_{args.universe_size}"
    if args.rebalance_buffer:
        report_stem += f"_buffer{args.rebalance_buffer}"
    json_path, md_path, csv_path = (report_stem + suffix for suffix in (".json", ".md", ".csv"))
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "as_of": as_of, "universe_size": args.universe_size,
        "folds": len(records), "start": records[0]["date"], "end": records[-1]["date"],
        "window": args.window, "horizon": args.horizon, "every": args.every,
        "rebalance_buffer": args.rebalance_buffer,
        "link_model": args.link_model,
        "min_train": args.min_train, "top_n": args.top, "costs_bps": args.costs_bps,
        "median_names": int(np.median([r["n_names"] for r in records])),
        "min_names": min(r["n_names"] for r in records),
        "max_names": max(r["n_names"] for r in records),
        "median_coverage": float(np.median(coverage)),
        "summary": summary, "baseline_comparisons": comparisons, "records": records,
        "future_link_variants": list(FUTURE_LINK_VARIANTS),
        "universe_summary": summary["_universe"],
        "equity_chart": os.path.relpath(equity_chart, ROOT),
        "showcase_chart": os.path.relpath(showcase_chart, ROOT),
        "significance": "one-sided Student-t p-values on per-fold means; Holm within claim families",
        "json_path": os.path.relpath(json_path, ROOT),
        "markdown_path": os.path.relpath(md_path, ROOT),
        "csv_path": os.path.relpath(csv_path, ROOT),
        "caveat": "Retrospective point-in-time screen, not a blind holdout; non-priceable PIT members cannot receive graph scores.",
    }
    os.makedirs(os.path.dirname(report_stem), exist_ok=True)
    os.makedirs(LOCAL, exist_ok=True)
    payload["robustness"] = robustness_rows(payload, str(args.costs_bps[0]))
    with open(json_path, "w") as handle:
        json.dump(payload, handle, indent=2)
    with open(md_path, "w") as handle:
        handle.write(markdown(payload))
    rows = []
    for record in records:
        for head, values in record["models"].items():
            flat = dict(values)
            for key in ("net_top_bottom", "net_top_return", "net_top_excess"):
                for bps, value in flat.pop(key, {}).items():
                    flat[f"{key}_{bps}bps"] = value
            rows.append({"date": record["date"], "head": head, "n_names": record["n_names"], **flat})
    pd.DataFrame(rows).to_csv(csv_path, index=False)
    print(f"PIT head evaluation: {len(records)} folds; {records[0]['date']} → {records[-1]['date']}; "
          f"median {payload['median_names']} names from then-current membership")
    benchmark = payload["universe_summary"]
    print(f"  {'equal-weight':<24} CAGR {benchmark['cagr']:+.2%}  Sharpe {benchmark['sharpe']:+.2f}  "
          f"maxDD {benchmark['max_drawdown']:.2%}")
    for head in MODEL_KEYS:
        item = summary[head]
        primary = str(args.costs_bps[0])
        net = item["net_top_return"][primary]
        net_excess = item["net_top_excess"][primary]
        print(f"  {head:<24} CAGR {item['long_only']['cagr']:+.2%}  "
              f"Sharpe {item['long_only']['sharpe']:+.2f}  "
              f"net CAGR {net['cagr']:+.2%}  net excess {net_excess['mean']:+.2%}/mo "
              f"(t {net_excess['t']:+.2f}, p1 {net_excess['p_one_sided']:.3f})  "
              f"gross LS {item['top_bottom_return']['mean']:+.2%}")
    print(f"Wrote {md_path}\nWrote {json_path}\nWrote {csv_path}")


if __name__ == "__main__":
    main()
