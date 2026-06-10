# 全球觀測 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 新增「全球觀測」分頁（`/global`），顯示美股三大指數、費半、NVDA、TSM ADR 溢價、QCOM，支援快照模式（台灣時間 05:00–21:30 靜態昨收）與美股盤中 5 分鐘自動輪詢。

**Architecture:** 後端新增 `GET /api/global/snapshot` endpoint，以 module-level cache 儲存 FX 匯率與盤後快照；snapshot_mode 判斷決定是否呼叫 yfinance。前端以 `useGlobalMarket` hook 管理 polling + 倒數計時，snapshot_mode 時自動停止計時器。

**Tech Stack:** FastAPI、yfinance、APScheduler（後端）；React、TypeScript、Tailwind CSS、axios（前端）

---

## File Map

**Create:**
- `backend/routers/global_market.py` — `/api/global/snapshot` endpoint + FX cache + snapshot cache
- `backend/tests/test_global_market.py` — endpoint 測試
- `frontend/src/hooks/useGlobalMarket.ts` — polling/timer hook
- `frontend/src/pages/GlobalMarket.tsx` — 主頁面元件

**Modify:**
- `backend/main.py` — 注冊 global_market router
- `backend/scheduler.py` — 新增 08:00 FX refresh + 21:30 snapshot capture 排程
- `frontend/src/api/client.ts` — 新增 `globalApi` + `GlobalSnapshot` type
- `frontend/src/App.tsx` — 新增 `/global` 路由
- `frontend/src/components/Sidebar.tsx` — 新增 🌐 全球觀測 NavLink
- `frontend/src/components/BottomNav.tsx` — 新增 🌐 全球 tab

---

## Task 1: Backend — global_market router

**Files:**
- Create: `backend/routers/global_market.py`

- [ ] **Step 1: Write the failing test**

建立 `backend/tests/test_global_market.py`：

```python
# backend/tests/test_global_market.py
import pytest
from unittest.mock import patch

def test_snapshot_endpoint_returns_structure(client):
    """endpoint 回傳正確的頂層欄位結構。"""
    mock_data = {
        "fx_usdtwd": 32.5, "fx_updated_at": "2026-06-10T08:00:00",
        "fx_stale": False, "snapshot_mode": True,
        "indices": [
            {"symbol": "^GSPC", "name": "S&P 500", "price": 5000.0, "change_pct": 0.5},
            {"symbol": "^IXIC", "name": "NASDAQ",  "price": 17000.0,"change_pct": 0.8},
            {"symbol": "^DJI",  "name": "道瓊",    "price": 42000.0, "change_pct": 0.3},
        ],
        "semis": [
            {"symbol": "^SOX",  "name": "費城半導體", "price": 5100.0, "change_pct": 1.0, "adr_premium": None},
            {"symbol": "NVDA",  "name": "NVDA",       "price": 130.0,  "change_pct": 2.0, "adr_premium": None},
            {"symbol": "TSM",   "name": "TSM ADR",    "price": 180.0,  "change_pct": 0.9, "adr_premium": 2.1},
            {"symbol": "QCOM",  "name": "高通",       "price": 160.0,  "change_pct": -0.3,"adr_premium": None},
        ],
        "commodities": [],
    }
    with patch("backend.routers.global_market.get_snapshot", return_value=mock_data):
        response = client.get("/global/snapshot")
    assert response.status_code == 200
    body = response.json()
    assert "fx_usdtwd" in body
    assert "fx_stale" in body
    assert "snapshot_mode" in body
    assert len(body["indices"]) == 3
    assert len(body["semis"]) == 4
    assert body["semis"][2]["symbol"] == "TSM"
    assert body["semis"][2]["adr_premium"] is not None


def test_snapshot_mode_detection():
    """台灣時間 05:00–21:30 應為 snapshot_mode=True。"""
    from backend.routers.global_market import _is_snapshot_mode
    from datetime import datetime, timezone, timedelta

    TZ_TAIPEI = timezone(timedelta(hours=8))
    # 08:00 台灣時間 → snapshot
    t_morning = datetime(2026, 6, 10, 8, 0, tzinfo=TZ_TAIPEI)
    assert _is_snapshot_mode(t_morning) is True

    # 22:00 台灣時間 → live
    t_night = datetime(2026, 6, 10, 22, 0, tzinfo=TZ_TAIPEI)
    assert _is_snapshot_mode(t_night) is False

    # 02:00 台灣時間（跨日美股盤中）→ live
    t_early = datetime(2026, 6, 11, 2, 0, tzinfo=TZ_TAIPEI)
    assert _is_snapshot_mode(t_early) is False

    # 04:30 台灣時間（美股即將收盤）→ live
    t_closing = datetime(2026, 6, 11, 4, 30, tzinfo=TZ_TAIPEI)
    assert _is_snapshot_mode(t_closing) is False


def test_fx_stale_flag_on_failure(client):
    """yfinance FX 失敗時，API 仍回 200 且 fx_stale=True。"""
    import backend.routers.global_market as gm
    original_rate = gm._fx_cache["rate"]
    original_date = gm._fx_cache["date"]
    # 預設 cache 有舊值
    gm._fx_cache["rate"] = 31.5
    gm._fx_cache["date"] = "2026-01-01"

    with patch("backend.routers.global_market._fetch_fx_rate", return_value=None):
        with patch("backend.routers.global_market._fetch_ticker_data", return_value=(None, None)):
            response = client.get("/global/snapshot")
    assert response.status_code == 200
    body = response.json()
    assert body["fx_stale"] is True
    assert body["fx_usdtwd"] == 31.5  # 沿用舊值

    # 還原
    gm._fx_cache["rate"] = original_rate
    gm._fx_cache["date"] = original_date
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd /Users/lyon/Documents/vscode/stock-screener
python -m pytest backend/tests/test_global_market.py -v 2>&1 | head -30
```

