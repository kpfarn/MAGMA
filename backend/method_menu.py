"""Build the no-leverage method menu for the dashboard and poster.

Methods share the GSB-2 timing and event sleeve. Only the gap allocation
changes:

- method baseline (simple baseline)
- risk-controlled switch: 0.5% margin + 18% vol target, no leverage (default)
- return-max switch: 2-period winner, no margin, no vol target
  (aggressive / research)

The risk-controlled switch is a volatility-scaled version of the 0.5%-margin
switch.

Benchmarks: same-grid SPY and daily buy-and-hold SPY.

The three core allocations stay in ``methods``. Additional switch, vol-target,
and blend rows are written to ``variants`` so the dashboard can offer them as
optional chart lines without changing the poster/table view.

Both drawdown reads are stored: ``maxdd`` is the mean of the five per-offset
max drawdowns and ``worst_maxdd`` is the worst (most negative) offset.

Run from backend/::

    ../venv/bin/python method_menu.py
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

try:
    import switch_verify as sv
except ImportError:
    from . import switch_verify as sv

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
INPUTS = os.path.join(DEMO, "peer_tertiary_inputs.csv")
CROSS = os.path.join(ROOT, "data", "external", "market_graph_v1", "prices.csv")
OUT = os.path.join(DEMO, "method_menu.json")
# Each row is a 21-session return on a five-week (25-session) tranche grid.
# Annualize with 252/25, not 12, so Sharpe matches peer_tertiary/poster_figures.
PERIODS = 252.0 / 25.0
# The 18% vol target was calibrated with a 12-period year; keep that scaling
# fixed so the production-v2 definition does not change when stats are fixed.
VOL_PERIODS = 12.0


def _offset_curves(frame: pd.DataFrame, series: pd.Series) -> list[pd.Series]:
    start = frame["date"].min()
    curves = []
    for offset in range(5):
        block = frame[(frame["grid"] // 5) % 5 == offset]
        if len(block) < 10:
            continue
        values = series.loc[block.index].astype(float).to_numpy()
        equity = 10_000.0 * np.cumprod(1.0 + values)
        curve = pd.Series(equity, index=pd.DatetimeIndex(block["date"]))
        curve.loc[start] = 10_000.0
        curve = curve.sort_index().resample("ME").last().ffill()
        curves.append(curve)
    if not curves:
        return []
    common = curves[0].index
    for curve in curves[1:]:
        common = common.intersection(curve.index)
    return [curve.loc[common] for curve in curves]


def _average_curve(frame: pd.DataFrame, series: pd.Series) -> pd.Series:
    curves = _offset_curves(frame, series)
    if not curves:
        return pd.Series(dtype=float)
    return pd.concat(curves, axis=1).mean(axis=1)


def _leg_usage(frame: pd.DataFrame, margin: float) -> dict:
    """Share of periods spent in GSB, momentum, and peer."""
    peer = frame["peer_current_net"].astype(float)
    momentum = frame["momentum_risk_long_cap_net"].astype(float)
    choose = (
        momentum.rolling(2).mean() > peer.rolling(2).mean() + margin
    ).shift(1).fillna(False).astype(bool)
    event = frame["state"] == "gsb"
    gap = ~event
    total = int(len(frame))
    counts = {
        "gsb": int(event.sum()),
        "momentum": int((gap & choose).sum()),
        "peer": int((gap & ~choose).sum()),
    }
    return {
        "periods": total,
        "counts": counts,
        **{key: value / total for key, value in counts.items()},
    }


def _metrics(frame: pd.DataFrame, series: pd.Series, mask: pd.Series | None = None) -> dict:
    if mask is None:
        mask = pd.Series(True, index=frame.index)
    rows = []
    for offset in range(5):
        m = mask & ((frame["grid"] // 5) % 5 == offset)
        values = series[m].astype(float).to_numpy()
        if len(values) < 5:
            continue
        equity = 10_000.0 * np.cumprod(1.0 + values)
        vol = values.std(ddof=1) * np.sqrt(PERIODS)
        sharpe = values.mean() * PERIODS / vol if vol > 0 else np.nan
        rows.append((equity[-1], sharpe, (equity / np.maximum.accumulate(equity) - 1.0).min()))
    a = np.array(rows)
    final = float(a[:, 0].mean())
    years = (frame["date"].max() - frame["date"].min()).days / 365.25
    return {
        "final": final,
        "total": final / 10_000.0 - 1.0,
        "cagr": (final / 10_000.0) ** (1.0 / years) - 1.0,
        "sharpe": float(a[:, 1].mean()),
        # Mean of the five per-offset max drawdowns, and the worst offset.
        "maxdd": float(a[:, 2].mean()),
        "worst_maxdd": float(a[:, 2].min()),
    }


def main() -> None:
    frame = pd.read_csv(INPUTS, parse_dates=["date"]).sort_values("date").reset_index(drop=True)
    base = frame["tertiary_final_current_net"].astype(float)
    peer = frame["peer_current_net"].astype(float)
    momentum = frame["momentum_risk_long_cap_net"].astype(float)
    gap = frame["state"] != "gsb"

    full = sv._switch(frame, margin=0.0)
    m5 = sv._switch(frame, margin=0.005)
    vol = m5.rolling(6).std() * np.sqrt(VOL_PERIODS)
    scale = (0.18 / vol).clip(0.0, 1.0).shift(1).fillna(1.0)
    v2 = m5 * scale

    methods = [
        {
            "key": "final",
            "name": "Method baseline",
            "role": "Baseline",
            "group": "Core",
            "description": "Calm + low dispersion momentum; otherwise peer.",
            "series": base,
        },
        {
            "key": "v2",
            "name": "Risk-controlled switch (0.5% margin + 18% vol target)",
            "role": "Default · risk-controlled",
            "group": "Core",
            "description": "0.5% margin, 18% vol target, no leverage.",
            "series": v2,
        },
        {
            "key": "full",
            "name": "Return-max switch (no margin or vol target)",
            "role": "Aggressive / research",
            "group": "Core",
            "description": "2-period winner, no margin, no vol target.",
            "series": full,
        },
    ]

    def vol_target_switch(margin: float, target: float) -> pd.Series:
        """Production-style no-leverage switch with a trailing vol target."""
        choose = (
            momentum.rolling(2).mean() > peer.rolling(2).mean() + margin
        ).shift(1).fillna(False)
        switch = base.copy()
        switch[gap] = np.where(choose[gap], momentum[gap], peer[gap])
        switch[~gap] = frame.loc[~gap, "existing_net"].astype(float)
        vol = switch.rolling(6).std() * np.sqrt(VOL_PERIODS)
        # Keep the same no-leverage cap for every variant.
        weight = (target / vol).clip(0.0, 1.0).shift(1).fillna(1.0)
        return switch * weight

    vol_full = full.rolling(6).std()
    vol_base = base.rolling(6).std()
    risk_parity_weight = (
        (1.0 / vol_full) / (1.0 / vol_full + 1.0 / vol_base)
    ).shift(1).fillna(0.5)

    variants = [
        {
            "key": "margin05",
            "name": "0.5% margin switch (no vol target)",
            "group": "Switch",
            "description": "2-period winner with a 0.5% margin; no vol target.",
            "series": m5,
        },
        {
            "key": "margin1",
            "name": "1% margin switch (no vol target)",
            "group": "Switch",
            "description": "2-period winner with a 1% margin; no vol target.",
            "series": sv._switch(frame, margin=0.01),
        },
        {
            "key": "vt0_15",
            "name": "0% margin + 15% vol target",
            "group": "Vol target",
            "description": "No switch margin, 15% trailing vol target, no leverage.",
            "series": vol_target_switch(0.0, 0.15),
        },
        {
            "key": "vt0_21",
            "name": "0% margin + 21% vol target",
            "group": "Vol target",
            "description": "No switch margin, 21% trailing vol target, no leverage.",
            "series": vol_target_switch(0.0, 0.21),
        },
        {
            "key": "vt05_15",
            "name": "0.5% margin + 15% vol target",
            "group": "Vol target",
            "description": "0.5% margin, 15% trailing vol target, no leverage.",
            "series": vol_target_switch(0.005, 0.15),
        },
        {
            "key": "vt05_21",
            "name": "0.5% margin + 21% vol target",
            "group": "Vol target",
            "description": "0.5% margin, 21% trailing vol target, no leverage.",
            "series": vol_target_switch(0.005, 0.21),
        },
        {
            "key": "vt10_15",
            "name": "1% margin + 15% vol target",
            "group": "Vol target",
            "description": "1% margin, 15% trailing vol target, no leverage.",
            "series": vol_target_switch(0.01, 0.15),
        },
        {
            "key": "vt10_18",
            "name": "1% margin + 18% vol target",
            "group": "Vol target",
            "description": "1% margin, 18% trailing vol target, no leverage.",
            "series": vol_target_switch(0.01, 0.18),
        },
        {
            "key": "vt10_21",
            "name": "1% margin + 21% vol target",
            "group": "Vol target",
            "description": "1% margin, 21% trailing vol target, no leverage.",
            "series": vol_target_switch(0.01, 0.21),
        },
        {
            "key": "blend50",
            "name": "50% Return-max / 50% baseline",
            "group": "Blend",
            "description": "Half return-max switch, half method baseline.",
            "series": 0.5 * full + 0.5 * base,
        },
        {
            "key": "blend60",
            "name": "60% Return-max / 40% baseline",
            "group": "Blend",
            "description": "60% return-max switch, 40% method baseline.",
            "series": 0.6 * full + 0.4 * base,
        },
        {
            "key": "blend75",
            "name": "75% Return-max / 25% baseline",
            "group": "Blend",
            "description": "75% return-max switch, 25% method baseline.",
            "series": 0.75 * full + 0.25 * base,
        },
        {
            "key": "riskparity",
            "name": "Inverse-vol risk parity (Return-max / baseline)",
            "group": "Blend",
            "description": "Inverse-vol blend of the return-max switch and baseline.",
            "series": risk_parity_weight * full + (1.0 - risk_parity_weight) * base,
        },
    ]

    curves = {item["key"]: _average_curve(frame, item["series"]) for item in methods}
    variant_curves = {item["key"]: _average_curve(frame, item["series"]) for item in variants}
    common = curves["v2"].index
    for key in curves:
        common = common.intersection(curves[key].index)
    for key in variant_curves:
        common = common.intersection(variant_curves[key].index)

    out_methods = []
    for item in methods:
        metrics = _metrics(frame, item["series"])
        holdout = _metrics(frame, item["series"], frame["date"] >= "2024-01-01")
        cost50 = _metrics(frame, item["series"] - 0.003)
        cost100 = _metrics(frame, item["series"] - 0.008)
        curve = curves[item["key"]].reindex(common).ffill()
        usage = (
            _leg_usage(frame, 0.005 if item["key"] == "v2" else 0.0)
            if item["key"] in {"v2", "full"} else None
        )
        out_methods.append({
            "key": item["key"],
            "name": item["name"],
            "role": item["role"],
            "group": item["group"],
            "description": item["description"],
            **metrics,
            "holdout": holdout["final"],
            "cost50": cost50["final"],
            "cost100": cost100["final"],
            "curve": [round(float(v), 0) for v in curve],
            "usage": usage,
        })

    out_variants = []
    for item in variants:
        metrics = _metrics(frame, item["series"])
        holdout = _metrics(frame, item["series"], frame["date"] >= "2024-01-01")
        cost50 = _metrics(frame, item["series"] - 0.003)
        cost100 = _metrics(frame, item["series"] - 0.008)
        curve = variant_curves[item["key"]].reindex(common).ffill()
        out_variants.append({
            "key": item["key"],
            "name": item["name"],
            "role": "Variant",
            "group": item["group"],
            "description": item["description"],
            **metrics,
            "holdout": holdout["final"],
            "cost50": cost50["final"],
            "cost100": cost100["final"],
            "curve": [round(float(v), 0) for v in curve],
        })

    spy_grid = frame["spy_return"].astype(float)
    spy_grid_metrics = _metrics(frame, spy_grid)
    spy_grid_curve = _average_curve(frame, spy_grid).reindex(common).ffill()

    cross = pd.read_csv(CROSS, index_col=0, parse_dates=True)["SPY"].dropna()
    start = frame["date"].min()
    daily_raw = 10_000.0 * cross / cross.reindex([start], method="ffill").iloc[0]
    # Drawdown must use the same window as the plotted curve. Rebasing keeps the
    # pre-2014 prices in daily_raw, so an unclipped cummax would report the 2007-09
    # GFC drawdown even though the curve starts in 2014.
    daily_window = daily_raw.loc[start:]
    daily = daily_window.resample("ME").last().reindex(common).ffill()
    years = (frame["date"].max() - frame["date"].min()).days / 365.25
    daily_final = float(daily.iloc[-1])
    daily_dd = float((daily_window / daily_window.cummax() - 1.0).min())
    daily_metrics = {
        "final": daily_final,
        "total": daily_final / 10_000.0 - 1.0,
        "cagr": (daily_final / 10_000.0) ** (1.0 / years) - 1.0,
        "maxdd": daily_dd,
        # SPY daily has no tranche offsets; both fields are the daily drawdown.
        "worst_maxdd": daily_dd,
        "dd_basis": "daily",
    }

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_end": str(frame["date"].max().date()),
        "default": "v2",
        "default_view": ["v2", "full"],
        "dates": [str(pd.Timestamp(d).date()) for d in common],
        "methods": out_methods,
        "variants": out_variants,
        "benchmarks": [
            {"key": "spy_grid", "name": "SPY same-grid", **spy_grid_metrics,
             "curve": [round(float(v), 0) for v in spy_grid_curve]},
            {"key": "spy_daily", "name": "SPY daily", **daily_metrics,
             "curve": [round(float(v), 0) for v in daily]},
        ],
        "read": (
            "All methods share GSB-2 timing and the rebound event sleeve; only "
            "the gap allocation and the optional no-leverage volatility scaling "
            "change. The risk-controlled switch is the default because it has "
            "the best Sharpe and the only materially lower worst-offset "
            "drawdown. The return-max switch is the aggressive research upper "
            "bound and the highest-CAGR allocation; the method baseline is the "
            "simplest allocation. The other switch, vol-target, and blend rows "
            "are parameter variants for comparison."
        ),
    }
    with open(OUT, "w") as handle:
        json.dump(payload, handle, indent=2)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
