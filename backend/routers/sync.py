import threading
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from backend.database import get_db, SessionLocal
from backend.models import SyncLog
from backend.data.sync import (
    sync_stock_list, sync_prices, sync_chips, sync_margin, sync_pe,
    sync_prices_history, sync_sector, sync_fundamentals, sync_chips_history,
    sync_revenue_monthly, sync_quarterly_financials, sync_fundamentals_all,
    sync_company_info, sync_otc_prices_history, sync_chips_history_all,
    needs_chips_history_backfill,
)

router = APIRouter(prefix="/sync", tags=["sync"])


def _bg(fn, *args):
    """daemon thread — uvicorn reload 時不阻擋。"""
    def run():
        db = SessionLocal()
        try:
            fn(db, *args)
        finally:
            db.close()
    threading.Thread(target=run, daemon=True).start()


@router.get("/status")
def sync_status(sync_type: str | None = None, limit: int = 50, db: Session = Depends(get_db)):
    q = db.query(SyncLog).order_by(SyncLog.id.desc())
    if sync_type:
        q = q.filter(SyncLog.sync_type == sync_type)
    logs = q.limit(limit).all()
    return [
        {
            "sync_type": l.sync_type,
            "status": l.status,
            "records": l.records,
            "finished_at": l.finished_at,
        }
        for l in logs
    ]


@router.post("/prices")
def trigger_prices_sync():
    _bg(sync_prices)
    return {"message": "Price sync triggered"}


@router.post("/trigger")
def trigger_sync():
    def run_all(db):
        sync_stock_list(db)
        sync_sector(db)
        sync_prices(db)
        sync_chips(db)
        sync_margin(db)
        sync_pe(db)
    _bg(run_all)
    return {"message": "Sync triggered in background"}


@router.post("/history")
def trigger_history_sync():
    """拉全市場 1090 支股票 3 個月歷史股價，供計算 MA/KD/RSI。約需 18 分鐘。"""
    _bg(sync_prices_history)
    return {"message": "Full market history sync triggered in background (~18 min)"}


@router.post("/fundamentals")
def trigger_fundamentals_sync():
    """用 FinMind 抓主要 63 支股票的毛利率、EPS、YoY 營收。約需 1-2 分鐘。"""
    _bg(sync_fundamentals)
    return {"message": "Fundamentals sync triggered in background"}


@router.post("/chips")
def trigger_chips_sync():
    """同步今日三大法人買賣超（TWSE T86，約 15:30 TST 後才有資料）。"""
    def run_chips(db):
        sync_prices(db)   # 確保當日股價存在，避免 sector-flow INNER JOIN 失效
        sync_chips(db)
        sync_margin(db)
    _bg(run_chips)
    return {"message": "Chips sync triggered in background"}


@router.post("/chips-history")
def trigger_chips_history_sync():
    """用 FinMind 補齊主要 63 支股票近 3 個月歷史三大法人資料。約需 1 分鐘。"""
    _bg(sync_chips_history)
    return {"message": "Chips history sync triggered in background"}


@router.post("/fundamentals-all")
def trigger_fundamentals_all_sync():
    """FinMind 補齊全市場毛利率（1090 支，約需 2 小時，受 600次/小時限制）。"""
    _bg(sync_fundamentals_all)
    return {"message": "Full market gross margin sync triggered (est. 2 hours)"}


@router.post("/financials-all")
def trigger_financials_all():
    """TWSE 一次 call 同步全市場月營收 YoY + 季報 EPS/營業利益率（1078 支）。"""
    def run_all(db):
        sync_revenue_monthly(db)
        sync_quarterly_financials(db)
    _bg(run_all)
    return {"message": "Full market financials sync triggered"}


@router.post("/otc-history")
def trigger_otc_history_sync():
    """用 FinMind 補齊上櫃股票歷史 K 線（TWSE STOCK_DAY API 不含上櫃）。"""
    _bg(sync_otc_prices_history)
    return {"message": "OTC history sync triggered in background"}


@router.post("/company-info")
def trigger_company_info():
    """同步上市公司基本資料（董事長、上市日期、網址）。"""
    _bg(sync_company_info)
    return {"message": "Company info sync triggered"}


@router.post("/chips-history-all")
def trigger_chips_history_all():
    """補齊全市場所有股票近 20 個交易日籌碼資料（約 1900 次 API call，預估 3-4 小時）。"""
    _bg(sync_chips_history_all)
    return {"message": "Full market chips history sync triggered (est. 3-4 hours)"}


@router.get("/watchdog")
def watchdog_status(db: Session = Depends(get_db)):
    """查看最近幾次看門狗驗證結果。"""
    from backend.scheduler import _check_today_data, _DAILY_THRESHOLDS
    counts = _check_today_data()
    checks = {
        k: {"count": counts.get(k, 0), "threshold": v, "ok": counts.get(k, 0) >= v}
        for k, v in _DAILY_THRESHOLDS.items()
    }
    logs = db.query(SyncLog).filter(
        SyncLog.sync_type == "watchdog"
    ).order_by(SyncLog.id.desc()).limit(10).all()
    return {
        "today": checks,
        "all_ok": all(c["ok"] for c in checks.values()),
        "logs": [{"status": l.status, "records": l.records, "error_msg": l.error_msg, "finished_at": l.finished_at} for l in logs],
    }


@router.get("/chips-history-all/status")
def chips_history_all_status(db: Session = Depends(get_db)):
    """查詢全市場籌碼補齊進度。"""
    logs = db.query(SyncLog).filter(
        SyncLog.sync_type == "chips_history_all"
    ).order_by(SyncLog.id.desc()).limit(5).all()
    needs_backfill = needs_chips_history_backfill(db)
    return {
        "needs_backfill": needs_backfill,
        "logs": [{"status": l.status, "records": l.records, "finished_at": l.finished_at} for l in logs],
    }
