# swing_trading_scan.py - SWING TRADING - Chartink MTF RSI - CORRECTED
# Universe: ONLY Proxy AVWAP (avwap_universe.csv) - NO F&O, NO NSE Cash fallback
# Filters from Chartink screenshot (zoomed):
# 1. EMA(Close,3) >= WMA(Close,21)
# 2. SMA(Close,9) >= VWMA(20)  <- VWMA = Volume Weighted, NOT WMA. SMA 9, NOT 3.
# 3. PB > 1
# 4. RSI(9) crossed above prev RSI(9)
# 5. EMA(RSI9,3) >= WMA(RSI9,21)
# 6. Close > prev High
# 7. Monthly RSI(14) > 60
# 8. ADX(14) >= 20
# 9. ADX(14) > prev ADX(14)
import os, time, requests, pandas as pd, numpy as np, yfinance as yf
from datetime import date, timedelta

TOKEN = os.getenv("UPSTOX_ACCESS_TOKEN")
HEADERS = {"Authorization": f"Bearer {TOKEN}", "Accept": "application/json"}
BASE = "https://api.upstox.com/v2/historical-candle"
TODAY = date.today()
TODAY_STR = TODAY.strftime("%Y-%m-%d")

def get_candles(key, interval="day"):
    try:
        if interval == "day":
            from_date = (TODAY - timedelta(days=220)).strftime("%Y-%m-%d")
        else:
            from_date = (TODAY - timedelta(days=1100)).strftime("%Y-%m-%d")
        url = f"{BASE}/{key}/{interval}/{TODAY_STR}/{from_date}"
        r = requests.get(url, headers=HEADERS, timeout=30)
        if r.status_code != 200:
            return None
        data = r.json().get("data", {}).get("candles", [])
        if not data:
            return None
        df = pd.DataFrame(data, columns=["ts","open","high","low","close","volume","oi"])
        df["ts"] = pd.to_datetime(df["ts"])
        return df.sort_values("ts").reset_index(drop=True)
    except Exception:
        return None

def ema(s, n):
    return s.ewm(span=n, adjust=False).mean()

def sma(s, n):
    return s.rolling(n).mean()

def wma(s, n):
    w = np.arange(1, n+1)
    return s.rolling(n).apply(lambda x: np.dot(x, w)/w.sum(), raw=True)

def vwma(close, vol, n):
    # Volume Weighted Moving Average - Chartink VWMA(20)
    # VWMA = sum(Close * Volume) / sum(Volume) over n days
    return (close * vol).rolling(n).sum() / vol.rolling(n).sum()

def rsi(s, n=9):
    d = s.diff()
    up = d.clip(lower=0); dn = -d.clip(upper=0)
    ru = up.ewm(alpha=1/n, adjust=False).mean()
    rd = dn.ewm(alpha=1/n, adjust=False).mean()
    rd = rd.replace(0, np.nan)
    return 100 - (100/(1+ru/rd))

