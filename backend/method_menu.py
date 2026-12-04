"""Build the no-leverage method menu for the dashboard and poster.

The method menu has two production methods plus simple baselines. All rows share
the GSB-2 timing and rebound event sleeve; only the gap-date allocation changes:

- risk-controlled switch: 0.5% margin + 18% vol target (default)
- return-max switch: 2-period winner, no margin, no vol target
  (aggressive / research)
- baselines: the original method baseline, peer-only gap, momentum-only gap,
  and the 0.5%-margin switch without the volatility target.

No row uses leverage. Benchmarks: same-grid SPY and daily buy-and-hold SPY.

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


def _leg_usage(frame: pd.DataFrame, series: pd.Series, margin: float) -> dict:
    """Share of periods and average daily return for GSB, momentum, and peer."""
    peer = frame["peer_current_net"].astype(float)
    momentum = frame["momentum_risk_long_cap_net"].astype(float)
    choose = (
        momentum.rolling(2).mean() > peer.rolling(2).mean() + margin
    ).shift(1).fillna(False).astype(bool)
    event = frame["state"] == "gsb"
    gap = ~event
    masks = {
        "gsb": event,
        "momentum": gap & choose,
        "peer": gap & ~choose,
    }
    total = int(len(frame))
    counts = {key: int(mask.sum()) for key, mask in masks.items()}
    returns = series.reindex(frame.index).astype(float)
    avg_period = {}
    avg_daily = {}
    for key, mask in masks.items():
        values = returns[mask].dropna()
        if values.empty:
            avg_period[key] = None
            avg_daily[key] = None
            continue
        mean = float(values.mean())
        avg_period[key] = round(mean, 6)
        avg_daily[key] = round(float((1.0 + mean) ** (1.0 / 21.0) - 1.0), 8) if 1.0 + mean > 0 else None
    return {
        "periods": total,
        "counts": counts,
        **{key: value / total for key, value in counts.items()},
        "avg_period": avg_period,
        "avg_daily": avg_daily,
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
    full = sv._switch(frame, margin=0.0)
    m5 = sv._switch(frame, margin=0.005)
    vol = m5.rolling(6).std() * np.sqrt(VOL_PERIODS)
    scale = (0.18 / vol).clip(0.0, 1.0).shift(1).fillna(1.0)
    v2 = m5 * scale

    base = frame["tertiary_final_current_net"].astype(float)
    peer = frame["peer_current_net"].astype(float)
    momentum = frame["momentum_risk_long_cap_net"].astype(float)
    event = frame["state"] == "gsb"
    gap = ~event

    def gap_allocation(sleeve: pd.Series) -> pd.Series:
        """Keep the GSB event sleeve and use one baseline on gap dates."""
        series = base.copy()
        series[gap] = sleeve[gap]
        series[event] = frame.loc[event, "existing_net"].astype(float)
        return series

    methods = [
        {
            "key": "v2",
            "name": "Risk-controlled switch (0.5% margin + 18% vol target)",
            "role": "Default · risk-controlled",
            "group": "Methods",
            "description": "0.5% margin, 18% vol target, no leverage.",
            "series": v2,
        },
        {
            "key": "full",
            "name": "Return-max switch (no margin or vol target)",
            "role": "Aggressive / research",
            "group": "Methods",
            "description": "2-period winner, no margin, no vol target.",
            "series": full,
        },
        {
            "key": "final",
            "name": "Method baseline",
            "role": "Baseline",
            "group": "Baselines",
            "description": "The original calm + low-dispersion allocation.",
            "series": base,
        },
        {
            "key": "peer",
            "name": "Peer-only gap",
            "role": "Baseline · peer-only",
            "group": "Baselines",
            "description": "Hold the peer sleeve on every non-GSB date.",
            "series": gap_allocation(peer),
        },
        {
            "key": "momentum",
            "name": "Momentum-only gap",
            "role": "Baseline · momentum-only",
            "group": "Baselines",
            "description": "Hold risk-adjusted momentum on every non-GSB date.",
            "series": gap_allocation(momentum),
        },
        {
            "key": "margin05",
            "name": "0.5% margin switch (no vol target)",
            "role": "Baseline · switch",
            "group": "Baselines",
            "description": "0.5% margin switch without the volatility target.",
            "series": m5,
        },
    ]

    curves = {item["key"]: _average_curve(frame, item["series"]) for item in methods}
    common = curves["v2"].index
    for key in curves:
        common = common.intersection(curves[key].index)

    out_methods = []
    for item in methods:
        metrics = _metrics(frame, item["series"])
        holdout = _metrics(frame, item["series"], frame["date"] >= "2024-01-01")
        cost50 = _metrics(frame, item["series"] - 0.003)
        cost100 = _metrics(frame, item["series"] - 0.008)
        curve = curves[item["key"]].reindex(common).ffill()
        usage_margin = {"v2": 0.005, "full": 0.0}
        usage = _leg_usage(frame, item["series"], usage_margin[item["key"]]) if item["key"] in usage_margin else None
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
        "dates": [str(pd.Timestamp(d).date()) for d in common],
        "methods": out_methods,
        "benchmarks": [
            {"key": "spy_grid", "name": "SPY same-grid", **spy_grid_metrics,
             "curve": [round(float(v), 0) for v in spy_grid_curve]},
            {"key": "spy_daily", "name": "SPY daily", **daily_metrics,
             "curve": [round(float(v), 0) for v in daily]},
        ],
        "read": (
            "The menu keeps the two production methods and adds simple baselines. "
            "All rows share GSB-2 timing and the rebound event sleeve; only the "
            "gap-date allocation changes. The risk-controlled switch is the "
            "default because it has the best Sharpe and the lower worst-offset "
            "drawdown. The return-max switch is the aggressive research upper "
            "bound. The peer-only, momentum-only, 0.5%-margin, and original "
            "method baseline rows are comparison baselines. No row uses leverage."
        ),
    }
    with open(OUT, "w") as handle:
        json.dump(payload, handle, indent=2)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