Expected: `ImportError` 或 `ModuleNotFoundError`（`global_market` 尚未建立）

- [ ] **Step 3: Implement global_market.py**

建立 `backend/routers/global_market.py`：

```python
from datetime import datetime, timezone, timedelta, date
from fastapi import APIRouter
import yfinance as yf

router = APIRouter(prefix="/global", tags=["global"])

TZ_TAIPEI = timezone(timedelta(hours=8))

# ── FX cache ──────────────────────────────────────────────────────────
_fx_cache: dict = {"rate": None, "date": None}

# ── Snapshot cache（盤後快照，snapshot_mode 期間回傳此值）────────────
_snapshot_cache: dict | None = None


def _is_snapshot_mode(now: datetime | None = None) -> bool:
    """台灣時間 05:00–21:30 為快照模式（美股休盤期）。"""
    if now is None:
        now = datetime.now(TZ_TAIPEI)
    taipei_now = now.astimezone(TZ_TAIPEI)
    h, m = taipei_now.hour, taipei_now.minute
    # 05:00 <= time < 21:30
    after_five = h >= 5
    before_open = h < 21 or (h == 21 and m < 30)
    return after_five and before_open


def _fetch_fx_rate() -> float | None:
    """從 yfinance 取得 USDTWD 匯率，失敗回傳 None。"""
    try:
        ticker = yf.Ticker("USDTWD=X")
        info = ticker.fast_info
        rate = getattr(info, "last_price", None)
        if rate and rate > 20:  # 合理性檢查
            return float(rate)
    except Exception:
        pass
    return None


def refresh_fx() -> None:
    """排程呼叫：更新 FX cache。失敗時保留舊值。"""
    rate = _fetch_fx_rate()
    if rate is not None:
        _fx_cache["rate"] = rate
        _fx_cache["date"] = str(date.today())


def _get_fx() -> tuple[float | None, bool]:
    """
    回傳 (rate, is_stale)。
    若 cache 是今天的就直接用；否則 lazy-fetch；失敗用舊值並標記 stale。
    """
    today = str(date.today())
    if _fx_cache["date"] == today and _fx_cache["rate"] is not None:
        return _fx_cache["rate"], False
    # lazy-fetch
    rate = _fetch_fx_rate()
    if rate is not None:
        _fx_cache["rate"] = rate
        _fx_cache["date"] = today
        return rate, False
    # fallback
    if _fx_cache["rate"] is not None:
        return _fx_cache["rate"], True
    return None, True


def _fetch_ticker_data(symbol: str) -> tuple[float | None, float | None]:
    """
    回傳 (price, change_pct)。任何錯誤回傳 (None, None)。
    """
    try:
        ticker = yf.Ticker(symbol)
        info = ticker.fast_info
        price = getattr(info, "last_price", None)
        prev = getattr(info, "previous_close", None)
        if price is None or prev is None or prev == 0:
            return None, None
        change_pct = round((float(price) - float(prev)) / float(prev) * 100, 2)
        return round(float(price), 2), change_pct
    except Exception:
        return None, None


def _build_live_data() -> dict:
    """呼叫 yfinance 組裝完整 snapshot dict。"""
    fx, fx_stale = _get_fx()

    index_defs = [
        ("^GSPC", "S&P 500"),
        ("^IXIC", "NASDAQ"),
        ("^DJI",  "道瓊"),
    ]
    semi_defs = [
        ("^SOX",  "費城半導體", False),
        ("NVDA",  "NVDA",       False),
        ("TSM",   "TSM ADR",    True),
        ("QCOM",  "高通",       False),
    ]

    indices = []
    for symbol, name in index_defs:
        price, change_pct = _fetch_ticker_data(symbol)
        indices.append({"symbol": symbol, "name": name, "price": price, "change_pct": change_pct})

    # TSM ADR premium 需要 2330.TW
    tsm_twd_price, _ = _fetch_ticker_data("2330.TW")

    semis = []
    for symbol, name, is_tsm in semi_defs:
        price, change_pct = _fetch_ticker_data(symbol)
        adr_premium = None
        if is_tsm and price is not None and fx is not None and tsm_twd_price is not None:
            adr_premium = round((price * fx * 5 / tsm_twd_price - 1) * 100, 2)
        semis.append({
            "symbol": symbol, "name": name,
            "price": price, "change_pct": change_pct,
            "adr_premium": adr_premium,
        })

    return {
        "fx_usdtwd": round(fx, 4) if fx else None,
        "fx_updated_at": _fx_cache.get("date"),
        "fx_stale": fx_stale,
        "snapshot_mode": False,
        "indices": indices,
        "semis": semis,
        "commodities": [],
    }


def capture_snapshot() -> None:
    """排程 21:30 呼叫：抓取收盤資料存入 _snapshot_cache。"""
    global _snapshot_cache
    data = _build_live_data()
    data["snapshot_mode"] = True  # 後續讀取時標記為快照
    _snapshot_cache = data


def get_snapshot() -> dict:
    """Endpoint 邏輯入口（可被 test mock）。"""
    global _snapshot_cache
    if _is_snapshot_mode():
        if _snapshot_cache is not None:
            return _snapshot_cache
        # 首次啟動尚無 cache：即時抓一次並存起來
        data = _build_live_data()
        data["snapshot_mode"] = True
        _snapshot_cache = data
        return data
    # 美股盤中：即時抓取
    return _build_live_data()


@router.get("/snapshot")
def global_snapshot():
    return get_snapshot()
```

