"""行情資料載入：CSV 為核心路徑，yfinance 為可選路徑。

CSV 格式（欄位名稱不分大小寫、順序不限、多餘欄位忽略）::

    date,open,high,low,close,volume
    2024-01-02,100.0,101.5,99.5,101.0,1234567

規則：
- 必填欄位：``date`` 與 ``close``。缺 ``open``/``high``/``low`` 欄位時
  以 ``close`` 代替；缺 ``volume`` 欄位時視為 0。
- 日期接受 ``YYYY-MM-DD``、``YYYY/MM/DD``、``YYYYMMDD`` 三種格式。
- 缺值處理：``date`` 或 ``close`` 為空／無法解析的列直接跳過；
  ``open``/``high``/``low`` 為空時以該列 ``close`` 代替；
  ``volume`` 為空時視為 0。價格必須為正數，否則該列跳過。
- 載入後依日期由舊到新排序；同一日期重複出現時保留最後一列。
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Iterable, Optional, Union

_DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%Y%m%d")


@dataclass(frozen=True)
class Bar:
    """單一交易日的 OHLCV 行情。"""

    date: date
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0


def parse_date(text: str) -> date:
    """解析日期字串，接受 YYYY-MM-DD / YYYY/MM/DD / YYYYMMDD。"""
    text = text.strip()
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"無法解析日期: {text!r}")


def _to_float(text: Optional[str]) -> Optional[float]:
    if text is None:
        return None
    text = text.strip().replace(",", "")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def load_csv(path: Union[str, Path]) -> list[Bar]:
    """從 CSV 檔載入行情，回傳依日期排序的 Bar 列表。

    缺值與重複日期的處理規則見模組 docstring。檔案不存在或缺少
    ``date``/``close`` 欄位時拋出例外；有效資料列為零時拋出 ValueError。
    """
    path = Path(path)
    by_date: dict[date, Bar] = {}
    with path.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise ValueError(f"{path}: 空檔案或缺少表頭")
        # 欄位名稱正規化：去空白、轉小寫，容忍大小寫與順序差異。
        field_map = {name.strip().lower(): name for name in reader.fieldnames if name}
        for required in ("date", "close"):
            if required not in field_map:
                raise ValueError(f"{path}: 缺少必填欄位 {required!r}")

        def cell(row: dict, key: str) -> Optional[str]:
            name = field_map.get(key)
            return row.get(name) if name is not None else None

        for row in reader:
            raw_date = cell(row, "date")
            close = _to_float(cell(row, "close"))
            if raw_date is None or not raw_date.strip() or close is None or close <= 0:
                continue  # date/close 缺值或價格非正數：跳過該列
            try:
                bar_date = parse_date(raw_date)
            except ValueError:
                continue
            open_ = _to_float(cell(row, "open"))
            high = _to_float(cell(row, "high"))
            low = _to_float(cell(row, "low"))
            volume = _to_float(cell(row, "volume"))
            by_date[bar_date] = Bar(
                date=bar_date,
                open=open_ if open_ is not None and open_ > 0 else close,
                high=high if high is not None and high > 0 else close,
                low=low if low is not None and low > 0 else close,
                close=close,
                volume=volume if volume is not None and volume >= 0 else 0.0,
            )
    if not by_date:
        raise ValueError(f"{path}: 沒有任何有效資料列")
    return [by_date[d] for d in sorted(by_date)]


def save_csv(bars: Iterable[Bar], path: Union[str, Path]) -> Path:
    """把 Bar 序列寫成標準格式 CSV（供 fetch 指令落地使用）。"""
    path = Path(path)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["date", "open", "high", "low", "close", "volume"])
        for bar in bars:
            writer.writerow(
                [
                    bar.date.isoformat(),
                    f"{bar.open:.4f}",
                    f"{bar.high:.4f}",
                    f"{bar.low:.4f}",
                    f"{bar.close:.4f}",
                    f"{bar.volume:.0f}",
                ]
            )
    return path


def fetch_yfinance(
    symbol: str,
    start: Optional[str] = None,
    end: Optional[str] = None,
) -> list[Bar]:
    """以 yfinance 抓取歷史行情（可選功能，核心不依賴它）。

    未安裝 yfinance 時拋出 RuntimeError 並附安裝提示，不影響
    CSV 載入、回測等核心功能。安裝方式：``pip install yfinance``。
    """
    try:
        import yfinance  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "未安裝 yfinance，無法抓取線上行情。"
            "請先執行 `pip install yfinance`，或改用 CSV 檔（--data）。"
        ) from exc

    frame = yfinance.download(symbol, start=start, end=end, auto_adjust=False)
    if frame is None or len(frame) == 0:
        raise RuntimeError(f"yfinance 查無 {symbol!r} 的行情資料")

    bars: list[Bar] = []
    for stamp, row in frame.iterrows():
        # yfinance 新版回傳 MultiIndex 欄位，取第一層欄位名。
        def pick(name: str) -> float:
            value = row[name]
            if hasattr(value, "iloc"):
                value = value.iloc[0]
            return float(value)

        bar_date = stamp.date() if hasattr(stamp, "date") else parse_date(str(stamp))
        bars.append(
            Bar(
                date=bar_date,
                open=pick("Open"),
                high=pick("High"),
                low=pick("Low"),
                close=pick("Close"),
                volume=pick("Volume"),
            )
        )
    bars.sort(key=lambda b: b.date)
    return bars
