# 個股深度分析（AI 預生成 + 量化評分）Design Spec

## Goal

在個股詳情頁（`/stocks/:symbol`）的 K 線 + 技術指標下方，新增 AI 預生成的「一句話看懂 / 概念標籤 / 產業上下游連動雷達」，並在右側 sidebar 新增「技術面 / 籌碼面」即時量化評分。ETF（如 0050、00929）自動切換版面，顯示「投資主題標籤 + Top 10 成分股清單」。

所有 LLM 內容**季度批次預生成**寫入 DB，讀取時零 LLM 呼叫。量化評分用本地 DB 資料**即時規則計算**，無 LLM 依賴。

---

## 核心設計原則

1. **讀取零 LLM 成本**：所有 AI 內容預先生成存 DB，網頁打開瞬間就有
2. **季度節奏對齊財報**：04/01、05/16、08/15、11/15 跑 batch，與台股財報揭露時程同步
3. **量化評分本地算**：技術面/籌碼面用既有 stock_prices、chips_daily 表即時算
4. **LLM 只負責人類語意**：一句話、概念標籤、上下游關係 — 這些不適合 rule-based
5. **ETF 與個股雙軌**：條件式渲染，UI 元件不變，prompt 與資料結構分流

---

## 涵蓋範圍

- **個股**：約 1,650 檔（上市 TWSE + 上櫃 TPEx，扣除 ETF）
- **ETF**：約 250 檔（symbol 以 `00` 開頭）
- **總計**：約 1,900 檔 active stocks
- **Batch 預估時間**：1,900 ÷ 40 req/min ≈ 47.5 分鐘
- **Batch 預估成本**：$0（NVIDIA NIM 免費 tier，40 req/min）

---

## 資料庫 Schema

> **重要**：本專案 production 使用 **SQLite**（`DATABASE_URL=sqlite:////data/stock_screener.db`），無 JSONB / GIN index 支援。以下 schema 採 SQLite 相容設計：
> - JSON 資料用 `TEXT` 儲存（SQLAlchemy `JSON` type 自動序列化/反序列化）
> - 標籤反查不靠 GIN，改用 normalized 對照表 `stock_tags` + 一般 index

### 新增表 1：`stock_supply_chain`

```sql
CREATE TABLE stock_supply_chain (
    symbol           VARCHAR(10) PRIMARY KEY REFERENCES stocks(symbol),
    asset_type       VARCHAR(10) NOT NULL,    -- 'stock' | 'etf'
    one_liner        TEXT,                     -- 一句話看懂（不超過 40 字）
    tags             TEXT,                     -- JSON array string，個股: 概念標籤 / ETF: 投資主題標籤
    upstream         TEXT,                     -- JSON: [{symbol, name, relation}] / NULL
    midstream        TEXT,                     -- JSON: 同業 / NULL
    downstream       TEXT,                     -- JSON: 客戶端 / NULL
    holdings         TEXT,                     -- JSON: [{symbol, name}] (ETF only) / NULL
    generated_at     TIMESTAMP NOT NULL,
    model_version    VARCHAR(50)               -- 例：'qwen3.5-122b-a10b'
);
```

對應的 SQLAlchemy model 用 `Column(JSON)`：

```python
class StockSupplyChain(Base):
    __tablename__ = "stock_supply_chain"
    symbol = Column(String(10), ForeignKey("stocks.symbol"), primary_key=True)
    asset_type = Column(String(10), nullable=False)
    one_liner = Column(Text)
    tags = Column(JSON)        # 自動 dict <-> JSON string
    upstream = Column(JSON)
    midstream = Column(JSON)
    downstream = Column(JSON)
    holdings = Column(JSON)
    generated_at = Column(DateTime, nullable=False)
    model_version = Column(String(50))
```

### 新增表 2：`stock_tags`（normalized 標籤反查表）

```sql
CREATE TABLE stock_tags (
    symbol   VARCHAR(10) NOT NULL REFERENCES stocks(symbol),
    tag      VARCHAR(50) NOT NULL,
    PRIMARY KEY (symbol, tag)
);

CREATE INDEX idx_stock_tags_tag ON stock_tags(tag);
```

