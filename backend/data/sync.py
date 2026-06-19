# backend/data/sync.py
import time
from datetime import datetime, date, timedelta
from sqlalchemy.orm import Session
from sqlalchemy.dialects.sqlite import insert
from backend.models import Stock, StockPrice, Chip, Fundamental, SyncLog
from backend.data.fetcher_cnyes import fetch_analyst_ratings, fetch_analyst_ratings_range
from backend.data.fetcher_twse import (
    fetch_all_prices_today,
    fetch_otc_prices_today,
    fetch_otc_stock_list,
    fetch_prices_history,
    fetch_chips_today,
    fetch_otc_chips_today,
    fetch_otc_pe_today,
    fetch_otc_sector_map,
    fetch_margin_today,
    fetch_otc_margin_today,
    _fetch_otc_margin_for_date,
    fetch_pe_today,
    fetch_sector_map,
    fetch_stock_list,
    fetch_revenue_monthly_all,
    fetch_quarterly_financials_all,
    fetch_company_info,
    fetch_tpex_company_info,
)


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
    for attempt in range(4):
        try:
            db.commit()
            return
        except Exception:
            if attempt == 3:
                db.rollback()
                return
            db.rollback()
            time.sleep(1 + attempt)


def _upsert_prices(db: Session, records: list[dict]) -> int:
    count = 0
    for r in records:
        if r.get("close") is None:
            continue
        stmt = insert(StockPrice).values(**r)
        stmt = stmt.on_conflict_do_update(
            index_elements=["symbol", "date"],
            set_={k: r[k] for k in ("open", "high", "low", "close", "volume")},
        )
        db.execute(stmt)
        count += 1
    return count


