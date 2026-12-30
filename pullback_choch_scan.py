# pullback_choch_scan.py - PULLBACK + GRAB + CHoCH 1H + P&F TAG + RANGE CONTRACTION TAG - V2 FIXED
# Universe: ONLY Proxy AVWAP - 219 stocks
# Logic: Pullback to EMA21 1H + Liquidity Grab + CHoCH
# Tag 1: P&F Bullish / Not Bullish - Video wala logic
# Tag 2: Range Contraction - Kal ka Range < Parso ke Range ka 0.6 - CROSS OVER PB GEMINI wala logic
# FIX V2: 1. Dono Telegram file naam likhega - pullback_choch_telegram.txt + pullback_telegram.txt
#         2. 0 picks pe bhi pura message likhega - Khali file nahi banegi - Telegram fail nahi hoga
# Paper Only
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

# --- TAG 1: P&F - Filter NAHI, sirf Tag ---
def pf_tag(d):
    try:
        if d is None or len(d) < 60: return "NOT BULLISH"
        last60 = d.iloc[-60:]
        h1 = float(last60["high"].max())
        h_without_max = last60[last60["high"] < h1]
        h2 = float(h_without_max["high"].max()) if len(h_without_max)>0 else h1
        c = float(d["close"].iloc[-1])
        e50 = float(ema(d["close"],50).iloc[-1])
        if c > h1 and c > e50:
            return "BULLISH"
        if c > h2 and c > e50 and c >= float(last60["high"].max())*0.98:
            return "BULLISH"
        return "NOT BULLISH"
    except:
        return "NOT BULLISH"

# --- TAG 2: RANGE CONTRACTION - CROSS OVER PB GEMINI wala ---
# Kal ka Range < Parso ke Range ka 0.6 = Squeeze hua, breakout ke pehle shanti
def contraction_tag(d):
    try:
        if d is None or len(d) < 5: return "NO"
        # d me last candle kal ki complete candle hai (aaj ki partial ko chhod ke)
        # Last 2 complete candles ka range
        r_yesterday = float(d["high"].iloc[-2] - d["low"].iloc[-2])
        r_day_before = float(d["high"].iloc[-3] - d["low"].iloc[-3])
        if r_day_before <= 0: return "NO"
        ratio = r_yesterday / r_day_before
        if ratio < 0.6:
            return "YES"
        return "NO"
    except:
        return "NO"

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
            # TAGS - Dono Filter nahi, sirf Qty decide karne ke liye
            tag_pf = pf_tag(d)
            tag_con = contraction_tag(d)
            # Grade: Dono YES = A++ | Ek YES = A+ | Dono NO = Normal
            if tag_pf=="BULLISH" and tag_con=="YES":
                grade = "A++ Trade - Full Qty - Strongest"
            elif tag_pf=="BULLISH" or tag_con=="YES":
                grade = "A+ Trade - Full Qty"
            else:
                grade = "Normal Trade - Half Qty"
            out.append({"Symbol":sym,"Entry":entry,"SL":sl,"T1":t1,"T2":t2,"Risk%":round(risk/entry*100,2),"GrabLow":grab_low,"SwingHigh":swing_high,"PF":tag_pf,"Contraction":tag_con,"Grade":grade})
            print(f"PASS {sym} Entry {c:.2f} PF:{tag_pf} Contraction:{tag_con}")
        except Exception as e: continue
    # Sorting: A++ pehle, fir A+, fir Normal - Picks same rahenge
    df=pd.DataFrame(out) if out else pd.DataFrame()
    if len(df)>0:
        order = {"A++ Trade - Full Qty - Strongest":0, "A+ Trade - Full Qty":1, "Normal Trade - Half Qty":2}
        df["sort"] = df["Grade"].map(order)
        df = df.sort_values(["sort","Risk%"]).drop(columns=["sort"])
    df.to_csv("pullback_choch_today.csv", index=False)
    # --- TELEGRAM MESSAGE - V2 FIXED ---
    # 0 picks pe bhi pura message banega - Khali nahi hoga
    if len(df)==0:
        signal = f"PULLBACK CHoCH 1H - {TODAY} - NO TRADE\n"
        signal += f"Universe: {len(uni)} Proxy Only\n"
        signal += f"TOTAL: 0\n\n"
        signal += f"Koi stock ne Liquidity Grab + CHoCH nahi diya.\n"
        signal += f"Kal fir check.\n\n"
        signal += f"Reason: 1H Candle abhi close nahi hui hogi ya Grab + CHoCH dono ek saath nahi bane.\n"
        signal += f"Agli Candle Close ke baad fir Run karo.\n\n"
        signal += f"Paper Only"
    else:
        signal = f"PULLBACK CHoCH 1H - {TODAY} - {len(df)} PICKS - Paper Only\n"
        signal += f"Universe: {len(uni)} Proxy Only\n"
        signal += f"TOTAL: {len(df)}\n"
        signal += f"Hilega-Milega Entry: CHoCH ke baad retrace pe entry.\n"
        signal += f"Tags = Filter NAHI, sirf Qty decide karne ke liye.\n\n"
        for _,r in df.iterrows():
            emoji_pf = "✅" if r['PF']=="BULLISH" else "⚠️"
            emoji_con = "💪" if r['Contraction']=="YES" else "➖"
            signal += f"{r['Symbol']} - Entry {r['Entry']} | SL {r['SL']} | T1 {r['T1']} | T2 {r['T2']} | Risk {r['Risk%']}%\n"
            signal += f"{emoji_pf} P&F: {r['PF']} | {emoji_con} Contraction: {r['Contraction']}\n"
            signal += f"⭐ {r['Grade']}\n\n"
    # FIX V2: Dono naam se file likho - Workflow chahe jo naam dhoondhe, milegi
    with open("pullback_choch_telegram.txt","w") as f:
        f.write(signal)
    with open("pullback_telegram.txt","w") as f:
        f.write(signal)
    print(f"TOTAL: {len(df)}")
    print(f"Saved: pullback_choch_telegram.txt + pullback_telegram.txt - Length {len(signal)} chars")

if __name__=="__main__": main()
