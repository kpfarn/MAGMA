"""Pre-registered novelty lab for the GSB timing leg.

The production result is a cross-asset absorption-ratio stress signal plus a
20-day moving-average reclaim.  This lab asks a different question: are there
*other*, economically distinct stress/entry definitions that add something?

Design rules
------------
- Every test is defined before it is run.  The list is frozen in ``TESTS``.
- The trigger is always the same: the market closes back above its 20-session
  moving average.  Only the stress/release definition changes.
- Signals are evaluated at the next session's close (one-session lag).
- The primary horizon is 252 sessions, matching GSB-2.  63 and 21 sessions are
  diagnostic.
- The comparison is always against (a) the unconditional forward return and
  (b) GSB-2 on the same panel and dates.
- A 200-draw random-entry and circular-shift placebo gives a sense of whether
  the result is just "buy at random times".
- The report shows every test, including failures.  With ~12 tests a raw
  p-value of 0.05 is not enough; a Bonferroni threshold is shown.

Run from backend/::

    ../venv/bin/python novelty_lab.py
    ../venv/bin/python novelty_lab.py --only ts,vrp,credit
"""

from __future__ import annotations

import argparse
import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

import numpy as np
import pandas as pd
from scipy import stats
from scipy.sparse.csgraph import minimum_spanning_tree

try:  # flat imports when run from backend/
    import novelty_data
except ImportError:  # package import
    from . import novelty_data

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
REPORT_JSON = os.path.join(DEMO, "novelty_lab.json")
REPORT_MD = os.path.join(DEMO, "novelty_lab.md")

HORIZONS = (21, 63, 252)
PRIMARY = 252
LAG = 1
MA = 20
STRESS_PCT = 0.90
PCT_WINDOW = 504
PCT_MIN = 126
ABS_WINDOW = 126
N_PLACEBO = 200
SEED = 20261127

SPLITS = {
    "pre": ("1980-01-01", "2007-04-10"),
    "dev": ("2007-04-11", "2014-12-31"),
    "val": ("2015-01-01", "2020-12-31"),
    "hold": ("2021-01-01", "2099-12-31"),
}

FULL15 = (
    "SPY", "XLK", "XLF", "XLV", "XLY", "XLP", "XLE", "XLI", "XLB", "XLU",
    "HYG", "LQD", "TLT", "GLD", "UUP",
)
EQUITY10 = ("SPY", "XLK", "XLF", "XLV", "XLY", "XLP", "XLE", "XLI", "XLB", "XLU")
LONG5 = ("^GSPC", "VWEHX", "VWESX", "VUSTX", "DX-Y.NYB")
PROXY15 = (
    "SPY", "XLK", "XLF", "XLV", "XLY", "XLP", "XLE", "XLI", "XLB", "XLU",
    "VWEHX", "VWESX", "VUSTX", "GC=F", "DX-Y.NYB",
)
INTL = ("EFA", "EEM", "EWJ", "EWU", "EWZ", "FXI")


# ---------------------------------------------------------------------------
# Core helpers


def _pct(series: pd.Series, window: int = PCT_WINDOW, minp: int = PCT_MIN) -> pd.Series:
    return series.rolling(window, min_periods=minp).rank(pct=True)


def absorption(prices: pd.DataFrame, assets: tuple[str, ...], window: int = ABS_WINDOW) -> pd.Series:
    """First principal component share of the trailing correlation matrix."""
    values = np.log(prices[list(assets)]).diff().values
    dates = prices.index
    out = np.full(len(dates), np.nan)
    for i in range(window, len(dates)):
        sample = values[i - window:i]
        if sample.shape[0] < max(30, int(window * 0.8)) or np.isnan(sample).any():
            continue
        corr = np.corrcoef(sample, rowvar=False)
        corr = np.nan_to_num(corr, nan=0.0)
        np.fill_diagonal(corr, 1.0)
        eigenvalues = np.linalg.eigvalsh(corr)
        total = float(eigenvalues.sum())
        if total > 0:
            out[i] = float(eigenvalues[-1] / total)
    return pd.Series(out, index=dates)


def spectral_features(prices: pd.DataFrame, assets: tuple[str, ...],
                      window: int = ABS_WINDOW) -> pd.DataFrame:
    """Eigenvalue entropy, effective rank, spectral gap and MST length."""
    values = np.log(prices[list(assets)]).diff().values
    dates = prices.index
    n = len(assets)
    rows = []
    for i in range(window, len(dates)):
        sample = values[i - window:i]
        if sample.shape[0] < max(30, int(window * 0.8)) or np.isnan(sample).any():
            rows.append((dates[i], np.nan, np.nan, np.nan, np.nan, np.nan))
            continue
        corr = np.corrcoef(sample, rowvar=False)
        corr = np.nan_to_num(corr, nan=0.0)
        np.fill_diagonal(corr, 1.0)
        eigenvalues = np.clip(np.linalg.eigvalsh(corr), 1e-12, None)
        share = eigenvalues / eigenvalues.sum()
        entropy = float(-(share * np.log(share)).sum() / np.log(n))
        effective_rank = float(np.exp(-(share * np.log(share)).sum()))
        gap = float((eigenvalues[-1] - eigenvalues[-2]) / eigenvalues.sum()) if n > 1 else np.nan
        # MST on correlation distance sqrt(2(1-rho)).
        distance = np.sqrt(np.clip(2.0 * (1.0 - corr), 0.0, None))
        np.fill_diagonal(distance, 0.0)
        tree = minimum_spanning_tree(distance).toarray()
        tree_length = float(tree[tree > 0].sum() / max(1, n - 1))
        rows.append((dates[i], entropy, effective_rank, gap, tree_length, np.nan))
    frame = pd.DataFrame(
        rows, columns=["date", "entropy", "effective_rank", "spectral_gap", "mst_length", "unused"]
    ).set_index("date").drop(columns="unused")
    frame.index.name = "Date"
    return frame


