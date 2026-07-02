from __future__ import annotations

import pandas as pd


def ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False).mean()


def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, pd.NA)
    return 100 - (100 / (1 + rs))


def add_ema_rsi_indicators(
    df: pd.DataFrame,
    fast_ema: int,
    slow_ema: int,
    rsi_period: int,
) -> pd.DataFrame:
    result = df.copy()
    result["ema_fast"] = ema(result["close"], fast_ema)
    result["ema_slow"] = ema(result["close"], slow_ema)
    result["rsi"] = rsi(result["close"], rsi_period)
    return result
