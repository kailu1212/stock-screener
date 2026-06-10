from datetime import datetime, timezone, timedelta, date
from fastapi import APIRouter
import logging
import os
import threading
import time
import requests
import urllib3
from bs4 import BeautifulSoup

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

_logger = logging.getLogger(__name__)
router = APIRouter(prefix="/global", tags=["global"])

TZ_TAIPEI = timezone(timedelta(hours=8))
POLYGON_KEY = os.getenv("POLYGON_API_KEY", "")
POLYGON_BASE = "https://api.polygon.io/v2/aggs"
BOT_FX_URL = "https://rate.bot.com.tw/xrt?Lang=zh-TW"

# 指數用 ETF 代理（Polygon 免費方案不支援 index tickers）
INDEX_DEFS = [
    ("SPY",  "S&P 500"),
    ("QQQ",  "NASDAQ"),
    ("DIA",  "道瓊"),
]
SEMI_DEFS = [
    ("SOXX", "費城半導體", False),
    ("NVDA", "NVDA",       False),
    ("TSM",  "TSM ADR",    True),
    ("QCOM", "高通",       False),
]

# 有序 list，確保每次迭代順序固定（避免 set 隨機順序造成不同 symbol 被 rate-limit 截斷）
_SYMBOLS_ORDERED: list[str] = [s for s, *_ in INDEX_DEFS + SEMI_DEFS]

# Polygon 免費方案 5 calls/min（rolling window）
# 13s 間隔可確保任意 60s 視窗內不超過 5 次（60/13 ≈ 4.6）
_POLYGON_INTERVAL = 13.0

# ── FX cache ──────────────────────────────────────────────────────────
_fx_cache: dict = {"rate": None, "date": None}

# ── Live cache（盤中：5 分鐘 TTL）────────────────────────────────────
_live_cache: dict = {"data": None, "ts": 0.0}
_live_cache_refreshing = False
LIVE_CACHE_TTL = 300  # seconds

# ── Snapshot cache（盤後：手動更新，重啟後首次請求自動重建）──────────
_snapshot_cache: dict | None = None


def _is_snapshot_mode(now: datetime | None = None) -> bool:
    """台灣時間 05:00–21:30 為快照模式（美股休盤期）。"""
    if now is None:
        now = datetime.now(TZ_TAIPEI)
    taipei_now = now.astimezone(TZ_TAIPEI)
    h, m = taipei_now.hour, taipei_now.minute
    after_five = h >= 5
    before_open = h < 21 or (h == 21 and m < 30)
    return after_five and before_open


def _last_weekdays(n: int) -> list[str]:
    """回傳最近 n 個工作日日期（不含今天），格式 YYYY-MM-DD。"""
    result = []
    d = date.today() - timedelta(days=1)
    while len(result) < n:
        if d.weekday() < 5:
            result.append(str(d))
        d -= timedelta(days=1)
    return result


def _fetch_symbol_bars(symbol: str, from_date: str, to_date: str, limit: int = 10) -> list[dict]:
    """抓取單一 symbol 的日線 bars，最新日在前，最多 limit 筆。"""
    try:
        url = (
            f"{POLYGON_BASE}/ticker/{symbol}/range/1/day/{from_date}/{to_date}"
            f"?adjusted=true&sort=desc&limit={limit}&apiKey={POLYGON_KEY}"
        )
        r = requests.get(url, verify=False, timeout=15)
        r.raise_for_status()
        return r.json().get("results", [])
    except Exception as e:
        _logger.warning("_fetch_symbol_bars(%s) failed: %s", symbol, e)
        return []


