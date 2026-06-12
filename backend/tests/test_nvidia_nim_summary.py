# backend/tests/test_nvidia_nim_summary.py
import json
from unittest.mock import patch, MagicMock

from backend.llm import nvidia_nim


def _fake_response(content: dict):
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {
        "choices": [{"message": {"content": json.dumps(content, ensure_ascii=False)}}]
    }
    resp.raise_for_status = lambda: None
    return resp


def test_call_nvidia_nim_summary_parses_three_fields(monkeypatch):
    monkeypatch.setattr(nvidia_nim, "_API_KEY", "fake")
    fake = _fake_response({
        "competitive_advantage": "液冷散熱模組可整合 CDU 系統。",
        "investment_thesis": "AI 伺服器水冷規格升級帶動 ASP。",
        "risk_factor": "客戶若改採其他散熱方案，產線轉換需 6 個月。",
    })
    with patch("backend.llm.nvidia_nim.requests.post", return_value=fake):
        result = nvidia_nim.call_nvidia_nim_summary({
            "symbol": "3017", "name": "奇鋐", "industry": "電子零組件",
            "tags": ["AI Server"], "latest_revenue_yoy": 45.2,
            "foreign_buy_streak": 5,
        })
    assert result["competitive_advantage"].startswith("液冷")
    assert result["investment_thesis"].startswith("AI 伺服器")
    assert result["risk_factor"].startswith("客戶")


def test_call_nvidia_nim_summary_accepts_null_fields(monkeypatch):
    monkeypatch.setattr(nvidia_nim, "_API_KEY", "fake")
    fake = _fake_response({
        "competitive_advantage": "液冷散熱模組可整合 CDU 系統。",
        "investment_thesis": None,
        "risk_factor": "null",
    })
    with patch("backend.llm.nvidia_nim.requests.post", return_value=fake):
        result = nvidia_nim.call_nvidia_nim_summary({
            "symbol": "3017", "name": "奇鋐", "industry": "電子零組件",
            "tags": [], "latest_revenue_yoy": None, "foreign_buy_streak": 0,
        })
    assert result["competitive_advantage"].startswith("液冷")
    assert result["investment_thesis"] is None
    assert result["risk_factor"] is None  # "null" 字串要被轉成 None
