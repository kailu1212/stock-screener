from backend.indicators.fundamental import calc_pe, calc_revenue_yoy

def test_calc_pe_basic():
    assert calc_pe(price=100.0, eps_forecast=5.0) == 20.0

def test_calc_pe_zero_eps_returns_none():
    assert calc_pe(price=100.0, eps_forecast=0.0) is None

def test_calc_pe_none_eps_returns_none():
    assert calc_pe(price=100.0, eps_forecast=None) is None

def test_calc_revenue_yoy_basic():
    result = calc_revenue_yoy(current=110.0, previous_year=100.0)
    assert abs(result - 10.0) < 0.01

def test_calc_revenue_yoy_zero_previous_returns_none():
    assert calc_revenue_yoy(current=100.0, previous_year=0.0) is None
