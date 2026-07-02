from __future__ import annotations

import logging
import time
from datetime import datetime, timezone

from .bybit_client import BybitClient
from .config import AppConfig
from .risk_manager import RiskManager
from .strategies.base import Signal
from .strategies.ema_rsi import create_strategy

logger = logging.getLogger(__name__)


class LiveTrader:
    """Запуск стратегии на testnet/mainnet (один цикл за вызов)."""

    def __init__(self, config: AppConfig):
        self.config = config
        self.client = BybitClient(config)
        self.strategy = create_strategy(config.strategy.name, config.strategy, config.risk)
        self.risk_manager = RiskManager(config.risk)

    def run_once(self) -> dict:
        df = self.client.fetch_klines(limit=200)
        if df.empty:
            return {"status": "error", "message": "не удалось получить свечи"}

        data = self.strategy.prepare(df)
        position = self.client.get_position()
        position_side = position["side"] if position else None

        result = self.strategy.evaluate(data, position_side)
        price = float(data.iloc[-1]["close"])
        now = datetime.now(timezone.utc).isoformat()

        log_entry = {
            "time": now,
            "symbol": self.config.symbol,
            "price": price,
            "signal": result.signal.value,
            "reason": result.reason,
            "position": position_side,
        }

        if not self.config.api_key:
            log_entry["status"] = "dry_run"
            logger.info("DRY RUN: %s", log_entry)
            return log_entry

        self.client.set_leverage()

        if position_side:
            exit_reason = self.risk_manager.check_stop_take(
                position_side,
                float(position["avgPrice"]),
                price,
                result.stop_loss,
                result.take_profit,
            )
            if exit_reason or result.signal in (Signal.CLOSE_LONG, Signal.CLOSE_SHORT):
                qty = float(position["size"])
                close_side = "Sell" if position_side == "Buy" else "Buy"
                order = self.client.place_market_order(close_side, qty, reduce_only=True)
                log_entry["action"] = f"close_{exit_reason or result.reason}"
                log_entry["order"] = order
                return log_entry

        if not position_side and result.signal in (Signal.BUY, Signal.SELL):
            balance = self.client.get_balance()
            side = "Buy" if result.signal == Signal.BUY else "Sell"
            sl = result.stop_loss or (
                price * (1 - self.config.risk.stop_loss_pct / 100)
                if side == "Buy"
                else price * (1 + self.config.risk.stop_loss_pct / 100)
            )
            size = self.risk_manager.calculate_position_size(balance, price, sl, self.config.leverage)
            if size.qty > 0:
                order = self.client.place_market_order(side, size.qty)
                log_entry["action"] = f"open_{side.lower()}"
                log_entry["qty"] = size.qty
                log_entry["order"] = order
                return log_entry

        log_entry["status"] = "no_action"
        logger.info("%s", log_entry)
        return log_entry

    def run_loop(self, interval_seconds: int = 60) -> None:
        logger.info("Запуск торгового цикла каждые %d сек. Ctrl+C для остановки.", interval_seconds)
        while True:
            try:
                self.run_once()
            except Exception:
                logger.exception("Ошибка в торговом цикле")
            time.sleep(interval_seconds)
