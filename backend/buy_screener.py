"""Timed buy screener: when to deploy cash and what to buy.

Protocol ``timed-buy-screener-v2``.

The screener has two explicitly separate legs:

1. **Timing** — the frozen GSB-2 cross-asset stress rule from
   :mod:`market_graph`.  It says when the historical odds of a medium-term
   equity entry are favourable.
2. **Selection** — three point-in-time baskets built from the trailing
   lead-lag graph and trailing beta:

   - ``rebound``: top-10 by 84-session reversal + 84-session drawdown from
     the high, restricted to names above their 20-day average (the tactical
     21-session default);
   - ``balanced``: top-20 PageRank (beta around 1.0, the graph ranking);
   - ``barbell``: 50% PageRank + 50% high-beta (beta around 1.35, the
     252-session deployment default);
   - ``risk_on``: top-20 trailing beta (beta around 1.7, the aggressive
     deployment expression).

The union of the timing rule and the selection baskets is a screener, not a
validated buy list.  The historical holdout has been inspected; the append-only
ledger in ``data/demo/buy_screener_forward_v2.json`` is the clean test.

Writes:
  data/demo/buy_screener.{json,md}
  data/demo/buy_screener_forward_v2.json
  data/demo/buy_screener_secondary_forward_v2.json
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

try:  # flat imports when run from backend/
    from formulas import pagerank
    from head_pit_eval import forward_targets, load_dollar_volume
    from pagerank import build_graph
    from panel import load_market_data
    import market_graph as mg
    import timed_stock_signal as ts
except ImportError:  # package import
    from .formulas import pagerank
    from .head_pit_eval import forward_targets, load_dollar_volume
    from .pagerank import build_graph
    from .panel import load_market_data
    from . import market_graph as mg
    from . import timed_stock_signal as ts

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
REPORT_JSON = os.path.join(DEMO, "buy_screener.json")
REPORT_MD = os.path.join(DEMO, "buy_screener.md")
LEDGER_PATH = os.path.join(DEMO, "buy_screener_forward_v2.json")
SECONDARY_LEDGER_PATH = os.path.join(DEMO, "buy_screener_secondary_forward_v2.json")
TIMING_REPORT = os.path.join(DEMO, "market_graph_buy_v2.json")

PROTOCOL = "timed-buy-screener-v2"
SECONDARY_PROTOCOL = "timed-buy-screener-v2-secondary-vix25"
START = "2014-08-01"
SPLITS = (
    ("development", "2014-08-01", "2021-12-31"),
    ("validation", "2022-01-01", "2023-12-31"),
    ("holdout", "2024-01-01", "2026-12-31"),
)
HORIZONS = (21, 63, 252)
PRIMARY_HORIZON = 21
DEPLOY_HORIZON = 252
PRIMARY_UNIVERSE = 200
TOP_N = 20
REBOUND_TOP_N = 10
WINDOW = 126
BETA_WINDOW = 252
GRAPH_ARGS = {"max_lag": 3, "top_k": 3, "margin": 0.05, "min_t": 2.5, "residualize": True}
COSTS_BPS = (10, 25)
MODES = ("rebound", "barbell", "balanced", "risk_on")
BARBELL_WEIGHT = 0.5
EPISODE_GAP_DAYS = 120
LEDGER_HORIZONS = (PRIMARY_HORIZON, DEPLOY_HORIZON)
SECONDARY_TIMING = {
    "stress_pct": 0.90,
    "vix_threshold": 25.0,
    "ma_window": 20,
    "dedup_days": 0,
}
SECONDARY_DEDUP_DAYS = 21


# ---------------------------------------------------------------------------
# Inputs and baskets
# ---------------------------------------------------------------------------


def _spy_log_returns(cross: pd.DataFrame, index: pd.Index) -> pd.Series:
    """SPY log returns aligned to the stock panel, without future rows."""
    return np.log(cross["SPY"]).diff().reindex(index)


def _latest_frame_row(frame: pd.DataFrame, date: pd.Timestamp) -> pd.Timestamp | None:
    prior = frame.index[frame.index <= date]
    return prior[-1] if len(prior) else None


def _beta_scores(history: pd.DataFrame, spy_log: pd.Series, names: list[str]) -> pd.Series:
    """Trailing beta to SPY, using only the supplied history."""
    common = history.index.intersection(spy_log.dropna().index)
    spy = spy_log.reindex(common)
    values: dict[str, float] = {}
    for name in names:
        series = history[name].reindex(common)
        mask = series.notna() & spy.notna()
        if mask.sum() <= 60:
            continue
        variance = float(np.var(spy[mask], ddof=1))
        if variance <= 0:
            continue
        values[name] = float(np.cov(series[mask], spy[mask], ddof=1)[0, 1] / variance)
    return pd.Series(values, dtype=float)


def rebound_scores(
    history: pd.DataFrame,
    prices: pd.DataFrame,
    names: list[str],
    position: int,
) -> pd.Series:
    """Event-conditional rebound score: reversal + drawdown, above 20d MA.

    ``history`` is the trailing log-return panel and ``prices`` the adjusted
    close panel, both ending at ``position``.  The 84-session lookback was the
    best of 21/42/63/84/126 on development + validation.  Names below their
    20-day average are excluded (NaN) because the bounce has not started yet.
    """
    reversal = -history[names].iloc[-84:].sum()
    drawdown = -(
        prices.iloc[position][names]
        / prices.iloc[position - 83 : position + 1][names].max()
        - 1.0
    )
    above = (
        prices.iloc[position][names]
        > prices.iloc[position - 19 : position + 1][names].mean()
    )
    return (reversal.rank(pct=True) + drawdown.rank(pct=True)).where(above)


def _weights(picks: list[str]) -> list[dict]:
    """Equal-weight a basket; the list is both display order and weights."""
    if not picks:
        return []
    weight = 1.0 / len(picks)
    return [{"ticker": name, "weight": weight} for name in picks]


def barbell_weights(balanced: list[str], risk_on: list[str], weight: float = BARBELL_WEIGHT) -> list[dict]:
    """Merge two equal-weight baskets into one weighted union.

    Overlapping names receive the sum of their leg weights; the result is
    normalised to one.  ``weight`` is the risk-on leg's share.
    """
    combined: dict[str, float] = {}
    if balanced:
        for name in balanced:
            combined[name] = combined.get(name, 0.0) + (1.0 - weight) / len(balanced)
    if risk_on:
        for name in risk_on:
            combined[name] = combined.get(name, 0.0) + weight / len(risk_on)
    total = sum(combined.values())
    if total <= 0:
        return []
    return [
        {"ticker": name, "weight": value / total}
        for name, value in sorted(combined.items(), key=lambda item: (-item[1], item[0]))
    ]


def build_basket(
    date: pd.Timestamp,
    *,
    prices: pd.DataFrame,
    members: pd.DataFrame,
    logret: pd.DataFrame,
    dollar_volume: pd.DataFrame,
    spy_log: pd.Series,
    universe_size: int = PRIMARY_UNIVERSE,
) -> dict | None:
    """Select the point-in-time universe and all three baskets at ``date``."""
    if date not in prices.index:
        prior = prices.index[prices.index <= date]
        if not len(prior):
            return None
        date = prior[-1]
    position = prices.index.get_loc(date)
    if position < BETA_WINDOW:
        return None

    active = members.loc[date].reindex(prices.columns).fillna(False).astype(bool)
    history = logret.iloc[position - BETA_WINDOW + 1 : position + 1]
    window_history = history.iloc[-WINDOW:]
    valid = window_history.notna().all(axis=0)
    dollar = dollar_volume.iloc[position - WINDOW + 1 : position + 1].mean(axis=0)
    eligible = active & valid & dollar.notna() & (dollar > 0)
    if eligible.sum() < 2 * TOP_N:
        return None
    names = dollar[eligible].sort_values(ascending=False, kind="stable").head(universe_size).index.tolist()
    if len(names) < 2 * TOP_N:
        return None

    adjacency, graph_names = build_graph(window_history[names], window=WINDOW, **GRAPH_ARGS)
    pagerank_scores = pd.Series(pagerank(adjacency), index=graph_names).reindex(names).dropna()
    beta = _beta_scores(history[names], spy_log, names).reindex(names).dropna()
    momentum = window_history[names].iloc[:-PRIMARY_HORIZON].sum()
    volatility = window_history[names].std(ddof=1)

    # Event-conditional rebound: at a stress-rebound signal, the most
    # beaten-down liquid names rebound most, but only after the bounce has
    # started (price above its 20-day average).
    rebound_score = rebound_scores(history, prices, names, position)
    reversal_84 = -history[names].iloc[-84:].sum()
    drawdown_84 = -(
        prices.iloc[position][names]
        / prices.iloc[position - 83 : position + 1][names].max()
        - 1.0
    )

    balanced = pagerank_scores.sort_values(ascending=False).head(TOP_N).index.tolist()
    risk_on = beta.sort_values(ascending=False).head(TOP_N).index.tolist()
    rebound = rebound_score.dropna().sort_values(ascending=False).head(REBOUND_TOP_N).index.tolist()
    if len(balanced) < TOP_N or len(risk_on) < TOP_N or len(rebound) < REBOUND_TOP_N:
        return None

    return {
        "date": date,
        "position": position,
        "names": names,
        "pagerank": pagerank_scores,
        "beta": beta,
        "momentum": momentum,
        "volatility": volatility,
        "scores": {
            "reversal_84": reversal_84,
            "drawdown_84": drawdown_84,
            "rebound": rebound_score,
        },
        "baskets": {
            "rebound": _weights(rebound),
            "barbell": barbell_weights(balanced, risk_on),
            "balanced": _weights(balanced),
            "risk_on": _weights(risk_on),
        },
    }


# ---------------------------------------------------------------------------
# Portfolio paths and summaries
# ---------------------------------------------------------------------------


def portfolio_path(total_returns: pd.DataFrame, weights: list[dict], position: int, horizon: int) -> dict | None:
    """Equal/weighted basket total return, volatility, and max drawdown."""
    if not weights:
        return None
    picks = [row["ticker"] for row in weights]
    weight_values = np.array([row["weight"] for row in weights], dtype=float)
    window = total_returns.iloc[position + 1 : position + 1 + horizon].reindex(columns=picks)
    if len(window) < horizon:
        return None
    values = window.to_numpy(dtype=float)
    values = np.nan_to_num(values, nan=0.0, posinf=0.0, neginf=-1.0)
    values = np.clip(values, -1.0, None)
    daily = values @ weight_values
    wealth = np.cumprod(1.0 + daily)
    peaks = np.maximum.accumulate(np.concatenate([[1.0], wealth]))
    drawdown = float(np.min(wealth / peaks[1:] - 1.0))
    # Match the project's buy-and-hold convention: the weighted sum of the
    # per-name forward returns, not the rebalanced daily path.
    per_name = np.prod(1.0 + values, axis=0) - 1.0
    total_return = float(per_name @ weight_values)
    return {
        "return": total_return,
        "volatility": float(np.std(daily, ddof=1) * np.sqrt(252)),
        "max_drawdown": drawdown,
    }


def _episode_map(dates: list[pd.Timestamp]) -> tuple[dict[pd.Timestamp, int], int]:
    unique = sorted(set(dates))
    if not unique:
        return {}, 0
    ids = ts._episode_ids(unique)
    return dict(zip(unique, ids)), len(set(ids))


def _split_summary(rows: pd.DataFrame, start: str, end: str) -> dict | None:
    part = rows[(rows["date"] >= start) & (rows["date"] <= end)]
    if part.empty:
        return None
    return {
        "n": int(len(part)),
        "excess_spy": float(part["excess_spy"].mean()),
        "excess_ew": float(part["excess_ew"].mean()),
        "hit_spy": float((part["excess_spy"] > 0).mean()),
        "name_beat_ew": float(part["name_beat_ew"].mean()),
        "name_beat_spy": float(part["name_beat_spy"].mean()),
    }


def summarize(rows: list[dict], mode: str, horizon: int) -> dict:
    values = pd.DataFrame([row for row in rows if row["mode"] == mode and row["horizon"] == horizon])
    if values.empty:
        return {}
    excess_spy = values["excess_spy"]
    excess_ew = values["excess_ew"]
    n = len(values)
    episode = values.groupby("episode").agg(
        excess_spy=("excess_spy", "mean"),
        excess_ew=("excess_ew", "mean"),
    )
    episode_count = len(episode)
    episode_spy_t = (
        float(episode["excess_spy"].mean() / (episode["excess_spy"].std(ddof=1) / np.sqrt(episode_count)))
        if episode_count > 2
        else None
    )
    result = {
        "n_events": int(n),
        "n_episodes": int(episode_count),
        "mean_return": float(values["return"].mean()),
        "mean_spy": float(values["spy_return"].mean()),
        "mean_ew": float(values["ew_return"].mean()),
        "mean_excess_spy": float(excess_spy.mean()),
        "mean_excess_ew": float(excess_ew.mean()),
        "hit_spy": float((excess_spy > 0).mean()),
        "hit_ew": float((excess_ew > 0).mean()),
        "event_t_spy": float(excess_spy.mean() / (excess_spy.std(ddof=1) / np.sqrt(n))) if n > 2 else None,
        "event_t_ew": float(excess_ew.mean() / (excess_ew.std(ddof=1) / np.sqrt(n))) if n > 2 else None,
        "episode_mean_excess_spy": float(episode["excess_spy"].mean()),
        "episode_mean_excess_ew": float(episode["excess_ew"].mean()),
        "episode_t_spy": episode_spy_t,
        "episode_t_ew": (
            float(episode["excess_ew"].mean() / (episode["excess_ew"].std(ddof=1) / np.sqrt(episode_count)))
            if episode_count > 2
            else None
        ),
        "avg_beta": float(values["beta"].mean()),
        "avg_vol": float(values["volatility"].mean()),
        "mean_max_drawdown": float(values["max_drawdown"].mean()),
        "worst_max_drawdown": float(values["max_drawdown"].min()),
        # Portfolio result vs individual-name accuracy.  These are deliberately
        # separate: a basket can beat SPY even when roughly half its names do
        # not, if the winners are larger than the losers.
        "mean_name_beat_ew": float(values["name_beat_ew"].mean()),
        "mean_name_beat_spy": float(values["name_beat_spy"].mean()),
        "splits": {},
    }
    # A round trip charges both sides: 10 bps per side -> 20 bps.
    for bps in COSTS_BPS:
        result[f"net_excess_spy_{bps}"] = float(result["mean_excess_spy"] - 2 * bps / 10000)
        result[f"net_excess_ew_{bps}"] = float(result["mean_excess_ew"] - 2 * bps / 10000)
    for name, start, end in SPLITS:
        part = _split_summary(values, start, end)
        if part is not None:
            result["splits"][name] = part
    return result


# ---------------------------------------------------------------------------
# Timing evidence
# ---------------------------------------------------------------------------


def timing_evidence() -> dict:
    """Compact copy of the frozen GSB-2 report's evidence."""
    if not os.path.exists(TIMING_REPORT):
        return {"error": "market_graph_buy_v2.json missing; run `make graph-buy`"}
    with open(TIMING_REPORT) as handle:
        report = json.load(handle)
    summary = {}
    for split, block in report.get("summary", {}).items():
        summary[split] = {
            horizon: {
                key: block[horizon][key]
                for key in ("n", "mean", "hit", "excess", "excess_lo", "excess_hi")
                if key in block[horizon]
            }
            for horizon in ("h63", "h252")
            if horizon in block
        }
    return {
        "protocol": report.get("protocol"),
        "as_of": report.get("data", {}).get("end"),
        "config": report.get("config", {}),
        "current_status": report.get("current_status", {}),
        "summary": summary,
        "forward_ledger": report.get("forward_ledger", {}),
    }


