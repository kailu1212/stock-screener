import requests
import pandas as pd
from datetime import date, timedelta

_HEADERS = {"User-Agent": "Mozilla/5.0"}

def _twse_get(url: str, params: dict) -> dict:
    r = requests.get(url, params=params, headers=_HEADERS, timeout=15)
    r.raise_for_status()
    return r.json()


def _parse_float(v) -> float | None:
    try:
        return float(v) if v not in ("-", "--", "", None) else None
    except (ValueError, TypeError):
        return None


def _parse_int(v) -> int:
    try:
        return int(str(v).replace(",", "")) if v not in ("-", "--", "", None) else 0
    except (ValueError, TypeError):
        return 0


def fetch_all_prices_today() -> list[dict]:
    """
    批次查詢 mis.twse.com.tw 即時行情，取得今日全市場收盤價。
    先用 STOCK_DAY_ALL 取得上市股票代碼清單，再分批查詢即時行情（每批 100 支）。
    交易時段內回傳即時成交價；收盤後（13:30）回傳當日收盤價。
    """
    # Step 1: 取得上市股票代碼清單
    try:
        all_data = requests.get(
            "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL",
            headers=_HEADERS,
            timeout=15,
        ).json()
        symbols = [
            row["Code"] for row in all_data
            if row.get("Code", "").isdigit() and len(row.get("Code", "")) == 4
        ]
    except Exception:
        return []

    if not symbols:
        return []

    # Step 2: 批次查詢即時行情（每批 100 支）
    result = []
    for i in range(0, len(symbols), 100):
        batch = symbols[i:i + 100]
        ex_ch = "|".join(f"tse_{s}.tw" for s in batch)
        try:
            data = requests.get(
                "https://mis.twse.com.tw/stock/api/getStockInfo.jsp",
                params={"ex_ch": ex_ch, "json": "1", "delay": "0"},
                headers=_HEADERS,
                timeout=15,
            ).json()
        except Exception:
            continue

        for row in data.get("msgArray", []):
            code = row.get("c", "")
            if not (code.isdigit() and len(code) == 4):
                continue
            close_val = _parse_float(row.get("z"))
            if close_val is None:
                continue
            d_str = row.get("d", "")
            try:
                trade_date = date(int(d_str[:4]), int(d_str[4:6]), int(d_str[6:8]))
            except (ValueError, IndexError):
                trade_date = date.today()
            result.append({
                "symbol": code,
                "date": trade_date,
                "open": _parse_float(row.get("o")),
                "high": _parse_float(row.get("h")),
                "low": _parse_float(row.get("l")),
                "close": close_val,
                "volume": _parse_int(row.get("v")) * 1000,  # mis.twse.com.tw v 單位是千股，轉換為股
            })

    return result


