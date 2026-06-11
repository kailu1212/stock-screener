import time
import logging
from collections import defaultdict
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import text as sa_text
from backend.database import get_db
from backend.models import Stock

_logger = logging.getLogger(__name__)

# ^TWII cache: (rs_20d, timestamp)
_twii_rs_cache: dict = {"rs": None, "ts": 0.0}
_TWII_CACHE_TTL = 3600  # 1 hour


def _fetch_twii_rs() -> float | None:
    """取得台股加權指數(^TWII) 20日相對強度，快取 1 小時。"""
    now = time.time()
    if _twii_rs_cache["rs"] is not None and now - _twii_rs_cache["ts"] < _TWII_CACHE_TTL:
        return _twii_rs_cache["rs"]
    try:
        from backend.routers.global_market import _fetch_yahoo_bars
        bars = _fetch_yahoo_bars("^TWII", days=30)
        if bars and len(bars) >= 21:
            rs = (bars[0]["c"] - bars[20]["c"]) / bars[20]["c"] * 100
            _twii_rs_cache["rs"] = round(rs, 2)
            _twii_rs_cache["ts"] = now
            return _twii_rs_cache["rs"]
    except Exception as e:
        _logger.warning("_fetch_twii_rs failed: %s", e)
    return None

router = APIRouter(prefix="/chips", tags=["chips"])


@router.get("/sector-flow")
def sector_flow(days: int = 5, db: Session = Depends(get_db)):
    """
    過去 N 天三大法人按產業別加總買賣超（千股）。
    days=1 → 今日；days=5 → 近五個交易日。
    """
    rows = db.execute(sa_text("""
        SELECT
            s.industry,
            CAST(COALESCE(SUM(CAST(c.foreign_net AS FLOAT) * sp.close / 1000000.0), 0) AS INTEGER) AS foreign_net,
            CAST(COALESCE(SUM(CAST(c.trust_net   AS FLOAT) * sp.close / 1000000.0), 0) AS INTEGER) AS trust_net,
            CAST(COALESCE(SUM(CAST(c.dealer_net  AS FLOAT) * sp.close / 1000000.0), 0) AS INTEGER) AS dealer_net,
            COUNT(DISTINCT c.date) AS data_days
        FROM chips c
        JOIN stocks s ON c.symbol = s.symbol
        JOIN stock_prices sp ON sp.symbol = c.symbol AND sp.date = c.date
        WHERE c.date IN (
            SELECT date FROM (
                SELECT date, COUNT(*) AS cnt FROM chips
                WHERE foreign_net IS NOT NULL
                GROUP BY date
                HAVING cnt >= 200
                ORDER BY date DESC
                LIMIT :days
            )
        )
        AND s.industry IS NOT NULL
        GROUP BY s.industry
        ORDER BY (
            COALESCE(SUM(CAST(c.foreign_net AS FLOAT) * sp.close), 0) +
            COALESCE(SUM(CAST(c.trust_net   AS FLOAT) * sp.close), 0) +
            COALESCE(SUM(CAST(c.dealer_net  AS FLOAT) * sp.close), 0)
        ) DESC
    """), {"days": days}).fetchall()

    return [
        {
            "industry": r[0],
            "foreign_net": r[1],
            "trust_net":   r[2],
            "dealer_net":  r[3],
            "total_net":   r[1] + r[2] + r[3],
            "data_days":   r[4],
        }
        for r in rows
    ]


