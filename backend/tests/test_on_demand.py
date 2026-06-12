# backend/tests/test_on_demand.py
import time
from unittest.mock import patch

import pytest

from backend.models import Stock, StockSupplyChain
from backend.llm import on_demand


@pytest.fixture(autouse=True)
def clear_inflight():
    on_demand._in_flight.clear()
    yield
    on_demand._in_flight.clear()


@pytest.fixture
def seeded_3017(db_session):
    from datetime import datetime
    db_session.add(Stock(symbol="3017", name="奇鋐", industry="電子零組件"))
    db_session.add(StockSupplyChain(
        symbol="3017", asset_type="stock", tags=["AI Server"],
        generated_at=datetime.utcnow(), model_version="qwen/qwen3.5-122b-a10b",
    ))
    db_session.commit()


def test_fill_ai_summary_writes_three_fields(db_session, seeded_3017, monkeypatch):
    fake_result = {
        "competitive_advantage": "液冷散熱模組可整合 CDU 系統。",
        "investment_thesis": "AI 伺服器水冷規格升級帶動 ASP。",
        "risk_factor": "客戶若改採其他散熱方案，產線轉換需 6 個月。",
    }
    monkeypatch.setattr(on_demand, "call_nvidia_nim_summary", lambda f: fake_result)
    monkeypatch.setattr(on_demand, "SessionLocal", lambda: db_session)

    on_demand._fill_ai_summary("3017")
    db_session.expire_all()
    rec = db_session.query(StockSupplyChain).filter_by(symbol="3017").one()
    assert rec.competitive_advantage.startswith("液冷")
    assert rec.investment_thesis.startswith("AI")
    assert rec.risk_factor.startswith("客戶")


def test_fill_ai_summary_skips_when_in_flight(db_session, seeded_3017, monkeypatch):
    called = {"n": 0}

    def fake_call(_facts):
        called["n"] += 1
        time.sleep(0.05)
        return {"competitive_advantage": "x" * 50, "investment_thesis": None, "risk_factor": None}

    monkeypatch.setattr(on_demand, "call_nvidia_nim_summary", fake_call)
    monkeypatch.setattr(on_demand, "SessionLocal", lambda: db_session)

    # 先放進 in_flight 模擬已有 thread 在跑
    with on_demand._in_flight_lock:
        on_demand._in_flight.add("3017")
    on_demand._fill_ai_summary("3017")
    assert called["n"] == 0


def test_fill_ai_summary_unknown_symbol_returns_silently(db_session, monkeypatch):
    monkeypatch.setattr(on_demand, "SessionLocal", lambda: db_session)
    # 不應 raise，不應呼叫 LLM
    monkeypatch.setattr(on_demand, "call_nvidia_nim_summary", lambda f: pytest.fail("should not be called"))
    on_demand._fill_ai_summary("9999")


def test_fill_ai_summary_writes_null_when_llm_returns_null(db_session, seeded_3017, monkeypatch):
    monkeypatch.setattr(on_demand, "call_nvidia_nim_summary", lambda f: {
        "competitive_advantage": "液冷散熱模組整合 CDU 系統，可承載 1 kW/L 熱密度的伺服器機櫃。",
        "investment_thesis": None,
        "risk_factor": None,
    })
    monkeypatch.setattr(on_demand, "SessionLocal", lambda: db_session)

    on_demand._fill_ai_summary("3017")
    db_session.expire_all()
    rec = db_session.query(StockSupplyChain).filter_by(symbol="3017").one()
    assert rec.investment_thesis is None
    assert rec.risk_factor is None
