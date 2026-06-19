"""Tag 系統 Phase 1 migration: 加欄位 + 新表。
Idempotent — 重跑安全（PRAGMA 檢查欄位存在）。

執行：
    docker compose exec backend python scripts/migrate_tag_system.py
"""
from __future__ import annotations

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from sqlalchemy import text
from backend.database import engine


def has_column(conn, table: str, column: str) -> bool:
    rows = conn.execute(text(f"PRAGMA table_info({table})")).fetchall()
    return any(r[1] == column for r in rows)


def has_table(conn, table: str) -> bool:
    r = conn.execute(
        text("SELECT name FROM sqlite_master WHERE type='table' AND name=:n"),
        {"n": table},
    ).first()
    return r is not None


def main():
    with engine.begin() as conn:
        # 1. stocks.tags_locked
        if not has_column(conn, "stocks", "tags_locked"):
            conn.execute(text(
                "ALTER TABLE stocks ADD COLUMN tags_locked INTEGER NOT NULL DEFAULT 0"
            ))
            print("✓ 新增 stocks.tags_locked")
        else:
            print("- stocks.tags_locked 已存在")

        # 2. stock_tags.source
        if not has_column(conn, "stock_tags", "source"):
            conn.execute(text(
                "ALTER TABLE stock_tags ADD COLUMN source VARCHAR(10) NOT NULL DEFAULT 'llm'"
            ))
            print("✓ 新增 stock_tags.source")
        else:
            print("- stock_tags.source 已存在")

        # 3. stock_tags.updated_at
        if not has_column(conn, "stock_tags", "updated_at"):
            conn.execute(text(
                "ALTER TABLE stock_tags ADD COLUMN updated_at DATETIME"
            ))
            print("✓ 新增 stock_tags.updated_at")
        else:
            print("- stock_tags.updated_at 已存在")

        # 4. tag_aliases 表
        if not has_table(conn, "tag_aliases"):
            conn.execute(text("""
                CREATE TABLE tag_aliases (
                    alias VARCHAR(50) PRIMARY KEY,
                    canonical VARCHAR(50) NOT NULL,
                    created_at DATETIME NOT NULL
                )
            """))
            conn.execute(text(
                "CREATE INDEX idx_tag_aliases_canonical ON tag_aliases(canonical)"
            ))
            print("✓ 建立 tag_aliases 表 + 索引")
        else:
            print("- tag_aliases 已存在")

    print("\nMigration 完成。")


if __name__ == "__main__":
    main()
