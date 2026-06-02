def calc_chips_summary(records: list[dict], days: int = 5) -> dict:
    if not records:
        return {
            "foreign_net_5d": 0,
            "trust_net_5d": 0,
            "dealer_net_5d": 0,
            "margin_balance": None,
            "short_balance": None,
            "margin_ratio": None,
        }
    recent = records[-days:]
    latest = records[-1]
    return {
        "foreign_net_5d": sum(r.get("foreign_net") or 0 for r in recent),
        "trust_net_5d": sum(r.get("trust_net") or 0 for r in recent),
        "dealer_net_5d": sum(r.get("dealer_net") or 0 for r in recent),
        "margin_balance": latest.get("margin_balance"),
        "short_balance": latest.get("short_balance"),
        "margin_ratio": latest.get("margin_ratio"),
    }
