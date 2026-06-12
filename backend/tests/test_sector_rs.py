# backend/tests/test_sector_rs.py
import pytest
from datetime import date, timedelta
from backend.models import Stock, StockPrice, StockTag


@pytest.fixture
def seeded_sector_rs(db_session):
    """Seed stocks, stock_prices, and stock_tags for sector-rs tests."""
    # 清除舊資料（測試隔離）
    db_session.query(StockTag).filter(
        StockTag.symbol.in_(["2330", "2454", "3034", "9999"])
    ).delete(synchronize_session=False)
    db_session.query(StockPrice).filter(
        StockPrice.symbol.in_(["2330", "2454", "3034", "9999"])
    ).delete(synchronize_session=False)
    db_session.query(Stock).filter(
        Stock.symbol.in_(["2330", "2454", "3034", "9999"])
    ).delete(synchronize_session=False)
    db_session.flush()

    # 新增 stocks
    stocks = [
        Stock(symbol="2330", name="台積電", industry="半導體"),
        Stock(symbol="2454", name="聯發科", industry="半導體"),
        Stock(symbol="3034", name="聯詠", industry="半導體"),
        Stock(symbol="9999", name="測試無標籤", industry="其他"),
    ]
    db_session.add_all(stocks)
    db_session.flush()

    # 產生 25 天的股價資料
    # 使用固定的交易日（從 2024-01-01 起算，共 25 天）
    base_date = date(2024, 1, 2)  # 從週二開始（避免週末）

    # 2330：20d RS = (600 - 500) / 500 * 100 = 20%
    # 2454：20d RS = (550 - 500) / 500 * 100 = 10%
    # 3034：20d RS = (440 - 400) / 400 * 100 = 10%
    price_configs = {
        "2330": {"close_latest": 600.0, "close_20d": 500.0},
        "2454": {"close_latest": 550.0, "close_20d": 500.0},
        "3034": {"close_latest": 440.0, "close_20d": 400.0},
    }

    prices = []
    for sym, cfg in price_configs.items():
        for i in range(25):
            trade_date = base_date + timedelta(days=i)
            # 第 0 天（最新）= close_latest；第 20 天（20d ago）= close_20d；其他線性插值
            if i == 0:
                close = cfg["close_latest"]
            elif i == 20:
                close = cfg["close_20d"]
            else:
                # 線性插值
                close = cfg["close_latest"] + (cfg["close_20d"] - cfg["close_latest"]) * i / 20
            prices.append(StockPrice(
                symbol=sym,
                date=trade_date,
                open=close,
                high=close * 1.01,
                low=close * 0.99,
                close=close,
                volume=1000000,
            ))

    db_session.add_all(prices)
    db_session.flush()

    # 新增 tags
    # 2330, 2454, 3034 → AI 晶片
    # 2330, 2454 → IC 設計
    tags = [
        StockTag(symbol="2330", tag="AI 晶片"),
        StockTag(symbol="2454", tag="AI 晶片"),
        StockTag(symbol="3034", tag="AI 晶片"),
        StockTag(symbol="2330", tag="IC 設計"),
        StockTag(symbol="2454", tag="IC 設計"),
    ]
    db_session.add_all(tags)
    db_session.flush()

    yield

    # 清理（transaction rollback by conftest，這裡只是保險）


def test_sector_rs_normal(client, seeded_sector_rs):
    """正常情況：symbol 有 tags，回傳包含 tag name。"""
    resp = client.get("/stocks/2330/sector-rs")
    assert resp.status_code == 200
    data = resp.json()
    assert data["symbol"] == "2330"
    assert len(data["sectors"]) > 0
    names = [s["name"] for s in data["sectors"]]
    assert "AI 晶片" in names
    assert "IC 設計" in names


def test_sector_rs_score_range(client, seeded_sector_rs):
    """rs_score 必須在 0-100 範圍內。"""
    resp = client.get("/stocks/2330/sector-rs")
    assert resp.status_code == 200
    data = resp.json()
    for sector in data["sectors"]:
        assert 0 <= sector["rs_score"] <= 100, (
            f"rs_score {sector['rs_score']} out of range for sector {sector['name']}"
        )


def test_sector_rs_sorted_descending(client, seeded_sector_rs):
    """結果應按 rs_score 降序排列。"""
    resp = client.get("/stocks/2330/sector-rs")
    assert resp.status_code == 200
    data = resp.json()
    sectors = data["sectors"]
    if len(sectors) >= 2:
        for i in range(len(sectors) - 1):
            assert sectors[i]["rs_score"] >= sectors[i + 1]["rs_score"], (
                f"Not sorted: {sectors[i]['rs_score']} < {sectors[i + 1]['rs_score']}"
            )


def test_sector_rs_no_tags(client, seeded_sector_rs):
    """symbol 無 tags 時應回傳空 sectors list。"""
    resp = client.get("/stocks/9999/sector-rs")
    assert resp.status_code == 200
    data = resp.json()
    assert data["symbol"] == "9999"
    assert data["sectors"] == []


def test_sector_rs_nonexistent_symbol(client, seeded_sector_rs):
    """不存在的 symbol 應回傳空 sectors list。"""
    resp = client.get("/stocks/0000/sector-rs")
    assert resp.status_code == 200
    data = resp.json()
    assert data["symbol"] == "0000"
    assert data["sectors"] == []


def test_sector_rs_max_five(client, seeded_sector_rs):
    """回傳的 sectors 最多 5 筆。"""
    resp = client.get("/stocks/2330/sector-rs")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["sectors"]) <= 5
