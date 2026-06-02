import pytest
from backend.screener.pipeline import ScreenerParams, run_pipeline

def make_stock_data():
    return [
        {
            "symbol": "2330", "name": "台積電", "price": 950.0,
            "eps_forecast": 42.5, "gross_margin": 56.2, "revenue_yoy": 38.0,
            "pe": 22.4,
            "foreign_net_5d": 45200, "trust_net_5d": 8300, "dealer_net_5d": 1200,
            "margin_ratio": 5.2,
            "above_ma20": True, "kd_k": 72.1, "rsi14": 61.3,
        },
        {
            "symbol": "2317", "name": "鴻海", "price": 185.0,
            "eps_forecast": 10.2, "gross_margin": 6.1, "revenue_yoy": 5.0,
            "pe": 18.1,
            "foreign_net_5d": -5000, "trust_net_5d": 200, "dealer_net_5d": -300,
            "margin_ratio": 12.0,
            "above_ma20": False, "kd_k": 55.0, "rsi14": 48.0,
        },
        {
            "symbol": "3661", "name": "世芯-KY", "price": 2350.0,
            "eps_forecast": 85.0, "gross_margin": 62.1, "revenue_yoy": 52.0,
            "pe": 27.6,
            "foreign_net_5d": 12000, "trust_net_5d": 5000, "dealer_net_5d": 800,
            "margin_ratio": 3.1,
            "above_ma20": True, "kd_k": 65.0, "rsi14": 70.0,
        },
    ]

def test_pipeline_step1_filters_by_gross_margin():
    stocks = make_stock_data()
    params = ScreenerParams(min_gross_margin=50.0, foreign_days=0, trust_days=0, above_ma20=False)
    result = run_pipeline(stocks, params)
    symbols = [r["symbol"] for r in result["results"]]
    assert "2330" in symbols
    assert "3661" in symbols
    assert "2317" not in symbols

def test_pipeline_step1_filters_by_pe():
    stocks = make_stock_data()
    params = ScreenerParams(max_pe=25.0, foreign_days=0, trust_days=0, above_ma20=False)
    result = run_pipeline(stocks, params)
    symbols = [r["symbol"] for r in result["results"]]
    assert "2317" in symbols
    assert "2330" in symbols
    assert "3661" not in symbols

def test_pipeline_step2_filters_negative_foreign():
    stocks = make_stock_data()
    params = ScreenerParams(min_gross_margin=0, foreign_days=1, trust_days=0, above_ma20=False)
    result = run_pipeline(stocks, params)
    symbols = [r["symbol"] for r in result["results"]]
    assert "2317" not in symbols

def test_pipeline_step3_filters_below_ma20():
    stocks = make_stock_data()
    params = ScreenerParams(min_gross_margin=0, foreign_days=0, trust_days=0, above_ma20=True)
    result = run_pipeline(stocks, params)
    symbols = [r["symbol"] for r in result["results"]]
    assert "2317" not in symbols

def test_pipeline_returns_step_counts():
    stocks = make_stock_data()
    params = ScreenerParams()
    result = run_pipeline(stocks, params)
    assert "step1_count" in result
    assert "step2_count" in result
    assert "step3_count" in result
    assert result["step1_count"] >= result["step2_count"] >= result["step3_count"]
