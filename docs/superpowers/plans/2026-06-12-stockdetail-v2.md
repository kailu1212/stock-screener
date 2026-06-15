# StockDetail 2.0 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 將 StockDetail 頁面重構為三欄戰術面板（左 188px 量化評分 / 中 flex-1 供應鏈 / 右 208px 族群RS+外資評等），搭配全寬 K 線圖、sticky 錨點分頁、48px sidebar。

**Architecture:** 後端新增 `GET /stocks/{symbol}/sector-rs` endpoint 計算個股所屬 tag 族群的 RS 分數；前端新增 `SectorRSCard` 元件與對應 hook；`Sidebar` 改用 `useLocation` 在 `/stock/*` 路由自動進入 48px 收合+overlay 展開模式；`StockDetail.tsx` 桌機版完全重構為三欄 grid，保留現有手機版 tab layout 不動。

**Tech Stack:** FastAPI + SQLAlchemy 2.x (backend), React 18 + TypeScript + Tailwind CSS (frontend), Vite dev server, Docker Compose

---

## 檔案結構

### 新增
- `backend/tests/test_sector_rs.py` — sector-rs endpoint 的 pytest 測試
- `frontend/src/hooks/useSectorRS.ts` — fetch `/api/stocks/{symbol}/sector-rs`
- `frontend/src/components/stock-detail/SectorRSCard.tsx` — 族群 RS 進度條卡片

### 修改
- `backend/routers/stocks.py` — 新增 `GET /{symbol}/sector-rs` endpoint
- `frontend/src/api/client.ts` — 新增 `SectorRS`, `StockSectorRSResponse` interface + `stocksApi.getSectorRS`
- `frontend/src/components/AnalystRatingsBlock.tsx` — 新增 `singleRow?: boolean` prop，顯示最新一筆
- `frontend/src/components/Sidebar.tsx` — 重寫，加入 `useLocation` auto-collapse + overlay 展開
- `frontend/src/pages/StockDetail.tsx` — 桌機版三欄重構，新增 anchor tabs，移除舊 desktop layout

---

## Task 1：Backend — `GET /stocks/{symbol}/sector-rs`

**Files:**
- Modify: `backend/routers/stocks.py`（在 `get_scores` 之後新增）
- Create: `backend/tests/test_sector_rs.py`

### 設計說明

**邏輯：**
1. 從 `stock_tags` table 取得該 symbol 的所有 tag
2. 對每個 tag，找出持有此 tag 的所有 symbols
3. 查 `stock_prices` 取最新與 20 天前收盤價，計算每支股票的 20d RS
4. 每個 tag 取其所有股票的 RS 平均值
5. `rs_score = min(100, max(0, round(50 + avg_rs * 2)))`（50 基準，RS±25% → 分數±50）
6. 依 rs_score 排序，最多回傳 5 筆

- [ ] **Step 1: 寫 failing test**

建立 `backend/tests/test_sector_rs.py`：

```python
# backend/tests/test_sector_rs.py
from datetime import date, timedelta
import pytest
from backend.models import Stock, StockPrice, StockTag


@pytest.fixture
def seeded_sector_rs(db_session):
    symbols = ["2330", "2454", "3034", "9999"]
    db_session.query(StockTag).filter(StockTag.symbol.in_(symbols)).delete(synchronize_session=False)
    db_session.query(StockPrice).filter(StockPrice.symbol.in_(symbols)).delete(synchronize_session=False)
    db_session.query(Stock).filter(Stock.symbol.in_(symbols)).delete(synchronize_session=False)
    db_session.flush()

    db_session.add_all([
        Stock(symbol="2330", name="台積電", market="TWSE"),
        Stock(symbol="2454", name="聯發科", market="TWSE"),
        Stock(symbol="3034", name="聯詠",   market="TWSE"),
        Stock(symbol="9999", name="無tag股", market="TWSE"),
    ])

    today = date.today()
    # 2330 & 2454 & 3034 都在 "AI 晶片" tag
    # 2330 & 2454 也在 "IC 設計" tag
    for sym, close_today, close_20d in [("2330", 1050, 1000), ("2454", 820, 800), ("3034", 105, 100)]:
        # seed 25 days of prices; day 0 = today, day 24 = 24 days ago
        for i in range(25):
            c = close_today if i == 0 else close_20d
            db_session.add(StockPrice(
                symbol=sym, date=today - timedelta(days=i),
                open=c, high=c, low=c, close=float(c), volume=1000
            ))

    db_session.add_all([
        StockTag(symbol="2330", tag="AI 晶片"),
        StockTag(symbol="2454", tag="AI 晶片"),
        StockTag(symbol="3034", tag="AI 晶片"),
        StockTag(symbol="2330", tag="IC 設計"),
        StockTag(symbol="2454", tag="IC 設計"),
    ])
    db_session.flush()


def test_sector_rs_returns_tags_for_symbol(client, seeded_sector_rs):
    resp = client.get("/stocks/2330/sector-rs")
    assert resp.status_code == 200
    data = resp.json()
    assert data["symbol"] == "2330"
    assert isinstance(data["sectors"], list)
    tag_names = [s["name"] for s in data["sectors"]]
    assert "AI 晶片" in tag_names
    assert "IC 設計" in tag_names


def test_sector_rs_score_range(client, seeded_sector_rs):
    resp = client.get("/stocks/2330/sector-rs")
    data = resp.json()
    for sector in data["sectors"]:
        assert 0 <= sector["rs_score"] <= 100


def test_sector_rs_sorted_desc(client, seeded_sector_rs):
    resp = client.get("/stocks/2330/sector-rs")
    data = resp.json()
    scores = [s["rs_score"] for s in data["sectors"]]
    assert scores == sorted(scores, reverse=True)


def test_sector_rs_no_tags_returns_empty(client, seeded_sector_rs):
    resp = client.get("/stocks/9999/sector-rs")
    assert resp.status_code == 200
    assert resp.json()["sectors"] == []


def test_sector_rs_unknown_symbol_returns_empty(client, seeded_sector_rs):
    resp = client.get("/stocks/XXXX/sector-rs")
    assert resp.status_code == 200
    assert resp.json()["sectors"] == []
```