def _tpex_get() -> list[dict]:
    """從 tpex.org.tw 取得上櫃每日收盤，處理 gzip 壓縮。"""
    import urllib.request, gzip as _gzip
    req = urllib.request.Request(
        "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes",
        headers={"User-Agent": "Mozilla/5.0", "Accept-Encoding": "gzip"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
        if raw[:2] == b'\x1f\x8b':
            raw = _gzip.decompress(raw)
        import json as _json
        return _json.loads(raw.decode("utf-8"))


def fetch_otc_prices_today() -> list[dict]:
    """從 tpex.org.tw OpenAPI 取得今日上櫃股票收盤價。"""
    try:
        data = _tpex_get()
        result = []
        for row in data:
            code = row.get("SecuritiesCompanyCode", "").strip()
            if not (code.isdigit() and len(code) == 4):
                continue
            close_val = _parse_float(row.get("Close"))
            if close_val is None:
                continue
            roc_date = row.get("Date", "")
            try:
                trade_date = date(int(roc_date[:3]) + 1911, int(roc_date[3:5]), int(roc_date[5:7]))
            except (ValueError, IndexError):
                trade_date = date.today()
            result.append({
                "symbol": code,
                "date": trade_date,
                "open": _parse_float(row.get("Open")),
                "high": _parse_float(row.get("High")),
                "low": _parse_float(row.get("Low")),
                "close": close_val,
                "volume": _parse_int(row.get("TradingShares", "0")),
            })
        return result
    except Exception:
        return []


def fetch_otc_stock_list() -> list[dict]:
    """從 tpex.org.tw OpenAPI 取得上櫃股票清單。"""
    try:
        data = _tpex_get()
        return [
            {"symbol": row["SecuritiesCompanyCode"].strip(), "name": row["CompanyName"].strip(), "market": "OTC"}
            for row in data
            if row.get("SecuritiesCompanyCode", "").strip().isdigit()
            and len(row.get("SecuritiesCompanyCode", "").strip()) == 4
        ]
    except Exception:
        return []


def fetch_prices_history(symbol: str, months: int = 2) -> list[dict]:
    """抓取單支股票最近 N 個月歷史股價（用 TWSE STOCK_DAY 月份 API）。"""
    result = []
    today = date.today()
    for m in range(months - 1, -1, -1):
        target = date(today.year, today.month, 1)
        # 往回推 m 個月
        for _ in range(m):
            target = (target - timedelta(days=1)).replace(day=1)
        date_str = target.strftime("%Y%m%d")
        try:
            d = _twse_get(
                "https://www.twse.com.tw/exchangeReport/STOCK_DAY",
                {"response": "json", "date": date_str, "stockNo": symbol},
            )
            if d.get("stat") != "OK":
                continue
            fields = d.get("fields", [])
            for row in d.get("data", []):
                try:
                    # 日期格式：115/05/04 → 民國年轉西元
                    parts = row[0].split("/")
                    year = int(parts[0]) + 1911
                    day_date = date(year, int(parts[1]), int(parts[2]))
                    result.append({
                        "symbol": symbol,
                        "date": day_date,
                        "open": float(row[3].replace(",", "")),
                        "high": float(row[4].replace(",", "")),
                        "low": float(row[5].replace(",", "")),
                        "close": float(row[6].replace(",", "")),
                        "volume": int(row[1].replace(",", "")),
                    })
                except (ValueError, IndexError):
                    continue
        except Exception:
            continue
    return result


def fetch_chips_today() -> list[dict]:
    """TWSE T86：一次取得今日全市場三大法人買賣超，回傳 list of dict。"""
    today = date.today()
    date_str = today.strftime("%Y%m%d")
    try:
        d = _twse_get(
            "https://www.twse.com.tw/rwd/zh/fund/T86",
            {"response": "json", "date": date_str, "selectType": "ALL"},
        )
        if d.get("stat") != "OK":
            return []
    except Exception:
        return []

    result = []
    for row in d.get("data", []):
        code = row[0].strip()
        if not (code.isdigit() and len(code) == 4):
            continue
        def to_int(s: str) -> int:
            try:
                return int(s.replace(",", ""))
            except (ValueError, AttributeError):
                return 0
        result.append({
            "symbol": code,
            "date": today,
            "foreign_net": to_int(row[4]) + to_int(row[7]),  # 外陸資(不含外資自營) + 外資自營商
            "trust_net": to_int(row[10]),    # 投信買賣超
            "dealer_net": to_int(row[11]),   # 自營商買賣超(自行+避險合計)
        })
    return result


def fetch_margin_today() -> list[dict]:
    """TWSE MI_MARGN OpenAPI：一次取得全市場今日融資餘額、融券餘額。"""
    try:
        data = requests.get(
            "https://openapi.twse.com.tw/v1/exchangeReport/MI_MARGN",
            headers=_HEADERS, timeout=15,
        ).json()
    except Exception:
        return []
    if not data:
        return []
    # 用股價資料的最新交易日，避免週六/假日寫入錯誤日期
    try:
        import sqlite3, os
        db_path = os.getenv("DATABASE_URL", "sqlite:////tmp/stock_screener_dev.db").replace("sqlite:///", "")
        conn = sqlite3.connect(db_path)
        row = conn.execute("SELECT MAX(date) FROM stock_prices").fetchone()
        conn.close()
        trade_date = date.fromisoformat(row[0]) if row[0] else date.today()
    except Exception:
        trade_date = date.today()
    result = []
    for row in data:
        code = row.get("股票代號", "").strip()
        if not (code.isdigit() and len(code) == 4):
            continue
        margin = _parse_int(row.get("融資今日餘額", "0"))
        short = _parse_int(row.get("融券今日餘額", "0"))
        ratio = round(short / margin * 100, 1) if margin > 0 else 0.0
        result.append({
            "symbol": code,
            "date": trade_date,
            "margin_balance": margin,
            "short_balance": short,
            "margin_ratio": ratio,
        })
    return result


SECTOR_MAP = {
    "01": "水泥工業", "02": "食品工業", "03": "塑膠工業", "04": "紡織纖維",
    "05": "電機機械", "06": "電器電纜", "08": "化學工業", "09": "生技醫療",
    "10": "玻璃陶瓷", "11": "造紙工業", "12": "鋼鐵工業", "14": "建材營造",
    "15": "航運業",   "16": "觀光餐旅", "17": "金融保險", "18": "貿易百貨",
    "20": "其他",     "21": "化學生技", "22": "生技醫療", "23": "油電燃氣",
    "24": "半導體",   "25": "電腦週邊", "26": "光電業",   "27": "通信網路",
    "28": "電子零組件","29": "電子通路","30": "資訊服務", "31": "其他電子",
    "35": "文化創意", "36": "農業科技", "37": "電子商務", "38": "數位雲端",
    "91": "存託憑證",
}


def fetch_sector_map() -> dict[str, str]:
    """從 TWSE t187ap03_L 取得上市公司產業別，回傳 {symbol: sector_name}。"""
    try:
        data = requests.get(
            "https://openapi.twse.com.tw/v1/opendata/t187ap03_L",
            headers=_HEADERS,
            timeout=15,
        ).json()
        result = {}
        for row in data:
            code = row.get("公司代號", "").strip()
            sector_code = row.get("產業別", "").strip()
            if code and sector_code:
                result[code] = SECTOR_MAP.get(sector_code, f"其他({sector_code})")
        return result
    except Exception:
        return {}


def fetch_pe_today() -> list[dict]:
    """TWSE BWIBBU_ALL：一次取得全市場今日本益比、殖利率、股價淨值比。"""
    try:
        data = requests.get(
            "https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL",
            headers=_HEADERS,
            timeout=15,
        ).json()
    except Exception:
        return []

    result = []
    for row in data:
        code = row.get("Code", "")
        if not (code.isdigit() and len(code) == 4):
            continue
        try:
            pe = float(row["PEratio"]) if row.get("PEratio") not in ("", "--") else None
            dy = float(row["DividendYield"]) if row.get("DividendYield") not in ("", "--") else None
            pb = float(row["PBratio"]) if row.get("PBratio") not in ("", "--") else None
            result.append({"symbol": code, "pe": pe, "dividend_yield": dy, "pb": pb})
        except (ValueError, KeyError):
            continue
    return result


def fetch_pe_otc() -> list[dict]:
    """TPEX tpex_mainboard_peratio_analysis：一次取得全上櫃 PE/殖利率/PB。"""
    try:
        data = requests.get(
            "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_peratio_analysis",
            headers=_HEADERS, timeout=15,
        ).json()
    except Exception:
        return []

    result = []
    for row in data:
        code = row.get("SecuritiesCompanyCode", "").strip()
        if not (code.isdigit() and len(code) == 4):
            continue
        try:
            pe = _parse_float(row.get("PriceEarningRatio"))
            dy = _parse_float(row.get("YieldRatio"))
            pb = _parse_float(row.get("PriceBookRatio"))
            result.append({"symbol": code, "pe": pe, "dividend_yield": dy, "pb": pb})
        except (ValueError, KeyError):
            continue
    return result


def fetch_revenue_monthly_all() -> list[dict]:
    """
    TWSE t187ap05_L：一次取得全市場最新月營收 + YoY。
    回傳 [{symbol, period('YYYY-MM'), revenue, revenue_yoy}]
    """
    try:
        data = requests.get(
            "https://openapi.twse.com.tw/v1/opendata/t187ap05_L",
            headers=_HEADERS, timeout=15,
        ).json()
    except Exception:
        return []

    result = []
    for row in data:
        code = row.get("公司代號", "").strip()
        if not (code.isdigit() and len(code) == 4):
            continue
        # 資料年月: "11504" → 民國115年4月 → 2026-04
        ym_raw = str(row.get("資料年月", "")).strip()
        if len(ym_raw) < 4:
            continue
        try:
            roc_year = int(ym_raw[:-2])
            month = int(ym_raw[-2:])
            period = f"{roc_year + 1911}-{month:02d}"
            revenue = float(str(row.get("營業收入-當月營收", "0")).replace(",", "") or 0)
            yoy_str = str(row.get("營業收入-去年同月增減(%)", "")).strip()
            yoy = round(float(yoy_str), 1) if yoy_str and yoy_str not in ("-", "--", "") else None
            result.append({"symbol": code, "period": period, "revenue": revenue, "revenue_yoy": yoy})
        except (ValueError, TypeError):
            continue
    return result


def fetch_quarterly_financials_all() -> list[dict]:
    """
    TWSE t187ap14_L：一次取得全市場最近一季 EPS、營業利益率、稅後淨利率。
    回傳 [{symbol, period('YYYY-MM-DD'), eps, operating_margin, net_margin, revenue}]
    """
    try:
        data = requests.get(
            "https://openapi.twse.com.tw/v1/opendata/t187ap14_L",
            headers=_HEADERS, timeout=15,
        ).json()
    except Exception:
        return []

    result = []
    # 季別對應月份（季末日期）
    quarter_end = {"1": "03-31", "2": "06-30", "3": "09-30", "4": "12-31"}
    for row in data:
        code = row.get("公司代號", "").strip()
        if not (code.isdigit() and len(code) == 4):
            continue
        try:
            roc_year = int(str(row.get("年度", "0")).strip())
            quarter = str(row.get("季別", "1")).strip()
            year = roc_year + 1911
            period = f"{year}-{quarter_end.get(quarter, '03-31')}"

            def to_f(v):
                try:
                    return float(str(v).replace(",", "").strip())
                except (ValueError, TypeError):
                    return None

            eps = to_f(row.get("基本每股盈餘(元)"))
            revenue = to_f(row.get("營業收入"))
            op_income = to_f(row.get("營業利益"))
            net_income = to_f(row.get("稅後淨利"))

            r = {"symbol": code, "period": period, "eps": eps, "eps_forecast": eps}
            if revenue and revenue > 0:
                if op_income is not None:
                    r["operating_margin"] = round(op_income / revenue * 100, 1)
                if net_income is not None:
                    r["net_margin"] = round(net_income / revenue * 100, 1)
                r["revenue"] = revenue
            result.append(r)
        except (ValueError, TypeError):
            continue
    return result


def fetch_otc_pe_today() -> list[dict]:
    """TPEx pera_result.php：一次取得上櫃全市場今日本益比、殖利率、股價淨值比。"""
    today = date.today()
    roc = f"{today.year - 1911}/{today.month:02d}/{today.day:02d}"
    try:
        r = requests.get(
            "https://www.tpex.org.tw/web/stock/aftertrading/peratio_analysis/pera_result.php",
            params={"l": "zh-tw", "o": "json", "d": roc, "c": "", "s": "0,asc"},
            headers=_HEADERS,
            timeout=15,
        )
        rows = r.json().get("tables", [{}])[0].get("data", [])
    except Exception:
        return []
    # fields: 股票代號, 公司名稱, 本益比, 每股股利, 股利年度, 殖利率(%), 股價淨值比, 財報年/季
    result = []
    for row in rows:
        code = str(row[0]).strip()
        if not (code.isdigit() and len(code) == 4):
            continue
        try:
            result.append({
                "symbol": code,
                "pe": _parse_float(row[2]),
                "dividend_yield": _parse_float(row[5]),
                "pb": _parse_float(row[6]),
            })
        except IndexError:
            continue
    return result


def _fetch_otc_margin_for_date(query_date: date) -> list[dict]:
    """
    TPEx /www/zh-tw/margin/balance（POST）：取得指定日期上櫃全市場融資融券餘額（張）。
    API 欄位: 代號, 名稱, 前資餘額, 資買, 資賣, 現償, 資餘額(今日), 資屬證金, 資使用率,
              資限額, 前券餘額, 券賣, 券買, 券償, 券餘額(今日), 券屬證金, 券使用率, 券限額, 資券相抵, 備註
    """
    date_str = f"{query_date.year}/{query_date.month:02d}/{query_date.day:02d}"
    try:
        r = requests.post(
            "https://www.tpex.org.tw/www/zh-tw/margin/balance",
            data={"date": date_str, "id": "", "response": "json"},
            headers=_HEADERS,
            timeout=15,
        )
        data = r.json()
        table = data.get("tables", [{}])[0]
        fields = table.get("fields", [])
        rows = table.get("data", [])
        date_raw = data.get("date", "")
        trade_date = date(int(date_raw[:4]), int(date_raw[4:6]), int(date_raw[6:8]))
    except Exception:
        return []

    if not rows:
        return []

    # 動態定位欄位索引，防範 TPEx 日後調整欄序
    margin_idx = next((i for i, f in enumerate(fields) if f == "資餘額"), 6)
    short_idx = next((i for i, f in enumerate(fields) if f == "券餘額"), 14)

    result = []
    for row in rows:
        code = str(row[0]).strip()
        if not (code.isdigit() and len(code) == 4):
            continue
        try:
            margin = _parse_int(row[margin_idx])
            short = _parse_int(row[short_idx])
            ratio = round(short / margin * 100, 1) if margin > 0 else 0.0
            result.append({
                "symbol": code,
                "date": trade_date,
                "margin_balance": margin,
                "short_balance": short,
                "margin_ratio": ratio,
            })
        except (IndexError, ValueError):
            continue
    return result


def fetch_otc_margin_today() -> list[dict]:
    """取得最新一日上櫃全市場融資融券餘額（張）。"""
    return _fetch_otc_margin_for_date(date.today())


def fetch_otc_chips_today() -> list[dict]:
    """TPEx 3itrade_hedge_result.php：一次取得上櫃今日三大法人買賣超（股）。"""
    today = date.today()
    roc = f"{today.year - 1911}/{today.month:02d}/{today.day:02d}"
    try:
        r = requests.get(
            "https://www.tpex.org.tw/web/stock/3insti/daily_trade/3itrade_hedge_result.php",
            params={"l": "zh-tw", "se": "EW", "t": "D", "d": roc},
            headers=_HEADERS,
            timeout=15,
        )
        rows = r.json().get("tables", [{}])[0].get("data", [])
    except Exception:
        return []
    # 24 cols: 代號, 名稱,
    #   [2-4]  外資(不含外資自營商) buy/sell/net
    #   [5-7]  外資自營商 buy/sell/net
    #   [8-10] 外資合計(含外資自營商) buy/sell/net  ← 注意：非投信
    #   [11-13] 投信 buy/sell/net
    #   [14-16] 自營(不含避險) buy/sell/net
    #   [17-19] 自營避險 buy/sell/net
    #   [20-22] 自營合計(含避險) buy/sell/net
    #   [23]   三大法人合計 net
    def _i(s):
        try:
            return int(str(s).replace(",", ""))
        except (ValueError, AttributeError):
            return 0
    result = []
    for row in rows:
        code = str(row[0]).strip()
        if not (code.isdigit() and len(code) == 4):
            continue
        try:
            result.append({
                "symbol": code,
                "date": today,
                "foreign_net": _i(row[10]),  # 外資合計(含外資自營商)買賣超
                "trust_net":   _i(row[13]),  # 投信買賣超
                "dealer_net":  _i(row[22]),  # 自營商合計(含避險)買賣超
            })
        except IndexError:
            continue
    return result


def fetch_otc_sector_map() -> dict[str, str]:
    """從 TWSE ISIN 公開資料取得上櫃公司產業別。"""
    import re as _re
    try:
        resp = requests.get(
            "https://isin.twse.com.tw/isin/C_public.jsp?strMode=4",
            headers=_HEADERS,
            timeout=20,
        )
        html = resp.content.decode("big5", errors="replace")
        cells = _re.findall(r"<td[^>]*>(.*?)</td>", html, _re.DOTALL)
        cells = [_re.sub(r"<[^>]+>", "", c).strip() for c in cells]
        result = {}
        for i, cell in enumerate(cells):
            m = _re.match(r"^(\d{4})　", cell)
            if m and i + 4 < len(cells):
                code = m.group(1)
                market = cells[i + 3]
                industry = cells[i + 4]
                if market == "上櫃" and industry:
                    result[code] = industry
        return result
    except Exception:
        return {}


def fetch_stock_list() -> list[dict]:
    """從 TWSE STOCK_DAY_ALL 取得股票清單（今日有成交的上市股票）。"""
    try:
        data = requests.get(
            "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL",
            headers=_HEADERS,
            timeout=15,
        ).json()
        result = [
            {"symbol": row["Code"], "name": row["Name"].strip(), "market": "TWSE"}
            for row in data
            if row.get("Code", "").isdigit() and len(row.get("Code", "")) == 4
        ]
        if result:
            return result
    except Exception:
        pass
    return []


def _parse_date8(raw: str) -> str | None:
    """YYYYMMDD 或 YYYYMMDD（8 碼）→ YYYY-MM-DD，否則回 None。"""
    s = raw.strip()
    if len(s) == 8 and s.isdigit():
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
    return None


def fetch_company_info() -> dict[str, dict]:
    """從 TWSE t187ap03_L 取得公司基本資料。"""
    try:
        data = requests.get(
            "https://openapi.twse.com.tw/v1/opendata/t187ap03_L",
            headers=_HEADERS,
            timeout=15,
        ).json()
        result = {}
        for row in data:
            code = row.get("公司代號", "").strip()
            if not code:
                continue
            capital_str = row.get("實收資本額", "").strip()
            try:
                paid_capital = float(capital_str) / 1e8 if capital_str else None  # 元 → 億
            except ValueError:
                paid_capital = None
            result[code] = {
                "listing_date": _parse_date8(row.get("上市日期", "")),
                "founding_date": _parse_date8(row.get("成立日期", "")),
                "chairman": row.get("董事長", "").strip() or None,
                "ceo": row.get("總經理", "").strip() or None,
                "spokesperson": row.get("發言人", "").strip() or None,
                "phone": row.get("總機電話", "").strip() or None,
                "address": row.get("住址", "").strip() or None,
                "paid_capital": paid_capital,
                "website": row.get("網址", "").strip() or None,
            }
        return result
    except Exception:
        return {}


def fetch_tpex_company_info() -> dict[str, dict]:
    """從 TPEx OpenAPI mopsfin_t187ap03_O 取得櫃買中心公司基本資料。

    Schema 與 fetch_company_info() 相容。
    欄位為英文 key（SecuritiesCompanyCode, Paidin.Capital.NTDollars 等）。
    回傳 dict[symbol, dict]，元素與 fetch_company_info() 完全相同。

    注意：使用 urllib.request 而非 requests，以避免容器環境 ChunkedEncodingError
    （TPEx 回傳 Content-Length 但連線可能中途斷開）。
    """
    import urllib.request as _urllib_req
    import gzip as _gzip
    import json as _json

    try:
        req = _urllib_req.Request(
            "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O",
            headers={"User-Agent": "Mozilla/5.0", "Accept-Encoding": "gzip"},
        )
        with _urllib_req.urlopen(req, timeout=30) as r:
            raw = r.read()
            if raw[:2] == b"\x1f\x8b":
                raw = _gzip.decompress(raw)
            data = _json.loads(raw.decode("utf-8"))
        result = {}
        for row in data:
            code = (row.get("SecuritiesCompanyCode") or "").strip()
            if not code:
                continue
            capital_str = (row.get("Paidin.Capital.NTDollars") or "").strip()
            try:
                paid_capital = float(capital_str) / 1e8 if capital_str else None  # 元 → 億
            except ValueError:
                paid_capital = None
            result[code] = {
                "listing_date": _parse_date8(row.get("DateOfListing") or ""),
                "founding_date": _parse_date8(row.get("DateOfIncorporation") or ""),
                "chairman": (row.get("Chairman") or "").strip() or None,
                "ceo": (row.get("GeneralManager") or "").strip() or None,
                "spokesperson": (row.get("Spokesman") or "").strip() or None,
                "phone": (row.get("Telephone") or "").strip() or None,
                "address": (row.get("Address") or "").strip() or None,
                "paid_capital": paid_capital,
                "website": (row.get("WebAddress") or "").strip() or None,
            }
        return result
    except Exception:
        return {}
