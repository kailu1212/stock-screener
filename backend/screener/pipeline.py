from pydantic import BaseModel
from typing import Optional


class ScreenerParams(BaseModel):
    # Step 1 基本面
    min_eps_forecast: float = 0.0
    min_gross_margin: float = 0.0
    min_revenue_yoy: float = 0.0
    max_pe: float = 40.0

    # Step 2 籌碼面
    foreign_days: int = 5        # > 0 means require positive foreign_net_5d
    trust_days: int = 3          # > 0 means require positive trust_net_5d
    max_margin_ratio: float = 30.0

    # Step 3 技術面
    above_ma20: bool = True
    max_kd_k: float = 80.0


def run_pipeline(stocks: list[dict], params: ScreenerParams) -> dict:
    # Step 1: 基本面
    step1 = [
        s for s in stocks
        if (s.get("eps_forecast") or 0) >= params.min_eps_forecast
        and (s.get("gross_margin") or 0) >= params.min_gross_margin
        and (s.get("revenue_yoy") or 0) >= params.min_revenue_yoy
        and (s.get("pe") or 999) <= params.max_pe
    ]

    # Step 2: 籌碼面
    step2 = [
        s for s in step1
        if ((s.get("foreign_net_5d") or 0) > 0 or params.foreign_days == 0)
        and ((s.get("trust_net_5d") or 0) > 0 or params.trust_days == 0)
        and (s.get("margin_ratio") or 0) <= params.max_margin_ratio
    ]

    # Step 3: 技術面
    step3 = [
        s for s in step2
        if (not params.above_ma20 or s.get("above_ma20", False))
        and (s.get("kd_k") or 0) <= params.max_kd_k
    ]

    return {
        "step1_count": len(step1),
        "step2_count": len(step2),
        "step3_count": len(step3),
        "results": step3,
    }
