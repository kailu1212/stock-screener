# 概念股市場焦點熱力圖 — 設計文件

**日期**：2026-06-19
**狀態**：Spec — 待 review
**作者**：lyon + Claude

## 1. 背景與目標

仿照財報狗「市場焦點」（<https://statementdog.com/market-trend>）的市場熱力圖（treemap）功能：以概念股為單位，視覺化呈現各題材在不同時間區間（1天/1周/1月/3月/YTD/1年）的漲跌幅與市值體量。

### 1.1 動機

- 現有 `stock_tags` 表 7,149 筆、1,451 檔股票有 tag、2,666 個唯一 tag，但完全由 NVIDIA NIM LLM 季度批次生成，缺少手動覆寫機制
- LLM 產出存在：
  - **同義詞分散**：「AI伺服器」(187 檔) 與「AI 伺服器」(117 檔) 是同一題材但被當成不同 tag
  - **分類錯誤**：個股偶有被掛上不相關 tag，無法手動修正
  - **無 lock 機制**：精準維護過的個股（例如 2330），LLM 重跑時可能加上垃圾 tag
- 缺少「概念股市場焦點」呈現視覺，使用者無法快速掃描市場資金流向

### 1.2 目標

1. 建立**混合維運機制**：LLM 自動生成為基礎、CLI 手動覆寫為精細控制
2. **補齊 OTC 股票 paid_capital**：現有 `fetch_company_info()` 只涵蓋 TWSE，899 檔 OTC 缺市值資料
3. 上線**概念股市場焦點熱力圖**：6 個時間區間切換、市值加權聚合、點 tag drill-down 至成員清單

### 1.3 非目標

- 不做 LLM prompt 端的 whitelist 約束（吃 token）
- 不做復權調整（個股除權息對 tag 聚合影響極小）
- 不做使用者認證 / 多帳號權限（個人專案 + container 內執行）
- 不做「全部 / 台股 / 美股」分頁（目前無美股資料）

---

## 2. Brainstorming 決策摘要

| # | 議題 | 決策 |
|---|------|------|
| Q1 | 手動覆寫情境 | 三情境都會發生：新題材爆發、分類錯誤、粒度調整 |
| Q2 | 優先順序 | 分類錯誤 > 新題材 > 粒度 |
| Q3 | 操作介面 | CLI（不做 Web UI） |
| Q4 | LLM 重跑時的衝突處理 | Source 欄位區分 + symbol 級 lock，manual 永遠優先 |
| Q5 | Spec scope | 一個 spec 包含 tag 維運 + treemap |
| Q6 | Treemap 格子大小 | 市值加權（從 paid_capital 反推） |
| Q7 | Tag 命名規範 | Alias 對應表（單向 alias → canonical） |
| Q8 | Treemap 完整度 | 6 個期間切換 + 點 tag drill-down |
| 補 | OTC paid_capital | 納入 scope，擴展 fetcher 補齊 |

---

## 3. Schema 變更

### 3.1 `stocks` 加 `tags_locked` 欄位

```sql
ALTER TABLE stocks ADD COLUMN tags_locked INTEGER NOT NULL DEFAULT 0;
```

| 值 | LLM 行為 |
|----|---------|
| `0`（default） | 照常 upsert tags |
| `1`（locked） | 該 symbol 整檔 skip — LLM 不寫、不刪、不碰 |

### 3.2 `stock_tags` 加兩個欄位

```sql
ALTER TABLE stock_tags ADD COLUMN source VARCHAR(10) NOT NULL DEFAULT 'llm';
ALTER TABLE stock_tags ADD COLUMN updated_at DATETIME;
```

| 欄位 | 值域 | 用途 |
|------|------|------|
| `source` | `'llm'` / `'manual'` | LLM 重跑時保留 source='manual' 的 row，不刪也不覆寫該 tag |
| `updated_at` | DATETIME | Audit、最近變更追蹤 |

### 3.3 新表 `tag_aliases`

```sql
CREATE TABLE tag_aliases (
    alias VARCHAR(50) PRIMARY KEY,
    canonical VARCHAR(50) NOT NULL,
    created_at DATETIME NOT NULL
);
CREATE INDEX idx_tag_aliases_canonical ON tag_aliases(canonical);
```

規則：
- 單向 alias → canonical（禁止 A→B→C 鏈式）
- 所有寫入路徑（CLI、LLM 批次、treemap 聚合）一律經 normalize 函式