- [ ] **Step 2: 確認 test 失敗**

```bash
docker compose exec backend pytest backend/tests/test_sector_rs.py -v
```
預期：`FAILED` with `404 Not Found` 或 `AttributeError`

- [ ] **Step 3: 實作 endpoint**

在 `backend/routers/stocks.py` 最後的 `get_scores` function 之後加入（注意現有 import 已有 `Session`, `Depends`, `get_db`，需補 import `StockTag`）：

先確認 `stocks.py` 開頭 import block，找到：
```python
from backend.models import Stock, StockPrice, ...
```
補上 `StockTag`（若尚未 import）。

新增 endpoint：

```python
@router.get("/{symbol}/sector-rs")
def get_sector_rs(symbol: str, db: Session = Depends(get_db)):
    from backend.models import StockTag
    from sqlalchemy import text as sa_text

    # 1. 取得此 symbol 的所有 tags
    tags = [row.tag for row in db.query(StockTag.tag).filter(StockTag.symbol == symbol).all()]
    if not tags:
        return {"symbol": symbol, "sectors": []}

    # 2. 對每個 tag，找所有 symbols
    tag_symbols: dict[str, list[str]] = {}
    for tag in tags:
        syms = [row.symbol for row in db.query(StockTag.symbol).filter(StockTag.tag == tag).all()]
        tag_symbols[tag] = syms

    # 3. 取所有相關 symbols 的最近 21 交易日收盤價（含 20d RS）
    all_syms = list({s for syms in tag_symbols.values() for s in syms})
    if not all_syms:
        return {"symbol": symbol, "sectors": []}

    placeholders = ",".join(f"'{s}'" for s in all_syms)
    rows = db.execute(sa_text(f"""
        SELECT symbol,
               FIRST_VALUE(close) OVER (PARTITION BY symbol ORDER BY date DESC) AS close_latest,
               NTH_VALUE(close, 21) OVER (
                   PARTITION BY symbol ORDER BY date DESC
                   ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
               ) AS close_20d
        FROM stock_prices
        WHERE symbol IN ({placeholders})
          AND date IN (SELECT DISTINCT date FROM stock_prices ORDER BY date DESC LIMIT 21)
    """)).fetchall()

    # 4. 計算每支股票的 20d RS（百分比）
    sym_rs: dict[str, float] = {}
    for sym, close_latest, close_20d in rows:
        if close_20d and close_20d > 0 and sym not in sym_rs:
            sym_rs[sym] = (close_latest - close_20d) / close_20d * 100

    # 5. 每個 tag 的平均 RS → 轉換為 0-100 分數
    results = []
    for tag, syms in tag_symbols.items():
        rs_values = [sym_rs[s] for s in syms if s in sym_rs]
        if not rs_values:
            continue
        avg_rs = sum(rs_values) / len(rs_values)
        score = min(100, max(0, round(50 + avg_rs * 2)))
        results.append({"name": tag, "rs_score": score})

    results.sort(key=lambda x: x["rs_score"], reverse=True)
    return {"symbol": symbol, "sectors": results[:5]}
```

- [ ] **Step 4: 執行 test，確認全部通過**

```bash
docker compose exec backend pytest backend/tests/test_sector_rs.py -v
```
預期：5 個 PASSED

- [ ] **Step 5: 驗證 API 在 Docker 環境可用**

```bash
curl http://localhost/api/stocks/2330/sector-rs
```
預期：`{"symbol":"2330","sectors":[...]}` JSON，非 HTML。

- [ ] **Step 6: Commit**

```bash
git add backend/routers/stocks.py backend/tests/test_sector_rs.py
git commit -m "feat: add GET /stocks/{symbol}/sector-rs endpoint"
```

---

## Task 2：Frontend — API client 型別 + `stocksApi.getSectorRS`

**Files:**
- Modify: `frontend/src/api/client.ts`

- [ ] **Step 1: 在 `client.ts` 新增 interface**

在現有 `StockScores` interface 定義之後加入（通常在 `export interface StockScores` 附近）：

```typescript
export interface SectorRS {
  name: string;
  rs_score: number;
}

export interface StockSectorRSResponse {
  symbol: string;
  sectors: SectorRS[];
}
```

