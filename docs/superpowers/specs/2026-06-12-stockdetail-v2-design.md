# StockDetail 2.0 Design Spec

**Date:** 2026-06-12
**Status:** Pending Review

---

## 背景與目標

現有 StockDetail 頁面為單欄垂直堆疊，資訊密度低、空間利用率差。
StockDetail 2.0 目標：以三欄戰術面板格局重新排版，讓用戶一眼看到技術面、產業位置、外資態度三個維度，同時保留原有全功能 K 線圖。

---

## 整體佈局

```
┌──────────────────────────────────────────────────────────────┐
│ 48px sidebar (icon-only, 點擊 ☰ 展開 overlay)               │
├──────────────────────────────────────────────────────────────┤
│ Header: 代號 / 名稱 / 價格 / 漲跌幅 / 加入清單               │
├──────────────────────────────────────────────────────────────┤
│ K 線圖（全寬，保留原有 MA / KD / RSI / MACD 切換功能）       │
├──────────────────────────────────────────────────────────────┤
│ 錨定分頁（sticky）：產業地圖 | 量化分析 | 外資評等 | 公司資訊│
├─────────────────┬──────────────────────┬─────────────────────┤
│ 左欄 188px      │ 中欄 flex-1          │ 右欄 208px          │
│ 量化評分        │ 產業供應鏈           │ 族群 RS + 外資評等  │
├─────────────────┴──────────────────────┴─────────────────────┤
│ 公司資訊（4 卡片橫排）                                       │
└──────────────────────────────────────────────────────────────┘
```

---

## Sidebar

### 行為
- 預設：**48px icon-only**（固定寬度，sticky，不佔主內容空間）
- 點擊左上角 `☰` icon → 展開成 **176px overlay**（absolute position，浮在主內容上方，不擠壓三欄寬度）
- 展開後顯示 icon + 文字標籤橫排
- 點擊 `✕` 或點擊主內容區任意處 → 收合回 48px
- 展開動畫：`width` transition 0.22s cubic-bezier

### React 實作
- 現有 `Sidebar.tsx` 新增 `collapsed` prop（從父元件或 route 傳入）
- StockDetail 頁面進入時強制 `collapsed=true`
- sidebar toggle 狀態用 `useState` 管理於 `StockDetail.tsx`（或 context）
- 不影響其他頁面的 sidebar 展開/收合狀態

---

## Header

不變，保留現有欄位：
- 返回按鈕 `←`
- 股票代號（monospace，紫色）
- 公司名稱
- 產業標籤
- 加入觀察清單按鈕
- Yahoo Finance 外連按鈕
- 價格 / 漲跌幅 / 漲跌點數

---

## K 線圖區塊（全寬）

- 移除原本的 `max-w` 限制，改為 `w-full`
- 高度維持現有設定（不縮小）
- 原有所有功能保留：MA/KD/RSI/MACD 子圖切換、時間區間選擇、crosshair hover
- 元件：現有 `StockChart.tsx`（或同等名稱），直接搬入新佈局

---

## 錨定分頁（Anchor Tabs）

- Sticky，黏在 K 線圖下方（`position: sticky; top: 0; z-index: 40`）
- 四個分頁：`🗺 產業地圖` | `📊 量化分析` | `📋 外資評等` | `📄 公司資訊`
- **行為：高亮模式（非內容切換）**
  - 點擊分頁 → 對應欄位/卡片加上 `highlight` 樣式（border + box-shadow）
  - 同時 `scrollIntoView` 到對應卡片
  - 三欄內容始終同時顯示，不隱藏任何欄位

### 分頁對應目標
| 分頁 | 高亮目標 |
|------|---------|
| 產業地圖 | 中欄整欄 + 供應鏈卡片 |
| 量化分析 | 左欄整欄 + 技術面卡片 + 籌碼面卡片 |
| 外資評等 | 右欄整欄 + 外資評等卡片 |
| 公司資訊 | 公司資訊 section |

---

## 三欄主體

### Grid 規格
```css
grid-template-columns: 188px 1fr 208px;
```
三欄各自獨立垂直捲動（`overflow-y: auto`）。

---

### 左欄：量化評分（188px）

**卡片 1：技術面評分**
- 元件：現有 `TechnicalScoreCard.tsx`
- 資料：`GET /stocks/{symbol}/scores` → `technical_score`、`kd_cross`、`rsi`、`ma20_trend`、`ma60_trend`、`reasons[]`
- 顯示：綜合分數（色階：≥70 綠、40-69 黃、<40 紅）+ KV 指標列 + 評分理由文字

**卡片 2：籌碼面評分**
- 元件：現有 `ChipsScoreCard.tsx`
- 資料：`GET /stocks/{symbol}/scores` → `chips_score`、`foreign_5d`、`trust_5d`、`margin_change`、`reasons[]`
- 顯示：同上格式

---

### 中欄：產業供應鏈（flex-1）