### 3.4 雙層保護機制總結

| 機制 | 粒度 | LLM 重跑行為 |
|------|------|-------------|
| `stock_tags.source='manual'` | record 級 | LLM 不會刪除這 row、不會重複寫入該 (symbol, tag) |
| `stocks.tags_locked=1` | symbol 級 | LLM 整檔 skip |

**LLM 重跑偽碼**：

```python
for symbol in all_symbols:
    if stock.tags_locked:
        continue  # 整檔 skip
    manual_tags = {t.tag for t in existing_tags(symbol) if t.source == 'manual'}
    delete_llm_tags(symbol)  # 只清 source='llm'
    for tag in llm_output(symbol):
        tag = normalize_alias(tag)
        if tag in manual_tags:
            continue  # 不重複寫入
        upsert(StockTag(symbol, tag, source='llm'))
```

---

## 4. `tag_admin.py` CLI

路徑：`scripts/tag_admin.py`
執行方式：`docker compose exec backend python scripts/tag_admin.py <command> ...`

### 4.1 指令清單

```bash
# Symbol 級操作
tag_admin.py list <symbol>                    # 列出該檔的 tags
tag_admin.py edit <symbol>                    # 開 $EDITOR，自動 lock
tag_admin.py lock <symbol>                    # 顯式鎖
tag_admin.py unlock <symbol>                  # 解鎖

# Tag 級操作（個股）
tag_admin.py add <symbol> <tag> [--lock]      # 加單一 tag，預設不 lock
tag_admin.py remove <symbol> <tag> [--lock]   # 移除 tag，預設不 lock

# 查詢
tag_admin.py search <tag>                     # 列出該 tag 下的所有股票

# 同義詞
tag_admin.py alias add <alias> <canonical>    # 加對應
tag_admin.py alias list                       # 列出所有對應
tag_admin.py alias merge <alias> <canonical>  # 加對應 + 把現存的 alias 記錄全部 normalize
tag_admin.py alias suggest                    # Bootstrap：找出疑似同義 tag 對，互動確認

# 全域旗標
--dry-run      # 只印 diff、不寫 DB
--yes          # 略過互動確認
```

### 4.2 `edit` 互動流程

```
$ tag_admin.py edit 2330

→ 打開 $EDITOR（未設定時 fallback nano）：
─────────────────────────────────
# 2330 - 台積電
# 每行一個 tag，'#' 開頭忽略、空行忽略
# 儲存退出後生效，自動 lock 此檔
AI晶片
CoWoS
HBM
先進製程
晶圓代工
─────────────────────────────────

→ 儲存退出後印 diff：
  Before: [AI晶片, CoWoS, HBM, 先進製程, 晶圓代工]
  After:  [AI晶片, CoWoS, HBM, 先進製程, 晶圓代工, AI伺服器]
  + 新增: AI伺服器
  - 移除: (無)

  確認套用? [y/N]
```

### 4.3 共通規則

- **Alias normalize**：所有寫入路徑都先過 `normalize_tag()` 函式
- **Source 標記**：CLI 寫入皆 `source='manual'`；LLM 批次寫入 `source='llm'`
- **Validation**：
  - symbol 不在 `stocks` 表 → 報錯
  - tag 長度 ≤ 50 字元
  - 重複 add 同 tag → 印警告不報錯
- **Audit log**：每次變更印 stdout 並寫入 `sync_logs` 表（`sync_type='tag_admin'`）

### 4.4 安全機制

- 所有寫入操作前印 diff，要求 `y/N` 確認（除非 `--yes`）
- 全指令支援 `--dry-run`
- `remove` 不自動 lock，但會主動提示：
  ```
  ⚠️  已刪除 2330 的「錯誤tag」。但 LLM 下次重跑可能再加回來。
     如要永久阻止，請執行: tag_admin.py lock 2330
  ```

### 4.5 不採用

- 不做認證/權限
- 不做 CSV 批次 import（日常操作量小，逐筆比較安全）
- 不做 GUI

---

## 5. Alias 機制

### 5.1 Normalize 函式

```python
# backend/services/tag_normalize.py
def normalize_tag(tag: str, db: Session) -> str:
    tag = tag.strip()
    alias = db.query(TagAlias).filter_by(alias=tag).first()
    return alias.canonical if alias else tag
```

