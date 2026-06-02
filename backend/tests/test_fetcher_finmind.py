import pytest
from unittest.mock import patch, MagicMock
import pandas as pd
from datetime import date
from backend.data.fetcher_finmind import fetch_chips, fetch_fundamentals, fetch_monthly_revenue

def make_chips_df():
    return pd.DataFrame({
        "stock_id": ["2330", "2330"],
        "date": ["2026-06-01", "2026-06-02"],
        "buy": [10000, 12000],
        "sell": [5000, 3000],
        "diff": [5000, 9000],
    })

def test_fetch_chips_returns_records():
    with patch("backend.data.fetcher_finmind.DataLoader") as MockDL:
        instance = MockDL.return_value
        instance.taiwan_stock_institutional_investors.return_value = make_chips_df()
        # margin purchase short sale returns empty df for simplicity
        instance.taiwan_stock_margin_purchase_short_sale.return_value = pd.DataFrame()

        result = fetch_chips("2330", start=date(2026, 6, 1), end=date(2026, 6, 3))

    assert isinstance(result, list)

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
