import pandas as pd

from src.indicators import ema, rsi, add_ema_rsi_indicators


def test_ema_length():
    s = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0])
    result = ema(s, 3)
    assert len(result) == 5
    assert result.iloc[-1] > result.iloc[0]


def test_rsi_range():
    s = pd.Series([float(i) for i in range(1, 30)])
    result = rsi(s, 14)
    valid = result.dropna()
    assert (valid >= 0).all() and (valid <= 100).all()


def test_add_indicators():
    df = pd.DataFrame({
        "close": [100.0 + i for i in range(50)],
        "open": [100.0] * 50,
        "high": [101.0] * 50,
        "low": [99.0] * 50,
        "volume": [1.0] * 50,
    })
    result = add_ema_rsi_indicators(df, 9, 21, 14)
    assert "ema_fast" in result.columns
    assert "ema_slow" in result.columns
    assert "rsi" in result.columns
