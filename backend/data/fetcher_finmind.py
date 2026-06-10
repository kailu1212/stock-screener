# backend/data/fetcher_finmind.py
import os
from datetime import date, datetime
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
    # FinMind 欄位: date, stock_id, buy, sell, name（無 diff 欄位，需自己計算）
    _FOREIGN = {"Foreign_Investor", "Foreign_Dealer_Self"}
    _TRUST   = {"Investment_Trust"}
    _DEALER  = {"Dealer_self", "Dealer_Hedging"}

    result = {}
    if inst_df is not None and not inst_df.empty:
        for _, row in inst_df.iterrows():
            d = str(row["date"])[:10]
            d_obj = date.fromisoformat(d)
            if d not in result:
                result[d] = {"symbol": symbol, "date": d_obj, "foreign_net": 0, "trust_net": 0, "dealer_net": 0}
            name = str(row.get("name", ""))
            try:
                diff = int(row.get("buy", 0)) - int(row.get("sell", 0))
            except (ValueError, TypeError):
                diff = 0
            if name in _FOREIGN:
                result[d]["foreign_net"] += diff
            elif name in _TRUST:
                result[d]["trust_net"] += diff
            elif name in _DEALER:
                result[d]["dealer_net"] += diff

    if margin_df is not None and not margin_df.empty:
        for _, row in margin_df.iterrows():
            d = str(row["date"])[:10]
            d_obj = date.fromisoformat(d)
            if d not in result:
                result[d] = {"symbol": symbol, "date": d_obj, "foreign_net": 0, "trust_net": 0, "dealer_net": 0}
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
        df = dl.taiwan_stock_month_revenue(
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
    """抓取財報（毛利率、EPS 等），period 格式為 'YYYY-MM-DD'（季報日期）。"""
    try:
        dl = _get_loader()
        df = dl.taiwan_stock_financial_statement(
            stock_id=symbol,
            start_date=start.isoformat(),
        )
        if df is None or df.empty:
            return []

        # 以 date 為 key 彙整各指標
        result: dict[str, dict] = {}
        for _, row in df.iterrows():
            period = str(row["date"])[:10]
            if period not in result:
                result[period] = {"symbol": symbol, "period": period}
            field = str(row.get("type", ""))
            value = row.get("value")
            if value is None:
                continue
            value = float(value)
            if field == "EPS":
                result[period]["eps"] = value
                result[period]["eps_forecast"] = value
            elif field == "GrossProfit":
                result[period]["_gross_profit"] = value
            elif field == "Revenue":
                result[period]["_revenue"] = value
            elif field == "OperatingIncome":
                result[period]["_op_income"] = value
            elif field == "IncomeAfterTaxes":
                result[period]["_net_income"] = value

        # 計算比率
        final = []
        for period, r in result.items():
            rev = r.get("_revenue") or 0
            if rev > 0:
                gp = r.get("_gross_profit")
                op = r.get("_op_income")
                ni = r.get("_net_income")
                if gp is not None:
                    r["gross_margin"] = round(gp / rev * 100, 1)
                if op is not None:
                    r["operating_margin"] = round(op / rev * 100, 1)
                if ni is not None:
                    r["net_margin"] = round(ni / rev * 100, 1)
                r["revenue"] = rev
            # 清除臨時欄位
            for k in ("_gross_profit", "_revenue", "_op_income", "_net_income"):
                r.pop(k, None)
            final.append(r)
        return final
    except Exception:
        return []


def fetch_prices_history_finmind(symbol: str, months: int = 3) -> list[dict]:
    """用 FinMind TaiwanStockPrice 抓取股票歷史日 K（上市+上櫃均可）。"""
    import os, requests
    from datetime import timedelta
    token = os.getenv("FINMIND_TOKEN", "")
    start = (date.today() - timedelta(days=months * 31)).isoformat()
    try:
        url = "https://api.finmindtrade.com/api/v4/data"
        r = requests.get(url, params={
            "dataset": "TaiwanStockPrice",
            "data_id": symbol,
            "start_date": start,
            "token": token,
        }, timeout=20)
        data = r.json().get("data", [])
        result = []
        for row in data:
            try:
                result.append({
                    "symbol": symbol,
                    "date": date.fromisoformat(str(row["date"])[:10]),
                    "open": float(row.get("open", 0)),
                    "high": float(row.get("max", 0)),
                    "low": float(row.get("min", 0)),
                    "close": float(row.get("close", 0)),
                    "volume": int(row.get("Trading_Volume", 0)),
                })
            except (KeyError, ValueError):
                continue
        return result
    except Exception:
        return []
