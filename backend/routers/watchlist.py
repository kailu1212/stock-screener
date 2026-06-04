from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import text as sa_text
from pydantic import BaseModel
from typing import Optional, List
from backend.database import get_db
from backend.models import Watchlist

router = APIRouter(prefix="/watchlist", tags=["watchlist"])

class WatchlistAdd(BaseModel):
    symbol: str
    note: Optional[str] = None

@router.get("/")
def get_watchlist(db: Session = Depends(get_db)):
    items = db.query(Watchlist).all()
    if not items:
        return []
    symbols = [w.symbol for w in items]
    note_map = {w.symbol: w.note for w in items}
    added_map = {w.symbol: w.added_at for w in items}

    # 動態展開 IN 子句（SQLite 不支援 :syms tuple 綁定）
    in_clause = ", ".join(f":s{i}" for i in range(len(symbols)))
    params = {f"s{i}": sym for i, sym in enumerate(symbols)}

    # 最新兩日股價（計算漲跌幅用）
    rows = db.execute(sa_text(f"""
        SELECT p.symbol, s.name, p.close, p.volume, p.date, s.industry
        FROM stock_prices p
        JOIN stocks s ON s.symbol = p.symbol
        WHERE p.symbol IN ({in_clause})
          AND p.date >= (SELECT DATE(MAX(date), '-5 days') FROM stock_prices)
        ORDER BY p.symbol, p.date DESC
    """), params).fetchall()

    # 取每支最新兩筆
    price_map: dict = {}
    for r in rows:
        sym = r[0]
        if sym not in price_map:
            price_map[sym] = {"name": r[1], "close": r[2], "volume": r[3], "date": str(r[4]), "industry": r[5], "prev_close": None}
        elif price_map[sym]["prev_close"] is None:
            price_map[sym]["prev_close"] = r[2]

    # 最新籌碼
    chip_rows = db.execute(sa_text(f"""
        SELECT c.symbol, c.foreign_net, c.trust_net, c.dealer_net
        FROM chips c
        INNER JOIN (SELECT symbol, MAX(date) as md FROM chips GROUP BY symbol) lc
          ON c.symbol = lc.symbol AND c.date = lc.md
        WHERE c.symbol IN ({in_clause})
    """), params).fetchall()
    chip_map = {r[0]: {"foreign_net": r[1], "trust_net": r[2], "dealer_net": r[3]} for r in chip_rows}

    result = []
    for sym in symbols:
        p = price_map.get(sym, {})
        c = chip_map.get(sym, {})
        close = p.get("close")
        prev = p.get("prev_close")
        change_pct = round((close - prev) / prev * 100, 2) if close and prev else None
        vol = p.get("volume")
        result.append({
            "symbol": sym,
            "name": p.get("name", sym),
            "industry": p.get("industry"),
            "note": note_map.get(sym),
            "added_at": added_map.get(sym),
            "price": close,
            "change_pct": change_pct,
            "volume": round(vol / 1000) if vol else None,
            "foreign_net": round(c.get("foreign_net", 0) / 1000) if c.get("foreign_net") is not None else None,
            "trust_net": round(c.get("trust_net", 0) / 1000) if c.get("trust_net") is not None else None,
            "dealer_net": round(c.get("dealer_net", 0) / 1000) if c.get("dealer_net") is not None else None,
        })
    return result

@router.post("/")
def add_to_watchlist(body: WatchlistAdd, db: Session = Depends(get_db)):
    existing = db.query(Watchlist).filter_by(symbol=body.symbol).first()
    if existing:
        raise HTTPException(status_code=409, detail="Symbol already in watchlist")
    w = Watchlist(symbol=body.symbol, note=body.note)
    db.add(w)
    db.commit()
    return {"symbol": w.symbol, "added_at": w.added_at}

@router.delete("/{symbol}")
def remove_from_watchlist(symbol: str, db: Session = Depends(get_db)):
    w = db.query(Watchlist).filter_by(symbol=symbol).first()
    if not w:
        raise HTTPException(status_code=404, detail="Symbol not found in watchlist")
    db.delete(w)
    db.commit()
    return {"deleted": symbol}


class BatchDeleteBody(BaseModel):
    symbols: List[str]

@router.post("/batch-delete")
def batch_delete(body: BatchDeleteBody, db: Session = Depends(get_db)):
    count = db.query(Watchlist).filter(Watchlist.symbol.in_(body.symbols)).delete(synchronize_session=False)
    db.commit()
    return {"deleted": count}

@router.delete("/")
def clear_all_watchlist(db: Session = Depends(get_db)):
    count = db.query(Watchlist).delete()
    db.commit()
    return {"deleted": count}
