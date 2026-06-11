# 外資評等 Foreign Analyst Ratings Design Spec

## Goal

新增「外資評等」功能，呈現鉅亨網 QFII（國外法人）對台股個股的評等變動與目標價，讓使用者掌握外資對市場的最新看法。

**包含兩個使用情境**：

1. **總覽頁 `/foreign-ratings`** — 近 7 天事件流，類似鉅亨網 ratediff.aspx 的視覺呈現
2. **個股詳情整合** — `StockDetail` 頁加「外資評等」區塊，顯示該股近 180 天評等歷史 + 摘要統計

**範圍外（v2）**：
- Scanner 篩選整合
- 多源支援（目前僅 Factset 聚合來源；未來可加 MoneyDJ 或個別券商報告）

---

## 資料來源

**鉅亨網 QFII 評等變動頁**：`https://www.cnyes.com/twstock/board/ratediff.aspx`

### 來源特性（已透過 curl_cffi 實測驗證）

| 項目 | 實測結果 |
|---|---|
| HTTP 狀態 | 200 OK，`curl_cffi impersonate="chrome120"` 無反爬蟲檻 |
| Page size | ~169 KB HTML |
| 分頁機制 | **無分頁、無 AJAX、無 ASP.NET viewstate** |
| 顯示筆數 | 固定最近 30 筆事件 |
| 時間涵蓋 | 約 7 個交易日 |
| Server | Microsoft-IIS/10.0 + ASP.NET_SessionId cookie |

### 來源限制

- **「券商」欄全為 Factset**：Factset 是聚合 QFII 研究的 aggregator，**不會顯示「摩根」「瑞銀」等個別券商**。本系統的 `analyst_source` 欄位預設值即為 `'Factset'`，未來若想加個別券商觀點，需另尋資料源（如 MoneyDJ）。
- **欄位可能 NULL**：原評等、升/降、新評等、舊目標價皆可能空白（代表「只調目標價」「初評」等情境）。parser 必須允許 NULL 而非丟棄整筆。
- **公司代碼可能缺名稱**：少數筆會出現 `6446-` 格式（無公司名），parser 仍應保留 symbol。

---

## Schema

### 新增 table：`analyst_ratings`

```sql
CREATE TABLE analyst_ratings (
  id INTEGER PRIMARY KEY,
  rating_date DATE NOT NULL,
  symbol VARCHAR(10) NOT NULL,
  analyst_source VARCHAR(20) NOT NULL DEFAULT 'Factset',
  action VARCHAR(10),              -- 重申/升/降/初評（可 NULL）
  old_rating VARCHAR(20),          -- 強力買進/買進/加碼/觀望/中立/減碼/賣出（可 NULL）
  new_rating VARCHAR(20),          -- 同上（可 NULL）
  old_target FLOAT,                -- TWD（可 NULL）
  new_target FLOAT,                -- TWD（可 NULL）
  fetched_at DATETIME NOT NULL,
  UNIQUE(rating_date, symbol, analyst_source)
);
CREATE INDEX idx_analyst_ratings_date ON analyst_ratings(rating_date DESC);
CREATE INDEX idx_analyst_ratings_symbol ON analyst_ratings(symbol);
```

### 設計決策

| 決策 | 理由 |
|---|---|
| 獨立 table 而非欄位掛在 `stocks` | 評等是「事件流」（time-series），每股可多筆，跟 `stocks` 一對多關係 |
| 不存「現價」 | 衍生值，查詢時 JOIN `stock_prices` 最新一筆即可，避免 stale data |
| 不存「漲跌空間」 | 衍生值 = `(new_target - close) / close * 100`，查詢時算 |
| `analyst_source` 預留欄位 | 目前固定 `'Factset'`，未來擴充多源不需改 schema |
| UNIQUE 三欄組合 | 同股同日可能多源（未來），但同源不會重複 |
| `action` / `old_*` / `new_*` 全允許 NULL | 鉅亨網來源欄位本來就常 NULL |

### `.claude/db.md` 同步更新