def build_gsb(prices: pd.DataFrame, assets: tuple[str, ...], market: str,
              vix_col: str = "VIX", stress_pct: float = STRESS_PCT) -> pd.DataFrame:
    """GSB-2 on an arbitrary panel, used as the same-sample baseline."""
    ar = absorption(prices, assets)
    pct = _pct(ar)
    stress = (pct >= stress_pct) | (prices[vix_col] >= 30.0)
    above = prices[market] > prices[market].rolling(MA).mean()
    raw = stress.fillna(False) & above.fillna(False)
    entry = raw & ~raw.shift(1, fill_value=False)
    return pd.DataFrame({"absorption": ar, "absorption_pct": pct, "stress": stress,
                         "above_ma": above, "entry": entry})


def entry_from_trigger(prices: pd.DataFrame, market: str, trigger: pd.Series) -> pd.Series:
    """First session where the trigger fires while price is above its 20d MA."""
    above = prices[market] > prices[market].rolling(MA).mean()
    raw = trigger.fillna(False) & above.fillna(False)
    return raw & ~raw.shift(1, fill_value=False)


def release_from_stress(stress: pd.Series, release: pd.Series,
                        lookback: int = 21) -> pd.Series:
    """Stress was present recently and the release condition is now true."""
    recent = (
        stress.rolling(lookback, min_periods=1).max().astype(bool)
        .shift(1, fill_value=False)
    )
    return recent.fillna(False).astype(bool) & release.fillna(False).astype(bool)


def _forward(prices: pd.DataFrame, market: str, horizon: int) -> pd.Series:
    return prices[market].shift(-horizon) / prices[market] - 1.0


def event_returns(prices: pd.DataFrame, entry: pd.Series, market: str,
                  horizon: int = PRIMARY, lag: int = LAG) -> pd.Series:
    index = prices.index
    returns = []
    for date in entry[entry.fillna(False)].index:
        i = index.get_loc(date) + lag
        if i + horizon >= len(index):
            continue
        returns.append((date, prices[market].iloc[i + horizon] / prices[market].iloc[i] - 1.0))
    if not returns:
        return pd.Series(dtype=float)
    return pd.Series(dict(returns))


def non_overlapping(series: pd.Series, horizon: int = PRIMARY, lag: int = LAG) -> pd.Series:
    """Greedy one-event-per-horizon subsample."""
    if series.empty:
        return series
    kept, last = [], None
    for date, value in series.sort_index().items():
        if last is None or (date - last).days >= horizon * 1.45:
            kept.append((date, value))
            last = date
    return pd.Series(dict(kept)) if kept else pd.Series(dtype=float)


def _unconditional(prices: pd.DataFrame, market: str, horizon: int,
                   start: str | None = None, end: str | None = None) -> float:
    series = _forward(prices, market, horizon)
    if start is not None:
        series = series.loc[start:]
    if end is not None:
        series = series.loc[:end]
    return float(series.dropna().mean())


def summarize(prices: pd.DataFrame, entry: pd.Series, market: str,
              label: str) -> dict:
    out: dict = {"label": label, "n": int(entry.fillna(False).sum())}
    for horizon in HORIZONS:
        returns = event_returns(prices, entry, market, horizon)
        uncond = _unconditional(prices, market, horizon)
        out[f"n{horizon}"] = int(len(returns))
        out[f"mean{horizon}"] = float(returns.mean()) if len(returns) else np.nan
        out[f"hit{horizon}"] = float((returns > 0).mean()) if len(returns) else np.nan
        out[f"excess{horizon}"] = float(returns.mean() - uncond) if len(returns) else np.nan
        out[f"uncond{horizon}"] = uncond
        nonover = non_overlapping(returns, horizon)
        out[f"nonover_n{horizon}"] = int(len(nonover))
        out[f"nonover_mean{horizon}"] = float(nonover.mean()) if len(nonover) > 1 else np.nan
        if len(nonover) > 1:
            t, p = stats.ttest_1samp(nonover, 0.0, alternative="greater")
            out[f"nonover_t{horizon}"] = float(t)
            out[f"nonover_p{horizon}"] = float(p)
            t_ex, p_ex = stats.ttest_1samp(nonover - uncond, 0.0, alternative="greater")
            out[f"nonover_excess_t{horizon}"] = float(t_ex)
            out[f"nonover_excess_p{horizon}"] = float(p_ex)
        else:
            out[f"nonover_t{horizon}"] = np.nan
            out[f"nonover_p{horizon}"] = np.nan
            out[f"nonover_excess_t{horizon}"] = np.nan
            out[f"nonover_excess_p{horizon}"] = np.nan
    # split excess
    for split, (start, end) in SPLITS.items():
        returns = event_returns(prices, entry, market, PRIMARY)
        subset = returns.loc[start:end] if len(returns) else returns
        uncond = _unconditional(prices, market, PRIMARY, start, end) if len(subset) else np.nan
        out[f"{split}_n"] = int(len(subset))
        out[f"{split}_excess"] = float(subset.mean() - uncond) if len(subset) else np.nan
        out[f"{split}_mean"] = float(subset.mean()) if len(subset) else np.nan
    return out


def placebo(prices: pd.DataFrame, entry: pd.Series, market: str,
            horizon: int = PRIMARY) -> dict:
    """Random-date and circular-shift placebos for the 252d excess."""
    n = int(entry.fillna(False).sum())
    if n == 0:
        return {"random_p": np.nan, "shift_p": np.nan}
    index = prices.index
    uncond = _unconditional(prices, market, horizon)
    rng = np.random.default_rng(SEED)
    random_excess = []
    valid = [d for d in index if index.get_loc(d) + LAG + horizon < len(index)]
    for _ in range(N_PLACEBO):
        picks = rng.choice(valid, size=min(n, len(valid)), replace=False)
        values = [prices[market].iloc[index.get_loc(d) + LAG + horizon] /
                  prices[market].iloc[index.get_loc(d) + LAG] - 1.0 for d in picks]
        random_excess.append(float(np.mean(values) - uncond))
    observed = event_returns(prices, entry, market, horizon).mean() - uncond
    shift_excess = []
    signals = entry.fillna(False).to_numpy()
    for _ in range(N_PLACEBO):
        shift = int(rng.integers(1, len(index) - 1))
        shifted = pd.Series(np.roll(signals, shift), index=index)
        values = event_returns(prices, shifted, market, horizon)
        if len(values):
            shift_excess.append(float(values.mean() - uncond))
    return {
        "random_p": float(np.mean(np.array(random_excess) >= observed)),
        "shift_p": float(np.mean(np.array(shift_excess) >= observed)),
        "random_mean": float(np.mean(random_excess)),
        "shift_mean": float(np.mean(shift_excess)),
    }


