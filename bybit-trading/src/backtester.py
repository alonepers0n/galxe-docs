from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

import pandas as pd

from .config import AppConfig
from .risk_manager import RiskManager
from .strategies.base import BaseStrategy, Signal
from .strategies.ema_rsi import create_strategy


@dataclass
class Trade:
    side: str
    entry_price: float
    exit_price: float
    qty: float
    entry_time: datetime
    exit_time: datetime
    pnl: float
    pnl_pct: float
    reason: str


@dataclass
class BacktestResult:
    trades: list[Trade] = field(default_factory=list)
    equity_curve: list[float] = field(default_factory=list)
    initial_balance: float = 0.0
    final_balance: float = 0.0
    total_return_pct: float = 0.0
    win_rate: float = 0.0
    max_drawdown_pct: float = 0.0
    total_trades: int = 0

    def summary(self) -> str:
        winners = sum(1 for t in self.trades if t.pnl > 0)
        return (
            f"\n{'='*50}\n"
            f"  Результаты бэктеста\n"
            f"{'='*50}\n"
            f"  Сделок:          {self.total_trades}\n"
            f"  Win rate:        {self.win_rate:.1f}%\n"
            f"  Нач. баланс:     ${self.initial_balance:,.2f}\n"
            f"  Конеч. баланс:   ${self.final_balance:,.2f}\n"
            f"  Доходность:      {self.total_return_pct:+.2f}%\n"
            f"  Max drawdown:    {self.max_drawdown_pct:.2f}%\n"
            f"  Прибыльных:      {winners}/{self.total_trades}\n"
            f"{'='*50}"
        )


class Backtester:
    def __init__(self, config: AppConfig, strategy: BaseStrategy | None = None):
        self.config = config
        self.strategy = strategy or create_strategy(
            config.strategy.name, config.strategy, config.risk
        )
        self.risk_manager = RiskManager(config.risk)

    def run(self, df: pd.DataFrame) -> BacktestResult:
        data = self.strategy.prepare(df)
        balance = self.config.backtest.initial_balance
        equity_curve = [balance]
        trades: list[Trade] = []

        position_side: str | None = None
        entry_price = 0.0
        qty = 0.0
        stop_loss: float | None = None
        take_profit: float | None = None
        entry_time: datetime | None = None
        fee_rate = self.config.backtest.fee_pct / 100
        slippage = self.config.backtest.slippage_pct / 100

        warmup = max(self.config.strategy.slow_ema, self.config.strategy.rsi_period) + 2

        for i in range(warmup, len(data)):
            window = data.iloc[: i + 1]
            candle = data.iloc[i]
            price = float(candle["close"])
            ts = candle["datetime"] if "datetime" in candle else pd.Timestamp(candle["timestamp"], unit="ms")

            # Проверка SL/TP
            if position_side:
                exit_reason = self.risk_manager.check_stop_take(
                    position_side, entry_price, price, stop_loss, take_profit
                )
                if exit_reason:
                    exit_price = price * (1 - slippage if position_side == "Buy" else 1 + slippage)
                    if position_side == "Buy":
                        pnl = (exit_price - entry_price) * qty
                    else:
                        pnl = (entry_price - exit_price) * qty
                    fee = (entry_price + exit_price) * qty * fee_rate
                    pnl -= fee
                    balance += pnl
                    trades.append(
                        Trade(
                            side=position_side,
                            entry_price=entry_price,
                            exit_price=exit_price,
                            qty=qty,
                            entry_time=entry_time,
                            exit_time=ts,
                            pnl=pnl,
                            pnl_pct=(pnl / (entry_price * qty)) * 100 if qty else 0,
                            reason=exit_reason,
                        )
                    )
                    position_side = None
                    equity_curve.append(balance)
                    continue

            result = self.strategy.evaluate(window, position_side)

            if position_side and result.signal in (Signal.CLOSE_LONG, Signal.CLOSE_SHORT):
                exit_price = price * (1 - slippage if position_side == "Buy" else 1 + slippage)
                if position_side == "Buy":
                    pnl = (exit_price - entry_price) * qty
                else:
                    pnl = (entry_price - exit_price) * qty
                fee = (entry_price + exit_price) * qty * fee_rate
                pnl -= fee
                balance += pnl
                trades.append(
                    Trade(
                        side=position_side,
                        entry_price=entry_price,
                        exit_price=exit_price,
                        qty=qty,
                        entry_time=entry_time,
                        exit_time=ts,
                        pnl=pnl,
                        pnl_pct=(pnl / (entry_price * qty)) * 100 if qty else 0,
                        reason=result.reason,
                    )
                )
                position_side = None

            elif not position_side and result.signal == Signal.BUY:
                entry_price = price * (1 + slippage)
                stop_loss = result.stop_loss
                take_profit = result.take_profit
                size = self.risk_manager.calculate_position_size(
                    balance, entry_price, stop_loss or entry_price * 0.985, self.config.leverage
                )
                if size.qty > 0:
                    qty = size.qty
                    position_side = "Buy"
                    entry_time = ts
                    balance -= entry_price * qty * fee_rate

            elif not position_side and result.signal == Signal.SELL:
                entry_price = price * (1 - slippage)
                stop_loss = result.stop_loss
                take_profit = result.take_profit
                size = self.risk_manager.calculate_position_size(
                    balance, entry_price, stop_loss or entry_price * 1.015, self.config.leverage
                )
                if size.qty > 0:
                    qty = size.qty
                    position_side = "Sell"
                    entry_time = ts
                    balance -= entry_price * qty * fee_rate

            equity_curve.append(balance + self._unrealized_pnl(position_side, entry_price, qty, price))

        # Закрыть открытую позицию в конце
        if position_side and len(data) > 0:
            last = data.iloc[-1]
            price = float(last["close"])
            ts = last["datetime"] if "datetime" in last else pd.Timestamp(last["timestamp"], unit="ms")
            exit_price = price
            if position_side == "Buy":
                pnl = (exit_price - entry_price) * qty
            else:
                pnl = (entry_price - exit_price) * qty
            fee = (entry_price + exit_price) * qty * fee_rate
            pnl -= fee
            balance += pnl
            trades.append(
                Trade(
                    side=position_side,
                    entry_price=entry_price,
                    exit_price=exit_price,
                    qty=qty,
                    entry_time=entry_time,
                    exit_time=ts,
                    pnl=pnl,
                    pnl_pct=(pnl / (entry_price * qty)) * 100 if qty else 0,
                    reason="end_of_data",
                )
            )

        return self._build_result(trades, equity_curve, balance)

    @staticmethod
    def _unrealized_pnl(side: str | None, entry: float, qty: float, price: float) -> float:
        if not side or qty == 0:
            return 0.0
        if side == "Buy":
            return (price - entry) * qty
        return (entry - price) * qty

    @staticmethod
    def _build_result(trades: list[Trade], equity: list[float], final_balance: float) -> BacktestResult:
        initial = equity[0] if equity else 0
        peak = initial
        max_dd = 0.0
        for e in equity:
            peak = max(peak, e)
            dd = (peak - e) / peak * 100 if peak > 0 else 0
            max_dd = max(max_dd, dd)

        winners = sum(1 for t in trades if t.pnl > 0)
        win_rate = (winners / len(trades) * 100) if trades else 0.0
        ret = ((final_balance - initial) / initial * 100) if initial else 0.0

        return BacktestResult(
            trades=trades,
            equity_curve=equity,
            initial_balance=initial,
            final_balance=final_balance,
            total_return_pct=ret,
            win_rate=win_rate,
            max_drawdown_pct=max_dd,
            total_trades=len(trades),
        )
