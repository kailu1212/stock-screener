-- =============================================================
-- stock-screener 完整資料庫 Schema（SQLite）
-- 對應 backend/models.py，供手動匯入 / 備份 / 重建使用
-- =============================================================

PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

-- -------------------------------------------------------------
-- 1. stocks — 基本資料主檔
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS stocks (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol        VARCHAR(10)  NOT NULL UNIQUE,
    name          VARCHAR(50)  NOT NULL,
    market        VARCHAR(10),                    -- 'TWSE' | 'OTC'
    industry      VARCHAR(50),                    -- 產業別，如 '半導體業'
    listing_date  VARCHAR(10),                    -- 'YYYY-MM-DD'
    founding_date VARCHAR(10),                    -- 'YYYY-MM-DD'
    chairman      VARCHAR(50),
    ceo           VARCHAR(50),
    spokesperson  VARCHAR(50),
    phone         VARCHAR(20),
    address       VARCHAR(200),
    paid_capital  REAL,                           -- 實收資本額（億元）
    website       VARCHAR(200),
    updated_at    DATETIME
);

-- -------------------------------------------------------------
-- 2. stock_prices — 每日收盤價（OHLCV）
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS stock_prices (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol  VARCHAR(10) NOT NULL,
    date    DATE        NOT NULL,
    open    REAL,
    high    REAL,
    low     REAL,
    close   REAL,
    volume  INTEGER,                              -- 成交量（股）
    UNIQUE (symbol, date)
);

CREATE INDEX IF NOT EXISTS idx_stock_prices_symbol_date
    ON stock_prices (symbol, date DESC);

-- -------------------------------------------------------------
-- 3. fundamentals — 財務基本面（季 / 月）
-- -------------------------------------------------------------
-- period 格式：
--   月營收    → 'YYYY-MM'，如 '2025-03'
--   季報      → 'YYYY-QN'，如 '2025-Q1'
--   年報      → 'YYYY'
--   FinMind無資料占位符 → 'NODATA'（防止無限重試）
CREATE TABLE IF NOT EXISTS fundamentals (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol           VARCHAR(10) NOT NULL,
    period           VARCHAR(10) NOT NULL,
    revenue          REAL,                        -- 月營收（千元）
    revenue_yoy      REAL,                        -- 月營收年增率（%）
    gross_margin     REAL,                        -- 毛利率（%），季報
    operating_margin REAL,                        -- 營業利益率（%）
    net_margin       REAL,                        -- 淨利率（%）
    eps              REAL,                        -- 每股盈餘（元），季報
    eps_forecast     REAL,                        -- 預估 EPS（近四季累計）
    dividend_yield   REAL,                        -- 殖利率（%），TWSE BWIBBU_ALL
    pb_ratio         REAL,                        -- 股價淨值比
    UNIQUE (symbol, period)
);

-- -------------------------------------------------------------
-- 4. chips — 三大法人 / 融資融券（每日）
-- -------------------------------------------------------------
-- 單位：股（前端顯示時除 1000 轉換為張）
CREATE TABLE IF NOT EXISTS chips (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol         VARCHAR(10) NOT NULL,
    date           DATE        NOT NULL,
    foreign_net    INTEGER,                       -- 外資買賣超（股）
    trust_net      INTEGER,                       -- 投信買賣超（股）
    dealer_net     INTEGER,                       -- 自營商買賣超（股）
    margin_balance INTEGER,                       -- 融資餘額（股）
    short_balance  INTEGER,                       -- 融券餘額（股）
    margin_ratio   REAL,                          -- 資券比（%）
    top1000_ratio  REAL,                          -- 千張大戶持股比例（%）
    UNIQUE (symbol, date)
);

-- -------------------------------------------------------------
-- 5. watchlist — 自選股
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS watchlist (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol   VARCHAR(10) NOT NULL,
    owner    VARCHAR(50) NOT NULL DEFAULT '預設',
    note     TEXT,
    added_at DATETIME NOT NULL DEFAULT (datetime('now')),
    UNIQUE (symbol, owner)
);