在 schema 文件補一個 `analyst_ratings` 章節，跟既有 7 個 table 同格式。

---

## 後端架構

### 新增檔案

#### `backend/data/fetcher_cnyes.py`

```python
def fetch_analyst_ratings() -> list[dict]:
    """抓鉅亨網 QFII 評等變動，回傳近 7 天事件流（約 30 筆）。

    回傳格式：
        [{
            "rating_date":    date(2026, 6, 11),
            "symbol":         "2383",
            "analyst_source": "Factset",
            "old_rating":     None,
            "action":         None,
            "new_rating":     "強力買進",
            "old_target":     5300.0,
            "new_target":     5485.0,
        }, ...]
    """
```

**實作要點**：
- 用 `curl_cffi.requests.get` + `impersonate="chrome120"`（複用 `_fetch_yahoo_bars` 同模式）
- 起手 `time.sleep(random.uniform(1.0, 3.0))` — 模擬人類延遲
- 429 → `random.uniform(60, 120)` 秒退避，最多 retry 3 次
- 其他錯誤 → log warning + `random.uniform(5, 10)` 秒退避 retry
- 用 `BeautifulSoup` 解 `<table>` → 取第一個 table → skip header → 解 9 欄
- `symbol` 從 `6274-台燿` 拆 → 取 `6274`
- `rating_date` 從 `20260611` strptime
- 數字欄位用 `_parse_target()` helper（空字串/`-` 回 None；移除逗號後 float）

#### `backend/models.py` 新增

```python
class AnalystRating(Base):
    __tablename__ = "analyst_ratings"
    __table_args__ = (UniqueConstraint("rating_date", "symbol", "analyst_source"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    rating_date: Mapped[date] = mapped_column(Date, nullable=False)
    symbol: Mapped[str] = mapped_column(String(10), nullable=False)
    analyst_source: Mapped[str] = mapped_column(String(20), nullable=False, default="Factset")
    action: Mapped[Optional[str]] = mapped_column(String(10))
    old_rating: Mapped[Optional[str]] = mapped_column(String(20))
    new_rating: Mapped[Optional[str]] = mapped_column(String(20))
    old_target: Mapped[Optional[float]] = mapped_column(Float)
    new_target: Mapped[Optional[float]] = mapped_column(Float)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
```

#### `backend/data/sync.py` 新增

```python
def sync_analyst_ratings(db: Session) -> int:
    """抓鉅亨網近 7 天 QFII 評等事件流並 upsert。"""
    started = datetime.utcnow()
    try:
        from backend.data.fetcher_cnyes import fetch_analyst_ratings
        from backend.models import AnalystRating
        records = fetch_analyst_ratings()
        if not records:
            _log(db, "analyst_ratings", "skipped", 0,
                 error="empty (parser returned nothing)", started_at=started)
            return 0
        count = 0
        for r in records:
            stmt = insert(AnalystRating).values(**r, fetched_at=datetime.utcnow())
            stmt = stmt.on_conflict_do_update(
                index_elements=["rating_date", "symbol", "analyst_source"],
                set_={k: r[k] for k in r
                      if k not in ("rating_date", "symbol", "analyst_source")},
            )
            db.execute(stmt)
            count += 1
        db.commit()
        _log(db, "analyst_ratings", "success", count, started_at=started)
        return count
    except Exception as e:
        db.rollback()
        _log(db, "analyst_ratings", "failed", error=str(e), started_at=started)
        return 0
```

#### `backend/routers/analyst_ratings.py`

