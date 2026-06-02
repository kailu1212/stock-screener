from backend.indicators.chips import calc_chips_summary

def make_chips_records():
    return [
        {"date": "2026-05-27", "foreign_net": 5000, "trust_net": 2000, "dealer_net": -500,
         "margin_balance": 50000, "short_balance": 3000, "margin_ratio": 6.0},
        {"date": "2026-05-28", "foreign_net": 8000, "trust_net": 3000, "dealer_net": 200,
         "margin_balance": 52000, "short_balance": 3200, "margin_ratio": 6.15},
        {"date": "2026-05-29", "foreign_net": 3000, "trust_net": 1500, "dealer_net": 100,
         "margin_balance": 53000, "short_balance": 3100, "margin_ratio": 5.85},
        {"date": "2026-05-30", "foreign_net": 6000, "trust_net": 2800, "dealer_net": 300,
         "margin_balance": 54000, "short_balance": 3050, "margin_ratio": 5.65},
        {"date": "2026-06-02", "foreign_net": 9000, "trust_net": 4000, "dealer_net": 500,
         "margin_balance": 55000, "short_balance": 2900, "margin_ratio": 5.27},
    ]

def test_chips_summary_foreign_net_5d():
    records = make_chips_records()
    result = calc_chips_summary(records, days=5)
    assert result["foreign_net_5d"] == sum(r["foreign_net"] for r in records[-5:])

def test_chips_summary_trust_net_5d():
    records = make_chips_records()
    result = calc_chips_summary(records, days=5)
    assert result["trust_net_5d"] == sum(r["trust_net"] for r in records[-5:])

def test_chips_summary_latest_margin_ratio():
    records = make_chips_records()
    result = calc_chips_summary(records, days=5)
    assert result["margin_ratio"] == 5.27

def test_chips_summary_empty_returns_defaults():
    result = calc_chips_summary([], days=5)
    assert result["foreign_net_5d"] == 0
    assert result["trust_net_5d"] == 0
    assert result["margin_ratio"] is None
