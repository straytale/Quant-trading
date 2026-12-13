"""CLI 入口：``python3 -m quant <子指令>``。

子指令：
- ``backtest``：回測（--strategy ma / bh / dca），輸出指標表或 --json。
- ``portfolio``：持股估值與績效歸因，輸出表格或 --json。
- ``fetch``：以 yfinance 抓行情存成 CSV（可選功能，未安裝時明確報錯）。
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Optional, Sequence

from .backtest import DEFAULT_FEE_RATE, run_backtest
from .data import fetch_yfinance, load_csv, save_csv
from .portfolio import load_holdings, load_prices, value_portfolio
from .strategies import buy_and_hold, dca_backtest, ma_crossover


def _pct(value: float) -> str:
    return f"{value * 100:+.2f}%"


def _cmd_backtest(args: argparse.Namespace) -> int:
    bars = load_csv(args.data)
    if args.strategy == "dca":
        result = dca_backtest(
            bars, amount=args.amount, interval=args.interval, fee_rate=args.fee
        )
        payload = {
            "strategy": "dca",
            "bars": len(bars),
            "start": bars[0].date.isoformat(),
            "end": bars[-1].date.isoformat(),
            "amount": args.amount,
            "interval": args.interval,
            "fee_rate": args.fee,
            "purchases": len(result.purchases),
            "total_invested": result.total_invested,
            "total_shares": result.total_shares,
            "avg_cost": result.avg_cost,
            "final_value": result.final_value,
            "total_return": result.total_return,
        }
        if args.json:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            print(f"Strategy: dca (amount={args.amount:,.0f}, interval={args.interval} bars)")
            print(f"Period: {payload['start']} .. {payload['end']} ({len(bars)} bars)")
            print(f"Purchases: {len(result.purchases)}")
            print(f"Total invested: {result.total_invested:,.2f}")
            print(f"Total shares: {result.total_shares:,.4f}")
            print(f"Avg cost (incl. fees): {result.avg_cost:,.4f}")
            print(f"Final value: {result.final_value:,.2f}")
            print(f"Total return: {_pct(result.total_return)}")
        return 0

    if args.strategy == "ma":
        weights = ma_crossover(bars, fast=args.fast, slow=args.slow)
        label = f"ma (fast={args.fast}, slow={args.slow})"
    else:  # bh
        weights = buy_and_hold(bars)
        label = "buy-and-hold"
    result = run_backtest(
        bars,
        weights,
        initial_cash=args.cash,
        fee_rate=args.fee,
        risk_free_rate=args.rf,
    )
    payload = {
        "strategy": args.strategy,
        "bars": len(bars),
        "start": bars[0].date.isoformat(),
        "end": bars[-1].date.isoformat(),
        "fee_rate": args.fee,
        "risk_free_rate": args.rf,
        **result.metrics(),
    }
    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(f"Strategy: {label}")
        print(f"Period: {payload['start']} .. {payload['end']} ({len(bars)} bars)")
        print(f"Initial cash: {result.initial_cash:,.2f}")
        print(f"Final equity: {result.final_equity:,.2f}")
        print(f"Total return: {_pct(result.total_return)}")
        print(f"CAGR: {_pct(result.cagr)}")
        print(f"Sharpe ratio: {result.sharpe:.3f}")
        print(f"Max drawdown: {result.max_drawdown * 100:.2f}%")
        print(f"Win rate: {result.win_rate * 100:.1f}% ({result.num_round_trips} round trips)")
        print(f"Trades: {result.num_trades}")
    return 0


def _cmd_portfolio(args: argparse.Namespace) -> int:
    holdings = load_holdings(args.holdings)
    prices = load_prices(args.prices)
    report = value_portfolio(holdings, prices)
    if args.json:
        payload = {
            "positions": [
                {
                    "symbol": p.symbol,
                    "shares": p.shares,
                    "cost_basis": p.cost_basis,
                    "price": p.price,
                    "cost": p.cost,
                    "market_value": p.market_value,
                    "pnl": p.pnl,
                    "pnl_pct": p.pnl_pct,
                    "weight": p.weight,
                    "market_weight": p.market_weight,
                    "contribution": p.contribution,
                }
                for p in report.positions
            ],
            "total_cost": report.total_cost,
            "total_value": report.total_value,
            "total_pnl": report.total_pnl,
            "total_return": report.total_return,
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    header = (
        f"{'Symbol':<10} {'Shares':>10} {'Cost/sh':>10} {'Price':>10} "
        f"{'Cost':>14} {'Value':>14} {'PnL':>14} {'PnL%':>9} {'Contrib':>9}"
    )
    print(header)
    print("-" * len(header))
    for p in report.positions:
        print(
            f"{p.symbol:<10} {p.shares:>10,.2f} {p.cost_basis:>10,.2f} {p.price:>10,.2f} "
            f"{p.cost:>14,.2f} {p.market_value:>14,.2f} {p.pnl:>14,.2f} "
            f"{p.pnl_pct * 100:>8.2f}% {p.contribution * 100:>8.2f}%"
        )
    print("-" * len(header))
    print(f"Total cost: {report.total_cost:,.2f}")
    print(f"Total value: {report.total_value:,.2f}")
    print(f"Total PnL: {report.total_pnl:,.2f} ({_pct(report.total_return)})")
    return 0


def _cmd_fetch(args: argparse.Namespace) -> int:
    bars = fetch_yfinance(args.symbol, start=args.start, end=args.end)
    out = save_csv(bars, args.out)
    print(f"Wrote {len(bars)} bars to {out}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="quant", description="Quant-trading: 回測與投資組合追蹤（個人研究用途）"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    bt = sub.add_parser("backtest", help="策略回測")
    bt.add_argument("--data", required=True, help="行情 CSV（date,open,high,low,close,volume）")
    bt.add_argument("--strategy", choices=["ma", "bh", "dca"], default="ma")
    bt.add_argument("--fast", type=int, default=5, help="MA 快線天數（預設 5）")
    bt.add_argument("--slow", type=int, default=20, help="MA 慢線天數（預設 20）")
    bt.add_argument("--cash", type=float, default=100_000.0, help="期初資金（預設 100000）")
    bt.add_argument("--fee", type=float, default=DEFAULT_FEE_RATE, help="手續費率（預設 0.001）")
    bt.add_argument("--rf", type=float, default=0.0, help="無風險年利率（預設 0）")
    bt.add_argument("--amount", type=float, default=10_000.0, help="DCA 每期金額（預設 10000）")
    bt.add_argument("--interval", type=int, default=21, help="DCA 間隔交易日數（預設 21）")
    bt.add_argument("--json", action="store_true", help="以 JSON 輸出")
    bt.set_defaults(func=_cmd_backtest)

    pf = sub.add_parser("portfolio", help="持股估值與績效歸因")
    pf.add_argument("--holdings", required=True, help="持股 CSV（symbol,shares,cost_basis）")
    pf.add_argument("--prices", required=True, help="價格 CSV（symbol,price）")
    pf.add_argument("--json", action="store_true", help="以 JSON 輸出")
    pf.set_defaults(func=_cmd_portfolio)

    ft = sub.add_parser("fetch", help="以 yfinance 抓行情存 CSV（需 pip install yfinance）")
    ft.add_argument("symbol", help="標的代號，如 0050.TW、VWRA.L、AAPL")
    ft.add_argument("--start", default=None, help="起始日 YYYY-MM-DD")
    ft.add_argument("--end", default=None, help="結束日 YYYY-MM-DD")
    ft.add_argument("--out", required=True, help="輸出 CSV 路徑")
    ft.set_defaults(func=_cmd_fetch)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (ValueError, RuntimeError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