```python
router = APIRouter(prefix="/analyst-ratings", tags=["analyst_ratings"])

@router.get("")
def list_ratings(
    days: int = 7,                       # 1/7/14/30/90 — UI 提供這 5 個選項
    action: Optional[str] = None,
    new_rating: Optional[str] = None,
    min_upside: Optional[float] = None,
    limit: int = 100,                    # 上限 500
    db: Session = Depends(get_db),
) -> dict:
    """總覽：近 N 天評等事件 + JOIN 現價 + 計算漲跌空間。

    回傳：
        {
          "rows": [AnalystRating, ...],
          "total": int,                  # 符合條件總數（不受 limit 影響）
          "summary": {                   # 給總覽頁頂端摘要列
            "upgrades": int,             # action='升'
            "downgrades": int,           # action='降'
            "reaffirms": int,            # action='重申'
            "initiations": int,          # action='初評'
            "avg_upside_pct": float|null # 全體平均漲跌空間（NULL 不計入）
          },
          "as_of": "2026-06-11T18:05:00" # 最近一次成功 sync 的 finished_at（ISO8601）
        }
    """
    ...

@router.get("/symbol/{symbol}")
def by_symbol(symbol: str, db: Session = Depends(get_db)) -> dict:
    """個股近 180 天評等歷史 + 摘要統計。

    回傳：AnalystRatingSummary（見 frontend types）。
    180 天為硬編碼常數 LOOKBACK_DAYS = 180。
    """
    ...
```

**總覽 SQL**：
```sql
SELECT
  a.rating_date, a.symbol, s.name,
  a.analyst_source, a.action, a.old_rating, a.new_rating,
  a.old_target, a.new_target,
  sp.close AS current_price,
  CASE WHEN sp.close > 0 AND a.new_target IS NOT NULL
       THEN (a.new_target - sp.close) / sp.close * 100 END AS upside_pct
FROM analyst_ratings a
JOIN stocks s ON s.symbol = a.symbol
LEFT JOIN stock_prices sp ON sp.symbol = a.symbol
  AND sp.date = (SELECT MAX(date) FROM stock_prices WHERE symbol = a.symbol)
WHERE a.rating_date >= date('now', '-' || :days || ' days')
  AND (:action IS NULL OR a.action = :action)
  AND (:new_rating IS NULL OR a.new_rating = :new_rating)
  AND (:min_upside IS NULL
       OR (sp.close > 0 AND a.new_target IS NOT NULL
           AND (a.new_target - sp.close) / sp.close * 100 >= :min_upside))
ORDER BY a.rating_date DESC, upside_pct DESC NULLS LAST
LIMIT :limit
```

**個股摘要 SQL**（升降以 `action` 欄為唯一判定依據，避免雙重計數）：
```sql
SELECT
  COUNT(*) AS total_events_180d,
  SUM(CASE WHEN action = '升'   THEN 1 ELSE 0 END) AS upgrades_180d,
  SUM(CASE WHEN action = '降'   THEN 1 ELSE 0 END) AS downgrades_180d,
  SUM(CASE WHEN action = '重申' THEN 1 ELSE 0 END) AS reaffirms_180d,
  SUM(CASE WHEN action = '初評' THEN 1 ELSE 0 END) AS initiations_180d,
  (SELECT new_target  FROM analyst_ratings WHERE symbol=:sym
   AND new_target IS NOT NULL ORDER BY rating_date DESC LIMIT 1) AS latest_target,
  (SELECT rating_date FROM analyst_ratings WHERE symbol=:sym
   AND new_target IS NOT NULL ORDER BY rating_date DESC LIMIT 1) AS latest_target_date
FROM analyst_ratings
WHERE symbol = :sym AND rating_date >= date('now', '-180 days')
```

> action=NULL 的事件（只調目標價未說明動作）不計入 upgrades/downgrades，但仍進 `total_events_180d`。

#### `backend/main.py` 註冊 router

```python
from backend.routers import analyst_ratings
app.include_router(analyst_ratings.router)
```

#### `backend/scheduler.py` 新增 job

```python
from backend.data.sync import sync_analyst_ratings

def _run_analyst_ratings():
    db = SessionLocal()
    try:
        sync_analyst_ratings(db)
    finally:
        db.close()

def _analyst_ratings_empty() -> bool:
    from sqlalchemy import text as sa_text
    with engine.connect() as conn:
        n = conn.execute(sa_text("SELECT COUNT(*) FROM analyst_ratings")).scalar() or 0
    return n == 0

# start_scheduler() 內加：
_scheduler.add_job(
    _run_analyst_ratings,
    CronTrigger(hour=18, minute=0, timezone="Asia/Taipei"),  # 每日 18:00 台北時間，含週末
    id="analyst_ratings",
    misfire_grace_time=3600,
    coalesce=True,
)

# check_and_catchup() 內尾巴加：
if _analyst_ratings_empty():
    threading.Thread(target=_run_analyst_ratings, daemon=True).start()
```

