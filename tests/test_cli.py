"""CLI 端到端煙霧測試：backtest / portfolio / fetch 降級。"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from quant.cli import main

SAMPLE = "date,open,high,low,close,volume\n" + "\n".join(
    f"2024-01-{day:02d},{100 + day},{101 + day},{99 + day},{100 + day},1000"
    for day in range(1, 29)
) + "\n"


def write_csv(text: str) -> Path:
    fh = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8")
    fh.write(text)
    fh.close()
    return Path(fh.name)


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class TestCli(unittest.TestCase):
    def setUp(self):
        self.data = write_csv(SAMPLE)

    def test_backtest_ma_text(self):
        code, out, _ = run_cli(
            ["backtest", "--data", str(self.data), "--strategy", "ma", "--fast", "5", "--slow", "20"]
        )
        self.assertEqual(code, 0)
        self.assertIn("Total return:", out)
        self.assertIn("Sharpe ratio:", out)

    def test_backtest_json(self):
        code, out, _ = run_cli(["backtest", "--data", str(self.data), "--strategy", "bh", "--json"])
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["strategy"], "bh")
        self.assertIn("cagr", payload)
        self.assertEqual(payload["bars"], 28)

    def test_backtest_dca(self):
        code, out, _ = run_cli(["backtest", "--data", str(self.data), "--strategy", "dca"])
        self.assertEqual(code, 0)
        self.assertIn("Total invested:", out)

    def test_portfolio(self):
        holdings = write_csv("symbol,shares,cost_basis\nAAA,100,50\n")
        prices = write_csv("symbol,price\nAAA,60\n")
        code, out, _ = run_cli(
            ["portfolio", "--holdings", str(holdings), "--prices", str(prices)]
        )
        self.assertEqual(code, 0)
        self.assertIn("Total value: 6,000.00", out)
        self.assertIn("+20.00%", out)

    def test_fetch_without_yfinance_fails_cleanly(self):
        with mock.patch.dict(sys.modules, {"yfinance": None}):
            code, _, err = run_cli(["fetch", "0050.TW", "--out", "/tmp/never.csv"])
        self.assertEqual(code, 1)
        self.assertIn("pip install yfinance", err)

    def test_missing_file_fails_cleanly(self):
        code, _, err = run_cli(["backtest", "--data", "/tmp/does-not-exist-quant.csv"])
        self.assertEqual(code, 1)
        self.assertIn("error:", err)


if __name__ == "__main__":
    unittest.main()
