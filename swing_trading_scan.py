# swing_trading_scan.py - SWING TRADING - Chartink MTF RSI + 50 EMA PULLBACK - V2
# Universe: ONLY Proxy AVWAP (avwap_universe.csv) - NO F&O, NO NSE Cash fallback
# Filters from Chartink screenshot (zoomed):
# 1. EMA(Close,3) >= WMA(Close,21)
# 2. SMA(Close,9) >= VWMA(20)
# 3. PB > 1
# 4. RSI(9) crossed above prev RSI(9)
# 5. EMA(RSI9,3) >= WMA(RSI9,21)
# 6. Close > prev High
# 7. Monthly RSI(14) > 60
# 8. ADX(14) >= 20
# 9. ADX(14) > prev ADX(14)
# NEW V2: 50 EMA PULLBACK - SWING MODE - Chartink 50 EMA Pullback Scan
#   Chartink: Close>100, Vol>100k, EMA50>EMA200, EMA20>EMA50, Low in [EMA50*0.97, EMA50*1.01], Close>EMA50, Close>Open, Close>PrevClose
#   SWING MODE: SL WIDE = EMA50*0.96 (4% - Gap ke liye), Entry = Daily Close pe, Hold 3-10 din, T1 5% / T2 10% / T3 15%
#   SWING me Low ka band Day se wide hai - 3% neeche tak chalega, kyunki Swing me ek din ki wick zyada hilti hai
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

# ---------- NEW V2: 50 EMA PULLBACK - SWING MODE ----------
def ema50_pullback_swing(sym, d):
    try:
        close = d["close"]; low = d["low"]; vol = d["volume"]; op = d["open"]
        if len(d) < 210:
            return {"Pass": False, "Reason": "Data < 210 din"}
        c = float(close.iloc[-1]); c_prev = float(close.iloc[-2]); o = float(op.iloc[-1]); l = float(low.iloc[-1]); v = float(vol.iloc[-1])
        ema20 = float(ema(close, 20).iloc[-1]); ema50 = float(ema(close, 50).iloc[-1]); ema200 = float(ema(close, 200).iloc[-1])
        # SWING MODE - Low ka band WIDE hai - Day me 1.5% tha, Swing me 3% hai
        f_close100 = c > 100
        f_vol = v > 100000
        f_trend_long = ema50 > ema200
        f_trend_short = ema20 > ema50
        f_low_near = (l <= ema50 * 1.01) and (l >= ema50 * 0.97)
        f_close_above = c > ema50
        f_green = c > o
        f_up = c > c_prev
        passed = f_close100 and f_vol and f_trend_long and f_trend_short and f_low_near and f_close_above and f_green and f_up
        # SWING MODE - Entry Close pe, SL WIDE 4%, Target % me
        entry = round(c, 2)
        sl = round(ema50 * 0.96, 2)  # 4% neeche - Gap ke liye jagah
        if sl >= entry:
            sl = round(entry * 0.96, 2)
        t1 = round(entry * 1.05, 2); t2 = round(entry * 1.10, 2); t3 = round(entry * 1.15, 2)
        reason = f"EMA50 {ema50:.2f} | Low {l:.2f} ({(l-ema50)/ema50*100:+.2f}%) | Close {c:.2f}"
        return {"Pass": passed, "EMA50": round(ema50, 2), "EMA20": round(ema20, 2), "EMA200": round(ema200, 2), "Entry": entry, "SL": sl, "T1": t1, "T2": t2, "T3": t3, "RiskPct": round((entry-sl)/entry*100, 2) if entry else 0, "Low": round(l, 2), "Reason": reason}
    except Exception as e:
        return {"Pass": False, "Reason": f"Error {e}"}

