from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from backend.database import SessionLocal
from backend.data.sync import sync_prices, sync_chips, sync_fundamentals

_scheduler = BackgroundScheduler(timezone="Asia/Taipei")

def _run_prices():
    db = SessionLocal()
    try:
        sync_prices(db)
    finally:
        db.close()

def _run_chips():
    db = SessionLocal()
    try:
        sync_chips(db)
    finally:
        db.close()

def _run_fundamentals():
    db = SessionLocal()
    try:
        sync_fundamentals(db)
    finally:
        db.close()

def start_scheduler():
    _scheduler.add_job(_run_prices, CronTrigger(hour=16, minute=0), id="prices")
    _scheduler.add_job(_run_chips, CronTrigger(hour=18, minute=0), id="chips")
    _scheduler.add_job(_run_fundamentals, CronTrigger(day=10, hour=8, minute=0), id="revenue")
    _scheduler.add_job(
        _run_fundamentals,
        CronTrigger(month="1,3,5,8", day=15, hour=8, minute=0),
        id="financials",
    )
    _scheduler.start()

def stop_scheduler():
    if _scheduler.running:
        _scheduler.shutdown()
