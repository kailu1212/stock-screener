# 外資評等 Foreign Analyst Ratings Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 加入「外資評等」功能：抓鉅亨網 QFII（Factset）目標價與評等變動，每日同步、提供總覽頁 `/foreign-ratings` 與個股 `StockDetail` 區塊。

**Architecture:** 100% 加法式變更。新增獨立 table `analyst_ratings`、獨立 fetcher（curl_cffi chrome120）、獨立 sync function 與 router、APScheduler 每日 18:00 跑一次。前端新增 `/foreign-ratings` 路由與可重用 `<AnalystRatingsBlock symbol={s} />` 元件，後者同時掛在 `StockDetail`。

**Tech Stack:** FastAPI + SQLAlchemy 2.x + SQLite (WAL) + APScheduler + curl_cffi + BeautifulSoup4 / React + TS + TailwindCSS + React Router + axios

**Spec:** `docs/superpowers/specs/2026-06-11-foreign-analyst-ratings-design.md`

---

## File Structure

| 角色 | 路徑 | 動作 | 責任 |
|---|---|---|---|
| Model | `backend/models.py` | Modify | 加 `AnalystRating` ORM class |
| Fetcher | `backend/data/fetcher_cnyes.py` | Create | 抓鉅亨網 ratediff.aspx + parser |
| Sync | `backend/data/sync.py` | Modify | 加 `sync_analyst_ratings()` |
| Router | `backend/routers/analyst_ratings.py` | Create | `GET /analyst-ratings`、`GET /analyst-ratings/symbol/{sym}` |
| Wire | `backend/main.py` | Modify | `include_router(analyst_ratings.router)` |
| Scheduler | `backend/scheduler.py` | Modify | 加 daily 18:00 job + empty-table bootstrap |
| Test fixture | `backend/tests/fixtures/cnyes_ratediff.html` | Create | 真實 HTML snapshot |
| Test | `backend/tests/test_fetcher_cnyes.py` | Create | parser 單元測試 |
| Test | `backend/tests/test_sync_analyst_ratings.py` | Create | sync upsert / skipped / failed |
| Test | `backend/tests/test_analyst_ratings_router.py` | Create | 兩個 endpoint 整合測試 |
| FE types | `frontend/src/api/client.ts` | Modify | 加 `analystRatingsApi` + types |
| FE component | `frontend/src/components/AnalystRatingsBlock.tsx` | Create | 個股評等區塊（接 `symbol` prop） |
| FE page | `frontend/src/pages/ForeignRatings.tsx` | Create | 總覽頁 |
| FE wire | `frontend/src/App.tsx` | Modify | 加 `/foreign-ratings` route |
| FE sidebar | `frontend/src/components/Sidebar.tsx` | Modify | 加 `💼 外資評等` NavLink |
| FE integrate | `frontend/src/pages/StockDetail.tsx` | Modify | 掛 `<AnalystRatingsBlock>` + mobile tab |
| Schema doc | `.claude/db.md` | Modify | 補 `analyst_ratings` 章節 |
| Project doc | `CLAUDE.md` | Modify | 反爬蟲段落補鉅亨網註記 |

---

## Pre-flight

- [ ] **Step 0: Ensure dev DB clean state**

Run inside backend container to verify既有 schema 可用：
```bash
docker compose exec backend python -c "
from sqlalchemy import create_engine, text
e = create_engine('sqlite:////data/stock_screener.db')
with e.connect() as c:
    print('stocks=', c.execute(text('SELECT COUNT(*) FROM stocks')).scalar())
    print('tables=', [r[0] for r in c.execute(text(\"SELECT name FROM sqlite_master WHERE type='table'\"))])
"
```
Expected: `stocks=` 大於 0、`tables=` 不含 `analyst_ratings`（待會由 `init_db()` create）

---

## Task 1: AnalystRating model

**Files:**
- Modify: `backend/models.py`
- Test: `backend/tests/test_models.py`

- [ ] **Step 1: Write the failing test**

加在 `backend/tests/test_models.py` 末尾：

```python
def test_analyst_rating_create_and_unique(db_session):
    from datetime import date, datetime
    from backend.models import AnalystRating

    r = AnalystRating(
        rating_date=date(2026, 6, 11),
        symbol="2330",
        analyst_source="Factset",
        action="升",
        old_rating="買進",
        new_rating="強力買進",
        old_target=900.0,
        new_target=1100.0,
        fetched_at=datetime(2026, 6, 11, 18, 5),
    )
    db_session.add(r)
    db_session.commit()
    assert r.id is not None

    # UNIQUE(rating_date, symbol, analyst_source) 應擋下重複
    dup = AnalystRating(
        rating_date=date(2026, 6, 11),
        symbol="2330",
        analyst_source="Factset",
        action="降",
        new_target=800.0,
        fetched_at=datetime(2026, 6, 11, 18, 6),
    )
    db_session.add(dup)
    import pytest
    from sqlalchemy.exc import IntegrityError
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_analyst_rating_nullable_fields(db_session):
    """鉅亨網來源欄位常為 NULL — 模型必須允許。"""
    from datetime import date, datetime
    from backend.models import AnalystRating

    r = AnalystRating(
        rating_date=date(2026, 6, 11),
        symbol="6274",
        analyst_source="Factset",
        action=None,
        old_rating=None,
        new_rating=None,
        old_target=None,
        new_target=1745.0,
        fetched_at=datetime.utcnow(),
    )
    db_session.add(r)
    db_session.commit()
    assert r.id is not None
```

- [ ] **Step 2: Run test to verify it fails**

```bash
docker compose exec backend pytest backend/tests/test_models.py::test_analyst_rating_create_and_unique -v
```
Expected: FAIL with `ImportError: cannot import name 'AnalystRating' from 'backend.models'`

- [ ] **Step 3: Add the model**

在 `backend/models.py` 末尾新增（不在現有 class 中間插入，避免動到既有 layout）：

```python
class AnalystRating(Base):
    __tablename__ = "analyst_ratings"
    __table_args__ = (UniqueConstraint("rating_date", "symbol", "analyst_source"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    rating_date: Mapped[date] = mapped_column(Date, nullable=False)
    symbol: Mapped[str] = mapped_column(String(10), nullable=False)
    analyst_source: Mapped[str] = mapped_column(String(20), nullable=False, default="Factset")
    action: Mapped[Optional[str]] = mapped_column(String(10))
    old_rating: Mapped[Optional[str]] = mapped_column(String(20))
    new_rating: Mapped[Optional[str]] = mapped_column(String(20))
    old_target: Mapped[Optional[float]] = mapped_column(Float)
    new_target: Mapped[Optional[float]] = mapped_column(Float)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
docker compose exec backend pytest backend/tests/test_models.py -v
```
Expected: 兩個新測試 PASS、既有測試不受影響。

- [ ] **Step 5: Verify `init_db()` will create the new table**

`backend/database.py::init_db()` 已 `from backend.models import ... Watchlist, SyncLog` 然後呼叫 `Base.metadata.create_all(bind=engine)`。新 class 透過 `from backend.models import *` 的副作用未必載入 — **更新 init_db imports**：

```python
def init_db():
    from backend.models import Stock, StockPrice, Fundamental, Chip, Watchlist, SyncLog, AnalystRating
    Base.metadata.create_all(bind=engine)
```

- [ ] **Step 6: Commit**

```bash
git add backend/models.py backend/database.py backend/tests/test_models.py
git commit -m "feat(analyst-ratings): add AnalystRating model + unique constraint"
```

---

## Task 2: Capture HTML fixture

**Files:**
- Create: `backend/tests/fixtures/cnyes_ratediff.html`

- [ ] **Step 1: Probe the real page once and save snapshot**

跑這個 one-shot Python script（不寫進 repo）：

```bash
docker compose exec backend python -c "
from curl_cffi import requests as cffi
r = cffi.get(
    'https://www.cnyes.com/twstock/board/ratediff.aspx',
    impersonate='chrome120',
    timeout=30,
)
print('status', r.status_code, 'len', len(r.text))
import os
os.makedirs('backend/tests/fixtures', exist_ok=True)
with open('backend/tests/fixtures/cnyes_ratediff.html', 'w', encoding='utf-8') as f:
    f.write(r.text)
print('saved')
"
```
Expected: `status 200 len ~169000` + `saved`

