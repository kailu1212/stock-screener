def calc_quality_score(s: dict) -> int:
    """
    基本面品質分（0~100）：EPS、PE、毛利率、YoY 營收、券資比
    反映公司本身的體質，每季更新，穩定。
    raw max = 12+10+10+8+8 = 48 → 正規化至 100
    """
    raw = 0

    eps = s.get("eps_forecast")
    if eps is not None:
        if eps > 5:   raw += 12
        elif eps > 2: raw += 9
        elif eps > 0: raw += 5

    pe = s.get("pe")
    if pe is not None and eps is not None and eps > 0:
        if pe <= 12:   raw += 10
        elif pe <= 20: raw += 8
        elif pe <= 30: raw += 4

    gm = s.get("gross_margin")
    if gm is not None:
        if gm >= 50:   raw += 10
        elif gm >= 30: raw += 7
        elif gm >= 15: raw += 4
        else:          raw += 1

    yoy = s.get("revenue_yoy")
    if yoy is not None:
        if yoy >= 20:  raw += 8
        elif yoy >= 5: raw += 6
        elif yoy >= 0: raw += 3

    mr = s.get("margin_ratio")
    if mr is not None:
        if mr <= 10:   raw += 8
        elif mr <= 25: raw += 5
        elif mr <= 50: raw += 2
    else:
        raw += 4  # 無資料給略偏低中間值

    return round(raw / 48 * 100)


def calc_activity_score(s: dict) -> int:
    """
    市場活躍度分（0~100）：外資、投信、量比、站上月線、RSI
    反映當下市場關注度與動能，每日變動。
    raw max = 12+10+10+10+10 = 52 → 正規化至 100
    """
    raw = 0

    fn = s.get("foreign_net_today")
    if fn is not None:
        lots = round(fn / 1000)
        if lots > 5000:    raw += 12
        elif lots > 0:     raw += 8
        elif lots > -1000: raw += 3
    # 無資料 → 0（明確沒有法人關注）

    tn = s.get("trust_net_today")
    if tn is not None:
        tlots = round(tn / 1000)
        if tlots > 500:    raw += 10
        elif tlots > 0:    raw += 7
        elif tlots >= -100: raw += 3
    # 無資料 → 0

    vr = s.get("volume_ratio")
    if vr is not None:
        if vr >= 2:     raw += 10
        elif vr >= 1.5: raw += 8
        elif vr >= 0.8: raw += 5
        else:           raw += 2
    else:
        raw += 4  # 無資料給略偏低中間值

    above_ma20 = s.get("above_ma20")
    raw += 10 if above_ma20 else 2

    rsi = s.get("rsi14")
    if rsi is not None:
        if rsi < 30:    raw += 8
        elif rsi <= 70: raw += 10
        else:           raw += 3
    else:
        raw += 5  # 無資料給中間值

    return round(raw / 52 * 100)