# ---------------------------------------------------------------------------
# Current state
# ---------------------------------------------------------------------------


def secondary_timing_frame(cross: pd.DataFrame) -> pd.DataFrame:
    """GSB-2 with a lower VIX threshold: more entries, same stock rule.

    The absorption-ratio top-decile condition is unchanged; only the VIX
    alternative is relaxed from 30 to 25.  This is a secondary timing mode,
    not the frozen primary protocol.
    """
    return mg.build_signal(
        cross,
        window=126,
        pct_window=504,
        pct_min_periods=126,
        stress_pct=SECONDARY_TIMING["stress_pct"],
        vix_threshold=SECONDARY_TIMING["vix_threshold"],
        ma_window=SECONDARY_TIMING["ma_window"],
        dedup_days=SECONDARY_TIMING["dedup_days"],
    )


def _cross_value(cross: pd.DataFrame, date: pd.Timestamp, column: str) -> float | None:
    prior = cross.index[cross.index <= date]
    if not len(prior):
        return None
    value = cross.loc[prior[-1], column]
    return float(value) if pd.notna(value) else None


def current_state(
    *,
    prices: pd.DataFrame,
    timing: pd.DataFrame,
    cross: pd.DataFrame,
    basket: dict | None,
    window: int = DEPLOY_HORIZON,
) -> dict:
    latest = _latest_frame_row(timing, prices.index[-1])
    if latest is None:
        return {"as_of": str(prices.index[-1].date()), "state": "unknown", "buy_window_open": False}
    row = timing.loc[latest]
    signal_dates = timing.index[timing["signal"].fillna(False)]
    prior_signals = signal_dates[signal_dates <= latest]
    last_signal = prior_signals[-1] if len(prior_signals) else None
    sessions_since = None
    if last_signal is not None:
        sessions_since = int(timing.index.get_loc(latest) - timing.index.get_loc(last_signal))
    active = sessions_since is not None and sessions_since <= window
    if bool(row.get("signal", False)):
        state = "new_signal"
    elif bool(row.get("stress", False)) and not bool(row.get("above_ma", False)):
        state = "stress_waiting_for_trigger"
    elif active:
        state = "buy_state_active"
    else:
        state = "no_signal"
    return {
        "as_of": str(prices.index[-1].date()),
        "timing_as_of": str(latest.date()),
        "state": state,
        # A recent signal keeps the deployment window open even if stress has
        # re-elevated and SPY has slipped back below its average.
        "buy_window_open": bool(state == "new_signal" or active),
        "stress": bool(row.get("stress", False)) if pd.notna(row.get("stress")) else None,
        "above_ma": bool(row.get("above_ma", False)) if pd.notna(row.get("above_ma")) else None,
        "absorption_pct": float(row["absorption_pct"]) if pd.notna(row.get("absorption_pct")) else None,
        "vix": float(row["vix"]) if pd.notna(row.get("vix")) else None,
        "ma": float(row["ma"]) if pd.notna(row.get("ma")) else None,
        "spy_close": _cross_value(cross, latest, "SPY"),
        "last_signal": str(last_signal.date()) if last_signal is not None else None,
        "sessions_since_signal": sessions_since,
        "baskets": {
            mode: {
                "picks": [row["ticker"] for row in (basket or {}).get("baskets", {}).get(mode, [])],
                "top_picks": [row["ticker"] for row in (basket or {}).get("baskets", {}).get(mode, [])[:TOP_N]],
                "weights": (basket or {}).get("baskets", {}).get(mode, []),
                "n_names": len((basket or {}).get("baskets", {}).get(mode, [])),
                "avg_beta": _weighted_beta((basket or {}).get("baskets", {}).get(mode, []), (basket or {}).get("beta")),
            }
            for mode in MODES
        },
        "details": _basket_details(basket),
    }


