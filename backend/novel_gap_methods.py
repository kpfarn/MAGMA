"""Novel stock and timing candidates, including GSB-2 gap-filler pairings.

Protocol ``novel-gap-methods-v1``.

The project already has a validated-ish timing leg (GSB-2) and a stock leg that
works at GSB-2 events (the 84-session rebound list).  The open question in this
module is deliberately narrow:

    Is there a *different* stock or timing idea that shows positive excess
    returns, either on its own or as the gap filler between GSB-2 entries?

Thirty-three candidates are fixed before running.  They are grouped into

1. 25 cross-sectional stock ideas on the same weekly, point-in-time top-200
   universe used by the buy screener; and
2. 8 market-timing / calendar ideas evaluated on the same weekly grid.

Every stock idea is evaluated in three regimes:

- ``all``: every weekly grid date;
- ``off``: GSB-2 ``raw_signal`` is false (the gap-filler regime);
- ``gsb``: GSB-2 ``raw_signal`` is true (the event regime).

The module also builds two explicit pairings for each stock idea:

- ``combo_raw``: use the known rebound basket when GSB-2 is on, otherwise the
  candidate;
- ``combo_hold``: use the rebound basket for 21 sessions after a GSB-2 entry,
  otherwise the candidate.

Rules are fixed before running.  Selection is development + validation
(2014-08-01 -> 2023-12-31).  The 2024-2026 holdout has been inspected by earlier
protocols, so it is reporting-only.  Costs are 20 bps round trip.  A candidate
is only "promising" if selection mean net excess is positive, its
non-overlapping t is at least 2, it beats the random-10 placebo on the same
dates, and the holdout mean is also positive.  With 32 tests that is still weak
evidence, so the Bonferroni threshold is reported as well.

Run from backend/:

    ../venv/bin/python novel_gap_methods.py
    ../venv/bin/python novel_gap_methods.py --max-dates 30   # smoke test
"""

from __future__ import annotations

import argparse
import json
import os
import pickle

import numpy as np
import pandas as pd

try:  # flat imports when run from backend/
    import buy_screener as bs
    import frequent_signal as fs
    import timed_stock_signal as ts
    from head_pit_eval import forward_targets
    from panel import load_market_data
except ImportError:  # package import
    from . import buy_screener as bs
    from . import frequent_signal as fs
    from . import timed_stock_signal as ts
    from .head_pit_eval import forward_targets
    from .panel import load_market_data

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(ROOT, "data", "demo")
RAW = os.path.join(ROOT, "data", "raw")
PANEL = os.path.join(ROOT, "data", "panel")
REPORT_JSON = os.path.join(DEMO, "novel_gap_methods.json")
REPORT_MD = os.path.join(DEMO, "novel_gap_methods.md")
CACHE_PATH = os.path.join(ROOT, ".local", "novel_gap_records_v1.pkl")

PROTOCOL = "novel-gap-methods-v1"
START = "2014-08-01"
STEP = 5
HORIZON = 21
TOP_N = 10
ROUND_TRIP_COST = 0.0020
SEED = 20261125
SELECTION = ("2014-08-01", "2023-12-31")
HOLDOUT = ("2024-01-01", "2026-12-31")
SPLITS = (
    ("development", "2014-08-01", "2021-12-31"),
    ("validation", "2022-01-01", "2023-12-31"),
    ("holdout", "2024-01-01", "2026-12-31"),
)
BLOCK = 5
BOOT_REPS = 1500

# Mechanisms are fixed before the run.  The names are the report keys.
STOCK_IDEAS = {
    "max_low": "Low maximum daily return over 63 sessions (avoid lottery-like names).",
    "ivol_low": "Low idiosyncratic volatility versus SPY over 126 sessions.",
    "skew_low": "Low realised skewness over 63 sessions (avoid positively skewed lottery names).",
    "coskew_low": "Low coskewness with SPY over 126 sessions.",
    "amihud_high": "High Amihud illiquidity over 126 sessions (illiquidity premium).",
    "volume_climax": "21-session reversal plus 5d/63d volume surge, above the 20-day average.",
    "volume_dryup": "Low 5d/63d volume ratio, above the 50-day average, positive 63-day trend.",
    "squeeze_breakout": "Narrow 20-session high-low range plus positive 5-day return, above 20-day average.",
    "high52_volume": "Nearness to the 252-session high confirmed by rising 21d/126d dollar volume.",
    "seasonal_month": "Mean return in the same calendar month over the prior five years.",
    "beta_low": "Low trailing 252-session beta to SPY (betting-against-beta).",
    "downside_beta_low": "Low beta computed only on SPY down days.",
    "lottery_low": "Composite of low MAX, low skew and low idiosyncratic volatility.",
    "overnight_momentum": "High mean overnight (open / prior close) return over 63 sessions.",
    "intraday_reversal": "Low mean intraday (close / open) return over 21 sessions.",
    "close_location": "High mean close location in the daily high-low range over 21 sessions.",
    "trend_efficiency": "High 126-session return per unit of absolute daily movement.",
    "frog_pan_gradual": "Positive 126-session trend with gradual, low-discreteness information flow.",
    "vpt_momentum": "Positive volume-price trend over 63 sessions.",
    "rev_vol_scaled": "84-session reversal scaled by 63-session volatility, above 20-day average.",
    "rev_lowvol_pair": "Rebound score blended with low idiosyncratic volatility, above 20-day average.",
    "rev_lowmax_pair": "Rebound score blended with low MAX, above 20-day average.",
    "rev_dispersion_gate": "Rebound only when cross-sectional 21-session dispersion is above its 1-year median.",
    "rev_breadth_gate": "Rebound only when the share of names above the 200-day average is in its bottom 40%.",
    "rev_credit_gate": "Rebound only when the HYG/LQD ratio has positive 21-session momentum.",
}

TIMING_IDEAS = {
    "breadth_thrust": "Breadth thrust: 50-day breadth jumps from a low base to above 55%, hold 21 sessions.",
    "credit_impulse": "HYG/LQD 21-session relative momentum positive and SPY above its 20-day average.",
    "absorption_release": "Absorption percentile above 80% but falling over 21 sessions, SPY above 20-day average.",
    "vix_fear_premium": "VIX / 21-day realised volatility above 1.15 and SPY above 20-day average.",
    "turn_of_month": "Last three and first three trading sessions of the calendar month.",
    "pre_holiday": "Trading session immediately before a US market holiday.",
    "dollar_risk_on": "Dollar (UUP) 21-session return negative and SPY above 20-day average.",
    "rates_easing": "Three-month T-bill rate falling over 21 sessions and SPY above 20-day average.",
}


# ---------------------------------------------------------------------------
# Data loading