**排程設計理由**：
- **18:00 TST**：鉅亨網 QFII 評等通常盤後公布，留緩衝
- **不限工作日**（無 `day_of_week`）：鉅亨網可能延後到週末才更新，每天試一次成本極低（1 個 HTTP request）
- **misfire_grace_time=3600**：跟其他 daily job 對齊
- **空表 bootstrap**：第一次部署或 truncate 後啟動，自動把 7 天事件抓進來

---

## 前端架構

### A. 新頁 `/foreign-ratings`

#### Sidebar 加項目
位置：跟 `資金流向`、`強勢族群` 同層，icon `💼`。

#### Page Layout

```
┌────────────────────────────────────────────────────────────┐
│ 💼 外資評等                          資料更新：06/11 18:05  │
├────────────────────────────────────────────────────────────┤
│ ▲ 升評 22  ▼ 降評 5  ─ 重申 3   平均漲空間 +18.7%           │
├────────────────────────────────────────────────────────────┤
│ [近7天 ▼] [全部動作 ▼] [全部評等 ▼] [漲幅>__%]              │
├────────────────────────────────────────────────────────────┤
│ 評等日 | 代號-名稱 | 券商 | 升降 | 原評等→新評等 | 舊目→新目 | 現價 | 漲幅 │
│ 06/11  | 2383 台光電 | Factset |    | →強力買進  | 5300→5485 | 5095 | +7.7% │
│ 06/11  | 6274 台燿  | Factset |    |            | →1745     | 1475 | +18.3% │
│ ...                                                                       │
└────────────────────────────────────────────────────────────┘
```

#### 視覺規則

| 欄位 | 規則 |
|---|---|
| 升/降 | 升=綠 `text-green-400`、降=紅 `text-red-400`、重申=灰 `text-gray-400`、初評=藍 `text-blue-400` |
| 新評等 | 強力買進=深綠 `text-green-500 font-bold`、買進/加碼=綠、觀望/中立=灰、減碼/賣出=紅 |
| 漲跌空間 | >20% 綠粗體、10-20% 綠、±10% 灰、<-10% 紅 |
| 代號-名稱 | 點擊 → `navigate('/stocks/{symbol}')` |
| 空欄位 | 顯示 `—`（dash），不顯示 `null` |

#### 篩選器
- 天數：1 / 7 / 14 / 30 / 90（不開放「全部」— 累積資料無上限，DB 大了會拖慢查詢）
- 動作：全部 / 升 / 降 / 重申 / 初評
- 評等：全部 / 強力買進 / 買進 / 加碼 / 觀望 / 中立 / 減碼 / 賣出
- 漲幅 >：number input + 「套用」按鈕

### B. StockDetail 加區塊「外資評等」

#### Desktop
插入位置：現有「籌碼」區塊下方，跟其他統計卡並排。

```
┌─ 💼 外資評等（近 180 天）─────────────────┐
│ 最新目標價：1745 (06/11 Factset)  +18.3%  │
│ 180 天統計：升評 8  降評 2  重申 2         │
├────────────────────────────────────────────┤
│ 06/11  Factset  →  目標價 1745 (+18.3%)   │
│ 05/22  Factset  強力買進  1620            │
│ 05/03  Factset  買進     1500            │
│ ...                                        │
└────────────────────────────────────────────┘
```

#### Mobile
在現有 `K線 / 基本面 / 籌碼 / 技術 / 公司` 五個 tab 之後加 `外資` tab。

#### Empty State
```
目前無外資評等資料
鉅亨網 QFII 評等近 180 天無此股紀錄
```

#### Error Boundary
用既有 `EvalErrorBoundary` pattern 包住，區塊壞了不影響其他區塊。

