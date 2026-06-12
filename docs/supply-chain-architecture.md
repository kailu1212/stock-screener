# 供應鏈資料架構說明

## 1. 概覽

供應鏈資料由 NVIDIA NIM LLM（`qwen/qwen3.5-122b-a10b`）批次生成，
儲存於 SQLite，前端透過 REST API 讀取，**不在 request time 打 LLM**。

```
scripts/build_supply_chain_data.py
         │
         ├─ ThreadPoolExecutor（12 workers）
         │   └─ _process_stock()  ← API call + 節點驗證
         │
         └─ main thread
             └─ _write_batch()   ← DB upsert（每 50 筆）
                  ├─ stock_supply_chain  （主表）
                  └─ stock_tags          （標籤索引，同步重建）
```

---

## 2. 資料表

### 2.1 stock_supply_chain（主表）

| 欄位 | 型別 | 說明 |
|------|------|------|
| `symbol` | VARCHAR(10) PK | 股票代號 |
| `asset_type` | VARCHAR(10) | `stock` 或 `etf` |
| `one_liner` | TEXT | 60–80 字公司定位簡介 |
| `tags` | JSON | 產業 / 主題標籤陣列 |
| `upstream` | JSON | 上游供應商節點 |
| `midstream` | JSON | 同業競爭者節點 |
| `downstream` | JSON | 下游客戶節點 |
| `holdings` | JSON | ETF 成分股（股票為 NULL） |
| `generated_at` | DATETIME | 生成時間（UTC） |
| `model_version` | VARCHAR(50) | LLM 模型 ID 或 `manual` |

### 2.2 stock_tags（標籤索引）

| 欄位 | 型別 | 說明 |
|------|------|------|
| `id` | INTEGER PK | |
| `symbol` | VARCHAR(10) | 對應 stock_supply_chain.symbol |
| `tag` | VARCHAR(50) | 單一標籤，如 `AI伺服器` |

`(symbol, tag)` 有 UNIQUE 約束；`tag` 有獨立索引供快速篩選。

### 2.3 L2 AI 分析欄位（新增於 2026-06）

| 欄位 | 型別 | 說明 |
|------|------|------|
| `competitive_advantage` | TEXT | LLM 生成：核心競爭力描述（50-120 字） |
| `investment_thesis` | TEXT | LLM 生成：當前投資邏輯（50-120 字） |
| `risk_factor` | TEXT | LLM 生成：風險因素（50-120 字） |

三欄信任等級為 **L2**（70-95% 可信度，僅供展示）。On-demand 觸發見 `backend/llm/on_demand.py`，prompt 規則見 `backend/llm/nvidia_nim.py::SUMMARY_SYSTEM_PROMPT`。

**ADR-001（同 `.claude/context/db.md`）：禁止任何 scoring / ranking 模組 import 本三欄。**

---

## 3. JSON 節點格式

### 3.1 upstream / midstream / downstream

```json
[
  {
    "symbol": "2330",
    "name": "台積電",
    "relation": "晶圓代工夥伴，提供先進製程服務（20nm 以下）"
  },
  {
    "symbol": "3376",
    "name": "新應材",
    "relation": "提供半導體製程用高純度氣體與特殊化學品"
  }
]
```

- `symbol`：必填，必須是 DB 中存在的股票代號
- `name`：必填，必須與 DB 中 `stocks.name` 一致（允許 `-KY` / `(KY)` 差異）
- `relation`：選填，建議 20–50 字，說明「提供什麼」或「客戶關係」

### 3.2 holdings（ETF 專用）

```json
[
  {"symbol": "2330", "name": "台積電"},
  {"symbol": "2317", "name": "鴻海"},
  {"symbol": "2454", "name": "聯發科"}
]
```

`relation` 欄位在 holdings 中可省略。

### 3.3 tags

```json
["晶圓代工", "先進製程", "CoWoS", "AI伺服器"]
```

純字串陣列，無固定格式。同一個標籤名稱被多支股票共用時，可用於 sector 篩選與 RS 計算。

---

## 4. 批次生成流程（scripts/build_supply_chain_data.py）

### 4.1 執行方式

```bash
# 全市場批次（跳過已有資料）
python scripts/build_supply_chain_data.py

# 強制重跑指定股票
python scripts/build_supply_chain_data.py --symbol 2330 --force

# 多檔測試
python scripts/build_supply_chain_data.py --symbols 2330,2454,3711

# 只印 log 不打 API
python scripts/build_supply_chain_data.py --dry-run
```

### 4.2 Rate Limiter

- 目標：30 req/min（NVIDIA NIM 上限 35，保留 5 次緩衝）
- 實作：`sleep` 在 lock **外**（`fire_at` 在 lock 內預約），確保每個 slot 精確間隔 2.0s
- 429 重試：最多 2 次，退避 30s / 60s

### 4.3 節點驗證規則（validate_nodes）

批次生成後，每個節點須通過以下檢查才寫入：

