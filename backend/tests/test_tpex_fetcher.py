"""TPEx 公司基本資料 fetcher 測試。"""
import json
import pytest
from unittest.mock import patch, MagicMock

from backend.data.fetcher_twse import fetch_tpex_company_info


def _make_mock_urlopen(sample: list):
    """建立模擬 urlopen context manager，回傳 sample JSON bytes。"""
    raw = json.dumps(sample).encode("utf-8")
    mock_resp = MagicMock()
    mock_resp.__enter__ = MagicMock(return_value=mock_resp)
    mock_resp.__exit__ = MagicMock(return_value=False)
    mock_resp.read.return_value = raw
    return mock_resp


def test_fetch_tpex_parses_paid_capital():
    sample = [
        {
            "SecuritiesCompanyCode": "8044",
            "CompanyName": "網家",
            "Paidin.Capital.NTDollars": "1234567890",
            "DateOfListing": "20120101",
            "DateOfIncorporation": "20061231",
            "Chairman": "蔡明芳",
            "GeneralManager": "陳如標",
            "Spokesman": "陳如標",
            "Telephone": "02-12345678",
            "Address": "台北市信義區",
            "WebAddress": "https://24h.com.tw",
        }
    ]
    mock_resp = _make_mock_urlopen(sample)

    with patch("urllib.request.urlopen", return_value=mock_resp):
        result = fetch_tpex_company_info()

    assert "8044" in result
    assert result["8044"]["paid_capital"] == pytest.approx(12.3456789, rel=1e-3)


def test_fetch_tpex_failure_returns_empty():
    with patch(
        "urllib.request.urlopen",
        side_effect=Exception("network"),
    ):
        result = fetch_tpex_company_info()
    assert result == {}