- [ ] **Step 2: Sanity-check the fixture**

```bash
docker compose exec backend python -c "
from bs4 import BeautifulSoup
with open('backend/tests/fixtures/cnyes_ratediff.html') as f:
    soup = BeautifulSoup(f.read(), 'html.parser')
tables = soup.find_all('table')
print('tables=', len(tables))
target = None
for t in tables:
    rows = t.find_all('tr')
    if len(rows) >= 5:
        first_data_cells = [td.get_text(strip=True) for td in rows[1].find_all('td')]
        if len(first_data_cells) >= 7 and first_data_cells[0].isdigit():
            target = t
            print('cols=', len(first_data_cells), 'first_row=', first_data_cells)
            break
print('found rating table:', target is not None)
print('row_count=', len(target.find_all('tr')) if target else 0)
"
```
Expected: 印出 column 數 與第一筆 sample row。**寫下實際 column 數**，後續 parser 依此實作。
（spec 估約 9 欄；以實測為準。）

- [ ] **Step 3: Commit fixture**

```bash
git add backend/tests/fixtures/cnyes_ratediff.html
git commit -m "test(analyst-ratings): add cnyes ratediff html snapshot fixture"
```

---

## Task 3: Fetcher parser (TDD)

**Files:**
- Create: `backend/data/fetcher_cnyes.py`
- Create: `backend/tests/test_fetcher_cnyes.py`

- [ ] **Step 1: Write failing tests using fixture**

新檔 `backend/tests/test_fetcher_cnyes.py`：

```python
# backend/tests/test_fetcher_cnyes.py
from datetime import date
from pathlib import Path
import pytest

FIXTURE = Path(__file__).parent / "fixtures" / "cnyes_ratediff.html"


def _load_fixture_html():
    return FIXTURE.read_text(encoding="utf-8")


def test_parse_ratediff_returns_list_of_dicts():
    from backend.data.fetcher_cnyes import parse_ratediff_html
    rows = parse_ratediff_html(_load_fixture_html())
    assert isinstance(rows, list)
    assert len(rows) >= 10        # 鉅亨網固定回 ~30 筆
    assert all(isinstance(r, dict) for r in rows)


def test_parse_ratediff_has_expected_keys():
    from backend.data.fetcher_cnyes import parse_ratediff_html
    rows = parse_ratediff_html(_load_fixture_html())
    sample = rows[0]
    for k in ("rating_date", "symbol", "analyst_source",
              "action", "old_rating", "new_rating",
              "old_target", "new_target"):
        assert k in sample, f"missing key {k}"


def test_parse_ratediff_date_normalized():
    from backend.data.fetcher_cnyes import parse_ratediff_html
    rows = parse_ratediff_html(_load_fixture_html())
    for r in rows:
        assert isinstance(r["rating_date"], date)


def test_parse_ratediff_symbol_split_from_codename():
    """6274-台燿 → symbol='6274'。"""
    from backend.data.fetcher_cnyes import parse_ratediff_html
    rows = parse_ratediff_html(_load_fixture_html())
    for r in rows:
        assert r["symbol"].isdigit() or r["symbol"].isalnum()
        assert "-" not in r["symbol"]
        assert 4 <= len(r["symbol"]) <= 6


def test_parse_ratediff_analyst_source_default_factset():
    from backend.data.fetcher_cnyes import parse_ratediff_html
    rows = parse_ratediff_html(_load_fixture_html())
    assert all(r["analyst_source"] == "Factset" for r in rows)


def test_parse_ratediff_targets_are_float_or_none():
    from backend.data.fetcher_cnyes import parse_ratediff_html
    rows = parse_ratediff_html(_load_fixture_html())
    for r in rows:
        assert r["old_target"] is None or isinstance(r["old_target"], float)
        assert r["new_target"] is None or isinstance(r["new_target"], float)


def test_parse_ratediff_comma_in_number():
    """新目標價如 '1,745' 應 parse 成 1745.0。"""
    from backend.data.fetcher_cnyes import _parse_target
    assert _parse_target("1,745") == 1745.0
    assert _parse_target("1,234,567") == 1234567.0
    assert _parse_target("123.5") == 123.5


def test_parse_target_empty_returns_none():
    from backend.data.fetcher_cnyes import _parse_target
    assert _parse_target("") is None
    assert _parse_target("-") is None
    assert _parse_target("—") is None
    assert _parse_target(None) is None


def test_parse_ratediff_empty_html_returns_empty_list():
    from backend.data.fetcher_cnyes import parse_ratediff_html
    assert parse_ratediff_html("") == []
    assert parse_ratediff_html("<html><body>no table</body></html>") == []


def test_parse_ratediff_malformed_html_no_exception():
    from backend.data.fetcher_cnyes import parse_ratediff_html
    # 不該丟例外，回空 list 即可
    rows = parse_ratediff_html("<table><tr><td>broken")
    assert isinstance(rows, list)
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
docker compose exec backend pytest backend/tests/test_fetcher_cnyes.py -v
```
Expected: 全部 FAIL with `ModuleNotFoundError: No module named 'backend.data.fetcher_cnyes'`

- [ ] **Step 3: Implement fetcher + parser**

新檔 `backend/data/fetcher_cnyes.py`：

```python
# backend/data/fetcher_cnyes.py
"""鉅亨網 QFII（Factset 聚合）外資評等變動抓取。

來源頁：https://www.cnyes.com/twstock/board/ratediff.aspx
特性：單頁 GET、無 viewstate、無 AJAX、固定回最近 ~30 筆事件（~7 交易日）。
反爬蟲：curl_cffi impersonate="chrome120" 可繞 TLS/JA3。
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
    # 取 '-' 前段；若無 '-' 則整段視為 symbol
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

    回傳每筆 dict 必含 keys：
        rating_date(date), symbol(str), analyst_source(str='Factset'),
        action(str|None), old_rating(str|None), new_rating(str|None),
        old_target(float|None), new_target(float|None)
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
    for tr in table.find_all("tr")[1:]:  # skip header
        cells = [td.get_text(strip=True) for td in tr.find_all("td")]
        # 鉅亨網欄位順序（以實測 fixture 為準）：
        #   [0] 評等日 YYYYMMDD
        #   [1] 代號-名稱
        #   [2] 券商（Factset）
        #   [3] 原評等
        #   [4] 升降動作 (升/降/重申/初評)
        #   [5] 新評等
        #   [6] 原目標價
        #   [7] 新目標價
        # 若實測欄位數不同（如多/少 1 欄），調整 indices 並更新 fixture sanity-check。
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


def fetch_analyst_ratings() -> list[dict]:
    """抓鉅亨網 QFII 評等變動，回傳近 ~7 天事件流（約 30 筆）。

    反爬蟲策略：
      - curl_cffi chrome120 偽 TLS 指紋
      - 起手 1–3 秒隨機 jitter，模擬人類延遲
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
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
docker compose exec backend pytest backend/tests/test_fetcher_cnyes.py -v
```
Expected: 全部 PASS。
**若 column 順序與假設不同：** 依 Task 2 Step 2 的實測順序調整 `parse_ratediff_html` 內的 indices，再跑一次。

- [ ] **Step 5: Commit**

```bash
git add backend/data/fetcher_cnyes.py backend/tests/test_fetcher_cnyes.py
git commit -m "feat(analyst-ratings): add cnyes ratediff fetcher with curl_cffi chrome120"
```

---

## Task 4: sync_analyst_ratings (TDD)

**Files:**
- Modify: `backend/data/sync.py`
- Create: `backend/tests/test_sync_analyst_ratings.py`

- [ ] **Step 1: Write failing tests**

新檔 `backend/tests/test_sync_analyst_ratings.py`：

