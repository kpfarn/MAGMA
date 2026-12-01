"""Fixed market-regime switch: momentum in risk-on, low volatility in risk-off."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

try:  # flat imports when run from backend/
    from formulas import log_returns
    from head_pit_eval import (
        baseline_scores,
        forward_targets,
        load_dollar_volume,
        make_snapshots,
        paired_comparison,
        return_summary,
    )
    from panel import load_market_data
    from sandbox_eval import deflated_sharpe, empty_log, factor_alpha, seed_trials
except ImportError:  # package import
    from .formulas import log_returns
    from .head_pit_eval import (
        baseline_scores,
        forward_targets,
        load_dollar_volume,
        make_snapshots,
        paired_comparison,
        return_summary,
    )
    from .panel import load_market_data
    from .sandbox_eval import deflated_sharpe, empty_log, factor_alpha, seed_trials


ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
EXTERNAL = os.path.join(ROOT, "data", "external")
ETF_PATH = os.path.join(EXTERNAL, "sector_etf_adjusted_close.csv")
REPORT_JSON = os.path.join(DEMO, "regime_switch.json")
REPORT_MD = os.path.join(DEMO, "regime_switch.md")
LOG_PATH = os.path.join(DEMO, "experiment_log.json")
PROTOCOL = "spy-200d-momentum-lowvol-switch-v1"
WINDOW = 126
HORIZON = 21
EVERY = 21
UNIVERSE_SIZE = 100
TOP = 20
MIN_TRAIN = 30
COSTS_BPS = (10, 25)
TREND_DAYS = 200
SPLITS = (
    ("development", "2014-08-01", "2021-12-31"),
    ("validation", "2022-01-01", "2023-12-31"),
    ("holdout", "2024-01-01", "2026-12-31"),
)
MODEL_LABELS = {
    "momentum_126_skip21": "Always-on momentum",
    "low_volatility": "Always-on low volatility",
    "low_downside_frequency": "Always-on low downside frequency",
    "market_regime_momentum": "SPY 200-day regime switch",
}


def risk_on(close: pd.Series, date: pd.Timestamp, lookback: int = TREND_DAYS) -> bool | None:
    """Use only SPY closes through ``date``; None when the trend history is short."""
    history = close.loc[:pd.Timestamp(date)].dropna()
    if len(history) < lookback:
        return None
    return bool(history.iloc[-1] > history.iloc[-lookback:].mean())


def turnover(current_names: list[str], previous_names: list[str] | None, top: int = TOP) -> float:
    current = {name: 1.0 / top for name in current_names}
    previous = {name: 1.0 / top for name in previous_names or []}
    return float(sum(abs(current.get(name, 0.0) - previous.get(name, 0.0))
                     for name in set(current) | set(previous)))


def paired_metrics(records: list[dict], left: str, right: str, cost: str = "10") -> dict:
    return paired_comparison(records, left, right, "net_top_return", cost, seed=7100 + len(records))


def markdown(payload: dict) -> str:
    lines = [
        "# SPY 200-day market regime switch",
        "",
        f"Protocol `{PROTOCOL}`; {payload['folds']} scored PIT folds "
        f"({payload['start']} → {payload['end']}); top {TOP} of {UNIVERSE_SIZE} names.",
        "",
        "Rule fixed before evaluation: when SPY is above its trailing 200-session "
        "average, select the top momentum basket; otherwise select the low-volatility "
        "basket. The strategy stays fully invested. Costs are charged on long-basket "
        "turnover at 10/25 bps.",
        "",
        "## Regime activity",
        "",
        "| Split | Folds | Risk-on | Risk-off |",
        "|---|---:|---:|---:|",
    ]
    for split, detail in payload["regimes"].items():
        lines.append(f"| {split} | {detail['folds']} | {detail['risk_on']} | {detail['risk_off']} |")
    lines.extend([
        "",
        "## Matched portfolio comparison",
        "",
        "Difference is regime switch minus always-on momentum on identical dates.",
        "| Split | Regime net CAGR | Sharpe | Max DD | vs momentum/mo (95% CI; p+) |",
        "|---|---:|---:|---:|---:|",
    ])
    for split, detail in payload["segments"].items():
        delta = payload["comparisons"][split]
        ci = delta["ci95"]
        lines.append(
            f"| {split} | {detail['market_regime_momentum']['cagr']:+.2%} | "
            f"{detail['market_regime_momentum']['sharpe']:+.2f} | "
            f"{detail['market_regime_momentum']['max_drawdown']:+.2%} | "
            f"{delta['mean']:+.2%} ([{ci[0]:+.2%}, {ci[1]:+.2%}]; p+ {delta['p_positive']:.3f}) |"
        )
    lines.extend([
        "",
        "## Holdout details",
        "",
        "| Model | Net CAGR | Net Sharpe | Max drawdown | Alpha t | DSR |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    for model in MODEL_LABELS:
        stats = payload["segments"]["holdout"][model]
        alpha_t = payload["alpha"].get(model, {}).get("alpha_t")
        dsr = payload["dsr"].get(model, {}).get("dsr")
        lines.append(
            f"| {MODEL_LABELS[model]} | {stats['cagr']:+.2%} | {stats['sharpe']:+.2f} | "
            f"{stats['max_drawdown']:+.2%} | {alpha_t:+.2f} | {dsr:.3f} |"
        )
    lines.extend([
        "",
        "## Caveats",
        "",
        "This is one fixed, literature-standard trend gate, not a parameter search. "
        "The historical holdout has already been inspected; treat its result as "
        "exploratory. It is a risk-allocation alternative, not evidence that the "
        "lead-lag graph works.",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    if not os.path.exists(ETF_PATH):
        raise SystemExit("Missing sector ETF cache; run `make sector-etf-graph-v1` first")
    etf_closes = pd.read_csv(ETF_PATH, index_col=0, parse_dates=True)
    if "SPY" not in etf_closes:
        raise SystemExit("SPY is missing from the sector ETF cache")
    spy_close = etf_closes["SPY"].dropna()

    market = load_market_data(include_outcomes=True)
    prices = market["prices"].sort_index()
    prices.index = pd.to_datetime(prices.index)
    membership = market["members_all"].reindex(index=prices.index).fillna(False).astype(bool)
    stock_returns = pd.DataFrame(
        {name: log_returns(prices[name]) for name in prices.columns}, index=prices.index
    )
    total_returns = market["total_loss_returns"].reindex(index=prices.index)
    dollar_volume = load_dollar_volume(prices)
    graph_args = {"max_lag": 3, "top_k": 3, "margin": 0.05, "min_t": 2.5, "top_n": TOP}
    snapshots = make_snapshots(
        prices, stock_returns, membership, dollar_volume,
        universe_size=UNIVERSE_SIZE, window=WINDOW, horizon=HORIZON,
        every=EVERY, graph_args=graph_args,
    )
    records = []
    previous = {model: None for model in MODEL_LABELS}
    for index in range(MIN_TRAIN, len(snapshots)):
        snapshot = snapshots[index]
        date = snapshot["date"]
        regime = risk_on(spy_close, date)
        if regime is None:
            continue
        position = snapshot["position"]
        targets = forward_targets(total_returns, snapshot["names"], position, HORIZON)
        if targets is None:
            continue
        window_returns = stock_returns.iloc[position - WINDOW + 1 : position + 1].reindex(columns=snapshot["names"])
        baseline = baseline_scores(window_returns, HORIZON)
        scores = {
            "momentum_126_skip21": np.asarray(baseline["momentum_126_skip21"], dtype=float),
            "low_volatility": np.asarray(baseline["low_volatility"], dtype=float),
            "low_downside_frequency": np.asarray(baseline["low_downside_frequency"], dtype=float),
        }
        switch_key = "momentum_126_skip21" if regime else "low_volatility"
        scores["market_regime_momentum"] = scores[switch_key]
        names = snapshot["names"]
        forward = np.asarray(targets["return"], dtype=float)
        n_names = len(names)
        universe_mean = float(forward.mean())
        models = {}
        for model, score in scores.items():
            chosen = np.argsort(-score, kind="stable")[:TOP]
            rejected = np.argsort(score, kind="stable")[:TOP]
            selected_names = [names[i] for i in chosen]
            gross = float(forward[chosen].mean())
            bottom_return = float(forward[rejected].mean())
            turn = turnover(selected_names, previous[model])
            previous[model] = selected_names
            models[model] = {
                "top_return": gross,
                "top_bottom_return": gross - bottom_return,
                "top_excess": gross - universe_mean,
                "long_turnover": turn,
                "net_top_return": {str(bps): gross - turn * bps / 10000.0 for bps in COSTS_BPS},
                "net_top_excess": {
                    str(bps): gross - universe_mean - turn * bps / 10000.0 for bps in COSTS_BPS
                },
            }
        records.append({
            "date": date.date().isoformat(),
            "n_names": n_names,
            "n_pit_members": snapshot["n_pit_members"],
            "n_eligible": snapshot["n_eligible"],
            "universe_return": universe_mean,
            "risk_on": regime,
            "models": models,
        })

    if not records:
        raise SystemExit("No regime-switch evaluation folds were generated")
    parts = {
        split: [row for row in records if start <= row["date"] <= end]
        for split, start, end in SPLITS
    }
    comparisons = {
        split: paired_metrics(rows, "market_regime_momentum", "momentum_126_skip21")
        for split, rows in parts.items()
    }
    comparisons["all"] = paired_metrics(records, "market_regime_momentum", "momentum_126_skip21")
    segments = {
        split: {
            model: return_summary(
                [row["models"][model]["net_top_return"]["10"] for row in rows],
                seed=7200 + split_index * 10 + model_index,
            )
            for model_index, model in enumerate(MODEL_LABELS)
        }
        for split_index, (split, rows) in enumerate({**parts, "all": records}.items())
    }
    regimes = {
        split: {
            "folds": len(rows),
            "risk_on": sum(row["risk_on"] for row in rows),
            "risk_off": sum(not row["risk_on"] for row in rows),
        }
        for split, rows in {**parts, "all": records}.items()
    }

    log = json.load(open(LOG_PATH)) if os.path.exists(LOG_PATH) else empty_log()
    log = seed_trials(log)
    identifier = "regime_switch:spy200_momentum_lowvol"
    known = {trial["id"] for trial in log["trials"]}
    if identifier not in known:
        values = np.asarray([row["models"]["market_regime_momentum"]["net_top_excess"]["10"] for row in records])
        log["trials"].append({
            "id": identifier, "family": "regime_switch", "scope": "regime_switch",
            "model": "market_regime_momentum", "label": MODEL_LABELS["market_regime_momentum"],
            "folds": len(values),
            "sharpe": float(values.mean() / values.std(ddof=1)) if len(values) > 2 and values.std(ddof=1) > 0 else 0.0,
            "mean_excess": float(values.mean()),
        })
    trial_sharpes = [float(item["sharpe"]) for item in log["trials"]]
    holdout = parts["holdout"]
    alpha = {model: factor_alpha(holdout, model) for model in MODEL_LABELS}
    dsr = {
        model: deflated_sharpe(
            np.asarray([row["models"][model]["net_top_excess"]["10"] for row in holdout]),
            trial_sharpes,
        )
        for model in MODEL_LABELS
    }
    payload = {
        "protocol": PROTOCOL,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "folds": len(records), "start": records[0]["date"], "end": records[-1]["date"],
        "parameters": {"spy_trend_days": TREND_DAYS, "switch": "momentum / low volatility", "top_n": TOP, "costs_bps": list(COSTS_BPS)},
        "comparisons": comparisons,
        "segments": segments,
        "regimes": regimes,
        "alpha": alpha,
        "dsr": dsr,
        "trial_count": len(log["trials"]),
        "records": records,
    }
    os.makedirs(DEMO, exist_ok=True)
    with open(LOG_PATH, "w") as handle:
        json.dump(log, handle, indent=2)
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2)
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown(payload))
    print(f"Regime switch: {len(records)} folds; {len(log['trials'])} logged trials")
    for split, result in comparisons.items():
        print(f"  {split:<12} regime minus momentum {result['mean']:+.2%}/mo (p+ {result['p_positive']:.3f})")
    print(f"Wrote {REPORT_MD}\nWrote {REPORT_JSON}")


if __name__ == "__main__":
    main()
