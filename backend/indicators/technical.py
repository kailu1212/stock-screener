import pandas as pd
import pandas_ta as ta


def calc_ma(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["ma5"] = ta.sma(df["close"], length=5)
    df["ma10"] = ta.sma(df["close"], length=10)
    df["ma20"] = ta.sma(df["close"], length=20)
    df["ma60"] = ta.sma(df["close"], length=60)
    return df


def calc_kd(df: pd.DataFrame, length: int = 9) -> pd.DataFrame:
    df = df.copy()
    stoch = ta.stoch(df["high"], df["low"], df["close"], k=length)
    if stoch is not None and not stoch.empty:
        k_col = [c for c in stoch.columns if c.startswith("STOCHk")][0]
        d_col = [c for c in stoch.columns if c.startswith("STOCHd")][0]
        df["kd_k"] = stoch[k_col]
        df["kd_d"] = stoch[d_col]
    else:
        df["kd_k"] = None
        df["kd_d"] = None
    return df


def calc_rsi(df: pd.DataFrame, length: int = 14) -> pd.DataFrame:
    df = df.copy()
    df["rsi14"] = ta.rsi(df["close"], length=length)
    return df


def calc_macd(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    macd = ta.macd(df["close"])
    if macd is not None and not macd.empty:
        macd_col = [c for c in macd.columns if c.startswith("MACD_")][0]
        signal_col = [c for c in macd.columns if c.startswith("MACDs_")][0]
        hist_col = [c for c in macd.columns if c.startswith("MACDh_")][0]
        df["macd"] = macd[macd_col]
        df["macd_signal"] = macd[signal_col]
        df["macd_hist"] = macd[hist_col]
    else:
        df["macd"] = None
        df["macd_signal"] = None
        df["macd_hist"] = None
    return df


def calc_all_technical(df: pd.DataFrame) -> pd.DataFrame:
    df = calc_ma(df)
    df = calc_kd(df)
    df = calc_rsi(df)
    df = calc_macd(df)
    return df


def calc_screener_signals(prices: list) -> dict:
    """
    快速計算篩選所需的最後一根數值，純 Python 實作避免 pandas_ta 開銷。
    prices: list of objects with .open .high .low .close .volume (依日期升冪排列)
    """
    n = len(prices)
    if n < 5:
        latest = float(prices[-1].close) if prices else 0
        prev = float(prices[-2].close) if n >= 2 else None
        return {
            "latest_close": latest,
            "price_change": round(latest - prev, 2) if prev else None,
            "price_change_pct": round((latest - prev) / prev * 100, 2) if prev else None,
            "volume_ratio": None,
            "avg_volume_20d": None,
            "volume_ratio_20d": None,
            "above_ma20": None, "above_ma60": None,
            "ma20_val": None, "ma60_val": None,
            "kd_k": None, "rsi14": None,
            "rsi_was_oversold": False, "rsi_rising": False,
        }

    closes = [float(p.close) for p in prices]
    highs  = [float(p.high)  for p in prices]
    lows   = [float(p.low)   for p in prices]
    latest = closes[-1]

    # MA20 / MA60
    ma20 = sum(closes[-20:]) / min(n, 20) if n >= 20 else None
    ma60 = sum(closes[-60:]) / min(n, 60) if n >= 60 else None

    # RSI14（Wilder 平滑法）—— 保留完整序列供方向判斷
    rsi14 = None
    rsi_series: list[float] = []
    if n >= 15:
        deltas = [closes[i] - closes[i - 1] for i in range(1, n)]
        avg_gain = sum(max(d, 0) for d in deltas[:14]) / 14
        avg_loss = sum(max(-d, 0) for d in deltas[:14]) / 14
        def _rsi(g, l): return 100.0 if l == 0 else 100 - 100 / (1 + g / l)
        rsi_series.append(_rsi(avg_gain, avg_loss))
        for d in deltas[14:]:
            avg_gain = (avg_gain * 13 + max(d, 0)) / 14
            avg_loss = (avg_loss * 13 + max(-d, 0)) / 14
            rsi_series.append(_rsi(avg_gain, avg_loss))
        rsi14 = rsi_series[-1]

    # RSI 方向訊號
    rsi_was_oversold = (min(rsi_series[-10:]) < 30) if len(rsi_series) >= 10 else False
    rsi_rising = (rsi_series[-1] > rsi_series[-6]) if len(rsi_series) >= 6 else False

    # KD %K（9 期，Wilder 平滑，與 pandas_ta 行為一致）
    kd_k = None
    if n >= 9:
        period = 9
        raw_ks = []
        for i in range(period - 1, n):
            ph = max(highs[i - period + 1: i + 1])
            pl = min(lows[i  - period + 1: i + 1])
            raw_k = (closes[i] - pl) / (ph - pl) * 100 if ph != pl else 50.0
            raw_ks.append(raw_k)
        # Wilder 平滑 %K → smoothed %K（pandas_ta 預設 smooth_k=3）
        sk = raw_ks[0]
        for rk in raw_ks[1:]:
            sk = (sk * 2 + rk) / 3
        kd_k = sk

    # 量比（今日量 / 近5日均量）& 日均量
    volume_ratio = None
    avg_volume_20d = None
    volume_ratio_20d = None
    vols = [float(p.volume) for p in prices if p.volume]
    if len(vols) >= 6:
        avg_vol_5 = sum(vols[-6:-1]) / 5
        volume_ratio = round(vols[-1] / avg_vol_5, 2) if avg_vol_5 > 0 else None
    if len(vols) >= 21:
        avg_vol_20 = sum(vols[-21:-1]) / 20
        avg_volume_20d = round(avg_vol_20)
        volume_ratio_20d = round(vols[-1] / avg_vol_20, 2) if avg_vol_20 > 0 else None

    # 漲跌幅
    prev = closes[-2] if n >= 2 else None
    price_change = round(latest - prev, 2) if prev else None
    price_change_pct = round((latest - prev) / prev * 100, 2) if prev else None

    return {
        "latest_close": latest,
        "price_change": price_change,
        "price_change_pct": price_change_pct,
        "volume_ratio": volume_ratio,
        "avg_volume_20d": avg_volume_20d,
        "volume_ratio_20d": volume_ratio_20d,
        "above_ma20": (latest > ma20) if ma20 is not None else None,
        "above_ma60": (latest > ma60) if ma60 is not None else None,
        "ma20_val": round(ma20, 2) if ma20 is not None else None,
        "ma60_val": round(ma60, 2) if ma60 is not None else None,
        "kd_k": kd_k,
        "rsi14": rsi14,
        "rsi_was_oversold": rsi_was_oversold,
        "rsi_rising": rsi_rising,
    }
