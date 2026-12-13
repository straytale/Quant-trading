"""產生確定性範例行情 data/sample.csv（250 個交易日，可重現）。

價格由確定性公式產生（趨勢 + 兩段正弦波 + 偽隨機擾動），
不使用亂數種子以外的隨機來源；同一版本 Python 下重跑得到相同檔案。
用途僅為讓範例與測試可重現，**不是真實行情**，不可用於任何投資判斷。

公式（t = 第 t 個交易日，從 0 起）：
    close_t = 100 * exp(0.0006*t + 0.06*sin(t/11) + 0.025*sin(t/3.7 + 1.3))
    open_t  = close_{t-1} * (1 + 0.002*sin(t*1.7))，t=0 時 open=close
    high_t  = max(open, close) * 1.004
    low_t   = min(open, close) * 0.996
    volume  = 1_000_000 + 300_000 * (1 + sin(t/5))（取整）
日期：自 2024-01-02 起的平日（跳過週六日，不處理國定假日）。
"""

from __future__ import annotations

import csv
import math
from datetime import date, timedelta
from pathlib import Path

START = date(2024, 1, 2)
DAYS = 250


def business_days(start: date, count: int) -> list[date]:
    days: list[date] = []
    current = start
    while len(days) < count:
        if current.weekday() < 5:
            days.append(current)
        current += timedelta(days=1)
    return days


def main() -> None:
    out = Path(__file__).resolve().parent.parent / "data" / "sample.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    closes = [
        100.0 * math.exp(0.0006 * t + 0.06 * math.sin(t / 11) + 0.025 * math.sin(t / 3.7 + 1.3))
        for t in range(DAYS)
    ]
    with out.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["date", "open", "high", "low", "close", "volume"])
        for t, day in enumerate(business_days(START, DAYS)):
            close = closes[t]
            open_ = close if t == 0 else closes[t - 1] * (1 + 0.002 * math.sin(t * 1.7))
            high = max(open_, close) * 1.004
            low = min(open_, close) * 0.996
            volume = int(1_000_000 + 300_000 * (1 + math.sin(t / 5)))
            writer.writerow(
                [
                    day.isoformat(),
                    f"{open_:.2f}",
                    f"{high:.2f}",
                    f"{low:.2f}",
                    f"{close:.2f}",
                    volume,
                ]
            )
    print(f"Wrote {DAYS} rows to {out}")


if __name__ == "__main__":
    main()
