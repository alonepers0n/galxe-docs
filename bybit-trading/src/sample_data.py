"""Генерация синтетических OHLCV данных для офлайн-бэктеста."""

from __future__ import annotations

import numpy as np
import pandas as pd


def generate_sample_ohlcv(
    candles: int = 2000,
    start_price: float = 65000.0,
    seed: int = 42,
) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    returns = rng.normal(0.0001, 0.008, candles)
    closes = start_price * np.cumprod(1 + returns)

    rows = []
    ts = 1_700_000_000_000  # ms
    interval_ms = 15 * 60 * 1000

    for i, close in enumerate(closes):
        open_ = closes[i - 1] if i > 0 else close
        high = max(open_, close) * (1 + abs(rng.normal(0, 0.002)))
        low = min(open_, close) * (1 - abs(rng.normal(0, 0.002)))
        volume = float(rng.uniform(50, 500))
        rows.append({
            "timestamp": ts + i * interval_ms,
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "volume": volume,
            "turnover": volume * close,
        })

    df = pd.DataFrame(rows)
    df["datetime"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    return df
