"""Treemap 聚合 services — pure functions, no HTTP / no global state."""
from datetime import date
from sqlalchemy import text as sa_text
from sqlalchemy.orm import Session


def latest_trading_day(db: Session) -> date:
    """`stock_prices` 表最新一筆 date。"""
    row = db.execute(
        sa_text("SELECT MAX(date) FROM stock_prices")
    ).first()
    if not row or not row[0]:
        raise ValueError("stock_prices 無資料")
    val = row[0]
    # SQLite 走 ISO 字串，需要轉 date
    return val if isinstance(val, date) else date.fromisoformat(str(val))


_PERIOD_OFFSETS = {
    "1d": 1,
    "1w": 5,
    "1m": 20,
    "3m": 60,
    "1y": 252,
}


def period_start(period: str, end_date: date, db: Session) -> date:
    """根據 period code 回傳「起算交易日」。

    交易日定義：`SELECT DISTINCT date FROM stock_prices`。
    ytd → 當年第一個交易日；其他 → end_date 之前的第 N 個交易日。
    """
    if period == "ytd":
        row = db.execute(
            sa_text(
                "SELECT MIN(date) FROM stock_prices "
                "WHERE date >= :y0101 AND date <= :e"
            ),
            {"y0101": date(end_date.year, 1, 1), "e": end_date},
        ).first()
        if not row or not row[0]:
            raise ValueError(f"當年 ({end_date.year}) 無交易日資料")
        val = row[0]
        return val if isinstance(val, date) else date.fromisoformat(str(val))

    n = _PERIOD_OFFSETS.get(period)
    if n is None:
        raise ValueError(
            f"未知 period: {period!r}（合法值: 1d/1w/1m/3m/ytd/1y）"
        )

    # 取 end_date 之前的第 N 個 distinct trading day。
    # 不含 end_date 本身（end_date 是「終點」、period_start 才是「起點」）。
    rows = db.execute(
        sa_text(
            "SELECT DISTINCT date FROM stock_prices "
            "WHERE date < :e ORDER BY date DESC LIMIT :n"
        ),
        {"e": end_date, "n": n},
    ).fetchall()
    if len(rows) < n:
        raise ValueError(
            f"資料不足以回推 {n} 個交易日（找到 {len(rows)} 個）"
        )
    val = rows[-1][0]
    return val if isinstance(val, date) else date.fromisoformat(str(val))
