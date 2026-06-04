def calc_chips_summary(records: list[dict], days: int = 5) -> dict:
    if not records:
        return {
            "foreign_net_5d": 0,
            "trust_net_5d": 0,
            "dealer_net_5d": 0,
            "margin_balance": None,
            "short_balance": None,
            "margin_ratio": None,
            "margin_change_pct": None,  # 融資近期增減%（負=遞減）
        }
    # records 預期為 ASC 排序（舊→新），records[-1] 為最新
    recent = records[-days:]
    latest = records[-1]

    # 融資增減：標準算法 = (今日 - 昨日) / 昨日 × 100%（單日變化）
    mb_today = latest.get("margin_balance")
    mb_yesterday = records[-2].get("margin_balance") if len(records) >= 2 else None
    if mb_today is not None and mb_yesterday and mb_yesterday > 0:
        margin_change_pct = round((mb_today - mb_yesterday) / mb_yesterday * 100, 1)
        margin_change_lots = mb_today - mb_yesterday  # 單位：張（已是張，margin_balance 存的是張）
    else:
        margin_change_pct = None
        margin_change_lots = None

    return {
        "foreign_net_5d": sum(r.get("foreign_net") or 0 for r in recent),
        "trust_net_5d": sum(r.get("trust_net") or 0 for r in recent),
        "dealer_net_5d": sum(r.get("dealer_net") or 0 for r in recent),
        "margin_balance": mb_today,
        "short_balance": latest.get("short_balance"),
        "margin_ratio": latest.get("margin_ratio"),
        "margin_change_pct": margin_change_pct,
        "margin_change_lots": margin_change_lots,
    }