### Frontend types（`frontend/src/api/client.ts`）

```typescript
export interface AnalystRating {
  rating_date: string;
  symbol: string;
  name: string;
  analyst_source: string;
  action: string | null;
  old_rating: string | null;
  new_rating: string | null;
  old_target: number | null;
  new_target: number | null;
  current_price: number | null;
  upside_pct: number | null;
}

export interface AnalystRatingSummary {
  symbol: string;
  name: string;
  ratings: AnalystRating[];
  summary: {
    total_events_180d: number;
    upgrades_180d: number;
    downgrades_180d: number;
    reaffirms_180d: number;
    initiations_180d: number;
    latest_target: number | null;
    latest_target_date: string | null;   // YYYY-MM-DD
  };
}

export const analystRatingsApi = {
  list: (params: {
    days?: number;
    action?: string;
    new_rating?: string;
    min_upside?: number;
    limit?: number;
  }) => api.get<{
    rows: AnalystRating[];
    total: number;
    summary: {
      upgrades: number;
      downgrades: number;
      reaffirms: number;
      initiations: number;
      avg_upside_pct: number | null;
    };
    as_of: string;
  }>('/analyst-ratings', { params }),
  bySymbol: (symbol: string) =>
    api.get<AnalystRatingSummary>(`/analyst-ratings/symbol/${symbol}`),
};
```

---

## 反爬蟲策略

| 措施 | 為什麼 |
|---|---|
| `curl_cffi impersonate="chrome120"` | 跟 Yahoo Finance 同一招，繞 TLS/JA3 指紋 |
| 起手 1–3s 隨機 jitter | 不是固定整點打，模擬人類延遲 |
| 429 → 60–120s 退避，最多 3 次 retry | 被限流時識相退讓 |
| 一般錯誤 → 5–10s 退避，最多 3 次 retry | 暫時性網路問題 |
| **每日只打 1 次** | 最佳反偵測 — 越少打越像人 |
| 失敗不 retry 4 次 | 鉅亨網改版時不要瘋狂打 |
| 不在 CI 打真 endpoint | 不騷擾對方 server，避免 IP 被擋 |

---

## 測試策略

### Unit tests

**`backend/tests/test_fetcher_cnyes.py`**：
- Fixture：`backend/tests/fixtures/cnyes_ratediff.html`（從實際 page snapshot 存的 HTML）
- 案例：
  - 30 筆完整解析
  - 缺欄位筆數正確存 NULL（如 6274 台燿、9910 豐泰）
  - 公司代碼缺名稱（`6446-`）仍保留 symbol
  - 日期 `20260611` 正確 normalize 成 `date(2026, 6, 11)`
  - 含逗號的數字（如 `1,745`）正確解析
  - 表格不存在時回傳空 list + log error
  - HTML 完全空 / malformed 時不噴 exception

**`backend/tests/test_sync_analyst_ratings.py`**：
- Mock `fetch_analyst_ratings()` 回固定 list
- 驗證：第一次跑寫入 N 筆 + sync_log status=success
- 第二次跑同樣資料：upsert 不重複插入（COUNT 不變）
- 第二次跑同股同日但目標價改變：UPSERT 更新（new_target 變化）
- mock 拋例外：rollback + sync_log status=failed

### Integration tests

**`backend/tests/test_analyst_ratings_router.py`**：
- 建 fixture：3 支股票、5 筆 ratings、含現價
- `GET /analyst-ratings?days=7` → 回 5 筆 + upside_pct 算對
- `GET /analyst-ratings?days=7&action=升` → 過濾正確
- `GET /analyst-ratings?days=7&min_upside=15` → NULL 漲幅被排除
- `GET /analyst-ratings/symbol/2330` → 回該股全部 + summary 統計正確

### 不做的測試
- 不打鉅亨網真 endpoint（CI 跑會打對方 server，不禮貌也增加被擋風險）
- 不做 e2e（前端用既有手動 smoke test）

