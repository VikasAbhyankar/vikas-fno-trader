# day_trading_scan.py - DAY TRADING - Chartink 1D AGO
# Universe: (Proxy AVWAP UNION F&O) MINUS Common = Symmetric Difference
# Run: Every day 8:30 AM IST before market, Telegram to all 3
import os, time, requests, pandas as pd, numpy as np, yfinance as yf
from datetime import date

TOKEN = os.getenv("UPSTOX_ACCESS_TOKEN")
HEADERS = {"Authorization": f"Bearer {TOKEN}", "Accept": "application/json"}
BASE = "https://api.upstox.com/v2/historical-candle"
TODAY = date.today()
TODAY_STR = TODAY.strftime("%Y-%m-%d")

def get_candles(key, interval="day"):
    url = f"{BASE}/{key}/{interval}/1/{TODAY_STR}"
    r = requests.get(url, headers=HEADERS, timeout=30)
    if r.status_code != 200:
        return None
    data = r.json().get("data", {}).get("candles", [])
    if not data:
        return None
    df = pd.DataFrame(data, columns=["ts","open","high","low","close","volume","oi"])
    df["ts"] = pd.to_datetime(df["ts"])
    return df.sort_values("ts").reset_index(drop=True)

def ema(s, n): return s.ewm(span=n, adjust=False).mean()
def wma(s, n):
    w = np.arange(1, n+1)
    return s.rolling(n).apply(lambda x: np.dot(x, w)/w.sum(), raw=True)
def rsi(s, n=9):
    d = s.diff()
    up = d.clip(lower=0); dn = -d.clip(upper=0)
    ru = up.ewm(alpha=1/n, adjust=False).mean()
    rd = dn.ewm(alpha=1/n, adjust=False).mean()
    return 100 - (100/(1+ru/rd.replace(0, np.nan)))

def get_pb(sym):
    try:
        pb = yf.Ticker(sym + ".NS").info.get("priceToBook")
        return float(pb) if pb else None
    except:
        return None

def build_fno_list():
    # Build F&O list from Upstox Master - unique underlyings with FUT
    # File: fno_list.csv - symbol, instrument_key
    import gzip, json
    if os.path.exists("fno_list.csv"):
        return pd.read_csv("fno_list.csv")
    print("Building F&O list from Upstox Master...")
    url = "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz"
    r = requests.get(url, timeout=120)
    data = json.loads(gzip.decompress(r.content))
    fno_syms = set()
    for inst in data:
        if inst.get("exchange") == "NSE" and inst.get("segment") == "NSE_FO":
            # underlying symbol is trading_symbol without expiry - use name / underlying
            # Upstox FUT trading_symbol like NIFTY25JAN... - for stocks, use underlying_symbol if present
            u = inst.get("underlying_symbol") or inst.get("name")
            if u:
                fno_syms.add(str(u).strip().upper())
    # Fallback: also get from nse_cash_list if master has no underlying
    # Filter to only symbols that are in NSE Cash list
    cash = pd.read_csv("nse_cash_list.csv") if os.path.exists("nse_cash_list.csv") else pd.read_csv("nifty500_list.csv")
    cash_map = {str(s).strip().upper(): str(k).strip() for s, k in zip(cash["symbol"], cash["instrument_key"])}
    rows = [{"symbol": s, "instrument_key": cash_map[s]} for s in sorted(fno_syms) if s in cash_map]
    df = pd.DataFrame(rows)
    df.to_csv("fno_list.csv", index=False)
    print(f"F&O stocks found: {len(df)}")
    return df

def build_universe():
    # Proxy AVWAP universe
    if os.path.exists("avwap_universe.csv"):
        proxy = pd.read_csv("avwap_universe.csv")
        print(f"Proxy AVWAP universe: {len(proxy)}")
    elif os.path.exists("proxy_avwap_universe.csv"):
        proxy = pd.read_csv("proxy_avwap_universe.csv")
        print(f"Proxy AVWAP universe: {len(proxy)}")
    else:
        proxy = pd.read_csv("nifty500_list.csv")
        print(f"Fallback Nifty500: {len(proxy)} - Run Saturday scan first")

    fno = build_fno_list()
    print(f"F&O universe: {len(fno)}")

    proxy_syms = set(proxy["symbol"].astype(str).str.strip().str.upper())
    fno_syms = set(fno["symbol"].astype(str).str.strip().str.upper())
    common = proxy_syms & fno_syms
    # Symmetric Difference: (Proxy + F&O) - Common
    keep_syms = (proxy_syms | fno_syms) - common
    print(f"Common (removed): {len(common)} - {sorted(list(common))[:20]}")
    print(f"Final Day Trading Universe: {len(keep_syms)} = Proxy {len(proxy_syms)} + F&O {len(fno_syms)} - Common {len(common)}*2 + Common removed")

    # Build instrument_key map from both files + cash list
    key_map = {}
    for df in [proxy, fno]:
        for s, k in zip(df["symbol"], df["instrument_key"]):
            key_map[str(s).strip().upper()] = str(k).strip()
    if os.path.exists("nse_cash_list.csv"):
        cash = pd.read_csv("nse_cash_list.csv")
        for s, k in zip(cash["symbol"], cash["instrument_key"]):
            if str(s).strip().upper() in keep_syms:
                key_map[str(s).strip().upper()] = str(k).strip()
    rows = [{"symbol": s, "instrument_key": key_map.get(s, "")} for s in sorted(keep_syms) if key_map.get(s)]
    return pd.DataFrame(rows)

