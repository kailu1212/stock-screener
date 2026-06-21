import math
from collections import defaultdict
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import text as sa_text
import pandas as pd
from backend.database import get_db
from backend.models import Stock, StockPrice, Fundamental, Chip, StockSupplyChain, StockTag
from backend.scoring.technical import calc_technical_score
from backend.scoring.chips import calc_chips_score
from backend.screener.scoring import calc_quality_score
from backend.indicators.technical import calc_all_technical
from backend.indicators.fundamental import calc_pe
from backend.indicators.chips import calc_chips_summary
from backend.data.sync import sync_stock_history
from backend.services.treemap import (
    latest_trading_day,
    list_tag_stocks,
    period_start,
)

def _clean(records: list[dict]) -> list[dict]:
    return [{k: (None if isinstance(v, float) and math.isnan(v) else v) for k, v in row.items()} for row in records]

router = APIRouter(prefix="/stocks", tags=["stocks"])


@router.get("")
def list_stocks_by_tag(
    tag: str = Query(..., description="必填：要 drill-down 的 tag 名稱"),
    period: str = Query("1d", description="1d / 1w / 1m / 3m / ytd / 1y"),
    db: Session = Depends(get_db),
):
    """Drill-down：列出該 tag 下所有成員與漲跌幅。

    Response:
        {
          "tag": "AI伺服器",
          "period": "1d",
          "as_of": "2026-06-18",
          "stocks": [ {symbol, name, close, return_pct, market_cap}, ... ]
        }
    """
    try:
        end_date = latest_trading_day(db)
        start_date = period_start(period, end_date, db)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    stocks = list_tag_stocks(
        tag=tag, start_date=start_date, end_date=end_date, db=db,
    )
    return {
        "tag": tag,
        "period": period,
        "as_of": end_date.isoformat(),
        "stocks": stocks,
    }


@router.get("/search")
def search_stocks(q: str, db: Session = Depends(get_db)):
    """搜尋股票代碼或名稱，回傳最多 10 筆。"""
    if not q or len(q.strip()) < 1:
        return []
    q = q.strip()
    results = (
        db.query(Stock)
        .filter(
            (Stock.symbol.ilike(f"%{q}%")) | (Stock.name.ilike(f"%{q}%"))
        )
        .order_by(Stock.symbol)
        .limit(10)
        .all()
    )
    return [{"symbol": s.symbol, "name": s.name, "sector": s.industry} for s in results]


