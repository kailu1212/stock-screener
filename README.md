# 台股選股工具 Stock Screener

台股多維度選股系統，整合基本面、技術面、籌碼面、產業供應鏈與外資評等，協助快速找出具潛力的標的。支援 RWD 手機介面，可透過 Cloudflare Tunnel 從外部裝置存取。

## 功能

- **全市場掃描**：三步驟過濾（基本面品質 → 法人籌碼 → 技術位置），支援快速策略（存股、成長股、營收黑馬、蓄勢待漲）
- **全球市場**：美股指數 / 費城半導體 / 大宗商品即時報價、USD/TWD 匯率、ADR 溢價
- **強勢族群**：RS 相對強度 / 廣度 / 連續買超 / 共識度四維度評分
- **資金流向**：近 5 日 / 近 20 日族群外資、投信買賣超熱圖
- **股息行事曆**：未來 30 日除權息行事曆，顯示現金股利 / 股票股利 / 發放日
- **外資評等**：鉅亨網 QFII Factset 評等，含歷史升降評事件、目標價追蹤
- **觀察清單**：加入追蹤、批次刪除、多清單管理
- **個股詳情 2.0**：三欄戰術面板，全寬 K 線（MA/KD/RSI/MACD）+ 錨定分頁 + 產業供應鏈 + 族群 RS + 外資評等
- **AI 摘要資訊（L2）**：競爭優勢 / 投資邏輯 / 風險因素 三欄 LLM 分析，首次開啟個股時 on-demand 觸發背景生成
- **手機支援**：RWD 響應式介面，底部導覽列，篩選面板可收合

## 資料來源

| 資料 | 來源 |
|---|---|
| 上市股價 / PE / 籌碼 | TWSE OpenAPI（免費） |
| 上櫃股價 / PE / 籌碼 | TPEx 公開 API（免費） |
| 族群分類 | TWSE ISIN 公開資料（免費） |
| 毛利率歷史 | FinMind API（需 token） |
| 歷史 K 線（MA/KD/RSI） | FinMind API（需 token） |
| 美股指數 / 半導體 / 大盤 ETF 報價 | Yahoo Finance API（免費，免 token） |
| USD/TWD 匯率 | 台灣銀行牌告匯率（免費） |
| 股息行事曆 | TWSE 公開資料（免費） |
| 外資 Factset 評等 | 鉅亨網（curl_cffi 模擬 Chrome，免費） |
| 產業供應鏈節點（L3） | 季度批次預生成後存入 DB（NVIDIA NIM `qwen/qwen3.5-122b-a10b`） |
| AI 摘要（L2：競爭優勢 / 投資邏輯 / 風險因素） | On-demand 觸發背景生成（NVIDIA NIM） |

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

> 全球市場資料直接走 Yahoo Finance，外資評等走鉅亨網，均無需額外 API key。

### 3. 啟動服務

