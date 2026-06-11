# backend/routers/analyst_ratings.py
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy import text as sa_text
from sqlalchemy.orm import Session

from backend.database import get_db

router = APIRouter(prefix="/analyst-ratings", tags=["analyst_ratings"])

LOOKBACK_DAYS = 180

_LIST_SQL = sa_text("""
SELECT
  a.rating_date, a.symbol, s.name,
  a.analyst_source, a.action, a.old_rating, a.new_rating,
  a.old_target, a.new_target,
  sp.close AS current_price,
  CASE WHEN sp.close > 0 AND a.new_target IS NOT NULL
       THEN (a.new_target - sp.close) / sp.close * 100 END AS upside_pct
FROM analyst_ratings a
JOIN stocks s ON s.symbol = a.symbol
LEFT JOIN stock_prices sp ON sp.symbol = a.symbol
  AND sp.date = (SELECT MAX(date) FROM stock_prices WHERE symbol = a.symbol)
WHERE a.rating_date >= date('now', '-' || :days || ' days')
  AND (:action IS NULL OR a.action = :action)
  AND (:new_rating IS NULL OR a.new_rating = :new_rating)
  AND (:min_upside IS NULL
       OR (sp.close > 0 AND a.new_target IS NOT NULL
           AND (a.new_target - sp.close) / sp.close * 100 >= :min_upside))
ORDER BY a.rating_date DESC, upside_pct DESC NULLS LAST
LIMIT :limit
""")

_LIST_TOTAL_SQL = sa_text("""
SELECT COUNT(*) FROM analyst_ratings a
LEFT JOIN stock_prices sp ON sp.symbol = a.symbol
  AND sp.date = (SELECT MAX(date) FROM stock_prices WHERE symbol = a.symbol)
WHERE a.rating_date >= date('now', '-' || :days || ' days')
  AND (:action IS NULL OR a.action = :action)
  AND (:new_rating IS NULL OR a.new_rating = :new_rating)
  AND (:min_upside IS NULL
       OR (sp.close > 0 AND a.new_target IS NOT NULL
           AND (a.new_target - sp.close) / sp.close * 100 >= :min_upside))
""")

_LIST_SUMMARY_SQL = sa_text("""
SELECT
  SUM(CASE WHEN a.action='升'   THEN 1 ELSE 0 END) AS upgrades,
  SUM(CASE WHEN a.action='降'   THEN 1 ELSE 0 END) AS downgrades,
  SUM(CASE WHEN a.action='重申' THEN 1 ELSE 0 END) AS reaffirms,
  SUM(CASE WHEN a.action='初評' THEN 1 ELSE 0 END) AS initiations,
  AVG(CASE WHEN sp.close > 0 AND a.new_target IS NOT NULL
           THEN (a.new_target - sp.close) / sp.close * 100 END) AS avg_upside_pct
FROM analyst_ratings a
LEFT JOIN stock_prices sp ON sp.symbol = a.symbol
  AND sp.date = (SELECT MAX(date) FROM stock_prices WHERE symbol = a.symbol)
WHERE a.rating_date >= date('now', '-' || :days || ' days')
  AND (:action IS NULL OR a.action = :action)
  AND (:new_rating IS NULL OR a.new_rating = :new_rating)
  AND (:min_upside IS NULL
       OR (sp.close > 0 AND a.new_target IS NOT NULL
           AND (a.new_target - sp.close) / sp.close * 100 >= :min_upside))
""")

_AS_OF_SQL = sa_text("""
SELECT MAX(finished_at) FROM sync_logs
WHERE sync_type='analyst_ratings' AND status='success'
""")


