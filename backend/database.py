# backend/database.py
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
import os

# 預設用絕對路徑避免 cwd 漂移生出鬼 DB；正式環境靠 docker-compose 注入
# DATABASE_URL=sqlite:////data/stock_screener.db
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:////tmp/stock_screener_dev.db")

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False, "timeout": 30},
    pool_pre_ping=True,
)

# WAL mode：讀寫可同時進行，避免 sync 背景寫入鎖死篩選器
from sqlalchemy import event
@event.listens_for(engine, "connect")
def set_wal_mode(dbapi_conn, _):
    dbapi_conn.execute("PRAGMA journal_mode=WAL")
    dbapi_conn.execute("PRAGMA busy_timeout=30000")
    dbapi_conn.execute("PRAGMA synchronous=NORMAL")
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

class Base(DeclarativeBase):
    pass

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def init_db():
    from backend.models import (
        Stock, StockPrice, Fundamental, Chip, Watchlist, SyncLog,
        AnalystRating, StockSupplyChain, StockTag,
    )
    Base.metadata.create_all(bind=engine)
