"""validate_relation V1：供應鏈節點 relation 語意篩選，pure functions。"""
from __future__ import annotations

# Rule A: 出現在 upstream relation 中時，代表方向倒置 → drop
_UPSTREAM_WRONG = ["ODM", "OEM", "品牌", "終端", "組裝"]

# Rule B: 出現在 downstream relation 中時，代表方向倒置 → drop
_DOWNSTREAM_WRONG = ["晶圓代工", "流片", "材料", "設備"]

# Rule C: 零資訊詞彙黑名單 → drop（任何 direction）
_NO_INFO_RELATIONS = frozenset([
    "客戶", "供應商", "合作夥伴", "同業", "競爭者", "上游廠商", "下游廠商",
])

# Rule C: relation 最少長度（含空格）
_MIN_RELATION_LEN = 12


def validate_relation(relation: str, direction: str) -> str:
    """回傳 'keep' 或 'drop'。

    Rules:
        A. upstream + 下游詞 → drop
        B. downstream + 上游詞 → drop
        C. 零資訊（黑名單或 < 12 字） → drop（所有方向）
    """
    stripped = relation.strip()

    # Rule C: blacklist
    if stripped in _NO_INFO_RELATIONS:
        return "drop"

    # Rule C: too short
    if len(stripped) < _MIN_RELATION_LEN:
        return "drop"

    # Rule A/B only apply to upstream/downstream
    if direction == "upstream" and any(kw in stripped for kw in _UPSTREAM_WRONG):
        return "drop"

    if direction == "downstream" and any(kw in stripped for kw in _DOWNSTREAM_WRONG):
        return "drop"

    return "keep"
