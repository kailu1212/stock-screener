from typing import Optional


def calc_pe(price: float, eps_forecast: Optional[float]) -> Optional[float]:
    if not eps_forecast:
        return None
    return round(price / eps_forecast, 2)


def calc_revenue_yoy(current: float, previous_year: float) -> Optional[float]:
    if not previous_year:
        return None
    return round((current - previous_year) / previous_year * 100, 2)
