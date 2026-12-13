# Quant-trading

Quant-trading 是個人量化交易研究專案，目標是把台股與美股 ETF 的策略回測、績效評估與投資組合追蹤自動化，用數據取代感覺做投資決策。本專案為個人研究用途，不構成投資建議。

> **狀態：起始版已實作。** 回測引擎、策略庫（均線交叉／買入持有／定期定額）、投資組合追蹤與 CLI 皆可執行，核心只用 Python 標準庫、零相依；線上行情抓取（yfinance）為可選功能。紙上交易與實盤串接仍為規劃中。

## 功能特色

已實作：

- CSV 行情載入：容忍欄位順序與大小寫差異，日期解析、排序、缺值與重複日期處理規則明確（見「運作原理」）
- 策略回測引擎：輸出權益曲線、總報酬、CAGR、Sharpe ratio、最大回撤、勝率、交易次數；防未來函數（t 日訊號、t+1 日開盤成交）
- 模組化策略庫：均線交叉（快慢線參數化）、買入持有基準、定期定額 DCA（累積股數與含費平均成本）
- 投資組合追蹤：持股 CSV 估值與績效歸因（各持股損益、報酬率、對組合總報酬的貢獻）
- CLI：`backtest` / `portfolio` / `fetch` 子指令，人類可讀輸出與 `--json`
- 可選 yfinance 行情抓取：未安裝時明確報錯並提示安裝，核心功能不受影響
- unittest 測試 36 項：指標以手算小樣本驗證、訊號時序、DCA、CSV 缺值、歸因加總一致性

規劃中：

- （規劃中）再平衡提醒
- （規劃中）紙上交易模式與部位／風險上限控管（先紙上交易，再評估是否實盤）
- （規劃中）GitHub Actions CI

## 前置需求

- Python 3.10 以上（核心只用標準庫，無需安裝任何套件）
- 作業系統：跨平台
- （可選）yfinance：僅 `fetch` 子指令需要，`pip install yfinance`
- 若日後串接券商或資料服務 API，金鑰僅能放在本機 `.env`（範本見 `.env.example`），不得 commit 至 repo

## 建置 / 安裝

核心零相依，clone 後即可直接執行，無需建置：

```bash
git clone https://github.com/straytale/Quant-trading.git
cd Quant-trading
python3 -m quant --help
```

若想以套件方式安裝（提供 `quant` 指令）：

```bash
pip install .
pip install ".[fetch]"   # 連同可選的 yfinance
```

## 使用方式

回測（範例資料 `data/sample.csv` 為合成資料，見下）：

```bash
# 均線交叉：快線 5 日、慢線 20 日
python3 -m quant backtest --data data/sample.csv --strategy ma --fast 5 --slow 20

# 買入持有基準
python3 -m quant backtest --data data/sample.csv --strategy bh

# 定期定額：每 21 個交易日投入 10,000
python3 -m quant backtest --data data/sample.csv --strategy dca --amount 10000 --interval 21

# JSON 輸出（供腳本串接）
python3 -m quant backtest --data data/sample.csv --strategy ma --json
```

常用參數：`--cash` 期初資金（預設 100000）、`--fee` 手續費率（預設 0.001，買賣各收）、`--rf` 無風險年利率（預設 0，影響 Sharpe）。

投資組合估值與歸因：

```bash
python3 -m quant portfolio --holdings data/holdings.csv --prices data/prices.csv
```

- 持股檔格式：`symbol,shares,cost_basis`（`cost_basis` 為每股平均成本）
- 價格檔格式：`symbol,price`（最新價格）

抓取線上行情（需先 `pip install yfinance`）：

```bash
python3 -m quant fetch 0050.TW --start 2023-01-01 --out data/0050.csv
```

範例資料：`data/sample.csv` 是 250 個交易日的**合成**價格序列，由 `scripts/gen_sample.py` 以確定性公式產生（趨勢＋正弦波，重跑得到相同檔案），僅供範例與測試重現，**不是真實行情**。`data/holdings.csv` 與 `data/prices.csv` 為範例持股與價格。`data/` 下其他 CSV 預設被 `.gitignore` 忽略（行情快取不入庫），三個範例檔已開白名單例外。

