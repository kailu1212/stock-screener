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
    alias_add, alias_list, alias_merge,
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