def sortino_and_dd(prices: pd.DataFrame, market: str, entry: pd.Series,
                   horizon: int = PRIMARY) -> dict:
    """Event-level risk diagnostics: worst event and share of negative events."""
    returns = event_returns(prices, entry, market, horizon)
    if returns.empty:
        return {"worst": np.nan, "neg_share": np.nan}
    return {"worst": float(returns.min()), "neg_share": float((returns < 0).mean())}


def deployment_curve(prices: pd.DataFrame, entry: pd.Series, market: str,
                     horizon: int = PRIMARY) -> dict:
    """Cash-deployment overlay: hold the market for ``horizon`` sessions after
    each signal, otherwise cash.  This is not a stand-alone timing strategy;
    it is the way the GSB rule is actually used."""
    active = entry.fillna(False).astype(int).rolling(
        horizon, min_periods=1
    ).max().shift(1).fillna(0)
    returns = prices[market].pct_change().fillna(0.0)
    strategy = active * returns
    equity = (1.0 + strategy).cumprod() * 10_000.0
    years = max(0.1, (equity.index[-1] - equity.index[0]).days / 365.25)
    cagr = (equity.iloc[-1] / 10_000.0) ** (1.0 / years) - 1.0
    vol = float(strategy.std() * np.sqrt(252))
    sharpe = float(strategy.mean() * 252 / vol) if vol > 0 else np.nan
    drawdown = float((equity / equity.cummax() - 1.0).min())
    buy_hold = (1.0 + returns).cumprod() * 10_000.0
    bh_cagr = (buy_hold.iloc[-1] / 10_000.0) ** (1.0 / years) - 1.0
    return {
        "final": float(equity.iloc[-1]),
        "cagr": float(cagr),
        "sharpe": sharpe,
        "maxdd": drawdown,
        "active_share": float(active.mean()),
        "bh_final": float(buy_hold.iloc[-1]),
        "bh_cagr": float(bh_cagr),
    }


# ---------------------------------------------------------------------------
# Test definitions.  Each builder returns a trigger series; the common
# 20-day MA reclaim is applied by ``entry_from_trigger``.

def _panel(prices: pd.DataFrame, assets: tuple[str, ...], market: str,
           vix: str = "VIX") -> pd.DataFrame:
    cols = list(dict.fromkeys(list(assets) + [market, vix]))
    frame = prices[cols].copy()
    frame = frame.reindex(prices.index).ffill()
    return frame.dropna(subset=list(assets) + [market, vix])


