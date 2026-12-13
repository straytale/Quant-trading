"""投資組合追蹤：持股 CSV + 最新價格 → 估值與績效歸因。

格式（欄位名稱不分大小寫、順序不限）：

- 持股檔 ``holdings.csv``：``symbol,shares,cost_basis``
  其中 ``cost_basis`` 為**每股平均成本**（含費用的平均買入價）。
  採「持股快照」格式而非逐筆交易紀錄：維護成本低，歸因以
  未實現損益為主；已實現損益不在本模組範圍。
- 價格檔 ``prices.csv``：``symbol,price``（最新價格）。
  也可由程式直接傳入 ``{symbol: price}`` dict 估值。

歸因定義：
- 個股損益 = 市值 − 成本（shares × cost_basis）。
- 個股報酬率 = 損益 / 成本。
- 權重 = 個股成本 / 總成本（以成本計的投入權重）；
  市值權重另列 ``market_weight``。
- 損益貢獻 = 個股損益 / 總成本，即該持股對組合總報酬率的貢獻
  （各持股貢獻加總 = 組合總報酬率）。
- 組合報酬率 = 總損益 / 總成本（未實現，未計現金部位）。
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping, Union


@dataclass(frozen=True)
class Holding:
    symbol: str
    shares: float
    cost_basis: float  # 每股平均成本


@dataclass(frozen=True)
class PositionReport:
    symbol: str
    shares: float
    cost_basis: float
    price: float
    cost: float
    market_value: float
    pnl: float
    pnl_pct: float
    weight: float  # 成本權重
    market_weight: float
    contribution: float  # 對組合總報酬率的貢獻


@dataclass
class PortfolioReport:
    positions: list[PositionReport] = field(default_factory=list)
    total_cost: float = 0.0
    total_value: float = 0.0
    total_pnl: float = 0.0
    total_return: float = 0.0


def _read_rows(path: Union[str, Path]) -> list[dict[str, str]]:
    path = Path(path)
    with path.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise ValueError(f"{path}: 空檔案或缺少表頭")
        rows = []
        for raw in reader:
            rows.append(
                {
                    (k.strip().lower() if k else ""): (v.strip() if isinstance(v, str) else v)
                    for k, v in raw.items()
                    if k
                }
            )
    return rows


def load_holdings(path: Union[str, Path]) -> list[Holding]:
    """載入持股 CSV（symbol,shares,cost_basis）。同 symbol 重複列會合併加權平均成本。"""
    merged: dict[str, Holding] = {}
    for row in _read_rows(path):
        symbol = (row.get("symbol") or "").strip()
        if not symbol:
            continue
        try:
            shares = float(row["shares"])
            cost_basis = float(row["cost_basis"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"持股列格式錯誤: {row}") from exc
        if shares < 0 or cost_basis < 0:
            raise ValueError(f"shares 與 cost_basis 不可為負: {row}")
        if symbol in merged:
            prev = merged[symbol]
            total_shares = prev.shares + shares
            avg = (
                (prev.shares * prev.cost_basis + shares * cost_basis) / total_shares
                if total_shares > 0
                else 0.0
            )
            merged[symbol] = Holding(symbol, total_shares, avg)
        else:
            merged[symbol] = Holding(symbol, shares, cost_basis)
    if not merged:
        raise ValueError("持股檔沒有任何有效列")
    return list(merged.values())


def load_prices(path: Union[str, Path]) -> dict[str, float]:
    """載入價格 CSV（symbol,price）→ {symbol: price}。"""
    prices: dict[str, float] = {}
    for row in _read_rows(path):
        symbol = (row.get("symbol") or "").strip()
        if not symbol:
            continue
        try:
            price = float(row["price"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"價格列格式錯誤: {row}") from exc
        if price <= 0:
            raise ValueError(f"價格必須為正數: {row}")
        prices[symbol] = price
    if not prices:
        raise ValueError("價格檔沒有任何有效列")
    return prices


def value_portfolio(
    holdings: list[Holding], prices: Mapping[str, float]
) -> PortfolioReport:
    """以最新價格估值並做績效歸因。缺價格的持股會拋出 ValueError 並列名。"""
    missing = [h.symbol for h in holdings if h.symbol not in prices]
    if missing:
        raise ValueError(f"缺少以下持股的價格: {', '.join(missing)}")

    total_cost = sum(h.shares * h.cost_basis for h in holdings)
    total_value = sum(h.shares * prices[h.symbol] for h in holdings)
    positions = []
    for h in holdings:
        price = prices[h.symbol]
        cost = h.shares * h.cost_basis
        value = h.shares * price
        pnl = value - cost
        positions.append(
            PositionReport(
                symbol=h.symbol,
                shares=h.shares,
                cost_basis=h.cost_basis,
                price=price,
                cost=cost,
                market_value=value,
                pnl=pnl,
                pnl_pct=(pnl / cost) if cost > 0 else 0.0,
                weight=(cost / total_cost) if total_cost > 0 else 0.0,
                market_weight=(value / total_value) if total_value > 0 else 0.0,
                contribution=(pnl / total_cost) if total_cost > 0 else 0.0,
            )
        )
    total_pnl = total_value - total_cost
    return PortfolioReport(
        positions=positions,
        total_cost=total_cost,
        total_value=total_value,
        total_pnl=total_pnl,
        total_return=(total_pnl / total_cost) if total_cost > 0 else 0.0,
    )
