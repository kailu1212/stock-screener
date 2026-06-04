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
    recent = records[-days:]
    latest = records[-1]

    # 融資增減幅度：(末值 - 首值) / 首值 * 100
    mb_latest = latest.get("margin_balance")
    mb_oldest = records[0].get("margin_balance")
    if mb_latest is not None and mb_oldest is not None and mb_oldest > 0:
        margin_change_pct = round((mb_latest - mb_oldest) / mb_oldest * 100, 1)
    else:
        margin_change_pct = None  # 資料不足，放行

    return {
        "foreign_net_5d": sum(r.get("foreign_net") or 0 for r in recent),
        "trust_net_5d": sum(r.get("trust_net") or 0 for r in recent),
        "dealer_net_5d": sum(r.get("dealer_net") or 0 for r in recent),
        "margin_balance": mb_latest,
        "short_balance": latest.get("short_balance"),
        "margin_ratio": latest.get("margin_ratio"),
        "margin_change_pct": margin_change_pct,
    }
