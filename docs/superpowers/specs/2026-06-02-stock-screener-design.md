# 台股選股工具 — 設計文件

**日期：** 2026-06-02  
**路徑：** `/Users/lyon/Documents/vscode/stock-screener`

---

## 1. 專案目標

打造一個個人使用的台股選股工具，整合基本面、技術面、籌碼面三大核心演算法，實作「三步驟濾網」從全市場 1,700 檔股票中精選出候選股，並提供互動式前端 UI 供日常盯盤使用。

---

## 2. 技術選型

| 面向 | 技術 | 理由 |
|------|------|------|
| 後端框架 | FastAPI | 輕量、async 支援、自動 API 文件 |
| 排程 | APScheduler | 內建於後端，無需額外服務 |
| ORM | SQLAlchemy | 搭配 SQLite，零設定 |
| 資料庫 | SQLite | 個人工具足夠，單檔易管理 |
| 基本面 / 籌碼面資料 | FinMind API | 台灣最完整開源金融資料 |
| 技術面 / 補充資料 | yfinance | 免費、穩定、歷史資料完整 |
| 前端框架 | React + TypeScript | UI 自由度最高，長期可維護 |
| K 線圖表 | TradingView Lightweight Charts | 專業級 K 線，開源免費 |
| 部署 | 本機優先，未來可 Docker 化 | 個人工具階段不需上雲 |

---

## 3. 資料來源分工

| 資料類型 | 來源 |
|---------|------|
| 每日 OHLCV（股價） | yfinance（主）/ FinMind（備援） |
| 月營收、毛利率、EPS | FinMind |
| 三大法人買賣超 | FinMind |
| 融資融券 | FinMind |
| 股權分散表（大戶持股） | FinMind |
| 技術指標計算 | 後端即時計算（pandas-ta） |

---

## 4. 資料庫 Schema（SQLite）

### stocks
```sql
CREATE TABLE stocks (
    id          INTEGER PRIMARY KEY,
    symbol      TEXT NOT NULL UNIQUE,  -- e.g. "2330"
    name        TEXT NOT NULL,          -- e.g. "台積電"
    market      TEXT,                   -- "TWSE" or "TPEx"
    industry    TEXT,
    updated_at  DATETIME
);
```

### stock_prices
```sql
CREATE TABLE stock_prices (
    id          INTEGER PRIMARY KEY,
    symbol      TEXT NOT NULL,
    date        DATE NOT NULL,
    open        REAL, high REAL, low REAL, close REAL,
    volume      INTEGER,
    UNIQUE(symbol, date)
);
```

### fundamentals
```sql
CREATE TABLE fundamentals (
    id              INTEGER PRIMARY KEY,
    symbol          TEXT NOT NULL,
    period          TEXT NOT NULL,  -- "2026-05" (月) or "2026Q1" (季)
    revenue         REAL,           -- 月營收
    revenue_yoy     REAL,           -- YoY 成長率
    gross_margin    REAL,           -- 毛利率
    operating_margin REAL,          -- 營業利益率
    net_margin      REAL,           -- 淨利率
    eps             REAL,           -- 每股盈餘
    eps_forecast    REAL,           -- 全年預估 EPS
    UNIQUE(symbol, period)
);
```

### chips
```sql
CREATE TABLE chips (
    id              INTEGER PRIMARY KEY,
    symbol          TEXT NOT NULL,
    date            DATE NOT NULL,
    foreign_net     INTEGER,   -- 外資買賣超（張）
    trust_net       INTEGER,   -- 投信買賣超（張）
    dealer_net      INTEGER,   -- 自營商買賣超（張）
    margin_balance  INTEGER,   -- 融資餘額
    short_balance   INTEGER,   -- 融券餘額
    margin_ratio    REAL,      -- 券資比
    top1000_ratio   REAL,      -- 千張大戶持股比率（每週五更新，非每日）
    UNIQUE(symbol, date)
);
```

### watchlist
```sql
CREATE TABLE watchlist (
    id          INTEGER PRIMARY KEY,
    symbol      TEXT NOT NULL UNIQUE,
    note        TEXT,
    added_at    DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

### sync_logs
```sql
CREATE TABLE sync_logs (
    id          INTEGER PRIMARY KEY,
    sync_type   TEXT NOT NULL,   -- "prices" | "chips" | "fundamentals" | "manual"
    status      TEXT NOT NULL,   -- "success" | "failed" | "partial"
    records     INTEGER,         -- 更新筆數
    error_msg   TEXT,
    started_at  DATETIME,
    finished_at DATETIME
);
```

---

## 5. 後端架構

```
backend/
├── main.py                  # FastAPI app 入口，CORS 設定
├── scheduler.py             # APScheduler：每日 16:00 觸發資料更新
├── database.py              # SQLAlchemy engine / session
├── models.py                # ORM 模型
├── data/
│   ├── fetcher_finmind.py   # FinMind API 封裝
│   ├── fetcher_yfinance.py  # yfinance 封裝
│   └── sync.py              # 協調兩個來源，寫入 SQLite
├── indicators/
│   ├── technical.py         # MA、KD、RSI、MACD（pandas-ta）
│   ├── fundamental.py       # PE 計算、YoY 計算
│   └── chips.py             # 籌碼強弱評分
├── screener/
│   └── pipeline.py          # 三步驟濾網邏輯，條件可參數化
└── routers/
    ├── stocks.py             # GET /stocks, GET /stocks/{symbol}
    ├── screener.py           # POST /screener/run
    ├── watchlist.py          # GET/POST/DELETE /watchlist
    └── sync.py               # POST /sync/trigger（手動刷新）
