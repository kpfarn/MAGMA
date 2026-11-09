"""Total-loss-on-death adjustment for unpriceable index members.

The price panel contains only names with a usable yfinance history (592 names).
It drops 235 index members that cannot be priced: 191 delisted companies and
44 rejected/recycled identities. Excluding them makes the equal-weight index
and every long-only strategy look better than the real point-in-time universe.

This module puts the missing names back as a **total-loss-on-death** overlay:

    - a name is held from its first index snapshot to its last snapshot
    - while it is unpriceable, its return is 0% (cash-like, not observed)
    - on the first trading day after its last snapshot, it returns -100%
      if it has left the index; names still in the index at the panel end
      are held at 0% with no death event

The equal-weight benchmark includes these names in both the numerator and the
denominator. A strategy is adjusted by the same daily drag as the benchmark
("benchmark-equivalent" adjustment), which is a transparent upper bound: the
strategy still cannot select unpriceable names, so its true excess return is
not identifiable without their price histories.

Run from backend/:

    ../venv/bin/python delisting.py

Writes data/demo/delisting.json and data/demo/delisting.md.
"""

import json
import os

import numpy as np
import pandas as pd

try:  # flat imports when run from inside backend/
    from panel import PANEL, load_market_data
except ImportError:  # package import: python -m backend.delisting
    from .panel import PANEL, load_market_data

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
UNIVERSE = os.path.join(ROOT, "data", "universe")
DEMO = os.path.join(ROOT, "data", "demo")
REPORT_JSON = os.path.join(DEMO, "delisting.json")
REPORT_MD = os.path.join(DEMO, "delisting.md")


def load_membership() -> pd.DataFrame:
    """Cached quarterly date,ticker membership timeline."""
    return pd.read_csv(os.path.join(UNIVERSE, "membership.csv"), parse_dates=["date"])


def load_events() -> pd.DataFrame:
    """Unpriceable index members with their first/last snapshot and death date."""
    membership = load_membership()
    delisted = pd.read_csv(
        os.path.join(PANEL, "delisted.csv"), parse_dates=["index_exit"]
    )
    dates = membership["date"].drop_duplicates().sort_values()
    latest = dates.max()

    spans = (
        membership[membership["ticker"].isin(delisted["ticker"])]
        .groupby("ticker")["date"]
        .agg(first_member="min", last_member="max")
        .reset_index()
    )
    events = spans.merge(
        delisted[["ticker", "index_exit"]], on="ticker", how="left"
    )
    events["last_member"] = events["last_member"].fillna(events["index_exit"])
    events["status"] = np.where(events["last_member"] < latest, "dead", "open")
    events["death_date"] = pd.NaT
    for index, row in events.iterrows():
        if row["status"] != "dead":
            continue
        later = dates[dates > row["last_member"]]
        if not later.empty:
            events.at[index, "death_date"] = later.iloc[0]
    return events.sort_values(["status", "death_date", "ticker"]).reset_index(drop=True)


def unpriceable_panel(dates: pd.DatetimeIndex, events: pd.DataFrame) -> tuple:
    """Daily membership and total-loss returns for unpriceable names."""
    tickers = events["ticker"].tolist()
    member = pd.DataFrame(False, index=dates, columns=tickers)
    returns = pd.DataFrame(0.0, index=dates, columns=tickers)
    for ticker in tickers:
        row = events.loc[events["ticker"] == ticker].iloc[0]
        in_index = (dates >= row["first_member"]) & (dates <= row["last_member"])
        member.loc[in_index, ticker] = True
        if row["status"] == "dead" and pd.notna(row["death_date"]):
            if row["death_date"] in returns.index:
                returns.loc[row["death_date"], ticker] = -1.0
    return member, returns