```python
# backend/tests/test_sync_analyst_ratings.py
from datetime import date
from unittest.mock import patch


SAMPLE_RECORDS = [
    {
        "rating_date": date(2026, 6, 11),
        "symbol": "2330",
        "analyst_source": "Factset",
        "action": "升",
        "old_rating": "買進",
        "new_rating": "強力買進",
        "old_target": 900.0,
        "new_target": 1100.0,
    },
    {
        "rating_date": date(2026, 6, 11),
        "symbol": "6274",
        "analyst_source": "Factset",
        "action": None,
        "old_rating": None,
        "new_rating": None,
        "old_target": None,
        "new_target": 1745.0,
    },
]


def test_sync_inserts_new_records(db_session):
    from backend.data.sync import sync_analyst_ratings
    from backend.models import AnalystRating, SyncLog

    with patch("backend.data.sync.fetch_analyst_ratings", return_value=SAMPLE_RECORDS, create=True):
        n = sync_analyst_ratings(db_session)
    assert n == 2
    assert db_session.query(AnalystRating).count() == 2

    log = db_session.query(SyncLog).filter_by(sync_type="analyst_ratings").order_by(SyncLog.id.desc()).first()
    assert log is not None
    assert log.status == "success"
    assert log.records == 2


def test_sync_upsert_no_duplicate(db_session):
    """同樣資料跑兩次 — 應 UPSERT 不重複插入。"""
    from backend.data.sync import sync_analyst_ratings
    from backend.models import AnalystRating

    with patch("backend.data.sync.fetch_analyst_ratings", return_value=SAMPLE_RECORDS, create=True):
        sync_analyst_ratings(db_session)
        sync_analyst_ratings(db_session)
    assert db_session.query(AnalystRating).count() == 2


def test_sync_upsert_updates_changed_target(db_session):
    """同股同日同源、目標價改變 — 應 UPSERT 更新欄位。"""
    from backend.data.sync import sync_analyst_ratings
    from backend.models import AnalystRating

    with patch("backend.data.sync.fetch_analyst_ratings", return_value=SAMPLE_RECORDS, create=True):
        sync_analyst_ratings(db_session)

    revised = [dict(SAMPLE_RECORDS[0], new_target=1200.0, action="升")]
    with patch("backend.data.sync.fetch_analyst_ratings", return_value=revised, create=True):
        sync_analyst_ratings(db_session)

    row = db_session.query(AnalystRating).filter_by(symbol="2330").one()
    assert row.new_target == 1200.0


def test_sync_empty_records_logged_as_skipped(db_session):
    from backend.data.sync import sync_analyst_ratings
    from backend.models import SyncLog

    with patch("backend.data.sync.fetch_analyst_ratings", return_value=[], create=True):
        n = sync_analyst_ratings(db_session)
    assert n == 0
    log = db_session.query(SyncLog).filter_by(sync_type="analyst_ratings").order_by(SyncLog.id.desc()).first()
    assert log.status == "skipped"
    assert "empty" in (log.error_msg or "")


def test_sync_fetch_exception_logged_as_failed(db_session):
    from backend.data.sync import sync_analyst_ratings
    from backend.models import SyncLog

    def _boom():
        raise RuntimeError("simulated network failure")

    with patch("backend.data.sync.fetch_analyst_ratings", side_effect=_boom, create=True):
        n = sync_analyst_ratings(db_session)
    assert n == 0
    log = db_session.query(SyncLog).filter_by(sync_type="analyst_ratings").order_by(SyncLog.id.desc()).first()
    assert log.status == "failed"
    assert "simulated network failure" in (log.error_msg or "")
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
docker compose exec backend pytest backend/tests/test_sync_analyst_ratings.py -v
```
Expected: FAIL with `ImportError: cannot import name 'sync_analyst_ratings'`

- [ ] **Step 3: Implement sync function**

在 `backend/data/sync.py` 末尾新增（不動現有 functions）：

```python
def sync_analyst_ratings(db: Session) -> int:
    """抓鉅亨網近 7 天 QFII 評等事件流並 upsert 進 analyst_ratings。

    成功：寫入 SyncLog status='success'，回傳 upsert 筆數。
    抓到空 list：寫 status='skipped' + error='empty (parser returned nothing)'。
    例外：rollback + status='failed' + error=str(exc)。
    """
    from backend.data.fetcher_cnyes import fetch_analyst_ratings
    from backend.models import AnalystRating

    started = datetime.utcnow()
    try:
        records = fetch_analyst_ratings()
        if not records:
            _log(db, "analyst_ratings", "skipped", 0,
                 error="empty (parser returned nothing)", started_at=started)
            return 0
        count = 0
        now = datetime.utcnow()
        for r in records:
            payload = {**r, "fetched_at": now}
            stmt = insert(AnalystRating).values(**payload)
            stmt = stmt.on_conflict_do_update(
                index_elements=["rating_date", "symbol", "analyst_source"],
                set_={k: v for k, v in payload.items()
                      if k not in ("rating_date", "symbol", "analyst_source")},
            )
            db.execute(stmt)
            count += 1
        db.commit()
        _log(db, "analyst_ratings", "success", count, started_at=started)
        return count
    except Exception as e:
        db.rollback()
        _log(db, "analyst_ratings", "failed", error=str(e), started_at=started)
        return 0
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
docker compose exec backend pytest backend/tests/test_sync_analyst_ratings.py -v
```
Expected: 5 個測試全 PASS

- [ ] **Step 5: Commit**

```bash
git add backend/data/sync.py backend/tests/test_sync_analyst_ratings.py
git commit -m "feat(analyst-ratings): add sync_analyst_ratings with UPSERT + sync_log"
```

---

## Task 5: Router endpoints (TDD)

**Files:**
- Create: `backend/routers/analyst_ratings.py`
- Modify: `backend/main.py`
- Create: `backend/tests/test_analyst_ratings_router.py`

- [ ] **Step 1: Write failing integration tests**

新檔 `backend/tests/test_analyst_ratings_router.py`：

