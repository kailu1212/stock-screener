#!/usr/bin/env python3
"""季度批次腳本：對全市場股票呼叫 NVIDIA NIM，預生成供應鏈分析。

用法（在 backend 容器內）：
    python scripts/build_supply_chain_data.py
    python scripts/build_supply_chain_data.py --symbol 2330        # 單檔測試
    python scripts/build_supply_chain_data.py --symbols 2330,2454  # 多檔 sample
    python scripts/build_supply_chain_data.py --sample             # 自動跑覆蓋所有產業的 sample
    python scripts/build_supply_chain_data.py --dry-run            # 只印 log，不打 API
    python scripts/build_supply_chain_data.py --force              # 強制重跑已存在的記錄

Rate limit：NVIDIA NIM 35 req/min（預留 5 次緩衝），12 workers 並行 → 穩態約 6 個請求 in-flight。
預估時間：1982 檔 / 35 × 60s ≈ 57 分鐘。
"""
from __future__ import annotations

import argparse
import logging
import re
import sys
import os
import threading
import time
from typing import NamedTuple

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from sqlalchemy.dialects.sqlite import insert

from backend.database import SessionLocal
from backend.models import Stock, StockSupplyChain, StockTag
from backend.llm.nvidia_nim import call_nvidia_nim
from backend.llm.validate import validate_relation
from backend.services.tag_normalize import normalize_tag


def apply_llm_tags(symbol: str, tags: list[str], db) -> None:
    """套用 LLM 為 symbol 生成的新 tags 到 stock_tags 表。

    雙層保護:
    1. stocks.tags_locked == 1 → 整檔跳過
    2. 不刪除 source='manual' 的記錄
    3. 不重複寫入已存在的 (symbol, tag)（manual 或同 tag）
    4. 寫入前 normalize_tag()
    """
    stock = db.query(Stock).filter_by(symbol=symbol).first()
    if not stock:
        return
    if stock.tags_locked:
        return

    # 清掉舊 llm tag
    db.query(StockTag).filter_by(symbol=symbol, source="llm").delete(
        synchronize_session=False
    )

    # 保留 manual 已有的 tags（避免新 llm 重複寫入）
    manual_tags = {
        t.tag for t in db.query(StockTag).filter_by(
            symbol=symbol, source="manual"
        ).all()
    }

    now = datetime.now(timezone.utc)
    seen: set[str] = set()
    for raw in tags:
        n = normalize_tag(raw, db)
        if not n or n in manual_tags or n in seen:
            continue
        if len(n) > 50:
            continue
        seen.add(n)
        db.add(StockTag(
            symbol=symbol, tag=n, source="llm", updated_at=now,
        ))


# relation 含以下關鍵字 → 節點無效（適用所有方向）
_INVALID_RELATION_KEYWORDS = [
    "無直接", "不明確", "不確定", "無關聯", "關係不明", "待確認", "無供應", "非直接",
    "無採購", "不存在", "無實質",
]

# relation 含以下關鍵字時，放在 upstream/downstream 是語意矛盾 → 剔除
_COMPETITIVE_KEYWORDS = [
    "競爭對手", "競業", "直接競爭", "同業競爭", "市場競爭", "產品重疊",
]

# 這些產業絕對不可能是 IC 設計廠 → upstream 中的晶圓代工廠一律移除
_NON_IC_INDUSTRIES = {
    "觀光餐旅", "金融保險", "建材營造", "鋼鐵工業", "紡織纖維", "食品工業",
    "航運業", "數位雲端", "電子商務", "資訊服務", "化學工業", "化學生技",
    "塑膠工業", "居家生活", "貿易百貨", "玻璃陶瓷", "生技醫療", "農業科技",
    "油電燃氣", "造紙工業", "水泥工業", "運動休閒", "電器電纜", "文化創意",
    "綠能環保", "電機機械",
}

_FOUNDRY_SYMBOLS = {"2330", "2303", "5347", "6770"}

