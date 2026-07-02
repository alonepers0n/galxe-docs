# Bybit Trading Strategy

Модульный фреймворк для разработки, бэктеста и запуска торговых стратегий на [Bybit](https://www.bybit.com).

## Возможности

- **Стратегия EMA + RSI** — пересечение быстрой/медленной EMA с фильтром RSI
- **Бэктест** на исторических свечах (публичный API, ключи не нужны)
- **Live / paper trading** через Bybit testnet
- **Риск-менеджмент** — размер позиции, стоп-лосс, тейк-профит

## Быстрый старт

```bash
cd bybit-trading
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Бэктест (без API ключей)
python src/main.py backtest --candles 2000 -v

# Офлайн-бэктест на синтетических данных
python src/main.py backtest --sample --candles 2000

# Paper trading на testnet
cp .env.example .env
# Заполните BYBIT_API_KEY и BYBIT_API_SECRET с testnet.bybit.com
python src/main.py live --once
```

## Настройка

Параметры в `config/settings.yaml`:

| Параметр | Описание |
|----------|----------|
| `symbol` | Торговая пара (BTCUSDT, ETHUSDT, …) |
| `interval` | Таймфрейм: 1, 5, 15, 60, 240, D |
| `strategy.fast_ema` / `slow_ema` | Периоды EMA |
| `strategy.rsi_oversold` / `overbought` | Зоны RSI |
| `risk.stop_loss_pct` | Стоп-лосс % |
| `risk.take_profit_pct` | Тейк-профит % |

## Логика стратегии

```
Long:  EMA(9) пересекает EMA(21) снизу вверх  +  RSI < 65
Short: EMA(9) пересекает EMA(21) сверху вниз  +  RSI > 35
Выход: обратное пересечение EMA или SL/TP
```

## Структура проекта

```
bybit-trading/
├── config/settings.yaml    # настройки
├── src/
│   ├── bybit_client.py     # API Bybit (pybit)
│   ├── indicators.py       # EMA, RSI
│   ├── strategies/         # торговые стратегии
│   ├── risk_manager.py     # риск-менеджмент
│   ├── backtester.py       # бэктест
│   ├── live_trader.py      # live торговля
│   └── main.py             # CLI
└── requirements.txt
```

## Добавление своей стратегии

1. Создайте класс, наследующий `BaseStrategy` в `src/strategies/`
2. Реализуйте `prepare()` и `evaluate()`
3. Зарегистрируйте в `create_strategy()`

## Важно

- Сначала тестируйте на **testnet** (`BYBIT_TESTNET=true`)
- Бэктест не гарантирует будущую прибыль
- Используйте только те средства, которые готовы потерять
- API ключи храните в `.env`, не коммитьте в git

## Следующие шаги

- [ ] WebSocket для real-time данных
- [ ] Trailing stop
- [ ] Дополнительные стратегии (Bollinger, MACD)
- [ ] Telegram-уведомления
- [ ] Оптимизация параметров (grid search)
