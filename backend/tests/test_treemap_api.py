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


@pytest.fixture
def seed_tagged(db_session):
    """種 2 個 tag、5 檔股票、2 個交易日，數字易於手算驗證。

    market_cap_億元 = paid_capital × close / 10
    """
    # AI伺服器: 3 檔
    db_session.add(Stock(symbol="2330", name="台積電", paid_capital=2593.0))
    db_session.add(Stock(symbol="2454", name="聯發科", paid_capital=160.0))
    db_session.add(Stock(symbol="3231", name="緯創", paid_capital=290.0))
    # 光學鏡頭: 2 檔（會被 min_members=3 過濾掉）
    db_session.add(Stock(symbol="3008", name="大立光", paid_capital=13.4))
    db_session.add(Stock(symbol="3406", name="玉晶光", paid_capital=10.0))

    db_session.add(StockTag(symbol="2330", tag="AI伺服器", source="llm"))
    db_session.add(StockTag(symbol="2454", tag="AI伺服器", source="llm"))
    db_session.add(StockTag(symbol="3231", tag="AI伺服器", source="llm"))
    db_session.add(StockTag(symbol="3008", tag="光學鏡頭", source="llm"))
    db_session.add(StockTag(symbol="3406", tag="光學鏡頭", source="llm"))

    # 起點 (2026-06-01) close 與 終點 (2026-06-02) close
    prices = {
        date(2026, 6, 1): {
            "2330": 1000.0, "2454": 1300.0, "3231": 100.0,
            "3008": 2500.0, "3406": 500.0,
        },
        date(2026, 6, 2): {
            "2330": 1100.0,  # +10%
            "2454": 1430.0,  # +10%
            "3231": 105.0,   # +5%
            "3008": 2750.0,  # +10%
            "3406": 525.0,   # +5%
        },
    }
    for d, ps in prices.items():
        for sym, c in ps.items():
            db_session.add(StockPrice(symbol=sym, date=d, close=c))
    db_session.flush()


def test_calc_treemap_market_cap_weighted_return(seed_tagged, db_session):
    from backend.services.treemap import calc_treemap
    result = calc_treemap(
        start_date=date(2026, 6, 1),
        end_date=date(2026, 6, 2),
        min_members=1,
        db=db_session,
    )
    # 應包含 2 個 tag
    by_tag = {r["tag"]: r for r in result}
    assert set(by_tag) == {"AI伺服器", "光學鏡頭"}

    ai = by_tag["AI伺服器"]
    # member_count
    assert ai["member_count"] == 3
    # market_cap_億元: 2330 = 2593*1100/10 = 285230;
    #                  2454 = 160*1430/10 = 22880;
    #                  3231 = 290*105/10 = 3045
    expected_total = 2593 * 1100 / 10 + 160 * 1430 / 10 + 290 * 105 / 10
    assert ai["total_market_cap"] == pytest.approx(expected_total, rel=1e-4)
    # weighted_return: 2330 (+10%) 權重 285230 / 311155 ≈ 0.9167
    #                  2454 (+10%) 權重 22880 / 311155 ≈ 0.0735
    #                  3231 (+5%) 權重 3045 / 311155 ≈ 0.00978
    # ≈ 0.9167*10 + 0.0735*10 + 0.00978*5 ≈ 9.951%
    expected_ret = (
        0.10 * (2593 * 1100 / 10) +
        0.10 * (160 * 1430 / 10) +
        0.05 * (290 * 105 / 10)
    ) / expected_total * 100
    assert ai["return_pct"] == pytest.approx(expected_ret, rel=1e-4)


def test_calc_treemap_top_holdings_sorted_by_weight(seed_tagged, db_session):
    from backend.services.treemap import calc_treemap
    result = calc_treemap(
        start_date=date(2026, 6, 1),
        end_date=date(2026, 6, 2),
        min_members=1,
        db=db_session,
    )
    ai = next(r for r in result if r["tag"] == "AI伺服器")
    # top_holdings 應該按市值權重由大到小：2330 > 2454 > 3231
    syms = [h["symbol"] for h in ai["top_holdings"]]
    assert syms == ["2330", "2454", "3231"]
    # weight = market_cap / total_market_cap，應該 sum ≈ 1.0（因為只 3 檔全列）
    assert ai["top_holdings"][0]["weight"] > ai["top_holdings"][1]["weight"]


def test_calc_treemap_min_members_filter(seed_tagged, db_session):
    from backend.services.treemap import calc_treemap
    result = calc_treemap(
        start_date=date(2026, 6, 1),
        end_date=date(2026, 6, 2),
        min_members=3,
        db=db_session,
    )
    tags = [r["tag"] for r in result]
    # 光學鏡頭只有 2 檔，被過濾掉
    assert tags == ["AI伺服器"]


def test_calc_treemap_skips_missing_paid_capital(db_session):
    """paid_capital IS NULL 的成員不納入加權，但仍計入 member_count。"""
    from backend.services.treemap import calc_treemap
    db_session.add(Stock(symbol="A", name="A", paid_capital=100.0))
    db_session.add(Stock(symbol="B", name="B", paid_capital=None))  # 無資本
    db_session.add(StockTag(symbol="A", tag="T", source="llm"))
    db_session.add(StockTag(symbol="B", tag="T", source="llm"))
    db_session.add(StockPrice(symbol="A", date=date(2026, 6, 1), close=100.0))
    db_session.add(StockPrice(symbol="A", date=date(2026, 6, 2), close=110.0))
    db_session.add(StockPrice(symbol="B", date=date(2026, 6, 1), close=50.0))
    db_session.add(StockPrice(symbol="B", date=date(2026, 6, 2), close=55.0))
    db_session.flush()

    result = calc_treemap(
        start_date=date(2026, 6, 1),
        end_date=date(2026, 6, 2),
        min_members=1,
        db=db_session,
    )
    t = next(r for r in result if r["tag"] == "T")
    assert t["member_count"] == 2  # 計入兩檔
    # 但 total_market_cap 只有 A 貢獻
    assert t["total_market_cap"] == pytest.approx(100 * 110 / 10, rel=1e-4)
    # 加權 return 只看 A，= +10%
    assert t["return_pct"] == pytest.approx(10.0, rel=1e-4)


