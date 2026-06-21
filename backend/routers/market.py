"""市場聚合 API（Treemap 視覺化）。"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.services.treemap import (
    calc_treemap,
    latest_trading_day,
    period_start,
)

router = APIRouter(prefix="/market", tags=["market"])


@router.get("/treemap")
def get_treemap(
    period: str = Query("1d", description="1d / 1w / 1m / 3m / ytd / 1y"),
    min_members: int = Query(5, ge=1, description="tag 至少幾檔才回傳"),
    db: Session = Depends(get_db),
):
    """市場焦點熱力圖：依 tag 聚合市值加權漲跌幅。

    Response:
        {
          "period": "1d",
          "as_of": "2026-06-18",
          "tags": [ {tag, member_count, total_market_cap, return_pct, top_holdings}, ... ]
        }
    """
    try:
        end_date = latest_trading_day(db)
        start_date = period_start(period, end_date, db)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    tags = calc_treemap(
        start_date=start_date,
        end_date=end_date,
        min_members=min_members,
        db=db,
    )
    return {
        "period": period,
        "as_of": end_date.isoformat(),
        "tags": tags,
    }
