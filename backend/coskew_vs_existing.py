"""Direct head-to-head: coskew gap filler versus the existing GSB-2 method.

The existing method is the timed buy screener's tactical expression:

- when GSB-2 is in its post-entry hold window, hold the 84-session rebound
  top-10 basket;
- otherwise hold cash.

This script tests whether replacing the cash sleeve with the low-coskew
top-10 basket improves that method. It deliberately does not re-run the full
candidate search; it reads the cached weekly records from
``novel_gap_methods.py``.

Run from backend/:

    ../venv/bin/python coskew_vs_existing.py
"""

from __future__ import annotations

import json
import os
import pickle

import numpy as np
import pandas as pd

try:  # flat imports when run from backend/
    import novel_gap_methods as ngm
except ImportError:  # package import
    from . import novel_gap_methods as ngm

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
REPORT_JSON = os.path.join(DEMO, "coskew_vs_existing.json")
REPORT_MD = os.path.join(DEMO, "coskew_vs_existing.md")
PROTOCOL = "coskew-vs-existing-v1"


def load_records() -> tuple[list[dict], list[dict]]:
    if not os.path.exists(ngm.CACHE_PATH):
        raise SystemExit("missing weekly cache; run `make novel-gap` first")
    with open(ngm.CACHE_PATH, "rb") as handle:
        cached = pickle.load(handle)
    return cached["records"], cached["timing_records"]


def build_series(records: list[dict]) -> dict[str, dict[str, dict]]:
    """Date -> strategy row, plus the two constructed methods."""
    by_strategy: dict[str, dict[str, dict]] = {}
    for row in records:
        by_strategy.setdefault(row["strategy"], {})[row["date"]] = row
    rebound = by_strategy["rebound10"]
    coskew = by_strategy["coskew_low"]
    random10 = by_strategy["random10"]
    ew = by_strategy["ew"]
    dates = sorted(rebound)

    def cash(date: str, benchmark: dict) -> dict:
        return {
            "grid": benchmark["grid"],
            "date": date,
            "strategy": "cash",
            "fraction": 0.0,
            "basket_return": 0.0,
            "ew_return": benchmark["ew_return"],
            "spy_return": benchmark["spy_return"],
            "gross_excess_ew": 0.0,
            "excess_ew": 0.0,
            "hit": 0.0,
            "regime": benchmark["regime"],
            "in_gsb_hold": benchmark["in_gsb_hold"],
            "active": False,
        }

    def active(row: dict) -> dict:
        return {**row, "active": row["fraction"] > 0}

    series: dict[str, dict[str, dict]] = {
        "existing_gsb_hold": {},
        "existing_gsb_raw": {},
        "always_rebound": {},
        "coskew_only": {},
        "coskew_at_gsb_hold": {},
        "coskew_gap_hold": {},
        "coskew_gap_raw": {},
        "random_gap_hold": {},
        "ew_gap_hold": {},
    }
    for date in dates:
        rb = rebound[date]
        cs = coskew[date]
        series["existing_gsb_hold"][date] = active(rb) if rb["in_gsb_hold"] else cash(date, rb)
        series["existing_gsb_raw"][date] = active(rb) if rb["regime"] == "gsb" else cash(date, rb)
        series["always_rebound"][date] = active(rb)
        series["coskew_only"][date] = active(cs)
        series["coskew_at_gsb_hold"][date] = active(cs) if rb["in_gsb_hold"] else cash(date, rb)
        series["coskew_gap_hold"][date] = active(rb) if rb["in_gsb_hold"] else active(cs)
        series["coskew_gap_raw"][date] = active(rb) if rb["regime"] == "gsb" else active(cs)
        series["random_gap_hold"][date] = active(rb) if rb["in_gsb_hold"] else active(random10[date])
        series["ew_gap_hold"][date] = active(rb) if rb["in_gsb_hold"] else active(ew[date])
    return series


def excess_summary(series: dict[str, dict]) -> dict:
    dates = sorted(series)
    values = np.array([series[date]["excess_ew"] for date in dates], dtype=float)
    by_grid = {series[date]["grid"]: series[date]["excess_ew"] for date in dates}
    active = [series[date] for date in dates if series[date]["active"]]
    result = {
        "grid_dates": len(dates),
        "coverage": round(len(active) / len(dates), 3),
        "mean_excess_pct": round(100 * float(values.mean()), 3),
        "t_nonoverlap": None if ngm._nonoverlap_t(by_grid) is None else round(ngm._nonoverlap_t(by_grid), 2),
        "hit_rate_active": round(float(np.mean([row["basket_return"] > row["ew_return"] for row in active])), 3) if active else None,
        "splits": {},
    }
    for name, start, end in ngm.SPLITS:
        block = [series[date] for date in dates if start <= date <= end]
        result["splits"][name] = {
            "mean_excess_pct": round(100 * float(np.mean([row["excess_ew"] for row in block])), 3),
            "coverage": round(float(np.mean([row["active"] for row in block])), 3),
        }
    return result