def _fetch_fx_rate() -> float | None:
    """爬取台灣銀行牌告匯率，取 USD 即期買入+賣出均值。"""
    try:
        headers = {"User-Agent": "Mozilla/5.0"}
        r = requests.get(BOT_FX_URL, headers=headers, verify=False, timeout=10)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        for row in soup.select("table tbody tr"):
            currency_td = row.select_one("td.currency")
            if not currency_td:
                continue
            if "USD" not in currency_td.get_text():
                continue
            buy_td  = row.select_one("td[data-table='本行即期買入']")
            sell_td = row.select_one("td[data-table='本行即期賣出']")
            if buy_td and sell_td:
                buy  = float(buy_td.get_text(strip=True))
                sell = float(sell_td.get_text(strip=True))
                return round((buy + sell) / 2, 4)
        return None
    except Exception as e:
        _logger.warning("_fetch_fx_rate failed: %s", e)
        return None


def refresh_fx() -> None:
    """排程 08:00 呼叫：更新 FX cache。失敗時保留舊值。"""
    rate = _fetch_fx_rate()
    if rate is not None:
        _fx_cache["rate"] = rate
        _fx_cache["date"] = str(date.today())


def _get_fx() -> tuple[float | None, bool]:
    """回傳 (rate, is_stale)。cache 是今天就直接用；否則 lazy-fetch；失敗用舊值。"""
    today = str(date.today())
    if _fx_cache["date"] == today and _fx_cache["rate"] is not None:
        return _fx_cache["rate"], False
    rate = _fetch_fx_rate()
    if rate is not None:
        _fx_cache["rate"] = rate
        _fx_cache["date"] = today
        return rate, False
    if _fx_cache["rate"] is not None:
        return _fx_cache["rate"], True
    return None, True


def _get_tsm_twd_prices(n: int = 6) -> list[float]:
    """從本地 DB 取台積電(2330)最近 n 日收盤價，最新在前。"""
    try:
        from backend.database import engine
        from sqlalchemy import text as sa_text
        with engine.connect() as conn:
            rows = conn.execute(
                sa_text("SELECT close FROM stock_prices WHERE symbol='2330' ORDER BY date DESC LIMIT :n"),
                {"n": n}
            ).fetchall()
        return [float(r[0]) for r in rows]
    except Exception as e:
        _logger.warning("_get_tsm_twd_prices failed: %s", e)
        return []


def _build_live_data(snapshot_mode: bool = False) -> dict:
    """呼叫 Polygon.io 組裝完整 snapshot dict。
    每次 fetch 間隔 _POLYGON_INTERVAL 秒，確保不超過免費方案 5 calls/min 限制。
    """
    fx, fx_stale = _get_fx()

    # 日期範圍：往前 14 個日曆天，足以涵蓋 6 個交易日（含假日緩衝）
    to_date   = str(date.today() - timedelta(days=1))
    from_date = str(date.today() - timedelta(days=14))

    symbol_bars: dict[str, list[dict]] = {}
    for i, sym in enumerate(_SYMBOLS_ORDERED):
        if i > 0:
            time.sleep(_POLYGON_INTERVAL)
        symbol_bars[sym] = _fetch_symbol_bars(sym, from_date, to_date, limit=6)
        _logger.info("fetched %s (%d/%d)", sym, i + 1, len(_SYMBOLS_ORDERED))

    def get_bar(sym: str, idx: int) -> dict:
        bars = symbol_bars.get(sym, [])
        return bars[idx] if idx < len(bars) else {}

    def make_card(symbol: str, name: str) -> dict:
        bar      = get_bar(symbol, 0)   # 最新日
        prev_bar = get_bar(symbol, 1)   # 前一日
        old_bar  = get_bar(symbol, 5)   # 5 個交易日前
        price = round(float(bar["c"]), 2) if bar else None
        change_pct = None
        if bar and prev_bar and prev_bar.get("c", 0) > 0:
            change_pct = round((bar["c"] - prev_bar["c"]) / prev_bar["c"] * 100, 2)
        change_5d = None
        if bar and old_bar and old_bar.get("c", 0) > 0:
            change_5d = round((bar["c"] - old_bar["c"]) / old_bar["c"] * 100, 2)
        return {"symbol": symbol, "name": name, "price": price, "change_pct": change_pct, "change_5d": change_5d}

    indices = [make_card(sym, name) for sym, name in INDEX_DEFS]

    tsm_twd_prices = _get_tsm_twd_prices(6)
    tsm_twd = tsm_twd_prices[0] if tsm_twd_prices else None

    # TSM ADR 5MA：5 天 ADR 溢價均值
    adr_premium_5ma: float | None = None
    if fx and tsm_twd_prices:
        tsm_bars = symbol_bars.get("TSM", [])
        premiums = []
        for i in range(min(5, len(tsm_bars))):
            twd = tsm_twd_prices[i] if i < len(tsm_twd_prices) else None
            if tsm_bars[i] and twd and twd > 0:
                premiums.append((tsm_bars[i]["c"] * fx / (twd * 5) - 1) * 100)
        if premiums:
            adr_premium_5ma = round(sum(premiums) / len(premiums), 2)

    semis = []
    for symbol, name, is_tsm in SEMI_DEFS:
        card = make_card(symbol, name)
        adr_premium = None
        if is_tsm and card["price"] and fx and tsm_twd:
            adr_premium = round((card["price"] * fx / (tsm_twd * 5) - 1) * 100, 2)
        card["adr_premium"] = adr_premium
        semis.append(card)

    return {
        "fx_usdtwd": round(fx, 4) if fx else None,
        "fx_updated_at": _fx_cache.get("date"),
        "fx_stale": fx_stale,
        "snapshot_mode": snapshot_mode,
        "indices": indices,
        "semis": semis,
        "adr_premium_5ma": adr_premium_5ma,
        "commodities": [],
    }


