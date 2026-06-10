import os
os.environ["TESTING"] = "1"

from backend.main import app
from backend.routers.global_market import router as global_router

# Register for tests if not already registered
if not any(r.path.startswith("/global") for r in app.routes):
    app.include_router(global_router)

import pytest
from unittest.mock import patch


@pytest.fixture(autouse=True)
def reset_global_market_state():
    """每個測試前後重置 global_market 的 module-level cache 狀態。"""
    import backend.routers.global_market as gm
    original_fx = dict(gm._fx_cache)
    original_snapshot = gm._snapshot_cache
    yield
    gm._fx_cache.update(original_fx)
    gm._snapshot_cache = original_snapshot


def test_snapshot_endpoint_returns_structure(client):
    """endpoint 回傳正確的頂層欄位結構。"""
    mock_data = {
        "fx_usdtwd": 32.5, "fx_updated_at": "2026-06-10T08:00:00",
        "fx_stale": False, "snapshot_mode": True,
        "indices": [
            {"symbol": "^GSPC", "name": "S&P 500", "price": 5000.0, "change_pct": 0.5},
            {"symbol": "^IXIC", "name": "NASDAQ",  "price": 17000.0,"change_pct": 0.8},
            {"symbol": "^DJI",  "name": "道瓊",    "price": 42000.0, "change_pct": 0.3},
        ],
        "semis": [
            {"symbol": "^SOX",  "name": "費城半導體", "price": 5100.0, "change_pct": 1.0, "adr_premium": None},
            {"symbol": "NVDA",  "name": "NVDA",       "price": 130.0,  "change_pct": 2.0, "adr_premium": None},
            {"symbol": "TSM",   "name": "TSM ADR",    "price": 180.0,  "change_pct": 0.9, "adr_premium": 2.1},
            {"symbol": "QCOM",  "name": "高通",       "price": 160.0,  "change_pct": -0.3,"adr_premium": None},
        ],
        "commodities": [],
    }
    with patch("backend.routers.global_market.get_snapshot", return_value=mock_data):
        response = client.get("/global/snapshot")
    assert response.status_code == 200
    body = response.json()
    assert "fx_usdtwd" in body
    assert "fx_stale" in body
    assert "snapshot_mode" in body
    assert len(body["indices"]) == 3
    assert len(body["semis"]) == 4
    assert body["semis"][2]["symbol"] == "TSM"
    assert body["semis"][2]["adr_premium"] is not None


def test_snapshot_mode_detection():
    """台灣時間 05:00–21:30 應為 snapshot_mode=True。"""
    from backend.routers.global_market import _is_snapshot_mode
    from datetime import datetime, timezone, timedelta

    TZ_TAIPEI = timezone(timedelta(hours=8))
    # 08:00 台灣時間 → snapshot
    t_morning = datetime(2026, 6, 10, 8, 0, tzinfo=TZ_TAIPEI)
    assert _is_snapshot_mode(t_morning) is True

    # 22:00 台灣時間 → live
    t_night = datetime(2026, 6, 10, 22, 0, tzinfo=TZ_TAIPEI)
    assert _is_snapshot_mode(t_night) is False

    # 02:00 台灣時間（跨日美股盤中）→ live
    t_early = datetime(2026, 6, 11, 2, 0, tzinfo=TZ_TAIPEI)
    assert _is_snapshot_mode(t_early) is False

    # 04:30 台灣時間（美股即將收盤）→ live
    t_closing = datetime(2026, 6, 11, 4, 30, tzinfo=TZ_TAIPEI)
    assert _is_snapshot_mode(t_closing) is False

    # 21:29 台灣時間 → 仍是 snapshot
    t_boundary_before = datetime(2026, 6, 10, 21, 29, tzinfo=TZ_TAIPEI)
    assert _is_snapshot_mode(t_boundary_before) is True

    # 21:30 台灣時間 → 切換為 live
    t_boundary_open = datetime(2026, 6, 10, 21, 30, tzinfo=TZ_TAIPEI)
    assert _is_snapshot_mode(t_boundary_open) is False


def test_fx_stale_flag_on_failure(client):
    """yfinance FX 失敗時，API 仍回 200 且 fx_stale=True。"""
    import backend.routers.global_market as gm
    # 預設 cache 有舊值
    gm._fx_cache["rate"] = 31.5
    gm._fx_cache["date"] = "2026-01-01"

    with patch("backend.routers.global_market._fetch_fx_rate", return_value=None):
        with patch("backend.routers.global_market._is_snapshot_mode", return_value=True):
            with patch("backend.routers.global_market._fetch_ticker_data", return_value=(None, None)):
                response = client.get("/global/snapshot")
    assert response.status_code == 200
    body = response.json()
    assert body["fx_stale"] is True
    assert body["fx_usdtwd"] == 31.5  # 沿用舊值