需要先安裝 [Docker Desktop](https://www.docker.com/products/docker-desktop/)。

```bash
docker compose up -d
```

服務啟動後透過 nginx 單一入口存取：

- 本機：http://localhost
- API：http://localhost/api/...

### 4. 首次資料初始化

服務啟動後，到**資金流向**頁面依序點選：

1. **補齊全市場歷史**（Sidebar）— 抓近 3 個月歷史 K 線，約 18 分鐘
2. **📥 補歷史**（資金流向頁面）— 補籌碼歷史，約 1 分鐘

之後每日收盤後（13:35 TST）系統會自動同步當日資料。

股息行事曆與外資評等在服務首次啟動時自動回填近 90 天資料。

## 技術架構

```
外部存取（手機 / 瀏覽器）
    └─ Cloudflare Tunnel（固定域名，HTTPS）
        └─ nginx :80（單一入口）
            ├─ /api/* → backend :8000（FastAPI）
            └─ /*     → frontend :5173（Vite + React）

frontend/
  src/
    pages/           Scanner / StockDetail / MoneyFlow / SectorStrength /
                     Watchlist / ForeignRatings / GlobalMarket / CalendarPage
    components/
      stock-detail/  TechnicalScoreCard / ChipsScoreCard / SectorRSCard /
                     SupplyChainPanel / SupplyChainMap / OneLinerCard /
                     AISummaryCard / AnalystRatingsBlock / HoldingsList
    hooks/           useStockScores / useSectorRS / useSupplyChain / useGlobalMarket
    api/             client.ts（Axios，統一 API interface）

backend/
  routers/           stocks / chips / screener / analyst_ratings /
                     global_market / calendar / sync / watchlist
  data/              fetcher_twse / fetcher_finmind / fetcher_yfinance /
                     fetcher_cnyes / fetcher_calendar / sync.py
  llm/               facts.py（事實層收集）/ nvidia_nim.py（NIM 呼叫 + prompt）/
                     on_demand.py（背景觸發 + 並發保護）
  indicators/        技術指標計算（MA、KD、RSI、MACD）
  screener/          三步驟選股 pipeline + 評分系統（ADR-001：不得 import L2/L3 欄位）
  models.py          SQLAlchemy ORM（Stock / StockPrice / Chip / Fundamental /
                     StockTag / StockSupplyChain / AnalystRating / ...）

nginx/
  nginx.conf         反向代理設定（/api/* 剝前綴後轉 backend）
stock_screener.db    SQLite（Docker volume：sqlite_data）
monitor_sync.sh      收盤後自動同步腳本
```

## 個股詳情 2.0 佈局

```
┌──────────────────────────────────────────────────────────────┐
│ 48px sidebar（收合）☰ 展開 overlay                           │
├──────────────────────────────────────────────────────────────┤
│ Header：代號 / 名稱 / 價格 / 漲跌幅 / 加入清單              │
├──────────────────────────────────────────────────────────────┤
│ K 線圖（全寬，MA / KD / RSI / MACD 切換）                   │
├──────────────────────────────────────────────────────────────┤
│ Anchor Tabs（sticky）：產業地圖│量化分析│外資評等│公司資訊  │
├─────────────────┬──────────────────────┬─────────────────────┤
│ 左欄 188px      │ 中欄 flex-1          │ 右欄 208px          │
│ 技術面評分      │ 一句話看懂           │ 族群 RS 進度條      │
│ 籌碼面評分      │ 產業供應鏈圖         │ 外資評等（最新筆）  │
├─────────────────┴──────────────────────┴─────────────────────┤
│ 公司資訊（品質評分 / 基本面 / 財務 / 公司資料）4 欄橫排      │
└──────────────────────────────────────────────────────────────┘
```

## AI 摘要資訊（L2）

個股詳情頁「AI 摘要資訊」面板顯示 3 欄 LLM 分析（50–120 字）：競爭優勢、投資邏輯、風險因素，搭配淺天藍（sky-400）邊框與「AI 生成內容，僅供參考」免責聲明。供應鏈節點面板（橘色 orange-300）為 L3，與 AI 摘要並列但視覺區隔。

### 信任分級

| 等級 | 內容 | 信賴度 | 用途 |
|---|---|---|---|
| L1 | 客觀資料（價量、籌碼、財報） | 100% | 評分、排名、篩選 |
| L2 | `competitive_advantage` / `investment_thesis` / `risk_factor` | 70–95% | **僅展示** |
| L3 | `upstream` / `midstream` / `downstream` / `tags` / `one_liner` | 70–95% | **僅展示** |

> **ADR-001**：L2/L3 欄位禁止 import 至 `backend/scoring/`、`backend/screener/` 等模組。詳見 `.claude/context/db.md` 末段。

### On-demand 觸發流程

```
GET /api/stocks/{symbol}/supply-chain
  ├─ DB 已有完整 3 欄 → 直接回傳
  └─ DB 缺欄位 → fire daemon thread → 立即回傳目前狀態
                  └─ on_demand._fill_ai_summary()
                      ├─ in-flight lock（避免並發重複呼叫）
                      ├─ facts.gather_facts(db, symbol)  ← 撈取事實層 input
                      ├─ nvidia_nim.call_nvidia_nim_summary(facts)
                      └─ _upsert_summary()  ← 寫入 3 欄 + 保留 model_version
```

關鍵設計：
- **不阻塞 request**：API 立即回，背景 thread 慢慢生成
- **並發保護**：`threading.Lock` + `_in_flight: set[str]` 防同一 symbol 被多次觸發
- **季度批次同寫**：`scripts/build_supply_chain_data.py` 跑全市場時一併寫入這 3 欄
- **model_version 規則**：手動匯入記 `'manual'`，批次預設跳過；on-demand fill 不覆蓋 `'manual'`

## 外部存取（Cloudflare Tunnel）

讓手機或任何裝置透過固定 HTTPS URL 存取本機服務，無需 VPN 或開放 port：

### 設定步驟

1. 安裝 cloudflared：
   ```bash
   brew install cloudflare/cloudflare/cloudflared
   ```

2. 登入 Cloudflare 並建立 Named Tunnel：
   ```bash
   cloudflared tunnel login
   cloudflared tunnel create stock-screener
   ```

3. 設定 DNS 路由（將你的域名指向 tunnel）：
   ```bash
   cloudflared tunnel route dns stock-screener your-subdomain.yourdomain.com
   ```

4. 建立 tunnel 設定檔 `~/.cloudflared/config.yml`：
   ```yaml
   tunnel: <TUNNEL_ID>
   credentials-file: ~/.cloudflared/<TUNNEL_ID>.json
   ingress:
     - hostname: your-subdomain.yourdomain.com
       service: http://localhost:80
     - service: http_status:404
   ```

5. 安裝為系統服務（開機自動啟動）：
   ```bash
   sudo cloudflared service install
   sudo launchctl start com.cloudflare.cloudflared
   ```

> **費用**：Cloudflare Named Tunnel 完全免費，只需自備域名（Porkbun、Namecheap 等 $1–10/年）。

## 自動同步

收盤後自動同步由 `monitor_sync.sh` 負責：

```bash
bash monitor_sync.sh &
```

每日 13:35 TST 觸發：股價 → 籌碼 → PE/殖利率/PB → 族群 → 月營收 → 季報 EPS
每日 18:00 TST 觸發：外資 Factset 評等（鉅亨網近 7 天）

## 開發

```bash
# 後端測試
docker compose exec backend pytest backend/tests/ -v

# 本機直接跑（需 venv）
cd backend && source venv/bin/activate
pytest tests/

# 前端型別檢查
docker compose exec frontend npx tsc --noEmit
```

### 路由規則（重要）

nginx 把 `/api/*` 路由到 backend 並**剝掉 `/api` 前綴**：

```
http://localhost/api/stocks/2330      →  backend  GET /stocks/2330
http://localhost/api/chips/sector-flow →  backend  GET /chips/sector-flow
http://localhost/                     →  frontend Vite SPA
```

> 用 `curl` 測 API 一定要加 `/api/` 前綴，否則拿到 200 也是 HTML。

## 注意事項

- `.env` 檔案已加入 `.gitignore`，不會被推上 Git
- FinMind token 請妥善保存於密碼管理器，勿直接寫在程式碼中
- SQLite 僅適合單機使用，多人部署請改用 PostgreSQL
- Cloudflare Tunnel 設定檔（`~/.cloudflared/`）含私鑰，請勿上傳 Git
- 鉅亨網使用 curl_cffi 模擬 Chrome TLS 指紋繞過反爬，若連續出現空資料需檢查 HTML 結構
