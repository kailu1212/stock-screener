# Phase 1: Tag 系統基礎建設 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 建立 tag 維運機制（schema + CLI + alias）並補齊 OTC paid_capital，為 Phase 2 Treemap API 鋪路。

**Architecture:**
- DB 層加 `stocks.tags_locked` + `stock_tags.source/updated_at` + 新 `tag_aliases` 表
- Business logic 抽到 `backend/services/tag_admin_service.py`（方便測試）
- `scripts/tag_admin.py` 用 argparse 包薄殼，呼叫 service
- 修改 `build_supply_chain_data.py` 套用雙層保護機制（lock + source）
- 擴展 `fetcher_twse.py` 加 TPEx 抓取

**Tech Stack:** Python 3.11, SQLAlchemy 2.x, FastAPI, pytest, SQLite

## Global Constraints

- 所有寫入路徑（CLI、LLM 批次）必須先過 `normalize_tag()`
- CLI 寫入皆 `source='manual'`；LLM 批次寫入 `source='llm'`
- 破壞性寫入操作（add/remove/edit/alias merge）預設要求 `y/N` 確認，可用 `--yes` 略過。
  lock/unlock toggle 是可逆元資料切換，不需 confirm。
- 全指令支援 `--dry-run`（`--dry-run` 與 `--yes` 用 argparse `parents=[common]`
  共用，旗標可放在 subcommand 前或後皆能被識別）
- 變更要寫 `sync_logs`（`sync_type='tag_admin'`，VARCHAR(20) 限制）
- 程式碼註解、log 訊息、CLI 提示一律繁體中文
- 不可在執行階段呼叫 `git push`
- 所有 DB 動作前確認 `docker compose ps` 三個 container 都 Up
- DB schema 改動同步更新 `backend/models.py` 與 `.claude/context/db.md`
- Migration 改動先備份：`docker compose cp backend:/data/stock_screener.db ./backup-YYYYMMDD.db`

## Spec Reference

`docs/superpowers/specs/2026-06-19-concept-stock-treemap-design.md` § 3, § 4, § 5, § 6

---

## File Structure

### Create
- `scripts/migrate_tag_system.py` — Schema migration script（含備份提示）
- `backend/services/tag_normalize.py` — Alias normalize 函式
- `backend/services/tag_admin_service.py` — CRUD business logic（add/remove/edit/lock/unlock/alias_*）
- `scripts/tag_admin.py` — argparse CLI 入口
- `backend/tests/test_tag_normalize.py`
- `backend/tests/test_tag_admin_service.py`
- `backend/tests/test_supply_chain_lock_skip.py`
- `backend/tests/test_tpex_fetcher.py`

### Modify
- `backend/models.py` — 加 `Stock.tags_locked`、`StockTag.source/updated_at`、新增 `TagAlias` model
- `.claude/context/db.md` — Schema 文件同步
- `scripts/build_supply_chain_data.py` — LLM 重跑邏輯加入雙層保護
- `backend/data/fetcher_twse.py` — 新增 `fetch_tpex_company_info()`
- `backend/data/sync.py` — `sync_company_info` 整合 TPEx

---

## Task 1: Schema Migration + ORM + Docs

**Files:**
- Create: `scripts/migrate_tag_system.py`
- Modify: `backend/models.py:8` (Stock), `backend/models.py:139` (StockTag), 新增 TagAlias model
- Modify: `.claude/context/db.md`

**Interfaces:**
- Produces:
  - `Stock.tags_locked: Mapped[int]` (0/1)
  - `StockTag.source: Mapped[str]` ('llm'/'manual')
  - `StockTag.updated_at: Mapped[Optional[datetime]]`
  - `TagAlias(alias: str PK, canonical: str, created_at: datetime)`

- [ ] **Step 1: 備份正式 DB**

```bash
docker compose cp backend:/data/stock_screener.db ./backup-tag-system-$(date +%Y%m%d).db
ls -lh ./backup-tag-system-*.db
```

預期輸出：應該看到 ~30MB 左右的備份檔。

- [ ] **Step 2: 寫 migration script**

建立 `scripts/migrate_tag_system.py`：

```python
"""Tag 系統 Phase 1 migration: 加欄位 + 新表。
Idempotent — 重跑安全（PRAGMA 檢查欄位存在）。

執行：
    docker compose exec backend python scripts/migrate_tag_system.py
"""
from __future__ import annotations

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from sqlalchemy import text
from backend.database import engine


def has_column(conn, table: str, column: str) -> bool:
    rows = conn.execute(text(f"PRAGMA table_info({table})")).fetchall()
    return any(r[1] == column for r in rows)


def has_table(conn, table: str) -> bool:
    r = conn.execute(
        text("SELECT name FROM sqlite_master WHERE type='table' AND name=:n"),
        {"n": table},
    ).first()
    return r is not None


def main():
    with engine.begin() as conn:
        # 1. stocks.tags_locked
        if not has_column(conn, "stocks", "tags_locked"):
            conn.execute(text(
                "ALTER TABLE stocks ADD COLUMN tags_locked INTEGER NOT NULL DEFAULT 0"
            ))
            print("✓ 新增 stocks.tags_locked")
        else:
            print("- stocks.tags_locked 已存在")

        # 2. stock_tags.source
        if not has_column(conn, "stock_tags", "source"):
            conn.execute(text(
                "ALTER TABLE stock_tags ADD COLUMN source VARCHAR(10) NOT NULL DEFAULT 'llm'"
            ))
            print("✓ 新增 stock_tags.source")
        else:
            print("- stock_tags.source 已存在")

        # 3. stock_tags.updated_at
        if not has_column(conn, "stock_tags", "updated_at"):
            conn.execute(text(
                "ALTER TABLE stock_tags ADD COLUMN updated_at DATETIME"
            ))
            print("✓ 新增 stock_tags.updated_at")
        else:
            print("- stock_tags.updated_at 已存在")

        # 4. tag_aliases 表
        if not has_table(conn, "tag_aliases"):
            conn.execute(text("""
                CREATE TABLE tag_aliases (
                    alias VARCHAR(50) PRIMARY KEY,
                    canonical VARCHAR(50) NOT NULL,
                    created_at DATETIME NOT NULL
                )
            """))
            conn.execute(text(
                "CREATE INDEX idx_tag_aliases_canonical ON tag_aliases(canonical)"
            ))
            print("✓ 建立 tag_aliases 表 + 索引")
        else:
            print("- tag_aliases 已存在")

    print("\nMigration 完成。")


if __name__ == "__main__":
    main()
```

- [ ] **Step 3: 更新 backend/models.py**

修改 `Stock` class (現在的 line 8-28)，在 `updated_at` 後加：

```python
    tags_locked: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
```

修改 `StockTag` class (現在的 line 139-147)，加兩個欄位：

```python
class StockTag(Base):
    __tablename__ = "stock_tags"
    __table_args__ = (
        UniqueConstraint("symbol", "tag"),
        Index("idx_stock_tags_tag", "tag"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(10), nullable=False)
    tag: Mapped[str] = mapped_column(String(50), nullable=False)
    source: Mapped[str] = mapped_column(String(10), nullable=False, default="llm")
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
```

在檔案末尾加新 model：

```python
class TagAlias(Base):
    __tablename__ = "tag_aliases"
    alias: Mapped[str] = mapped_column(String(50), primary_key=True)
    canonical: Mapped[str] = mapped_column(String(50), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
```

確保檔頭 import 已包含 `Integer`（檢查 line 4）。

- [ ] **Step 4: 跑 migration**

```bash
docker compose exec backend python scripts/migrate_tag_system.py
```

預期輸出：
```
✓ 新增 stocks.tags_locked
✓ 新增 stock_tags.source
✓ 新增 stock_tags.updated_at
✓ 建立 tag_aliases 表 + 索引

Migration 完成。
```

- [ ] **Step 5: 驗證 schema**

```bash
docker compose exec backend python -c "
from sqlalchemy import text
from backend.database import engine
with engine.connect() as c:
    for tbl in ['stocks', 'stock_tags', 'tag_aliases']:
        print(f'=== {tbl} ===')
        for r in c.execute(text(f'PRAGMA table_info({tbl})')).fetchall():
            print(f'  {r[1]:20s} {r[2]:20s}')
"
```

預期輸出：應該看到 `stocks.tags_locked`、`stock_tags.source`、`stock_tags.updated_at`、`tag_aliases` 三欄。

- [ ] **Step 6: 重啟 backend 確認 ORM 啟動正常**

```bash
docker compose restart backend
sleep 3
docker compose logs --tail 30 backend | grep -i "error\|exception" || echo "啟動 OK"
curl -s http://localhost/api/stocks/2330 | head -c 200
```

預期：沒有 error/exception，curl 拿得到 JSON 回應。

- [ ] **Step 7: 更新 db.md**

在 `.claude/context/db.md` 的 `stocks` table 區塊加入 `tags_locked` 欄位描述；
在 `stock_tags` table 區塊加入 `source`、`updated_at`；
新增 `tag_aliases` table section（位置：放在 `stock_tags` 之後）。

