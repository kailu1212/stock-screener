from datetime import datetime, timezone, timedelta, date
from fastapi import APIRouter
import logging
import yfinance as yf

_logger = logging.getLogger(__name__)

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
    except Exception as e:
        _logger.warning("_fetch_fx_rate failed: %s", e)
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
    except Exception as e:
        _logger.debug("_fetch_ticker_data(%s) failed: %s", symbol, e)
        return None, None


def _build_live_data(snapshot_mode: bool = False) -> dict:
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
        "snapshot_mode": snapshot_mode,
        "indices": indices,
        "semis": semis,
        "commodities": [],
    }


def capture_snapshot() -> None:
    """排程 21:30 呼叫：抓取收盤資料存入 _snapshot_cache。"""
    global _snapshot_cache
    data = _build_live_data(snapshot_mode=True)
    _snapshot_cache = data


def get_snapshot() -> dict:
    """Endpoint 邏輯入口（可被 test mock）。"""
    global _snapshot_cache
    if _is_snapshot_mode():
        if _snapshot_cache is not None:
            return _snapshot_cache
        # 首次啟動尚無 cache：即時抓一次並存起來
        data = _build_live_data(snapshot_mode=True)
        _snapshot_cache = data
        return data
    # 美股盤中：即時抓取
    return _build_live_data()


@router.get("/snapshot")
def global_snapshot():
    return get_snapshot()
