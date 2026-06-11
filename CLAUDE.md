# 專案開發須知（stock-screener）

## 語言

所有回應一律使用**繁體中文**。

## 資料庫

Schema 文件：@.claude/context/db.md — 動 DB / 寫 SQL / 設計新 table 前必讀。

### DB 位置
- **正式環境**：docker volume `sqlite_data` → 容器內路徑 `/data/stock_screener.db`
- **DATABASE_URL**：`sqlite:////data/stock_screener.db`
- **ORM**：SQLAlchemy 2.x，定義在 `backend/models.py`

### Local 連線（驗證正式資料）

臨時查詢（容器內沒 sqlite3 binary，走 Python）：
```bash
docker compose exec backend python -c "
from sqlalchemy import create_engine, text
e = create_engine('sqlite:////data/stock_screener.db')
with e.connect() as c:
    print(c.execute(text('SELECT COUNT(*) FROM stocks')).scalar())
"
```

複製 snapshot 到 host 用 GUI 開：
```bash
docker compose cp backend:/data/stock_screener.db ./local_snapshot.db
sqlite3 ./local_snapshot.db
```

### 動 DB 規則
- 改 schema **同時更新** `backend/models.py` 與 `.claude/context/db.md`
- 新增 table 遵守既有慣例：時序資料用獨立 table + `UniqueConstraint(symbol, date/period)`；單筆 metadata 才放主檔
- 開發環境 default DB 路徑統一用 `/tmp/stock_screener_dev.db`（避免 cwd 漂移生出鬼檔）；test DB 用 tempfile

---

## 開發環境

### 服務啟動與管理（Docker Compose）

**前置**：先確認 `.env` 檔存在（含 `FINMIND_TOKEN`），參考 `README.md::快速開始`。

```bash
# 首次啟動（背景執行）
docker compose up -d

# 確認三個 container 都 Up
docker compose ps
#   NAME                        STATUS    PORTS
#   stock-screener-backend-1    Up
#   stock-screener-frontend-1   Up
#   stock-screener-nginx-1      Up        0.0.0.0:80->80/tcp
```

| Container | 角色 | 內部 port | Volume |
|---|---|---|---|
| `backend` | FastAPI + uvicorn `--reload` | 8000 | `.:/app`（程式碼）+ `sqlite_data:/data`（DB）|
| `frontend` | Vite dev server（HMR）| 5173 | `./frontend:/app` |
| `nginx` | 反向代理 | **80**（對外）| `nginx/nginx.conf` |

**唯一對外入口是 `http://localhost`（nginx :80）**。直連 `:8000` / `:5173` 從 host 連不到（沒 expose port）。

### 路由規則（重要 — 容易踩雷）

nginx 把 `/api/*` 路由到 backend（並**剝掉 `/api` 前綴**），其他全部丟給 frontend：

```
http://localhost/api/chips/sector-flow   →  backend  GET /chips/sector-flow
http://localhost/api/stocks/2330         →  backend  GET /stocks/2330
http://localhost/                        →  frontend Vite SPA
http://localhost/chips/sector-flow       →  ❌ frontend（會回 SPA HTML 200，不是 JSON）
```

> 用 `curl` 測 API 一定要加 `/api/` 前綴，否則拿到 200 也是 HTML。

### 常用指令

```bash
# 重啟（改完 .py 通常 hot-reload 自動觸發，極少需要手動重啟）
docker compose restart backend

# 看 log（即時 stream）
docker compose logs -f backend
docker compose logs --tail 100 backend

# 進 container 跑指令
docker compose exec backend python -c "..."
docker compose exec backend pytest backend/tests/

# 改 requirements.txt 或 Dockerfile 後才需要
docker compose build backend
docker compose up -d --force-recreate backend

# 停服務
docker compose down                # 保留 sqlite_data volume
docker compose down -v             # ⚠️ 連 DB 也刪，正式環境絕對不要下
```

### Code reload 規則

- Backend `.py` 改完：uvicorn `--reload` 偵測檔案變動自動 restart（log 會看到 `WatchFiles detected changes... Reloading...`），**不用手動操作**
- Frontend `.tsx/.ts/.css` 改完：Vite HMR 即時反映到瀏覽器
- 改 `requirements.txt`、`Dockerfile`、`docker-compose.yml`、`nginx.conf` → 需要 `docker compose build` 或 `restart`

## 反爬蟲 / 外部 API

- Yahoo Finance / 鉅亨網之類有 TLS/JA3 指紋偵測的網站，用 `curl_cffi` 模擬 Chrome → 參考 `backend/routers/global_market.py::_fetch_yahoo_bars`
- TWSE / TPEx OpenAPI 直接用 `requests`
- FinMind 有 600 次/小時上限，要保留 RESERVE=50 額度給其他 jobs
- 鉅亨網 ratediff.aspx（QFII 評等）：curl_cffi chrome120 可繞 TLS/JA3。
  頁面為 ASP.NET WebForms POST，有 `__VIEWSTATE`，支援日期區間與分頁（每頁 30 筆）。
  每日 18:00 做一次 GET（近 7 天 ~30 筆）；啟動時若未做過歷史回填，自動 POST 抓 90 天。
  Parser 在 `backend/data/fetcher_cnyes.py`；詳細 form fields 見 `.claude/context/external-api.md`。
  若連續 N 天 sync_logs 顯示 `status='skipped' error='empty'`，代表鉅亨網改版，
  需檢視 HTML 結構並更新 parser column indices。

## 相關文件
- Schema：@.claude/context/db.md
- 外部 API：@.claude/context/external-api.md
- Specs：`docs/superpowers/specs/`
- Plans：`docs/superpowers/plans/`
