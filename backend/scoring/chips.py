from __future__ import annotations

from sqlalchemy.orm import Session

from backend.models import Chip, StockPrice


def calc_chips_score(symbol: str, db: Session) -> dict:
    chips = (
        db.query(Chip)
        .filter(Chip.symbol == symbol)
        .order_by(Chip.date.desc())
        .limit(6)
        .all()
    )
    if not chips:
        return {"score": None, "reasons": ["無籌碼資料"], "indicators": {}}

    recent5 = chips[:5]
    score = 50
    reasons: list[str] = []

    # ── 外資 / 投信 ──
    foreign_5d_shares = sum(c.foreign_net or 0 for c in recent5)
    trust_5d_shares   = sum(c.trust_net   or 0 for c in recent5)
    foreign_buy_days  = sum(1 for c in recent5 if (c.foreign_net or 0) > 0)
    trust_buy_days    = sum(1 for c in recent5 if (c.trust_net   or 0) > 0)

    dealer_5d_shares = sum(c.dealer_net or 0 for c in recent5)

    foreign_5d = round(foreign_5d_shares / 1000)
    trust_5d   = round(trust_5d_shares   / 1000)
    dealer_5d  = round(dealer_5d_shares  / 1000)

    if foreign_5d_shares > 0 and foreign_buy_days >= 4:
        score += 20
        reasons.append(f"籌碼：外資近 5 日整體偏多布局（買超 {foreign_buy_days} 天），主力吸籌。")
    elif foreign_5d_shares < 0 and foreign_buy_days <= 1:
        score -= 15
        reasons.append("籌碼：外資近 5 日持續流出調節，短線籌碼面承壓。")

    if trust_5d_shares > 0 and trust_buy_days >= 3:
        score += 15
        reasons.append(f"籌碼：投信本土鎖碼積極（買超 {trust_buy_days} 天），中線具備投信保護。")
    elif trust_5d_shares < 0:
        score -= 5

    # ── 融資餘額 ──
    margin_balance   = chips[0].margin_balance  if chips[0].margin_balance  is not None else None
    margin_balance_5d = chips[5].margin_balance if len(chips) >= 6 and chips[5].margin_balance else None

    margin_change_pct: float | None = None
    margin_signal = "NEUTRAL"

    if margin_balance is not None and margin_balance_5d and margin_balance_5d > 0:
        margin_change_pct = round((margin_balance - margin_balance_5d) / margin_balance_5d * 100, 1)

        # 法人買 + 融資減 → 籌碼由散戶流向法人
        law_buying = foreign_5d_shares > 0 and trust_5d_shares > 0
        if law_buying and margin_change_pct < 0:
            score += 10
            margin_signal = "CLEAN_CHIPS"
            reasons.append(f"籌碼：法人買超同時融資減少 {abs(margin_change_pct):.1f}%，籌碼趨於乾淨。")
        elif margin_change_pct > 5:
            # 判斷股價是否下跌（取最近 2 日收盤）
            prices = (
                db.query(StockPrice.close)
                .filter(StockPrice.symbol == symbol)
                .order_by(StockPrice.date.desc())
                .limit(2)
                .all()
            )
            if len(prices) >= 2 and prices[0].close < prices[1].close:
                score -= 10
                margin_signal = "MARGIN_PILE_UP"
                reasons.append(f"籌碼：股價下跌但融資逆勢增加 {margin_change_pct:.1f}%，散戶攤平、籌碼凌亂。")
            else:
                margin_signal = "MARGIN_UP"

    today = recent5[0]
    today_foreign = round((today.foreign_net or 0) / 1000)
    today_trust   = round((today.trust_net   or 0) / 1000)
    today_dealer  = round((today.dealer_net  or 0) / 1000)

    daily_breakdown = [
        {
            "date": c.date.isoformat(),
            "foreign": round((c.foreign_net or 0) / 1000),
            "trust":   round((c.trust_net   or 0) / 1000),
            "dealer":  round((c.dealer_net  or 0) / 1000),
        }
        for c in reversed(recent5)
    ]

    return {
        "score": max(0, min(100, score)),
        "reasons": reasons,
        "indicators": {
            "foreign_5d": foreign_5d,
            "trust_5d": trust_5d,
            "dealer_5d": dealer_5d,
            "today_foreign": today_foreign,
            "today_trust": today_trust,
            "today_dealer": today_dealer,
            "daily_breakdown": daily_breakdown,
            "margin_balance": margin_balance,
            "margin_change_pct": margin_change_pct,
            "margin_signal": margin_signal,
        },
    }
