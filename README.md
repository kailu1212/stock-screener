# 台股選股工具 Stock Screener

台股三步驟選股系統，整合基本面、技術面、籌碼面，協助快速找出具潛力的標的。

## 功能

- **全市場掃描**：三步驟過濾（基本面品質 → 法人籌碼 → 技術位置）
- **快速策略**：存股、成長股、蓄勢待漲等預設條件一鍵套用
- **強勢族群**：RS 相對強度 / 廣度 / 連續買超 / 共識度四維度評分
- **資金流向**：近 5 日 / 近 20 日族群外資、投信買賣超熱圖
- **觀察清單**：加入追蹤、批次刪除、族群標籤
- **個股詳情**：K 線圖（MA5/20/60）、KD、RSI、MACD、公司基本資料

## 資料來源

| 資料 | 來源 |
|---|---|
| 上市股價 / PE / 籌碼 | TWSE OpenAPI（免費） |
| 上櫃股價 / PE / 籌碼 | TPEx 公開 API（免費） |
| 族群分類 | TWSE ISIN 公開資料（免費） |
| 毛利率歷史 | FinMind API（需 token） |
| 歷史 K 線（MA/KD/RSI） | FinMind API（需 token） |

## 快速開始

### 1. 取得 FinMind Token

前往 [FinMind](https://finmindtrade.com/) 註冊後，至個人頁面取得 API Token（免費方案每小時 600 次）。

### 2. 設定環境變數

```bash
cp .env.example .env
# 編輯 .env，填入你的 FinMind token
```

`.env` 內容：
```
FINMIND_TOKEN=your_token_here
```

### 3. 啟動服務

需要先安裝 [Docker Desktop](https://www.docker.com/products/docker-desktop/)。

```bash
docker compose up -d
```

- 前端：http://localhost:5173
- 後端 API：http://localhost:8000

### 4. 首次資料初始化

服務啟動後，到**資金流向**頁面依序點選：

1. **補齊全市場歷史**（Sidebar）— 抓近 3 個月歷史 K 線，約 18 分鐘
2. **📥 補歷史**（資金流向頁面）— 補籌碼歷史，約 1 分鐘

之後每日收盤後（13:35）系統會自動同步當日資料。

## 技術架構

```
frontend/          React + TypeScript + TailwindCSS + Vite
backend/
  routers/         FastAPI endpoints
  data/            TWSE / TPEx / FinMind 資料抓取
  indicators/      技術指標計算（MA、KD、RSI、MACD）
  screener/        三步驟選股 pipeline + 評分系統
stock_screener.db  SQLite（單機版）
monitor_sync.sh    收盤後自動同步腳本
```

## 自動同步

收盤後自動同步由 `monitor_sync.sh` 負責：

```bash
bash monitor_sync.sh &
```

每日 13:35 TST 觸發：股價 → 籌碼 → PE/殖利率/PB → 族群 → 月營收 → 季報 EPS

## 開發

```bash
# 後端測試
cd backend && source venv/bin/activate
pytest tests/

# 前端開發模式
cd frontend && npm run dev
```

## 注意事項

- `.env` 檔案已加入 `.gitignore`，不會被推上 Git
- FinMind token 請妥善保存於密碼管理器，勿直接寫在程式碼中
- SQLite 僅適合單機使用，多人部署請改用 PostgreSQL