```python
# backend/tests/test_analyst_ratings_router.py
from datetime import date, datetime, timedelta
import pytest

from backend.models import AnalystRating, Stock, StockPrice


@pytest.fixture
def seeded(db_session):
    today = date.today()
    db_session.add_all([
        Stock(symbol="2330", name="台積電", market="TWSE"),
        Stock(symbol="6274", name="台燿", market="TWSE"),
        Stock(symbol="2317", name="鴻海", market="TWSE"),
    ])
    db_session.add_all([
        StockPrice(symbol="2330", date=today, close=1000.0, open=1000, high=1010, low=990, volume=1),
        StockPrice(symbol="6274", date=today, close=1500.0, open=1500, high=1510, low=1490, volume=1),
        StockPrice(symbol="2317", date=today, close=200.0, open=200, high=201, low=199, volume=1),
    ])
    now = datetime.utcnow()
    db_session.add_all([
        # 2330：升評、目標 1100（漲幅 +10%）
        AnalystRating(rating_date=today, symbol="2330", analyst_source="Factset",
                      action="升", old_rating="買進", new_rating="強力買進",
                      old_target=900.0, new_target=1100.0, fetched_at=now),
        # 6274：只調目標，無 action（漲幅 +16.3%）
        AnalystRating(rating_date=today, symbol="6274", analyst_source="Factset",
                      action=None, old_rating=None, new_rating=None,
                      old_target=None, new_target=1745.0, fetched_at=now),
        # 2317：降評（漲幅 0%）
        AnalystRating(rating_date=today - timedelta(days=2), symbol="2317",
                      analyst_source="Factset", action="降",
                      old_rating="買進", new_rating="觀望",
                      old_target=220.0, new_target=200.0, fetched_at=now),
        # 2330 第二筆：30 天前（測 days 過濾）
        AnalystRating(rating_date=today - timedelta(days=30), symbol="2330",
                      analyst_source="Factset", action="重申",
                      old_rating="買進", new_rating="買進",
                      old_target=900.0, new_target=950.0, fetched_at=now),
        # 2330 第三筆：150 天前（測 180 天個股摘要邊界）
        AnalystRating(rating_date=today - timedelta(days=150), symbol="2330",
                      analyst_source="Factset", action="升",
                      old_rating="觀望", new_rating="買進",
                      old_target=750.0, new_target=850.0, fetched_at=now),
    ])
    db_session.commit()
    return db_session


def test_list_default_7days(client, seeded):
    r = client.get("/analyst-ratings")
    assert r.status_code == 200
    body = r.json()
    # 7 天內：2330 升、6274 調目標、2317 降 — 共 3 筆
    assert body["total"] == 3
    assert len(body["rows"]) == 3
    assert "summary" in body
    assert "as_of" in body


def test_list_upside_calculation(client, seeded):
    r = client.get("/analyst-ratings?days=7")
    rows = {row["symbol"]: row for row in r.json()["rows"]}
    # 2330: (1100 - 1000) / 1000 * 100 = +10.0
    assert rows["2330"]["upside_pct"] == pytest.approx(10.0, abs=0.1)
    # 6274: (1745 - 1500) / 1500 * 100 = +16.333
    assert rows["6274"]["upside_pct"] == pytest.approx(16.33, abs=0.1)
    # 2317: (200 - 200) / 200 * 100 = 0
    assert rows["2317"]["upside_pct"] == pytest.approx(0.0, abs=0.1)


def test_list_filter_by_action(client, seeded):
    r = client.get("/analyst-ratings?days=7&action=升")
    body = r.json()
    assert body["total"] == 1
    assert body["rows"][0]["symbol"] == "2330"


def test_list_filter_by_min_upside(client, seeded):
    r = client.get("/analyst-ratings?days=7&min_upside=15")
    body = r.json()
    # 只剩 6274 (+16.3)
    assert body["total"] == 1
    assert body["rows"][0]["symbol"] == "6274"


def test_list_summary_counts(client, seeded):
    body = client.get("/analyst-ratings?days=30").json()
    s = body["summary"]
    # 30 天內：2330 升 + 6274 NULL + 2317 降 + 2330 重申 = 4 筆
    assert s["upgrades"] == 1
    assert s["downgrades"] == 1
    assert s["reaffirms"] == 1
    assert s["initiations"] == 0
    assert s["avg_upside_pct"] is not None


def test_list_days_90(client, seeded):
    body = client.get("/analyst-ratings?days=90").json()
    assert body["total"] == 4  # 不含 150 天前那筆


def test_by_symbol_returns_history_and_summary(client, seeded):
    r = client.get("/analyst-ratings/symbol/2330")
    assert r.status_code == 200
    body = r.json()
    assert body["symbol"] == "2330"
    assert body["name"] == "台積電"
    # 180 天內：3 筆（今天的升、30 天前的重申、150 天前的升）
    assert len(body["ratings"]) == 3
    s = body["summary"]
    assert s["total_events_180d"] == 3
    assert s["upgrades_180d"] == 2
    assert s["reaffirms_180d"] == 1
    assert s["downgrades_180d"] == 0
    assert s["latest_target"] == 1100.0
    assert s["latest_target_date"] is not None


def test_by_symbol_unknown_returns_empty(client, seeded):
    """未知 symbol：回 200 + empty list + zero summary，不丟 404。"""
    r = client.get("/analyst-ratings/symbol/9999")
    assert r.status_code == 200
    body = r.json()
    assert body["ratings"] == []
    assert body["summary"]["total_events_180d"] == 0
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
docker compose exec backend pytest backend/tests/test_analyst_ratings_router.py -v
```
Expected: 全部 FAIL（router 還沒 register）

- [ ] **Step 3: Implement router**

新檔 `backend/routers/analyst_ratings.py`：

```python
# backend/routers/analyst_ratings.py
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy import text as sa_text
from sqlalchemy.orm import Session

from backend.database import get_db

router = APIRouter(prefix="/analyst-ratings", tags=["analyst_ratings"])

LOOKBACK_DAYS = 180  # 個股摘要視窗

_LIST_SQL = sa_text("""
SELECT
  a.rating_date, a.symbol, s.name,
  a.analyst_source, a.action, a.old_rating, a.new_rating,
  a.old_target, a.new_target,
  sp.close AS current_price,
  CASE WHEN sp.close > 0 AND a.new_target IS NOT NULL
       THEN (a.new_target - sp.close) / sp.close * 100 END AS upside_pct
FROM analyst_ratings a
JOIN stocks s ON s.symbol = a.symbol
LEFT JOIN stock_prices sp ON sp.symbol = a.symbol
  AND sp.date = (SELECT MAX(date) FROM stock_prices WHERE symbol = a.symbol)
WHERE a.rating_date >= date('now', '-' || :days || ' days')
  AND (:action IS NULL OR a.action = :action)
  AND (:new_rating IS NULL OR a.new_rating = :new_rating)
  AND (:min_upside IS NULL
       OR (sp.close > 0 AND a.new_target IS NOT NULL
           AND (a.new_target - sp.close) / sp.close * 100 >= :min_upside))
ORDER BY a.rating_date DESC, upside_pct DESC NULLS LAST
LIMIT :limit
""")

_LIST_TOTAL_SQL = sa_text("""
SELECT COUNT(*) FROM analyst_ratings a
LEFT JOIN stock_prices sp ON sp.symbol = a.symbol
  AND sp.date = (SELECT MAX(date) FROM stock_prices WHERE symbol = a.symbol)
WHERE a.rating_date >= date('now', '-' || :days || ' days')
  AND (:action IS NULL OR a.action = :action)
  AND (:new_rating IS NULL OR a.new_rating = :new_rating)
  AND (:min_upside IS NULL
       OR (sp.close > 0 AND a.new_target IS NOT NULL
           AND (a.new_target - sp.close) / sp.close * 100 >= :min_upside))
""")

_LIST_SUMMARY_SQL = sa_text("""
SELECT
  SUM(CASE WHEN a.action='升'   THEN 1 ELSE 0 END) AS upgrades,
  SUM(CASE WHEN a.action='降'   THEN 1 ELSE 0 END) AS downgrades,
  SUM(CASE WHEN a.action='重申' THEN 1 ELSE 0 END) AS reaffirms,
  SUM(CASE WHEN a.action='初評' THEN 1 ELSE 0 END) AS initiations,
  AVG(CASE WHEN sp.close > 0 AND a.new_target IS NOT NULL
           THEN (a.new_target - sp.close) / sp.close * 100 END) AS avg_upside_pct
FROM analyst_ratings a
LEFT JOIN stock_prices sp ON sp.symbol = a.symbol
  AND sp.date = (SELECT MAX(date) FROM stock_prices WHERE symbol = a.symbol)
WHERE a.rating_date >= date('now', '-' || :days || ' days')
  AND (:action IS NULL OR a.action = :action)
  AND (:new_rating IS NULL OR a.new_rating = :new_rating)
  AND (:min_upside IS NULL
       OR (sp.close > 0 AND a.new_target IS NOT NULL
           AND (a.new_target - sp.close) / sp.close * 100 >= :min_upside))
""")

_AS_OF_SQL = sa_text("""
SELECT MAX(finished_at) FROM sync_logs
WHERE sync_type='analyst_ratings' AND status='success'
""")


@router.get("")
def list_ratings(
    days: int = 7,
    action: Optional[str] = None,
    new_rating: Optional[str] = None,
    min_upside: Optional[float] = None,
    limit: int = 100,
    db: Session = Depends(get_db),
) -> dict:
    # 限制範圍避免被惡意打爆
    days = max(1, min(int(days), 365))
    limit = max(1, min(int(limit), 500))

    params = {
        "days": days, "action": action, "new_rating": new_rating,
        "min_upside": min_upside, "limit": limit,
    }
    rows = db.execute(_LIST_SQL, params).mappings().all()
    total = db.execute(_LIST_TOTAL_SQL, params).scalar() or 0
    summary_row = db.execute(_LIST_SUMMARY_SQL, params).mappings().first() or {}
    as_of = db.execute(_AS_OF_SQL).scalar()
    return {
        "rows": [dict(r) for r in rows],
        "total": int(total),
        "summary": {
            "upgrades": int(summary_row.get("upgrades") or 0),
            "downgrades": int(summary_row.get("downgrades") or 0),
            "reaffirms": int(summary_row.get("reaffirms") or 0),
            "initiations": int(summary_row.get("initiations") or 0),
            "avg_upside_pct": (float(summary_row["avg_upside_pct"])
                               if summary_row.get("avg_upside_pct") is not None else None),
        },
        "as_of": as_of.isoformat() if isinstance(as_of, datetime) else as_of,
    }


_BY_SYMBOL_HISTORY_SQL = sa_text(f"""
SELECT
  a.rating_date, a.symbol, COALESCE(s.name, '') AS name,
  a.analyst_source, a.action, a.old_rating, a.new_rating,
  a.old_target, a.new_target,
  sp.close AS current_price,
  CASE WHEN sp.close > 0 AND a.new_target IS NOT NULL
       THEN (a.new_target - sp.close) / sp.close * 100 END AS upside_pct
FROM analyst_ratings a
LEFT JOIN stocks s ON s.symbol = a.symbol
LEFT JOIN stock_prices sp ON sp.symbol = a.symbol
  AND sp.date = (SELECT MAX(date) FROM stock_prices WHERE symbol = a.symbol)
WHERE a.symbol = :sym
  AND a.rating_date >= date('now', '-{LOOKBACK_DAYS} days')
ORDER BY a.rating_date DESC
""")

_BY_SYMBOL_SUMMARY_SQL = sa_text(f"""
SELECT
  COUNT(*) AS total_events_180d,
  SUM(CASE WHEN action = '升'   THEN 1 ELSE 0 END) AS upgrades_180d,
  SUM(CASE WHEN action = '降'   THEN 1 ELSE 0 END) AS downgrades_180d,
  SUM(CASE WHEN action = '重申' THEN 1 ELSE 0 END) AS reaffirms_180d,
  SUM(CASE WHEN action = '初評' THEN 1 ELSE 0 END) AS initiations_180d,
  (SELECT new_target  FROM analyst_ratings
     WHERE symbol = :sym AND new_target IS NOT NULL
     ORDER BY rating_date DESC LIMIT 1) AS latest_target,
  (SELECT rating_date FROM analyst_ratings
     WHERE symbol = :sym AND new_target IS NOT NULL
     ORDER BY rating_date DESC LIMIT 1) AS latest_target_date
FROM analyst_ratings
WHERE symbol = :sym
  AND rating_date >= date('now', '-{LOOKBACK_DAYS} days')
""")

_STOCK_NAME_SQL = sa_text("SELECT name FROM stocks WHERE symbol = :sym")


@router.get("/symbol/{symbol}")
def by_symbol(symbol: str, db: Session = Depends(get_db)) -> dict:
    name = db.execute(_STOCK_NAME_SQL, {"sym": symbol}).scalar() or ""
    rows = db.execute(_BY_SYMBOL_HISTORY_SQL, {"sym": symbol}).mappings().all()
    summary_row = db.execute(_BY_SYMBOL_SUMMARY_SQL, {"sym": symbol}).mappings().first() or {}
    return {
        "symbol": symbol,
        "name": name,
        "ratings": [dict(r) for r in rows],
        "summary": {
            "total_events_180d": int(summary_row.get("total_events_180d") or 0),
            "upgrades_180d":     int(summary_row.get("upgrades_180d") or 0),
            "downgrades_180d":   int(summary_row.get("downgrades_180d") or 0),
            "reaffirms_180d":    int(summary_row.get("reaffirms_180d") or 0),
            "initiations_180d":  int(summary_row.get("initiations_180d") or 0),
            "latest_target":      summary_row.get("latest_target"),
            "latest_target_date": summary_row.get("latest_target_date"),
        },
    }
```

