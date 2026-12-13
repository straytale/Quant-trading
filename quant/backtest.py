"""回測引擎：目標權重模型、防未來函數、績效指標。

模型與假設（寫明，避免誤讀結果）：

- **防未來函數**：策略在 t 日收盤後依「截至 t 日為止」的資料產生
  目標權重訊號，該訊號於 **t+1 日開盤價**成交。選開盤價而非收盤價，
  是因為 t 日收盤價在訊號產生當下即已知、無法再以該價格成交；
  次日開盤是訊號產生後第一個可實際成交的價格。
- **部位模型**：目標權重（0.0–1.0）模型。權重 1.0 = 全倉持有、
  0.0 = 全倉現金，中間值為部分持有。允許小數股（不做整股/整張取整），
  適合 ETF 與美股碎股情境的近似研究；台股整張限制未建模。
- **交易成本**：買賣各收 ``fee_rate``（預設 0.001 = 0.1%），
  以成交金額比例計。未建模滑價、買賣價差與稅（台股證交稅需自行
  併入 fee_rate 近似）。
- **指標定義**：
  - 總報酬 = 期末權益 / 期初資金 − 1。
  - CAGR：年數以日曆天數計，年數 = (末日 − 首日).days / 365.25；
    CAGR = (1 + 總報酬) ** (1 / 年數) − 1。資料少於 2 日或年數為 0 時回傳 0。
  - Sharpe ratio：日報酬率序列的超額報酬平均 / 樣本標準差（ddof=1）
    × sqrt(252)。無風險利率假設預設 0%/年（``risk_free_rate`` 參數，
    以年利率表示，日利率 = 年利率 / 252）。標準差為 0 時回傳 0。
  - 最大回撤：權益曲線任一高點到其後低點的最大跌幅（正值比例）。
  - 勝率：已平倉回合（部位由持有回到 0）中獲利回合的比例；
    期末未平倉部位不計入分母。無已平倉回合時回傳 0.0。
  - 交易次數：實際發生部位調整（成交金額非零）的次數。
"""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass, field
from datetime import date
from typing import Sequence

from .data import Bar

TRADING_DAYS_PER_YEAR = 252
DEFAULT_FEE_RATE = 0.001  # 0.1%，買賣各收
_EPS = 1e-12


@dataclass(frozen=True)
class Trade:
    """一筆部位調整紀錄。shares_delta 正為買入、負為賣出。"""

    date: date
    price: float
    shares_delta: float
    fee: float
    weight_after: float


@dataclass
class BacktestResult:
    initial_cash: float
    final_equity: float
    total_return: float
    cagr: float
    sharpe: float
    max_drawdown: float
    win_rate: float
    num_trades: int
    num_round_trips: int
    equity_curve: list[tuple[date, float]] = field(default_factory=list)
    trades: list[Trade] = field(default_factory=list)

    def metrics(self) -> dict[str, float]:
        return {
            "initial_cash": self.initial_cash,
            "final_equity": self.final_equity,
            "total_return": self.total_return,
            "cagr": self.cagr,
            "sharpe": self.sharpe,
            "max_drawdown": self.max_drawdown,
            "win_rate": self.win_rate,
            "num_trades": float(self.num_trades),
            "num_round_trips": float(self.num_round_trips),
        }


def _max_drawdown(equities: Sequence[float]) -> float:
    peak = -math.inf
    worst = 0.0
    for value in equities:
        peak = max(peak, value)
        if peak > 0:
            worst = max(worst, (peak - value) / peak)
    return worst


def _sharpe(equities: Sequence[float], risk_free_rate: float) -> float:
    if len(equities) < 3:
        return 0.0
    daily_rf = risk_free_rate / TRADING_DAYS_PER_YEAR
    excess = [
        equities[i] / equities[i - 1] - 1.0 - daily_rf
        for i in range(1, len(equities))
        if equities[i - 1] > 0
    ]
    if len(excess) < 2:
        return 0.0
    stdev = statistics.stdev(excess)
    if stdev <= _EPS:
        return 0.0
    return statistics.fmean(excess) / stdev * math.sqrt(TRADING_DAYS_PER_YEAR)