| 檢查項目 | 說明 |
|---------|------|
| symbol 存在 DB | 不在 stocks table 的代號直接丟棄 |
| name 一致 | LLM 給的 name 與 DB name 不符（去除 KY 後仍不同）→ 丟棄 |
| relation 無效關鍵字 | 含「無直接」「不確定」「待確認」等 → 丟棄 |
| upstream/downstream 中的競爭關係 | relation 含「競爭對手」「同業競爭」→ 移到 midstream 或丟棄 |
| 非 IC 產業的晶圓廠 upstream | 觀光、金融、鋼鐵等產業不可能委外晶圓代工 → 強制移除 2330/2303/5347/6770 |

### 4.4 DB 寫入（_write_batch）

```python
# SQLite upsert（INSERT OR REPLACE 等效）
stmt = insert(StockSupplyChain).values(**payload)
stmt = stmt.on_conflict_do_update(
    index_elements=["symbol"],
    set_={k: stmt.excluded[k] for k in payload if k != "symbol"},
)
db.execute(stmt)

# 同步 stock_tags（先刪後插）
db.query(StockTag).filter_by(symbol=symbol).delete()
db.bulk_save_objects([StockTag(symbol=symbol, tag=t) for t in tags])
db.commit()
```

---

## 5. 排程（scheduler.py）

供應鏈批次對齊台股財報揭露時程，每季執行一次：

| 觸發時間 | 說明 |
|---------|------|
| 4/1 02:00 | Q4 年報申報截止（3/31）隔天 |
| 5/16 02:00 | Q1 季報申報截止（5/15）隔天 |
| 8/15 02:00 | Q2 半年報申報截止（8/14）隔天 |
| 11/15 02:00 | Q3 季報申報截止（11/14）隔天 |

批次以 `subprocess` 執行獨立 Python 行程（不佔用 FastAPI worker）。

---

## 6. API 端點

```
GET /stocks/{symbol}/supply-chain
```

回傳：

```json
{
  "available": true,
  "asset_type": "stock",
  "one_liner": "全球最大晶圓代工廠...",
  "tags": ["晶圓代工", "先進製程"],
  "upstream": [...],
  "midstream": [...],
  "downstream": [...],
  "holdings": null,
  "generated_at": "2026-06-12T10:30:00"
}
```

若該 symbol 尚無資料，回傳 `{"available": false}`。

---

## 7. 手動匯入

### 7.1 Import Script

```bash
# 在容器內執行
docker compose exec backend python scripts/import_supply_chain.py /app/data.json
```

`data.json` 格式（陣列，每筆對應一支股票）：

```json
[
  {
    "symbol": "2330",
    "asset_type": "stock",
    "one_liner": "全球最大晶圓代工廠，以先進製程服務全球 IC 設計廠。",
    "tags": ["晶圓代工", "先進製程", "CoWoS"],
    "upstream": [
      {"symbol": "2659", "name": "漢唐", "relation": "廠務工程承包商，負責晶圓廠機電工程建置"}
    ],
    "midstream": [
      {"symbol": "2303", "name": "聯電", "relation": "同為晶圓代工廠，在成熟製程市場形成競爭"}
    ],
    "downstream": [
      {"symbol": "2454", "name": "聯發科", "relation": "委託先進製程製造行動 SoC 晶片"}
    ],
    "holdings": null
  }
]
```

### 7.2 重要規則

- `model_version` 設為 `"manual"` → 季度批次預設跳過已有記錄，手動資料不會被覆蓋
- 若要讓批次重新生成，執行時加 `--force` 才會覆蓋
- `symbol` 必須已存在於 `stocks` table，否則 FK 概念上為孤兒資料
- `name` 欄位建議填寫與 DB 一致的名稱，避免日後對齊問題

### 7.3 直接 SQL 修正（少量修正）

```sql
-- 修正 one_liner
UPDATE stock_supply_chain
SET one_liner = '正確的公司簡介',
    model_version = 'manual'
WHERE symbol = '2330';

-- 修正整欄 upstream（JSON 字串）
UPDATE stock_supply_chain
SET upstream = '[{"symbol":"2659","name":"漢唐","relation":"廠務工程承包商"}]',
    model_version = 'manual'
WHERE symbol = '2330';

-- 修正後同步 tags（若有更動 tags 欄位）
DELETE FROM stock_tags WHERE symbol = '2330';
INSERT INTO stock_tags (symbol, tag) VALUES
    ('2330', '晶圓代工'),
    ('2330', '先進製程');
```

---

## 8. 相關檔案索引

| 檔案 | 用途 |
|------|------|
| `backend/models.py` | ORM 定義（StockSupplyChain、StockTag） |
| `backend/routers/stocks.py` | `/stocks/{symbol}/supply-chain` API |
| `backend/llm/nvidia_nim.py` | NVIDIA NIM API 呼叫與 prompt |
| `scripts/build_supply_chain_data.py` | 季度批次主程式 |
| `scripts/import_supply_chain.py` | 手動匯入工具 |
| `backend/scheduler.py` | APScheduler 排程（`_run_supply_chain_batch`） |
| `frontend/src/components/stock-detail/SupplyChainMap.tsx` | 供應鏈流向圖元件 |
| `frontend/src/components/stock-detail/HoldingsList.tsx` | ETF 成分股元件 |
| `supply_chain_review.md` | LLM 生成結果輸出（人工審查用） |
| `docs/schema.sql` | 完整 DB Schema DDL |