呼叫點：
1. `tag_admin.py add` / `edit` 寫入 `stock_tags` 前
2. `build_supply_chain_data.py` 寫入 `stock_tags` 前
3. `GET /market/treemap` 聚合時（防呆，避免歷史殘留）

### 5.2 Bootstrap 初始合併

```bash
tag_admin.py alias suggest
```

→ 自動找出疑似同義詞（差異僅空格、全形/半形、大小寫的 tag 對），互動確認：

```
建議合併:
  [1] AI 伺服器 (117 檔) → AI伺服器 (187 檔)?  [y/N]
  [2] CoWoS封裝 (8 檔) → CoWoS (32 檔)?  [y/N]
  ...
```

確認後寫 `tag_aliases` + 跑 merge。

### 5.3 Merge 報告

```
合併「AI 伺服器」→「AI伺服器」:
  - 影響 117 檔股票
  - 移除 23 筆重複記錄（symbol 已有 canonical）
  - 改寫 94 筆 tag 字串
  - alias 表新增 1 筆
```

### 5.4 不採用

- 不做模糊比對（Levenshtein 距離 false positive 太多）
- 不做多層 alias 鏈
- 不在 LLM prompt 塞 whitelist

---

## 6. 補抓 OTC paid_capital

### 6.1 現況

| 市場 | 有 paid_capital | 缺 paid_capital |
|------|----------------|----------------|
| TWSE | 1,084 檔 | 11 檔（ETF，正常） |
| OTC | **0 檔** | **889 檔** |

### 6.2 解法

擴展 `backend/data/fetcher_twse.py`：

```python
def fetch_tpex_company_info() -> dict[str, dict]:
    """從 TPEx OpenAPI 取得櫃買中心公司基本資料。"""
    # endpoint 待實作階段確認（候選：https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O）
    # schema 與 TWSE t187ap03_L 相似
    ...
```

整合至既有 sync 流程：

```python
twse = fetch_company_info()
tpex = fetch_tpex_company_info()
merged = {**tpex, **twse}  # TWSE 優先
upsert_to_stocks(merged)
```

### 6.3 預期結果

paid_capital 覆蓋率：1,084 → 約 1,973 檔（剩 11 檔 ETF）

---

## 7. Treemap 後端 API

### 7.1 端點

```
GET /market/treemap?period={1d|1w|1m|3m|ytd|1y}&min_members={int}
```

| 參數 | Default | 說明 |
|------|---------|------|
| `period` | `1d` | 漲跌幅期間 |
| `min_members` | `5` | tag 至少要有幾檔成員才回傳 |

### 7.2 回應格式

```json
{
  "period": "1d",
  "as_of": "2026-06-18",
  "tags": [
    {
      "tag": "AI伺服器",
      "member_count": 187,
      "total_market_cap": 1.23e13,
      "return_pct": 2.34,
      "top_holdings": [
        {"symbol": "2330", "name": "台積電", "return_pct": 3.1, "weight": 0.42},
        {"symbol": "2454", "name": "聯發科", "return_pct": 2.7, "weight": 0.08}
      ]
    }
  ]
}
```

- `total_market_cap` → treemap 格子大小（單位：億元）
- `return_pct` → 格子顏色（深淺），市值加權後的 tag 漲跌幅
- `top_holdings` → 該 tag 內市值權重最大的 3 檔（給前端 hover tooltip 用）

### 7.3 聚合演算法

```python
def calc_tag_return(tag: str, period: str, db: Session) -> dict:
    # 1. 找出 tag 下所有 symbol（經 alias normalize）
    symbols = [s for (s,) in db.query(StockTag.symbol).filter(StockTag.tag == tag).all()]

    # 2. 一個 SQL 抓 T 與 T-N 收盤價 + paid_capital
    end_date = latest_trading_day(db)
    start_date = period_start(period, end_date, db)
    rows = db.query(...).filter(...).all()
    # rows: [(symbol, name, close_end, close_start, paid_capital)]

    # 3. 個股漲跌幅 + 市值（單位：億元）
    # 台股面額固定 10 元，paid_capital DB 儲存單位為億元
    # 流通股數 = paid_capital(億元) × 1e8 / 10 = paid_capital × 1e7 股
    # 市值(億元) = 流通股數 × close / 1e8 = paid_capital × close / 10
    for r in rows:
        r.return_pct = (r.close_end - r.close_start) / r.close_start
        r.market_cap = (r.paid_capital * r.close_end) / 10  # 億元

    # 4. 市值加權平均（paid_capital 缺失者不計入）
    valid = [r for r in rows if r.market_cap]
    total_cap = sum(r.market_cap for r in valid)
    weighted_return = sum(r.return_pct * r.market_cap / total_cap for r in valid)

    return {
        "tag": tag,
        "member_count": len(rows),
        "total_market_cap": total_cap,
        "return_pct": weighted_return,
        "top_holdings": pick_top_by_weight(valid, n=3),  # 按市值權重排序
    }
```