格式參考既有 table 區塊。新表段落範例：

```markdown
### `tag_aliases` — 概念股 tag 同義詞對應

| Column | Type | Note |
|---|---|---|
| `alias` | VARCHAR(50) PK | 例: `AI 伺服器` |
| `canonical` | VARCHAR(50) NOT NULL | 例: `AI伺服器` |
| `created_at` | DATETIME NOT NULL | |

INDEX(`canonical`)

> 寫入 `stock_tags` 前由 `backend/services/tag_normalize.py::normalize_tag()` 對照，
> 命中時自動換成 canonical。單向對應，禁止鏈式 (A→B→C)。
```

- [ ] **Step 8: Commit**

```bash
git add scripts/migrate_tag_system.py backend/models.py .claude/context/db.md
git commit -m "feat(tag-system): schema migration 加 tags_locked/source/aliases

- stocks.tags_locked: symbol 級 LLM lock
- stock_tags.source/updated_at: record 級保護 + audit
- 新增 tag_aliases 表處理同義詞
- migration script idempotent，重跑安全
- db.md 同步更新"
```

---

## Task 2: Alias Normalize Service

**Files:**
- Create: `backend/services/__init__.py`（若不存在）
- Create: `backend/services/tag_normalize.py`
- Create: `backend/tests/test_tag_normalize.py`

**Interfaces:**
- Consumes: `TagAlias` model from Task 1
- Produces:
  - `normalize_tag(tag: str, db: Session) -> str` — 回傳 canonical（命中 alias）或 trim 後原值
  - `find_alias_candidates(db: Session) -> list[tuple[str, str, int, int]]` — 回傳 (alias, canonical, alias_count, canonical_count) 供 suggest 用

- [ ] **Step 1: 確認 services 套件存在**

```bash
ls backend/services/ 2>/dev/null || docker compose exec backend mkdir -p backend/services
ls backend/services/__init__.py 2>/dev/null || docker compose exec backend touch backend/services/__init__.py
```

- [ ] **Step 2: 寫 failing test**

建立 `backend/tests/test_tag_normalize.py`：

```python
"""Tag normalize 服務測試。"""
from datetime import datetime, timezone

from backend.models import TagAlias, StockTag
from backend.services.tag_normalize import (
    normalize_tag,
    find_alias_candidates,
)


def test_normalize_no_alias_returns_trimmed_input(db_session):
    assert normalize_tag("  AI伺服器  ", db_session) == "AI伺服器"


def test_normalize_hits_alias_returns_canonical(db_session):
    db_session.add(TagAlias(
        alias="AI 伺服器",
        canonical="AI伺服器",
        created_at=datetime.now(timezone.utc),
    ))
    db_session.flush()
    assert normalize_tag("AI 伺服器", db_session) == "AI伺服器"


def test_normalize_alias_is_case_sensitive_and_exact(db_session):
    db_session.add(TagAlias(
        alias="ai server",
        canonical="AI伺服器",
        created_at=datetime.now(timezone.utc),
    ))
    db_session.flush()
    # 大小寫不同視為不同 alias
    assert normalize_tag("AI Server", db_session) == "AI Server"


def test_find_alias_candidates_detects_space_diff(db_session):
    # 製造同義 tag：AI伺服器 vs AI 伺服器
    db_session.add(StockTag(symbol="2330", tag="AI伺服器", source="llm"))
    db_session.add(StockTag(symbol="2454", tag="AI 伺服器", source="llm"))
    db_session.add(StockTag(symbol="3008", tag="AI 伺服器", source="llm"))
    db_session.flush()

    candidates = find_alias_candidates(db_session)
    # 應該找到一對：少格的版本（成員數較少）→ 多格版本
    assert any(
        alias == "AI 伺服器" and canonical == "AI伺服器"
        for alias, canonical, _, _ in candidates
    )


def test_find_alias_candidates_full_half_width(db_session):
    db_session.add(StockTag(symbol="2330", tag="ＡＩ伺服器", source="llm"))
    db_session.add(StockTag(symbol="2454", tag="AI伺服器", source="llm"))
    db_session.add(StockTag(symbol="3008", tag="AI伺服器", source="llm"))
    db_session.flush()
    candidates = find_alias_candidates(db_session)
    assert any(
        alias == "ＡＩ伺服器" and canonical == "AI伺服器"
        for alias, canonical, _, _ in candidates
    )
```

- [ ] **Step 3: 跑測試確認 FAIL**

```bash
docker compose exec backend pytest backend/tests/test_tag_normalize.py -v
```

預期 FAIL：`ModuleNotFoundError: No module named 'backend.services.tag_normalize'`

- [ ] **Step 4: 寫 normalize service**

建立 `backend/services/tag_normalize.py`：

```python
"""Tag alias normalize 與同義詞偵測。

所有 tag 寫入路徑都應先呼叫 normalize_tag()，避免同義詞分散到不同記錄。
"""
from __future__ import annotations

import unicodedata
from collections import defaultdict

from sqlalchemy.orm import Session

from backend.models import StockTag, TagAlias


def normalize_tag(tag: str, db: Session) -> str:
    """命中 alias 時回傳 canonical；否則回傳 trim 後的原值。

    Alias 比對為精確比對（大小寫敏感、空格敏感）— 不做模糊匹配，
    避免「AI伺服器」誤被合併到「AI伺服器散熱」。
    """
    tag = tag.strip()
    if not tag:
        return tag
    alias = db.query(TagAlias).filter_by(alias=tag).first()
    return alias.canonical if alias else tag


def _signature(tag: str) -> str:
    """產生 tag 的「同義詞簽章」：移除空格 + 半形化 + 小寫。
    兩個 tag 簽章相同代表疑似同義。
    """
    # NFKC: 全形→半形、相容字元統一化
    normalized = unicodedata.normalize("NFKC", tag)
    # 移除所有空白（含全形空格）
    normalized = "".join(c for c in normalized if not c.isspace())
    return normalized.lower()


def find_alias_candidates(
    db: Session,
) -> list[tuple[str, str, int, int]]:
    """找出疑似同義的 tag 對。

    Returns:
        list of (alias, canonical, alias_count, canonical_count)
        其中 alias 是「成員較少」的、canonical 是「成員較多」的。
        若已在 tag_aliases 表中，會被排除。
    """
    # 1. 統計每個現存 tag 的成員數
    rows = db.query(
        StockTag.tag,
        # SQLAlchemy 沒有原生 count，用 list comprehension 較直觀
    ).all()
    counts: dict[str, int] = defaultdict(int)
    for (t,) in rows:
        counts[t] += 1

    # 2. 已註冊的 alias 排除
    existing_aliases = {a.alias for a in db.query(TagAlias).all()}

    # 3. 按 signature 分群
    groups: dict[str, list[str]] = defaultdict(list)
    for t in counts:
        groups[_signature(t)].append(t)

    candidates: list[tuple[str, str, int, int]] = []
    for tags in groups.values():
        if len(tags) < 2:
            continue
        # 按成員數排序，多的當 canonical
        tags_sorted = sorted(tags, key=lambda t: counts[t], reverse=True)
        canonical = tags_sorted[0]
        for alias in tags_sorted[1:]:
            if alias in existing_aliases:
                continue
            candidates.append((alias, canonical, counts[alias], counts[canonical]))
    return candidates
```

- [ ] **Step 5: 跑測試確認 PASS**

```bash
docker compose exec backend pytest backend/tests/test_tag_normalize.py -v
```

預期：5 個測試全部 PASS。

- [ ] **Step 6: Commit**

```bash
git add backend/services/__init__.py backend/services/tag_normalize.py backend/tests/test_tag_normalize.py
git commit -m "feat(tag-system): alias normalize 服務 + 同義詞偵測

- normalize_tag(): 寫入路徑統一入口
- find_alias_candidates(): NFKC + 移除空白 + 小寫產生簽章配對
- 5 個單元測試涵蓋: 命中/未命中、空格差異、全半形"
```

---

## Task 3: Tag Admin Service (CRUD Business Logic)

**Files:**
- Create: `backend/services/tag_admin_service.py`
- Create: `backend/tests/test_tag_admin_service.py`

**Interfaces:**
- Consumes: `normalize_tag` from Task 2、`StockTag`/`Stock`/`SyncLog` models
- Produces:
  - `list_tags(symbol: str, db: Session) -> list[StockTag]`
  - `search_by_tag(tag: str, db: Session) -> list[Stock]`
  - `lock_symbol(symbol: str, db: Session) -> None`
  - `unlock_symbol(symbol: str, db: Session) -> None`
  - `add_tag(symbol: str, tag: str, db: Session, *, lock: bool = False) -> bool` (True 表示新增、False 已存在)
  - `remove_tag(symbol: str, tag: str, db: Session, *, lock: bool = False) -> bool` (True 表示刪除、False 不存在)
  - `set_tags(symbol: str, tags: list[str], db: Session, *, lock: bool = True) -> dict` (回傳 diff: {"added": [...], "removed": [...]})
  - `log_admin_action(action: str, payload: str, db: Session) -> None` — 寫 sync_logs

