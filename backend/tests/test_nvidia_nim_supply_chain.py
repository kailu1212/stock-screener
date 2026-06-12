# backend/tests/test_nvidia_nim_supply_chain.py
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


_SUPPLY_CHAIN_RESULT = {
    "one_liner": "設計 AEC 高速互連 IC，受惠 GB200 機櫃需求。",
    "tags": ["AEC", "高速互連"],
    "upstream": [],
    "midstream": [],
    "downstream": [],
}


def test_call_nvidia_nim_without_facts_uses_simple_content(monkeypatch):
    """facts=None 時，user content 沿用舊格式（向下相容）。"""
    monkeypatch.setattr(nvidia_nim, "_API_KEY", "fake")
    fake = _fake_response(_SUPPLY_CHAIN_RESULT)
    with patch("backend.llm.nvidia_nim.requests.post", return_value=fake) as mock_post:
        nvidia_nim.call_nvidia_nim("6451", "訊芯-KY", is_etf=False, industry="半導體")

    called_json = mock_post.call_args.kwargs["json"]
    user_msg = called_json["messages"][1]["content"]
    assert "6451" in user_msg
    assert "訊芯" in user_msg
    # 不應含 json.dumps 的特徵（花括號開頭）
    assert not user_msg.strip().startswith("{")


def test_call_nvidia_nim_with_facts_uses_json_content(monkeypatch):
    """facts 提供時，user content 改用 json.dumps(facts)。"""
    monkeypatch.setattr(nvidia_nim, "_API_KEY", "fake")
    fake = _fake_response(_SUPPLY_CHAIN_RESULT)
    facts = {
        "symbol": "6451",
        "name": "訊芯-KY",
        "industry": "半導體",
        "market": "TWSE",
        "tags": ["AEC"],
        "latest_revenue_yoy": 82.0,
        "foreign_buy_streak": 3,
    }
    with patch("backend.llm.nvidia_nim.requests.post", return_value=fake) as mock_post:
        nvidia_nim.call_nvidia_nim("6451", "訊芯-KY", is_etf=False, industry="半導體", facts=facts)

    called_json = mock_post.call_args.kwargs["json"]
    user_msg = called_json["messages"][1]["content"]
    # facts JSON 應完整出現在 user content
    assert '"symbol": "6451"' in user_msg or '"symbol":"6451"' in user_msg
    assert '"latest_revenue_yoy"' in user_msg
    assert "82.0" in user_msg


def test_call_nvidia_nim_with_facts_still_parses_one_liner(monkeypatch):
    """facts 模式下，回傳 JSON 仍能正確解析 one_liner。"""
    monkeypatch.setattr(nvidia_nim, "_API_KEY", "fake")
    fake = _fake_response(_SUPPLY_CHAIN_RESULT)
    facts = {"symbol": "6451", "name": "訊芯-KY", "industry": "半導體", "market": "TWSE",
             "tags": [], "latest_revenue_yoy": None, "foreign_buy_streak": 0}
    with patch("backend.llm.nvidia_nim.requests.post", return_value=fake):
        result = nvidia_nim.call_nvidia_nim("6451", "訊芯-KY", is_etf=False, facts=facts)
    assert result["one_liner"] == "設計 AEC 高速互連 IC，受惠 GB200 機櫃需求。"
    assert result["tags"] == ["AEC", "高速互連"]
