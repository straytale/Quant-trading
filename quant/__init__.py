"""Quant-trading：個人量化研究工具（回測、策略、投資組合追蹤）。

核心只用 Python 標準庫；yfinance 為可選的行情來源。
本套件為個人研究用途，不構成投資建議。
"""

from .backtest import BacktestResult, Trade, run_backtest
from .data import Bar, fetch_yfinance, load_csv, save_csv
from .portfolio import Holding, PortfolioReport, load_holdings, load_prices, value_portfolio
from .strategies import buy_and_hold, dca_backtest, ma_crossover

__version__ = "0.1.0"

__all__ = [
    "BacktestResult",
    "Bar",
    "Holding",
    "PortfolioReport",
    "Trade",
    "__version__",
    "buy_and_hold",
    "dca_backtest",
    "fetch_yfinance",
    "load_csv",
    "load_holdings",
    "load_prices",
    "ma_crossover",
    "run_backtest",
    "save_csv",
    "value_portfolio",
]
