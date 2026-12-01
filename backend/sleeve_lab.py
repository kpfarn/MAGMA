"""Portfolio-level sleeve, sizing and forward-ledger experiments.

This is the applied counterpart to ``novelty_lab.py``.  It takes the cached
weekly grid and asks a narrower question: do any of the experiments actually
improve the final $10,000 method?

Sections:

1. Gap sleeve — dispersion-gate and blend variants
2. Event sleeve — read ``event_lab.json`` (top-N and 52-week-high variants)
3. Risk sizing — volatility targeting and drawdown throttles
4. Sleeve momentum — switch between peer and momentum on trailing returns
5. Forward ledger — current status plus the 2025-07 walk-forward replay

Run from backend/::

    ../venv/bin/python sleeve_lab.py
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
INPUTS = os.path.join(DEMO, "peer_tertiary_inputs.csv")
REPORT_JSON = os.path.join(DEMO, "sleeve_lab.json")
REPORT_MD = os.path.join(DEMO, "sleeve_lab.md")
BASELINE = "tertiary_final_current_net"
PERIODS = 12.0


def _metrics(returns: pd.Series, grid: pd.Series, dates: pd.Series) -> dict:
    rows = []
    for offset in range(5):
        mask = (grid // 5) % 5 == offset
        values = returns[mask].to_numpy(float)
        if len(values) < 10:
            continue
        equity = 10_000.0 * np.cumprod(1.0 + values)
        years = (dates[mask].iloc[-1] - dates[mask].iloc[0]).days / 365.25
        cagr = (equity[-1] / 10_000.0) ** (1.0 / years) - 1.0
        vol = float(values.std(ddof=1) * np.sqrt(PERIODS))
        sharpe = float(values.mean() * PERIODS / vol) if vol > 0 else np.nan
        drawdown = float((equity / np.maximum.accumulate(equity) - 1.0).min())
        rows.append((equity[-1], cagr, vol, sharpe, drawdown))
    values = np.array(rows)
    return {
        "final": float(values[:, 0].mean()),
        "cagr": float(values[:, 1].mean()),
        "vol": float(values[:, 2].mean()),
        "sharpe": float(values[:, 3].mean()),
        "maxdd": float(values[:, 4].mean()),
    }


def _cut(returns: pd.Series, frame: pd.DataFrame, start: str) -> float:
    """Replace returns after ``start`` with the peer sleeve (repo convention)."""
    values = returns.copy()
    mask = frame["date"] >= start
    values[mask] = frame.loc[mask, "peer_current_net"]
    return _metrics(values, frame["grid"], frame["date"])["final"]


def _variant(name: str, returns: pd.Series, frame: pd.DataFrame,
             baseline: dict, note: str) -> dict:
    stats = _metrics(returns, frame["grid"], frame["date"])
    stats.update({
        "name": name,
        "delta_final": stats["final"] - baseline["final"],
        "no2026": _cut(returns, frame, "2026-01-01"),
        "no2025_26": _cut(returns, frame, "2025-01-01"),
        "note": note,
    })
    return stats


def _build(frame: pd.DataFrame) -> list[dict]:
    base = frame[BASELINE].astype(float)
    baseline = _metrics(base, frame["grid"], frame["date"])
    event = (frame["state"] == "gsb").to_numpy()
    gap = ~event
    calm = frame["calm"].astype(bool).to_numpy()
    disp = frame["dispersion_pct"].to_numpy()
    peer = frame["peer_current_net"].astype(float)
    momentum = frame["momentum_risk_long_cap_net"].astype(float)
    rows = []

    def add(name: str, returns: pd.Series, note: str) -> None:
        rows.append(_variant(name, returns, frame, baseline, note))

    add("baseline", base, "method baseline")

    # 1. Gap sleeve variants -------------------------------------------------
    for threshold in (0.5, 0.6, 0.7):
        r = base.copy()
        mask = gap & calm & (disp < threshold)
        r[mask] = frame.loc[mask, "momentum_risk_cap_net"]
        r[gap & ~mask] = frame.loc[gap & ~mask, "peer_current_net"]
        add(f"gap: risk-cap, disp<{threshold:.1f}", r,
            "more momentum when peer dispersion is below the threshold")

    for weight in (0.7, 0.8, 0.9):
        r = base.copy()
        r[gap] = weight * base[gap] + (1.0 - weight) * peer[gap]
        add(f"gap: {weight:.0%} final + {1-weight:.0%} peer", r,
            "combine the method baseline with peer")

    # 2. Risk sizing --------------------------------------------------------
    for look, target, cap in ((6, 0.18, 1.0), (6, 0.18, 1.5), (6, 0.21, 1.5), (12, 0.18, 1.5)):
        vol = base.rolling(look).std() * np.sqrt(PERIODS)
        scale = (target / vol).clip(0.0, cap).shift(1).fillna(1.0)
        add(f"size: vol target {target:.0%}, cap {cap:.1f}", base * scale,
            f"{look}-period trailing vol; leverage capped at {cap:.1f}")

    # 3. Sleeve momentum ----------------------------------------------------
    for look in (1, 2, 3, 4):
        peer_ret = peer.rolling(look).mean()
        mom_ret = momentum.rolling(look).mean()
        choose = (mom_ret > peer_ret).shift(1).fillna(False).to_numpy()
        r = base.copy()
        r[gap] = np.where(choose[gap], momentum[gap], peer[gap])
        add(f"switch: trailing {look}-period winner", r,
            "use the sleeve with the stronger trailing return")

    # Best combined candidate.
    peer_ret = peer.rolling(2).mean()
    mom_ret = momentum.rolling(2).mean()
    choose = (mom_ret > peer_ret).shift(1).fillna(False).to_numpy()
    switched = base.copy()
    switched[gap] = np.where(choose[gap], momentum[gap], peer[gap])
    add("switch L2 + vol target 18%, cap 1.0", switched * (
        (0.18 / (switched.rolling(6).std() * np.sqrt(PERIODS))).clip(0.0, 1.0).shift(1).fillna(1.0)
    ), "combined sleeve momentum and no-leverage vol scaling")
    add("switch L2 + vol target 18%, cap 1.5", switched * (
        (0.18 / (switched.rolling(6).std() * np.sqrt(PERIODS))).clip(0.0, 1.5).shift(1).fillna(1.0)
    ), "combined sleeve momentum and moderate leverage")

    return rows


def _event_rows() -> list[dict]:
    path = os.path.join(DEMO, "event_lab.json")
    if not os.path.exists(path):
        return []
    with open(path) as handle:
        payload = json.load(handle)
    keys = ("base", "top5", "plus_52w", "no_above20")
    rows = []
    for key in keys:
        row = payload["results"].get(key)
        if not row:
            continue
        rows.append({
            "name": key,
            "n": row["n_events"],
            "return": row["mean_return"],
            "excess_spy": row["mean_excess_spy"],
            "hit": row["hit_spy"],
            "episode_t": row.get("episode_t_spy"),
            "holdout": row.get("splits", {}).get("holdout", {}).get("excess_spy"),
            "beta": row["avg_beta"],
        })
    return rows


def _forward_rows() -> dict:
    status_path = os.path.join(DEMO, "lead_lag_peer_forward.json")
    replay_path = os.path.join(DEMO, "peer_replay_2025-07-01.json")
    out = {}
    if os.path.exists(status_path):
        with open(status_path) as handle:
            ledger = json.load(handle)
        snapshots = ledger.get("snapshots", [])
        out["ledger"] = {
            "created_at": ledger.get("created_at"),
            "snapshots": len(snapshots),
            "settled": sum(1 for row in snapshots if row.get("status") == "settled"),
            "pending": sum(1 for row in snapshots if row.get("status") != "settled"),
            "state": snapshots[-1].get("state") if snapshots else None,
            "picks": snapshots[-1].get("picks", []) if snapshots else [],
        }
    if os.path.exists(replay_path):
        with open(replay_path) as handle:
            replay = json.load(handle)
        out["replay"] = {
            "start": replay["start"],
            "settled": replay["settled"],
            "pending": replay["pending"],
            "summaries": replay["summaries"],
            "candidate_minus_existing": replay["candidate_minus_existing"],
        }
    return out


def _gap_stock_variants(frame: pd.DataFrame) -> list[dict]:
    """New stock-level gap sleeves, all in the calm+low-dispersion gate."""
    base = frame[BASELINE].astype(float)
    baseline = _metrics(base, frame["grid"], frame["date"])
    event = (frame["state"] == "gsb").to_numpy()
    gap = ~event
    calm = frame["calm"].astype(bool).to_numpy()
    disp = frame["dispersion_pct"].to_numpy()
    mask = gap & calm & (disp < 0.5)
    columns = (
        "momentum_risk_long_cap_ivol_net", "momentum_52w_cap_net",
        "momentum_resid_cap_net", "momentum_lowbeta_net",
        "momentum_top5_net", "momentum_top15_net",
        "peer_top5_net", "peer_top15_net", "peer_neutral_net", "peer_ivol_net",
    )
    rows = []
    for column in columns:
        if column not in frame:
            continue
        r = base.copy()
        r[mask] = frame.loc[mask, column]
        r[gap & ~mask] = frame.loc[gap & ~mask, "peer_current_net"]
        stats = _metrics(r, frame["grid"], frame["date"])
        rows.append({
            "name": column,
            "final": stats["final"],
            "delta": stats["final"] - baseline["final"],
            "sharpe": stats["sharpe"],
            "maxdd": stats["maxdd"],
        })
    return sorted(rows, key=lambda row: -row["final"])


def _switch_splits(frame: pd.DataFrame) -> dict:
    base = frame[BASELINE].astype(float)
    event = (frame["state"] == "gsb").to_numpy()
    gap = ~event
    peer = frame["peer_current_net"].astype(float)
    momentum = frame["momentum_risk_long_cap_net"].astype(float)
    peer_ret = peer.rolling(2).mean()
    mom_ret = momentum.rolling(2).mean()
    choose = (mom_ret > peer_ret).shift(1).fillna(False).to_numpy()
    switched = base.copy()
    switched[gap] = np.where(choose[gap], momentum[gap], peer[gap])
    vol = switched.rolling(6).std() * np.sqrt(PERIODS)
    scaled = switched * (0.18 / vol).clip(0.0, 1.0).shift(1).fillna(1.0)
    out = {}
    for name, series in (("baseline", base), ("switch L2", switched),
                         ("switch L2 + vol 18% cap 1.0", scaled)):
        out[name] = {}
        for label, start, end in (
            ("dev", "2014-08-01", "2020-12-31"),
            ("val", "2021-01-01", "2023-12-31"),
            ("hold", "2024-01-01", "2026-12-31"),
        ):
            mask = (frame["date"] >= start) & (frame["date"] <= end)
            values = series[mask]
            stats = _metrics(values, frame.loc[mask, "grid"], frame.loc[mask, "date"])
            out[name][label] = {"final": stats["final"], "sharpe": stats["sharpe"],
                                "maxdd": stats["maxdd"]}
    return out


def _switch_cost(frame: pd.DataFrame) -> dict:
    base = frame[BASELINE].astype(float)
    event = (frame["state"] == "gsb").to_numpy()
    gap = ~event
    peer = frame["peer_current_net"].astype(float)
    momentum = frame["momentum_risk_long_cap_net"].astype(float)
    choose = (momentum.rolling(2).mean() > peer.rolling(2).mean()).shift(1).fillna(False).to_numpy()
    series = base.copy()
    series[gap] = np.where(choose[gap], momentum[gap], peer[gap])
    chosen = pd.Series(np.where(choose, "momentum", "peer"), index=frame.index)
    switches = ((chosen != chosen.shift(1)) & gap)
    out = {}
    for name, extra in (("none", 0.0), ("30bps/period", 0.003), ("switch 50bps", None)):
        r = series.copy()
        if extra is None:
            r[switches] -= 0.005
        else:
            r = r - extra
        out[name] = _metrics(r, frame["grid"], frame["date"])["final"]
    return out


def markdown(payload: dict) -> str:
    lines = [
        "# Sleeve, sizing and forward-ledger lab",
        "",
        f"Protocol `sleeve-lab-v1` · generated {payload['generated_at']} · "
        f"data through {payload['data_end']}.",
        "",
        "The baseline is the final 2007+ method ($71,156). All portfolio rows use "
        "the same five non-overlapping weekly offsets and 20 bps round trip. "
        "The `no 2026` and `no 2025–26` columns replace those returns with the "
        "peer sleeve, matching the existing report convention.",
        "",
        "## Portfolio experiments",
        "",
        "| Variant | Final $10k | Δ vs base | Sharpe | MaxDD | No 2026 | No 2025–26 | Note |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for row in sorted(payload["portfolio"], key=lambda item: -item["final"]):
        lines.append(
            f"| {row['name']} | ${row['final']:,.0f} | {row['delta_final']:+,.0f} | "
            f"{row['sharpe']:.2f} | {row['maxdd']*100:+.1f}% | "
            f"${row['no2026']:,.0f} | ${row['no2025_26']:,.0f} | {row['note']} |"
        )
    gap_rows = payload.get("gap_stock")
    if gap_rows:
        lines += [
            "",
            "## Gap sleeve: new stock-level variants",
            "",
            "All rows use the calm + low-dispersion gate and otherwise peer. None beats "
            "the production risk-adjusted, sector-capped momentum sleeve.",
            "",
            "| Variant | Final $10k | Δ vs base | Sharpe | MaxDD |",
            "|---|---:|---:|---:|---:|",
        ]
        for row in gap_rows:
            lines.append(
                f"| `{row['name']}` | ${row['final']:,.0f} | {row['delta']:+,.0f} | "
                f"{row['sharpe']:.2f} | {row['maxdd']*100:+.1f}% |"
            )

    splits = payload.get("switch_splits")
    if splits:
        lines += [
            "",
            "## Sleeve-momentum switch: split read and costs",
            "",
            "| Rule | Dev $10k | Dev Sharpe | Val $10k | Val Sharpe | Hold $10k | Hold Sharpe |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
        for name, row in splits.items():
            lines.append(
                f"| {name} | ${row['dev']['final']:,.0f} | {row['dev']['sharpe']:.2f} | "
                f"${row['val']['final']:,.0f} | {row['val']['sharpe']:.2f} | "
                f"${row['hold']['final']:,.0f} | {row['hold']['sharpe']:.2f} |"
            )
        costs = payload.get("switch_cost", {})
        if costs:
            lines.append(
                f"\nSwitch L2 cost check: full ${costs['none']:,.0f} · "
                f"30 bps/period ${costs['30bps/period']:,.0f} · "
                f"50 bps on switch ${costs['switch 50bps']:,.0f}."
            )

    lines += [
        "",
        "## Event sleeve",
        "",
        "| Variant | N | Mean 21d | Excess SPY | Hit | Episode t | Holdout excess | Beta |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in payload["event"]:
        holdout = f"{row['holdout']*100:+.1f}%" if row["holdout"] is not None else "—"
        lines.append(
            f"| `{row['name']}` | {row['n']} | {row['return']*100:+.1f}% | "
            f"{row['excess_spy']*100:+.1f}% | {row['hit']*100:.0f}% | "
            f"{row['episode_t'] or 0:.2f} | {holdout} | {row['beta']:.2f} |"
        )
    forward = payload["forward"]
    if forward:
        ledger = forward.get("ledger", {})
        replay = forward.get("replay", {})
        lines += [
            "",
            "## Forward ledger",
            "",
            f"- Ledger: {ledger.get('snapshots', 0)} snapshots, "
            f"{ledger.get('settled', 0)} settled, {ledger.get('pending', 0)} pending.",
            f"- Current state: `{ledger.get('state')}` · "
            f"picks: {', '.join(ledger.get('picks', []))}.",
            "",
        ]
        if replay:
            lines += [
                f"Walk-forward replay from {replay['start']} "
                f"({replay['settled']} settled, {replay['pending']} pending):",
                "",
                "| Sleeve | n | Mean 21d | Hit |",
                "|---|---:|---:|---:|",
            ]
            for name, row in replay["summaries"].items():
                lines.append(
                    f"| `{name}` | {row['n']} | {row['mean_net_pct']:+.2f}% | {row['hit']:.2f} |"
                )
            diff = replay["candidate_minus_existing"]
            lines.append(
                f"\nCandidate minus existing: **{diff['mean_pct']:+.2f}%** across "
                f"{diff['n']} settled observations ({diff['positive']} positive)."
            )
    lines += [
        "",
        "## Read",
        "",
        payload["read"],
        "",
        "## Caveats",
        "",
        "- The weekly grid is a 21-session-return panel, not daily mark-to-market; "
        "vol and Sharpe are annualized with 12 periods per year.",
        "- The event sleeve has 35 events and five holdout events; top-5 and "
        "52-week-high variants are candidates, not promotions.",
        "- The forward ledger has no settled observations yet. The 2025-07 replay "
        "is a sanity check, not a clean prospective test.",
        "- 20 bps round trip is the repo convention. For the switching strategy, "
        "50 bps on switch dates cuts the final value materially.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    frame = pd.read_csv(INPUTS, parse_dates=["date"]).sort_values("date").reset_index(drop=True)
    portfolio = _build(frame)
    event = _event_rows()
    gap_stock = _gap_stock_variants(frame)
    switch_splits = _switch_splits(frame)
    switch_cost = _switch_cost(frame)
    forward = _forward_rows()

    best = max(portfolio, key=lambda row: row["final"])
    best_sharpe = max(portfolio, key=lambda row: row["sharpe"])
    read = (
        f"The largest portfolio gain is `{best['name']}` at ${best['final']:,.0f} "
        f"({best['delta_final']:+,.0f} vs baseline), but the holdout and cost columns "
        "are the real test. The sleeve-momentum switch is the strongest in-sample "
        "candidate; it survives the 2026 and 2025–26 cuts, its verification battery "
        "passes the deflated-Sharpe and block-bootstrap checks (see switch_verify.md), "
        "but its holdout gain is small and a one-period delay collapses it. Volatility targeting improves "
        "Sharpe without needing a new signal, but it lowers the absolute final value "
        "unless modest leverage is allowed. The gap-sleeve stock variants (inverse "
        "vol, 52-week high, residual momentum, low beta, sector-neutral, top-N) all "
        "underperform the current risk-adjusted, sector-capped momentum sleeve. The "
        "event sleeve's best candidates are top-5 and 52-week-high proximity, but "
        "both are based on 35 events. No forward-ledger observation has settled; the "
        "2025-07 replay is strong versus cash/random but only matches plain own "
        "momentum, so the peer graph's recent incremental value is small."
    )
    payload = {
        "protocol": "sleeve-lab-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_end": str(frame["date"].max().date()),
        "portfolio": portfolio,
        "event": event,
        "gap_stock": gap_stock,
        "switch_splits": switch_splits,
        "switch_cost": switch_cost,
        "forward": forward,
        "read": read,
    }
    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2, default=float)
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown(payload))
    print(f"wrote {REPORT_JSON}")
    print(f"wrote {REPORT_MD}")
    print(read)


if __name__ == "__main__":
    main()
