from pydantic import BaseModel
from typing import Optional
from backend.screener.scoring import calc_quality_score, calc_activity_score


class ScreenerParams(BaseModel):
    # 市場篩選（空清單 = 不限，填 ["TWSE"] 只選上市，填 ["OTC"] 只選上櫃）
    markets: list[str] = []
    # 族群篩選（空清單 = 不限）
    sectors: list[str] = []

    # Step 1 基本面
    min_eps_forecast: float = 0.0
    min_gross_margin: float = 0.0
    min_revenue_yoy: float = 0.0
    max_pe: float = 9999.0
    min_dividend_yield: float = 0.0
    max_pb: float = 9999.0

    # Step 2 籌碼面
    foreign_net_positive: bool = False
    trust_net_positive: bool = False
    max_margin_ratio: float = 9999.0
    max_margin_change_pct: float = 9999.0  # 融資增減幅度上限（負值=要求遞減，如 -5 = 降幅≥5%）

    # Step 3 技術面
    above_ma20: bool = False
    above_ma60: bool = False
    max_kd_k: float = 100.0
    min_rsi: float = 0.0
    max_rsi: float = 100.0

    # 品質分下限（0 = 不限）
    min_quality_score: int = 0
    # 活躍度分下限（0 = 不限）
    min_activity_score: int = 0


def _passes_num(value, threshold, mode: str = "gte") -> bool:
    """value 為 None 時直接放行；threshold 為哨兵值（≤-9000 or ≥9000）時直接放行。"""
    if value is None:
        return True
    if mode == "gte" and threshold <= -9000:
        return True
    if mode == "lte" and threshold >= 9000:
        return True
    if mode == "gte":
        return value >= threshold
    return value <= threshold


def run_pipeline(stocks: list[dict], params: ScreenerParams) -> dict:
    # 市場前置篩選
    if params.markets:
        market_set = set(params.markets)
        stocks = [s for s in stocks if s.get("market") in market_set]

    # 族群前置篩選
    if params.sectors:
        sector_set = set(params.sectors)
        stocks = [s for s in stocks if s.get("industry") in sector_set]

    # Step 1: 基本面（無資料時放行）
    step1 = [
        s for s in stocks
        if _passes_num(s.get("eps_forecast"), params.min_eps_forecast, "gte")
        and _passes_num(s.get("gross_margin"), params.min_gross_margin, "gte")
        and _passes_num(s.get("revenue_yoy"), params.min_revenue_yoy, "gte")
        and _passes_num(s.get("pe"), params.max_pe, "lte")
        and _passes_num(s.get("dividend_yield"), params.min_dividend_yield, "gte")
        and _passes_num(s.get("pb_ratio"), params.max_pb, "lte")
    ]

    # Step 2: 籌碼面（無資料時放行）
    step2 = []
    for s in step1:
        fn = s.get("foreign_net_5d")
        tn = s.get("trust_net_5d")
        mr = s.get("margin_ratio")
        if params.foreign_net_positive and fn is not None and fn <= 0:
            continue
        if params.trust_net_positive and tn is not None and tn <= 0:
            continue
        if mr is not None and mr > params.max_margin_ratio:
            continue
        mc = s.get("margin_change_pct")
        if params.max_margin_change_pct < 9000 and mc is not None and mc > params.max_margin_change_pct:
            continue
        step2.append(s)

    # Step 3: 技術面（None 表示資料不足，放行；False 表示明確不符合，過濾）
    step3 = []
    for s in step2:
        ma20 = s.get("above_ma20")
        if params.above_ma20 and ma20 is False:
            continue
        ma60 = s.get("above_ma60")
        if params.above_ma60 and ma60 is False:
            continue
        kd = s.get("kd_k")
        if kd is not None and kd > params.max_kd_k:
            continue
        rsi = s.get("rsi14")
        if rsi is not None:
            if rsi < params.min_rsi or rsi > params.max_rsi:
                continue
        step3.append(s)

    # 計算兩個分數
    for s in step3:
        s["quality_score"]   = calc_quality_score(s)
        s["activity_score"]  = calc_activity_score(s)

    # 評分過濾
    if params.min_quality_score > 0:
        step3 = [s for s in step3 if s["quality_score"] >= params.min_quality_score]
    if params.min_activity_score > 0:
        step3 = [s for s in step3 if s["activity_score"] >= params.min_activity_score]

    return {
        "step1_count": len(step1),
        "step2_count": len(step2),
        "step3_count": len(step3),
        "results": step3,
    }
