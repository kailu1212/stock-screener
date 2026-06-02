from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
import pandas as pd
from backend.database import get_db
from backend.models import Stock, StockPrice, Fundamental, Chip
from backend.indicators.technical import calc_all_technical
from backend.indicators.fundamental import calc_pe
from backend.indicators.chips import calc_chips_summary

router = APIRouter(prefix="/stocks", tags=["stocks"])

@router.get("/{symbol}")
def get_stock_detail(symbol: str, db: Session = Depends(get_db)):
    stock = db.query(Stock).filter_by(symbol=symbol).first()
    if not stock:
        raise HTTPException(status_code=404, detail="Stock not found")

    prices = db.query(StockPrice).filter_by(symbol=symbol).order_by(StockPrice.date).all()
    latest_fund = (
        db.query(Fundamental)
        .filter_by(symbol=symbol)
        .order_by(Fundamental.period.desc())
        .first()
    )
    chips = (
        db.query(Chip)
        .filter_by(symbol=symbol)
        .order_by(Chip.date.desc())
        .limit(20)
        .all()
    )

    latest_price = prices[-1].close if prices else None
    pe = calc_pe(latest_price, latest_fund.eps_forecast if latest_fund else None)

    chips_records = [
        {"date": str(c.date), "foreign_net": c.foreign_net, "trust_net": c.trust_net,
         "dealer_net": c.dealer_net, "margin_balance": c.margin_balance,
         "short_balance": c.short_balance, "margin_ratio": c.margin_ratio}
        for c in reversed(chips)
    ]
    chips_summary = calc_chips_summary(chips_records)

    # 計算技術指標
    tech = {"above_ma20": False, "kd_k": None, "rsi14": None}
    if len(prices) >= 20:
        df = pd.DataFrame([
            {"date": p.date, "open": p.open, "high": p.high,
             "low": p.low, "close": p.close, "volume": p.volume}
            for p in prices
        ])
        df = calc_all_technical(df)
        latest_row = df.iloc[-1]
        ma20_val = latest_row.get("ma20")
        tech = {
            "above_ma20": bool(latest_price > ma20_val) if ma20_val and latest_price else False,
            "kd_k": float(latest_row["kd_k"]) if latest_row.get("kd_k") is not None else None,
            "rsi14": float(latest_row["rsi14"]) if latest_row.get("rsi14") is not None else None,
        }

    return {
        "symbol": stock.symbol,
        "name": stock.name,
        "price": latest_price,
        "pe": pe,
        "eps_forecast": latest_fund.eps_forecast if latest_fund else None,
        "gross_margin": latest_fund.gross_margin if latest_fund else None,
        "revenue_yoy": latest_fund.revenue_yoy if latest_fund else None,
        **chips_summary,
        **tech,
    }

@router.get("/{symbol}/chart")
def get_stock_chart(symbol: str, days: int = 60, db: Session = Depends(get_db)):
    prices = (
        db.query(StockPrice)
        .filter_by(symbol=symbol)
        .order_by(StockPrice.date.desc())
        .limit(days)
        .all()
    )
    if not prices:
        raise HTTPException(status_code=404, detail="No price data")

    df = pd.DataFrame([
        {"date": p.date, "open": p.open, "high": p.high, "low": p.low,
         "close": p.close, "volume": p.volume}
        for p in reversed(prices)
    ])
    df = calc_all_technical(df)

    return {
        "symbol": symbol,
        "candles": df[["date", "open", "high", "low", "close", "volume"]].to_dict("records"),
        "indicators": df[["date", "ma5", "ma10", "ma20", "kd_k", "kd_d", "rsi14", "macd", "macd_signal", "macd_hist"]].to_dict("records"),
    }
