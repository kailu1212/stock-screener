"""Treemap services + endpoint 測試。"""
from datetime import date

import pytest

from backend.models import Stock, StockPrice, StockTag


@pytest.fixture
def seed_prices(db_session):
    """種 3 個交易日 (2026-06-01, 06-02, 06-03)，3 檔股票。"""
    db_session.add(Stock(symbol="2330", name="台積電", paid_capital=2593.0))
    db_session.add(Stock(symbol="2454", name="聯發科", paid_capital=160.0))
    db_session.add(Stock(symbol="3008", name="大立光", paid_capital=13.4))
    for d, prices in [
        (date(2026, 6, 1), {"2330": 1000, "2454": 1300, "3008": 2500}),
        (date(2026, 6, 2), {"2330": 1010, "2454": 1320, "3008": 2480}),
        (date(2026, 6, 3), {"2330": 1050, "2454": 1280, "3008": 2550}),
    ]:
        for sym, c in prices.items():
            db_session.add(StockPrice(symbol=sym, date=d, close=c))
    db_session.flush()


def test_latest_trading_day(seed_prices, db_session):
    from backend.services.treemap import latest_trading_day
    assert latest_trading_day(db_session) == date(2026, 6, 3)


@pytest.fixture
def seed_long_calendar(db_session):
    """種 350 個連續工作日 (週一到週五)，2025-01-02 起，每天每檔有 close=100。"""
    db_session.add(Stock(symbol="9999", name="測試", paid_capital=10.0))
    from datetime import timedelta
    d = date(2025, 1, 2)
    added = 0
    while added < 350:
        if d.weekday() < 5:  # 週一~週五
            db_session.add(StockPrice(symbol="9999", date=d, close=100.0))
            added += 1
        d += timedelta(days=1)
    db_session.flush()


def test_period_start_1d_returns_prev_trading_day(seed_long_calendar, db_session):
    from backend.services.treemap import period_start, latest_trading_day
    end = latest_trading_day(db_session)
    # 上一個工作日（跳過週末）
    from datetime import timedelta
    expected = end - timedelta(days=1)
    while expected.weekday() >= 5:
        expected -= timedelta(days=1)
    assert period_start("1d", end, db_session) == expected


def test_period_start_1w_is_5_trading_days_back(seed_long_calendar, db_session):
    from backend.services.treemap import period_start, latest_trading_day
    end = latest_trading_day(db_session)
    # T-5 交易日，350 個都是工作日且連續 → 5 個工作日前
    from datetime import timedelta
    expected = end
    skipped = 0
    while skipped < 5:
        expected -= timedelta(days=1)
        if expected.weekday() < 5:
            skipped += 1
    assert period_start("1w", end, db_session) == expected


def test_period_start_1m_is_20_trading_days_back(seed_long_calendar, db_session):
    from backend.services.treemap import period_start, latest_trading_day
    end = latest_trading_day(db_session)
    result = period_start("1m", end, db_session)
    # 確認 result 與 end 中間正好有 20 個交易日（含 result 不含 end）
    n = db_session.execute(
        __import__('sqlalchemy').text(
            "SELECT COUNT(DISTINCT date) FROM stock_prices WHERE date > :s AND date <= :e"
        ),
        {"s": result, "e": end},
    ).scalar()
    assert n == 20


def test_period_start_ytd_is_first_trading_day_of_year(seed_long_calendar, db_session):
    from backend.services.treemap import period_start, latest_trading_day
    end = latest_trading_day(db_session)
    result = period_start("ytd", end, db_session)
    assert result.year == end.year
    # 確認 result 之前同年內無更早的交易日
    from sqlalchemy import text as sa_text
    earlier = db_session.execute(
        sa_text(
            "SELECT MIN(date) FROM stock_prices "
            "WHERE date >= :y0101 AND date <= :e"
        ),
        {"y0101": date(end.year, 1, 1), "e": end},
    ).scalar()
    if isinstance(earlier, str):
        earlier = date.fromisoformat(earlier)
    assert result == earlier


def test_period_start_invalid_raises(seed_long_calendar, db_session):
    from backend.services.treemap import period_start, latest_trading_day
    end = latest_trading_day(db_session)
    with pytest.raises(ValueError):
        period_start("99x", end, db_session)
