# pullback_choch_scan.py - PULLBACK + GRAB + CHoCH 1H + P&F TAG - Paper Only
import os, pandas as pd, numpy as np, requests
from datetime import date, timedelta

TOKEN = os.getenv("UPSTOX_ACCESS_TOKEN")
HEADERS = {"Authorization": f"Bearer {TOKEN}", "Accept": "application/json"}
BASE = "https://api.upstox.com/v2/historical-candle"
TODAY = date.today().strftime("%Y-%m-%d")

def get_candles(key, interval, days):
    try:
        frm = (date.today() - timedelta(days=days)).strftime("%Y-%m-%d")
        url = f"{BASE}/{key}/{interval}/{TODAY}/{frm}"
        r = requests.get(url, headers=HEADERS, timeout=30)
        data = r.json().get("data", {}).get("candles", [])
        if not data: return None
        df = pd.DataFrame(data, columns=["ts","open","high","low","close","volume","oi"])
        df["ts"] = pd.to_datetime(df["ts"])
        return df.sort_values("ts").reset_index(drop=True)
    except: return None

def ema(s,n): return s.ewm(span=n, adjust=False).mean()

# --- NEW: P&F TAG - Filter NAHI, sirf Tag ---
# Video wala 3% Box, Monthly logic ka Daily approximation
# Bullish = Price ne pichle 2 P&F Highs tode hai
def pf_tag(d):
    try:
        if d is None or len(d) < 60: return "NOT BULLISH"
        # 1% Box P&F - Daily pe
        closes = d["close"].values
        # Last 60 din ke 2 swing high
        last60 = d.iloc[-60:]
        # P&F Double Top approximation: Price > pichle 2 swing high me se bada wala
        # Aur price > EMA50 (Uptrend)
        h1 = float(last60["high"].max())
        # Pichla high hatake dusra high
        h_without_max = last60[last60["high"] < h1]
        h2 = float(h_without_max["high"].max()) if len(h_without_max)>0 else h1
        c = float(d["close"].iloc[-1])
        e50 = float(ema(d["close"],50).iloc[-1])
        # Bullish = Current price dono high ke upar + EMA50 ke upar
        if c > h1 and c > e50:
            return "BULLISH"
        # Strong Bullish ke liye ek condition aur: Price ne 20 din me naya high banaya
        if c > h2 and c > e50 and c >= float(last60["high"].max())*0.98:
            return "BULLISH"
        return "NOT BULLISH"
    except:
        return "NOT BULLISH"

def main():
    uni = pd.read_csv("avwap_universe.csv") if os.path.exists("avwap_universe.csv") else pd.read_csv("proxy_avwap_universe.csv")
    print(f"Universe: {len(uni)} Proxy Only")
    out=[]
    for _,row in uni.iterrows():
        sym=str(row["symbol"]).strip(); key=str(row["instrument_key"]).strip()
        try:
            h1 = get_candles(key, "60minute", 30)
            d = get_candles(key, "day", 220)
            if h1 is None or len(h1)<100 or d is None: continue
            close=h1["close"]; high=h1["high"]; low=h1["low"]
            d_close=d["close"]
            if float(d_close.iloc[-1]) < float(ema(d_close,50).iloc[-1]): continue
            e21=float(ema(close,21).iloc[-1])
            c=float(close.iloc[-1])
            if abs(c-e21)/e21 > 0.02: continue
            look = h1.iloc[-21:-1]
            swing_low = float(look["low"].min())
            swing_high = float(look["high"].max())
            grab=False; grab_low=None
            for i in range(len(h1)-20, len(h1)-1):
                if float(low.iloc[i]) < swing_low and float(close.iloc[i]) > swing_low:
                    grab=True; grab_low=float(low.iloc[i]); break
            if not grab: continue
            choch = c > swing_high
            if not choch: continue
            entry=round(c,2); sl=round(grab_low*0.995,2)
            risk=entry-sl
            if risk<=0: continue
            t1=round(entry+risk,2); t2=round(entry+2*risk,2)
            # TAG - Filter nahi, sirf info
            tag = pf_tag(d)
            grade = "A+ Trade - Full Qty" if tag=="BULLISH" else "Normal Trade - Half Qty"
            out.append({"Symbol":sym,"Entry":entry,"SL":sl,"T1":t1,"T2":t2,"Risk%":round(risk/entry*100,2),"GrabLow":grab_low,"SwingHigh":swing_high,"PF":tag,"Grade":grade})
            print(f"PASS {sym} Entry {c:.2f} PF:{tag}")
        except Exception as e: continue
    # Sorting: BULLISH wale pehle, fir baki - Picks same rahenge
    df=pd.DataFrame(out).sort_values(["PF","Risk%"], ascending=[True, True]) if out else pd.DataFrame()
    # BULLISH ko upar lane ke liye - BULLISH < NOT BULLISH alphabetically, isliye sahi sort hoga
    df.to_csv("pullback_choch_today.csv", index=False)
    with open("pullback_choch_telegram.txt","w") as f:
        if len(df)==0:
            f.write(f"PULLBACK CHoCH 1H - {TODAY} - NO TRADE\nUniverse: {len(uni)} Proxy Only\nKoi stock ne Liquidity Grab + CHoCH nahi diya. Kal fir check.")
        else:
            f.write(f"PULLBACK CHoCH 1H - {TODAY} - {len(df)} PICKS - Paper Only\nUniverse: {len(uni)} Proxy Only\nHilega-Milega Entry: CHoCH ke baad retrace pe entry.\nP&F Tag = Filter NAHI, sirf Qty decide karne ke liye.\n\n")
            for _,r in df.iterrows():
                emoji = "✅" if r['PF']=="BULLISH" else "⚠️"
                f.write(f"{r['Symbol']} - Entry {r['Entry']} | SL {r['SL']} | T1 {r['T1']} | T2 {r['T2']} | Risk {r['Risk%']}%\n{emoji} P&F: {r['PF']} - {r['Grade']}\n\n")
    print(f"TOTAL: {len(df)}")

if __name__=="__main__": main()