- [ ] **Step 2: 在 `stocksApi` 物件新增 `getSectorRS`**

找到現有的 `stocksApi` 物件（含 `getDetail`, `getChart`, `search` 等方法），在其中新增：

```typescript
getSectorRS: async (symbol: string): Promise<StockSectorRSResponse> => {
  const r = await axios.get<StockSectorRSResponse>(`/api/stocks/${symbol}/sector-rs`);
  return r.data;
},
```

- [ ] **Step 3: 確認 TypeScript 編譯無報錯**

```bash
docker compose exec frontend npx tsc --noEmit
```
預期：無錯誤輸出。

- [ ] **Step 4: Commit**

```bash
git add frontend/src/api/client.ts
git commit -m "feat: add SectorRS types and stocksApi.getSectorRS"
```

---

## Task 3：Frontend — `useSectorRS` hook

**Files:**
- Create: `frontend/src/hooks/useSectorRS.ts`

- [ ] **Step 1: 建立 hook 檔案**

```typescript
// frontend/src/hooks/useSectorRS.ts
import { useEffect, useState } from 'react';
import { stocksApi, type StockSectorRSResponse } from '../api/client';

export function useSectorRS(symbol: string) {
  const [data, setData] = useState<StockSectorRSResponse | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!symbol) return;
    setLoading(true);
    stocksApi.getSectorRS(symbol)
      .then(d => setData(d))
      .catch(() => setData(null))
      .finally(() => setLoading(false));
  }, [symbol]);

  return { data, loading };
}
```

- [ ] **Step 2: 確認 TypeScript 編譯無報錯**

```bash
docker compose exec frontend npx tsc --noEmit
```
預期：無錯誤輸出。

- [ ] **Step 3: Commit**

```bash
git add frontend/src/hooks/useSectorRS.ts
git commit -m "feat: add useSectorRS hook"
```

---

## Task 4：Frontend — `SectorRSCard.tsx`

**Files:**
- Create: `frontend/src/components/stock-detail/SectorRSCard.tsx`

### 設計說明

顯示：各族群名稱 + 進度條 + 數值。色階：`rs_score >= 75` → 綠、`50-74` → 黃、`< 50` → 紅。

- [ ] **Step 1: 建立元件**

```tsx
// frontend/src/components/stock-detail/SectorRSCard.tsx
import type { StockSectorRSResponse } from '../../api/client';

interface Props {
  data: StockSectorRSResponse | null;
  loading: boolean;
}

function scoreColor(score: number): string {
  if (score >= 75) return 'bg-green-500';
  if (score >= 50) return 'bg-yellow-500';
  return 'bg-red-500';
}

function scoreTextColor(score: number): string {
  if (score >= 75) return 'text-green-400';
  if (score >= 50) return 'text-yellow-400';
  return 'text-red-400';
}

export function SectorRSCard({ data, loading }: Props) {
  if (loading) {
    return <div className="bg-[#1a1a2e] rounded-xl p-4 h-32 animate-pulse" />;
  }
  if (!data || data.sectors.length === 0) {
    return (
      <div className="bg-[#1a1a2e] rounded-xl p-4">
        <div className="text-sm font-semibold text-gray-300 mb-2">族群強弱 RS</div>
        <div className="text-xs text-gray-500">無族群標籤資料</div>
      </div>
    );
  }

  return (
    <div className="bg-[#1a1a2e] rounded-xl p-4 space-y-2">
      <div className="text-sm font-semibold text-gray-300 mb-1">族群強弱 RS</div>
      {data.sectors.map(s => (
        <div key={s.name} className="space-y-0.5">
          <div className="flex justify-between items-center">
            <span className="text-[11px] text-gray-400 truncate max-w-[110px]">{s.name}</span>
            <span className={`text-[11px] font-mono font-bold ${scoreTextColor(s.rs_score)}`}>
              {s.rs_score}
            </span>
          </div>
          <div className="w-full bg-[#2a2a4a] rounded-full h-1.5">
            <div
              className={`h-1.5 rounded-full transition-all ${scoreColor(s.rs_score)}`}
              style={{ width: `${s.rs_score}%` }}
            />
          </div>
        </div>
      ))}
    </div>
  );
}
```

- [ ] **Step 2: 確認 TypeScript 編譯無報錯**

```bash
docker compose exec frontend npx tsc --noEmit
```
預期：無錯誤輸出。

- [ ] **Step 3: Commit**

```bash
git add frontend/src/components/stock-detail/SectorRSCard.tsx
git commit -m "feat: add SectorRSCard component"
```

---

## Task 5：Frontend — `AnalystRatingsBlock` 單筆模式

**Files:**
- Modify: `frontend/src/components/AnalystRatingsBlock.tsx`

### 設計說明

在右欄 208px 空間有限，需要一個緊湊的單筆顯示模式。新增 `singleRow?: boolean` prop：當 `true` 時只顯示最新一筆資料（日期、來源、評等動作、前次目標價、最新目標價），隱藏統計摘要與歷史列表。原有行為完全保留（`singleRow` 預設 `false`）。

