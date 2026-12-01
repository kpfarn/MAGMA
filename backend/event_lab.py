"""Event-sleeve variants around the GSB-2 rebound basket.

The production event sleeve is the top-10 rank blend of 84-session reversal and
84-session drawdown, restricted to names above their 20-session average.  This
script holds the signal dates fixed and varies only the event basket:

- reversal / drawdown window
- score blend
- top N
- sector cap
- inverse-vol weighting
- 52-week-high proximity
- low-beta filter

The 21-session horizon is the event horizon used by the final method.  The
development / validation / holdout split is the same as ``buy_screener``.

Run from backend/::

    ../venv/bin/python event_lab.py
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

try:
    import buy_screener as bs
    import market_graph as mg
    import peer_tertiary as pt
    import timed_stock_signal as ts
    from head_pit_eval import forward_targets, load_dollar_volume
    from panel import load_market_data
except ImportError:  # package import
    from . import buy_screener as bs
    from . import market_graph as mg
    from . import peer_tertiary as pt
    from . import timed_stock_signal as ts
    from .head_pit_eval import forward_targets, load_dollar_volume
    from .panel import load_market_data

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
REPORT_JSON = os.path.join(DEMO, "event_lab.json")
REPORT_MD = os.path.join(DEMO, "event_lab.md")
COST = 0.0020
HORIZON = 21


def _weights(picks: list[str], vol: pd.Series | None = None) -> list[dict]:
    if not picks:
        return []
    if vol is None:
        weight = 1.0 / len(picks)
        return [{"ticker": name, "weight": weight} for name in picks]
    values = vol.reindex(picks).astype(float)
    values = values.replace([np.inf, -np.inf], np.nan).fillna(values.median())
    values = values.clip(upper=values.median() * 3.0)
    inverse = 1.0 / values
    inverse = inverse / inverse.sum()
    return [{"ticker": name, "weight": float(inverse[name])} for name in picks]


def _score_variants(basket: dict, history: pd.DataFrame,
                    prices: pd.DataFrame) -> dict[str, list[dict]]:
    pos = basket["position"]
    names = basket["names"]
    labels = basket.get("labels")
    beta = basket.get("beta")
    vol = basket["volatility"]
    price = prices.iloc[pos][names]
    above20 = price > prices.iloc[pos - 19:pos + 1][names].mean()

    def rank(series: pd.Series) -> pd.Series:
        return series.rank(pct=True)

    def pick(score: pd.Series, n: int = bs.REBOUND_TOP_N,
             cap: int | None = None, require_above: bool = True) -> list[str]:
        s = score.where(above20) if require_above else score
        s = s.dropna()
        if cap is not None and labels is not None:
            return pt._cap_picks(s, labels, max_per_sector=cap, n=n)
        return s.sort_values(ascending=False, kind="stable").head(n).index.tolist()

    out: dict[str, list[dict]] = {}

    def add(name: str, picks: list[str], weighted: bool = False) -> None:
        if len(picks) >= max(3, bs.REBOUND_TOP_N // 2):
            out[name] = _weights(picks, vol if weighted else None)

    # Windows
    for window in (21, 42, 63, 84, 126):
        reversal = -history[names].iloc[-window:].sum()
        drawdown = -(price / prices.iloc[pos - window + 1:pos + 1][names].max() - 1.0)
        score = rank(reversal) + rank(drawdown)
        add(f"rev{window}_dd84", pick(score))
        score_r = rank(reversal)
        add(f"rev{window}_only", pick(score_r))
        score_d = rank(drawdown)
        add(f"dd{window}_only", pick(score_d))

    # Baseline and simple variations
    reversal = -history[names].iloc[-84:].sum()
    drawdown = -(price / prices.iloc[pos - 83:pos + 1][names].max() - 1.0)
    base_score = rank(reversal) + rank(drawdown)
    add("base", pick(base_score))
    for n in (5, 10, 15, 20):
        add(f"top{n}", pick(base_score, n=n))
    for cap in (1, 2, 3):
        add(f"cap{cap}", pick(base_score, cap=cap))
    add("ivol", pick(base_score), weighted=True)
    add("no_above20", pick(base_score, require_above=False))

    proximity = (price / prices.iloc[pos - 251:pos + 1][names].max()).replace([np.inf, -np.inf], np.nan)
    add("plus_52w", pick(base_score + rank(proximity)))

    if beta is not None:
        low_beta = base_score.where(beta.reindex(names) < 1.2)
        add("low_beta", pick(low_beta))

    return out


def _rows(signal_dates: list[pd.Timestamp], data: dict, cross: pd.DataFrame,
          logret: pd.DataFrame, dollar_volume: pd.DataFrame,
          spy_log: pd.Series, total_returns: pd.DataFrame,
          cross_logret: pd.DataFrame) -> list[dict]:
    episode_map, _ = bs._episode_map(signal_dates)
    rows: list[dict] = []
    for date in signal_dates:
        basket = bs.build_basket(
            date,
            prices=data["prices"],
            members=data["members"],
            logret=logret,
            dollar_volume=dollar_volume,
            spy_log=spy_log,
        )
        if basket is None:
            continue
        pos = basket["position"]
        name_window = logret.iloc[pos - 251:pos + 1]
        try:
            labels = pt._sector_labels(pos, basket["names"], logret, cross_logret)
            if labels.nunique(dropna=True) <= 1:
                labels = None
        except Exception:
            labels = None
        basket["labels"] = labels
        variants = _score_variants(basket, name_window, data["prices"])
        targets = forward_targets(total_returns, basket["names"], pos, HORIZON)
        spy_return = ts._spy_return(cross, date, HORIZON)
        if targets is None or spy_return is None:
            continue
        forward = pd.Series(targets["return"], index=basket["names"])
        ew_return = float(forward.mean())
        for name, weights in variants.items():
            path = bs.portfolio_path(total_returns, weights, pos, HORIZON)
            if path is None:
                continue
            picks = [row["ticker"] for row in weights]
            pick_forward = forward.reindex(picks).dropna()
            beta = bs._weighted_beta(weights, basket["beta"])
            rows.append({
                "date": str(date.date()),
                "episode": int(episode_map[date]),
                "mode": name,
                "horizon": HORIZON,
                "return": path["return"] - COST,
                "spy_return": float(spy_return),
                "ew_return": ew_return,
                "excess_spy": path["return"] - COST - float(spy_return),
                "excess_ew": path["return"] - COST - ew_return,
                "beta": float(beta) if beta is not None else np.nan,
                "volatility": path["volatility"],
                "max_drawdown": path["max_drawdown"],
                "picks": picks,
                "name_beat_ew": float((pick_forward > ew_return).mean()) if len(pick_forward) else np.nan,
                "name_beat_spy": float((pick_forward > float(spy_return)).mean()) if len(pick_forward) else np.nan,
            })
    return rows


def markdown(payload: dict) -> str:
    lines = [
        "# Event-sleeve lab — variants around the rebound basket",
        "",
        f"Protocol `event-lab-v1` · generated {payload['generated_at']} · "
        f"data through {payload['data_end']}.",
        "",
        "Signal dates are fixed at every GSB-2 entry; only the 21-session basket "
        "changes. Costs are 20 bps round trip. `episode t` clusters signals less "
        "than 120 days apart. The production baseline is `base`.",
        "",
        "| Variant | N | Mean | Excess SPY | Hit SPY | Episode t | Dev | Val | Hold | Beta |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, row in sorted(payload["results"].items(), key=lambda item: -item[1]["mean_excess_spy"]):
        splits = row.get("splits", {})
        def sp(key):
            part = splits.get(key)
            return f"{part['excess_spy']*100:+.1f}%" if part else "—"
        lines.append(
            f"| `{name}` | {row['n_events']} | {row['mean_return']*100:+.1f}% | "
            f"{row['mean_excess_spy']*100:+.1f}% | {row['hit_spy']*100:.0f}% | "
            f"{row.get('episode_t_spy') or 0:.2f} | {sp('development')} | "
            f"{sp('validation')} | {sp('holdout')} | {row['avg_beta']:.2f} |"
        )
    lines += [
        "",
        "## Read",
        "",
        payload["read"],
        "",
        "## Caveats",
        "",
        "- Only 35 primary events and six independent episodes; the holdout has five events.",
        "- This is an event study, not a portfolio; overlapping episodes are clustered.",
        "- The baseline is the production rebound sleeve. Any variant that wins only in "
        "development/validation and not in the holdout is not a promotion.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    data = load_market_data(include_outcomes=True)
    prices = data["prices"]
    cross = pd.read_csv(pt.CROSS, index_col=0, parse_dates=True)
    cross_logret = np.log(cross[list(pt.gv.SECTORS) + ["SPY"]]).diff().reindex(prices.index)
    logret = np.log(prices.where(prices > 0)).diff()
    dollar_volume = load_dollar_volume(prices)
    spy_log = np.log(cross["SPY"]).diff().reindex(prices.index)

    timing = mg.build_signal(cross)
    signal_dates = [
        date for date in timing.index[timing["signal"].fillna(False)]
        if date >= pd.Timestamp(bs.START) and date in prices.index
    ]
    rows = _rows(
        signal_dates, data, cross, logret, dollar_volume, spy_log,
        data["total_loss_returns"], cross_logret,
    )
    frame = pd.DataFrame(rows)
    modes = sorted(frame["mode"].unique())
    results = {mode: bs.summarize(rows, mode, HORIZON) for mode in modes}
    results = {name: row for name, row in results.items() if row}
    baseline = results.get("base", {})
    best = max(results.items(), key=lambda item: item[1]["mean_excess_spy"])
    read = (
        f"The production `base` earns {baseline.get('mean_excess_spy', np.nan)*100:+.2f}% "
        f"over SPY per 21 sessions (episode t {baseline.get('episode_t_spy') or 0:.2f}). "
        f"The best raw variant is `{best[0]}` at "
        f"{best[1]['mean_excess_spy']*100:+.2f}% (episode t "
        f"{best[1].get('episode_t_spy') or 0:.2f}), but the holdout and the "
        "beta column are the tests that matter. A variant that wins only by "
        "raising beta is not a new event signal. The baseline is hard to beat "
        "on a risk-adjusted basis; treat any winner as a forward-test candidate, "
        "not a replacement."
    )
    payload = {
        "protocol": "event-lab-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_end": str(prices.index.max().date()),
        "signal_dates": [str(date.date()) for date in signal_dates],
        "results": results,
        "read": read,
    }
    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2, default=float)
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown(payload))
    print(f"wrote {REPORT_JSON}")
    print(f"wrote {REPORT_MD}")
    print(read)


if __name__ == "__main__":
    main()
