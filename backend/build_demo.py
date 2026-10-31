"""Precompute the walk-forward results shown by the dashboard.

Run from backend/:

    ../venv/bin/python build_demo.py              # baselines + LambdaRank (~4 min)
    ../venv/bin/python build_demo.py --skip-ranker # baselines only (~1 min)

Writes data/demo/backtest.json, which /api/backtest serves.
"""

import argparse
import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

try:  # flat imports when run from inside backend/
    from backtest import load, metrics, simulate
    from delisting import apply_drag, equal_weight as delisting_equal_weight
except ImportError:  # package import: python -m backend.build_demo
    from .backtest import load, metrics, simulate
    from .delisting import apply_drag, equal_weight as delisting_equal_weight

DEMO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "demo")


def active_start(weights) -> pd.Timestamp:
    """First date the book actually holds something."""
    active = weights.abs().sum(axis=1) > 0
    return active[active].index[0] if active.any() else weights.index[0]


def equity_curve(returns) -> list:
    """Weekly, start-normalised equity points for the chart."""
    clean = returns.dropna()
    curve = (1 + clean).cumprod()
    curve = curve / curve.iloc[0]
    sampled = curve.iloc[::5]
    if sampled.index[-1] != curve.index[-1]:
        sampled = pd.concat([sampled, curve.iloc[[-1]]])
    return [
        {"date": stamp.date().isoformat(), "value": round(float(value), 6)}
        for stamp, value in sampled.items()
    ]


def pack(strategy_id: str, name: str, returns, note: str = "") -> dict:
    clean = returns.dropna()
    m = metrics(clean)
    return {
        "id": strategy_id,
        "name": name,
        "note": note,
        "start": clean.index[0].date().isoformat(),
        "end": clean.index[-1].date().isoformat(),
        "metrics": {key: round(float(value), 6) for key, value in m.items()},
        "equity": equity_curve(clean),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-ranker", action="store_true",
                        help="skip LambdaRank (saves ~3 minutes)")
    args = parser.parse_args()

    closes, members = load()

    equal_weight, drag, delisting_info = delisting_equal_weight(closes, members)
    strategies = [pack("equal_weight", "Equal-weight index", equal_weight.dropna())]
    print("equal-weight index done", flush=True)

    momentum = closes.shift(21) / closes.shift(504) - 1
    momentum_returns, momentum_weights = simulate(closes, momentum, members)
    momentum_returns = apply_drag(momentum_returns, drag)
    strategies.append(pack("momentum", "Momentum long-short",
                           momentum_returns.loc[active_start(momentum_weights):]))
    print("momentum long-short done", flush=True)

    noise = pd.DataFrame(
        np.random.default_rng(0).normal(size=closes.shape),
        index=closes.index,
        columns=closes.columns,
    )
    random_returns, random_weights = simulate(closes, noise, members)
    random_returns = apply_drag(random_returns, drag)
    strategies.append(pack("random", "Random long-short",
                           random_returns.loc[active_start(random_weights):]))
    print("random long-short done", flush=True)

    if not args.skip_ranker:
        try:
            from ranker import build, walk_forward
        except ImportError:
            from .ranker import build, walk_forward
        X, y = build(closes, members)
        scores = walk_forward(X, y)
        ranker_returns, ranker_weights = simulate(closes, scores, members)
        ranker_returns = apply_drag(ranker_returns, drag)
        strategies.append(pack("lambdarank", "LambdaRank long-short",
                               ranker_returns.loc[active_start(ranker_weights):]))
        print("lambdarank long-short done", flush=True)

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "universe": int(len(closes.columns)),
        "delisting": delisting_info,
        "start": min(strategy["start"] for strategy in strategies),
        "end": max(strategy["end"] for strategy in strategies),
        "strategies": strategies,
    }
    os.makedirs(DEMO, exist_ok=True)
    path = os.path.join(DEMO, "backtest.json")
    with open(path, "w") as handle:
        json.dump(payload, handle, indent=2)

    print(f"\nwrote {os.path.abspath(path)}")
    for strategy in strategies:
        m = strategy["metrics"]
        print(f"  {strategy['name']:<24} sharpe {m['sharpe']:>5.2f}  "
              f"ann {m['ann']:>7.2%}  maxDD {m['maxdd']:>7.2%}")


if __name__ == "__main__":
    main()