- [ ] **Step 1: 寫 failing test**

建立 `backend/tests/test_tag_admin_service.py`：

```python
"""Tag admin service 業務邏輯測試。"""
from datetime import datetime, timezone

import pytest
from sqlalchemy.exc import NoResultFound

from backend.models import Stock, StockTag, SyncLog, TagAlias
from backend.services.tag_admin_service import (
    list_tags, search_by_tag,
    lock_symbol, unlock_symbol,
    add_tag, remove_tag,
    set_tags,
    log_admin_action,
)


@pytest.fixture
def seed_stocks(db_session):
    db_session.add(Stock(symbol="2330", name="台積電", market="TWSE"))
    db_session.add(Stock(symbol="2454", name="聯發科", market="TWSE"))
    db_session.add(StockTag(symbol="2330", tag="晶圓代工", source="llm"))
    db_session.flush()


def test_list_tags(seed_stocks, db_session):
    tags = list_tags("2330", db_session)
    assert {t.tag for t in tags} == {"晶圓代工"}


def test_search_by_tag(seed_stocks, db_session):
    stocks = search_by_tag("晶圓代工", db_session)
    assert [s.symbol for s in stocks] == ["2330"]


def test_lock_unlock(seed_stocks, db_session):
    lock_symbol("2330", db_session)
    assert db_session.get(Stock, ("2330",)) is None  # PK is id, not symbol
    s = db_session.query(Stock).filter_by(symbol="2330").one()
    assert s.tags_locked == 1
    unlock_symbol("2330", db_session)
    s = db_session.query(Stock).filter_by(symbol="2330").one()
    assert s.tags_locked == 0


def test_lock_nonexistent_symbol_raises(db_session):
    with pytest.raises(NoResultFound):
        lock_symbol("9999", db_session)


def test_add_tag_writes_source_manual(seed_stocks, db_session):
    added = add_tag("2330", "CoWoS", db_session)
    assert added is True
    rec = db_session.query(StockTag).filter_by(symbol="2330", tag="CoWoS").one()
    assert rec.source == "manual"
    assert rec.updated_at is not None


def test_add_tag_duplicate_returns_false(seed_stocks, db_session):
    add_tag("2330", "CoWoS", db_session)
    added = add_tag("2330", "CoWoS", db_session)
    assert added is False


def test_add_tag_applies_alias(seed_stocks, db_session):
    db_session.add(TagAlias(
        alias="AI 伺服器", canonical="AI伺服器",
        created_at=datetime.now(timezone.utc),
    ))
    db_session.flush()
    add_tag("2330", "AI 伺服器", db_session)
    tags = list_tags("2330", db_session)
    assert "AI伺服器" in {t.tag for t in tags}
    assert "AI 伺服器" not in {t.tag for t in tags}


def test_add_tag_with_lock(seed_stocks, db_session):
    add_tag("2330", "新題材", db_session, lock=True)
    s = db_session.query(Stock).filter_by(symbol="2330").one()
    assert s.tags_locked == 1


def test_remove_tag(seed_stocks, db_session):
    removed = remove_tag("2330", "晶圓代工", db_session)
    assert removed is True
    assert list_tags("2330", db_session) == []


def test_remove_nonexistent_tag_returns_false(seed_stocks, db_session):
    removed = remove_tag("2330", "不存在", db_session)
    assert removed is False


def test_set_tags_replaces_all_and_locks(seed_stocks, db_session):
    diff = set_tags("2330", ["A", "B", "C"], db_session)
    assert diff == {"added": ["A", "B", "C"], "removed": ["晶圓代工"]}
    s = db_session.query(Stock).filter_by(symbol="2330").one()
    assert s.tags_locked == 1
    tags = {t.tag for t in list_tags("2330", db_session)}
    assert tags == {"A", "B", "C"}


def test_set_tags_marks_source_manual(seed_stocks, db_session):
    set_tags("2330", ["X"], db_session)
    rec = db_session.query(StockTag).filter_by(symbol="2330", tag="X").one()
    assert rec.source == "manual"


def test_log_admin_action_writes_sync_log(db_session):
    log_admin_action("add 2330 CoWoS", "source=manual", db_session)
    row = db_session.query(SyncLog).filter_by(sync_type="tag_admin").one()
    assert "add 2330 CoWoS" in (row.error_msg or "")  # 用 error_msg 欄存 payload
```

- [ ] **Step 2: 跑測試確認 FAIL**

```bash
docker compose exec backend pytest backend/tests/test_tag_admin_service.py -v
```

預期 FAIL：`ModuleNotFoundError`。

- [ ] **Step 3: 寫 service**

建立 `backend/services/tag_admin_service.py`：

```python
"""Tag admin 業務邏輯。

CLI（scripts/tag_admin.py）是這個 service 的薄殼。
所有 service 函式都不負責使用者互動（confirm prompt、stdout 印出），
這些屬於 CLI 層的責任，方便單元測試。
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session
from sqlalchemy.exc import NoResultFound

from backend.models import Stock, StockTag, SyncLog
from backend.services.tag_normalize import normalize_tag


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _get_stock(symbol: str, db: Session) -> Stock:
    stock = db.query(Stock).filter_by(symbol=symbol).first()
    if not stock:
        raise NoResultFound(f"symbol {symbol} 不存在於 stocks 表")
    return stock


def list_tags(symbol: str, db: Session) -> list[StockTag]:
    return db.query(StockTag).filter_by(symbol=symbol).order_by(StockTag.tag).all()


def search_by_tag(tag: str, db: Session) -> list[Stock]:
    tag = normalize_tag(tag, db)
    symbols = [
        s for (s,) in db.query(StockTag.symbol).filter_by(tag=tag).all()
    ]
    if not symbols:
        return []
    return db.query(Stock).filter(Stock.symbol.in_(symbols)).order_by(Stock.symbol).all()


def lock_symbol(symbol: str, db: Session) -> None:
    stock = _get_stock(symbol, db)
    stock.tags_locked = 1


def unlock_symbol(symbol: str, db: Session) -> None:
    stock = _get_stock(symbol, db)
    stock.tags_locked = 0


def add_tag(
    symbol: str,
    tag: str,
    db: Session,
    *,
    lock: bool = False,
) -> bool:
    """新增 tag，source='manual'。回傳 True 表示新增、False 代表已存在。"""
    stock = _get_stock(symbol, db)
    tag = normalize_tag(tag, db)
    if not tag:
        raise ValueError("tag 不可為空")
    if len(tag) > 50:
        raise ValueError("tag 長度超過 50 字元")

    existing = db.query(StockTag).filter_by(symbol=symbol, tag=tag).first()
    if existing:
        return False
    db.add(StockTag(symbol=symbol, tag=tag, source="manual", updated_at=_now()))
    if lock:
        stock.tags_locked = 1
    return True


def remove_tag(
    symbol: str,
    tag: str,
    db: Session,
    *,
    lock: bool = False,
) -> bool:
    """移除 tag。回傳 True 表示刪除、False 表示不存在。"""
    stock = _get_stock(symbol, db)
    tag = normalize_tag(tag, db)
    existing = db.query(StockTag).filter_by(symbol=symbol, tag=tag).first()
    if not existing:
        return False
    db.delete(existing)
    if lock:
        stock.tags_locked = 1
    return True


def set_tags(
    symbol: str,
    tags: list[str],
    db: Session,
    *,
    lock: bool = True,
) -> dict:
    """重設 symbol 的整套 tags（edit 命令使用）。預設自動 lock。

    Returns: {"added": [...], "removed": [...]}
    """
    stock = _get_stock(symbol, db)

    # Normalize + dedupe，保留順序
    seen: set[str] = set()
    normalized: list[str] = []
    for t in tags:
        n = normalize_tag(t, db)
        if not n or n in seen:
            continue
        if len(n) > 50:
            raise ValueError(f"tag '{n}' 長度超過 50 字元")
        seen.add(n)
        normalized.append(n)

    current = {t.tag for t in list_tags(symbol, db)}
    target = set(normalized)
    added = sorted(target - current)
    removed = sorted(current - target)

    # 套用變更
    if removed:
        db.query(StockTag).filter(
            StockTag.symbol == symbol,
            StockTag.tag.in_(removed),
        ).delete(synchronize_session=False)
    for t in added:
        db.add(StockTag(symbol=symbol, tag=t, source="manual", updated_at=_now()))

    if lock:
        stock.tags_locked = 1

    return {"added": added, "removed": removed}


def log_admin_action(action: str, payload: str, db: Session) -> None:
    """記錄到 sync_logs（sync_type='tag_admin'，VARCHAR(20) 限制 OK）。"""
    now = _now()
    db.add(SyncLog(
        sync_type="tag_admin",
        status="ok",
        records=None,
        error_msg=f"{action} | {payload}"[:2000],
        started_at=now,
        finished_at=now,
    ))
```

- [ ] **Step 4: 跑測試確認 PASS**

```bash
docker compose exec backend pytest backend/tests/test_tag_admin_service.py -v
```

預期：所有測試 PASS。

- [ ] **Step 5: Commit**