**反查邏輯**：批次寫入 `stock_supply_chain.tags` JSON 的同時，把每個 tag 也寫入 `stock_tags` 一筆。掃描器查 `WHERE tag IN (...)` + `GROUP BY symbol HAVING COUNT(*) = N` 取交集。

這個 normalized 設計：
- ✅ SQLite 原生 index 高效
- ✅ Scanner 反查不用 scan 整張 supply chain JSON
- ✅ 未來換 PostgreSQL 也不用改邏輯（只是多一層方便）

### ETF 識別方法（無需 DB migration）

在 `Stock` model 加 property：
```python
@property
def is_etf(self) -> bool:
    return self.symbol.startswith("00")
```

Batch script 用 `stock.is_etf` 決定走哪套 prompt。

---

## LLM Prompt 設計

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
- 本階段不輸出權重，不知道權重就不要編造
- 只輸出 JSON
```

### 模型選擇

- **模型**：`qwen/qwen3.5-122b-a10b`（NVIDIA NIM 免費 tier）
- **理由**：Qwen 在中文與台股知識上明顯優於 Llama 3 70B；122B 總參數但 10B activated（MoE），速度與品質兼顧
- **rate limit**：40 req/min（NVIDIA NIM 全模型統一配額）

---

## 量化評分演算法

### 技術面評分（個股 + ETF 共用）

```python
def calc_universal_technical_score(symbol: str) -> dict:
    raw_bars = get_recent_bars(symbol, 60)
    if len(raw_bars) < 60:
        return {"score": None, "reason": "資料不足 60 日"}

    # 正序處理：calc_kd / calc_rsi 內部用 pandas 累計運算，必須正序
    bars = list(reversed(raw_bars))
    today_close = bars[-1].close

    score = 50  # 中性起點
    reasons = []

    # ── 1. 趨勢：均線多空位階 ──
    ma20 = sum(b.close for b in bars[-20:]) / 20
    ma60 = sum(b.close for b in bars[-60:]) / 60

    if today_close > ma20 > ma60:
        score += 10
        reasons.append("趨勢：多頭排列，股價處於強勢主升段。")
    elif ma20 > today_close >= ma60:
        score += 15  # 拉回季線回測 = 波段加碼點，比主升段更值得進場
        reasons.append("趨勢：多頭拉回，守穩季線防禦支撐區（波段加碼點）。")
    elif today_close < ma20 < ma60:
        score -= 15
        reasons.append("趨勢：空頭排列，股價走勢疲弱，建議觀望。")

    # ── 2. 動能：KD ──
    k, d = calc_kd(bars)
    if k <= 20 and d <= 20:
        score += 15
        reasons.append(f"動能：KD 嚴重超賣 (K={k:.1f})，具備技術性反彈契機。")
    elif k >= 80 and d >= 80:
        score -= 15
        reasons.append(f"動能：KD 高檔過熱 (K={k:.1f})，短期追高風險放大。")

    # ── 3. 心理：RSI ──
    rsi = calc_rsi(bars, 14)
    if rsi <= 30:
        score += 10
        reasons.append(f"心理：RSI 陷入恐慌超賣區 ({rsi:.1f})。")
    elif rsi >= 70:
        score -= 10
        reasons.append(f"心理：RSI 進入非理性超買區 ({rsi:.1f})。")

    return {
        "score": max(0, min(100, score)),
        "reasons": reasons,
        "indicators": {"k": k, "d": d, "rsi": rsi, "ma20": ma20, "ma60": ma60},
    }