- [ ] **Step 1: 修改 `AnalystRatingsBlock.tsx`，加入 `singleRow` prop**

在 `export function AnalystRatingsBlock` 這行的參數上加入 `singleRow?: boolean`：

```typescript
export function AnalystRatingsBlock({ symbol, singleRow = false }: { symbol: string; singleRow?: boolean }) {
```

在 `return` 的主要區塊（有資料時）裡，在 `<div className="bg-[#1a1a2e]...">` 開頭後，根據 `singleRow` 條件分叉。

找到現有有資料時的 return block（從 `return (` 開始到最後 `</div>`），改為：

```tsx
  const latest = data.ratings[0];
  const up = fmtUpside(latest?.upside_pct ?? null);

  if (singleRow) {
    return (
      <div className="bg-[#1a1a2e] rounded-xl p-4 space-y-2">
        <div className="text-sm font-semibold text-gray-300">💼 外資評等</div>
        <div className="text-[11px] text-gray-400">
          {latest.rating_date}
          <span className="ml-2 text-gray-500">{latest.analyst_source}</span>
          {latest.action && (
            <span className={`ml-2 font-semibold ${actionColor(latest.action)}`}>{latest.action}</span>
          )}
        </div>
        {latest.new_rating && (
          <div className={`text-sm font-bold ${ratingColor(latest.new_rating)}`}>
            {latest.new_rating}
          </div>
        )}
        <div className="flex items-baseline gap-2 text-[11px]">
          {latest.old_target != null && (
            <span className="text-gray-500">{fmtTarget(latest.old_target)} →</span>
          )}
          <span className="text-white font-semibold">{fmtTarget(latest.new_target)}</span>
          <span className={up.cls}>{up.text}</span>
        </div>
        <div className="text-[10px] text-gray-600">
          共 {data.ratings.length} 筆評等紀錄
        </div>
      </div>
    );
  }

  const s = data.summary;
  return (
    <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg p-4">
      {/* 原有完整版 JSX，保持不變 */}
```

> **注意**：上面的 `singleRow` return block 要加在原有 `const s = data.summary;` 這行的**前面**。原有 `const latest = data.ratings[0];` 行已存在，不要重複宣告，只需移動位置至條件判斷之前。

具體步驟：在 `AnalystRatingsBlock.tsx` 第 73 行 `const s = data.summary;` 之前，插入以下內容：

```typescript
  const latest = data.ratings[0];
  const up = fmtUpside(latest?.upside_pct ?? null);

  if (singleRow) {
    return (
      <div className="bg-[#1a1a2e] rounded-xl p-4 space-y-2">
        <div className="text-sm font-semibold text-gray-300">💼 外資評等</div>
        <div className="text-[11px] text-gray-400">
          {latest.rating_date}
          <span className="ml-2 text-gray-500">{latest.analyst_source}</span>
          {latest.action && (
            <span className={`ml-2 font-semibold ${actionColor(latest.action)}`}>{latest.action}</span>
          )}
        </div>
        {latest.new_rating && (
          <div className={`text-sm font-bold ${ratingColor(latest.new_rating)}`}>
            {latest.new_rating}
          </div>
        )}
        <div className="flex items-baseline gap-2 text-[11px]">
          {latest.old_target != null && (
            <span className="text-gray-500">{fmtTarget(latest.old_target)} →</span>
          )}
          <span className="text-white font-semibold">{fmtTarget(latest.new_target)}</span>
          <span className={up.cls}>{up.text}</span>
        </div>
        <div className="text-[10px] text-gray-600">共 {data.ratings.length} 筆評等</div>
      </div>
    );
  }
```

並移除原有第 73-75 行（`const s = data.summary;`, `const latest = data.ratings[0];`, `const up = fmtUpside(...)`，因為 `latest` 和 `up` 已在上方宣告）：

```typescript
  const s = data.summary;
  // latest 和 up 已在上方宣告，不重複宣告
```

- [ ] **Step 2: 確認 TypeScript 編譯無報錯**

```bash
docker compose exec frontend npx tsc --noEmit
```
預期：無錯誤輸出。

- [ ] **Step 3: Commit**

```bash
git add frontend/src/components/AnalystRatingsBlock.tsx
git commit -m "feat: add singleRow prop to AnalystRatingsBlock"
```

---

## Task 6：Frontend — `Sidebar.tsx` auto-collapse on stock route

**Files:**
- Modify: `frontend/src/components/Sidebar.tsx`

### 設計說明

- 使用 `useLocation()` 偵測路由，若路徑 startsWith `/stock/` 則進入收合模式（`isCollapsed = true`）
- 收合時：`w-12`（48px）只顯示 icon，隱藏文字
- 展開時：`w-44`（176px）overlay（`absolute z-50`），顯示完整選單
- 展開由 Sidebar 內部 `useState` 管理
- 點擊 overlay 外部（`backdrop` div）收合
- 非 stock 路由：原有固定 `w-44` 行為，無 overlay

- [ ] **Step 1: 重寫 `Sidebar.tsx`**

用以下內容完整取代 `frontend/src/components/Sidebar.tsx`：