def main():
    print(f"=== SWING TRADING SCAN - MTF RSI + EMA50 PULLBACK - {TODAY_STR} ===")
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
            c = float(close.iloc[-1]); h1 = float(high.iloc[-2])
            ema_c3 = float(ema(close, 3).iloc[-1]); wma_c21 = float(wma(close, 21).iloc[-1])
            sma_c9 = float(sma(close, 9).iloc[-1]); vwma20 = float(vwma(close, vol, 20).iloc[-1])
            rsi9_s = rsi(close, 9); rsi9 = float(rsi9_s.iloc[-1]); rsi9_prev = float(rsi9_s.iloc[-2])
            ema_rsi3 = float(ema(rsi9_s, 3).iloc[-1]); wma_rsi21 = float(wma(rsi9_s, 21).iloc[-1])
            m_rsi14 = float(rsi(m["close"], 14).iloc[-1])
            adx_s = adx(high, low, close, 14); adx_now = float(adx_s.iloc[-1]); adx_prev = float(adx_s.iloc[-2])
            f1 = ema_c3 >= wma_c21; f2 = sma_c9 >= vwma20; f4 = rsi9 > rsi9_prev; f5 = ema_rsi3 >= wma_rsi21; f6 = c > h1; f7 = m_rsi14 > 60; f8 = adx_now >= 20; f9 = adx_now > adx_prev
            swing_pass = (f1 and f2 and f4 and f5 and f6 and f7 and f8 and f9)
            # NEW V2: 50 EMA Pullback - Swing Mode - Har stock pe nikalo
            pb50 = ema50_pullback_swing(sym, d)
            # Agar Swing bhi fail aur Pullback bhi fail to skip
            if not swing_pass and not pb50.get("Pass"):
                continue
            pb = get_pb(sym)
            if pb is None or pb <= 1:
                continue
            # Type decide karo
            if swing_pass and pb50.get("Pass"):
                pick_type = "SWING+EMA50 - SABSE STRONG"
            elif swing_pass:
                pick_type = "SWING"
            else:
                pick_type = "EMA50_PULLBACK_WATCH"
            entry = round(c, 2)
            ema20 = float(ema(close, 20).iloc[-1])
            low3 = float(low.iloc[-3:].min())
            sl = round(min(low3, ema20) * 0.995, 2)
            risk = (entry - sl)/entry*100 if entry else 0
            t1 = round(entry + 1.0*(entry-sl), 2); t2 = round(entry + 2.0*(entry-sl), 2); t3 = round(entry + 3.0*(entry-sl), 2)
            out.append({"Symbol": sym, "Type": pick_type, "Close": entry, "PrevHigh": round(h1,2), "Entry": entry, "SL": sl, "T1": t1, "T2": t2, "T3": t3, "Risk%": round(risk,2),
                        "EMA50": pb50.get("EMA50", 0), "EMA50Entry": pb50.get("Entry", 0), "EMA50SL": pb50.get("SL", 0), "EMA50T1": pb50.get("T1", 0), "EMA50T2": pb50.get("T2", 0), "EMA50T3": pb50.get("T3", 0), "EMA50RiskPct": pb50.get("RiskPct", 0), "EMA50Pass": bool(pb50.get("Pass")),
                        "RSI9": round(rsi9,1), "MonthlyRSI14": round(m_rsi14,1), "ADX14": round(adx_now,1), "PB": pb, "Source": "ProxyOnly"})
            print(f"PASS {sym} [{pick_type}] Close {c:.2f} RSI9 {rsi9:.1f} ADX {adx_now:.1f} | EMA50 {pb50.get('EMA50')} Pass {pb50.get('Pass')}")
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
                f.write(f"{r['Symbol']} [{r['Type']}] - Entry {r['Entry']} | SL {r['SL']} | T1 {r['T1']} | T2 {r['T2']} | T3 {r['T3']} | RSI9 {r['RSI9']} | M-RSI {r['MonthlyRSI14']} | ADX {r['ADX14']} | PB {r['PB']}\n")
                if r.get("EMA50Pass"):
                    f.write(f"  -> EMA50 PULLBACK (SWING) Entry {r['EMA50Entry']} | SL {r['EMA50SL']} (4% Wide) | T1 {r['EMA50T1']} (5%) | T2 {r['EMA50T2']} (10%) | T3 {r['EMA50T3']} (15%) | EMA50 {r['EMA50']} | Hold 3-10 din\n")
            f.write("\nRule: Buy ONLY if price crosses Entry. SL is hard SL. Book 50% at T1.\nRule EMA50 PULLBACK (SWING): Buy ONLY on Daily Close above EMA50. SL = EMA50 x 0.96. Gap ke liye SL wide hai, Day wala tight SL mat lagana. Hold 3-10 din.")
    print(df.to_string() if len(df) > 0 else "No picks")

if __name__ == "__main__":
    main()