```

**權重總覽**：
| 指標 | 最大加分 | 最大扣分 |
|------|---------|---------|
| 趨勢（均線） | +15（拉回季線） / +10（主升段） | -15（空頭排列） |
| 動能（KD） | +15（超賣） | -15（超買） |
| 心理（RSI） | +10（超賣） | -10（超買） |
| **理論滿分** | **+40** | **-40** |

### 籌碼面評分（個股獨有，ETF 回傳 null）

```python
def calc_universal_chips_score(symbol: str) -> dict | None:
    chips = get_recent_chips(symbol, 5)  # index 0 為今天最新
    if not chips:
        return {"score": None, "reason": "無籌碼資料"}

    score = 50
    reasons = []

    foreign_5d = sum(c.foreign_net for c in chips)
    trust_5d   = sum(c.trust_net for c in chips)
    foreign_buy_days = sum(1 for c in chips if c.foreign_net > 0)
    trust_buy_days   = sum(1 for c in chips if c.trust_net > 0)

    # ── 4. 籌碼：外資 5 日動向 ──
    # 嚴格門檻 buy_days >= 4：5 天買 4 天才算建倉，寧少而精
    if foreign_5d > 0 and foreign_buy_days >= 4:
        score += 20
        reasons.append(f"籌碼：外資近 5 日整體偏多布局 (買超 {foreign_buy_days} 天)，主力吸籌。")
    elif foreign_5d < 0 and foreign_buy_days <= 1:
        score -= 15
        reasons.append("籌碼：外資近 5 日持續流出調節，短線籌碼面承壓。")

    # ── 5. 籌碼：投信 5 日動向 ──
    if trust_5d > 0 and trust_buy_days >= 3:
        score += 15
        reasons.append(f"籌碼：投信本土鎖碼積極 (買超 {trust_buy_days} 天)，中線具備投信保護。")
    elif trust_5d < 0:
        score -= 5

    # 自營商買賣超刻意排除：60%+ 來自避險/造市，非方向性訊號

    return {"score": max(0, min(100, score)), "reasons": reasons}
```

**權重總覽**：
| 指標 | 最大加分 | 最大扣分 |
|------|---------|---------|
| 外資 5 日 | +20（買 4 天 +總額正） | -15（買 ≤1 天 +總額負） |
| 投信 5 日 | +15（買 3 天 +總額正） | -5（總額負，溫和扣分） |
| **理論滿分** | **+35** | **-20** |

**為何不對稱**：投信影響力小於外資，扣分溫和；外資/投信權重 20:15 比例反映台股實況。

---

## API 端點

### 新增 endpoints

```python
# backend/routers/stocks.py

@router.get("/{symbol}/supply-chain")
def get_supply_chain(symbol: str):
    """讀取預生成的 AI 內容。read-time 不打 LLM。"""
    record = db.query(StockSupplyChain).filter_by(symbol=symbol).first()
    if not record:
        return {"available": False}  # 前端整塊隱藏
    return {
        "available": True,
        "asset_type": record.asset_type,
        "one_liner": record.one_liner,
        "tags": record.tags,
        "upstream": record.upstream,
        "midstream": record.midstream,
        "downstream": record.downstream,
        "holdings": record.holdings,
        "generated_at": record.generated_at.isoformat(),
    }

@router.get("/{symbol}/scores")
def get_scores(symbol: str):
    """即時計算量化評分（規則引擎，無 LLM）。"""
    stock = get_stock(symbol)
    return {
        "technical": calc_universal_technical_score(symbol),
        "chips": calc_universal_chips_score(symbol) if not stock.is_etf else None,
    }
```

### Screener 加 `tags` 參數（概念股反查）

```python
# backend/screener/pipeline.py
class ScreenerParams(BaseModel):
    # ... 現有欄位
    tags: list[str] | None = None  # 新增

# 篩選邏輯（用 stock_tags 對照表 + 一般 index）
# 要求 stock 必須同時擁有所有指定 tags（AND 邏輯）
if params.tags:
    matching = (
        db.query(StockTag.symbol)
          .filter(StockTag.tag.in_(params.tags))
          .group_by(StockTag.symbol)
          .having(func.count(StockTag.tag) == len(params.tags))
          .subquery()
    )
    query = query.filter(Stock.symbol.in_(select(matching.c.symbol)))