```

### 主要 API 端點

| Method | Path | 說明 |
|--------|------|------|
| `POST` | `/screener/run` | 執行三步驟濾網，回傳結果 |
| `GET` | `/stocks/{symbol}` | 個股三大面向完整資料 |
| `GET` | `/stocks/{symbol}/chart` | K 線 + 技術指標資料 |
| `GET` | `/watchlist` | 取得觀察清單 |
| `POST` | `/watchlist` | 新增股票到觀察清單 |
| `DELETE` | `/watchlist/{symbol}` | 移除觀察清單 |
| `POST` | `/sync/trigger` | 手動觸發資料更新 |
| `GET` | `/sync/status` | 查詢最後更新時間與狀態 |

---

## 6. 三步驟濾網邏輯

`screener/pipeline.py` 接受前端傳入的條件參數，依序執行：

```python
# 輸入參數結構（皆有預設值）
class ScreenerParams(BaseModel):
    # Step 1 基本面
    min_eps_forecast: float = 0       # 預估 EPS 下限
    min_gross_margin: float = 15.0    # 毛利率下限（%）
    min_revenue_yoy: float = 0        # 營收 YoY 下限（%）
    max_pe: float = 40.0              # PE 上限

    # Step 2 籌碼面
    foreign_days: int = 5             # 外資連買天數
    trust_days: int = 3               # 投信連買天數
    max_margin_growth_ratio: float = 1.5  # 融資增幅 / 股價增幅上限

    # Step 3 技術面
    above_ma20: bool = True           # 需站上月線
    max_kd_k: float = 80              # KD K 值上限（避免超買）
```

**回傳格式：**
```json
{
  "step1_count": 87,
  "step2_count": 23,
  "step3_count": 7,
  "results": [
    {
      "symbol": "2330",
      "name": "台積電",
      "price": 950,
      "eps_forecast": 42.5,
      "pe": 22.4,
      "gross_margin": 56.2,
      "revenue_yoy": 38.0,
      "foreign_net_5d": 45200,
      "trust_net_5d": 8300,
      "above_ma20": true,
      "kd_k": 72.1,
      "rsi14": 61.3
    }
  ]
}
```

---

## 7. 前端架構

```
frontend/
├── src/
│   ├── App.tsx
│   ├── pages/
│   │   ├── Scanner.tsx        # 全市場掃描頁
│   │   ├── Watchlist.tsx      # 觀察清單頁
│   │   └── StockDetail.tsx    # 個股詳情頁
│   ├── components/
│   │   ├── Sidebar.tsx        # 左側導覽列（含更新時間 + 手動刷新）
│   │   ├── FilterPanel.tsx    # 三步驟條件設定面板
│   │   ├── StepIndicator.tsx  # 步驟漏斗計數（1743 → 32 → 5）
│   │   ├── StockTable.tsx     # 篩選結果排行表（可排序）
│   │   ├── ChartPanel.tsx     # TradingView K 線 + 指標切換
│   │   └── MetricCards.tsx    # 個股三大面向指標卡片
│   ├── api/
│   │   └── client.ts          # axios 封裝，統一打 FastAPI
│   └── types/
│       └── stock.ts           # TypeScript 型別定義
```

### UI 頁面說明

**掃描頁（Scanner）**
- 頂部三步驟進度條，顯示每步驟篩出數量
- 可展開/收合的條件面板（Step 1/2/3 分區）
- 執行篩選按鈕 → 結果表格（代號、名稱、股價、EPS、PE、毛利率、YoY、操作）
- 表格每欄可點擊排序，股票代號可點擊跳轉個股詳情頁
- 每行有「加入觀察清單」按鈕

**觀察清單頁（Watchlist）**
- 顯示已加入的股票，同樣可看三大面向摘要
- 可移除股票、可新增備註

**個股詳情頁（StockDetail）**
- 左側：K 線圖（TradingView），底部可切換 KD / RSI / MACD
- 右側：三個指標卡片（基本面 / 籌碼面 / 技術面）
- 頂部：股票名稱、最新收盤股價、外部連結（Yahoo Finance）

---

## 8. 資料更新排程

| 時間 | 動作 |
|------|------|
| 每日 16:00 | 抓取當日收盤價（yfinance） |
| 每日 18:00 | 抓取三大法人、融資券（FinMind，待交易所公布） |
| 每月 10 日 | 抓取上月月營收（FinMind） |
| 每季（1/3/5/8 月 15 日）| 抓取毛利率、EPS（FinMind，財報公布後約 45 天） |
| 手動觸發 | `POST /sync/trigger`，前端「手動刷新」按鈕 |

---

## 9. 錯誤處理策略

- FinMind API 失敗時，自動 fallback 到 yfinance 補充（股價資料）
- 每次 sync 結果記錄到 `sync_logs` 表（成功/失敗/筆數），前端可查詢
- FinMind 免費版有日限額，排程時間錯開尖峰，超額時寫入警告 log

---

## 10. 啟動方式（本機）

```bash
# 後端
cd backend
pip install -r requirements.txt
uvicorn main:app --reload --port 8000

# 前端
cd frontend
npm install
npm run dev   # Vite，預設 http://localhost:5173
```

---

## 11. 未來擴充（不在本期範疇）

- Docker Compose 一鍵啟動前後端
- 部署至 Railway / Render
- 回測功能（持有 N 天後的報酬率統計）
- Email / Line 通知（當觀察清單股票符合買點條件）