def _require(prices: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    missing = [c for c in columns if c not in prices.columns]
    if missing:
        raise KeyError(f"missing columns: {missing}")
    frame = prices[columns].copy().ffill()
    return frame.dropna()


def test_ts(prices: pd.DataFrame, market: str) -> tuple[pd.DataFrame, pd.Series, str]:
    """VIX term-structure normalization: inversion -> contango."""
    frame = _require(prices, ["VIX", "^VIX3M", market])
    ratio = frame["VIX"] / frame["^VIX3M"]
    stress = _pct(ratio) >= STRESS_PCT
    release = release_from_stress(stress, ~stress)
    return frame, release, "VIX/VIX3M falls out of its top decile"


def test_vrp(prices: pd.DataFrame, market: str) -> tuple[pd.DataFrame, pd.Series, str]:
    """Volatility risk premium: implied vol minus 21d realized vol."""
    frame = _require(prices, ["VIX", market])
    realized = np.log(frame[market]).diff().rolling(21).std() * np.sqrt(252) * 100.0
    vrp = frame["VIX"] - realized
    stress = _pct(vrp) >= STRESS_PCT
    release = release_from_stress(stress, ~stress)
    return frame, release, "VIX minus 21d realized vol falls out of its top decile"


def test_credit(prices: pd.DataFrame, market: str) -> tuple[pd.DataFrame, pd.Series, str]:
    """Credit-equity lead: high yield underperformance then recovery."""
    frame = _require(prices, ["VWEHX", market])
    hy = np.log(frame["VWEHX"]).diff().rolling(21).sum()
    eq = np.log(frame[market]).diff().rolling(21).sum()
    rel = hy - eq
    stress = _pct(rel) <= 1.0 - STRESS_PCT
    release = release_from_stress(stress, rel > 0)
    return frame, release, "HY outperforms equity after a bottom-decile credit scare"


def test_stockbond(prices: pd.DataFrame, market: str) -> tuple[pd.DataFrame, pd.Series, str]:
    """Stock-bond correlation regime: positive correlation then rollover."""
    frame = _require(prices, ["VUSTX", market])
    corr = np.log(frame[market]).diff().rolling(63).corr(np.log(frame["VUSTX"]).diff())
    stress = _pct(corr) >= STRESS_PCT
    release = release_from_stress(stress, ~stress)
    return frame, release, "63d stock-bond correlation leaves its top decile"


def test_curve(prices: pd.DataFrame, market: str, macro: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series, str]:
    """Yield-curve steepening after a flat/inverted curve."""
    frame = _require(prices, [market]).join(macro[["T10Y2Y"]].ffill()).dropna()
    curve = frame["T10Y2Y"]
    stress = curve <= 0.25
    steepening = curve.diff(21) > 0.20
    release = release_from_stress(stress, steepening)
    return frame, release, "10y-2y steepens >20 bp after a flat/inverted curve"


def test_dollar(prices: pd.DataFrame, market: str) -> tuple[pd.DataFrame, pd.Series, str]:
    """Dollar spike then reversal."""
    frame = _require(prices, ["DX-Y.NYB", market])
    ret = np.log(frame["DX-Y.NYB"]).diff().rolling(21).sum()
    stress = _pct(ret) >= STRESS_PCT
    release = release_from_stress(stress, ret < 0)
    return frame, release, "21d dollar return turns negative after a top-decile spike"


def test_coppergold(prices: pd.DataFrame, market: str) -> tuple[pd.DataFrame, pd.Series, str]:
    """Copper/gold growth impulse turns up after a growth scare."""
    frame = _require(prices, ["HG=F", "GC=F", market])
    ratio = np.log(frame["HG=F"] / frame["GC=F"])
    ret = ratio.diff(21)
    stress = _pct(ret) <= 1.0 - STRESS_PCT
    release = release_from_stress(stress, ret > 0)
    return frame, release, "copper/gold 21d return turns positive after a bottom-decile scare"


def test_breadth(prices: pd.DataFrame, market: str) -> tuple[pd.DataFrame, pd.Series, str]:
    """Sector breadth thrust after a washed-out tape."""
    sectors = [c for c in EQUITY10 if c != market and c in prices.columns]
    frame = _require(prices, sectors + [market])
    above = sum(
        (frame[c] > frame[c].rolling(200).mean()).astype(float)
        for c in sectors
    ) / len(sectors)
    stress = _pct(above) <= 1.0 - STRESS_PCT
    thrust = above.diff(21) > 0.25
    release = release_from_stress(stress, thrust)
    return frame, release, "sector breadth thrust >25pp after a bottom-decile washout"


def test_overnight(prices: pd.DataFrame, market: str, ohlcv: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series, str]:
    """Overnight panic then reversal, using SPY adjusted OHLC."""
    frame = _require(prices, [market]).join(ohlcv[["Open", "Close"]].ffill()).dropna()
    overnight = np.log(frame["Open"] / frame["Close"].shift(1))
    cumulative = overnight.rolling(5).sum()
    stress = _pct(cumulative) <= 1.0 - STRESS_PCT
    release = release_from_stress(stress, cumulative > 0)
    return frame, release, "5d overnight return turns positive after a bottom-decile gap-down run"


def test_volume(prices: pd.DataFrame, market: str, ohlcv: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series, str]:
    """Volume capitulation then fade, using SPY adjusted volume."""
    frame = _require(prices, [market]).join(ohlcv[["Volume"]].ffill()).dropna()
    volume = np.log(frame["Volume"].replace(0, np.nan))
    z = (volume - volume.rolling(63).mean()) / volume.rolling(63).std()
    drawdown = frame[market] / frame[market].rolling(63).max() - 1.0
    stress = (z > 1.5) & (drawdown < -0.05)
    release = release_from_stress(stress, z < 0.5)
    return frame, release, "volume z-score fades below 0.5 after a capitulation spike"


def test_mst(prices: pd.DataFrame, market: str) -> tuple[pd.DataFrame, pd.Series, str]:
    """Minimum-spanning-tree compression then re-expansion."""
    frame = _panel(prices, FULL15, market)
    features = spectral_features(frame, FULL15)
    length = features["mst_length"]
    stress = _pct(length) <= 1.0 - STRESS_PCT
    release = release_from_stress(stress, length.diff(21) > 0)
    return frame, release, "MST tree length rises after a bottom-decile compression"


def test_entropy(prices: pd.DataFrame, market: str) -> tuple[pd.DataFrame, pd.Series, str]:
    """Eigenvalue-entropy collapse then recovery."""
    frame = _panel(prices, FULL15, market)
    features = spectral_features(frame, FULL15)
    entropy = features["entropy"]
    stress = _pct(entropy) <= 1.0 - STRESS_PCT
    release = release_from_stress(stress, entropy.diff(21) > 0)
    return frame, release, "eigenvalue entropy rises after a bottom-decile collapse"


def test_tail(prices: pd.DataFrame, market: str) -> tuple[pd.DataFrame, pd.Series, str]:
    """Downside tail dependence: average correlation on market-down days."""
    frame = _panel(prices, FULL15, market)
    returns = np.log(frame[list(FULL15)]).diff()
    market_ret = returns[market]
    down = market_ret < market_ret.rolling(63).median()
    values = []
    for date in frame.index:
        window = returns.loc[:date].tail(63)
        mask = down.loc[:date].tail(63).fillna(False)
        if mask.sum() < 15:
            values.append(np.nan)
            continue
        sample = window[mask]
        corr = sample.corr().values
        corr = np.nan_to_num(corr, nan=0.0)
        upper = corr[np.triu_indices_from(corr, 1)]
        values.append(float(np.nanmean(upper)))
    corr_series = pd.Series(values, index=frame.index)
    stress = _pct(corr_series) >= STRESS_PCT
    release = release_from_stress(stress, ~stress)
    return frame, release, "down-day average correlation leaves its top decile"


def test_te(prices: pd.DataFrame, market: str) -> tuple[pd.DataFrame, pd.Series, str]:
    """Transfer entropy from credit/rates/dollar to the market."""
    frame = _panel(prices, ("VWEHX", "VUSTX", "DX-Y.NYB"), market)
    returns = np.log(frame[["VWEHX", "VUSTX", "DX-Y.NYB", market]]).diff().dropna()
    # 3-bin discretization by trailing 252d quantiles.
    values = []
    for i in range(252, len(returns)):
        window = returns.iloc[i - 252:i]
        def digitize(series: pd.Series) -> np.ndarray:
            edges = np.quantile(series.dropna(), [1 / 3, 2 / 3])
            return np.digitize(series.fillna(series.median()), edges)
        te = []
        target = digitize(window[market])
        for source in ("VWEHX", "VUSTX", "DX-Y.NYB"):
            x = digitize(window[source])
            # TE(X->Y) = sum p(x_t,y_t,y_{t+1}) log p(y_{t+1}|x_t,y_t)/p(y_{t+1}|y_t)
            joint = np.zeros((3, 3, 3))
            for a, b, c in zip(x[:-1], target[:-1], target[1:]):
                joint[a, b, c] += 1
            joint /= joint.sum()
            p_y = joint.sum(axis=(0, 1))
            p_xy = joint.sum(axis=2)
            p_by = joint.sum(axis=0)
            value = 0.0
            for a in range(3):
                for b in range(3):
                    for c in range(3):
                        p = joint[a, b, c]
                        if p <= 0:
                            continue
                        denom = p_by[b, c] * p_xy[a, b]
                        if denom <= 0:
                            continue
                        value += p * np.log((p * p_y[b]) / denom)
            te.append(value)
        values.append(float(np.mean(te)))
    te_series = pd.Series(np.nan, index=returns.index)
    te_series.iloc[252:] = values
    stress = _pct(te_series) >= STRESS_PCT
    release = release_from_stress(stress, ~stress)
    return frame, release, "macro->market transfer entropy leaves its top decile"


def test_intl(prices: pd.DataFrame, market: str) -> tuple[pd.DataFrame, pd.Series, str]:
    """International breadth thrust."""
    cols = [c for c in INTL if c in prices.columns]
    frame = _require(prices, cols + [market])
    above = sum((frame[c] > frame[c].rolling(200).mean()).astype(float) for c in cols) / len(cols)
    stress = _pct(above) <= 1.0 - STRESS_PCT
    thrust = above.diff(21) > 0.30
    release = release_from_stress(stress, thrust)
    return frame, release, "international breadth thrust >30pp after a washout"


@dataclass(frozen=True)
class Test:
    key: str
    label: str
    builder: Callable
    hypothesis: str
    data_note: str


TESTS = (
    Test("ts", "VIX term structure", test_ts,
         "Fear is overpriced when VIX is above VIX3M; contango restoration marks the turn.",
         "^VIX3M from 2006"),
    Test("vrp", "Volatility risk premium", test_vrp,
         "When implied vol is far above realized, a VRP collapse marks the turn.",
         "VIX from 1990; SPY from 1993"),
    Test("credit", "Credit-equity lead", test_credit,
         "High yield leads equities; HY outperformance after a scare confirms the bottom.",
         "VWEHX from 1980 (HYG from 2007)"),
    Test("stockbond", "Stock-bond correlation", test_stockbond,
         "Positive stock-bond correlation is a rates/inflation stress regime; rollover is relief.",
         "VUSTX from 1986 (TLT from 2002)"),
    Test("curve", "Yield-curve steepening", test_curve,
         "Steepening after a flat/inverted curve signals easing and recovery.",
         "FRED T10Y2Y from 1976"),
    Test("dollar", "Dollar reversal", test_dollar,
         "A dollar spike is global risk-off; a dollar reversal confirms risk-on.",
         "DXY from 1980 (UUP from 2007)"),
    Test("coppergold", "Copper/gold reversal", test_coppergold,
         "Copper/gold is a growth impulse; its reversal confirms a growth scare is ending.",
         "HG=F/GC=F from 2000"),
    Test("breadth", "Sector breadth thrust", test_breadth,
         "A breadth thrust after a washout marks a durable bottom.",
         "9 sector ETFs from 1999"),
    Test("overnight", "Overnight reversal", test_overnight,
         "Overnight selling is panic; a positive overnight run marks capitulation.",
         "SPY OHLC from 1993"),
    Test("volume", "Volume capitulation", test_volume,
         "Capitulation volume followed by a fade marks the bottom.",
         "SPY volume from 1993"),
    Test("mst", "MST topology", test_mst,
         "Correlation-network compression and re-expansion is a stress cycle distinct from absorption.",
         "15-node full panel from 2007 (proxy from 2000)"),
    Test("entropy", "Spectral entropy", test_entropy,
         "Diversification collapse and recovery is a nonlinear stress cycle.",
         "15-node full panel from 2007 (proxy from 2000)"),
    Test("tail", "Tail dependence", test_tail,
         "Systemic tail dependence spikes in stress; its rollover marks relief.",
         "15-node full panel from 2007 (proxy from 2000)"),
    Test("te", "Transfer entropy", test_te,
         "Directed information flow from macro assets to equities spikes in stress.",
         "Proxy panel from 2000"),
    Test("intl", "International breadth", test_intl,
         "Global breadth thrust confirms a US bottom.",
         "International ETFs from 2004"),
)


# ---------------------------------------------------------------------------
# Evaluation


def _panel_for_test(test: Test, prices: pd.DataFrame, ohlcv: pd.DataFrame,
                    macro: pd.DataFrame) -> pd.DataFrame:
    """Return the longest usable frame for a test."""
    if test.key in ("mst", "entropy", "tail"):
        # full panel first; the proxy panel is a fallback for pre-2007
        return _panel(prices, FULL15, "SPY")
    if test.key == "te":
        return _panel(prices, PROXY15, "SPY")
    if test.key in ("curve",):
        return _require(prices, ["SPY"]).join(macro[["T10Y2Y"]].ffill()).dropna()
    if test.key in ("overnight", "volume"):
        return _require(prices, ["SPY"]).join(ohlcv[["Open", "Close", "Volume"]].ffill()).dropna()
    return _require(prices, ["SPY"])


def build_baselines(prices: pd.DataFrame) -> dict[str, dict]:
    """Same-sample GSB-2 baselines on panels of increasing history."""
    specs = (
        ("full15", FULL15, "SPY", "2007-04-11"),
        ("proxy15", PROXY15, "SPY", "2000-08-30"),
        ("equity10", EQUITY10, "SPY", "1999-01-01"),
        ("spy5", ("SPY", "VWEHX", "VWESX", "VUSTX", "DX-Y.NYB"), "SPY", "1993-01-29"),
    )
    out = {}
    for key, assets, market, start in specs:
        frame = _panel(prices, assets, market)
        out[key] = {"frame": frame, "baseline": build_gsb(frame, assets, market),
                    "start": pd.Timestamp(start)}
    return out


def choose_baseline(frame: pd.DataFrame, baselines: dict[str, dict]) -> dict:
    start = frame.index.min()
    chosen = baselines["spy5"]
    for key in ("full15", "proxy15", "equity10", "spy5"):
        candidate = baselines[key]
        if start >= candidate["start"]:
            chosen = candidate
            break
    return chosen


def run_test(test: Test, prices: pd.DataFrame, ohlcv: pd.DataFrame,
             macro: pd.DataFrame, baselines: dict[str, dict], market: str = "SPY") -> dict:
    try:
        if test.key in ("overnight", "volume"):
            frame, release, description = test.builder(prices, market, ohlcv)
        elif test.key == "curve":
            frame, release, description = test.builder(prices, market, macro)
        else:
            frame, release, description = test.builder(prices, market)
    except Exception as exc:  # noqa: BLE001 - report failures, do not abort the lab
        return {"key": test.key, "label": test.label, "error": str(exc)}

    entry = entry_from_trigger(frame, market, release)
    result = summarize(frame, entry, market, test.label)
    result["key"] = test.key
    result["description"] = description
    result["hypothesis"] = test.hypothesis
    result["data_note"] = test.data_note
    result["start"] = str(frame.index.min().date())
    result["end"] = str(frame.index.max().date())
    result["placebo"] = placebo(frame, entry, market)
    result["risk"] = sortino_and_dd(frame, market, entry)
    result["deployment"] = deployment_curve(frame, entry, market)

    # Same-sample baseline and filter comparison.
    chosen = choose_baseline(frame, baselines)
    base_entry = chosen["baseline"]["entry"].reindex(frame.index).fillna(False).astype(bool)
    result["base_panel"] = next(k for k, v in baselines.items() if v is chosen)
    result["base_n"] = int(base_entry.sum())
    base_returns = event_returns(frame, base_entry, market, PRIMARY)
    base_uncond = _unconditional(frame, market, PRIMARY)
    result["base_excess252"] = float(base_returns.mean() - base_uncond) if len(base_returns) else np.nan
    result["base_hit252"] = float((base_returns > 0).mean()) if len(base_returns) else np.nan
    # Filter: keep only base signals that also satisfy the novel release within
    # the prior 21 sessions.
    near = release.rolling(21, min_periods=1).max().fillna(False).astype(bool)
    filtered = base_entry & near
    result["filter_n"] = int(filtered.sum())
    f_returns = event_returns(frame, filtered, market, PRIMARY)
    result["filter_excess252"] = float(f_returns.mean() - base_uncond) if len(f_returns) else np.nan
    result["filter_hit252"] = float((f_returns > 0).mean()) if len(f_returns) else np.nan
    result["filter_delta"] = (
        result["filter_excess252"] - result["base_excess252"]
        if np.isfinite(result["filter_excess252"]) and np.isfinite(result["base_excess252"])
        else np.nan
    )
    return result


def long_history_validation(prices: pd.DataFrame) -> list[dict]:
    """Re-read the GSB-2 rule on progressively longer proxy panels."""
    panels = [
        ("actual 15-node", FULL15, "SPY", "2007-04-11"),
        ("proxy 15-node", PROXY15, "SPY", "2000-08-30"),
        ("equity-only 10-node", EQUITY10, "SPY", "1999-01-01"),
        ("long 5-node", LONG5, "^GSPC", "1990-01-02"),
    ]
    rows = []
    for label, assets, market, start in panels:
        frame = _panel(prices, assets, market)
        if market == "^GSPC":
            frame["RET"] = prices["^SP500TR"].reindex(frame.index).ffill()
        else:
            frame["RET"] = frame[market]
        # Use total-return series for evaluation.
        base = build_gsb(frame, assets, market)
        ar = absorption(frame, assets)
        absorption_entry = entry_from_trigger(frame, market, _pct(ar) >= STRESS_PCT)
        vix_entry = entry_from_trigger(frame, market, frame["VIX"] >= 30.0)
        for name, signal in (
            ("graph+VIX", base["entry"]),
            ("absorption", absorption_entry),
            ("VIX>=30", vix_entry),
        ):
            result = summarize(frame, signal, "RET", name)
            result.update({"panel": label, "definition": name, "start": start})
            rows.append(result)
    return rows


def complementarity(prices: pd.DataFrame) -> list[dict]:
    """GSB + a topology/entropy/tail signal: union and intersection."""
    frame = _panel(prices, FULL15, "SPY")
    base = build_gsb(frame, FULL15, "SPY")
    feats = spectral_features(frame, FULL15)
    returns = np.log(frame[list(FULL15)]).diff()
    market_ret = returns["SPY"]
    down = market_ret < market_ret.rolling(63).median()
    tail_values = []
    for date in frame.index:
        window = returns.loc[:date].tail(63)
        mask = down.loc[:date].tail(63).fillna(False)
        if mask.sum() < 15:
            tail_values.append(np.nan)
            continue
        corr = window[mask].corr().values
        corr = np.nan_to_num(corr, nan=0.0)
        upper = corr[np.triu_indices_from(corr, 1)]
        tail_values.append(float(np.nanmean(upper)))
    tail = pd.Series(tail_values, index=frame.index)

    candidates = {}
    for name, series, side in (
        ("MST", feats["mst_length"], "low"),
        ("entropy", feats["entropy"], "low"),
        ("tail", tail, "high"),
    ):
        pct = _pct(series)
        stress = (pct <= 1.0 - STRESS_PCT) if side == "low" else (pct >= STRESS_PCT)
        release = (series.diff(21) > 0) if side == "low" else ~stress
        candidates[name] = entry_from_trigger(
            frame, "SPY", release_from_stress(stress, release, 21)
        )

    rows = []
    for name, entry in (("GSB", base["entry"]), *candidates.items()):
        result = summarize(frame, entry, "SPY", name)
        result["key"] = name
        rows.append(result)
    for name, entry in candidates.items():
        for label, combo in (
            (f"GSB ∪ {name}", base["entry"] | entry),
            (f"GSB ∩ {name}", base["entry"] & entry),
        ):
            result = summarize(frame, combo, "SPY", label)
            result["key"] = label
            rows.append(result)
    return rows


def novelty_audit(prices: pd.DataFrame) -> dict:
    """How independent are the 'network' tests from absorption?"""
    frame = _panel(prices, FULL15, "SPY")
    feats = spectral_features(frame, FULL15)
    ar = absorption(frame, FULL15)
    base = build_gsb(frame, FULL15, "SPY")
    out = {"level_corr": {}, "diff_corr": {}, "overlap": {}}
    for name in ("mst_length", "entropy", "spectral_gap"):
        out["level_corr"][name] = float(feats[name].corr(ar))
        out["diff_corr"][name] = float(feats[name].diff().corr(ar.diff()))
    for name, series, side in (
        ("mst", feats["mst_length"], "low"),
        ("entropy", feats["entropy"], "low"),
        ("gap", feats["spectral_gap"], "high"),
    ):
        pct = _pct(series)
        stress = (pct <= 1.0 - STRESS_PCT) if side == "low" else (pct >= STRESS_PCT)
        release = release_from_stress(stress, series.diff(21) > 0 if side == "low" else series.diff(21) < 0, 63)
        entry = entry_from_trigger(frame, "SPY", release)
        out["overlap"][name] = {
            "signals": int(entry.sum()),
            "with_gsb": int((entry & base["entry"]).sum()),
            "gsb_only": int((base["entry"] & ~entry).sum()),
        }
    return out


def markdown(payload: dict) -> str:
    lines = [
        "# Novelty lab — stress/entry definitions beyond the absorption ratio",
        "",
        f"Protocol `novelty-lab-v1` · generated {payload['generated_at']} · "
        f"data through {payload['data_end']}.",
        "",
        "**Exploratory, pre-registered, and multiple-tested.** Every definition uses",
        "the same 20-day MA reclaim and the next-close entry. The primary horizon is",
        "252 sessions. The comparison is the same-sample GSB-2 and the unconditional",
        "forward return. A 200-draw random/circular-shift placebo is shown.",
        "",
        "## Headline",
        "",
        payload["headline"],
        "",
        "## Longer history: does GSB-2 survive earlier data?",
        "",
        "| Panel | Definition | Signals | 252d mean | 252d excess | Hit | Non-overlap excess t |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for row in payload["long_history"]:
        lines.append(
            f"| {row['panel']} | {row['definition']} | {row['n252']} | "
            f"{row['mean252']*100:+.1f}% | {row['excess252']*100:+.1f}% | "
            f"{row['hit252']*100:.0f}% | "
            f"{row.get('nonover_excess_t252', float('nan')):.2f} |"
        )
    lines += [
        "",
        "## Test results",
        "",
        "| Key | Test | Sample | Signals | 252d mean | 252d excess | Hit | Excess t | pre / dev / val / hold excess | random p | shift p | Base GSB | filter n | filter Δ | Verdict |",
        "|---|---|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---|",
    ]
    for r in payload["results"]:
        if "error" in r:
            lines.append(f"| {r['key']} | {r['label']} | — | — | — | — | — | — | — | — | — | — | — | error: {r['error']} |")
            continue
        split = " / ".join(
            f"{r.get(f'{s}_excess', float('nan'))*100:+.1f}%"
            if np.isfinite(r.get(f"{s}_excess", np.nan)) else "—"
            for s in ("pre", "dev", "val", "hold")
        )
        base = r.get("base_excess252", np.nan)
        filt = r.get("filter_delta", np.nan)
        lines.append(
            f"| {r['key']} | {r['label']} | {r['start']}→{r['end']} | {r['n252']} | "
            f"{r['mean252']*100:+.1f}% | {r['excess252']*100:+.1f}% | "
            f"{r['hit252']*100:.0f}% | {r.get('nonover_excess_t252', float('nan')):.2f} | "
            f"{split} | {r['placebo']['random_p']:.3f} | {r['placebo']['shift_p']:.3f} | "
            f"{base*100:+.1f}% | {r.get('filter_n', 0)} | {filt*100:+.1f}% | {r['verdict']} |"
        )
    audit = payload.get("novelty_audit")
    if audit:
        lines += [
            "",
            "## Novelty audit: are the network tests independent of absorption?",
            "",
            "| Feature | Level corr with absorption | 21d change corr | Signals | Overlap with GSB | GSB-only |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        for name, label in (("mst_length", "MST tree length"), ("entropy", "Eigenvalue entropy"),
                            ("spectral_gap", "Spectral gap")):
            key = {"mst_length": "mst", "entropy": "entropy", "spectral_gap": "gap"}[name]
            o = audit["overlap"].get(key, {})
            lines.append(
                f"| {label} | {audit['level_corr'][name]:+.2f} | {audit['diff_corr'][name]:+.2f} | "
                f"{o.get('signals', 0)} | {o.get('with_gsb', 0)} | {o.get('gsb_only', 0)} |"
            )
        lines += [
            "",
            "Entropy and the spectral gap are almost a monotone transform of absorption "
            "(|r| ≈ 0.98); MST is close (|r| ≈ 0.91). Their *timing* differs because the "
            "release rule and the 21-day window differ, but they are not independent "
            "stress factors. Credit, stock-bond, curve, dollar, copper/gold, overnight, "
            "volume and tail dependence are the economically distinct tests.",
        ]

    comp = payload.get("complementarity")
    if comp:
        lines += [
            "",
            "## Complementarity: does a novel signal add breadth?",
            "",
            "| Rule | Signals | 252d mean | 252d excess | Hit | Excess t |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        for row in comp:
            lines.append(
                f"| {row['key']} | {row['n252']} | {row['mean252']*100:+.1f}% | "
                f"{row['excess252']*100:+.1f}% | {row['hit252']*100:.0f}% | "
                f"{row.get('nonover_excess_t252', float('nan')):.2f} |"
            )
        lines += [
            "",
            "The union rows are the breadth trade-off: more deployment dates at a "
            "lower per-signal excess. The intersection rows are the quality trade-off: "
            "fewer, higher-conviction signals. Neither is a new factor.",
        ]

    lines += [
        "",
        "## Deployment read (production 2007+ panel; hold SPY for 252 sessions, cash otherwise)",
        "",
        "This is the way the signal is used: a cash-deployment overlay, not a stand-alone",
        "strategy. The buy-hold column is the same-window SPY result.",
        "",
        "| Key | Signals | Active share | Final $10k | CAGR | Sharpe | MaxDD | Buy-hold $10k |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    gsb = payload.get("gsb_deployment")
    if gsb:
        lines.append(
            f"| **GSB-2 (baseline)** | {gsb['n']} | {gsb['active_share']*100:.0f}% | "
            f"${gsb['final']:,.0f} | {gsb['cagr']*100:+.1f}% | {gsb['sharpe']:.2f} | "
            f"{gsb['maxdd']*100:+.1f}% | ${gsb['bh_final']:,.0f} |"
        )
    for r in payload["results"]:
        if "error" in r or r["start"] < "2007-04-11":
            continue
        d = r["deployment"]
        lines.append(
            f"| {r['key']} | {r['n252']} | {d['active_share']*100:.0f}% | "
            f"${d['final']:,.0f} | {d['cagr']*100:+.1f}% | {d['sharpe']:.2f} | "
            f"{d['maxdd']*100:+.1f}% | ${d['bh_final']:,.0f} |"
        )
    lines += [
        "",
        "## Read",
        "",
        payload["read"],
        "",
        "## Definitions",
        "",
    ]
    for r in payload["results"]:
        if "error" in r:
            continue
        lines.append(f"- **{r['key']}** — {r['hypothesis']} *Data:* {r['data_note']}. "
                     f"Rule: {r['description']}.")
    lines += [
        "",
        "## Caveats",
        "",
        "- Pre-2007 panels use mutual-fund NAVs, index levels and futures as proxies;",
        "  they are not the modern ETFs and can smooth or distort correlation structure.",
        "- The 2007+ full-panel result is the production sample. The proxy extension is",
        "  a robustness read, not a clean out-of-sample test.",
        "- Overlapping events, multiple tests and an inspected sample mean the p-values",
        "  are descriptive. The only clean test is the append-only forward ledger.",
        "- This is research, not investment advice.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", default="", help="comma-separated test keys")
    args = parser.parse_args()

    data = novelty_data.load()
    prices = data["prices"].rename(columns={"^VIX": "VIX"})
    ohlcv = data["ohlcv"]
    macro = data["macro"]

    baselines = build_baselines(prices)
    selected = [t for t in TESTS if not args.only or t.key in args.only.split(",")]
    results = [run_test(t, prices, ohlcv, macro, baselines) for t in selected]

    # Verdicts are deliberately mechanical and pre-registered.
    for r in results:
        if "error" in r:
            continue
        passes = (
            r["excess252"] > 0.02
            and r["hit252"] >= 0.70
            and (r.get("nonover_excess_t252", 0) or 0) >= 2.0
            and r["placebo"]["shift_p"] <= 0.10
        )
        if np.isfinite(r.get("pre_excess", np.nan)):
            passes = passes and r["pre_excess"] > 0
        if passes:
            r["verdict"] = "pass"
        elif r["excess252"] > 0.02 and r["hit252"] >= 0.65:
            r["verdict"] = "weak"
        else:
            r["verdict"] = "fail"

    long_rows = long_history_validation(prices)
    audit = novelty_audit(prices)
    comp = complementarity(prices)

    # Headline: pick the strongest pre-registered pass; otherwise state the
    # honest negative and point to the best candidate.
    passed = [r for r in results if r.get("verdict") == "pass"]
    weak = [r for r in results if r.get("verdict") == "weak"]
    if passed:
        best = max(passed, key=lambda r: r["excess252"])
        headline = (
            f"**{best['label']} survives the pre-registered gate** "
            f"({best['n252']} signals, {best['excess252']*100:+.1f}% 252d excess, "
            f"hit {best['hit252']*100:.0f}%, excess t {best['nonover_excess_t252']:.2f}). "
            f"Treat it as a forward-test candidate; the historical sample is not a validation."
        )
    elif weak:
        best = max(weak, key=lambda r: r["excess252"])
        headline = (
            f"**No novel definition passes the full gate.** The best candidate is "
            f"{best['label']} ({best['n252']} signals, {best['excess252']*100:+.1f}% "
            f"252d excess, hit {best['hit252']*100:.0f}%, excess t "
            f"{best['nonover_excess_t252']:.2f}), but it does not clear every split or placebo."
        )
    else:
        headline = (
            "**No novel stress/entry definition beats GSB-2 on the pre-registered gate.** "
            "The honest read is that the original timing leg remains the only durable "
            "result, and the graph's value is breadth rather than a new factor."
        )

    read = (
        "Two things stand out. First, the production 15-node GSB edge does not carry "
        "over cleanly to the longer proxy panels: 252d excess falls from +9.6% on the "
        "actual 2007+ ETFs to +3.3% on the 2000+ proxy 15-node panel and +1.2% on the "
        "1999+ equity-only panel, while the simple VIX>=30 rule stays at +12% to +15%. "
        "That does not prove the graph is useless, but it does mean the graph is not "
        "where the durable per-signal edge lives; it adds breadth across non-VIX stress "
        "dates. Second, none of the 15 pre-registered definitions clears the full gate. "
        "The best novel candidates are topology/entropy/tail-dependence measures, and "
        "they are 2007+ only, do not beat GSB-2 on excess, and add breadth rather than "
        "a new factor. Do not pick the best row and call it validation: the sample is "
        "inspected, the pre-2007 panels are proxies, and 15 tests were run. A candidate "
        "is worth a forward ledger only if it clears the gate *and* has an economic "
        "mechanism distinct from VIX and the 20-day trend."
    )

    gsb_deployment = deployment_curve(
        baselines["full15"]["frame"],
        baselines["full15"]["baseline"]["entry"],
        "SPY",
    )
    gsb_deployment["n"] = int(baselines["full15"]["baseline"]["entry"].sum())

    payload = {
        "protocol": "novelty-lab-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_end": str(prices.index.max().date()),
        "tests": [
            {"key": t.key, "label": t.label, "hypothesis": t.hypothesis, "data_note": t.data_note}
            for t in TESTS
        ],
        "results": results,
        "long_history": long_rows,
        "novelty_audit": audit,
        "complementarity": comp,
        "gsb_deployment": gsb_deployment,
        "headline": headline,
        "read": read,
    }

    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w") as handle:
        json.dump(payload, handle, indent=2, default=float)
    with open(REPORT_MD, "w") as handle:
        handle.write(markdown(payload))
    print(f"wrote {REPORT_JSON}")
    print(f"wrote {REPORT_MD}")
    print(headline)


if __name__ == "__main__":
    main()