```

---

## Frontend 條件式渲染

### 新元件結構

```
frontend/src/components/stock-detail/
├── SupplyChainPanel.tsx        ← 主入口，根據 asset_type 切換
├── OneLinerCard.tsx            ← 通用：一句話 + 標籤
├── SupplyChainMap.tsx          ← 個股：上中下游三欄
├── HoldingsList.tsx            ← ETF：成分股清單
├── TechnicalScoreCard.tsx      ← 右側欄：技術面評分
└── ChipsScoreCard.tsx          ← 右側欄：籌碼面評分（ETF 隱藏）
```

### SupplyChainPanel 邏輯

```tsx
function SupplyChainPanel({ symbol }: { symbol: string }) {
  const { data, loading } = useSupplyChain(symbol);

  if (loading) return <SupplyChainSkeleton />;
  if (!data?.available) return null;  // 無資料 → 整塊隱藏（avoid cold start UX 怪）

  return (
    <div className="flex flex-col gap-4">
      <OneLinerCard oneLiner={data.one_liner} tags={data.tags} />
      {data.asset_type === 'stock' ? (
        <SupplyChainMap
          upstream={data.upstream}
          midstream={data.midstream}
          downstream={data.downstream}
        />
      ) : (
        <HoldingsList holdings={data.holdings} />
      )}
    </div>
  );
}
```

### 標籤 → Scanner 反查

```tsx
<button
  onClick={() => navigate(`/screener?tags=${encodeURIComponent(tag)}`)}
  className="px-2 py-0.5 rounded-full bg-[#7c83fd]/20 text-[#7c83fd] text-xs hover:bg-[#7c83fd]/30"
>
  {tag}
</button>
```

### StockDetail 整體版面

```
┌─────────────────────────────┬────────────────────┐
│ K 線 + KD/RSI/MACD          │ 公司資訊            │
│ (現有 ChartPanel)           │ 基本面品質 79      │
│                             │ 市場活躍度 38      │
├─────────────────────────────┤ 技術面 ★ NEW       │
│ 一句話 + 標籤 ★ NEW         │ 籌碼面 ★ NEW       │
├─────────────────────────────┤  (ETF 時隱藏)      │
│ 上下游地圖 / 成分股 ★ NEW   │                    │
└─────────────────────────────┴────────────────────┘
```

**插入點**：`StockDetail.tsx` 在 `<ChartPanel>` 之後加 `<SupplyChainPanel>`，右側 sidebar 加 `<TechnicalScoreCard>` 與 `<ChipsScoreCard>`。

---

## 季度批次排程

### APScheduler 設定

```python
# backend/scheduler.py

# 對齊台股財報揭露時程（Q4年報3/31、Q1季報5/15、Q2半年報8/14、Q3季報11/14 + 1 天緩衝）
for month, day in [(4, 1), (5, 16), (8, 15), (11, 15)]:
    scheduler.add_job(
        run_supply_chain_batch,
        trigger="cron",
        month=month, day=day, hour=2, minute=0,
        id=f"supply_chain_{month:02d}{day:02d}",
    )
```

### Batch script

```python
# scripts/build_supply_chain_data.py

def main():
    # stocks 表無 is_active 欄位，直接取全表（資料源 fetcher 已過濾下市股）
    stocks = db.query(Stock).all()
    rate_limiter = TokenBucket(rate=40, per=60)  # NVIDIA NIM 40 req/min

    success_count = 0
    failed_symbols = []

    for i, stock in enumerate(stocks):
        rate_limiter.wait()
        try:
            prompt = ETF_PROMPT if stock.is_etf else STOCK_PROMPT
            result = call_nvidia_nim(prompt, stock.symbol, stock.name)
            asset_type = "etf" if stock.is_etf else "stock"
            # 1) upsert stock_supply_chain（含完整 JSON）
            upsert_supply_chain(stock.symbol, result, asset_type)
            # 2) 同步刷新 stock_tags（先刪舊、再插新）
            sync_stock_tags(stock.symbol, result.get("tags", []))
            success_count += 1
            logger.info("✓ %s (%d/%d)", stock.symbol, i + 1, len(stocks))
        except Exception as e:
            logger.warning("✗ %s failed: %s", stock.symbol, e)
            failed_symbols.append(stock.symbol)
            continue  # 單檔失敗不中斷批次

    logger.info("批次完成：成功 %d / 共 %d，失敗清單：%s",
                success_count, len(stocks), failed_symbols)
    record_sync_status("supply_chain", success_count, failed_symbols)


def sync_stock_tags(symbol: str, tags: list[str]) -> None:
    """先刪除該 symbol 舊 tag 對映，再批次插入新的，維持 normalized 一致性。"""
    db.query(StockTag).filter(StockTag.symbol == symbol).delete()
    db.bulk_save_objects([StockTag(symbol=symbol, tag=t) for t in tags])
    db.commit()
