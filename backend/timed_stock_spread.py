"""Training-free PageRank long-short spread at GSB-2 signals.

At a GSB-2 signal:
  point-in-time 200-name universe -> trailing 126-session lead-lag graph ->
  PageRank -> long top 50, short bottom 50 -> hold 126 sessions.

No model training and no graph forecast. The spread is a ranking diagnostic;
the short leg is not assumed implementable without borrow/locate checks.

Usage (from backend/):
  ../venv/bin/python timed_stock_spread.py --report
  ../venv/bin/python timed_stock_spread.py --check
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from scipy import stats as scipy_stats

try:
    from head_pit_eval import forward_targets, load_dollar_volume
    from panel import load_market_data
    from timed_stock_signal import _basket, _episode_ids, _spy_return
except ImportError:
    from .head_pit_eval import forward_targets, load_dollar_volume
    from .panel import load_market_data
    from .timed_stock_signal import _basket, _episode_ids, _spy_return

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
LEDGER_PATH = os.path.join(DEMO, "timed_stock_spread_forward.json")
REPORT_PATH = os.path.join(DEMO, "timed_stock_spread.md")
STATS_PATH = os.path.join(DEMO, "timed_stock_spread_stats.json")
PROTOCOL = "timed-pagerank-spread-v1"
UNIVERSE = 200
LONG_N = 50
SHORT_N = 50
HORIZON = 126
START = "2014-08-01"


def _load_inputs():
    import market_graph as mg
    cross = pd.read_csv(
        os.path.join(ROOT, "data", "external", "market_graph_v1", "prices.csv"),
        index_col=0, parse_dates=True,
    )
    config = json.load(open(os.path.join(DEMO, "market_graph_buy_v2.json")))["config"]
    timing = mg.build_signal(
        cross,
        window=config["window"], pct_window=config["pct_window"],
        pct_min_periods=config["pct_min_periods"], stress_pct=config["stress_pct"],
        vix_threshold=config["vix_threshold"], ma_window=config["ma_window"],
        dedup_days=config["dedup_days"],
    )
    data = load_market_data(include_outcomes=True)
    prices, members = data["prices"], data["members"]
    total_returns = data["total_loss_returns"]
    logret = np.log(prices.where(prices > 0)).diff()
    dollar_volume = load_dollar_volume(prices)
    return cross, timing, prices, members, total_returns, logret, dollar_volume


def _legs(date, prices, members, logret, dollar_volume):
    info = _basket(
        date, prices=prices, members=members, logret=logret,
        dollar_volume=dollar_volume, universe_size=UNIVERSE,
    )
    if info is None:
        return None
    ranked = info["scores"].sort_values(ascending=False)
    long = ranked.head(LONG_N).index.tolist()
    short = ranked.tail(SHORT_N).index.tolist()
    momentum = info["momentum"].sort_values(ascending=False)
    return {
        "date": info["date"],
        "position": info["position"],
        "names": info["names"],
        "scores": ranked.reindex(info["names"]),
        "momentum": momentum.reindex(info["names"]),
        "long": long,
        "short": short,
        "momentum_long": momentum.head(LONG_N).index.tolist(),
        "momentum_short": momentum.tail(SHORT_N).index.tolist(),
    }


def _load_ledger():
    if os.path.exists(LEDGER_PATH):
        with open(LEDGER_PATH) as handle:
            return json.load(handle)
    now = datetime.now(timezone.utc)
    return {
        "protocol": PROTOCOL,
        "created_at": now.isoformat(timespec="seconds"),
        "horizon": HORIZON,
        "universe_size": UNIVERSE,
        "long_n": LONG_N,
        "short_n": SHORT_N,
        "signals": [],
        "last_checked": None,
    }


def _spy_entry_return(cross, entry_date, horizon=HORIZON):
    if entry_date not in cross.index:
        return None
    position = cross.index.get_loc(entry_date)
    if position + horizon >= len(cross):
        return None
    return float(cross["SPY"].iloc[position + horizon] / cross["SPY"].iloc[position] - 1.0)


def _settle(ledger, prices, total_returns, cross):
    for row in ledger["signals"]:
        if row["status"] != "pending":
            continue
        entry_date = pd.Timestamp(row["entry_date"])
        if entry_date not in prices.index:
            continue
        entry_position = prices.index.get_loc(entry_date)
        if entry_position + HORIZON >= len(prices):
            continue
        long_target = forward_targets(total_returns, row["long"], entry_position, HORIZON)
        short_target = forward_targets(total_returns, row["short"], entry_position, HORIZON)
        spy = _spy_entry_return(cross, entry_date)
        if long_target is None or short_target is None or spy is None:
            continue
        long_return = float(np.mean(long_target["return"]))
        short_return = float(np.mean(short_target["return"]))
        row["long_return"] = long_return
        row["short_return"] = short_return
        row["spread"] = long_return - short_return
        row["spy_return"] = spy
        row["status"] = "settled"


def _append_signals(ledger, signal_dates, prices, members, logret, dollar_volume):
    created = pd.Timestamp(ledger["created_at"]).tz_localize(None)
    known = {row["signal_date"] for row in ledger["signals"]}
    appended = []
    for date in signal_dates:
        if date <= created or str(date.date()) in known:
            continue
        legs = _legs(date, prices, members, logret, dollar_volume)
        if legs is None:
            continue
        entry_position = legs["position"] + 1
        if entry_position >= len(prices):
            continue
        settle_position = entry_position + HORIZON
        row = {
            "signal_date": str(date.date()),
            "entry_date": str(prices.index[entry_position].date()),
            "settle_date": str(prices.index[settle_position].date())
            if settle_position < len(prices) else None,
            "status": "pending",
            "long": legs["long"],
            "short": legs["short"],
            "long_return": None,
            "short_return": None,
            "spread": None,
            "spy_return": None,
        }
        ledger["signals"].append(row)
        appended.append(row["signal_date"])
    return appended


def _backtest(signal_dates, cross, prices, members, total_returns, logret, dollar_volume):
    records = []
    events = []
    for date in signal_dates:
        legs = _legs(date, prices, members, logret, dollar_volume)
        if legs is None:
            continue
        targets = forward_targets(total_returns, legs["names"], legs["position"], HORIZON)
        if targets is None:
            continue
        forward = pd.Series(targets["return"], index=legs["names"])
        spy = _spy_return(cross, date, HORIZON)
        if spy is None:
            continue
        long_return = float(forward.loc[legs["long"]].mean())
        short_return = float(forward.loc[legs["short"]].mean())
        momentum_long = float(forward.loc[legs["momentum_long"]].mean())
        momentum_short = float(forward.loc[legs["momentum_short"]].mean())
        spread = long_return - short_return
        scores = legs["scores"].reindex(legs["names"]).to_numpy(dtype=float)
        momentum = legs["momentum"].reindex(legs["names"]).to_numpy(dtype=float)
        returns = forward.reindex(legs["names"]).to_numpy(dtype=float)
        records.append({
            "date": date,
            "long_return": long_return,
            "short_return": short_return,
            "spread": spread,
            "momentum_spread": momentum_long - momentum_short,
            "spy_return": spy,
        })
        events.append({
            "date": date,
            "spread": spread,
            "fwd": returns,
            "score": scores,
            "momentum": momentum,
            "ic": float(scipy_stats.spearmanr(scores, returns).statistic),
        })
    if records:
        dates = sorted({row["date"] for row in records})
        episode_map = dict(zip(dates, _episode_ids(dates)))
        for row in records:
            row["episode"] = episode_map[row["date"]]
            row["date"] = str(row["date"].date())
        for event in events:
            event["episode"] = episode_map[event["date"]]
    return records, events


def _summary(records):
    data = pd.DataFrame(records)
    episode = data.groupby("episode")["spread"].mean()
    episode_vs_momentum = data.groupby("episode").apply(
        lambda group: (group["spread"] - group["momentum_spread"]).mean(),
        include_groups=False,
    )
    n = len(data)
    result = {
        "n_events": int(n),
        "n_episodes": int(len(episode)),
        "mean_long": float(data["long_return"].mean()),
        "mean_short": float(data["short_return"].mean()),
        "mean_spy": float(data["spy_return"].mean()),
        "mean_spread": float(data["spread"].mean()),
        "mean_momentum_spread": float(data["momentum_spread"].mean()),
        "mean_spread_minus_momentum": float((data["spread"] - data["momentum_spread"]).mean()),
        "event_t_minus_momentum": float(
            (data["spread"] - data["momentum_spread"]).mean()
            / ((data["spread"] - data["momentum_spread"]).std(ddof=1) / np.sqrt(n))
        ),
        "episode_t_minus_momentum": float(
            episode_vs_momentum.mean()
            / (episode_vs_momentum.std(ddof=1) / np.sqrt(len(episode_vs_momentum)))
        ),
        "event_t": float(data["spread"].mean() / (data["spread"].std(ddof=1) / np.sqrt(n))),
        "episode_mean": float(episode.mean()),
        "episode_t": float(episode.mean() / (episode.std(ddof=1) / np.sqrt(len(episode)))),
        "episode_hit": float((episode > 0).mean()),
        "beta_spy": float(np.cov(data["spread"], data["spy_return"], ddof=1)[0, 1] / np.var(data["spy_return"], ddof=1)),
    }
    for bps in (20, 50):
        result[f"net_{bps}bps"] = float(result["mean_spread"] - 2 * bps / 10000)
    for name, start, end in (
        ("development", "2014-08-01", "2021-12-31"),
        ("validation", "2022-01-01", "2023-12-31"),
        ("holdout", "2024-01-01", "2026-12-31"),
    ):
        part = data[(data["date"] >= start) & (data["date"] <= end)]
        result[name] = {
            "n": int(len(part)),
            "spread": float(part["spread"].mean()) if len(part) else np.nan,
            "vs_momentum": float((part["spread"] - part["momentum_spread"]).mean()) if len(part) else np.nan,
        }
    return result


def _current(timing, prices, legs):
    latest = timing.index[timing.index <= prices.index[-1]][-1]
    signals = timing.index[timing["signal"].fillna(False)]
    return {
        "as_of": str(prices.index[-1].date()),
        "stress": bool(timing.loc[latest, "stress"]),
        "above_ma": bool(timing.loc[latest, "above_ma"]),
        "active": bool(timing.loc[latest, "signal"]),
        "last_signal": str(signals[-1].date()) if len(signals) else None,
        "long": legs["long"] if legs else [],
        "short": legs["short"] if legs else [],
    }


def _stats(events):
    """Inference at the independent-episode level, plus a placebo test."""
    data = pd.DataFrame([{
        "date": event["date"],
        "episode": event["episode"],
        "spread": event["spread"],
        "ic": event["ic"],
    } for event in events])
    episode = data.groupby("episode")[["spread", "ic"]].mean()
    episode_values = episode["spread"].to_numpy(dtype=float)
    n_episodes = len(episode_values)
    mean_episode = float(episode_values.mean())
    t_result = scipy_stats.ttest_1samp(episode_values, 0.0, alternative="greater")
    sign_result = scipy_stats.binomtest(
        int((episode_values > 0).sum()), n_episodes, 0.5, alternative="greater"
    )
    rng = np.random.default_rng(20261119)
    boots = np.array([
        rng.choice(episode_values, n_episodes, replace=True).mean()
        for _ in range(20000)
    ])
    p_boot = float((1 + (boots <= 0).sum()) / (1 + len(boots)))

    # Placebo: randomize the ranking inside each event, preserving the
    # universe, date, episode structure and long/short width.
    placebo = []
    placebo_ic = []
    for _ in range(5000):
        episode_spreads = {}
        episode_ics = {}
        for event in events:
            n = len(event["fwd"])
            perm = rng.permutation(n)
            spread = (
                event["fwd"][perm[:LONG_N]].mean()
                - event["fwd"][perm[-SHORT_N:]].mean()
            )
            episode_spreads.setdefault(event["episode"], []).append(spread)
            shuffled_ic = scipy_stats.spearmanr(
                event["score"][perm], event["fwd"]
            ).statistic
            episode_ics.setdefault(event["episode"], []).append(shuffled_ic)
        placebo.append(np.mean([np.mean(values) for values in episode_spreads.values()]))
        placebo_ic.append(np.mean([np.mean(values) for values in episode_ics.values()]))
    placebo = np.array(placebo)
    placebo_ic = np.array(placebo_ic)
    p_placebo = float((1 + (placebo >= mean_episode).sum()) / (1 + len(placebo)))

    ic_mean = float(episode["ic"].mean())
    ic_t = float(episode["ic"].mean() / (episode["ic"].std(ddof=1) / np.sqrt(n_episodes)))
    p_ic_placebo = float((1 + (placebo_ic >= ic_mean).sum()) / (1 + len(placebo_ic)))

    # Within-event rank regression: return ~ PageRank percentile, event FE.
    # Cluster the standard errors by event and, more conservatively, by episode.
    xs, ys, event_cluster, episode_cluster = [], [], [], []
    for index, event in enumerate(events):
        rank = pd.Series(event["score"]).rank(pct=True).to_numpy(dtype=float)
        x = rank - rank.mean()
        y = event["fwd"] - event["fwd"].mean()
        xs.append(x)
        ys.append(y)
        event_cluster.append(np.full(len(x), index))
        episode_cluster.append(np.full(len(x), event["episode"]))
    x = np.concatenate(xs)
    y = np.concatenate(ys)
    event_cluster = np.concatenate(event_cluster)
    episode_cluster = np.concatenate(episode_cluster)
    denominator = float(x @ x)
    slope = float(x @ y) / denominator
    residual = y - slope * x

    def cluster_se(clusters):
        meat = 0.0
        for cluster in np.unique(clusters):
            mask = clusters == cluster
            meat += float((x[mask] @ residual[mask]) ** 2)
        return float(np.sqrt(meat) / denominator)

    slope_event_t = slope / cluster_se(event_cluster)
    slope_episode_t = slope / cluster_se(episode_cluster)

    # Horse race: PageRank and 126-day momentum in the same within-event
    # regression, still clustered by event and episode.
    pr_parts, mom_parts, y_parts, event_parts, episode_parts = [], [], [], [], []
    for index, event in enumerate(events):
        pr = pd.Series(event["score"]).rank(pct=True).to_numpy(dtype=float)
        mom = pd.Series(event["momentum"]).rank(pct=True).to_numpy(dtype=float)
        target = event["fwd"] - event["fwd"].mean()
        pr_parts.append(pr - pr.mean())
        mom_parts.append(mom - mom.mean())
        y_parts.append(target)
        event_parts.append(np.full(len(target), index))
        episode_parts.append(np.full(len(target), event["episode"]))
    joint_x = np.column_stack([np.concatenate(pr_parts), np.concatenate(mom_parts)])
    joint_y = np.concatenate(y_parts)
    joint_event = np.concatenate(event_parts)
    joint_episode = np.concatenate(episode_parts)
    joint_beta = np.linalg.lstsq(joint_x, joint_y, rcond=None)[0]
    joint_residual = joint_y - joint_x @ joint_beta
    joint_inv = np.linalg.inv(joint_x.T @ joint_x)

    def joint_cluster_se(clusters):
        meat = np.zeros((2, 2))
        for cluster in np.unique(clusters):
            mask = clusters == cluster
            score = joint_x[mask].T @ joint_residual[mask]
            meat += np.outer(score, score)
        covariance = joint_inv @ meat @ joint_inv
        return np.sqrt(np.diag(covariance))

    joint_se_event = joint_cluster_se(joint_event)
    joint_se_episode = joint_cluster_se(joint_episode)
    pr_joint_t_event = joint_beta[0] / joint_se_event[0]
    pr_joint_t_episode = joint_beta[0] / joint_se_episode[0]
    mom_joint_t_event = joint_beta[1] / joint_se_event[1]
    mom_joint_t_episode = joint_beta[1] / joint_se_episode[1]

    result = {
        "n_events": int(len(data)),
        "n_episodes": int(n_episodes),
        "episode_means": [float(value) for value in episode_values],
        "mean_episode_spread": mean_episode,
        "episode_t": float(t_result.statistic),
        "episode_p_one_sided": float(t_result.pvalue),
        "bootstrap_ci95": [float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))],
        "bootstrap_p_one_sided": p_boot,
        "sign_test_positive": int((episode_values > 0).sum()),
        "sign_test_p_one_sided": float(sign_result.pvalue),
        "placebo_p_one_sided": p_placebo,
        "rank_ic_mean": ic_mean,
        "rank_ic_t": ic_t,
        "rank_ic_p_one_sided": float(
            scipy_stats.ttest_1samp(episode["ic"], 0.0, alternative="greater").pvalue
        ),
        "rank_ic_placebo_p_one_sided": p_ic_placebo,
        "rank_slope_per_10pct": float(slope * 0.1),
        "rank_slope_event_t": float(slope_event_t),
        "rank_slope_episode_t": float(slope_episode_t),
        "rank_slope_event_p_one_sided": float(scipy_stats.norm.sf(slope_event_t)),
        "rank_slope_episode_p_one_sided": float(scipy_stats.norm.sf(slope_episode_t)),
        "pr_joint_per_10pct": float(joint_beta[0] * 0.1),
        "pr_joint_event_t": float(pr_joint_t_event),
        "pr_joint_episode_t": float(pr_joint_t_episode),
        "pr_joint_event_p_one_sided": float(scipy_stats.norm.sf(pr_joint_t_event)),
        "pr_joint_episode_p_one_sided": float(scipy_stats.norm.sf(pr_joint_t_episode)),
        "momentum_joint_per_10pct": float(joint_beta[1] * 0.1),
        "momentum_joint_event_t": float(mom_joint_t_event),
        "momentum_joint_episode_t": float(mom_joint_t_episode),
        "momentum_joint_event_p_one_sided": float(scipy_stats.norm.sf(mom_joint_t_event)),
        "momentum_joint_episode_p_one_sided": float(scipy_stats.norm.sf(mom_joint_t_episode)),
        "bonferroni_8_long_short_cells": float(min(1.0, p_boot * 8)),
        "leave_one_episode_out_min": float(
            min(np.delete(episode_values, i).mean() for i in range(n_episodes))
        ),
        "leave_one_episode_out_max": float(
            max(np.delete(episode_values, i).mean() for i in range(n_episodes))
        ),
    }
    for name, start, end in (
        ("development", "2014-08-01", "2021-12-31"),
        ("validation", "2022-01-01", "2023-12-31"),
        ("holdout", "2024-01-01", "2026-12-31"),
    ):
        part = data[(data["date"] >= pd.Timestamp(start)) & (data["date"] <= pd.Timestamp(end))]
        result[name] = {
            "events": int(len(part)),
            "episodes": int(part["episode"].nunique()),
            "event_mean": float(part["spread"].mean()) if len(part) else np.nan,
            "episode_mean": float(part.groupby("episode")["spread"].mean().mean())
            if len(part) else np.nan,
        }
    return result


def _markdown(ledger, current, summary, stats):
    lines = [
        "# Timed PageRank long-short spread",
        "",
        f"Protocol `{PROTOCOL}` · generated {datetime.now(timezone.utc).isoformat(timespec='seconds')} · "
        f"data through {current['as_of']}.",
        "",
        "**Status: training-free spread candidate; not a promotion.**",
        "",
        "## Process",
        "",
        "1. GSB-2 signal: stress + SPY reclaims its 20-day average.",
        "2. Point-in-time top 200 S&P names by trailing dollar volume.",
        "3. Trailing 126-session lead-lag PageRank on the current graph.",
        "4. Long the top 50, short the bottom 50, equal-weight each leg.",
        "5. Hold 126 sessions; record the exact long and short baskets in the ledger.",
        "",
        "No model training and no graph forecast are used.",
        "",
        "## Historical evidence",
        "",
        f"- {summary['n_events']} signals, {summary['n_episodes']} independent episodes.",
        f"- Long leg {summary['mean_long']:+.2%}; short leg {summary['mean_short']:+.2%}.",
        f"- Mean spread **{summary['mean_spread']:+.2%}** per 126 sessions (event t {summary['event_t']:+.2f}).",
        f"- Episode mean **{summary['episode_mean']:+.2%}**, episode t **{summary['episode_t']:+.2f}**, {summary['episode_hit']:.0%} positive.",
        f"- Beta to SPY {summary['beta_spy']:.2f}.",
        f"- Net of 20 bps round trip {summary['net_20bps']:+.2%}; 50 bps {summary['net_50bps']:+.2%}.",
        f"- Splits: development {summary['development']['spread']:+.2%}, validation {summary['validation']['spread']:+.2%}, holdout {summary['holdout']['spread']:+.2%}.",
        f"- Versus momentum spread {summary['mean_spread_minus_momentum']:+.2%} per event "
        f"(event t {summary['event_t_minus_momentum']:+.2f}; episode t {summary['episode_t_minus_momentum']:+.2f}).",
        "",
        f"The long leg alone returned {summary['mean_long']:+.2%} vs SPY {summary.get('mean_spy', float('nan')):+.2%}; "
        "much of the spread comes from the short leg underperforming. Without shorting, this is not a validated long-only buy list.",
        "",
        "The spread is a market-neutral ranking diagnostic. The short leg is not assumed implementable without borrow/locate checks.",
        "",
        "## Statistical inference (episode level)",
        "",
        f"- The independent unit is the stress episode, not the {stats['n_events']} signals. There are **{stats['n_episodes']} episodes**.",
        f"- Mean episode spread **{stats['mean_episode_spread']:+.2%}**; 95% episode-bootstrap interval "
        f"**{stats['bootstrap_ci95'][0]:+.2%} to {stats['bootstrap_ci95'][1]:+.2%}**; "
        f"one-sided t p **{stats['episode_p_one_sided']:.3f}**.",
        f"- Sign test: **{stats['sign_test_positive']}/{stats['n_episodes']}** episodes positive, p **{stats['sign_test_p_one_sided']:.3f}**.",
        f"- Placebo test: randomizing the PageRank ranking within each event gives p **{stats['placebo_p_one_sided']:.3f}**.",
        f"- Rank IC: mean **{stats['rank_ic_mean']:+.3f}**, t **{stats['rank_ic_t']:+.2f}**, p **{stats['rank_ic_p_one_sided']:.3f}**; "
        f"permutation placebo p **{stats['rank_ic_placebo_p_one_sided']:.3f}**.",
        f"- Within-event rank regression: **{stats['rank_slope_per_10pct']:+.2%}** per 10 PageRank percentiles "
        f"(event-cluster t **{stats['rank_slope_event_t']:+.2f}**, p **{stats['rank_slope_event_p_one_sided']:.4f}**; "
        f"episode-cluster t **{stats['rank_slope_episode_t']:+.2f}**, p **{stats['rank_slope_episode_p_one_sided']:.4f}**).",
        f"- PageRank vs momentum horse race: PageRank **{stats['pr_joint_per_10pct']:+.2%}** per 10 percentiles "
        f"(event t **{stats['pr_joint_event_t']:+.2f}**, p **{stats['pr_joint_event_p_one_sided']:.4f}**; "
        f"episode t **{stats['pr_joint_episode_t']:+.2f}**), momentum "
        f"**{stats['momentum_joint_per_10pct']:+.2%}** (event t **{stats['momentum_joint_event_t']:+.2f}**, "
        f"p **{stats['momentum_joint_event_p_one_sided']:.3f}**).",
        f"- Multiple testing: 8 long-short breadth/horizon cells; Bonferroni-adjusted bootstrap p **{stats['bonferroni_8_long_short_cells']:.3f}**.",
        f"- Leave-one-episode-out mean range: **{stats['leave_one_episode_out_min']:+.2%} to {stats['leave_one_episode_out_max']:+.2%}**.",
        f"- Split caveat: development has {stats['development']['episodes']} episodes, validation "
        f"{stats['validation']['episodes']}, holdout {stats['holdout']['episodes']}. The positive holdout is one episode.",
        "",
        "Defensible claim: **PageRank carries statistically significant cross-sectional information** about "
        "126-session returns (rank-IC placebo and within-event rank regression both clear 5%), and it survives "
        "the PageRank-versus-momentum horse race. The top/bottom-50 tail spread is only suggestive (placebo p "
        "above 5%). The holdout is one episode and is not independent confirmation. Treat the ranking result as "
        "the statistically supported claim and the tail spread as the implementation candidate.",
        "",
        "## Current state",
        "",
        f"- Stress: **{current['stress']}** · SPY above 20-day average: **{current['above_ma']}**.",
        f"- Active signal: **{current['active']}**.",
        f"- Last GSB-2 signal: **{current['last_signal']}**.",
    ]
    if current["long"]:
        lines += [
            "- Conditional long basket (not active): " + ", ".join(current["long"]) + ".",
            "- Conditional short basket (not active): " + ", ".join(current["short"]) + ".",
        ]
    lines += [
        "",
        "## Forward ledger",
        "",
        f"Created `{ledger['created_at']}` · {len(ledger['signals'])} recorded signals.",
        "",
    ]
    if ledger["signals"]:
        lines += [
            "| Signal | Entry | Settle | Status | Long | Short | Spread |",
            "|---|---|---|---|---:|---:|---:|",
        ]
        for row in ledger["signals"]:
            long_ret = "—" if row["long_return"] is None else f"{row['long_return']:+.2%}"
            short_ret = "—" if row["short_return"] is None else f"{row['short_return']:+.2%}"
            spread = "—" if row["spread"] is None else f"{row['spread']:+.2%}"
            lines.append(
                f"| {row['signal_date']} | {row['entry_date']} | {row['settle_date'] or '—'} | "
                f"{row['status']} | {long_ret} | {short_ret} | {spread} |"
            )
    else:
        lines.append("No signals since the ledger was created. This is the clean forward test.")
    lines += [
        "",
        "## Guardrails",
        "",
        "- No training and no forecast; only the current trailing graph.",
        "- No signal is backfilled before the ledger creation timestamp.",
        "- Entry is the next session's close; holding period is 126 sessions.",
        "- The historical holdout has been inspected; the ledger is the clean test.",
        "- Short-leg implementation, borrow, taxes and market impact are not modeled.",
        "- Research diagnostic, not investment advice.",
        "",
    ]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="update the ledger only")
    parser.add_argument("--report", action="store_true", help="update the ledger and write the report")
    args = parser.parse_args()
    if not args.check and not args.report:
        args.report = True

    cross, timing, prices, members, total_returns, logret, dollar_volume = _load_inputs()
    ledger = _load_ledger()
    created = pd.Timestamp(ledger["created_at"]).tz_localize(None)
    signal_dates = [
        date for date in timing.index[timing["signal"].fillna(False)]
        if date > created and date <= prices.index[-1]
    ]
    appended = _append_signals(
        ledger, signal_dates, prices, members, logret, dollar_volume
    )
    _settle(ledger, prices, total_returns, cross)
    ledger["last_checked"] = str(prices.index[-1].date())

    legs = None
    if args.report:
        latest = timing.index[timing.index <= prices.index[-1]][-1]
        legs = _legs(latest, prices, members, logret, dollar_volume)
    current = _current(timing, prices, legs)
    with open(LEDGER_PATH, "w") as handle:
        json.dump(ledger, handle, indent=2)

    if args.report:
        start = pd.Timestamp(START)
        historical = [
            date for date in timing.index[timing["signal"].fillna(False)]
            if start <= date <= prices.index[-1]
        ]
        records, events = _backtest(
            historical, cross, prices, members, total_returns, logret, dollar_volume
        )
        summary = _summary(records)
        stats = _stats(events)
        with open(STATS_PATH, "w") as handle:
            json.dump(stats, handle, indent=2)
        with open(REPORT_PATH, "w") as handle:
            handle.write(_markdown(ledger, current, summary, stats))

    print(json.dumps({
        "protocol": PROTOCOL,
        "appended": appended,
        "ledger_signals": len(ledger["signals"]),
        "current": current,
    }, indent=2))


if __name__ == "__main__":
    main()
