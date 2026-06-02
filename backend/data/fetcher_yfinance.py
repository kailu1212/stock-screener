import yfinance as yf
import pandas as pd
from datetime import date
from typing import Optional


def fetch_prices(symbol: str, start: date, end: date) -> list[dict]:
    """抓取單一股票 OHLCV，回傳 list of dict。symbol 為台股代號如 '2330'。"""
    ticker = yf.Ticker(f"{symbol}.TW")
    df = ticker.history(start=start.isoformat(), end=end.isoformat())
    if df.empty:
        return []
    df.index = pd.to_datetime(df.index).date
    return [
        {
            "symbol": symbol,
            "date": d,
            "open": row.get("Open"),
            "high": row.get("High"),
            "low": row.get("Low"),
            "close": row.get("Close"),
            "volume": int(row.get("Volume", 0)),
        }
        for d, row in df.iterrows()
    ]


def fetch_stock_list() -> list[dict]:
    """從 FinMind 或靜態清單取得所有上市上櫃股票代號與名稱。"""
    try:
        from finmind.data import DataLoader
        dl = DataLoader()
        df = dl.taiwan_stock_info()
        return [
            {"symbol": row["stock_id"], "name": row["stock_name"], "market": "TWSE"}
            for _, row in df.iterrows()
            if str(row["stock_id"]).isdigit() and len(str(row["stock_id"])) == 4
        ]
    except Exception:
        return []
