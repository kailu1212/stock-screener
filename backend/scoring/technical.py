from __future__ import annotations

from sqlalchemy.orm import Session
import pandas as pd

from backend.models import StockPrice
from backend.indicators.technical import calc_kd, calc_rsi


def calc_technical_score(symbol: str, db: Session) -> dict:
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

    vol_today = df["volume"].iloc[-1]
    vol_5d_avg = df["volume"].iloc[-6:-1].mean()
    vol_today_lots: int | None = int(round(float(vol_today) / 1000)) if pd.notna(vol_today) and float(vol_today) > 0 else None
    vol_ratio: float | None = round(float(vol_today) / float(vol_5d_avg), 2) if pd.notna(vol_today) and pd.notna(vol_5d_avg) and float(vol_5d_avg) > 0 else None

    k_val  = df["kd_k"].iloc[-1]
    d_val  = df["kd_d"].iloc[-1]
    k_prev = df["kd_k"].iloc[-2]
    d_prev = df["kd_d"].iloc[-2]
    rsi_val  = df["rsi14"].iloc[-1]
    rsi_prev = df["rsi14"].iloc[-2]

    k = float(k_val)  if k_val  is not None and pd.notna(k_val)  else 50.0
    d = float(d_val)  if d_val  is not None and pd.notna(d_val)  else 50.0
    kp = float(k_prev) if k_prev is not None and pd.notna(k_prev) else 50.0
    dp = float(d_prev) if d_prev is not None and pd.notna(d_prev) else 50.0
    rsi  = float(rsi_val)  if rsi_val  is not None and pd.notna(rsi_val)  else 50.0
    rsip = float(rsi_prev) if rsi_prev is not None and pd.notna(rsi_prev) else 50.0

    score = 50
    reasons: list[str] = []

    # ── MA 趨勢 ──
    consolidation = abs(ma20 - ma60) / ma60 < 0.015
    if consolidation:
        ma_trend = "CONSOLIDATION"
    elif today_close > ma20 > ma60:
        score += 10
        ma_trend = "BULL_ALIGN"
        reasons.append("趨勢：多頭排列，股價處於強勢主升段。")
    elif ma20 > today_close >= ma60:
        score += 15
        ma_trend = "BULL_PULLBACK"
        reasons.append("趨勢：多頭拉回，守穩季線防禦支撐區（波段加碼點）。")
    elif today_close < ma20 < ma60:
        score -= 30
        ma_trend = "BEAR_ALIGN"
        reasons.append("趨勢：空頭排列，股價走勢疲弱，建議觀望。")
    else:
        ma_trend = "CONSOLIDATION"

    # ── KD 超買超賣極端值 ──
    if k <= 20 and d <= 20:
        score += 15
        reasons.append(f"動能：KD 嚴重超賣 (K={k:.1f})，具備技術性反彈契機。")
    elif k >= 80 and d >= 80:
        score -= 15
        reasons.append(f"動能：KD 高檔過熱 (K={k:.1f})，短期追高風險放大。")

    # ── KD 交叉偵測 ──
    kd_signal = "NONE"
    if k > d and kp <= dp:
        kd_signal = "GOLDEN_CROSS"
        if k < 50:
            score += 10
            reasons.append(f"動能：KD 低檔黃金交叉 (K={k:.1f})，動能由空轉多。")
        else:
            reasons.append(f"動能：KD 黃金交叉 (K={k:.1f})。")
    elif k < d and kp >= dp:
        kd_signal = "DEATH_CROSS"
        if k > 50:
            score -= 10
            reasons.append(f"動能：KD 高檔死亡交叉 (K={k:.1f})，動能由多轉空。")
        else:
            reasons.append(f"動能：KD 死亡交叉 (K={k:.1f})。")

    # ── RSI 極端值 ──
    if rsi <= 30:
        score += 10
        reasons.append(f"心理：RSI 陷入恐慌超賣區 ({rsi:.1f})。")
    elif rsi >= 70:
        score -= 10
        reasons.append(f"心理：RSI 進入非理性超買區 ({rsi:.1f})。")

    # ── RSI Slope（2 日動能方向）──
    if rsi > rsip:
        rsi_signal = "RSI_MOMENTUM_UP"
    elif rsi < rsip:
        rsi_signal = "RSI_MOMENTUM_DOWN"
    else:
        rsi_signal = "RSI_FLAT"

    return {
        "score": max(0, min(100, score)),
        "reasons": reasons,
        "indicators": {
            "k": round(k, 1),
            "d": round(d, 1),
            "rsi": round(rsi, 1),
            "ma20": round(ma20, 2),
            "ma60": round(ma60, 2),
            "kd_signal": kd_signal,
            "rsi_signal": rsi_signal,
            "ma_trend": ma_trend,
            "volume_today": vol_today_lots,
            "volume_ratio": vol_ratio,
        },
    }
