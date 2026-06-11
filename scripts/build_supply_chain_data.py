#!/usr/bin/env python3
"""季度批次腳本：對全市場股票呼叫 NVIDIA NIM，預生成供應鏈分析。

用法（在 backend 容器內）：
    python scripts/build_supply_chain_data.py
    python scripts/build_supply_chain_data.py --symbol 2330   # 單檔測試
    python scripts/build_supply_chain_data.py --dry-run       # 只印 log，不打 API

Rate limit：NVIDIA NIM 免費 tier 40 req/min → 每 1.5 秒一個請求，~1900 檔約 47 分鐘。
"""
from __future__ import annotations

import argparse
import logging
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from datetime import datetime
from sqlalchemy.dialects.sqlite import insert

from backend.database import SessionLocal
from backend.models import Stock, StockSupplyChain, StockTag
from backend.llm.nvidia_nim import call_nvidia_nim, TokenBucket

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

MODEL_VERSION = os.getenv("NVIDIA_NIM_MODEL", "qwen/qwen3.5-122b-a10b")


def upsert_supply_chain(db, symbol: str, data: dict, asset_type: str) -> None:
    now = datetime.utcnow()
    payload = {
        "symbol": symbol,
        "asset_type": asset_type,
        "one_liner": data.get("one_liner"),
        "tags": data.get("tags"),
        "upstream": data.get("upstream"),
        "midstream": data.get("midstream"),
        "downstream": data.get("downstream"),
        "holdings": data.get("holdings"),
        "generated_at": now,
        "model_version": MODEL_VERSION,
    }
    stmt = insert(StockSupplyChain).values(**payload)
    stmt = stmt.on_conflict_do_update(
        index_elements=["symbol"],
        set_={k: v for k, v in payload.items() if k != "symbol"},
    )
    db.execute(stmt)


def sync_stock_tags(db, symbol: str, tags: list) -> None:
    db.query(StockTag).filter(StockTag.symbol == symbol).delete()
    db.bulk_save_objects([StockTag(symbol=symbol, tag=t) for t in (tags or [])])


def main(symbol_filter: str | None = None, dry_run: bool = False) -> None:
    db = SessionLocal()
    rate_limiter = TokenBucket(rate=40, per=60)
    success_count = 0
    failed: list[str] = []
    stocks = []

    try:
        query = db.query(Stock)
        if symbol_filter:
            query = query.filter(Stock.symbol == symbol_filter)
        stocks = query.all()
        logger.info("共 %d 檔待處理", len(stocks))

        for i, stock in enumerate(stocks):
            is_etf = stock.is_etf
            if dry_run:
                logger.info("[dry-run] %s %s (etf=%s)", stock.symbol, stock.name, is_etf)
                continue

            rate_limiter.wait()
            try:
                result = call_nvidia_nim(stock.symbol, stock.name, is_etf=is_etf)
                upsert_supply_chain(db, stock.symbol, result, "etf" if is_etf else "stock")
                sync_stock_tags(db, stock.symbol, result.get("tags", []))
                db.commit()
                success_count += 1
                logger.info("✓ %s (%d/%d)", stock.symbol, i + 1, len(stocks))
            except Exception as e:
                db.rollback()
                logger.warning("✗ %s failed: %s", stock.symbol, e)
                failed.append(stock.symbol)

    finally:
        db.close()

    logger.info("完成：成功 %d / 共 %d", success_count, len(stocks) if not dry_run else 0)
    if failed:
        logger.warning("失敗清單：%s", failed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbol", default=None, help="只跑單一股票代碼")
    parser.add_argument("--dry-run", action="store_true", help="不打 API，只印 log")
    args = parser.parse_args()
    main(symbol_filter=args.symbol, dry_run=args.dry_run)
