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


def calc_treemap(
    start_date: date,
    end_date: date,
    min_members: int,
    db: Session,
) -> list[dict]:
    """一個 SQL 拉所有 (tag, symbol, paid_capital, close_start, close_end) 列，
    Python 端按 tag 分組，市值加權聚合。

    回傳依 total_market_cap 由大到小排序的 list。每個 tag 結構：
        {
          "tag": str,
          "member_count": int,                  # 全部 tag 成員（含無 paid_capital）
          "total_market_cap": float,            # 億元
          "return_pct": float | None,           # 市值加權 % ；無有效成員 → None
          "top_holdings": [
              {"symbol", "name", "return_pct", "weight"},  # 最多 3 筆
          ],
        }
    無有效成員的 tag（全員缺資料）仍會回傳，但 total_market_cap=0、return_pct=None、top_holdings=[]。
    `min_members` 過濾以「member_count（全部成員）」為基準，符合 spec 用意。
    """
    rows = db.execute(
        sa_text(
            """
            SELECT
              st.tag,
              st.symbol,
              s.name,
              s.paid_capital,
              pe.close AS close_end,
              ps.close AS close_start
            FROM stock_tags st
            JOIN stocks s ON s.symbol = st.symbol
            LEFT JOIN stock_prices pe
              ON pe.symbol = st.symbol AND pe.date = :end_date
            LEFT JOIN stock_prices ps
              ON ps.symbol = st.symbol AND ps.date = :start_date
            """
        ),
        {"start_date": start_date, "end_date": end_date},
    ).fetchall()

    # tag → list of {symbol, name, paid_capital, close_end, close_start}
    by_tag: dict[str, list[dict]] = {}
    for r in rows:
        by_tag.setdefault(r[0], []).append({
            "symbol": r[1],
            "name": r[2],
            "paid_capital": r[3],
            "close_end": r[4],
            "close_start": r[5],
        })

    result: list[dict] = []
    for tag, members in by_tag.items():
        if len(members) < min_members:
            continue

        # 計算每個成員的 return_pct 與 market_cap_億元
        valid: list[dict] = []
        for m in members:
            cap, ce, cs = m["paid_capital"], m["close_end"], m["close_start"]
            if cap is None or ce is None or cs is None or cs <= 0:
                continue
            ret = (ce - cs) / cs * 100  # 百分比
            mcap = cap * ce / 10  # 億元
            valid.append({
                "symbol": m["symbol"],
                "name": m["name"],
                "return_pct": ret,
                "market_cap": mcap,
            })

        total_cap = sum(v["market_cap"] for v in valid)
        if total_cap > 0:
            weighted_ret = sum(
                v["return_pct"] * v["market_cap"] for v in valid
            ) / total_cap
        else:
            weighted_ret = None

        # top_holdings: 依 market_cap 由大到小取前 3
        valid_sorted = sorted(
            valid, key=lambda v: v["market_cap"], reverse=True
        )
        top = [
            {
                "symbol": v["symbol"],
                "name": v["name"],
                "return_pct": round(v["return_pct"], 4),
                "weight": (
                    round(v["market_cap"] / total_cap, 4)
                    if total_cap > 0 else 0.0
                ),
            }
            for v in valid_sorted[:3]
        ]

        result.append({
            "tag": tag,
            "member_count": len(members),
            "total_market_cap": round(total_cap, 4),
            "return_pct": (
                round(weighted_ret, 4) if weighted_ret is not None else None
            ),
            "top_holdings": top,
        })

    # 由大到小依 total_market_cap 排序
    result.sort(key=lambda r: r["total_market_cap"], reverse=True)
    return result


def list_tag_stocks(
    tag: str,
    start_date: date,
    end_date: date,
    db: Session,
) -> list[dict]:
    """回傳該 tag 下所有成員與漲跌幅，依市值由大到小排序。

    每筆: {symbol, name, close, return_pct, market_cap}
    market_cap 單位億元；缺 paid_capital → market_cap=None 排到最後。
    """
    rows = db.execute(
        sa_text(
            """
            SELECT
              st.symbol,
              s.name,
              s.paid_capital,
              pe.close AS close_end,
              ps.close AS close_start
            FROM stock_tags st
            JOIN stocks s ON s.symbol = st.symbol
            LEFT JOIN stock_prices pe
              ON pe.symbol = st.symbol AND pe.date = :end_date
            LEFT JOIN stock_prices ps
              ON ps.symbol = st.symbol AND ps.date = :start_date
            WHERE st.tag = :tag
            """
        ),
        {"tag": tag, "start_date": start_date, "end_date": end_date},
    ).fetchall()

    out: list[dict] = []
    for symbol, name, cap, close_end, close_start in rows:
        ret = None
        if close_end is not None and close_start is not None and close_start > 0:
            ret = (close_end - close_start) / close_start * 100
        mcap = None
        if cap is not None and close_end is not None:
            mcap = cap * close_end / 10
        out.append({
            "symbol": symbol,
            "name": name,
            "close": close_end,
            "return_pct": round(ret, 4) if ret is not None else None,
            "market_cap": round(mcap, 4) if mcap is not None else None,
        })

    # 市值由大到小排序；None 排到最後
    out.sort(key=lambda r: (r["market_cap"] is None, -(r["market_cap"] or 0)))
    return out