@router.get("/{symbol}")
def get_stock_detail(symbol: str, db: Session = Depends(get_db)):
    stock = db.query(Stock).filter_by(symbol=symbol).first()
    if not stock:
        raise HTTPException(status_code=404, detail="Stock not found")

    prices = db.query(StockPrice).filter_by(symbol=symbol).order_by(StockPrice.date).all()
    # EPS/PE：用最新有 eps_forecast 的季報
    latest_eps = (
        db.query(Fundamental)
        .filter(Fundamental.symbol == symbol, Fundamental.eps_forecast.isnot(None))
        .order_by(Fundamental.period.desc())
        .first()
    )
    # 毛利率：用最新有 gross_margin 的記錄
    latest_gm = (
        db.query(Fundamental)
        .filter(Fundamental.symbol == symbol, Fundamental.gross_margin.isnot(None))
        .order_by(Fundamental.period.desc())
        .first()
    )
    # YoY 營收：用最新有 revenue_yoy 的記錄
    latest_rev = (
        db.query(Fundamental)
        .filter(Fundamental.symbol == symbol, Fundamental.revenue_yoy.isnot(None))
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
    price_date = prices[-1].date.isoformat() if prices else None
    eps = latest_eps.eps_forecast if latest_eps else None
    pe = calc_pe(latest_price, eps)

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
        today_vol = int(df.iloc[-1]["volume"]) if df.iloc[-1].get("volume") else None
        avg_vol_5d = df["volume"].iloc[-6:-1].mean() if len(df) >= 6 else None
        vol_ratio = round(today_vol / avg_vol_5d, 2) if today_vol and avg_vol_5d and avg_vol_5d > 0 else None
        tech = {
            "above_ma20": bool(latest_price > ma20_val) if ma20_val and latest_price else False,
            "kd_k": float(latest_row["kd_k"]) if latest_row.get("kd_k") is not None else None,
            "rsi14": float(latest_row["rsi14"]) if latest_row.get("rsi14") is not None else None,
            "volume_today": today_vol,
            "volume_ratio": vol_ratio,
        }

    chips_date = chips[0].date.isoformat() if chips else None
    # 今日（最新一日）單日買賣超，單位：股，前端再除 1000 轉張
    latest_chip = chips[0] if chips else None
    today_chips = {
        "foreign_net_today": latest_chip.foreign_net if latest_chip else None,
        "trust_net_today": latest_chip.trust_net if latest_chip else None,
        "dealer_net_today": latest_chip.dealer_net if latest_chip else None,
    }

    gross_margin = latest_gm.gross_margin if latest_gm else None
    revenue_yoy = latest_rev.revenue_yoy if latest_rev else None
    margin_ratio = chips_summary.get("margin_ratio")

    quality_score = calc_quality_score({
        "eps_forecast": eps,
        "pe": pe,
        "gross_margin": gross_margin,
        "revenue_yoy": revenue_yoy,
        "margin_ratio": margin_ratio,
    })

    return {
        "symbol": stock.symbol,
        "name": stock.name,
        "industry": stock.industry,
        "market": stock.market,
        "listing_date": stock.listing_date,
        "founding_date": stock.founding_date,
        "chairman": stock.chairman,
        "ceo": stock.ceo,
        "spokesperson": stock.spokesperson,
        "phone": stock.phone,
        "address": stock.address,
        "paid_capital": stock.paid_capital,
        "website": stock.website,
        "price": latest_price,
        "price_date": price_date,
        "pe": pe,
        "eps_forecast": eps,
        "pb_ratio": latest_eps.pb_ratio if latest_eps else None,
        "dividend_yield": latest_eps.dividend_yield if latest_eps else None,
        "gross_margin": gross_margin,
        "revenue_yoy": revenue_yoy,
        "quality_score": quality_score,
        "chips_date": chips_date,
        **chips_summary,
        **today_chips,
        **tech,
    }

@router.get("/{symbol}/chart")
def get_stock_chart(symbol: str, days: int = 60, db: Session = Depends(get_db)):
    # 若歷史資料不足 60 筆，在背景補抓（不阻塞本次請求）
    count = db.query(StockPrice).filter_by(symbol=symbol).count()
    if count < 60:
        import threading
        from backend.database import SessionLocal as _SL
        def _bg():
            _db = _SL()
            try:
                sync_stock_history(_db, symbol)
            finally:
                _db.close()
        threading.Thread(target=_bg, daemon=True).start()

    # Fetch extra rows for MA/KD lookback, then trim to requested `days`
    LOOKBACK = 120
    prices = (
        db.query(StockPrice)
        .filter_by(symbol=symbol)
        .order_by(StockPrice.date.desc())
        .limit(days + LOOKBACK)
        .all()
    )
    if not prices:
        return {"symbol": symbol, "candles": [], "indicators": []}

    df = pd.DataFrame([
        {"date": p.date, "open": p.open, "high": p.high, "low": p.low,
         "close": p.close, "volume": p.volume}
        for p in reversed(prices)
    ])
    df = calc_all_technical(df)
    df = df.iloc[-days:]  # return only the requested window to the frontend

    return {
        "symbol": symbol,
        "candles": _clean(df[["date", "open", "high", "low", "close", "volume"]].to_dict("records")),
        "indicators": _clean(df[["date", "ma5", "ma10", "ma20", "ma60", "kd_k", "kd_d", "rsi14", "macd", "macd_signal", "macd_hist"]].to_dict("records")),
    }


@router.get("/{symbol}/supply-chain")
def get_supply_chain(symbol: str, db: Session = Depends(get_db)):
    """讀取預生成的 AI 摘要與供應鏈推測。L2 欄位缺漏時觸發 background fill。"""
    from backend.llm.on_demand import trigger_fill

    stock = db.query(Stock).filter_by(symbol=symbol).first()
    record = db.query(StockSupplyChain).filter_by(symbol=symbol).first()

    needs_fill = (
        stock is not None
        and not stock.is_etf
        and (
            record is None
            or record.generated_at is None
            or record.competitive_advantage is None
            or record.investment_thesis is None
            or record.risk_factor is None
        )
    )
    if needs_fill:
        trigger_fill(symbol)

    if not record:
        return {"available": False}
    return {
        "available": True,
        "asset_type": record.asset_type,
        "one_liner": record.one_liner,
        "tags": record.tags,
        "upstream": record.upstream,
        "midstream": record.midstream,
        "downstream": record.downstream,
        "holdings": record.holdings,
        "competitive_advantage": record.competitive_advantage,
        "investment_thesis": record.investment_thesis,
        "risk_factor": record.risk_factor,
        "generated_at": record.generated_at.isoformat() if record.generated_at else None,
    }


@router.get("/{symbol}/scores")
def get_scores(symbol: str, db: Session = Depends(get_db)):
    """即時計算量化評分（規則引擎，無 LLM）。"""
    stock = db.query(Stock).filter_by(symbol=symbol).first()
    if not stock:
        raise HTTPException(status_code=404, detail="Stock not found")
    return {
        "technical": calc_technical_score(symbol, db),
        "chips": calc_chips_score(symbol, db),
    }


@router.get("/{symbol}/sector-rs")
def get_sector_rs(symbol: str, db: Session = Depends(get_db)):
    """計算該 symbol 所屬各 tag（sector）的 20 日相對強度評分（0-100）。"""
    # 1. 取得該 symbol 的所有 tag
    tags = db.query(StockTag.tag).filter(StockTag.symbol == symbol).all()
    if not tags:
        return {"symbol": symbol, "sectors": []}

    tag_names = [t[0] for t in tags]
    results = []

    for tag in tag_names:
        # 2. 找出此 tag 的所有 symbols
        tag_symbols = db.query(StockTag.symbol).filter(StockTag.tag == tag).all()
        tag_symbol_list = [s[0] for s in tag_symbols]
        if not tag_symbol_list:
            continue

        # 3. 取最近 21 個交易日的收盤價（使用 ORM，避免 SQL Injection）
        recent_dates_subq = (
            db.query(StockPrice.date)
            .filter(StockPrice.symbol.in_(tag_symbol_list))
            .distinct()
            .order_by(StockPrice.date.desc())
            .limit(21)
            .scalar_subquery()
        )

        prices = (
            db.query(StockPrice.symbol, StockPrice.date, StockPrice.close)
            .filter(StockPrice.symbol.in_(tag_symbol_list))
            .filter(StockPrice.date.in_(recent_dates_subq))
            .order_by(StockPrice.symbol, StockPrice.date.desc())
            .all()
        )

        # 在 Python 端計算每支股票的 RS
        sym_prices: dict[str, list[float]] = defaultdict(list)
        for sym, date_, close in prices:
            sym_prices[sym].append(float(close))  # 已按 date DESC 排序，index 0 = 最新

        sym_rs: dict[str, float] = {}
        for sym, closes in sym_prices.items():
            if len(closes) >= 21 and closes[20] > 0:
                sym_rs[sym] = (closes[0] - closes[20]) / closes[20] * 100

        # 4. 計算每支股票的 RS，再取平均
        rs_values = list(sym_rs.values())

        if not rs_values:
            continue

        avg_rs = sum(rs_values) / len(rs_values)

        # 5. 轉換為 0-100 分數
        score = min(100, max(0, round(50 + avg_rs * 2)))
        results.append({"name": tag, "rs_score": score})

    # 6. 依 rs_score 降序，最多 5 筆
    results.sort(key=lambda x: x["rs_score"], reverse=True)
    return {"symbol": symbol, "sectors": results[:5]}