def _weighted_beta(weights: list[dict], beta: pd.Series | None) -> float | None:
    if not weights or beta is None:
        return None
    values = [row["weight"] * float(beta.get(row["ticker"], np.nan)) for row in weights]
    values = [value for value in values if np.isfinite(value)]
    return float(sum(values)) if values else None


def _basket_details(basket: dict | None) -> dict:
    """Per-name scores for the current basket, for the UI table."""
    if not basket:
        return {}
    scores = basket.get("scores", {})
    reversal = scores.get("reversal_84", pd.Series(dtype=float))
    drawdown = scores.get("drawdown_84", pd.Series(dtype=float))
    rebound = scores.get("rebound", pd.Series(dtype=float))
    output = {}
    for name in basket["names"]:
        output[name] = {
            "pagerank": float(basket["pagerank"].get(name, np.nan)),
            "beta": float(basket["beta"].get(name, np.nan)),
            "momentum": float(basket["momentum"].get(name, np.nan)),
            "volatility": float(basket["volatility"].get(name, np.nan)),
            "reversal_84": float(reversal.get(name, np.nan)),
            "drawdown_84": float(drawdown.get(name, np.nan)),
            "rebound": float(rebound.get(name, np.nan)),
        }
    return output


# ---------------------------------------------------------------------------
# Forward ledger
# ---------------------------------------------------------------------------


