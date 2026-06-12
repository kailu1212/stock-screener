# backend/tests/test_models.py
from backend.models import Stock, StockPrice, Fundamental, Chip, Watchlist, SyncLog
from datetime import date, datetime, timezone

def test_stock_model(db_session):
    stock = Stock(symbol="2330", name="台積電", market="TWSE", industry="半導體")
    db_session.add(stock)
    db_session.flush()
    assert db_session.query(Stock).filter_by(symbol="2330").first() is not None

def test_stock_price_model(db_session):
    price = StockPrice(symbol="2330", date=date(2026, 6, 1), open=940.0, high=960.0, low=935.0, close=950.0, volume=25000000)
    db_session.add(price)
    db_session.flush()
    result = db_session.query(StockPrice).filter_by(symbol="2330").first()
    assert result.close == 950.0

def test_sync_log_model(db_session):
    log = SyncLog(sync_type="prices", status="success", records=100, started_at=datetime.now(timezone.utc), finished_at=datetime.now(timezone.utc))
    db_session.add(log)
    db_session.flush()
    assert db_session.query(SyncLog).filter_by(sync_type="prices").first() is not None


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


def test_stock_supply_chain_has_ai_summary_fields(db_session):
    from datetime import datetime
    from backend.models import StockSupplyChain

    record = StockSupplyChain(
        symbol="TEST1",
        asset_type="stock",
        competitive_advantage="液冷散熱模組整合 CDU 系統，可承載 1 kW/L 熱密度。",
        investment_thesis="AI 伺服器水冷規格升級帶動單機 ASP 從 USD 200 提升至 USD 600。",
        risk_factor="客戶若改採其他散熱方案，產線轉換需 6 個月。",
        generated_at=datetime.utcnow(),
        model_version="qwen/qwen3.5-122b-a10b",
    )
    db_session.add(record)
    db_session.flush()

    fetched = db_session.query(StockSupplyChain).filter_by(symbol="TEST1").one()
    assert fetched.competitive_advantage.startswith("液冷")
    assert fetched.investment_thesis.startswith("AI 伺服器")
    assert fetched.risk_factor.startswith("客戶")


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