- [ ] **Step 4: Register router in main.py**

在 `backend/main.py` 第 7 行下方加：

```python
from backend.routers import analyst_ratings as analyst_ratings_router
```

並在第 27 行下方加：

```python
app.include_router(analyst_ratings_router.router)
```

- [ ] **Step 5: Run tests to verify they pass**

```bash
docker compose exec backend pytest backend/tests/test_analyst_ratings_router.py -v
```
Expected: 全部 PASS

- [ ] **Step 6: Smoke test live endpoints**

```bash
docker compose restart backend
sleep 5
curl -s 'http://localhost/api/analyst-ratings?days=7' | python3 -m json.tool | head -40
curl -s 'http://localhost/api/analyst-ratings/symbol/2330' | python3 -m json.tool | head -30
```
Expected: 結構符合 spec；尚未有資料時 `rows: []` + `total: 0`。

- [ ] **Step 7: Commit**

```bash
git add backend/routers/analyst_ratings.py backend/main.py backend/tests/test_analyst_ratings_router.py
git commit -m "feat(analyst-ratings): add /analyst-ratings list + symbol endpoints"
```

---

## Task 6: Scheduler job + empty-table bootstrap

**Files:**
- Modify: `backend/scheduler.py`

- [ ] **Step 1: Add job + bootstrap helper**

在 `backend/scheduler.py` 第 13 行 import 區塊加 `sync_analyst_ratings`：

```python
from backend.data.sync import (
    sync_stock_list, sync_sector, sync_prices, sync_chips, sync_margin, sync_pe,
    sync_prices_history, sync_fundamentals,
    sync_revenue_monthly, sync_quarterly_financials,
    sync_fundamentals_all, needs_gross_margin_backfill,
    sync_otc_revenue_monthly, needs_otc_revenue_backfill,
    sync_calendar,
    sync_analyst_ratings,
)
```

在 `_run_sync_calendar` 函式下方加：

```python
def _run_analyst_ratings():
    db = SessionLocal()
    try:
        sync_analyst_ratings(db)
    finally:
        db.close()


def _analyst_ratings_empty() -> bool:
    from sqlalchemy import text as sa_text
    with engine.connect() as conn:
        n = conn.execute(sa_text("SELECT COUNT(*) FROM analyst_ratings")).scalar() or 0
    return n == 0
```

在 `start_scheduler()` 內、`global_snapshot_capture` add_job 之後（約 line 288）加：

```python
    # 鉅亨網 QFII 評等：每日 18:00 台北時間，含週末（鉅亨網有時延後到週末才更新）
    _scheduler.add_job(
        _run_analyst_ratings,
        CronTrigger(hour=18, minute=0),  # BackgroundScheduler 已 timezone="Asia/Taipei"
        id="analyst_ratings",
        misfire_grace_time=3600,
        coalesce=True,
    )
```

在 `check_and_catchup()` 函式結尾（line 78 後）加：

```python
    if _analyst_ratings_empty():
        threading.Thread(target=_run_analyst_ratings, daemon=True).start()
```

- [ ] **Step 2: Verify imports resolve and scheduler starts**

```bash
docker compose restart backend
sleep 5
docker compose logs --tail 60 backend | grep -E "(scheduler|analyst|ERROR|Traceback)"
```
Expected: 看到 scheduler 啟動、無 traceback。

- [ ] **Step 3: Verify job registered**

```bash
docker compose exec backend python -c "
from backend.scheduler import _scheduler
for j in _scheduler.get_jobs():
    print(j.id, j.trigger)
"
```
Expected: 列表含 `analyst_ratings CronTrigger(hour=18, minute=0, ...)`

- [ ] **Step 4: Manually trigger bootstrap to verify end-to-end**

```bash
docker compose exec backend python -c "
from backend.database import SessionLocal
from backend.scheduler import _run_analyst_ratings
_run_analyst_ratings()
from sqlalchemy import text as t
with SessionLocal().bind.connect() as c:
    print('rows=', c.execute(t('SELECT COUNT(*) FROM analyst_ratings')).scalar())
"
```
Expected: `rows=` 在 20–35 之間（鉅亨網實際筆數）。**若 0，回 Task 3 檢查 parser column indices。**

- [ ] **Step 5: Commit**

```bash
git add backend/scheduler.py
git commit -m "feat(analyst-ratings): add daily 18:00 cron + empty-table bootstrap"
```

---

## Task 7: Frontend types + API client

**Files:**
- Modify: `frontend/src/api/client.ts`

- [ ] **Step 1: Add types and API methods**

在 `frontend/src/api/client.ts` 末尾新增（不動現有 exports）：

