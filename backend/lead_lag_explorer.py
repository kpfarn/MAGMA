"""Build the interactive lead-lag explorer data.

Creates ``data/demo/lead_lag_explorer.json`` with quarterly snapshots of the
downside-conditioned peer-momentum graph.  The dashboard page ``/lead-lag``
reads this file and renders an interactive network.

Run from backend/:

    ../venv/bin/python lead_lag_explorer.py
"""

from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

try:  # flat imports when run from backend/
    import frequent_signal as fs
    import graph_variants as gv
    import lead_lag_search as lls
    from head_pit_eval import load_dollar_volume
    from panel import load_market_data
except ImportError:  # package import
    from . import frequent_signal as fs
    from . import graph_variants as gv
    from . import lead_lag_search as lls
    from .head_pit_eval import load_dollar_volume
    from .panel import load_market_data

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = os.path.join(ROOT, "data", "demo", "lead_lag_explorer.json")
SEED = 20261201
WINDOW = 126
LAG = 3
TOP_K = 3
TOP_N = fs.TOP_N


def _downside_leader_corr(window: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    return lls.lead_matrix_conditional(window, LAG, "downside")


def build_snapshot(p: int, prices: pd.DataFrame, members: pd.DataFrame,
                   logret: pd.DataFrame, dollar_volume: pd.DataFrame) -> dict | None:
    date = prices.index[p]
    names = fs._universe(p, prices, members, logret, dollar_volume)
    if names is None:
        return None
    window = logret[names].iloc[p - WINDOW + 1 : p + 1]
    lead, strength = _downside_leader_corr(window)
    adjacency = gv.sparse_graph(lead, strength, None, top_k=TOP_K, margin=0.05, min_t=2.5)
    if adjacency.sum() <= 0:
        return None
    scores = lls.graph_scores(adjacency, names, logret, prices, p)
    valid = (adjacency.sum(axis=0) + adjacency.sum(axis=1)) > 0
    rng = np.random.default_rng(SEED + p)
    peer = scores["peer_momentum_21"].where(valid)
    peer = peer + pd.Series(rng.normal(0.0, 1e-6, len(peer)), index=names)
    picks = peer.dropna().sort_values(ascending=False, kind="stable").head(TOP_N).index.tolist()
    ranks = peer.rank(ascending=False, method="first")

    out_strength = pd.Series(adjacency.sum(axis=0), index=names)
    in_strength = pd.Series(adjacency.sum(axis=1), index=names)
    leaders = out_strength.sort_values(ascending=False, kind="stable").head(14).index.tolist()
    followers = in_strength.sort_values(ascending=False, kind="stable").head(14).index.tolist()
    selected = list(dict.fromkeys(followers + leaders + picks[:4]))

    edges = []
    for follower in selected:
        row = adjacency[names.index(follower)]
        for leader_idx in np.flatnonzero(row):
            leader = names[int(leader_idx)]
            if leader in selected:
                edges.append({
                    "source": leader,
                    "target": follower,
                    "weight": float(row[int(leader_idx)]),
                })
    if len(edges) < 8:
        # Keep the network legible by pulling the strongest edges and their nodes.
        all_edges = []
        for follower in names:
            row = adjacency[names.index(follower)]
            for leader_idx in np.flatnonzero(row):
                all_edges.append((names[int(leader_idx)], follower, float(row[int(leader_idx)])))
        all_edges.sort(key=lambda x: x[2], reverse=True)
        for leader, follower, weight in all_edges[:30]:
            if leader not in selected:
                selected.append(leader)
            if follower not in selected:
                selected.append(follower)
            edges.append({"source": leader, "target": follower, "weight": weight})

    nodes = []
    for name in selected:
        out_v = float(out_strength.get(name, 0.0))
        in_v = float(in_strength.get(name, 0.0))
        if out_v > 0 and in_v > 0:
            role = "both"
        elif out_v > 0:
            role = "leader"
        elif in_v > 0:
            role = "follower"
        else:
            role = "pick"
        nodes.append({
            "id": name,
            "r21": float(logret[name].iloc[p - 20 : p + 1].sum()),
            "score": None if pd.isna(peer.get(name)) else float(peer.get(name)),
            "rank": None if pd.isna(ranks.get(name)) else int(ranks.get(name)),
            "picked": name in picks,
            "out_strength": out_v,
            "in_strength": in_v,
            "role": role,
        })

    return {
        "date": str(date.date()),
        "asof_i": int(p),
        "universe_size": len(names),
        "n_edges_total": int((adjacency > 0).sum()),
        "nodes": nodes,
        "edges": edges,
        "picks": picks,
    }


def main() -> None:
    data = load_market_data(include_outcomes=True)
    prices, members = data["prices"], data["members"]
    logret = np.log(prices.where(prices > 0)).diff()
    dollar_volume = load_dollar_volume(prices)

    dates = pd.date_range("2014-09-30", prices.index[-1], freq="QS")
    snapshots = []
    for date in dates:
        prior = prices.index[prices.index <= date]
        if not len(prior):
            continue
        p = prices.index.get_loc(prior[-1])
        if p < 252:
            continue
        snapshot = build_snapshot(p, prices, members, logret, dollar_volume)
        if snapshot:
            snapshots.append(snapshot)

    # Always include the latest available close, even if it is between quarters.
    latest_p = len(prices.index) - 1
    latest_date = str(prices.index[latest_p].date())
    if not snapshots or snapshots[-1]["date"] != latest_date:
        snapshot = build_snapshot(latest_p, prices, members, logret, dollar_volume)
        if snapshot:
            snapshots.append(snapshot)

    payload = {
        "method": "downside peer momentum",
        "protocol": "lead-lag-explorer-v1",
        "generated_at": pd.Timestamp.now(tz="UTC").isoformat(),
        "window": WINDOW,
        "lag": LAG,
        "top_k": TOP_K,
        "top_n": TOP_N,
        "snapshots": snapshots,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=1)
    print(f"wrote {OUT} · {len(snapshots)} snapshots · last {snapshots[-1]['date'] if snapshots else '—'}")


if __name__ == "__main__":
    main()
