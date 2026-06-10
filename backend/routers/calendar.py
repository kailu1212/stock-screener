from datetime import date, timedelta
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from backend.database import get_db
from backend.models import CalendarEvent

router = APIRouter(prefix="/calendar", tags=["calendar"])


@router.get("/events")
def get_events(
    start: str = Query(default=None),
    end: str = Query(default=None),
    event_type: str = Query(default="dividend"),
    db: Session = Depends(get_db),
):
    today = date.today()
    start_date = date.fromisoformat(start) if start else today
    end_date = date.fromisoformat(end) if end else today + timedelta(days=30)

    rows = (
        db.query(CalendarEvent)
        .filter(
            CalendarEvent.event_type == event_type,
            CalendarEvent.event_date >= start_date,
            CalendarEvent.event_date <= end_date,
        )
        .order_by(CalendarEvent.event_date, CalendarEvent.symbol)
        .all()
    )
    return [
        {
            "event_date": r.event_date.isoformat(),
            "event_type": r.event_type,
            "symbol": r.symbol,
            "name": r.name,
            "kind": r.kind,
            "cash": r.cash,
            "stock": r.stock,
            "pay_date": r.pay_date.isoformat() if r.pay_date else None,
        }
        for r in rows
    ]


@router.get("/last-synced")
def last_synced(db: Session = Depends(get_db)):
    from backend.models import SyncLog
    log = (
        db.query(SyncLog)
        .filter(SyncLog.sync_type == "calendar", SyncLog.status == "success")
        .order_by(SyncLog.id.desc())
        .first()
    )
    return {"last_synced": log.finished_at.isoformat() if log and log.finished_at else None}
