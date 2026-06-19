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
