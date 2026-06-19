# Database Schema

本專案使用 SQLite（WAL mode），檔案位於 docker volume `sqlite_data`：

- **容器內路徑**：`/data/stock_screener.db`
- **DATABASE_URL**：`sqlite:////data/stock_screener.db`
- **連線參數**：`check_same_thread=False`, `timeout=30s`, `PRAGMA journal_mode=WAL`, `busy_timeout=30000`, `synchronous=NORMAL`
- **ORM**：SQLAlchemy 2.x，schema 定義在 `backend/models.py`，初始化在 `backend/database.py::init_db()`

> 本文檔反映「正式環境實際 schema」（從 live DB dump），與 `models.py` 互為對照。若兩者不一致，以 live DB 為準（過去曾用 `ALTER TABLE` 直接加欄位，未經 migration tool）。

---

## Tables

### `stocks` — 上市/上櫃股票主檔
單筆 per symbol。靜態元資料 + 公司資訊。

| Column | Type | Note |
|---|---|---|
| `id` | INTEGER PK | |
| `symbol` | VARCHAR(10) UNIQUE NOT NULL | 證券代號，如 `2330` |
| `name` | VARCHAR(50) NOT NULL | 公司名稱 |
| `market` | VARCHAR(10) | `TWSE` / `OTC` |
| `industry` | VARCHAR(50) | 產業別（已 normalize，去除「業」字尾） |
| `listing_date` | TEXT | 上市日期 `YYYY-MM-DD` |
| `founding_date` | TEXT | 成立日期 |
| `chairman` | TEXT | 董事長 |
| `ceo` | TEXT | 總經理 |
| `spokesperson` | TEXT | 發言人 |
| `phone` | TEXT | 公司電話 |
| `address` | TEXT | 公司地址 |
| `paid_capital` | REAL | 實收資本額（元） |
| `website` | TEXT | 公司網站 |
| `updated_at` | DATETIME | |
| `tags_locked` | INTEGER NOT NULL DEFAULT 0 | symbol 級 LLM lock；1 = 禁止 LLM 覆寫 stock_tags |

**目前約 1,982 筆。**

---

### `stock_prices` — 日 K 線
| Column | Type | Note |
|---|---|---|
| `id` | INTEGER PK | |
| `symbol` | VARCHAR(10) NOT NULL | |
| `date` | DATE NOT NULL | |
| `open` / `high` / `low` / `close` | FLOAT | |
| `volume` | INTEGER | 成交股數（不是張） |

UNIQUE(`symbol`, `date`)

> 全市場歷史 ≥ 8 個月（供 MA60/KD/RSI 計算）。約 130k 筆。
> 國定假日 / 颱風假停止寫入；個股無成交時沿用前一日收盤、`volume=0`。

---

### `fundamentals` — 基本面（季報 + 月營收 + PE/PB/殖利率）
**單表混合三種週期**，由 `period` 欄位區分。

| Column | Type | Note |
|---|---|---|
| `id` | INTEGER PK | |
| `symbol` | VARCHAR(10) NOT NULL | |
| `period` | VARCHAR(10) NOT NULL | 季報 `YYYY-Qx`、月營收 `YYYY-MM`、日 PE/PB `YYYY-MM-DD` |
| `revenue` | FLOAT | 月營收（千元） |
| `revenue_yoy` | FLOAT | 月營收年增率（%） |
| `gross_margin` | FLOAT | 毛利率（%） |
| `operating_margin` | FLOAT | 營業利益率（%） |
| `net_margin` | FLOAT | 淨利率（%） |
| `eps` | FLOAT | |
| `eps_forecast` | FLOAT | sync_pe 時 = `close / pe` |
| `dividend_yield` | REAL | 殖利率（%） |
| `pb_ratio` | REAL | 股價淨值比 |

UNIQUE(`symbol`, `period`)

> 由於 period 格式混用，要查月營收請過濾 `period LIKE '____-__'`、季報用 `LIKE '____-Q_'`、日資料用 `LIKE '____-__-__'`。約 43k 筆。

---

### `chips` — 三大法人 + 融資券
| Column | Type | Note |
|---|---|---|
| `id` | INTEGER PK | |
| `symbol` | VARCHAR(10) NOT NULL | |
| `date` | DATE NOT NULL | |
| `foreign_net` | INTEGER | 外資買賣超（**股**，不是張）|
| `trust_net` | INTEGER | 投信買賣超（股） |
| `dealer_net` | INTEGER | 自營商合計（含避險，股） |
| `margin_balance` | INTEGER | 融資餘額（張） |
| `short_balance` | INTEGER | 融券餘額（張） |
| `margin_ratio` | FLOAT | 融資使用率（%） |
| `top1000_ratio` | FLOAT | 大戶持股比（保留欄位，目前未填） |

UNIQUE(`symbol`, `date`)