def _max_drawdown(values: np.ndarray) -> float:
    wealth = np.cumprod(1.0 + values)
    peaks = np.maximum.accumulate(np.concatenate([[1.0], wealth]))
    return float(np.min(wealth / peaks[1:] - 1.0))


def absolute_summary(series: dict[str, dict], step: int) -> dict:
    """Non-overlapping 25-session-spaced stats, averaged over five offsets."""
    rows = sorted(series.values(), key=lambda row: row["date"])
    annual_returns, annual_vols, sharpes, drawdowns, hits = [], [], [], [], []
    dollars = []
    for offset in range(5):
        block = [row for row in rows if (row["grid"] // step) % 5 == offset]
        if len(block) < 10:
            continue
        values = np.array([
            (row["basket_return"] - ngm.ROUND_TRIP_COST) if row["active"] else 0.0
            for row in block
        ], dtype=float)
        mean = float(values.mean())
        vol = float(values.std(ddof=1))
        if vol <= 0:
            continue
        horizon = len(values) * step * 5
        annual_returns.append((np.prod(1.0 + values) ** (252.0 / horizon) - 1.0))
        annual_vols.append(vol * np.sqrt(252.0 / (step * 5)))
        sharpes.append(mean / vol * np.sqrt(252.0 / (step * 5)))
        drawdowns.append(_max_drawdown(values))
        active = [row for row in block if row["active"]]
        hits.append(float(np.mean([row["basket_return"] - ngm.ROUND_TRIP_COST > 0 for row in active])) if active else np.nan)
        dollars.append(100.0 * (np.prod(1.0 + values) - 1.0))
    return {
        "annual_return_pct": round(100.0 * float(np.mean(annual_returns)), 2) if annual_returns else None,
        "annual_vol_pct": round(100.0 * float(np.mean(annual_vols)), 2) if annual_vols else None,
        "sharpe": round(float(np.mean(sharpes)), 2) if sharpes else None,
        "max_drawdown_pct": round(100.0 * float(np.mean(drawdowns)), 2) if drawdowns else None,
        "worst_drawdown_pct": round(100.0 * float(np.min(drawdowns)), 2) if drawdowns else None,
        "hit_rate": round(float(np.nanmean(hits)), 3) if hits else None,
        "period_return_pct": round(float(np.mean(dollars)), 2) if dollars else None,
    }


def paired(series_a: dict[str, dict], series_b: dict[str, dict]) -> dict:
    dates = sorted(set(series_a) & set(series_b))
    values = np.array([series_a[d]["excess_ew"] - series_b[d]["excess_ew"] for d in dates], dtype=float)
    rng = np.random.default_rng(20261125)
    lo, hi = ngm._block_ci(values, rng)
    return {
        "n": int(len(values)),
        "mean_pct": round(100 * float(values.mean()), 3),
        "ci95_pct": [round(100 * lo, 3), round(100 * hi, 3)],
    }


def markdown(payload: dict) -> str:
    series = payload["series"]
    lines = [
        "# Coskew gap filler versus the existing GSB-2 method",
        "",
        f"Protocol `{PROTOCOL}` · generated {payload['generated_at']} · data through {payload['data_end']}.",
        "",
        "**The existing method:** hold the 84-session rebound top-10 during the "
        "21-session post-GSB-2 hold window, otherwise hold cash. **The candidate:** "
        "replace the cash sleeve with the low-coskew top-10. Both use the same "
        "weekly grid, 21-session holds, 20 bps round trip and PIT top-200 universe.",
        "",
        "## Excess over PIT equal-weight",
        "",
        "| Method | mean % / 21d | dev / val / hold % | coverage | t | hit |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for key in (
        "existing_gsb_hold",
        "coskew_gap_hold",
        "existing_gsb_raw",
        "coskew_gap_raw",
        "coskew_only",
        "coskew_at_gsb_hold",
        "always_rebound",
        "random_gap_hold",
        "ew_gap_hold",
    ):
        row = series[key]["excess"]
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
        "## Head-to-head paired differences",
        "",
        "Positive means the first method beat the second on the same weekly dates.",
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
        "Cash earns 0%; the table is a deployment comparison, not an alpha claim. "
        "The 21-session return series is sampled every 25 sessions to avoid overlap, "
        "then averaged across the five offsets.",
        "",
        "| Method | annual return % | annual vol % | Sharpe | avg maxDD % | worst maxDD % | hit |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ])
    for key in (
        "existing_gsb_hold", "coskew_gap_hold", "random_gap_hold", "ew_gap_hold",
        "coskew_only", "always_rebound", "coskew_at_gsb_hold",
    ):
        row = series[key]["absolute"]
        lines.append(
            f"| `{key}` | {row['annual_return_pct']} | {row['annual_vol_pct']} | {row['sharpe']} | "
            f"{row['max_drawdown_pct']} | {row['worst_drawdown_pct']} | {row['hit_rate']} |"
        )

    lines.extend([
        "",
        "## Read",
        "",
        payload["read"],
        "",
        "The weekly records are cached in `.local/novel_gap_records_v1.pkl`; rebuild "
        "them with `make novel-gap`.",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    records, _ = load_records()
    raw_series = build_series(records)
    series: dict[str, dict] = {}
    for key, rows in raw_series.items():
        series[key] = {
            "excess": excess_summary(rows),
            "absolute": absolute_summary(rows, ngm.STEP),
        }

    paired_results = {
        "coskew_gap_hold − existing_gsb_hold": paired(raw_series["coskew_gap_hold"], raw_series["existing_gsb_hold"]),
        "coskew_gap_hold − existing_gsb_raw": paired(raw_series["coskew_gap_hold"], raw_series["existing_gsb_raw"]),
        "coskew_gap_hold − always_rebound": paired(raw_series["coskew_gap_hold"], raw_series["always_rebound"]),
        "coskew_only − existing_gsb_hold": paired(raw_series["coskew_only"], raw_series["existing_gsb_hold"]),
        "coskew_at_gsb_hold − existing_gsb_hold": paired(raw_series["coskew_at_gsb_hold"], raw_series["existing_gsb_hold"]),
        "coskew_gap_hold − random_gap_hold": paired(raw_series["coskew_gap_hold"], raw_series["random_gap_hold"]),
        "coskew_gap_hold − ew_gap_hold": paired(raw_series["coskew_gap_hold"], raw_series["ew_gap_hold"]),
    }

    existing = series["existing_gsb_hold"]["excess"]
    candidate = series["coskew_gap_hold"]["excess"]
    diff = paired_results["coskew_gap_hold − existing_gsb_hold"]
    if diff["ci95_pct"][0] > 0:
        verdict = "The improvement is statistically distinguishable at 95%."
    else:
        verdict = "The improvement is not statistically distinguishable at 95%."
    read = (
        f"The existing GSB-hold rebound method earns **{existing['mean_excess_pct']:.2f}%/mo** "
        f"net excess over equal-weight (t {existing['t_nonoverlap']}). Replacing its cash sleeve "
        f"with low-coskew raises the mean to **{candidate['mean_excess_pct']:.2f}%/mo** "
        f"(t {candidate['t_nonoverlap']}), a paired difference of **{diff['mean_pct']:.2f}%** "
        f"(95% CI {diff['ci95_pct'][0]:.2f} to {diff['ci95_pct'][1]:.2f}). {verdict} "
        "Coskew is also worse than rebound when used *at* the GSB events "
        f"(`coskew_at_gsb_hold` minus existing = {paired_results['coskew_at_gsb_hold − existing_gsb_hold']['mean_pct']:.2f}%). "
        "So coskew is a candidate gap-filler only, not an event-selector replacement."
    )

    payload = {
        "protocol": PROTOCOL,
        "generated_at": pd.Timestamp.now(tz="UTC").isoformat(),
        "data_end": max(row["date"] for row in records if row["strategy"] == "rebound10"),
        "rules": {
            "step_sessions": ngm.STEP,
            "horizon_sessions": ngm.HORIZON,
            "round_trip_cost": ngm.ROUND_TRIP_COST,
            "selection_window": ngm.SELECTION,
            "holdout_window": ngm.HOLDOUT,
        },
        "series": series,
        "paired": paired_results,
        "read": read,
    }
    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, default=str)
    with open(REPORT_MD, "w", encoding="utf-8") as handle:
        handle.write(markdown(payload))

    print(f"{'method':24s} {'mean%':>8s} {'t':>6s} {'coverage':>8s} {'annRet%':>8s} {'sharpe':>6s} {'maxDD%':>7s}")
    for key, row in series.items():
        excess, absolute = row["excess"], row["absolute"]
        print(
            f"{key:24s} {excess['mean_excess_pct']:8.2f} "
            f"{str(excess['t_nonoverlap']):>6s} {excess['coverage']:8.2f} "
            f"{absolute['annual_return_pct']:8.2f} {absolute['sharpe']:6.2f} {absolute['max_drawdown_pct']:7.2f}"
        )
    print("\npaired differences:")
    for label, diff in paired_results.items():
        print(f"  {label:50s} {diff['mean_pct']:7.2f}  CI ({diff['ci95_pct'][0]:.2f}, {diff['ci95_pct'][1]:.2f})")
    print(f"\n{read}")


if __name__ == "__main__":
    main()