```bash
git add backend/services/tag_admin_service.py backend/tests/test_tag_admin_service.py
git commit -m "feat(tag-system): admin service CRUD + audit log

- list/search/lock/unlock/add/remove/set_tags
- 所有寫入路徑套 normalize_tag()，source='manual'
- set_tags 預設自動 lock（edit 場景）
- log_admin_action 寫 sync_logs，方便回溯
- 12 個單元測試"
```

---

## Task 4: Alias Admin Service

**Files:**
- Modify: `backend/services/tag_admin_service.py`（append）
- Modify: `backend/tests/test_tag_admin_service.py`（append）

**Interfaces:**
- Produces:
  - `alias_add(alias: str, canonical: str, db: Session) -> bool`
  - `alias_list(db: Session) -> list[TagAlias]`
  - `alias_merge(alias: str, canonical: str, db: Session) -> dict` — 加 alias + 把現存 alias 記錄全部 normalize 到 canonical。回傳 `{"affected_symbols": int, "deduped": int, "rewritten": int}`

- [ ] **Step 1: 寫 failing test（append 到 test 檔案）**

在 `backend/tests/test_tag_admin_service.py` 末尾加：

```python
from backend.services.tag_admin_service import (
    alias_add, alias_list, alias_merge,
)


def test_alias_add(db_session):
    ok = alias_add("AI 伺服器", "AI伺服器", db_session)
    assert ok is True
    assert alias_add("AI 伺服器", "AI伺服器", db_session) is False  # 重複


def test_alias_list(db_session):
    alias_add("a", "b", db_session)
    alias_add("c", "d", db_session)
    assert len(alias_list(db_session)) == 2


def test_alias_merge_rewrites_and_dedupes(db_session):
    db_session.add(Stock(symbol="2330", name="台積電"))
    db_session.add(Stock(symbol="2454", name="聯發科"))
    db_session.add(Stock(symbol="3008", name="大立光"))
    # 2330 已經有 canonical「AI伺服器」
    # 2454 兩個都有：canonical 跟 alias 都掛 → 合併後 alias 那筆應刪掉（避免 unique violation）
    # 3008 只有 alias，要 rewrite 成 canonical
    db_session.add(StockTag(symbol="2330", tag="AI伺服器", source="llm"))
    db_session.add(StockTag(symbol="2454", tag="AI伺服器", source="llm"))
    db_session.add(StockTag(symbol="2454", tag="AI 伺服器", source="llm"))
    db_session.add(StockTag(symbol="3008", tag="AI 伺服器", source="llm"))
    db_session.flush()

    report = alias_merge("AI 伺服器", "AI伺服器", db_session)

    assert report["affected_symbols"] == 2  # 2454 + 3008
    assert report["deduped"] == 1  # 2454 那筆 alias 是重複
    assert report["rewritten"] == 1  # 3008 從 alias 改 canonical

    # 驗證最終狀態
    tags_2454 = {t.tag for t in db_session.query(StockTag).filter_by(symbol="2454").all()}
    tags_3008 = {t.tag for t in db_session.query(StockTag).filter_by(symbol="3008").all()}
    assert tags_2454 == {"AI伺服器"}
    assert tags_3008 == {"AI伺服器"}
    # alias 表多了一筆
    assert alias_list(db_session)[0].alias == "AI 伺服器"
```

- [ ] **Step 2: 跑測試確認 FAIL**

```bash
docker compose exec backend pytest backend/tests/test_tag_admin_service.py::test_alias_add -v
```

預期 FAIL：`ImportError: cannot import name 'alias_add'`

- [ ] **Step 3: 實作 alias 函式（append 到 service）**

在 `backend/services/tag_admin_service.py` 末尾加：

```python
from backend.models import TagAlias


def alias_add(alias: str, canonical: str, db: Session) -> bool:
    """新增 alias 對應。回傳 True 表示新增、False 已存在。

    不阻止 canonical 本身也是另一個 alias（鏈式），
    但實務上 alias_merge 會在後續處理時打破鏈。
    """
    alias = alias.strip()
    canonical = canonical.strip()
    if not alias or not canonical:
        raise ValueError("alias/canonical 不可為空")
    if alias == canonical:
        raise ValueError("alias 不可等於 canonical")
    if db.query(TagAlias).filter_by(alias=alias).first():
        return False
    db.add(TagAlias(alias=alias, canonical=canonical, created_at=_now()))
    return True


def alias_list(db: Session) -> list[TagAlias]:
    return db.query(TagAlias).order_by(TagAlias.canonical, TagAlias.alias).all()


def alias_merge(alias: str, canonical: str, db: Session) -> dict:
    """加 alias + 把所有現存的 alias tag 記錄合併到 canonical。

    Returns:
        {"affected_symbols": N, "deduped": N, "rewritten": N}
    """
    alias_add(alias, canonical, db)

    # 找出所有掛 alias 的記錄
    alias_records = db.query(StockTag).filter_by(tag=alias).all()
    affected_symbols = {r.symbol for r in alias_records}

    # 哪些 symbol 已經有 canonical → 直接刪 alias 那筆（避免 unique 衝突）
    has_canonical = {
        s for (s,) in db.query(StockTag.symbol)
        .filter(StockTag.tag == canonical, StockTag.symbol.in_(affected_symbols))
        .all()
    }

    deduped = 0
    rewritten = 0
    for rec in alias_records:
        if rec.symbol in has_canonical:
            db.delete(rec)
            deduped += 1
        else:
            rec.tag = canonical
            rec.updated_at = _now()
            rewritten += 1

    return {
        "affected_symbols": len(affected_symbols),
        "deduped": deduped,
        "rewritten": rewritten,
    }
```

- [ ] **Step 4: 跑測試確認 PASS**

```bash
docker compose exec backend pytest backend/tests/test_tag_admin_service.py -v
```

預期：全部 PASS（含新加的 3 個）。

- [ ] **Step 5: Commit**

```bash
git add backend/services/tag_admin_service.py backend/tests/test_tag_admin_service.py
git commit -m "feat(tag-system): alias_add/list/merge 業務邏輯

- alias_merge 自動處理 dedupe（symbol 已有 canonical）+ rewrite
- 回傳統計報告供 CLI 印出"
```

---

## Task 5: CLI — `scripts/tag_admin.py`（基本指令）

**Files:**
- Create: `scripts/tag_admin.py`

**Interfaces:**
- Consumes: `backend.services.tag_admin_service`、`backend.database.SessionLocal`
- Produces: 可執行的 CLI（argparse）

注意：CLI 屬於 thin shell，不寫額外單元測試（service 已涵蓋）。靠手動 smoke test 驗證。

- [ ] **Step 1: 建立 CLI 框架**

建立 `scripts/tag_admin.py`：

```python
#!/usr/bin/env python3
"""Tag 維運 CLI。

業務邏輯在 backend.services.tag_admin_service，本檔負責 argparse + 互動 prompt。

用法:
    python scripts/tag_admin.py list 2330
    python scripts/tag_admin.py search "AI伺服器"
    python scripts/tag_admin.py lock 2330
    python scripts/tag_admin.py unlock 2330
    python scripts/tag_admin.py add 2330 "CoWoS" [--lock] [--yes] [--dry-run]
    python scripts/tag_admin.py remove 2330 "錯誤tag" [--lock] [--yes] [--dry-run]
    python scripts/tag_admin.py edit 2330 [--yes] [--dry-run]
    python scripts/tag_admin.py alias add "AI 伺服器" "AI伺服器"
    python scripts/tag_admin.py alias list
    python scripts/tag_admin.py alias merge "AI 伺服器" "AI伺服器" [--yes] [--dry-run]
    python scripts/tag_admin.py alias suggest [--yes]

全域旗標:
    --dry-run: 只印變更、不寫 DB
    --yes: 略過 y/N 確認
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from backend.database import SessionLocal
from backend.services import tag_admin_service as svc


def _confirm(prompt: str, auto_yes: bool) -> bool:
    if auto_yes:
        return True
    ans = input(f"{prompt} [y/N] ").strip().lower()
    return ans == "y"


def cmd_list(args, db):
    tags = svc.list_tags(args.symbol, db)
    if not tags:
        print(f"{args.symbol}: (無 tag)")
        return
    stock = db.query(svc.Stock).filter_by(symbol=args.symbol).first()
    locked = "🔒" if (stock and stock.tags_locked) else ""
    print(f"{args.symbol} {stock.name if stock else ''} {locked}")
    for t in tags:
        src_mark = "(M)" if t.source == "manual" else "    "
        print(f"  {src_mark} {t.tag}")


def cmd_search(args, db):
    stocks = svc.search_by_tag(args.tag, db)
    if not stocks:
        print(f"tag '{args.tag}' 沒有符合的個股")
        return
    print(f"tag '{args.tag}' 共 {len(stocks)} 檔:")
    for s in stocks:
        print(f"  {s.symbol} {s.name}")


def cmd_lock(args, db):
    svc.lock_symbol(args.symbol, db)
    svc.log_admin_action(f"lock {args.symbol}", "", db)
    if not args.dry_run:
        db.commit()
    print(f"✓ {args.symbol} 已 lock{' (dry-run)' if args.dry_run else ''}")


def cmd_unlock(args, db):
    svc.unlock_symbol(args.symbol, db)
    svc.log_admin_action(f"unlock {args.symbol}", "", db)
    if not args.dry_run:
        db.commit()
    print(f"✓ {args.symbol} 已 unlock{' (dry-run)' if args.dry_run else ''}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="tag_admin.py", description="Tag 維運 CLI"
    )
    p.add_argument("--dry-run", action="store_true", help="只印變更、不寫 DB")
    p.add_argument("--yes", action="store_true", help="略過確認")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("list", help="列出某 symbol 的所有 tag")
    sp.add_argument("symbol")
    sp.set_defaults(func=cmd_list)

    sp = sub.add_parser("search", help="找出某 tag 下的所有股票")
    sp.add_argument("tag")
    sp.set_defaults(func=cmd_search)

    sp = sub.add_parser("lock", help="鎖定 symbol，LLM 重跑時跳過")
    sp.add_argument("symbol")
    sp.set_defaults(func=cmd_lock)

    sp = sub.add_parser("unlock", help="解鎖 symbol")
    sp.add_argument("symbol")
    sp.set_defaults(func=cmd_unlock)

    return p


def main():
    parser = build_parser()
    args = parser.parse_args()
    db = SessionLocal()
    try:
        args.func(args, db)
    finally:
        db.close()


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: 設為可執行**

```bash
chmod +x scripts/tag_admin.py
```

- [ ] **Step 3: Smoke test — list/search/lock/unlock**

```bash
# list
docker compose exec backend python scripts/tag_admin.py list 2330
# 預期: 顯示 2330 的 5 個 tag (LLM 寫入時 source='llm'，不會印 (M))

