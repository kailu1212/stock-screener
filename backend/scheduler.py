import threading
from datetime import date, datetime
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from backend.database import SessionLocal, engine
from backend.routers.global_market import refresh_fx, capture_snapshot
from backend.data.sync import (
    sync_stock_list, sync_sector, sync_prices, sync_chips, sync_margin, sync_pe,
    sync_prices_history, sync_fundamentals,
    sync_revenue_monthly, sync_quarterly_financials,
    sync_fundamentals_all, needs_gross_margin_backfill,
    sync_otc_revenue_monthly, needs_otc_revenue_backfill,
    sync_calendar,
    sync_analyst_ratings,
    sync_analyst_ratings_history,
    sync_otc_margin_history,
)

_scheduler = BackgroundScheduler(timezone="Asia/Taipei")


def _run_supply_chain_batch():
    """季度批次：呼叫 NVIDIA NIM 預生成全市場供應鏈分析。"""
    import subprocess, sys
    subprocess.run(
        [sys.executable, "scripts/build_supply_chain_data.py"],
        cwd="/app",
    )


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


def _calendar_needs_sync() -> bool:
    """距上次 calendar 同步超過 1 天就補跑。"""
    from sqlalchemy import text as sa_text
    with engine.connect() as conn:
        val = conn.execute(sa_text(
            "SELECT MAX(finished_at) FROM sync_logs WHERE sync_type='calendar' AND status='success'"
        )).scalar()
    if not val:
        return True
    last = datetime.fromisoformat(str(val)[:19])
    return (datetime.utcnow() - last).total_seconds() > 86400


def check_and_catchup():
    """啟動時呼叫：若資料落後 > 1 個交易日，在背景補齊。"""
    today = date.today()
    if not _is_trading_day(today):
        return
    latest = _latest_price_date()
    if latest is None or _missing_days(latest) >= 1:
        threading.Thread(target=_run_catchup, daemon=True).start()
    if _calendar_needs_sync():
        threading.Thread(target=_run_sync_calendar, daemon=True).start()
    if _analyst_ratings_needs_backfill():
        threading.Thread(target=_run_analyst_ratings_history, daemon=True).start()

def _run_daily():
    """每個交易日收盤後：股價 → 三大法人 → PE/殖利率/PB → 月營收YoY → 季報"""
    db = SessionLocal()
    try:
        sync_stock_list(db)
        sync_sector(db)
        sync_prices(db)
        sync_chips(db)      # 三大法人 14:00–14:30 發布，16:00 抓穩
        sync_pe(db)
        sync_revenue_monthly(db)
        sync_quarterly_financials(db)
    finally:
        db.close()


def _run_margin():
    """每個交易日 21:30：融資融券（上市+上櫃）18:00–21:00 才發布，不可早於 21:00 抓。"""
    db = SessionLocal()
    try:
        sync_margin(db)
    finally:
        db.close()

def _run_fundamentals():
    db = SessionLocal()
    try:
        sync_fundamentals(db)
    finally:
        db.close()


def _run_sync_calendar():
    db = SessionLocal()
    try:
        sync_calendar(db)
    finally:
        db.close()


def _run_analyst_ratings():
    db = SessionLocal()
    try:
        sync_analyst_ratings(db)
    finally:
        db.close()


def _run_analyst_ratings_history():
    """啟動時一次性 90 天回填，完成後 scheduler 切回每日 GET 同步。"""
    db = SessionLocal()
    try:
        sync_analyst_ratings_history(db, days=90)
    finally:
        db.close()


def _analyst_ratings_needs_backfill() -> bool:
    """Return True if the history backfill has never succeeded.

    Runs once on first boot (or after DB wipe). Subsequent restarts skip it
    because sync_logs will have a 'analyst_ratings_history' success entry.
    """
    from sqlalchemy import text as sa_text
    with engine.connect() as conn:
        n = conn.execute(sa_text("SELECT COUNT(*) FROM analyst_ratings")).scalar() or 0
        if n == 0:
            return True
        done = conn.execute(sa_text(
            "SELECT COUNT(*) FROM sync_logs "
            "WHERE sync_type='analyst_ratings_history' AND status='success'"
        )).scalar() or 0
    return done == 0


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


_DAILY_THRESHOLDS = {
    "stock_prices": 1500,
    "chips": 1500,
}

def _check_today_data() -> dict:
    """回傳今日各表的資料筆數。"""
    from sqlalchemy import text as sa_text
    today = str(date.today())
    result = {}
    with engine.connect() as conn:
        result["stock_prices"] = conn.execute(
            sa_text("SELECT COUNT(*) FROM stock_prices WHERE date=:d"), {"d": today}
        ).scalar() or 0
        result["chips"] = conn.execute(
            sa_text("SELECT COUNT(*) FROM chips WHERE date=:d"), {"d": today}
        ).scalar() or 0
        result["pe"] = conn.execute(
            sa_text("SELECT COUNT(*) FROM sync_logs WHERE sync_type='pe' AND status='success' AND finished_at>=:d"),
            {"d": today},
        ).scalar() or 0
        # margin 排在 21:30，看門狗（16:30/17:00）不檢查此項

    return result