def test_list_tag_stocks_returns_members_sorted_by_market_cap(seed_tagged, db_session):
    from backend.services.treemap import list_tag_stocks
    result = list_tag_stocks(
        tag="AI伺服器",
        start_date=date(2026, 6, 1),
        end_date=date(2026, 6, 2),
        db=db_session,
    )
    # 3 個成員，市值由大到小：2330 > 2454 > 3231
    assert [r["symbol"] for r in result] == ["2330", "2454", "3231"]
    # close = close_end（最新收盤），return_pct = (end-start)/start*100
    r2330 = result[0]
    assert r2330["close"] == 1100.0
    assert r2330["return_pct"] == pytest.approx(10.0, rel=1e-4)
    # market_cap_億元 = 2593 * 1100 / 10
    assert r2330["market_cap"] == pytest.approx(2593 * 1100 / 10, rel=1e-4)
    assert r2330["name"] == "台積電"


def test_list_tag_stocks_includes_members_with_null_paid_capital(db_session):
    """缺 paid_capital 的成員仍出現在清單，market_cap=None。"""
    from backend.services.treemap import list_tag_stocks
    db_session.add(Stock(symbol="X", name="X", paid_capital=None))
    db_session.add(StockTag(symbol="X", tag="Z", source="llm"))
    db_session.add(StockPrice(symbol="X", date=date(2026, 6, 1), close=10.0))
    db_session.add(StockPrice(symbol="X", date=date(2026, 6, 2), close=11.0))
    db_session.flush()

    result = list_tag_stocks(
        tag="Z",
        start_date=date(2026, 6, 1),
        end_date=date(2026, 6, 2),
        db=db_session,
    )
    assert len(result) == 1
    r = result[0]
    assert r["symbol"] == "X"
    assert r["market_cap"] is None
    assert r["close"] == 11.0
    assert r["return_pct"] == pytest.approx(10.0, rel=1e-4)


def test_list_tag_stocks_empty_for_unknown_tag(seed_tagged, db_session):
    from backend.services.treemap import list_tag_stocks
    result = list_tag_stocks(
        tag="不存在的tag",
        start_date=date(2026, 6, 1),
        end_date=date(2026, 6, 2),
        db=db_session,
    )
    assert result == []


def test_treemap_endpoint_returns_aggregated_tags(seed_tagged, client):
    resp = client.get("/market/treemap?period=1d&min_members=1")
    assert resp.status_code == 200
    body = resp.json()
    assert body["period"] == "1d"
    assert body["as_of"] == "2026-06-02"
    tags = body["tags"]
    # 依 total_market_cap 排序：AI伺服器（市值合 ≈ 31 萬億元級） > 光學鏡頭
    assert tags[0]["tag"] == "AI伺服器"
    assert tags[0]["member_count"] == 3
    # top_holdings 結構
    assert "top_holdings" in tags[0]
    assert isinstance(tags[0]["top_holdings"], list)


def test_treemap_endpoint_min_members_filter(seed_tagged, client):
    resp = client.get("/market/treemap?period=1d&min_members=3")
    assert resp.status_code == 200
    tags = resp.json()["tags"]
    # 光學鏡頭被過濾
    assert [t["tag"] for t in tags] == ["AI伺服器"]


def test_treemap_endpoint_invalid_period_returns_400(seed_tagged, client):
    resp = client.get("/market/treemap?period=lol&min_members=1")
    assert resp.status_code == 400
    assert "period" in resp.json()["detail"]


def test_treemap_endpoint_default_min_members_is_5(seed_tagged, client):
    """default min_members=5 應該濾掉 3 檔的 AI伺服器 + 2 檔的光學鏡頭。"""
    resp = client.get("/market/treemap?period=1d")
    assert resp.status_code == 200
    assert resp.json()["tags"] == []


def test_stocks_drill_down_returns_tag_members(seed_tagged, client):
    resp = client.get("/stocks?tag=AI伺服器&period=1d")
    assert resp.status_code == 200
    body = resp.json()
    assert body["tag"] == "AI伺服器"
    assert body["period"] == "1d"
    assert body["as_of"] == "2026-06-02"
    syms = [s["symbol"] for s in body["stocks"]]
    assert syms == ["2330", "2454", "3231"]


def test_stocks_drill_down_unknown_tag_returns_empty_list(seed_tagged, client):
    resp = client.get("/stocks?tag=不存在&period=1d")
    assert resp.status_code == 200
    assert resp.json()["stocks"] == []


def test_stocks_drill_down_requires_tag_param(seed_tagged, client):
    """不帶 tag 應該回 422（FastAPI 對 required query param 的標準回應）。"""
    resp = client.get("/stocks?period=1d")
    assert resp.status_code == 422


def test_stocks_drill_down_invalid_period_returns_400(seed_tagged, client):
    resp = client.get("/stocks?tag=AI伺服器&period=zzz")
    assert resp.status_code == 400