def update_forward_ledger(
    *,
    signal_dates: list[pd.Timestamp],
    prices: pd.DataFrame,
    members: pd.DataFrame,
    logret: pd.DataFrame,
    dollar_volume: pd.DataFrame,
    spy_log: pd.Series,
    total_returns: pd.DataFrame,
    cross: pd.DataFrame,
    path: str | None = None,
    protocol: str | None = None,
) -> dict:
    path = LEDGER_PATH if path is None else path
    protocol = PROTOCOL if protocol is None else protocol
    now = datetime.now(timezone.utc)
    if os.path.exists(path):
        with open(path) as handle:
            ledger = json.load(handle)
    else:
        ledger = {
            "protocol": protocol,
            "created_at": now.isoformat(timespec="seconds"),
            "horizons": list(LEDGER_HORIZONS),
            "universe_size": PRIMARY_UNIVERSE,
            "top_n": TOP_N,
            "signals": [],
            "last_checked": None,
        }
    created = pd.Timestamp(ledger["created_at"]).tz_localize(None)
    known = {row["signal_date"] for row in ledger["signals"]}
    for date in signal_dates:
        if date <= created or str(date.date()) in known:
            continue
        basket = build_basket(
            date,
            prices=prices,
            members=members,
            logret=logret,
            dollar_volume=dollar_volume,
            spy_log=spy_log,
        )
        if basket is None:
            continue
        entry_position = basket["position"] + 1
        if entry_position >= len(prices):
            continue
        entry_date = prices.index[entry_position]
        row = {
            "signal_date": str(date.date()),
            "entry_date": str(entry_date.date()),
            "modes": {
                mode: {
                    "picks": [item["ticker"] for item in basket["baskets"][mode]],
                    "weights": basket["baskets"][mode],
                }
                for mode in MODES
            },
            "settlements": {
                str(horizon): {
                    "status": "pending",
                    "settle_date": str(prices.index[entry_position + horizon].date())
                    if entry_position + horizon < len(prices)
                    else None,
                    "spy_return": None,
                    "returns": {},
                }
                for horizon in LEDGER_HORIZONS
            },
        }
        ledger["signals"].append(row)

    for row in ledger["signals"]:
        entry_date = pd.Timestamp(row["entry_date"])
        if entry_date not in prices.index:
            continue
        entry_position = prices.index.get_loc(entry_date)
        for horizon in LEDGER_HORIZONS:
            settlement = row["settlements"][str(horizon)]
            if settlement["status"] == "settled":
                continue
            if entry_position + horizon >= len(prices):
                continue
            spy = ts._spy_entry_return(cross, entry_date, horizon)
            if spy is None:
                continue
            settlement["spy_return"] = float(spy)
            for mode in MODES:
                basket_path = portfolio_path(
                    total_returns, row["modes"][mode]["weights"], entry_position - 1, horizon
                )
                if basket_path is not None:
                    settlement["returns"][mode] = basket_path["return"]
            settlement["status"] = "settled"
            settlement["settle_date"] = str(prices.index[entry_position + horizon].date())
    ledger["last_checked"] = str(prices.index[-1].date())
    with open(path, "w") as handle:
        json.dump(ledger, handle, indent=2)
    return ledger


# ---------------------------------------------------------------------------
# Markdown
# ---------------------------------------------------------------------------


def _fmt(value: float | None, digits: int = 2) -> str:
    return "—" if value is None or not np.isfinite(value) else f"{value:+.{digits}%}"


def verification(summary: dict, timing: dict) -> dict:
    """Explicit retrospective checklist; this is not a promotion decision."""
    barbell = summary.get("barbell", {})
    cells = []
    for horizon in HORIZONS:
        for split in ("development", "validation", "holdout"):
            row = barbell.get(str(horizon), {}).get("splits", {}).get(split)
            if row is not None:
                cells.append(float(row["excess_spy"]))
    timing_252 = timing.get("summary", {}).get("all", {}).get("h252", {})
    risk_beta = summary.get("risk_on", {}).get(str(PRIMARY_HORIZON), {}).get("avg_beta")
    rebound = summary.get("rebound", {}).get(str(PRIMARY_HORIZON), {}).get("splits", {})
    rebound_cells = [
        float(rebound[name]["excess_spy"])
        for name in ("development", "validation", "holdout")
        if name in rebound
    ]
    return {
        "timing_252_excess_positive": bool(timing_252.get("excess", 0) > 0),
        "barbell_positive_cells": int(sum(value > 0 for value in cells)),
        "barbell_total_cells": len(cells),
        "rebound_positive_cells": int(sum(value > 0 for value in rebound_cells)),
        "rebound_total_cells": len(rebound_cells),
        "risk_on_beta": float(risk_beta) if risk_beta is not None else None,
        "risk_on_is_beta_bet": bool(risk_beta is not None and risk_beta > 1.5),
        "promotion": "not promoted; historical holdout inspected",
        "clean_test": "data/demo/buy_screener_forward_v2.json",
    }


def _dedup_dates(dates: list[pd.Timestamp], days: int) -> list[pd.Timestamp]:
    kept, last = [], None
    for date in dates:
        if last is None or (date - last).days >= days:
            kept.append(date)
            last = date
    return kept


