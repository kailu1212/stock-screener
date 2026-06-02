# backend/data/sync.py
from datetime import datetime, date, timedelta
from sqlalchemy.orm import Session
from sqlalchemy.dialects.sqlite import insert
from backend.models import Stock, StockPrice, Chip, Fundamental, SyncLog
from backend.data.fetcher_yfinance import fetch_prices, fetch_stock_list
from backend.data.fetcher_finmind import fetch_chips, fetch_monthly_revenue, fetch_fundamentals

def _log(db: Session, sync_type: str, status: str, records: int = 0, error: str = None, started_at: datetime = None):
    log = SyncLog(
        sync_type=sync_type,
        status=status,
        records=records,
        error_msg=error,
        started_at=started_at or datetime.utcnow(),
        finished_at=datetime.utcnow(),
    )
    db.add(log)
    db.commit()

def sync_stock_list(db: Session) -> int:
    started = datetime.utcnow()
    try:
        stocks = fetch_stock_list()
        count = 0
        for s in stocks:
            stmt = insert(Stock).values(**s, updated_at=datetime.utcnow())
            stmt = stmt.on_conflict_do_update(
                index_elements=["symbol"],
                set_={"name": s["name"], "updated_at": datetime.utcnow()},
            )
            db.execute(stmt)
            count += 1
        db.commit()
        _log(db, "stock_list", "success", count, started_at=started)
        return count
    except Exception as e:
        db.rollback()
        _log(db, "stock_list", "failed", error=str(e), started_at=started)
        return 0

def sync_prices(db: Session, symbols: list[str] = None, days: int = 5) -> int:
    started = datetime.utcnow()
    if symbols is None:
        symbols = [r.symbol for r in db.query(Stock.symbol).all()]
    end = date.today()
    start = end - timedelta(days=days + 5)
    count = 0
    errors = 0
    for symbol in symbols:
        try:
            records = fetch_prices(symbol, start=start, end=end)
            for r in records:
                stmt = insert(StockPrice).values(**r)
                stmt = stmt.on_conflict_do_update(
                    index_elements=["symbol", "date"],
                    set_={k: r[k] for k in ("open", "high", "low", "close", "volume")},
                )
                db.execute(stmt)
                count += 1
        except Exception:
            errors += 1
    db.commit()
    status = "success" if errors == 0 else "partial"
    _log(db, "prices", status, count, started_at=started)
    return count

def sync_chips(db: Session, symbols: list[str] = None, days: int = 10) -> int:
    started = datetime.utcnow()
    if symbols is None:
        symbols = [r.symbol for r in db.query(Stock.symbol).all()]
    end = date.today()
    start = end - timedelta(days=days + 5)
    count = 0
    errors = 0
    for symbol in symbols:
        try:
            records = fetch_chips(symbol, start=start, end=end)
            for r in records:
                stmt = insert(Chip).values(**r)
                stmt = stmt.on_conflict_do_update(
                    index_elements=["symbol", "date"],
                    set_={k: r[k] for k in r if k not in ("symbol", "date")},
                )
                db.execute(stmt)
                count += 1
        except Exception:
            errors += 1
    db.commit()
    status = "success" if errors == 0 else "partial"
    _log(db, "chips", status, count, started_at=started)
    return count

def sync_fundamentals(db: Session, symbols: list[str] = None) -> int:
    started = datetime.utcnow()
    if symbols is None:
        symbols = [r.symbol for r in db.query(Stock.symbol).all()]
    start = date(date.today().year - 2, 1, 1)
    count = 0
    errors = 0
    for symbol in symbols:
        try:
            rev_records = fetch_monthly_revenue(symbol, start=start)
            fund_records = fetch_fundamentals(symbol, start=start)
            all_records = {r["period"]: r for r in rev_records}
            for r in fund_records:
                if r["period"] in all_records:
                    all_records[r["period"]].update(r)
                else:
                    all_records[r["period"]] = r
            for r in all_records.values():
                stmt = insert(Fundamental).values(**r)
                stmt = stmt.on_conflict_do_update(
                    index_elements=["symbol", "period"],
                    set_={k: r[k] for k in r if k not in ("symbol", "period")},
                )
                db.execute(stmt)
                count += 1
        except Exception:
            errors += 1
    db.commit()
    status = "success" if errors == 0 else "partial"
    _log(db, "fundamentals", status, count, started_at=started)
    return count
