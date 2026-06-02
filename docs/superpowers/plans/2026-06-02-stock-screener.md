# 台股選股工具 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 建立台股三大面向（基本面/技術面/籌碼面）選股工具，含 FastAPI 後端 + React 前端，支援全市場掃描與觀察清單。

**Architecture:** FastAPI 後端負責資料抓取（FinMind + yfinance）、指標計算、三步驟濾網邏輯與排程；SQLite 本機儲存；React + TypeScript 前端提供互動式 UI，包含掃描頁、觀察清單頁、個股詳情頁（TradingView K 線）。

**Tech Stack:** Python 3.11+, FastAPI, SQLAlchemy 2.x, APScheduler, pandas-ta, yfinance, finmind, React 18, TypeScript, Vite, Tailwind CSS, TradingView Lightweight Charts, axios, @tanstack/react-table

---

## 檔案結構

```
stock-screener/
├── backend/
│   ├── main.py
│   ├── scheduler.py
│   ├── database.py
│   ├── models.py
│   ├── data/
│   │   ├── __init__.py
│   │   ├── fetcher_yfinance.py
│   │   ├── fetcher_finmind.py
│   │   └── sync.py
│   ├── indicators/
│   │   ├── __init__.py
│   │   ├── technical.py
│   │   ├── fundamental.py
│   │   └── chips.py
│   ├── screener/
│   │   ├── __init__.py
│   │   └── pipeline.py
│   ├── routers/
│   │   ├── __init__.py
│   │   ├── stocks.py
│   │   ├── screener.py
│   │   ├── watchlist.py
│   │   └── sync.py
│   ├── requirements.txt
│   └── tests/
│       ├── conftest.py
│       ├── test_fetcher_yfinance.py
│       ├── test_fetcher_finmind.py
│       ├── test_technical.py
│       ├── test_fundamental.py
│       ├── test_chips.py
│       ├── test_pipeline.py
│       └── test_routers.py
└── frontend/
    ├── src/
    │   ├── App.tsx
    │   ├── main.tsx
    │   ├── index.css
    │   ├── types/
    │   │   └── stock.ts
    │   ├── api/
    │   │   └── client.ts
    │   ├── components/
    │   │   ├── Sidebar.tsx
    │   │   ├── FilterPanel.tsx
    │   │   ├── StepIndicator.tsx
    │   │   ├── StockTable.tsx
    │   │   ├── ChartPanel.tsx
    │   │   └── MetricCards.tsx
    │   └── pages/
    │       ├── Scanner.tsx
    │       ├── Watchlist.tsx
    │       └── StockDetail.tsx
    ├── index.html
    ├── vite.config.ts
    ├── tailwind.config.js
    └── package.json
```

---

## Task 1: 專案初始化 & 後端基礎

**Files:**
- Create: `backend/requirements.txt`
- Create: `backend/database.py`
- Create: `backend/models.py`
- Create: `backend/tests/conftest.py`

- [ ] **Step 1: 建立後端目錄結構**

```bash
cd /Users/lyon/Documents/vscode/stock-screener
mkdir -p backend/{data,indicators,screener,routers,tests}
touch backend/{data,indicators,screener,routers,tests}/__init__.py
touch backend/tests/conftest.py
```

- [ ] **Step 2: 建立 requirements.txt**

```
# backend/requirements.txt
fastapi==0.111.0
uvicorn[standard]==0.29.0
sqlalchemy==2.0.30
apscheduler==3.10.4
pandas==2.2.2
pandas-ta==0.3.14b
yfinance==0.2.38
finmind==1.7.1
httpx==0.27.0
pytest==8.2.0
pytest-asyncio==0.23.6
pydantic==2.7.1
python-dotenv==1.0.1
```

- [ ] **Step 3: 安裝依賴**

```bash
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Expected: 所有套件安裝成功，無 error。

- [ ] **Step 4: 建立 database.py**

```python
# backend/database.py
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./stock_screener.db")

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
)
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
    from backend.models import Stock, StockPrice, Fundamental, Chip, Watchlist, SyncLog
    Base.metadata.create_all(bind=engine)
```

- [ ] **Step 5: 建立 models.py**

```python
# backend/models.py
from datetime import datetime, date
from typing import Optional
from sqlalchemy import String, Float, Integer, Date, DateTime, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from backend.database import Base

class Stock(Base):
    __tablename__ = "stocks"
    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(10), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    market: Mapped[Optional[str]] = mapped_column(String(10))
    industry: Mapped[Optional[str]] = mapped_column(String(50))
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