def _cagr(equities: Sequence[float], bars: Sequence[Bar]) -> float:
    if len(equities) < 2 or equities[0] <= 0:
        return 0.0
    days = (bars[-1].date - bars[0].date).days
    years = days / 365.25
    if years <= 0:
        return 0.0
    growth = equities[-1] / equities[0]
    if growth <= 0:
        return -1.0
    return growth ** (1.0 / years) - 1.0


def run_backtest(
    bars: Sequence[Bar],
    weights: Sequence[float],
    initial_cash: float = 100_000.0,
    fee_rate: float = DEFAULT_FEE_RATE,
    risk_free_rate: float = 0.0,
) -> BacktestResult:
    """執行回測。

    ``weights[i]`` 是策略在第 i 日收盤後產生的目標權重，於第 i+1 日
    開盤成交（防未來函數）。最後一日的權重沒有次日可成交，會被忽略。
    """
    if len(bars) < 2:
        raise ValueError("回測至少需要 2 根行情")
    if len(weights) != len(bars):
        raise ValueError("weights 長度必須與 bars 相同")
    if initial_cash <= 0:
        raise ValueError("initial_cash 必須為正數")
    if fee_rate < 0:
        raise ValueError("fee_rate 不可為負")
    for w in weights:
        if not 0.0 <= w <= 1.0:
            raise ValueError(f"目標權重必須介於 0 與 1 之間，收到 {w}")

    cash = float(initial_cash)
    shares = 0.0
    trades: list[Trade] = []
    equities: list[float] = []

    # 回合損益追蹤：position_cost 為目前部位的含費成本。
    position_cost = 0.0
    round_trip_pnl = 0.0
    round_trips = 0
    wins = 0

    for i, bar in enumerate(bars):
        if i > 0:
            target_weight = weights[i - 1]  # 昨日訊號，今日開盤生效
            price = bar.open
            equity_at_open = cash + shares * price
            target_value = equity_at_open * target_weight
            trade_value = target_value - shares * price
            # 門檻取權益的 1e-9：避免全倉買入後現金浮點殘渣觸發微型交易。
            if abs(trade_value) > max(_EPS, equity_at_open * 1e-9):
                fee = abs(trade_value) * fee_rate
                if trade_value > 0 and trade_value + fee > cash:
                    # 全倉買入時費用會使現金不足：縮減成交金額使總支出 = 現金。
                    trade_value = cash / (1.0 + fee_rate)
                    fee = trade_value * fee_rate
                delta_shares = trade_value / price
                if delta_shares > 0:
                    position_cost += trade_value + fee
                elif shares > _EPS:
                    sold = -delta_shares
                    cost_sold = position_cost * (sold / shares)
                    proceeds = -trade_value - fee
                    round_trip_pnl += proceeds - cost_sold
                    position_cost -= cost_sold
                cash -= trade_value + fee
                shares += delta_shares
                if shares <= _EPS:
                    shares = 0.0
                    if round_trip_pnl != 0.0 or position_cost <= _EPS:
                        round_trips += 1
                        if round_trip_pnl > 0:
                            wins += 1
                    position_cost = 0.0
                    round_trip_pnl = 0.0
                trades.append(
                    Trade(
                        date=bar.date,
                        price=price,
                        shares_delta=delta_shares,
                        fee=fee,
                        weight_after=target_weight,
                    )
                )
        equities.append(cash + shares * bar.close)

    total_return = equities[-1] / initial_cash - 1.0
    return BacktestResult(
        initial_cash=float(initial_cash),
        final_equity=equities[-1],
        total_return=total_return,
        cagr=_cagr(equities, bars),
        sharpe=_sharpe(equities, risk_free_rate),
        max_drawdown=_max_drawdown(equities),
        win_rate=(wins / round_trips) if round_trips else 0.0,
        num_trades=len(trades),
        num_round_trips=round_trips,
        equity_curve=[(bar.date, eq) for bar, eq in zip(bars, equities)],
        trades=trades,
    )
