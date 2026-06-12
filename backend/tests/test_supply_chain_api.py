# backend/tests/test_supply_chain_api.py
from datetime import date, timedelta, datetime
import pytest
from backend.models import Stock, StockPrice, Chip, StockSupplyChain


@pytest.fixture
def seeded(db_session):
    db_session.query(StockSupplyChain).filter(
        StockSupplyChain.symbol.in_(["2330", "0050"])
    ).delete(synchronize_session=False)
    db_session.query(StockPrice).filter(
        StockPrice.symbol.in_(["2330", "0050"])
    ).delete(synchronize_session=False)
    db_session.query(Stock).filter(
        Stock.symbol.in_(["2330", "0050"])
    ).delete(synchronize_session=False)
    db_session.flush()

    db_session.add_all([
        Stock(symbol="2330", name="台積電", market="TWSE"),
        Stock(symbol="0050", name="元大台灣50", market="TWSE"),
    ])
    today = date.today()
    for i in range(65):
        d = today - timedelta(days=i)
        db_session.add(StockPrice(symbol="2330", date=d,
                                  open=900.0, high=910.0, low=890.0,
                                  close=900.0, volume=10000))
    db_session.add(StockSupplyChain(
        symbol="2330",
        asset_type="stock",
        one_liner="台積電是全球最大晶圓代工廠，製程技術領先同業。",
        tags=["晶圓代工", "AI 晶片", "先進封裝"],
        upstream=[{"symbol": "4543", "name": "廣越", "relation": "供應石英"}],
        midstream=[{"symbol": "2303", "name": "聯電", "relation": "同業競爭"}],
        downstream=[{"symbol": "2454", "name": "聯發科", "relation": "客戶/AP"}],
        holdings=None,
        competitive_advantage="先進製程 3nm 量產，HBM3e 封裝產能規模化。",
        investment_thesis="AI 加速器外包需求帶動先進製程稼動率。",
        risk_factor="地緣政治可能影響海外建廠時程。",
        generated_at=datetime.utcnow(),
        model_version="qwen3.5-122b-a10b",
    ))
    db_session.add(StockSupplyChain(
        symbol="0050",
        asset_type="etf",
        one_liner="追蹤台灣加權指數前 50 大市值個股。",
        tags=["大型股", "台灣市場"],
        upstream=None, midstream=None, downstream=None,
        holdings=[{"symbol": "2330", "name": "台積電"}],
        generated_at=datetime.utcnow(),
        model_version="qwen3.5-122b-a10b",
    ))
    db_session.flush()


def test_supply_chain_stock(client, seeded):
    resp = client.get("/stocks/2330/supply-chain")
    assert resp.status_code == 200
    data = resp.json()
    assert data["available"] is True
    assert data["asset_type"] == "stock"
    assert "晶圓代工" in data["tags"]
    assert len(data["upstream"]) == 1
    assert data["holdings"] is None


def test_supply_chain_etf(client, seeded):
    resp = client.get("/stocks/0050/supply-chain")
    assert resp.status_code == 200
    data = resp.json()
    assert data["available"] is True
    assert data["asset_type"] == "etf"
    assert len(data["holdings"]) == 1
    assert data["upstream"] is None


def test_supply_chain_not_found(client, seeded):
    resp = client.get("/stocks/9999/supply-chain")
    assert resp.status_code == 200
    assert resp.json()["available"] is False


def test_supply_chain_returns_new_l2_fields(client, seeded):
    resp = client.get("/stocks/2330/supply-chain")
    assert resp.status_code == 200
    data = resp.json()
    assert data["competitive_advantage"].startswith("先進製程")
    assert data["investment_thesis"].startswith("AI")
    assert data["risk_factor"].startswith("地緣政治")


def test_supply_chain_triggers_fill_when_l2_missing(client, db_session, monkeypatch):
    from datetime import datetime
    from backend.models import Stock, StockSupplyChain
    from backend.llm import on_demand

    db_session.query(StockSupplyChain).filter_by(symbol="3017").delete()
    db_session.query(Stock).filter_by(symbol="3017").delete()
    db_session.add(Stock(symbol="3017", name="奇鋐", industry="電子零組件"))
    db_session.add(StockSupplyChain(
        symbol="3017", asset_type="stock", tags=["AI Server"],
        generated_at=datetime.utcnow(), model_version="qwen/qwen3.5-122b-a10b",
    ))
    db_session.flush()

    called = []
    monkeypatch.setattr(on_demand, "trigger_fill", lambda s: called.append(s))
    # 也要 patch router 內的 import：
    from backend.routers import stocks as stocks_router
    monkeypatch.setattr(
        "backend.llm.on_demand.trigger_fill",
        lambda s: called.append(s),
    )

    resp = client.get("/stocks/3017/supply-chain")
    assert resp.status_code == 200
    assert resp.json()["competitive_advantage"] is None
    assert called == ["3017"]


def test_scores_technical_only_for_etf(client, seeded):
    resp = client.get("/stocks/0050/scores")
    assert resp.status_code == 200
    data = resp.json()
    assert "technical" in data
    assert data["chips"] is None


def test_scores_both_for_stock(client, seeded):
    resp = client.get("/stocks/2330/scores")
    assert resp.status_code == 200
    data = resp.json()
    assert "technical" in data
    assert "chips" in data


from backend.models import StockTag
from backend.screener.pipeline import ScreenerParams, run_pipeline


def test_screener_tags_filter(db_session):
    """tags 篩選：AND 邏輯，兩個 tag 都有才回傳。"""
    db_session.query(StockTag).filter(
        StockTag.symbol.in_(["2330", "2454"])
    ).delete(synchronize_session=False)
    db_session.flush()
    db_session.add_all([
        StockTag(symbol="2330", tag="AI 晶片"),
        StockTag(symbol="2330", tag="晶圓代工"),
        StockTag(symbol="2454", tag="AI 晶片"),
    ])
    db_session.flush()

    stocks = [
        {"symbol": "2330", "name": "台積電"},
        {"symbol": "2454", "name": "聯發科"},
    ]
    params = ScreenerParams(tags=["AI 晶片", "晶圓代工"])
    result = run_pipeline(stocks, params, db_session)
    symbols = [r["symbol"] for r in result["results"]]
    assert "2330" in symbols
    assert "2454" not in symbols


def test_screener_no_tags_returns_all(db_session):
    """未指定 tags 不過濾。"""
    stocks = [{"symbol": "2330", "name": "台積電"}, {"symbol": "2454", "name": "聯發科"}]
    params = ScreenerParams()
    result = run_pipeline(stocks, params, db_session)
    assert len(result["results"]) == 2
