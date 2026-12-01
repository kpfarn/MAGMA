"""Timed stock signal: GSB-2 market timing + PageRank stock selection.

When the cross-asset stress rule (GSB-2) fires, rank the point-in-time S&P
universe with the trailing lead-lag PageRank graph and buy the top 20 for 21
sessions. This module is deliberately a candidate protocol, not a promotion:
the historical holdout is small and already inspected; the append-only forward
ledger is the clean test.

Writes:
  data/demo/timed_stock_signal.{json,md}
  data/demo/timed_stock_signal_forward.json
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from scipy import stats

try:  # flat imports when run from backend/
    import market_graph as mg
    from formulas import pagerank
    from head_pit_eval import forward_targets, load_dollar_volume
    from pagerank import build_graph
    from panel import load_market_data
except ImportError:  # package import
    from . import market_graph as mg
    from .formulas import pagerank
    from .head_pit_eval import forward_targets, load_dollar_volume
    from .pagerank import build_graph
    from .panel import load_market_data

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
REPORT_JSON = os.path.join(DEMO, "timed_stock_signal.json")
REPORT_MD = os.path.join(DEMO, "timed_stock_signal.md")
LEDGER_PATH = os.path.join(DEMO, "timed_stock_signal_forward.json")
START = "2014-08-01"
SPLITS = (
    ("development", "2014-08-01", "2021-12-31"),
    ("validation", "2022-01-01", "2023-12-31"),
    ("holdout", "2024-01-01", "2026-12-31"),
)
UNIVERSES = (100, 200)
HORIZONS = (21, 63, 252)
PRIMARY_UNIVERSE = 200
PRIMARY_HORIZON = 21
TOP_N = 20
WINDOW = 126
GRAPH_ARGS = {"max_lag": 3, "top_k": 3, "margin": 0.05, "min_t": 2.5, "residualize": True}
COSTS_BPS = (10, 25)
EPISODE_GAP_DAYS = 120


def _timing_frame() -> tuple[pd.DataFrame, pd.DataFrame]:
    cross = pd.read_csv(
        os.path.join(ROOT, "data", "external", "market_graph_v1", "prices.csv"),
        index_col=0,
        parse_dates=True,
    )
    config = json.load(open(os.path.join(DEMO, "market_graph_buy_v2.json")))["config"]
    timing = mg.build_signal(
        cross,
        window=config["window"],
        pct_window=config["pct_window"],
        pct_min_periods=config["pct_min_periods"],
        stress_pct=config["stress_pct"],
        vix_threshold=config["vix_threshold"],
        ma_window=config["ma_window"],
        dedup_days=config["dedup_days"],
    )
    return cross, timing


def _spy_return(cross: pd.DataFrame, date: pd.Timestamp, horizon: int) -> float | None:
    if date not in cross.index:
        prior = cross.index[cross.index <= date]
        if not len(prior):
            return None
        date = prior[-1]
    position = cross.index.get_loc(date)
    if position + 1 + horizon >= len(cross):
        return None
    return float(cross["SPY"].iloc[position + 1 + horizon] / cross["SPY"].iloc[position + 1] - 1.0)


def _basket(
    date: pd.Timestamp,
    *,
    prices: pd.DataFrame,
    members: pd.DataFrame,
    logret: pd.DataFrame,
    dollar_volume: pd.DataFrame,
    universe_size: int,
    trend_filter: bool = False,
) -> dict | None:
    if date not in prices.index:
        prior = prices.index[prices.index <= date]
        if not len(prior):
            return None
        date = prior[-1]
    position = prices.index.get_loc(date)
    if position < WINDOW:
        return None
    active = members.loc[date].reindex(prices.columns).fillna(False).astype(bool)
    history = logret.iloc[position - WINDOW + 1 : position + 1]
    valid = history.notna().all(axis=0)
    dollar = dollar_volume.iloc[position - WINDOW + 1 : position + 1].mean(axis=0)
    eligible = active & valid & dollar.notna() & (dollar > 0)
    if eligible.sum() < 2 * TOP_N:
        return None
    names = dollar[eligible].sort_values(ascending=False, kind="stable").head(universe_size).index.tolist()
    if len(names) < 2 * TOP_N:
        return None
    adjacency, graph_names = build_graph(
        history[names], window=WINDOW, **GRAPH_ARGS
    )
    scores = pd.Series(pagerank(adjacency), index=graph_names)
    if trend_filter:
        momentum = history[names].iloc[:-21].sum()
        keep = scores[momentum >= momentum.median()]
        picks = keep.sort_values(ascending=False).head(TOP_N).index.tolist()
        if len(picks) < TOP_N:
            fallback = scores.sort_values(ascending=False).index.tolist()
            picks += [name for name in fallback if name not in picks][: TOP_N - len(picks)]
    else:
        picks = scores.sort_values(ascending=False).head(TOP_N).index.tolist()
    return {
        "date": date,
        "position": position,
        "names": names,
        "picks": picks,
        "scores": scores,
        "momentum": history[names].iloc[:-21].sum(),
    }


def _episode_ids(dates: list[pd.Timestamp]) -> list[int]:
    if not dates:
        return []
    ordered = sorted(dates)
    episodes = [0]
    for previous, current in zip(ordered, ordered[1:]):
        step = 1 if (current - previous).days > EPISODE_GAP_DAYS else 0
        episodes.append(episodes[-1] + step)
    mapping = dict(zip(ordered, episodes))
    return [mapping[date] for date in dates]


def _summary(records: list[dict], universe: int, horizon: int) -> dict:
    rows = [row for row in records if row["universe"] == universe and row["horizon"] == horizon]
    if not rows:
        return {}
    values = pd.DataFrame(rows)
    excess_spy = values["top_return"] - values["spy_return"]
    excess_ew = values["top_return"] - values["ew_return"]
    excess_mom = values["top_return"] - values["momentum_return"]
    episode = values.groupby("episode").agg(
        excess_spy=("excess_spy", "mean"),
        excess_ew=("excess_ew", "mean"),
        excess_mom=("excess_momentum", "mean"),
    )
    n = len(excess_spy)
    result = {
        "n_events": int(n),
        "n_episodes": int(episode.shape[0]),
        "mean_top": float(values["top_return"].mean()),
        "mean_spy": float(values["spy_return"].mean()),
        "mean_ew": float(values["ew_return"].mean()),
        "mean_momentum": float(values["momentum_return"].mean()),
        "mean_excess_spy": float(excess_spy.mean()),
        "mean_excess_ew": float(excess_ew.mean()),
        "mean_excess_momentum": float(excess_mom.mean()),
        "hit_spy": float((excess_spy > 0).mean()),
        "hit_ew": float((excess_ew > 0).mean()),
        "t_excess_spy": float(excess_spy.mean() / (excess_spy.std(ddof=1) / np.sqrt(n))) if n > 2 else np.nan,
        "t_excess_ew": float(excess_ew.mean() / (excess_ew.std(ddof=1) / np.sqrt(n))) if n > 2 else np.nan,
        "episode_mean_excess_spy": float(episode["excess_spy"].mean()),
        "episode_mean_excess_ew": float(episode["excess_ew"].mean()),
        "episode_mean_excess_momentum": float(episode["excess_mom"].mean()),
        "episode_hit_spy": float((episode["excess_spy"] > 0).mean()),
        "episode_t_excess_spy": float(
            episode["excess_spy"].mean() / (episode["excess_spy"].std(ddof=1) / np.sqrt(episode.shape[0]))
        ) if episode.shape[0] > 2 else np.nan,
        "episode_t_excess_ew": float(
            episode["excess_ew"].mean() / (episode["excess_ew"].std(ddof=1) / np.sqrt(episode.shape[0]))
        ) if episode.shape[0] > 2 else np.nan,
        "episode_t_excess_momentum": float(
            episode["excess_mom"].mean() / (episode["excess_mom"].std(ddof=1) / np.sqrt(episode.shape[0]))
        ) if episode.shape[0] > 2 else np.nan,
        "beta_to_spy": float(np.cov(values["top_return"], values["spy_return"], ddof=1)[0, 1] / np.var(values["spy_return"], ddof=1)),
    }
    # Net of a round trip: entry plus exit.
    for bps in COSTS_BPS:
        result[f"net_excess_spy_{bps}"] = float(result["mean_excess_spy"] - 2 * bps / 10000)
        result[f"net_excess_ew_{bps}"] = float(result["mean_excess_ew"] - 2 * bps / 10000)
    # Episode bootstrap interval for vs-SPY excess.
    rng = np.random.default_rng(20261119)
    episode_values = episode["excess_spy"].to_numpy()
    draws = np.array([
        episode_values[rng.integers(0, len(episode_values), len(episode_values))].mean()
        for _ in range(2000)
    ])
    result["episode_ci95_spy"] = [float(np.percentile(draws, 2.5)), float(np.percentile(draws, 97.5))]
    for name, start, end in SPLITS:
        part = values[(values["date"] >= start) & (values["date"] <= end)]
        result[name] = {
            "n": int(len(part)),
            "excess_spy": float(part["excess_spy"].mean()) if len(part) else np.nan,
            "excess_ew": float(part["excess_ew"].mean()) if len(part) else np.nan,
            "excess_momentum": float(part["excess_momentum"].mean()) if len(part) else np.nan,
        }
    return result


def _markdown(payload: dict) -> str:
    primary = payload["summary"]["primary"]
    lines = [
        "# Timed stock signal — GSB-2 + PageRank",
        "",
        f"Protocol `{payload['protocol']}` · generated {payload['generated_at']} · data through {payload['as_of']}.",
        "",
        "**Status: candidate, not promoted.** This is a historical event study with an append-only forward ledger.",
        "",
        "## Recipe",
        "",
        "1. Wait for a GSB-2 signal (stress + SPY reclaims its 20-day average).",
        f"2. Take the point-in-time top {payload['universe_size']} S&P names by trailing dollar volume.",
        "3. Build the trailing 126-session lead-lag graph and compute PageRank.",
        f"4. Buy the top {payload['top_n']} PageRank names equal-weight at the next close.",
        f"5. Hold {PRIMARY_HORIZON} sessions. Re-enter only on a new GSB-2 signal.",
        "",
        "## Primary result (200-name universe, 21 sessions)",
        "",
        f"- {primary['n_events']} signals, {primary['n_episodes']} independent episodes.",
        f"- Top basket {primary['mean_top']:+.1%} vs SPY {primary['mean_spy']:+.1%} and equal-weight {primary['mean_ew']:+.1%}.",
        f"- Excess vs SPY **{primary['mean_excess_spy']:+.2%}/mo** (event t {primary['t_excess_spy']:+.2f}; episode t {primary['episode_t_excess_spy']:+.2f}).",
        f"- Excess vs equal-weight **{primary['mean_excess_ew']:+.2%}/mo** (episode t {primary['episode_t_excess_ew']:+.2f}).",
        f"- Episode bootstrap 95% interval vs SPY: {primary['episode_ci95_spy'][0]:+.2%} to {primary['episode_ci95_spy'][1]:+.2%}.",
        f"- Beta to SPY: {primary['beta_to_spy']:.2f}. Net of 20 bps round trip: {primary['net_excess_spy_10']:+.2%}/mo vs SPY.",
        f"- Splits vs SPY: development {primary['development']['excess_spy']:+.2%}, validation {primary['validation']['excess_spy']:+.2%}, holdout {primary['holdout']['excess_spy']:+.2%}.",
        f"- Holdout detail: {primary['holdout']['excess_spy']:+.2%} vs SPY but {primary['holdout']['excess_ew']:+.2%} vs equal-weight.",
        "",
        "## Gate",
        "",
    ]
    for reason in payload["gate"]["failed"]:
        lines.append(f"- FAIL: {reason}")
    if not payload["gate"]["failed"]:
        lines.append("- PASS: all pre-specified checks cleared.")
    lines += [
        "",
        "## Verdict",
        "",
        f"- **Stock-selection leg vs equal-weight:** development {primary['development']['excess_ew']:+.2%}, "
        f"validation {primary['validation']['excess_ew']:+.2%}, holdout {primary['holdout']['excess_ew']:+.2%}; "
        f"episode t {primary['episode_t_excess_ew']:+.2f}.",
        f"- **Combined basket vs SPY:** holdout {primary['holdout']['excess_spy']:+.2%}; this is the failing leg.",
        f"- **Versus momentum:** {primary['mean_excess_momentum']:+.2%} event-level, but episode t "
        f"{primary['episode_t_excess_momentum']:+.2f}; the edge over a simple momentum basket is not established.",
        "- Read: the PageRank ranking adds versus the average stock across all three splits, but the "
        "combined timing-plus-stock basket does not beat SPY in the five-signal 2025 holdout.",
        "",
        "## All universes / horizons",
        "",
        "| Universe | Hold | Events | Episodes | vs SPY | ep. t | vs EW | vs momentum |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for universe in UNIVERSES:
        for horizon in HORIZONS:
            row = payload["summary"].get(f"{universe}_{horizon}")
            if not row:
                continue
            lines.append(
                f"| {universe} | {horizon} | {row['n_events']} | {row['n_episodes']} | "
                f"{row['mean_excess_spy']:+.2%} | {row['episode_t_excess_spy']:+.2f} | "
                f"{row['mean_excess_ew']:+.2%} | {row['mean_excess_momentum']:+.2%} |"
            )
    lines += [
        "",
        "## Current state",
        "",
        f"- Market state: stress={payload['current']['stress']}, above 20-day average={payload['current']['above_ma']}.",
        f"- Active signal: {payload['current']['active']}.",
        f"- Last signal: {payload['current']['last_signal']}.",
    ]
    if payload["current"]["last_picks"]:
        lines.append(
            "- Last signal basket (expired): "
            + ", ".join(payload["current"]["last_picks"])
            + "."
        )
    if payload["current"].get("watchlist"):
        lines.append(
            f"- Next-signal watchlist ({payload['current']['watchlist_date']}, not active): "
            + ", ".join(payload["current"]["watchlist"])
            + "."
        )
    lines += [
        f"- Forward ledger: {len(payload['forward_ledger']['signals'])} recorded signals; starts at {payload['forward_ledger']['created_at']}.",
        "",
        "## Caveats",
        "",
        "- The market-timing rule and the stock signal are both retrospective; the historical holdout has been inspected.",
        "- Signals cluster into only six independent episodes. Event-level t-stats overstate the sample.",
        "- The 200-name/21-session cell was the strongest in the universe × horizon grid; its p-values are not corrected for that selection.",
        "- The 2025 holdout is small and mixed; it does not validate the signal.",
        "- This is a 21-session tactical basket, not a 12-month buy-and-hold recommendation.",
        "- Use case: the first-month stock sleeve of the 12-month GSB-2 cash deployment.",
        "- Costs are modeled as a round trip; taxes, market impact and borrow are excluded.",
        "- Not investment advice.",
        "",
    ]
    return "\n".join(lines)


def _spy_entry_return(cross: pd.DataFrame, entry_date: pd.Timestamp, horizon: int) -> float | None:
    if entry_date not in cross.index:
        return None
    position = cross.index.get_loc(entry_date)
    if position + horizon >= len(cross):
        return None
    return float(cross["SPY"].iloc[position + horizon] / cross["SPY"].iloc[position] - 1.0)


def update_forward_ledger(
    *,
    signal_dates: list[pd.Timestamp],
    prices: pd.DataFrame,
    members: pd.DataFrame,
    logret: pd.DataFrame,
    dollar_volume: pd.DataFrame,
    total_returns: pd.DataFrame,
    cross: pd.DataFrame,
) -> dict:
    now = datetime.now(timezone.utc)
    if os.path.exists(LEDGER_PATH):
        ledger = json.load(open(LEDGER_PATH))
    else:
        ledger = {
            "protocol": "timed-pagerank-buy-v1",
            "created_at": now.isoformat(timespec="seconds"),
            "horizon": PRIMARY_HORIZON,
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
        info = _basket(
            date, prices=prices, members=members, logret=logret,
            dollar_volume=dollar_volume, universe_size=PRIMARY_UNIVERSE,
        )
        if info is None:
            continue
        entry_position = info["position"] + 1
        if entry_position >= len(prices):
            continue
        ledger["signals"].append({
            "signal_date": str(date.date()),
            "entry_date": str(prices.index[entry_position].date()),
            "settle_date": str(prices.index[entry_position + PRIMARY_HORIZON].date())
            if entry_position + PRIMARY_HORIZON < len(prices) else None,
            "status": "pending",
            "picks": info["picks"],
            "return": None,
            "spy_return": None,
            "excess_spy": None,
        })
    for row in ledger["signals"]:
        if row["status"] != "pending":
            continue
        entry_date = pd.Timestamp(row["entry_date"])
        if entry_date not in prices.index:
            continue
        entry_position = prices.index.get_loc(entry_date)
        if entry_position + PRIMARY_HORIZON >= len(prices):
            continue
        targets = forward_targets(total_returns, row["picks"], entry_position, PRIMARY_HORIZON)
        spy = _spy_entry_return(cross, entry_date, PRIMARY_HORIZON)
        if targets is None or spy is None:
            continue
        top_return = float(np.mean(targets["return"]))
        row["return"] = top_return
        row["spy_return"] = spy
        row["excess_spy"] = top_return - spy
        row["status"] = "settled"
    ledger["last_checked"] = str(prices.index[-1].date())
    with open(LEDGER_PATH, "w") as handle:
        json.dump(ledger, handle, indent=2)
    return ledger


def main() -> None:
    cross, timing = _timing_frame()
    data = load_market_data(include_outcomes=True)
    prices, members = data["prices"], data["members"]
    total_returns = data["total_loss_returns"]
    logret = np.log(prices.where(prices > 0)).diff()
    dollar_volume = load_dollar_volume(prices)

    signal_dates = list(timing.index[timing["signal"].fillna(False)])
    start = pd.Timestamp(START)
    signal_dates = [date for date in signal_dates if start <= date <= prices.index[-1]]
    records = []
    basket_cache: dict[tuple, dict] = {}
    for date in signal_dates:
        for universe in UNIVERSES:
            info = _basket(
                date, prices=prices, members=members, logret=logret,
                dollar_volume=dollar_volume, universe_size=universe,
            )
            if info is None:
                continue
            basket_cache[(date, universe)] = info
            for horizon in HORIZONS:
                targets = forward_targets(total_returns, info["names"], info["position"], horizon)
                if targets is None:
                    continue
                forward = pd.Series(targets["return"], index=info["names"])
                momentum = info["momentum"].sort_values(ascending=False).head(TOP_N).index.tolist()
                spy = _spy_return(cross, date, horizon)
                if spy is None:
                    continue
                records.append({
                    "date": date,
                    "universe": universe,
                    "horizon": horizon,
                    "picks": info["picks"],
                    "top_return": float(forward.loc[info["picks"]].mean()),
                    "ew_return": float(forward.mean()),
                    "momentum_return": float(forward.loc[momentum].mean()),
                    "spy_return": spy,
                })
    for row in records:
        row["episode"] = 0
    if records:
        dates = sorted({row["date"] for row in records})
        episode_map = dict(zip(dates, _episode_ids(dates)))
        for row in records:
            row["episode"] = episode_map[row["date"]]
            row["excess_spy"] = row["top_return"] - row["spy_return"]
            row["excess_ew"] = row["top_return"] - row["ew_return"]
            row["excess_momentum"] = row["top_return"] - row["momentum_return"]
            row["date"] = str(row["date"].date())

    summary = {}
    for universe in UNIVERSES:
        for horizon in HORIZONS:
            result = _summary(records, universe, horizon)
            if result:
                summary[f"{universe}_{horizon}"] = result

    primary = summary[f"{PRIMARY_UNIVERSE}_{PRIMARY_HORIZON}"]
    gate = {
        "dev_vs_spy_positive": primary["development"]["excess_spy"] > 0,
        "val_vs_spy_positive": primary["validation"]["excess_spy"] > 0,
        "holdout_vs_spy_positive": primary["holdout"]["excess_spy"] > 0,
        "episode_t_vs_spy": primary["episode_t_excess_spy"] > 1.645,
        "vs_ew_positive": primary["mean_excess_ew"] > 0,
        "net_10bps_positive": primary["net_excess_spy_10"] > 0,
    }
    failed = [name for name, passed in gate.items() if not passed]

    last_signal = signal_dates[-1] if signal_dates else None
    last_info = basket_cache.get((last_signal, PRIMARY_UNIVERSE)) if last_signal is not None else None
    latest = timing.index[timing.index <= prices.index[-1]][-1]
    watch_info = _basket(
        prices.index[-1], prices=prices, members=members, logret=logret,
        dollar_volume=dollar_volume, universe_size=PRIMARY_UNIVERSE,
    )
    current = {
        "as_of": str(prices.index[-1].date()),
        "stress": bool(timing.loc[latest, "stress"]) if latest in timing.index else None,
        "above_ma": bool(timing.loc[latest, "above_ma"]) if latest in timing.index else None,
        "active": bool(timing.loc[latest, "signal"]) if latest in timing.index else False,
        "last_signal": str(last_signal.date()) if last_signal is not None else None,
        "last_picks": last_info["picks"] if last_info else [],
        "watchlist_date": str(prices.index[-1].date()),
        "watchlist": watch_info["picks"] if watch_info else [],
    }

    ledger = update_forward_ledger(
        signal_dates=signal_dates, prices=prices, members=members,
        logret=logret, dollar_volume=dollar_volume,
        total_returns=total_returns, cross=cross,
    )

    payload = {
        "protocol": "timed-pagerank-buy-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "as_of": str(prices.index[-1].date()),
        "start": START,
        "universe_size": PRIMARY_UNIVERSE,
        "top_n": TOP_N,
        "primary_horizon": PRIMARY_HORIZON,
        "window": WINDOW,
        "graph_args": GRAPH_ARGS,
        "costs_bps": list(COSTS_BPS),
        "summary": {"primary": primary, **summary},
        "gate": {"passed": not failed, "failed": failed},
        "current": current,
        "forward_ledger": ledger,
        "records": records,
    }
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2)
    with open(REPORT_MD, "w") as handle:
        handle.write(_markdown(payload))
    print(f"wrote {REPORT_JSON}")
    print(f"wrote {REPORT_MD}")
    print(f"wrote {LEDGER_PATH}")
    print(json.dumps({"primary": primary, "gate": payload["gate"], "current": current}, indent=2))


if __name__ == "__main__":
    main()