**卡片 1：一句話看懂**
- 元件：現有 `OneLinerCard.tsx`
- 資料：`GET /stocks/{symbol}/supply-chain` → `one_liner`、`tags[]`
- 標籤可點擊 → 跳轉 Scanner 篩選同概念股

**卡片 2：產業上下游連動**
- 元件：現有 `SupplyChainMap.tsx`（已重構為流向圖）
- 資料：同上 → `upstream[]`、`midstream[]`、`downstream[]`
- 節點可點擊 → 跳轉對應個股頁面
- ETF 時改顯示 `HoldingsList`

---

### 右欄：族群 RS + 外資評等（208px）

**卡片 1：族群強弱 RS**（需新增）
- 元件：新增 `SectorRSCard.tsx`
- 資料：`GET /stocks/{symbol}/sector-rs`（**需新增 endpoint**）
- 回傳格式：
  ```json
  {
    "sectors": [
      { "name": "AI 伺服器", "rs_score": 88 },
      { "name": "AI PC",    "rs_score": 82 },
      { "name": "IC 設計",  "rs_score": 71 }
    ]
  }
  ```
- 顯示：各族群名稱 + 進度條 + 數值（≥75 綠、50-74 黃、<50 紅）
- 資料來源：利用現有 `/chips/sector-strength` 邏輯，依個股 tags 篩選相關族群

**卡片 2：外資 Factset 評等**
- 元件：現有 `AnalystRatingsBlock.tsx`（調整為單筆顯示）
- 資料：`GET /analyst-ratings/symbol/{symbol}` → 取最新一筆（by `rating_date` DESC）
- 顯示欄位：日期、來源、評等動作（升評/降評/初評）、前次目標價、最新目標價
- 無資料時顯示空狀態提示

---

## 公司資訊 Section（三欄下方）

四卡片橫排 grid（`repeat(4, 1fr)`）：

| 卡片 | 欄位 |
|------|------|
| 品質評分 | 綜合評分數值（quality_score） |
| 基本面 | EPS(TTM)、本益比、PB 比、殖利率 |
| 財務 | 毛利率、YoY 營收、營業利益率、淨利率 |
| 公司 | 產業、市場(TWSE/OTC)、上市日、實收資本 |

資料來源：`GET /stocks/{symbol}` → `Fundamental` + `Stock` 欄位（已存在）。

---

## 後端變更

### 新增：`GET /stocks/{symbol}/sector-rs`

**目的：** 給定個股，回傳其所屬相關族群的 RS 分數清單。

**邏輯：**
1. 從 `StockTag` table 取得該股票的所有 tags
2. 對每個 tag，查詢 `/chips/sector-strength` 已有的 RS 排名資料
3. 回傳對應族群的 `{ name, rs_score }` 清單（最多 5 筆，依 rs_score 排序）

**Router：** 新增於 `backend/routers/stocks.py` 或獨立 `backend/routers/sector_rs.py`

**Response schema（新增至 `api/client.ts`）：**
```typescript
interface SectorRS {
  name: string;
  rs_score: number;
}
interface StockSectorRSResponse {
  symbol: string;
  sectors: SectorRS[];
}
```

---

## 前端變更

### 修改現有檔案

| 檔案 | 修改內容 |
|------|---------|
| `frontend/src/pages/StockDetail.tsx` | 全面重構佈局：三欄 grid、全寬 chart、anchor tabs、sidebar collapsed prop |
| `frontend/src/components/Sidebar.tsx` | 新增 `collapsed` prop + overlay 展開邏輯 |
| `frontend/src/components/stock-detail/AnalystRatingsBlock.tsx` | 調整為單筆顯示模式 |

### 新增檔案

| 檔案 | 說明 |
|------|------|
| `frontend/src/components/stock-detail/SectorRSCard.tsx` | 族群 RS 進度條卡片 |
| `frontend/src/hooks/useSectorRS.ts` | fetch `/stocks/{symbol}/sector-rs` |

---

## 不在本次範圍內

- 其他頁面的佈局變更（Screener、Scanner 等）
- 公司資訊的 quality_score 計算邏輯（目前顯示現有欄位即可）
- 歷史評等時間軸
- 手機版 RWD 適配

---

## 驗收標準

1. StockDetail 頁面進入後 sidebar 預設為 48px，點擊 ☰ 後展開不擠壓三欄內容
2. K 線圖佔滿全寬，原有子圖切換功能正常
3. 三欄同時顯示，左欄 188px、右欄 208px、中欄自適應
4. 點擊錨定分頁高亮對應卡片並 scrollIntoView
5. 族群 RS 卡片正確顯示個股相關族群的分數與進度條
6. 外資評等顯示最新一筆 Factset 資料，無資料時顯示空狀態
7. 供應鏈節點點擊可正確跳轉個股頁面
8. 其他頁面 sidebar 行為不受影響