SAMPLE_SYMBOLS = [
    # 半導體 — IC 設計 (Fabless)
    "2454", "2379", "3034", "8016", "6531",
    # 半導體 — 晶圓代工 (Foundry)
    "2330", "2303",
    # 半導體 — 封測 (OSAT)
    "3711", "6239", "6147",
    # 半導體 — 功率 IC 設計
    "5443", "5299", "6138",
    # 半導體 — 設備商（不該有台積電 upstream）
    "2459", "3376", "6510",
    # 電子零組件
    "2317", "3219", "2308",
    # 光電業
    "6431", "3081", "2393",
    # 電腦週邊
    "3014", "2432", "4919",
    # 通信網路
    "2424", "3532", "4906",
    # 其他電子
    "6903", "7792", "5306",
    # 電機機械（不該有台積電 upstream）
    "5345", "6230", "1504",
    # 鋼鐵工業
    "2002", "7736", "2014",
    # 觀光餐旅
    "1268", "2701", "5703",
    # 金融保險
    "2882", "2886", "2884",
    # 建材營造
    "2504", "2501", "5522",
    # 生技醫療
    "6534", "1786", "4116",
    # 紡織纖維
    "5450", "1476", "1402",
    # 食品工業
    "1229", "1210", "1904",
    # 航運業
    "2609", "2603", "2615",
    # 數位雲端
    "3687", "8472", "6442",
    # 電子商務
    "8467", "3672", "6186",
    # 資訊服務
    "3498", "2345", "6756",
    # 文化創意
    "3629", "2423",
    # 化學工業
    "1702", "1737", "4414",
    # 居家生活
    "5903", "6195", "8433",
]

class StockInfo(NamedTuple):
    """輕量 stock 資料，避免 ORM 物件跨執行緒使用 session 過期問題。"""
    symbol: str
    name: str
    is_etf: bool
    industry: str | None


BATCH_SIZE = 50   # 每 50 筆 commit 一次 DB
MAX_WORKERS = 12  # worker 數，穩態 in-flight ≈ 6（由 rate limiter 決定）

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

MODEL_VERSION = os.getenv("NVIDIA_NIM_MODEL", "qwen/qwen3.5-122b-a10b")


class RateLimiter:
    """Thread-safe token bucket：lock 內只做 slot 預約，sleep 在 lock 外。

    錯誤做法：sleep 在 lock 內 → 釋放時 last=剛睡完的 now → 下個 thread gap≈0 → 突發。
    正確做法：lock 內推進 _next_allowed，lock 外才 sleep → 每個 slot 精確間隔。
    """
    def __init__(self, rate: int = 30, per: int = 60):
        self._interval = per / rate  # 2.0s (30/min)
        self._lock = threading.Lock()
        self._next_allowed = 0.0  # 下一個 token 最早可取用的時間

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            fire_at = max(now, self._next_allowed)
            self._next_allowed = fire_at + self._interval  # 預約下一個 slot
        gap = fire_at - time.monotonic()
        if gap > 0:
            time.sleep(gap)


def _name_match(llm_name: str, db_name: str) -> bool:
    def normalize(n: str) -> str:
        return n.replace("-KY", "").replace("(KY)", "").replace("（KY）", "").strip()
    return normalize(llm_name) == normalize(db_name)


def validate_nodes(
    nodes: list | None,
    current_symbol: str,
    valid_symbols: dict[str, str],
    direction: str = "midstream",
) -> list:
    if not nodes:
        return []
    cleaned = []
    for node in nodes:
        if not isinstance(node, dict):
            continue
        sym = node.get("symbol") or ""
        name = node.get("name") or ""
        relation = node.get("relation") or ""

        if sym == current_symbol:
            continue
        if sym not in valid_symbols:
            continue
        db_name = valid_symbols[sym]
        if db_name and name and not _name_match(name, db_name):
            continue
        if any(kw in relation for kw in _INVALID_RELATION_KEYWORDS):
            continue
        if re.match(r'^同業競爭[（：(:]', relation):
            continue
        if direction in ("upstream", "downstream") and any(kw in relation for kw in _COMPETITIVE_KEYWORDS):
            continue
        # P3 validate_relation V1
        if validate_relation(relation, direction) == "drop":
            logger.debug("validate_relation drop: [%s] %s → %s", direction, sym, relation[:40])
            continue
        cleaned.append(node)
    return cleaned


def strip_foundry_from_non_ic(result: dict, symbol: str, industry: str | None) -> dict:
    if not industry or industry not in _NON_IC_INDUSTRIES:
        return result
    upstream = result.get("upstream") or []
    cleaned = [n for n in upstream if n.get("symbol") not in _FOUNDRY_SYMBOLS]
    removed = [n["symbol"] for n in upstream if n.get("symbol") in _FOUNDRY_SYMBOLS]
    if removed:
        logger.info("strip_foundry: %s [%s] 移除幻覺晶圓廠 upstream %s", symbol, industry, removed)
    result["upstream"] = cleaned
    return result