- [ ] **Step 4: Run tests**

```bash
cd /Users/lyon/Documents/vscode/stock-screener
python -m pytest backend/tests/test_global_market.py -v
```

Expected:
```
test_snapshot_endpoint_returns_structure PASSED
test_snapshot_mode_detection PASSED
test_fx_stale_flag_on_failure PASSED
```

- [ ] **Step 5: Commit**

```bash
git add backend/routers/global_market.py backend/tests/test_global_market.py
git commit -m "feat: add global_market router with snapshot/live mode and FX cache"
```

---

## Task 2: Register router + scheduler jobs

**Files:**
- Modify: `backend/main.py`
- Modify: `backend/scheduler.py`

- [ ] **Step 1: Register router in main.py**

在 `backend/main.py` 的 import 區塊加入：

```python
from backend.routers import global_market as global_market_router
```

在 `app.include_router(calendar_router.router)` 那行後加：

```python
app.include_router(global_market_router.router)
```

- [ ] **Step 2: Verify router is reachable**

```bash
cd /Users/lyon/Documents/vscode/stock-screener
python -c "from backend.main import app; routes = [r.path for r in app.routes]; print('/global/snapshot' in routes or any('/global' in r for r in routes))"
```

Expected: `True`

- [ ] **Step 3: Add scheduler jobs**