```

### 排程理由

| 日期 | 對應台股事件 | 為何選這天 |
|------|-------------|----------|
| **04/01** | Q4 年報截止 3/31 + 1-2 月法說會 | 全年成績單到齊，產業上下游關係刷新 |
| **05/16** | Q1 季報截止 5/15 | 新一年首次季度體檢 |
| **08/15** | Q2 半年報截止 8/14 | 半年體檢，下半年展望調整 |
| **11/15** | Q3 季報截止 11/14 | 全年 outlook 確認 |

季度間有 60-90 天緩衝，失敗股票可手動補跑或等下次季度自動重試。

---

## 觀測性

Batch script 寫入 `sync_status` 表，前端 admin 頁可看：
- 上次成功跑完時間
- 成功/失敗筆數
- 失敗股票清單（可手動補跑）

---

## Phase 2（本 spec 不包含）

刻意排除的進階功能，留給後續迭代：

- **ETF 折溢價追蹤**：需新建 fetcher 爬 TWSE `mis.twse.com.tw` ETF 即時行情
- **ETF 成分股權重數字**：需新建 fetcher 爬發行商月報（元大/國泰/富邦各自為政）
- **公司財報深度分析**：營收、毛利、EPS 趨勢的 AI 解讀
- **法說會逐字稿摘要**：法說會結束後 24 小時內 AI 摘要

---

## Out of Scope

- 不做「買 / 賣」推薦語言（合規 + 客觀原則）。評分僅為**客觀指標呈現**，由使用者自行判斷
- 不做即時 LLM 調用（讀取時零 LLM 成本是核心設計）
- 不做爬蟲取得財報數據（本 spec 純用既有 stock_prices / chips_daily 表）
- 不做 ETF 折溢價、不做權重數字（Phase 2）
- 不重構現有 `ChartPanel` 或 StockDetail 既有版面（只在尾端追加）

---

## 變更檔案清單

### 後端
- **新增**：`backend/routers/stocks.py` 加兩個 endpoint
- **新增**：`backend/models.py` 加 `StockSupplyChain` model、`StockTag` model + `Stock.is_etf` property
- **新增**：`backend/scoring/technical.py` 含 `calc_universal_technical_score`
- **新增**：`backend/scoring/chips.py` 含 `calc_universal_chips_score`
- **新增**：`backend/llm/nvidia_nim.py` NVIDIA NIM client + prompt 模板
- **新增**：`scripts/build_supply_chain_data.py` batch script
- **新增**：alembic migration 建立 `stock_supply_chain` + `stock_tags` 兩張表 + `stock_tags(tag)` index
- **修改**：`backend/scheduler.py` 加四個季度 cron job
- **修改**：`backend/screener/pipeline.py` `ScreenerParams` 加 `tags`

### 前端
- **新增**：`frontend/src/components/stock-detail/SupplyChainPanel.tsx`
- **新增**：`frontend/src/components/stock-detail/OneLinerCard.tsx`
- **新增**：`frontend/src/components/stock-detail/SupplyChainMap.tsx`
- **新增**：`frontend/src/components/stock-detail/HoldingsList.tsx`
- **新增**：`frontend/src/components/stock-detail/TechnicalScoreCard.tsx`
- **新增**：`frontend/src/components/stock-detail/ChipsScoreCard.tsx`
- **新增**：`frontend/src/hooks/useSupplyChain.ts`
- **新增**：`frontend/src/hooks/useStockScores.ts`
- **修改**：`frontend/src/api/client.ts` 加 `stocksApi.supplyChain`、`stocksApi.scores`
- **修改**：`frontend/src/pages/StockDetail.tsx` 插入新 panel
- **修改**：`frontend/src/types/stock.ts` 加新 interface

### 測試
- **新增**：`backend/tests/test_scoring.py` 技術面、籌碼面演算法單元測試
- **新增**：`backend/tests/test_supply_chain_api.py` API endpoint 整合測試

---

## 環境變數

```env
NVIDIA_API_KEY=nvapi-xxxxxxxxxxxxx
NVIDIA_NIM_MODEL=qwen/qwen3.5-122b-a10b
NVIDIA_NIM_BASE_URL=https://integrate.api.nvidia.com/v1
```