def main():
    print(f"=== DAY TRADING SCAN - {TODAY_STR} ===")
    uni = build_universe()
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
            close = d["close"]; high = d["high"]; vol = d["volume"]
            c = close.iloc[-1]; c1 = close.iloc[-2]; c2 = close.iloc[-3]
            h1 = high.iloc[-2]; h2 = high.iloc[-3]; h3 = high.iloc[-4]
            ema8 = ema(close, 8).iloc[-1]; ema20 = ema(close, 20).iloc[-1]
            rsi9_series = rsi(close, 9)
            rsi9 = rsi9_series.iloc[-1]; rsi9_prev = rsi9_series.iloc[-2]
            ema_rsi3 = ema(rsi9_series, 3).iloc[-1]
            wma_rsi21 = wma(rsi9_series, 21).iloc[-1]
            ema_c3 = ema(close, 3).iloc[-1]; wma_c20 = wma(close, 20).iloc[-1]
            m_rsi14 = rsi(m["close"], 14).iloc[-1]
            vol_sma20 = vol.rolling(20).mean().iloc[-1]

            # Chartink filters
            f1 = c > h1 and c1 <= h1  # Close Crossed above 1d High
            f2 = c1 < h2               # 1d Close < 2d High
            f3 = c2 < h3               # 2d Close < 3d High
            f4 = ema8 > ema20
            f5 = m_rsi14 > 60
            f6 = ema_rsi3 >= wma_rsi21
            f7 = ema_c3 >= wma_c20
            f8 = rsi9 > rsi9_prev     # RSI9 Crossed above 1d RSI9 - crossed = prev < curr + was below
            f9 = vol.iloc[-1] > 0.8 * vol_sma20  # LENIENT volume - was 1.0x, now 0.8x
            # If you want NO volume filter, comment f9 out and remove from below
            if not (f1 and f2 and f3 and f4 and f5 and f6 and f7 and f8 and f9):
                continue
            pb = get_pb(sym)
            if pb is not None and pb <= 0.1:
                continue
            # Entry / SL for day trading
            entry = round(float(c), 2)  # Buy above prev day High breakout, entry = Close / prev High
            sl = round(float(min(d["low"].iloc[-3:].min(), ema20) * 0.995), 2)
            risk = (entry - sl) / entry * 100 if entry else 0
            t1 = round(entry + 1.0 * (entry - sl), 2)
            t2 = round(entry + 2.0 * (entry - sl), 2)
            out.append({
                "Symbol": sym, "Close": entry, "PrevHigh": round(float(h1),2),
                "Entry": entry, "SL": sl, "T1": t1, "T2": t2, "Risk%": round(risk,2),
                "EMA8": round(float(ema8),2), "EMA20": round(float(ema20),2),
                "RSI9": round(float(rsi9),1), "MonthlyRSI14": round(float(m_rsi14),1),
                "VolRatio": round(float(vol.iloc[-1]/vol_sma20),2), "PB": pb,
                "Source": "ProxyOnly" if sym in set(pd.read_csv("avwap_universe.csv")["symbol"].astype(str).str.upper()) if os.path.exists("avwap_universe.csv") else "F&OOnly"
            })
            print(f"PASS {sym} Close {c:.2f} PrevHigh {h1:.2f} RSI9 {rsi9:.1f} M-RSI {m_rsi14:.1f} Vol {vol.iloc[-1]/vol_sma20:.2f}x")
        except Exception as e:
            continue
        time.sleep(0.05)

    df = pd.DataFrame(out).sort_values("Risk%", ascending=True) if out else pd.DataFrame()
    df.to_csv("day_trading_today.csv", index=False)
    print(f"TOTAL DAY TRADING PICKS: {len(df)}")
    # Telegram message
    with open("day_trading_telegram.txt","w") as f:
        if len(df)==0:
            f.write(f"DAY TRADING - {TODAY_STR} - NO TRADE\nUniverse: {len(uni)} stocks (Proxy+F&O-Common)\nNo stock passed all filters. Skip day trading today, paper only.")
        else:
            f.write(f"DAY TRADING - {TODAY_STR} - {len(df)} PICKS - Paper Only\nUniverse: {len(uni)} (Proxy+F&O-Common)\n\n")
            for _, r in df.iterrows():
                f.write(f"{r['Symbol']} - Entry {r['Entry']} | SL {r['SL']} | T1 {r['T1']} | T2 {r['T2']} | RSI9 {r['RSI9']} | M-RSI {r['MonthlyRSI14']} | Vol {r['VolRatio']}x | {r['Source']}\n")
            f.write(f"\nRule: Buy ONLY if price crosses Entry. SL is hard SL. Book 50% at T1.")
    print(df.to_string() if len(df)>0 else "No picks")

if __name__ == "__main__":
    main()