def _process_stock(
    stock: StockInfo,
    valid_symbols: dict[str, str],
    rate_limiter: RateLimiter,
) -> dict:
    """Worker 函式：rate limit → API 呼叫 → 驗證。不碰 DB。"""
    # Gather facts 一次，給 L3 + L2 兩個 call 共用
    sc_facts = None
    if not stock.is_etf:
        try:
            from backend.llm.facts import gather_facts
            from backend.database import SessionLocal
            _db = SessionLocal()
            try:
                sc_facts = gather_facts(_db, stock.symbol)
            finally:
                _db.close()
        except Exception as e:
            logger.warning("gather_facts failed for %s: %s", stock.symbol, e)

    # 429 退避重試（最多 2 次），每次重試都重走 rate limiter 避免爆發
    for attempt in range(3):
        rate_limiter.wait()
        try:
            result = call_nvidia_nim(
                stock.symbol, stock.name,
                is_etf=stock.is_etf,
                industry=stock.industry if not stock.is_etf else None,
                facts=sc_facts,
            )
            break
        except Exception as e:
            if "429" in str(e) and attempt < 2:
                backoff = 30 * (attempt + 1)
                logger.warning("429 rate limit %s，等 %ds 後重試", stock.symbol, backoff)
                time.sleep(backoff)
            else:
                raise

    # LLM 偶爾把 one_liner 包在 array/dict 或回傳字串 "null"
    ol = result.get("one_liner")
    if isinstance(ol, list):
        result["one_liner"] = ol[0] if ol else None
    elif isinstance(ol, dict):
        result["one_liner"] = ol.get("relation") or ol.get("name") or None
    elif ol == "null" or ol == "":
        result["one_liner"] = None

    if not stock.is_etf:
        result["upstream"]   = validate_nodes(result.get("upstream"),   stock.symbol, valid_symbols, "upstream")
        result["midstream"]  = validate_nodes(result.get("midstream"),  stock.symbol, valid_symbols, "midstream")
        result["downstream"] = validate_nodes(result.get("downstream"), stock.symbol, valid_symbols, "downstream")
        result = strip_foundry_from_non_ic(result, stock.symbol, stock.industry)

        # L2 摘要 3 欄（失敗不擋 main result，使用同一份 sc_facts）
        if sc_facts is not None:
            try:
                from backend.llm.nvidia_nim import call_nvidia_nim_summary
                rate_limiter.wait()
                summary = call_nvidia_nim_summary(sc_facts)
                result["competitive_advantage"] = summary.get("competitive_advantage")
                result["investment_thesis"] = summary.get("investment_thesis")
                result["risk_factor"] = summary.get("risk_factor")
            except Exception as e:
                logger.warning("summary fill failed for %s: %s", stock.symbol, e)
                result.setdefault("competitive_advantage", None)
                result.setdefault("investment_thesis", None)
                result.setdefault("risk_factor", None)
        else:
            result.setdefault("competitive_advantage", None)
            result.setdefault("investment_thesis", None)
            result.setdefault("risk_factor", None)

    return result


def _write_batch(db, batch: list[tuple]) -> None:
    """將 batch 寫入 DB 並 commit。batch 為 [(stock, result), ...]。"""
    now = datetime.utcnow()
    for stock, result in batch:
        asset_type = "etf" if stock.is_etf else "stock"
        payload = {
            "symbol": stock.symbol,
            "asset_type": asset_type,
            "one_liner": result.get("one_liner"),
            "tags": result.get("tags"),
            "upstream": result.get("upstream"),
            "midstream": result.get("midstream"),
            "downstream": result.get("downstream"),
            "holdings": result.get("holdings"),
            "competitive_advantage": result.get("competitive_advantage"),
            "investment_thesis": result.get("investment_thesis"),
            "risk_factor": result.get("risk_factor"),
            "generated_at": now,
            "model_version": MODEL_VERSION,
        }
        stmt = insert(StockSupplyChain).values(**payload)
        stmt = stmt.on_conflict_do_update(
            index_elements=["symbol"],
            set_={k: stmt.excluded[k] for k in payload if k != "symbol"},
        )
        db.execute(stmt)

        apply_llm_tags(stock.symbol, result.get("tags") or [], db)

    db.commit()