# search
docker compose exec backend python scripts/tag_admin.py search "AI伺服器" | head -10
# 預期: 列出 187 檔 (現存 LLM 標記)

# lock + 驗證
docker compose exec backend python scripts/tag_admin.py lock 2330
docker compose exec backend python scripts/tag_admin.py list 2330
# 預期: 第二行 list 應該顯示 🔒

# unlock 還原
docker compose exec backend python scripts/tag_admin.py unlock 2330
docker compose exec backend python scripts/tag_admin.py list 2330
# 預期: 🔒 消失
```

- [ ] **Step 4: 驗證 sync_logs**

```bash
docker compose exec backend python -c "
from sqlalchemy import create_engine, text
e = create_engine('sqlite:////data/stock_screener.db')
with e.connect() as c:
    rows = c.execute(text(\"SELECT started_at, error_msg FROM sync_logs WHERE sync_type='tag_admin' ORDER BY id DESC LIMIT 5\")).fetchall()
    for r in rows: print(r)
"
```

預期：看到 lock 2330 / unlock 2330 兩筆記錄。

- [ ] **Step 5: Commit**

```bash
git add scripts/tag_admin.py
git commit -m "feat(tag-system): tag_admin.py CLI list/search/lock/unlock"
```

---

## Task 6: CLI — add/remove 命令

**Files:**
- Modify: `scripts/tag_admin.py`

- [ ] **Step 1: 加 add/remove handler**

在 `scripts/tag_admin.py` 加入 cmd_add / cmd_remove（插入在 cmd_unlock 之後）：

```python
def cmd_add(args, db):
    # 先預覽
    current = {t.tag for t in svc.list_tags(args.symbol, db)}
    target = svc.normalize_tag(args.tag, db) if False else args.tag  # 讓 service 內部 normalize
    print(f"{args.symbol} 將新增 tag: {args.tag}")
    if not _confirm("確認套用?", args.yes):
        print("取消")
        return

    added = svc.add_tag(args.symbol, args.tag, db, lock=args.lock)
    svc.log_admin_action(
        f"add {args.symbol} {args.tag}",
        f"lock={args.lock}, new={added}",
        db,
    )
    if not args.dry_run:
        db.commit()
    if added:
        print(f"✓ 已新增{' + lock' if args.lock else ''}{' (dry-run)' if args.dry_run else ''}")
    else:
        print(f"- {args.symbol} 已經有 '{args.tag}'，未變更")


def cmd_remove(args, db):
    if args.tag not in {t.tag for t in svc.list_tags(args.symbol, db)}:
        print(f"- {args.symbol} 沒有 '{args.tag}'，無需操作")
        return

    print(f"{args.symbol} 將移除 tag: {args.tag}")
    if not _confirm("確認套用?", args.yes):
        print("取消")
        return

    removed = svc.remove_tag(args.symbol, args.tag, db, lock=args.lock)
    svc.log_admin_action(
        f"remove {args.symbol} {args.tag}",
        f"lock={args.lock}",
        db,
    )
    if not args.dry_run:
        db.commit()
    if removed and not args.lock:
        print(f"✓ 已移除{' (dry-run)' if args.dry_run else ''}")
        print(
            "⚠️  LLM 下次重跑可能再加回來。如要永久阻止，"
            f"請執行: tag_admin.py lock {args.symbol}"
        )
    elif removed:
        print(f"✓ 已移除 + lock{' (dry-run)' if args.dry_run else ''}")
```

在 `build_parser()` 內 sub-parser 段加入：

```python
    sp = sub.add_parser("add", help="新增 tag（source=manual）")
    sp.add_argument("symbol")
    sp.add_argument("tag")
    sp.add_argument("--lock", action="store_true", help="加完同時 lock 此 symbol")
    sp.set_defaults(func=cmd_add)

    sp = sub.add_parser("remove", help="移除 tag")
    sp.add_argument("symbol")
    sp.add_argument("tag")
    sp.add_argument("--lock", action="store_true", help="移除同時 lock 此 symbol")
    sp.set_defaults(func=cmd_remove)
```

注意 cmd_add 中 `target = svc.normalize_tag(...) if False else args.tag` 是錯的，應該移除 — service 內部會 normalize。修改為：

```python
def cmd_add(args, db):
    current = {t.tag for t in svc.list_tags(args.symbol, db)}
    print(f"{args.symbol} 將新增 tag: {args.tag}")
    if not _confirm("確認套用?", args.yes):
        print("取消")
        return
    ...
```

- [ ] **Step 2: Smoke test**

```bash
# 加新 tag 到 2330（用 --dry-run 不動 DB）
docker compose exec backend python scripts/tag_admin.py --dry-run add 2330 "測試題材" --yes
# 預期: 顯示「將新增 tag: 測試題材」+「✓ 已新增 (dry-run)」

# 真的加，但加完馬上移除（避免污染 prod 資料）
docker compose exec backend python scripts/tag_admin.py add 2330 "測試題材" --yes
docker compose exec backend python scripts/tag_admin.py list 2330 | grep 測試題材
# 預期: (M) 測試題材

docker compose exec backend python scripts/tag_admin.py remove 2330 "測試題材" --yes
docker compose exec backend python scripts/tag_admin.py list 2330 | grep 測試 || echo "已清除"
```

- [ ] **Step 3: Commit**

```bash
git add scripts/tag_admin.py
git commit -m "feat(tag-system): tag_admin.py add/remove 命令 + 安全提示"
```

---

## Task 7: CLI — edit 命令（$EDITOR）

**Files:**
- Modify: `scripts/tag_admin.py`

- [ ] **Step 1: 加 cmd_edit**

在 `scripts/tag_admin.py` 加入：

```python
import tempfile
import subprocess


def cmd_edit(args, db):
    stock = db.query(svc.Stock).filter_by(symbol=args.symbol).first()
    if not stock:
        print(f"✗ {args.symbol} 不存在")
        return

    current = [t.tag for t in svc.list_tags(args.symbol, db)]
    template = (
        f"# {args.symbol} - {stock.name}\n"
        f"# 每行一個 tag，'#' 開頭忽略、空行忽略\n"
        f"# 儲存退出後生效，自動 lock 此檔\n"
    )
    body = template + "\n".join(current) + "\n"

    editor = os.environ.get("EDITOR", "nano")
    with tempfile.NamedTemporaryFile(
        "w+", suffix=".tags.txt", delete=False, encoding="utf-8"
    ) as f:
        f.write(body)
        tmp_path = f.name

    try:
        subprocess.run([editor, tmp_path], check=True)
        with open(tmp_path, encoding="utf-8") as f:
            new_tags = [
                line.strip() for line in f
                if line.strip() and not line.strip().startswith("#")
            ]
    finally:
        os.unlink(tmp_path)

    # 預覽 diff（service 內部不寫，先 dry-run 算）
    # 簡單做法：直接 set_tags 拿 diff，根據結果決定是否 commit
    diff = svc.set_tags(args.symbol, new_tags, db, lock=True)
    print(f"\n{args.symbol} 變更:")
    if diff["added"]:
        print(f"  + 新增: {', '.join(diff['added'])}")
    if diff["removed"]:
        print(f"  - 移除: {', '.join(diff['removed'])}")
    if not diff["added"] and not diff["removed"]:
        print("  (無變更)")
        # rollback 不必要的 lock=1 副作用
        db.rollback()
        return

    if not _confirm("確認套用?", args.yes):
        db.rollback()
        print("取消")
        return

    svc.log_admin_action(
        f"edit {args.symbol}",
        f"added={diff['added']}, removed={diff['removed']}",
        db,
    )
    if args.dry_run:
        db.rollback()
        print(f"✓ 已套用 (dry-run, 未寫入)")
    else:
        db.commit()
        print(f"✓ 已套用 + lock")
```

在 `build_parser()` 加：

```python
    sp = sub.add_parser("edit", help="編輯整檔 tags（$EDITOR），自動 lock")
    sp.add_argument("symbol")
    sp.set_defaults(func=cmd_edit)
```

- [ ] **Step 2: Smoke test**

```bash
# 設個簡單 editor 避免 vim 卡住
EDITOR="sed -i '' '/# 儲存/a\\
新增測試題材' " docker compose exec -T -e EDITOR="$EDITOR" backend python scripts/tag_admin.py edit 2330 --yes
```

或更穩定的做法：直接寫一個 helper 跑互動：

```bash
# 用 ed 或 cat 確認流程，最簡單就是手動測：
docker compose exec backend python scripts/tag_admin.py edit 2330
# (在 nano/vim 中加一行「測試題材」存檔退出)
# 確認 diff 印出後 y 確認
# 接著:
docker compose exec backend python scripts/tag_admin.py list 2330
# 預期: 🔒 標記出現，新增「測試題材」(M)

# 清理
docker compose exec backend python scripts/tag_admin.py remove 2330 "測試題材" --yes
docker compose exec backend python scripts/tag_admin.py unlock 2330
```

- [ ] **Step 3: Commit**

```bash
git add scripts/tag_admin.py
git commit -m "feat(tag-system): tag_admin.py edit 命令 (\$EDITOR 整檔編輯)

- 預設用 nano，可透過 \$EDITOR 切換
- 編輯後印 diff + 互動確認
- 確認後自動 set tags_locked=1"
```

---

## Task 8: CLI — alias add/list/merge/suggest 命令

**Files:**
- Modify: `scripts/tag_admin.py`

- [ ] **Step 1: 加 alias handlers**

在 `scripts/tag_admin.py` 加：

```python
from backend.services.tag_normalize import find_alias_candidates


def cmd_alias_add(args, db):
    ok = svc.alias_add(args.alias, args.canonical, db)
    svc.log_admin_action(
        f"alias add '{args.alias}' -> '{args.canonical}'",
        f"new={ok}",
        db,
    )
    if not args.dry_run:
        db.commit()
    print(f"{'✓' if ok else '-'} alias '{args.alias}' -> '{args.canonical}'"
          f"{' (已存在)' if not ok else ''}"
          f"{' (dry-run)' if args.dry_run else ''}")


def cmd_alias_list(args, db):
    rows = svc.alias_list(db)
    if not rows:
        print("(無 alias)")
        return
    print(f"共 {len(rows)} 筆:")
    for a in rows:
        print(f"  '{a.alias}' -> '{a.canonical}'")


def cmd_alias_merge(args, db):
    print(f"將合併 '{args.alias}' -> '{args.canonical}'")
    if not _confirm("確認套用 (會 rewrite 既有 stock_tags)?", args.yes):
        print("取消")
        return
    report = svc.alias_merge(args.alias, args.canonical, db)
    svc.log_admin_action(
        f"alias merge '{args.alias}' -> '{args.canonical}'",
        str(report),
        db,
    )
    if args.dry_run:
        db.rollback()
        print(f"✓ 模擬完成 (dry-run, 未寫入)")
    else:
        db.commit()
    print(
        f"  - 影響 symbol: {report['affected_symbols']}\n"
        f"  - 移除重複: {report['deduped']}\n"
        f"  - 改寫 tag 字串: {report['rewritten']}"
    )


def cmd_alias_suggest(args, db):
    candidates = find_alias_candidates(db)
    if not candidates:
        print("沒有疑似同義 tag 對")
        return

    print(f"找到 {len(candidates)} 對疑似同義:")
    accepted = []
    for i, (alias, canonical, ac, cc) in enumerate(candidates, 1):
        prompt = (
            f"  [{i}] '{alias}' ({ac} 檔) -> '{canonical}' ({cc} 檔)?"
        )
        if _confirm(prompt, args.yes):
            accepted.append((alias, canonical))

    if not accepted:
        print("無接受項目")
        return

    print(f"\n套用 {len(accepted)} 對合併...")
    for alias, canonical in accepted:
        report = svc.alias_merge(alias, canonical, db)
        print(
            f"  '{alias}' -> '{canonical}': "
            f"symbols={report['affected_symbols']}, "
            f"dedup={report['deduped']}, rewrite={report['rewritten']}"
        )
    svc.log_admin_action(
        f"alias suggest accepted {len(accepted)} pairs",
        str(accepted)[:1500],
        db,
    )
    if args.dry_run:
        db.rollback()
        print("(dry-run 全 rollback)")
    else:
        db.commit()
```

在 `build_parser()` 加：

```python
    sp_alias = sub.add_parser("alias", help="同義詞管理")
    sub_alias = sp_alias.add_subparsers(dest="alias_cmd", required=True)

    sp = sub_alias.add_parser("add", help="新增 alias 對應")
    sp.add_argument("alias")
    sp.add_argument("canonical")
    sp.set_defaults(func=cmd_alias_add)

    sp = sub_alias.add_parser("list", help="列出所有 alias")
    sp.set_defaults(func=cmd_alias_list)

    sp = sub_alias.add_parser(
        "merge", help="加 alias + 把現存 alias 記錄全部 normalize"
    )
    sp.add_argument("alias")
    sp.add_argument("canonical")
    sp.set_defaults(func=cmd_alias_merge)

    sp = sub_alias.add_parser(
        "suggest", help="Bootstrap: 找出疑似同義 tag 對，互動確認"
    )
    sp.set_defaults(func=cmd_alias_suggest)
```

- [ ] **Step 2: Smoke test alias add/list**

```bash
docker compose exec backend python scripts/tag_admin.py --dry-run alias add "測試別名" "測試標準" --yes
# 預期: ✓ alias '測試別名' -> '測試標準' (dry-run)

# 真的加一筆，等下 suggest 用
docker compose exec backend python scripts/tag_admin.py alias add "範例別名" "範例canonical" --yes
docker compose exec backend python scripts/tag_admin.py alias list
# 預期: 看到剛加的一筆

# 清理
docker compose exec backend python -c "
from backend.database import SessionLocal
from backend.models import TagAlias
db = SessionLocal()
db.query(TagAlias).filter_by(alias='範例別名').delete()
db.commit()
db.close()
"
```

- [ ] **Step 3: Smoke test alias suggest（dry-run）**

```bash
docker compose exec backend python scripts/tag_admin.py --dry-run alias suggest --yes
```

預期：印出疑似同義對清單（如「AI 伺服器」→「AI伺服器」），全部 dry-run 不寫入。

- [ ] **Step 4: Commit**

```bash
git add scripts/tag_admin.py
git commit -m "feat(tag-system): tag_admin.py alias add/list/merge/suggest

- suggest 用 find_alias_candidates() 互動確認
- merge 印 affected/deduped/rewritten 報告"
```

---

## Task 9: 修改 build_supply_chain_data.py 套用雙層保護

**Files:**
- Modify: `scripts/build_supply_chain_data.py`
- Create: `backend/tests/test_supply_chain_lock_skip.py`

**Interfaces:**
- Consumes: `Stock.tags_locked`、`StockTag.source`、`normalize_tag`
- Produces: 重跑時不破壞 manual / locked 的記錄

- [ ] **Step 1: 找出寫入 StockTag 的點**

```bash
grep -n "StockTag" scripts/build_supply_chain_data.py
```

讀懂上下文（大約落在 LLM 結果處理區塊），記下行數。

- [ ] **Step 2: 寫 failing test**

建立 `backend/tests/test_supply_chain_lock_skip.py`：

```python
"""驗證 build_supply_chain_data 重跑時不破壞 manual / locked 記錄。

此測試直接呼叫 script 內的寫入函式（不打 LLM API），
重點是驗證雙層保護機制。
"""
from datetime import datetime, timezone

import pytest

from backend.models import Stock, StockTag


@pytest.fixture
def setup(db_session):
    db_session.add(Stock(symbol="2330", name="台積電", tags_locked=1))
    db_session.add(Stock(symbol="2454", name="聯發科", tags_locked=0))
    db_session.add(Stock(symbol="3008", name="大立光", tags_locked=0))
    # 2330: locked，有 manual tag
    db_session.add(StockTag(symbol="2330", tag="晶圓代工", source="manual"))
    db_session.add(StockTag(symbol="2330", tag="CoWoS", source="manual"))
    # 2454: 沒 lock，有 manual + llm 混合
    db_session.add(StockTag(symbol="2454", tag="手機晶片", source="manual"))
    db_session.add(StockTag(symbol="2454", tag="舊LLM tag", source="llm"))
    # 3008: 沒 lock，純 llm
    db_session.add(StockTag(symbol="3008", tag="光學鏡頭", source="llm"))
    db_session.flush()


def test_locked_symbol_keeps_all_tags(setup, db_session):
    from scripts.build_supply_chain_data import apply_llm_tags

    # 模擬 LLM 想替 2330 加上「半導體」（垃圾粗分類）
    apply_llm_tags("2330", ["半導體"], db_session)

    tags = {t.tag for t in db_session.query(StockTag).filter_by(symbol="2330").all()}
    assert tags == {"晶圓代工", "CoWoS"}  # 完全沒變


def test_unlocked_symbol_clears_old_llm_keeps_manual(setup, db_session):
    from scripts.build_supply_chain_data import apply_llm_tags

    apply_llm_tags("2454", ["新LLM tag1", "新LLM tag2"], db_session)

    tags = db_session.query(StockTag).filter_by(symbol="2454").all()
    by_source = {(t.tag, t.source) for t in tags}
    assert ("手機晶片", "manual") in by_source  # manual 保留
    assert ("新LLM tag1", "llm") in by_source
    assert ("新LLM tag2", "llm") in by_source
    assert ("舊LLM tag", "llm") not in by_source  # 舊 llm 已清


def test_llm_collision_with_manual_tag_skipped(setup, db_session):
    from scripts.build_supply_chain_data import apply_llm_tags

    # LLM 也標「手機晶片」(碰撞)
    apply_llm_tags("2454", ["手機晶片", "新tag"], db_session)

    recs = db_session.query(StockTag).filter_by(symbol="2454", tag="手機晶片").all()
    assert len(recs) == 1
    assert recs[0].source == "manual"  # 保留 manual，不變 llm


def test_alias_normalize_applied(setup, db_session):
    from scripts.build_supply_chain_data import apply_llm_tags
    from backend.models import TagAlias

    db_session.add(TagAlias(
        alias="光學模組", canonical="光學鏡頭",
        created_at=datetime.now(timezone.utc),
    ))
    db_session.flush()

    apply_llm_tags("3008", ["光學模組"], db_session)

    tags = {t.tag for t in db_session.query(StockTag).filter_by(symbol="3008").all()}
    assert tags == {"光學鏡頭"}  # 寫入時 normalize 成 canonical
```

- [ ] **Step 3: 跑測試確認 FAIL**

```bash
docker compose exec backend pytest backend/tests/test_supply_chain_lock_skip.py -v
```

預期 FAIL：`ImportError: cannot import name 'apply_llm_tags' from 'scripts.build_supply_chain_data'`

- [ ] **Step 4: 重構 build_supply_chain_data.py**

打開檔案，找出原本寫入 StockTag 的區塊（可能落在 `process_symbol` 或類似函式內）。

抽取出純函式 `apply_llm_tags(symbol, tags, db)`：

```python
# 在 scripts/build_supply_chain_data.py 適當位置加：
from datetime import datetime, timezone
from backend.models import Stock, StockTag
from backend.services.tag_normalize import normalize_tag


def apply_llm_tags(symbol: str, tags: list[str], db) -> None:
    """套用 LLM 為 symbol 生成的新 tags 到 stock_tags 表。

    雙層保護:
    1. stocks.tags_locked == 1 → 整檔跳過
    2. 不刪除 source='manual' 的記錄
    3. 不重複寫入已存在的 (symbol, tag)（manual 或同 tag）
    4. 寫入前 normalize_tag()
    """
    stock = db.query(Stock).filter_by(symbol=symbol).first()
    if not stock:
        return
    if stock.tags_locked:
        return

    # 清掉舊 llm tag
    db.query(StockTag).filter_by(symbol=symbol, source="llm").delete(
        synchronize_session=False
    )

    # 保留 manual 已有的 tags（避免新 llm 重複寫入）
    manual_tags = {
        t.tag for t in db.query(StockTag).filter_by(
            symbol=symbol, source="manual"
        ).all()
    }

    now = datetime.now(timezone.utc)
    seen: set[str] = set()
    for raw in tags:
        n = normalize_tag(raw, db)
        if not n or n in manual_tags or n in seen:
            continue
        if len(n) > 50:
            continue
        seen.add(n)
        db.add(StockTag(
            symbol=symbol, tag=n, source="llm", updated_at=now,
        ))
```

接著修改原本寫入 StockTag 的程式碼路徑，改呼叫 `apply_llm_tags(symbol, llm_result_tags, db)`，並移除舊的寫入邏輯。

> 注意：原檔案內有 `from sqlalchemy.dialects.sqlite import insert`、原本可能用 `insert(...).on_conflict_do_nothing()` 寫入。把這部份的 StockTag 寫入完全替換成上面的純函式呼叫。

- [ ] **Step 5: 跑測試確認 PASS**

```bash
docker compose exec backend pytest backend/tests/test_supply_chain_lock_skip.py -v
```

預期：4 個測試全 PASS。

- [ ] **Step 6: Smoke test — 跑 LLM 批次單檔不破壞 lock**

```bash
# 先 lock 一檔 + 加 manual tag 觀察
docker compose exec backend python scripts/tag_admin.py add 2330 "手動測試題材" --lock --yes

# 跑 LLM 處理該檔（不會打 API，因為 cache 命中或會被 lock 跳過）
docker compose exec backend python scripts/build_supply_chain_data.py --symbol 2330 --force

# 驗證手動題材還在
docker compose exec backend python scripts/tag_admin.py list 2330 | grep 手動測試題材

# 清理
docker compose exec backend python scripts/tag_admin.py remove 2330 "手動測試題材" --yes
docker compose exec backend python scripts/tag_admin.py unlock 2330
```

預期：「手動測試題材」仍在；2330 整體 tag 不被覆蓋。

- [ ] **Step 7: Commit**

```bash
git add scripts/build_supply_chain_data.py backend/tests/test_supply_chain_lock_skip.py
git commit -m "feat(tag-system): build_supply_chain 套用雙層保護機制

- 抽出純函式 apply_llm_tags()，方便單測
- locked symbol 整檔 skip
- 不刪 source='manual' 記錄
- 不重寫已存在 tag
- 寫入前 normalize_tag()
- 4 個整合測試"
```

---

## Task 10: TPEx Company Info Fetcher + Sync 整合

**Files:**
- Modify: `backend/data/fetcher_twse.py`
- Modify: `backend/data/sync.py`
- Create: `backend/tests/test_tpex_fetcher.py`

**Interfaces:**
- Produces: `fetch_tpex_company_info() -> dict[str, dict]` — 結構與 `fetch_company_info()` 相容
- Modifies: `sync_company_info()` 合併兩個來源

- [ ] **Step 1: 探查 TPEx OpenAPI endpoint**

```bash
# TPEx 公司基本資料 OpenAPI（候選清單）
curl -s "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O" | head -c 500
# 或:
curl -s "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_t187ap03_O" | head -c 500
```

選出第一個有回 JSON 且包含「實收資本額」欄位的 URL，記下實際欄位名稱（中文）。

> 若兩個都失敗，可至 <https://www.tpex.org.tw/openapi> 找對應的 endpoint。
> Fallback：若實在找不到，可改用 FinMind `TaiwanStockInfo` 並過濾 `type='otc'`。

- [ ] **Step 2: 寫 failing test**

建立 `backend/tests/test_tpex_fetcher.py`：

```python
"""TPEx 公司基本資料 fetcher 測試。"""
from unittest.mock import patch, MagicMock

from backend.data.fetcher_twse import fetch_tpex_company_info


def test_fetch_tpex_parses_paid_capital():
    sample = [
        {
            "公司代號": "8044",
            "公司名稱": "網家",
            "實收資本額": "1234567890",  # 元
            "上市日期": "1010101",
            "成立日期": "0951231",
            "董事長": "蔡明芳",
            "總經理": "陳如標",
            "發言人": "陳如標",
            "總機電話": "02-12345678",
            "住址": "台北市信義區",
            "網址": "https://24h.com.tw",
        }
    ]
    mock_resp = MagicMock()
    mock_resp.json.return_value = sample

    with patch("backend.data.fetcher_twse.requests.get", return_value=mock_resp):
        result = fetch_tpex_company_info()

    assert "8044" in result
    assert result["8044"]["paid_capital"] == pytest.approx(12.3456789, rel=1e-3)


def test_fetch_tpex_failure_returns_empty():
    with patch(
        "backend.data.fetcher_twse.requests.get",
        side_effect=Exception("network"),
    ):
        result = fetch_tpex_company_info()
    assert result == {}
```

把 `import pytest` 加到檔頭。

- [ ] **Step 3: 跑測試確認 FAIL**

```bash
docker compose exec backend pytest backend/tests/test_tpex_fetcher.py -v
```

預期 FAIL：`cannot import name 'fetch_tpex_company_info'`

- [ ] **Step 4: 實作 fetch_tpex_company_info()**

在 `backend/data/fetcher_twse.py` 末尾加（複用 `_parse_date8` 等 helper）：

```python
def fetch_tpex_company_info() -> dict[str, dict]:
    """從 TPEx OpenAPI 取得櫃買中心公司基本資料。

    Schema 與 TWSE t187ap03_L 相容，但 endpoint 與欄位名可能略異。
    """
    try:
        data = requests.get(
            # Step 1 探查結果填入正確 URL
            "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O",
            headers=_HEADERS,
            timeout=15,
        ).json()
        result = {}
        for row in data:
            code = (row.get("公司代號") or row.get("SecuritiesCompanyCode") or "").strip()
            if not code:
                continue
            capital_str = (
                row.get("實收資本額") or row.get("PaidInCapital") or ""
            ).strip()
            try:
                paid_capital = float(capital_str) / 1e8 if capital_str else None
            except ValueError:
                paid_capital = None
            result[code] = {
                "listing_date": _parse_date8(row.get("上市日期") or row.get("上櫃日期") or ""),
                "founding_date": _parse_date8(row.get("成立日期", "")),
                "chairman": (row.get("董事長") or "").strip() or None,
                "ceo": (row.get("總經理") or "").strip() or None,
                "spokesperson": (row.get("發言人") or "").strip() or None,
                "phone": (row.get("總機電話") or "").strip() or None,
                "address": (row.get("住址") or "").strip() or None,
                "paid_capital": paid_capital,
                "website": (row.get("網址") or "").strip() or None,
            }
        return result
    except Exception:
        return {}
```

- [ ] **Step 5: 跑測試確認 PASS**

```bash
docker compose exec backend pytest backend/tests/test_tpex_fetcher.py -v
```

預期：2 個測試 PASS。

- [ ] **Step 6: 整合至 sync 流程**

找到 `backend/data/sync.py` 中呼叫 `fetch_company_info()` 的地方（可能在 `sync_company_info` 函式）。

修改為合併兩個來源：

```python
from backend.data.fetcher_twse import fetch_company_info, fetch_tpex_company_info

def sync_company_info(...):
    twse = fetch_company_info()
    tpex = fetch_tpex_company_info()
    # Python dict merge：後者覆寫前者。TWSE 主板資料較完整，放後面當權威來源
    merged = {**tpex, **twse}
    # ...後續寫入 stocks 表的程式碼
```

> 注意：如 sync.py 沒有現成的 `sync_company_info`，可能寫在 `sync_stock_history` 或單獨的 init 流程中。請依實際結構 adapt。

- [ ] **Step 7: 真實跑一次 OTC sync 補資料**

```bash
docker compose exec backend python -c "
from backend.data.fetcher_twse import fetch_tpex_company_info
data = fetch_tpex_company_info()
print(f'TPEx 抓到 {len(data)} 筆')
# 印一筆 sample 確認欄位
for k, v in list(data.items())[:1]:
    print(k, v)
"
```

預期：抓到 800+ 筆，sample row 含 paid_capital。

接著跑完整 sync（呼叫實際的 sync function）：

```bash
docker compose exec backend python -c "
from backend.database import SessionLocal
from backend.data.sync import sync_company_info  # 依實際名稱調整
db = SessionLocal()
sync_company_info(db)
db.close()
"
```

- [ ] **Step 8: 驗證覆蓋率**

```bash
docker compose exec backend python -c "
from sqlalchemy import create_engine, text
e = create_engine('sqlite:////data/stock_screener.db')
with e.connect() as c:
    r = c.execute(text('SELECT market, COUNT(*) FROM stocks WHERE paid_capital IS NULL GROUP BY market')).fetchall()
    print('paid_capital is NULL 的分佈:')
    for row in r: print(f'  {row[0]}: {row[1]}')
    r = c.execute(text('SELECT COUNT(*) FROM stocks WHERE paid_capital IS NOT NULL')).first()
    print(f'有 paid_capital: {r[0]} 檔')
"
```

預期：OTC 應從 889 → 接近 0；有 paid_capital 從 1084 → 約 1973 檔。

- [ ] **Step 9: Commit**

```bash
git add backend/data/fetcher_twse.py backend/data/sync.py backend/tests/test_tpex_fetcher.py
git commit -m "feat(tag-system): 補抓 TPEx 公司基本資料

- 新增 fetch_tpex_company_info()
- sync_company_info() 合併 TWSE + TPEx 兩來源
- paid_capital 覆蓋率 1084 → ~1973 檔（含 OTC）
- 2 個 mock 測試"
```

---

## Task 11: Bootstrap — 跑 alias suggest 清乾淨同義 tag

**Files:** 無（純資料操作）

- [ ] **Step 1: 先看現況**

```bash
docker compose exec backend python scripts/tag_admin.py --dry-run alias suggest --yes | head -50
```

預期：看到一堆建議對（AI 伺服器 ↔ AI伺服器、半導體 設備 ↔ 半導體設備...）。

- [ ] **Step 2: 互動跑 suggest（真實寫入）**

```bash
docker compose exec backend python scripts/tag_admin.py alias suggest
```

逐一檢視，明顯同義就 y，邊緣 case 就 N（之後可以再單獨 alias merge）。

- [ ] **Step 3: 驗證**

```bash
docker compose exec backend python -c "
from sqlalchemy import create_engine, text
e = create_engine('sqlite:////data/stock_screener.db')
with e.connect() as c:
    aliases = c.execute(text('SELECT alias, canonical FROM tag_aliases ORDER BY canonical')).fetchall()
    print(f'共建立 {len(aliases)} 筆 alias:')
    for a in aliases[:20]:
        print(f'  {a[0]} -> {a[1]}')
    # 再印一次熱門 tag 統計
    print()
    print('當前 top 10 tag (應該不會再看到「AI伺服器」+「AI 伺服器」分開):')
    rows = c.execute(text('SELECT tag, COUNT(*) FROM stock_tags GROUP BY tag ORDER BY COUNT(*) DESC LIMIT 10')).fetchall()
    for row in rows: print(f'  {row[0]}: {row[1]} 檔')
"
```

預期：alias 表有幾筆到幾十筆對應；top 10 tag 不再出現重複版本。

- [ ] **Step 4: 不需要 commit（只動資料）**

DB 變更直接寫入 sqlite 檔，不在 git 控管下。如要保留紀錄，可手動 export alias 表（之後 Phase 2/3 用得到）：

```bash
docker compose exec backend python -c "
from backend.database import SessionLocal
from backend.models import TagAlias
import json
db = SessionLocal()
rows = [{'alias': a.alias, 'canonical': a.canonical} for a in db.query(TagAlias).all()]
print(json.dumps(rows, ensure_ascii=False, indent=2))
db.close()
" > tag_aliases_snapshot.json

# 可以選擇性加進 git
git add tag_aliases_snapshot.json
git commit -m "chore(tag-system): bootstrap alias 對應快照"
```

---

## Self-Review

### Spec coverage（對照 spec § 3-§ 6）

- [x] § 3.1 `stocks.tags_locked` → Task 1
- [x] § 3.2 `stock_tags.source/updated_at` → Task 1
- [x] § 3.3 `tag_aliases` 表 → Task 1
- [x] § 3.4 雙層保護機制（locked + manual） → Task 9 (apply_llm_tags)
- [x] § 4.1 CLI 指令清單 → Tasks 5, 6, 7, 8
- [x] § 4.2 edit 互動流程 → Task 7
- [x] § 4.3 alias normalize / source 標記 → Task 2, Task 3 (add_tag), Task 9
- [x] § 4.4 dry-run / 確認 / audit log → Tasks 3, 5, 6, 7, 8 共通
- [x] § 5.1 normalize 函式 → Task 2
- [x] § 5.2 alias suggest Bootstrap → Task 8, Task 11
- [x] § 5.3 merge 報告 → Task 4 (回傳 dict)、Task 8 (印出)
- [x] § 6 補抓 OTC paid_capital → Task 10
- [x] § 9 測試策略 → 各 Task 內含 test

### Type consistency check

- `apply_llm_tags(symbol, tags, db)` 在 Task 9 寫死簽章，Task 9 test 也用同樣簽章 ✓
- `set_tags()` 回傳 `{"added": [], "removed": []}` 與 test_tag_admin_service 一致 ✓
- `alias_merge()` 回傳 `{"affected_symbols", "deduped", "rewritten"}` Task 4/8 一致 ✓
- `normalize_tag(tag, db)` 簽章 Task 2 定義、Task 3/9 引用一致 ✓

### Placeholder scan

- Task 10 Step 1「探查 TPEx OpenAPI endpoint」屬於必要的實作前探查，不是 placeholder（spec § 6.2 已標明「待實作階段確認」，提供了候選 URL 與 fallback 方案）
- 無其他 TBD/TODO

### Phase 1 完成定義

- [ ] 所有 11 個 task 完成
- [ ] OTC paid_capital 覆蓋率 ≥ 95%
- [ ] 跑過 alias suggest，重複 tag 對清乾淨
- [ ] `pytest backend/tests/test_tag_*.py backend/tests/test_supply_chain_lock_skip.py backend/tests/test_tpex_fetcher.py` 全綠
- [ ] 2330 跑 `tag_admin.py lock 2330` 後跑 `build_supply_chain_data.py --symbol 2330` 不會被影響