-- -------------------------------------------------------------
-- 6. sync_logs — 排程同步紀錄
-- -------------------------------------------------------------
-- sync_type 值：'prices' | 'chips' | 'pe' | 'margin' | 'revenue'
--              'fundamentals' | 'fundamentals_all' | 'calendar'
--              'analyst_ratings' | 'analyst_ratings_history'
--              'watchdog' | 'supply_chain'
CREATE TABLE IF NOT EXISTS sync_logs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    sync_type   VARCHAR(20) NOT NULL,
    status      VARCHAR(10) NOT NULL,             -- 'success' | 'fail' | 'skipped' | 'ok' | 'triggered'
    records     INTEGER,                          -- 本次寫入筆數
    error_msg   TEXT,
    started_at  DATETIME,
    finished_at DATETIME
);

-- -------------------------------------------------------------
-- 7. calendar_events — 除權息行事歷
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS calendar_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    event_date  DATE        NOT NULL,
    event_type  VARCHAR(20) NOT NULL,             -- 'dividend' | 'ex_dividend' | ...
    symbol      VARCHAR(12) NOT NULL,
    name        VARCHAR(40) NOT NULL,
    kind        VARCHAR(10),                      -- '現金股利' | '股票股利'
    cash        REAL,                             -- 現金股利（元/股）
    stock       REAL,                             -- 股票股利（元/股）
    pay_date    DATE,
    fetched_at  DATETIME NOT NULL DEFAULT (datetime('now')),
    UNIQUE (event_date, event_type, symbol)
);

-- -------------------------------------------------------------
-- 8. analyst_ratings — QFII 外資分析師評等（鉅亨網）
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS analyst_ratings (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    rating_date    DATE        NOT NULL,
    symbol         VARCHAR(10) NOT NULL,
    analyst_source VARCHAR(20) NOT NULL DEFAULT 'Factset',
    action         VARCHAR(10),                   -- '調升' | '調降' | '維持' | '新增'
    old_rating     VARCHAR(20),
    new_rating     VARCHAR(20),
    old_target     REAL,                          -- 前目標價（元）
    new_target     REAL,                          -- 新目標價（元）
    fetched_at     DATETIME NOT NULL,
    UNIQUE (rating_date, symbol, analyst_source)
);

-- -------------------------------------------------------------
-- 9. stock_supply_chain — AI 供應鏈分析（主表）
-- -------------------------------------------------------------
-- JSON 節點格式（upstream / midstream / downstream 每個元素）：
--   {"symbol": "2330", "name": "台積電", "relation": "晶圓代工夥伴，提供先進製程服務"}
--
-- holdings 格式（ETF 成分股）：
--   {"symbol": "2330", "name": "台積電"}  ← relation 可選
--
-- model_version = 'manual' 表示人工匯入，不會被季度批次覆蓋
-- competitive_advantage / investment_thesis / risk_factor 為 L2 分析欄位，僅供展示，不參與任何評分／排名
CREATE TABLE IF NOT EXISTS stock_supply_chain (
    symbol        VARCHAR(10) PRIMARY KEY,
    asset_type    VARCHAR(10) NOT NULL,           -- 'stock' | 'etf'
    one_liner     TEXT,                           -- 60-80字公司定位簡介
    tags          JSON,                           -- ["AI伺服器", "HBM", "IC設計"]
    upstream      JSON,                           -- 上游供應商節點陣列
    midstream     JSON,                           -- 同業競爭者節點陣列
    downstream    JSON,                           -- 下游客戶節點陣列
    holdings      JSON,                           -- ETF 成分股（股票為 NULL）
    competitive_advantage TEXT,                -- L2 AI 分析：核心競爭力（50-120 字）
    investment_thesis     TEXT,                -- L2 AI 分析：投資邏輯（50-120 字）
    risk_factor           TEXT,                -- L2 AI 分析：風險因素（50-120 字）
    generated_at  DATETIME NOT NULL,
    model_version VARCHAR(50)                     -- LLM 模型 ID 或 'manual'
);

-- -------------------------------------------------------------
-- 10. stock_tags — 產業 / 主題標籤（從 stock_supply_chain.tags 展開）
-- -------------------------------------------------------------
-- 每次 _write_batch() 寫入 stock_supply_chain 時，
-- 同步刪除舊 tags 並重新 bulk_save，保持與 JSON 同步。
-- 用途：前端篩選器 / sector RS 計算
CREATE TABLE IF NOT EXISTS stock_tags (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol VARCHAR(10) NOT NULL,
    tag    VARCHAR(50) NOT NULL,
    UNIQUE (symbol, tag)
);

CREATE INDEX IF NOT EXISTS idx_stock_tags_tag
    ON stock_tags (tag);
