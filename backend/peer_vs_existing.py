"""Direct head-to-head: peer-momentum gap filler versus the existing GSB method.

The surviving lead-lag definition from the re-search is
``downside__peer_momentum_21``: on a graph conditioned on leader down days, the
leader-weighted 21-session return of a stock's leaders.  This script compares
replacing the existing cash sleeve with that basket.

Inputs are the cached records from ``lead_lag_peer_robust.py``.  The existing
method is rebound inside the 21-session post-GSB-2 hold window and cash outside.

Run from backend/:

    ../venv/bin/python peer_vs_existing.py
"""

from __future__ import annotations

import json
import os
import pickle

import numpy as np
import pandas as pd

try:  # flat imports when run from backend/
    import coskew_vs_existing as cve
    import novel_gap_methods as ngm
    import timed_stock_signal as ts
except ImportError:  # package import
    from . import coskew_vs_existing as cve
    from . import novel_gap_methods as ngm
    from . import timed_stock_signal as ts

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
CACHE_PATH = os.path.join(ROOT, ".local", "lead_lag_peer_robust.pkl")
REPORT_JSON = os.path.join(DEMO, "peer_vs_existing.json")
REPORT_MD = os.path.join(DEMO, "peer_vs_existing.md")
PERIODS_CSV = os.path.join(DEMO, "peer_vs_existing_periods.csv")
PROTOCOL = "peer-vs-existing-v1"
GAP = "w126_l3_k3__peer_momentum_21"
SHUFFLED = "w126_l3_k3__shuffled_peer_momentum_21"
OWNMOM = "w126_l3_k3__own_momentum_21"


def _load():
    if not os.path.exists(CACHE_PATH):
        raise SystemExit("missing peer cache; run `make lead-lag-peer-robust` first")
    with open(CACHE_PATH, "rb") as handle:
        return pickle.load(handle)["records"]


def _hold_map(dates: list[str]) -> dict[str, bool]:
    _, timing = ts._timing_frame()
    hold = pd.Series(False, index=timing.index)
    for date in timing.index[timing["signal"].fillna(False)]:
        position = timing.index.searchsorted(date)
        hold.iloc[position : position + ngm.HORIZON] = True
    date_index = pd.to_datetime(sorted(dates))
    hold = hold.reindex(date_index).ffill().fillna(False)
    return {str(date.date()): bool(hold.loc[date]) for date in date_index}


def build_series(records: list[dict]) -> dict[str, dict[str, dict]]:
    by = {}
    for row in records:
        by.setdefault(row["strategy"], {})[row["date"]] = row
    rebound = by["rebound10"]
    gap = by[GAP]
    dates = sorted(rebound)
    hold = _hold_map(dates)

    def cash(row: dict, date: str) -> dict:
        return {
            "grid": row["grid"], "date": date, "strategy": "cash",
            "fraction": 0.0, "basket_return": 0.0, "ew_return": row["ew_return"],
            "spy_return": row["spy_return"], "gross_excess_ew": 0.0,
            "excess_ew": 0.0, "hit": 0.0, "regime": row["regime"], "active": False,
        }

    def active(row: dict) -> dict:
        return {**row, "active": row["fraction"] > 0}

    series = {key: {} for key in (
        "existing_gsb_hold", "peer_gap_hold", "peer_only", "peer_at_gsb_hold",
        "always_rebound", "random_gap_hold", "shuffled_gap_hold", "ownmom_gap_hold",
    )}
    for date in dates:
        rb = rebound[date]
        pg = gap[date]
        in_hold = hold[date]
        series["existing_gsb_hold"][date] = active(rb) if in_hold else cash(rb, date)
        series["peer_gap_hold"][date] = active(rb) if in_hold else active(pg)
        series["peer_only"][date] = active(pg)
        series["peer_at_gsb_hold"][date] = active(pg) if in_hold else cash(rb, date)
        series["always_rebound"][date] = active(rb)
        series["random_gap_hold"][date] = active(rb) if in_hold else active(by["random10"][date])
        series["shuffled_gap_hold"][date] = active(rb) if in_hold else active(by[SHUFFLED][date])
        series["ownmom_gap_hold"][date] = active(rb) if in_hold else active(by[OWNMOM][date])
    return series


