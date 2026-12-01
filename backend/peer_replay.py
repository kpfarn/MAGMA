"""Walk-forward replay of the peer-momentum gap filler from a chosen date.

This is **not** a clean prospective forward test.  The signal was selected using
data through 2026-10-02; starting after that is out-of-sample in fit, but the
start date is chosen after seeing the October-November outcomes.  It is useful
as a sanity check, not as validation.

At every weekly grid date on/after ``--start``:

1. select the PIT top-200 universe;
2. if inside a 21-session post-GSB-2 hold, use the rebound top-10;
3. otherwise use the downside peer-momentum top-10;
4. enter at the next session close and settle 21 sessions later.

Controls: cash between signals (existing), coskew gap, random gap, shuffled
peer score, own momentum, peer at GSB events.

Run from backend/:

    ../venv/bin/python peer_replay.py --start 2026-10-09
"""

from __future__ import annotations

import argparse
import json
import os

import numpy as np
import pandas as pd

try:  # flat imports when run from backend/
    import buy_screener as bs
    import coskew_forward as cf
    import frequent_signal as fs
    import novel_gap_methods as ngm
    import timed_stock_signal as ts
    from head_pit_eval import corr, forward_targets, load_dollar_volume
    from panel import load_market_data
except ImportError:  # package import
    from . import buy_screener as bs
    from . import coskew_forward as cf
    from . import frequent_signal as fs
    from . import novel_gap_methods as ngm
    from . import timed_stock_signal as ts
    from .head_pit_eval import corr, forward_targets, load_dollar_volume
    from .panel import load_market_data

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
PROTOCOL = "peer-replay-v1"
SEED = 20261130
HORIZON = ngm.HORIZON
TOP_N = ngm.TOP_N
COST = ngm.ROUND_TRIP_COST


def _picks(kind: str, p: int, names: list[str], prices: pd.DataFrame,
           logret: pd.DataFrame, spy_log: pd.Series, dollar_volume: pd.DataFrame,
           rebound: pd.Series, peer: pd.Series, rng: np.random.Generator) -> tuple[list[str], pd.Series | None]:
    if kind == "rebound":
        score = rebound
    elif kind == "peer":
        score = peer
    elif kind == "coskew":
        score = ngm.coskew_score(p, names, logret, spy_log)
    elif kind == "shuffled_peer":
        score = pd.Series(rng.permutation(peer.to_numpy()), index=names)
    elif kind == "own_momentum":
        score = logret[names].iloc[p - 20 : p + 1].sum()
    elif kind == "random":
        pool = [name for name in names if pd.notna(peer.get(name))]
        chosen = list(rng.choice(pool, size=min(TOP_N, len(pool)), replace=False)) if pool else []
        return [str(x) for x in chosen], None
    else:
        raise ValueError(kind)
    chosen = score.dropna().sort_values(ascending=False, kind="stable").head(TOP_N).index.tolist()
    return chosen, score


def _forward_basket(total_returns: pd.DataFrame, picks: list[str], entry_i: int) -> float | None:
    return cf._basket_return(total_returns, picks, entry_i, HORIZON)