class StockPrice(Base):
    __tablename__ = "stock_prices"
    __table_args__ = (UniqueConstraint("symbol", "date"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(10), nullable=False)
    date: Mapped[date] = mapped_column(Date, nullable=False)
    open: Mapped[Optional[float]] = mapped_column(Float)
    high: Mapped[Optional[float]] = mapped_column(Float)
    low: Mapped[Optional[float]] = mapped_column(Float)
    close: Mapped[Optional[float]] = mapped_column(Float)
    volume: Mapped[Optional[int]] = mapped_column(Integer)

class Fundamental(Base):
    __tablename__ = "fundamentals"
    __table_args__ = (UniqueConstraint("symbol", "period"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(10), nullable=False)
    period: Mapped[str] = mapped_column(String(10), nullable=False)
    revenue: Mapped[Optional[float]] = mapped_column(Float)
    revenue_yoy: Mapped[Optional[float]] = mapped_column(Float)
    gross_margin: Mapped[Optional[float]] = mapped_column(Float)
    operating_margin: Mapped[Optional[float]] = mapped_column(Float)
    net_margin: Mapped[Optional[float]] = mapped_column(Float)
    eps: Mapped[Optional[float]] = mapped_column(Float)
    eps_forecast: Mapped[Optional[float]] = mapped_column(Float)

class Chip(Base):
    __tablename__ = "chips"
    __table_args__ = (UniqueConstraint("symbol", "date"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(10), nullable=False)
    date: Mapped[date] = mapped_column(Date, nullable=False)
    foreign_net: Mapped[Optional[int]] = mapped_column(Integer)
    trust_net: Mapped[Optional[int]] = mapped_column(Integer)
    dealer_net: Mapped[Optional[int]] = mapped_column(Integer)
    margin_balance: Mapped[Optional[int]] = mapped_column(Integer)
    short_balance: Mapped[Optional[int]] = mapped_column(Integer)
    margin_ratio: Mapped[Optional[float]] = mapped_column(Float)
    top1000_ratio: Mapped[Optional[float]] = mapped_column(Float)

class Watchlist(Base):
    __tablename__ = "watchlist"
    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(10), unique=True, nullable=False)
    note: Mapped[Optional[str]] = mapped_column(Text)
    added_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class SyncLog(Base):
    __tablename__ = "sync_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    sync_type: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    records: Mapped[Optional[int]] = mapped_column(Integer)
    error_msg: Mapped[Optional[str]] = mapped_column(Text)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
```

- [ ] **Step 6: 建立 conftest.py**

```python
# backend/tests/conftest.py
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from backend.database import Base, get_db
from backend.main import app
from fastapi.testclient import TestClient

TEST_DATABASE_URL = "sqlite:///./test_stock_screener.db"

@pytest.fixture(scope="session")
def test_engine():
    engine = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)

@pytest.fixture
def db_session(test_engine):
    Session = sessionmaker(bind=test_engine)
    session = Session()
    yield session
    session.rollback()
    session.close()

@pytest.fixture
def client(db_session):
    def override_get_db():
        yield db_session
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
```

- [ ] **Step 7: 寫測試確認 models 可以建立**

```python
# backend/tests/test_models.py
from backend.models import Stock, StockPrice, Fundamental, Chip, Watchlist, SyncLog
from datetime import date, datetime

def test_stock_model(db_session):
    stock = Stock(symbol="2330", name="台積電", market="TWSE", industry="半導體")
    db_session.add(stock)
    db_session.flush()
    assert db_session.query(Stock).filter_by(symbol="2330").first() is not None

def test_stock_price_model(db_session):
    price = StockPrice(symbol="2330", date=date(2026, 6, 1), open=940.0, high=960.0, low=935.0, close=950.0, volume=25000000)
    db_session.add(price)
    db_session.flush()
    result = db_session.query(StockPrice).filter_by(symbol="2330").first()
    assert result.close == 950.0

def test_sync_log_model(db_session):
    log = SyncLog(sync_type="prices", status="success", records=100, started_at=datetime.utcnow(), finished_at=datetime.utcnow())
    db_session.add(log)
    db_session.flush()
    assert db_session.query(SyncLog).filter_by(sync_type="prices").first() is not None
```

- [ ] **Step 8: 執行測試確認通過**

```bash
cd backend
pytest tests/test_models.py -v
```

Expected:
```
test_models.py::test_stock_model PASSED
test_models.py::test_stock_price_model PASSED
test_models.py::test_sync_log_model PASSED
3 passed
```

- [ ] **Step 9: Commit**

```bash
cd /Users/lyon/Documents/vscode/stock-screener
git add backend/
git commit -m "feat: backend scaffold, db models, and conftest"
```

---

## Task 2: yfinance 資料抓取器

**Files:**
- Create: `backend/data/fetcher_yfinance.py`
- Create: `backend/tests/test_fetcher_yfinance.py`

- [ ] **Step 1: 寫失敗測試**

```python
# backend/tests/test_fetcher_yfinance.py
import pytest
from unittest.mock import patch, MagicMock
import pandas as pd
from datetime import date
from backend.data.fetcher_yfinance import fetch_prices, fetch_stock_list

def make_mock_history():
    idx = pd.to_datetime(["2026-06-02"])
    df = pd.DataFrame({
        "Open": [940.0], "High": [960.0], "Low": [935.0],
        "Close": [950.0], "Volume": [25000000]
    }, index=idx)
    df.index.name = "Date"
    return df

def test_fetch_prices_returns_records():
    with patch("yfinance.Ticker") as mock_ticker:
        mock_instance = MagicMock()
        mock_instance.history.return_value = make_mock_history()
        mock_ticker.return_value = mock_instance

        result = fetch_prices("2330", start=date(2026, 6, 1), end=date(2026, 6, 3))

    assert len(result) == 1
    assert result[0]["symbol"] == "2330"
    assert result[0]["close"] == 950.0
    assert result[0]["volume"] == 25000000

def test_fetch_prices_empty_returns_empty_list():
    with patch("yfinance.Ticker") as mock_ticker:
        mock_instance = MagicMock()
        mock_instance.history.return_value = pd.DataFrame()
        mock_ticker.return_value = mock_instance

        result = fetch_prices("9999", start=date(2026, 6, 1), end=date(2026, 6, 3))

    assert result == []
```

- [ ] **Step 2: 執行測試確認失敗**

```bash
pytest tests/test_fetcher_yfinance.py -v
```

Expected: `ImportError: cannot import name 'fetch_prices'`

- [ ] **Step 3: 實作 fetcher_yfinance.py**

```python
# backend/data/fetcher_yfinance.py
import yfinance as yf
import pandas as pd
from datetime import date
from typing import Optional

def fetch_prices(symbol: str, start: date, end: date) -> list[dict]:
    """抓取單一股票 OHLCV，回傳 list of dict。symbol 為台股代號如 '2330'。"""
    ticker = yf.Ticker(f"{symbol}.TW")
    df = ticker.history(start=start.isoformat(), end=end.isoformat())
    if df.empty:
        return []
    df.index = pd.to_datetime(df.index).date
    return [
        {
            "symbol": symbol,
            "date": d,
            "open": row.get("Open"),
            "high": row.get("High"),
            "low": row.get("Low"),
            "close": row.get("Close"),
            "volume": int(row.get("Volume", 0)),
        }
        for d, row in df.iterrows()
    ]

def fetch_stock_list() -> list[dict]:
    """從 FinMind 或靜態清單取得所有上市上櫃股票代號與名稱。"""
    try:
        from finmind.data import DataLoader
        dl = DataLoader()
        df = dl.taiwan_stock_info()
        return [
            {"symbol": row["stock_id"], "name": row["stock_name"], "market": "TWSE"}
            for _, row in df.iterrows()
            if str(row["stock_id"]).isdigit() and len(str(row["stock_id"])) == 4
        ]
    except Exception:
        return []
```

- [ ] **Step 4: 執行測試確認通過**

```bash
pytest tests/test_fetcher_yfinance.py -v
```

Expected:
```
test_fetcher_yfinance.py::test_fetch_prices_returns_records PASSED
test_fetcher_yfinance.py::test_fetch_prices_empty_returns_empty_list PASSED
2 passed
```

- [ ] **Step 5: Commit**

```bash
git add backend/data/fetcher_yfinance.py backend/tests/test_fetcher_yfinance.py
git commit -m "feat: yfinance price fetcher with tests"
```

---

## Task 3: FinMind 資料抓取器

**Files:**
- Create: `backend/data/fetcher_finmind.py`
- Create: `backend/tests/test_fetcher_finmind.py`

- [ ] **Step 1: 建立 .env 範本**

```bash
# backend/.env.example
FINMIND_TOKEN=your_finmind_api_token_here
```

```bash
cp backend/.env.example backend/.env
# 填入你的 FinMind token（從 https://finmindtrade.com/ 取得）
```

- [ ] **Step 2: 寫失敗測試**

```python
# backend/tests/test_fetcher_finmind.py
import pytest
from unittest.mock import patch, MagicMock
import pandas as pd
from datetime import date
from backend.data.fetcher_finmind import fetch_chips, fetch_fundamentals, fetch_monthly_revenue

def make_chips_df():
    return pd.DataFrame({
        "stock_id": ["2330", "2330"],
        "date": ["2026-06-01", "2026-06-02"],
        "buy": [10000, 12000],
        "sell": [5000, 3000],
        "diff": [5000, 9000],
    })

def test_fetch_chips_returns_records():
    with patch("finmind.data.DataLoader") as MockDL:
        instance = MockDL.return_value
        instance.taiwan_stock_institutional_investors.return_value = make_chips_df()

        result = fetch_chips("2330", start=date(2026, 6, 1), end=date(2026, 6, 3))

    assert isinstance(result, list)

def test_fetch_chips_handles_api_error():
    with patch("finmind.data.DataLoader") as MockDL:
        instance = MockDL.return_value
        instance.taiwan_stock_institutional_investors.side_effect = Exception("API Error")

        result = fetch_chips("2330", start=date(2026, 6, 1), end=date(2026, 6, 3))

    assert result == []

def test_fetch_monthly_revenue_returns_records():
    mock_df = pd.DataFrame({
        "stock_id": ["2330"],
        "date": ["2026-05-10"],
        "revenue": [250000000000],
        "revenue_month": [5],
        "revenue_year": [2026],
    })
    with patch("finmind.data.DataLoader") as MockDL:
        instance = MockDL.return_value
        instance.taiwan_stock_monthly_revenue.return_value = mock_df

        result = fetch_monthly_revenue("2330", start=date(2026, 1, 1))

    assert len(result) == 1
    assert result[0]["symbol"] == "2330"
    assert result[0]["revenue"] == 250000000000
```

- [ ] **Step 3: 執行測試確認失敗**

```bash
pytest tests/test_fetcher_finmind.py -v
```

Expected: `ImportError: cannot import name 'fetch_chips'`

- [ ] **Step 4: 實作 fetcher_finmind.py**

```python
# backend/data/fetcher_finmind.py
import os
from datetime import date
from finmind.data import DataLoader
from dotenv import load_dotenv

load_dotenv()
_TOKEN = os.getenv("FINMIND_TOKEN", "")

def _get_loader() -> DataLoader:
    dl = DataLoader()
    if _TOKEN:
        dl.login_by_token(api_token=_TOKEN)
    return dl

def fetch_chips(symbol: str, start: date, end: date) -> list[dict]:
    """抓取三大法人買賣超 + 融資融券，整合為每日一筆。"""
    try:
        dl = _get_loader()
        # 三大法人
        inst_df = dl.taiwan_stock_institutional_investors(
            stock_id=symbol,
            start_date=start.isoformat(),
            end_date=end.isoformat(),
        )
        # 融資融券
        margin_df = dl.taiwan_stock_margin_purchase_short_sale(
            stock_id=symbol,
            start_date=start.isoformat(),
            end_date=end.isoformat(),
        )
        return _merge_chips(symbol, inst_df, margin_df)
    except Exception:
        return []

def _merge_chips(symbol: str, inst_df, margin_df) -> list[dict]:
    result = {}
    if inst_df is not None and not inst_df.empty:
        for _, row in inst_df.iterrows():
            d = str(row["date"])[:10]
            if d not in result:
                result[d] = {"symbol": symbol, "date": d, "foreign_net": 0, "trust_net": 0, "dealer_net": 0}
            name = row.get("name", "")
            diff = int(row.get("diff", 0))
            if "外資" in str(name):
                result[d]["foreign_net"] += diff
            elif "投信" in str(name):
                result[d]["trust_net"] += diff
            elif "自營" in str(name):
                result[d]["dealer_net"] += diff

    if margin_df is not None and not margin_df.empty:
        for _, row in margin_df.iterrows():
            d = str(row["date"])[:10]
            if d not in result:
                result[d] = {"symbol": symbol, "date": d, "foreign_net": None, "trust_net": None, "dealer_net": None}
            result[d]["margin_balance"] = int(row.get("MarginPurchaseBalance", 0))
            result[d]["short_balance"] = int(row.get("ShortSaleBalance", 0))
            mb = result[d].get("margin_balance", 1) or 1
            sb = result[d].get("short_balance", 0) or 0
            result[d]["margin_ratio"] = round(sb / mb * 100, 2) if mb > 0 else 0.0

    return list(result.values())

def fetch_monthly_revenue(symbol: str, start: date) -> list[dict]:
    """抓取月營收，回傳 list of dict，period 格式為 'YYYY-MM'。"""
    try:
        dl = _get_loader()
        df = dl.taiwan_stock_monthly_revenue(
            stock_id=symbol,
            start_date=start.isoformat(),
        )
        if df is None or df.empty:
            return []
        return [
            {
                "symbol": symbol,
                "period": f"{int(row['revenue_year'])}-{int(row['revenue_month']):02d}",
                "revenue": float(row.get("revenue", 0)),
            }
            for _, row in df.iterrows()
        ]
    except Exception:
        return []

def fetch_fundamentals(symbol: str, start: date) -> list[dict]:
    """抓取財報（毛利率、EPS 等），period 格式為 'YYYYQn'。"""
    try:
        dl = _get_loader()
        df = dl.taiwan_stock_financial_statement(
            stock_id=symbol,
            start_date=start.isoformat(),
        )
        if df is None or df.empty:
            return []
        result = {}
        for _, row in df.iterrows():
            period = f"{row['year']}Q{row['quarter']}"
            if period not in result:
                result[period] = {"symbol": symbol, "period": period}
            field = str(row.get("type", ""))
            value = float(row.get("value", 0) or 0)
            if "EPS" in field:
                result[period]["eps"] = value
            elif "毛利率" in field:
                result[period]["gross_margin"] = value
            elif "營業利益率" in field:
                result[period]["operating_margin"] = value
            elif "淨利率" in field:
                result[period]["net_margin"] = value
        return list(result.values())
    except Exception:
        return []
```

- [ ] **Step 5: 執行測試確認通過**

```bash
pytest tests/test_fetcher_finmind.py -v
```

Expected:
```
test_fetcher_finmind.py::test_fetch_chips_returns_records PASSED
test_fetcher_finmind.py::test_fetch_chips_handles_api_error PASSED
test_fetcher_finmind.py::test_fetch_monthly_revenue_returns_records PASSED
3 passed
```

- [ ] **Step 6: Commit**

```bash
git add backend/data/fetcher_finmind.py backend/tests/test_fetcher_finmind.py backend/.env.example
git commit -m "feat: FinMind fetcher for chips and fundamentals with tests"
```

---

## Task 4: Sync 協調器

**Files:**
- Create: `backend/data/sync.py`

- [ ] **Step 1: 實作 sync.py**

```python
# backend/data/sync.py
from datetime import datetime, date, timedelta
from sqlalchemy.orm import Session
from sqlalchemy.dialects.sqlite import insert
from backend.models import Stock, StockPrice, Chip, Fundamental, SyncLog
from backend.data.fetcher_yfinance import fetch_prices, fetch_stock_list
from backend.data.fetcher_finmind import fetch_chips, fetch_monthly_revenue, fetch_fundamentals

def _log(db: Session, sync_type: str, status: str, records: int = 0, error: str = None, started_at: datetime = None):
    log = SyncLog(
        sync_type=sync_type,
        status=status,
        records=records,
        error_msg=error,
        started_at=started_at or datetime.utcnow(),
        finished_at=datetime.utcnow(),
    )
    db.add(log)
    db.commit()

def sync_stock_list(db: Session) -> int:
    """更新股票清單（每次啟動執行一次）。"""
    started = datetime.utcnow()
    try:
        stocks = fetch_stock_list()
        count = 0
        for s in stocks:
            stmt = insert(Stock).values(**s, updated_at=datetime.utcnow())
            stmt = stmt.on_conflict_do_update(
                index_elements=["symbol"],
                set_={"name": s["name"], "updated_at": datetime.utcnow()},
            )
            db.execute(stmt)
            count += 1
        db.commit()
        _log(db, "stock_list", "success", count, started_at=started)
        return count
    except Exception as e:
        db.rollback()
        _log(db, "stock_list", "failed", error=str(e), started_at=started)
        return 0

def sync_prices(db: Session, symbols: list[str] = None, days: int = 5) -> int:
    """批次更新收盤價，預設抓最近 5 個交易日。"""
    started = datetime.utcnow()
    if symbols is None:
        symbols = [r.symbol for r in db.query(Stock.symbol).all()]
    end = date.today()
    start = end - timedelta(days=days + 5)
    count = 0
    errors = 0
    for symbol in symbols:
        try:
            records = fetch_prices(symbol, start=start, end=end)
            for r in records:
                stmt = insert(StockPrice).values(**r)
                stmt = stmt.on_conflict_do_update(
                    index_elements=["symbol", "date"],
                    set_={k: r[k] for k in ("open", "high", "low", "close", "volume")},
                )
                db.execute(stmt)
                count += 1
        except Exception:
            errors += 1
    db.commit()
    status = "success" if errors == 0 else "partial"
    _log(db, "prices", status, count, started_at=started)
    return count

def sync_chips(db: Session, symbols: list[str] = None, days: int = 10) -> int:
    """批次更新籌碼資料。"""
    started = datetime.utcnow()
    if symbols is None:
        symbols = [r.symbol for r in db.query(Stock.symbol).all()]
    end = date.today()
    start = end - timedelta(days=days + 5)
    count = 0
    errors = 0
    for symbol in symbols:
        try:
            records = fetch_chips(symbol, start=start, end=end)
            for r in records:
                stmt = insert(Chip).values(**r)
                stmt = stmt.on_conflict_do_update(
                    index_elements=["symbol", "date"],
                    set_={k: r[k] for k in r if k not in ("symbol", "date")},
                )
                db.execute(stmt)
                count += 1
        except Exception:
            errors += 1
    db.commit()
    status = "success" if errors == 0 else "partial"
    _log(db, "chips", status, count, started_at=started)
    return count

def sync_fundamentals(db: Session, symbols: list[str] = None) -> int:
    """批次更新基本面資料（月營收 + 財報）。"""
    started = datetime.utcnow()
    if symbols is None:
        symbols = [r.symbol for r in db.query(Stock.symbol).all()]
    start = date(date.today().year - 2, 1, 1)
    count = 0
    errors = 0
    for symbol in symbols:
        try:
            rev_records = fetch_monthly_revenue(symbol, start=start)
            fund_records = fetch_fundamentals(symbol, start=start)
            all_records = {r["period"]: r for r in rev_records}
            for r in fund_records:
                if r["period"] in all_records:
                    all_records[r["period"]].update(r)
                else:
                    all_records[r["period"]] = r
            for r in all_records.values():
                stmt = insert(Fundamental).values(**r)
                stmt = stmt.on_conflict_do_update(
                    index_elements=["symbol", "period"],
                    set_={k: r[k] for k in r if k not in ("symbol", "period")},
                )
                db.execute(stmt)
                count += 1
        except Exception:
            errors += 1
    db.commit()
    status = "success" if errors == 0 else "partial"
    _log(db, "fundamentals", status, count, started_at=started)
    return count
```

- [ ] **Step 2: Commit**

```bash
git add backend/data/sync.py
git commit -m "feat: sync coordinator for prices, chips, fundamentals"
```

---

## Task 5: 技術指標計算

**Files:**
- Create: `backend/indicators/technical.py`
- Create: `backend/tests/test_technical.py`

- [ ] **Step 1: 寫失敗測試**

```python
# backend/tests/test_technical.py
import pandas as pd
import numpy as np
from backend.indicators.technical import calc_ma, calc_kd, calc_rsi, calc_macd, calc_all_technical

def make_price_df(n=60):
    """產生 n 天的模擬收盤價 DataFrame。"""
    np.random.seed(42)
    closes = 100 + np.cumsum(np.random.randn(n))
    return pd.DataFrame({
        "date": pd.date_range("2026-01-01", periods=n),
        "open": closes * 0.99,
        "high": closes * 1.01,
        "low": closes * 0.98,
        "close": closes,
        "volume": np.random.randint(1000000, 5000000, n),
    })

def test_calc_ma_returns_correct_columns():
    df = make_price_df()
    result = calc_ma(df)
    assert "ma5" in result.columns
    assert "ma10" in result.columns
    assert "ma20" in result.columns

def test_calc_ma_values_are_moving_averages():
    df = make_price_df(30)
    result = calc_ma(df)
    # ma5 第 5 列應等於前 5 天 close 的平均
    expected_ma5 = df["close"].iloc[:5].mean()
    assert abs(result["ma5"].iloc[4] - expected_ma5) < 0.01

def test_calc_kd_returns_k_and_d():
    df = make_price_df()
    result = calc_kd(df)
    assert "kd_k" in result.columns
    assert "kd_d" in result.columns
    assert result["kd_k"].dropna().between(0, 100).all()

def test_calc_rsi_values_in_range():
    df = make_price_df()
    result = calc_rsi(df)
    assert "rsi14" in result.columns
    assert result["rsi14"].dropna().between(0, 100).all()

def test_calc_macd_returns_components():
    df = make_price_df()
    result = calc_macd(df)
    assert "macd" in result.columns
    assert "macd_signal" in result.columns
    assert "macd_hist" in result.columns

def test_calc_all_technical_returns_all_indicators():
    df = make_price_df()
    result = calc_all_technical(df)
    for col in ["ma5", "ma10", "ma20", "kd_k", "kd_d", "rsi14", "macd", "macd_signal", "macd_hist"]:
        assert col in result.columns, f"Missing column: {col}"
```

- [ ] **Step 2: 執行測試確認失敗**

```bash
pytest tests/test_technical.py -v
```

Expected: `ImportError: cannot import name 'calc_ma'`

- [ ] **Step 3: 實作 technical.py**

```python
# backend/indicators/technical.py
import pandas as pd
import pandas_ta as ta

def calc_ma(df: pd.DataFrame) -> pd.DataFrame:
    """輸入含 close 欄位的 DataFrame，新增 ma5/ma10/ma20。"""
    df = df.copy()
    df["ma5"] = ta.sma(df["close"], length=5)
    df["ma10"] = ta.sma(df["close"], length=10)
    df["ma20"] = ta.sma(df["close"], length=20)
    return df

def calc_kd(df: pd.DataFrame, length: int = 9) -> pd.DataFrame:
    """新增 kd_k / kd_d（Stochastic Oscillator）。"""
    df = df.copy()
    stoch = ta.stoch(df["high"], df["low"], df["close"], k=length)
    if stoch is not None and not stoch.empty:
        df["kd_k"] = stoch.iloc[:, 0]
        df["kd_d"] = stoch.iloc[:, 1]
    else:
        df["kd_k"] = None
        df["kd_d"] = None
    return df

def calc_rsi(df: pd.DataFrame, length: int = 14) -> pd.DataFrame:
    """新增 rsi14。"""
    df = df.copy()
    df["rsi14"] = ta.rsi(df["close"], length=length)
    return df

def calc_macd(df: pd.DataFrame) -> pd.DataFrame:
    """新增 macd / macd_signal / macd_hist。"""
    df = df.copy()
    macd = ta.macd(df["close"])
    if macd is not None and not macd.empty:
        df["macd"] = macd.iloc[:, 0]
        df["macd_signal"] = macd.iloc[:, 2]
        df["macd_hist"] = macd.iloc[:, 1]
    else:
        df["macd"] = None
        df["macd_signal"] = None
        df["macd_hist"] = None
    return df

def calc_all_technical(df: pd.DataFrame) -> pd.DataFrame:
    """一次計算所有技術指標。"""
    df = calc_ma(df)
    df = calc_kd(df)
    df = calc_rsi(df)
    df = calc_macd(df)
    return df
```

- [ ] **Step 4: 執行測試確認通過**

```bash
pytest tests/test_technical.py -v
```

Expected: `6 passed`

- [ ] **Step 5: Commit**

```bash
git add backend/indicators/technical.py backend/tests/test_technical.py
git commit -m "feat: technical indicators - MA, KD, RSI, MACD with tests"
```

---

## Task 6: 基本面 & 籌碼面指標計算

**Files:**
- Create: `backend/indicators/fundamental.py`
- Create: `backend/indicators/chips.py`
- Create: `backend/tests/test_fundamental.py`
- Create: `backend/tests/test_chips.py`

- [ ] **Step 1: 寫基本面測試**

```python
# backend/tests/test_fundamental.py
from backend.indicators.fundamental import calc_pe, calc_revenue_yoy

def test_calc_pe_basic():
    assert calc_pe(price=100.0, eps_forecast=5.0) == 20.0

def test_calc_pe_zero_eps_returns_none():
    assert calc_pe(price=100.0, eps_forecast=0.0) is None

def test_calc_pe_none_eps_returns_none():
    assert calc_pe(price=100.0, eps_forecast=None) is None

def test_calc_revenue_yoy_basic():
    result = calc_revenue_yoy(current=110.0, previous_year=100.0)
    assert abs(result - 10.0) < 0.01

def test_calc_revenue_yoy_zero_previous_returns_none():
    assert calc_revenue_yoy(current=100.0, previous_year=0.0) is None
```

- [ ] **Step 2: 寫籌碼面測試**

```python
# backend/tests/test_chips.py
from backend.indicators.chips import calc_chips_summary

def make_chips_records():
    return [
        {"date": "2026-05-27", "foreign_net": 5000, "trust_net": 2000, "dealer_net": -500,
         "margin_balance": 50000, "short_balance": 3000, "margin_ratio": 6.0},
        {"date": "2026-05-28", "foreign_net": 8000, "trust_net": 3000, "dealer_net": 200,
         "margin_balance": 52000, "short_balance": 3200, "margin_ratio": 6.15},
        {"date": "2026-05-29", "foreign_net": 3000, "trust_net": 1500, "dealer_net": 100,
         "margin_balance": 53000, "short_balance": 3100, "margin_ratio": 5.85},
        {"date": "2026-05-30", "foreign_net": 6000, "trust_net": 2800, "dealer_net": 300,
         "margin_balance": 54000, "short_balance": 3050, "margin_ratio": 5.65},
        {"date": "2026-06-02", "foreign_net": 9000, "trust_net": 4000, "dealer_net": 500,
         "margin_balance": 55000, "short_balance": 2900, "margin_ratio": 5.27},
    ]

def test_chips_summary_foreign_net_5d():
    records = make_chips_records()
    result = calc_chips_summary(records, days=5)
    assert result["foreign_net_5d"] == sum(r["foreign_net"] for r in records[-5:])

def test_chips_summary_trust_net_5d():
    records = make_chips_records()
    result = calc_chips_summary(records, days=5)
    assert result["trust_net_5d"] == sum(r["trust_net"] for r in records[-5:])

def test_chips_summary_latest_margin_ratio():
    records = make_chips_records()
    result = calc_chips_summary(records, days=5)
    assert result["margin_ratio"] == 5.27

def test_chips_summary_empty_returns_defaults():
    result = calc_chips_summary([], days=5)
    assert result["foreign_net_5d"] == 0
    assert result["trust_net_5d"] == 0
    assert result["margin_ratio"] is None
```

- [ ] **Step 3: 執行測試確認失敗**

```bash
pytest tests/test_fundamental.py tests/test_chips.py -v
```

Expected: `ImportError` for both modules.

- [ ] **Step 4: 實作 fundamental.py**

```python
# backend/indicators/fundamental.py
from typing import Optional

def calc_pe(price: float, eps_forecast: Optional[float]) -> Optional[float]:
    """計算本益比。eps_forecast 為 None 或 0 時回傳 None。"""
    if not eps_forecast:
        return None
    return round(price / eps_forecast, 2)

def calc_revenue_yoy(current: float, previous_year: float) -> Optional[float]:
    """計算 YoY 成長率（%）。previous_year 為 0 時回傳 None。"""
    if not previous_year:
        return None
    return round((current - previous_year) / previous_year * 100, 2)
```

- [ ] **Step 5: 實作 chips.py**

```python
# backend/indicators/chips.py
from typing import Optional

def calc_chips_summary(records: list[dict], days: int = 5) -> dict:
    """
    輸入最近 N 天的籌碼 records（按日期升序），
    回傳彙總統計（外資/投信累計買超、最新融資券）。
    """
    if not records:
        return {
            "foreign_net_5d": 0,
            "trust_net_5d": 0,
            "dealer_net_5d": 0,
            "margin_balance": None,
            "short_balance": None,
            "margin_ratio": None,
        }
    recent = records[-days:]
    latest = records[-1]
    return {
        "foreign_net_5d": sum(r.get("foreign_net") or 0 for r in recent),
        "trust_net_5d": sum(r.get("trust_net") or 0 for r in recent),
        "dealer_net_5d": sum(r.get("dealer_net") or 0 for r in recent),
        "margin_balance": latest.get("margin_balance"),
        "short_balance": latest.get("short_balance"),
        "margin_ratio": latest.get("margin_ratio"),
    }
```

- [ ] **Step 6: 執行測試確認通過**

```bash
pytest tests/test_fundamental.py tests/test_chips.py -v
```

Expected: `9 passed`

- [ ] **Step 7: Commit**

```bash
git add backend/indicators/ backend/tests/test_fundamental.py backend/tests/test_chips.py
git commit -m "feat: fundamental and chips indicators with tests"
```

---

## Task 7: 三步驟濾網 Pipeline

**Files:**
- Create: `backend/screener/pipeline.py`
- Create: `backend/tests/test_pipeline.py`

- [ ] **Step 1: 寫失敗測試**

```python
# backend/tests/test_pipeline.py
import pytest
from backend.screener.pipeline import ScreenerParams, run_pipeline

def make_stock_data():
    """模擬從 DB 取出的股票完整資料列表。"""
    return [
        {
            "symbol": "2330", "name": "台積電", "price": 950.0,
            "eps_forecast": 42.5, "gross_margin": 56.2, "revenue_yoy": 38.0,
            "pe": 22.4,
            "foreign_net_5d": 45200, "trust_net_5d": 8300, "dealer_net_5d": 1200,
            "margin_ratio": 5.2,
            "above_ma20": True, "kd_k": 72.1, "rsi14": 61.3,
        },
        {
            "symbol": "2317", "name": "鴻海", "price": 185.0,
            "eps_forecast": 10.2, "gross_margin": 6.1, "revenue_yoy": 5.0,
            "pe": 18.1,
            "foreign_net_5d": -5000, "trust_net_5d": 200, "dealer_net_5d": -300,
            "margin_ratio": 12.0,
            "above_ma20": False, "kd_k": 55.0, "rsi14": 48.0,
        },
        {
            "symbol": "3661", "name": "世芯-KY", "price": 2350.0,
            "eps_forecast": 85.0, "gross_margin": 62.1, "revenue_yoy": 52.0,
            "pe": 27.6,
            "foreign_net_5d": 12000, "trust_net_5d": 5000, "dealer_net_5d": 800,
            "margin_ratio": 3.1,
            "above_ma20": True, "kd_k": 65.0, "rsi14": 70.0,
        },
    ]

def test_pipeline_step1_filters_by_gross_margin():
    stocks = make_stock_data()
    params = ScreenerParams(min_gross_margin=50.0, foreign_days=0, trust_days=0, above_ma20=False)
    result = run_pipeline(stocks, params)
    symbols = [r["symbol"] for r in result["results"]]
    assert "2330" in symbols
    assert "3661" in symbols
    assert "2317" not in symbols

def test_pipeline_step1_filters_by_pe():
    stocks = make_stock_data()
    params = ScreenerParams(max_pe=25.0, foreign_days=0, trust_days=0, above_ma20=False)
    result = run_pipeline(stocks, params)
    symbols = [r["symbol"] for r in result["results"]]
    assert "2317" in symbols
    assert "2330" in symbols
    assert "3661" not in symbols

def test_pipeline_step2_filters_negative_foreign():
    stocks = make_stock_data()
    params = ScreenerParams(min_gross_margin=0, foreign_days=1, trust_days=0, above_ma20=False)
    result = run_pipeline(stocks, params)
    symbols = [r["symbol"] for r in result["results"]]
    assert "2317" not in symbols

def test_pipeline_step3_filters_below_ma20():
    stocks = make_stock_data()
    params = ScreenerParams(min_gross_margin=0, foreign_days=0, trust_days=0, above_ma20=True)
    result = run_pipeline(stocks, params)
    symbols = [r["symbol"] for r in result["results"]]
    assert "2317" not in symbols

def test_pipeline_returns_step_counts():
    stocks = make_stock_data()
    params = ScreenerParams()
    result = run_pipeline(stocks, params)
    assert "step1_count" in result
    assert "step2_count" in result
    assert "step3_count" in result
    assert result["step1_count"] >= result["step2_count"] >= result["step3_count"]
```

- [ ] **Step 2: 執行測試確認失敗**

```bash
pytest tests/test_pipeline.py -v
```

Expected: `ImportError: cannot import name 'ScreenerParams'`

- [ ] **Step 3: 實作 pipeline.py**

```python
# backend/screener/pipeline.py
from pydantic import BaseModel
from typing import Optional

class ScreenerParams(BaseModel):
    # Step 1 基本面
    min_eps_forecast: float = 0.0
    min_gross_margin: float = 15.0
    min_revenue_yoy: float = 0.0
    max_pe: float = 40.0

    # Step 2 籌碼面
    foreign_days: int = 5        # 外資近 N 日累計買超需 > 0
    trust_days: int = 3          # 投信近 N 日累計買超需 > 0
    max_margin_ratio: float = 30.0  # 券資比上限

    # Step 3 技術面
    above_ma20: bool = True
    max_kd_k: float = 80.0

def run_pipeline(stocks: list[dict], params: ScreenerParams) -> dict:
    """
    三步驟濾網。stocks 為已計算好所有指標的完整資料列表。
    回傳 {step1_count, step2_count, step3_count, results}。
    """
    # Step 1: 基本面
    step1 = [
        s for s in stocks
        if (s.get("eps_forecast") or 0) >= params.min_eps_forecast
        and (s.get("gross_margin") or 0) >= params.min_gross_margin
        and (s.get("revenue_yoy") or 0) >= params.min_revenue_yoy
        and (s.get("pe") or 999) <= params.max_pe
    ]

    # Step 2: 籌碼面
    step2 = [
        s for s in step1
        if (s.get("foreign_net_5d") or 0) > 0 or params.foreign_days == 0
        if (s.get("trust_net_5d") or 0) > 0 or params.trust_days == 0
        if (s.get("margin_ratio") or 0) <= params.max_margin_ratio
    ]

    # Step 3: 技術面
    step3 = [
        s for s in step2
        if (not params.above_ma20 or s.get("above_ma20", False))
        and (s.get("kd_k") or 0) <= params.max_kd_k
    ]

    return {
        "step1_count": len(step1),
        "step2_count": len(step2),
        "step3_count": len(step3),
        "results": step3,
    }
```

- [ ] **Step 4: 執行測試確認通過**

```bash
pytest tests/test_pipeline.py -v
```

Expected: `5 passed`

- [ ] **Step 5: Commit**

```bash
git add backend/screener/pipeline.py backend/tests/test_pipeline.py
git commit -m "feat: three-step screener pipeline with tests"
```

---

## Task 8: FastAPI Routers & Main App

**Files:**
- Create: `backend/routers/stocks.py`
- Create: `backend/routers/screener.py`
- Create: `backend/routers/watchlist.py`
- Create: `backend/routers/sync.py`
- Create: `backend/main.py`
- Create: `backend/tests/test_routers.py`

- [ ] **Step 1: 實作 routers/watchlist.py**

```python
# backend/routers/watchlist.py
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
```

- [ ] **Step 2: 實作 routers/sync.py**

```python
# backend/routers/sync.py
from fastapi import APIRouter, Depends, BackgroundTasks
from sqlalchemy.orm import Session
from backend.database import get_db
from backend.models import SyncLog
from backend.data.sync import sync_prices, sync_chips, sync_fundamentals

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
def trigger_sync(background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    def run_all():
        sync_prices(db)
        sync_chips(db)
    background_tasks.add_task(run_all)
    return {"message": "Sync triggered in background"}
```

- [ ] **Step 3: 實作 routers/stocks.py**

```python
# backend/routers/stocks.py
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from backend.database import get_db
from backend.models import Stock, StockPrice, Fundamental, Chip
from backend.indicators.technical import calc_all_technical
from backend.indicators.fundamental import calc_pe
from backend.indicators.chips import calc_chips_summary
import pandas as pd

router = APIRouter(prefix="/stocks", tags=["stocks"])

@router.get("/{symbol}")
def get_stock_detail(symbol: str, db: Session = Depends(get_db)):
    stock = db.query(Stock).filter_by(symbol=symbol).first()
    if not stock:
        raise HTTPException(status_code=404, detail="Stock not found")

    prices = db.query(StockPrice).filter_by(symbol=symbol).order_by(StockPrice.date).all()
    latest_fund = (
        db.query(Fundamental)
        .filter_by(symbol=symbol)
        .order_by(Fundamental.period.desc())
        .first()
    )
    chips = (
        db.query(Chip)
        .filter_by(symbol=symbol)
        .order_by(Chip.date.desc())
        .limit(20)
        .all()
    )

    latest_price = prices[-1].close if prices else None
    pe = calc_pe(latest_price, latest_fund.eps_forecast if latest_fund else None)

    chips_records = [
        {"date": str(c.date), "foreign_net": c.foreign_net, "trust_net": c.trust_net,
         "dealer_net": c.dealer_net, "margin_balance": c.margin_balance,
         "short_balance": c.short_balance, "margin_ratio": c.margin_ratio}
        for c in reversed(chips)
    ]
    chips_summary = calc_chips_summary(chips_records)

    # 計算技術指標（供 MetricCards 使用）
    tech = {"above_ma20": False, "kd_k": None, "rsi14": None}
    if len(prices) >= 20:
        df = pd.DataFrame([
            {"date": p.date, "open": p.open, "high": p.high,
             "low": p.low, "close": p.close, "volume": p.volume}
            for p in prices
        ])
        df = calc_all_technical(df)
        latest_row = df.iloc[-1]
        ma20_val = latest_row.get("ma20")
        tech = {
            "above_ma20": bool(latest_price > ma20_val) if ma20_val and latest_price else False,
            "kd_k": float(latest_row["kd_k"]) if latest_row.get("kd_k") is not None else None,
            "rsi14": float(latest_row["rsi14"]) if latest_row.get("rsi14") is not None else None,
        }

    return {
        "symbol": stock.symbol,
        "name": stock.name,
        "price": latest_price,
        "pe": pe,
        "eps_forecast": latest_fund.eps_forecast if latest_fund else None,
        "gross_margin": latest_fund.gross_margin if latest_fund else None,
        "revenue_yoy": latest_fund.revenue_yoy if latest_fund else None,
        **chips_summary,
        **tech,
    }

@router.get("/{symbol}/chart")
def get_stock_chart(symbol: str, days: int = 60, db: Session = Depends(get_db)):
    prices = (
        db.query(StockPrice)
        .filter_by(symbol=symbol)
        .order_by(StockPrice.date.desc())
        .limit(days)
        .all()
    )
    if not prices:
        raise HTTPException(status_code=404, detail="No price data")

    df = pd.DataFrame([
        {"date": p.date, "open": p.open, "high": p.high, "low": p.low,
         "close": p.close, "volume": p.volume}
        for p in reversed(prices)
    ])
    df = calc_all_technical(df)

    return {
        "symbol": symbol,
        "candles": df[["date", "open", "high", "low", "close", "volume"]].to_dict("records"),
        "indicators": df[["date", "ma5", "ma10", "ma20", "kd_k", "kd_d", "rsi14", "macd", "macd_signal", "macd_hist"]].to_dict("records"),
    }
```

- [ ] **Step 4: 實作 routers/screener.py**

```python
# backend/routers/screener.py
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from backend.database import get_db
from backend.models import Stock, StockPrice, Fundamental, Chip
from backend.indicators.fundamental import calc_pe
from backend.indicators.chips import calc_chips_summary
from backend.screener.pipeline import ScreenerParams, run_pipeline

router = APIRouter(prefix="/screener", tags=["screener"])

@router.post("/run")
def run_screener(params: ScreenerParams, db: Session = Depends(get_db)):
    stocks_raw = db.query(Stock).all()
    all_data = []

    for stock in stocks_raw:
        prices = (
            db.query(StockPrice)
            .filter_by(symbol=stock.symbol)
            .order_by(StockPrice.date.desc())
            .limit(25)
            .all()
        )
        if not prices:
            continue

        latest_fund = (
            db.query(Fundamental)
            .filter_by(symbol=stock.symbol)
            .order_by(Fundamental.period.desc())
            .first()
        )
        chips = (
            db.query(Chip)
            .filter_by(symbol=stock.symbol)
            .order_by(Chip.date.desc())
            .limit(5)
            .all()
        )

        latest_price = prices[0].close
        eps_forecast = latest_fund.eps_forecast if latest_fund else None
        chips_records = [
            {"foreign_net": c.foreign_net, "trust_net": c.trust_net,
             "margin_ratio": c.margin_ratio}
            for c in chips
        ]
        chips_summary = calc_chips_summary(chips_records)

        # 判斷是否站上 MA20（最近 20 日均線）
        closes = [p.close for p in reversed(prices)]
        above_ma20 = False
        if len(closes) >= 20:
            ma20 = sum(closes[-20:]) / 20
            above_ma20 = closes[-1] > ma20

        all_data.append({
            "symbol": stock.symbol,
            "name": stock.name,
            "price": latest_price,
            "eps_forecast": eps_forecast,
            "gross_margin": latest_fund.gross_margin if latest_fund else None,
            "revenue_yoy": latest_fund.revenue_yoy if latest_fund else None,
            "pe": calc_pe(latest_price, eps_forecast),
            "above_ma20": above_ma20,
            "kd_k": None,
            **chips_summary,
        })

    return run_pipeline(all_data, params)
```

- [ ] **Step 5: 實作 main.py**

```python
# backend/main.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.database import init_db
from backend.routers import stocks, screener, watchlist, sync as sync_router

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

@app.on_event("startup")
def startup_event():
    init_db()

@app.get("/health")
def health():
    return {"status": "ok"}
```

- [ ] **Step 6: 寫 router 測試**

```python
# backend/tests/test_routers.py
from backend.models import Watchlist, Stock

def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

def test_get_watchlist_empty(client):
    response = client.get("/watchlist/")
    assert response.status_code == 200
    assert response.json() == []

def test_add_and_remove_watchlist(client, db_session):
    stock = Stock(symbol="2330", name="台積電")
    db_session.add(stock)
    db_session.commit()

    response = client.post("/watchlist/", json={"symbol": "2330", "note": "測試"})
    assert response.status_code == 200
    assert response.json()["symbol"] == "2330"

    response = client.get("/watchlist/")
    assert len(response.json()) == 1

    response = client.delete("/watchlist/2330")
    assert response.status_code == 200

    response = client.get("/watchlist/")
    assert response.json() == []

def test_add_duplicate_watchlist_returns_409(client, db_session):
    db_session.add(Watchlist(symbol="2330"))
    db_session.commit()

    response = client.post("/watchlist/", json={"symbol": "2330"})
    assert response.status_code == 409

def test_sync_status_empty(client):
    response = client.get("/sync/status")
    assert response.status_code == 200
    assert isinstance(response.json(), list)
```

- [ ] **Step 7: 執行測試確認通過**

```bash
pytest tests/test_routers.py -v
```

Expected: `5 passed`

- [ ] **Step 8: 確認 API 伺服器可以啟動**

```bash
uvicorn backend.main:app --reload --port 8000
```

開瀏覽器確認：`http://localhost:8000/docs` 能顯示 Swagger UI，列出所有 endpoints。

- [ ] **Step 9: Commit**

```bash
git add backend/routers/ backend/main.py backend/tests/test_routers.py
git commit -m "feat: all API routers and FastAPI main app"
```

---

## Task 9: APScheduler 排程

**Files:**
- Create: `backend/scheduler.py`

- [ ] **Step 1: 實作 scheduler.py**

```python
# backend/scheduler.py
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
    # 每日 16:00 抓收盤價
    _scheduler.add_job(_run_prices, CronTrigger(hour=16, minute=0), id="prices")
    # 每日 18:00 抓三大法人 / 融資券
    _scheduler.add_job(_run_chips, CronTrigger(hour=18, minute=0), id="chips")
    # 每月 10 日 08:00 抓月營收；每季（1/3/5/8 月）15 日抓財報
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
```

- [ ] **Step 2: 將排程整合進 main.py**

```python
# 在 backend/main.py 的 startup_event 中加入：

from backend.scheduler import start_scheduler, stop_scheduler
import atexit

@app.on_event("startup")
def startup_event():
    init_db()
    start_scheduler()

@app.on_event("shutdown")
def shutdown_event():
    stop_scheduler()
```

- [ ] **Step 3: Commit**

```bash
git add backend/scheduler.py backend/main.py
git commit -m "feat: APScheduler daily data sync jobs"
```

---

## Task 10: 前端初始化 + 型別定義 + API Client

**Files:**
- Create: `frontend/` (Vite scaffold)
- Create: `frontend/src/types/stock.ts`
- Create: `frontend/src/api/client.ts`

- [ ] **Step 1: 初始化 Vite + React + TypeScript**

```bash
cd /Users/lyon/Documents/vscode/stock-screener
npm create vite@latest frontend -- --template react-ts
cd frontend
npm install
```

- [ ] **Step 2: 安裝依賴**

```bash
npm install axios @tanstack/react-table react-router-dom lightweight-charts
npm install -D tailwindcss postcss autoprefixer
npx tailwindcss init -p
```

- [ ] **Step 3: 設定 Tailwind（tailwind.config.js）**

```js
// frontend/tailwind.config.js
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: "#0f0f1e",
        surface: "#1a1a2e",
        border: "#2a2a4a",
        accent: "#7c83fd",
        green: "#50fa7b",
        yellow: "#f0c040",
        red: "#ff5555",
      },
    },
  },
  plugins: [],
}
```

- [ ] **Step 4: 更新 index.css**

```css
/* frontend/src/index.css */
@tailwind base;
@tailwind components;
@tailwind utilities;

body {
  background-color: #0f0f1e;
  color: #e0e0e0;
  font-family: 'Inter', system-ui, sans-serif;
}
```

- [ ] **Step 5: 定義 TypeScript 型別**

```typescript
// frontend/src/types/stock.ts
export interface StockResult {
  symbol: string;
  name: string;
  price: number | null;
  eps_forecast: number | null;
  pe: number | null;
  gross_margin: number | null;
  revenue_yoy: number | null;
  foreign_net_5d: number;
  trust_net_5d: number;
  dealer_net_5d: number;
  margin_ratio: number | null;
  above_ma20: boolean;
  kd_k: number | null;
  rsi14: number | null;
}

export interface ScreenerResult {
  step1_count: number;
  step2_count: number;
  step3_count: number;
  results: StockResult[];
}

export interface ScreenerParams {
  min_eps_forecast: number;
  min_gross_margin: number;
  min_revenue_yoy: number;
  max_pe: number;
  foreign_days: number;
  trust_days: number;
  max_margin_ratio: number;
  above_ma20: boolean;
  max_kd_k: number;
}

export interface WatchlistItem {
  symbol: string;
  note: string | null;
  added_at: string;
}

export interface SyncStatus {
  sync_type: string;
  status: string;
  records: number | null;
  finished_at: string | null;
}

export interface ChartData {
  symbol: string;
  candles: Array<{
    date: string;
    open: number;
    high: number;
    low: number;
    close: number;
    volume: number;
  }>;
  indicators: Array<{
    date: string;
    ma5: number | null;
    ma10: number | null;
    ma20: number | null;
    kd_k: number | null;
    kd_d: number | null;
    rsi14: number | null;
    macd: number | null;
    macd_signal: number | null;
    macd_hist: number | null;
  }>;
}

export interface StockDetail extends StockResult {
  margin_balance: number | null;
  short_balance: number | null;
}
```

- [ ] **Step 6: 建立 API client**

```typescript
// frontend/src/api/client.ts
import axios from 'axios';
import type { ScreenerParams, ScreenerResult, WatchlistItem, SyncStatus, ChartData, StockDetail } from '../types/stock';

const api = axios.create({ baseURL: 'http://localhost:8000' });

export const screenerApi = {
  run: (params: ScreenerParams) =>
    api.post<ScreenerResult>('/screener/run', params).then(r => r.data),
};

export const stocksApi = {
  getDetail: (symbol: string) =>
    api.get<StockDetail>(`/stocks/${symbol}`).then(r => r.data),
  getChart: (symbol: string, days = 60) =>
    api.get<ChartData>(`/stocks/${symbol}/chart`, { params: { days } }).then(r => r.data),
};

export const watchlistApi = {
  get: () => api.get<WatchlistItem[]>('/watchlist/').then(r => r.data),
  add: (symbol: string, note?: string) =>
    api.post<WatchlistItem>('/watchlist/', { symbol, note }).then(r => r.data),
  remove: (symbol: string) =>
    api.delete(`/watchlist/${symbol}`).then(r => r.data),
};

export const syncApi = {
  status: () => api.get<SyncStatus[]>('/sync/status').then(r => r.data),
  trigger: () => api.post('/sync/trigger').then(r => r.data),
};
```

- [ ] **Step 7: 確認前端可以啟動**

```bash
cd frontend
npm run dev
```

Expected: `VITE ready on http://localhost:5173` 無 error。

- [ ] **Step 8: Commit**

```bash
cd /Users/lyon/Documents/vscode/stock-screener
git add frontend/
git commit -m "feat: frontend scaffold with TypeScript types and API client"
```

---

## Task 11: 共用元件 — Sidebar & StepIndicator & StockTable

**Files:**
- Create: `frontend/src/components/Sidebar.tsx`
- Create: `frontend/src/components/StepIndicator.tsx`
- Create: `frontend/src/components/StockTable.tsx`

- [ ] **Step 1: 實作 Sidebar.tsx**

```tsx
// frontend/src/components/Sidebar.tsx
import { NavLink } from 'react-router-dom';
import { useState } from 'react';
import { syncApi } from '../api/client';

export function Sidebar() {
  const [syncing, setSyncing] = useState(false);

  const handleSync = async () => {
    setSyncing(true);
    await syncApi.trigger();
    setTimeout(() => setSyncing(false), 3000);
  };

  const linkClass = ({ isActive }: { isActive: boolean }) =>
    `block px-3 py-2 rounded-md text-sm cursor-pointer transition-colors ${
      isActive
        ? 'bg-border text-white font-semibold'
        : 'text-gray-400 hover:text-white hover:bg-border'
    }`;

  return (
    <aside className="w-44 min-h-screen bg-surface border-r border-border flex flex-col p-4 gap-2 flex-shrink-0">
      <div className="text-accent font-bold text-base mb-4">📈 選股工具</div>
      <NavLink to="/scanner" className={linkClass}>🔍 全市場掃描</NavLink>
      <NavLink to="/watchlist" className={linkClass}>⭐ 觀察清單</NavLink>
      <div className="mt-auto pt-4 border-t border-border">
        <button
          onClick={handleSync}
          disabled={syncing}
          className="w-full bg-accent text-white text-xs py-1.5 rounded-md hover:opacity-90 disabled:opacity-50 transition-opacity"
        >
          {syncing ? '更新中...' : '🔄 手動刷新'}
        </button>
      </div>
    </aside>
  );
}
```

- [ ] **Step 2: 實作 StepIndicator.tsx**

```tsx
// frontend/src/components/StepIndicator.tsx
interface Props {
  step1Count: number;
  step2Count: number;
  step3Count: number;
}

export function StepIndicator({ step1Count, step2Count, step3Count }: Props) {
  const Step = ({
    label, count, color,
  }: { label: string; count: number; color: string }) => (
    <div className={`px-3 py-1 rounded-full text-xs font-medium ${color}`}>
      {label} <span className="font-bold">{count}</span>
    </div>
  );

  return (
    <div className="flex items-center gap-2 text-sm">
      <Step label="Step1 基本面" count={step1Count} color="bg-accent text-white" />
      <span className="text-gray-600">→</span>
      <Step label="Step2 籌碼面" count={step2Count} color="bg-border text-yellow-400" />
      <span className="text-gray-600">→</span>
      <Step label="Step3 技術面" count={step3Count} color="bg-border text-green-400" />
      <span className="ml-auto text-gray-500 text-xs">
        篩出 <span className="text-accent font-bold">{step3Count}</span> 檔
      </span>
    </div>
  );
}
```

- [ ] **Step 3: 實作 StockTable.tsx**

```tsx
// frontend/src/components/StockTable.tsx
import {
  useReactTable, getCoreRowModel, getSortedRowModel,
  flexRender, createColumnHelper, SortingState,
} from '@tanstack/react-table';
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import type { StockResult } from '../types/stock';

const col = createColumnHelper<StockResult>();

interface Props {
  data: StockResult[];
  onAddWatchlist?: (symbol: string) => void;
}

const fmt = (v: number | null, digits = 1) =>
  v == null ? '-' : v.toFixed(digits);

const pctColor = (v: number | null) =>
  v == null ? '' : v >= 0 ? 'text-green-400' : 'text-red-400';

export function StockTable({ data, onAddWatchlist }: Props) {
  const [sorting, setSorting] = useState<SortingState>([]);
  const navigate = useNavigate();

  const columns = [
    col.accessor('symbol', {
      header: '代號',
      cell: info => (
        <button
          className="text-accent hover:underline font-mono"
          onClick={() => navigate(`/stock/${info.getValue()}`)}
        >
          {info.getValue()}
        </button>
      ),
    }),
    col.accessor('name', { header: '名稱' }),
    col.accessor('price', {
      header: '股價',
      cell: info => <span className="font-mono">{fmt(info.getValue(), 0)}</span>,
    }),
    col.accessor('eps_forecast', { header: 'EPS(預)', cell: info => fmt(info.getValue()) }),
    col.accessor('pe', { header: 'PE', cell: info => fmt(info.getValue()) }),
    col.accessor('gross_margin', {
      header: '毛利率%',
      cell: info => <span className="text-green-400">{fmt(info.getValue())}%</span>,
    }),
    col.accessor('revenue_yoy', {
      header: 'YoY%',
      cell: info => (
        <span className={pctColor(info.getValue())}>
          {info.getValue() != null ? `${info.getValue()! >= 0 ? '+' : ''}${fmt(info.getValue())}%` : '-'}
        </span>
      ),
    }),
    col.display({
      id: 'actions',
      header: '操作',
      cell: info => onAddWatchlist ? (
        <button
          className="text-xs bg-accent text-white px-2 py-0.5 rounded hover:opacity-80"
          onClick={() => onAddWatchlist(info.row.original.symbol)}
        >
          ⭐加入
        </button>
      ) : null,
    }),
  ];

  const table = useReactTable({
    data,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          {table.getHeaderGroups().map(hg => (
            <tr key={hg.id} className="bg-border text-gray-400 text-xs">
              {hg.headers.map(h => (
                <th
                  key={h.id}
                  className="px-3 py-2 text-left cursor-pointer select-none hover:text-white"
                  onClick={h.column.getToggleSortingHandler()}
                >
                  {flexRender(h.column.columnDef.header, h.getContext())}
                  {h.column.getIsSorted() === 'asc' ? ' ↑' : h.column.getIsSorted() === 'desc' ? ' ↓' : ''}
                </th>
              ))}
            </tr>
          ))}
        </thead>
        <tbody>
          {table.getRowModel().rows.map(row => (
            <tr key={row.id} className="border-t border-border hover:bg-border/50 transition-colors">
              {row.getVisibleCells().map(cell => (
                <td key={cell.id} className="px-3 py-2">
                  {flexRender(cell.column.columnDef.cell, cell.getContext())}
                </td>
              ))}
            </tr>
          ))}
          {data.length === 0 && (
            <tr>
              <td colSpan={8} className="text-center py-8 text-gray-500">
                尚無資料，請先執行篩選
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
```

- [ ] **Step 4: Commit**

```bash
git add frontend/src/components/
git commit -m "feat: Sidebar, StepIndicator, StockTable components"
```

---

## Task 12: FilterPanel 元件

**Files:**
- Create: `frontend/src/components/FilterPanel.tsx`

- [ ] **Step 1: 實作 FilterPanel.tsx**

```tsx
// frontend/src/components/FilterPanel.tsx
import { useState } from 'react';
import type { ScreenerParams } from '../types/stock';

const DEFAULT_PARAMS: ScreenerParams = {
  min_eps_forecast: 0,
  min_gross_margin: 15,
  min_revenue_yoy: 0,
  max_pe: 40,
  foreign_days: 5,
  trust_days: 3,
  max_margin_ratio: 30,
  above_ma20: true,
  max_kd_k: 80,
};

interface Props {
  onSubmit: (params: ScreenerParams) => void;
  loading?: boolean;
}

function NumberInput({
  label, value, onChange, min, max, step = 1,
}: { label: string; value: number; onChange: (v: number) => void; min?: number; max?: number; step?: number }) {
  return (
    <div className="flex flex-col gap-1">
      <label className="text-xs text-gray-400">{label}</label>
      <input
        type="number"
        value={value}
        onChange={e => onChange(Number(e.target.value))}
        min={min}
        max={max}
        step={step}
        className="bg-bg border border-border rounded px-2 py-1 text-sm text-white w-24 focus:border-accent outline-none"
      />
    </div>
  );
}

export function FilterPanel({ onSubmit, loading }: Props) {
  const [params, setParams] = useState<ScreenerParams>(DEFAULT_PARAMS);
  const [openStep, setOpenStep] = useState<1 | 2 | 3 | null>(1);

  const set = (key: keyof ScreenerParams) => (v: number | boolean) =>
    setParams(prev => ({ ...prev, [key]: v }));

  const StepHeader = ({ step, label }: { step: 1 | 2 | 3; label: string }) => (
    <button
      className="w-full flex items-center justify-between py-2 text-sm font-medium text-left"
      onClick={() => setOpenStep(openStep === step ? null : step)}
    >
      <span>{label}</span>
      <span className="text-gray-500">{openStep === step ? '▲' : '▼'}</span>
    </button>
  );

  return (
    <div className="bg-surface border border-border rounded-lg p-4">
      <StepHeader step={1} label="▸ Step 1：基本面條件" />
      {openStep === 1 && (
        <div className="flex gap-4 flex-wrap pb-3 border-b border-border">
          <NumberInput label="預估EPS ≥" value={params.min_eps_forecast} onChange={set('min_eps_forecast')} min={0} step={0.5} />
          <NumberInput label="毛利率 ≥ (%)" value={params.min_gross_margin} onChange={set('min_gross_margin')} min={0} max={100} step={1} />
          <NumberInput label="YoY營收 ≥ (%)" value={params.min_revenue_yoy} onChange={set('min_revenue_yoy')} step={1} />
          <NumberInput label="PE ≤" value={params.max_pe} onChange={set('max_pe')} min={1} max={200} step={1} />
        </div>
      )}

      <StepHeader step={2} label="▸ Step 2：籌碼面條件" />
      {openStep === 2 && (
        <div className="flex gap-4 flex-wrap pb-3 border-b border-border">
          <NumberInput label="外資連買(天)" value={params.foreign_days} onChange={set('foreign_days')} min={0} max={20} />
          <NumberInput label="投信連買(天)" value={params.trust_days} onChange={set('trust_days')} min={0} max={20} />
          <NumberInput label="券資比 ≤ (%)" value={params.max_margin_ratio} onChange={set('max_margin_ratio')} min={0} max={100} />
        </div>
      )}

      <StepHeader step={3} label="▸ Step 3：技術面條件" />
      {openStep === 3 && (
        <div className="flex gap-4 flex-wrap pb-3 border-b border-border">
          <div className="flex flex-col gap-1">
            <label className="text-xs text-gray-400">需站上月線(MA20)</label>
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={params.above_ma20}
                onChange={e => set('above_ma20')(e.target.checked)}
                className="accent-accent"
              />
              <span className="text-sm">{params.above_ma20 ? '是' : '否'}</span>
            </label>
          </div>
          <NumberInput label="KD K值 ≤" value={params.max_kd_k} onChange={set('max_kd_k')} min={0} max={100} />
        </div>
      )}

      <div className="mt-3">
        <button
          onClick={() => onSubmit(params)}
          disabled={loading}
          className="bg-accent text-white px-6 py-2 rounded-md text-sm hover:opacity-90 disabled:opacity-50 transition-opacity"
        >
          {loading ? '篩選中...' : '🔍 執行篩選'}
        </button>
      </div>
    </div>
  );
}
```

- [ ] **Step 2: Commit**

```bash
git add frontend/src/components/FilterPanel.tsx
git commit -m "feat: FilterPanel with three-step accordion UI"
```

---

## Task 13: Scanner 頁面

**Files:**
- Create: `frontend/src/pages/Scanner.tsx`

- [ ] **Step 1: 實作 Scanner.tsx**

```tsx
// frontend/src/pages/Scanner.tsx
import { useState } from 'react';
import { FilterPanel } from '../components/FilterPanel';
import { StepIndicator } from '../components/StepIndicator';
import { StockTable } from '../components/StockTable';
import { screenerApi, watchlistApi } from '../api/client';
import type { ScreenerParams, ScreenerResult } from '../types/stock';

export function Scanner() {
  const [result, setResult] = useState<ScreenerResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (params: ScreenerParams) => {
    setLoading(true);
    setError(null);
    try {
      const data = await screenerApi.run(params);
      setResult(data);
    } catch (e) {
      setError('篩選失敗，請確認後端服務是否啟動');
    } finally {
      setLoading(false);
    }
  };

  const handleAddWatchlist = async (symbol: string) => {
    try {
      await watchlistApi.add(symbol);
      alert(`${symbol} 已加入觀察清單`);
    } catch {
      alert('加入失敗（可能已存在）');
    }
  };

  return (
    <div className="flex-1 p-6 overflow-auto">
      <h1 className="text-lg font-bold text-white mb-4">🔍 全市場掃描</h1>

      <FilterPanel onSubmit={handleSubmit} loading={loading} />

      {result && (
        <div className="mt-4 flex flex-col gap-3">
          <StepIndicator
            step1Count={result.step1_count}
            step2Count={result.step2_count}
            step3Count={result.step3_count}
          />
          <div className="bg-surface border border-border rounded-lg overflow-hidden">
            <StockTable data={result.results} onAddWatchlist={handleAddWatchlist} />
          </div>
        </div>
      )}

      {error && (
        <div className="mt-4 text-red-400 bg-red-400/10 border border-red-400/20 rounded-lg p-3 text-sm">
          {error}
        </div>
      )}
    </div>
  );
}
```

- [ ] **Step 2: Commit**

```bash
git add frontend/src/pages/Scanner.tsx
git commit -m "feat: Scanner page with filter, step indicator, and results table"
```

---

## Task 14: Watchlist 頁面

**Files:**
- Create: `frontend/src/pages/Watchlist.tsx`

- [ ] **Step 1: 實作 Watchlist.tsx**

```tsx
// frontend/src/pages/Watchlist.tsx
import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { watchlistApi } from '../api/client';
import type { WatchlistItem } from '../types/stock';

export function Watchlist() {
  const [items, setItems] = useState<WatchlistItem[]>([]);
  const [loading, setLoading] = useState(true);
  const navigate = useNavigate();

  const load = async () => {
    setLoading(true);
    try {
      const data = await watchlistApi.get();
      setItems(data);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const handleRemove = async (symbol: string) => {
    if (!confirm(`確定移除 ${symbol}？`)) return;
    await watchlistApi.remove(symbol);
    setItems(prev => prev.filter(i => i.symbol !== symbol));
  };

  return (
    <div className="flex-1 p-6 overflow-auto">
      <h1 className="text-lg font-bold text-white mb-4">⭐ 觀察清單</h1>

      {loading ? (
        <div className="text-gray-400 text-sm">載入中...</div>
      ) : items.length === 0 ? (
        <div className="text-gray-500 text-sm mt-8 text-center">
          觀察清單為空，請從掃描頁加入股票
        </div>
      ) : (
        <div className="bg-surface border border-border rounded-lg overflow-hidden">
          <table className="w-full text-sm">
            <thead>
              <tr className="bg-border text-gray-400 text-xs">
                <th className="px-4 py-2 text-left">代號</th>
                <th className="px-4 py-2 text-left">備註</th>
                <th className="px-4 py-2 text-left">加入時間</th>
                <th className="px-4 py-2 text-left">操作</th>
              </tr>
            </thead>
            <tbody>
              {items.map(item => (
                <tr key={item.symbol} className="border-t border-border hover:bg-border/50 transition-colors">
                  <td className="px-4 py-2">
                    <button
                      className="text-accent hover:underline font-mono"
                      onClick={() => navigate(`/stock/${item.symbol}`)}
                    >
                      {item.symbol}
                    </button>
                  </td>
                  <td className="px-4 py-2 text-gray-400">{item.note || '-'}</td>
                  <td className="px-4 py-2 text-gray-400 text-xs">
                    {new Date(item.added_at).toLocaleDateString('zh-TW')}
                  </td>
                  <td className="px-4 py-2">
                    <button
                      className="text-xs text-red-400 hover:text-red-300 border border-red-400/30 px-2 py-0.5 rounded"
                      onClick={() => handleRemove(item.symbol)}
                    >
                      移除
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
```

- [ ] **Step 2: Commit**

```bash
git add frontend/src/pages/Watchlist.tsx
git commit -m "feat: Watchlist page with remove and navigation"
```

---

## Task 15: ChartPanel + MetricCards + StockDetail 頁面

**Files:**
- Create: `frontend/src/components/ChartPanel.tsx`
- Create: `frontend/src/components/MetricCards.tsx`
- Create: `frontend/src/pages/StockDetail.tsx`
- Modify: `frontend/src/App.tsx`

- [ ] **Step 1: 實作 ChartPanel.tsx**

```tsx
// frontend/src/components/ChartPanel.tsx
import { useEffect, useRef, useState } from 'react';
import { createChart, ColorType } from 'lightweight-charts';
import type { ChartData } from '../types/stock';

type Indicator = 'kd' | 'rsi' | 'macd';

interface Props { data: ChartData }

export function ChartPanel({ data }: Props) {
  const chartRef = useRef<HTMLDivElement>(null);
  const [activeIndicator, setActiveIndicator] = useState<Indicator>('kd');

  useEffect(() => {
    if (!chartRef.current || data.candles.length === 0) return;

    const chart = createChart(chartRef.current, {
      layout: {
        background: { type: ColorType.Solid, color: '#1a1a2e' },
        textColor: '#888',
      },
      grid: { vertLines: { color: '#2a2a4a' }, horzLines: { color: '#2a2a4a' } },
      width: chartRef.current.clientWidth,
      height: 300,
    });

    const candleSeries = chart.addCandlestickSeries({
      upColor: '#50fa7b', downColor: '#ff5555',
      borderUpColor: '#50fa7b', borderDownColor: '#ff5555',
      wickUpColor: '#50fa7b', wickDownColor: '#ff5555',
    });

    candleSeries.setData(
      data.candles.map(c => ({
        time: c.date as any,
        open: c.open, high: c.high, low: c.low, close: c.close,
      }))
    );

    const ma20Series = chart.addLineSeries({ color: '#7c83fd', lineWidth: 1 });
    ma20Series.setData(
      data.indicators
        .filter(i => i.ma20 != null)
        .map(i => ({ time: i.date as any, value: i.ma20! }))
    );

    chart.timeScale().fitContent();
    return () => chart.remove();
  }, [data, activeIndicator]);

  return (
    <div className="bg-surface border border-border rounded-lg p-4">
      <div ref={chartRef} className="w-full" />
      <div className="flex gap-2 mt-3">
        {(['kd', 'rsi', 'macd'] as Indicator[]).map(ind => (
          <button
            key={ind}
            onClick={() => setActiveIndicator(ind)}
            className={`text-xs px-3 py-1 rounded-md transition-colors ${
              activeIndicator === ind
                ? 'bg-accent text-white'
                : 'bg-border text-gray-400 hover:text-white'
            }`}
          >
            {ind.toUpperCase()}
          </button>
        ))}
      </div>
    </div>
  );
}
```

- [ ] **Step 2: 實作 MetricCards.tsx**

```tsx
// frontend/src/components/MetricCards.tsx
import type { StockDetail } from '../types/stock';

interface Props { stock: StockDetail }

const Row = ({ label, value, color }: { label: string; value: string; color?: string }) => (
  <div className="flex justify-between items-center text-xs">
    <span className="text-gray-400">{label}</span>
    <span className={color || 'text-white'}>{value}</span>
  </div>
);

const fmt = (v: number | null, digits = 1) => v == null ? '-' : v.toFixed(digits);
const pct = (v: number | null) => v == null ? '-' : `${v >= 0 ? '+' : ''}${v.toFixed(1)}%`;
const color = (v: number | null) => v == null ? '' : v >= 0 ? 'text-green-400' : 'text-red-400';

export function MetricCards({ stock }: Props) {
  return (
    <div className="flex flex-col gap-3">
      <div className="bg-surface border border-border rounded-lg p-3">
        <div className="text-accent text-xs font-bold mb-2">📊 基本面</div>
        <div className="flex flex-col gap-1.5">
          <Row label="預估EPS" value={`${fmt(stock.eps_forecast)}元`} color="text-green-400" />
          <Row label="本益比" value={`${fmt(stock.pe)}x`} />
          <Row label="毛利率" value={`${fmt(stock.gross_margin)}%`} color="text-green-400" />
          <Row label="YoY營收" value={pct(stock.revenue_yoy)} color={color(stock.revenue_yoy)} />
        </div>
      </div>
      <div className="bg-surface border border-border rounded-lg p-3">
        <div className="text-yellow-400 text-xs font-bold mb-2">🏦 籌碼面</div>
        <div className="flex flex-col gap-1.5">
          <Row label="外資(5日)" value={`${(stock.foreign_net_5d || 0).toLocaleString()}張`} color={color(stock.foreign_net_5d)} />
          <Row label="投信(5日)" value={`${(stock.trust_net_5d || 0).toLocaleString()}張`} color={color(stock.trust_net_5d)} />
          <Row label="融資餘額" value={stock.margin_balance?.toLocaleString() ?? '-'} />
          <Row label="券資比" value={`${fmt(stock.margin_ratio)}%`} />
        </div>
      </div>
      <div className="bg-surface border border-border rounded-lg p-3">
        <div className="text-green-400 text-xs font-bold mb-2">📈 技術面</div>
        <div className="flex flex-col gap-1.5">
          <Row label="站上月線" value={stock.above_ma20 ? '✓' : '✗'} color={stock.above_ma20 ? 'text-green-400' : 'text-red-400'} />
          <Row label="KD K值" value={fmt(stock.kd_k)} />
          <Row label="RSI(14)" value={fmt(stock.rsi14)} />
        </div>
      </div>
    </div>
  );
}
```

- [ ] **Step 3: 實作 StockDetail.tsx**

```tsx
// frontend/src/pages/StockDetail.tsx
import { useEffect, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { stocksApi } from '../api/client';
import { ChartPanel } from '../components/ChartPanel';
import { MetricCards } from '../components/MetricCards';
import type { StockDetail as StockDetailType, ChartData } from '../types/stock';

export function StockDetail() {
  const { symbol } = useParams<{ symbol: string }>();
  const navigate = useNavigate();
  const [stock, setStock] = useState<StockDetailType | null>(null);
  const [chart, setChart] = useState<ChartData | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!symbol) return;
    setLoading(true);
    Promise.all([
      stocksApi.getDetail(symbol),
      stocksApi.getChart(symbol),
    ]).then(([s, c]) => {
      setStock(s);
      setChart(c);
    }).finally(() => setLoading(false));
  }, [symbol]);

  if (loading) return <div className="flex-1 p-6 text-gray-400">載入中...</div>;
  if (!stock) return <div className="flex-1 p-6 text-red-400">找不到 {symbol}</div>;

  return (
    <div className="flex-1 p-6 overflow-auto">
      <div className="flex items-center gap-3 mb-4">
        <button onClick={() => navigate(-1)} className="text-gray-400 hover:text-white text-sm">← 返回</button>
        <h1 className="text-lg font-bold text-white">
          <span className="text-accent font-mono">{stock.symbol}</span> {stock.name}
        </h1>
        <span className="text-2xl font-bold text-white ml-2">
          {stock.price?.toLocaleString() ?? '-'}
        </span>
        <a
          href={`https://finance.yahoo.com/quote/${symbol}.TW`}
          target="_blank"
          rel="noreferrer"
          className="ml-auto text-xs text-gray-400 hover:text-accent border border-border px-2 py-1 rounded"
        >
          Yahoo Finance ↗
        </a>
      </div>

      <div className="flex gap-4">
        <div className="flex-1 min-w-0">
          {chart && <ChartPanel data={chart} />}
        </div>
        <div className="w-52 flex-shrink-0">
          <MetricCards stock={stock} />
        </div>
      </div>
    </div>
  );
}
```

- [ ] **Step 4: 實作 App.tsx**

```tsx
// frontend/src/App.tsx
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { Sidebar } from './components/Sidebar';
import { Scanner } from './pages/Scanner';
import { Watchlist } from './pages/Watchlist';
import { StockDetail } from './pages/StockDetail';

