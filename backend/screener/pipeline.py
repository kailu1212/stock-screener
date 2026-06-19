from pydantic import BaseModel
from typing import Optional
from sqlalchemy.orm import Session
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
    max_margin_change_pct: float = 9999.0     # 單日融資增減上限（負值=要求遞減）
    max_margin_change_pct_5d: float = 9999.0  # 5日累積融資增減上限（負值=要求遞減）

    # Step 3 技術面
    above_ma20: bool = False
    above_ma60: bool = False
    ma20_range_pct: float = 9999.0   # MA20 ± N%，空白=不限（9999 哨兵）
    ma60_range_pct: float = 9999.0   # MA60 ± N%
    max_kd_k: float = 100.0
    min_rsi: float = 0.0
    max_rsi: float = 100.0
    rsi_was_oversold: bool = False  # 近 10 日內曾觸 RSI < 30
    rsi_rising: bool = False        # 今日 RSI > 5 日前 RSI（方向向上）

    # 品質分下限（0 = 不限）
    min_quality_score: int = 0
    # 活躍度分下限（0 = 不限）
    min_activity_score: int = 0

    # 營收黑馬專用條件
    min_revenue_yoy_3m_avg: float = 0.0        # 近三月YoY均值下限（0=不限）
    revenue_yoy_12m_high: bool = False          # 最新YoY必須創12個月新高
    trust_net_today_positive: bool = False      # 投信今日買超 > 0
    min_foreign_net_ratio_vs_20d: float = 0.0  # 外資今日買超 ≥ N倍20日均值（0=不限）
    institutional_signal_any: bool = False      # True = 上兩條改為 OR 邏輯
    min_avg_volume: float = 0.0                 # 日均量下限（張，0=不限）
    min_volume_ratio_20d: float = 0.0           # 量比下限（今日/20日均，0=不限）

    # 概念股 tag 反查（AND 邏輯，空清單 = 不限）
    tags: list[str] = []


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


def run_pipeline(stocks: list[dict], params: ScreenerParams, db: Session | None = None) -> dict:
    # 市場前置篩選
    if params.markets:
        market_set = set(params.markets)
        stocks = [s for s in stocks if s.get("market") in market_set]

    # 族群前置篩選
    if params.sectors:
        sector_set = set(params.sectors)
        stocks = [s for s in stocks if s.get("industry") in sector_set]

    # Step 1: 基本面（無資料時放行）
    step1 = []
    for s in stocks:
        if not _passes_num(s.get("eps_forecast"), params.min_eps_forecast, "gte"):
            continue
        if not _passes_num(s.get("gross_margin"), params.min_gross_margin, "gte"):
            continue
        if not _passes_num(s.get("revenue_yoy"), params.min_revenue_yoy, "gte"):
            continue
        if not _passes_num(s.get("pe"), params.max_pe, "lte"):
            continue
        if not _passes_num(s.get("dividend_yield"), params.min_dividend_yield, "gte"):
            continue
        if not _passes_num(s.get("pb_ratio"), params.max_pb, "lte"):
            continue
        # 近三月YoY均值
        if params.min_revenue_yoy_3m_avg > 0:
            avg3 = s.get("revenue_yoy_3m_avg")
            if avg3 is not None and avg3 < params.min_revenue_yoy_3m_avg:
                continue
        # 12個月YoY新高
        if params.revenue_yoy_12m_high:
            is_high = s.get("revenue_yoy_12m_high")
            if is_high is False:
                continue
        step1.append(s)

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
        mc5 = s.get("margin_change_pct_5d")
        if params.max_margin_change_pct_5d < 9000 and mc5 is not None and mc5 > params.max_margin_change_pct_5d:
            continue
        step2.append(s)

    # Step 2b: 法人首買訊號（支援 OR 邏輯）
    step2b = []
    for s in step2:
        if params.institutional_signal_any:
            tnt = s.get("trust_net_today")
            fnt = s.get("foreign_net_today")
            fn20avg = s.get("foreign_net_20d_avg")
            ok_trust = (tnt is not None and tnt > 0)
            ok_foreign = (
                params.min_foreign_net_ratio_vs_20d > 0
                and fnt is not None
                and fn20avg is not None
                and fn20avg > 0
                and fnt >= fn20avg * params.min_foreign_net_ratio_vs_20d
            )
            if not (ok_trust or ok_foreign):
                continue
        else:
            if params.trust_net_today_positive:
                tnt = s.get("trust_net_today")
                if tnt is not None and tnt <= 0:
                    continue
            if params.min_foreign_net_ratio_vs_20d > 0:
                fnt = s.get("foreign_net_today")
                fn20avg = s.get("foreign_net_20d_avg")
                if fnt is not None and fn20avg is not None and fn20avg > 0:
                    if fnt < fn20avg * params.min_foreign_net_ratio_vs_20d:
                        continue
        step2b.append(s)

    # Step 3: 技術面（None 表示資料不足，放行；False 表示明確不符合，過濾）
    step3 = []
    for s in step2b:
        ma20 = s.get("above_ma20")
        if params.above_ma20 and ma20 is False:
            continue
        ma60 = s.get("above_ma60")
        if params.above_ma60 and ma60 is False:
            continue
        # MA20 ± % 範圍篩選（有設定時才啟用；above_ma20 已啟用時不重複過濾）
        if params.ma20_range_pct < 9000:
            close = s.get("latest_close")
            ma20v = s.get("ma20_val")
            if close is not None and ma20v is not None and ma20v > 0:
                if abs(close - ma20v) / ma20v * 100 > params.ma20_range_pct:
                    continue
        if params.ma60_range_pct < 9000:
            close = s.get("latest_close")
            ma60v = s.get("ma60_val")
            if close is not None and ma60v is not None and ma60v > 0:
                if abs(close - ma60v) / ma60v * 100 > params.ma60_range_pct:
                    continue
        kd = s.get("kd_k")
        if kd is not None and kd > params.max_kd_k:
            continue
        rsi = s.get("rsi14")
        if rsi is not None:
            if rsi < params.min_rsi or rsi > params.max_rsi:
                continue
        if params.rsi_was_oversold and not s.get("rsi_was_oversold", False):
            continue
        if params.rsi_rising and not s.get("rsi_rising", False):
            continue
            # 日均量 & 量比
        if params.min_avg_volume > 0:
            avol = s.get("avg_volume_20d")
            if avol is not None and avol < params.min_avg_volume:
                continue
        if params.min_volume_ratio_20d > 0:
            vr20 = s.get("volume_ratio_20d")
            if vr20 is not None and vr20 < params.min_volume_ratio_20d:
                continue
        step3.append(s)

    # Tag 反查（AND 邏輯）
    if params.tags and db is not None:
        from sqlalchemy import text as sa_text
        placeholders = ",".join(f"'{t}'" for t in params.tags)
        count = len(params.tags)
        matched = {
            row[0]
            for row in db.execute(
                sa_text(
                    f"SELECT symbol FROM stock_tags "
                    f"WHERE tag IN ({placeholders}) "
                    f"GROUP BY symbol HAVING COUNT(tag) = {count}"
                )
            ).fetchall()
        }
        step3 = [s for s in step3 if s["symbol"] in matched]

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
        "step2_count": len(step2b),
        "step3_count": len(step3),
        "results": step3,
    }