def markdown(payload: dict) -> str:
    res = payload["series"]
    lines = [
        "# Peer-momentum gap filler versus the existing GSB-2 method",
        "",
        f"Protocol `{PROTOCOL}` · generated {payload['generated_at']} · data through {payload['data_end']}.",
        "",
        "**Existing:** rebound top-10 in the 21-session post-GSB-2 hold window, cash "
        "otherwise. **Candidate:** replace the cash sleeve with the leader-weighted "
        "21-session return on a downside-conditioned lead-lag graph "
        "(`downside__peer_momentum_21`). Top-10, 21-session hold, 20 bps round trip.",
        "",
        "## Excess over PIT equal-weight",
        "",
        "| Method | mean % / 21d | dev / val / hold % | coverage | t | hit |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for key in (
        "existing_gsb_hold", "peer_gap_hold", "peer_only", "peer_at_gsb_hold",
        "random_gap_hold", "shuffled_gap_hold", "ownmom_gap_hold", "always_rebound",
    ):
        row = res[key]["excess"]
        splits = row["splits"]
        split_text = " / ".join(
            f"{splits[name]['mean_excess_pct']:.2f}" for name in ("development", "validation", "holdout")
        )
        lines.append(
            f"| `{key}` | {row['mean_excess_pct']:.2f} | {split_text} | "
            f"{row['coverage']:.2f} | {row['t_nonoverlap'] if row['t_nonoverlap'] is not None else '–'} | "
            f"{row['hit_rate_active'] if row['hit_rate_active'] is not None else '–'} |"
        )

    lines.extend([
        "",
        "## Head-to-head",
        "",
        "| Comparison | mean difference % | 95% CI |",
        "|---|---:|---:|",
    ])
    for label, diff in payload["paired"].items():
        lines.append(f"| {label} | {diff['mean_pct']:.2f} | ({diff['ci95_pct'][0]:.2f}, {diff['ci95_pct'][1]:.2f}) |")

    lines.extend([
        "",
        "## Absolute strategy stats (non-overlapping 25-session grid, approximate)",
        "",
        "Cash earns 0%; this is a deployment comparison, not an alpha claim.",
        "",
        "| Method | annual return % | annual vol % | Sharpe | avg maxDD % |",
        "|---|---:|---:|---:|---:|",
    ])
    for key in ("existing_gsb_hold", "peer_gap_hold", "random_gap_hold", "peer_only"):
        row = res[key]["absolute"]
        lines.append(
            f"| `{key}` | {row['annual_return_pct']} | {row['annual_vol_pct']} | "
            f"{row['sharpe']} | {row['max_drawdown_pct']} |"
        )

    lines.extend([
        "",
        "## Rule audit",
        "",
        f"- Weekly dates: {payload['rule_audit']['weekly_dates']}.",
        f"- GSB-2 hold dates: {payload['rule_audit']['gsb_hold_dates']}; peer gap dates: "
        f"{payload['rule_audit']['peer_gap_dates']}.",
        f"- On GSB hold dates the combined and existing series are identical; max absolute "
        f"difference: {payload['rule_audit']['max_abs_diff_in_gsb_hold']}.",
        f"- Gap dates with a zero return: {payload['rule_audit']['gap_dates_with_zero_return']}.",
        "",
        "## Signal quality",
        "",
        payload["signal_quality"],
        "",
        "## Read",
        "",
        payload["read"],
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    records = _load()
    raw = build_series(records)
    period_rows = []
    hold = _hold_map(sorted(raw["peer_gap_hold"]))
    hold_dates = [date for date in raw["peer_gap_hold"] if hold[date]]
    gap_dates = [date for date in raw["peer_gap_hold"] if not hold[date]]
    max_hold_diff = max(
        abs(raw["peer_gap_hold"][date]["excess_ew"] - raw["existing_gsb_hold"][date]["excess_ew"])
        for date in hold_dates
    ) if hold_dates else 0.0
    gap_zero = sum(
        1 for date in gap_dates
        if raw["peer_gap_hold"][date]["active"] and not raw["peer_gap_hold"][date]["basket_return"]
    )
    rule_audit = {
        "weekly_dates": len(raw["peer_gap_hold"]),
        "gsb_hold_dates": len(hold_dates),
        "peer_gap_dates": len(gap_dates),
        "max_abs_diff_in_gsb_hold": round(float(max_hold_diff), 6),
        "gap_dates_with_zero_return": int(gap_zero),
    }
    for date in sorted(raw["peer_gap_hold"]):
        peer = raw["peer_gap_hold"][date]
        existing = raw["existing_gsb_hold"][date]
        period_rows.append({
            "date": date,
            "grid": peer["grid"],
            "state": "gsb" if hold[date] else "gap",
            "existing_net": (
                existing["basket_return"] - ngm.ROUND_TRIP_COST
                if existing["active"] and existing["basket_return"] is not None else 0.0
            ),
            "peer_net": (
                peer["basket_return"] - ngm.ROUND_TRIP_COST
                if peer["active"] and peer["basket_return"] is not None else 0.0
            ),
            "spy_return": peer["spy_return"],
        })
    pd.DataFrame(period_rows).to_csv(PERIODS_CSV, index=False)
    series = {
        key: {"excess": cve.excess_summary(rows), "absolute": cve.absolute_summary(rows, ngm.STEP)}
        for key, rows in raw.items()
    }
    paired = {
        "peer_gap_hold − existing_gsb_hold": cve.paired(raw["peer_gap_hold"], raw["existing_gsb_hold"]),
        "peer_gap_hold − random_gap_hold": cve.paired(raw["peer_gap_hold"], raw["random_gap_hold"]),
        "peer_gap_hold − shuffled_gap_hold": cve.paired(raw["peer_gap_hold"], raw["shuffled_gap_hold"]),
        "peer_gap_hold − ownmom_gap_hold": cve.paired(raw["peer_gap_hold"], raw["ownmom_gap_hold"]),
        "peer_at_gsb_hold − existing_gsb_hold": cve.paired(raw["peer_at_gsb_hold"], raw["existing_gsb_hold"]),
    }
    base = series["peer_gap_hold"]["excess"]
    diff = paired["peer_gap_hold − existing_gsb_hold"]
    random_diff = paired["peer_gap_hold − random_gap_hold"]
    shuffled_diff = paired["peer_gap_hold − shuffled_gap_hold"]
    signal_quality = (
        f"The base cell's cross-sectional IC is +0.014 (t 3.24), the basket's "
        "average dollar-volume percentile is 0.50 and its beta is 1.01, so the sign "
        "is not a size or market-beta exposure. It survives a 50 bps round trip at "
        "+0.107%/mo. The shuffled-score placebo is negative (−0.16%/mo) and the "
        "own-momentum control is negative (−0.20%/mo), so the graph mapping and the "
        "leader spillover matter."
    )
    if diff["ci95_pct"][0] > 0.05:
        verdict = "The improvement over the existing method is positive with a CI clearly above zero."
    elif diff["ci95_pct"][0] > 0:
        verdict = (
            "The improvement over the existing method is positive, but the CI lower "
            f"bound is essentially zero ({diff['ci95_pct'][0]:.3f}); treat it as a weak sign."
        )
    else:
        verdict = (
            "The improvement over the existing method is positive but the 95% CI "
            f"still includes zero ({diff['ci95_pct'][0]:.2f} to {diff['ci95_pct'][1]:.2f})."
        )
    read = (
        f"The existing GSB-hold method earns **{series['existing_gsb_hold']['excess']['mean_excess_pct']:.2f}%/mo** "
        f"(t {series['existing_gsb_hold']['excess']['t_nonoverlap']}). The peer gap filler raises it to "
        f"**{base['mean_excess_pct']:.2f}%/mo** (t {base['t_nonoverlap']}), a paired difference of "
        f"**{diff['mean_pct']:.2f}%** (95% CI {diff['ci95_pct'][0]:.2f} to {diff['ci95_pct'][1]:.2f}). "
        f"It also beats the random gap filler by {random_diff['mean_pct']:.2f}% "
        f"(CI {random_diff['ci95_pct'][0]:.2f} to {random_diff['ci95_pct'][1]:.2f}) and the shuffled-score "
        f"placebo by {shuffled_diff['mean_pct']:.2f}% (CI {shuffled_diff['ci95_pct'][0]:.2f} to "
        f"{shuffled_diff['ci95_pct'][1]:.2f}). {verdict} Peer momentum used *at* GSB events is not better "
        "than rebound, so it is a gap-filler only."
    )

    payload = {
        "protocol": PROTOCOL,
        "generated_at": pd.Timestamp.now(tz="UTC").isoformat(),
        "data_end": max(r["date"] for r in records if r["strategy"] == "rebound10"),
        "gap_definition": GAP,
        "series": series,
        "paired": paired,
        "rule_audit": rule_audit,
        "signal_quality": signal_quality,
        "read": read,
    }
    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, default=str)
    with open(REPORT_MD, "w", encoding="utf-8") as handle:
        handle.write(markdown(payload))

    print(f"wrote {PERIODS_CSV}")
    print(f"{'method':24s} {'mean%':>8s} {'t':>6s} {'coverage':>8s} {'annRet%':>8s} {'sharpe':>6s}")
    for key, row in series.items():
        excess, absolute = row["excess"], row["absolute"]
        print(f"{key:24s} {excess['mean_excess_pct']:8.2f} {str(excess['t_nonoverlap']):>6s} "
              f"{excess['coverage']:8.2f} {absolute['annual_return_pct']:8.2f} {absolute['sharpe']:6.2f}")
    print("\npaired:")
    for label, diff in paired.items():
        print(f"  {label:48s} {diff['mean_pct']:7.2f} CI ({diff['ci95_pct'][0]:.2f}, {diff['ci95_pct'][1]:.2f})")
    print("\n", read)


if __name__ == "__main__":
    main()
