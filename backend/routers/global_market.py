from datetime import datetime, timezone, timedelta, date
from fastapi import APIRouter
import logging
import random
import threading
import time
import requests
import urllib3
from bs4 import BeautifulSoup
from curl_cffi import requests as curl_requests

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

_logger = logging.getLogger(__name__)
router = APIRouter(prefix="/global", tags=["global"])

TZ_TAIPEI = timezone(timedelta(hours=8))
YAHOO_CHART_BASE = "https://query1.finance.yahoo.com/v8/finance/chart"
BOT_FX_URL = "https://rate.bot.com.tw/xrt?Lang=zh-TW"

# Yahoo Finance 直接提供真實指數，無需 ETF 代理
INDEX_DEFS = [
    ("^GSPC", "S&P 500"),
    ("^IXIC", "NASDAQ"),
    ("^DJI",  "道瓊"),
]
SEMI_DEFS = [
    ("^SOX", "費城半導體", False),
    ("NVDA", "NVDA",       False),
    ("TSM",  "TSM ADR",    True),
    ("QCOM", "高通",       False),
]

_SYMBOLS_ORDERED: list[str] = [s for s, *_ in INDEX_DEFS + SEMI_DEFS]

# Yahoo Finance 用 TLS/JA3 指紋偵測 python 客戶端 → 必須用 curl_cffi 模擬瀏覽器握手。
# 另搭配隨機 jitter（不是固定間隔）+ 429 退避 20-40s。
_JITTER_RANGE = (0.5, 1.5)
_RATE_LIMIT_BACKOFF = (20.0, 40.0)
_MAX_RETRIES = 2

# ── FX cache ──────────────────────────────────────────────────────────
_fx_cache: dict = {"rate": None, "date": None}

# ── Live cache（盤中：5 分鐘 TTL）────────────────────────────────────
_live_cache: dict = {"data": None, "ts": 0.0}
_live_cache_refreshing = False
LIVE_CACHE_TTL = 300  # seconds

# ── Snapshot cache（盤後：手動更新，重啟後首次請求自動重建）──────────
_snapshot_cache: dict | None = None
_snapshot_taken_at: float = 0.0          # epoch seconds of last successful capture
SNAPSHOT_MAX_AGE = 20 * 3600             # 20h：超過此值視為過期，stale-while-revalidate
_snapshot_refreshing = False


def _is_snapshot_mode(now: datetime | None = None) -> bool:
    """台灣時間 05:00–21:30 為快照模式（美股休盤期）。"""
    if now is None:
        now = datetime.now(TZ_TAIPEI)
    taipei_now = now.astimezone(TZ_TAIPEI)
    h, m = taipei_now.hour, taipei_now.minute
    after_five = h >= 5
    before_open = h < 21 or (h == 21 and m < 30)
    return after_five and before_open


