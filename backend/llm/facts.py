# backend/llm/facts.py
"""撈取 LLM 事實層 input。所有資料來自 stocks / fundamentals / chips / stock_supply_chain。"""
from __future__ import annotations

from typing import Optional

from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.models import Stock, Fundamental, Chip, StockSupplyChain


def gather_facts(db: Session, symbol: str) -> Optional[dict]:
    stock = db.query(Stock).filter_by(symbol=symbol).first()
    if stock is None:
        return None

    latest_fund = (
        db.query(Fundamental)
        .filter(Fundamental.symbol == symbol)
        .filter(Fundamental.revenue_yoy.isnot(None))
        .order_by(desc(Fundamental.period))
        .first()
    )
    latest_revenue_yoy = latest_fund.revenue_yoy if latest_fund else None

    facts = {
        "symbol": stock.symbol,
        "name": stock.name,
        "industry": stock.industry,
        "market": stock.market,
        "latest_revenue_yoy": latest_revenue_yoy,
        "foreign_buy_streak": _foreign_buy_streak(db, symbol),
    }

    sc = db.query(StockSupplyChain).filter_by(symbol=symbol).first()
    if sc:
        if sc.one_liner:
            facts["one_liner"] = sc.one_liner
        if sc.tags:
            facts["tags"] = sc.tags
        if sc.upstream:
            facts["upstream"] = sc.upstream
        if sc.midstream:
            facts["midstream"] = sc.midstream
        if sc.downstream:
            facts["downstream"] = sc.downstream

    return facts


def _foreign_buy_streak(db: Session, symbol: str) -> int:
    rows = (
        db.query(Chip.foreign_net)
        .filter(Chip.symbol == symbol)
        .order_by(desc(Chip.date))
        .limit(30)
        .all()
    )
    streak = 0
    for (net,) in rows:
        if net is not None and net > 0:
            streak += 1
        else:
            break
    return streak
