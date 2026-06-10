# 全球觀測頁面 Design Spec

## Goal

在選股工具系統新增「全球觀測」分頁（`/global`），讓使用者在台股盤前/盤後可一眼掌握美股三大指數、費半、NVDA、TSM ADR 溢價、QCOM 現況。

---

## Layout

三列固定卡片 Layout：

### Top Row（3 格）
| 卡片 | Symbol | 顯示內容 |
|------|--------|---------|
| S&P 500 | `^GSPC` | 價格、漲跌幅 % |
| NASDAQ | `^IXIC` | 價格、漲跌幅 % |
| 道瓊 | `^DJI` | 價格、漲跌幅 % |

### Middle Row（4 格）
| 卡片 | Symbol | 顯示內容 |
|------|--------|---------|
| 費城半導體 | `^SOX` | 價格、漲跌幅 % |
| NVDA | `NVDA` | 價格、漲跌幅 % |
| TSM ADR | `TSM` | 價格、漲跌幅 %、ADR 溢價 % |
| 高通 | `QCOM` | 價格、漲跌幅 % |

### Bottom Row
商品觀測骨架 placeholder（灰色虛線框，標註「即將推出」），不接後端資料。

---

## ADR 溢價計算（僅 TSM）

```
adr_premium = ((TSM_price × fx_usdtwd × 5) / TWD_price - 1) × 100
```

- `TSM_price`：TSM ADR 美股報價（yfinance `TSM`）
- `fx_usdtwd`：USD/TWD 匯率（快取值）
- `5`：TSM ADR 比例（1 ADR = 5 台股）
- `TWD_price`：台積電台股收盤價（yfinance `2330.TW`）

---

## 後端架構

### 新增檔案
- `backend/routers/global_market.py`：掛載 `GET /api/global/snapshot`

### Endpoint 回傳結構

```json
{
  "fx_usdtwd": 32.51,
  "fx_updated_at": "2026-06-10T08:00:00",
  "fx_stale": false,
  "snapshot_mode": true,
  "indices": [
    { "symbol": "^GSPC", "name": "S&P 500", "price": 5432.1, "change_pct": 0.82 },
    { "symbol": "^IXIC", "name": "NASDAQ",  "price": 17230.0, "change_pct": 1.1 },
    { "symbol": "^DJI",  "name": "道瓊",    "price": 42100.0, "change_pct": 0.5 }
  ],
  "semis": [
    { "symbol": "^SOX",  "name": "費城半導體", "price": 5100.0,  "change_pct": 1.3, "adr_premium": null },
    { "symbol": "NVDA",  "name": "NVDA",       "price": 134.5,   "change_pct": 2.1, "adr_premium": null },
    { "symbol": "TSM",   "name": "TSM ADR",    "price": 185.0,   "change_pct": 0.9, "adr_premium": 2.3 },
    { "symbol": "QCOM",  "name": "高通",       "price": 163.0,   "change_pct": -0.4,"adr_premium": null }
  ],
  "commodities": []
}
```

### snapshot_mode 判斷邏輯

台灣時間（Asia/Taipei）：
- `05:00–21:30`（含週末）→ `snapshot_mode = True`：後端**不呼叫 yfinance**，直接回傳上次 snapshot 快取
- `21:30–05:00`（美股盤中）→ `snapshot_mode = False`：每次請求呼叫 yfinance 抓最新報價

### FX 匯率快取

```python
_fx_cache = {"rate": None, "date": None}
```

- 排程 08:00 執行 `refresh_fx()`：呼叫 yfinance `USDTWD=X` 更新 cache
- Lazy-fetch：每次 `/snapshot` 請求時，若 `_fx_cache["date"] != today`，自動觸發 `refresh_fx()`
- Fallback：若 lazy-fetch 失敗或回傳 None，沿用 `_fx_cache["rate"]` 舊值，設 `fx_stale: true`，API 仍回傳 HTTP 200

### yfinance 呼叫策略

- 每個 ticker 包在獨立 `try/except` 中
- 任何單一 ticker 失敗，對應欄位回傳 `null`，不影響其他卡片
- snapshot 快取：盤後關閉時（`21:30` 觸發一次抓取）存入 module-level dict `_snapshot_cache`

---

## 前端架構

### 新增檔案
- `frontend/src/pages/GlobalMarket.tsx`：主頁面
- `frontend/src/hooks/useGlobalMarket.ts`：資料 hook（polling + timer 邏輯）

### 修改檔案
- `frontend/src/App.tsx`：加入 `/global` 路由
- `frontend/src/components/Sidebar.tsx`：加 `🌐 全球觀測` NavLink
- `frontend/src/components/BottomNav.tsx`：加 `🌐 全球` tab

### useGlobalMarket hook 行為

```typescript
const POLL_INTERVAL = 300; // 秒

// 每次 fetch 後：
// - 若 data.snapshot_mode === true → clearInterval，不倒數
// - 若 data.snapshot_mode === false → setInterval(300s)，倒數計時
```

- 初次載入立即 fetch
- `snapshot_mode: true` 時：停止 polling，顯示靜態快照
- `snapshot_mode: false` 時（美股開盤）：啟動 5 分鐘輪詢 + 倒數計時

### 右上角狀態列

| 狀態 | 顯示 |
|------|------|
| snapshot_mode | `📸 快照模式・昨收盤` |
| live，倒數中 | `🔄 04:59 後自動刷新` + 可點擊手動刷新 |
| 載入中 | `⟳ 更新中...` |

### Color Token

```typescript
function getChangeColor(pct: number | null): string {
  if (pct === null) return 'text-gray-500';
  return pct >= 0 ? 'text-red-400' : 'text-green-400';
}
```

台股慣例：正數紅、負數綠，全頁一律套用。

### TSM 卡片 ADR 溢價顯示

- 正常：`溢價 +2.3%`（紅色）或 `溢價 -1.1%`（綠色）
- `fx_stale: true`：溢價數字旁加 `⚠️` icon，hover tooltip 顯示「今日即時匯率取得失敗，暫時沿用昨日匯率計算，溢價可能略有偏差」

### 卡片 null 值處理

任何 `price` 或 `change_pct` 為 `null` → 顯示 `--`，卡片不顯示錯誤狀態

---

## APScheduler 排程

`backend/scheduler.py`（現有排程檔案）新增：
- `08:00` 每日執行 `refresh_fx()`
- `21:30` 每日（週一–週五）執行一次 yfinance 抓取，存入 `_snapshot_cache`（為 snapshot_mode 提供昨收資料）

---

## 技術限制說明

- yfinance 報價延遲約 **15 分鐘**，非即時；頁面不標榜即時報價
- 商品列（Bottom Row）為 v1 骨架 placeholder，不接後端，標註「即將推出」
