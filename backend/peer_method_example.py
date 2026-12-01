"""Export one real example of the downside peer-momentum graph.

The poster figure reads ``data/demo/peer_method_example.json``.  This script
rebuilds the example from the latest panel date.

Run from backend/:

    ../venv/bin/python peer_method_example.py
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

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
OUT = os.path.join(ROOT, "data", "demo", "peer_method_example.json")
SEED = 20261201
WINDOW = 126
LAG = 3
TOP_K = 3


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", default=None,
                        help="snapshot date (YYYY-MM-DD); defaults to the latest panel date")
    parser.add_argument("--out", default=OUT, help="output JSON path")
    parser.add_argument("--pair", default=None, metavar="LEADER:FOLLOWER",
                        help="highlight this edge instead of the highest-correlation one")
    args = parser.parse_args()

    data = load_market_data(include_outcomes=True)
    prices, members = data["prices"], data["members"]
    logret = np.log(prices.where(prices > 0)).diff()
    dollar_volume = load_dollar_volume(prices)
    if args.date:
        stamp = pd.Timestamp(args.date)
        p = int(prices.index.get_indexer([stamp], method="ffill")[0])
        if p < WINDOW:
            raise SystemExit(f"{args.date} is too early for a {WINDOW}-session window")
    else:
        p = len(prices.index) - 1
    date = prices.index[p]
    names = fs._universe(p, prices, members, logret, dollar_volume)
    if names is None:
        raise SystemExit("universe unavailable")
    window = logret[names].iloc[p - WINDOW + 1 : p + 1]
    lead, strength = lls.lead_matrix_conditional(window, LAG, "downside")
    adjacency = gv.sparse_graph(lead, strength, None, top_k=TOP_K, margin=0.05, min_t=2.5)
    scores = lls.graph_scores(adjacency, names, logret, prices, p)
    valid = (adjacency.sum(axis=0) + adjacency.sum(axis=1)) > 0
    rng = np.random.default_rng(SEED + p)
    score = scores["peer_momentum_21"].where(valid)
    score = score + pd.Series(rng.normal(0.0, 1e-6, len(score)), index=names)
    picks = score.dropna().sort_values(ascending=False, kind="stable").head(10).index.tolist()
    r21 = logret[names].iloc[p - 20 : p + 1].sum()

    edges = []
    for follower in names:
        leader_idx = np.flatnonzero(adjacency[names.index(follower)])
        for j in leader_idx:
            edges.append({
                "leader": names[int(j)],
                "follower": follower,
                "weight": float(adjacency[names.index(follower), int(j)]),
            })
    edges = sorted(edges, key=lambda row: row["weight"], reverse=True)[:12]
    nodes = sorted({row["leader"] for row in edges} | {row["follower"] for row in edges})
    leader_strength = pd.Series(adjacency.sum(axis=0), index=names)

    def pair_points_for(candidate: dict) -> tuple[float, np.ndarray, np.ndarray]:
        leader_returns = window[candidate["leader"]]
        follower_next = logret[candidate["follower"]].shift(-1).reindex(window.index)
        mask = (leader_returns < 0) & follower_next.notna()
        cx = leader_returns[mask].to_numpy(float)
        cy = follower_next[mask].to_numpy(float)
        corr_value = float(np.corrcoef(cx, cy)[0, 1]) if len(cx) > 2 else np.nan
        return corr_value, cx, cy

    pair = None
    xs = ys = None
    best_corr = -np.inf
    if args.pair:
        leader, _, follower = args.pair.partition(":")
        chosen = next((row for row in edges
                       if row["leader"] == leader and row["follower"] == follower), None)
        if chosen is None:
            raise SystemExit(f"{args.pair} is not among the displayed edges")
        pair = chosen
        best_corr, xs, ys = pair_points_for(chosen)
    else:
        for candidate in edges:
            leader_returns = window[candidate["leader"]]
            follower_next = logret[candidate["follower"]].shift(-1).reindex(window.index)
            mask = (leader_returns < 0) & follower_next.notna()
            if int(mask.sum()) <= 10:
                continue
            cx = leader_returns[mask].to_numpy(float)
            cy = follower_next[mask].to_numpy(float)
            corr_value = float(np.corrcoef(cx, cy)[0, 1])
            if corr_value > best_corr:
                best_corr = corr_value
                pair = candidate
                xs, ys = cx, cy
    if pair is None:
        pair = edges[0]
        leader_returns = window[pair["leader"]]
        follower_next = logret[pair["follower"]].shift(-1).reindex(window.index)
        mask = (leader_returns < 0) & follower_next.notna()
        xs = leader_returns[mask].to_numpy(float)
        ys = follower_next[mask].to_numpy(float)
        best_corr = float(np.corrcoef(xs, ys)[0, 1]) if len(xs) > 2 else None
    pair_points = [{"x": float(x), "y": float(y)} for x, y in zip(xs, ys)]
    pair_corr = best_corr

    payload = {
        "date": str(date.date()),
        "universe_size": len(names),
        "n_edges": int((adjacency > 0).sum()),
        "n_leaders": int((adjacency.sum(axis=0) > 0).sum()),
        "n_followers": int((adjacency.sum(axis=1) > 0).sum()),
        "edges": edges,
        "nodes": nodes,
        "leaders": [
            {"name": name, "r21": float(r21.get(name, 0.0)),
             "out_strength": float(leader_strength.get(name, 0.0))}
            for name in nodes if leader_strength.get(name, 0.0) > 0
        ],
        "scores": [
            {"name": name, "score": float(score.get(name, np.nan)),
             "r21": float(r21.get(name, 0.0)), "picked": name in picks}
            for name in score.dropna().sort_values(ascending=False, kind="stable").head(12).index
        ],
        "node_scores": {
            name: {
                "score": float(score.get(name, np.nan)),
                "r21": float(r21.get(name, 0.0)),
                "picked": name in picks,
            }
            for name in nodes
        },
        "picks": picks,
        "pair": {
            "leader": pair["leader"],
            "follower": pair["follower"],
            "weight": pair["weight"],
            "points": pair_points,
            "n": len(pair_points),
            "corr": pair_corr,
        },
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
    print(f"wrote {out}")
    print(f"{date.date()} · universe {len(names)} · edges {payload['n_edges']} · picks {picks}")
    print("nodes:", " ".join(payload["nodes"]))
    print("pair:", payload["pair"]["leader"], "->", payload["pair"]["follower"])


if __name__ == "__main__":
    main()
