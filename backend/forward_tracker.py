"""Build the dashboard forward-test tracker and research visual payload.

The tracker has two jobs:

1. show the active paper test: start date, tracked basket, and performance
   versus SPY since the start;
2. show the validation visuals: the 23 rolling 252-session windows, the
   full-history switch vs SPY curve, benchmarks, factor attribution and
   capacity.

Run from backend/::

    ../venv/bin/python forward_tracker.py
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
EXTERNAL = os.path.join(ROOT, "data", "external", "forward_tracker")
INPUTS = os.path.join(DEMO, "peer_tertiary_inputs.csv")
CROSS = os.path.join(ROOT, "data", "external", "market_graph_v1", "prices.csv")
OUT = os.path.join(DEMO, "forward_tracker.json")
LIVE_CACHE = os.path.join(EXTERNAL, "live_prices.csv")
START = "2026-11-24"
METHOD_START = "2026-11-24"


def _average_equity(frame: pd.DataFrame, column: str) -> pd.Series:
    start = frame["date"].min()
    curves = []
    for offset in range(5):
        block = frame[(frame["grid"] // 5) % 5 == offset].sort_values("date")
        if len(block) < 10:
            continue
        equity = 10_000.0 * np.cumprod(1.0 + block[column].astype(float).to_numpy())
        series = pd.Series(equity, index=pd.DatetimeIndex(block["date"]))
        series.loc[start] = 10_000.0
        series = series.sort_index().resample("ME").last().ffill()
        curves.append(series)
    common = curves[0].index
    for series in curves[1:]:
        common = common.intersection(series.index)
    return pd.concat([series.loc[common] for series in curves], axis=1).mean(axis=1)


def _live_prices(picks: list[str]) -> pd.DataFrame:
    """Daily closes for the current basket plus SPY, refreshed from yfinance."""
    os.makedirs(EXTERNAL, exist_ok=True)
    names = list(dict.fromkeys(picks + ["SPY"]))
    cached = None
    if os.path.exists(LIVE_CACHE):
        cached = pd.read_csv(LIVE_CACHE, index_col=0, parse_dates=True)
        if not set(names).issubset(cached.columns):
            cached = None
    frame = cached
    try:
        import yfinance as yf

        raw = yf.download(names, start=START, progress=False,
                          auto_adjust=True, threads=False)
        if isinstance(raw.columns, pd.MultiIndex):
            raw = raw["Close"]
        if raw is not None and not raw.empty:
            raw = raw[~raw.index.duplicated(keep="last")].sort_index()
            if cached is not None:
                raw = pd.concat([cached, raw]).sort_index()
                raw = raw[~raw.index.duplicated(keep="last")]
            raw.index.name = "Date"
            raw.to_csv(LIVE_CACHE, float_format="%.6f")
            frame = raw
    except Exception:
        pass
    if frame is None or frame.empty:
        panel = pd.read_csv(os.path.join(ROOT, "data", "panel", "adjusted_close.csv"),
                            index_col=0, parse_dates=True)
        frame = panel.reindex(columns=names).dropna(how="all")
    return frame.dropna(how="all").sort_index()


def _tracked_snapshot(snapshots: list[dict]) -> dict:
    """Return the first open paper basket, or the latest row if all settled."""
    open_snapshots = [row for row in snapshots if row.get("status") != "settled"]
    return open_snapshots[0] if open_snapshots else (snapshots[-1] if snapshots else {})


def _live_series(picks: list[str], start: str = START) -> dict:
    frame = _live_prices(picks)
    if frame.empty:
        return {"dates": [], "basket": [], "spy": [], "return": None,
                "spy_return": None, "excess": None, "as_of": None, "sessions": 0}
    # Rebase the current basket from its own snapshot date. Using a global
    # START here would rewrite the whole history every time a new basket is
    # recorded, which makes yesterday's curve look different today.
    block = frame.loc[frame.index >= pd.Timestamp(start)]
    usable = [name for name in picks if name in block.columns and block[name].notna().all()]
    if block.empty or not usable:
        return {"dates": [], "basket": [], "spy": [], "return": None,
                "spy_return": None, "excess": None, "as_of": None, "sessions": 0}
    base = block.iloc[0]
    basket = (block[usable].div(base[usable]).mean(axis=1) - 1.0) * 100.0
    spy = (block["SPY"] / base["SPY"] - 1.0) * 100.0
    return {
        "start": str(pd.Timestamp(block.index[0]).date()),
        "dates": [str(pd.Timestamp(d).date()) for d in block.index],
        "basket": [round(float(v), 3) for v in basket],
        "spy": [round(float(v), 3) for v in spy],
        "return": float(basket.iloc[-1]),
        "spy_return": float(spy.iloc[-1]),
        "excess": float(basket.iloc[-1] - spy.iloc[-1]),
        "as_of": str(pd.Timestamp(block.index[-1]).date()),
        "sessions": int(max(0, len(block) - 1)),
        "usable": usable,
    }


def _method_forward(start: str = METHOD_START) -> dict:
    """Forward marks for the two method-menu switches.

    The current method state picks the leg for each method. Both switches
    currently select the peer sleeve, so their lines can overlap until the
    switch legs diverge. The 2026-11-26 start is the requested base date; the
    first available market close after it is used.
    """
    method_path = os.path.join(DEMO, "method_current.json")
    ledger_path = os.path.join(DEMO, "lead_lag_peer_forward.json")
    if not os.path.exists(method_path):
        return {}
    with open(method_path, encoding="utf-8") as handle:
        method = json.load(handle)
    ledger = {}
    if os.path.exists(ledger_path):
        with open(ledger_path, encoding="utf-8") as handle:
            ledger = json.load(handle)

    peer_rows = [
        row for row in ledger.get("snapshots", [])
        if row.get("asof") and row["asof"] <= start and row.get("picks")
    ]
    peer_row = max(peer_rows, key=lambda row: row["asof"]) if peer_rows else None
    peer_picks = (peer_row or {}).get("picks") or (method.get("peer") or {}).get("picks") or []

    def picks_for(leg: str) -> list[str]:
        if leg == "peer":
            return list(peer_picks)
        return list((method.get(leg) or {}).get("picks") or [])

    legs = {key: (method.get("legs") or {}).get(key) or "peer" for key in ("v2", "full")}
    all_picks = list(dict.fromkeys(
        [pick for key in ("v2", "full") for pick in picks_for(legs[key])]
    ))
    if not all_picks:
        return {}
    frame = _live_prices(all_picks)
    block = frame.loc[frame.index >= pd.Timestamp(start)]
    if block.empty:
        return {}
    base = block.iloc[0]
    series = {}
    for key in ("v2", "full"):
        picks = picks_for(legs[key])
        usable = [pick for pick in picks if pick in block.columns and block[pick].notna().all()]
        if not usable:
            series[key] = []
            continue
        values = (block[usable].div(base[usable]).mean(axis=1) - 1.0) * 100.0
        series[key] = [round(float(value), 3) for value in values]
    return {
        "requested_start": start,
        "start": str(pd.Timestamp(block.index[0]).date()),
        "dates": [str(pd.Timestamp(date).date()) for date in block.index],
        "risk_control": series.get("v2", []),
        "return_max": series.get("full", []),
        "legs": legs,
        "note": "Risk control and return max use the same 2026-11-24 start as the peer-gap basket. Both switches currently select the peer leg; the risk-control volatility scale is not binding.",
    }


def _full_curve() -> dict:
    frame = pd.read_csv(INPUTS, parse_dates=["date"]).sort_values("date").reset_index(drop=True)
    raw_switch = sv._switch(frame, margin=0.005)
    vol = raw_switch.rolling(6).std() * np.sqrt(12)
    scale = (0.18 / vol).clip(0.0, 1.0).shift(1).fillna(1.0)
    frame["production_v2_net"] = raw_switch * scale
    switch = _average_equity(frame, "production_v2_net")
    final = _average_equity(frame, "tertiary_final_current_net")
    cross = pd.read_csv(CROSS, index_col=0, parse_dates=True)["SPY"].dropna()
    start = frame["date"].min()
    spy = (10_000.0 * cross / cross.reindex([start], method="ffill").iloc[0])
    spy = spy.resample("ME").last().reindex(switch.index).ffill()
    dates = [str(pd.Timestamp(d).date()) for d in switch.index]
    return {
        "dates": dates,
        "switch": [round(float(v), 0) for v in switch],
        "v2": [round(float(v), 0) for v in switch],
        "final": [round(float(v), 0) for v in final.reindex(switch.index).ffill()],
        "spy": [round(float(v), 0) for v in spy],
    }


def _figure(name: str, title: str, caption: str) -> dict:
    return {"file": name, "title": title, "caption": caption,
            "url": f"/figures/{name}"}


def main() -> None:
    with open(os.path.join(DEMO, "lead_lag_peer_forward.json")) as handle:
        ledger = json.load(handle)
    with open(os.path.join(DEMO, "market_graph_buy_v2_forward.json")) as handle:
        gsb_ledger = json.load(handle)
    with open(os.path.join(DEMO, "competitive_audit.json")) as handle:
        audit = json.load(handle)
    replay_path = os.path.join(DEMO, "peer_replay_2025-07-01.json")
    replay = {}
    if os.path.exists(replay_path):
        with open(replay_path) as handle:
            replay = json.load(handle)

    snapshots = ledger.get("snapshots", [])
    # Track the first open paper basket until it settles. The ledger appends a
    # new weekly snapshot, but those overlapping snapshots should not replace
    # the active forward-test line.
    open_snapshots = [row for row in snapshots if row.get("status") != "settled"]
    current = _tracked_snapshot(snapshots)
    picks = current.get("picks", [])
    live = _live_series(picks, current.get("asof") or START)
    method_forward = _method_forward()
    curve = _full_curve()

    tests = [
        {
            "name": "GSB-2 timing",
            "status": gsb_ledger.get("signals") and "signal" or "no signal",
            "start": gsb_ledger.get("created_at"),
            "settled": len(gsb_ledger.get("signals", [])),
            "detail": f"Started {str(gsb_ledger.get('created_at', ''))[:10]} · 252-session signal; ledger open.",
        },
        {
            "name": "GSB-2 + peer gap",
            "status": current.get("status", "pending"),
            "start": current.get("asof") or ledger.get("created_at"),
            "settled": sum(1 for row in snapshots if row.get("status") == "settled"),
            "detail": f"Tracking {current.get('asof') or START} · {len(open_snapshots)} open snapshot(s); 21-session horizon.",
        },
        {
            "name": "Risk-controlled switch (5 tranches)",
            "status": "pending",
            "start": "2026-11-27",
            "settled": 0,
            "detail": "Starts 2026-11-27 · 0.5% margin + 18% vol target; settle ~Nov-Dec 2027.",
        },
    ]

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "forward": {
            "start": live.get("start") or current.get("asof") or START,
            "status": current.get("status", "pending"),
            "state": current.get("state", "gap_peer"),
            "picks": picks,
            "live": live,
            "note": (
                "Seed snapshot; entry is the next session close."
                if current.get("seed") else
                "Tracking the first open paper basket until it settles. Later weekly "
                "snapshots remain in the ledger but do not replace this live line."
            ),
        },
        "tests": tests,
        "method_forward": method_forward,
        "replay": replay.get("summaries", {}),
        "replay_diff": replay.get("candidate_minus_existing"),
        "backward": audit.get("rolling_tranches", {}).get("history_rows", []),
        "backward_summary": audit.get("rolling_tranches", {}).get("history", {}),
        "benchmarks": audit.get("benchmarks", []),
        "attribution": audit.get("attribution", {}),
        "capacity": audit.get("capacity", {}),
        "turnover": audit.get("turnover", {}),
        "curve": curve,
        "figures": [
            _figure("fig2_result.png", "Gap-sleeve allocations vs SPY",
                    "Full-history value of $10k for the two switch allocations vs SPY."),
            _figure("fig4_peer_gap.png", "Gap sleeve tiers",
                    "Final value and average max drawdown by sleeve."),
            _figure("fig5_recommendation_pipeline.png", "Decision path",
                    "Poster-sized timing and sleeve flow."),
            _figure("fig6_method_menu.png", "Method menu",
                    "Two no-leverage switch allocations vs SPY; comparison baselines are in the dashboard table."),
            _figure("fig1_method.png", "GSB-2 method",
                    "Cross-asset absorption, stress and trigger."),
            _figure("fig3_robustness.png", "Timing robustness",
                    "48 parameter settings and non-overlapping read."),
            _figure("fig0_method.png", "Peer momentum",
                    "How the downside lead-lag sleeve is built."),
            _figure("fig7_lead_lag_architecture.png", "Lead-lag architecture",
                    "Circular lead-lag network, worked PYPL → AON example, and a settled 21d sample."),
        ],
    }
    with open(OUT, "w") as handle:
        json.dump(payload, handle, indent=2, default=float)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
