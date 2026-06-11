from __future__ import annotations

from sqlalchemy.orm import Session

from backend.models import Chip


def calc_chips_score(symbol: str, db: Session) -> dict:
    """即時計算籌碼面量化評分（ETF 請在 router 層跳過此呼叫）。

    Returns:
        {
            "score": int | None,
            "reasons": list[str]
        }
    """
    chips = (
        db.query(Chip)
        .filter(Chip.symbol == symbol)
        .order_by(Chip.date.desc())
        .limit(5)
        .all()
    )
    if not chips:
        return {"score": None, "reasons": ["無籌碼資料"]}

    score = 50
    reasons: list[str] = []

    foreign_5d = sum(c.foreign_net or 0 for c in chips)
    trust_5d = sum(c.trust_net or 0 for c in chips)
    foreign_buy_days = sum(1 for c in chips if (c.foreign_net or 0) > 0)
    trust_buy_days = sum(1 for c in chips if (c.trust_net or 0) > 0)

    if foreign_5d > 0 and foreign_buy_days >= 4:
        score += 20
        reasons.append(f"籌碼：外資近 5 日整體偏多布局（買超 {foreign_buy_days} 天），主力吸籌。")
    elif foreign_5d < 0 and foreign_buy_days <= 1:
        score -= 15
        reasons.append("籌碼：外資近 5 日持續流出調節，短線籌碼面承壓。")

    if trust_5d > 0 and trust_buy_days >= 3:
        score += 15
        reasons.append(f"籌碼：投信本土鎖碼積極（買超 {trust_buy_days} 天），中線具備投信保護。")
    elif trust_5d < 0:
        score -= 5

    return {"score": max(0, min(100, score)), "reasons": reasons}