@router.get("")
def list_ratings(
    days: int = 7,
    action: Optional[str] = None,
    new_rating: Optional[str] = None,
    min_upside: Optional[float] = None,
    limit: int = 100,
    db: Session = Depends(get_db),
) -> dict:
    days = max(1, min(int(days), 365))
    limit = max(1, min(int(limit), 500))

    params = {
        "days": days, "action": action, "new_rating": new_rating,
        "min_upside": min_upside, "limit": limit,
    }
    rows = db.execute(_LIST_SQL, params).mappings().all()
    total = db.execute(_LIST_TOTAL_SQL, params).scalar() or 0
    summary_row = db.execute(_LIST_SUMMARY_SQL, params).mappings().first() or {}
    as_of = db.execute(_AS_OF_SQL).scalar()
    return {
        "rows": [dict(r) for r in rows],
        "total": int(total),
        "summary": {
            "upgrades": int(summary_row.get("upgrades") or 0),
            "downgrades": int(summary_row.get("downgrades") or 0),
            "reaffirms": int(summary_row.get("reaffirms") or 0),
            "initiations": int(summary_row.get("initiations") or 0),
            "avg_upside_pct": (float(summary_row["avg_upside_pct"])
                               if summary_row.get("avg_upside_pct") is not None else None),
        },
        "as_of": as_of.isoformat() if isinstance(as_of, datetime) else as_of,
    }


_BY_SYMBOL_HISTORY_SQL = sa_text(f"""
SELECT
  a.rating_date, a.symbol, COALESCE(s.name, '') AS name,
  a.analyst_source, a.action, a.old_rating, a.new_rating,
  a.old_target, a.new_target,
  sp.close AS current_price,
  CASE WHEN sp.close > 0 AND a.new_target IS NOT NULL
       THEN (a.new_target - sp.close) / sp.close * 100 END AS upside_pct
FROM analyst_ratings a
LEFT JOIN stocks s ON s.symbol = a.symbol
LEFT JOIN stock_prices sp ON sp.symbol = a.symbol
  AND sp.date = (SELECT MAX(date) FROM stock_prices WHERE symbol = a.symbol)
WHERE a.symbol = :sym
  AND a.rating_date >= date('now', '-{LOOKBACK_DAYS} days')
ORDER BY a.rating_date DESC
""")

_BY_SYMBOL_SUMMARY_SQL = sa_text(f"""
SELECT
  COUNT(*) AS total_events_180d,
  SUM(CASE WHEN action = '升'   THEN 1 ELSE 0 END) AS upgrades_180d,
  SUM(CASE WHEN action = '降'   THEN 1 ELSE 0 END) AS downgrades_180d,
  SUM(CASE WHEN action = '重申' THEN 1 ELSE 0 END) AS reaffirms_180d,
  SUM(CASE WHEN action = '初評' THEN 1 ELSE 0 END) AS initiations_180d,
  (SELECT new_target  FROM analyst_ratings
     WHERE symbol = :sym AND new_target IS NOT NULL
     ORDER BY rating_date DESC LIMIT 1) AS latest_target,
  (SELECT rating_date FROM analyst_ratings
     WHERE symbol = :sym AND new_target IS NOT NULL
     ORDER BY rating_date DESC LIMIT 1) AS latest_target_date
FROM analyst_ratings
WHERE symbol = :sym
  AND rating_date >= date('now', '-{LOOKBACK_DAYS} days')
""")

_STOCK_NAME_SQL = sa_text("SELECT name FROM stocks WHERE symbol = :sym")


@router.get("/symbol/{symbol}")
def by_symbol(symbol: str, db: Session = Depends(get_db)) -> dict:
    name = db.execute(_STOCK_NAME_SQL, {"sym": symbol}).scalar() or ""
    rows = db.execute(_BY_SYMBOL_HISTORY_SQL, {"sym": symbol}).mappings().all()
    summary_row = db.execute(_BY_SYMBOL_SUMMARY_SQL, {"sym": symbol}).mappings().first() or {}
    return {
        "symbol": symbol,
        "name": name,
        "ratings": [dict(r) for r in rows],
        "summary": {
            "total_events_180d": int(summary_row.get("total_events_180d") or 0),
            "upgrades_180d":     int(summary_row.get("upgrades_180d") or 0),
            "downgrades_180d":   int(summary_row.get("downgrades_180d") or 0),
            "reaffirms_180d":    int(summary_row.get("reaffirms_180d") or 0),
            "initiations_180d":  int(summary_row.get("initiations_180d") or 0),
            "latest_target":      summary_row.get("latest_target"),
            "latest_target_date": summary_row.get("latest_target_date"),
        },
    }
