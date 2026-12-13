"""CSV 載入：欄位順序/大小寫、缺值列、重複日期、yfinance 降級。"""

from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from quant.data import fetch_yfinance, load_csv, parse_date


def write_csv(text: str) -> Path:
    fh = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8")
    fh.write(text)
    fh.close()
    return Path(fh.name)


class TestLoadCsv(unittest.TestCase):
    def test_column_order_case_and_sorting(self):
        path = write_csv(
            "Close,DATE,Volume,Open,High,Low\n"
            "105,2024-01-03,300,104,106,103\n"
            "100,2024-01-01,100,99,101,98\n"
            "102,2024/01/02,200,101,103,100\n"
        )
        bars = load_csv(path)
        self.assertEqual([b.date for b in bars], [date(2024, 1, 1), date(2024, 1, 2), date(2024, 1, 3)])
        self.assertEqual([b.close for b in bars], [100.0, 102.0, 105.0])
        self.assertEqual(bars[0].open, 99.0)
        self.assertEqual(bars[2].volume, 300.0)

    def test_missing_values_and_duplicates(self):
        path = write_csv(
            "date,open,high,low,close,volume\n"
            "2024-01-01,100,101,99,100,1000\n"
            "2024-01-02,,,,,500\n"               # close 缺值 → 整列跳過
            "2024-01-03,,103,101,102,\n"          # open/volume 缺值 → open=close、volume=0
            "not-a-date,1,1,1,1,1\n"              # 日期無法解析 → 跳過
            "2024-01-04,103,104,102,103,700\n"
            "2024-01-04,200,201,199,200,800\n"    # 重複日期 → 保留最後一列
            "2024-01-05,104,105,103,-5,900\n"     # 價格非正數 → 跳過
        )
        bars = load_csv(path)
        self.assertEqual([b.date for b in bars], [date(2024, 1, 1), date(2024, 1, 3), date(2024, 1, 4)])
        self.assertEqual(bars[1].open, 102.0)
        self.assertEqual(bars[1].volume, 0.0)
        self.assertEqual(bars[2].close, 200.0)

    def test_minimal_columns(self):
        path = write_csv("date,close\n2024-01-02,50\n2024-01-01,49\n")
        bars = load_csv(path)
        self.assertEqual(bars[0].open, 49.0)  # 缺 open 以 close 代替
        self.assertEqual(bars[0].volume, 0.0)

    def test_missing_required_column_raises(self):
        path = write_csv("date,open\n2024-01-01,100\n")
        with self.assertRaises(ValueError):
            load_csv(path)

    def test_parse_date_formats(self):
        self.assertEqual(parse_date("2024-02-29"), date(2024, 2, 29))
        self.assertEqual(parse_date("20240229"), date(2024, 2, 29))
        with self.assertRaises(ValueError):
            parse_date("29/02/2024")


class TestYfinanceDegradation(unittest.TestCase):
    def test_missing_yfinance_raises_clear_error_and_core_unaffected(self):
        # 以 sys.modules 注入 None 強制 import 失敗，模擬未安裝環境。
        with mock.patch.dict(sys.modules, {"yfinance": None}):
            with self.assertRaises(RuntimeError) as ctx:
                fetch_yfinance("0050.TW")
        self.assertIn("pip install yfinance", str(ctx.exception))
        # 核心 CSV 路徑不受影響。
        path = write_csv("date,close\n2024-01-01,100\n2024-01-02,101\n")
        self.assertEqual(len(load_csv(path)), 2)


if __name__ == "__main__":
    unittest.main()
