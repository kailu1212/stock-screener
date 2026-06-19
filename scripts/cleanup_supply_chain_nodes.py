#!/usr/bin/env python3
"""對既有 stock_supply_chain 全部 record 重跑 validate_nodes，把垃圾節點清掉。

不打 LLM，純清洗。manual 記錄一律跳過。

用法：
    python scripts/cleanup_supply_chain_nodes.py                # 全部清洗
    python scripts/cleanup_supply_chain_nodes.py --dry-run      # 只印不寫
"""
from __future__ import annotations

import argparse
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from backend.database import SessionLocal
from backend.models import Stock, StockSupplyChain
from scripts.build_supply_chain_data import validate_nodes, strip_foundry_from_non_ic

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def main(dry_run: bool = False) -> None:
    db = SessionLocal()
    try:
        all_stocks = db.query(Stock.symbol, Stock.name, Stock.industry).all()
        valid_symbols = {r.symbol: r.name for r in all_stocks}
        industry_map = {r.symbol: r.industry for r in all_stocks}

        records = (
            db.query(StockSupplyChain)
            .filter(StockSupplyChain.model_version != "manual")
            .filter(StockSupplyChain.asset_type == "stock")
            .all()
        )
        logger.info("待清洗 %d 筆（已排除 manual + ETF）", len(records))

        total_before = total_after = 0
        changed = 0

        for rec in records:
            before_counts = {
                "upstream":   len(rec.upstream or []),
                "midstream":  len(rec.midstream or []),
                "downstream": len(rec.downstream or []),
            }
            total_before += sum(before_counts.values())

            new_up   = validate_nodes(rec.upstream,   rec.symbol, valid_symbols, "upstream")
            new_mid  = validate_nodes(rec.midstream,  rec.symbol, valid_symbols, "midstream")
            new_down = validate_nodes(rec.downstream, rec.symbol, valid_symbols, "downstream")

            # 跑 foundry strip
            tmp = {"upstream": new_up, "midstream": new_mid, "downstream": new_down}
            tmp = strip_foundry_from_non_ic(tmp, rec.symbol, industry_map.get(rec.symbol))
            new_up = tmp["upstream"]

            after_counts = {
                "upstream":   len(new_up),
                "midstream":  len(new_mid),
                "downstream": len(new_down),
            }
            total_after += sum(after_counts.values())

            if before_counts != after_counts:
                changed += 1
                delta = sum(before_counts.values()) - sum(after_counts.values())
                logger.info(
                    "%s 清掉 %d 個節點 (U:%d→%d M:%d→%d D:%d→%d)",
                    rec.symbol, delta,
                    before_counts["upstream"], after_counts["upstream"],
                    before_counts["midstream"], after_counts["midstream"],
                    before_counts["downstream"], after_counts["downstream"],
                )

            if not dry_run:
                rec.upstream   = new_up
                rec.midstream  = new_mid
                rec.downstream = new_down

        if not dry_run:
            db.commit()
            logger.info("已 commit 寫入 DB")
        else:
            logger.info("[dry-run] 未寫入 DB")

        logger.info(
            "完成：%d 筆有變動 / 共 %d 筆；總節點 %d → %d（清掉 %d）",
            changed, len(records), total_before, total_after, total_before - total_after,
        )
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="只印 log 不寫 DB")
    args = parser.parse_args()
    main(dry_run=args.dry_run)
