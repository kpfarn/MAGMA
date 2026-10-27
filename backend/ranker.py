"""LambdaRank over the classic factors: the floor every graph feature must beat."""

import numpy as np
import pandas as pd
import lightgbm as lgb

try:  # flat imports when run from inside backend/
    from backtest import load, report, simulate
    from features import beta, reversal, rsi, skip_month_momentum, volatility
except ImportError:  # package import: python -m backend.ranker
    from .backtest import load, report, simulate
    from .features import beta, reversal, rsi, skip_month_momentum, volatility

PARAMS = {
    "objective": "lambdarank",
    "lambdarank_truncation_level": 30,
    "verbosity": -1,
    "seed": 1,
    # keep the ablation reproducible across runs
    "deterministic": True,
    "force_row_wise": True,
    # more threads than this spin-wait on a busy box and are 5x slower
    "num_threads": 2,
}


def build(closes, members, horizon=21):
    """Long-format features and forward-return labels for the ranker."""
    frames = {f"mom_{w}": skip_month_momentum(closes, w, 21) for w in (63, 126, 504)}
    frames.update({
        "rev_5": reversal(closes),
        "vol_63": volatility(closes),
        "rsi_14": rsi(closes),
        "beta_63": beta(closes),
    })
    names = list(frames)
    block = np.stack([frames[n].where(members).values for n in names], axis=2)
    index = pd.MultiIndex.from_product([closes.index, closes.columns], names=["date", "ticker"])
    fwd = (closes.shift(-horizon) / closes - 1).where(members)
    X = pd.DataFrame(block.reshape(-1, len(names)), index=index, columns=names)
    y = pd.Series(fwd.values.reshape(-1), index=index, name="fwd")
    return X, y


def grades(y, buckets=5):
    """Relevance grade per date: the quintile of the forward return."""
    def quintile(s):
        return pd.qcut(s, buckets, labels=False, duplicates="drop") if s.notna().sum() > 20 else s

    return y.groupby(level="date").transform(quintile)


def walk_forward(X, y, every=63, rounds=40, horizon=21, step=10, min_train=5000):
    """Score every date with a model fitted only on strictly earlier data.

    Training rows are purged by `horizon` trading days, so no label window
    reaches into the period being scored. `step` samples training dates, which
    keeps each fit inside a sane compute budget. `min_train` lets smaller
    universes start earlier than the 592-name default.
    """
    dates = X.index.get_level_values("date").unique()
    groups = X.index.get_level_values("date")
    tickers = X.index.get_level_values("ticker").unique()
    grade = grades(y)
    scores = pd.DataFrame(np.nan, index=dates, columns=tickers)
    for cut in range(0, len(dates), every):
        end = min(cut + every, len(dates))
        train = (groups < dates[max(0, cut - horizon)]) & grade.notna()
        train &= groups.isin(dates[::step])
        if train.sum() < min_train:
            continue
        sizes = groups[train].value_counts().sort_index().tolist()
        data = lgb.Dataset(X[train], label=grade[train].astype(int), group=sizes)
        model = lgb.train(PARAMS, data, num_boost_round=rounds)
        if end < len(dates):
            test = (groups >= dates[cut]) & (groups < dates[end])
        else:
            test = groups >= dates[cut]
        predictions = model.predict(X[test])
        scores.iloc[cut:end] = predictions.reshape(end - cut, len(tickers))
        if cut % (every * 10) == 0:
            print(f"  fold {cut // every + 1}/{-(-len(dates) // every)} "
                  f"({dates[cut].date()}) rows={int(train.sum()):,}", flush=True)
    return scores


if __name__ == "__main__":
    closes, members = load()
    X, y = build(closes, members)
    scores = walk_forward(X, y)
    returns, _ = simulate(closes, scores, members)
    report("lambdarank long-short", returns)
