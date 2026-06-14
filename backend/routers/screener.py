from collections import defaultdict
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import text
from backend.database import get_db
from backend.models import Stock, StockPrice, Fundamental, Chip
from backend.indicators.technical import calc_screener_signals
from backend.indicators.chips import calc_chips_summary
from backend.screener.pipeline import ScreenerParams, run_pipeline

router = APIRouter(prefix="/screener", tags=["screener"])


def _calc_pe(price, eps):
    if price and eps and eps > 0:
        return round(price / eps, 1)
    return None


@router.post("/run")
def run_screener(params: ScreenerParams, db: Session = Depends(get_db)):
    # --- 1. 一次性讀取所有資料（4 queries 取代 N*4 queries）---

    stocks_raw = db.query(Stock).all()
    stock_map = {s.symbol: s for s in stocks_raw}

    # 最近 90 根K線，用 ROW_NUMBER 取每支股票最新 90 筆
    prices_rows = db.execute(text("""
        SELECT symbol, open, high, low, close, volume
        FROM (
            SELECT symbol, open, high, low, close, volume,
                   ROW_NUMBER() OVER (PARTITION BY symbol ORDER BY date DESC) AS rn
            FROM stock_prices
        ) t
        WHERE rn <= 90
        ORDER BY symbol, rn DESC
    """)).fetchall()

    # fundamentals：取每支股票最新一筆（含 eps/pb/dividend），最新一筆有 gross_margin，最新一筆有 revenue_yoy
    fund_rows = db.execute(text("""
        SELECT symbol, period, eps_forecast, gross_margin, revenue_yoy, dividend_yield, pb_ratio
        FROM fundamentals
        ORDER BY symbol, period DESC
    """)).fetchall()

    # chips：每支股票最近 5 筆，ORDER BY date ASC 讓 records[0]=最舊、records[-1]=最新
    chip_rows = db.execute(text("""
        SELECT symbol, foreign_net, trust_net, dealer_net, margin_ratio, margin_balance
        FROM (
            SELECT symbol, foreign_net, trust_net, dealer_net, margin_ratio, margin_balance,
                   ROW_NUMBER() OVER (PARTITION BY symbol ORDER BY date DESC) AS rn
            FROM chips
            WHERE margin_balance IS NOT NULL
        ) t
        WHERE rn <= 20
        ORDER BY symbol, rn DESC
    """)).fetchall()

    # --- 2. Python 裡分組 ---

    prices_by_symbol: dict[str, list] = defaultdict(list)
    for r in prices_rows:
        prices_by_symbol[r.symbol].append(r)

    # fundamentals：每種 field 取最新一筆有值的
    latest_fund: dict[str, dict] = {}       # eps/pb/dividend
    latest_gm: dict[str, float] = {}        # gross_margin
    latest_yoy: dict[str, float] = {}       # revenue_yoy

    seen_fund: set[str] = set()
    seen_gm: set[str] = set()
    seen_yoy: set[str] = set()
    yoy_history: dict[str, list[float]] = defaultdict(list)  # up to 12 months, DESC order

    for r in fund_rows:
        sym = r.symbol
        if sym not in seen_fund:
            seen_fund.add(sym)
            latest_fund[sym] = {
                "eps_forecast": r.eps_forecast,
                "dividend_yield": r.dividend_yield,
                "pb_ratio": r.pb_ratio,
            }
        if sym not in seen_gm and r.gross_margin is not None:
            seen_gm.add(sym)
            latest_gm[sym] = r.gross_margin
        if sym not in seen_yoy and r.revenue_yoy is not None:
            seen_yoy.add(sym)
            latest_yoy[sym] = r.revenue_yoy
        if r.revenue_yoy is not None and len(yoy_history[r.symbol]) < 12:
            yoy_history[r.symbol].append(r.revenue_yoy)

    chips_by_symbol: dict[str, list] = defaultdict(list)
    chips_latest: dict[str, dict] = {}  # rn=1 (最新一日)
    for r in chip_rows:
        chips_by_symbol[r.symbol].append({
            "foreign_net": r.foreign_net,
            "trust_net": r.trust_net,
            "dealer_net": r.dealer_net,
            "margin_ratio": r.margin_ratio,
            "margin_balance": r.margin_balance,
        })
    # chips SQL 無 ORDER BY，額外查最新一日
    latest_chip_rows = db.execute(text("""
        SELECT symbol, foreign_net, trust_net
        FROM (
            SELECT symbol, foreign_net, trust_net,
                   ROW_NUMBER() OVER (PARTITION BY symbol ORDER BY date DESC) AS rn
            FROM chips
        ) t WHERE rn = 1
    """)).fetchall()
    for r in latest_chip_rows:
        chips_latest[r.symbol] = {"foreign_net": r.foreign_net, "trust_net": r.trust_net}

    # --- 3. 逐支股票組裝（純 Python，無 DB IO）---

    all_data = []
    for symbol, stock in stock_map.items():
        prices = prices_by_symbol.get(symbol)
        if not prices:
            continue

        signals = calc_screener_signals(prices)
        latest_close     = signals["latest_close"]
        price_change     = signals["price_change"]
        price_change_pct = signals["price_change_pct"]
        volume_ratio     = signals["volume_ratio"]
        avg_volume_20d   = signals["avg_volume_20d"]
        volume_ratio_20d = signals["volume_ratio_20d"]
        above_ma20       = signals["above_ma20"]
        above_ma60       = signals["above_ma60"]
        kd_k             = signals["kd_k"]
        rsi14            = signals["rsi14"]
        rsi_was_oversold = signals["rsi_was_oversold"]
        rsi_rising       = signals["rsi_rising"]

        # Revenue YoY derived signals
        yoy_hist = yoy_history.get(symbol, [])
        revenue_yoy_3m_avg = (
            round(sum(yoy_hist[:3]) / len(yoy_hist[:3]), 1) if len(yoy_hist) >= 3 else None
        )
        latest_yoy_val = latest_yoy.get(symbol)
        revenue_yoy_12m_high = (
            (latest_yoy_val is not None and len(yoy_hist) >= 12 and latest_yoy_val >= max(yoy_hist))
            if len(yoy_hist) >= 12 else None
        )

        # Foreign net 20-day average (from extended chips_by_symbol, up to 20 rows)
        chip_recs = chips_by_symbol.get(symbol, [])
        fn_vals = [r.get("foreign_net") or 0 for r in chip_recs]
        foreign_net_20d_avg = round(sum(fn_vals) / len(fn_vals)) if len(fn_vals) >= 5 else None

        latest_chip = chips_latest.get(symbol, {})
        foreign_net_today = latest_chip.get("foreign_net")
        trust_net_today   = latest_chip.get("trust_net")

        chips_summary = calc_chips_summary(chips_by_symbol.get(symbol, []))

        fund = latest_fund.get(symbol, {})
        eps = fund.get("eps_forecast")
        pe = _calc_pe(latest_close, eps)

        all_data.append({
            "symbol": symbol,
            "name": stock.name,
            "industry": stock.industry,
            "market": stock.market,
            "price": latest_close,
            "price_change": price_change,
            "price_change_pct": price_change_pct,
            "volume_ratio": volume_ratio,
            "foreign_net_today": foreign_net_today,
            "trust_net_today": trust_net_today,
            "eps_forecast": eps,
            "gross_margin": latest_gm.get(symbol),
            "revenue_yoy": latest_yoy.get(symbol),
            "pe": pe,
            "dividend_yield": fund.get("dividend_yield"),
            "pb_ratio": fund.get("pb_ratio"),
            "above_ma20": above_ma20,
            "above_ma60": above_ma60,
            "kd_k": kd_k,
            "rsi14": rsi14,
            "rsi_was_oversold": rsi_was_oversold,
            "rsi_rising": rsi_rising,
            **chips_summary,
            "avg_volume_20d":       avg_volume_20d,
            "volume_ratio_20d":     volume_ratio_20d,
            "revenue_yoy_3m_avg":   revenue_yoy_3m_avg,
            "revenue_yoy_12m_high": revenue_yoy_12m_high,
            "foreign_net_20d_avg":  foreign_net_20d_avg,
        })

    return run_pipeline(all_data, params, db)
