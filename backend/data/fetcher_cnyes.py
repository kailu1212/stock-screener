# backend/data/fetcher_cnyes.py
"""鉅亨網 QFII（Factset 聚合）外資評等變動抓取。

來源頁：https://www.cnyes.com/twstock/board/ratediff.aspx
特性：ASP.NET WebForms POST、有 __VIEWSTATE、支援日期區間查詢、有分頁（每頁 30 筆）。
反爬蟲：curl_cffi impersonate="chrome120" 可繞 TLS/JA3。

每日同步：fetch_analyst_ratings()     — 簡單 GET，取最新一頁（~30 筆）
歷史回填：fetch_analyst_ratings_range() — POST + 日期區間 + 多頁翻頁
"""
from __future__ import annotations

import logging
import random
import time
from datetime import date, datetime
from typing import Optional

from bs4 import BeautifulSoup
from curl_cffi import requests as cffi_requests

logger = logging.getLogger(__name__)

RATEDIFF_URL = "https://www.cnyes.com/twstock/board/ratediff.aspx"
MAX_RETRIES = 3
MAX_PAGES = 20  # safety cap，90 天約 12 頁


def _parse_target(raw: Optional[str]) -> Optional[float]:
    """'1,745' → 1745.0；空字串 / '-' / '—' / None → None。"""
    if raw is None:
        return None
    s = str(raw).strip()
    if s in ("", "-", "—", "–"):
        return None
    s = s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def _parse_date(raw: str) -> Optional[date]:
    """'20260611' → date(2026,6,11)；解析失敗回 None。"""
    s = (raw or "").strip()
    for fmt in ("%Y%m%d", "%Y/%m/%d", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _parse_symbol(raw: str) -> Optional[str]:
    """'6274-台燿' → '6274'；'6446-' → '6446'；空 → None。"""
    s = (raw or "").strip()
    if not s:
        return None
    sym = s.split("-", 1)[0].strip()
    return sym or None


def _find_rating_table(soup: BeautifulSoup):
    """找含評等資料的 table：第一筆 data row 第一格是日期（純數字 8 碼）。"""
    for t in soup.find_all("table"):
        rows = t.find_all("tr")
        if len(rows) < 2:
            continue
        for tr in rows[1:]:
            cells = [td.get_text(strip=True) for td in tr.find_all("td")]
            if not cells:
                continue
            if len(cells[0]) == 8 and cells[0].isdigit():
                return t
            break
    return None


def parse_ratediff_html(html: str) -> list[dict]:
    """解析鉅亨網 ratediff 頁 HTML → list of normalized dict。

    Table structure (9 columns, verified from real fixture):
        [0] 評等日期  YYYYMMDD
        [1] 公司代碼  e.g. '6274-台燿' → split to '6274'
        [2] 券商      always 'Factset'
        [3] 原評等    old_rating (may be empty)
        [4] 升/降     action (升/降/重申/初評 or empty)
        [5] 新評等    new_rating (may be empty)
        [6] 舊目標價  old_target (number with commas, may be empty)
        [7] 新目標價  new_target
        [8] 現價      NOT stored (computed from stock_prices at query time)
    """
    if not html or not html.strip():
        return []
    try:
        soup = BeautifulSoup(html, "html.parser")
    except Exception:
        logger.warning("BeautifulSoup parse exception", exc_info=True)
        return []

    table = _find_rating_table(soup)
    if table is None:
        logger.warning("rating table not found in HTML")
        return []

    out: list[dict] = []
    for tr in table.find_all("tr")[1:]:  # skip header row
        cells = [td.get_text(strip=True) for td in tr.find_all("td")]
        if len(cells) < 8:
            continue
        d = _parse_date(cells[0])
        sym = _parse_symbol(cells[1])
        if d is None or sym is None:
            continue
        out.append({
            "rating_date": d,
            "symbol": sym,
            "analyst_source": "Factset",
            "old_rating": cells[3] or None,
            "action": cells[4] or None,
            "new_rating": cells[5] or None,
            "old_target": _parse_target(cells[6]),
            "new_target": _parse_target(cells[7]),
        })
    return out


def _extract_viewstate(html: str) -> tuple[str, str]:
    """Extract __VIEWSTATE and __VIEWSTATEGENERATOR from HTML."""
    soup = BeautifulSoup(html, "html.parser")
    vs_input = soup.find("input", {"id": "__VIEWSTATE"})
    vsg_input = soup.find("input", {"id": "__VIEWSTATEGENERATOR"})
    vs = vs_input["value"] if vs_input else ""
    vsg = vsg_input["value"] if vsg_input else ""
    return vs, vsg


def _has_next_page(html: str) -> bool:
    """Return True if '下一頁' submit button is present in HTML."""
    soup = BeautifulSoup(html, "html.parser")
    btn = soup.find("input", {"name": "ctl00$ContentPlaceHolder1$PageHelpSc1$Button3"})
    return btn is not None


def fetch_analyst_ratings_range(start_date: date, end_date: date) -> list[dict]:
    """抓指定日期區間的評等資料，自動翻頁。

    流程：
      1. GET 首頁取 __VIEWSTATE
      2. POST 帶日期區間 + 查詢按鈕，取第 1 頁
      3. 若有下一頁，帶 __VIEWSTATE（從當頁重新擷取）+ 下一頁按鈕翻頁
      4. 最多 MAX_PAGES 頁，重複的 (date, symbol, source) 去重

    每頁間加 1–2 秒 jitter，避免觸發反爬蟲。
    """
    time.sleep(random.uniform(1.0, 3.0))

    session = cffi_requests.Session()
    all_rows: list[dict] = []
    seen: set[tuple] = set()

    # Step 1: initial GET to obtain viewstate
    vs, vsg = "", ""
    for attempt in range(MAX_RETRIES):
        try:
            resp = session.get(RATEDIFF_URL, impersonate="chrome120", timeout=30)
            if resp.status_code == 429:
                backoff = random.uniform(60.0, 120.0)
                logger.warning("rate limited (429) on initial GET, backing off %.1fs", backoff)
                time.sleep(backoff)
                continue
            resp.raise_for_status()
            vs, vsg = _extract_viewstate(resp.text)
            break
        except Exception as e:
            logger.warning("initial GET attempt %d failed: %s", attempt + 1, e)
            if attempt < MAX_RETRIES - 1:
                time.sleep(random.uniform(5.0, 10.0))
    else:
        logger.error("fetch_analyst_ratings_range: initial GET exhausted retries")
        return []

    # Step 2+: POST pages
    form: dict = {
        "__VIEWSTATE": vs,
        "__VIEWSTATEGENERATOR": vsg,
        "__EVENTTARGET": "",
        "__EVENTARGUMENT": "",
        "ctl00$ContentPlaceHolder1$tbDT01": start_date.strftime("%Y/%m/%d"),
        "ctl00$ContentPlaceHolder1$tbDT02": end_date.strftime("%Y/%m/%d"),
        "ctl00$ContentPlaceHolder1$Button1": "查詢",
    }

    for page_num in range(1, MAX_PAGES + 1):
        page_html: Optional[str] = None
        for attempt in range(MAX_RETRIES):
            try:
                resp = session.post(RATEDIFF_URL, data=form, impersonate="chrome120", timeout=30)
                if resp.status_code == 429:
                    backoff = random.uniform(60.0, 120.0)
                    logger.warning("rate limited (429) on page %d, backing off %.1fs", page_num, backoff)
                    time.sleep(backoff)
                    continue
                resp.raise_for_status()
                page_html = resp.text
                break
            except Exception as e:
                logger.warning("page %d attempt %d failed: %s", page_num, attempt + 1, e)
                if attempt < MAX_RETRIES - 1:
                    time.sleep(random.uniform(5.0, 10.0))

        if page_html is None:
            logger.error("fetch_analyst_ratings_range: page %d exhausted retries, stopping", page_num)
            break

        rows = parse_ratediff_html(page_html)
        for row in rows:
            key = (row["rating_date"], row["symbol"], row["analyst_source"])
            if key not in seen:
                seen.add(key)
                all_rows.append(row)

        if not _has_next_page(page_html):
            logger.info(
                "fetch_analyst_ratings_range: done after %d page(s), %d rows",
                page_num, len(all_rows),
            )
            break

        # Re-extract viewstate from current page before posting next
        vs, vsg = _extract_viewstate(page_html)
        form = {
            "__VIEWSTATE": vs,
            "__VIEWSTATEGENERATOR": vsg,
            "__EVENTTARGET": "",
            "__EVENTARGUMENT": "",
            "ctl00$ContentPlaceHolder1$tbDT01": start_date.strftime("%Y/%m/%d"),
            "ctl00$ContentPlaceHolder1$tbDT02": end_date.strftime("%Y/%m/%d"),
            "ctl00$ContentPlaceHolder1$PageHelpSc1$Button3": "下一頁",
        }
        time.sleep(random.uniform(1.0, 2.0))

    return all_rows


def fetch_analyst_ratings() -> list[dict]:
    """抓鉅亨網 QFII 評等變動，回傳近 ~7 天事件流（約 30 筆）。

    使用簡單 GET 取最新一頁，適合每日定期同步。
    歷史回填請用 fetch_analyst_ratings_range()。

    反爬蟲策略：
      - curl_cffi chrome120 偽 TLS 指紋
      - 起手 1–3 秒隨機 jitter
      - 429 → 60–120 秒退避；一般錯誤 → 5–10 秒退避
      - 最多 3 次 retry
    """
    time.sleep(random.uniform(1.0, 3.0))

    last_err: Optional[Exception] = None
    for attempt in range(MAX_RETRIES):
        try:
            resp = cffi_requests.get(
                RATEDIFF_URL,
                impersonate="chrome120",
                timeout=30,
            )
            if resp.status_code == 429:
                backoff = random.uniform(60.0, 120.0)
                logger.warning("rate limited (429), backing off %.1fs", backoff)
                time.sleep(backoff)
                continue
            resp.raise_for_status()
            return parse_ratediff_html(resp.text)
        except Exception as e:
            last_err = e
            logger.warning("fetch attempt %d failed: %s", attempt + 1, e)
            time.sleep(random.uniform(5.0, 10.0))

    logger.error("fetch_analyst_ratings exhausted retries: %s", last_err)
    return []