def _fetch_yahoo_bars(symbol: str, days: int = 14) -> list[dict]:
    """用 curl_cffi 模擬 Chrome TLS 指紋抓 Yahoo Finance 日線。
    回傳格式：最新日在前，每筆含 'c' (close)。隨機 jitter + 429 退避重試。"""
    url = f"{YAHOO_CHART_BASE}/{symbol}?interval=1d&range={days}d"
    for attempt in range(_MAX_RETRIES + 1):
        time.sleep(random.uniform(*_JITTER_RANGE))
        try:
            r = curl_requests.get(url, impersonate="chrome120", timeout=15)
            if r.status_code == 429:
                backoff = random.uniform(*_RATE_LIMIT_BACKOFF)
                _logger.warning("yahoo 429 for %s, sleeping %.1fs", symbol, backoff)
                time.sleep(backoff)
                continue
            r.raise_for_status()
            payload = r.json()
            result = (payload.get("chart") or {}).get("result") or []
            if not result:
                _logger.warning("_fetch_yahoo_bars(%s) empty result (attempt %d)", symbol, attempt + 1)
                continue
            node = result[0]
            timestamps = node.get("timestamp") or []
            quote = ((node.get("indicators") or {}).get("quote") or [{}])[0]
            closes = quote.get("close") or []
            bars: list[dict] = []
            for ts, c in zip(timestamps, closes):
                if c is None:
                    continue
                bars.append({"t": ts * 1000, "c": float(c)})
            bars.reverse()  # Yahoo 回傳由舊→新，反轉成新→舊對齊 get_bar(idx=0)
            return bars
        except Exception as e:
            _logger.warning("_fetch_yahoo_bars(%s) failed: %s", symbol, e)
            return []
    _logger.warning("_fetch_yahoo_bars(%s) exhausted retries", symbol)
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
    """循序呼叫 Yahoo Finance 組裝完整 snapshot dict（jitter 由 _fetch_yahoo_bars 內部處理）。"""
    fx, fx_stale = _get_fx()

    symbol_bars: dict[str, list[dict]] = {}
    for sym in _SYMBOLS_ORDERED:
        symbol_bars[sym] = _fetch_yahoo_bars(sym, days=14)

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
    global _snapshot_cache, _snapshot_taken_at
    data = _build_live_data(snapshot_mode=True)
    if data["indices"] and any(c["price"] is not None for c in data["indices"]):
        _snapshot_cache = data
        _snapshot_taken_at = time.time()
    else:
        _logger.warning("capture_snapshot got no valid prices, keeping stale cache")


def _refresh_snapshot_in_background() -> None:
    """stale-while-revalidate：背景重建過期的 snapshot cache。"""
    global _snapshot_cache, _snapshot_taken_at, _snapshot_refreshing
    try:
        data = _build_live_data(snapshot_mode=True)
        if data["indices"] and any(c["price"] is not None for c in data["indices"]):
            _snapshot_cache = data
            _snapshot_taken_at = time.time()
            _logger.info("snapshot cache refreshed in background")
        else:
            _logger.warning("background snapshot refresh got no valid prices")
    except Exception as e:
        _logger.error("background snapshot refresh failed: %s", e)
    finally:
        _snapshot_refreshing = False


def get_snapshot() -> dict:
    """Endpoint 邏輯入口（可被 test mock）。"""
    global _snapshot_cache, _snapshot_taken_at, _snapshot_refreshing
    global _live_cache, _live_cache_refreshing

    if _is_snapshot_mode():
        now = time.time()
        cache_stale = _snapshot_cache is None or (now - _snapshot_taken_at) > SNAPSHOT_MAX_AGE

        if _snapshot_cache is None:
            # 冷啟動：同步建立一次
            data = _build_live_data(snapshot_mode=True)
            if data["indices"] and any(c["price"] is not None for c in data["indices"]):
                _snapshot_cache = data
                _snapshot_taken_at = now
            return _snapshot_cache or _empty_snapshot(snapshot_mode=True)

        if cache_stale and not _snapshot_refreshing:
            # stale-while-revalidate：先回舊資料，背景重建
            _snapshot_refreshing = True
            threading.Thread(target=_refresh_snapshot_in_background, daemon=True).start()
            _logger.info("snapshot cache stale (%.1fh), triggered background refresh", (now - _snapshot_taken_at) / 3600)

        return _snapshot_cache

    # ── 盤中模式：stale-while-revalidate ──────────────────────────────
    now = time.time()
    cache_data = _live_cache["data"]
    cache_age  = now - _live_cache["ts"]

    if cache_data is not None and cache_age < LIVE_CACHE_TTL:
        return cache_data

    if not _live_cache_refreshing:
        _live_cache_refreshing = True
        threading.Thread(target=_refresh_live_in_background, daemon=True).start()
        _logger.info("triggered background live cache refresh")

    return cache_data if cache_data is not None else _empty_snapshot()


@router.get("/snapshot")
def global_snapshot():
    return get_snapshot()
