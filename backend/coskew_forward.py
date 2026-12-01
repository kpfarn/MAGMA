"""Append-only forward ledger: GSB-2 rebound plus a gap-filler sleeve.

The deployed rule is:

- if the date is inside a 21-session post-GSB-2 hold window, hold the
  84-session rebound top-10;
- otherwise hold either the low-coskew top-10 (``--gap coskew``) or the
  downside-conditioned peer-momentum top-10 (``--gap peer``).

The ledger takes a weekly snapshot (at least five sessions apart, or immediately
when the state changes), records the picks at the as-of close, enters at the
next session's close, and settles the equal-weight basket after 21 sessions
using the total-loss return panel.  It never backfills a snapshot dated before
the ledger was created.

Run from backend/:

    ../venv/bin/python coskew_forward.py --gap coskew
    ../venv/bin/python coskew_forward.py --gap peer
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

try:  # flat imports when run from backend/
    import buy_screener as bs
    import frequent_signal as fs
    import graph_variants as gv
    import lead_lag_search as lls
    import novel_gap_methods as ngm
    import timed_stock_signal as ts
    from head_pit_eval import load_dollar_volume
    from panel import load_market_data
except ImportError:  # package import
    from . import buy_screener as bs
    from . import frequent_signal as fs
    from . import graph_variants as gv
    from . import lead_lag_search as lls
    from . import novel_gap_methods as ngm
    from . import timed_stock_signal as ts
    from .head_pit_eval import load_dollar_volume
    from .panel import load_market_data

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
HORIZON = ngm.HORIZON
TOP_N = ngm.TOP_N
MIN_GAP_SESSIONS = ngm.STEP
ROUND_TRIP_COST = ngm.ROUND_TRIP_COST
SEED = 20261129

GAP_CONFIG = {
    "coskew": {
        "protocol": "gsb-coskew-forward-v1",
        "ledger": os.path.join(DEMO, "coskew_gap_forward.json"),
        "report": os.path.join(DEMO, "coskew_gap_forward.md"),
        "source": "coskew10",
        "label": "low-coskew",
    },
    "peer": {
        "protocol": "gsb-peer-forward-v1",
        "ledger": os.path.join(DEMO, "lead_lag_peer_forward.json"),
        "report": os.path.join(DEMO, "lead_lag_peer_forward.md"),
        "source": "peer_momentum_21",
        "label": "downside peer momentum",
    },
}


def _timing_frame(prices: pd.DataFrame, cross: pd.DataFrame) -> pd.DataFrame:
    _, timing = ts._timing_frame()
    hold = pd.Series(False, index=timing.index)
    for date in timing.index[timing["signal"].fillna(False)]:
        position = timing.index.searchsorted(date)
        hold.iloc[position : position + HORIZON] = True
    timing = timing.assign(in_gsb_hold=hold.astype(bool))
    return timing.reindex(prices.index).ffill()


def _state(row: pd.Series, gap: str = "coskew") -> str:
    return "gsb_rebound" if bool(row.get("in_gsb_hold", False)) else f"gap_{gap}"


def _peer_score(p: int, names: list[str], logret: pd.DataFrame, prices: pd.DataFrame) -> pd.Series:
    window = logret[names].iloc[p - 125 : p + 1]
    lead, strength = lls.lead_matrix_conditional(window, 3, "downside")
    adjacency = gv.sparse_graph(lead, strength, None, top_k=3, margin=0.05, min_t=2.5)
    if adjacency.sum() <= 0:
        return pd.Series(np.nan, index=names)
    base = lls.graph_scores(adjacency, names, logret, prices, p)
    valid = (adjacency.sum(axis=0) + adjacency.sum(axis=1)) > 0
    score = base["peer_momentum_21"].where(valid)
    return score + pd.Series(np.random.default_rng(SEED + p).normal(0.0, 1e-6, len(score)), index=names)


def _picks(p: int, state: str, prices: pd.DataFrame, members: pd.DataFrame,
           logret: pd.DataFrame, dollar_volume: pd.DataFrame, spy_log: pd.Series,
           gap: str = "coskew") -> tuple[list[str], list[str], pd.Series | None]:
    names = fs._universe(p, prices, members, logret, dollar_volume)
    if names is None:
        return [], [], None
    history = logret.iloc[p - 251 : p + 1]
    if state == "gsb_rebound":
        score = bs.rebound_scores(history, prices, names, p)
    elif gap == "peer":
        score = _peer_score(p, names, logret, prices)
    else:
        score = ngm.coskew_score(p, names, logret, spy_log)
    chosen = score.dropna().sort_values(ascending=False, kind="stable").head(TOP_N).index.tolist()
    return names, chosen, score


def _basket_return(total_returns: pd.DataFrame, picks: list[str], entry_i: int, horizon: int) -> float | None:
    window = total_returns.iloc[entry_i : entry_i + horizon].reindex(columns=picks)
    if len(window) < horizon:
        return None
    values = np.nan_to_num(window.to_numpy(dtype=float), nan=0.0, posinf=0.0, neginf=-1.0)
    values = np.clip(values, -1.0, None)
    per_name = np.prod(1.0 + values, axis=0) - 1.0
    return float(per_name.mean())


def update_ledger(gap: str = "coskew", seed_latest: bool = False) -> dict:
    if gap not in GAP_CONFIG:
        raise ValueError(f"unknown gap {gap}")
    config = GAP_CONFIG[gap]
    ledger_path = config["ledger"]
    report_md = config["report"]
    protocol = config["protocol"]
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
    timing = _timing_frame(prices, cross)

    now = datetime.now(timezone.utc)
    if os.path.exists(ledger_path):
        with open(ledger_path, encoding="utf-8") as handle:
            ledger = json.load(handle)
    else:
        ledger = {
            "protocol": protocol,
            "gap": gap,
            "gap_label": config["label"],
            "created_at": now.isoformat(timespec="seconds"),
            "horizon": HORIZON,
            "top_n": TOP_N,
            "round_trip_cost": ROUND_TRIP_COST,
            "snapshots": [],
            "last_checked": None,
        }

    created = pd.Timestamp(ledger["created_at"])
    if created.tzinfo is not None:
        created = created.tz_convert("UTC").tz_localize(None)
    created_date = created.normalize()

    latest_p = len(prices.index) - 1
    latest_date = prices.index[latest_p]
    latest_state = _state(timing.loc[latest_date], gap)
    latest_row = timing.loc[latest_date]
    known = {row["asof"] for row in ledger["snapshots"]}
    last = ledger["snapshots"][-1] if ledger["snapshots"] else None
    last_i = prices.index.get_loc(pd.Timestamp(last["asof"])) if last and pd.Timestamp(last["asof"]) in prices.index else -10**9
    state_change = last is not None and last.get("state") != latest_state
    due = (latest_p - last_i) >= MIN_GAP_SESSIONS
    # Never turn a panel date that predates the ledger into a prospective entry
    # by default.  ``seed_latest`` is an explicit opt-in for starting from the
    # latest available close when the data vendor has not yet published today's
    # close; the snapshot is flagged as a seed.
    allow_precreation = seed_latest and not ledger["snapshots"]
    record_snapshot = (
        str(latest_date.date()) not in known
        and (latest_date.normalize() >= created_date or allow_precreation)
        and (last is None or state_change or due)
    )
    watchlist: dict | None = None
    if record_snapshot:
        names, picks, score = _picks(
            latest_p, latest_state, prices, members, logret, dollar_volume, spy_log, gap=gap
        )
        if picks:
            ledger["snapshots"].append({
                "asof": str(latest_date.date()),
                "asof_i": int(latest_p),
                "state": latest_state,
                "source": "rebound10" if latest_state == "gsb_rebound" else config["source"],
                "universe_size": len(names),
                "picks": picks,
                "scores": {name: round(float(score.get(name)), 6) for name in picks},
                "entry_date": None,
                "entry_i": None,
                "settle_date": None,
                "status": "pending_entry",
                "basket_return": None,
                "ew_return": None,
                "spy_return": None,
                "gross_excess_ew": None,
                "net_excess_ew": None,
                "excess_spy": None,
                "hit_ew": None,
                "candidate_net_return": None,
                "existing_active": latest_state == "gsb_rebound",
                "existing_basket_return": None,
                "existing_net_return": None,
                "seed": bool(allow_precreation),
                "note": (
                    "seed snapshot: latest close before ledger creation; entry is the next session close"
                    if allow_precreation else None
                ),
                "gsb": {
                    "raw_signal": bool(latest_row.get("raw_signal", False)),
                    "in_gsb_hold": bool(latest_row.get("in_gsb_hold", False)),
                    "absorption_pct": float(latest_row["absorption_pct"]) if pd.notna(latest_row.get("absorption_pct")) else None,
                    "vix": float(latest_row["vix"]) if pd.notna(latest_row.get("vix")) else None,
                    "above_ma": bool(latest_row["above_ma"]) if pd.notna(latest_row.get("above_ma")) else None,
                },
            })

    if not record_snapshot and str(latest_date.date()) not in known:
        names, picks, score = _picks(
            latest_p, latest_state, prices, members, logret, dollar_volume, spy_log, gap=gap
        )
        if picks:
            watchlist = {
                "asof": str(latest_date.date()),
                "asof_i": int(latest_p),
                "state": latest_state,
                "source": "rebound10" if latest_state == "gsb_rebound" else config["source"],
                "universe_size": len(names),
                "picks": picks,
                "scores": {name: round(float(score.get(name)), 6) for name in picks},
                "status": "watchlist",
                "note": (
                    "latest panel date precedes ledger creation; shown as a watchlist, "
                    "not recorded as a prospective entry"
                ),
                "gsb": {
                    "raw_signal": bool(latest_row.get("raw_signal", False)),
                    "in_gsb_hold": bool(latest_row.get("in_gsb_hold", False)),
                    "absorption_pct": float(latest_row["absorption_pct"]) if pd.notna(latest_row.get("absorption_pct")) else None,
                    "vix": float(latest_row["vix"]) if pd.notna(latest_row.get("vix")) else None,
                    "above_ma": bool(latest_row["above_ma"]) if pd.notna(latest_row.get("above_ma")) else None,
                },
            }

    # Fill the entry date when the next session becomes available.
    for row in ledger["snapshots"]:
        if row["entry_i"] is not None:
            continue
        asof = pd.Timestamp(row["asof"])
        if asof not in prices.index:
            continue
        asof_i = prices.index.get_loc(asof)
        if asof_i + 1 < len(prices):
            row["entry_i"] = int(asof_i + 1)
            row["entry_date"] = str(prices.index[asof_i + 1].date())
            row["status"] = "pending_settlement"

    # Settle matured snapshots.
    for row in ledger["snapshots"]:
        if row["status"] == "settled" or row["entry_i"] is None:
            continue
        entry_i = int(row["entry_i"])
        if entry_i + HORIZON >= len(prices):
            continue
        picks = list(row["picks"])
        basket = _basket_return(total_returns, picks, entry_i, HORIZON)
        if basket is None:
            continue
        asof = pd.Timestamp(row["asof"])
        asof_i = prices.index.get_loc(asof)
        universe = fs._universe(asof_i, prices, members, logret, dollar_volume)
        ew_return = None
        if universe:
            ew = _basket_return(total_returns, universe, entry_i, HORIZON)
            ew_return = ew
        spy_return = ts._spy_return(cross, asof, HORIZON)
        row["settle_date"] = str(prices.index[entry_i + HORIZON].date())
        row["status"] = "settled"
        row["basket_return"] = basket
        row["ew_return"] = ew_return
        row["spy_return"] = spy_return
        row["gross_excess_ew"] = basket - ew_return if ew_return is not None else None
        row["net_excess_ew"] = (
            basket - ew_return - ROUND_TRIP_COST if ew_return is not None else None
        )
        row["excess_spy"] = basket - spy_return if spy_return is not None else None
        row["hit_ew"] = basket > ew_return if ew_return is not None else None
        row["candidate_net_return"] = basket - ROUND_TRIP_COST
        row["existing_basket_return"] = basket if row["existing_active"] else 0.0
        row["existing_net_return"] = (basket - ROUND_TRIP_COST) if row["existing_active"] else 0.0

    ledger["last_checked"] = str(latest_date.date())
    # Current watchlist is always the latest as-of snapshot, even when it is
    # not newly appended (e.g. a daily check inside the weekly gap).
    current = next((row for row in reversed(ledger["snapshots"]) if row["asof"] == str(latest_date.date())), None)
    if current is None and watchlist is not None:
        current = watchlist
    if current is None and ledger["snapshots"]:
        current = dict(ledger["snapshots"][-1])
        current["note"] = "no new weekly snapshot; showing the last recorded holdings"
    if current is not None:
        current = dict(current)
    ledger["current"] = current or {
        "asof": str(latest_date.date()),
        "state": latest_state,
        "source": "rebound10" if latest_state == "gsb_rebound" else config["source"],
        "picks": [],
        "note": "no snapshot recorded yet",
    }
    ledger["current"]["checked"] = str(latest_date.date())
    ledger["current"]["last_gsb_signal"] = (
        str(timing.index[timing["signal"].fillna(False)][-1].date())
        if timing["signal"].fillna(False).any() else None
    )

    os.makedirs(DEMO, exist_ok=True)
    with open(ledger_path, "w", encoding="utf-8") as handle:
        json.dump(ledger, handle, indent=2)
    with open(report_md, "w", encoding="utf-8") as handle:
        handle.write(markdown(ledger))
    return ledger


def markdown(ledger: dict) -> str:
    gap = ledger.get("gap", "coskew")
    config = GAP_CONFIG[gap]
    label = config["label"]
    comparison = "coskew_vs_existing.md" if gap == "coskew" else "peer_vs_existing.md"
    title = "coskew" if gap == "coskew" else "peer-momentum"
    current = ledger["current"]
    settled = [row for row in ledger["snapshots"] if row["status"] == "settled"]
    pending = [row for row in ledger["snapshots"] if row["status"] != "settled"]
    lines = [
        f"# GSB-2 rebound + {title} gap-filler forward ledger",
        "",
        f"Protocol `{ledger['protocol']}` · created {ledger['created_at']} · checked {ledger['last_checked']}.",
        "",
        f"**Rule:** hold the 84-session rebound top-10 inside a 21-session post-GSB-2 "
        f"window; otherwise hold the {label} top-10. Entries are at the next "
        f"session's close and settle after 21 sessions. This is the clean prospective "
        f"test; the historical comparison is in `{comparison}`.",
        "",
    ]
    if any(row.get("seed") for row in ledger["snapshots"]):
        lines.extend([
            "**Seed snapshot:** the latest close predated ledger creation, so the "
            "first row is explicitly flagged `seed`. It is included for monitoring "
            "but should be reported separately from a fully real-time entry.",
            "",
        ])
    lines.extend([
        "## Current state",
        "",
        f"- Checked through **{ledger['last_checked']}**.",
        f"- Holdings as of **{current.get('asof')}**"
        + (f" — {current['note']}." if current.get("note") else "."),
        f"- State: **{current.get('state')}** · source: `{current.get('source')}`.",
        f"- Last GSB-2 signal: {current.get('last_gsb_signal') or 'none'}.",
        f"- Picks: {', '.join(current.get('picks', [])) or '—'}.",
        f"- Snapshot status: {current.get('status', '—')}.",
        "",
        "## Ledger",
        "",
        "| As-of | State | Source | Status | Entry | Settle | Basket % | EW % | Net excess EW % | Hit |",
        "|---|---|---|---|---|---|---:|---:|---:|---:|",
    ])
    for row in ledger["snapshots"]:
        def fmt(value):
            return "—" if value is None else f"{100 * value:+.2f}"
        lines.append(
            f"| {row['asof']} | {row['state']} | `{row['source']}` | {row['status']} | "
            f"{row.get('entry_date') or '—'} | {row.get('settle_date') or '—'} | "
            f"{fmt(row.get('basket_return'))} | {fmt(row.get('ew_return'))} | "
            f"{fmt(row.get('net_excess_ew'))} | {row.get('hit_ew') if row.get('hit_ew') is not None else '—'} |"
        )
    if not ledger["snapshots"]:
        lines.append("| — | — | — | — | — | — | — | — | — | — |")

    if settled:
        net = np.array([row["net_excess_ew"] for row in settled if row["net_excess_ew"] is not None])
        hit = np.array([row["hit_ew"] for row in settled if row["hit_ew"] is not None])
        candidate = np.array([row["candidate_net_return"] for row in settled if row.get("candidate_net_return") is not None])
        existing = np.array([row["existing_net_return"] for row in settled if row.get("existing_net_return") is not None])
        lines.extend([
            "",
            "## Settled summary",
            "",
            f"- Settled snapshots: {len(settled)}.",
            f"- Mean net excess over EW: {100 * float(net.mean()):+.2f}% per 21 sessions."
            if len(net) else "- Mean net excess over EW: —.",
            f"- Hit rate versus EW: {float(hit.mean()):.2f}." if len(hit) else "- Hit rate versus EW: —.",
            f"- Mean candidate net return: {100 * float(candidate.mean()):+.2f}% per 21 sessions."
            if len(candidate) else "- Mean candidate net return: —.",
            f"- Mean existing-method net return: {100 * float(existing.mean()):+.2f}% per 21 sessions."
            if len(existing) else "- Mean existing-method net return: —.",
            f"- Candidate minus existing: {100 * float((candidate - existing).mean()):+.2f}%."
            if len(candidate) and len(existing) and len(candidate) == len(existing) else "- Candidate minus existing: —.",
            "  Snapshot returns overlap; this is a monitoring view, not the final non-overlapping inference.",
        ])
    else:
        command = "coskew" if gap == "coskew" else "peer"
        if not ledger["snapshots"]:
            lines.extend([
                "",
                "No snapshot has been recorded yet. The watchlist above is not an entry; "
                "it is the latest panel state. Refresh prices and the panel, then rerun "
                f"`make {command}-forward`. The first weekly date on or after the ledger "
                "creation date becomes the first prospective snapshot.",
            ])
        else:
            lines.extend([
                "",
                "No snapshot has settled yet. The first entry will be the next session's "
                "close once the panel advances, and will settle 21 sessions later. Refresh "
                "with `make prices && make panel` before the next "
                f"`make {command}-forward` to fill the entry date.",
            ])

    lines.extend([
        "",
        "## Pending",
        "",
        f"{len(pending)} snapshot(s) pending entry or settlement.",
        "",
        "The ledger is append-only for snapshots. It updates entry dates and settlement "
        "returns in place; it never inserts a snapshot dated before `created_at`.",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gap", choices=tuple(GAP_CONFIG), default="coskew")
    parser.add_argument(
        "--seed-latest",
        action="store_true",
        help="explicitly seed a new ledger with the latest close when it predates ledger creation",
    )
    args = parser.parse_args()
    ledger = update_ledger(args.gap, seed_latest=args.seed_latest)
    print(f"ledger {GAP_CONFIG[args.gap]['ledger']}")
    print(f"checked {ledger['last_checked']} · snapshots {len(ledger['snapshots'])}")
    current = ledger["current"]
    print(f"current {current.get('asof')} {current.get('state')} {current.get('picks')}")
    settled = [row for row in ledger["snapshots"] if row["status"] == "settled"]
    if settled:
        net = [row["net_excess_ew"] for row in settled if row["net_excess_ew"] is not None]
        print(f"settled {len(settled)} · mean net excess EW {100 * np.mean(net):+.2f}%" if net else f"settled {len(settled)}")


if __name__ == "__main__":
    main()
