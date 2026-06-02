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
