from __future__ import annotations

import pandas as pd

from ..config import StrategyConfig, RiskConfig
from ..indicators import add_ema_rsi_indicators
from .base import BaseStrategy, Signal, StrategyResult


class EmaRsiStrategy(BaseStrategy):
    """
    Стратегия пересечения EMA с фильтром RSI.

    Long:  fast EMA пересекает slow EMA снизу вверх + RSI < overbought
    Short: fast EMA пересекает slow EMA сверху вниз + RSI > oversold
    """

    def __init__(self, strategy_config: StrategyConfig, risk_config: RiskConfig):
        self.cfg = strategy_config
        self.risk = risk_config

    def prepare(self, df: pd.DataFrame) -> pd.DataFrame:
        return add_ema_rsi_indicators(
            df,
            self.cfg.fast_ema,
            self.cfg.slow_ema,
            self.cfg.rsi_period,
        )

    def evaluate(self, df: pd.DataFrame, position_side: str | None = None) -> StrategyResult:
        if len(df) < max(self.cfg.slow_ema, self.cfg.rsi_period) + 2:
            return StrategyResult(Signal.HOLD, "недостаточно данных")

        # Используем предпоследнюю свечу (последняя может быть незакрытой)
        prev = df.iloc[-2]
        curr = df.iloc[-1]
        price = float(curr["close"])

        fast_prev, fast_curr = float(prev["ema_fast"]), float(curr["ema_fast"])
        slow_prev, slow_curr = float(prev["ema_slow"]), float(curr["ema_slow"])
        rsi_val = float(curr["rsi"])

        bullish_cross = fast_prev <= slow_prev and fast_curr > slow_curr
        bearish_cross = fast_prev >= slow_prev and fast_curr < slow_curr

        if position_side == "Buy":
            if bearish_cross:
                return StrategyResult(Signal.CLOSE_LONG, "медвежье пересечение EMA")
            return StrategyResult(Signal.HOLD, "удержание long")

        if position_side == "Sell":
            if bullish_cross:
                return StrategyResult(Signal.CLOSE_SHORT, "бычье пересечение EMA")
            return StrategyResult(Signal.HOLD, "удержание short")

        if bullish_cross and rsi_val < self.cfg.rsi_overbought:
            sl = price * (1 - self.risk.stop_loss_pct / 100)
            tp = price * (1 + self.risk.take_profit_pct / 100)
            return StrategyResult(
                Signal.BUY,
                f"бычье EMA cross, RSI={rsi_val:.1f}",
                stop_loss=sl,
                take_profit=tp,
            )

        if bearish_cross and rsi_val > self.cfg.rsi_oversold:
            sl = price * (1 + self.risk.stop_loss_pct / 100)
            tp = price * (1 - self.risk.take_profit_pct / 100)
            return StrategyResult(
                Signal.SELL,
                f"медвежье EMA cross, RSI={rsi_val:.1f}",
                stop_loss=sl,
                take_profit=tp,
            )

        return StrategyResult(Signal.HOLD, f"нет сигнала, RSI={rsi_val:.1f}")


def create_strategy(name: str, strategy_config: StrategyConfig, risk_config: RiskConfig) -> BaseStrategy:
    if name == "ema_rsi":
        return EmaRsiStrategy(strategy_config, risk_config)
    raise ValueError(f"Неизвестная стратегия: {name}")
