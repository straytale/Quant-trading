"""策略訊號時序（防未來函數）與 DCA 手算驗證。

防未來函數樣本：收盤價 [10]*6 + [20]*4，fast=2、slow=4。
- 第 5 日：SMA2=10、SMA4=10 → 訊號 0。
- 第 6 日：SMA2=(10+20)/2=15、SMA4=(10+10+10+20)/4=12.5 → 訊號 1。
訊號在第 6 日產生，必須在第 7 日開盤才成交；第 6 日權益仍為全現金
（錯過 10→20 的跳漲），若引擎有未來函數，第 6 日權益會先漲。

DCA 手算樣本：收盤價 [100,50,100,50,100]，每期 1000、間隔 1、費率 0：
股數 = 10+20+10+20+10 = 70，投入 5000，期末 70*100=7000，報酬 +40%。
"""

from __future__ import annotations

import unittest
from datetime import date, timedelta

from quant.backtest import run_backtest
from quant.data import Bar
from quant.strategies import buy_and_hold, dca_backtest, ma_crossover, sma


def make_bars(closes):
    start = date(2024, 1, 1)
    return [
        Bar(date=start + timedelta(days=i), open=float(c), high=float(c),
            low=float(c), close=float(c), volume=1000.0)
        for i, c in enumerate(closes)
    ]


class TestSma(unittest.TestCase):
    def test_sma_values(self):
        self.assertEqual(sma([1, 2, 3, 4], 2), [None, 1.5, 2.5, 3.5])
        with self.assertRaises(ValueError):
            sma([1, 2], 0)


class TestMaCrossoverTiming(unittest.TestCase):
    def setUp(self):
        self.bars = make_bars([10] * 6 + [20] * 4)
        self.weights = ma_crossover(self.bars, fast=2, slow=4)

    def test_signal_day(self):
        self.assertEqual(self.weights[5], 0.0)
        self.assertEqual(self.weights[6], 1.0)
        self.assertEqual(self.weights[:6], [0.0] * 6)

    def test_signal_effective_next_day(self):
        result = run_backtest(self.bars, self.weights, initial_cash=100_000.0, fee_rate=0.0)
        # 第一筆成交在第 7 日（訊號日的次日），不是第 6 日。
        self.assertEqual(len(result.trades), 1)
        self.assertEqual(result.trades[0].date, self.bars[7].date)
        # 第 6 日權益仍是全現金：跳漲發生在訊號當日，正確地錯過。
        self.assertAlmostEqual(result.equity_curve[6][1], 100_000.0, places=9)
        # 第 7 日以開盤 20 買入 5000 股，之後價格持平，期末仍 100000。
        self.assertAlmostEqual(result.final_equity, 100_000.0, places=6)

    def test_param_validation(self):
        with self.assertRaises(ValueError):
            ma_crossover(self.bars, fast=20, slow=5)

    def test_buy_and_hold_weights(self):
        self.assertEqual(buy_and_hold(self.bars), [1.0] * 10)


class TestDca(unittest.TestCase):
    def setUp(self):
        self.bars = make_bars([100, 50, 100, 50, 100])

    def test_dca_hand_calc(self):
        result = dca_backtest(self.bars, amount=1000.0, interval=1, fee_rate=0.0)
        self.assertAlmostEqual(result.total_shares, 70.0, places=9)
        self.assertAlmostEqual(result.total_invested, 5000.0, places=9)
        self.assertAlmostEqual(result.avg_cost, 5000.0 / 70, places=9)
        self.assertAlmostEqual(result.final_value, 7000.0, places=9)
        self.assertAlmostEqual(result.total_return, 0.4, places=9)
        self.assertEqual(len(result.purchases), 5)

    def test_dca_with_fee(self):
        result = dca_backtest(self.bars, amount=1000.0, interval=1, fee_rate=0.01)
        self.assertAlmostEqual(result.total_shares, 70 * 0.99, places=9)
        self.assertAlmostEqual(result.avg_cost, 5000.0 / (70 * 0.99), places=9)

    def test_dca_interval(self):
        result = dca_backtest(self.bars, amount=1000.0, interval=2, fee_rate=0.0)
        self.assertEqual(len(result.purchases), 3)  # 第 0、2、4 根
        self.assertAlmostEqual(result.total_shares, 30.0, places=9)
        self.assertAlmostEqual(result.total_invested, 3000.0, places=9)

    def test_dca_validation(self):
        with self.assertRaises(ValueError):
            dca_backtest(self.bars, amount=0)
        with self.assertRaises(ValueError):
            dca_backtest(self.bars, interval=0)


if __name__ == "__main__":
    unittest.main()