```typescript
export interface AnalystRating {
  rating_date: string;            // YYYY-MM-DD
  symbol: string;
  name: string;
  analyst_source: string;
  action: string | null;
  old_rating: string | null;
  new_rating: string | null;
  old_target: number | null;
  new_target: number | null;
  current_price: number | null;
  upside_pct: number | null;
}

export interface AnalystRatingListResponse {
  rows: AnalystRating[];
  total: number;
  summary: {
    upgrades: number;
    downgrades: number;
    reaffirms: number;
    initiations: number;
    avg_upside_pct: number | null;
  };
  as_of: string | null;
}

export interface AnalystRatingSummary {
  symbol: string;
  name: string;
  ratings: AnalystRating[];
  summary: {
    total_events_180d: number;
    upgrades_180d: number;
    downgrades_180d: number;
    reaffirms_180d: number;
    initiations_180d: number;
    latest_target: number | null;
    latest_target_date: string | null;
  };
}

export const analystRatingsApi = {
  list: (params: {
    days?: number;
    action?: string;
    new_rating?: string;
    min_upside?: number;
    limit?: number;
  }) =>
    api.get<AnalystRatingListResponse>('/analyst-ratings', { params }).then(r => r.data),
  bySymbol: (symbol: string) =>
    api.get<AnalystRatingSummary>(`/analyst-ratings/symbol/${symbol}`).then(r => r.data),
};
```

- [ ] **Step 2: Verify TS compiles**

```bash
docker compose exec frontend npx tsc --noEmit
```
Expected: 0 errors

- [ ] **Step 3: Commit**

```bash
git add frontend/src/api/client.ts
git commit -m "feat(analyst-ratings): add frontend types and API client"
```

---

## Task 8: AnalystRatingsBlock component

**Files:**
- Create: `frontend/src/components/AnalystRatingsBlock.tsx`

- [ ] **Step 1: Create component**

新檔 `frontend/src/components/AnalystRatingsBlock.tsx`：

```tsx
import { useEffect, useState } from 'react';
import { analystRatingsApi, type AnalystRatingSummary } from '../api/client';

function fmtTarget(v: number | null): string {
  if (v === null || v === undefined) return '—';
  return v.toLocaleString('zh-TW', { maximumFractionDigits: 2 });
}

function fmtUpside(v: number | null): { text: string; cls: string } {
  if (v === null || v === undefined) return { text: '—', cls: 'text-gray-500' };
  const text = (v >= 0 ? '+' : '') + v.toFixed(1) + '%';
  let cls = 'text-gray-400';
  if (v >= 20) cls = 'text-green-500 font-bold';
  else if (v >= 10) cls = 'text-green-400';
  else if (v <= -10) cls = 'text-red-400';
  return { text, cls };
}

function ratingColor(rating: string | null): string {
  if (!rating) return 'text-gray-500';
  if (rating === '強力買進') return 'text-green-500 font-bold';
  if (rating === '買進' || rating === '加碼') return 'text-green-400';
  if (rating === '減碼' || rating === '賣出') return 'text-red-400';
  return 'text-gray-400';  // 觀望 / 中立
}

function actionColor(action: string | null): string {
  if (!action) return 'text-gray-500';
  if (action === '升') return 'text-green-400';
  if (action === '降') return 'text-red-400';
  if (action === '初評') return 'text-blue-400';
  return 'text-gray-400';  // 重申
}

export function AnalystRatingsBlock({ symbol }: { symbol: string }) {
  const [data, setData] = useState<AnalystRatingSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    setErr(null);
    analystRatingsApi.bySymbol(symbol)
      .then(d => setData(d))
      .catch(e => setErr(e?.message || 'failed to load'))
      .finally(() => setLoading(false));
  }, [symbol]);

  if (loading) {
    return (
      <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg p-4">
        <div className="text-gray-500 text-sm">載入外資評等中…</div>
      </div>
    );
  }
  if (err) {
    return (
      <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg p-4">
        <div className="text-red-400 text-sm">無法載入外資評等：{err}</div>
      </div>
    );
  }
  if (!data || data.ratings.length === 0) {
    return (
      <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg p-4">
        <div className="font-semibold mb-1">💼 外資評等（近 180 天）</div>
        <div className="text-gray-500 text-sm">目前無外資評等資料</div>
        <div className="text-gray-600 text-xs mt-1">鉅亨網 QFII 評等近 180 天無此股紀錄</div>
      </div>
    );
  }

  const s = data.summary;
  const latest = data.ratings[0];
  const up = fmtUpside(latest?.upside_pct ?? null);

  return (
    <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg p-4">
      <div className="flex items-baseline justify-between mb-2">
        <div className="font-semibold">💼 外資評等（近 180 天）</div>
        <div className="text-xs text-gray-500">{data.ratings.length} 筆事件</div>
      </div>

      <div className="text-sm text-gray-300 mb-1">
        最新目標價：
        <span className="text-white font-semibold">{fmtTarget(s.latest_target)}</span>
        {s.latest_target_date && (
          <span className="text-gray-500 text-xs ml-2">
            ({s.latest_target_date} {latest?.analyst_source})
          </span>
        )}
        <span className={`ml-2 ${up.cls}`}>{up.text}</span>
      </div>

      <div className="text-xs text-gray-400 mb-3">
        180 天統計：
        <span className="text-green-400 ml-1">升評 {s.upgrades_180d}</span>
        <span className="text-red-400 ml-2">降評 {s.downgrades_180d}</span>
        <span className="text-gray-400 ml-2">重申 {s.reaffirms_180d}</span>
        {s.initiations_180d > 0 && (
          <span className="text-blue-400 ml-2">初評 {s.initiations_180d}</span>
        )}
      </div>

      <div className="border-t border-[#2a2a4a] -mx-4" />
      <div className="max-h-64 overflow-y-auto">
        <table className="w-full text-xs">
          <tbody>
            {data.ratings.map((r, i) => (
              <tr key={i} className="border-b border-[#2a2a4a]/40">
                <td className="py-1.5 text-gray-400 w-20">{r.rating_date}</td>
                <td className="py-1.5 text-gray-500 w-16">{r.analyst_source}</td>
                <td className={`py-1.5 w-10 ${actionColor(r.action)}`}>{r.action ?? ''}</td>
                <td className={`py-1.5 ${ratingColor(r.new_rating)}`}>
                  {r.new_rating ?? '—'}
                </td>
                <td className="py-1.5 text-right text-gray-300">
                  {fmtTarget(r.new_target)}
                </td>
                <td className={`py-1.5 text-right pl-2 ${fmtUpside(r.upside_pct).cls}`}>
                  {fmtUpside(r.upside_pct).text}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
```

- [ ] **Step 2: TS check**

```bash
docker compose exec frontend npx tsc --noEmit
```
Expected: 0 errors

- [ ] **Step 3: Commit**

```bash
git add frontend/src/components/AnalystRatingsBlock.tsx
git commit -m "feat(analyst-ratings): add AnalystRatingsBlock reusable component"
```

---

## Task 9: ForeignRatings overview page

**Files:**
- Create: `frontend/src/pages/ForeignRatings.tsx`

- [ ] **Step 1: Create page**

新檔 `frontend/src/pages/ForeignRatings.tsx`：

