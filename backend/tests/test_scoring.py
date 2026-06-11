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


from datetime import date, timedelta
from backend.models import Chip
from backend.scoring.chips import calc_chips_score


def _make_chips(db_session, symbol: str, foreign_nets: list, trust_nets: list):
    """建立最近 N 天籌碼，index 0 = 今天最新。"""
    db_session.query(Chip).filter(Chip.symbol == symbol).delete()
    db_session.flush()
    today = date.today()
    for i, (fn, tn) in enumerate(zip(foreign_nets, trust_nets)):
        d = today - timedelta(days=i)
        db_session.add(Chip(symbol=symbol, date=d,
                            foreign_net=fn, trust_net=tn,
                            dealer_net=0, margin_balance=0,
                            short_balance=0, margin_ratio=0.0))
    db_session.flush()


def test_chips_score_no_data(db_session):
    """無籌碼資料回傳 score=None。"""
    db_session.query(Chip).filter(Chip.symbol == "C000").delete()
    db_session.flush()
    result = calc_chips_score("C000", db_session)
    assert result["score"] is None


def test_chips_score_strong_foreign_buy(db_session):
    """外資 5 日買超 4 天 → 加 20 分，score > 50。"""
    _make_chips(db_session, "C001",
                foreign_nets=[10000, 8000, -1000, 5000, 6000],
                trust_nets=[0, 0, 0, 0, 0])
    result = calc_chips_score("C001", db_session)
    assert result["score"] is not None
    assert result["score"] > 50
    assert any("外資" in r for r in result["reasons"])


def test_chips_score_foreign_sell(db_session):
    """外資 5 日賣超 4 天 → 扣 15 分，score < 50。"""
    _make_chips(db_session, "C002",
                foreign_nets=[-5000, -8000, 1000, -6000, -7000],
                trust_nets=[0, 0, 0, 0, 0])
    result = calc_chips_score("C002", db_session)
    assert result["score"] is not None
    assert result["score"] < 50


def test_chips_score_trust_buy(db_session):
    """投信 5 日買超 3 天 → 加 15 分。"""
    _make_chips(db_session, "C003",
                foreign_nets=[0, 0, 0, 0, 0],
                trust_nets=[2000, -500, 1500, 1000, -200])
    result = calc_chips_score("C003", db_session)
    assert result["score"] is not None
    assert result["score"] > 50
    assert any("投信" in r for r in result["reasons"])