export default function App() {
  return (
    <BrowserRouter>
      <div className="flex min-h-screen bg-bg">
        <Sidebar />
        <main className="flex-1 overflow-hidden">
          <Routes>
            <Route path="/" element={<Navigate to="/scanner" replace />} />
            <Route path="/scanner" element={<Scanner />} />
            <Route path="/watchlist" element={<Watchlist />} />
            <Route path="/stock/:symbol" element={<StockDetail />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  );
}
```

- [ ] **Step 5: 啟動前後端確認整體運作**

```bash
# Terminal 1 — 後端
cd /Users/lyon/Documents/vscode/stock-screener/backend
source venv/bin/activate
uvicorn backend.main:app --reload --port 8000

# Terminal 2 — 前端
cd /Users/lyon/Documents/vscode/stock-screener/frontend
npm run dev
```

開瀏覽器到 `http://localhost:5173`，確認：
1. 左側導覽列可以切換「掃描」/「觀察清單」
2. 掃描頁可展開三步驟條件面板
3. 觀察清單頁正常顯示（空清單提示）
4. 手動刷新按鈕可以點擊

- [ ] **Step 6: Commit**

```bash
cd /Users/lyon/Documents/vscode/stock-screener
git add frontend/
git commit -m "feat: ChartPanel, MetricCards, StockDetail page, and App router"
```

---

## Task 16: .gitignore & 最終確認

**Files:**
- Create: `.gitignore`

- [ ] **Step 1: 建立 .gitignore**

```
# backend
backend/venv/
backend/__pycache__/
backend/*.db
backend/.env
backend/**/__pycache__/

# frontend
frontend/node_modules/
frontend/dist/

# project
.superpowers/
*.pyc
.DS_Store
```

- [ ] **Step 2: 執行完整測試套件**

```bash
cd backend
source venv/bin/activate
pytest tests/ -v
```

Expected: 全部 PASSED，無 FAILED。

- [ ] **Step 3: 確認 API 文件完整**

開瀏覽器到 `http://localhost:8000/docs`，確認以下 endpoints 全部存在：
- `POST /screener/run`
- `GET /stocks/{symbol}`
- `GET /stocks/{symbol}/chart`
- `GET /watchlist/`
- `POST /watchlist/`
- `DELETE /watchlist/{symbol}`
- `POST /sync/trigger`
- `GET /sync/status`

- [ ] **Step 4: 最終 commit**

```bash
cd /Users/lyon/Documents/vscode/stock-screener
git add .gitignore
git commit -m "chore: add gitignore and finalize project"
```

---

## 啟動備忘

```bash
# 後端
cd /Users/lyon/Documents/vscode/stock-screener/backend
source venv/bin/activate
uvicorn backend.main:app --reload --port 8000

# 前端
cd /Users/lyon/Documents/vscode/stock-screener/frontend
npm run dev
```

首次使用前需先同步資料（在 Swagger 或點「手動刷新」）：
1. `POST /sync/trigger` 抓取最新收盤價與籌碼
2. 等待幾分鐘後執行掃描
