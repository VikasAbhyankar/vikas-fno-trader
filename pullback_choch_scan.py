# pullback_choch_scan.py - PULLBACK + LIQUIDITY GRAB + CHoCH - 1H - SWING
# Universe: ONLY Proxy AVWAP - 219 stocks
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

def main():
    uni = pd.read_csv("avwap_universe.csv") if os.path.exists("avwap_universe.csv") else pd.read_csv("proxy_avwap_universe.csv")
    print(f"Universe: {len(uni)} Proxy Only")
    out=[]
    for _,row in uni.iterrows():
        sym=str(row["symbol"]).strip(); key=str(row["instrument_key"]).strip()
        try:
            # 1H candles - last 30 days = ~210 candles
            h1 = get_candles(key, "60minute", 30)
            d = get_candles(key, "day", 220)
            if h1 is None or len(h1)<100 or d is None: continue
            close=h1["close"]; high=h1["high"]; low=h1["low"]
            # Trend filter - Daily uptrend hona chahiye
            d_close=d["close"]
            if float(d_close.iloc[-1]) < float(ema(d_close,50).iloc[-1]): continue
            # Pullback: Price EMA21 1H ke paas aaya
            e21=float(ema(close,21).iloc[-1])
            c=float(close.iloc[-1])
            if abs(c-e21)/e21 > 0.02: continue # 2% se zyada door hai to pullback nahi

            # Last 20 candles me Swing Low / High
            look = h1.iloc[-21:-1]
            swing_low = float(look["low"].min())
            swing_high = float(look["high"].max())
            # Liquidity Grab: kisi candle ne swing_low ke neeche wick maara, close andar hua
            grab=False; grab_low=None
            for i in range(len(h1)-20, len(h1)-1):
                if float(low.iloc[i]) < swing_low and float(close.iloc[i]) > swing_low:
                    grab=True; grab_low=float(low.iloc[i]); break
            if not grab: continue
            # CHoCH: Last candle ne swing_high toda
            choch = c > swing_high
            if not choch: continue

            entry=round(c,2); sl=round(grab_low*0.995,2)
            risk=entry-sl
            if risk<=0: continue
            t1=round(entry+risk,2); t2=round(entry+2*risk,2)
            out.append({"Symbol":sym,"Entry":entry,"SL":sl,"T1":t1,"T2":t2,"Risk%":round(risk/entry*100,2),"GrabLow":grab_low,"SwingHigh":swing_high,"EMA21_1H":round(e21,2),"Source":"Pullback+Grab+CHoCH 1H"})
            print(f"PASS {sym} Entry {c:.2f} GrabLow {grab_low:.2f} CHoCH High {swing_high:.2f}")
        except Exception as e: continue
    df=pd.DataFrame(out).sort_values("Risk%") if out else pd.DataFrame()
    df.to_csv("pullback_choch_today.csv", index=False)
    with open("pullback_choch_telegram.txt","w") as f:
        if len(df)==0:
            f.write(f"PULLBACK CHoCH 1H - {TODAY} - NO TRADE\nUniverse: {len(uni)} Proxy Only\nKoi stock ne Liquidity Grab + CHoCH nahi diya. Kal fir check.")
        else:
            f.write(f"PULLBACK CHoCH 1H - {TODAY} - {len(df)} PICKS - Paper Only\nUniverse: {len(uni)} Proxy Only\nHilega-Milega Entry: CHoCH ke baad retrace pe entry.\n\n")
            for _,r in df.iterrows():
                f.write(f"{r['Symbol']} - Entry {r['Entry']} | SL {r['SL']} | T1 {r['T1']} | T2 {r['T2']} | Risk {r['Risk%']}% | GrabLow {r['GrabLow']}\n")
    print(f"TOTAL: {len(df)}")

if __name__=="__main__": main()
