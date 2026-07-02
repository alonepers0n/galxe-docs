#!/usr/bin/env python3
"""
Разбор кейса инфлюенсера: шорт от EMA.

Использование:
  python scripts/analyze_case.py                    # Bybit API (нужен доступ)
  python scripts/analyze_case.py --csv candles.csv  # офлайн из TradingView/Bybit
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.bybit_client import BybitClient
from src.config import load_config
from src.indicators import ema

DEFAULT_EMAS = [5, 7, 9, 13, 21, 34, 50, 99]


def load_csv(path: str) -> pd.DataFrame:
    """CSV из TradingView или Bybit export."""
    df = pd.read_csv(path)
    cols = {c.lower(): c for c in df.columns}

    # TradingView format: time, open, high, low, close
    if "time" in cols:
        df = df.rename(columns={
            cols.get("time", "time"): "datetime",
            cols.get("open", "open"): "open",
            cols.get("high", "high"): "high",
            cols.get("low", "low"): "low",
            cols.get("close", "close"): "close",
        })
        df["datetime"] = pd.to_datetime(df["datetime"], utc=True)
    elif "timestamp" in cols or "Timestamp" in df.columns:
        ts_col = cols.get("timestamp", "Timestamp")
        df["datetime"] = pd.to_datetime(df[ts_col], unit="ms", utc=True)
    elif "datetime" in cols:
        df["datetime"] = pd.to_datetime(df[cols["datetime"]], utc=True)

    for col in ("open", "high", "low", "close"):
        if col not in df.columns and col.capitalize() in df.columns:
            df[col] = df[col.capitalize()]

    return df.sort_values("datetime").reset_index(drop=True)


def add_emas(df: pd.DataFrame, periods: list[int]) -> pd.DataFrame:
    out = df.copy()
    for p in periods:
        out[f"ema_{p}"] = ema(out["close"], p)
    return out


def score_ema_touch(row: pd.Series, ema_col: str) -> float:
    ema_val = row[ema_col]
    if pd.isna(ema_val) or ema_val == 0:
        return float("inf")
    return abs(row["high"] - ema_val) / ema_val * 100


def find_rejection_shorts(
    df: pd.DataFrame,
    ema_period: int,
    downtrend_bars: int = 5,
) -> pd.DataFrame:
    """
    Паттерн инфлюенсера: нисходящий тренд → зелёный отскок → high касается EMA → шорт.
    """
    col = f"ema_{ema_period}"
    signals = []

    for i in range(downtrend_bars + 2, len(df)):
        window = df.iloc[i - downtrend_bars : i]
        curr = df.iloc[i]
        prev = df.iloc[i - 1]

        # Предшествующий downtrend: большинство свечей медвежьи или lower highs
        bearish_count = (window["close"] < window["open"]).sum()
        if bearish_count < downtrend_bars // 2:
            continue

        ema_val = curr[col]
        if pd.isna(ema_val):
            continue

        # Зелёный отскок (текущая или предыдущая свеча)
        bounce = curr["close"] > curr["open"] or prev["close"] > prev["open"]
        if not bounce:
            continue

        # High касается EMA сверху (цена подошла к EMA снизу в коррекции)
        touch_pct = abs(curr["high"] - ema_val) / ema_val * 100
        if touch_pct > 0.5:  # допуск 0.5%
            continue

        # Цена ниже более медленных EMA (медвежий контекст)
        slow_ema = curr.get(f"ema_21", ema_val)
        if curr["close"] > slow_ema:
            continue

        signals.append({
            "datetime": curr["datetime"],
            "high": curr["high"],
            "close": curr["close"],
            f"ema_{ema_period}": ema_val,
            "touch_error_pct": touch_pct,
            "entry_zone": curr["high"],
        })

    return pd.DataFrame(signals)


def analyze_entry_at_price(
    df: pd.DataFrame,
    entry_price: float,
    ema_periods: list[int],
    tolerance_pct: float = 1.0,
) -> pd.DataFrame:
    df = add_emas(df, ema_periods)
    tol = entry_price * tolerance_pct / 100

    near = df[(df["high"] >= entry_price - tol) & (df["high"] <= entry_price + tol)].copy()
    if near.empty:
        near = df.assign(dist=(df["high"] - entry_price).abs()).nsmallest(15, "dist")

    rows = []
    for _, row in near.iterrows():
        scores = {p: score_ema_touch(row, f"ema_{p}") for p in ema_periods}
        best = min(scores, key=scores.get)
        rows.append({
            "datetime": row["datetime"],
            "high": row["high"],
            "low": row["low"],
            "close": row["close"],
            "bearish": row["close"] < row["open"],
            "best_ema": best,
            "touch_pct": scores[best],
            "ema7_pct": scores.get(7),
            **{f"ema{p}": row[f"ema_{p}"] for p in ema_periods},
        })
    return pd.DataFrame(rows).sort_values("touch_pct")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbol", default="HAEDALUSDT")
    parser.add_argument("--entry", type=float, default=0.02181)
    parser.add_argument("--interval", default="60")
    parser.add_argument("--csv", help="Путь к CSV со свечами")
    parser.add_argument("--ema", type=int, default=7, help="EMA для поиска паттерна")
    args = parser.parse_args()

    print(f"\n{'='*60}")
    print(f"  Кейс: SHORT {args.symbol} | вход ~{args.entry} | TF={args.interval}")
    print(f"{'='*60}\n")

    if args.csv:
        df = load_csv(args.csv)
    else:
        try:
            client = BybitClient(load_config())
            df = client.fetch_klines_history(500, args.symbol, args.interval)
        except Exception as exc:
            print(f"API недоступен: {exc}")
            print("\nЭкспортируйте 1h свечи из TradingView/Bybit в CSV и запустите:")
            print(f"  python scripts/analyze_case.py --csv your_candles.csv --entry {args.entry}")
            sys.exit(1)

    print(f"Свечей: {len(df)} | {df['datetime'].iloc[0]} — {df['datetime'].iloc[-1]}\n")

    # 1. Поиск по цене входа
    print("--- 1. Свечи с high ≈ цене входа ---\n")
    matches = analyze_entry_at_price(df, args.entry, DEFAULT_EMAS)
    if not matches.empty:
        print(matches[["datetime", "high", "close", "bearish", "best_ema", "touch_pct", "ema7_pct"]].head(8).to_string(index=False))
        top = matches.iloc[0]
        print(f"\n  Лучшее совпадение EMA: {int(top['best_ema'])} (ошибка {top['touch_pct']:.3f}%)")
        print(f"  EMA7 ошибка: {top['ema7_pct']:.3f}%")

    # 2. Поиск по паттерну
    print(f"\n--- 2. Паттерн: отскок + касание EMA{args.ema} в downtrend ---\n")
    df_ema = add_emas(df, DEFAULT_EMAS)
    patterns = find_rejection_shorts(df_ema, args.ema)
    if not patterns.empty:
        near_entry = patterns[
            (patterns["high"] >= args.entry * 0.99) & (patterns["high"] <= args.entry * 1.01)
        ]
        print(f"Всего сигналов EMA{args.ema}: {len(patterns)}")
        print(f"В зоне входа {args.entry}: {len(near_entry)}")
        if not near_entry.empty:
            print(near_entry.to_string(index=False))
    else:
        print("Паттерн не найден на этом периоде")


if __name__ == "__main__":
    main()
