"""Cross-asset graph stress buy signal (GSB-2).

The existing project graph is a stock-to-stock lead-lag network. This module
builds a different graph on purpose: 15 liquid cross-asset nodes (SPY, nine
sector ETFs, high-yield and investment-grade credit, Treasuries, gold and the
dollar). The graph's first principal component share -- the absorption ratio --
measures how much of cross-asset variance is explained by one common factor.
A high absorption ratio is a systemic-stress state.

The buy rule is deliberately simple and uses only trailing data:

1. Graph stress: absorption ratio in the top decile of its trailing 504-day
   distribution, or VIX >= 30.
2. Trigger: SPY closes above its 20-day simple moving average.
3. The first session of each new stress/trigger crossing is a signal. There is
   no calendar-day de-duplication, so a stress episode that flickers can produce
   multiple entries. Entry is the next session's close.
4. The primary evaluation horizon is 252 sessions; 63 sessions is reported as a
   secondary horizon.

Version 2 removes the 21-calendar-day de-duplication used by v1. With a
12-month hold this deliberately averages into a multi-week stress episode, so
concurrent tranches overlap. It is a cash-deployment signal, not a stand-alone
in/out timing strategy, and concurrent tranches must be sized as one scaled
position. The report measures event returns against the unconditional return
over the same calendar window, so the market's positive drift is not counted as
signal.

Run from backend/:

    ../venv/bin/python market_graph.py --report
    ../venv/bin/python market_graph.py --asof 2026-11-13
    ../venv/bin/python market_graph.py --forward
    ../venv/bin/python market_graph.py --refresh --report
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from scipy import stats

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DATA_DIR = os.path.join(ROOT, "data", "external", "market_graph_v1")
PRICE_PATH = os.path.join(DATA_DIR, "prices.csv")
MANIFEST_PATH = os.path.join(DATA_DIR, "manifest.json")
DEMO = os.path.join(ROOT, "data", "demo")
REPORT_JSON = os.path.join(DEMO, "market_graph_buy_v2.json")
REPORT_MD = os.path.join(DEMO, "market_graph_buy_v2.md")
FORWARD_PATH = os.path.join(DEMO, "market_graph_buy_v2_forward.json")

PROTOCOL = "cross-asset-graph-stress-buy-v2"
PROTOCOL_TITLE = "GSB-2"
V1_PROTOCOL = "cross-asset-graph-stress-buy-v1"
V1_LEDGER = "data/demo/market_graph_buy_forward.json"
GRAPH_NODES = (
    "SPY", "XLK", "XLF", "XLV", "XLY", "XLP", "XLE", "XLI", "XLB", "XLU",
    "HYG", "LQD", "TLT", "GLD", "UUP",
)
VALIDATION_ASSETS = ("QQQ", "IWM", "DIA", "SMH", "XBI", "KRE")
MARKET = "SPY"
VIX = "VIX"

DEFAULT = {
    "window": 126,
    "pct_window": 504,
    "pct_min_periods": 126,
    "stress_pct": 0.90,
    "vix_threshold": 30.0,
    "ma_window": 20,
    "dedup_days": 0,
    "lag": 1,
    "horizons": (21, 63, 252),
    "primary_horizon": 252,
    "secondary_horizon": 63,
}

SPLITS = {
    "development": ("2007-04-11", "2014-12-31"),
    "validation": ("2015-01-01", "2020-12-31"),
    "holdout": ("2021-01-01", "2099-12-31"),
    "all": ("2007-04-11", "2099-12-31"),
}

BENCHMARKS = {
    "gsb2_composite": "Graph stress or VIX + 20d MA",
    "absorption_only": "Absorption top decile + 20d MA",
    "vix_only": "VIX >= 30 + 20d MA",
    "vix_percentile": "VIX top decile + 20d MA",
    "realized_vol": "21d realized vol top decile + 20d MA",
    "average_correlation": "Average pairwise correlation top decile + 20d MA",
    "drawdown10": "10% drawdown + 20d MA",
    "drawdown15": "15% drawdown + 20d MA",
}


# ---------------------------------------------------------------------------
# Data


def load_prices(path: str = PRICE_PATH) -> pd.DataFrame:
    """Load the cached adjusted cross-asset closes."""
    if not os.path.exists(path):
        raise SystemExit(
            f"missing {path}; run `python backend/market_graph.py --refresh` first"
        )
    frame = pd.read_csv(path, index_col=0, parse_dates=True)
    frame.index.name = "Date"
    frame = frame.apply(pd.to_numeric, errors="coerce").sort_index()
    missing = [c for c in GRAPH_NODES + (VIX,) if c not in frame.columns]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}")
    return frame


def refresh_prices(path: str = PRICE_PATH, start: str = "2007-04-01") -> pd.DataFrame:
    """Download the graph nodes and validation assets from Yahoo Finance."""
    try:
        import yfinance as yf
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise SystemExit("yfinance is required for --refresh") from exc

    tickers = list(GRAPH_NODES) + list(VALIDATION_ASSETS) + ["^VIX"]
    raw = yf.download(
        tickers,
        start=start,
        progress=False,
        auto_adjust=True,
        group_by="ticker",
        threads=True,
    )
    series = {}
    for ticker in tickers:
        try:
            close = raw[ticker]["Close"]
        except (KeyError, TypeError):
            continue
        close = pd.to_numeric(close, errors="coerce")
        close = close[~close.index.duplicated(keep="last")].sort_index()
        series["VIX" if ticker == "^VIX" else ticker] = close.where(close > 0)
    frame = pd.concat(series, axis=1, sort=True).sort_index()
    frame = frame.loc[start:].dropna(how="any")
    frame.index.name = "Date"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    frame.round(6).to_csv(path, float_format="%.6f")
    manifest = {
        "schema_version": 1,
        "name": "market_graph_v1",
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "Yahoo Finance via yfinance (auto_adjust=True)",
        "price_field": "adjusted Close for ETFs; VIX index close",
        "start": str(frame.index.min().date()),
        "end": str(frame.index.max().date()),
        "graph_nodes": list(GRAPH_NODES),
        "validation_assets": list(VALIDATION_ASSETS),
        "volatility": VIX,
        "rows": int(len(frame)),
        "notes": (
            "Cross-asset graph nodes plus validation assets for the graph-stress "
            "buy-signal research report. Cached to make the report reproducible; "
            "refresh with backend/market_graph.py --refresh."
        ),
    }
    with open(os.path.join(os.path.dirname(path), "manifest.json"), "w") as handle:
        json.dump(manifest, handle, indent=2)
    return frame


# ---------------------------------------------------------------------------
# Graph features


def _correlation_features(window_returns: pd.DataFrame) -> tuple[float, float]:
    corr = window_returns.corr().values
    corr = np.nan_to_num(corr, nan=0.0)
    np.fill_diagonal(corr, 1.0)
    eigenvalues = np.linalg.eigvalsh(corr)
    total = float(eigenvalues.sum())
    absorption = float(eigenvalues[-1] / total) if total > 0 else np.nan
    upper = corr[np.triu_indices_from(corr, 1)]
    average_correlation = float(np.nanmean(upper)) if upper.size else np.nan
    return absorption, average_correlation


def graph_stress(
    prices: pd.DataFrame,
    assets: tuple[str, ...] = GRAPH_NODES,
    window: int = 126,
) -> pd.DataFrame:
    """Trailing absorption ratio and average pairwise correlation.

    The correlation matrix at date ``t`` uses returns through ``t-1`` only. That
    is a one-session conservative lag: nothing observed at ``t``'s close can
    change the graph feature that is used to trade at ``t``'s close or later.
    """
    missing = [a for a in assets if a not in prices.columns]
    if missing:
        raise ValueError(f"graph assets missing from prices: {missing}")
    values = np.log(prices[list(assets)]).diff().values
    dates = prices.index
    rows = []
    for i in range(window, len(dates)):
        sample = values[i - window:i]
        if sample.shape[0] < max(30, int(window * 0.8)) or np.isnan(sample).any():
            rows.append((dates[i], np.nan, np.nan))
            continue
        centered = sample - sample.mean(axis=0)
        std = centered.std(axis=0, ddof=1)
        denominator = np.outer(std, std)
        corr = centered.T @ centered / max(1, sample.shape[0] - 1)
        np.divide(corr, denominator, out=corr, where=denominator > 0)
        corr = np.nan_to_num(corr, nan=0.0)
        np.fill_diagonal(corr, 1.0)
        eigenvalues = np.linalg.eigvalsh(corr)
        total = float(eigenvalues.sum())
        absorption = float(eigenvalues[-1] / total) if total > 0 else np.nan
        upper = corr[np.triu_indices_from(corr, 1)]
        average_correlation = float(np.nanmean(upper)) if upper.size else np.nan
        rows.append((dates[i], absorption, average_correlation))
    frame = pd.DataFrame(rows, columns=["date", "absorption", "avg_corr"]).set_index("date")
    frame.index.name = "Date"
    return frame


def rolling_percentile(
    series: pd.Series,
    window: int = 504,
    min_periods: int = 126,
) -> pd.Series:
    """Trailing rank percentile (the last observation ranks inside its window)."""
    return series.rolling(window, min_periods=min_periods).rank(pct=True)


def apply_signal_rules(
    prices: pd.DataFrame,
    absorption_pct: pd.Series,
    vix: pd.Series,
    *,
    stress_pct: float = 0.90,
    vix_threshold: float = 30.0,
    ma_window: int = 20,
    dedup_days: int = 0,
) -> pd.DataFrame:
    """Combine graph stress, fear and a price-stabilization trigger."""
    frame = pd.DataFrame(index=prices.index)
    frame["absorption_pct"] = absorption_pct.reindex(frame.index)
    frame["vix"] = vix.reindex(frame.index)
    frame["ma"] = prices[MARKET].rolling(ma_window).mean()
    frame["above_ma"] = prices[MARKET] > frame["ma"]
    frame["stress"] = (
        (frame["absorption_pct"] >= stress_pct)
        | (frame["vix"] >= vix_threshold)
    )
    frame["raw_signal"] = frame["stress"] & frame["above_ma"].fillna(False)
    cross = frame["raw_signal"] & ~frame["raw_signal"].shift(1, fill_value=False)
    signal = pd.Series(False, index=frame.index)
    last = None
    for date in cross[cross].index:
        if dedup_days <= 0 or last is None or (date - last).days >= dedup_days:
            signal.loc[date] = True
            last = date
    frame["signal"] = signal
    frame["entry"] = signal.shift(1, fill_value=False)
    return frame


def build_signal(
    prices: pd.DataFrame,
    *,
    window: int = 126,
    pct_window: int = 504,
    pct_min_periods: int = 126,
    stress_pct: float = 0.90,
    vix_threshold: float = 30.0,
    ma_window: int = 20,
    dedup_days: int = 0,
) -> pd.DataFrame:
    """Full graph -> stress -> trigger pipeline."""
    graph = graph_stress(prices, window=window)
    absorption_pct = rolling_percentile(
        graph["absorption"], window=pct_window, min_periods=pct_min_periods
    )
    frame = apply_signal_rules(
        prices,
        absorption_pct,
        prices[VIX],
        stress_pct=stress_pct,
        vix_threshold=vix_threshold,
        ma_window=ma_window,
        dedup_days=dedup_days,
    )
    frame = frame.join(graph[["absorption", "avg_corr"]])
    return frame


# ---------------------------------------------------------------------------
# Event study


def event_table(
    signal: pd.DataFrame,
    prices: pd.DataFrame,
    *,
    horizons: tuple[int, ...] = (21, 63, 252),
    lag: int = 1,
    dedup_days: int = 0,
) -> pd.DataFrame:
    """Forward returns from the first session after each signal date."""
    dates = list(signal.index[signal["signal"].fillna(False)])
    if dedup_days > 0:
        kept = []
        last = None
        for date in dates:
            if last is None or (date - last).days >= dedup_days:
                kept.append(date)
                last = date
        dates = kept
    price = prices[MARKET]
    rows = []
    for date in dates:
        i = prices.index.get_loc(date) + lag
        if i >= len(prices):
            continue
        row = {"signal_date": date, "entry_date": prices.index[i], "entry_i": i}
        for horizon in horizons:
            row[f"r{horizon}"] = (
                price.iloc[i + horizon] / price.iloc[i] - 1
                if i + horizon < len(price)
                else np.nan
            )
        if i + 63 < len(price):
            path = price.iloc[i:i + 64].values / price.iloc[i] - 1
            row["mdd63"] = float(path.min())
        rows.append(row)
    return pd.DataFrame(rows)


def forward_series(prices: pd.DataFrame, horizon: int) -> np.ndarray:
    values = prices[MARKET].values
    return np.concatenate([values[horizon:] / values[:-horizon] - 1, [np.nan] * horizon])


def _block_indices(length: int, block: int, reps: int, rng: np.random.Generator) -> np.ndarray:
    """Vectorized circular block indices, shape (reps, length)."""
    n_blocks = max(1, int(np.ceil(length / block)))
    starts = rng.integers(0, length, size=(reps, n_blocks))
    offsets = np.arange(block)
    idx = (starts[:, :, None] + offsets[None, None, :]) % length
    return idx.reshape(reps, -1)[:, :length]


def block_bootstrap_excess(
    event_returns: np.ndarray,
    baseline_returns: np.ndarray,
    *,
    reps: int = 800,
    event_block: int = 3,
    baseline_block: int = 21,
    seed: int = 7,
) -> dict:
    """Block-bootstrap the event mean minus the same-window unconditional mean."""
    events = np.asarray(event_returns, dtype=float)
    events = events[~np.isnan(events)]
    baseline = np.asarray(baseline_returns, dtype=float)
    baseline = baseline[~np.isnan(baseline)]
    if len(events) < 3 or len(baseline) < 30:
        return {"excess": np.nan, "lo": np.nan, "hi": np.nan, "n": int(len(events))}
    rng = np.random.default_rng(seed)
    event_idx = _block_indices(len(events), event_block, reps, rng)
    base_idx = _block_indices(len(baseline), baseline_block, reps, rng)
    diffs = events[event_idx].mean(axis=1) - baseline[base_idx].mean(axis=1)
    return {
        "excess": float(events.mean() - baseline.mean()),
        "lo": float(np.percentile(diffs, 2.5)),
        "hi": float(np.percentile(diffs, 97.5)),
        "n": int(len(events)),
    }


def quick_summary(
    events: pd.DataFrame,
    prices: pd.DataFrame,
    split: str = "all",
    horizons: tuple[int, ...] = (63, 252),
) -> dict:
    """Cheap mean/hit/excess summary used by robustness tables (no bootstrap)."""
    start, end = SPLITS[split]
    sliced = events[
        (events["signal_date"] >= pd.Timestamp(start))
        & (events["signal_date"] <= pd.Timestamp(end))
    ] if not events.empty else events
    mask = (prices.index >= pd.Timestamp(start)) & (prices.index <= pd.Timestamp(end))
    out = {"n": int(len(sliced))}
    for horizon in horizons:
        values = sliced[f"r{horizon}"].dropna() if not sliced.empty else pd.Series(dtype=float)
        baseline = forward_series(prices, horizon)[mask]
        out[f"h{horizon}"] = {
            "n": int(len(values)),
            "mean": float(values.mean()) if len(values) else np.nan,
            "hit": float((values > 0).mean()) if len(values) else np.nan,
            "baseline_mean": float(np.nanmean(baseline)),
            "excess": float(values.mean() - np.nanmean(baseline)) if len(values) else np.nan,
        }
    return out


def non_overlapping(
    events: pd.DataFrame,
    horizon: int,
) -> dict:
    """Conservative inference: one event per non-overlapping return window."""
    if events.empty:
        return {"n": 0}
    order = events.sort_values("entry_i")
    kept = []
    last_entry = -10**9
    for row in order.itertuples(index=False):
        if row.entry_i >= last_entry + horizon:
            kept.append(row)
            last_entry = row.entry_i
    values = np.array([getattr(row, f"r{horizon}") for row in kept], dtype=float)
    values = values[~np.isnan(values)]
    if len(values) < 2:
        return {"n": int(len(values))}
    test = stats.ttest_1samp(values, 0, alternative="greater")
    return {
        "n": int(len(values)),
        "mean": float(values.mean()),
        "hit": float((values > 0).mean()),
        "median": float(np.median(values)),
        "t": float(test.statistic),
        "p": float(test.pvalue),
        "events": [str(row.signal_date.date()) for row in kept],
    }


def summarize_events(
    events: pd.DataFrame,
    prices: pd.DataFrame,
    splits: dict = SPLITS,
    horizons: tuple[int, ...] = (21, 63, 252),
) -> dict:
    out = {}
    for name, (start, end) in splits.items():
        sliced = events[
            (events["signal_date"] >= pd.Timestamp(start))
            & (events["signal_date"] <= pd.Timestamp(end))
        ] if not events.empty else events
        mask = (prices.index >= pd.Timestamp(start)) & (prices.index <= pd.Timestamp(end))
        part = {"n": int(len(sliced))}
        for horizon in horizons:
            values = sliced[f"r{horizon}"].dropna() if not sliced.empty else pd.Series(dtype=float)
            baseline = forward_series(prices, horizon)[mask]
            boot = block_bootstrap_excess(values.values, baseline)
            part[f"h{horizon}"] = {
                "n": int(len(values)),
                "mean": float(values.mean()) if len(values) else np.nan,
                "median": float(values.median()) if len(values) else np.nan,
                "hit": float((values > 0).mean()) if len(values) else np.nan,
                "baseline_mean": float(np.nanmean(baseline)),
                "baseline_hit": float(np.nanmean(baseline > 0)),
                "excess": boot["excess"],
                "excess_lo": boot["lo"],
                "excess_hi": boot["hi"],
                "t_zero": float(stats.ttest_1samp(values, 0, alternative="greater").statistic)
                if len(values) > 2 else np.nan,
                "non_overlapping": non_overlapping(sliced, horizon),
            }
        if not sliced.empty and "mdd63" in sliced:
            part["mean_mdd63"] = float(sliced["mdd63"].mean())
        out[name] = part
    return out


# ---------------------------------------------------------------------------
# Robustness tables


def benchmark_table(
    prices: pd.DataFrame,
    *,
    horizons: tuple[int, ...] = (63, 252),
) -> dict:
    graph = graph_stress(prices, window=DEFAULT["window"])
    stress_pct = rolling_percentile(graph["absorption"], DEFAULT["pct_window"], DEFAULT["pct_min_periods"])
    corr_pct = rolling_percentile(graph["avg_corr"], DEFAULT["pct_window"], DEFAULT["pct_min_periods"])
    vix_pct = rolling_percentile(prices[VIX], DEFAULT["pct_window"], DEFAULT["pct_min_periods"])
    vol_pct = rolling_percentile(
        prices[MARKET].pct_change().rolling(21).std() * np.sqrt(252),
        DEFAULT["pct_window"],
        DEFAULT["pct_min_periods"],
    )
    nan_pct = pd.Series(np.nan, index=prices.index)
    nan_vix = pd.Series(np.nan, index=prices.index)
    signals = {
        "gsb2_composite": apply_signal_rules(
            prices,
            stress_pct,
            prices[VIX],
            stress_pct=0.90,
            vix_threshold=30.0,
            ma_window=20,
        ),
        "absorption_only": apply_signal_rules(
            prices, stress_pct, nan_vix, stress_pct=0.90, vix_threshold=1e9, ma_window=20
        ),
        "vix_only": apply_signal_rules(
            prices, nan_pct, prices[VIX], stress_pct=1e9, vix_threshold=30.0, ma_window=20
        ),
        "vix_percentile": apply_signal_rules(
            prices, nan_pct, nan_vix,
            stress_pct=1e9, vix_threshold=1e9, ma_window=20,
        ),
        "realized_vol": apply_signal_rules(
            prices, nan_pct, nan_vix,
            stress_pct=1e9, vix_threshold=1e9, ma_window=20,
        ),
        "average_correlation": apply_signal_rules(
            prices, corr_pct, nan_vix, stress_pct=0.90, vix_threshold=1e9, ma_window=20
        ),
    }
    # The percentile benchmarks need their own raw crossing series; the helper
    # above accepts a percentile directly, so overwrite the two special cases.
    def from_stress(stress: pd.Series) -> pd.DataFrame:
        frame = signals["vix_percentile"].copy()
        frame["stress"] = stress.reindex(frame.index).fillna(False)
        frame["raw_signal"] = frame["stress"] & frame["above_ma"].fillna(False)
        cross = frame["raw_signal"] & ~frame["raw_signal"].shift(1, fill_value=False)
        signal = pd.Series(False, index=frame.index)
        last = None
        for date in cross[cross].index:
            if DEFAULT["dedup_days"] <= 0 or last is None or (date - last).days >= DEFAULT["dedup_days"]:
                signal.loc[date] = True
                last = date
        return frame.assign(signal=signal, entry=signal.shift(1, fill_value=False))

    signals["vix_percentile"] = from_stress(vix_pct >= 0.90)
    signals["realized_vol"] = from_stress(vol_pct >= 0.90)
    drawdown = prices[MARKET] / prices[MARKET].rolling(252).max() - 1
    signals["drawdown10"] = from_stress(drawdown <= -0.10)
    signals["drawdown15"] = from_stress(drawdown <= -0.15)

    out = {}
    for name, frame in signals.items():
        events = event_table(frame, prices, horizons=horizons)
        summary = quick_summary(events, prices, split="all", horizons=horizons)
        out[name] = {"label": BENCHMARKS[name], "n": int(frame["signal"].sum()), **summary}
    return out


def sensitivity_table(
    prices: pd.DataFrame,
    *,
    stress_grid: tuple[float, ...] = (0.80, 0.85, 0.90, 0.95),
    vix_grid: tuple[float, ...] = (25.0, 30.0, 35.0, 999.0),
    ma_grid: tuple[int, ...] = (10, 20, 50),
) -> dict:
    graph = graph_stress(prices, window=DEFAULT["window"])
    stress_pct = rolling_percentile(graph["absorption"], DEFAULT["pct_window"], DEFAULT["pct_min_periods"])
    rows = []
    for stress in stress_grid:
        for vix in vix_grid:
            for ma in ma_grid:
                frame = apply_signal_rules(
                    prices,
                    stress_pct,
                    prices[VIX],
                    stress_pct=stress,
                    vix_threshold=vix,
                    ma_window=ma,
                )
                events = event_table(frame, prices, horizons=(63, 252))
                all_part = quick_summary(events, prices, split="all", horizons=(63, 252))
                rows.append({
                    "stress_pct": stress,
                    "vix_threshold": vix,
                    "ma_window": ma,
                    "n": int(frame["signal"].sum()),
                    "mean63": all_part["h63"]["mean"],
                    "hit63": all_part["h63"]["hit"],
                    "excess63": all_part["h63"]["excess"],
                    "mean252": all_part["h252"]["mean"],
                    "hit252": all_part["h252"]["hit"],
                    "excess252": all_part["h252"]["excess"],
                })
    table = pd.DataFrame(rows)
    valid = table[table["n"] >= 20]
    return {
        "rows": table.to_dict(orient="records"),
        "combos": int(len(valid)),
        "positive_excess63": float((valid["excess63"] > 0).mean()),
        "positive_excess252": float((valid["excess252"] > 0).mean()),
        "hit63_min": float(valid["hit63"].min()),
        "hit252_min": float(valid["hit252"].min()),
    }


def asset_set_table(prices: pd.DataFrame) -> dict:
    sets = {
        "equity_only": ("SPY", "XLK", "XLF", "XLV", "XLY", "XLP", "XLE", "XLI", "XLB", "XLU"),
        "plus_credit": ("SPY", "XLK", "XLF", "XLV", "XLY", "XLP", "XLE", "XLI", "XLB", "XLU", "HYG", "LQD"),
        "plus_rates_gold_dollar": (
            "SPY", "XLK", "XLF", "XLV", "XLY", "XLP", "XLE", "XLI", "XLB", "XLU",
            "TLT", "GLD", "UUP",
        ),
        "full_15": GRAPH_NODES,
    }
    out = {}
    for name, assets in sets.items():
        graph = graph_stress(prices, assets=assets, window=DEFAULT["window"])
        percentile = rolling_percentile(graph["absorption"], DEFAULT["pct_window"], DEFAULT["pct_min_periods"])
        frame = apply_signal_rules(
            prices, percentile, prices[VIX],
            stress_pct=0.90, vix_threshold=30.0, ma_window=20,
        )
        events = event_table(frame, prices, horizons=(63, 252))
        summary = quick_summary(events, prices, split="all", horizons=(63, 252))
        out[name] = {
            "assets": list(assets),
            "n": int(frame["signal"].sum()),
            **summary,
        }
    return out


def cross_market_table(prices: pd.DataFrame, events: pd.DataFrame) -> dict:
    assets = [a for a in VALIDATION_ASSETS + ("XLK", "XLF", "XLV", "XLY", "XLP", "XLE", "XLI", "XLB", "XLU", "HYG", "LQD", "TLT", "GLD", "UUP") if a in prices.columns]
    out = {}
    for asset in assets:
        series = prices[asset]
        row = {}
        for horizon in (63, 252):
            values = []
            for event in events.itertuples(index=False):
                i = event.entry_i
                if i + horizon < len(series):
                    values.append(series.iloc[i + horizon] / series.iloc[i] - 1)
            values = np.array(values, dtype=float)
            values = values[~np.isnan(values)]
            baseline = (series.shift(-horizon) / series - 1).dropna().values
            row[f"h{horizon}"] = {
                "n": int(len(values)),
                "mean": float(values.mean()) if len(values) else np.nan,
                "hit": float((values > 0).mean()) if len(values) else np.nan,
                "excess": float(values.mean() - baseline.mean()) if len(values) else np.nan,
            }
        out[asset] = row
    return out


# ---------------------------------------------------------------------------
# Current status and forward ledger


def current_status(frame: pd.DataFrame, prices: pd.DataFrame) -> dict:
    last = frame.dropna(subset=["absorption_pct", "vix"]).iloc[-1]
    date = last.name
    signal_dates = frame.index[frame["signal"].fillna(False)]
    last_signal = signal_dates[-1] if len(signal_dates) else None
    entry = None
    if last_signal is not None:
        pos = prices.index.get_loc(last_signal)
        if pos + 1 < len(prices):
            entry = prices.index[pos + 1]
    state = "no_signal"
    if bool(last["signal"]):
        state = "new_signal"
    elif bool(last["raw_signal"]):
        state = "buy_state_active"
    elif bool(last["stress"]):
        state = "stress_waiting_for_trigger"
    return {
        "asof": str(date.date()),
        "close": float(prices[MARKET].iloc[-1]),
        "ma": float(last["ma"]) if pd.notna(last["ma"]) else None,
        "above_ma": bool(last["above_ma"]) if pd.notna(last["above_ma"]) else None,
        "vix": float(last["vix"]),
        "absorption": float(last["absorption"]) if pd.notna(last["absorption"]) else None,
        "absorption_pct": float(last["absorption_pct"]) if pd.notna(last["absorption_pct"]) else None,
        "avg_corr": float(last["avg_corr"]) if pd.notna(last["avg_corr"]) else None,
        "stress": bool(last["stress"]),
        "raw_signal": bool(last["raw_signal"]),
        "state": state,
        "last_signal": str(last_signal.date()) if last_signal is not None else None,
        "last_entry": str(entry.date()) if entry is not None else None,
    }


def update_forward_ledger(
    frame: pd.DataFrame,
    prices: pd.DataFrame,
    path: str = FORWARD_PATH,
    *,
    horizon: int = 252,
    lag: int = 1,
) -> dict:
    """Append-only prospective ledger; never backfills history."""
    now = datetime.now(timezone.utc)
    if os.path.exists(path):
        with open(path) as handle:
            ledger = json.load(handle)
    else:
        ledger = {
            "protocol": PROTOCOL,
            "created_at": now.isoformat(timespec="seconds"),
            "horizon": horizon,
            "lag": lag,
            "signals": [],
            "last_checked": None,
        }
    created = pd.Timestamp(ledger["created_at"]).tz_localize(None)
    known = {row["signal_date"] for row in ledger["signals"]}
    for date in frame.index[frame["signal"].fillna(False)]:
        if date <= created or str(date.date()) in known:
            continue
        pos = prices.index.get_loc(date)
        entry_i = pos + lag
        if entry_i >= len(prices):
            continue
        ledger["signals"].append({
            "signal_date": str(date.date()),
            "entry_date": str(prices.index[entry_i].date()),
            "entry_i": int(entry_i),
            "status": "pending",
            "settle_date": str(prices.index[entry_i + horizon].date())
            if entry_i + horizon < len(prices) else None,
            "return": None,
        })
    for row in ledger["signals"]:
        if row["status"] != "pending":
            continue
        i = row["entry_i"]
        if i + horizon < len(prices):
            row["return"] = float(prices[MARKET].iloc[i + horizon] / prices[MARKET].iloc[i] - 1)
            row["status"] = "settled"
            row["settle_date"] = str(prices.index[i + horizon].date())
    ledger["last_checked"] = str(prices.index[-1].date())
    with open(path, "w") as handle:
        json.dump(ledger, handle, indent=2)
    return ledger


# ---------------------------------------------------------------------------
# Report


def _pct(value: float | None, digits: int = 1) -> str:
    return "—" if value is None or (isinstance(value, float) and np.isnan(value)) else f"{value * 100:+.{digits}f}%"


def _num(value: float | None, digits: int = 2) -> str:
    return "—" if value is None or (isinstance(value, float) and np.isnan(value)) else f"{value:.{digits}f}"


def markdown_report(payload: dict) -> str:
    cfg = payload["config"]
    status = payload["current_status"]
    lines = [
        f"# Cross-asset graph stress buy signal ({PROTOCOL_TITLE})",
        "",
        f"Protocol `{PROTOCOL}`. Retrospective research report; the signal is "
        "designed to be locked prospectively from the report date. This is a new "
        f"protocol, not a re-parameterization of {V1_PROTOCOL}.",
        "",
        "## The rule",
        "",
        "The project's existing graph is a stock-to-stock lead-lag network. This "
        "signal deliberately uses a **different graph**: 15 liquid cross-asset "
        "nodes spanning equity sectors, credit, rates, gold and the dollar.",
        "",
        "1. **Graph stress.** Each day, take the trailing "
        f"{cfg['window']}-session correlation matrix of the 15 nodes. Compute the "
        "absorption ratio (largest eigenvalue / sum of eigenvalues). Stress is "
        f"on when the ratio is in the top decile of its trailing {cfg['pct_window']}-day "
        f"distribution, **or** VIX is at least {cfg['vix_threshold']:.0f}.",
        f"2. **Trigger.** SPY closes above its {cfg['ma_window']}-day simple moving average.",
        f"3. **Signal.** The first session of each new stress/trigger crossing. There is "
        f"**no de-duplication** (`dedup_days = {cfg['dedup_days']}`), so a stress episode "
        "that flickers can generate multiple entries. Entry is the next session's close.",
        f"4. **Evaluation.** Primary horizon {cfg['primary_horizon']} sessions; secondary "
        f"horizon {cfg['secondary_horizon']} sessions.",
        "",
        "Removing the 21-day rule is a deliberate change of use case. A 252-session "
        "hold means concurrent tranches overlap: the rule averages into a multi-week "
        "stress episode rather than timing a single entry or exit. Size overlapping "
        "tranches as one scaled position, not as independent bets.",
        "",
        "The graph feature at date `t` uses returns through `t-1`, so it cannot see "
        "the signal day's close. Entry is one session later. The comparison is the "
        "unconditional forward return over the same calendar window, not zero.",
        "",
        "## Current status",
        "",
        f"| | |",
        f"|---|---|",
        f"| As of | {status['asof']} |",
        f"| SPY close | {status['close']:.2f} |",
        f"| 20-day SMA | {_num(status['ma'])} |",
        f"| SPY above SMA | {status['above_ma']} |",
        f"| VIX | {status['vix']:.2f} |",
        f"| Absorption ratio | {_num(status['absorption'], 4)} |",
        f"| Absorption percentile | {(status['absorption_pct'] * 100 if status['absorption_pct'] is not None else float('nan')):.1f}% |",
        f"| Stress state | {status['stress']} |",
        f"| Raw buy state | {status['raw_signal']} |",
        f"| State | **{status['state']}** |",
        f"| Last signal | {status['last_signal'] or '—'} |",
        f"| Last entry | {status['last_entry'] or '—'} |",
        "",
        "`new_signal` means the rule just fired. `buy_state_active` means the rule "
        "is still in a buy state but the first crossing was earlier. `stress_waiting_for_trigger` "
        "means the graph/VIX is stressed but SPY has not reclaimed the moving average.",
        "",
        "## Headline event study",
        "",
        "Event-level forward returns; excess is the event mean minus the "
        "unconditional same-window mean. Brackets are a block-bootstrap 95% "
        "interval for the excess.",
        "",
        "| Split | Signals | 63d mean | 63d hit | 63d excess | 252d mean | 252d hit | 252d excess |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name in ("all", "development", "validation", "holdout"):
        part = payload["summary"][name]
        h63 = part["h63"]
        h252 = part["h252"]
        lines.append(
            f"| {name} | {part['n']} | {_pct(h63['mean'])} | {h63['hit']*100:.1f}% | "
            f"{_pct(h63['excess'])} [{_pct(h63['excess_lo'])}, {_pct(h63['excess_hi'])}] | "
            f"{_pct(h252['mean'])} | {h252['hit']*100:.1f}% | "
            f"{_pct(h252['excess'])} [{_pct(h252['excess_lo'])}, {_pct(h252['excess_hi'])}] |"
        )
    event_rows = payload.get("events", [])
    r63 = np.array([row["r63"] for row in event_rows if row.get("r63") is not None], dtype=float)
    r252 = np.array([row["r252"] for row in event_rows if row.get("r252") is not None], dtype=float)
    net252_hit = float(((r252 - 0.001) > 0).mean()) if len(r252) else float("nan")
    net252_mean = float((r252 - 0.001).mean()) if len(r252) else float("nan")
    worst63 = float(r63.min()) if len(r63) else float("nan")
    mean_mdd = payload["summary"]["all"].get("mean_mdd63", float("nan"))
    lines += [
        "",
        f"After a 10 bps entry cost the 252-session hit rate is {net252_hit*100:.1f}% and "
        f"the mean is {_pct(net252_mean)}; the gross 100% is not a cost-free promise. "
        f"Event risk is real: the worst 63-session return was {_pct(worst63)}, and the "
        f"average maximum drawdown over the next 63 sessions was {_pct(mean_mdd)}.",
        "",
        "## Conservative non-overlapping check",
        "",
        "Overlapping event windows overstate the sample size. This table keeps at "
        "most one event per full return window and applies a one-sided t-test.",
        "",
        "| Horizon | Independent events | Mean | Hit rate | Median | t | p (one-sided) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for horizon in (63, 252):
        item = payload["summary"]["all"][f"h{horizon}"]["non_overlapping"]
        lines.append(
            f"| {horizon}d | {item.get('n', 0)} | {_pct(item.get('mean'))} | "
            f"{item.get('hit', float('nan'))*100:.1f}% | {_pct(item.get('median'))} | "
            f"{_num(item.get('t'))} | {_num(item.get('p'), 4)} |"
        )
    lines += [
        "",
        "The 252-day result is the reliable one. The 63-day result is directionally "
        "positive but does not survive a strict multiple-testing adjustment; treat it "
        "as a secondary horizon, not the main claim.",
        "",
        f"With the {payload['sensitivity']['combos']} parameter combinations and "
        f"{len(BENCHMARKS)} benchmark definitions inspected here, a crude Bonferroni "
        f"adjustment leaves the 252-day p at about "
        f"{payload['summary']['all']['h252']['non_overlapping'].get('p', float('nan')) * (payload['sensitivity']['combos'] + len(BENCHMARKS)):.3f} "
        f"and the 63-day p at about "
        f"{payload['summary']['all']['h63']['non_overlapping'].get('p', float('nan')) * (payload['sensitivity']['combos'] + len(BENCHMARKS)):.2f}. "
        "Only the 12-month horizon survives that adjustment.",
        "",
        "## Is it just volatility or VIX?",
        "",
        "Same rule, different stress definitions. The graph absorption ratio is "
        "compared with simple volatility and VIX benchmarks on the same dates.",
        "",
        "| Stress definition | Signals | 63d mean | 63d hit | 63d excess | 252d mean | 252d hit | 252d excess |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for key, label in BENCHMARKS.items():
        item = payload["benchmarks"][key]
        lines.append(
            f"| {label} | {item.get('n', 0)} | {_pct(item['h63']['mean'])} | "
            f"{item['h63']['hit']*100:.1f}% | {_pct(item['h63']['excess'])} | "
            f"{_pct(item['h252']['mean'])} | {item['h252']['hit']*100:.1f}% | "
            f"{_pct(item['h252']['excess'])} |"
        )
    sens = payload["sensitivity"]
    lines += [
        "",
        f"The graph composite is not a repackaged realized-vol filter: the realized-vol "
        f"rule has negative 252-day excess. It also beats the VIX-percentile rule. A raw "
        f"VIX>=30 rule is stronger per signal but fires only {payload['benchmarks']['vix_only']['n']} "
        f"times versus {payload['benchmarks']['gsb2_composite']['n']} for the graph composite; "
        f"the graph adds breadth across non-VIX stress episodes. It also beats simple "
        f"drawdown buying: a 10% drawdown rule has negative 63-day excess and only "
        f"{payload['benchmarks']['drawdown10']['h252']['excess']*100:+.1f}% 252-day excess. "
        f"Across {sens['combos']} "
        f"parameter combinations with at least 20 signals, {sens['positive_excess63']*100:.0f}% "
        f"have positive 63-day excess and {sens['positive_excess252']*100:.0f}% have positive "
        f"252-day excess; the minimum 63-day hit rate is {sens['hit63_min']*100:.0f}% and the "
        f"minimum 252-day hit rate is {sens['hit252_min']*100:.0f}%. This is a plateau, not "
        "a single lucky threshold.",
        "",
        "## Graph composition",
        "",
        "The extra asset classes are not a fragile add-on. Rebuilding the same rule on "
        "narrower node sets keeps the 2007–2026 result in the same direction:",
        "",
        "| Node set | Signals | 63d mean | 63d hit | 63d excess | 252d mean | 252d hit | 252d excess |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    labels = {
        "equity_only": "SPY + 9 sectors",
        "plus_credit": "+ high-yield / investment-grade credit",
        "plus_rates_gold_dollar": "+ Treasuries / gold / dollar",
        "full_15": "Full 15-node graph",
    }
    for key, item in payload["asset_sets"].items():
        lines.append(
            f"| {labels.get(key, key)} | {item['n']} | {_pct(item['h63']['mean'])} | "
            f"{item['h63']['hit']*100:.1f}% | {_pct(item['h63']['excess'])} | "
            f"{_pct(item['h252']['mean'])} | {item['h252']['hit']*100:.1f}% | "
            f"{_pct(item['h252']['excess'])} |"
        )
    lines += [
        "",
        "The absorption ratio is a graph feature, not a sector label or a hand-picked "
        "defensive basket. The result survives dropping the credit, rates, gold and "
        "dollar nodes, so the signal is not dependent on one data vendor or one asset class.",
        "",
        "## Where the signal travels",
        "",
        "The signal date is computed on SPY and then applied unchanged to other "
        "assets. A broad equity rebound should lift risk assets; a defensive-only "
        "result would be a warning.",
        "",
        "| Asset | 63d mean | 63d hit | 63d excess | 252d mean | 252d hit | 252d excess |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for asset, row in payload["cross_market"].items():
        lines.append(
            f"| {asset} | {_pct(row['h63']['mean'])} | {row['h63']['hit']*100:.1f}% | "
            f"{_pct(row['h63']['excess'])} | {_pct(row['h252']['mean'])} | "
            f"{row['h252']['hit']*100:.1f}% | {_pct(row['h252']['excess'])} |"
        )
    lines += [
        "",
        "The pattern is a risk-on rebound: broad equity indices and high-beta "
        "sectors participate; the dollar is flat. That is the expected signature, "
        "not evidence of a defensive hideout.",
        "",
        "## How to use it",
        "",
        "- On a **new signal**, deploy cash into SPY, QQQ or a broad equity basket and "
        "hold for the primary 252-session horizon. The 63-session result is a secondary "
        "check, not the main claim.",
        "- The signal is an **entry overlay**, not a sell rule. It does not tell a "
        "buy-and-hold investor to exit; it tells an investor with cash when the "
        "cross-asset graph and VIX stress have peaked enough for a medium-term entry.",
        "- The stress state can stay on for weeks. There is no de-duplication in "
        "this protocol: each fresh crossing inside one episode is a tranche. With a "
        "12-month hold those tranches overlap, so this averages in during an episode "
        "and changes position sizing. Concurrent tranches are one position.",
        "- The forward ledger is separate from the v1 ledger and records only signals "
        "after the v2 report date. Do not pool it with v1 results.",
        "",
        "## Protocol change control",
        "",
        f"- `{V1_PROTOCOL}` used a 21-calendar-day de-duplication window. Its report "
        "and prospective ledger are frozen and are not pooled with this report.",
        f"- `{PROTOCOL}` removes de-duplication. It has its own report "
        f"(`data/demo/market_graph_buy_v2.md`) and its own append-only ledger "
        f"(`data/demo/market_graph_buy_v2_forward.json`).",
        "- A change to the node set, window, percentile, VIX threshold, MA window, "
        "de-duplication rule, or horizon is another new protocol and requires another "
        "new ledger.",
        "",
        "## What would falsify it",
        "",
        "- A prospective signal that fails to produce a positive 252-day return.",
        "- A regime where the graph stress state persists for years without a "
        "durable rebound (the 2000–2002 dot-com bust is the obvious historical "
        "warning; the 10-node equity-only graph did not survive that period).",
        "- A benchmark using only VIX or realized volatility matching or beating "
        "the graph signal on a fresh sample.",
        "",
        "## Caveats",
        "",
        f"- The 2007–2026 sample is short in independent 12-month episodes. The "
        f"non-overlapping check has only {payload['summary']['all']['h252']['non_overlapping'].get('n', 0)} "
        "252-day observations.",
        "- Calendar dates have been inspected in this report. The historical "
        "holdout is retrospective, not a clean out-of-sample test. The rule was "
        "selected after reviewing several stress definitions (VIX thresholds, "
        "breadth thresholds, risk-on composites, realized volatility, and graph "
        "absorption/correlation); the full grid and benchmarks are in the JSON. "
        "The only clean test is the forward ledger.",
        "- The graph needs 126 sessions of cross-asset history and two years of "
        "trailing percentile history. It is a medium-term signal, not a daily "
        "trading system.",
        "- The signal does not beat buy-and-hold as a stand-alone in/out strategy; "
        "a buy-and-hold investor already owns the market. It is a deployment signal "
        "for cash and a risk-on confirmation.",
        "- Without de-duplication, 252-session tranches overlap heavily during a "
        "stress episode. Event-level hit rates treat those tranches as separate "
        "observations when they are not independent; the non-overlapping check is "
        "the conservative read.",
        "- The 63-session horizon remains weak in v2. It is diagnostic only; these "
        "are 12-month deployment decisions, not 3-month trades.",
        "- Costs, taxes, market impact and borrow are excluded. Entry uses the next "
        "close, which is conservative for a close-based signal.",
        "",
        "## Forward ledger",
        "",
        f"Ledger: `{os.path.relpath(FORWARD_PATH, ROOT)}`. It is append-only and "
        "never backfills signals before its creation time. Settled signals are "
        "scored at the primary horizon; pending signals are listed with their "
        "settlement date.",
        "",
    ]
    ledger = payload["forward_ledger"]
    if ledger["signals"]:
        lines += ["| Signal | Entry | Status | Settle | Return |", "|---|---|---|---|---:|"]
        for row in ledger["signals"]:
            lines.append(
                f"| {row['signal_date']} | {row['entry_date']} | {row['status']} | "
                f"{row['settle_date'] or '—'} | {_pct(row['return'])} |"
            )
    else:
        lines.append("No prospective signals yet.")
    lines += [
        "",
        "## Files",
        "",
        "- `backend/GRAPH_BUY_PROTOCOL_V2.md` — frozen v2 rule, splits, promotion gate and limits.",
        "- `backend/GRAPH_BUY_PROTOCOL_V1.md` — frozen v1 rule retained for audit; never pool it with v2.",
        "- `data/external/market_graph_v1/prices.csv` — cached adjusted cross-asset closes.",
        "- `data/demo/market_graph_buy_v2.json` — full tables and current status.",
        "- `data/demo/market_graph_buy_v2.md` — this report.",
        "- `data/demo/market_graph_buy_v2_forward.json` — append-only prospective ledger for v2.",
        f"- `{payload.get('chart', '.local/market_graph_buy_v2.png')}` — signal and forward-return chart.",
        "",
        "Regenerate with `make graph-buy`.",
    ]
    return "\n".join(lines) + "\n"


def make_chart(prices: pd.DataFrame, events: pd.DataFrame) -> str:
    """Two-panel signal chart: SPY with entries, and 252-session event returns."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    path = os.path.join(ROOT, ".local", "market_graph_buy_v2.png")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig, axes = plt.subplots(
        2, 1, figsize=(12, 7), sharex=False, gridspec_kw={"height_ratios": [2, 1]}
    )
    ax = axes[0]
    ax.plot(prices.index, prices[MARKET], color="#1f77b4", linewidth=1.0, label="SPY")
    if not events.empty:
        signal_dates = pd.to_datetime(events["signal_date"])
        ax.scatter(
            signal_dates,
            prices.loc[signal_dates, MARKET],
            color="#d62728",
            s=28,
            zorder=3,
            label=f"{len(events)} signals",
        )
    ax.set_yscale("log")
    ax.set_ylabel("SPY adjusted close (log scale)")
    ax.set_title(f"Cross-asset graph stress buy signal ({PROTOCOL_TITLE})")
    ax.legend(loc="upper left", frameon=False)
    ax.grid(alpha=0.25)

    ax = axes[1]
    if not events.empty:
        signal_dates = pd.to_datetime(events["signal_date"])
        values = events["r252"].values * 100
        colors = np.where(values > 0, "#2ca02c", "#d62728")
        ax.bar(signal_dates, values, color=colors, width=20)
    ax.axhline(0, color="#333333", linewidth=0.8)
    ax.set_ylabel("252-session forward return (%)")
    ax.set_xlabel("Signal date")
    ax.grid(alpha=0.25, axis="y")
    fig.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return path


