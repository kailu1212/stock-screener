#!/usr/bin/env python3
"""對 model_version='manual' 但 competitive_advantage 為 NULL 的記錄補跑 L2 摘要。

manual seed 不打 LLM，三欄留空 → 前端顯示「AI 分析尚未建立」。
此 script 對缺欄位的 manual 記錄呼叫 call_nvidia_nim_summary 補上。
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from backend.database import SessionLocal
from backend.models import StockSupplyChain
from backend.llm.facts import gather_facts
from backend.llm.nvidia_nim import call_nvidia_nim_summary

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def main(symbols: list[str] | None = None, dry_run: bool = False, any_version: bool = False) -> None:
    db = SessionLocal()
    try:
        q = db.query(StockSupplyChain).filter(
            StockSupplyChain.competitive_advantage.is_(None),
        )
        if not any_version:
            q = q.filter(StockSupplyChain.model_version == "manual")
        if symbols:
            q = q.filter(StockSupplyChain.symbol.in_(symbols))
        records = q.all()
        logger.info("待補 %d 檔", len(records))

        for idx, rec in enumerate(records, 1):
            try:
                facts = gather_facts(db, rec.symbol)
                if not facts:
                    logger.warning("✗ %s gather_facts 空，跳過", rec.symbol)
                    continue
                summary = call_nvidia_nim_summary(facts)
                ca = summary.get("competitive_advantage")
                it = summary.get("investment_thesis")
                rf = summary.get("risk_factor")
                if not (ca and it and rf):
                    logger.warning("✗ %s LLM 回傳三欄不全 (ca=%s it=%s rf=%s)", rec.symbol, bool(ca), bool(it), bool(rf))
                    continue
                rec.competitive_advantage = ca
                rec.investment_thesis = it
                rec.risk_factor = rf
                logger.info("✓ %s (%d/%d)", rec.symbol, idx, len(records))
                if not dry_run:
                    db.commit()
                time.sleep(2)
            except Exception as e:
                logger.warning("✗ %s failed: %s", rec.symbol, e)
                db.rollback()

        logger.info("完成")
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbols", help="逗號分隔指定 symbol")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--any-version", action="store_true", help="不限 model_version，補所有 competitive_advantage 為 NULL 的記錄")
    args = parser.parse_args()
    syms = args.symbols.split(",") if args.symbols else None
    main(symbols=syms, dry_run=args.dry_run, any_version=args.any_version)
