from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from backend.database import get_db
from backend.models import Stock, StockPrice, Fundamental, Chip
from backend.indicators.fundamental import calc_pe
from backend.indicators.chips import calc_chips_summary
from backend.screener.pipeline import ScreenerParams, run_pipeline

router = APIRouter(prefix="/screener", tags=["screener"])

@router.post("/run")
def run_screener(params: ScreenerParams, db: Session = Depends(get_db)):
    stocks_raw = db.query(Stock).all()
    all_data = []

    for stock in stocks_raw:
        prices = (
            db.query(StockPrice)
            .filter_by(symbol=stock.symbol)
            .order_by(StockPrice.date.desc())
            .limit(25)
            .all()
        )
        if not prices:
            continue

        latest_fund = (
            db.query(Fundamental)
            .filter_by(symbol=stock.symbol)
            .order_by(Fundamental.period.desc())
            .first()
        )
        chips = (
            db.query(Chip)
            .filter_by(symbol=stock.symbol)
            .order_by(Chip.date.desc())
            .limit(5)
            .all()
        )

        latest_price = prices[0].close
        eps_forecast = latest_fund.eps_forecast if latest_fund else None
        chips_records = [
            {"foreign_net": c.foreign_net, "trust_net": c.trust_net,
             "margin_ratio": c.margin_ratio}
            for c in chips
        ]
        chips_summary = calc_chips_summary(chips_records)

        closes = [p.close for p in reversed(prices)]
        above_ma20 = False
        if len(closes) >= 20:
            ma20 = sum(closes[-20:]) / 20
            above_ma20 = closes[-1] > ma20

        all_data.append({
            "symbol": stock.symbol,
            "name": stock.name,
            "price": latest_price,
            "eps_forecast": eps_forecast,
            "gross_margin": latest_fund.gross_margin if latest_fund else None,
            "revenue_yoy": latest_fund.revenue_yoy if latest_fund else None,
            "pe": calc_pe(latest_price, eps_forecast),
            "above_ma20": above_ma20,
            "kd_k": None,
            **chips_summary,
        })

    return run_pipeline(all_data, params)
