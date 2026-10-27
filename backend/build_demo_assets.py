"""Build the precomputed demo assets used by the dashboard.

Writes:
    data/demo/leaderboard_1.5.json
    data/demo/leaderboard_2.5.json
    data/demo/pagerank_history_1.5.json
    data/demo/pagerank_history_2.5.json

The 1.5 graph is the denser view used by the UI; 2.5 is the research default.
The monthly history is built from the same graph-feature panel as the ablation,
so the sparkline and movers stay consistent with the leaderboard.

The first run rebuilds the 1.5 graph (~6 min). Later runs reuse the graph cache.
"""

import json
import os

import pandas as pd

try:  # flat imports when run from inside backend/
    from ablation import graph_panel, load_demo
    import app as demo_app
except ImportError:  # package import: python -m backend.build_demo_assets
    from .ablation import graph_panel, load_demo
    from . import app as demo_app

DEMO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "demo")
WINDOW = 126
MAX_LAG = 3
TOP_K = 3
MARGIN = 0.05
EVERY = 21
MIN_TS = (1.5, 2.5)


def graph_cache(min_t: float) -> str:
    return os.path.join(
        DEMO,
        f"graph_features_{WINDOW}_{MAX_LAG}_{TOP_K}_{MARGIN}_{min_t}_{EVERY}.csv",
    )


def read_graph(path: str) -> pd.DataFrame:
    graph = pd.read_csv(path, index_col=[0, 1])
    graph.index = pd.MultiIndex.from_arrays(
        [pd.to_datetime(graph.index.get_level_values(0)), graph.index.get_level_values(1)],
        names=["date", "ticker"],
    )
    return graph


def load_or_build_graph(closes, members, min_t: float) -> pd.DataFrame:
    path = graph_cache(min_t)
    if os.path.exists(path):
        print(f"loaded graph cache {min_t}: {path}", flush=True)
        return read_graph(path)
    print(f"building graph features for min_t={min_t}...", flush=True)
    graph = graph_panel(
        closes,
        members,
        window=WINDOW,
        max_lag=MAX_LAG,
        top_k=TOP_K,
        margin=MARGIN,
        min_t=min_t,
        every=EVERY,
    )
    graph.to_csv(path)
    print(f"wrote graph cache {min_t}: {path}", flush=True)
    return graph


def history_for(closes, graph: pd.DataFrame, min_t: float) -> dict:
    """Monthly 1-based PageRank ranks for every ticker, with nulls for gaps."""
    dates = closes.index[WINDOW::EVERY]
    used = []
    ranks = {ticker: [] for ticker in closes.columns}
    for date in dates:
        try:
            raw = graph.xs(date, level="date")["graph_pagerank"].dropna()
        except KeyError:
            continue
        if raw.empty:
            continue
        ranked = raw.rank(ascending=False, method="min")
        used.append(date)
        for ticker in closes.columns:
            value = ranked.get(ticker)
            ranks[ticker].append(int(value) if pd.notna(value) else None)
    return {
        "min_t": min_t,
        "window": WINDOW,
        "max_lag": MAX_LAG,
        "top_k": TOP_K,
        "margin": MARGIN,
        "every": EVERY,
        "as_of": used[-1].date().isoformat() if used else None,
        "dates": [date.date().isoformat() for date in used],
        "ranks": ranks,
    }


def main() -> None:
    closes, members = load_demo()
    os.makedirs(DEMO, exist_ok=True)
    for min_t in MIN_TS:
        graph = load_or_build_graph(closes, members, min_t)
        history = history_for(closes, graph, min_t)
        history_path = os.path.join(DEMO, f"pagerank_history_{min_t:g}.json")
        with open(history_path, "w") as handle:
            json.dump(history, handle, indent=2)
        print(f"wrote {history_path} ({len(history['dates'])} monthly points)", flush=True)

        board = demo_app.leaderboard(
            tuple(demo_app.DEMO_UNIVERSE),
            WINDOW,
            MAX_LAG,
            TOP_K,
            MARGIN,
            min_t,
        )
        board_path = os.path.join(DEMO, f"leaderboard_{min_t:g}.json")
        with open(board_path, "w") as handle:
            json.dump(board, handle, indent=2)
        print(f"wrote {board_path} ({len(board['edges'])} edges)", flush=True)


if __name__ == "__main__":
    main()