def _run_watchdog():
    """16:30 / 17:00 看門狗：驗證今日資料完整性，不足則自動補跑 daily sync。"""
    if not _is_trading_day(date.today()):
        return
    from sqlalchemy import text as sa_text
    from datetime import datetime as dt

    counts = _check_today_data()
    missing = [k for k, threshold in _DAILY_THRESHOLDS.items() if counts.get(k, 0) < threshold]
    ok = len(missing) == 0

    # 寫入 watchdog log
    db = SessionLocal()
    try:
        started = dt.utcnow()
        detail = " | ".join(f"{k}={counts.get(k,0)}" for k in ["stock_prices", "chips", "pe"])
        from backend.models import SyncLog
        log = SyncLog(
            sync_type="watchdog",
            status="ok" if ok else "triggered",
            records=counts.get("stock_prices", 0),
            error_msg=None if ok else f"不足欄位: {missing} | {detail}",
            started_at=started,
            finished_at=dt.utcnow(),
        )
        db.add(log)
        db.commit()
    finally:
        db.close()

    if not ok:
        _run_daily()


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
    # 16:30 看門狗：驗證今日資料，不足自動補跑
    _scheduler.add_job(
        _run_watchdog,
        CronTrigger(hour=16, minute=30, day_of_week="mon-fri"),
        id="watchdog_1630",
        misfire_grace_time=1800,
        coalesce=True,
    )
    # 17:00 第二次驗證（確保 16:30 補跑有成功）
    _scheduler.add_job(
        _run_watchdog,
        CronTrigger(hour=17, minute=0, day_of_week="mon-fri"),
        id="watchdog_1700",
        misfire_grace_time=1800,
        coalesce=True,
    )
    # 每週一 08:00 更新除權息行事歷（啟動時若超過 1 天未更新也會自動補跑）
    _scheduler.add_job(
        _run_sync_calendar,
        CronTrigger(day_of_week="mon", hour=8, minute=0),
        id="calendar_weekly",
        misfire_grace_time=86400,
        coalesce=True,
    )
    # 每月 10 日 08:00 抓月營收 YoY
    _scheduler.add_job(_run_fundamentals, CronTrigger(day=10, hour=8, minute=0), id="revenue")
    # 季報毛利率補齊排程（申報截止日隔天觸發，補完後 gross_margin_backfill 自動停止）
    # Q4 年報（前年 1/1~12/31，截止 3/31）→ 4/1
    _scheduler.add_job(_run_fundamentals,     CronTrigger(month=4,  day=1,  hour=8, minute=0), id="financials_q4")
    _scheduler.add_job(_ensure_gross_margin_job, CronTrigger(month=4,  day=2,  hour=8, minute=0), id="gross_margin_q4", misfire_grace_time=86400)
    # Q1（1/1~3/31，截止 5/15）→ 5/16
    _scheduler.add_job(_run_fundamentals,     CronTrigger(month=5,  day=16, hour=8, minute=0), id="financials_q1")
    _scheduler.add_job(_ensure_gross_margin_job, CronTrigger(month=5,  day=17, hour=8, minute=0), id="gross_margin_q1", misfire_grace_time=86400)
    # Q2 半年報（1/1~6/30，截止 8/14）→ 8/15
    _scheduler.add_job(_run_fundamentals,     CronTrigger(month=8,  day=15, hour=8, minute=0), id="financials_q2")
    _scheduler.add_job(_ensure_gross_margin_job, CronTrigger(month=8,  day=16, hour=8, minute=0), id="gross_margin_q2", misfire_grace_time=86400)
    # Q3（1/1~9/30，截止 11/14）→ 11/15
    _scheduler.add_job(_run_fundamentals,     CronTrigger(month=11, day=15, hour=8, minute=0), id="financials_q3")
    _scheduler.add_job(_ensure_gross_margin_job, CronTrigger(month=11, day=16, hour=8, minute=0), id="gross_margin_q3", misfire_grace_time=86400)
    # 每日 08:00 更新 USD/TWD 匯率 cache
    _scheduler.add_job(
        refresh_fx,
        CronTrigger(hour=8, minute=0),
        id="fx_refresh",
        misfire_grace_time=3600,
        coalesce=True,
    )
    # 每個交易日 21:30：融資融券（上市+上櫃 18:00–21:00 才發布，21:30 確保資料齊全）
    _scheduler.add_job(
        _run_margin,
        CronTrigger(hour=21, minute=30, day_of_week="mon-fri"),
        id="margin",
        misfire_grace_time=1800,
        coalesce=True,
    )
    # 每個交易日 21:30 抓美股收盤快照（美股即將開盤前最後一筆收盤價）
    _scheduler.add_job(
        capture_snapshot,
        CronTrigger(hour=21, minute=30, day_of_week="mon-fri"),
        id="global_snapshot_capture",
        misfire_grace_time=1800,
        coalesce=True,
    )
    # 鉅亨網 QFII 評等：每日 18:00 台北時間（BackgroundScheduler 已 timezone="Asia/Taipei"），含週末
    _scheduler.add_job(
        _run_analyst_ratings,
        CronTrigger(hour=18, minute=0),
        id="analyst_ratings",
        misfire_grace_time=3600,
        coalesce=True,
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

    # 供應鏈 AI 批次：季度預生成（對齊台股財報揭露時程）
    for _month, _day in [(4, 1), (5, 16), (8, 15), (11, 15)]:
        _scheduler.add_job(
            _run_supply_chain_batch,
            CronTrigger(month=_month, day=_day, hour=2, minute=0),
            id=f"supply_chain_{_month:02d}{_day:02d}",
            misfire_grace_time=86400,
            coalesce=True,
        )

    _scheduler.start()

def stop_scheduler():
    if _scheduler.running:
        _scheduler.shutdown(wait=False)  # 不等長時間背景 job，避免卡住 uvicorn reload
