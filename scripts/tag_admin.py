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
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from sqlalchemy.exc import NoResultFound

from backend.database import SessionLocal
from backend.services import tag_admin_service as svc
from backend.services.tag_normalize import find_alias_candidates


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
    try:
        svc.lock_symbol(args.symbol, db)
    except NoResultFound:
        print(f"✗ {args.symbol} 不存在")
        return
    svc.log_admin_action(f"lock {args.symbol}", "", db)
    if not args.dry_run:
        db.commit()
    print(f"✓ {args.symbol} 已 lock{' (dry-run)' if args.dry_run else ''}")


def cmd_unlock(args, db):
    try:
        svc.unlock_symbol(args.symbol, db)
    except NoResultFound:
        print(f"✗ {args.symbol} 不存在")
        return
    svc.log_admin_action(f"unlock {args.symbol}", "", db)
    if not args.dry_run:
        db.commit()
    print(f"✓ {args.symbol} 已 unlock{' (dry-run)' if args.dry_run else ''}")


def cmd_add(args, db):
    print(f"{args.symbol} 將新增 tag: {args.tag}")
    if not _confirm("確認套用?", args.yes):
        print("取消")
        return

    added = svc.add_tag(args.symbol, args.tag, db, lock=args.lock)
    if added:
        svc.log_admin_action(
            f"add {args.symbol} {args.tag}",
            f"lock={args.lock}",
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


def cmd_edit(args, db):
    stock = db.query(svc.Stock).filter_by(symbol=args.symbol).first()
    if not stock:
        print(f"✗ {args.symbol} 不存在")
        return

    current = [t.tag for t in svc.list_tags(args.symbol, db)]
    template = (
        f"# {args.symbol} - {stock.name}\n"
        f"# 每行一個 tag，'#' 開頭忽略、空行忽略\n"
        f"# 儲存退出後生效，自動 lock 此檔\n"
    )
    body = template + "\n".join(current) + "\n"

    editor = os.environ.get("EDITOR", "nano")
    with tempfile.NamedTemporaryFile(
        "w+", suffix=".tags.txt", delete=False, encoding="utf-8"
    ) as f:
        f.write(body)
        tmp_path = f.name

    try:
        try:
            subprocess.run([editor, tmp_path], check=True)
        except FileNotFoundError:
            print(f"✗ EDITOR 找不到: {editor}（請設定環境變數 $EDITOR）")
            return
        with open(tmp_path, encoding="utf-8") as f:
            new_tags = [
                line.strip() for line in f
                if line.strip() and not line.strip().startswith("#")
            ]
    finally:
        os.unlink(tmp_path)

    # 預覽 diff（service 內部不寫，先 dry-run 算）
    # 簡單做法：直接 set_tags 拿 diff，根據結果決定是否 commit
    diff = svc.set_tags(args.symbol, new_tags, db, lock=True)
    print(f"\n{args.symbol} 變更:")
    if diff["added"]:
        print(f"  + 新增: {', '.join(diff['added'])}")
    if diff["removed"]:
        print(f"  - 移除: {', '.join(diff['removed'])}")
    if not diff["added"] and not diff["removed"]:
        print("  (無變更)")
        # rollback 不必要的 lock=1 副作用
        db.rollback()
        return

    if not _confirm("確認套用?", args.yes):
        db.rollback()
        print("取消")
        return

    svc.log_admin_action(
        f"edit {args.symbol}",
        f"added={diff['added']}, removed={diff['removed']}",
        db,
    )
    if args.dry_run:
        db.rollback()
        print(f"✓ 已套用 (dry-run, 未寫入)")
    else:
        db.commit()
        print(f"✓ 已套用 + lock")


def cmd_alias_add(args, db):
    ok = svc.alias_add(args.alias, args.canonical, db)
    svc.log_admin_action(
        f"alias add '{args.alias}' -> '{args.canonical}'",
        f"new={ok}",
        db,
    )
    if not args.dry_run:
        db.commit()
    print(f"{'✓' if ok else '-'} alias '{args.alias}' -> '{args.canonical}'"
          f"{' (已存在)' if not ok else ''}"
          f"{' (dry-run)' if args.dry_run else ''}")


def cmd_alias_list(args, db):
    rows = svc.alias_list(db)
    if not rows:
        print("(無 alias)")
        return
    print(f"共 {len(rows)} 筆:")
    for a in rows:
        print(f"  '{a.alias}' -> '{a.canonical}'")


def cmd_alias_merge(args, db):
    print(f"將合併 '{args.alias}' -> '{args.canonical}'")
    if not _confirm("確認套用 (會 rewrite 既有 stock_tags)?", args.yes):
        print("取消")
        return
    report = svc.alias_merge(args.alias, args.canonical, db)
    svc.log_admin_action(
        f"alias merge '{args.alias}' -> '{args.canonical}'",
        str(report),
        db,
    )
    if args.dry_run:
        db.rollback()
        print(f"✓ 模擬完成 (dry-run, 未寫入)")
    else:
        db.commit()
    print(
        f"  - 影響 symbol: {report['affected_symbols']}\n"
        f"  - 移除重複: {report['deduped']}\n"
        f"  - 改寫 tag 字串: {report['rewritten']}"
    )


def cmd_alias_suggest(args, db):
    candidates = find_alias_candidates(db)
    if not candidates:
        print("沒有疑似同義 tag 對")
        return

    print(f"找到 {len(candidates)} 對疑似同義:")
    accepted = []
    for i, (alias, canonical, ac, cc) in enumerate(candidates, 1):
        prompt = (
            f"  [{i}] '{alias}' ({ac} 檔) -> '{canonical}' ({cc} 檔)?"
        )
        if _confirm(prompt, args.yes):
            accepted.append((alias, canonical))

    if not accepted:
        print("無接受項目")
        return

    print(f"\n套用 {len(accepted)} 對合併...")
    for alias, canonical in accepted:
        report = svc.alias_merge(alias, canonical, db)
        print(
            f"  '{alias}' -> '{canonical}': "
            f"symbols={report['affected_symbols']}, "
            f"dedup={report['deduped']}, rewrite={report['rewritten']}"
        )
    svc.log_admin_action(
        f"alias suggest accepted {len(accepted)} pairs",
        str(accepted)[:1500],
        db,
    )
    if args.dry_run:
        db.rollback()
        print("(dry-run 全 rollback)")
    else:
        db.commit()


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

    sp = sub.add_parser("edit", help="編輯整檔 tags（$EDITOR），自動 lock", parents=[_common])
    sp.add_argument("symbol")
    sp.set_defaults(func=cmd_edit)

    sp_alias = sub.add_parser("alias", help="同義詞管理", parents=[_common])
    sub_alias = sp_alias.add_subparsers(dest="alias_cmd", required=True)

    sp = sub_alias.add_parser("add", help="新增 alias 對應", parents=[_common])
    sp.add_argument("alias")
    sp.add_argument("canonical")
    sp.set_defaults(func=cmd_alias_add)

    sp = sub_alias.add_parser("list", help="列出所有 alias", parents=[_common])
    sp.set_defaults(func=cmd_alias_list)

    sp = sub_alias.add_parser(
        "merge", help="加 alias + 把現存 alias 記錄全部 normalize", parents=[_common]
    )
    sp.add_argument("alias")
    sp.add_argument("canonical")
    sp.set_defaults(func=cmd_alias_merge)

    sp = sub_alias.add_parser(
        "suggest",
        help="Bootstrap: 找出疑似同義 tag 對，互動確認（--yes 會一次接受所有候選，建議先用 --dry-run 預覽）",
        parents=[_common],
    )
    sp.set_defaults(func=cmd_alias_suggest)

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