在 `backend/scheduler.py` 的 import 區塊加入：

```python
from backend.routers.global_market import refresh_fx, capture_snapshot
```

在 `start_scheduler()` 函式內，`_scheduler.start()` 那行**之前**加入：

```python
    # 每日 08:00 更新 USD/TWD 匯率 cache
    _scheduler.add_job(
        refresh_fx,
        CronTrigger(hour=8, minute=0),
        id="fx_refresh",
        misfire_grace_time=3600,
        coalesce=True,
    )
    # 每個交易日 21:30 抓美股收盤快照（美股即將開盤前最後一筆收盤價）
    _scheduler.add_job(
        capture_snapshot,
        CronTrigger(hour=21, minute=30, day_of_week="mon-fri"),
        id="global_snapshot_capture",
        misfire_grace_time=1800,
        coalesce=True,
    )
```

- [ ] **Step 4: Verify scheduler starts without error**

```bash
cd /Users/lyon/Documents/vscode/stock-screener
python -c "
import os; os.environ['TESTING']='1'
from backend.scheduler import start_scheduler, stop_scheduler
start_scheduler()
from backend.scheduler import _scheduler
jobs = [j.id for j in _scheduler.get_jobs()]
print('fx_refresh' in jobs, 'global_snapshot_capture' in jobs)
stop_scheduler()
"
```

Expected: `True True`

- [ ] **Step 5: Commit**

```bash
git add backend/main.py backend/scheduler.py
git commit -m "feat: register global_market router and add FX/snapshot scheduler jobs"
```

---

## Task 3: Frontend types + API client

**Files:**
- Modify: `frontend/src/api/client.ts`

- [ ] **Step 1: Add GlobalSnapshot types and globalApi to client.ts**

在 `frontend/src/api/client.ts` 檔案底部加入：

```typescript
export interface MarketCard {
  symbol: string;
  name: string;
  price: number | null;
  change_pct: number | null;
  adr_premium?: number | null;
}

export interface GlobalSnapshot {
  fx_usdtwd: number | null;
  fx_updated_at: string | null;
  fx_stale: boolean;
  snapshot_mode: boolean;
  indices: MarketCard[];
  semis: MarketCard[];
  commodities: MarketCard[];
}

export const globalApi = {
  snapshot: () => api.get<GlobalSnapshot>('/global/snapshot').then(r => r.data),
};
```

- [ ] **Step 2: Verify TypeScript compiles**

```bash
cd /Users/lyon/Documents/vscode/stock-screener/frontend
npx tsc --noEmit 2>&1 | head -20
```

Expected: 無 error 輸出（或只有與本次修改無關的既有警告）

- [ ] **Step 3: Commit**

```bash
git add frontend/src/api/client.ts
git commit -m "feat: add GlobalSnapshot types and globalApi client"
```

---

## Task 4: useGlobalMarket hook

**Files:**
- Create: `frontend/src/hooks/useGlobalMarket.ts`

- [ ] **Step 1: Create the hook**

