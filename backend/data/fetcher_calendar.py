import requests
from datetime import date, timedelta

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json",
    "Referer": "https://tw.stock.yahoo.com/calendar/dividend",
}
_PARAMS = {
    "device": "desktop", "ecma": "modern",
    "intl": "tw", "lang": "zh-Hant-TW",
    "region": "TW", "site": "finance",
    "tz": "Asia/Taipei", "ver": "1.4.867",
    "returnMeta": "true",
}


def _safe_float(val):
    try:
        v = float(str(val).replace(",", ""))
        return v if v != 0 else None
    except Exception:
        return None


def _parse_date(iso_str: str | None) -> date | None:
    if not iso_str:
        return None
    try:
        return date.fromisoformat(iso_str[:10])
    except Exception:
        return None


def fetch_yahoo_dividends(start: date, end: date) -> list:
    """Yahoo Finance TW calendar API — 含 payDate，支援翻頁。"""
    start_str = f"{start.isoformat()}T00:00:00+08:00"
    end_str = f"{end.isoformat()}T00:00:00+08:00"

    def _build_url(offset: int) -> str:
        seg = (
            "StockServices.symbolCalendars"
            f";date={requests.utils.quote(start_str)}-{requests.utils.quote(end_str)}"
            f";daysAfter=180;eventType=dividend;includedFields=pagination"
            f";limit=200;offset={offset}"
            f";selectedDate={start.isoformat()};sortBy=date"
        )
        return f"https://tw.stock.yahoo.com/_td-stock/api/resource/{seg}"

    all_items: list = []
    offset = 0
    while True:
        try:
            r = requests.get(_build_url(offset), params=_PARAMS, headers=_HEADERS, timeout=15)
            data = r.json().get("data", {})
        except Exception:
            break

        calendars = data.get("calendars", [])
        for c in calendars:
            detail = c.get("detail", {})
            symbol = c.get("symbol", "").replace(".TWO", "").replace(".TW", "").strip()
            all_items.append({
                "event_date": _parse_date(c.get("date")),
                "event_type": "dividend",
                "symbol": symbol,
                "name": c.get("symbolName", "").strip(),
                "kind": "息",  # Yahoo 只回傳除息/除權息，預設息
                "cash": _safe_float(detail.get("cash")),
                "stock": _safe_float(detail.get("stock")),
                "pay_date": _parse_date(detail.get("payDate")),
            })

        pagination = data.get("pagination", {})
        next_offset = pagination.get("nextOffset")
        if not next_offset or len(calendars) == 0:
            break
        offset = int(next_offset)

    return [item for item in all_items if item["event_date"]]


def fetch_all_exdividend(start: date, end: date) -> list:
    items = fetch_yahoo_dividends(start, end)
    return sorted(items, key=lambda x: x["event_date"])
