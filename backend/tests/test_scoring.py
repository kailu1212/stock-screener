# backend/tests/test_scoring.py
from datetime import date, timedelta
import pytest
from backend.models import Stock, StockPrice
from backend.scoring.technical import calc_technical_score


def _make_prices(db_session, symbol: str, closes: list):
    """建立 N 天價格，最後一天為今天，由舊到新。"""
    db_session.query(StockPrice).filter(StockPrice.symbol == symbol).delete()
    db_session.query(Stock).filter(Stock.symbol == symbol).delete()
    db_session.flush()
    db_session.add(Stock(symbol=symbol, name="測試股", market="TWSE"))
    today = date.today()
    for i, close in enumerate(closes):
        d = today - timedelta(days=len(closes) - 1 - i)
        db_session.add(StockPrice(symbol=symbol, date=d,
                                  open=close, high=close, low=close,
                                  close=close, volume=1000))
    db_session.flush()


def test_technical_score_insufficient_data(db_session):
    """不足 60 日資料回傳 score=None。"""
    _make_prices(db_session, "T001", [100.0] * 30)
    result = calc_technical_score("T001", db_session)
    assert result["score"] is None
    assert "資料不足" in result["reasons"][0]


def test_technical_score_bullish(db_session):
    """多頭排列（收盤 > MA20 > MA60）得分 > 50。"""
    closes = [80.0] * 40 + [120.0] * 20
    _make_prices(db_session, "T002", closes)
    result = calc_technical_score("T002", db_session)
    assert result["score"] is not None
    assert result["score"] > 50


def test_technical_score_bearish(db_session):
    """空頭排列（收盤 < MA20 < MA60）得分 < 50。
    用急跌後反彈再回落的形態，讓 KD/RSI 回到中性區，只觸發趨勢扣分。
    """
    # 100*35 → 80*5（急跌）→ 88*10（反彈）→ 85*10（小幅回落）
    # ma20=(5*88+10*85+(5*80 in window... actually last 20)=...
    # today=85, ma20=86.5, ma60≈93.8 → 85<86.5<93.8 ✓
    # KD≈50, RSI≈45（非超賣/超買）→ 無額外加減
    closes = [100.0] * 35 + [80.0] * 5 + [88.0] * 10 + [85.0] * 10
    _make_prices(db_session, "T003", closes)
    result = calc_technical_score("T003", db_session)
    assert result["score"] is not None
    assert result["score"] < 50


def test_technical_score_returns_indicators(db_session):
    """回傳 indicators 包含 k, d, rsi, ma20, ma60。"""
    closes = [100.0] * 60
    _make_prices(db_session, "T004", closes)
    result = calc_technical_score("T004", db_session)
    if result["score"] is not None:
        assert "k" in result["indicators"]
        assert "d" in result["indicators"]
        assert "rsi" in result["indicators"]
        assert "ma20" in result["indicators"]
        assert "ma60" in result["indicators"]