```tsx
// frontend/src/components/Sidebar.tsx
import { NavLink, useNavigate, useLocation } from 'react-router-dom';
import { useState } from 'react';
import { syncApi } from '../api/client';
import { StockSearch } from './StockSearch';

function isAfterClose() {
  const now = new Date();
  const tst = new Date(now.toLocaleString('en-US', { timeZone: 'Asia/Taipei' }));
  return tst.getHours() > 13 || (tst.getHours() === 13 && tst.getMinutes() >= 35);
}

export function Sidebar() {
  const navigate = useNavigate();
  const location = useLocation();
  const [syncing, setSyncing] = useState(false);
  const [historysyncing, setHistorysyncing] = useState(false);
  const [overlayOpen, setOverlayOpen] = useState(false);

  const isStockPage = location.pathname.startsWith('/stock/');

  const handleSync = async () => {
    setSyncing(true);
    await syncApi.prices();
    setTimeout(() => setSyncing(false), 5000);
  };

  const handleHistorySync = async () => {
    setHistorysyncing(true);
    await syncApi.historyAll();
    setTimeout(() => setHistorysyncing(false), 3000);
  };

  const linkClass = ({ isActive }: { isActive: boolean }) =>
    `flex items-center gap-2 px-3 py-2 rounded-md text-sm cursor-pointer transition-colors ${
      isActive
        ? 'bg-[#2a2a4a] text-white font-semibold'
        : 'text-gray-400 hover:text-white hover:bg-[#2a2a4a]'
    }`;

  const NAV_ITEMS = [
    { to: '/scanner',        icon: '🔍', label: '全市場掃描' },
    { to: '/flow',           icon: '💰', label: '資金流向' },
    { to: '/foreign-ratings',icon: '💼', label: '外資評等' },
    { to: '/sectors',        icon: '🔥', label: '強勢族群' },
    { to: '/watchlist',      icon: '⭐', label: '觀察清單' },
    { to: '/global',         icon: '🌐', label: '全球觀測' },
    { to: '/calendar',       icon: '📅', label: '台股行事歷' },
  ];

  // ── 收合模式（stock 頁）──
  if (isStockPage) {
    return (
      <>
        {/* 48px icon-only strip */}
        <aside className="w-12 h-screen sticky top-0 bg-[#1a1a2e] border-r border-[#2a2a4a] flex flex-col items-center py-4 gap-3 flex-shrink-0 z-40">
          <button
            onClick={() => setOverlayOpen(true)}
            className="text-gray-400 hover:text-white text-lg leading-none"
            title="展開選單"
          >
            ☰
          </button>
          {NAV_ITEMS.map(item => (
            <NavLink
              key={item.to}
              to={item.to}
              title={item.label}
              className={({ isActive }) =>
                `text-base leading-none ${isActive ? 'text-[#7c83fd]' : 'text-gray-500 hover:text-white'}`
              }
            >
              {item.icon}
            </NavLink>
          ))}
        </aside>

        {/* Overlay backdrop */}
        {overlayOpen && (
          <div
            className="fixed inset-0 z-40"
            onClick={() => setOverlayOpen(false)}
          />
        )}

        {/* Overlay panel */}
        <aside
          className="fixed left-0 top-0 h-screen z-50 bg-[#1a1a2e] border-r border-[#2a2a4a] flex flex-col p-4 gap-2 overflow-y-auto"
          style={{
            width: '176px',
            transform: overlayOpen ? 'translateX(0)' : 'translateX(-100%)',
            transition: 'transform 0.22s cubic-bezier(0.4,0,0.2,1)',
          }}
        >
          <div className="flex items-center justify-between mb-2">
            <button
              onClick={() => { navigate('/scanner', { state: { reset: true } }); setOverlayOpen(false); }}
              className="text-[#7c83fd] font-bold text-base hover:opacity-80 transition-opacity text-left"
            >
              📈 選股工具
            </button>
            <button
              onClick={() => setOverlayOpen(false)}
              className="text-gray-500 hover:text-white text-lg leading-none"
            >
              ✕
            </button>
          </div>
          <StockSearch />
          {NAV_ITEMS.map(item => (
            <NavLink
              key={item.to}
              to={item.to}
              onClick={() => setOverlayOpen(false)}
              className={linkClass}
            >
              <span>{item.icon}</span>
              <span>{item.label}</span>
            </NavLink>
          ))}
          <div className="mt-auto pt-4 border-t border-[#2a2a4a] flex flex-col gap-2">
            <button
              onClick={handleSync}
              disabled={syncing || !isAfterClose()}
              title={isAfterClose() ? '立即抓取今日收盤股價（約 30 秒）' : '13:35 收盤後才可手動抓取'}
              className="w-full bg-[#7c83fd] text-white text-xs py-1.5 rounded-md hover:opacity-90 disabled:opacity-50 disabled:cursor-not-allowed transition-opacity"
            >
              {syncing ? '更新中...' : isAfterClose() ? '🔄 手動刷新股價' : '🔄 13:35 後可刷新'}
            </button>
            <button
              onClick={handleHistorySync}
              disabled={historysyncing}
              className="w-full bg-[#2a2a4a] text-gray-300 text-xs py-1.5 rounded-md hover:bg-[#3a3a6a] disabled:opacity-50 transition-colors"
            >
              {historysyncing ? '補齊中...' : '📊 補齊歷史 K 線'}
            </button>
          </div>
        </aside>
      </>
    );
  }

  // ── 一般模式（非 stock 頁）─── 原有行為 ──
  return (
    <aside className="w-44 h-screen sticky top-0 bg-[#1a1a2e] border-r border-[#2a2a4a] flex flex-col p-4 gap-2 flex-shrink-0 overflow-y-auto">
      <button
        onClick={() => navigate('/scanner', { state: { reset: true } })}
        className="text-[#7c83fd] font-bold text-base mb-4 hover:opacity-80 transition-opacity text-left"
      >
        📈 選股工具
      </button>
      <StockSearch />
      {NAV_ITEMS.map(item => (
        <NavLink key={item.to} to={item.to} className={linkClass}>
          <span>{item.icon}</span>
          <span>{item.label}</span>
        </NavLink>
      ))}
      <div className="mt-auto pt-4 border-t border-[#2a2a4a] flex flex-col gap-2">
        <button
          onClick={handleSync}
          disabled={syncing || !isAfterClose()}
          title={isAfterClose() ? '立即抓取今日收盤股價（約 30 秒）' : '13:35 收盤後才可手動抓取，排程自動更新於 16:00'}
          className="w-full bg-[#7c83fd] text-white text-xs py-1.5 rounded-md hover:opacity-90 disabled:opacity-50 disabled:cursor-not-allowed transition-opacity"
        >
          {syncing ? '更新中...' : isAfterClose() ? '🔄 手動刷新股價' : '🔄 13:35 後可刷新股價'}
        </button>
        <button
          onClick={handleHistorySync}
          disabled={historysyncing}
          title="補齊全市場近 3 個月歷史 K 線，供 MA/KD/RSI 計算，約需 18 分鐘"
          className="w-full bg-[#2a2a4a] text-gray-300 text-xs py-1.5 rounded-md hover:bg-[#3a3a6a] disabled:opacity-50 transition-colors"
        >
          {historysyncing ? '補齊中...' : '📊 補齊歷史 K 線'}
        </button>
      </div>
    </aside>
  );
}
```

