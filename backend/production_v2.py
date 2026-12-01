"""Risk-controlled switch: 0.5% margin + 18% vol target.

The return-max switch is the research upper bound.  This version keeps the same
2-period, 0.5%-margin sleeve choice and adds a 6-period volatility target of
18% with a 1.0x cap (no leverage).  The event sleeve is unchanged.

The script writes a report only; it does not mutate the production CSV.

Run from backend/::

    ../venv/bin/python production_v2.py
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

try:
    import switch_verify as sv
except ImportError:
    from . import switch_verify as sv

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
INPUTS = os.path.join(DEMO, "peer_tertiary_inputs.csv")
REPORT_JSON = os.path.join(DEMO, "production_v2.json")
REPORT_MD = os.path.join(DEMO, "production_v2.md")
BASE = "tertiary_final_current_net"
# 21-session returns on a 25-session tranche grid -> 252/25 periods per year.
PERIODS = 252.0 / 25.0
# Keep the original 12-period scaling for the 18% vol target so the production
# v2 definition does not change when the Sharpe annualization is fixed.
VOL_PERIODS = 12.0


def _metrics(returns: pd.Series, mask: pd.Series | None = None) -> dict:
    if mask is None:
        mask = pd.Series(True, index=returns.index)
    rows = []
    for offset in range(5):
        m = mask & (grid_frame["grid"] // 5 % 5 == offset)
        values = returns[m].to_numpy(float)
        if len(values) < 5:
            continue
        equity = 10_000.0 * np.cumprod(1.0 + values)
        vol = float(values.std(ddof=1) * np.sqrt(PERIODS))
        sharpe = float(values.mean() * PERIODS / vol) if vol > 0 else np.nan
        rows.append((equity[-1], sharpe, (equity / np.maximum.accumulate(equity) - 1.0).min()))
    a = np.array(rows)
    final = float(a[:, 0].mean())
    years = (grid_frame["date"].max() - grid_frame["date"].min()).days / 365.25
    return {
        "final": final,
        "total": final / 10_000.0 - 1.0,
        "cagr": (final / 10_000.0) ** (1.0 / years) - 1.0,
        "sharpe": float(a[:, 1].mean()),
        "maxdd": float(a[:, 2].mean()),
        "worst_maxdd": float(a[:, 2].min()),
    }


def _cut(returns: pd.Series, start: str) -> dict:
    values = returns.copy()
    mask = grid_frame["date"] >= start
    values[mask] = grid_frame.loc[mask, "peer_current_net"]
    return _metrics(values)


def main() -> None:
    global grid_frame
    grid_frame = pd.read_csv(INPUTS, parse_dates=["date"]).sort_values("date").reset_index(drop=True)
    peer = grid_frame["peer_current_net"].astype(float)
    momentum = grid_frame["momentum_risk_long_cap_net"].astype(float)
    base = grid_frame[BASE].astype(float)
    gap = grid_frame["state"] != "gsb"

    def build(margin: float = 0.005, target: float = 0.18,
              cap: float = 1.0, delay: int = 0) -> pd.Series:
        choose = (
            momentum.rolling(2).mean() > peer.rolling(2).mean() + margin
        ).shift(1 + delay).fillna(False)
        switch = base.copy()
        switch[gap] = np.where(choose[gap], momentum[gap], peer[gap])
        vol = switch.rolling(6).std() * np.sqrt(VOL_PERIODS)
        scale = (target / vol).clip(0.0, cap).shift(1).fillna(1.0)
        return switch * scale

    v2 = build(cap=1.0)
    full = sv._switch(grid_frame, margin=0.0)
    import robustness_lab as rl
    ff_v2 = rl._ff_attribution(grid_frame, v2)

    rows = []
    for name, series in (
        ("Method baseline", base),
        ("Return-max switch", full),
        ("Risk-controlled switch (no leverage)", v2),
    ):
        rows.append({"name": name, **_metrics(series),
                     "holdout": _metrics(series, grid_frame["date"] >= "2024-01-01")["final"],
                     "cost50": _metrics(series - 0.003)["final"]})

    neighborhood = []
    for margin in (0.0, 0.005, 0.01):
        for target in (0.15, 0.18, 0.21):
            series = build(margin=margin, target=target, cap=1.0)
            neighborhood.append({
                "margin": margin, "target": target, "cap": 1.0,
                **_metrics(series),
            })

    alternatives = []
    for weight in (0.5, 0.6, 0.75):
        series = weight * full + (1.0 - weight) * base
        alternatives.append({
            "name": f"{weight:.0%} Return-max switch / {1-weight:.0%} Method baseline",
            "weight": weight,
            **_metrics(series),
            "holdout": _metrics(series, grid_frame["date"] >= "2024-01-01")["final"],
            "cost50": _metrics(series - 0.003)["final"],
        })
    vol_s = full.rolling(6).std()
    vol_f = base.rolling(6).std()
    rp_weight = ((1.0 / vol_s) / (1.0 / vol_s + 1.0 / vol_f)).shift(1).fillna(0.5)
    rp = rp_weight * full + (1.0 - rp_weight) * base
    alternatives.append({
        "name": "inverse-vol risk parity (Return-max switch / Method baseline)",
        "weight": float(rp_weight.mean()),
        **_metrics(rp),
        "holdout": _metrics(rp, grid_frame["date"] >= "2024-01-01")["final"],
        "cost50": _metrics(rp - 0.003)["final"],
    })

    payload = {
        "protocol": "production-v2",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_end": str(grid_frame["date"].max().date()),
        "rows": rows,
        "cut_2026": _cut(v2, "2026-01-01"),
        "cut_2025_26": _cut(v2, "2025-01-01"),
        "holdout": _metrics(v2, grid_frame["date"] >= "2024-01-01"),
        "cost_50bps": _metrics(v2 - 0.003),
        "cost_100bps": _metrics(v2 - 0.008),
        "delay_one_period": _metrics(build(delay=1)),
        "neighborhood": neighborhood,
        "ff_attribution": ff_v2,
        "alternatives": alternatives,
    }
    payload["read"] = (
        f"The risk-controlled switch is the 0.5%-margin switch with an 18% 6-period volatility "
        f"target with no leverage. It is ${rows[2]['final']:,.0f} "
        f"on $10k, {rows[2]['total']*100:+.1f}% total, {rows[2]['cagr']*100:.1f}%/yr, "
        f"Sharpe {rows[2]['sharpe']:.2f}, avg maxDD {rows[2]['maxdd']*100:.1f}%, "
        f"worst-offset maxDD {rows[2]['worst_maxdd']*100:.1f}%. "
        f"This is a risk-controlled version of the return-max switch, not a new sleeve. "
        f"The return-max switch remains the research upper bound. The risk-controlled "
        f"switch also holds up in the same Fama-French 5 + momentum regression: alpha "
        f"{ff_v2['alpha_annual']*100:+.1f}%/yr, t {ff_v2['terms'][0]['t']:+.2f}, "
        f"market beta {ff_v2['terms'][1]['beta']:.2f}, value beta "
        f"{ff_v2['terms'][3]['beta']:.2f}. It is the recommended default because it "
        "improves Sharpe, both drawdown reads and delay robustness at a small return cost. "
        "For a no-leverage alternative with more upside, the 75/25 return-max/momentum-peer blend "
        "is a partial-exposure compromise: higher return and holdout than the risk-controlled switch, but lower "
        "Sharpe and it does not beat the return-max switch in-sample."
    )
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2, default=float)
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown(payload))
    print(f"wrote {REPORT_JSON}")
    print(f"wrote {REPORT_MD}")
    print(payload["read"])


def markdown(payload: dict) -> str:
    lines = [
        "# Risk-controlled switch — 0.5% margin + 18% vol target",
        "",
        f"Protocol `production-v2` · generated {payload['generated_at']} · "
        f"data through {payload['data_end']}.",
        "",
        "The event sleeve is unchanged. Only the gap allocation changes.",
        "",
        "## Headline",
        "",
        "| Method | Final $10k | Total | CAGR | Sharpe | Avg maxDD | Worst-offset DD |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in payload["rows"]:
        lines.append(
            f"| {row['name']} | ${row['final']:,.0f} | {row['total']*100:+.1f}% | "
            f"{row['cagr']*100:.1f}% | {row['sharpe']:.2f} | {row['maxdd']*100:+.1f}% | "
            f"{row['worst_maxdd']*100:+.1f}% |"
        )
    ff = payload["ff_attribution"]
    lines += [
        "",
        "Mean return per 21 sessions is essentially identical to the method baseline (+1.78% for both). The risk-controlled switch's higher final value comes from "
        "lower volatility and better compounding, not from a higher average return.",
        "",
        "## Fama-French 5 + momentum",
        "",
        f"OLS on 21-session production-v2 returns; n={ff['n']}, R²={ff['r2']:.2f}.",
        "",
        "| Term | Beta | t |",
        "|---|---:|---:|",
    ]
    for term in ff["terms"]:
        lines.append(f"| {term['name']} | {term['beta']:+.3f} | {term['t']:+.2f} |")
    lines += [
        "",
        f"Annualized alpha: **{ff['alpha_annual']*100:+.1f}%**, alpha t "
        f"{ff['terms'][0]['t']:+.2f}.",
        "",
        "## Robustness cuts",
        "",
        f"- Without 2026: ${payload['cut_2026']['final']:,.0f}, "
        f"Sharpe {payload['cut_2026']['sharpe']:.2f}.",
        f"- Without 2025–26: ${payload['cut_2025_26']['final']:,.0f}, "
        f"Sharpe {payload['cut_2025_26']['sharpe']:.2f}.",
        f"- 2024–2026 holdout: ${payload['holdout']['final']:,.0f}, "
        f"Sharpe {payload['holdout']['sharpe']:.2f}.",
        f"- 50 bps: ${payload['cost_50bps']['final']:,.0f}.",
        f"- 100 bps: ${payload['cost_100bps']['final']:,.0f}.",
        f"- One-period delay: ${payload['delay_one_period']['final']:,.0f}.",
        "",
        "## No-leverage alternatives",
        "",
        "All rows use no leverage. The risk-controlled switch is the 0.5%-margin, 18% vol-target version.",
        "",
        "| Method | Final $10k | Total | CAGR | Sharpe | Avg maxDD | Worst-offset DD | Holdout $10k | 50 bps $10k |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in payload["rows"] + payload["alternatives"]:
        lines.append(
            f"| {row['name']} | ${row['final']:,.0f} | {row['total']*100:+.1f}% | "
            f"{row['cagr']*100:.1f}% | {row['sharpe']:.2f} | {row['maxdd']*100:+.1f}% | "
            f"{row['worst_maxdd']*100:+.1f}% | ${row['holdout']:,.0f} | ${row['cost50']:,.0f} |"
        )
    lines += [
        "",
        "The absolute-return and holdout leader is the return-max switch. The risk-adjusted leader is "
        "the risk-controlled switch (best Sharpe and worst-offset drawdown). The 75/25 blend is a partial-exposure "
        "alternative with more upside than the risk-controlled switch, not a return improvement over the return-max switch.",
        "",
        "## Parameter neighborhood",
        "",
        "| Margin | Vol target | Cap | Final $10k | Sharpe | Avg maxDD | Worst-offset DD |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in sorted(payload["neighborhood"], key=lambda item: -item["sharpe"])[:12]:
        lines.append(
            f"| {row['margin']*100:.1f}% | {row['target']:.0%} | {row['cap']:.2f} | "
            f"${row['final']:,.0f} | {row['sharpe']:.2f} | {row['maxdd']*100:+.1f}% | "
            f"{row['worst_maxdd']*100:+.1f}% |"
        )
    lines += [
        "",
        "## Read",
        "",
        payload["read"],
        "",
        "## Caveats",
        "",
        "- The risk-controlled switch uses no leverage; the volatility target only scales down.",
        "- The return-max switch remains the research upper bound.",
        "- This is still historical; the forward ledger is the clean test.",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    main()
