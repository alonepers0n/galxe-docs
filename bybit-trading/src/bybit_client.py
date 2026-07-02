from __future__ import annotations

import time
from typing import Any

import pandas as pd
from pybit.unified_trading import HTTP

from .config import AppConfig


class BybitClient:
    """Обёртка над pybit для получения данных и торговли."""

    def __init__(self, config: AppConfig):
        self.config = config
        self._session: HTTP | None = None
        self._data_session: HTTP | None = None

    @property
    def session(self) -> HTTP:
        """Сессия для торговли (testnet/mainnet по конфигу)."""
        if self._session is None:
            kwargs: dict[str, Any] = {"testnet": self.config.testnet}
            if self.config.api_key and self.config.api_secret:
                kwargs["api_key"] = self.config.api_key
                kwargs["api_secret"] = self.config.api_secret
            self._session = HTTP(**kwargs)
        return self._session

    @property
    def data_session(self) -> HTTP:
        """Сессия для публичных данных — всегда mainnet (более стабильный доступ)."""
        if self._data_session is None:
            self._data_session = HTTP(testnet=False)
        return self._data_session

    def fetch_klines(
        self,
        symbol: str | None = None,
        interval: str | None = None,
        limit: int = 200,
        end_time_ms: int | None = None,
    ) -> pd.DataFrame:
        symbol = symbol or self.config.symbol
        interval = interval or self.config.interval

        params: dict[str, Any] = {
            "category": self.config.category,
            "symbol": symbol,
            "interval": interval,
            "limit": min(limit, 1000),
        }
        if end_time_ms:
            params["end"] = end_time_ms

        response = self.data_session.get_kline(**params)
        rows = response["result"]["list"]

        df = pd.DataFrame(
            rows,
            columns=["timestamp", "open", "high", "low", "close", "volume", "turnover"],
        )
        df = df.astype(
            {
                "timestamp": "int64",
                "open": float,
                "high": float,
                "low": float,
                "close": float,
                "volume": float,
                "turnover": float,
            }
        )
        df["datetime"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
        return df.sort_values("timestamp").reset_index(drop=True)

    def fetch_klines_history(
        self,
        total_candles: int = 1000,
        symbol: str | None = None,
        interval: str | None = None,
    ) -> pd.DataFrame:
        """Загрузить историю свечей пагинацией (до ~5000)."""
        symbol = symbol or self.config.symbol
        interval = interval or self.config.interval
        frames: list[pd.DataFrame] = []
        end_time: int | None = None
        remaining = total_candles

        while remaining > 0:
            batch_size = min(remaining, 1000)
            df = self.fetch_klines(symbol, interval, batch_size, end_time)
            if df.empty:
                break
            frames.append(df)
            end_time = int(df["timestamp"].iloc[0]) - 1
            remaining -= len(df)
            if len(df) < batch_size:
                break
            time.sleep(0.1)

        if not frames:
            return pd.DataFrame()

        result = pd.concat(frames, ignore_index=True)
        return result.drop_duplicates("timestamp").sort_values("timestamp").reset_index(drop=True)

    def get_balance(self, coin: str = "USDT") -> float:
        if not self.config.api_key:
            raise ValueError("API ключи не заданы. Укажите BYBIT_API_KEY и BYBIT_API_SECRET в .env")

        response = self.session.get_wallet_balance(accountType="UNIFIED", coin=coin)
        coins = response["result"]["list"][0]["coin"]
        for item in coins:
            if item["coin"] == coin:
                return float(item["walletBalance"])
        return 0.0

    def get_position(self, symbol: str | None = None) -> dict[str, Any] | None:
        symbol = symbol or self.config.symbol
        if not self.config.api_key:
            return None

        response = self.session.get_positions(
            category=self.config.category,
            symbol=symbol,
        )
        positions = response["result"]["list"]
        for pos in positions:
            if float(pos.get("size", 0)) > 0:
                return pos
        return None

    def set_leverage(self, leverage: int | None = None, symbol: str | None = None) -> None:
        if not self.config.api_key:
            return
        symbol = symbol or self.config.symbol
        leverage = leverage or self.config.leverage
        self.session.set_leverage(
            category=self.config.category,
            symbol=symbol,
            buyLeverage=str(leverage),
            sellLeverage=str(leverage),
        )

    def place_market_order(
        self,
        side: str,
        qty: float,
        symbol: str | None = None,
        reduce_only: bool = False,
    ) -> dict[str, Any]:
        symbol = symbol or self.config.symbol
        return self.session.place_order(
            category=self.config.category,
            symbol=symbol,
            side=side,
            orderType="Market",
            qty=str(qty),
            reduceOnly=reduce_only,
        )
