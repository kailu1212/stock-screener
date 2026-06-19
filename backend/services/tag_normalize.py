"""Tag alias normalize 與同義詞偵測。

所有 tag 寫入路徑都應先呼叫 normalize_tag()，避免同義詞分散到不同記錄。
"""
from __future__ import annotations

import unicodedata
from collections import defaultdict

from sqlalchemy.orm import Session

from backend.models import StockTag, TagAlias


def normalize_tag(tag: str, db: Session) -> str:
    """命中 alias 時回傳 canonical；否則回傳 trim 後的原值。

    Alias 比對為精確比對（大小寫敏感、空格敏感）— 不做模糊匹配，
    避免「AI伺服器」誤被合併到「AI伺服器散熱」。
    """
    tag = tag.strip()
    if not tag:
        return tag
    alias = db.query(TagAlias).filter_by(alias=tag).first()
    return alias.canonical if alias else tag


def _signature(tag: str) -> str:
    """產生 tag 的「同義詞簽章」：移除空格 + 半形化 + 小寫。
    兩個 tag 簽章相同代表疑似同義。
    """
    # NFKC: 全形→半形、相容字元統一化
    normalized = unicodedata.normalize("NFKC", tag)
    # 移除所有空白（含全形空格）
    normalized = "".join(c for c in normalized if not c.isspace())
    return normalized.lower()


def find_alias_candidates(
    db: Session,
) -> list[tuple[str, str, int, int]]:
    """找出疑似同義的 tag 對。

    Returns:
        list of (alias, canonical, alias_count, canonical_count)
        按優先級選取 canonical：1. 無空格版本優先 2. NFKC 後等於本身優先 3. 成員數多優先。
        若已在 tag_aliases 表中，會被排除。
    """
    # 1. 統計每個現存 tag 的成員數
    rows = db.query(
        StockTag.tag,
        # SQLAlchemy 沒有原生 count，用 list comprehension 較直觀
    ).all()
    counts: dict[str, int] = defaultdict(int)
    for (t,) in rows:
        counts[t] += 1

    # 2. 已註冊的 alias 排除
    existing_aliases = {a.alias for a in db.query(TagAlias).all()}

    # 3. 按 signature 分群
    groups: dict[str, list[str]] = defaultdict(list)
    for t in counts:
        groups[_signature(t)].append(t)

    candidates: list[tuple[str, str, int, int]] = []
    for tags in groups.values():
        if len(tags) < 2:
            continue
        # canonical 選取優先級：
        # 1. 無空格的版本優先（空格是 alias 的特徵）
        # 2. NFKC 後等於本身（半形/ASCII 優先於全形）
        # 3. 成員數多的優先
        def _canonical_key(t: str) -> tuple:
            nfkc = unicodedata.normalize("NFKC", t)
            has_space = any(c.isspace() for c in t)
            is_nfkc = nfkc == t
            return (has_space, not is_nfkc, -counts[t])

        tags_sorted = sorted(tags, key=_canonical_key)
        canonical = tags_sorted[0]
        for alias in tags_sorted[1:]:
            if alias in existing_aliases:
                continue
            candidates.append((alias, canonical, counts[alias], counts[canonical]))
    return candidates
