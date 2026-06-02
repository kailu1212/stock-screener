import pandas as pd
import numpy as np
from backend.indicators.technical import calc_ma, calc_kd, calc_rsi, calc_macd, calc_all_technical

def make_price_df(n=60):
    np.random.seed(42)
    closes = 100 + np.cumsum(np.random.randn(n))
    return pd.DataFrame({
        "date": pd.date_range("2026-01-01", periods=n),
        "open": closes * 0.99,
        "high": closes * 1.01,
        "low": closes * 0.98,
        "close": closes,
        "volume": np.random.randint(1000000, 5000000, n),
    })

def test_calc_ma_returns_correct_columns():
    df = make_price_df()
    result = calc_ma(df)
    assert "ma5" in result.columns
    assert "ma10" in result.columns
    assert "ma20" in result.columns

def test_calc_ma_values_are_moving_averages():
    df = make_price_df(30)
    result = calc_ma(df)
    expected_ma5 = df["close"].iloc[:5].mean()
    assert abs(result["ma5"].iloc[4] - expected_ma5) < 0.01

def test_calc_kd_returns_k_and_d():
    df = make_price_df()
    result = calc_kd(df)
    assert "kd_k" in result.columns
    assert "kd_d" in result.columns
    assert result["kd_k"].dropna().between(0, 100).all()

def test_calc_rsi_values_in_range():
    df = make_price_df()
    result = calc_rsi(df)
    assert "rsi14" in result.columns
    assert result["rsi14"].dropna().between(0, 100).all()

def test_calc_macd_returns_components():
    df = make_price_df()
    result = calc_macd(df)
    assert "macd" in result.columns
    assert "macd_signal" in result.columns
    assert "macd_hist" in result.columns

def test_calc_all_technical_returns_all_indicators():
    df = make_price_df()
    result = calc_all_technical(df)
    for col in ["ma5", "ma10", "ma20", "kd_k", "kd_d", "rsi14", "macd", "macd_signal", "macd_hist"]:
        assert col in result.columns, f"Missing column: {col}"
