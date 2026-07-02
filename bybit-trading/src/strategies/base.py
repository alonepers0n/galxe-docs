from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum

import pandas as pd


class Signal(str, Enum):
    BUY = "buy"
    SELL = "sell"
    HOLD = "hold"
    CLOSE_LONG = "close_long"
    CLOSE_SHORT = "close_short"


@dataclass
class StrategyResult:
    signal: Signal
    reason: str
    stop_loss: float | None = None
    take_profit: float | None = None


class BaseStrategy(ABC):
    @abstractmethod
    def prepare(self, df: pd.DataFrame) -> pd.DataFrame:
        """Добавить индикаторы к DataFrame."""

    @abstractmethod
    def evaluate(self, df: pd.DataFrame, position_side: str | None = None) -> StrategyResult:
        """Оценить сигнал по последней закрытой свече."""
