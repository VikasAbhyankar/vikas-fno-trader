# day_trading_scan.py - DAY TRADING - Chartink 1D AGO - FIXED UPSTOX URL
# Universe: (Proxy AVWAP UNION F&O) MINUS Common
# Run: Every day 8:30 AM IST, Telegram to all 3
import os
import time
import gzip
import json
import requests
import pandas as pd
import numpy as np
import yfinance as yf
from datetime import date, timedelta

TOKEN = os.getenv("UPSTOX_ACCESS_TOKEN")
HEADERS = {"Authorization": f"Bearer {TOKEN}", "Accept": "application/json"}
BASE = "https://api.upstox.com/v2/historical-candle"
TODAY = date.today()
TODAY_STR = TODAY.strftime("%Y-%m-%d")
MASTER_URL = "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz"

def get_candles(key, interval="day"):
    # FIXED: Upstox format is /{key}/{interval}/{TO_DATE}/{FROM_DATE}
    # Old /1/{TODAY} returned 1 candle -> len<50 -> all skipped -> 0 picks
    try:
        if interval == "day":
            from_date = (TODAY - timedelta(days=220)).strftime("%Y-%m-%d")
        else:  # month
            from_date = (TODAY - timedelta(days=1100)).strftime("%Y-%m-%d")
        url = f"{BASE}/{key}/{interval}/{TODAY_STR}/{from_date}"
        r = requests.get(url, headers=HEADERS, timeout=30)
        if r.status_code != 200:
            return None
        data = r.json().get("data", {}).get("candles", [])
        if not data:
            return None
        df = pd.DataFrame(data, columns=["ts", "open", "high", "low", "close", "volume", "oi"])
        df["ts"] = pd.to_datetime(df["ts"])
        return df.sort_values("ts").reset_index(drop=True)
    except Exception:
        return None

def ema(s, n):
    return s.ewm(span=n, adjust=False).mean()

def wma(s, n):
    w = np.arange(1, n + 1)
    return s.rolling(n).apply(lambda x: np.dot(x, w) / w.sum(), raw=True)

def rsi(s, n=9):
    d = s.diff()
    up = d.clip(lower=0)
    dn = -d.clip(upper=0)
    ru = up.ewm(alpha=1 / n, adjust=False).mean()
    rd = dn.ewm(alpha=1 / n, adjust=False).mean()
    rd = rd.replace(0, np.nan)
    return 100 - (100 / (1 + ru / rd))

def get_pb(sym):
    try:
        pb = yf.Ticker(sym + ".NS").info.get("priceToBook")
        return float(pb) if pb is not None else None
    except Exception:
        return None

def get_master():
    r = requests.get(MASTER_URL, timeout=120)
    return json.loads(gzip.decompress(r.content))

def build_cash_list():
    if os.path.exists("nse_cash_list.csv"):
        return pd.read_csv("nse_cash_list.csv")
    print("Building NSE Cash list...")
    data = get_master()
    rows = []
    for inst in data:
        if inst.get("exchange") == "NSE" and inst.get("segment") == "NSE_EQ":
            if str(inst.get("instrument_type") or "").upper() != "EQ":
                continue
            sym = str(inst.get("trading_symbol") or inst.get("name") or "").strip().upper()
            key = str(inst.get("instrument_key") or "").strip()
            if sym and key and "-" not in sym and "." not in sym:
                rows.append({"symbol": sym, "instrument_key": key})
    df = pd.DataFrame(rows).drop_duplicates("symbol")
    df.to_csv("nse_cash_list.csv", index=False)
    print(f"NSE Cash stocks: {len(df)}")
    return df

def build_fno_list(cash_df):
    if os.path.exists("fno_list.csv"):
        return pd.read_csv("fno_list.csv")
    print("Building F&O list...")
    data = get_master()
    fno_syms = set()
    for inst in data:
        if inst.get("exchange") == "NSE" and inst.get("segment") == "NSE_FO":
            u = inst.get("underlying_symbol") or inst.get("name")
            if u:
                fno_syms.add(str(u).strip().upper())
    cash_map = {}
    for s, k in zip(cash_df["symbol"], cash_df["instrument_key"]):
        cash_map[str(s).strip().upper()] = str(k).strip()
    rows = []
    for s in sorted(fno_syms):
        if s in cash_map:
            rows.append({"symbol": s, "instrument_key": cash_map[s]})
    df = pd.DataFrame(rows)
    df.to_csv("fno_list.csv", index=False)
    print(f"F&O stocks: {len(df)}")
    return df

def build_universe():
    cash_df = build_cash_list()
    if os.path.exists("avwap_universe.csv"):
        proxy = pd.read_csv("avwap_universe.csv")
        print(f"Proxy: avwap_universe.csv {len(proxy)}")
    elif os.path.exists("proxy_avwap_universe.csv"):
        proxy = pd.read_csv("proxy_avwap_universe.csv")
        print(f"Proxy: proxy_avwap_universe.csv {len(proxy)}")
    else:
        proxy = cash_df.copy()
        print(f"Proxy: nse_cash_list.csv fallback {len(proxy)}")
    fno = build_fno_list(cash_df)
    print(f"F&O: {len(fno)}")
    proxy_syms = set(proxy["symbol"].astype(str).str.strip().str.upper())
    fno_syms = set(fno["symbol"].astype(str).str.strip().str.upper())
    common = proxy_syms & fno_syms
    keep_syms = (proxy_syms | fno_syms) - common
    print(f"Common removed: {len(common)}")
    print(f"Final Universe: {len(keep_syms)}")
    key_map = {}
    for df in [proxy, fno, cash_df]:
        for s, k in zip(df["symbol"], df["instrument_key"]):
            key_map[str(s).strip().upper()] = str(k).strip()
    rows = []
    for s in sorted(keep_syms):
        if key_map.get(s):
            rows.append({"symbol": s, "instrument_key": key_map[s]})
    return pd.DataFrame(rows), proxy_syms