def _empty_snapshot(snapshot_mode: bool = False) -> dict:
    """Cache 尚未就緒時回傳的空結構（讓前端顯示 loading 骨架）。"""
    return {
        "fx_usdtwd": None,
        "fx_updated_at": None,
        "fx_stale": True,
        "snapshot_mode": snapshot_mode,
        "indices": [],
        "semis": [],
        "adr_premium_5ma": None,
        "commodities": [],
    }


def _refresh_live_in_background() -> None:
    """背景執行緒：重建 live cache，不阻塞 HTTP 請求。"""
    global _live_cache, _live_cache_refreshing
    try:
        data = _build_live_data()
        if data["indices"] and any(c["price"] is not None for c in data["indices"]):
            _live_cache["data"] = data
            _live_cache["ts"] = time.time()
            _logger.info("live cache refreshed successfully")
        else:
            _logger.warning("live cache refresh got no valid index prices, keeping stale cache")
    except Exception as e:
        _logger.error("live cache background refresh failed: %s", e)
    finally:
        _live_cache_refreshing = False


def capture_snapshot() -> None:
    """排程 21:30 呼叫：抓取收盤資料存入 _snapshot_cache。"""
    global _snapshot_cache
    _snapshot_cache = _build_live_data(snapshot_mode=True)


def get_snapshot() -> dict:
    """Endpoint 邏輯入口（可被 test mock）。"""
    global _snapshot_cache, _live_cache, _live_cache_refreshing

    if _is_snapshot_mode():
        if _snapshot_cache is not None:
            return _snapshot_cache
        # 快照 cache 冷啟動：同步建立一次（僅發生在重啟後首次盤後請求）
        data = _build_live_data(snapshot_mode=True)
        _snapshot_cache = data
        return data

    # ── 盤中模式：stale-while-revalidate ──────────────────────────────
    now = time.time()
    cache_data = _live_cache["data"]
    cache_age  = now - _live_cache["ts"]

    if cache_data is not None and cache_age < LIVE_CACHE_TTL:
        # 快取新鮮，直接回傳
        return cache_data

    # 快取過期或為空：觸發背景更新（若尚未在更新中）
    if not _live_cache_refreshing:
        _live_cache_refreshing = True
        threading.Thread(target=_refresh_live_in_background, daemon=True).start()
        _logger.info("triggered background live cache refresh")

    # 有舊快取就先吐舊的；完全冷啟動就回傳空結構讓前端顯示 loading
    return cache_data if cache_data is not None else _empty_snapshot()


@router.get("/snapshot")
def global_snapshot():
    return get_snapshot()
