"""Walk-forward harness: turn a cross-sectional score into portfolio returns."""

import os

import numpy as np
import pandas as pd

try:  # flat imports when run from inside backend/
    from panel import PANEL
except ImportError:  # package import: python -m backend.backtest
    from .panel import PANEL


def metrics(series: pd.Series) -> dict:
    """Annualised return, volatility, Sharpe and maximum drawdown."""
    clean = series.dropna()
    curve = (1 + clean).cumprod()
    years = len(clean) / 252
    annual = curve.iloc[-1] ** (1 / years) - 1
    vol = clean.std() * np.sqrt(252)
    drawdown = (curve / curve.cummax() - 1).min()
    return {
        "ann": annual,
        "vol": vol,
        "sharpe": annual / vol if vol else 0.0,
        "maxdd": drawdown,
    }


def target_weights(scores, members, top=30, bottom=30):
    """Long the best names and short the worst, among index members only."""
    usable = scores.where(members)
    best = usable.rank(axis=1, ascending=False)
    worst = usable.rank(axis=1, ascending=True)
    return (best <= top).astype(float) / top - (worst <= bottom).astype(float) / bottom


def hold(weights, every=5):
    """Keep weights steady between rebalances, changing them every `every` days."""
    step = weights.index[::every]
    return weights.reindex(step).reindex(weights.index).ffill()


def simulate(closes, scores, members, top=30, bottom=30, every=5, cost=5e-4):
    """Daily portfolio returns, net of the cost of turning the book over."""
    weights = hold(target_weights(scores, members, top, bottom), every)
    daily = closes.pct_change()
    gross = (weights.shift(1) * daily).sum(axis=1)
    turnover = weights.diff().abs().sum(axis=1)
    return gross - turnover * cost, weights


def information_coefficient(scores, forward, members) -> dict:
    """Rank correlation between a score and the forward return, mean and median.

    The mean alone is misleading: a strategy that crashes in reversal months
    (momentum in 2020) keeps a healthy median IC but a near-zero mean.
    """
    rows = []
    for date in scores.index:
        valid = members.loc[date] & scores.loc[date].notna() & forward.loc[date].notna()
        if valid.sum() > 20:
            rows.append(scores.loc[date][valid].corr(forward.loc[date][valid], method="spearman"))
    return {"mean": float(np.nanmean(rows)), "median": float(np.nanmedian(rows))}


def load() -> tuple:
    """Close prices and the point-in-time membership mask."""
    closes = pd.read_csv(os.path.join(PANEL, "closes.csv"), index_col=0, parse_dates=True)
    members = pd.read_csv(os.path.join(PANEL, "members.csv"), index_col=0, parse_dates=True)
    return closes, members.astype(bool)


def report(name: str, series: pd.Series) -> dict:
    """Print one strategy's metrics and hand them back."""
    m = metrics(series)
    print(f"{name:<24} ann {m['ann']:>7.2%}  vol {m['vol']:>6.2%}  "
          f"sharpe {m['sharpe']:>5.2f}  maxDD {m['maxdd']:>7.2%}")
    return m


if __name__ == "__main__":
    closes, members = load()
    try:
        from delisting import apply_drag, equal_weight as delisting_equal_weight
    except ImportError:
        from .delisting import apply_drag, equal_weight as delisting_equal_weight

    equal_weight, drag, _ = delisting_equal_weight(closes, members)
    report("equal-weight index", equal_weight)

    momentum = closes.shift(21) / closes.shift(504) - 1
    long_short, _ = simulate(closes, momentum, members)
    report("momentum long-short", apply_drag(long_short, drag))

    noise = pd.DataFrame(
        np.random.default_rng(0).normal(size=closes.shape), index=closes.index, columns=closes.columns)
    random_ls, _ = simulate(closes, noise, members)
    report("random long-short", apply_drag(random_ls, drag))

    forward = closes.shift(-21) / closes - 1
    ic = information_coefficient(momentum, forward, members)
    print(f"IC momentum vs 21d forward:  mean {ic['mean']:+.4f}  median {ic['median']:+.4f}")