建立 `frontend/src/hooks/useGlobalMarket.ts`：

```typescript
import { useState, useEffect, useRef, useCallback } from 'react';
import { globalApi, GlobalSnapshot } from '../api/client';

const POLL_SECONDS = 300;

export function useGlobalMarket() {
  const [data, setData] = useState<GlobalSnapshot | null>(null);
  const [loading, setLoading] = useState(true);
  const [countdown, setCountdown] = useState(POLL_SECONDS);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const countdownRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const clearTimers = () => {
    if (intervalRef.current) { clearInterval(intervalRef.current); intervalRef.current = null; }
    if (countdownRef.current) { clearInterval(countdownRef.current); countdownRef.current = null; }
  };

  const startPolling = () => {
    clearTimers();
    setCountdown(POLL_SECONDS);
    // 倒數計時（每秒 -1）
    countdownRef.current = setInterval(() => {
      setCountdown(prev => (prev > 0 ? prev - 1 : 0));
    }, 1000);
    // 5 分鐘後 fetch
    intervalRef.current = setInterval(() => {
      fetchData();
    }, POLL_SECONDS * 1000);
  };

  const fetchData = useCallback(async () => {
    setLoading(true);
    try {
      const result = await globalApi.snapshot();
      setData(result);
      if (result.snapshot_mode) {
        // 快照模式：停止輪詢
        clearTimers();
      } else {
        // 美股盤中：重啟 5 分鐘計時
        startPolling();
      }
    } catch {
      // 保留舊資料，不清空
    } finally {
      setLoading(false);
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    fetchData();
    return () => clearTimers();
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return { data, loading, countdown, refresh: fetchData };
}
```

- [ ] **Step 2: Verify TypeScript compiles**

```bash
cd /Users/lyon/Documents/vscode/stock-screener/frontend
npx tsc --noEmit 2>&1 | head -20
```

Expected: 無新增 error

- [ ] **Step 3: Commit**

```bash
git add frontend/src/hooks/useGlobalMarket.ts
git commit -m "feat: add useGlobalMarket hook with polling and countdown timer"
```

---

## Task 5: GlobalMarket page

**Files:**
- Create: `frontend/src/pages/GlobalMarket.tsx`

- [ ] **Step 1: Create GlobalMarket.tsx**

建立 `frontend/src/pages/GlobalMarket.tsx`：

