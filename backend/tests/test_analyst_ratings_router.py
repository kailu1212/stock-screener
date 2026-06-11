# backend/tests/test_analyst_ratings_router.py
from datetime import date, datetime, timedelta
import pytest

from backend.models import AnalystRating, Stock, StockPrice


@pytest.fixture
def seeded(db_session):
    # 清理舊資料，避免 UNIQUE constraint 衝突（session-scoped engine）
    db_session.query(AnalystRating).delete()
    db_session.query(StockPrice).filter(StockPrice.symbol.in_(["2330", "6274", "2317"])).delete(synchronize_session=False)
    db_session.query(Stock).filter(Stock.symbol.in_(["2330", "6274", "2317"])).delete(synchronize_session=False)
    db_session.commit()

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