def sync_stock_list(db: Session) -> int:
    started = datetime.utcnow()
    try:
        stocks = fetch_stock_list() + fetch_otc_stock_list()
        count = 0
        for s in stocks:
            stmt = insert(Stock).values(**s, updated_at=datetime.utcnow())
            stmt = stmt.on_conflict_do_update(
                index_elements=["symbol"],
                set_={"name": s["name"], "market": s["market"], "updated_at": datetime.utcnow()},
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


def sync_prices(db: Session, symbols: list[str] = None, days: int = None) -> int:
    """
    預設：一次抓今日全市場收盤價（1 個 TWSE API call）。
    傳入 symbols 時：抓指定股票的歷史 2 個月資料。
    """
    started = datetime.utcnow()
    try:
        if symbols is None:
            actual_today = date.today()

            # 週末直接跳過
            if actual_today.weekday() >= 5:
                _log(db, "prices", "skipped", 0, error="weekend", started_at=started)
                return 0

            # 上市 + 上櫃今日收盤，各 1 次 API call
            records = fetch_all_prices_today() + fetch_otc_prices_today()
            traded_symbols = {r["symbol"] for r in records}

            # API 回傳的日期不是今天 → 今日休市（國定假日、颱風假等），跳過
            if not records or records[0]["date"] != actual_today:
                _log(db, "prices", "skipped", 0, error="market_closed", started_at=started)
                return 0

            if traded_symbols:
                today = records[0]["date"]  # 以實際回傳日期為準
                all_symbols = [s.symbol for s in db.query(Stock).all()]
                for sym in all_symbols:
                    if sym in traded_symbols:
                        continue
                    prev = (
                        db.query(StockPrice)
                        .filter_by(symbol=sym)
                        .order_by(StockPrice.date.desc())
                        .first()
                    )
                    if not prev or prev.close is None or prev.date >= today:
                        continue
                    # TWSE/OTC 未回傳此 symbol → 先向 FinMind 查詢今日資料
                    try:
                        history = fetch_prices_history(sym, months=1)
                        today_rec = next((r for r in history if r["date"] == today), None)
                        if today_rec and today_rec.get("volume", 0) > 0:
                            records.append(today_rec)
                            continue
                    except Exception:
                        pass
                    # FinMind 也無今日資料（真的無成交）→ 沿用前一日收盤，volume=0
                    records.append({
                        "symbol": sym,
                        "date": today,
                        "open": prev.close,
                        "high": prev.close,
                        "low": prev.close,
                        "close": prev.close,
                        "volume": 0,
                    })

            count = _upsert_prices(db, records)
            db.commit()
            _log(db, "prices", "success", count, started_at=started)
            return count
        else:
            count = 0
            errors = 0
            for symbol in symbols:
                try:
                    records = fetch_prices_history(symbol, months=2)
                    count += _upsert_prices(db, records)
                except Exception:
                    errors += 1
            db.commit()
            status = "success" if errors == 0 else "partial"
            _log(db, "prices", status, count, started_at=started)
            return count
    except Exception as e:
        db.rollback()
        _log(db, "prices", "failed", error=str(e), started_at=started)
        return 0


def sync_chips(db: Session, symbols: list[str] = None, days: int = None) -> int:
    """
    預設：一次抓今日全市場三大法人（TWSE + OTC 各一次 API call）。
    """
    started = datetime.utcnow()
    try:
        records = fetch_chips_today() + fetch_otc_chips_today()
        if symbols is not None:
            symbol_set = set(symbols)
            records = [r for r in records if r["symbol"] in symbol_set]
        count = 0
        for r in records:
            stmt = insert(Chip).values(**r)
            stmt = stmt.on_conflict_do_update(
                index_elements=["symbol", "date"],
                set_={k: r[k] for k in r if k not in ("symbol", "date")},
            )
            db.execute(stmt)
            count += 1
        db.commit()
        _log(db, "chips", "success", count, started_at=started)
        return count
    except Exception as e:
        db.rollback()
        _log(db, "chips", "failed", error=str(e), started_at=started)
        return 0


def sync_margin(db: Session) -> int:
    """TWSE MI_MARGN + TPEx margin_result：一次取得上市+上櫃融資餘額、融券餘額，upsert 進 chips 表。"""
    started = datetime.utcnow()
    try:
        records = fetch_margin_today() + fetch_otc_margin_today()
        count = 0
        for r in records:
            stmt = insert(Chip).values(**r)
            stmt = stmt.on_conflict_do_update(
                index_elements=["symbol", "date"],
                set_={k: r[k] for k in ("margin_balance", "short_balance", "margin_ratio")},
            )
            db.execute(stmt)
            count += 1
        db.commit()
        _log(db, "margin", "success", count, started_at=started)
        return count
    except Exception as e:
        db.rollback()
        _log(db, "margin", "failed", error=str(e), started_at=started)
        return 0


def sync_otc_margin_history(db: Session, days: int = 30) -> int:
    """補齊上櫃股票最近 N 個日曆日的融資融券歷史資料（TPEx POST API，逐日回補）。"""
    started = datetime.utcnow()
    count = 0
    errors = 0
    seen_dates: set = set()

    for offset in range(1, days + 1):
        d = date.today() - timedelta(days=offset)
        if d.weekday() >= 5:  # 跳過週末
            continue
        records = _fetch_otc_margin_for_date(d)
        if not records:
            errors += 1
            continue
        trade_date = records[0]["date"]
        if trade_date in seen_dates:
            continue
        seen_dates.add(trade_date)
        for r in records:
            stmt = insert(Chip).values(**r)
            stmt = stmt.on_conflict_do_update(
                index_elements=["symbol", "date"],
                set_={k: r[k] for k in ("margin_balance", "short_balance", "margin_ratio")},
            )
            db.execute(stmt)
            count += 1
        db.commit()

    status = "success" if errors == 0 else "partial"
    _log(db, "otc_margin_history", status, count, started_at=started)
    return count


def sync_pe(db: Session) -> int:
    """
    TWSE BWIBBU_ALL + TPEx pera_result：一次取得上市+上櫃 PE/殖利率/PB。
    EPS = 最新收盤價 / PE，period = 今日日期。
    """
    started = datetime.utcnow()
    try:
        pe_data = fetch_pe_today() + fetch_otc_pe_today()
        if not pe_data:
            _log(db, "pe", "skipped", 0, error="no data (market closed?)", started_at=started)
            return 0
        # 用股價最新交易日，避免假日/週六寫入錯誤日期
        from sqlalchemy import text as sa_text2
        latest_price_date = db.execute(sa_text2("SELECT MAX(date) FROM stock_prices")).scalar()
        today_str = latest_price_date if latest_price_date else date.today().isoformat()

        # 取得最新股價 map
        from sqlalchemy import text as sa_text
        rows = db.execute(
            sa_text(
                "SELECT sp.symbol, sp.close FROM stock_prices sp "
                "INNER JOIN (SELECT symbol, MAX(date) as md FROM stock_prices GROUP BY symbol) latest "
                "ON sp.symbol = latest.symbol AND sp.date = latest.md"
            )
        ).fetchall()
        price_map = {r[0]: r[1] for r in rows}

        count = 0
        for row in pe_data:
            sym = row["symbol"]
            pe = row["pe"]
            price = price_map.get(sym)
            dy = row.get("dividend_yield")
            pb = row.get("pb")

            # EPS 只在 PE 有效時才算，殖利率/PB 不依賴 PE
            eps = None
            if pe and price and pe > 0:
                eps = round(price / pe, 2)

            # 三個欄位全空就不存
            if eps is None and dy is None and pb is None:
                continue

            record = {
                "symbol": sym,
                "period": today_str,
                "dividend_yield": dy,
                "pb_ratio": pb,
            }
            if eps is not None:
                record["eps"] = eps
                record["eps_forecast"] = eps

            stmt = insert(Fundamental).values(**record)
            update_set = {"dividend_yield": dy, "pb_ratio": pb}
            if eps is not None:
                update_set["eps"] = eps
                update_set["eps_forecast"] = eps
            stmt = stmt.on_conflict_do_update(
                index_elements=["symbol", "period"],
                set_=update_set,
            )
            db.execute(stmt)
            count += 1

        db.commit()
        _log(db, "pe", "success", count, started_at=started)
        return count
    except Exception as e:
        db.rollback()
        _log(db, "pe", "failed", error=str(e), started_at=started)
        return 0


MAJOR_SYMBOLS = [
    "2330","2317","2454","2308","2382","2303","2881","2882","2886","2891",
    "2892","2884","2885","1301","1303","1326","6505","2002","2412","3711",
    "2379","2395","3034","2408","2357","2353","2301","2327","2344","3008",
    "2376","2360","4938","2337","3045","4904","2207","2105","1216","2912",
    "2603","2609","2615","3661","6669","2383","6770","2049","1590","2385",
    "2356","2324","3231","6415","3533","5274","6409","3105","6239","3014",
    "2618","2915","9910",
]


_SECTOR_NORMALIZE = {
    "半導體業": "半導體",
    "其他電子業": "其他電子",
    "電子零組件業": "電子零組件",
    "電腦及週邊設備業": "電腦週邊",
    "通信網路業": "通信網路",
    "資訊服務業": "資訊服務",
    "生技醫療業": "生技醫療",
    "建材營造業": "建材營造",
    "金融保險業": "金融保險",
    "電子通路業": "電子通路",
    "文化創意業": "文化創意",
    "油電燃氣業": "油電燃氣",
    "農業科技業": "農業科技",
    "其他業": "其他",
}


def sync_sector(db: Session) -> int:
    """從 TWSE t187ap03_L + TPEx 取得上市+上櫃產業別，更新 stocks.industry。"""
    started = datetime.utcnow()
    try:
        sector_map = {**fetch_sector_map(), **fetch_otc_sector_map()}
        count = 0
        for symbol, sector in sector_map.items():
            sector = _SECTOR_NORMALIZE.get(sector, sector)
            updated = db.query(Stock).filter_by(symbol=symbol).update({"industry": sector})
            count += updated
        db.commit()
        _log(db, "sector", "success", count, started_at=started)
        return count
    except Exception as e:
        db.rollback()
        _log(db, "sector", "failed", error=str(e), started_at=started)
        return 0


def sync_prices_history(db: Session, symbols: list[str] = None) -> int:
    """
    拉全市場（或指定清單）最近 6 個月歷史股價，供計算 MA60/KD/RSI 使用。
    MA60 需要 60 個交易日 lookback，8 個月 ≈ 165 個交易日，足夠支撐完整 MA60 圖線。
    不傳 symbols 時抓全市場所有股票。約 1981 支 × 0.3s ≈ 10 分鐘。
    """
    started = datetime.utcnow()
    if symbols is None:
        symbols = [s.symbol for s in db.query(Stock).all()]
    count = 0
    errors = 0
    for i, symbol in enumerate(symbols):
        try:
            records = fetch_prices_history(symbol, months=8)
            count += _upsert_prices(db, records)
            if i % 20 == 19:
                db.commit()
            time.sleep(0.3)
        except Exception:
            errors += 1
    db.commit()
    status = "success" if errors == 0 else "partial"
    _log(db, "history", status, count, started_at=started)
    return count


def sync_stock_history(db: Session, symbol: str) -> int:
    """按需同步單支股票 8 個月歷史股價（在個股詳情頁呼叫）。"""
    records = fetch_prices_history(symbol, months=8)
    count = _upsert_prices(db, records)
    db.commit()
    return count


def sync_fundamentals(db: Session) -> int:
    """
    用 FinMind 抓主要 63 支股票的季報（毛利率、EPS）和月營收（YoY）。
    共約 126 次 API calls，遠低於 600 次/小時限制。
    """
    from backend.data.fetcher_finmind import fetch_fundamentals, fetch_monthly_revenue

    started = datetime.utcnow()
    count = 0
    errors = 0
    start_date = date(date.today().year - 2, 1, 1)

    for symbol in MAJOR_SYMBOLS:
        try:
            # 季報：毛利率、EPS
            fund_rows = fetch_fundamentals(symbol, start=start_date)
            for r in fund_rows:
                stmt = insert(Fundamental).values(**r)
                stmt = stmt.on_conflict_do_update(
                    index_elements=["symbol", "period"],
                    set_={k: r[k] for k in r if k not in ("symbol", "period")},
                )
                db.execute(stmt)
                count += 1
        except Exception:
            errors += 1

        try:
            # 月營收：計算 YoY
            rev_rows = fetch_monthly_revenue(symbol, start=start_date)
            rev_map = {r["period"]: r["revenue"] for r in rev_rows}
            for period, rev in rev_map.items():
                year, month = period.split("-")
                last_year_period = f"{int(year)-1}-{month}"
                last_rev = rev_map.get(last_year_period)
                yoy = round((rev - last_rev) / last_rev * 100, 1) if last_rev and last_rev > 0 else None
                if yoy is not None:
                    stmt = insert(Fundamental).values(
                        symbol=symbol, period=period, revenue=rev, revenue_yoy=yoy
                    )
                    stmt = stmt.on_conflict_do_update(
                        index_elements=["symbol", "period"],
                        set_={"revenue": rev, "revenue_yoy": yoy},
                    )
                    db.execute(stmt)
                    count += 1
        except Exception:
            errors += 1

        time.sleep(0.2)  # 避免觸發 FinMind 限流

    db.commit()
    status = "success" if errors == 0 else "partial"
    _log(db, "fundamentals", status, count, started_at=started)
    return count


def sync_revenue_monthly(db: Session) -> int:
    """TWSE t187ap05_L：一次 API call 同步全市場月營收 + YoY。"""
    started = datetime.utcnow()
    try:
        rows = fetch_revenue_monthly_all()
        count = 0
        for r in rows:
            stmt = insert(Fundamental).values(**r)
            stmt = stmt.on_conflict_do_update(
                index_elements=["symbol", "period"],
                set_={k: r[k] for k in r if k not in ("symbol", "period")},
            )
            db.execute(stmt)
            count += 1
        db.commit()
        _log(db, "revenue_monthly", "success", count, started_at=started)
        return count
    except Exception as e:
        db.rollback()
        _log(db, "revenue_monthly", "failed", error=str(e), started_at=started)
        return 0


def sync_quarterly_financials(db: Session) -> int:
    """TWSE t187ap14_L：一次 API call 同步全市場最近一季 EPS、營業利益率。"""
    started = datetime.utcnow()
    try:
        rows = fetch_quarterly_financials_all()
        count = 0
        for r in rows:
            stmt = insert(Fundamental).values(**r)
            stmt = stmt.on_conflict_do_update(
                index_elements=["symbol", "period"],
                set_={k: r[k] for k in r if k not in ("symbol", "period")},
            )
            db.execute(stmt)
            count += 1
        db.commit()
        _log(db, "quarterly_financials", "success", count, started_at=started)
        return count
    except Exception as e:
        db.rollback()
        _log(db, "quarterly_financials", "failed", error=str(e), started_at=started)
        return 0


def _finmind_remaining() -> int:
    """查詢 FinMind 本小時剩餘 API 次數（消耗 1 次，盡量少呼叫）。"""
    import os
    from FinMind.data import DataLoader
    try:
        dl = DataLoader()
        dl.login_by_token(api_token=os.getenv("FINMIND_TOKEN", ""))
        return dl.api_usage_limit - dl.api_usage
    except Exception:
        return 999


def sync_fundamentals_all(db: Session) -> int:
    """
    用 FinMind 補齊還沒有毛利率的股票，保留 50 次額度不用完。
    只在開始查一次剩餘次數，之後自行遞減追蹤，避免每 50 支就消耗一次查詢。
    """
    from sqlalchemy import text as sa_text
    from backend.data.fetcher_finmind import fetch_fundamentals
    import logging

    RESERVE = 50

    started = datetime.utcnow()
    count = 0
    errors = 0
    start_date = date(date.today().year - 2, 1, 1)

    # 只查一次，後面自己追蹤（-1 per symbol call）
    remaining = _finmind_remaining() - 1  # 扣掉剛才這次查詢
    if remaining <= RESERVE:
        _log(db, "fundamentals_all", "skipped", 0, started_at=started,
             error=f"剩餘次數 {remaining} <= {RESERVE}，等下小時")
        return 0

    batch_limit = remaining - RESERVE
    logging.getLogger(__name__).info(f"FinMind 剩餘 {remaining} 次，本批最多補 {batch_limit} 支")

    rows = db.execute(sa_text("""
        SELECT DISTINCT sp.symbol
        FROM stock_prices sp
        JOIN stocks s ON s.symbol = sp.symbol
        WHERE NOT EXISTS (
            SELECT 1 FROM fundamentals f
            WHERE f.symbol = sp.symbol
              AND (
                (f.gross_margin IS NOT NULL AND f.period >= :cutoff)
                OR f.period = 'NODATA'
              )
        )
          AND sp.symbol NOT LIKE '0%'
          AND (s.industry IS NULL OR s.industry NOT IN ('金融保險', '存託憑證'))
        LIMIT :limit
    """), {"limit": batch_limit, "cutoff": f"{date.today().year - 1}-01"}).fetchall()

    symbols = [r[0] for r in rows]
    if not symbols:
        _log(db, "fundamentals_all", "success", 0, started_at=started)
        return 0

    for i, symbol in enumerate(symbols):
        remaining -= 1  # 每支消耗一次，不額外打 API 查詢
        if remaining <= RESERVE:
            logging.getLogger(__name__).info(f"預估剩餘次數達下限，本批停止於第 {i} 支")
            break

        try:
            fund_rows = fetch_fundamentals(symbol, start=start_date)
            if fund_rows:
                for r in fund_rows:
                    stmt = insert(Fundamental).values(**r)
                    stmt = stmt.on_conflict_do_update(
                        index_elements=["symbol", "period"],
                        set_={k: r[k] for k in r if k not in ("symbol", "period")},
                    )
                    db.execute(stmt)
                    count += 1
            else:
                # FinMind 回空 → 存佔位記錄（period=NODATA），避免每小時重試
                placeholder = {"symbol": symbol, "period": "NODATA"}
                stmt = insert(Fundamental).values(**placeholder)
                stmt = stmt.on_conflict_do_update(
                    index_elements=["symbol", "period"],
                    set_={"symbol": stmt.excluded.symbol},
                )
                db.execute(stmt)
            if i % 20 == 19:
                db.commit()
        except Exception:
            errors += 1
        time.sleep(6)  # 600次/小時 = 每6秒1次

    db.commit()
    status = "success" if errors == 0 else "partial"
    _log(db, "fundamentals_all", status, count, started_at=started)
    return count


def sync_otc_revenue_monthly(db: Session) -> int:
    """
    用 FinMind 補齊上櫃股票月營收 YoY（TWSE bulk API 不含上櫃）。
    每批最多消耗 batch_limit 次 FinMind 額度，補完後自動停止。
    """
    from sqlalchemy import text as sa_text
    from backend.data.fetcher_finmind import fetch_monthly_revenue
    import logging

    RESERVE = 50
    started = datetime.utcnow()
    count = 0
    errors = 0
    start_date = date(date.today().year - 2, 1, 1)
    cutoff_period = f"{date.today().year - 1}-01"

    remaining = _finmind_remaining() - 1
    if remaining <= RESERVE:
        _log(db, "otc_revenue", "skipped", 0, started_at=started,
             error=f"剩餘次數 {remaining} <= {RESERVE}")
        return 0

    batch_limit = remaining - RESERVE

    # 取需要更新的上櫃股票（沒有近一年 revenue_yoy 的）
    rows = db.execute(sa_text("""
        SELECT DISTINCT s.symbol
        FROM stocks s
        WHERE s.market = 'OTC'
          AND NOT EXISTS (
              SELECT 1 FROM fundamentals f
              WHERE f.symbol = s.symbol
                AND f.revenue_yoy IS NOT NULL
                AND f.period >= :cutoff
          )
        LIMIT :limit
    """), {"cutoff": cutoff_period, "limit": batch_limit}).fetchall()

    symbols = [r[0] for r in rows]
    if not symbols:
        _log(db, "otc_revenue", "success", 0, started_at=started)
        return 0

    for i, symbol in enumerate(symbols):
        remaining -= 1
        if remaining <= RESERVE:
            break

        try:
            rev_rows = fetch_monthly_revenue(symbol, start=start_date)
            rev_map = {r["period"]: r["revenue"] for r in rev_rows}
            wrote = 0
            for period, rev in rev_map.items():
                yr, mo = period.split("-")
                prev_period = f"{int(yr)-1}-{mo}"
                prev_rev = rev_map.get(prev_period)
                yoy = round((rev - prev_rev) / prev_rev * 100, 1) if prev_rev and prev_rev > 0 else None
                if yoy is not None:
                    stmt = insert(Fundamental).values(
                        symbol=symbol, period=period, revenue=rev, revenue_yoy=yoy
                    )
                    stmt = stmt.on_conflict_do_update(
                        index_elements=["symbol", "period"],
                        set_={"revenue": rev, "revenue_yoy": yoy},
                    )
                    db.execute(stmt)
                    count += 1
                    wrote += 1
            # FinMind 沒有此股資料時寫入佔位符，避免下次重複抓
            if wrote == 0:
                placeholder_period = cutoff_period
                stmt = insert(Fundamental).values(
                    symbol=symbol, period=placeholder_period, revenue=None, revenue_yoy=None
                )
                stmt = stmt.on_conflict_do_nothing(index_elements=["symbol", "period"])
                db.execute(stmt)
            if i % 20 == 19:
                db.commit()
        except Exception:
            errors += 1
        time.sleep(6)

    db.commit()
    status = "success" if errors == 0 else "partial"
    _log(db, "otc_revenue", status, count, started_at=started)
    return count


def sync_otc_prices_history(db: Session) -> int:
    """
    用 FinMind 補齊上櫃股票歷史 K 線（TWSE STOCK_DAY API 不含上櫃）。
    每次最多消耗 batch_limit 次 FinMind 額度，受 600次/小時限制。
    """
    from sqlalchemy import text as sa_text
    from backend.data.fetcher_finmind import fetch_prices_history_finmind
    import logging

    RESERVE = 50
    MIN_DAYS = 20  # 少於此天數才需要補

    started = datetime.utcnow()
    count = 0
    errors = 0

    remaining = _finmind_remaining() - 1
    if remaining <= RESERVE:
        _log(db, "otc_history", "skipped", 0, started_at=started,
             error=f"剩餘次數 {remaining} <= {RESERVE}")
        return 0

    batch_limit = remaining - RESERVE

    # 找上櫃股票中歷史天數不足的
    rows = db.execute(sa_text("""
        SELECT s.symbol FROM stocks s
        WHERE s.market = 'OTC'
          AND (
            SELECT COUNT(*) FROM stock_prices sp WHERE sp.symbol = s.symbol
          ) < :min_days
        ORDER BY s.symbol
        LIMIT :limit
    """), {"min_days": MIN_DAYS, "limit": batch_limit}).fetchall()

    symbols = [r[0] for r in rows]
    if not symbols:
        _log(db, "otc_history", "success", 0, started_at=started)
        return 0

    logging.getLogger(__name__).info(f"OTC history: {len(symbols)} symbols, FinMind 剩餘 {remaining}")

    for i, symbol in enumerate(symbols):
        remaining -= 1
        if remaining <= RESERVE:
            break
        try:
            records = fetch_prices_history_finmind(symbol, months=3)
            count += _upsert_prices(db, records)
            if i % 20 == 19:
                db.commit()
        except Exception:
            errors += 1
        time.sleep(6)

    db.commit()
    status = "success" if errors == 0 else "partial"
    _log(db, "otc_history", status, count, started_at=started)
    return count


def needs_otc_revenue_backfill(db: Session) -> bool:
    """檢查是否還有上櫃股票尚未嘗試抓取月營收（包含 FinMind 無資料的佔位符記錄）。"""
    from sqlalchemy import text as sa_text
    cutoff = f"{date.today().year - 1}-01"
    result = db.execute(sa_text("""
        SELECT COUNT(*) FROM stocks s
        WHERE s.market = 'OTC'
          AND NOT EXISTS (
              SELECT 1 FROM fundamentals f
              WHERE f.symbol = s.symbol
                AND f.period >= :cutoff
          )
    """), {"cutoff": cutoff}).scalar()
    return (result or 0) > 0


def needs_gross_margin_backfill(db: Session) -> bool:
    """檢查是否還有股票缺近一年毛利率資料（每季財報出爐後會重新觸發）。
    排除 ETF、金融保險、存託憑證（這些本來就不會有毛利率）。
    """
    from sqlalchemy import text as sa_text
    cutoff = f"{date.today().year - 1}-01"
    result = db.execute(sa_text("""
        SELECT COUNT(*) FROM stock_prices sp
        JOIN stocks s ON s.symbol = sp.symbol
        WHERE NOT EXISTS (
            SELECT 1 FROM fundamentals f
            WHERE f.symbol = sp.symbol
              AND (
                (f.gross_margin IS NOT NULL AND f.period >= :cutoff)
                OR f.period = 'NODATA'
              )
        )
          AND sp.symbol NOT LIKE '0%'
          AND (s.industry IS NULL OR s.industry NOT IN ('金融保險', '存託憑證'))
    """), {"cutoff": cutoff}).scalar()
    return (result or 0) > 0


def sync_chips_history(db: Session, months: int = 3) -> int:
    """
    用 FinMind 補齊 MAJOR_SYMBOLS 最近 N 個月歷史三大法人資料。
    約 63 次 API calls；建議只在啟動時補一次。
    """
    from backend.data.fetcher_finmind import fetch_chips as finmind_fetch_chips

    started = datetime.utcnow()
    count = 0
    errors = 0
    start_date = date.today().replace(day=1)
    for _ in range(months - 1):
        first = start_date.replace(day=1)
        start_date = (first - timedelta(days=1)).replace(day=1)
    end_date = date.today()

    # 先用第一支股票測試 FinMind 是否可用（避免 402 超限時浪費時間跑完63支）
    test_rows = finmind_fetch_chips(MAJOR_SYMBOLS[0], start=start_date, end=end_date)
    if not test_rows:
        _log(db, "chips_history", "rate_limited", 0, started_at=started)
        return 0

    count += len(test_rows)
    for r in test_rows:
        r.setdefault("margin_ratio", 0.0)
        stmt = insert(Chip).values(**r)
        stmt = stmt.on_conflict_do_update(
            index_elements=["symbol", "date"],
            set_={k: r[k] for k in r if k not in ("symbol", "date")},
        )
        db.execute(stmt)
    db.commit()

    for symbol in MAJOR_SYMBOLS[1:]:
        try:
            rows = finmind_fetch_chips(symbol, start=start_date, end=end_date)
            for r in rows:
                r.setdefault("margin_ratio", 0.0)
                stmt = insert(Chip).values(**r)
                stmt = stmt.on_conflict_do_update(
                    index_elements=["symbol", "date"],
                    set_={k: r[k] for k in r if k not in ("symbol", "date")},
                )
                db.execute(stmt)
                count += 1
            db.commit()
        except Exception:
            errors += 1
        time.sleep(0.3)

    status = "success" if errors == 0 else "partial"
    _log(db, "chips_history", status, count, started_at=started)
    return count


def sync_company_info(db: Session) -> int:
    started = datetime.utcnow()
    try:
        tpex = fetch_tpex_company_info()
        twse = fetch_company_info()
        # Python dict merge：TWSE 主板資料較完整，放後面當權威來源（後者覆寫前者）
        info_map = {**tpex, **twse}
        count = 0
        for symbol, info in info_map.items():
            stock = db.query(Stock).filter_by(symbol=symbol).first()
            if not stock:
                continue
            for field in ("listing_date", "founding_date", "chairman", "ceo",
                          "spokesperson", "phone", "address", "paid_capital", "website"):
                val = info.get(field)
                if val is not None:
                    setattr(stock, field, val)
            count += 1
        db.commit()
        _log(db, "company_info", "success", count, started_at=started)
        return count
    except Exception as e:
        db.rollback()
        _log(db, "company_info", "failed", error=str(e), started_at=started)
        return 0


def needs_chips_history_backfill(db: Session, days: int = 20) -> bool:
    """檢查是否還有股票的歷史籌碼資料不夠完整（最早日期晚於 start_date）。"""
    from sqlalchemy import text
    start_date = date.today() - timedelta(days=days + 14)
    result = db.execute(text(
        "SELECT COUNT(*) FROM ("
        "  SELECT symbol FROM stocks WHERE symbol NOT IN (SELECT DISTINCT symbol FROM chips)"
        "  UNION"
        "  SELECT symbol FROM (SELECT symbol, MIN(date) as min_date FROM chips GROUP BY symbol)"
        "  WHERE min_date > :start"
        ")"
    ), {"start": start_date.isoformat()}).scalar()
    return (result or 0) > 0


def sync_chips_history_all(db: Session, days: int = 20, calls_per_hour: int = 500) -> int:
    """
    補齊全市場所有股票近 N 個交易日的三大法人歷史資料。
    rate: calls_per_hour 控制 API 頻率（預設 500/hr，留 100 給其他 jobs）。
    """
    from backend.data.fetcher_finmind import fetch_chips as finmind_fetch_chips
    from sqlalchemy import text

    started = datetime.utcnow()
    # 近 20 交易日 ≈ 34 個日曆日（含假日緩衝）
    start_date = date.today() - timedelta(days=days + 14)
    end_date = date.today()
    delay = 3600.0 / calls_per_hour  # seconds between calls

    # 只跳過「最早資料日期 <= start_date」的股票（代表歷史已夠完整）
    already_full = set(row[0] for row in db.execute(text(
        "SELECT symbol FROM (SELECT symbol, MIN(date) as min_date FROM chips GROUP BY symbol) "
        "WHERE min_date <= :start"
    ), {"start": start_date.isoformat()}).fetchall())

    all_symbols = [row[0] for row in db.execute(text(
        "SELECT symbol FROM stocks ORDER BY symbol"
    )).fetchall()]

    pending = [s for s in all_symbols if s not in already_full]

    if not pending:
        _log(db, "chips_history_all", "success", 0, started_at=started)
        return 0

    # 先用第一支測試 API 是否可用
    test_rows = finmind_fetch_chips(pending[0], start=start_date, end=end_date)
    if test_rows is None:
        _log(db, "chips_history_all", "rate_limited", 0, started_at=started)
        return 0

    count = 0
    errors = 0

    def _upsert_chip_rows(rows):
        for r in rows:
            r.setdefault("margin_ratio", 0.0)
            stmt = insert(Chip).values(**r)
            stmt = stmt.on_conflict_do_update(
                index_elements=["symbol", "date"],
                set_={k: r[k] for k in r if k not in ("symbol", "date")},
            )
            db.execute(stmt)

    _upsert_chip_rows(test_rows)
    count += len(test_rows)
    db.commit()

    for i, symbol in enumerate(pending[1:], 1):
        time.sleep(delay)
        try:
            rows = finmind_fetch_chips(symbol, start=start_date, end=end_date)
            if rows:
                _upsert_chip_rows(rows)
                count += len(rows)
        except Exception:
            errors += 1
        # 每 50 支批次 commit，減少 write lock 佔用頻率，讓其他任務有機會插入
        if i % 50 == 0:
            db.commit()
            _log(db, "chips_history_all", "running", count, started_at=started)

    status = "success" if errors == 0 else "partial"
    _log(db, "chips_history_all", status, count, started_at=started)
    return count


def sync_calendar(db: Session) -> int:
    """同步 TWSE + TPEx 除權息行事曆（今日起 60 天）。"""
    from backend.data.fetcher_calendar import fetch_all_exdividend
    from backend.models import CalendarEvent
    started = datetime.utcnow()
    start = date.today()
    end = start + timedelta(days=60)
    try:
        rows = fetch_all_exdividend(start, end)
        count = 0
        for r in rows:
            stmt = insert(CalendarEvent).values(
                event_date=r["event_date"],
                event_type=r["event_type"],
                symbol=r["symbol"],
                name=r["name"],
                kind=r.get("kind"),
                cash=r.get("cash"),
                stock=r.get("stock"),
                pay_date=r.get("pay_date"),
                fetched_at=datetime.utcnow(),
            )
            stmt = stmt.on_conflict_do_update(
                index_elements=["event_date", "event_type", "symbol"],
                set_={"kind": r.get("kind"), "cash": r.get("cash"), "stock": r.get("stock"),
                      "pay_date": r.get("pay_date"), "name": r.get("name"),
                      "fetched_at": datetime.utcnow()},
            )
            db.execute(stmt)
            count += 1
        db.commit()
        _log(db, "calendar", "success", count, started_at=started)
        return count
    except Exception as e:
        db.rollback()
        _log(db, "calendar", "failed", error=str(e), started_at=started)
        return 0


def sync_analyst_ratings(db: Session) -> int:
    """抓鉅亨網近 7 天 QFII 評等事件流並 upsert 進 analyst_ratings。

    成功：寫入 SyncLog status='success'，回傳 upsert 筆數。
    抓到空 list：寫 status='skipped' + error='empty (parser returned nothing)'。
    例外：rollback + status='failed' + error=str(exc)。
    """
    from backend.models import AnalystRating

    started = datetime.utcnow()
    try:
        records = fetch_analyst_ratings()
        if not records:
            _log(db, "analyst_ratings", "skipped", 0,
                 error="empty (parser returned nothing)", started_at=started)
            return 0
        count = 0
        now = datetime.utcnow()
        for r in records:
            payload = {**r, "fetched_at": now}
            stmt = insert(AnalystRating).values(**payload)
            stmt = stmt.on_conflict_do_update(
                index_elements=["rating_date", "symbol", "analyst_source"],
                set_={k: v for k, v in payload.items()
                      if k not in ("rating_date", "symbol", "analyst_source")},
            )
            db.execute(stmt)
            count += 1
        db.commit()
        _log(db, "analyst_ratings", "success", count, started_at=started)
        return count
    except Exception as e:
        db.rollback()
        _log(db, "analyst_ratings", "failed", error=str(e), started_at=started)
        return 0


def sync_analyst_ratings_history(db: Session, days: int = 90) -> int:
    """90 天歷史回填：POST 帶日期區間 + 翻頁，全量 upsert 進 analyst_ratings。

    一次性呼叫，供 scheduler 啟動時 analyst_ratings 表為空時使用。
    """
    from backend.models import AnalystRating

    started = datetime.utcnow()
    try:
        end = date.today()
        start = end - timedelta(days=days)
        records = fetch_analyst_ratings_range(start, end)
        if not records:
            _log(db, "analyst_ratings_history", "skipped", 0,
                 error="empty (parser returned nothing)", started_at=started)
            return 0
        count = 0
        now = datetime.utcnow()
        for r in records:
            payload = {**r, "fetched_at": now}
            stmt = insert(AnalystRating).values(**payload)
            stmt = stmt.on_conflict_do_update(
                index_elements=["rating_date", "symbol", "analyst_source"],
                set_={k: v for k, v in payload.items()
                      if k not in ("rating_date", "symbol", "analyst_source")},
            )
            db.execute(stmt)
            count += 1
        db.commit()
        _log(db, "analyst_ratings_history", "success", count, started_at=started)
        return count
    except Exception as e:
        db.rollback()
        _log(db, "analyst_ratings_history", "failed", error=str(e), started_at=started)
        return 0