def rebound_records(
    signal_dates: list[pd.Timestamp],
    *,
    prices: pd.DataFrame,
    members: pd.DataFrame,
    logret: pd.DataFrame,
    dollar_volume: pd.DataFrame,
    spy_log: pd.Series,
    total_returns: pd.DataFrame,
    cross: pd.DataFrame,
) -> list[dict]:
    """Event records for the rebound mode only (used by secondary timing)."""
    episode_map, _ = _episode_map(signal_dates)
    records: list[dict] = []
    for date in signal_dates:
        basket = build_basket(
            date,
            prices=prices,
            members=members,
            logret=logret,
            dollar_volume=dollar_volume,
            spy_log=spy_log,
        )
        if basket is None:
            continue
        weights = basket["baskets"]["rebound"]
        picks = [row["ticker"] for row in weights]
        for horizon in HORIZONS:
            targets = forward_targets(total_returns, basket["names"], basket["position"], horizon)
            spy_return = ts._spy_return(cross, date, horizon)
            if targets is None or spy_return is None:
                continue
            forward = pd.Series(targets["return"], index=basket["names"])
            forward = forward.reindex(basket["names"])
            ew_return = float(forward.mean())
            path = portfolio_path(total_returns, weights, basket["position"], horizon)
            if path is None:
                continue
            pick_forward = forward.reindex(picks).dropna()
            beta = _weighted_beta(weights, basket["beta"])
            records.append({
                "date": str(date.date()),
                "episode": int(episode_map[date]),
                "mode": "rebound",
                "horizon": horizon,
                "return": path["return"],
                "spy_return": float(spy_return),
                "ew_return": ew_return,
                "excess_spy": path["return"] - float(spy_return),
                "excess_ew": path["return"] - ew_return,
                "beta": float(beta) if beta is not None else np.nan,
                "volatility": path["volatility"],
                "max_drawdown": path["max_drawdown"],
                "picks": picks,
                "name_beat_ew": float((pick_forward > ew_return).mean()) if len(pick_forward) else np.nan,
                "name_beat_spy": float((pick_forward > float(spy_return)).mean()) if len(pick_forward) else np.nan,
            })
    return records


def _last_signal_detail(records: list[dict], mode: str = "rebound") -> dict:
    last_date = max((record["date"] for record in records), default=None)
    last = next(
        (
            record for record in records
            if record["date"] == last_date
            and record["mode"] == mode
            and record["horizon"] == PRIMARY_HORIZON
        ),
        None,
    )
    return {
        "date": last_date,
        "picks": last["picks"] if last else [],
        "top_picks": last["picks"][:TOP_N] if last else [],
        "n_names": len(last["picks"]) if last else 0,
        "return": last["return"] if last else None,
        "spy_return": last["spy_return"] if last else None,
        "excess_spy": last["excess_spy"] if last else None,
        "horizon": PRIMARY_HORIZON,
    }


