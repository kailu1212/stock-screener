import threading
from datetime import date, datetime
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from backend.database import SessionLocal, engine
from backend.data.sync import (
    sync_stock_list, sync_sector, sync_prices, sync_chips, sync_margin, sync_pe,
    sync_prices_history, sync_fundamentals,
    sync_revenue_monthly, sync_quarterly_financials,
    sync_fundamentals_all, needs_gross_margin_backfill,
    sync_otc_revenue_monthly, needs_otc_revenue_backfill,
)

_scheduler = BackgroundScheduler(timezone="Asia/Taipei")


def _latest_price_date() -> date | None:
    from sqlalchemy import text as sa_text
    with engine.connect() as conn:
        val = conn.execute(sa_text("SELECT MAX(date) FROM stock_prices")).scalar()
    return date.fromisoformat(str(val)[:10]) if val else None


def _is_trading_day(d: date) -> bool:
    return d.weekday() < 5  # 台灣國定假日暫不排除，只排週末


def _missing_days(latest: date) -> int:
    """計算從 latest 到今天之間缺少的交易日數（不含今日）。"""
    today = date.today()
    count = 0
    cur = latest
    while cur < today:
        cur = date.fromordinal(cur.toordinal() + 1)
        if _is_trading_day(cur) and cur < today:
            count += 1
    return count


def _run_catchup():
    """補齊停機期間缺失的歷史資料，接著抓今日最新資料。"""
    db = SessionLocal()
    try:
        sync_stock_list(db)
        sync_sector(db)
        sync_prices_history(db)   # 3 個月歷史，自動覆蓋補齊缺失日期
        sync_prices(db)           # 今日全市場股價
        sync_pe(db)               # 今日 PE / 殖利率 / PB
        # chips (T86) 只在 15:30 後才有資料，由 daily scheduler 負責
    finally:
        db.close()


def check_and_catchup():
    """啟動時呼叫：若資料落後 > 1 個交易日，在背景補齊。"""
    today = date.today()
    if not _is_trading_day(today):
        return
    latest = _latest_price_date()
    if latest is None or _missing_days(latest) >= 1:
        threading.Thread(target=_run_catchup, daemon=True).start()

def _run_daily():
    """每個交易日收盤後：股價 → 三大法人 → PE/殖利率/PB → 月營收YoY → 季報"""
    db = SessionLocal()
    try:
        sync_stock_list(db)
        sync_sector(db)
        sync_prices(db)
        sync_chips(db)
        sync_margin(db)
        sync_pe(db)
        sync_revenue_monthly(db)
        sync_quarterly_financials(db)
    finally:
        db.close()

def _run_fundamentals():
    db = SessionLocal()
    try:
        sync_fundamentals(db)
    finally:
        db.close()


def _run_gross_margin_backfill():
    """每小時自動補毛利率：有剩餘次數就抓，補完後自動停止。"""
    db = SessionLocal()
    try:
        if not needs_gross_margin_backfill(db):
            try:
                _scheduler.remove_job("gross_margin_backfill")
            except Exception:
                pass
            return
        sync_fundamentals_all(db)
    finally:
        db.close()


def _run_otc_revenue_backfill():
    """每小時補上櫃月營收 YoY，補完自動停止。"""
    db = SessionLocal()
    try:
        if not needs_otc_revenue_backfill(db):
            try:
                _scheduler.remove_job("otc_revenue_backfill")
            except Exception:
                pass
            return
        sync_otc_revenue_monthly(db)
    finally:
        db.close()


def _ensure_gross_margin_job():
    """每季財報後確保補齊 job 存在（若已補完會被移除，這裡重新加回來）。"""
    db = SessionLocal()
    try:
        if needs_gross_margin_backfill(db):
            try:
                _scheduler.get_job("gross_margin_backfill")
            except Exception:
                pass
            else:
                return  # 已存在
            _scheduler.add_job(
                _run_gross_margin_backfill,
                CronTrigger(minute=0),
                id="gross_margin_backfill",
                max_instances=1,
                misfire_grace_time=600,
            )
    finally:
        db.close()


def start_scheduler():
    # 每個交易日 16:00（TWSE T86 三大法人約 15:30 發布，留緩衝）
    _scheduler.add_job(
        _run_daily,
        CronTrigger(hour=16, minute=0, day_of_week="mon-fri"),
        id="daily",
        misfire_grace_time=3600,  # 錯過1小時內仍補跑
        coalesce=True,
    )
    # 每月 10 日 08:00 抓月營收 YoY
    _scheduler.add_job(_run_fundamentals, CronTrigger(day=10, hour=8, minute=0), id="revenue")
    # 季報（1/3/5/8 月 15 日）抓毛利率、EPS
    _scheduler.add_job(
        _run_fundamentals,
        CronTrigger(month="1,3,5,8", day=15, hour=8, minute=0),
        id="financials",
    )
    # 季報後重新觸發全市場毛利率補齊（1/3/5/8 月 16 日起每小時跑，補完自動停）
    _scheduler.add_job(
        _ensure_gross_margin_job,
        CronTrigger(month="1,3,5,8", day=16, hour=8, minute=0),
        id="gross_margin_quarterly_trigger",
        misfire_grace_time=86400,
    )
    db = SessionLocal()
    try:
        # 毛利率補齊：每小時整點，補完後自動移除
        if needs_gross_margin_backfill(db):
            _scheduler.add_job(
                _run_gross_margin_backfill,
                CronTrigger(minute=0),
                id="gross_margin_backfill",
                max_instances=1,
                misfire_grace_time=600,
            )
        # 上櫃月營收補齊：每小時 :30，與毛利率錯開，補完後自動移除
        if needs_otc_revenue_backfill(db):
            _scheduler.add_job(
                _run_otc_revenue_backfill,
                CronTrigger(minute=30),
                id="otc_revenue_backfill",
                max_instances=1,
                misfire_grace_time=600,
            )
    finally:
        db.close()
    _scheduler.start()

def stop_scheduler():
    if _scheduler.running:
        _scheduler.shutdown(wait=False)  # 不等長時間背景 job，避免卡住 uvicorn reload
