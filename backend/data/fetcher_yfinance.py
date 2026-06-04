import yfinance as yf
import pandas as pd
from datetime import date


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
            "open": row["Open"],
            "high": row["High"],
            "low": row["Low"],
            "close": row["Close"],
            "volume": int(row.get("Volume", 0)),
        }
        for d, row in df.iterrows()
    ]


def fetch_stock_list() -> list[dict]:
    """從 FinMind 取得台股清單；失敗時使用內建常用股清單。"""
    try:
        from FinMind.data import DataLoader
        dl = DataLoader()
        df = dl.taiwan_stock_info()
        result = [
            {"symbol": row["stock_id"], "name": row["stock_name"], "market": "TWSE"}
            for _, row in df.iterrows()
            if str(row["stock_id"]).isdigit() and len(str(row["stock_id"])) == 4
        ]
        if result:
            return result
    except Exception:
        pass

    # Fallback：常用台股清單（涵蓋主要權值股與各產業代表）
    return [
        {"symbol": "2330", "name": "台積電", "market": "TWSE"},
        {"symbol": "2317", "name": "鴻海", "market": "TWSE"},
        {"symbol": "2454", "name": "聯發科", "market": "TWSE"},
        {"symbol": "2308", "name": "台達電", "market": "TWSE"},
        {"symbol": "2382", "name": "廣達", "market": "TWSE"},
        {"symbol": "2303", "name": "聯電", "market": "TWSE"},
        {"symbol": "2881", "name": "富邦金", "market": "TWSE"},
        {"symbol": "2882", "name": "國泰金", "market": "TWSE"},
        {"symbol": "2886", "name": "兆豐金", "market": "TWSE"},
        {"symbol": "2891", "name": "中信金", "market": "TWSE"},
        {"symbol": "2892", "name": "第一金", "market": "TWSE"},
        {"symbol": "2884", "name": "玉山金", "market": "TWSE"},
        {"symbol": "2885", "name": "元大金", "market": "TWSE"},
        {"symbol": "1301", "name": "台塑", "market": "TWSE"},
        {"symbol": "1303", "name": "南亞", "market": "TWSE"},
        {"symbol": "1326", "name": "台化", "market": "TWSE"},
        {"symbol": "6505", "name": "台塑化", "market": "TWSE"},
        {"symbol": "2002", "name": "中鋼", "market": "TWSE"},
        {"symbol": "2412", "name": "中華電", "market": "TWSE"},
        {"symbol": "3711", "name": "日月光投控", "market": "TWSE"},
        {"symbol": "2379", "name": "瑞昱", "market": "TWSE"},
        {"symbol": "2395", "name": "研華", "market": "TWSE"},
        {"symbol": "3034", "name": "聯詠", "market": "TWSE"},
        {"symbol": "2408", "name": "南亞科", "market": "TWSE"},
        {"symbol": "2357", "name": "華碩", "market": "TWSE"},
        {"symbol": "2353", "name": "宏碁", "market": "TWSE"},
        {"symbol": "2301", "name": "光寶科", "market": "TWSE"},
        {"symbol": "2327", "name": "國巨", "market": "TWSE"},
        {"symbol": "2344", "name": "華邦電", "market": "TWSE"},
        {"symbol": "3008", "name": "大立光", "market": "TWSE"},
        {"symbol": "2376", "name": "技嘉", "market": "TWSE"},
        {"symbol": "2360", "name": "致茂", "market": "TWSE"},
        {"symbol": "4938", "name": "和碩", "market": "TWSE"},
        {"symbol": "2337", "name": "旺宏", "market": "TWSE"},
        {"symbol": "3045", "name": "台灣大", "market": "TWSE"},
        {"symbol": "4904", "name": "遠傳", "market": "TWSE"},
        {"symbol": "2207", "name": "和泰車", "market": "TWSE"},
        {"symbol": "2105", "name": "正新", "market": "TWSE"},
        {"symbol": "1216", "name": "統一", "market": "TWSE"},
        {"symbol": "2912", "name": "統一超", "market": "TWSE"},
        {"symbol": "2915", "name": "潤泰全", "market": "TWSE"},
        {"symbol": "9910", "name": "豐泰", "market": "TWSE"},
        {"symbol": "2618", "name": "長榮航", "market": "TWSE"},
        {"symbol": "2603", "name": "長榮", "market": "TWSE"},
        {"symbol": "2609", "name": "陽明", "market": "TWSE"},
        {"symbol": "2615", "name": "萬海", "market": "TWSE"},
        {"symbol": "3661", "name": "世芯-KY", "market": "TWSE"},
        {"symbol": "6669", "name": "緯穎", "market": "TWSE"},
        {"symbol": "2383", "name": "台光電", "market": "TWSE"},
        {"symbol": "6770", "name": "力積電", "market": "TWSE"},
        {"symbol": "6271", "name": "同欣電", "market": "TWSE"},
        {"symbol": "2049", "name": "上銀", "market": "TWSE"},
        {"symbol": "1590", "name": "亞德客-KY", "market": "TWSE"},
        {"symbol": "2385", "name": "群光", "market": "TWSE"},
        {"symbol": "3021", "name": "信邦", "market": "TPEx"},
        {"symbol": "2356", "name": "英業達", "market": "TWSE"},
        {"symbol": "2324", "name": "仁寶", "market": "TWSE"},
        {"symbol": "3231", "name": "緯創", "market": "TWSE"},
        {"symbol": "6415", "name": "矽力-KY", "market": "TPEx"},
        {"symbol": "3533", "name": "嘉澤", "market": "TPEx"},
        {"symbol": "5274", "name": "信驊", "market": "TPEx"},
        {"symbol": "6409", "name": "旭隼", "market": "TPEx"},
        {"symbol": "3105", "name": "穩懋", "market": "TWSE"},
        {"symbol": "2454", "name": "聯發科", "market": "TWSE"},
        {"symbol": "6239", "name": "力成", "market": "TWSE"},
        {"symbol": "3014", "name": "聯陽", "market": "TPEx"},
    ]
