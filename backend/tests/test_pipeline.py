import pytest
from backend.screener.pipeline import ScreenerParams, run_pipeline


def make_stocks():
    return [
        {
            "symbol": "2330", "name": "台積電", "price": 950.0,
            "eps_forecast": 42.5, "gross_margin": 56.2, "revenue_yoy": 38.0, "pe": 22.4,
            "foreign_net_5d": 45200, "trust_net_5d": 8300, "dealer_net_5d": 1200,
            "margin_ratio": 5.2, "above_ma20": True, "kd_k": 72.1,
        },
        {
            "symbol": "2317", "name": "鴻海", "price": 185.0,
            "eps_forecast": 10.2, "gross_margin": 6.1, "revenue_yoy": 5.0, "pe": 18.1,
            "foreign_net_5d": -5000, "trust_net_5d": 200, "dealer_net_5d": -300,
            "margin_ratio": 12.0, "above_ma20": False, "kd_k": 55.0,
        },
        {
            "symbol": "3661", "name": "世芯-KY", "price": 2350.0,
            "eps_forecast": 85.0, "gross_margin": 62.1, "revenue_yoy": 52.0, "pe": 27.6,
            "foreign_net_5d": 12000, "trust_net_5d": 5000, "dealer_net_5d": 800,
            "margin_ratio": 3.1, "above_ma20": True, "kd_k": 65.0,
        },
    ]


def make_null_stocks():
    """模擬只有股價、沒有歷史資料算不出 MA/KD 的狀態（above_ma20=None 表示資料不足）。"""
    return [
        {
            "symbol": "6438", "name": "迅得", "price": 172.5,
            "eps_forecast": None, "gross_margin": None, "revenue_yoy": None, "pe": None,
            "foreign_net_5d": None, "trust_net_5d": None, "dealer_net_5d": None,
            "margin_ratio": None, "above_ma20": None, "above_ma60": None, "kd_k": None,
        },
        {
            "symbol": "2330", "name": "台積電", "price": 950.0,
            "eps_forecast": None, "gross_margin": None, "revenue_yoy": None, "pe": None,
            "foreign_net_5d": -1000, "trust_net_5d": None, "dealer_net_5d": None,
            "margin_ratio": None, "above_ma20": True, "above_ma60": None, "kd_k": None,
        },
    ]


# ── Step 1：基本面 ─────────────────────────────────────────────

def test_step1_filters_by_gross_margin():
    params = ScreenerParams(min_gross_margin=50.0)
    result = run_pipeline(make_stocks(), params)
    symbols = [r["symbol"] for r in result["results"]]
    assert "2330" in symbols
    assert "3661" in symbols
    assert "2317" not in symbols


def test_step1_filters_by_pe():
    params = ScreenerParams(max_pe=25.0)
    result = run_pipeline(make_stocks(), params)
    symbols = [r["symbol"] for r in result["results"]]
    assert "2317" in symbols
    assert "2330" in symbols
    assert "3661" not in symbols


def test_step1_filters_by_eps():
    params = ScreenerParams(min_eps_forecast=50.0)
    result = run_pipeline(make_stocks(), params)
    symbols = [r["symbol"] for r in result["results"]]
    assert "3661" in symbols
    assert "2330" not in symbols
    assert "2317" not in symbols


def test_step1_null_data_passes_through():
    """無基本面資料時，所有股票應放行（不因 null 被過濾）。"""
    params = ScreenerParams(min_gross_margin=30.0, max_pe=50.0, min_eps_forecast=10.0)
    result = run_pipeline(make_null_stocks(), params)
    assert result["step1_count"] == 2


# ── Step 2：籌碼面 ─────────────────────────────────────────────

def test_step2_foreign_net_positive_filters_negative():
    params = ScreenerParams(foreign_net_positive=True)
    result = run_pipeline(make_stocks(), params)
    symbols = [r["symbol"] for r in result["results"]]
    assert "2317" not in symbols
    assert "2330" in symbols
    assert "3661" in symbols


def test_step2_trust_net_positive_filters_negative():
    params = ScreenerParams(trust_net_positive=True)
    result = run_pipeline(make_stocks(), params)
    symbols = [r["symbol"] for r in result["results"]]
    assert "2317" in symbols  # trust_net_5d=200 > 0
    assert "2330" in symbols
    assert "3661" in symbols


def test_step2_null_chips_passes_through():
    """籌碼資料為 null 時，外資/投信條件應放行。"""
    params = ScreenerParams(foreign_net_positive=True, trust_net_positive=True)
    stocks = make_null_stocks()
    result = run_pipeline(stocks, params)
    # 6438: foreign_net_5d=None → 放行；2330: foreign_net_5d=-1000 → 過濾
    symbols = [r["symbol"] for r in result["results"]]
    assert "6438" in symbols
    assert "2330" not in symbols


# ── Step 3：技術面 ─────────────────────────────────────────────

def test_step3_above_ma20_filters_below():
    params = ScreenerParams(above_ma20=True)
    result = run_pipeline(make_stocks(), params)
    symbols = [r["symbol"] for r in result["results"]]
    assert "2317" not in symbols
    assert "2330" in symbols
    assert "3661" in symbols


def test_step3_kd_filters_overbought():
    params = ScreenerParams(max_kd_k=70.0)
    result = run_pipeline(make_stocks(), params)
    symbols = [r["symbol"] for r in result["results"]]
    assert "2330" not in symbols  # kd_k=72.1 > 70
    assert "3661" in symbols      # kd_k=65.0 <= 70
    assert "2317" in symbols      # kd_k=55.0 <= 70


def test_step3_null_kd_passes_through():
    """KD 為 null 時，KD 條件應放行。"""
    params = ScreenerParams(max_kd_k=50.0)
    result = run_pipeline(make_null_stocks(), params)
    assert result["step3_count"] == 2


# ── 計數與順序 ────────────────────────────────────────────────

def test_step_counts_are_non_increasing():
    params = ScreenerParams(
        min_gross_margin=20.0,
        foreign_net_positive=True,
        above_ma20=True,
    )
    result = run_pipeline(make_stocks(), params)
    assert result["step1_count"] >= result["step2_count"] >= result["step3_count"]


def test_all_pass_with_default_params():
    """預設參數（全放行）應讓所有股票通過三個步驟。"""
    params = ScreenerParams()
    result = run_pipeline(make_stocks(), params)
    assert result["step3_count"] == 3
