import pandas as pd
import numpy as np

#simple moving average
def sma(data, window):
    return data.rolling(window).mean()

#exponential moving average
def ema(data, window):
    k = 2 / (window + 1)
    values = data.to_numpy()
    result = np.empty(len(values))
    result[0] = values[0]
    for i in range(1, len(values)):
        result[i] = values[i] * k + result[i - 1] * (1 - k)
    return pd.Series(result, index=data.index)

#relative strength index
def rsi(data, window=14):
    delta = data.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.rolling(window).mean()
    avg_loss = loss.rolling(window).mean()
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))

def returns(data):
    return data.pct_change()

def momentum(data, window=20):
    return data.pct_change(periods=window)

def log_returns(data):
    return np.log(data / data.shift(1))
