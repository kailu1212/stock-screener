import pandas as pd
import pandas_ta as ta


def calc_ma(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["ma5"] = ta.sma(df["close"], length=5)
    df["ma10"] = ta.sma(df["close"], length=10)
    df["ma20"] = ta.sma(df["close"], length=20)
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
