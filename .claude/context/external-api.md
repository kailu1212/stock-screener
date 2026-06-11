# External API Reference

本專案呼叫的所有外部 HTTP API。新增或修改資料來源時請同步更新此文件。

---

## 速查表

| 來源 | Base URL | 主要用途 | Rate Limit | 認證 |
|------|----------|----------|-----------|------|
| [TWSE](#1-twse-台灣證券交易所) | openapi.twse.com.tw | 上市股價、三大法人、PE、財務 | 無明確限制 | 無 |
| [TPEx](#2-tpex-台灣櫃檯買賣中心) | tpex.org.tw | 上櫃股價、三大法人、PE | 無明確限制 | 無 |
| [FinMind](#3-finmind) | api.finmindtrade.com | 股價歷史、財務、籌碼補齊 | **600 次/小時** | Token |
| [鉅亨網](#4-鉅亨網-cnyes) | cnyes.com/twstock | QFII 外資評等 | 429 偵測 | 無（需偽裝） |
| [Yahoo Finance（美股）](#5-yahoo-finance-美股行情) | query1.finance.yahoo.com | 美股指數 / ADR | 429 偵測 | 無（需偽裝） |
| [Yahoo Finance（除息曆）](#6-yahoo-finance-台股除息日曆) | tw.stock.yahoo.com | 除權息行事曆 | 無明確限制 | 無 |
| [台灣銀行](#7-台灣銀行-匯率) | rate.bot.com.tw | USD/TWD 即期匯率 | 無 | 無 |
| [NVIDIA NIM](#8-nvidia-nim-llm) | integrate.api.nvidia.com | AI 預生成供應鏈分析 | **40 req/min** | API Key |

---

## 1. TWSE 台灣證券交易所

**檔案**：`backend/data/fetcher_twse.py`  
**HTTP 客戶端**：`requests`（標準）

### 1.1 當日全市場收盤價（STOCK_DAY_ALL）

```
GET https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL
```

- 回傳：JSON，全市場當日 OHLCV
- 函式：`fetch_all_prices_today()`
- Timeout：15s

### 1.2 個股歷史日線（STOCK_DAY）

```
GET https://www.twse.com.tw/exchangeReport/STOCK_DAY
    ?response=json&date=YYYYMMDD&stockNo={symbol}
```

- 回傳：JSON，單月資料
- 函式：`fetch_prices_history(symbol, months=2)`
- 注意：日期是「每月第一天」；民國年欄位需轉西元
- Timeout：15s

### 1.3 三大法人買賣超（T86）

```
GET https://www.twse.com.tw/rwd/zh/fund/T86
    ?response=json&date=YYYYMMDD&selectType=ALL
```

- 回傳：JSON
- 函式：`fetch_chips_today()`
- 欄位陷阱：`foreign_net` = col[4] 外陸資 + col[7] 外資自營商（單位：**股**，非張）
- Timeout：15s

### 1.4 融資融券（MI_MARGN）

```
GET https://openapi.twse.com.tw/v1/exchangeReport/MI_MARGN
```

- 回傳：JSON
- 函式：`fetch_margin_today()`
- Timeout：15s

### 1.5 本益比 / 殖利率 / PB（BWIBBU_ALL）

```
GET https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL
```

- 回傳：JSON
- 函式：`fetch_pe_today()`
- Timeout：15s

### 1.6 產業分類 + 公司基本資料（t187ap03_L）

```
GET https://openapi.twse.com.tw/v1/opendata/t187ap03_L
```

- 回傳：JSON
- 函式：`fetch_sector_map()`、`fetch_company_info()`
- Timeout：15s

### 1.7 月營收（t187ap05_L）

```
GET https://openapi.twse.com.tw/v1/opendata/t187ap05_L
```

- 回傳：JSON
- 函式：`fetch_revenue_monthly_all()`
- Timeout：15s

### 1.8 季報財務（t187ap14_L）

```
GET https://openapi.twse.com.tw/v1/opendata/t187ap14_L
```

- 回傳：JSON
- 函式：`fetch_quarterly_financials_all()`
- Timeout：15s

### 1.9 上市股票清單

```
GET https://isin.twse.com.tw/isin/C_public.jsp?strMode=2
```

- 回傳：HTML（Big5 編碼）
- 函式：`fetch_stock_list()`

---

## 2. TPEx 台灣櫃檯買賣中心

**檔案**：`backend/data/fetcher_twse.py`  
**HTTP 客戶端**：`requests`

### 2.1 當日收盤行情

```
GET https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes
```

- 回傳：JSON（**gzip 壓縮**，需偵測 `\x1f\x8b` header 並解壓）
- 函式：`fetch_otc_prices_today()`
- Headers：`Accept-Encoding: gzip`
- Timeout：30s

### 2.2 三大法人買賣超

```
GET https://www.tpex.org.tw/web/stock/3insti/daily_trade/3itrade_hedge_result.php
    ?l=zh-tw&se=EW&t=D&d={ROC_date}
```

- 回傳：JSON
- 函式：`fetch_otc_chips_today()`
- 日期格式：民國年，如 `113/06/11`
- 欄位陷阱：`foreign_net` = col[10]（已含外資自營商）；`trust_net` = col[13]
- Timeout：15s

### 2.3 本益比 / 殖利率 / PB

```
GET https://www.tpex.org.tw/web/stock/aftertrading/peratio_analysis/pera_result.php
    ?l=zh-tw&o=json&d={ROC_date}&c=&s=0,asc
```

- 回傳：JSON
- 函式：`fetch_otc_pe_today()`
- Timeout：15s

### 2.4 產業分類（ISIN）

```
GET https://isin.twse.com.tw/isin/C_public.jsp?strMode=4
```

- 回傳：HTML（Big5 編碼）
- 函式：`fetch_otc_sector_map()`
- Timeout：20s

### 2.5 上櫃月營收

FinMind SDK 補充（見第 3 節）。

---

## 3. FinMind

**檔案**：`backend/data/fetcher_finmind.py`  
**認證**：環境變數 `FINMIND_TOKEN`（`.env` 檔）  
**Rate Limit**：**600 次/小時**，程式內預留 50 次額度 → 有效上限 550 次

### 3.1 REST API（直接 HTTP）

```
GET https://api.finmindtrade.com/api/v4/data
    ?dataset=TaiwanStockPrice
    &data_id={symbol}
    &start_date={YYYY-MM-DD}
    &token={FINMIND_TOKEN}
```

- 函式：`fetch_prices_history_finmind(symbol, months=3)`
- Timeout：20s

### 3.2 Python SDK（DataLoader）

```python
from FinMind.data import DataLoader
dl = DataLoader()
dl.login_by_token(api_token=FINMIND_TOKEN)
```

| SDK 方法 | 用途 | 函式 |
|----------|------|------|
| `taiwan_stock_institutional_investors()` | 三大法人歷史 | `sync_chips_history_all()` |
| `taiwan_stock_margin_purchase_short_sale()` | 融資融券歷史 | `sync_chips_history_all()` |
| `taiwan_stock_month_revenue()` | 上櫃月營收 | `sync_otc_revenue_monthly()` |
| `taiwan_stock_financial_statement()` | EPS、毛利率、營業利益 | `sync_fundamentals_all()` |
| `taiwan_stock_info()` | 股票清單 | 備用 |

**額度監控**：

```python
remaining = dl.api_usage_limit - dl.api_usage
# 低於 RESERVE=50 時停止呼叫
```

---

## 4. 鉅亨網 CNYes

**檔案**：`backend/data/fetcher_cnyes.py`  
**HTTP 客戶端**：`curl_cffi`（TLS 指紋偽裝）  
**用途**：QFII / Factset 聚合外資評等變動

### 反爬蟲機制

- 使用 `curl_cffi impersonate="chrome120"` 偽裝 Chrome TLS/JA3 指紋
- 起手 1–3 秒隨機 jitter
- 429 → 退避 60–120 秒；一般錯誤 → 5–10 秒退避
- 最多 3 次 retry

### 4.1 每日最新評等（簡單 GET）

```
GET https://www.cnyes.com/twstock/board/ratediff.aspx
```

- 函式：`fetch_analyst_ratings()`
- 回傳：HTML，BeautifulSoup 解析
- 資料量：近 7 天約 30 筆
- 排程：每日 18:00 台北時間

### 4.2 歷史區間查詢（POST + 翻頁）

```
POST https://www.cnyes.com/twstock/board/ratediff.aspx
```

- 函式：`fetch_analyst_ratings_range(start_date, end_date)`
- 流程：GET 取 `__VIEWSTATE` → POST 帶日期區間 → 自動翻頁（最多 20 頁）
- 每頁 30 筆；每頁間 1–2 秒 jitter
- 使用場景：啟動時 90 天歷史回填

**POST Form Data：**

```python
# 初始查詢
{
    "__VIEWSTATE": "...",               # 每頁重新擷取
    "__VIEWSTATEGENERATOR": "...",
    "__EVENTTARGET": "",
    "__EVENTARGUMENT": "",
    "ctl00$ContentPlaceHolder1$tbDT01": "2026/03/15",   # 開始日期
    "ctl00$ContentPlaceHolder1$tbDT02": "2026/06/11",   # 結束日期
    "ctl00$ContentPlaceHolder1$Button1": "查詢",
}

# 翻頁（替換查詢按鈕為下一頁）
{
    ...,
    "ctl00$ContentPlaceHolder1$PageHelpSc1$Button3": "下一頁",
}
```

**HTML 解析（9 欄）：**

| Index | 欄位 | 說明 |
|-------|------|------|
| [0] | 評等日期 | YYYYMMDD |
| [1] | 公司代碼 | `6274-台燿` → split `-` 取前段 |
| [2] | 券商 | 固定 `Factset` |
| [3] | 原評等 | 可能空 |
| [4] | 升/降 | 升 / 降 / 重申 / 初評；可能空 |
| [5] | 新評等 | 可能空 |
| [6] | 舊目標價 | 有千分位逗號，`1,745` → `1745.0` |
| [7] | 新目標價 | 同上 |
| [8] | 現價 | **不存 DB**，查詢時由 `stock_prices` 計算 |

> **注意**：鉅亨網本身只保留約 20 天資料，即使指定 90 天區間，最多也只能取得近 20 天歷史。

---

## 5. Yahoo Finance 美股行情

**檔案**：`backend/routers/global_market.py`  
**HTTP 客戶端**：`curl_cffi`（TLS 指紋偽裝）  
**用途**：美股指數 / 台灣 ADR 盤中及收盤快照

```
GET https://query1.finance.yahoo.com/v8/finance/chart/{symbol}
    ?interval=1d&range={days}d
```

- 函式：`_fetch_yahoo_bars(symbol, days=14)`
- 回傳：JSON
- 反爬蟲：`curl_cffi chrome120`；429 退避 20–40 秒；最多 2 次 retry
- 呼叫間隔：0.5–1.5 秒 jitter

**追蹤標的：**

| Symbol | 說明 |
|--------|------|
| `^GSPC` | S&P 500 |
| `^IXIC` | Nasdaq |
| `^DJI` | Dow Jones |
| `^SOX` | Philadelphia Semiconductor |
| `NVDA` | NVIDIA |
| `TSM` | TSMC ADR |
| `QCOM` | Qualcomm |

---

## 6. Yahoo Finance 台股除息日曆

**檔案**：`backend/data/fetcher_calendar.py`  
**HTTP 客戶端**：`requests`

```
GET https://tw.stock.yahoo.com/_td-stock/api/resource/StockServices.symbolCalendars
    ;date={start}-{end};daysAfter=180;eventType=dividend
    ;includedFields=pagination;limit=200;offset={offset}
    ;selectedDate={start};sortBy=date
```

- 函式：`fetch_yahoo_dividends(start, end)`
- 回傳：JSON，自動翻頁（每頁 200 筆）
- 排程：每週一 08:00

**必要 Headers：**

```python
{
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) ...",
    "Accept": "application/json",
    "Referer": "https://tw.stock.yahoo.com/calendar/dividend",
}
```

**必要 Query Params（附在每個請求）：**

```python
{
    "device": "desktop", "ecma": "modern",
    "intl": "tw", "lang": "zh-Hant-TW",
    "region": "TW", "site": "finance",
    "tz": "Asia/Taipei", "ver": "1.4.867",
    "returnMeta": "true",
}
```

---

## 7. 台灣銀行 匯率

**檔案**：`backend/routers/global_market.py`  
**HTTP 客戶端**：`requests`

```
GET https://rate.bot.com.tw/xrt?Lang=zh-TW
```

- 函式：`_fetch_fx_rate()`
- 回傳：HTML，BeautifulSoup 解析 USD 即期買入+賣出均值
- SSL 驗證：停用（`verify=False`，該站憑證有問題）
- Timeout：10s
- 排程：每日 08:00

---

## 8. NVIDIA NIM LLM

**檔案**：`backend/llm/nvidia_nim.py`（待建立）  
**HTTP 客戶端**：`requests`（**不用** `curl_cffi`，NVIDIA 是標準 REST API）  
**用途**：AI 預生成個股/ETF 供應鏈分析、概念標籤、一句話定位  
**環境變數**：`NVIDIA_API_KEY`、`NVIDIA_NIM_MODEL`、`NVIDIA_NIM_BASE_URL`（`.env` 檔）  
**Rate Limit**：**40 req/min**（NVIDIA NIM 免費 tier 全模型統一配額）  
**模型**：`qwen/qwen3.5-122b-a10b`（Qwen MoE，122B 總參數 / 10B activated，中文台股知識優）

### 呼叫方式

```
POST https://integrate.api.nvidia.com/v1/chat/completions
Authorization: Bearer {NVIDIA_API_KEY}
Content-Type: application/json
```

```python
import requests

resp = requests.post(
    f"{NVIDIA_NIM_BASE_URL}/chat/completions",
    headers={
        "Authorization": f"Bearer {NVIDIA_API_KEY}",
        "Content-Type": "application/json",
    },
    json={
        "model": NVIDIA_NIM_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user",   "content": f"股票代碼：{symbol}，公司名稱：{name}"},
        ],
        "temperature": 0.2,
        "max_tokens": 1024,
    },
    timeout=60,
)
content = resp.json()["choices"][0]["message"]["content"]
data = json.loads(content)   # 模型直接輸出乾淨 JSON，無需 strip markdown
```

### 個股 Prompt（System）

```
你是台股產業分析師。針對給定的台股代碼與名稱，輸出嚴格 JSON：
{
  "one_liner": "<不超過 40 字的公司定位>",
  "tags": ["<概念標籤1>", ...],
  "upstream":   [{"symbol":"<4碼>","name":"<公司>","relation":"<供應原料/設備/IP>"}],
  "midstream":  [{"symbol":"...","name":"...","relation":"<同業競爭>"}],
  "downstream": [{"symbol":"...","name":"...","relation":"<客戶/終端應用>"}]
}
規則：
- tags 最多 5 個，例：「AI 伺服器」「CoWoS」「IP 矽智財」
- upstream/midstream/downstream 各 3-5 檔，必須是台股上市櫃公司（4 位數代碼）
- 若你不確定關聯，寧可少填也不要編造
- 只輸出 JSON，不要 markdown 圍欄、不要解釋文字
```

### ETF Prompt（System）

```
你是台股 ETF 分析師。針對給定的 ETF 代碼與名稱，輸出嚴格 JSON：
{
  "one_liner": "<不超過 40 字的 ETF 定位與選股邏輯>",
  "tags": ["<投資主題1>", ...],
  "holdings": [{"symbol":"<4碼>","name":"<公司>"}]
}
規則：
- tags 最多 5 個，例：「高股息」「半導體」「低波動」「ESG」
- holdings 為 Top 10 成分股，必須是台股上市櫃公司
- 只輸出 JSON
```

### Rate Limit 控制

```python
import time

class TokenBucket:
    """40 req/min → 每 1.5 秒發一個請求。"""
    def __init__(self, rate=40, per=60):
        self.interval = per / rate  # 1.5s

    def wait(self):
        time.sleep(self.interval)
```

### 回傳範例（3014 聯陽）

```json
{
  "one_liner": "聯陽科技專注於晶片組、USB 控制器及 AIoT 晶片設計，為台灣 IC 設計龍頭之一。",
  "tags": ["IC 設計", "晶片組", "USB 控制器", "AIoT", "半導體"],
  "upstream": [
    {"symbol": "2337", "name": "旺宏", "relation": "供應晶圓代工"},
    {"symbol": "2303", "name": "聯電", "relation": "供應晶圓代工"},
    {"symbol": "2454", "name": "聯發科", "relation": "技術授權/IP 合作"}
  ],
  "midstream": [
    {"symbol": "3034", "name": "聯詠", "relation": "同業競爭"},
    {"symbol": "2448", "name": "晶豪科", "relation": "同業競爭"}
  ],
  "downstream": [
    {"symbol": "2308", "name": "台達電", "relation": "客戶/電源管理應用"},
    {"symbol": "2377", "name": "微星",   "relation": "客戶/主機板應用"},
    {"symbol": "2353", "name": "華碩",   "relation": "客戶/終端設備應用"}
  ]
}
```

---

## 新增資料來源 Checklist

1. 在 `backend/data/fetcher_<source>.py` 實作 fetcher
2. 在 `backend/data/sync.py` 實作對應的 `sync_<source>()` 函式
3. 在 `backend/scheduler.py` 加入排程
4. 更新本文件的速查表與詳細說明
5. 更新 `.claude/context/db.md`（若有新 table）