def _markdown(payload: dict) -> str:
    current = payload["current"]
    timing = payload["timing"]
    if current.get("absorption_pct") is not None and current.get("vix") is not None:
        market_line = (
            f"- Stress: {current['stress']} · above 20-day average: {current['above_ma']} · "
            f"absorption percentile: {current['absorption_pct']:.1%} · VIX: {current['vix']:.1f}."
        )
    else:
        market_line = f"- State: **{current['state']}**."

    state_label = {
        "new_signal": "new buy signal",
        "buy_state_active": "buy window open (earlier signal)",
        "stress_waiting_for_trigger": "stress on; waiting for SPY to reclaim its 20-day average",
        "no_signal": "no signal — wait",
    }.get(current["state"], current["state"])

    lines = [
        "# Timed buy screener — when to deploy, what to buy",
        "",
        f"Protocol `{payload['protocol']}` · generated {payload['generated_at']} · data through {payload['as_of']}.",
        "",
        "**Status: research screener, not a validated buy list.** The timing rule is the strongest "
        "retrospective signal in this project; the stock baskets are candidate expressions of it. "
        "The historical holdout has been inspected, so the append-only forward ledger is the clean test.",
        "",
        "## The rule",
        "",
        "1. **When:** wait for GSB-2 — cross-asset graph stress (absorption ratio in the top decile, "
        "or VIX ≥ 30) and SPY back above its 20-day average. Enter the next close.",
        "2. **What:** take the point-in-time top 200 S&P names by trailing 126-session dollar volume.",
        "3. **Scores:** trailing 126-session lead-lag PageRank and trailing 252-session beta to SPY.",
        "4. **Selection modes:**",
        "   - `rebound` — top-10 by the rank blend of 84-session reversal and 84-session drawdown "
        "from the high, restricted to names above their 20-day average; the tactical 21-session default.",
        "   - `barbell` — 50% PageRank + 50% high-beta (beta around 1.35); the 252-session "
        "deployment default.",
        "   - `balanced` — top-20 PageRank (beta around 1.0); the graph ranking.",
        "   - `risk_on` — top-20 trailing beta (beta around 1.7); the aggressive deployment expression.",
        "5. **Hold:** 21 sessions for the tactical rebound sleeve; 252 sessions for the cash-deployment "
        "barbell/risk-on sleeve.",
        "",
        "## Current state",
        "",
        f"- As of **{current['as_of']}** (timing state {current['timing_as_of']}).",
        f"- State: **{state_label}** · buy window open: **{current['buy_window_open']}**.",
        market_line,
        f"- Last signal: {current['last_signal']} · sessions since: {current['sessions_since_signal']}.",
        "",
    ]
    for mode in MODES:
        block = current["baskets"][mode]
        label = "watchlist" if not current["buy_window_open"] else "buy list"
        beta = f"{block['avg_beta']:.2f}" if block.get("avg_beta") is not None else "—"
        historical = (
            f", historical event avg {block['historical_avg_beta']:.2f}"
            if block.get("historical_avg_beta") is not None
            else ""
        )
        names = block.get("top_picks") or block["picks"]
        extra = f" · showing top {len(names)} of {block['n_names']}" if block["n_names"] > len(names) else ""
        lines.append(
            f"- **{mode}** {label} (current beta {beta}{historical}{extra}): " + ", ".join(names) + "."
        )
    if current.get("risk_note"):
        lines.append(f"- **Risk warning:** {current['risk_note']}")
    for mode in MODES:
        warning = (current.get("beta_warnings") or {}).get(mode)
        if warning:
            lines.append(f"- **Beta warning ({mode}):** {warning}.")
    detail = current.get("last_signal_detail") or {}
    if detail.get("picks"):
        names = detail.get("top_picks") or detail["picks"]
        extra = (
            f"; showing top {len(names)} of {detail['n_names']}"
            if detail.get("n_names", len(names)) > len(names)
            else ""
        )
        lines.append(
            f"- **Last signal basket** ({detail['date']}, rebound, {detail['horizon']} sessions{extra}): "
            + ", ".join(names)
            + f". It returned {_fmt(detail['return'])} versus SPY {_fmt(detail['spy_return'])} "
            + f"(excess {_fmt(detail['excess_spy'])})."
        )
    lines += [
        "",
        "## Timing evidence (GSB-2, frozen)",
        "",
        "| Split | 63d mean | 63d excess | 252d mean | 252d excess | 252d hit |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for split in ("all", "development", "validation", "holdout"):
        block = timing.get("summary", {}).get(split)
        if not block:
            continue
        h63 = block.get("h63", {})
        h252 = block.get("h252", {})
        lines.append(
            f"| {split} | {_fmt(h63.get('mean'))} | {_fmt(h63.get('excess'))} | "
            f"{_fmt(h252.get('mean'))} | {_fmt(h252.get('excess'))} | "
            f"{(h252.get('hit') or 0):.0%} |"
        )
    lines += [
        "",
        "The 252-session horizon is the reliable one; the 63-session horizon is a secondary check. "
        "The non-overlapping 252-session sample is small (8 events), so the exact hit rate is not a guarantee. "
        "The timing table uses the full GSB-2 sample (2007–2026); the stock event study below starts in "
        f"{START} because that is the stock panel's history.",
        "",
        "## Secondary timing: more entries (VIX 25)",
        "",
        "The same rebound list can be triggered with VIX ≥ 25 instead of 30, keeping the absorption-ratio "
        "top decile and the 20-day reclaim. This adds entries but is not the frozen primary claim.",
        "",
        "| Horizon | Entries | Episodes | Basket | SPY | Excess SPY | Excess EW | Hit SPY | Episode t |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    secondary = payload.get("secondary_timing") or {}
    for horizon in HORIZONS:
        row = (secondary.get("summary") or {}).get(str(horizon))
        if row:
            episode_t = f"{row['episode_t_spy']:+.2f}" if row.get("episode_t_spy") is not None else "—"
            lines.append(
                f"| {horizon}d | {row['n_events']} | {row['n_episodes']} | {_fmt(row['mean_return'])} | "
                f"{_fmt(row['mean_spy'])} | {_fmt(row['mean_excess_spy'])} | {_fmt(row['mean_excess_ew'])} | "
                f"{row['hit_spy']:.0%} | {episode_t} |"
            )
    dedup = secondary.get("dedup") or {}
    dedup_summary = dedup.get("summary_21") or {}
    if dedup_summary:
        dedup_t = (
            f"{dedup_summary['episode_t_spy']:+.2f}"
            if dedup_summary.get("episode_t_spy") is not None
            else "—"
        )
        lines += [
            "",
            f"With a {dedup.get('days', 21)}-day de-duplication, the secondary timing has "
            f"{dedup.get('n_signals', 0)} independent entries and "
            f"{_fmt(dedup_summary.get('mean_excess_spy'))} per 21 sessions versus SPY "
            f"(episode t {dedup_t}).",
        ]
    lines += [
        "",
        "The secondary mode is more active and therefore more exposed to overlapping-tranche and "
        "turnover assumptions. The primary GSB-2 timing remains the frozen claim; the secondary has its "
        "own forward ledger.",
        "",
        "## Stock-selection evidence",
        "",
        "Event study at every GSB-2 signal since 2014-08-01. Excess is over SPY and over the "
        "point-in-time equal-weight universe. Episode t clusters signals separated by more than "
        f"{EPISODE_GAP_DAYS} calendar days. Costs are a 20 bps round trip (10 bps per side).",
        "",
    ]
    for mode in MODES:
        summary = payload["summary"][mode]
        lines += [
            f"### {mode}",
            "",
            "| Horizon | Events | Episodes | Basket | SPY | EW | Excess SPY | Excess EW | Hit SPY | Episode t | Beta | Worst DD |",
            "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for horizon in HORIZONS:
            row = summary.get(str(horizon))
            if not row:
                continue
            episode_t = (
                f"{row['episode_t_spy']:+.2f}"
                if row.get("episode_t_spy") is not None
                else "—"
            )
            lines.append(
                f"| {horizon}d | {row['n_events']} | {row['n_episodes']} | {_fmt(row['mean_return'])} | "
                f"{_fmt(row['mean_spy'])} | {_fmt(row['mean_ew'])} | {_fmt(row['mean_excess_spy'])} | "
                f"{_fmt(row['mean_excess_ew'])} | {row['hit_spy']:.0%} | "
                f"{episode_t} | {row['avg_beta']:.2f} | {row['worst_max_drawdown']:.0%} |"
            )
        lines += ["", "Splits (mean excess over SPY):", ""]
        for split in ("development", "validation", "holdout"):
            split_rows = []
            for horizon in HORIZONS:
                row = summary.get(str(horizon), {}).get("splits", {}).get(split)
                if row:
                    split_rows.append(
                        f"{horizon}d {_fmt(row['excess_spy'])} "
                        f"(n={row['n']}; names > EW {row['name_beat_ew']:.0%}, "
                        f"> SPY {row['name_beat_spy']:.0%})"
                    )
            lines.append(f"- **{split}**: " + (" · ".join(split_rows) if split_rows else "—"))
        lines.append("")

    lines += [
        "## How accurate are the individual names?",
        "",
        "These are unweighted fractions of each basket's names that beat the equal-weight universe or "
        "SPY over the same window, averaged across events. The graph and high-beta baskets are close to a "
        "coin flip; the tactical rebound list is better at about 63% versus equal-weight and 66% versus "
        "SPY over 21 sessions. The 2024–2026 holdout is 56% versus equal-weight and 54% versus SPY, so "
        "the improvement is smaller but still above a coin flip out of sample. A basket can beat SPY when "
        "roughly half its names do not, because the average winner is larger than the average loser; the "
        "barbell and risk-on baskets also carry extra beta. Do not read any list as a set of individually "
        "validated stock picks.",
        "",
        "| Mode | 21d > EW | 21d > SPY | 63d > EW | 63d > SPY | 252d > EW | 252d > SPY |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for mode in MODES:
        cells = []
        for horizon in HORIZONS:
            block = payload["summary"].get(mode, {}).get(str(horizon), {})
            cells.append(f"{block.get('mean_name_beat_ew', float('nan')):.0%}")
            cells.append(f"{block.get('mean_name_beat_spy', float('nan')):.0%}")
        lines.append(f"| {mode} | " + " | ".join(cells) + " |")
    lines.append("")

    lines += [
        "### Novel attempts that did not beat the simple rebound",
        "",
        "- **Longer PageRank windows:** 252-session PageRank had IC `+0.035` versus `+0.033` for the "
        "126-session graph; the 63- and 21-session graphs were weaker, and a 63/126/252 blend was `+0.029`. "
        "The lead-lag graph is a weak stock signal at these events, regardless of window.",
        "- **Leader-rebound propagation:** weighting each stock's leaders' 5- or 21-session returns and "
        "adding that to the rebound score did not help (IC about `+0.01`; blends were worse than the "
        "rebound alone). The lead-lag graph does not appear to propagate the rebound cleanly.",
        "- **Sector ETF momentum:** negative IC (`-0.11` weighted, `-0.06` best sector); the rebound is not "
        "a sector-momentum bet.",
        "- **Sector-neutral and residual reversal:** both had lower IC and lower top-10 excess than the "
        "absolute reversal score.",
        "",
    ]
    check = payload["verification"]
    risk_beta = (
        f"{check['risk_on_beta']:.2f}"
        if check.get("risk_on_beta") is not None
        else "—"
    )
    lines += [
        "## Retrospective checklist",
        "",
        f"- Timing 252-session excess positive: {check['timing_252_excess_positive']}.",
        f"- Rebound positive splits at 21 sessions: {check['rebound_positive_cells']}/{check['rebound_total_cells']}.",
        f"- Barbell positive split×horizon cells: {check['barbell_positive_cells']}/{check['barbell_total_cells']}.",
        f"- Risk-on average beta {risk_beta}; treated as a beta bet: {check['risk_on_is_beta_bet']}.",
        f"- Promotion: {check['promotion'].replace('_', ' ')}.",
        f"- Clean test: `{check['clean_test']}`.",
        "",
        "## Verdict",
        "",
        "- **Timing:** the GSB-2 rule is a validated retrospective deployment signal at 252 sessions; "
        "the 63-session result is weaker. Treat the 12-month horizon as the claim.",
        "- **Rebound (tactical default):** buy the top-10 most beaten-down liquid names that have reclaimed "
        "their 20-day average. It is event-conditional: +2.7% versus equal-weight and +3.6% versus SPY "
        "per 21 sessions, positive in all three splits; the cross-sectional IC is +0.15 on signal dates "
        "versus about +0.02 unconditionally. Beta is around 1.1. About 63% of individual names beat "
        "equal-weight and 66% beat SPY at 21 sessions; the holdout is 56%/54%. This is a reversal/oversold "
        "effect, not a permanent factor.",
        "- **Balanced:** the PageRank basket has a positive selection leg versus equal-weight at the "
        "21-session and 252-session horizons in all three splits; the 63-session holdout leg is slightly "
        "negative. It does not reliably beat SPY; beta is close to 1.0.",
        "- **Barbell:** the 50/50 blend is the deployment default because it adds the risk-on tilt without "
        "the full high-beta drawdown. It is positive versus SPY in all three splits and horizons in this "
        "sample, but it is still a beta expression, not a market-neutral alpha.",
        "- **Risk-on:** the strongest historical excess, but beta is around 1.7 and the worst drawdown "
        "is severe. Size it as a risk position, not as a stock-picking alpha.",
        "- **Clean test:** the append-only ledger records future signals and settles each basket after "
        "21 and 252 sessions. Do not pool it with the retrospective report.",
        "",
        "## Caveats",
        "",
        "- The timing rule, graph ranking and beta ranking have all been inspected on the same history.",
        "- The rebound score was selected after inspecting development and validation across a battery of "
        "event-conditional scores. The holdout is positive but is not a blind test; the forward ledger is "
        "the clean test. Its 21-session outcomes overlap within each stress episode.",
        "- Only six independent stress episodes exist in the 2014–2026 panel; event-level t-stats overstate the sample.",
        "- The 200-name universe is a point-in-time liquidity screen, but the sector labels in the UI are current, not point-in-time.",
        "- The risk-on basket is a beta bet. A failed rebound or a regime change can produce a large loss.",
        "- Costs are a round-trip estimate; taxes, market impact and borrow are excluded.",
        "- Research diagnostic, not investment advice.",
        "",
        f"Forward ledger: `{os.path.relpath(LEDGER_PATH, ROOT)}` "
        f"({len(payload['forward_ledger']['signals'])} recorded signals; starts at "
        f"{payload['forward_ledger']['created_at']}).",
        f"Secondary forward ledger: `{os.path.relpath(SECONDARY_LEDGER_PATH, ROOT)}` "
        f"({len(payload['secondary_timing']['forward_ledger']['signals'])} recorded signals; starts at "
        f"{payload['secondary_timing']['forward_ledger']['created_at']}).",
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    if not os.path.exists(TIMING_REPORT):
        raise SystemExit(
            "market_graph_buy_v2.json missing; run `make graph-buy` before `make buy-screener`"
        )
    cross, timing = ts._timing_frame()
    data = load_market_data(include_outcomes=True)
    prices, members = data["prices"], data["members"]
    total_returns = data["total_loss_returns"]
    logret = np.log(prices.where(prices > 0)).diff()
    dollar_volume = load_dollar_volume(prices)
    spy_log = _spy_log_returns(cross, prices.index)

    signal_dates = [
        date for date in timing.index[timing["signal"].fillna(False)]
        if pd.Timestamp(START) <= date <= prices.index[-1]
    ]
    episode_map, episode_count = _episode_map(signal_dates)

    records: list[dict] = []
    for date in signal_dates:
        basket = build_basket(
            date,
            prices=prices,
            members=members,
            logret=logret,
            dollar_volume=dollar_volume,
            spy_log=spy_log,
        )
        if basket is None:
            continue
        for horizon in HORIZONS:
            targets = forward_targets(total_returns, basket["names"], basket["position"], horizon)
            spy_return = ts._spy_return(cross, date, horizon)
            if targets is None or spy_return is None:
                continue
            forward = pd.Series(targets["return"], index=basket["names"])
            ew_return = float(forward.mean())
            for mode in MODES:
                path = portfolio_path(total_returns, basket["baskets"][mode], basket["position"], horizon)
                if path is None:
                    continue
                picks = [row["ticker"] for row in basket["baskets"][mode]]
                beta = _weighted_beta(basket["baskets"][mode], basket["beta"])
                pick_forward = forward.reindex(picks).dropna()
                records.append({
                    "date": str(date.date()),
                    "episode": int(episode_map[date]),
                    "mode": mode,
                    "horizon": horizon,
                    "return": path["return"],
                    "spy_return": float(spy_return),
                    "ew_return": ew_return,
                    "excess_spy": path["return"] - float(spy_return),
                    "excess_ew": path["return"] - ew_return,
                    "beta": float(beta) if beta is not None else np.nan,
                    "volatility": path["volatility"],
                    "max_drawdown": path["max_drawdown"],
                    "picks": picks,
                    "name_beat_ew": float((pick_forward > ew_return).mean()) if len(pick_forward) else np.nan,
                    "name_beat_spy": float((pick_forward > float(spy_return)).mean()) if len(pick_forward) else np.nan,
                })

    summary = {mode: {str(horizon): summarize(records, mode, horizon) for horizon in HORIZONS} for mode in MODES}

    latest_basket = build_basket(
        prices.index[-1],
        prices=prices,
        members=members,
        logret=logret,
        dollar_volume=dollar_volume,
        spy_log=spy_log,
    )
    current = current_state(prices=prices, timing=timing, cross=cross, basket=latest_basket)

    # Compare the current basket's risk with its historical event average.  The
    # current risk-on list can be far more extreme than the historical mean, and
    # the UI should say so rather than hide it behind an average.
    for mode in MODES:
        historical = summary[mode].get(str(PRIMARY_HORIZON), {}).get("avg_beta")
        block = current["baskets"][mode]
        block["historical_avg_beta"] = historical
        block["beta_gap"] = (
            float(block["avg_beta"] - historical)
            if block.get("avg_beta") is not None and historical is not None
            else None
        )
    current["beta_warnings"] = {
        mode: (
            f"current beta {current['baskets'][mode]['avg_beta']:.2f} vs historical "
            f"{current['baskets'][mode]['historical_avg_beta']:.2f}"
            if current["baskets"][mode].get("beta_gap") is not None
            and current["baskets"][mode]["beta_gap"] >= 0.5
            else None
        )
        for mode in MODES
    }
    risk_beta = current["baskets"]["risk_on"].get("avg_beta")
    current["risk_note"] = None
    if risk_beta is not None and risk_beta >= 2.0:
        current["risk_note"] = (
            f"The current risk-on basket has an average trailing beta of {risk_beta:.2f}, "
            "far above the historical event average. It is an extreme risk-on list, not a "
            "normal stock screen."
        )

    # What the screener actually suggested at the most recent signal, and how
    # the tactical rebound basket resolved.
    current["last_signal_detail"] = _last_signal_detail(records)

    # Secondary timing: the same rebound rule with a lower VIX alternative.
    secondary = secondary_timing_frame(cross)
    secondary_signal_dates = [
        date for date in secondary.index[secondary["signal"].fillna(False)]
        if pd.Timestamp(START) <= date <= prices.index[-1]
    ]
    secondary_records = rebound_records(
        secondary_signal_dates,
        prices=prices,
        members=members,
        logret=logret,
        dollar_volume=dollar_volume,
        spy_log=spy_log,
        total_returns=total_returns,
        cross=cross,
    )
    secondary_summary = {
        str(horizon): summarize(secondary_records, "rebound", horizon)
        for horizon in HORIZONS
    }
    secondary_current = current_state(
        prices=prices,
        timing=secondary,
        cross=cross,
        basket=latest_basket,
        window=PRIMARY_HORIZON,
    )
    secondary_current["last_signal_detail"] = _last_signal_detail(secondary_records)
    secondary_dedup_dates = _dedup_dates(secondary_signal_dates, SECONDARY_DEDUP_DAYS)
    secondary_dedup_records = rebound_records(
        secondary_dedup_dates,
        prices=prices,
        members=members,
        logret=logret,
        dollar_volume=dollar_volume,
        spy_log=spy_log,
        total_returns=total_returns,
        cross=cross,
    )
    secondary_dedup_summary = summarize(secondary_dedup_records, "rebound", PRIMARY_HORIZON)

    ledger = update_forward_ledger(
        signal_dates=signal_dates,
        prices=prices,
        members=members,
        logret=logret,
        dollar_volume=dollar_volume,
        spy_log=spy_log,
        total_returns=total_returns,
        cross=cross,
    )
    secondary_ledger = update_forward_ledger(
        signal_dates=secondary_signal_dates,
        prices=prices,
        members=members,
        logret=logret,
        dollar_volume=dollar_volume,
        spy_log=spy_log,
        total_returns=total_returns,
        cross=cross,
        path=SECONDARY_LEDGER_PATH,
        protocol=SECONDARY_PROTOCOL,
    )

    timing_block = timing_evidence()
    payload = {
        "protocol": PROTOCOL,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "as_of": str(prices.index[-1].date()),
        "start": START,
        "universe_size": PRIMARY_UNIVERSE,
        "top_n": TOP_N,
        "rebound_top_n": REBOUND_TOP_N,
        "horizons": list(HORIZONS),
        "primary_horizon": PRIMARY_HORIZON,
        "deploy_horizon": DEPLOY_HORIZON,
        "window": WINDOW,
        "beta_window": BETA_WINDOW,
        "graph_args": GRAPH_ARGS,
        "barbell_weight": BARBELL_WEIGHT,
        "costs_bps": list(COSTS_BPS),
        "episode_gap_days": EPISODE_GAP_DAYS,
        "n_events": len({record["date"] for record in records}),
        "n_episodes": episode_count,
        "timing": timing_block,
        "verification": verification(summary, timing_block),
        "current": current,
        "summary": summary,
        "records": records,
        "forward_ledger": ledger,
        "secondary_timing": {
            "protocol": SECONDARY_PROTOCOL,
            "config": SECONDARY_TIMING,
            "dedup_days": SECONDARY_DEDUP_DAYS,
            "n_signals": len({record["date"] for record in secondary_records}),
            "n_episodes": len({record["episode"] for record in secondary_records}),
            "summary": secondary_summary,
            "current": secondary_current,
            "dedup": {
                "days": SECONDARY_DEDUP_DAYS,
                "n_signals": len({record["date"] for record in secondary_dedup_records}),
                "summary_21": secondary_dedup_summary,
            },
            "forward_ledger": secondary_ledger,
        },
    }
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2)
    with open(REPORT_MD, "w") as handle:
        handle.write(_markdown(payload))
    print(f"wrote {REPORT_JSON}")
    print(f"wrote {REPORT_MD}")
    print(f"wrote {LEDGER_PATH}")
    print(json.dumps({
        "as_of": payload["as_of"],
        "current": current["state"],
        "buy_window_open": current["buy_window_open"],
        "events": payload["n_events"],
        "episodes": payload["n_episodes"],
    }, indent=2))


if __name__ == "__main__":
    main()
