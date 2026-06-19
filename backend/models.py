# backend/models.py
from datetime import datetime, date, timezone
from typing import Optional
from sqlalchemy import JSON, Index, String, Float, Integer, Date, DateTime, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from backend.database import Base

class Stock(Base):
    __tablename__ = "stocks"
    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(10), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    market: Mapped[Optional[str]] = mapped_column(String(10))
    industry: Mapped[Optional[str]] = mapped_column(String(50))
    listing_date: Mapped[Optional[str]] = mapped_column(String(10))
    founding_date: Mapped[Optional[str]] = mapped_column(String(10))
    chairman: Mapped[Optional[str]] = mapped_column(String(50))
    ceo: Mapped[Optional[str]] = mapped_column(String(50))
    spokesperson: Mapped[Optional[str]] = mapped_column(String(50))
    phone: Mapped[Optional[str]] = mapped_column(String(20))
    address: Mapped[Optional[str]] = mapped_column(String(200))
    paid_capital: Mapped[Optional[float]] = mapped_column(Float)
    website: Mapped[Optional[str]] = mapped_column(String(200))
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    tags_locked: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    @property
    def is_etf(self) -> bool:
        return self.symbol.startswith("00")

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
    dividend_yield: Mapped[Optional[float]] = mapped_column(Float)
    pb_ratio: Mapped[Optional[float]] = mapped_column(Float)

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
    __table_args__ = (UniqueConstraint("symbol", "owner"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(10), nullable=False)
    owner: Mapped[str] = mapped_column(String(50), nullable=False, default="預設")
    note: Mapped[Optional[str]] = mapped_column(Text)
    added_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))

class SyncLog(Base):
    __tablename__ = "sync_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    sync_type: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    records: Mapped[Optional[int]] = mapped_column(Integer)
    error_msg: Mapped[Optional[str]] = mapped_column(Text)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime)


class CalendarEvent(Base):
    __tablename__ = "calendar_events"
    __table_args__ = (UniqueConstraint("event_date", "event_type", "symbol"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    event_date: Mapped[date] = mapped_column(Date, nullable=False)
    event_type: Mapped[str] = mapped_column(String(20), nullable=False)
    symbol: Mapped[str] = mapped_column(String(12), nullable=False)
    name: Mapped[str] = mapped_column(String(40), nullable=False)
    kind: Mapped[Optional[str]] = mapped_column(String(10))
    cash: Mapped[Optional[float]] = mapped_column(Float)
    stock: Mapped[Optional[float]] = mapped_column(Float)
    pay_date: Mapped[Optional[date]] = mapped_column(Date)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AnalystRating(Base):
    __tablename__ = "analyst_ratings"
    __table_args__ = (UniqueConstraint("rating_date", "symbol", "analyst_source"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    rating_date: Mapped[date] = mapped_column(Date, nullable=False)
    symbol: Mapped[str] = mapped_column(String(10), nullable=False)
    analyst_source: Mapped[str] = mapped_column(String(20), nullable=False, default="Factset")
    action: Mapped[Optional[str]] = mapped_column(String(10))
    old_rating: Mapped[Optional[str]] = mapped_column(String(20))
    new_rating: Mapped[Optional[str]] = mapped_column(String(20))
    old_target: Mapped[Optional[float]] = mapped_column(Float)
    new_target: Mapped[Optional[float]] = mapped_column(Float)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class StockSupplyChain(Base):
    __tablename__ = "stock_supply_chain"
    symbol: Mapped[str] = mapped_column(String(10), primary_key=True)
    asset_type: Mapped[str] = mapped_column(String(10), nullable=False)
    one_liner: Mapped[Optional[str]] = mapped_column(Text)
    tags: Mapped[Optional[list]] = mapped_column(JSON)
    upstream: Mapped[Optional[list]] = mapped_column(JSON)
    midstream: Mapped[Optional[list]] = mapped_column(JSON)
    downstream: Mapped[Optional[list]] = mapped_column(JSON)
    holdings: Mapped[Optional[list]] = mapped_column(JSON)
    competitive_advantage: Mapped[Optional[str]] = mapped_column(Text)
    investment_thesis: Mapped[Optional[str]] = mapped_column(Text)
    risk_factor: Mapped[Optional[str]] = mapped_column(Text)
    generated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    model_version: Mapped[Optional[str]] = mapped_column(String(50))


class StockTag(Base):
    __tablename__ = "stock_tags"
    __table_args__ = (
        UniqueConstraint("symbol", "tag"),
        Index("idx_stock_tags_tag", "tag"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(10), nullable=False)
    tag: Mapped[str] = mapped_column(String(50), nullable=False)
    source: Mapped[str] = mapped_column(String(10), nullable=False, default="llm")
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime)


class TagAlias(Base):
    __tablename__ = "tag_aliases"
    alias: Mapped[str] = mapped_column(String(50), primary_key=True)
    canonical: Mapped[str] = mapped_column(String(50), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
