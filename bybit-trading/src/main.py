#!/usr/bin/env python3
"""Точка входа: бэктест или live/paper торговля на Bybit."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

# Добавляем корень проекта в PYTHONPATH
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.backtester import Backtester
from src.bybit_client import BybitClient
from src.config import load_config
from src.live_trader import LiveTrader
from src.sample_data import generate_sample_ohlcv


def setup_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def cmd_backtest(args: argparse.Namespace) -> None:
    config = load_config(args.config)

    if args.sample:
        print(f"Генерация {args.candles} синтетических свечей...")
        df = generate_sample_ohlcv(candles=args.candles)
    else:
        client = BybitClient(config)
        print(f"Загрузка {args.candles} свечей {config.symbol} ({config.interval}m)...")
        try:
            df = client.fetch_klines_history(total_candles=args.candles)
        except Exception as exc:
            print(f"Не удалось загрузить данные с Bybit: {exc}")
            print("Используйте --sample для офлайн-бэктеста.")
            sys.exit(1)

    if df.empty:
        print("Ошибка: нет данных для бэктеста")
        sys.exit(1)

    print(f"Период: {df['datetime'].iloc[0]} — {df['datetime'].iloc[-1]}")
    backtester = Backtester(config)
    result = backtester.run(df)
    print(result.summary())

    if args.verbose and result.trades:
        print("\nПоследние 5 сделок:")
        for t in result.trades[-5:]:
            print(
                f"  {t.side} {t.qty:.4f} @ {t.entry_price:.2f} → {t.exit_price:.2f} "
                f"PnL: {t.pnl:+.2f} ({t.reason})"
            )


def cmd_live(args: argparse.Namespace) -> None:
    config = load_config(args.config)
    trader = LiveTrader(config)
    if args.once:
        result = trader.run_once()
        print(result)
    else:
        trader.run_loop(interval_seconds=args.interval)


def main() -> None:
    parser = argparse.ArgumentParser(description="Bybit Trading Strategy")
    parser.add_argument("-c", "--config", help="Путь к settings.yaml")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    bt = sub.add_parser("backtest", help="Бэктест на исторических данных")
    bt.add_argument("--candles", type=int, default=2000, help="Количество свечей")
    bt.add_argument("--sample", action="store_true", help="Синтетические данные (офлайн)")
    bt.set_defaults(func=cmd_backtest)

    live = sub.add_parser("live", help="Live/paper торговля")
    live.add_argument("--once", action="store_true", help="Один цикл без цикла")
    live.add_argument("--interval", type=int, default=60, help="Интервал цикла (сек)")
    live.set_defaults(func=cmd_live)

    args = parser.parse_args()
    setup_logging(args.verbose)
    args.func(args)


if __name__ == "__main__":
    main()
