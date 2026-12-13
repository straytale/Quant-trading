"""回測引擎指標正確性：以 10 日小樣本手算驗證。

手算樣本：收盤價 [100,102,101,105,103,108,107,110,109,112]，
開盤價 = 當日收盤價（簡化手算），日期 2024-01-01 起連續 10 個日曆日，
期初資金 100000、手續費 0、買入持有。

手算過程：
- 第 0 日訊號 1.0 → 第 1 日開盤 102 買入，股數 = 100000/102。
- 權益曲線：[100000, 100000, 100000*101/102, ..., 100000*112/102]。
- 總報酬 = 112/102 − 1。
- 最大回撤：高點 105（第 3 日）→ 低點 103（第 4 日），(105−103)/105 = 2/105，
  大於其他段（1/102、1/108、1/110），故最大回撤 = 2/105。
- CAGR：年數 = 9/365.25，CAGR = (112/102)^(365.25/9) − 1。
- Sharpe：以手算權益曲線的日報酬率，mean/stdev(ddof=1)*sqrt(252) 獨立重算比對。

浮點容差：assertAlmostEqual places=9（絕對誤差 < 5e-10 量級），
金額類以 places=6 比對。
"""

from __future__ import annotations

import math
import statistics
import unittest
from datetime import date, timedelta

from quant.backtest import run_backtest
from quant.data import Bar
from quant.strategies import buy_and_hold

CLOSES = [100, 102, 101, 105, 103, 108, 107, 110, 109, 112]


def make_bars(closes):
    start = date(2024, 1, 1)
    return [
        Bar(
            date=start + timedelta(days=i),
            open=float(c),
            high=float(c),
            low=float(c),
            close=float(c),
            volume=1000.0,
        )
        for i, c in enumerate(closes)
    ]


class TestMetricsHandCalc(unittest.TestCase):
    def setUp(self):
        self.bars = make_bars(CLOSES)
        self.result = run_backtest(
            self.bars, buy_and_hold(self.bars), initial_cash=100_000.0, fee_rate=0.0
        )
        self.expected_equities = [100_000.0] + [100_000.0 / 102 * c for c in CLOSES[1:]]

    def test_equity_curve(self):
        actual = [eq for _, eq in self.result.equity_curve]
        self.assertEqual(len(actual), 10)
        for got, want in zip(actual, self.expected_equities):
            self.assertAlmostEqual(got, want, places=6)

    def test_total_return(self):
        self.assertAlmostEqual(self.result.total_return, 112 / 102 - 1, places=9)
        self.assertAlmostEqual(self.result.final_equity, 100_000.0 / 102 * 112, places=6)

    def test_max_drawdown(self):
        self.assertAlmostEqual(self.result.max_drawdown, 2 / 105, places=9)

    def test_cagr(self):
        expected = (112 / 102) ** (365.25 / 9) - 1
        self.assertAlmostEqual(self.result.cagr, expected, places=9)

    def test_sharpe(self):
        eq = self.expected_equities
        returns = [eq[i] / eq[i - 1] - 1 for i in range(1, len(eq))]
        expected = statistics.fmean(returns) / statistics.stdev(returns) * math.sqrt(252)
        self.assertAlmostEqual(self.result.sharpe, expected, places=9)

    def test_open_position_not_counted_as_round_trip(self):
        self.assertEqual(self.result.num_trades, 1)
        self.assertEqual(self.result.num_round_trips, 0)
        self.assertEqual(self.result.win_rate, 0.0)


class TestFeesAndRoundTrips(unittest.TestCase):
    def test_fee_shrinks_all_in_buy(self):
        # 費率 1%：成交金額 = 100000/1.01（費用含在現金內），股數 = 金額/102。
        bars = make_bars(CLOSES)
        result = run_backtest(bars, buy_and_hold(bars), initial_cash=100_000.0, fee_rate=0.01)
        expected_final = (100_000.0 / 1.01) / 102 * 112
        self.assertAlmostEqual(result.final_equity, expected_final, places=6)
        self.assertAlmostEqual(result.trades[0].fee, 100_000.0 / 1.01 * 0.01, places=6)
        # 全倉買入後的現金浮點殘渣不可觸發微型交易。
        self.assertEqual(result.num_trades, 1)

    def test_winning_round_trip(self):
        # 第 2 日訊號轉 0 → 第 3 日開盤 105 賣出：報酬 105/102-1 > 0。
        bars = make_bars(CLOSES)
        weights = [1.0, 1.0, 0.0] + [0.0] * 7
        result = run_backtest(bars, weights, initial_cash=100_000.0, fee_rate=0.0)
        self.assertEqual(result.num_trades, 2)
        self.assertEqual(result.num_round_trips, 1)
        self.assertEqual(result.win_rate, 1.0)
        self.assertAlmostEqual(result.total_return, 105 / 102 - 1, places=9)
        self.assertEqual(result.trades[1].date, bars[3].date)

    def test_losing_round_trip(self):
        # 第 1 日訊號轉 0 → 第 2 日開盤 101 賣出：報酬 101/102-1 < 0。
        bars = make_bars(CLOSES)
        weights = [1.0, 0.0] + [0.0] * 8
        result = run_backtest(bars, weights, initial_cash=100_000.0, fee_rate=0.0)
        self.assertEqual(result.num_round_trips, 1)
        self.assertEqual(result.win_rate, 0.0)
        self.assertAlmostEqual(result.total_return, 101 / 102 - 1, places=9)

    def test_validation(self):
        bars = make_bars(CLOSES)
        with self.assertRaises(ValueError):
            run_backtest(bars, [1.0] * 5)  # 長度不符
        with self.assertRaises(ValueError):
            run_backtest(bars, [1.5] * 10)  # 權重超出 [0,1]
        with self.assertRaises(ValueError):
            run_backtest(bars[:1], [1.0])  # 資料不足


if __name__ == "__main__":
    unittest.main()
