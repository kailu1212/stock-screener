from __future__ import annotations

from sqlalchemy.orm import Session
import pandas as pd

from backend.models import StockPrice
from backend.indicators.technical import calc_kd, calc_rsi


def calc_technical_score(symbol: str, db: Session) -> dict:
    """即時計算技術面量化評分（規則引擎，無 LLM）。

    Returns:
        {
            "score": int | None,   # 0-100，None = 資料不足
            "reasons": list[str],
            "indicators": dict     # k, d, rsi, ma20, ma60
        }
    """
    rows = (
        db.query(StockPrice)
        .filter(StockPrice.symbol == symbol)
        .order_by(StockPrice.date.asc())
        .all()
    )
    if len(rows) < 60:
        return {"score": None, "reasons": ["資料不足 60 日，無法計算技術面評分"], "indicators": {}}

    bars = rows[-60:]
    df = pd.DataFrame([
        {"date": b.date, "open": b.open, "high": b.high,
         "low": b.low, "close": b.close, "volume": b.volume}
        for b in bars
    ])
    df = calc_kd(df)
    df = calc_rsi(df)

    today_close = float(df["close"].iloc[-1])
    ma20 = float(df["close"].iloc[-20:].mean())
    ma60 = float(df["close"].mean())
    k_val = df["kd_k"].iloc[-1]
    d_val = df["kd_d"].iloc[-1]
    rsi_val = df["rsi14"].iloc[-1]
    k = float(k_val) if k_val is not None and pd.notna(k_val) else 50.0
    d = float(d_val) if d_val is not None and pd.notna(d_val) else 50.0
    rsi = float(rsi_val) if rsi_val is not None and pd.notna(rsi_val) else 50.0

    score = 50
    reasons: list[str] = []

    if today_close > ma20 > ma60:
        score += 10
        reasons.append("趨勢：多頭排列，股價處於強勢主升段。")
    elif ma20 > today_close >= ma60:
        score += 15
        reasons.append("趨勢：多頭拉回，守穩季線防禦支撐區（波段加碼點）。")
    elif today_close < ma20 < ma60:
        score -= 30
        reasons.append("趨勢：空頭排列，股價走勢疲弱，建議觀望。")

    if k <= 20 and d <= 20:
        score += 15
        reasons.append(f"動能：KD 嚴重超賣 (K={k:.1f})，具備技術性反彈契機。")
    elif k >= 80 and d >= 80:
        score -= 15
        reasons.append(f"動能：KD 高檔過熱 (K={k:.1f})，短期追高風險放大。")

    if rsi <= 30:
        score += 10
        reasons.append(f"心理：RSI 陷入恐慌超賣區 ({rsi:.1f})。")
    elif rsi >= 70:
        score -= 10
        reasons.append(f"心理：RSI 進入非理性超買區 ({rsi:.1f})。")

    return {
        "score": max(0, min(100, score)),
        "reasons": reasons,
        "indicators": {"k": round(k, 1), "d": round(d, 1), "rsi": round(rsi, 1),
                       "ma20": round(ma20, 2), "ma60": round(ma60, 2)},
    }
