# backend/tests/test_facts.py
from datetime import date, timedelta
import pytest
from backend.models import Stock, Fundamental, Chip, StockSupplyChain
from backend.llm.facts import gather_facts


@pytest.fixture
def stock_with_facts(db_session):
    db_session.add(Stock(symbol="3017", name="奇鋐", industry="電子零組件", market="TWSE"))
    db_session.add(StockSupplyChain(
        symbol="3017", asset_type="stock", tags=["AI Server", "液冷"],
        generated_at=__import__("datetime").datetime.utcnow(),
    ))
    db_session.add(Fundamental(symbol="3017", period="2026-04", revenue_yoy=45.2))
    db_session.add(Fundamental(symbol="3017", period="2026-03", revenue_yoy=30.1))
    today = date.today()
    for i in range(5):
        db_session.add(Chip(symbol="3017", date=today - timedelta(days=i), foreign_net=1000))
    db_session.add(Chip(symbol="3017", date=today - timedelta(days=5), foreign_net=-500))
    db_session.flush()


def test_gather_facts_returns_expected_fields(db_session, stock_with_facts):
    facts = gather_facts(db_session, "3017")
    assert facts is not None
    assert facts["symbol"] == "3017"
    assert facts["name"] == "奇鋐"
    assert facts["industry"] == "電子零組件"
    assert facts["tags"] == ["AI Server", "液冷"]
    assert facts["latest_revenue_yoy"] == 45.2
    assert facts["foreign_buy_streak"] == 5
    assert facts["market"] == "TWSE"


def test_gather_facts_unknown_symbol_returns_none(db_session):
    assert gather_facts(db_session, "9999") is None


def test_gather_facts_no_supply_chain_record(db_session):
    db_session.add(Stock(symbol="2330", name="台積電", industry="半導體業"))
    db_session.flush()
    facts = gather_facts(db_session, "2330")
    assert facts is not None
    assert facts["tags"] == []
    assert facts["latest_revenue_yoy"] is None
    assert facts["foreign_buy_streak"] == 0
