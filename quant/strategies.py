"""策略庫：統一介面為「輸入行情序列，輸出目標權重序列」。

權重序列 ``weights[i]`` 表示在第 i 日收盤後決定的目標部位比例
（0.0–1.0），回測引擎會讓它在第 i+1 日開盤生效（防未來函數）。
定期定額（DCA）是現金流型策略、不適用權重模型，另提供
``dca_backtest`` 直接計算累積股數與成本。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Optional, Sequence

from .backtest import DEFAULT_FEE_RATE
from .data import Bar


def sma(values: Sequence[float], window: int) -> list[Optional[float]]:
    """簡單移動平均；資料不足 window 筆的位置回傳 None。"""
    if window < 1:
        raise ValueError("window 必須 >= 1")
    out: list[Optional[float]] = []
    running = 0.0
    for i, value in enumerate(values):
        running += value
        if i >= window:
            running -= values[i - window]
        out.append(running / window if i >= window - 1 else None)
    return out


def buy_and_hold(bars: Sequence[Bar]) -> list[float]:
    """買入持有基準：目標權重恆為 1.0。

    注意回測引擎的 t+1 規則同樣適用：第 0 日的訊號在第 1 日開盤
    才買入，因此第 0→1 日的漲跌不計入。這是刻意的一致性取捨，
    讓基準與其他策略在同一時序規則下比較。
    """
    return [1.0] * len(bars)


def ma_crossover(bars: Sequence[Bar], fast: int = 5, slow: int = 20) -> list[float]:
    """均線交叉：快線在慢線之上時全倉持有，否則全倉現金。

    第 i 日的權重只使用截至第 i 日收盤為止的資料；慢線資料不足
    （i < slow-1）時權重為 0。引擎會讓訊號在次日開盤生效。
    """
    if fast < 1 or slow < 1:
        raise ValueError("fast 與 slow 必須 >= 1")
    if fast >= slow:
        raise ValueError("fast 必須小於 slow")
    closes = [bar.close for bar in bars]
    fast_ma = sma(closes, fast)
    slow_ma = sma(closes, slow)
    weights: list[float] = []
    for f, s in zip(fast_ma, slow_ma):
        weights.append(1.0 if (f is not None and s is not None and f > s) else 0.0)
    return weights


@dataclass
class DcaResult:
    total_invested: float
    total_shares: float
    avg_cost: float  # 含費用的每股平均成本
    final_value: float
    total_return: float
    purchases: list[tuple[date, float, float]] = field(default_factory=list)
    equity_curve: list[tuple[date, float]] = field(default_factory=list)


def dca_backtest(
    bars: Sequence[Bar],
    amount: float = 10_000.0,
    interval: int = 21,
    fee_rate: float = DEFAULT_FEE_RATE,
) -> DcaResult:
    """定期定額：每隔 ``interval`` 個交易日投入固定金額 ``amount``。

    - 買入時點：第 0、interval、2*interval、… 根行情，以**當日收盤價**
      成交（定期定額是排程型買入、非訊號型，故不套用 t+1 規則；
      以收盤價成交是常見的近似，實際下單價會有差異）。
    - 費用：每筆投入先扣 ``fee_rate`` 比例費用，剩餘金額換股；
      ``avg_cost`` 以含費總投入 / 累積股數計算。
    - 允許小數股。
    """
    if not bars:
        raise ValueError("DCA 至少需要 1 根行情")
    if amount <= 0:
        raise ValueError("amount 必須為正數")
    if interval < 1:
        raise ValueError("interval 必須 >= 1")
    if fee_rate < 0 or fee_rate >= 1:
        raise ValueError("fee_rate 必須介於 0（含）與 1（不含）之間")

    shares = 0.0
    invested = 0.0
    purchases: list[tuple[date, float, float]] = []
    curve: list[tuple[date, float]] = []
    for i, bar in enumerate(bars):
        if i % interval == 0:
            bought = amount * (1.0 - fee_rate) / bar.close
            shares += bought
            invested += amount
            purchases.append((bar.date, bar.close, bought))
        curve.append((bar.date, shares * bar.close))

    final_value = shares * bars[-1].close
    return DcaResult(
        total_invested=invested,
        total_shares=shares,
        avg_cost=(invested / shares) if shares > 0 else 0.0,
        final_value=final_value,
        total_return=(final_value / invested - 1.0) if invested > 0 else 0.0,
        purchases=purchases,
        equity_curve=curve,
    )