def build_replay(start: str) -> dict:
    cross = pd.read_csv(
        os.path.join(ROOT, "data", "external", "market_graph_v1", "prices.csv"),
        index_col=0,
        parse_dates=True,
    )
    data = load_market_data(include_outcomes=True)
    prices, members = data["prices"], data["members"]
    total_returns = data["total_loss_returns"]
    logret = np.log(prices.where(prices > 0)).diff()
    dollar_volume = load_dollar_volume(prices)
    spy_log = np.log(cross["SPY"]).diff().reindex(prices.index)
    timing = cf._timing_frame(prices, cross)

    start_pos = max(bs.BETA_WINDOW, int(prices.index.searchsorted(pd.Timestamp(start))))
    # Use the same weekly grid anchor as the research harness.
    grid_anchor = max(bs.BETA_WINDOW, int(prices.index.searchsorted(pd.Timestamp(ngm.START))))
    positions = [p for p in range(grid_anchor, len(prices.index), ngm.STEP) if p >= start_pos]
    snapshots = []
    for p in positions:
        date = prices.index[p]
        names = fs._universe(p, prices, members, logret, dollar_volume)
        if names is None:
            continue
        entry_i = p + 1
        settled = entry_i + HORIZON < len(prices.index)
        state = cf._state(timing.loc[date], "peer")
        in_hold = state == "gsb_rebound"
        rebound = bs.rebound_scores(logret.iloc[p - 251 : p + 1], prices, names, p)
        peer = cf._peer_score(p, names, logret, prices)
        rng = np.random.default_rng(SEED + p)
        scores = {
            "candidate": "rebound" if in_hold else "peer",
            "existing": "rebound" if in_hold else "cash",
            "coskew": "rebound" if in_hold else "coskew",
            "random": "rebound" if in_hold else "random",
            "shuffled": "rebound" if in_hold else "shuffled_peer",
            "ownmom": "rebound" if in_hold else "own_momentum",
            "peer_at_gsb": "peer" if in_hold else "cash",
        }
        row = {
            "asof": str(date.date()),
            "asof_i": int(p),
            "entry_date": str(prices.index[entry_i].date()) if entry_i < len(prices.index) else None,
            "status": "settled" if settled else "pending",
            "state": state,
            "picks": {},
            "returns": {},
            "net": {},
            "ew_return": None,
            "spy_return": None,
            "ic": None,
        }
        universe_forward = forward_targets(total_returns, names, p, HORIZON)
        if universe_forward is not None:
            row["ew_return"] = float(np.mean(universe_forward["return"]))
        row["spy_return"] = ts._spy_return(cross, date, HORIZON)
        for label, kind in scores.items():
            if kind == "cash":
                row["picks"][label] = []
                row["returns"][label] = 0.0
                row["net"][label] = 0.0
                continue
            picks, score = _picks(kind, p, names, prices, logret, spy_log, dollar_volume, rebound, peer, rng)
            row["picks"][label] = picks
            if not settled or not picks:
                row["returns"][label] = None
                row["net"][label] = None
                continue
            basket = _forward_basket(total_returns, picks, entry_i)
            row["returns"][label] = basket
            row["net"][label] = None if basket is None else float(basket - COST)
            if label == "candidate" and score is not None and universe_forward is not None:
                forward = pd.Series(universe_forward["return"], index=names)
                common = score.index.intersection(forward.index)
                row["ic"] = float(corr(score.loc[common].to_numpy(float), forward.loc[common].to_numpy(float))) if len(common) > 2 else None
        snapshots.append(row)

    settled_rows = [row for row in snapshots if row["status"] == "settled"]
    def summary(label: str) -> dict:
        values = [row["net"][label] for row in settled_rows if row["net"].get(label) is not None]
        if not values:
            return {"n": 0}
        arr = np.array(values, dtype=float)
        return {
            "n": int(len(arr)),
            "mean_net_pct": round(100 * float(arr.mean()), 3),
            "hit": round(float((arr > 0).mean()), 3),
            "min_pct": round(100 * float(arr.min()), 3),
            "max_pct": round(100 * float(arr.max()), 3),
        }
    labels = ("candidate", "existing", "coskew", "random", "shuffled", "ownmom", "peer_at_gsb")
    summaries = {label: summary(label) for label in labels}
    candidate = [row["net"]["candidate"] for row in settled_rows if row["net"].get("candidate") is not None]
    existing = [row["net"]["existing"] for row in settled_rows if row["net"].get("existing") is not None]
    paired = None
    if candidate and existing and len(candidate) == len(existing):
        diff = np.array(candidate) - np.array(existing)
        paired = {
            "n": int(len(diff)),
            "mean_pct": round(100 * float(diff.mean()), 3),
            "positive": int((diff > 0).sum()),
        }
    ics = [row["ic"] for row in settled_rows if row["ic"] is not None]
    return {
        "protocol": PROTOCOL,
        "generated_at": pd.Timestamp.now(tz="UTC").isoformat(),
        "start": start,
        "data_end": str(prices.index[-1].date()),
        "grid_dates": len(snapshots),
        "settled": len(settled_rows),
        "pending": len(snapshots) - len(settled_rows),
        "summaries": summaries,
        "candidate_minus_existing": paired,
        "ic_mean": round(float(np.mean(ics)), 4) if ics else None,
        "snapshots": snapshots,
    }


