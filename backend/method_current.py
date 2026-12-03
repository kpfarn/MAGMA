"""Current state and picks for the GSB-2 + momentum/peer method menu.

This is the buy-side source of truth: it reproduces the method-menu switch
(GSB-2 event sleeve, otherwise momentum vs peer with a margin) and persists the
current legs' picks so the API can answer without recomputing the panel.

Writes:
  data/demo/method_current.json

Inputs:
  data/demo/peer_tertiary_inputs.csv      (switch state, returns)
  data/demo/lead_lag_peer_forward.json    (current peer basket)
  data/demo/buy_screener.json             (GSB-2 state + rebound basket)
  data/demo/method_menu.json              (v2/full metrics, read)
  data/panel/*.csv                        (momentum leg)
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

try:  # flat imports when run from backend/
    import frequent_signal as fs
    from graph_variants import SECTORS
    from head_pit_eval import load_dollar_volume
    from panel import load_market_data
    from peer_tertiary import _cap_picks, _sector_labels
except ImportError:  # package import
    from . import frequent_signal as fs
    from .graph_variants import SECTORS
    from .head_pit_eval import load_dollar_volume
    from .panel import load_market_data
    from .peer_tertiary import _cap_picks, _sector_labels

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
CROSS = os.path.join(ROOT, "data", "external", "market_graph_v1", "prices.csv")
INPUTS = os.path.join(DEMO, "peer_tertiary_inputs.csv")
PEER_FORWARD = os.path.join(DEMO, "lead_lag_peer_forward.json")
BUY_SCREENER = os.path.join(DEMO, "buy_screener.json")
GSB = os.path.join(DEMO, "market_graph_buy_v2.json")
METHOD_MENU = os.path.join(DEMO, "method_menu.json")
OUT = os.path.join(DEMO, "method_current.json")

MARGIN = {"v2": 0.005, "full": 0.0}
TOP_N = fs.TOP_N


def _load(path: str) -> dict:
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _leg(frame: pd.DataFrame, margin: float) -> str:
    """Reproduce switch_verify._switch's current choice."""
    peer = frame["peer_current_net"].astype(float)
    momentum = frame["momentum_risk_long_cap_net"].astype(float)
    peer_ret = peer.rolling(2).mean()
    momentum_ret = momentum.rolling(2).mean()
    raw = momentum_ret > peer_ret + margin
    choose = raw.shift(1).fillna(False)
    if str(frame["state"].iloc[-1]) == "gsb":
        return "rebound"
    return "momentum" if bool(choose.iloc[-1]) else "peer"


def _momentum_leg(prices: pd.DataFrame, members: pd.DataFrame, logret: pd.DataFrame,
                  dollar: pd.DataFrame, cross_logret: pd.DataFrame) -> dict:
    p = len(prices) - 1
    names = fs._universe(p, prices, members, logret, dollar)
    if not names:
        return {"as_of": None, "picks": [], "scores": {}}
    momentum = logret[names].iloc[p - 125 : p - 20].sum()
    vol63 = logret[names].iloc[p - 62 : p + 1].std(ddof=1).replace(0, np.nan)
    riskadj = momentum / vol63
    valid252 = logret[names].iloc[p - 251 : p + 1].notna().all(axis=0)
    risk_long = riskadj.where(valid252)
    try:
        labels = _sector_labels(p, list(names), logret, cross_logret)
    except Exception:
        labels = None
    picks = _cap_picks(risk_long, labels)
    scores = risk_long.reindex(picks).dropna()
    return {
        "as_of": pd.Timestamp(prices.index[p]).date().isoformat(),
        "picks": picks,
        "scores": {name: round(float(value), 6) for name, value in scores.items()},
    }


def main() -> None:
    frame = pd.read_csv(INPUTS, parse_dates=["date"]).sort_values("date")
    latest = frame.iloc[-1]
    method_as_of = pd.Timestamp(latest["date"]).date().isoformat()
    legs = {key: _leg(frame, margin) for key, margin in MARGIN.items()}

    peer_forward = _load(PEER_FORWARD).get("current") or {}
    peer = {
        "as_of": peer_forward.get("asof"),
        "state": peer_forward.get("state"),
        "picks": peer_forward.get("picks") or [],
        "scores": peer_forward.get("scores") or {},
    }

    screener = _load(BUY_SCREENER)
    current = screener.get("current") or {}
    baskets = current.get("baskets") or {}
    rebound = baskets.get("rebound") or {}
    rebound_leg = {
        "as_of": current.get("as_of"),
        "state": current.get("state"),
        "picks": rebound.get("top_picks") or rebound.get("picks") or [],
        "scores": {},
    }

    data = load_market_data(include_outcomes=True)
    prices = data["prices"]
    members = data["members"]
    cross = pd.read_csv(CROSS, index_col=0, parse_dates=True)
    cross_logret = np.log(cross[list(SECTORS) + ["SPY"]]).diff().reindex(prices.index)
    logret = np.log(prices.where(prices > 0)).diff()
    dollar = load_dollar_volume(prices)
    momentum = _momentum_leg(prices, members, logret, dollar, cross_logret)

    method_menu = _load(METHOD_MENU)
    methods = {item.get("key"): item for item in method_menu.get("methods") or []}

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "protocol": "gsb2-method-menu-current-v1",
        "method_inputs_as_of": method_as_of,
        "state": str(latest["state"]),
        "calm": bool(latest.get("calm")),
        "dispersion_pct": None if pd.isna(latest.get("dispersion_pct")) else round(float(latest["dispersion_pct"]), 4),
        "tertiary_rule": str(latest.get("tertiary_rule")),
        "legs": {"v2": legs["v2"], "full": legs["full"]},
        "peer": peer,
        "momentum": momentum,
        "rebound": rebound_leg,
        "gsb2": (screener.get("timing") or {}).get("current_status")
        or (_load(GSB).get("current_status") or {}),
        "method": {
            key: {
                "key": key,
                "name": item.get("name"),
                "role": item.get("role"),
                "description": item.get("description"),
                "cagr": item.get("cagr"),
                "sharpe": item.get("sharpe"),
                "maxdd": item.get("maxdd"),
                "worst_maxdd": item.get("worst_maxdd"),
            }
            for key, item in methods.items()
            if key in {"v2", "full"}
        },
        "read": "Two switches share GSB-2 timing and the rebound event sleeve: v2 risk-controlled (0.5% margin, 18% vol target) and full return-max (no margin or target). No leverage.",
        "sources": [
            "peer_tertiary_inputs.csv",
            "lead_lag_peer_forward.json",
            "buy_screener.json",
            "market_graph_buy_v2.json",
            "method_menu.json",
            "data/panel",
        ],
    }
    with open(OUT, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
    print(f"wrote {OUT}")
    print(json.dumps({
        "state": payload["state"],
        "legs": payload["legs"],
        "peer_as_of": peer["as_of"],
        "momentum_as_of": momentum["as_of"],
        "gsb2": payload["gsb2"].get("state") if isinstance(payload["gsb2"], dict) else None,
    }, indent=2))


if __name__ == "__main__":
    main()
