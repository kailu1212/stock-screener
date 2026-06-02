import pytest
from unittest.mock import patch, MagicMock
import pandas as pd
from datetime import date
from backend.data.fetcher_finmind import fetch_chips, fetch_fundamentals, fetch_monthly_revenue

def make_chips_df():
    return pd.DataFrame({
        "stock_id": ["2330", "2330", "2330"],
        "date": ["2026-06-02", "2026-06-02", "2026-06-02"],
        "name": ["外資", "投信", "自營商"],
        "buy": [10000, 3000, 500],
        "sell": [5000, 1000, 200],
        "diff": [5000, 2000, 300],
    })

def test_fetch_chips_returns_records():
    with patch("backend.data.fetcher_finmind.DataLoader") as MockDL:
        instance = MockDL.return_value
        instance.taiwan_stock_institutional_investors.return_value = make_chips_df()
        instance.taiwan_stock_margin_purchase_short_sale.return_value = pd.DataFrame()

        result = fetch_chips("2330", start=date(2026, 6, 1), end=date(2026, 6, 3))

    assert isinstance(result, list)
    assert len(result) == 1  # one date: 2026-06-02
    record = result[0]
    assert record["foreign_net"] == 5000
    assert record["trust_net"] == 2000
    assert record["dealer_net"] == 300

def test_fetch_chips_handles_api_error():
    with patch("backend.data.fetcher_finmind.DataLoader") as MockDL:
        instance = MockDL.return_value
        instance.taiwan_stock_institutional_investors.side_effect = Exception("API Error")

        result = fetch_chips("2330", start=date(2026, 6, 1), end=date(2026, 6, 3))

    assert result == []

def test_fetch_monthly_revenue_returns_records():
    mock_df = pd.DataFrame({
        "stock_id": ["2330"],
        "date": ["2026-05-10"],
        "revenue": [250000000000],
        "revenue_month": [5],
        "revenue_year": [2026],
    })
    with patch("backend.data.fetcher_finmind.DataLoader") as MockDL:
        instance = MockDL.return_value
        instance.taiwan_stock_monthly_revenue.return_value = mock_df

        result = fetch_monthly_revenue("2330", start=date(2026, 1, 1))

    assert len(result) == 1
    assert result[0]["symbol"] == "2330"
    assert result[0]["revenue"] == 250000000000
