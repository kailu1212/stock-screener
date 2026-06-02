from fastapi import APIRouter, Depends, BackgroundTasks
from sqlalchemy.orm import Session
from backend.database import get_db, SessionLocal
from backend.models import SyncLog
from backend.data.sync import sync_prices, sync_chips

router = APIRouter(prefix="/sync", tags=["sync"])

@router.get("/status")
def sync_status(db: Session = Depends(get_db)):
    logs = db.query(SyncLog).order_by(SyncLog.id.desc()).limit(10).all()
    return [
        {
            "sync_type": l.sync_type,
            "status": l.status,
            "records": l.records,
            "finished_at": l.finished_at,
        }
        for l in logs
    ]

@router.post("/trigger")
def trigger_sync(background_tasks: BackgroundTasks):
    def run_all():
        db = SessionLocal()
        try:
            sync_prices(db)
            sync_chips(db)
        finally:
            db.close()
    background_tasks.add_task(run_all)
    return {"message": "Sync triggered in background"}