> ⚠️ 三大法人單位是「股」不是「張」（÷1000 = 張）。要算金額用 `foreign_net * stock_prices.close`。
>
> **欄位對應陷阱**：
> - TWSE T86 `foreign_net` = col[4] 外陸資 + col[7] 外資自營商
> - TPEx `foreign_net` = col[10] 外資合計（已含外資自營商）
> - TPEx `trust_net` = col[13]（**不是 col[10]，那是外資合計**）
> - 兩處的 `dealer_net` = 自營合計（含避險），TWSE col[11] / TPEx col[22]
>
> 約 19k 筆。歷史補齊靠 `sync_chips_history_all`（FinMind，500/hr）。

---

### `watchlist` — 自選股清單
| Column | Type | Note |
|---|---|---|
| `id` | INTEGER PK | |
| `symbol` | VARCHAR(10) NOT NULL | |
| `owner` | TEXT NOT NULL DEFAULT `'預設'` | 清單名稱 |
| `note` | TEXT | 備註 |
| `added_at` | DATETIME NOT NULL | |

UNIQUE(`symbol`, `owner`)

---

### `sync_logs` — 同步任務日誌
| Column | Type | Note |
|---|---|---|
| `id` | INTEGER PK | |
| `sync_type` | VARCHAR(20) NOT NULL | `prices`, `chips`, `pe`, `revenue_monthly`, `quarterly_financials`, `chips_history_all`, `calendar`, `sector`, `fundamentals_all`, `otc_revenue`, `otc_history`, `stock_list`, `company_info` 等 |
| `status` | VARCHAR(10) NOT NULL | `success` / `partial` / `failed` / `skipped` / `running` / `rate_limited` |
| `records` | INTEGER | 寫入筆數 |
| `error_msg` | TEXT | 失敗原因 / skip 原因 |
| `started_at` / `finished_at` | DATETIME | |

> 用法：判斷 cron job 上次跑成功的時間 → `SELECT MAX(finished_at) FROM sync_logs WHERE sync_type='chips' AND status='success'`。

---

### `calendar_events` — 除權息行事曆
| Column | Type | Note |
|---|---|---|
| `id` | INTEGER PK | |
| `event_date` | DATE NOT NULL | 除權息日 |
| `event_type` | VARCHAR(20) NOT NULL | `exdividend` 等 |
| `symbol` | VARCHAR(12) NOT NULL | |
| `name` | VARCHAR(40) NOT NULL | |
| `kind` | VARCHAR(10) | `cash` / `stock` / `both` |
| `cash` | FLOAT | 現金股利 |
| `stock` | FLOAT | 股票股利 |
| `pay_date` | DATE | 發放日 |
| `fetched_at` | DATETIME NOT NULL | |

UNIQUE(`event_date`, `event_type`, `symbol`)

---

## 連線方式（local 驗證）

DB 在 docker named volume 裡，host 端不能直接 open。三種方式：

### 方式 1：容器內互動式 SQL（推薦做臨時查詢）
容器內**沒有 sqlite3 binary**，要走 Python：
```bash
docker compose exec backend python -c "
from sqlalchemy import create_engine, text
e = create_engine('sqlite:////data/stock_screener.db')
with e.connect() as c:
    rows = c.execute(text('SELECT symbol, name, industry FROM stocks LIMIT 5')).fetchall()
    for r in rows: print(r)
"
```

### 方式 2：複製 snapshot 到 host 端，用本地工具開
```bash
docker compose cp backend:/data/stock_screener.db ./local_snapshot.db
sqlite3 ./local_snapshot.db   # 或用 DB Browser for SQLite / TablePlus 開
```
> snapshot 是當下時點的副本，後續寫入不會反映。要再次同步就重跑 `cp`。

### 方式 3：常駐讀取（GUI 工具如 TablePlus）
找出 volume 在 host 的實際位置：
```bash
docker volume inspect stock-screener_sqlite_data
# → Mountpoint: /var/lib/docker/volumes/stock-screener_sqlite_data/_data
```
macOS Docker Desktop 的這條路徑在 Linux VM 裡，host 端 GUI 開不到。建議走方式 2。

---

## 常用查詢

```sql
-- 最新一天的三大法人前 10 大買超
SELECT s.symbol, s.name, c.foreign_net, c.trust_net, c.dealer_net
FROM chips c JOIN stocks s ON c.symbol = s.symbol
WHERE c.date = (SELECT MAX(date) FROM chips)
ORDER BY (c.foreign_net + c.trust_net + c.dealer_net) DESC
LIMIT 10;

-- 各 sync 任務的最後一次成功時間
SELECT sync_type, MAX(finished_at) AS last_success
FROM sync_logs WHERE status='success'
GROUP BY sync_type ORDER BY last_success DESC;

-- 某日是否為交易日（看當天有沒有寫入 chips 資料）
SELECT date, COUNT(*) AS rows FROM chips
WHERE date >= date('now','-10 days')
GROUP BY date ORDER BY date DESC;

-- 某股票最新一年的月營收 YoY
SELECT period, revenue, revenue_yoy FROM fundamentals
WHERE symbol='2330' AND period LIKE '____-__'
ORDER BY period DESC LIMIT 12;
```

### `analyst_ratings`（外資評等）