### 手動 Smoke test（post-deploy）
1. `curl http://localhost/api/analyst-ratings?days=7` 確認回 30 筆
2. 開 `/foreign-ratings` 視覺檢查跟鉅亨網一致
3. 開 `/stocks/2330` 看「外資評等」區塊（或 empty state）

---

## 監控

加在現有 `sync_logs` 機制裡，不需新基礎建設。

```sql
-- 查 analyst_ratings sync 健康狀況
SELECT status, COUNT(*) AS n, MAX(finished_at) AS last
FROM sync_logs WHERE sync_type='analyst_ratings'
GROUP BY status;
```

**警訊條件**（短期人工巡檢，未來可自動化）：
- 連續 3 天 `status='skipped'` 且 `error='empty (parser returned nothing)'` → 鉅亨網改版，parser 失效
- 連續 3 天 `status='failed'` → 對方阻擋 / 頁面下架

---

## Rollback 策略

本 feature 是 100% **加法式變更**，rollback 風險極低。

| 變更 | 影響 | Rollback 步驟 |
|---|---|---|
| 新 table `analyst_ratings` | 既有功能無關 | 不必 drop，留著即可 |
| 新 fetcher / sync / router 檔案 | 獨立 module | `git revert` |
| 新前端頁 `/foreign-ratings` | 獨立 route | `git revert` 或 sidebar 不顯示連結即可隱藏 |
| StockDetail 新區塊 | `EvalErrorBoundary` 包住，壞了不影響其他區塊 | 區塊 conditionally render |
| Scheduler 加 job | 鉅亨網被擋頂多 job 失敗，不影響其他 sync | comment 掉 `add_job` 那行 |

**緊急停用方式**（2 行改動完全靜默）：
1. Sidebar 拿掉「外資評等」連結
2. Scheduler `add_job` comment 掉

資料表保留供未來重啟。

---

## CLAUDE.md / db.md 更新

### `.claude/db.md` 新增章節

在既有 7 個 table 之後加 `analyst_ratings` table 章節，格式與其他 table 一致（欄位表 + UNIQUE constraint + 設計重點）。

### `CLAUDE.md`「反爬蟲 / 外部 API」段落補充

```
- 鉅亨網 ratediff.aspx（QFII 評等）：curl_cffi chrome120 即可繞過，每日 1 次 GET 拿
  到近 7 天 30 筆事件，無分頁、無 viewstate。parser 在 backend/data/fetcher_cnyes.py。
  若 parser 連續 N 天回空，代表鉅亨網改版，需檢視 HTML 結構並更新 parser。
```

---

## 實作範圍清單（給 writing-plans 用）

### 後端
1. `backend/models.py` 加 `AnalystRating`
2. `backend/database.py::init_db()` 確認會 `create_all` 新表（其實會，因為用 `Base.metadata.create_all`）
3. `backend/data/fetcher_cnyes.py` 新檔
4. `backend/data/sync.py` 加 `sync_analyst_ratings()`
5. `backend/routers/analyst_ratings.py` 新檔
6. `backend/main.py` register router
7. `backend/scheduler.py` 加 job + bootstrap check

### 前端
8. `frontend/src/api/client.ts` 加 types + API methods
9. `frontend/src/pages/ForeignRatings.tsx` 新頁
10. `frontend/src/App.tsx`（或 router 檔）加 route
11. Sidebar 元件加項目
12. `frontend/src/components/AnalystRatingsBlock.tsx` 抽元件（接 `symbol` prop，內部呼叫 `bySymbol` API、處理 loading / empty / error state）
13. `frontend/src/pages/StockDetail.tsx` 桌機在「籌碼」區塊下方掛入 `<AnalystRatingsBlock>`、行動版加 `外資` tab

### 測試
14. `backend/tests/fixtures/cnyes_ratediff.html` 抓真實 snapshot 存進去
15. `backend/tests/test_fetcher_cnyes.py`
16. `backend/tests/test_sync_analyst_ratings.py`
17. `backend/tests/test_analyst_ratings_router.py`

### 文件
18. `.claude/db.md` 加章節
19. `CLAUDE.md` 反爬蟲段落補充
