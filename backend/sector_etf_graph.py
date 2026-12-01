"""Sector-ETF → stock exposure graph for a walk-forward stock-picking test.

Sector ETF exposures are estimated from each fold's trailing returns rather than
backfilling today's sector labels. A learned return model adds ETF-network node
features to the same momentum/defensive baseline used by the v3 control.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import yfinance as yf

try:  # flat imports when run from backend/
    import future_link_v2 as v3
    from formulas import log_returns, pagerank
    from head_pit_eval import (
        baseline_scores,
        evaluate,
        forward_targets,
        load_dollar_volume,
        make_snapshots,
        paired_comparison,
        summarize_records,
    )
    from panel import load_market_data
    from sandbox_eval import deflated_sharpe, empty_log, factor_alpha, seed_trials
except ImportError:  # package import
    from . import future_link_v2 as v3
    from .formulas import log_returns, pagerank
    from .head_pit_eval import (
        baseline_scores,
        evaluate,
        forward_targets,
        load_dollar_volume,
        make_snapshots,
        paired_comparison,
        summarize_records,
    )
    from .panel import load_market_data
    from .sandbox_eval import deflated_sharpe, empty_log, factor_alpha, seed_trials


ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
EXTERNAL = os.path.join(ROOT, "data", "external")
ETF_PATH = os.path.join(EXTERNAL, "sector_etf_adjusted_close.csv")
ETF_MANIFEST = os.path.join(EXTERNAL, "sector_etf_manifest.json")
REPORT_JSON = os.path.join(DEMO, "sector_etf_graph_v1.json")
REPORT_MD = os.path.join(DEMO, "sector_etf_graph_v1.md")
LOG_PATH = os.path.join(DEMO, "experiment_log.json")
PROTOCOL = "sector-etf-exposure-graph-v1"
SECTOR_ETFS = ("XLB", "XLC", "XLE", "XLF", "XLI", "XLK", "XLP", "XLRE", "XLU", "XLV", "XLY")
MARKET_ETF = "SPY"
FACTOR_ETFS = (MARKET_ETF, *SECTOR_ETFS)
UNIVERSE_SIZE = 100
WINDOW = 126
HORIZON = 21
EVERY = 21
MIN_TRAIN = 30
TOP = 20
TOP_K = 3
FACTOR_RIDGE_ALPHA = 8.0
COSTS_BPS = (10, 25)
MODEL_KEYS = (
    "sector_baseline", "sector_graph_stack", "sector_exposure_momentum",
    "momentum_126_skip21", "low_volatility", "low_downside_frequency",
)
SPLITS = (
    ("development", "2014-08-01", "2021-12-31"),
    ("validation", "2022-01-01", "2023-12-31"),
    ("holdout", "2024-01-01", "2026-12-31"),
)


def download_etf_closes(start: pd.Timestamp, end: pd.Timestamp) -> tuple[pd.DataFrame, dict]:
    """Download auto-adjusted sector and market ETF closes with provenance."""
    os.makedirs(EXTERNAL, exist_ok=True)
    requested_end = (pd.Timestamp(end).normalize() + pd.Timedelta(days=1)).date().isoformat()
    data = yf.download(
        list(FACTOR_ETFS),
        start=pd.Timestamp(start).date().isoformat(),
        end=requested_end,
        auto_adjust=True,
        progress=False,
        threads=True,
    )
    if data.empty or "Close" not in data:
        raise RuntimeError("Yahoo Finance returned no sector ETF close data")
    closes = data["Close"].copy()
    if isinstance(closes, pd.Series):
        closes = closes.to_frame(name=FACTOR_ETFS[0])
    closes.columns = [str(column) for column in closes.columns]
    closes.index = pd.to_datetime(closes.index)
    if getattr(closes.index, "tz", None) is not None:
        closes.index = closes.index.tz_localize(None)
    closes = closes.loc[~closes.index.duplicated(keep="last")].sort_index()
    closes = closes.reindex(columns=FACTOR_ETFS)
    if MARKET_ETF not in closes or closes[MARKET_ETF].notna().sum() < WINDOW:
        raise RuntimeError("The SPY factor history is incomplete")
    closes.to_csv(ETF_PATH)
    manifest = {
        "source": "Yahoo Finance via yfinance",
        "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "price_field": "Close with auto_adjust=True",
        "requested_start": pd.Timestamp(start).date().isoformat(),
        "requested_end_exclusive": requested_end,
        "last_observation": closes.dropna(how="all").index[-1].date().isoformat(),
        "tickers": list(FACTOR_ETFS),
        "missing_observations_by_ticker": {
            ticker: int(closes[ticker].isna().sum()) for ticker in FACTOR_ETFS
        },
    }
    with open(ETF_MANIFEST, "w") as handle:
        json.dump(manifest, handle, indent=2)
    return closes, manifest


def _standardize(values: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    mean = np.nanmean(values, axis=0)
    scale = np.nanstd(values, axis=0, ddof=1)
    scale[~np.isfinite(scale) | (scale == 0)] = 1.0
    return np.nan_to_num((values - mean) / scale), mean, scale


def sector_graph_features(
    stock_returns: pd.DataFrame,
    factor_returns: pd.DataFrame,
    *,
    horizon: int = HORIZON,
    alpha: float = FACTOR_RIDGE_ALPHA,
    top_k: int = TOP_K,
) -> tuple[np.ndarray, dict]:
    """Build a trailing sector-factor exposure graph and stock node features.

    The bipartite graph has an ETF→stock edge when a trailing ridge exposure is
    positive. A stock-stock projection connects names with shared ETF exposures.
    All fitting and graph inputs end at the snapshot date.
    """
    names = list(stock_returns.columns)
    aligned = factor_returns.reindex(index=stock_returns.index)
    available = [
        ticker for ticker in FACTOR_ETFS
        if ticker in aligned and aligned[ticker].notna().all()
    ]
    if MARKET_ETF not in available:
        raise ValueError("SPY is missing from a stock feature window")
    x_raw = aligned[available].to_numpy(dtype=float)
    y_raw = stock_returns.to_numpy(dtype=float)
    x, x_mean, x_scale = _standardize(x_raw)
    y, y_mean, y_scale = _standardize(y_raw)
    coefficients = np.linalg.solve(x.T @ x + alpha * np.eye(x.shape[1]), x.T @ y)
    residual_standardized = y - x @ coefficients
    residual_returns = residual_standardized * y_scale

    factor_columns = [i for i, ticker in enumerate(available) if ticker != MARKET_ETF]
    if factor_columns:
        sector_betas = coefficients[factor_columns].T
        positive_exposure = np.maximum(sector_betas, 0.0)
        negative_exposure = np.maximum(-sector_betas, 0.0)
    else:
        sector_betas = np.zeros((len(names), 0))
        positive_exposure = sector_betas.copy()
        negative_exposure = sector_betas.copy()

    exposure_sum = positive_exposure.sum(axis=1)
    normalized = np.divide(
        positive_exposure, exposure_sum[:, None],
        out=np.zeros_like(positive_exposure), where=exposure_sum[:, None] > 0,
    )
    peers = normalized @ normalized.T
    np.fill_diagonal(peers, 0.0)
    sparse_peers = np.zeros_like(peers)
    for row in range(len(names)):
        candidates = np.flatnonzero(peers[row] > 0)
        if len(candidates) > top_k:
            candidates = candidates[np.argsort(-peers[row, candidates], kind="stable")[:top_k]]
        sparse_peers[row, candidates] = peers[row, candidates]

    factor_window = aligned[available].to_numpy(dtype=float)
    factor_momentum = factor_window[:-horizon].sum(axis=0) if len(factor_window) > horizon else factor_window.sum(axis=0)
    factor_recent = factor_window[-horizon:].sum(axis=0) if len(factor_window) >= horizon else factor_window.sum(axis=0)
    factor_volatility = np.std(factor_window, axis=0, ddof=1)
    sector_momentum = factor_momentum[factor_columns]
    sector_recent = factor_recent[factor_columns]
    sector_low_vol = -factor_volatility[factor_columns]
    spy_index = available.index(MARKET_ETF)
    relative_momentum = sector_momentum - factor_momentum[spy_index]
    weighted_momentum = normalized @ sector_momentum if factor_columns else np.zeros(len(names))
    weighted_relative = normalized @ relative_momentum if factor_columns else np.zeros(len(names))
    weighted_recent = normalized @ sector_recent if factor_columns else np.zeros(len(names))
    weighted_low_vol = normalized @ sector_low_vol if factor_columns else np.zeros(len(names))
    best_sector_momentum = (
        np.max(np.where(positive_exposure > 0, sector_momentum[None, :], -np.inf), axis=1)
        if factor_columns else np.zeros(len(names))
    )
    best_sector_momentum[~np.isfinite(best_sector_momentum)] = 0.0
    neighbor_residual = sparse_peers @ residual_returns[:-horizon].sum(axis=0) / (sparse_peers.sum(axis=1) + 1e-9)
    residual_momentum = residual_returns[:-horizon].sum(axis=0) if len(residual_returns) > horizon else residual_returns.sum(axis=0)
    residual_recent = residual_returns[-horizon:].sum(axis=0) if len(residual_returns) >= horizon else residual_returns.sum(axis=0)
    residual_volatility = residual_returns.std(axis=0)
    target_var = np.maximum(y.var(axis=0), 1e-12)
    factor_r2 = np.clip(1.0 - residual_standardized.var(axis=0) / target_var, 0.0, 1.0)

    base = baseline_scores(stock_returns, horizon=horizon)
    features = np.column_stack([
        pagerank(sparse_peers),
        sparse_peers.sum(axis=1),
        weighted_momentum,
        weighted_relative,
        weighted_recent,
        weighted_low_vol,
        best_sector_momentum,
        neighbor_residual,
        residual_momentum,
        residual_recent,
        np.asarray(base["momentum_126_skip21"], dtype=float),
        np.asarray(base["low_volatility"], dtype=float),
        np.asarray(base["low_downside_frequency"], dtype=float),
        factor_r2 - residual_volatility,
    ])
    diagnostics = {
        "available_etfs": available,
        "sector_etfs": [available[i] for i in factor_columns],
        "stable_peer_edges": int(np.count_nonzero(sparse_peers)),
        "mean_positive_exposures": float(np.mean((positive_exposure > 0).sum(axis=1))),
        "mean_negative_exposures": float(np.mean((negative_exposure > 0).sum(axis=1))),
    }
    return np.nan_to_num(features, nan=0.0, posinf=0.0, neginf=0.0), diagnostics


def markdown(payload: dict) -> str:
    lines = [
        "# Sector ETF exposure graph v1",
        "",
        f"Protocol `{PROTOCOL}`; {payload['folds']} scored folds "
        f"({payload['start']} → {payload['end']}), up to {UNIVERSE_SIZE} PIT names.",
        f"ETF factor history through {payload['etf_manifest']['last_observation']}; "
        "ETF prices are adjusted closes and all model features are trailing-only.",
        "",
        "## Fixed architecture",
        "",
        "- Sector ETF nodes are SPDR sector funds; positive trailing ridge exposures "
        "form ETF→stock links. This avoids backfilling current sector labels.",
        "- Stocks sharing sector ETF exposure form a sparse top-three peer projection.",
        "- Node features include ETF momentum, relative sector momentum, peer residual "
        "momentum, factor exposure, and the same baseline signals.",
        "- The return stack is walk-forward; its comparator uses the identical "
        "momentum/defensive baseline with the sector-graph residual omitted.",
        "- Same PIT universe, 126-session feature window, 21-session outcome, top-20 "
        "long-only portfolio, and long-turnover costs.",
        "",
        "## Paired results",
        "",
        "Difference is graph stack minus its matched baseline-only control. The "
        "holdout is already inspected by prior graph experiments, so it is exploratory.",
        "",
        "| Split | Folds | Baseline vs momentum/mo | Sector graph vs momentum/mo | Graph increment/mo (95% CI; p+) |",
        "|---|---:|---:|---:|---:|",
    ]
    for split in ("development", "validation", "holdout", "all"):
        row = payload["comparisons"][split]
        inc = row["graph_minus_baseline"]
        ci = inc["ci95"]
        lines.append(
            f"| {split} | {inc['n']} | {row['baseline_vs_momentum']['mean']:+.2%} "
            f"(p {row['baseline_vs_momentum']['p_positive']:.3f}) | "
            f"{row['graph_vs_momentum']['mean']:+.2%} "
            f"(p {row['graph_vs_momentum']['p_positive']:.3f}) | "
            f"{inc['mean']:+.2%} ([{ci[0]:+.2%}, {ci[1]:+.2%}]; p+ {inc['p_positive']:.3f}) |"
        )
    lines.extend([
        "",
        "## Portfolio diagnostics",
        "",
        "| Model | Holdout net CAGR | Net Sharpe | Max drawdown | Style alpha t | DSR |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    for model, label in (
        ("sector_baseline", "Baseline only"),
        ("sector_graph_stack", "Baseline + sector graph"),
        ("sector_exposure_momentum", "Sector exposure momentum"),
    ):
        metrics = payload["segments"]["holdout"][model]
        lines.append(
            f"| {label} | {metrics['net_cagr']:+.2%} | {metrics['net_sharpe']:+.2f} | "
            f"{metrics['net_max_drawdown']:+.2%} | "
            f"{payload['alpha'][model]['alpha_t']:+.2f} | {payload['dsr'][model]['dsr']:.3f} |"
        )
    lines.extend([
        "",
        f"Mean stock-peer edges per graph: {payload['edge_summary']['all']:.1f}. "
        f"Average positive ETF exposures per stock: {payload['exposure_summary']['positive']:.2f}; "
        f"negative exposures: {payload['exposure_summary']['negative']:.2f}.",
        "",
        "## Interpretation guardrails",
        "",
        "Sector ETF portfolios overlap their constituents, so ETF edges are a sector "
        "context graph, not independent supplier/customer evidence. The historical "
        "holdout has been inspected; do not promote a result without a separate "
        "prospective comparison.",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    market = load_market_data(include_outcomes=True)
    prices = market["prices"].sort_index()
    prices.index = pd.to_datetime(prices.index)
    membership = market["members_all"].reindex(index=prices.index).fillna(False).astype(bool)
    stock_returns = pd.DataFrame(
        {name: log_returns(prices[name]) for name in prices.columns}, index=prices.index
    )
    total_returns = market["total_loss_returns"].reindex(index=prices.index)
    etf_closes, etf_manifest = download_etf_closes(prices.index.min(), prices.index.max())
    etf_returns = pd.DataFrame(
        {ticker: log_returns(etf_closes[ticker]) for ticker in FACTOR_ETFS}, index=etf_closes.index
    )
    dollar_volume = load_dollar_volume(prices)
    graph_args = {"max_lag": 3, "top_k": TOP_K, "margin": 0.05, "min_t": 2.5, "top_n": TOP}
    snapshots = make_snapshots(
        prices, stock_returns, membership, dollar_volume,
        universe_size=UNIVERSE_SIZE, window=WINDOW, horizon=HORIZON,
        every=EVERY, graph_args=graph_args,
    )
    if len(snapshots) <= MIN_TRAIN:
        raise SystemExit(f"Need more than {MIN_TRAIN} point-in-time snapshots")

    rows = []
    for index in range(12, len(snapshots)):
        snapshot = snapshots[index]
        position = snapshot["position"]
        targets = forward_targets(total_returns, snapshot["names"], position, HORIZON)
        if targets is None:
            continue
        window_returns = stock_returns.iloc[position - WINDOW + 1 : position + 1].reindex(columns=snapshot["names"])
        window_factors = etf_returns.reindex(index=window_returns.index)
        features, diagnostics = sector_graph_features(window_returns, window_factors)
        rows.append({
            "snapshot_index": index,
            "features": features,
            "forward": np.asarray(targets["return"], dtype=float),
            "diagnostics": diagnostics,
        })
        print(
            f"sector graph {snapshot['date'].date()} "
            f"({diagnostics['stable_peer_edges']} peer edges; "
            f"{len(diagnostics['sector_etfs'])} live sector ETFs)", flush=True,
        )

    model_rows = []
    for row_index, row in enumerate(rows):
        index = row["snapshot_index"]
        if index < MIN_TRAIN or row_index < 12:
            continue
        history = rows[:row_index]
        model = v3.fit_residual_stack(
            [item["features"] for item in history],
            [item["forward"] for item in history], alpha=10.0,
        )
        snapshot = snapshots[index]
        scores = {
            "sector_baseline": v3.predict_baseline_only(model, row["features"]),
            "sector_graph_stack": v3.predict_residual_stack(model, row["features"]),
            "sector_exposure_momentum": row["features"][:, 2],
        }
        pos = snapshot["position"]
        window_returns = stock_returns.iloc[pos - WINDOW + 1 : pos + 1].reindex(columns=snapshot["names"])
        base = baseline_scores(window_returns, HORIZON)
        scores["momentum_126_skip21"] = base["momentum_126_skip21"]
        scores["low_volatility"] = base["low_volatility"]
        scores["low_downside_frequency"] = base["low_downside_frequency"]
        snapshot["scores"] = scores
        model_rows.append({
            "date": snapshot["date"].date().isoformat(),
            "adjacency_edges": row["diagnostics"]["stable_peer_edges"],
            "positive_exposures": row["diagnostics"]["mean_positive_exposures"],
            "negative_exposures": row["diagnostics"]["mean_negative_exposures"],
        })

    records = evaluate(
        snapshots, [], total_returns,
        top_n=TOP, horizon=HORIZON, min_train=MIN_TRAIN,
        window=WINDOW, scenarios=20, max_lag=3, decay=0.5,
        alpha=0.65, top_k=TOP_K, l2=1.0, costs_bps=list(COSTS_BPS),
        model_keys=MODEL_KEYS,
    )
    if not records:
        raise SystemExit("No sector-graph walk-forward records were produced")
    parts = {
        split: [row for row in records if start <= row["date"] <= end]
        for split, start, end in SPLITS
    }
    comparisons = {}
    sets = [*parts.items(), ("all", records)]
    for offset, (split, subset) in enumerate(sets):
        comparisons[split] = {
            "baseline_vs_momentum": paired_comparison(
                subset, "sector_baseline", "momentum_126_skip21",
                "net_top_return", "10", seed=61000 + offset * 3,
            ),
            "graph_vs_momentum": paired_comparison(
                subset, "sector_graph_stack", "momentum_126_skip21",
                "net_top_return", "10", seed=61001 + offset * 3,
            ),
            "graph_minus_baseline": paired_comparison(
                subset, "sector_graph_stack", "sector_baseline",
                "net_top_return", "10", seed=61002 + offset * 3,
            ),
            "sector_momentum_minus_baseline": paired_comparison(
                subset, "sector_exposure_momentum", "sector_baseline",
                "net_top_return", "10", seed=61003 + offset * 3,
            ),
        }

    log = json.load(open(LOG_PATH)) if os.path.exists(LOG_PATH) else empty_log()
    log = seed_trials(log)
    known = {trial["id"] for trial in log["trials"]}
    for identifier, key, label in (
        ("sector_etf_graph_v1:stack", "sector_graph_stack", "Sector ETF exposure graph + baseline"),
        ("sector_etf_graph_v1:raw_momentum", "sector_exposure_momentum", "Sector ETF exposure momentum"),
    ):
        if identifier in known:
            continue
        values = np.asarray([row["models"][key]["net_top_excess"]["10"] for row in records])
        log["trials"].append({
            "id": identifier, "family": "sector_etf_graph_v1", "scope": "sector_etf_graph_v1",
            "model": key, "label": label, "folds": len(values),
            "sharpe": float(values.mean() / values.std(ddof=1)) if len(values) > 2 and values.std(ddof=1) > 0 else 0.0,
            "mean_excess": float(values.mean()),
        })
    trial_sharpes = [float(trial["sharpe"]) for trial in log["trials"]]
    holdout = parts["holdout"]
    candidate_models = ("sector_baseline", "sector_graph_stack", "sector_exposure_momentum")
    alpha_results = {key: factor_alpha(holdout, key) for key in candidate_models}
    dsr_results = {
        key: deflated_sharpe(
            np.asarray([row["models"][key]["net_top_excess"]["10"] for row in holdout]), trial_sharpes
        )
        for key in candidate_models
    }
    segment_data = {
        split: {
            key: v3.segment_metrics(subset, key, seed=62000 + split_index * 10 + model_index)
            for model_index, key in enumerate(candidate_models)
        }
        for split_index, (split, subset) in enumerate(parts.items())
    }
    summarize = summarize_records(records, list(COSTS_BPS), model_keys=MODEL_KEYS)
    payload = {
        "protocol": PROTOCOL,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "folds": len(records), "start": records[0]["date"], "end": records[-1]["date"],
        "universe": UNIVERSE_SIZE,
        "parameters": {
            "window": WINDOW, "horizon": HORIZON, "top_n": TOP, "top_k": TOP_K,
            "factor_ridge_alpha": FACTOR_RIDGE_ALPHA, "costs_bps": list(COSTS_BPS),
        },
        "etf_manifest": etf_manifest,
        "comparisons": comparisons,
        "segments": segment_data,
        "alpha": alpha_results,
        "dsr": dsr_results,
        "summary": summarize,
        "trial_count": len(log["trials"]),
        "edge_summary": {
            "all": float(np.mean([row["adjacency_edges"] for row in model_rows])),
            "development": float(np.mean([row["adjacency_edges"] for row in model_rows if row["date"] <= "2021-12-31"])),
            "validation": float(np.mean([row["adjacency_edges"] for row in model_rows if "2022-01-01" <= row["date"] <= "2023-12-31"])),
            "holdout": float(np.mean([row["adjacency_edges"] for row in model_rows if row["date"] >= "2024-01-01"])),
        },
        "exposure_summary": {
            "positive": float(np.mean([row["positive_exposures"] for row in model_rows])),
            "negative": float(np.mean([row["negative_exposures"] for row in model_rows])),
        },
        "records": records,
    }
    os.makedirs(DEMO, exist_ok=True)
    with open(LOG_PATH, "w") as handle:
        json.dump(log, handle, indent=2)
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2)
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown(payload))
    print(f"Sector ETF graph: {len(records)} folds; {len(log['trials'])} logged trials")
    for split in ("development", "validation", "holdout", "all"):
        row = comparisons[split]["graph_minus_baseline"]
        raw = comparisons[split]["sector_momentum_minus_baseline"]
        print(
            f"  {split:<12} graph stack {row['mean']:+.2%}/mo (p+ {row['p_positive']:.3f}); "
            f"raw sector-momentum delta {raw['mean']:+.2%}/mo (p+ {raw['p_positive']:.3f})",
            flush=True,
        )
    print(f"Wrote {REPORT_MD}\nWrote {REPORT_JSON}")


if __name__ == "__main__":
    main()