```tsx
import { useGlobalMarket } from '../hooks/useGlobalMarket';
import type { MarketCard } from '../api/client';

function getChangeColor(pct: number | null): string {
  if (pct === null) return 'text-gray-500';
  return pct >= 0 ? 'text-red-400' : 'text-green-400';
}

function fmt(n: number | null, decimals = 2): string {
  if (n === null) return '--';
  return n.toLocaleString('en-US', { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
}

function fmtPct(n: number | null): string {
  if (n === null) return '--';
  return `${n >= 0 ? '+' : ''}${n.toFixed(2)}%`;
}

interface CardProps {
  card: MarketCard;
  fxStale?: boolean;
}

function MarketCardItem({ card, fxStale = false }: CardProps) {
  return (
    <div className="bg-[#1e1e36] border border-[#2a2a4a] rounded-xl p-4 flex flex-col gap-1">
      <div className="text-xs text-gray-400">{card.name}</div>
      <div className="text-lg font-bold text-white">
        {card.price !== null ? fmt(card.price) : '--'}
      </div>
      <div className={`text-sm font-medium ${getChangeColor(card.change_pct)}`}>
        {fmtPct(card.change_pct)}
      </div>
      {card.adr_premium !== undefined && (
        <div className="flex items-center gap-1 mt-1">
          <span className="text-xs text-gray-400">ADR 溢價</span>
          <span className={`text-xs font-semibold ${getChangeColor(card.adr_premium ?? null)}`}>
            {card.adr_premium !== null ? fmtPct(card.adr_premium) : '--'}
          </span>
          {fxStale && card.adr_premium !== null && (
            <span
              className="text-yellow-400 cursor-help text-xs"
              title="今日即時匯率取得失敗，暫時沿用昨日匯率計算，溢價可能略有偏差"
            >
              ⚠️
            </span>
          )}
        </div>
      )}
    </div>
  );
}

function SkeletonCard() {
  return (
    <div className="bg-[#1e1e36] border border-dashed border-[#2a2a4a] rounded-xl p-4 flex flex-col gap-2 items-center justify-center opacity-50">
      <div className="text-xs text-gray-500">即將推出</div>
    </div>
  );
}

export function GlobalMarket() {
  const { data, loading, countdown, refresh } = useGlobalMarket();

  const fmtCountdown = (s: number) => {
    const m = Math.floor(s / 60).toString().padStart(2, '0');
    const sec = (s % 60).toString().padStart(2, '0');
    return `${m}:${sec}`;
  };

  return (
    <div className="p-4 md:p-6 max-w-5xl mx-auto">
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-xl font-bold text-white">🌐 全球觀測</h1>
        <div className="flex items-center gap-2 text-sm">
          {loading ? (
            <span className="text-gray-400">⟳ 更新中...</span>
          ) : data?.snapshot_mode ? (
            <span className="text-blue-400 text-xs">📸 快照模式・昨收盤</span>
          ) : (
            <button
              onClick={refresh}
              className="flex items-center gap-1 text-gray-400 hover:text-white transition-colors"
            >
              <span>🔄</span>
              <span className="text-xs">{fmtCountdown(countdown)} 後自動刷新</span>
            </button>
          )}
        </div>
      </div>

      {/* Top Row: 三大指數 */}
      <div className="mb-3">
        <div className="text-xs text-gray-500 mb-2 uppercase tracking-wide">美股三大指數</div>
        <div className="grid grid-cols-3 gap-3">
          {data
            ? data.indices.map(c => (
                <MarketCardItem key={c.symbol} card={c} />
              ))
            : [0, 1, 2].map(i => <SkeletonCard key={i} />)
          }
        </div>
      </div>

      {/* Middle Row: 半導體 4 格 */}
      <div className="mb-3">
        <div className="text-xs text-gray-500 mb-2 uppercase tracking-wide">半導體觀測</div>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {data
            ? data.semis.map(c => (
                <MarketCardItem
                  key={c.symbol}
                  card={c}
                  fxStale={data.fx_stale}
                />
              ))
            : [0, 1, 2, 3].map(i => <SkeletonCard key={i} />)
          }
        </div>
      </div>

      {/* Bottom Row: 商品 placeholder */}
      <div>
        <div className="text-xs text-gray-500 mb-2 uppercase tracking-wide">商品觀測</div>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {[0, 1, 2, 3].map(i => <SkeletonCard key={i} />)}
        </div>
      </div>
    </div>
  );
}
```

- [ ] **Step 2: Verify TypeScript compiles**

```bash
cd /Users/lyon/Documents/vscode/stock-screener/frontend
npx tsc --noEmit 2>&1 | head -20
```

Expected: 無新增 error

- [ ] **Step 3: Commit**

```bash
git add frontend/src/pages/GlobalMarket.tsx
git commit -m "feat: add GlobalMarket page with 3-row card layout and ADR premium display"
```

---

## Task 6: Routing + navigation

**Files:**
- Modify: `frontend/src/App.tsx`
- Modify: `frontend/src/components/Sidebar.tsx`
- Modify: `frontend/src/components/BottomNav.tsx`

- [ ] **Step 1: Add route in App.tsx**

在 `frontend/src/App.tsx` 的 import 區塊加入：

```typescript
import { GlobalMarket } from './pages/GlobalMarket';
```

在 `<Route path="/calendar" element={<CalendarPage />} />` 後加入：

```tsx
<Route path="/global" element={<GlobalMarket />} />
```

