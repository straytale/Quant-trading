"""投資組合歸因手算驗證。

樣本：AAA 100 股 @50、BBB 50 股 @200；價格 AAA=60、BBB=180。
- AAA：成本 5000、市值 6000、損益 +1000（+20%）、貢獻 1000/15000。
- BBB：成本 10000、市值 9000、損益 −1000（−10%）、貢獻 −1000/15000。
- 總成本 15000、總市值 15000、總損益 0、總報酬 0；貢獻加總 = 總報酬。
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from quant.portfolio import Holding, load_holdings, load_prices, value_portfolio


def write_csv(text: str) -> Path:
    fh = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8")
    fh.write(text)
    fh.close()
    return Path(fh.name)


class TestValuePortfolio(unittest.TestCase):
    def setUp(self):
        self.holdings = [Holding("AAA", 100.0, 50.0), Holding("BBB", 50.0, 200.0)]
        self.report = value_portfolio(self.holdings, {"AAA": 60.0, "BBB": 180.0})

    def test_position_attribution(self):
        aaa, bbb = self.report.positions
        self.assertAlmostEqual(aaa.cost, 5000.0, places=9)
        self.assertAlmostEqual(aaa.market_value, 6000.0, places=9)
        self.assertAlmostEqual(aaa.pnl, 1000.0, places=9)
        self.assertAlmostEqual(aaa.pnl_pct, 0.2, places=9)
        self.assertAlmostEqual(aaa.weight, 1 / 3, places=9)
        self.assertAlmostEqual(aaa.contribution, 1000 / 15000, places=9)
        self.assertAlmostEqual(bbb.pnl, -1000.0, places=9)
        self.assertAlmostEqual(bbb.pnl_pct, -0.1, places=9)
        self.assertAlmostEqual(bbb.contribution, -1000 / 15000, places=9)

    def test_totals_consistent(self):
        r = self.report
        self.assertAlmostEqual(r.total_cost, 15000.0, places=9)
        self.assertAlmostEqual(r.total_value, 15000.0, places=9)
        self.assertAlmostEqual(r.total_pnl, 0.0, places=9)
        self.assertAlmostEqual(r.total_return, 0.0, places=9)
        # 各持股損益加總 = 總損益；貢獻加總 = 總報酬率。
        self.assertAlmostEqual(sum(p.pnl for p in r.positions), r.total_pnl, places=9)
        self.assertAlmostEqual(sum(p.contribution for p in r.positions), r.total_return, places=9)
        self.assertAlmostEqual(sum(p.market_weight for p in r.positions), 1.0, places=9)

    def test_missing_price_raises_with_symbol(self):
        with self.assertRaises(ValueError) as ctx:
            value_portfolio(self.holdings, {"AAA": 60.0})
        self.assertIn("BBB", str(ctx.exception))


class TestLoaders(unittest.TestCase):
    def test_load_holdings_merges_duplicates(self):
        path = write_csv(
            "symbol,shares,cost_basis\n"
            "AAA,100,50\n"
            "AAA,100,70\n"  # 合併後 200 股、均價 60
            "BBB,10,10\n"
        )
        holdings = {h.symbol: h for h in load_holdings(path)}
        self.assertAlmostEqual(holdings["AAA"].shares, 200.0, places=9)
        self.assertAlmostEqual(holdings["AAA"].cost_basis, 60.0, places=9)

    def test_load_prices_and_bad_rows(self):
        path = write_csv("Symbol,Price\nAAA,60\nBBB,180\n")
        self.assertEqual(load_prices(path), {"AAA": 60.0, "BBB": 180.0})
        bad = write_csv("symbol,price\nAAA,-1\n")
        with self.assertRaises(ValueError):
            load_prices(bad)


if __name__ == "__main__":
    unittest.main()
