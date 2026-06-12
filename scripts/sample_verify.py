#!/usr/bin/env python3
"""抽樣驗證：對指定 symbol list 重跑供應鏈生成並輸出審查 JSON。
用法：
    python scripts/sample_verify.py              # 跑預設 VERIFY_SYMBOLS
    python scripts/sample_verify.py --symbols 2330,2454
    python scripts/sample_verify.py --dry-run    # 不打 API，只印 symbol 清單
"""
from __future__ import annotations

import argparse
import json
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.database import SessionLocal
from backend.models import Stock
from backend.llm.nvidia_nim import call_nvidia_nim
from backend.llm.facts import gather_facts

VERIFY_SYMBOLS = [
    # AI Server
    "2330", "2454", "2382", "3231", "3661", "6451",
    # IC Design
    "2379", "3034", "3014", "4919", "3443",
    # OSAT
    "3711", "6239", "6147",
    # PCB
    "8046", "2383", "2368",
    # Power
    "2308", "6409",
]


def run(symbols: list[str], dry_run: bool) -> None:
    db = SessionLocal()
    stocks = {s.symbol: s for s in db.query(Stock).filter(Stock.symbol.in_(symbols)).all()}
    db.close()

    results = []
    total_nodes = 0
    kept_nodes = 0

    for sym in symbols:
        stock = stocks.get(sym)
        if not stock:
            print(f"[SKIP] {sym} not in DB")
            continue

        if dry_run:
            print(f"[DRY] {sym} {stock.name} ({stock.industry})")
            continue

        db2 = SessionLocal()
        try:
            facts = gather_facts(db2, sym)
        finally:
            db2.close()

        try:
            result = call_nvidia_nim(sym, stock.name, is_etf=False, industry=stock.industry, facts=facts)
        except Exception as e:
            print(f"[ERROR] {sym}: {e}")
            continue

        up = len(result.get("upstream") or [])
        mid = len(result.get("midstream") or [])
        down = len(result.get("downstream") or [])
        print(f"[OK] {sym} {stock.name}: up={up} mid={mid} down={down}")

        results.append({
            "symbol": sym,
            "name": stock.name,
            "industry": stock.industry,
            "one_liner": result.get("one_liner"),
            "tags": result.get("tags"),
            "upstream": result.get("upstream"),
            "midstream": result.get("midstream"),
            "downstream": result.get("downstream"),
        })

        for direction in ("upstream", "midstream", "downstream"):
            nodes = result.get(direction) or []
            total_nodes += len(nodes)
            kept_nodes += len(nodes)  # already post-validate (call_nvidia_nim doesn't validate, only batch script does)

    if results:
        out_path = "/tmp/sample_verify_result.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=2)
        print(f"\n結果寫入 {out_path}（{len(results)} 檔）")
        print(f"total nodes: {total_nodes}")

    if dry_run:
        print(f"\n[DRY-RUN] {len([s for s in symbols if s in stocks])} / {len(symbols)} symbols found in DB")


def main():
    parser = argparse.ArgumentParser(description="Supply chain sample verification")
    parser.add_argument("--symbols", help="逗號分隔的代號，例如：2330,2454")
    parser.add_argument("--dry-run", action="store_true", help="不打 API，只印 symbol 清單")
    args = parser.parse_args()

    symbols = args.symbols.split(",") if args.symbols else VERIFY_SYMBOLS
    run(symbols, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
