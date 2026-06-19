"""Tag admin 業務邏輯。

CLI（scripts/tag_admin.py）是這個 service 的薄殼。
所有 service 函式都不負責使用者互動（confirm prompt、stdout 印出），
這些屬於 CLI 層的責任，方便單元測試。
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session
from sqlalchemy.exc import NoResultFound

from backend.models import Stock, StockTag, SyncLog, TagAlias
from backend.services.tag_normalize import normalize_tag


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _get_stock(symbol: str, db: Session) -> Stock:
    stock = db.query(Stock).filter_by(symbol=symbol).first()
    if not stock:
        raise NoResultFound(f"symbol {symbol} 不存在於 stocks 表")
    return stock


def list_tags(symbol: str, db: Session) -> list[StockTag]:
    return db.query(StockTag).filter_by(symbol=symbol).order_by(StockTag.tag).all()


def search_by_tag(tag: str, db: Session) -> list[Stock]:
    tag = normalize_tag(tag, db)
    symbols = [
        s for (s,) in db.query(StockTag.symbol).filter_by(tag=tag).all()
    ]
    if not symbols:
        return []
    return db.query(Stock).filter(Stock.symbol.in_(symbols)).order_by(Stock.symbol).all()


def lock_symbol(symbol: str, db: Session) -> None:
    stock = _get_stock(symbol, db)
    stock.tags_locked = 1


def unlock_symbol(symbol: str, db: Session) -> None:
    stock = _get_stock(symbol, db)
    stock.tags_locked = 0


def add_tag(
    symbol: str,
    tag: str,
    db: Session,
    *,
    lock: bool = False,
) -> bool:
    """新增 tag，source='manual'。回傳 True 表示新增、False 代表已存在。"""
    stock = _get_stock(symbol, db)
    tag = normalize_tag(tag, db)
    if not tag:
        raise ValueError("tag 不可為空")
    if len(tag) > 50:
        raise ValueError("tag 長度超過 50 字元")

    existing = db.query(StockTag).filter_by(symbol=symbol, tag=tag).first()
    if existing:
        return False
    db.add(StockTag(symbol=symbol, tag=tag, source="manual", updated_at=_now()))
    if lock:
        stock.tags_locked = 1
    return True


def remove_tag(
    symbol: str,
    tag: str,
    db: Session,
    *,
    lock: bool = False,
) -> bool:
    """移除 tag。回傳 True 表示刪除、False 表示不存在。"""
    stock = _get_stock(symbol, db)
    tag = normalize_tag(tag, db)
    existing = db.query(StockTag).filter_by(symbol=symbol, tag=tag).first()
    if not existing:
        return False
    db.delete(existing)
    if lock:
        stock.tags_locked = 1
    return True


def set_tags(
    symbol: str,
    tags: list[str],
    db: Session,
    *,
    lock: bool = True,
) -> dict:
    """重設 symbol 的整套 tags（edit 命令使用）。預設自動 lock。

    Returns: {"added": [...], "removed": [...]}
    """
    stock = _get_stock(symbol, db)

    # Normalize + dedupe，保留順序
    seen: set[str] = set()
    normalized: list[str] = []
    for t in tags:
        n = normalize_tag(t, db)
        if not n or n in seen:
            continue
        if len(n) > 50:
            raise ValueError(f"tag '{n}' 長度超過 50 字元")
        seen.add(n)
        normalized.append(n)

    current = {t.tag for t in list_tags(symbol, db)}
    target = set(normalized)
    added = sorted(target - current)
    removed = sorted(current - target)

    # 套用變更
    if removed:
        db.query(StockTag).filter(
            StockTag.symbol == symbol,
            StockTag.tag.in_(removed),
        ).delete(synchronize_session=False)
    for t in added:
        db.add(StockTag(symbol=symbol, tag=t, source="manual", updated_at=_now()))

    if lock:
        stock.tags_locked = 1

    return {"added": added, "removed": removed}


def log_admin_action(action: str, payload: str, db: Session) -> None:
    """記錄到 sync_logs（sync_type='tag_admin'，VARCHAR(20) 限制 OK）。"""
    now = _now()
    db.add(SyncLog(
        sync_type="tag_admin",
        status="ok",
        records=None,
        error_msg=f"{action} | {payload}"[:2000],
        started_at=now,
        finished_at=now,
    ))


def alias_add(alias: str, canonical: str, db: Session) -> bool:
    """新增 alias 對應。回傳 True 表示新增、False 已存在。

    不阻止 canonical 本身也是另一個 alias（鏈式），
    但實務上 alias_merge 會在後續處理時打破鏈。
    """
    alias = alias.strip()
    canonical = canonical.strip()
    if not alias or not canonical:
        raise ValueError("alias/canonical 不可為空")
    if alias == canonical:
        raise ValueError("alias 不可等於 canonical")
    if db.query(TagAlias).filter_by(alias=alias).first():
        return False
    db.add(TagAlias(alias=alias, canonical=canonical, created_at=_now()))
    return True


def alias_list(db: Session) -> list[TagAlias]:
    """回傳所有 alias，依 canonical、alias 排序。"""
    return db.query(TagAlias).order_by(TagAlias.canonical, TagAlias.alias).all()


def alias_merge(alias: str, canonical: str, db: Session) -> dict:
    """加 alias + 把所有現存的 alias tag 記錄合併到 canonical。

    Returns:
        {"affected_symbols": N, "deduped": N, "rewritten": N}
    """
    alias_add(alias, canonical, db)

    # 找出所有掛 alias 的記錄
    alias_records = db.query(StockTag).filter_by(tag=alias).all()
    affected_symbols = {r.symbol for r in alias_records}

    # 哪些 symbol 已經有 canonical → 直接刪 alias 那筆（避免 unique 衝突）
    has_canonical = {
        s for (s,) in db.query(StockTag.symbol)
        .filter(StockTag.tag == canonical, StockTag.symbol.in_(affected_symbols))
        .all()
    }

    deduped = 0
    rewritten = 0
    for rec in alias_records:
        if rec.symbol in has_canonical:
            db.delete(rec)
            deduped += 1
        else:
            rec.tag = canonical
            rec.updated_at = _now()
            rewritten += 1

    return {
        "affected_symbols": len(affected_symbols),
        "deduped": deduped,
        "rewritten": rewritten,
    }