def load_ohlcv(prices: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Load raw open/high/low/close/volume panels aligned to ``prices``.

    The raw Yahoo cache is split-adjusted, so within-day ratios (close / open,
    high / low) and overnight ratios (open / prior close) are usable.  The
    panel's adjusted close is still used for returns.
    """
    master_path = os.path.join(PANEL, "asset_master.csv")
    master = pd.read_csv(master_path) if os.path.exists(master_path) else pd.DataFrame()
    source = dict(zip(master.get("asset_id", []), master.get("source_symbol", [])))
    fields = {key: {} for key in ("open", "high", "low", "close", "volume")}
    columns = {"open": "Open", "high": "High", "low": "Low", "close": "Close", "volume": "Volume"}
    for asset in prices.columns:
        symbol = source.get(asset)
        path = os.path.join(RAW, f"{symbol}.csv") if isinstance(symbol, str) and symbol else ""
        if not path or not os.path.exists(path):
            continue
        try:
            frame = pd.read_csv(path, index_col=0, skiprows=[1, 2], parse_dates=True)
        except (OSError, ValueError, pd.errors.ParserError):
            continue
        if not set(columns.values()).issubset(frame.columns):
            continue
        for key, column in columns.items():
            series = pd.to_numeric(frame[column], errors="coerce")
            series = series[~series.index.duplicated(keep="last")].sort_index()
            fields[key][asset] = series.reindex(prices.index)
    return {
        key: pd.DataFrame(values, index=prices.index).reindex(columns=prices.columns).astype(float)
        for key, values in fields.items()
    }


def daily_market_features(
    prices: pd.DataFrame,
    members: pd.DataFrame,
    volume: pd.DataFrame,
    dollar_volume: pd.DataFrame,
) -> dict[str, pd.Series]:
    """Daily breadth, dispersion and volume state used by timing ideas."""
    logret = np.log(prices.where(prices > 0)).diff()
    active = members.reindex_like(prices).fillna(False).astype(bool) & prices.notna()
    ma50 = prices.rolling(50, min_periods=40).mean()
    ma200 = prices.rolling(200, min_periods=150).mean()
    above50 = (prices > ma50) & active
    above200 = (prices > ma200) & active
    breadth50 = above50.sum(axis=1) / active.sum(axis=1).replace(0, np.nan)
    breadth200 = above200.sum(axis=1) / active.sum(axis=1).replace(0, np.nan)

    ret21 = logret.rolling(21, min_periods=15).sum()
    dispersion = ret21.where(active).std(axis=1)
    dispersion_pct = dispersion.rolling(252, min_periods=126).rank(pct=True)
    breadth_pct = breadth200.rolling(252, min_periods=126).rank(pct=True)

    adv63 = dollar_volume.rolling(63, min_periods=40).mean()
    adv21 = dollar_volume.rolling(21, min_periods=15).mean()
    market_adv_ratio = adv21.mean(axis=1) / adv63.mean(axis=1).replace(0, np.nan)
    return {
        "breadth50": breadth50,
        "breadth200": breadth200,
        "breadth200_pct": breadth_pct,
        "dispersion": dispersion,
        "dispersion_pct": dispersion_pct,
        "market_adv_ratio": market_adv_ratio,
    }


def market_timing_states(
    cross: pd.DataFrame,
    timing: pd.DataFrame,
    daily: dict[str, pd.Series],
    prices: pd.DataFrame,
) -> dict[str, pd.Series]:
    """Daily 0/1 states for the timing ideas (only trailing information used)."""
    index = cross.index
    spy = cross["SPY"]
    spy_log = np.log(spy).diff()
    above_ma = timing["above_ma"].reindex(index).fillna(False).astype(bool)
    absorption = timing["absorption"].reindex(index)
    absorption_pct = timing["absorption_pct"].reindex(index)
    vix = timing["vix"].reindex(index)

    breadth50 = daily["breadth50"].reindex(index)
    breadth_trigger = (breadth50 > 0.55) & (
        breadth50.shift(1).rolling(15, min_periods=5).min() < 0.35
    )
    breadth_thrust = breadth_trigger.rolling(HORIZON, min_periods=1).max().fillna(0).astype(bool)

    credit_rel = np.log(cross["HYG"] / cross["LQD"])
    credit_momentum = credit_rel.diff(HORIZON)
    credit_impulse = (credit_momentum > 0) & above_ma

    absorption_release = (
        (absorption_pct > 0.80) & (absorption.diff(HORIZON) < 0) & above_ma
    ).fillna(False)

    realised = spy_log.rolling(21, min_periods=15).std() * np.sqrt(252) * 100.0
    fear_ratio = vix / realised.replace(0, np.nan)
    vix_fear_premium = ((fear_ratio > 1.15) & above_ma).fillna(False)

    periods = index.to_period("M")
    position = pd.Series(np.arange(len(index)), index=index).groupby(periods).cumcount()
    count = pd.Series(1, index=index).groupby(periods).transform("sum")
    turn_of_month = ((position < 3) | (position >= count - 3)).to_numpy()

    holiday_dates = _us_market_holidays(index)
    pre_holiday = pd.Series(False, index=index)
    for holiday in holiday_dates:
        prior = index[index < holiday]
        if len(prior):
            pre_holiday.loc[prior[-1]] = True

    uup_momentum = np.log(cross["UUP"]).diff(HORIZON)
    dollar_risk_on = ((uup_momentum < 0) & above_ma).fillna(False)

    rates = _load_rates(index)
    rates_easing = ((rates.diff(HORIZON) < 0) & above_ma).fillna(False)

    return {
        "breadth_thrust": breadth_thrust,
        "credit_impulse": credit_impulse.fillna(False),
        "absorption_release": absorption_release,
        "vix_fear_premium": vix_fear_premium,
        "turn_of_month": pd.Series(turn_of_month, index=index),
        "pre_holiday": pre_holiday,
        "dollar_risk_on": dollar_risk_on,
        "rates_easing": rates_easing,
    }


def _us_market_holidays(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    from pandas.tseries.holiday import GoodFriday, USFederalHolidayCalendar

    calendar = USFederalHolidayCalendar()
    holidays = calendar.holidays(start=index.min(), end=index.max())
    good_friday = GoodFriday.dates(index.min(), index.max())
    candidates = holidays.union(good_friday).sort_values()
    # Only keep candidate holidays on which the market actually did not trade.
    weekdays = pd.bdate_range(index.min(), index.max())
    missing = weekdays.difference(index)
    return candidates.intersection(missing).sort_values()


def _load_rates(index: pd.DatetimeIndex) -> pd.Series:
    path = os.path.join(ROOT, "data", "external", "rates", "DTB3.csv")
    if not os.path.exists(path):
        return pd.Series(np.nan, index=index)
    frame = pd.read_csv(path, index_col=0, parse_dates=True)
    series = pd.to_numeric(frame.iloc[:, 0], errors="coerce").sort_index()
    return series.reindex(index, method="ffill")


# ---------------------------------------------------------------------------
# Cross-sectional scores


def _zscore(values: pd.Series) -> pd.Series:
    x = values.astype(float)
    valid = x.dropna()
    if len(valid) < 2:
        return pd.Series(np.nan, index=x.index)
    low, high = valid.quantile([0.02, 0.98])
    clipped = valid.clip(low, high)
    scale = clipped.std(ddof=1)
    if not np.isfinite(scale) or scale == 0:
        return pd.Series(0.0, index=x.index)
    out = pd.Series(0.0, index=x.index)
    out.loc[clipped.index] = (clipped - clipped.mean()) / scale
    return out


def _coskew(panel: pd.DataFrame, market: pd.Series) -> pd.Series:
    """Cross-sectional coskewness with the market."""
    market_var = float(np.var(market, ddof=1))
    return (
        panel.sub(panel.mean()).mul((market - market.mean()) ** 2, axis=0).mean()
        / (panel.std(ddof=1) * market_var).clip(lower=1e-12)
    )


def coskew_score(p: int, names: list[str], logret: pd.DataFrame, spy_log: pd.Series) -> pd.Series:
    """Low-coskew score at position ``p`` (higher is better)."""
    history = logret.iloc[p - 251 : p + 1][names]
    spy = spy_log.iloc[p - 251 : p + 1]
    common = spy.dropna().index
    return -_coskew(history.loc[common], spy.loc[common])


def _seasonal_score(date: pd.Timestamp, names: list[str], monthly: pd.DataFrame) -> pd.Series:
    historic = monthly[
        (monthly.index.year < date.year) & (monthly.index.month == date.month)
    ].tail(5)
    if historic.empty:
        return pd.Series(np.nan, index=names)
    return historic.mean().reindex(names)


def _top(scores: pd.Series, n: int = TOP_N) -> list[str]:
    return scores.dropna().sort_values(ascending=False, kind="stable").head(n).index.tolist()


def cross_sectional_scores(
    p: int,
    names: list[str],
    prices: pd.DataFrame,
    logret: pd.DataFrame,
    members: pd.DataFrame,
    ohlcv: dict[str, pd.DataFrame],
    spy_log: pd.Series,
    monthly: pd.DataFrame,
    daily: dict[str, pd.Series],
    timing: pd.DataFrame,
    cross: pd.DataFrame,
) -> dict[str, pd.Series]:
    """All 24 stock scores at position ``p``, using only data through ``p``."""
    open_ = ohlcv["open"]
    high = ohlcv["high"]
    low = ohlcv["low"]
    close_raw = ohlcv["close"]
    volume = ohlcv["volume"]
    dollar_volume = close_raw * volume

    history = logret.iloc[p - 251 : p + 1]
    window252 = history[names]
    ret5 = logret[names].iloc[p - 4 : p + 1].sum()
    ret21 = logret[names].iloc[p - 20 : p + 1].sum()
    ret63 = logret[names].iloc[p - 62 : p + 1].sum()
    ret84 = logret[names].iloc[p - 83 : p + 1].sum()
    ret126 = logret[names].iloc[p - 125 : p + 1].sum()
    ret252 = logret[names].iloc[p - 251 : p + 1].sum()
    vol63 = logret[names].iloc[p - 62 : p + 1].std(ddof=1)
    max63 = logret[names].iloc[p - 62 : p + 1].max()
    skew63 = logret[names].iloc[p - 62 : p + 1].skew()
    abs_sum126 = logret[names].iloc[p - 125 : p + 1].abs().sum()

    spy = spy_log.iloc[p - 251 : p + 1]
    common = spy.dropna().index
    panel = window252.loc[common]
    market = spy.loc[common]
    market_var = float(np.var(market, ddof=1))
    betas = panel.sub(panel.mean()).mul(market - market.mean(), axis=0).sum() / max(
        1e-12, (len(market) - 1) * market_var
    )
    beta_matrix = pd.DataFrame(
        np.outer(market.values, betas.reindex(panel.columns).values),
        index=panel.index,
        columns=panel.columns,
    )
    residuals = panel - beta_matrix
    ivol = residuals.std(ddof=1)
    down = market < 0
    if int(down.sum()) > 10:
        down_var = float(np.var(market[down], ddof=1))
        down_betas = panel[down].sub(panel[down].mean()).mul(
            market[down] - market[down].mean(), axis=0
        ).sum() / max(1e-12, (int(down.sum()) - 1) * down_var)
    else:
        down_betas = betas
    coskew = _coskew(panel, market)

    amihud = (
        logret[names].iloc[p - 125 : p + 1].abs()
        / dollar_volume[names].iloc[p - 125 : p + 1]
    ).mean() * 1e6
    amihud = amihud.replace([np.inf, -np.inf], np.nan)

    volume5 = volume[names].iloc[p - 4 : p + 1].mean()
    volume63 = volume[names].iloc[p - 62 : p + 1].mean()
    volume_ratio = volume5 / volume63.replace(0, np.nan)
    dollar21 = dollar_volume[names].iloc[p - 20 : p + 1].mean()
    dollar126 = dollar_volume[names].iloc[p - 125 : p + 1].mean()
    dollar_ratio = dollar21 / dollar126.replace(0, np.nan)

    price_now = prices.iloc[p][names]
    high52 = price_now / prices[names].iloc[p - 251 : p + 1].max()
    range20 = (
        high[names].iloc[p - 19 : p + 1].max() - low[names].iloc[p - 19 : p + 1].min()
    ) / price_now
    above20 = price_now > prices[names].iloc[p - 19 : p + 1].mean()
    above50 = price_now > prices[names].iloc[p - 49 : p + 1].mean()
    above200 = price_now > prices[names].iloc[p - 199 : p + 1].mean()

    raw_range = (close_raw[names] - low[names]) / (high[names] - low[names]).replace(0, np.nan)
    close_location = raw_range.iloc[p - 20 : p + 1].mean()
    overnight = np.log(open_[names] / close_raw[names].shift(1)).iloc[p - 62 : p + 1].mean()
    intraday = np.log(close_raw[names] / open_[names]).iloc[p - 20 : p + 1].mean()
    trend_efficiency = ret126 / abs_sum126.replace(0, np.nan)

    positive_share = (logret[names].iloc[p - 125 : p + 1] > 0).mean()
    information_discreteness = np.sign(ret126) * (2.0 * positive_share - 1.0)
    frog_pan = -information_discreteness.abs().where(ret126 > 0)

    vpt = (
        np.sign(logret[names].iloc[p - 62 : p + 1]).mul(
            volume[names].iloc[p - 62 : p + 1], axis=0
        ).sum()
        / volume63.replace(0, np.nan)
    )

    rebound = bs.rebound_scores(history, prices, names, p)
    seasonal = _seasonal_score(prices.index[p], names, monthly)

    lottery = -(_zscore(max63) + _zscore(skew63) + _zscore(ivol))

    scores: dict[str, pd.Series] = {
        "max_low": -max63,
        "ivol_low": -ivol,
        "skew_low": -skew63,
        "coskew_low": -coskew,
        "amihud_high": amihud,
        "volume_climax": (
            (-ret21).rank(pct=True) + volume_ratio.rank(pct=True)
        ).where(above20),
        "volume_dryup": (-volume_ratio).where(
            above50 & (ret63 > 0) & (ret63 < 0.25)
        ),
        "squeeze_breakout": (-range20).where(above20 & (ret5 > 0)),
        "high52_volume": (high52 * dollar_ratio).where(above50),
        "seasonal_month": seasonal,
        "beta_low": -betas,
        "downside_beta_low": -down_betas,
        "lottery_low": lottery,
        "overnight_momentum": overnight,
        "intraday_reversal": -intraday,
        "close_location": close_location,
        "trend_efficiency": trend_efficiency,
        "frog_pan_gradual": frog_pan,
        "vpt_momentum": vpt,
        "rev_vol_scaled": (-ret84 / vol63.replace(0, np.nan)).where(above20),
        "rev_lowvol_pair": (
            rebound.rank(pct=True) + (-ivol).rank(pct=True)
        ).where(above20),
        "rev_lowmax_pair": (
            rebound.rank(pct=True) + (-max63).rank(pct=True)
        ).where(above20),
    }

    date = prices.index[p]
    dispersion_pct = daily["dispersion_pct"].get(date, np.nan)
    breadth_pct = daily["breadth200_pct"].get(date, np.nan)
    credit_rel = np.log(cross["HYG"] / cross["LQD"]).diff(HORIZON).get(date, np.nan)

    def gated(score: pd.Series, active: bool) -> pd.Series:
        return score if active else pd.Series(np.nan, index=score.index)

    scores["rev_dispersion_gate"] = gated(
        rebound, bool(np.isfinite(dispersion_pct) and dispersion_pct >= 0.50)
    )
    scores["rev_breadth_gate"] = gated(
        rebound, bool(np.isfinite(breadth_pct) and breadth_pct <= 0.40)
    )
    scores["rev_credit_gate"] = gated(
        rebound, bool(np.isfinite(credit_rel) and credit_rel > 0)
    )
    return scores


# ---------------------------------------------------------------------------
# Records and summaries


def _record(p: int, date: pd.Timestamp, strategy: str, fraction: float, basket: float,
            ew: float, spy: float, regime: str, in_hold: bool) -> dict:
    gross = fraction * (basket - ew) if fraction > 0 else 0.0
    return {
        "grid": p,
        "date": str(date.date()),
        "strategy": strategy,
        "fraction": float(fraction),
        "basket_return": float(basket) if fraction > 0 else None,
        "ew_return": float(ew),
        "spy_return": float(spy),
        "gross_excess_ew": float(gross),
        "excess_ew": float(gross - fraction * ROUND_TRIP_COST),
        "hit": float(basket > ew) if fraction > 0 else 0.0,
        "regime": regime,
        "in_gsb_hold": bool(in_hold),
    }


def build_records(
    data: dict,
    cross: pd.DataFrame,
    timing: pd.DataFrame,
    ohlcv: dict[str, pd.DataFrame],
    daily: dict[str, pd.Series],
    timing_states: dict[str, pd.Series],
    max_dates: int | None = None,
) -> tuple[list[dict], dict, pd.DataFrame]:
    prices, members = data["prices"], data["members"]
    total_returns = data["total_loss_returns"]
    logret = np.log(prices.where(prices > 0)).diff()
    dollar_volume = ohlcv["close"] * ohlcv["volume"]
    spy_log = np.log(cross["SPY"]).diff().reindex(prices.index)
    monthly = prices.resample("ME").last().pct_change(fill_method=None)
    timing = timing.reindex(prices.index).ffill()
    rng = np.random.default_rng(SEED)

    start_pos = max(bs.BETA_WINDOW, int(prices.index.searchsorted(pd.Timestamp(START))))
    positions = list(range(start_pos, len(prices.index), STEP))
    if max_dates is not None:
        positions = positions[:max_dates]

    records: list[dict] = []
    for p in positions:
        date = prices.index[p]
        names = fs._universe(p, prices, members, logret, dollar_volume)
        if names is None:
            continue
        targets = forward_targets(total_returns, names, p, HORIZON)
        spy_return = ts._spy_return(cross, date, HORIZON)
        if targets is None or spy_return is None:
            continue
        universe = pd.Series(targets["return"], index=names)
        ew_return = float(universe.mean())
        scores = cross_sectional_scores(
            p, names, prices, logret, members, ohlcv, spy_log, monthly,
            daily, timing, cross,
        )
        state = timing.loc[date]
        raw = bool(state["raw_signal"]) if pd.notna(state["raw_signal"]) else False
        in_hold = bool(state["in_gsb_hold"]) if pd.notna(state["in_gsb_hold"]) else False
        regime = "gsb" if raw else "off"

        picks: dict[str, tuple[list[str], float]] = {}
        for key in STOCK_IDEAS:
            chosen = _top(scores[key]) if key in scores else []
            picks[key] = (chosen, 1.0 if chosen else 0.0)
        picks["rebound10"] = (_top(bs.rebound_scores(logret.iloc[p - 251 : p + 1], prices, names, p)), 1.0)
        pool = [name for name in names if pd.notna(scores["max_low"].get(name))]
        random_picks = list(rng.choice(pool, size=min(TOP_N, len(pool)), replace=False)) if pool else []
        picks["random10"] = ([str(x) for x in random_picks], 1.0 if random_picks else 0.0)
        picks["ew"] = (names, 1.0)

        for strategy, (chosen, fraction) in picks.items():
            if not chosen or fraction <= 0:
                records.append(_record(p, date, strategy, 0.0, np.nan, ew_return, spy_return, regime, in_hold))
                continue
            forward = universe.reindex(chosen).dropna()
            if len(forward) < max(3, TOP_N // 2):
                records.append(_record(p, date, strategy, 0.0, np.nan, ew_return, spy_return, regime, in_hold))
                continue
            basket_return = float(forward.mean())
            records.append(_record(p, date, strategy, fraction, basket_return, ew_return, spy_return, regime, in_hold))

    timing_records = []
    for p in positions:
        date = prices.index[p]
        spy_return = ts._spy_return(cross, date, HORIZON)
        names = fs._universe(p, prices, members, logret, dollar_volume)
        if spy_return is None or names is None:
            continue
        targets = forward_targets(total_returns, names, p, HORIZON)
        if targets is None:
            continue
        ew_return = float(pd.Series(targets["return"], index=names).mean())
        for key in TIMING_IDEAS:
            active = bool(timing_states[key].get(date, False))
            timing_records.append({
                "grid": p,
                "date": str(date.date()),
                "strategy": key,
                "active": active,
                "spy_return": float(spy_return),
                "ew_return": ew_return,
                "net_spy": float(spy_return - ROUND_TRIP_COST) if active else 0.0,
                "net_ew": float(ew_return - ROUND_TRIP_COST) if active else 0.0,
            })

    return records, timing_records, monthly


def _nonoverlap_t(values_by_grid: dict[int, float]) -> float | None:
    t_values = []
    for offset in range(5):
        series = [value for grid, value in sorted(values_by_grid.items()) if (grid // STEP) % 5 == offset]
        if len(series) >= 5:
            arr = np.asarray(series, dtype=float)
            sd = arr.std(ddof=1)
            if sd > 0:
                t_values.append(arr.mean() / (sd / np.sqrt(len(arr))))
    return float(np.mean(t_values)) if t_values else None


def _block_ci(values: np.ndarray, rng: np.random.Generator) -> tuple[float, float]:
    n = len(values)
    if n < 2 * BLOCK:
        return float("nan"), float("nan")
    starts_max = n - BLOCK
    n_blocks = int(np.ceil(n / BLOCK))
    means = np.empty(BOOT_REPS)
    for i in range(BOOT_REPS):
        starts = rng.integers(0, starts_max + 1, size=n_blocks)
        means[i] = np.concatenate([values[s : s + BLOCK] for s in starts])[:n].mean()
    return float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))


def _summary(records: list[dict], strategy: str, regime: str | None = None) -> dict:
    rows = [r for r in records if r["strategy"] == strategy]
    if regime is not None:
        rows = [r for r in rows if r["regime"] == regime]
    if not rows:
        return {"entries": 0}
    active = [r for r in rows if r["fraction"] > 0]
    by_grid = {r["grid"]: r["excess_ew"] for r in rows}
    by_grid_active = {r["grid"]: r["excess_ew"] / r["fraction"] for r in active}
    out = {
        "grid_dates": len(rows),
        "entries": len(active),
        "coverage": round(len(active) / len(rows), 3),
        "all_mean_pct": round(100 * float(np.mean([r["excess_ew"] for r in rows])), 3),
        "active_mean_pct": round(100 * float(np.mean([r["excess_ew"] / r["fraction"] for r in active])), 3) if active else None,
        "hit_rate": round(float(np.mean([r["hit"] for r in active])), 3) if active else None,
        "t_nonoverlap": None if _nonoverlap_t(by_grid) is None else round(_nonoverlap_t(by_grid), 2),
        "t_nonoverlap_active": None if _nonoverlap_t(by_grid_active) is None else round(_nonoverlap_t(by_grid_active), 2),
        "splits": {},
    }
    for name, start, end in SPLITS:
        block = [r for r in rows if start <= r["date"] <= end]
        block_active = [r for r in block if r["fraction"] > 0]
        if not block:
            out["splits"][name] = None
            continue
        out["splits"][name] = {
            "grid_dates": len(block),
            "entries": len(block_active),
            "all_mean_pct": round(100 * float(np.mean([r["excess_ew"] for r in block])), 3),
            "active_mean_pct": round(100 * float(np.mean([r["excess_ew"] / r["fraction"] for r in block_active])), 3) if block_active else None,
            "hit_rate": round(float(np.mean([r["hit"] for r in block_active])), 3) if block_active else None,
        }
    return out


def _series_map(records: list[dict], strategy: str) -> dict[str, float]:
    return {r["date"]: r["excess_ew"] for r in records if r["strategy"] == strategy}


def _paired_maps(a: dict[str, float], b: dict[str, float], regime_map: dict[str, str] | None = None,
                 regime: str | None = None) -> tuple[np.ndarray, dict]:
    common = sorted(set(a) & set(b))
    if regime is not None and regime_map is not None:
        common = [d for d in common if regime_map.get(d) == regime]
    values = np.array([a[d] - b[d] for d in common], dtype=float)
    rng = np.random.default_rng(SEED + 7)
    lo, hi = _block_ci(values, rng) if len(values) else (np.nan, np.nan)
    return values, {
        "n": int(len(values)),
        "mean_pct": round(100 * float(values.mean()), 3) if len(values) else None,
        "ci95_pct": [round(100 * lo, 3), round(100 * hi, 3)],
    }


def _paired(records: list[dict], a: str, b: str, regime: str | None = None) -> tuple[np.ndarray, dict]:
    regime_map = {r["date"]: r["regime"] for r in records if r["strategy"] == a}
    return _paired_maps(_series_map(records, a), _series_map(records, b), regime_map, regime)


def _combine(records: list[dict], idea: str, use_hold: bool, name: str) -> list[dict]:
    by_strategy = {}
    for r in records:
        by_strategy.setdefault(r["strategy"], {})[r["date"]] = r
    rebound = by_strategy.get("rebound10", {})
    idea_rows = by_strategy.get(idea, {})
    combined = []
    for date, row in sorted(idea_rows.items()):
        source = rebound.get(date) if (row["in_gsb_hold"] if use_hold else row["regime"] == "gsb") else row
        if source is None:
            source = row
        combined.append({**source, "strategy": name})
    return combined


def evaluate(records: list[dict], timing_records: list[dict]) -> dict:
    rng = np.random.default_rng(SEED + 1)
    stock: dict[str, dict] = {}
    for idea in STOCK_IDEAS:
        base = _summary(records, idea)
        base["all"] = base.pop("all_mean_pct")
        base["off"] = _summary(records, idea, "off")
        base["gsb"] = _summary(records, idea, "gsb")
        vs_random, vs_random_pair = _paired(records, idea, "random10")
        vs_random_off, vs_random_off_pair = _paired(records, idea, "random10", "off")
        base["minus_random_all"] = vs_random_pair
        base["minus_random_off"] = vs_random_off_pair
        sel = [r for r in records if r["strategy"] == idea and SELECTION[0] <= r["date"] <= SELECTION[1]]
        hold = [r for r in records if r["strategy"] == idea and HOLDOUT[0] <= r["date"] <= HOLDOUT[1]]
        sel_mean = float(np.mean([r["excess_ew"] for r in sel])) if sel else np.nan
        hold_mean = float(np.mean([r["excess_ew"] for r in hold])) if hold else np.nan
        splits = [base["splits"][name]["all_mean_pct"] if base["splits"].get(name) else None
                  for name in ("development", "validation", "holdout")]
        base["positive_regimes"] = {
            "all": bool(sel_mean > 0),
            "off": bool((base["off"].get("all_mean_pct") or -1) > 0),
            "gsb": bool((base["gsb"].get("all_mean_pct") or -1) > 0),
        }
        base["positive_all_splits"] = bool(all(value is not None and value > 0 for value in splits))
        base["promising"] = bool(
            sel_mean > 0
            and (base["t_nonoverlap"] or -99) >= 2.0
            and vs_random_pair["ci95_pct"][0] > 0
            and hold_mean > 0
        )
        stock[idea] = base

    timing: dict[str, dict] = {}
    for idea in TIMING_IDEAS:
        rows = [r for r in timing_records if r["strategy"] == idea]
        if not rows:
            timing[idea] = {"entries": 0}
            continue
        all_spy = np.array([r["spy_return"] for r in rows], dtype=float)
        active = [r for r in rows if r["active"]]
        excess = np.array([r["spy_return"] for r in active], dtype=float) - float(np.mean(all_spy)) if active else np.array([])
        by_grid = {r["grid"]: r["spy_return"] - float(np.mean(all_spy)) for r in active}
        timing[idea] = {
            "grid_dates": len(rows),
            "entries": len(active),
            "coverage": round(len(active) / len(rows), 3),
            "active_mean_spy_pct": round(100 * float(np.mean([r["spy_return"] for r in active])), 3) if active else None,
            "unconditional_spy_pct": round(100 * float(np.mean(all_spy)), 3),
            "excess_spy_pct": round(100 * float(excess.mean()), 3) if len(excess) else None,
            "active_mean_ew_pct": round(100 * float(np.mean([r["ew_return"] for r in active])), 3) if active else None,
            "hit_spy": round(float(np.mean([r["spy_return"] > 0 for r in active])), 3) if active else None,
            "t_nonoverlap": None if _nonoverlap_t(by_grid) is None else round(_nonoverlap_t(by_grid), 2),
            "splits": {},
        }
        for name, start, end in SPLITS:
            block = [r for r in active if start <= r["date"] <= end]
            all_block = [r for r in rows if start <= r["date"] <= end]
            if not block or not all_block:
                timing[idea]["splits"][name] = None
                continue
            baseline = float(np.mean([r["spy_return"] for r in all_block]))
            timing[idea]["splits"][name] = {
                "entries": len(block),
                "active_mean_spy_pct": round(100 * float(np.mean([r["spy_return"] for r in block])), 3),
                "excess_spy_pct": round(100 * float(np.mean([r["spy_return"] for r in block]) - baseline), 3),
            }

    combos: dict[str, dict] = {}
    for idea in STOCK_IDEAS:
        for mode in ("raw", "hold"):
            name = f"combo_{mode}_{idea}"
            combined = _combine(records, idea, use_hold=(mode == "hold"), name=name)
            summary = _summary(combined, name)
            baseline = _summary(records, "rebound10")
            combined_map = _series_map(combined, name)
            vs_always, vs_always_pair = _paired_maps(combined_map, _series_map(records, "rebound10"))
            idea_summary = _summary(records, idea)
            vs_idea, vs_idea_pair = _paired_maps(combined_map, _series_map(records, idea))
            combos[name] = {
                "idea": idea,
                "mode": mode,
                "all_mean_pct": summary.get("all_mean_pct"),
                "t_nonoverlap": summary.get("t_nonoverlap"),
                "splits": summary.get("splits"),
                "minus_always_rebound": vs_always_pair,
                "minus_idea_alone": vs_idea_pair,
                "always_rebound_mean_pct": baseline.get("all_mean_pct"),
                "idea_alone_mean_pct": idea_summary.get("all_mean_pct"),
            }

    # Controls: if a random or equal-weight gap filler improves on always-rebound
    # by as much as the candidate, the candidate is not adding anything.
    for control in ("random10", "ew"):
        for mode in ("raw", "hold"):
            name = f"control_{mode}_{control}"
            combined = _combine(records, control, use_hold=(mode == "hold"), name=name)
            summary = _summary(combined, name)
            combined_map = _series_map(combined, name)
            vs_always, vs_always_pair = _paired_maps(combined_map, _series_map(records, "rebound10"))
            control_summary = _summary(records, control)
            combos[name] = {
                "idea": control,
                "mode": mode,
                "control": True,
                "all_mean_pct": summary.get("all_mean_pct"),
                "t_nonoverlap": summary.get("t_nonoverlap"),
                "splits": summary.get("splits"),
                "minus_always_rebound": vs_always_pair,
                "minus_idea_alone": {"n": 0, "mean_pct": None, "ci95_pct": [None, None]},
                "always_rebound_mean_pct": _summary(records, "rebound10").get("all_mean_pct"),
                "idea_alone_mean_pct": control_summary.get("all_mean_pct"),
            }

    # How much of each candidate pairing is just "do not hold rebound off signal"?
    for name, row in combos.items():
        if row.get("control"):
            continue
        idea, mode = row["idea"], row["mode"]
        candidate_rows = _combine(records, idea, use_hold=(mode == "hold"), name=name)
        candidate_map = _series_map(candidate_rows, name)
        for control in ("random10", "ew"):
            control_name = f"control_{mode}_{control}"
            control_rows = _combine(records, control, use_hold=(mode == "hold"), name=control_name)
            _, pair = _paired_maps(candidate_map, _series_map(control_rows, control_name))
            row[f"minus_{control_name}"] = pair

    benchmarks = {}
    for name in ("rebound10", "random10", "ew"):
        base = _summary(records, name)
        base["off"] = _summary(records, name, "off")
        base["gsb"] = _summary(records, name, "gsb")
        if name == "ew":
            base["t_nonoverlap"] = None
        benchmarks[name] = base
    return {"stock": stock, "timing": timing, "combos": combos, "benchmarks": benchmarks}


# ---------------------------------------------------------------------------
# Report


def _fmt(value, digits=2):
    if value is None:
        return "–"
    return f"{value:.{digits}f}"


def markdown(payload: dict) -> str:
    stock = payload["results"]["stock"]
    timing = payload["results"]["timing"]
    combos = payload["results"]["combos"]
    lines = [
        "# Novel gap-filler candidates",
        "",
        f"Protocol `{PROTOCOL}` · generated {payload['generated_at']} · data through {payload['data']['end']}.",
        "",
        "**Research screen, not a buy list.** Selection is development + validation "
        "(2014-08-01 → 2023-12-31); the 2024-2026 holdout has already been inspected "
        "by earlier protocols and is reporting-only. Costs are 20 bps round trip. "
        f"The table is one pre-registered batch of {len(stock)} stock ideas and "
        f"{len(timing)} timing ideas, so individual positive cells are weak evidence.",
        "",
        "## Stock ideas (top-10, 21-session hold, excess over PIT equal-weight)",
        "",
        "`all` is every weekly grid date. `off` is the GSB-2 gap-filler regime "
        "(`raw_signal` false). `gsb` is the GSB-2 raw stress state (`raw_signal` "
        "true), not only the first entry day. `t` is the average of the five "
        "non-overlapping weekly offsets. `vs random` is the paired per-date "
        "difference with its 95% block-bootstrap interval.",
        "",
        "| Idea | all % | off % | gsb % | dev / val / hold % | t | hit | cov | vs random (CI) | flags |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---|---|",
    ]
    for idea, row in stock.items():
        splits = row.get("splits", {})
        split_text = " / ".join(
            _fmt(splits[name]["all_mean_pct"]) if splits.get(name) else "–"
            for name in ("development", "validation", "holdout")
        )
        flags = []
        if row.get("positive_all_splits"):
            flags.append("all-splits+")
        if row.get("promising"):
            flags.append("promising")
        if row.get("positive_regimes", {}).get("off"):
            flags.append("off+")
        lines.append(
            f"| `{idea}` | {_fmt(row.get('all'))} | {_fmt(row['off'].get('all_mean_pct'))} | "
            f"{_fmt(row['gsb'].get('all_mean_pct'))} | {split_text} | "
            f"{_fmt(row.get('t_nonoverlap'))} | {_fmt(row.get('hit_rate'))} | "
            f"{_fmt(row.get('coverage'))} | {_fmt(row.get('minus_random_all', {}).get('mean_pct'))} "
            f"({_fmt(row.get('minus_random_all', {}).get('ci95_pct', [None, None])[0])}, "
            f"{_fmt(row.get('minus_random_all', {}).get('ci95_pct', [None, None])[1])}) | "
            f"{', '.join(flags) or '–'} |"
        )

    lines.extend([
        "",
        "## Benchmarks",
        "",
        "`ew` is the equal-weight universe with the same 20 bps weekly cost applied, "
        "so its mean is the cost drag rather than a gross benchmark.",
        "",
        "| Benchmark | all % | off % | gsb % | dev / val / hold % | t |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    for name, row in payload["results"]["benchmarks"].items():
        splits = row.get("splits", {})
        split_text = " / ".join(
            _fmt(splits[key]["all_mean_pct"]) if splits.get(key) else "–"
            for key in ("development", "validation", "holdout")
        )
        lines.append(
            f"| `{name}` | {_fmt(row.get('all_mean_pct'))} | "
            f"{_fmt(row['off'].get('all_mean_pct'))} | {_fmt(row['gsb'].get('all_mean_pct'))} | "
            f"{split_text} | {_fmt(row.get('t_nonoverlap'))} |"
        )

    lines.extend([
        "",
        "## GSB-2 pairings",
        "",
        "`combo_raw` uses the known rebound basket when the GSB-2 stress state is on "
        "and the candidate otherwise. `combo_hold` uses rebound for 21 sessions after "
        "a GSB-2 entry and the candidate outside those windows. `vs always rebound` "
        "is the paired difference; a positive lower bound would mean the gap filler "
        "improves the known event basket. The `control_*` rows use random-10 or "
        "equal-weight instead of a candidate, so they show how much of any improvement "
        "is just from not holding rebound on non-signal dates.",
        "",
        "| Combo | mean % | t | dev / val / hold % | vs always rebound (CI) | vs idea alone | vs random control | vs EW control |",
        "|---|---:|---:|---:|---|---:|---:|---:|",
    ])
    candidates = [(name, row) for name, row in combos.items() if not row.get("control")]
    controls = [(name, row) for name, row in combos.items() if row.get("control")]
    ranked = sorted(candidates, key=lambda item: item[1].get("all_mean_pct") or -99, reverse=True)
    for name, row in ranked[:12] + sorted(controls, key=lambda item: item[1].get("all_mean_pct") or -99, reverse=True):
        splits = row.get("splits") or {}
        split_text = " / ".join(
            _fmt(splits[key]["all_mean_pct"]) if splits.get(key) else "–"
            for key in ("development", "validation", "holdout")
        )
        diff = row["minus_always_rebound"]
        mode = row["mode"]
        vs_random = row.get(f"minus_control_{mode}_random10", {})
        vs_ew = row.get(f"minus_control_{mode}_ew", {})
        lines.append(
            f"| `{name}` | {_fmt(row.get('all_mean_pct'))} | {_fmt(row.get('t_nonoverlap'))} | "
            f"{split_text} | {_fmt(diff.get('mean_pct'))} "
            f"({_fmt(diff.get('ci95_pct', [None, None])[0])}, {_fmt(diff.get('ci95_pct', [None, None])[1])}) | "
            f"{_fmt(row['minus_idea_alone'].get('mean_pct'))} | "
            f"{_fmt(vs_random.get('mean_pct'))} | {_fmt(vs_ew.get('mean_pct'))} |"
        )

    lines.extend([
        "",
        "## Timing ideas (weekly grid, 21-session SPY return)",
        "",
        "| Idea | entries | coverage | active SPY % | unconditional % | excess % | hit | t |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for idea, row in timing.items():
        if not row.get("entries"):
            lines.append(f"| `{idea}` | 0 | – | – | – | – | – | – |")
            continue
        lines.append(
            f"| `{idea}` | {row['entries']} | {_fmt(row.get('coverage'))} | "
            f"{_fmt(row.get('active_mean_spy_pct'))} | {_fmt(row.get('unconditional_spy_pct'))} | "
            f"{_fmt(row.get('excess_spy_pct'))} | {_fmt(row.get('hit_spy'))} | "
            f"{_fmt(row.get('t_nonoverlap'))} |"
        )

    lines.extend([
        "",
        "## Idea definitions",
        "",
        "| Key | Mechanism |",
        "|---|---|",
    ])
    for key, description in payload["mechanisms"]["stock"].items():
        lines.append(f"| `{key}` | {description} |")
    for key, description in payload["mechanisms"]["timing"].items():
        lines.append(f"| `{key}` | {description} |")

    positives = [name for name, row in stock.items() if row.get("positive_all_splits")]
    promising = [name for name, row in stock.items() if row.get("promising")]
    timing_positive = [name for name, row in timing.items()
                       if row.get("excess_spy_pct") is not None and row["excess_spy_pct"] > 0]
    combo_positive = [
        name for name, row in combos.items()
        if not row.get("control")
        and all((row.get("splits") or {}).get(key) and row["splits"][key]["all_mean_pct"] > 0
                for key in ("development", "validation", "holdout"))
    ]
    tests = len(STOCK_IDEAS) + len(TIMING_IDEAS) + len(combos)
    control_note = ""
    if combo_positive:
        best = combo_positive[0]
        row = combos[best]
        mode = row["mode"]
        vs_random = row.get(f"minus_control_{mode}_random10", {})
        vs_ew = row.get(f"minus_control_{mode}_ew", {})
        control_note = (
            f" `{best}` beats the random-10 control by "
            f"{_fmt(vs_random.get('mean_pct'))}% (CI {_fmt(vs_random.get('ci95_pct', [None, None])[0])} to "
            f"{_fmt(vs_random.get('ci95_pct', [None, None])[1])}) and the EW control by "
            f"{_fmt(vs_ew.get('mean_pct'))}% (CI {_fmt(vs_ew.get('ci95_pct', [None, None])[0])} to "
            f"{_fmt(vs_ew.get('ci95_pct', [None, None])[1])}), so the incremental evidence is marginal."
        )
    graph_note = ""
    graph_path = os.path.join(DEMO, "graph_complement.json")
    if os.path.exists(graph_path):
        try:
            with open(graph_path, encoding="utf-8") as handle:
                graph = json.load(handle)["result"]
            graph_note = (
                f" The dedicated lead-lag graph gap-filler test was "
                f"{graph['selection']['mean_pct']}%/mo in selection "
                f"(CI {graph['selection']['ci95_pct'][0]} to {graph['selection']['ci95_pct'][1]}) "
                f"and {graph['holdout']['mean_pct']}%/mo in the holdout, so it also fails."
            )
        except (OSError, KeyError, json.JSONDecodeError):
            graph_note = ""

    lines.extend([
        "",
        "## Read",
        "",
        f"- Stock ideas positive in development, validation and holdout: "
        f"{', '.join(f'`{name}`' for name in positives) if positives else 'none'}.",
        f"- Stock ideas meeting the full selection/holdout/placebo flag: "
        f"{', '.join(f'`{name}`' for name in promising) if promising else 'none'}.",
        f"- Timing ideas with positive active excess over unconditional SPY: "
        f"{', '.join(f'`{name}`' for name in timing_positive) if timing_positive else 'none'}.",
        f"- GSB pairings positive in all three splits: "
        f"{', '.join(f'`{name}`' for name in combo_positive) if combo_positive else 'none'}."
        f"{control_note}",
        f"- Bonferroni threshold for {tests} two-sided tests at 5%: |t| ≈ "
        f"{payload['bonferroni_t']:.2f}. Treat anything below that as exploratory.",
        "",
        "The gap-filler question is answered by the `off` column and by the combo "
        "table. A candidate is only interesting if it is positive in the `off` regime "
        "and the combo improves on both the idea alone and the always-rebound "
        "baseline." + graph_note + " These are alternative attempts, not a replacement "
        "for the forward ledger.",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-dates", type=int, default=None, help="smoke-test limit on weekly dates")
    parser.add_argument("--rebuild", action="store_true", help="ignore the cached weekly records")
    args = parser.parse_args()

    cross, timing = ts._timing_frame()
    data = load_market_data(include_outcomes=True)
    prices = data["prices"]

    cache_exists = os.path.exists(CACHE_PATH) and args.max_dates is None and not args.rebuild
    if cache_exists:
        with open(CACHE_PATH, "rb") as handle:
            cached = pickle.load(handle)
        records = cached["records"]
        timing_records = cached["timing_records"]
    else:
        ohlcv = load_ohlcv(prices)
        dollar_volume = ohlcv["close"] * ohlcv["volume"]
        daily = daily_market_features(prices, data["members"], ohlcv["volume"], dollar_volume)
        timing_states = market_timing_states(cross, timing, daily, prices)

        # Attach the 21-session post-entry flag to the daily timing frame.
        signal_dates = list(timing.index[timing["signal"].fillna(False)])
        hold = pd.Series(False, index=timing.index)
        for signal_date in signal_dates:
            position = timing.index.searchsorted(signal_date)
            hold.iloc[position : position + HORIZON] = True
        timing = timing.copy()
        timing["in_gsb_hold"] = hold.reindex(timing.index).fillna(False).astype(bool)

        records, timing_records, _ = build_records(
            data, cross, timing, ohlcv, daily, timing_states, max_dates=args.max_dates
        )
        if args.max_dates is None:
            os.makedirs(os.path.dirname(CACHE_PATH), exist_ok=True)
            with open(CACHE_PATH, "wb") as handle:
                pickle.dump({"records": records, "timing_records": timing_records}, handle)

    results = evaluate(records, timing_records)

    from scipy.stats import norm

    tests = len(STOCK_IDEAS) + len(TIMING_IDEAS) + len(results["combos"])
    bonferroni_t = float(norm.ppf(1 - 0.05 / (2 * tests)))

    payload = {
        "protocol": PROTOCOL,
        "generated_at": pd.Timestamp.now(tz="UTC").isoformat(),
        "data": {
            "start": str(prices.index.min().date()),
            "end": str(prices.index.max().date()),
            "grid_dates": len({r["grid"] for r in records}),
            "stock_ideas": len(STOCK_IDEAS),
            "timing_ideas": len(TIMING_IDEAS),
            "tests": tests,
        },
        "rules": {
            "step_sessions": STEP,
            "horizon_sessions": HORIZON,
            "top_n": TOP_N,
            "round_trip_cost": ROUND_TRIP_COST,
            "selection_window": SELECTION,
            "holdout_window": HOLDOUT,
        },
        "mechanisms": {"stock": STOCK_IDEAS, "timing": TIMING_IDEAS},
        "bonferroni_t": round(bonferroni_t, 2),
        "results": results,
    }
    os.makedirs(DEMO, exist_ok=True)
    with open(REPORT_JSON, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, default=str)
    with open(REPORT_MD, "w", encoding="utf-8") as handle:
        handle.write(markdown(payload))

    print(f"grid dates={payload['data']['grid_dates']} stock ideas={len(STOCK_IDEAS)} timing ideas={len(TIMING_IDEAS)}")
    print(f"{'idea':20s} {'all':>8s} {'off':>8s} {'gsb':>8s} {'dev':>8s} {'val':>8s} {'hold':>8s} {'t':>6s} flags")
    for idea, row in results["stock"].items():
        splits = row.get("splits", {})
        values = [splits[name]["all_mean_pct"] if splits.get(name) else np.nan for name in ("development", "validation", "holdout")]
        flags = ",".join(k for k, v in row.get("positive_regimes", {}).items() if v)
        print(
            f"{idea:20s} {row.get('all', np.nan):8.3f} {row['off'].get('all_mean_pct', np.nan):8.3f} "
            f"{row['gsb'].get('all_mean_pct', np.nan):8.3f} {values[0]:8.3f} {values[1]:8.3f} {values[2]:8.3f} "
            f"{row.get('t_nonoverlap')!s:>6s} {flags}"
        )
    print("\ntiming:")
    for idea, row in results["timing"].items():
        print(f"  {idea:20s} entries={row.get('entries')} excess={row.get('excess_spy_pct')} t={row.get('t_nonoverlap')}")


if __name__ == "__main__":
    main()