### 7.4 期間定義（使用交易日，避免 off-by-one）

| period | start_date 計算 |
|--------|----------------|
| `1d` | 前一個交易日 |
| `1w` | T - 5 交易日 |
| `1m` | T - 20 交易日 |
| `3m` | T - 60 交易日 |
| `ytd` | 當年首個交易日 |
| `1y` | T - 252 交易日 |

### 7.5 效能

- 單次查詢估算：~200 個 tag × 平均 30 檔 = 6,000 筆 stock_prices 查詢
- **一個 SQL 抓全部**，Python 端 in-memory 聚合（避免 N+1）
- 預估 SQLite 200-500ms
- **不做 cache**（YAGNI）。真的慢再加 `@lru_cache(maxsize=64, ttl=300s)`

### 7.6 復權處理

**不處理**。原因：
1. 個股除權息對「概念股聚合漲跌幅」影響很小（市值加權後被稀釋）
2. 短期（1d/1w/1m）幾乎無影響，長期（1y）影響也在 ±2% 內
3. 加復權邏輯需要 join `calendar_events` 表逐筆處理，複雜度暴增
4. 前端加免責聲明「漲跌幅未復權」

### 7.7 額外端點（給 drill-down 用）

```
GET /stocks?tag=<tag>&period=<period>
```

回傳該 tag 下成員 + 個股漲跌幅，由 `TagDetail.tsx` 頁面使用。

---

## 8. 前端 Treemap

### 8.1 函式庫

**recharts**（`npm install recharts`）

理由：
- 內建 `<Treemap>` 支援自訂格子內容（顏色、字體）
- ~30KB gzipped，與現有 `lightweight-charts` 共存
- React 19 相容
- 對手 nivo 太重、visx 太底層

### 8.2 元件結構

```
frontend/src/
├── pages/
│   ├── MarketFocus.tsx          # 市場焦點主頁面
│   └── TagDetail.tsx            # Drill-down：tag 成員清單
└── components/treemap/
    ├── PeriodSwitcher.tsx       # 1天/1周/1月/3月/YTD/1年 tab
    ├── TreemapChart.tsx         # 視覺呈現（recharts Treemap）
    └── TagTooltip.tsx           # Hover tooltip
```

### 8.3 路由

```tsx
<Route path="/market/focus" element={<MarketFocus />} />
<Route path="/market/focus/:tag" element={<TagDetail />} />
```

→ 在現有 nav menu 加「市場焦點」連結。

### 8.4 視覺規格

| 元素 | 規格 |
|------|------|
| 格子大小 | `total_market_cap`（recharts dataKey="size"） |
| 格子顏色 | `return_pct` → `-5% 深綠 / -2% 綠 / 0 灰 / 2% 紅 / 5% 深紅` |
| 文字 | `tag` + `±N.NN%`，根據格子大小 truncate |
| Tooltip | hover：tag 名稱、成員數、市值、漲跌幅、top 3 持股（按市值權重） |
| 點擊 | 跳到 `/market/focus/:tag` |

### 8.5 TagDetail 頁面

重用既有的 `<StockTable>` 元件（Scanner 頁），傳 `tag` + `period` 拉資料：

```tsx
const { tag } = useParams();
const { data } = useFetch(`/stocks?tag=${tag}&period=${period}`);
return <StockTable stocks={data} extraColumns={['return_pct']} />;
```

### 8.6 免責聲明

頁尾固定顯示：

> 漲跌幅未復權。資料來源：公開資訊觀測站、台灣證券交易所、櫃檯買賣中心。本工具僅供參考，不構成投資建議。

### 8.7 不做的事

- 不做「全部 / 台股 / 美股」分頁
- 不做過濾控制（top N / 自訂最少成員數）
- 不做 hover 動畫

