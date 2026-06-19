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