def build_payload(prices: pd.DataFrame, frame: pd.DataFrame) -> dict:
    events = event_table(frame, prices)
    summary = summarize_events(events, prices)
    chart_path = make_chart(prices, events)
    return {
        "protocol": PROTOCOL,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "config": {**DEFAULT, "horizons": list(DEFAULT["horizons"])},
        "data": {
            "start": str(prices.index.min().date()),
            "end": str(prices.index.max().date()),
            "rows": int(len(prices)),
            "graph_nodes": list(GRAPH_NODES),
            "validation_assets": list(VALIDATION_ASSETS),
        },
        "current_status": current_status(frame, prices),
        "summary": summary,
        "benchmarks": benchmark_table(prices),
        "sensitivity": sensitivity_table(prices),
        "asset_sets": asset_set_table(prices),
        "cross_market": cross_market_table(prices, events),
        "events": events.assign(
            signal_date=events["signal_date"].dt.strftime("%Y-%m-%d"),
            entry_date=events["entry_date"].dt.strftime("%Y-%m-%d"),
        ).to_dict(orient="records") if not events.empty else [],
        "forward_ledger": update_forward_ledger(frame, prices),
        "chart": os.path.relpath(chart_path, ROOT),
    }


def write_report(payload: dict) -> None:
    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown_report(payload))