@router.get("/sector-strength")
def sector_strength(db: Session = Depends(get_db)):
    """
    強勢族群綜合評分：RS相對強度 + Breadth同步比例 + 法人連續買超天數 + 外資投信共識
    """
    # 1. Industry mapping
    stock_industries = {
        s.symbol: s.industry
        for s in db.query(Stock.symbol, Stock.industry).filter(Stock.industry.isnot(None)).all()
    }

    # 2. Last 21 trading days prices (for 20-day RS & today breadth)
    prices_rows = db.execute(sa_text("""
        SELECT symbol, close,
               LAG(close, 1) OVER (PARTITION BY symbol ORDER BY date) AS prev_close,
               ROW_NUMBER() OVER (PARTITION BY symbol ORDER BY date DESC) AS rn,
               NTH_VALUE(close, 21) OVER (
                   PARTITION BY symbol ORDER BY date DESC
                   ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
               ) AS close_20d
        FROM stock_prices
        WHERE date IN (SELECT DISTINCT date FROM stock_prices ORDER BY date DESC LIMIT 21)
    """)).fetchall()

    sym_data: dict = {}
    for symbol, close, prev_close, rn, close_20d in prices_rows:
        if symbol not in sym_data:
            sym_data[symbol] = {}
        if rn == 1:
            sym_data[symbol]['close'] = close
            if prev_close and prev_close > 0:
                sym_data[symbol]['today_chg'] = (close - prev_close) / prev_close * 100
        if close_20d and close_20d > 0 and rn == 1:
            sym_data[symbol]['rs_20d'] = (close - close_20d) / close_20d * 100

    twii_rs = _fetch_twii_rs()
    if twii_rs is not None:
        market_rs = twii_rs
    else:
        all_rs = [d['rs_20d'] for d in sym_data.values() if 'rs_20d' in d]
        market_rs = sum(all_rs) / len(all_rs) if all_rs else 0

    # 3. Aggregate by industry
    ind_stats: dict = defaultdict(lambda: {'rs_list': [], 'up': 0, 'total': 0})
    for sym, d in sym_data.items():
        ind = stock_industries.get(sym)
        if not ind:
            continue
        if 'rs_20d' in d:
            ind_stats[ind]['rs_list'].append(d['rs_20d'])
        if 'today_chg' in d:
            ind_stats[ind]['total'] += 1
            if d['today_chg'] > 0:
                ind_stats[ind]['up'] += 1

    # 4. Consecutive buying days (foreign + trust) per industry
    consec_rows = db.execute(sa_text("""
        SELECT s.industry, c.date,
               SUM(c.foreign_net + c.trust_net) AS net
        FROM chips c
        JOIN stocks s ON c.symbol = s.symbol
        WHERE c.date IN (
            SELECT date FROM (
                SELECT date, COUNT(*) AS cnt FROM chips
                WHERE foreign_net IS NOT NULL
                GROUP BY date HAVING cnt >= 200
                ORDER BY date DESC LIMIT 20
            )
        )
          AND s.industry IS NOT NULL
        GROUP BY s.industry, c.date
        ORDER BY s.industry, c.date DESC
    """)).fetchall()

    consec_by_ind: dict = defaultdict(list)
    for ind, _date, net in consec_rows:
        consec_by_ind[ind].append(net)

    def _consec(nets: list) -> int:
        count = 0
        for n in nets:
            if n and n > 0:
                count += 1
            else:
                break
        return count

    # 5. 5-day foreign/trust direction
    flow5_rows = db.execute(sa_text("""
        SELECT s.industry,
               COALESCE(SUM(c.foreign_net), 0) AS foreign_net,
               COALESCE(SUM(c.trust_net),   0) AS trust_net
        FROM chips c
        JOIN stocks s ON c.symbol = s.symbol
        WHERE c.date IN (
            SELECT date FROM (
                SELECT date, COUNT(*) AS cnt FROM chips
                WHERE foreign_net IS NOT NULL
                GROUP BY date HAVING cnt >= 200
                ORDER BY date DESC LIMIT 5
            )
        )
          AND s.industry IS NOT NULL
        GROUP BY s.industry
    """)).fetchall()
    flow5 = {r[0]: {'foreign_net': r[1], 'trust_net': r[2]} for r in flow5_rows}

    # 6. Compile & score
    results = []
    for ind, d in ind_stats.items():
        if not d['rs_list']:
            continue
        avg_rs = sum(d['rs_list']) / len(d['rs_list'])
        rel_rs = avg_rs - market_rs
        breadth = d['up'] / d['total'] * 100 if d['total'] > 0 else 0
        consec = _consec(consec_by_ind.get(ind, []))
        f5 = flow5.get(ind, {})
        foreign_pos = (f5.get('foreign_net') or 0) > 0
        trust_pos = (f5.get('trust_net') or 0) > 0

        rs_pts      = 30 if rel_rs > 5 else (20 if rel_rs > 2 else (10 if rel_rs > 0 else 0))
        breadth_pts = 25 if breadth > 70 else (15 if breadth > 50 else (5 if breadth > 30 else 0))
        consec_pts  = 25 if consec >= 5 else (15 if consec >= 3 else (5 if consec >= 1 else 0))
        consensus   = 20 if (foreign_pos and trust_pos) else (10 if (foreign_pos or trust_pos) else 0)
        score = rs_pts + breadth_pts + consec_pts + consensus
        # rel_RS 為負（輸給大盤）→ 上限 50，防止防禦型族群靠連買天數空降排名
        if rel_rs <= 0:
            score = min(score, 50)

        results.append({
            'industry':        ind,
            'stock_count':     len(d['rs_list']),
            'rs_20d':          round(avg_rs, 1),
            'rel_rs':          round(rel_rs, 1),
            'breadth':         round(breadth),
            'consecutive_days': consec,
            'foreign_positive': foreign_pos,
            'trust_positive':   trust_pos,
            'score':            score,
        })

    results.sort(key=lambda x: x['score'], reverse=True)
    return results