### 輸出範例

以下皆為以範例資料實際執行得到的輸出。

均線交叉回測：

```text
$ python3 -m quant backtest --data data/sample.csv --strategy ma --fast 5 --slow 20
Strategy: ma (fast=5, slow=20)
Period: 2024-01-02 .. 2024-12-16 (250 bars)
Initial cash: 100,000.00
Final equity: 115,999.52
Total return: +16.00%
CAGR: +16.80%
Sharpe ratio: 2.156
Max drawdown: 6.37%
Win rate: 50.0% (6 round trips)
Trades: 12
```

買入持有基準（同一份資料）：

```text
$ python3 -m quant backtest --data data/sample.csv --strategy bh
Strategy: buy-and-hold
Period: 2024-01-02 .. 2024-12-16 (250 bars)
Initial cash: 100,000.00
Final equity: 107,667.08
Total return: +7.67%
CAGR: +8.04%
Sharpe ratio: 0.821
Max drawdown: 12.17%
Win rate: 0.0% (0 round trips)
Trades: 1
```

定期定額：

```text
$ python3 -m quant backtest --data data/sample.csv --strategy dca --amount 10000 --interval 21
Strategy: dca (amount=10,000, interval=21 bars)
Period: 2024-01-02 .. 2024-12-16 (250 bars)
Purchases: 12
Total invested: 120,000.00
Total shares: 1,112.3811
Avg cost (incl. fees): 107.8767
Final value: 123,051.60
Total return: +2.54%
```

投資組合歸因：

```text
$ python3 -m quant portfolio --holdings data/holdings.csv --prices data/prices.csv
Symbol         Shares    Cost/sh      Price           Cost          Value            PnL      PnL%   Contrib
------------------------------------------------------------------------------------------------------------
0050.TW      2,000.00     145.50     168.20     291,000.00     336,400.00      45,400.00    15.60%    14.69%
VWRA.L         120.00     112.30     124.75      13,476.00      14,970.00       1,494.00    11.09%     0.48%
AAPL            25.00     185.00     232.40       4,625.00       5,810.00       1,185.00    25.62%     0.38%
------------------------------------------------------------------------------------------------------------
Total cost: 309,101.00
Total value: 357,180.00
Total PnL: 48,079.00 (+15.55%)
```

## 專案結構

| 路徑 | 說明 |
|---|---|
| `quant/data.py` | CSV 行情載入（欄位正規化、缺值處理）與可選 yfinance 抓取 |
| `quant/backtest.py` | 回測引擎：目標權重模型、防未來函數、績效指標 |
| `quant/strategies.py` | 策略庫：均線交叉、買入持有、定期定額 DCA |
| `quant/portfolio.py` | 持股載入、估值與績效歸因 |
| `quant/cli.py` | CLI 入口（`backtest` / `portfolio` / `fetch`） |
| `quant/__main__.py` | 支援 `python3 -m quant` |
| `data/sample.csv` | 合成範例行情（250 日，`scripts/gen_sample.py` 產生） |
| `data/holdings.csv`、`data/prices.csv` | 範例持股與價格 |
| `scripts/gen_sample.py` | 範例資料產生腳本（確定性公式） |
| `tests/` | unittest 測試（手算驗證） |
| `.env.example` | 環境變數範本（無真實憑證） |
| `pyproject.toml` | 套件定義（核心零相依，`fetch` 為可選相依） |

## 運作原理