- [ ] **Step 2: Add nav link in Sidebar.tsx**

在 `frontend/src/components/Sidebar.tsx`，找到這行：

```tsx
<NavLink to="/calendar" className={linkClass}>📅 台股行事歷</NavLink>
```

在它**後面**加入：

```tsx
<NavLink to="/global" className={linkClass}>🌐 全球觀測</NavLink>
```

- [ ] **Step 3: Add bottom nav tab in BottomNav.tsx**

在 `frontend/src/components/BottomNav.tsx`，找到 `tabs` 陣列，將 `{ to: '/calendar', icon: '📅', label: '行事歷' }` 替換為：

```typescript
const tabs = [
  { to: '/scanner',  icon: '🔍', label: '掃描' },
  { to: '/flow',     icon: '💰', label: '資金' },
  { to: '/sectors',  icon: '🔥', label: '族群' },
  { to: '/watchlist',icon: '⭐', label: '觀察' },
  { to: '/global',   icon: '🌐', label: '全球' },
];
```

（行事歷從 BottomNav 移除，仍保留在 Sidebar；行動裝置 5 個 tab 剛好填滿）

- [ ] **Step 4: Verify TypeScript compiles**

```bash
cd /Users/lyon/Documents/vscode/stock-screener/frontend
npx tsc --noEmit 2>&1 | head -20
```

Expected: 無新增 error

- [ ] **Step 5: Smoke test in browser**

```bash
cd /Users/lyon/Documents/vscode/stock-screener
# 確認後端啟動中，前端開發伺服器啟動中
# 開啟 http://localhost:5173/global
# 確認：
# 1. 左側 Sidebar 顯示「🌐 全球觀測」
# 2. 行動裝置底部 Nav 顯示「🌐 全球」
# 3. 頁面顯示三列卡片（或 skeleton）
# 4. 台灣白天時間顯示「📸 快照模式・昨收盤」
# 5. 美股開盤時間顯示倒數計時（可手動點擊刷新）
```

- [ ] **Step 6: Commit**

```bash
git add frontend/src/App.tsx frontend/src/components/Sidebar.tsx frontend/src/components/BottomNav.tsx
git commit -m "feat: add /global route and navigation links for GlobalMarket page"
```

---

## Self-Review

**Spec coverage check:**
- [x] Top row 3 cards (S&P 500, NASDAQ, 道瓊) → Task 1 `_build_live_data` + Task 5 top row
- [x] Middle row 4 cards (SOX, NVDA, TSM ADR, QCOM) → Task 1 semi_defs + Task 5 middle row
- [x] Bottom row placeholder → Task 5 SkeletonCard × 4
- [x] ADR premium formula ((TSM × FX × 5) / TWD - 1) × 100 → Task 1 `_build_live_data`
- [x] snapshot_mode 05:00–21:30 → Task 1 `_is_snapshot_mode`
- [x] FX daily cache + lazy-fetch → Task 1 `_get_fx` + `refresh_fx`
- [x] FX stale fallback + fx_stale flag → Task 1 `_get_fx`
- [x] fx_stale ⚠️ tooltip on TSM card → Task 5 `MarketCardItem`
- [x] snapshot_mode → clearInterval → Task 4 `useGlobalMarket`
- [x] Live mode → 5 min polling + countdown → Task 4 `useGlobalMarket`
- [x] 手動刷新按鈕 → Task 5 button onClick
- [x] getChangeColor (台股慣例 紅漲綠跌) → Task 5 `getChangeColor`
- [x] null → '--' → Task 5 `fmt`/`fmtPct`
- [x] 08:00 FX refresh scheduler → Task 2
- [x] 21:30 snapshot capture scheduler → Task 2
- [x] Sidebar + BottomNav nav → Task 6
- [x] /global route → Task 6

**Type consistency:** `MarketCard` 在 Task 3 定義，Task 4/5 使用相同型別 ✓
**No placeholders:** 全部步驟含完整程式碼 ✓