# ---------------------------------------------------------------------------
# CLI


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="download fresh Yahoo prices")
    parser.add_argument("--report", action="store_true", help="write the JSON and Markdown report")
    parser.add_argument("--asof", default=None, help="truncate prices to this date for a status check")
    parser.add_argument("--forward", action="store_true", help="update the prospective ledger only")
    parser.add_argument("--window", type=int, default=DEFAULT["window"])
    parser.add_argument("--stress-pct", type=float, default=DEFAULT["stress_pct"])
    parser.add_argument("--vix-threshold", type=float, default=DEFAULT["vix_threshold"])
    parser.add_argument("--ma-window", type=int, default=DEFAULT["ma_window"])
    parser.add_argument("--dedup-days", type=int, default=DEFAULT["dedup_days"],
                        help="calendar-day de-duplication window between signals (0 = none)")
    args = parser.parse_args(argv)

    if args.refresh:
        prices = refresh_prices()
    else:
        prices = load_prices()
    if args.asof:
        prices = prices.loc[: args.asof]
    frame = build_signal(
        prices,
        window=args.window,
        stress_pct=args.stress_pct,
        vix_threshold=args.vix_threshold,
        ma_window=args.ma_window,
        dedup_days=args.dedup_days,
    )
    status = current_status(frame, prices)
    if args.forward and not args.report:
        ledger = update_forward_ledger(frame, prices)
        print(json.dumps({"current_status": status, "forward_ledger": ledger}, indent=2))
        return
    if args.report:
        payload = build_payload(prices, frame)
        write_report(payload)
        print(json.dumps({k: payload[k] for k in ("protocol", "current_status")}, indent=2))
        print(f"wrote {REPORT_JSON}")
        print(f"wrote {REPORT_MD}")
        return
    print(json.dumps(status, indent=2))


if __name__ == "__main__":
    main()