- **防未來函數**：策略在 t 日收盤後依「截至 t 日為止」的資料產生目標權重訊號，於 **t+1 日開盤價**成交。選次日開盤而非當日收盤，是因為 t 日收盤價在訊號產生當下即已知、無法再以該價格成交；次日開盤是訊號產生後第一個可實際成交的價格。買入持有基準同樣套用此規則（第 0→1 日漲跌不計入），讓所有策略在同一時序下比較。DCA 為排程型買入、非訊號型，以買入當日收盤價成交（近似，實際下單價會有差異）。
- **部位模型**：目標權重（0.0–1.0）。1.0 全倉持有、0.0 全倉現金；允許小數股。台股整張（1000 股）取整未建模。
- **交易成本**：買賣各收 `fee_rate`（預設 0.001 = 0.1%），以成交金額比例計。未建模滑價、買賣價差與稅；台股證交稅需自行併入 `fee_rate` 近似。
- **指標定義**：
  - 總報酬 = 期末權益 / 期初資金 − 1
  - CAGR：年數 = (末日 − 首日) 日曆天數 / 365.25；CAGR = (1 + 總報酬)^(1/年數) − 1
  - Sharpe ratio：日報酬率超額報酬（扣除無風險利率，預設 0%/年，日利率 = 年利率/252）的平均 / 樣本標準差（ddof=1）× sqrt(252)
  - 最大回撤：權益曲線任一高點到其後低點的最大跌幅
  - 勝率：已平倉回合（部位由持有回到 0）中獲利回合比例；期末未平倉不計入分母
- **CSV 缺值規則**：`date`/`close` 缺值或價格非正數的列跳過；`open`/`high`/`low` 缺值以 `close` 代替；`volume` 缺值視為 0；重複日期保留最後一列；載入後依日期排序。必填欄位只有 `date` 與 `close`，欄位名稱不分大小寫、順序不限。
- **歸因定義**：個股貢獻 = 個股損益 / 組合總成本，各持股貢獻加總 = 組合總報酬率；權重以成本計，市值權重另列於 JSON 輸出。採持股快照格式（未實現損益），已實現損益不在範圍內。

## 安全與限制

- **本專案為個人研究用途。** 僅供個人學習與研究，不以提供他人交易服務為目的。
- **回測結果不代表未來績效。** 歷史回測受資料品質、交易成本、滑價、倖存者偏差與過度擬合等因素影響，過去的回測表現不保證未來結果。範例資料為合成序列，其回測數字僅示範程式輸出，不具任何投資意義。
- **本專案不構成投資建議。** 本 repo 的任何內容（包括回測結果與策略範例）都不是投資建議、推薦或要約，不應作為買賣任何金融商品的依據。
- **實盤交易前須自行承擔風險。** 若將本專案的任何邏輯用於真實交易，交易風險與盈虧由使用者自行承擔；實盤前應先完成紙上交易驗證，並設定部位與風險上限。
- **金鑰安全：** 本 repo 的 `.gitignore` 已排除 `.env` 等環境檔；任何金鑰、憑證與個人帳戶資訊都不得 commit 至 repo。`.env.example` 僅含佔位假值。
- **目前限制：** 單一標的回測（多標的組合回測未實作）；允許小數股、未建模整張與漲跌停；未建模滑價、股利與稅（股利需使用還原權息價格資料自行處理）；yfinance 路徑未經實測（見「測試」）；紙上交易與實盤串接未實作。

## 測試

```bash
python3 -m unittest discover -v
```

共 36 項測試，涵蓋：

- 指標正確性：10 日手算樣本驗證總報酬、最大回撤（手算 2/105）、CAGR、Sharpe 與權益曲線（容差 places=9）
- 策略訊號時序：構造價格跳漲樣本驗證均線交叉訊號在次日才生效（訊號當日權益不變）
- DCA：固定金額投入的股數、平均成本、含費與間隔手算驗證
- CSV 載入：欄位順序/大小寫變化、缺值列、重複日期、必填欄位缺失
- 投資組合歸因：手算驗證各持股損益、貢獻加總 = 總報酬
- CLI：backtest / portfolio / JSON 端到端；yfinance 未安裝時降級報錯且核心不受影響

未驗證項目：yfinance 實際抓取路徑（本機未安裝、無網路驗證，僅測降級行為）；真實行情資料的回測結果。`pip install .` 已於 venv 實測通過（`quant` 指令可執行）；`pip install ".[fetch]"` 需網路下載 yfinance，未實測。

## 授權

MIT License，詳見 [`LICENSE`](LICENSE)。