```tsx
import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { analystRatingsApi, type AnalystRatingListResponse } from '../api/client';

const DAYS_OPTIONS = [1, 7, 14, 30, 90];
const ACTION_OPTIONS = ['', '升', '降', '重申', '初評'];
const RATING_OPTIONS = ['', '強力買進', '買進', '加碼', '觀望', '中立', '減碼', '賣出'];

function fmtTarget(v: number | null): string {
  if (v === null || v === undefined) return '—';
  return v.toLocaleString('zh-TW', { maximumFractionDigits: 2 });
}
function fmtUpside(v: number | null): { text: string; cls: string } {
  if (v === null || v === undefined) return { text: '—', cls: 'text-gray-500' };
  const text = (v >= 0 ? '+' : '') + v.toFixed(1) + '%';
  let cls = 'text-gray-400';
  if (v >= 20) cls = 'text-green-500 font-bold';
  else if (v >= 10) cls = 'text-green-400';
  else if (v <= -10) cls = 'text-red-400';
  return { text, cls };
}
function actionColor(action: string | null): string {
  if (!action) return 'text-gray-500';
  if (action === '升') return 'text-green-400';
  if (action === '降') return 'text-red-400';
  if (action === '初評') return 'text-blue-400';
  return 'text-gray-400';
}
function ratingColor(rating: string | null): string {
  if (!rating) return 'text-gray-500';
  if (rating === '強力買進') return 'text-green-500 font-bold';
  if (rating === '買進' || rating === '加碼') return 'text-green-400';
  if (rating === '減碼' || rating === '賣出') return 'text-red-400';
  return 'text-gray-400';
}

export function ForeignRatings() {
  const navigate = useNavigate();
  const [days, setDays] = useState(7);
  const [action, setAction] = useState('');
  const [newRating, setNewRating] = useState('');
  const [minUpsideInput, setMinUpsideInput] = useState('');
  const [minUpside, setMinUpside] = useState<number | undefined>(undefined);
  const [data, setData] = useState<AnalystRatingListResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    setErr(null);
    analystRatingsApi.list({
      days,
      action: action || undefined,
      new_rating: newRating || undefined,
      min_upside: minUpside,
      limit: 200,
    })
      .then(d => setData(d))
      .catch(e => setErr(e?.message || 'failed to load'))
      .finally(() => setLoading(false));
  }, [days, action, newRating, minUpside]);

  const asOf = useMemo(() => {
    if (!data?.as_of) return '—';
    const d = new Date(data.as_of);
    return isNaN(d.getTime()) ? data.as_of : d.toLocaleString('zh-TW');
  }, [data?.as_of]);

  const summary = data?.summary;
  const avgUpside = summary?.avg_upside_pct;

  return (
    <div className="p-4 md:p-6 max-w-7xl">
      <div className="flex items-baseline justify-between mb-4">
        <h1 className="text-2xl font-bold text-white">💼 外資評等</h1>
        <div className="text-xs text-gray-500">資料更新：{asOf}</div>
      </div>

      {/* 摘要列 */}
      <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg p-3 mb-4 flex flex-wrap gap-x-6 gap-y-1 text-sm">
        <span className="text-green-400">▲ 升評 {summary?.upgrades ?? 0}</span>
        <span className="text-red-400">▼ 降評 {summary?.downgrades ?? 0}</span>
        <span className="text-gray-400">─ 重申 {summary?.reaffirms ?? 0}</span>
        {(summary?.initiations ?? 0) > 0 && (
          <span className="text-blue-400">★ 初評 {summary?.initiations}</span>
        )}
        <span className="text-gray-300">
          平均漲空間：
          <span className={fmtUpside(avgUpside ?? null).cls}>
            {fmtUpside(avgUpside ?? null).text}
          </span>
        </span>
      </div>

      {/* 篩選器 */}
      <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg p-3 mb-4 flex flex-wrap gap-3 items-center text-sm">
        <label className="flex items-center gap-1 text-gray-400">
          天數
          <select
            value={days}
            onChange={e => setDays(Number(e.target.value))}
            className="bg-[#2a2a4a] text-white rounded px-2 py-1"
          >
            {DAYS_OPTIONS.map(d => <option key={d} value={d}>{d} 天</option>)}
          </select>
        </label>
        <label className="flex items-center gap-1 text-gray-400">
          動作
          <select
            value={action}
            onChange={e => setAction(e.target.value)}
            className="bg-[#2a2a4a] text-white rounded px-2 py-1"
          >
            {ACTION_OPTIONS.map(a => (
              <option key={a} value={a}>{a || '全部'}</option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-1 text-gray-400">
          新評等
          <select
            value={newRating}
            onChange={e => setNewRating(e.target.value)}
            className="bg-[#2a2a4a] text-white rounded px-2 py-1"
          >
            {RATING_OPTIONS.map(r => (
              <option key={r} value={r}>{r || '全部'}</option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-1 text-gray-400">
          漲幅 ≥
          <input
            type="number"
            inputMode="decimal"
            placeholder="%"
            value={minUpsideInput}
            onChange={e => setMinUpsideInput(e.target.value)}
            className="w-20 bg-[#2a2a4a] text-white rounded px-2 py-1"
          />
          <button
            onClick={() => setMinUpside(minUpsideInput === '' ? undefined : Number(minUpsideInput))}
            className="ml-1 px-2 py-1 bg-[#7c83fd] text-white rounded text-xs"
          >
            套用
          </button>
          {minUpside !== undefined && (
            <button
              onClick={() => { setMinUpsideInput(''); setMinUpside(undefined); }}
              className="ml-1 px-2 py-1 bg-[#2a2a4a] text-gray-300 rounded text-xs"
            >
              清除
            </button>
          )}
        </label>
      </div>

      {/* 表格 */}
      <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-gray-400 border-b border-[#2a2a4a]">
              <th className="text-left p-2">評等日</th>
              <th className="text-left p-2">代號-名稱</th>
              <th className="text-left p-2">券商</th>
              <th className="text-left p-2">升降</th>
              <th className="text-left p-2">原評等</th>
              <th className="text-left p-2">新評等</th>
              <th className="text-right p-2">舊目標</th>
              <th className="text-right p-2">新目標</th>
              <th className="text-right p-2">現價</th>
              <th className="text-right p-2">漲幅</th>
            </tr>
          </thead>
          <tbody>
            {loading && (
              <tr><td colSpan={10} className="text-center text-gray-500 p-4">載入中…</td></tr>
            )}
            {err && !loading && (
              <tr><td colSpan={10} className="text-center text-red-400 p-4">{err}</td></tr>
            )}
            {!loading && !err && (data?.rows?.length ?? 0) === 0 && (
              <tr><td colSpan={10} className="text-center text-gray-500 p-4">無符合條件的評等事件</td></tr>
            )}
            {data?.rows?.map((r, i) => {
              const up = fmtUpside(r.upside_pct);
              return (
                <tr key={i} className="border-b border-[#2a2a4a]/40 hover:bg-[#2a2a4a]/30">
                  <td className="p-2 text-gray-300">{r.rating_date}</td>
                  <td
                    className="p-2 text-[#7c83fd] cursor-pointer hover:underline"
                    onClick={() => navigate(`/stock/${r.symbol}`)}
                  >
                    {r.symbol} {r.name}
                  </td>
                  <td className="p-2 text-gray-400">{r.analyst_source}</td>
                  <td className={`p-2 ${actionColor(r.action)}`}>{r.action ?? '—'}</td>
                  <td className="p-2 text-gray-400">{r.old_rating ?? '—'}</td>
                  <td className={`p-2 ${ratingColor(r.new_rating)}`}>{r.new_rating ?? '—'}</td>
                  <td className="p-2 text-right text-gray-400">{fmtTarget(r.old_target)}</td>
                  <td className="p-2 text-right text-white">{fmtTarget(r.new_target)}</td>
                  <td className="p-2 text-right text-gray-300">{fmtTarget(r.current_price)}</td>
                  <td className={`p-2 text-right ${up.cls}`}>{up.text}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="text-xs text-gray-500 mt-2">
        資料來源：鉅亨網 QFII 評等（Factset 聚合）• 顯示前 {data?.rows?.length ?? 0} / 共 {data?.total ?? 0} 筆
      </div>
    </div>
  );
}
```

- [ ] **Step 2: TS check**

```bash
docker compose exec frontend npx tsc --noEmit
```
Expected: 0 errors

- [ ] **Step 3: Commit**

```bash
git add frontend/src/pages/ForeignRatings.tsx
git commit -m "feat(analyst-ratings): add /foreign-ratings overview page"
```

---

## Task 10: Wire route + Sidebar entry

**Files:**
- Modify: `frontend/src/App.tsx`
- Modify: `frontend/src/components/Sidebar.tsx`

- [ ] **Step 1: Add route in App.tsx**

在 import 區塊加：

```tsx
import { ForeignRatings } from './pages/ForeignRatings';
```

在 `<Routes>` 內、`<Route path="/global" ... />` 之後加：

```tsx
<Route path="/foreign-ratings" element={<ForeignRatings />} />
```

- [ ] **Step 2: Add Sidebar NavLink**

在 `frontend/src/components/Sidebar.tsx` 第 47 行（`💰 資金流向` 之後）加：