---

## 9. 測試策略

### 9.1 Backend（pytest）

| 測試檔 | 涵蓋範圍 |
|--------|---------|
| `tests/test_tag_normalize.py` | alias normalize、merge 邏輯、Bootstrap suggest |
| `tests/test_tag_admin_cli.py` | add / remove / edit / lock / unlock 流程（subprocess） |
| `tests/test_supply_chain_lock_skip.py` | LLM 重跑對 locked / source=manual 的行為 |
| `tests/test_treemap_api.py` | 市值加權正確性、min_members 過濾、period 計算 |
| `tests/test_tpex_fetcher.py` | OTC fetcher 解析（mock response） |

### 9.2 Frontend

不寫 unit test。手動驗證 checklist：

- [ ] 切換 6 個期間，treemap 更新且 URL query 同步
- [ ] 點 tag 跳到 detail 頁，顯示成員清單
- [ ] Hover tooltip 顯示 top 3 movers
- [ ] 重新整理保持當前 period
- [ ] 免責聲明顯示

### 9.3 Schema migration 驗證

寫獨立 migration script `scripts/migrate_tag_system.py`：

```python
ALTER TABLE stocks ADD COLUMN tags_locked INTEGER NOT NULL DEFAULT 0;
ALTER TABLE stock_tags ADD COLUMN source VARCHAR(10) NOT NULL DEFAULT 'llm';
ALTER TABLE stock_tags ADD COLUMN updated_at DATETIME;
-- CREATE TABLE tag_aliases ...
```

執行前 **必須備份**：

```bash
docker compose cp backend:/data/stock_screener.db ./backup-YYYYMMDD.db
```

---

## 10. 實作切片（三 phase）

### Phase 1：基礎建設（est. 1-2 天）

1. 寫 migration script 並執行（含備份）
2. 更新 `backend/models.py` ORM 定義
3. 更新 `.claude/context/db.md`
4. 新增 `scripts/tag_admin.py`（add / remove / edit / lock / unlock / list / search / alias）
5. 新增 `backend/services/tag_normalize.py`
6. 修改 `scripts/build_supply_chain_data.py`：skip locked + 保護 manual records
7. 新增 `fetch_tpex_company_info()` + 整合至 sync
8. 跑一次 sync 補齊 OTC paid_capital
9. 跑 `alias suggest` Bootstrap 初始合併
10. Backend tests

### Phase 2：Treemap API（est. 半天）

1. 新增 `backend/routers/market.py::get_treemap()`
2. 聚合演算法（一個 SQL + Python 端聚合）
3. `GET /stocks?tag=...&period=...` 給 drill-down 用
4. Backend tests
5. 手動 curl 驗證資料正確

### Phase 3：前端（est. 1 天）

1. `npm install recharts`
2. `MarketFocus.tsx` + `TreemapChart.tsx` + `PeriodSwitcher.tsx`
3. `TagDetail.tsx`（drill-down 重用 StockTable）
4. 路由 + nav menu 連結
5. 手動驗證 checklist

**總預估**：2.5 - 3.5 天（含測試）。每個 phase 跑完都可獨立 commit + 驗證。

---

## 11. 風險與緩解

| 風險 | 緩解 |
|------|------|
| Schema migration 失敗、DB 損壞 | 執行前 docker cp 備份；migration 用 idempotent 寫法（IF NOT EXISTS） |
| TPEx OpenAPI URL 變動 | 失敗回 `{}`（既有慣例），不影響其他流程；TWSE 部分仍正常 |
| recharts treemap 對大量 tag 渲染慢 | 後端 `min_members=5` 預設過濾，預估 50-100 個 tag |
| LLM 重跑邏輯改錯導致 manual tag 被覆寫 | 必寫 `test_supply_chain_lock_skip.py` 涵蓋雙層保護；上線前先在 dev DB 驗證 |
| Treemap 視覺與財報狗有落差 | 預期：tag 命名可能與市場主流用語有差，靠 alias 與 manual 修正逐步收斂 |

---

## 12. 後續工作（非本 spec 範圍）

- 「全部 / 台股 / 美股」分頁（待美股資料源就緒）
- 過濾控制（top N、自訂 min_members）
- 預算 cache 表（如效能不足）
- 動畫過渡效果
- 復權處理（如使用者反映 1 年期間明顯失真）
