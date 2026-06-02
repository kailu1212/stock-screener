# backend/data/fetcher_finmind.py
import os
from datetime import date
from FinMind.data import DataLoader
from dotenv import load_dotenv

load_dotenv()
_TOKEN = os.getenv("FINMIND_TOKEN", "")

def _get_loader() -> DataLoader:
    dl = DataLoader()
    if _TOKEN:
        dl.login_by_token(api_token=_TOKEN)
    return dl

def fetch_chips(symbol: str, start: date, end: date) -> list[dict]:
    """抓取三大法人買賣超 + 融資融券，整合為每日一筆。"""
    try:
        dl = _get_loader()
        inst_df = dl.taiwan_stock_institutional_investors(
            stock_id=symbol,
            start_date=start.isoformat(),
            end_date=end.isoformat(),
        )
        margin_df = dl.taiwan_stock_margin_purchase_short_sale(
            stock_id=symbol,
            start_date=start.isoformat(),
            end_date=end.isoformat(),
        )
        return _merge_chips(symbol, inst_df, margin_df)
    except Exception:
        return []

def _merge_chips(symbol: str, inst_df, margin_df) -> list[dict]:
    result = {}
    if inst_df is not None and not inst_df.empty:
        for _, row in inst_df.iterrows():
            d = str(row["date"])[:10]
            if d not in result:
                result[d] = {"symbol": symbol, "date": d, "foreign_net": 0, "trust_net": 0, "dealer_net": 0}
            name = row.get("name", "")
            diff = int(row.get("diff", 0))
            if "外資" in str(name):
                result[d]["foreign_net"] += diff
            elif "投信" in str(name):
                result[d]["trust_net"] += diff
            elif "自營" in str(name):
                result[d]["dealer_net"] += diff

    if margin_df is not None and not margin_df.empty:
        for _, row in margin_df.iterrows():
            d = str(row["date"])[:10]
            if d not in result:
                result[d] = {"symbol": symbol, "date": d, "foreign_net": None, "trust_net": None, "dealer_net": None}
            result[d]["margin_balance"] = int(row.get("MarginPurchaseBalance", 0))
            result[d]["short_balance"] = int(row.get("ShortSaleBalance", 0))
            mb = result[d].get("margin_balance", 1) or 1
            sb = result[d].get("short_balance", 0) or 0
            result[d]["margin_ratio"] = round(sb / mb * 100, 2) if mb > 0 else 0.0

    return list(result.values())

def fetch_monthly_revenue(symbol: str, start: date) -> list[dict]:
    """抓取月營收，period 格式為 'YYYY-MM'。"""
    try:
        dl = _get_loader()
        df = dl.taiwan_stock_monthly_revenue(
            stock_id=symbol,
            start_date=start.isoformat(),
        )
        if df is None or df.empty:
            return []
        return [
            {
                "symbol": symbol,
                "period": f"{int(row['revenue_year'])}-{int(row['revenue_month']):02d}",
                "revenue": float(row.get("revenue", 0)),
            }
            for _, row in df.iterrows()
        ]
    except Exception:
        return []

def fetch_fundamentals(symbol: str, start: date) -> list[dict]:
    """抓取財報（毛利率、EPS 等），period 格式為 'YYYYQn'。"""
    try:
        dl = _get_loader()
        df = dl.taiwan_stock_financial_statement(
            stock_id=symbol,
            start_date=start.isoformat(),
        )
        if df is None or df.empty:
            return []
        result = {}
        for _, row in df.iterrows():
            period = f"{row['year']}Q{row['quarter']}"
            if period not in result:
                result[period] = {"symbol": symbol, "period": period}
            field = str(row.get("type", ""))
            value = float(row.get("value", 0) or 0)
            if "EPS" in field:
                result[period]["eps"] = value
            elif "毛利率" in field:
                result[period]["gross_margin"] = value
            elif "營業利益率" in field:
                result[period]["operating_margin"] = value
            elif "淨利率" in field:
                result[period]["net_margin"] = value
        return list(result.values())
    except Exception:
        return []
