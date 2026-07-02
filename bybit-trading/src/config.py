from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from dotenv import load_dotenv


@dataclass
class StrategyConfig:
    name: str = "ema_rsi"
    fast_ema: int = 9
    slow_ema: int = 21
    rsi_period: int = 14
    rsi_oversold: float = 35.0
    rsi_overbought: float = 65.0


@dataclass
class RiskConfig:
    risk_per_trade_pct: float = 1.0
    stop_loss_pct: float = 1.5
    take_profit_pct: float = 3.0
    max_position_pct: float = 20.0
    trailing_stop_pct: float = 0.0


@dataclass
class BacktestConfig:
    initial_balance: float = 10000.0
    fee_pct: float = 0.055
    slippage_pct: float = 0.02


@dataclass
class AppConfig:
    symbol: str = "BTCUSDT"
    category: str = "linear"
    interval: str = "15"
    leverage: int = 5
    strategy: StrategyConfig = field(default_factory=StrategyConfig)
    risk: RiskConfig = field(default_factory=RiskConfig)
    backtest: BacktestConfig = field(default_factory=BacktestConfig)
    api_key: str = ""
    api_secret: str = ""
    testnet: bool = True


def load_config(config_path: str | Path | None = None) -> AppConfig:
    load_dotenv()

    root = Path(__file__).resolve().parent.parent
    path = Path(config_path) if config_path else root / "config" / "settings.yaml"

    data: dict = {}
    if path.exists():
        with path.open(encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}

    strategy_data = data.get("strategy", {})
    risk_data = data.get("risk", {})
    backtest_data = data.get("backtest", {})

    return AppConfig(
        symbol=data.get("symbol", "BTCUSDT"),
        category=data.get("category", "linear"),
        interval=str(data.get("interval", "15")),
        leverage=int(data.get("leverage", 5)),
        strategy=StrategyConfig(**{k: strategy_data[k] for k in StrategyConfig.__dataclass_fields__ if k in strategy_data}),
        risk=RiskConfig(**{k: risk_data[k] for k in RiskConfig.__dataclass_fields__ if k in risk_data}),
        backtest=BacktestConfig(**{k: backtest_data[k] for k in BacktestConfig.__dataclass_fields__ if k in backtest_data}),
        api_key=os.getenv("BYBIT_API_KEY", ""),
        api_secret=os.getenv("BYBIT_API_SECRET", ""),
        testnet=os.getenv("BYBIT_TESTNET", "true").lower() in ("1", "true", "yes"),
    )
