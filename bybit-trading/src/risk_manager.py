from __future__ import annotations

from dataclasses import dataclass

from .config import RiskConfig


@dataclass
class PositionSize:
    qty: float
    notional: float
    risk_amount: float


class RiskManager:
    def __init__(self, config: RiskConfig):
        self.config = config

    def calculate_position_size(
        self,
        balance: float,
        entry_price: float,
        stop_loss_price: float,
        leverage: int = 1,
    ) -> PositionSize:
        if balance <= 0 or entry_price <= 0:
            return PositionSize(0.0, 0.0, 0.0)

        risk_amount = balance * (self.config.risk_per_trade_pct / 100)
        stop_distance = abs(entry_price - stop_loss_price)
        if stop_distance == 0:
            return PositionSize(0.0, 0.0, 0.0)

        # qty так, чтобы потеря при стопе ≈ risk_amount
        qty = risk_amount / stop_distance
        notional = qty * entry_price

        max_notional = balance * (self.config.max_position_pct / 100) * leverage
        if notional > max_notional:
            qty = max_notional / entry_price
            notional = max_notional

        return PositionSize(qty=round(qty, 6), notional=notional, risk_amount=risk_amount)

    def check_stop_take(
        self,
        side: str,
        entry_price: float,
        current_price: float,
        stop_loss: float | None,
        take_profit: float | None,
    ) -> str | None:
        if side == "Buy":
            if stop_loss and current_price <= stop_loss:
                return "stop_loss"
            if take_profit and current_price >= take_profit:
                return "take_profit"
        elif side == "Sell":
            if stop_loss and current_price >= stop_loss:
                return "stop_loss"
            if take_profit and current_price <= take_profit:
                return "take_profit"
        return None
