"""Leak-free point-in-time features: every value at date t uses only data <= t."""

import os

import numpy as np
import pandas as pd

try:  # flat imports when run from inside backend/
    from panel import PANEL
except ImportError:  # package import: python -m backend.features
    from .panel import PANEL


def load() -> tuple:
    """Close prices and the point-in-time membership mask."""
    closes = pd.read_csv(os.path.join(PANEL, "closes.csv"), index_col=0, parse_dates=True)
    members = pd.read_csv(os.path.join(PANEL, "members.csv"), index_col=0, parse_dates=True)
    return closes, members


def skip_month_momentum(closes, lookback=252, skip=21):
    """Return from t-lookback to t-skip, leaving the most recent month out."""
    return closes.shift(skip) / closes.shift(lookback) - 1


def reversal(closes, window=5):
    """Negative short-window return (the short-term reversal factor)."""
    return -(closes / closes.shift(window) - 1)


def volatility(closes, window=63):
    """Annualised realised volatility of daily returns."""
    return closes.pct_change().rolling(window).std() * np.sqrt(252)


def rsi(closes, window=14):
    """Relative strength index over `window` days."""
    delta = closes.diff()
    gain = delta.clip(lower=0).rolling(window).mean()
    loss = (-delta.clip(upper=0)).rolling(window).mean()
    return 100 - 100 / (1 + gain / loss)


def beta(closes, window=63):
    """Sensitivity to the equal-weight universe over `window` days."""
    returns = closes.pct_change()
    market = returns.mean(axis=1)
    return returns.rolling(window).cov(market).div(market.rolling(window).var(), axis=0)


def forward_return(closes, horizon=21):
    """Future return over `horizon` days. This is a label, never a feature."""
    return closes.shift(-horizon) / closes - 1


def build(horizon=21) -> pd.DataFrame:
    """Write the feature panel (masked to members) and the forward-return labels."""
    closes, members = load()
    members = members.astype(bool)
    frames = {
        "mom_63": skip_month_momentum(closes, 63, 21),
        "mom_126": skip_month_momentum(closes, 126, 21),
        "mom_504": skip_month_momentum(closes, 504, 21),
        "rev_5": reversal(closes),
        "vol_63": volatility(closes),
        "rsi_14": rsi(closes),
        "beta_63": beta(closes),
    }
    panel = pd.concat({name: frame.where(members) for name, frame in frames.items()}, axis=1)
    panel.columns = [f"{name}_{ticker}" for name, ticker in panel.columns]
    panel.to_csv(os.path.join(PANEL, "features.csv"))
    forward_return(closes, horizon).to_csv(os.path.join(PANEL, "labels.csv"))
    return panel


if __name__ == "__main__":
    print(build().shape)
