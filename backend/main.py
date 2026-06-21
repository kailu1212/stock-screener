import os
from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from backend.database import init_db, get_db
from backend.routers import stocks, screener, watchlist, chips as chips_router
from backend.routers import sync as sync_router
from backend.routers import calendar as calendar_router
from backend.routers import global_market as global_market_router
from backend.routers import analyst_ratings as analyst_ratings_router
from backend.routers import market as market_router
from backend.scheduler import start_scheduler, stop_scheduler, check_and_catchup

app = FastAPI(title="台股選股工具 API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(stocks.router)
app.include_router(screener.router)
app.include_router(watchlist.router)
app.include_router(sync_router.router)
app.include_router(chips_router.router)
app.include_router(calendar_router.router)
app.include_router(global_market_router.router)
app.include_router(analyst_ratings_router.router)
app.include_router(market_router.router)

def _migrate_watchlist_owner():
    from backend.database import engine
    from sqlalchemy import text
    with engine.connect() as conn:
        cols = [r[1] for r in conn.execute(text("PRAGMA table_info(watchlist)")).fetchall()]
        if 'owner' not in cols:
            conn.execute(text("""
                CREATE TABLE watchlist_new (
                    id INTEGER PRIMARY KEY,
                    symbol VARCHAR(10) NOT NULL,
                    owner TEXT NOT NULL DEFAULT '預設',
                    note TEXT,
                    added_at DATETIME NOT NULL,
                    UNIQUE(symbol, owner)
                )
            """))
            conn.execute(text("""
                INSERT INTO watchlist_new (id, symbol, owner, note, added_at)
                SELECT id, symbol, '預設', note, added_at FROM watchlist
            """))
            conn.execute(text("DROP TABLE watchlist"))
            conn.execute(text("ALTER TABLE watchlist_new RENAME TO watchlist"))
            conn.commit()

def _migrate_calendar_kind():
    from backend.database import engine
    from sqlalchemy import text, inspect
    with engine.connect() as conn:
        cols = [c['name'] for c in inspect(engine).get_columns('calendar_events')] if 'calendar_events' in inspect(engine).get_table_names() else []
        if cols and 'kind' not in cols:
            conn.execute(text("ALTER TABLE calendar_events ADD COLUMN kind VARCHAR(10)"))
            conn.commit()

@app.on_event("startup")
def startup_event():
    init_db()
    _migrate_watchlist_owner()
    _migrate_calendar_kind()
    if os.getenv("TESTING") != "1":
        start_scheduler()
        check_and_catchup()

@app.on_event("shutdown")
def shutdown_event():
    if os.getenv("TESTING") != "1":
        stop_scheduler()

@app.get("/health")
def health(db=Depends(get_db)):
    from sqlalchemy import text
    count = db.execute(text("SELECT COUNT(*) FROM stocks")).scalar()
    return {"status": "ok", "stocks": count}
