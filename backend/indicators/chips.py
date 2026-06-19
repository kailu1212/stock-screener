def calc_chips_summary(records: list[dict], days: int = 5) -> dict:
    if not records:
        return {
            "foreign_net_5d": 0,
            "trust_net_5d": 0,
            "dealer_net_5d": 0,
            "margin_balance": None,
            "short_balance": None,
            "margin_ratio": None,
            "margin_change_pct": None,    # 單日變化（今日 vs 昨日）
            "margin_change_lots": None,
            "margin_change_pct_5d": None, # 5日累積變化（今日 vs 5日前）
        }
    # records 預期為 ASC 排序（舊→新），records[-1] 為最新
    recent = records[-days:]
    latest = records[-1]

    mb_today = latest.get("margin_balance")

    # 融資單日：(今日 - 昨日) / 昨日 × 100%
    mb_yesterday = records[-2].get("margin_balance") if len(records) >= 2 else None
    if mb_today is not None and mb_yesterday and mb_yesterday > 0:
        margin_change_pct = round((mb_today - mb_yesterday) / mb_yesterday * 100, 1)
        margin_change_lots = mb_today - mb_yesterday
    else:
        margin_change_pct = None
        margin_change_lots = None

    # 融資5日累積：(今日 - 5日前) / 5日前 × 100%
    mb_5d_ago = records[-6].get("margin_balance") if len(records) >= 6 else None
    if mb_today is not None and mb_5d_ago and mb_5d_ago > 0:
        margin_change_pct_5d = round((mb_today - mb_5d_ago) / mb_5d_ago * 100, 1)
    else:
        margin_change_pct_5d = None

    return {
        "foreign_net_5d": sum(r.get("foreign_net") or 0 for r in recent),
        "trust_net_5d": sum(r.get("trust_net") or 0 for r in recent),
        "dealer_net_5d": sum(r.get("dealer_net") or 0 for r in recent),
        "margin_balance": mb_today,
        "short_balance": latest.get("short_balance"),
        "margin_ratio": latest.get("margin_ratio"),
        "margin_change_pct": margin_change_pct,
        "margin_change_lots": margin_change_lots,
        "margin_change_pct_5d": margin_change_pct_5d,
    }