def main():
    print(f"=== DAY TRADING SCAN - {TODAY_STR} ===")
    uni, proxy_syms = build_universe()
    uni.to_csv("day_trading_universe.csv", index=False)
    out = []
    for idx, row in uni.iterrows():
        sym = str(row["symbol"]).strip()
        key = str(row["instrument_key"]).strip()
        try:
            d = get_candles(key, "day")
            if d is None or len(d) < 50:
                continue
            m = get_candles(key, "month")
            if m is None or len(m) < 15:
                continue
            close = d["close"]
            high = d["high"]
            vol = d["volume"]
            c = float(close.iloc[-1])
            c1 = float(close.iloc[-2])
            c2 = float(close.iloc[-3])
            h1 = float(high.iloc[-2])
            h2 = float(high.iloc[-3])
            h3 = float(high.iloc[-4])
            ema8 = float(ema(close, 8).iloc[-1])
            ema20 = float(ema(close, 20).iloc[-1])
            rsi9_series = rsi(close, 9)
            rsi9 = float(rsi9_series.iloc[-1])
            rsi9_prev = float(rsi9_series.iloc[-2])
            ema_rsi3 = float(ema(rsi9_series, 3).iloc[-1])
            wma_rsi21 = float(wma(rsi9_series, 21).iloc[-1])
            ema_c3 = float(ema(close, 3).iloc[-1])
            wma_c20 = float(wma(close, 20).iloc[-1])
            m_rsi14 = float(rsi(m["close"], 14).iloc[-1])
            vol_sma20 = float(vol.rolling(20).mean().iloc[-1])
            vol_last = float(vol.iloc[-1])
            f1 = c > h1 and c1 <= h1
            f2 = c1 < h2
            f3 = c2 < h3
            f4 = ema8 > ema20
            f5 = m_rsi14 > 60
            f6 = ema_rsi3 >= wma_rsi21
            f7 = ema_c3 >= wma_c20
            f8 = rsi9 > rsi9_prev
            f9 = vol_last > 0.8 * vol_sma20
            if not (f1 and f2 and f3 and f4 and f5 and f6 and f7 and f8 and f9):
                continue
            pb = get_pb(sym)
            if pb is not None and pb <= 0.1:
                continue
            entry = round(c, 2)
            low3 = float(d["low"].iloc[-3:].min())
            sl = round(min(low3, ema20) * 0.995, 2)
            risk = (entry - sl) / entry * 100 if entry else 0
            t1 = round(entry + 1.0 * (entry - sl), 2)
            t2 = round(entry + 2.0 * (entry - sl), 2)
            source = "ProxyOnly" if sym.upper() in proxy_syms else "F&OOnly"
            out.append({"Symbol": sym, "Close": entry, "PrevHigh": round(h1, 2), "Entry": entry, "SL": sl, "T1": t1, "T2": t2, "Risk%": round(risk, 2), "EMA8": round(ema8, 2), "EMA20": round(ema20, 2), "RSI9": round(rsi9, 1), "MonthlyRSI14": round(m_rsi14, 1), "VolRatio": round(vol_last / vol_sma20, 2) if vol_sma20 else 0, "PB": pb, "Source": source})
            print(f"PASS {sym} Close {c:.2f} PrevHigh {h1:.2f} RSI9 {rsi9:.1f} M-RSI {m_rsi14:.1f}")
        except Exception as e:
            print(f"Skip {sym}: {e}")
            continue
    if out:
        df = pd.DataFrame(out).sort_values("Risk%", ascending=True)
    else:
        df = pd.DataFrame()
    df.to_csv("day_trading_today.csv", index=False)
    print(f"TOTAL DAY TRADING PICKS: {len(df)}")
    with open("day_trading_telegram.txt", "w") as f:
        if len(df) == 0:
            f.write(f"DAY TRADING - {TODAY_STR} - NO TRADE\nUniverse: {len(uni)} stocks (Proxy+F&O-Common)\nNo stock passed all filters. Skip day trading today, paper only.")
        else:
            f.write(f"DAY TRADING - {TODAY_STR} - {len(df)} PICKS - Paper Only\nUniverse: {len(uni)} (Proxy+F&O-Common)\n\n")
            for _, r in df.iterrows():
                f.write(f"{r['Symbol']} - Entry {r['Entry']} | SL {r['SL']} | T1 {r['T1']} | T2 {r['T2']} | RSI9 {r['RSI9']} | M-RSI {r['MonthlyRSI14']} | Vol {r['VolRatio']}x | {r['Source']}\n")
            f.write("\nRule: Buy ONLY if price crosses Entry. SL is hard SL. Book 50% at T1.")
    print(df.to_string() if len(df) > 0 else "No picks")

if __name__ == "__main__":
    main()
