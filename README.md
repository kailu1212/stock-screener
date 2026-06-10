# 台股選股工具 Stock Screener

台股三步驟選股系統，整合基本面、技術面、籌碼面，協助快速找出具潛力的標的。支援 RWD 手機介面，可透過 Cloudflare Tunnel 從外部裝置存取。

## 功能

- **全市場掃描**：三步驟過濾（基本面品質 → 法人籌碼 → 技術位置），支援快速策略（存股、成長股、營收黑馬、蓄勢待漲）
- **全球市場**：美股指數 / 費城半導體 / 大宗商品即時報價、USD/TWD 匯率、ADR 溢價
- **強勢族群**：RS 相對強度 / 廣度 / 連續買超 / 共識度四維度評分
- **資金流向**：近 5 日 / 近 20 日族群外資、投信買賣超熱圖
- **股息行事曆**：未來 30 日除權息行事曆，顯示現金股利 / 股票股利 / 發放日
- **觀察清單**：加入追蹤、批次刪除、族群標籤
- **個股詳情**：K 線圖（MA5/20/60）、KD、RSI、MACD、公司基本資料
- **手機支援**：RWD 響應式介面，底部導覽列，篩選面板可收合

## 資料來源

| 資料 | 來源 |
|---|---|
| 上市股價 / PE / 籌碼 | TWSE OpenAPI（免費） |
| 上櫃股價 / PE / 籌碼 | TPEx 公開 API（免費） |
| 族群分類 | TWSE ISIN 公開資料（免費） |
| 毛利率歷史 | FinMind API（需 token） |
| 歷史 K 線（MA/KD/RSI） | FinMind API（需 token） |
| 美股指數 / 大宗商品 / 匯率 | Yahoo Finance 直連（免費） |
| 美股行情（備援） | Polygon.io API（需 token，免費方案可用） |
| 股息行事曆 | TWSE 公開資料（免費） |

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
POLYGON_API_KEY=your_polygon_key_here   # 選填，全球市場備援來源
```

> Polygon.io 免費方案每分鐘 5 次，已足夠做備援；不填則只用 Yahoo Finance。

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

股息行事曆的資料在服務首次啟動時自動從 TWSE 抓取，無需手動操作。

## 技術架構

```
外部存取（手機 / 瀏覽器）
    └─ Cloudflare Tunnel（固定域名，HTTPS）
        └─ nginx :80（單一入口）
            ├─ /api/* → backend :8000（FastAPI）
            └─ /*     → frontend :5173（Vite + React）

frontend/          React + TypeScript + TailwindCSS + Vite 8
backend/
  routers/         FastAPI endpoints（screener / stocks / chips / global / calendar / sync）
  data/            TWSE / TPEx / FinMind / Yahoo Finance 資料抓取
  indicators/      技術指標計算（MA、KD、RSI、MACD）
  screener/        三步驟選股 pipeline + 評分系統
nginx/
  nginx.conf       反向代理設定
stock_screener.db  SQLite（單機版）
monitor_sync.sh    收盤後自動同步腳本
```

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

## 開發

```bash
# 後端測試
cd backend && source venv/bin/activate
pytest tests/

# 前端開發模式（直接連後端，不經 nginx）
cd frontend && npm run dev
```

## 注意事項

- `.env` 檔案已加入 `.gitignore`，不會被推上 Git
- FinMind token 請妥善保存於密碼管理器，勿直接寫在程式碼中
- SQLite 僅適合單機使用，多人部署請改用 PostgreSQL
- Cloudflare Tunnel 設定檔（`~/.cloudflared/`）含私鑰，請勿上傳 Git