def equal_weight(
    closes: pd.DataFrame,
    members: pd.DataFrame,
) -> tuple:
    """Point-in-time equal-weight index with total-loss unpriceable members.

    Returns ``(adjusted_return, drag, info)`` where ``drag`` is the daily
    difference between the adjusted and priceable-only benchmark. Add ``drag``
    to a strategy return series for a benchmark-equivalent bias adjustment.
    """
    market = load_market_data(include_outcomes=True)
    if market.get("canonical"):
        dates = members.index
        full_members = market["members_all"].reindex(dates).fillna(False).astype(bool)
        all_returns = market["total_loss_returns"].reindex(dates)
        held_all = full_members.shift(1).fillna(False).astype(float)
        total_count = held_all.sum(axis=1)
        adjusted = (held_all * all_returns).sum(axis=1) / total_count.replace(0, np.nan)

        priceable_members = market["members"].reindex(index=dates, columns=closes.columns).fillna(False)
        observed = market["returns"].reindex(index=dates, columns=closes.columns)
        held_priceable = priceable_members.shift(1).fillna(False).astype(float)
        priceable_count = held_priceable.sum(axis=1)
        priceable_only = (held_priceable * observed).sum(axis=1) / priceable_count.replace(0, np.nan)
        drag = adjusted - priceable_only
        events = market["exit_events"]
        deaths = events[
            (events["status"] == "unpriceable_exit") & events["outcome_date"].notna()
        ]
        open_gaps = events[events["status"].isin(["current_unpriceable", "current_partial_history"])]
        current_unpriceable = int((events["status"] == "current_unpriceable").sum())
        current_partial = int((events["status"] == "current_partial_history").sum())
        info = {
            "unpriceable_members": int((events["status"].isin([
                "unpriceable_exit", "current_unpriceable", "current_partial_history",
                "partial_history_index_exit",
            ])).sum()),
            "death_events": int(len(deaths)),
            "open_gaps": int(len(open_gaps)),
            "current_unpriceable": current_unpriceable,
            "current_partial_history": current_partial,
            "first_death": deaths["outcome_date"].min().date().isoformat() if len(deaths) else None,
            "last_death": deaths["outcome_date"].max().date().isoformat() if len(deaths) else None,
            "drag_days": int((drag.fillna(0.0) != 0).sum()),
            "drag_sum": float(drag.fillna(0.0).sum()),
            "drag_ann": float(drag.fillna(0.0).mean() * 252),
            "method": (
                "Observed adjusted returns are used when available. Unpriceable "
                "members receive 0% while held and a flagged -100% outcome on "
                "the first trading date at/after the next membership snapshot."
            ),
        }
        return adjusted, drag, info

    dates = members.index
    events = load_events()
    dead_member, dead_returns = unpriceable_panel(dates, events)
    daily = closes.pct_change().reindex(dates)

    priceable_held = members.shift(1).astype(float).fillna(0.0)
    priceable_contribution = (priceable_held * daily).sum(axis=1)
    priceable_count = priceable_held.sum(axis=1)

    dead_held = dead_member.shift(1).astype(float).fillna(0.0)
    dead_contribution = (dead_held * dead_returns).sum(axis=1)
    dead_count = dead_held.sum(axis=1)

    total = priceable_count + dead_count
    adjusted = (priceable_contribution + dead_contribution) / total.replace(0, np.nan)
    priceable_only = priceable_contribution / priceable_count.replace(0, np.nan)
    drag = adjusted - priceable_only

    info = {
        "unpriceable_members": int(len(events)),
        "death_events": int((events["status"] == "dead").sum()),
        "open_gaps": int((events["status"] == "open").sum()),
        "first_death": (
            events.loc[events["status"] == "dead", "death_date"].min().date().isoformat()
            if (events["status"] == "dead").any()
            else None
        ),
        "last_death": (
            events.loc[events["status"] == "dead", "death_date"].max().date().isoformat()
            if (events["status"] == "dead").any()
            else None
        ),
        "drag_days": int((drag.fillna(0.0) != 0).sum()),
        "drag_sum": float(drag.fillna(0.0).sum()),
        "drag_ann": float(drag.fillna(0.0).mean() * 252),
        "method": (
            "Unpriceable index members are held at 0% until the first trading "
            "day after their last membership snapshot, then lose 100%; "
            "still-current unpriceable names are held at 0% with no death. "
            "Known ticker changes can have partial price histories; those gaps "
            "are flagged in the panel and are not treated as verified returns."
        ),
    }
    return adjusted, drag, info


def apply_drag(returns: pd.Series, drag: pd.Series) -> pd.Series:
    """Add the benchmark's delisting drag to a strategy return series."""
    return returns.add(drag.reindex(returns.index).fillna(0.0))


def report() -> dict:
    """Write a standalone delisting-bias report."""
    market = load_market_data(include_outcomes=True)
    closes, members = market["prices"], market["members"]
    events = market["exit_events"] if market.get("canonical") else load_events()
    adjusted, drag, info = equal_weight(closes, members)
    event_rows = events.copy()
    if market.get("canonical"):
        for column in ("first_member", "last_member_snapshot", "exit_snapshot", "first_price", "last_price", "outcome_date"):
            event_rows[column] = pd.to_datetime(event_rows[column]).dt.strftime("%Y-%m-%d").fillna("")
        event_rows = event_rows.rename(columns={"asset_id": "ticker", "outcome_date": "death_date", "exit_snapshot": "index_exit"})
    else:
        for column in ("death_date", "first_member", "last_member", "index_exit"):
            event_rows[column] = event_rows[column].dt.strftime("%Y-%m-%d")
        event_rows["death_date"] = event_rows["death_date"].fillna("")
    payload = {
        "generated_at": pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds"),
        "as_of": members.index[-1].date().isoformat(),
        "universe_priceable": int(closes.shape[1]),
        **info,
        "events": event_rows.to_dict(orient="records"),
        "drag_series": {
            "start": drag.first_valid_index().date().isoformat(),
            "end": drag.last_valid_index().date().isoformat(),
            "cumulative": round(float((1 + drag.fillna(0.0)).prod() - 1), 6),
            "worst_day": round(float(drag.min()), 6),
        },
        "caveat": (
            "Total-loss-on-death is a bias adjustment, not recovered price "
            "history. Unpriceable names are cash-like until death, and the "
            "strategy adjustment assumes benchmark-equivalent exposure. The "
            "strategy still cannot select unpriceable names, so its excess "
            "return remains an upper bound."
        ),
    }
    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2)
    lines = [
        f"# Delisting bias — {payload['as_of']}",
        "",
        f"Priceable universe: **{payload['universe_priceable']} names**.  ",
        f"Unpriceable index members: **{payload['unpriceable_members']}**; "
        f"{payload['death_events']} exits before the panel end are charged as total "
        f"losses, {info.get('current_unpriceable', payload['open_gaps'])} current names "
        f"have no usable prices, and {info.get('current_partial_history', 0)} have partial histories.  ",
        f"Total-loss drag: **{payload['drag_sum']:+.2%}** cumulative "
        f"({payload['drag_ann']:+.2%} annualized on the equal-weight index).  ",
        payload["method"],
        "",
        "## Caveat",
        "",
        payload["caveat"],
        "",
    ]
    with open(REPORT_MD, "w") as handle:
        handle.write("\n".join(lines))
    return payload


if __name__ == "__main__":
    payload = report()
    print(
        f"{payload['unpriceable_members']} unpriceable members · "
        f"{payload['death_events']} deaths · {payload['open_gaps']} open gaps · "
        f"drag {payload['drag_sum']:+.2%} cumulative"
    )
    print(f"wrote {os.path.abspath(REPORT_JSON)}")
    print(f"wrote {os.path.abspath(REPORT_MD)}")
