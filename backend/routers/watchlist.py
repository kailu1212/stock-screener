from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
from backend.database import get_db
from backend.models import Watchlist

router = APIRouter(prefix="/watchlist", tags=["watchlist"])

class WatchlistAdd(BaseModel):
    symbol: str
    note: Optional[str] = None

@router.get("/")
def get_watchlist(db: Session = Depends(get_db)):
    items = db.query(Watchlist).all()
    return [{"symbol": w.symbol, "note": w.note, "added_at": w.added_at} for w in items]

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
