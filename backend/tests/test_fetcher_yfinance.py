import pytest
from unittest.mock import patch, MagicMock
import pandas as pd
from datetime import date
from backend.data.fetcher_yfinance import fetch_prices, fetch_stock_list

def make_mock_history():
    idx = pd.to_datetime(["2026-06-02"])
    df = pd.DataFrame({
        "Open": [940.0], "High": [960.0], "Low": [935.0],
        "Close": [950.0], "Volume": [25000000]
    }, index=idx)
    df.index.name = "Date"
    return df

def test_fetch_prices_returns_records():
    with patch("yfinance.Ticker") as mock_ticker:
        mock_instance = MagicMock()
        mock_instance.history.return_value = make_mock_history()
        mock_ticker.return_value = mock_instance

        result = fetch_prices("2330", start=date(2026, 6, 1), end=date(2026, 6, 3))

    assert len(result) == 1
    assert result[0]["symbol"] == "2330"
    assert result[0]["close"] == 950.0
    assert result[0]["volume"] == 25000000

def test_fetch_prices_empty_returns_empty_list():
    with patch("yfinance.Ticker") as mock_ticker:
        mock_instance = MagicMock()
        mock_instance.history.return_value = pd.DataFrame()
        mock_ticker.return_value = mock_instance

        result = fetch_prices("9999", start=date(2026, 6, 1), end=date(2026, 6, 3))

    assert result == []
