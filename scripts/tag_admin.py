#!/usr/bin/env python3
"""Tag 維運 CLI。

業務邏輯在 backend.services.tag_admin_service，本檔負責 argparse + 互動 prompt。

用法:
    python scripts/tag_admin.py list 2330
    python scripts/tag_admin.py search "AI伺服器"
    python scripts/tag_admin.py lock 2330
    python scripts/tag_admin.py unlock 2330
    python scripts/tag_admin.py add 2330 "CoWoS" [--lock] [--yes] [--dry-run]
    python scripts/tag_admin.py remove 2330 "錯誤tag" [--lock] [--yes] [--dry-run]
    python scripts/tag_admin.py edit 2330 [--yes] [--dry-run]
    python scripts/tag_admin.py alias add "AI 伺服器" "AI伺服器"
    python scripts/tag_admin.py alias list
    python scripts/tag_admin.py alias merge "AI 伺服器" "AI伺服器" [--yes] [--dry-run]
    python scripts/tag_admin.py alias suggest [--yes]

全域旗標:
    --dry-run: 只印變更、不寫 DB
    --yes: 略過 y/N 確認
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from backend.database import SessionLocal
from backend.services import tag_admin_service as svc


def _confirm(prompt: str, auto_yes: bool) -> bool:
    if auto_yes:
        return True
    ans = input(f"{prompt} [y/N] ").strip().lower()
    return ans == "y"


def cmd_list(args, db):
    tags = svc.list_tags(args.symbol, db)
    if not tags:
        print(f"{args.symbol}: (無 tag)")
        return
    stock = db.query(svc.Stock).filter_by(symbol=args.symbol).first()
    locked = "🔒" if (stock and stock.tags_locked) else ""
    print(f"{args.symbol} {stock.name if stock else ''} {locked}")
    for t in tags:
        src_mark = "(M)" if t.source == "manual" else "    "
        print(f"  {src_mark} {t.tag}")


def cmd_search(args, db):
    stocks = svc.search_by_tag(args.tag, db)
    if not stocks:
        print(f"tag '{args.tag}' 沒有符合的個股")
        return
    print(f"tag '{args.tag}' 共 {len(stocks)} 檔:")
    for s in stocks:
        print(f"  {s.symbol} {s.name}")


def cmd_lock(args, db):
    svc.lock_symbol(args.symbol, db)
    svc.log_admin_action(f"lock {args.symbol}", "", db)
    if not args.dry_run:
        db.commit()
    print(f"✓ {args.symbol} 已 lock{' (dry-run)' if args.dry_run else ''}")


def cmd_unlock(args, db):
    svc.unlock_symbol(args.symbol, db)
    svc.log_admin_action(f"unlock {args.symbol}", "", db)
    if not args.dry_run:
        db.commit()
    print(f"✓ {args.symbol} 已 unlock{' (dry-run)' if args.dry_run else ''}")


def cmd_add(args, db):
    # 顯示當前 tag 集合並確認
    current = {t.tag for t in svc.list_tags(args.symbol, db)}
    print(f"{args.symbol} 將新增 tag: {args.tag}")
    if not _confirm("確認套用?", args.yes):
        print("取消")
        return

    added = svc.add_tag(args.symbol, args.tag, db, lock=args.lock)
    svc.log_admin_action(
        f"add {args.symbol} {args.tag}",
        f"lock={args.lock}, new={added}",
        db,
    )
    if not args.dry_run:
        db.commit()
    if added:
        print(f"✓ 已新增{' + lock' if args.lock else ''}{' (dry-run)' if args.dry_run else ''}")
    else:
        print(f"- {args.symbol} 已經有 '{args.tag}'，未變更")


def cmd_remove(args, db):
    # 若 tag 不存在則提早離開，不需確認
    if args.tag not in {t.tag for t in svc.list_tags(args.symbol, db)}:
        print(f"- {args.symbol} 沒有 '{args.tag}'，無需操作")
        return

    print(f"{args.symbol} 將移除 tag: {args.tag}")
    if not _confirm("確認套用?", args.yes):
        print("取消")
        return

    removed = svc.remove_tag(args.symbol, args.tag, db, lock=args.lock)
    svc.log_admin_action(
        f"remove {args.symbol} {args.tag}",
        f"lock={args.lock}",
        db,
    )
    if not args.dry_run:
        db.commit()
    if removed and not args.lock:
        print(f"✓ 已移除{' (dry-run)' if args.dry_run else ''}")
        print(
            "⚠️  LLM 下次重跑可能再加回來。如要永久阻止，"
            f"請執行: tag_admin.py lock {args.symbol}"
        )
    elif removed:
        print(f"✓ 已移除 + lock{' (dry-run)' if args.dry_run else ''}")


def build_parser() -> argparse.ArgumentParser:
    _common = argparse.ArgumentParser(add_help=False)
    _common.add_argument(
        "--dry-run", action="store_true",
        default=argparse.SUPPRESS, help="只印變更、不寫 DB",
    )
    _common.add_argument(
        "--yes", action="store_true",
        default=argparse.SUPPRESS, help="略過確認",
    )

    p = argparse.ArgumentParser(
        prog="tag_admin.py", description="Tag 維運 CLI", parents=[_common]
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("list", help="列出某 symbol 的所有 tag", parents=[_common])
    sp.add_argument("symbol")
    sp.set_defaults(func=cmd_list)

    sp = sub.add_parser("search", help="找出某 tag 下的所有股票", parents=[_common])
    sp.add_argument("tag")
    sp.set_defaults(func=cmd_search)

    sp = sub.add_parser("lock", help="鎖定 symbol，LLM 重跑時跳過", parents=[_common])
    sp.add_argument("symbol")
    sp.set_defaults(func=cmd_lock)

    sp = sub.add_parser("unlock", help="解鎖 symbol", parents=[_common])
    sp.add_argument("symbol")
    sp.set_defaults(func=cmd_unlock)

    sp = sub.add_parser("add", help="新增 tag（source=manual）", parents=[_common])
    sp.add_argument("symbol")
    sp.add_argument("tag")
    sp.add_argument("--lock", action="store_true", help="加完同時 lock 此 symbol")
    sp.set_defaults(func=cmd_add)

    sp = sub.add_parser("remove", help="移除 tag", parents=[_common])
    sp.add_argument("symbol")
    sp.add_argument("tag")
    sp.add_argument("--lock", action="store_true", help="移除同時 lock 此 symbol")
    sp.set_defaults(func=cmd_remove)

    return p


def main():
    parser = build_parser()
    args = parser.parse_args()
    # parents=[_common] 同時掛 top-level 與 subparser 時，需用 SUPPRESS 避免後者覆蓋前者；
    # 補上預設值供 handler 統一使用
    if not hasattr(args, "dry_run"):
        args.dry_run = False
    if not hasattr(args, "yes"):
        args.yes = False
    db = SessionLocal()
    try:
        args.func(args, db)
    finally:
        db.close()


if __name__ == "__main__":
    main()