def main(
    symbol_filter: str | None = None,
    symbols_filter: list[str] | None = None,
    sample_mode: bool = False,
    dry_run: bool = False,
    force: bool = False,
    include_manual: bool = False,
) -> None:
    db = SessionLocal()
    rate_limiter = RateLimiter()
    success_count = 0
    failed: list[str] = []

    try:
        query = db.query(Stock)
        if symbol_filter:
            query = query.filter(Stock.symbol == symbol_filter)
        elif symbols_filter:
            query = query.filter(Stock.symbol.in_(symbols_filter))
        elif sample_mode:
            query = query.filter(Stock.symbol.in_(SAMPLE_SYMBOLS))
        orm_stocks = query.all()

        if sample_mode:
            sym_order = {s: i for i, s in enumerate(SAMPLE_SYMBOLS)}
            orm_stocks = sorted(orm_stocks, key=lambda s: sym_order.get(s.symbol, 9999))

        # manual 記錄一律保護（除非明確 --include-manual）
        manual_symbols = {
            r.symbol for r in db.query(StockSupplyChain.symbol)
            .filter(StockSupplyChain.model_version == "manual").all()
        }
        if manual_symbols and not include_manual:
            before = len(orm_stocks)
            orm_stocks = [s for s in orm_stocks if s.symbol not in manual_symbols]
            protected = before - len(orm_stocks)
            if protected:
                logger.info("保護 manual 記錄 %d 檔不重跑（如需覆蓋請加 --include-manual）", protected)

        # 預設跳過已存在的記錄（--force 強制重跑）
        if not force:
            existing = {
                r.symbol for r in db.query(StockSupplyChain.symbol).all()
            }
            before = len(orm_stocks)
            orm_stocks = [s for s in orm_stocks if s.symbol not in existing]
            skipped = before - len(orm_stocks)
            if skipped:
                logger.info("跳過已存在 %d 檔，剩餘 %d 檔待處理", skipped, len(orm_stocks))

        # ORM 物件轉輕量 namedtuple，避免跨執行緒 session 過期問題
        stocks = [StockInfo(s.symbol, s.name, bool(s.is_etf), s.industry) for s in orm_stocks]

        total = len(stocks)
        logger.info("共 %d 檔待處理（workers=%d, rate=35/min）", total, MAX_WORKERS)

        if dry_run:
            for stock in stocks:
                logger.info("[dry-run] %s %s [%s]", stock.symbol, stock.name, stock.industry)
            return

        all_stocks = db.query(Stock.symbol, Stock.name).all()
        valid_symbols: dict[str, str] = {r.symbol: r.name for r in all_stocks}

        # 並行執行：主執行緒依 rate limit 節奏提交，worker 只做 API + 驗證
        pending_batch: list[tuple] = []
        completed = 0

        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            # rate_limiter.wait() 在 worker 內呼叫，確保提交到執行緒池立即開始
            # 但每個 worker 真正打 API 前都會等 rate limiter 放行
            futures = {
                executor.submit(_process_stock, stock, valid_symbols, rate_limiter): stock
                for stock in stocks
            }

            for future in as_completed(futures):
                stock = futures[future]
                completed += 1
                try:
                    result = future.result()
                    pending_batch.append((stock, result))
                    success_count += 1
                    logger.info("✓ %s (%d/%d)", stock.symbol, completed, total)

                    if len(pending_batch) >= BATCH_SIZE:
                        _write_batch(db, pending_batch)
                        pending_batch.clear()
                        logger.info("── DB 寫入 %d 筆（累計成功 %d）", BATCH_SIZE, success_count)

                except Exception as e:
                    db.rollback()
                    import traceback
                    logger.warning("✗ %s failed: %s\n%s", stock.symbol, e, traceback.format_exc())
                    failed.append(stock.symbol)

        # 寫入剩餘不足 BATCH_SIZE 的尾巴
        if pending_batch:
            _write_batch(db, pending_batch)
            logger.info("── DB 寫入最後 %d 筆", len(pending_batch))

    finally:
        db.close()

    logger.info("完成：成功 %d / 共 %d", success_count, total if not dry_run else 0)
    if failed:
        logger.warning("失敗清單：%s", failed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbol",  default=None, help="單一股票代碼")
    parser.add_argument("--symbols", default=None, help="多檔代碼，逗號分隔，例：2330,2454,3711")
    parser.add_argument("--sample",  action="store_true", help="跑覆蓋所有產業的內建 sample 清單（~80 檔）")
    parser.add_argument("--dry-run", action="store_true", help="不打 API，只印 log")
    parser.add_argument("--force",   action="store_true", help="強制重跑已存在的記錄（仍保護 manual）")
    parser.add_argument("--include-manual", action="store_true", help="連 model_version=manual 都覆蓋（高風險）")
    args = parser.parse_args()
    main(
        symbol_filter=args.symbol,
        symbols_filter=args.symbols.split(",") if args.symbols else None,
        sample_mode=args.sample,
        dry_run=args.dry_run,
        force=args.force,
        include_manual=args.include_manual,
    )