| 欄位 | 型別 | 說明 |
|---|---|---|
| `id` | INTEGER PK | |
| `rating_date` | DATE NOT NULL | 評等日 |
| `symbol` | VARCHAR(10) NOT NULL | 股票代號 |
| `analyst_source` | VARCHAR(20) NOT NULL | 來源（目前固定 `'Factset'`） |
| `action` | VARCHAR(10) | 升 / 降 / 重申 / 初評；可 NULL（鉅亨網來源常空） |
| `old_rating` | VARCHAR(20) | 原評等：強力買進 / 買進 / 加碼 / 觀望 / 中立 / 減碼 / 賣出；可 NULL |
| `new_rating` | VARCHAR(20) | 新評等；同上；可 NULL |
| `old_target` | FLOAT | 舊目標價 TWD；可 NULL |
| `new_target` | FLOAT | 新目標價 TWD；可 NULL |
| `fetched_at` | DATETIME NOT NULL | 抓取時間（UTC） |

**Constraints**：`UNIQUE(rating_date, symbol, analyst_source)`

**Indexes**：`idx_analyst_ratings_date(rating_date DESC)`、`idx_analyst_ratings_symbol(symbol)`

**設計重點**：
- 事件流 table — 一股可多筆，與 `stocks` 一對多
- 不存「現價」「漲跌空間」，這些是查詢時 JOIN `stock_prices` 算的衍生值
- 來源欄保留，未來可加入 MoneyDJ / 個別券商
- 鉅亨網 ratediff.aspx 為 Factset 聚合，**不顯示個別券商**

---

### `stock_supply_chain` — AI 供應鏈分析（主表）

| 欄位 | 型別 | 說明 |
|---|---|---|
| `symbol` | VARCHAR(10) PK | 股票代號 |
| `asset_type` | VARCHAR(10) NOT NULL | `'stock'` 或 `'etf'` |
| `one_liner` | TEXT | 60-80 字公司定位簡介 |
| `tags` | JSON | 主題標籤陣列，如 `["AI伺服器", "HBM"]` |
| `upstream` | JSON | 上游供應商節點陣列 |
| `midstream` | JSON | 同業競爭者節點陣列 |
| `downstream` | JSON | 下游客戶節點陣列 |
| `holdings` | JSON | ETF 成分股（股票為 NULL） |
| `competitive_advantage` | TEXT | L2 AI 分析：核心競爭力（50-120 字） |
| `investment_thesis` | TEXT | L2 AI 分析：投資邏輯（50-120 字） |
| `risk_factor` | TEXT | L2 AI 分析：風險因素（50-120 字） |
| `generated_at` | DATETIME NOT NULL | 資料產生時間 |
| `model_version` | VARCHAR(50) | LLM 模型 ID 或 `'manual'` |

---

### `stock_tags` — 概念股標籤

| Column | Type | Note |
|---|---|---|
| `id` | INTEGER PK | |
| `symbol` | VARCHAR(10) NOT NULL | 股票代號 |
| `tag` | VARCHAR(50) NOT NULL | 概念標籤，如 `AI伺服器` |
| `source` | VARCHAR(10) NOT NULL DEFAULT `'llm'` | `'llm'` / `'manual'` |
| `updated_at` | DATETIME | 最後更新時間 |

UNIQUE(`symbol`, `tag`)；INDEX(`tag`)

---

### `tag_aliases` — 概念股 tag 同義詞對應

| Column | Type | Note |
|---|---|---|
| `alias` | VARCHAR(50) PK | 例: `AI 伺服器` |
| `canonical` | VARCHAR(50) NOT NULL | 例: `AI伺服器` |
| `created_at` | DATETIME NOT NULL | |

INDEX(`canonical`)

> 寫入 `stock_tags` 前由 `backend/services/tag_normalize.py::normalize_tag()` 對照，
> 命中時自動換成 canonical。單向對應，禁止鏈式 (A→B→C)。

---

## ADR-001：L2 / L3 欄位禁止參與評分

**範疇：** `stock_supply_chain` 表中的下列欄位
- `one_liner`、`competitive_advantage`、`investment_thesis`、`risk_factor`
- `upstream`、`midstream`、`downstream`、`tags`
- 以及 `stock_tags` table 內所有 row

**規則：** 上述欄位皆為 LLM 生成、僅供前端展示。任何「排名 / 評分 / 選股 / 推薦 / 主題熱度 / 受惠分數」邏輯一律 **不得** import。新增 scoring / ranking 模組（位於 `backend/scoring/` 或 `backend/screener/`）時，code review 必須確認沒有引用上述欄位／表。

**理由：** LLM 生成內容平均可信度 70–95%，個案可能 20%。把不可信資料丟進評分會污染選股結果，且因為「分數有跑出來」會被誤認為可信。隔離 L2/L3 是設計核心。

**回溯：** 對應 spec `Desktop/2026-06-12-ai-summary-fields-design.md` 第 3.1 節。

> `competitive_advantage` / `investment_thesis` / `risk_factor` 為 **L2 分析欄位**（LLM 生成，70–95% 信賴度），僅供前端展示，**不可用於任何評分／排名／篩選邏輯**。