def markdown(payload: dict) -> str:
    s = payload["summaries"]
    lines = [
        "# Peer-momentum replay from October",
        "",
        f"Protocol `{PROTOCOL}` · generated {payload['generated_at']} · data through {payload['data_end']}.",
        "",
        "**This is a walk-forward replay, not a clean prospective forward test.** The "
        "signal definition was chosen using data through 2026-10-02, and the October "
        "start was chosen after seeing the October–November outcomes. It is a sanity "
        "check only.",
        "",
        f"Start: **{payload['start']}** · grid dates: {payload['grid_dates']} · "
        f"settled: {payload['settled']} · pending: {payload['pending']}.",
        "",
        "## Settled 21-session baskets",
        "",
        "| Sleeve | n | Mean net % | Hit | Min % | Max % |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for label in ("candidate", "existing", "coskew", "random", "shuffled", "ownmom", "peer_at_gsb"):
        row = s[label]
        if not row.get("n"):
            lines.append(f"| `{label}` | 0 | – | – | – | – |")
            continue
        lines.append(
            f"| `{label}` | {row['n']} | {row['mean_net_pct']:+.3f} | {row['hit']:.2f} | "
            f"{row['min_pct']:+.2f} | {row['max_pct']:+.2f} |"
        )
    if payload["candidate_minus_existing"]:
        diff = payload["candidate_minus_existing"]
        lines.extend([
            "",
            f"Candidate minus existing: **{diff['mean_pct']:+.3f}%** across {diff['n']} settled "
            f"observations ({diff['positive']} positive).",
        ])
    lines.extend([
        "",
        f"Mean candidate IC: {payload['ic_mean'] if payload['ic_mean'] is not None else '–'}.",
        "",
        "## Snapshots",
        "",
        "| As-of | Status | State | Candidate net % | Existing net % | Coskew net % |",
        "|---|---|---|---:|---:|---:|",
    ])
    for row in payload["snapshots"]:
        def fmt(value):
            return "–" if value is None else f"{100 * value:+.2f}"
        lines.append(
            f"| {row['asof']} | {row['status']} | {row['state']} | "
            f"{fmt(row['net'].get('candidate'))} | {fmt(row['net'].get('existing'))} | "
            f"{fmt(row['net'].get('coskew'))} |"
        )
    lines.extend([
        "",
        "## Read",
        "",
        "With only a handful of settled observations, this is a direction check, not "
        "evidence. A positive replay does not validate the signal; a negative replay "
        "does not kill it. The clean test remains the prospective ledger.",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", default="2026-10-09")
    args = parser.parse_args()
    payload = build_replay(args.start)
    stem = f"peer_replay_{args.start}"
    json_path = os.path.join(DEMO, f"{stem}.json")
    md_path = os.path.join(DEMO, f"{stem}.md")
    with open(json_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, default=str)
    with open(md_path, "w", encoding="utf-8") as handle:
        handle.write(markdown(payload))
    print(f"wrote {json_path}")
    print(f"wrote {md_path}")
    print(f"grid dates={payload['grid_dates']} settled={payload['settled']} pending={payload['pending']}")
    for label, row in payload["summaries"].items():
        if row.get("n"):
            print(f"  {label:12s} n={row['n']} mean={row['mean_net_pct']:+.3f}% hit={row['hit']:.2f}")
    if payload["candidate_minus_existing"]:
        print(f"  candidate - existing: {payload['candidate_minus_existing']}")


if __name__ == "__main__":
    main()