```tsx
<NavLink to="/foreign-ratings" className={linkClass}>💼 外資評等</NavLink>
```

- [ ] **Step 3: Smoke test in browser**

```bash
docker compose restart frontend
```

開 `http://localhost/foreign-ratings`：
- Sidebar 看得到 `💼 外資評等`
- 頁面顯示 30 筆事件、摘要列數字正常、篩選器可動
- 點代號 → 跳到 `/stock/{symbol}`

- [ ] **Step 4: Commit**

```bash
git add frontend/src/App.tsx frontend/src/components/Sidebar.tsx
git commit -m "feat(analyst-ratings): wire /foreign-ratings route + sidebar link"
```

---

## Task 11: Integrate AnalystRatingsBlock into StockDetail

**Files:**
- Modify: `frontend/src/pages/StockDetail.tsx`

- [ ] **Step 1: Inspect current StockDetail layout**

```bash
docker compose exec frontend grep -n "EvalErrorBoundary\|籌碼\|Tab\|TabsList\|mobile" frontend/src/pages/StockDetail.tsx | head -40
```
寫下：
- 桌機「籌碼」區塊插入位置（class / 卡片包裝模式）
- 行動版 tab 列定義位置（陣列或 JSX 列表）

- [ ] **Step 2: Add import**

在 `StockDetail.tsx` 頂端 imports 加：

```tsx
import { AnalystRatingsBlock } from '../components/AnalystRatingsBlock';
```

- [ ] **Step 3: Insert desktop block**

在「籌碼」區塊渲染（`<EvalErrorBoundary>` 包住的卡片）之後、技術指標之前，加：

```tsx
<EvalErrorBoundary name="外資評等">
  <AnalystRatingsBlock symbol={symbol} />
</EvalErrorBoundary>
```
（若 `symbol` 變數名稱不同，依檔案實際命名替換。）

- [ ] **Step 4: Add mobile tab**

找到 mobile tabs 陣列（依 Step 1 觀察）。在現有 5 個 tab 之後加 `'外資'`，並在 tab content render 區塊內加對應 case：

```tsx
{activeTab === '外資' && (
  <EvalErrorBoundary name="外資評等">
    <AnalystRatingsBlock symbol={symbol} />
  </EvalErrorBoundary>
)}
```
（依檔案實際 tab state 變數命名替換。）

- [ ] **Step 5: TS check + smoke test**

```bash
docker compose exec frontend npx tsc --noEmit
```

開 `http://localhost/stock/2330` 桌機 + 行動 viewport：
- 桌機看得到「💼 外資評等（近 180 天）」卡片
- 行動版「外資」tab 可切換、內容正確
- 無評等的股票（如 9999）顯示 empty state，不噴錯

- [ ] **Step 6: Commit**

```bash
git add frontend/src/pages/StockDetail.tsx
git commit -m "feat(analyst-ratings): integrate ratings block into StockDetail (desktop + mobile)"
```

---

## Task 12: Documentation

**Files:**
- Modify: `.claude/db.md`
- Modify: `CLAUDE.md`

- [ ] **Step 1: Add analyst_ratings section to db.md**

在 `.claude/db.md` 既有 7 個 table 之後加：

```markdown
### `analyst_ratings`（外資評等）

| 欄位 | 型別 | 說明 |
|---|---|---|
| `id` | INTEGER PK | |
| `rating_date` | DATE NOT NULL | 評等日 |
| `symbol` | VARCHAR(10) NOT NULL | 股票代號 |
| `analyst_source` | VARCHAR(20) NOT NULL | 來源（目前固定 `'Factset'`） |
| `action` | VARCHAR(10) | 升 / 降 / 重申 / 初評；可 NULL（鉅亨網來源常空） |
| `old_rating` | VARCHAR(20) | 原評等：強力買進 / 買進 / 加碼 / 觀望 / 中立 / 減碼 / 賣出；可 NULL |
| `new_rating` | VARCHAR(20) | 新評等；同上；可 NULL |
| `old_target` | FLOAT | 舊目標價 TWD；可 NULL |
| `new_target` | FLOAT | 新目標價 TWD；可 NULL |
| `fetched_at` | DATETIME NOT NULL | 抓取時間（UTC） |

**Constraints**：`UNIQUE(rating_date, symbol, analyst_source)`

**Indexes**：`idx_analyst_ratings_date(rating_date DESC)`、`idx_analyst_ratings_symbol(symbol)`

**設計重點**：
- 事件流 table — 一股可多筆，與 `stocks` 一對多
- 不存「現價」「漲跌空間」，這些是查詢時 JOIN `stock_prices` 算的衍生值
- 來源欄保留，未來可加入 MoneyDJ / 個別券商
- 鉅亨網 ratediff.aspx 為 Factset 聚合，**不顯示個別券商**
```

- [ ] **Step 2: Update CLAUDE.md anti-scraping section**

在 `CLAUDE.md` 「反爬蟲 / 外部 API」段落（line 105 附近）加一條：

```
- 鉅亨網 ratediff.aspx（QFII 評等）：curl_cffi chrome120 即可繞過，每日 1 次 GET 拿
  到近 7 天 30 筆事件，無分頁、無 viewstate。Parser 在 `backend/data/fetcher_cnyes.py`。
  若連續 N 天 sync_logs 顯示 `status='skipped' error='empty'`，代表鉅亨網改版，
  需檢視 HTML 結構並更新 parser column indices。
```

- [ ] **Step 3: Commit**

```bash
git add .claude/db.md CLAUDE.md
git commit -m "docs(analyst-ratings): document analyst_ratings table + cnyes scraping notes"
```

---

## Task 13: Full verification

- [ ] **Step 1: Run full backend test suite**

```bash
docker compose exec backend pytest backend/tests/ -v
```
Expected: 全部 PASS，無 regression。

- [ ] **Step 2: TS / frontend smoke**

```bash
docker compose exec frontend npx tsc --noEmit
```
Expected: 0 errors

- [ ] **Step 3: End-to-end UI checklist**

開 `http://localhost`，逐項勾選：

- [ ] Sidebar 顯示 `💼 外資評等`
- [ ] 點進 `/foreign-ratings` → 看到摘要列、篩選器、表格（≥10 筆）
- [ ] 切換天數 1 / 7 / 14 / 30 / 90 → 表格 reload
- [ ] 篩選 action=升 → 只剩升評筆
- [ ] 套用「漲幅 ≥ 15」→ 過濾結果正確
- [ ] 點任一代號 → 跳轉到該股 `/stock/{sym}`
- [ ] StockDetail 桌機「籌碼」下方有「💼 外資評等」卡片
- [ ] StockDetail 行動版（DevTools 縮窄）「外資」tab 可切
- [ ] 無評等股票（如 1101）顯示「目前無外資評等資料」空狀態而非錯誤
- [ ] 既有頁面（Scanner / Watchlist / Detail 其他區塊）功能不受影響

- [ ] **Step 4: Verify scheduler will fire**

```bash
docker compose exec backend python -c "
from backend.scheduler import _scheduler
for j in _scheduler.get_jobs():
    if j.id == 'analyst_ratings':
        print(j.id, '->', j.next_run_time)
"
```
Expected: 印出下一次 18:00 台北時間。

- [ ] **Step 5: Sync log sanity check**

```bash
docker compose exec backend python -c "
from sqlalchemy import text
from backend.database import engine
with engine.connect() as c:
    for r in c.execute(text(\"SELECT sync_type, status, records, error_msg, finished_at FROM sync_logs WHERE sync_type='analyst_ratings' ORDER BY id DESC LIMIT 5\")):
        print(r)
"
```
Expected: 看到至少 1 筆 `success` 紀錄、records 在 20–35。

---

## Done criteria

- 所有 13 個 Task 的測試與驗證步驟皆通過
- `pytest backend/tests/` 全綠
- `tsc --noEmit` 0 errors
- `/foreign-ratings` 視覺呈現符合 spec 表格 layout
- `/stock/2330` 桌機 + 行動版皆看得到外資評等區塊
- DB 中 `analyst_ratings` 至少 20 筆資料
- Scheduler 顯示 `analyst_ratings` job、下次執行時間正確