- [ ] **Step 2: 確認 TypeScript 編譯無報錯**

```bash
docker compose exec frontend npx tsc --noEmit
```
預期：無錯誤輸出。

- [ ] **Step 3: 瀏覽器確認**

開啟 `http://localhost`（非 stock 頁）→ sidebar 仍為 176px 展開。
開啟任意個股頁（如 `http://localhost/stock/2330`）→ sidebar 收合為 48px，點擊 ☰ 展開 overlay，點擊外部或 ✕ 收合。

- [ ] **Step 4: Commit**

```bash
git add frontend/src/components/Sidebar.tsx
git commit -m "feat: sidebar auto-collapse to 48px on stock detail route with overlay toggle"
```

---

## Task 7：Frontend — `StockDetail.tsx` 三欄重構

**Files:**
- Modify: `frontend/src/pages/StockDetail.tsx`

### 設計說明

桌機版（`hidden md:block` / `hidden md:grid`）完全重構：
1. **K 線圖**：全寬，移除舊的 `max-w` 限制
2. **Anchor Tabs**：sticky，四個分頁控制 `activeSection` state，對應欄位加 `highlight` class 並 scrollIntoView
3. **三欄 grid**：`grid-template-columns: 188px 1fr 208px`
   - 左欄：`TechnicalScoreCard` + `ChipsScoreCard`
   - 中欄：`SupplyChainPanel`（`OneLinerCard` + `SupplyChainMap`）
   - 右欄：`SectorRSCard` + `AnalystRatingsBlock singleRow`
4. **公司資訊 Section**：四卡片橫排
5. 手機版 tab layout 保持原有不動

**Anchor Tab 分頁對應：**
| 分頁 key | scrollIntoView 目標 ref | highlight 對象 |
|----------|------------------------|----------------|
| `industry` | `middleColRef` | 中欄 |
| `quant` | `leftColRef` | 左欄 |
| `ratings` | `rightColRef` | 右欄 |
| `company` | `companySectionRef` | 公司資訊 section |

**highlight class（透過 `activeSection` state）：**
```css
ring-2 ring-[#7c83fd] ring-opacity-60
```

- [ ] **Step 1: 新增 import 與 state**

在 `StockDetail.tsx` 現有 import 區塊後追加：

```typescript
import { useRef } from 'react';
import { SectorRSCard } from '../components/stock-detail/SectorRSCard';
import { useSectorRS } from '../hooks/useSectorRS';
```

在 `StockDetail` function 內現有 state 宣告之後追加：

```typescript
  const [activeSection, setActiveSection] = useState<'industry' | 'quant' | 'ratings' | 'company' | null>(null);
  const leftColRef = useRef<HTMLDivElement>(null);
  const middleColRef = useRef<HTMLDivElement>(null);
  const rightColRef = useRef<HTMLDivElement>(null);
  const companySectionRef = useRef<HTMLDivElement>(null);
  const { data: sectorRSData, loading: sectorRSLoading } = useSectorRS(symbol ?? '');
```