def adx(high, low, close, n=14):
    tr1 = high - low
    tr2 = (high - close.shift(1)).abs()
    tr3 = (low - close.shift(1)).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1/n, adjust=False).mean()
    up_move = high - high.shift(1)
    dn_move = low.shift(1) - low
    plus_dm = np.where((up_move > dn_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((dn_move > up_move) & (dn_move > 0), dn_move, 0.0)
    plus_dm = pd.Series(plus_dm, index=close.index).ewm(alpha=1/n, adjust=False).mean()
    minus_dm = pd.Series(minus_dm, index=close.index).ewm(alpha=1/n, adjust=False).mean()
    plus_di = 100 * (plus_dm / atr.replace(0, np.nan))
    minus_di = 100 * (minus_dm / atr.replace(0, np.nan))
    dx = 100 * ((plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan))
    return dx.ewm(alpha=1/n, adjust=False).mean()

def get_pb(sym):
    try:
        pb = yf.Ticker(sym + ".NS").info.get("priceToBook")
        return float(pb) if pb is not None else None
    except Exception:
        return None

def main():
    print(f"=== SWING TRADING SCAN - MTF RSI - {TODAY_STR} ===")
    if os.path.exists("avwap_universe.csv"):
        uni = pd.read_csv("avwap_universe.csv")
        print(f"Proxy Universe: avwap_universe.csv {len(uni)} stocks")
    elif os.path.exists("proxy_avwap_universe.csv"):
        uni = pd.read_csv("proxy_avwap_universe.csv")
        print(f"Proxy Universe: proxy_avwap_universe.csv {len(uni)} stocks")
    else:
        print("ERROR: No Proxy universe found - NO TRADE. Proxy must run first on Saturday.")
        uni = pd.DataFrame(columns=["symbol","instrument_key"])
        uni.to_csv("swing_trading_universe.csv", index=False)
        pd.DataFrame().to_csv("swing_trading_today.csv", index=False)
        with open("swing_trading_telegram.txt","w") as f:
            f.write(f"SWING TRADING - {TODAY_STR} - NO TRADE\nUniverse: 0 - Proxy universe not found. Run Proxy Saturday first.")
        return

    uni.to_csv("swing_trading_universe.csv", index=False)
    out = []
    for idx, row in uni.iterrows():
        sym = str(row["symbol"]).strip()
        key = str(row["instrument_key"]).strip()
        try:
            d = get_candles(key, "day")
            if d is None or len(d) < 60:
                continue
            m = get_candles(key, "month")
            if m is None or len(m) < 15:
                continue
            close = d["close"]; high = d["high"]; low = d["low"]; vol = d["volume"]
            c = float(close.iloc[-1])
            h1 = float(high.iloc[-2])

            # F1: EMA(Close,3) >= WMA(Close,21)
            ema_c3 = float(ema(close, 3).iloc[-1])
            wma_c21 = float(wma(close, 21).iloc[-1])

            # F2: SMA(Close,9) >= VWMA(20) - CORRECTED
            sma_c9 = float(sma(close, 9).iloc[-1])
            vwma20 = float(vwma(close, vol, 20).iloc[-1])

            # F4/F5: RSI
            rsi9_s = rsi(close, 9)
            rsi9 = float(rsi9_s.iloc[-1])
            rsi9_prev = float(rsi9_s.iloc[-2])
            ema_rsi3 = float(ema(rsi9_s, 3).iloc[-1])
            wma_rsi21 = float(wma(rsi9_s, 21).iloc[-1])

            # F7: Monthly RSI
            m_rsi14 = float(rsi(m["close"], 14).iloc[-1])

            # F8/F9: ADX
            adx_s = adx(high, low, close, 14)
            adx_now = float(adx_s.iloc[-1])
            adx_prev = float(adx_s.iloc[-2])

            f1 = ema_c3 >= wma_c21
            f2 = sma_c9 >= vwma20
            f4 = rsi9 > rsi9_prev
            f5 = ema_rsi3 >= wma_rsi21
            f6 = c > h1
            f7 = m_rsi14 > 60
            f8 = adx_now >= 20
            f9 = adx_now > adx_prev

            if not (f1 and f2 and f4 and f5 and f6 and f7 and f8 and f9):
                continue

            # F3: PB > 1 - only for passers
            pb = get_pb(sym)
            if pb is None or pb <= 1:
                continue

            entry = round(c, 2)
            ema20 = float(ema(close, 20).iloc[-1])
            low3 = float(low.iloc[-3:].min())
            sl = round(min(low3, ema20) * 0.995, 2)
            risk = (entry - sl)/entry*100 if entry else 0
            t1 = round(entry + 1.0*(entry-sl), 2)
            t2 = round(entry + 2.0*(entry-sl), 2)
            t3 = round(entry + 3.0*(entry-sl), 2)
            out.append({"Symbol": sym, "Close": entry, "PrevHigh": round(h1,2), "Entry": entry, "SL": sl, "T1": t1, "T2": t2, "T3": t3, "Risk%": round(risk,2), "RSI9": round(rsi9,1), "MonthlyRSI14": round(m_rsi14,1), "ADX14": round(adx_now,1), "PB": pb, "Source": "ProxyOnly"})
            print(f"PASS {sym} Close {c:.2f} RSI9 {rsi9:.1f} M-RSI {m_rsi14:.1f} ADX {adx_now:.1f} PB {pb}")
        except Exception as e:
            print(f"Skip {sym}: {e}")
            continue
        time.sleep(0.02)

    df = pd.DataFrame(out).sort_values("Risk%", ascending=True) if out else pd.DataFrame()
    df.to_csv("swing_trading_today.csv", index=False)
    print(f"TOTAL SWING PICKS: {len(df)}")
    with open("swing_trading_telegram.txt","w") as f:
        if len(df) == 0:
            f.write(f"SWING TRADING - {TODAY_STR} - NO TRADE\nUniverse: {len(uni)} stocks (Proxy Only)\nNo stock passed all filters. Skip swing today, paper only.")
        else:
            f.write(f"SWING TRADING - {TODAY_STR} - {len(df)} PICKS - Paper Only\nUniverse: {len(uni)} (Proxy Only)\nHold: 3-10 days. Book 50% at T1, rest trail.\n\n")
            for _, r in df.iterrows():
                f.write(f"{r['Symbol']} - Entry {r['Entry']} | SL {r['SL']} | T1 {r['T1']} | T2 {r['T2']} | T3 {r['T3']} | RSI9 {r['RSI9']} | M-RSI {r['MonthlyRSI14']} | ADX {r['ADX14']} | PB {r['PB']}\n")
            f.write("\nRule: Buy ONLY if price crosses Entry. SL is hard SL. Book 50% at T1.")
    print(df.to_string() if len(df) > 0 else "No picks")

if __name__ == "__main__":
    main()