- [ ] **Step 2: 新增 `handleAnchorClick` function**

在 `handleAddWatchlist` function 定義之後加入：

```typescript
  const ANCHOR_REFS = {
    industry: middleColRef,
    quant: leftColRef,
    ratings: rightColRef,
    company: companySectionRef,
  } as const;

  const handleAnchorClick = (key: 'industry' | 'quant' | 'ratings' | 'company') => {
    setActiveSection(key);
    ANCHOR_REFS[key].current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };
```

- [ ] **Step 3: 取代 Desktop Layout**

找到現有桌機版 layout 區塊：

```tsx
      {/* ── Desktop Layout ── */}
      <div className="hidden md:flex gap-4 p-6">
        ...
      </div>
```

用以下內容完整取代（從 `{/* ── Desktop Layout ── */}` 到對應的關閉 `</div>`）：

```tsx
      {/* ── Desktop Layout ── */}
      <div className="hidden md:block">

        {/* K 線圖（全寬） */}
        <div className="px-6 pt-4">
          {chart && <ChartPanel data={chart} />}
        </div>

        {/* Anchor Tabs (sticky) */}
        <div className="sticky top-0 z-40 bg-[#0f0f1e] border-b border-[#2a2a4a] flex gap-1 px-6 py-1.5">
          {([
            { key: 'industry', label: '🗺 產業地圖' },
            { key: 'quant',    label: '📊 量化分析' },
            { key: 'ratings',  label: '📋 外資評等' },
            { key: 'company',  label: '📄 公司資訊' },
          ] as const).map(tab => (
            <button
              key={tab.key}
              onClick={() => handleAnchorClick(tab.key)}
              className={`text-xs px-3 py-1.5 rounded transition-colors ${
                activeSection === tab.key
                  ? 'bg-[#2a2a4a] text-[#7c83fd] font-semibold'
                  : 'text-gray-500 hover:text-gray-300'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {/* 三欄 Grid */}
        <div
          className="grid px-6 py-4 gap-4 items-start"
          style={{ gridTemplateColumns: '188px 1fr 208px' }}
        >
          {/* 左欄：量化評分 */}
          <div
            ref={leftColRef}
            className={`flex flex-col gap-3 transition-all rounded-xl ${
              activeSection === 'quant' ? 'ring-2 ring-[#7c83fd] ring-opacity-60 p-1' : ''
            }`}
          >
            <TechnicalScoreCard data={scores?.technical ?? null} loading={scoresLoading} />
            {scores?.chips !== undefined && (
              <ChipsScoreCard data={scores.chips} loading={scoresLoading} />
            )}
          </div>

          {/* 中欄：產業供應鏈 */}
          <div
            ref={middleColRef}
            className={`min-w-0 transition-all rounded-xl ${
              activeSection === 'industry' ? 'ring-2 ring-[#7c83fd] ring-opacity-60 p-1' : ''
            }`}
          >
            {symbol && <SupplyChainPanel symbol={symbol} stockName={stock?.name} />}
          </div>

          {/* 右欄：族群 RS + 外資評等 */}
          <div
            ref={rightColRef}
            className={`flex flex-col gap-3 transition-all rounded-xl ${
              activeSection === 'ratings' ? 'ring-2 ring-[#7c83fd] ring-opacity-60 p-1' : ''
            }`}
          >
            <SectorRSCard data={sectorRSData} loading={sectorRSLoading} />
            <EvalErrorBoundary>
              <AnalystRatingsBlock symbol={symbol} singleRow />
            </EvalErrorBoundary>
          </div>
        </div>

        {/* 公司資訊 Section */}
        <div
          ref={companySectionRef}
          className={`px-6 pb-6 transition-all rounded-xl ${
            activeSection === 'company' ? 'ring-2 ring-[#7c83fd] ring-opacity-60 mx-6 p-2' : ''
          }`}
        >
          <div className="text-xs font-semibold text-gray-500 mb-3 uppercase tracking-wide">公司資訊</div>
          <div className="grid gap-3" style={{ gridTemplateColumns: 'repeat(4, 1fr)' }}>
            {/* 品質評分 */}
            <div className="bg-[#1a1a2e] rounded-xl p-4">
              <div className="text-xs text-gray-500 mb-1">品質評分</div>
              <div className="text-2xl font-bold text-[#7c83fd]">
                {stock.quality_score != null ? stock.quality_score : '—'}
              </div>
            </div>
            {/* 基本面 */}
            <div className="bg-[#1a1a2e] rounded-xl p-4 space-y-1">
              <div className="text-xs text-gray-500 mb-1">基本面</div>
              <div className="text-xs text-gray-400">EPS(TTM) <span className="text-white">{stock.eps_ttm != null ? stock.eps_ttm : '—'}</span></div>
              <div className="text-xs text-gray-400">本益比 <span className="text-white">{stock.pe != null ? stock.pe.toFixed(1) : '—'}</span></div>
              <div className="text-xs text-gray-400">PB 比 <span className="text-white">{stock.pb != null ? stock.pb.toFixed(2) : '—'}</span></div>
              <div className="text-xs text-gray-400">殖利率 <span className="text-white">{stock.yield_pct != null ? stock.yield_pct.toFixed(2) + '%' : '—'}</span></div>
            </div>
            {/* 財務 */}
            <div className="bg-[#1a1a2e] rounded-xl p-4 space-y-1">
              <div className="text-xs text-gray-500 mb-1">財務</div>
              <div className="text-xs text-gray-400">毛利率 <span className="text-white">{stock.gross_margin != null ? stock.gross_margin.toFixed(1) + '%' : '—'}</span></div>
              <div className="text-xs text-gray-400">YoY營收 <span className="text-white">{stock.revenue_yoy != null ? (stock.revenue_yoy > 0 ? '+' : '') + stock.revenue_yoy.toFixed(1) + '%' : '—'}</span></div>
              <div className="text-xs text-gray-400">營業利益率 <span className="text-white">{stock.op_margin != null ? stock.op_margin.toFixed(1) + '%' : '—'}</span></div>
              <div className="text-xs text-gray-400">淨利率 <span className="text-white">{stock.net_margin != null ? stock.net_margin.toFixed(1) + '%' : '—'}</span></div>
            </div>
            {/* 公司 */}
            <div className="bg-[#1a1a2e] rounded-xl p-4 space-y-1">
              <div className="text-xs text-gray-500 mb-1">公司</div>
              <div className="text-xs text-gray-400">產業 <span className="text-white">{stock.industry ?? '—'}</span></div>
              <div className="text-xs text-gray-400">市場 <span className="text-white">{stock.market ?? '—'}</span></div>
              <div className="text-xs text-gray-400">上市日 <span className="text-white">{stock.listing_date ?? '—'}</span></div>
              <div className="text-xs text-gray-400">實收資本 <span className="text-white">{stock.paid_capital != null ? (stock.paid_capital / 100000000).toFixed(1) + ' 億' : '—'}</span></div>
            </div>
          </div>
        </div>
      </div>
```

> **重要提示**：`stock.quality_score`, `stock.eps_ttm`, `stock.pb`, `stock.yield_pct`, `stock.op_margin`, `stock.net_margin` 等欄位需確認 `StockDetail` type（位於 `frontend/src/types/stock.ts`）是否已存在。若 TypeScript 報 `property does not exist` 錯誤，在 Step 2 時處理。

- [ ] **Step 4: 確認 TypeScript 型別錯誤**

```bash
docker compose exec frontend npx tsc --noEmit 2>&1 | grep "StockDetail.tsx"
```

若出現 `property 'xxx' does not exist on type 'StockDetailType'`，繼續下一步。

- [ ] **Step 5: 修正 `frontend/src/types/stock.ts` 缺少的欄位**

讀取 `frontend/src/types/stock.ts`，確認 `StockDetail` interface 有哪些欄位。

若以下欄位不存在，加入（全部標 `| null`，因為舊資料可能沒有）：

```typescript
  quality_score?: number | null;
  eps_ttm?: number | null;
  pb?: number | null;
  yield_pct?: number | null;
  op_margin?: number | null;
  net_margin?: number | null;
```

加入後再次執行：

```bash
docker compose exec frontend npx tsc --noEmit
```
預期：無錯誤輸出。

- [ ] **Step 6: 瀏覽器驗收**

開啟 `http://localhost/stock/2330`，確認：
1. Sidebar 為 48px，點擊 ☰ 展開 overlay，不擠壓三欄
2. K 線圖全寬顯示
3. 三欄並排：左 188px（技術/籌碼評分）、中自適應（供應鏈）、右 208px（族群RS + 外資評等）
4. 點擊 anchor tabs 高亮對應欄位並滾動
5. 公司資訊 section 四卡片橫排
6. 回到 `/scanner`，sidebar 還原為 176px 展開

- [ ] **Step 7: Commit**

```bash
git add frontend/src/pages/StockDetail.tsx frontend/src/types/stock.ts
git commit -m "feat: StockDetail 2.0 — three-column layout with anchor tabs and full-width chart"
```

---

## 驗收清單（Self-Review）

對照 Spec 逐項確認：

| 驗收項目 | 對應 Task |
|---------|-----------|
| sidebar 進入 stock 頁預設 48px，點 ☰ overlay 展開不擠壓三欄 | Task 6 |
| K 線圖佔滿全寬，MA/KD/RSI/MACD 子圖切換正常 | Task 7 Step 3（chart 移至全寬 div） |
| 三欄同時顯示，左 188px / 右 208px / 中自適應 | Task 7 Step 3（grid-template-columns） |
| 點擊錨定分頁高亮對應卡片並 scrollIntoView | Task 7 Step 1-2（handleAnchorClick + ring） |
| 族群 RS 卡片正確顯示個股相關族群分數與進度條 | Task 1 + Task 3 + Task 4 |
| 外資評等顯示最新一筆，無資料時顯示空狀態 | Task 5（singleRow prop） |
| 供應鏈節點點擊可跳轉個股頁面 | 現有 SupplyChainMap.tsx 功能，不需修改 |
| 其他頁面 sidebar 行為不受影響 | Task 6（isStockPage 判斷） |
