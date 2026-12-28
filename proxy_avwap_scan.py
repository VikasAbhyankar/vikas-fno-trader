# proxy_avwap_scan.py - PROXY AVWAP 20112026 - FULL NSE CASH VERSION
# Run: Every Saturday - Keeps stocks that passed in last 60 days
# Universe: nse_cash_list.csv (~2800 stocks) -> proxy_avwap_universe.csv
import os, time, requests, pandas as pd, numpy as np, yfinance as yf
from datetime import date, timedelta

TOKEN = os.getenv("UPSTOX_ACCESS_TOKEN")
HEADERS = {"Authorization": f"Bearer {TOKEN}", "Accept": "application/json"}
BASE = "https://api.upstox.com/v2/historical-candle"
TODAY = date.today()
TODAY_STR = TODAY.strftime("%Y-%m-%d")
UNIVERSE_FILE = "proxy_avwap_universe.csv"
KEEP_DAYS = 60

def get_candles(instrument_key, interval="day"):
    try:
        url = f"{BASE}/{instrument_key}/{interval}/1/{TODAY_STR}"
        r = requests.get(url, headers=HEADERS, timeout=30)
        if r.status_code != 200:
            return None
        data = r.json().get("data", {}).get("candles", [])
        if not data:
            return None
        df = pd.DataFrame(data, columns=["ts","open","high","low","close","volume","oi"])
        df["ts"] = pd.to_datetime(df["ts"])
        df = df.sort_values("ts").reset_index(drop=True)
        return df
    except Exception:
        return None

def ema(s, n):
    return s.ewm(span=n, adjust=False).mean()

def rsi(s, n=9):
    d = s.diff()
    up = d.clip(lower=0); dn = -d.clip(upper=0)
    ru = up.ewm(alpha=1/n, adjust=False).mean()
    rd = dn.ewm(alpha=1/n, adjust=False).mean()
    rs = ru / rd.replace(0, np.nan)
    return 100 - (100/(1+rs))

def get_pb(symbol):
    try:
        t = yf.Ticker(symbol + ".NS")
        pb = t.info.get("priceToBook")
        return float(pb) if pb else None
    except Exception:
        return None

def main():
    print(f"=== PROXY AVWAP SCAN - FULL NSE CASH - {TODAY_STR} ===")
    if os.path.exists("nse_cash_list.csv"):
        uni = pd.read_csv("nse_cash_list.csv")
        print(f"Universe: NSE Cash - {len(uni)} stocks")
    else:
        uni = pd.read_csv("nifty500_list.csv")
        print(f"Fallback: Nifty 500 - {len(uni)} stocks - Run build_nse_cash_list.py first!")

    old = pd.DataFrame()
    if os.path.exists(UNIVERSE_FILE):
        try:
            old = pd.read_csv(UNIVERSE_FILE)
            if "first_seen" not in old.columns:
                old["first_seen"] = TODAY_STR
            if "last_seen" not in old.columns:
                old["last_seen"] = TODAY_STR
            old["first_seen"] = pd.to_datetime(old["first_seen"], errors="coerce")
            old["last_seen"] = pd.to_datetime(old["last_seen"], errors="coerce")
            print(f"Old universe loaded: {len(old)} stocks")
        except Exception as e:
            print(f"Old universe read failed: {e}")
            old = pd.DataFrame()

    passed_today = []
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
            close = d["close"]; high = d["high"]; vol = d["volume"]
            c = float(close.iloc[-1])
            c1 = float(close.iloc[-2])
            h1 = float(high.iloc[-2])
            h5 = float(high.iloc[-6])
            ema20 = float(ema(close, 20).iloc[-1])
            ema50 = float(ema(close, 50).iloc[-1])
            vol_sma20 = float(vol.rolling(20).mean().iloc[-1])
            rsi9 = float(rsi(close, 9).iloc[-1])
            m_rsi14 = float(rsi(m["close"], 14).iloc[-1])

            f1 = c > h1
            f2 = c > h5
            f3 = c > ema20
            f4 = ema20 > ema50
            f5 = float(vol.iloc[-1]) > 1.5 * vol_sma20
            f6 = rsi9 > 55
            f7 = c > 100
            f8 = c > c1
            f9 = m_rsi14 > 60
            if not (f1 and f2 and f3 and f4 and f5 and f6 and f7 and f8 and f9):
                continue

            pb = get_pb(sym)
            if pb is not None and pb <= 1:
                continue

            passed_today.append({
                "symbol": sym, "instrument_key": key,
                "close": round(float(c),2),
                "ema20": round(float(ema20),2),
                "ema50": round(float(ema50),2),
                "rsi9": round(float(rsi9),1),
                "monthly_rsi14": round(float(m_rsi14),1),
                "volume": int(vol.iloc[-1]),
                "vol_sma20": int(vol_sma20),
                "vol_ratio": round(float(vol.iloc[-1]/vol_sma20),2) if vol_sma20 else 0,
                "pb": pb,
                "first_seen": pd.to_datetime(TODAY_STR),
                "last_seen": pd.to_datetime(TODAY_STR),
                "status": "PASS_TODAY",
                "days_in_universe": 1,
            })
            if idx % 100 == 0:
                print(f"Progress {idx}/{len(uni)} - Passed so far {len(passed_today)}")
        except Exception as e:
            continue
        time.sleep(0.05)

    passed_df = pd.DataFrame(passed_today)
    print(f"Passed today: {len(passed_df)}")

    # FIX 1: Always create all 3 output files even when 0 passed + old empty
    if old.empty and passed_df.empty:
        cols = ["symbol","instrument_key","close","ema20","ema50","rsi9","monthly_rsi14","volume","vol_sma20","vol_ratio","pb","first_seen","last_seen","status","days_in_universe"]
        pd.DataFrame(columns=cols).to_csv(UNIVERSE_FILE, index=False)
        pd.DataFrame(columns=["symbol","instrument_key"]).to_csv("avwap_universe.csv", index=False)
        with open("proxy_universe_summary.txt","w") as f:
            f.write(f"PROXY AVWAP UNIVERSE - FULL NSE CASH - {TODAY_STR}\nTotal: 0 | New Pass Today: 0 | Kept Old: 0 | Removed >60d: 0\n")
            f.write("New: None - No stock passed all 9 filters today. Universe empty - Day Trading will use Cash fallback tomorrow.\n")
        print("Passed 0 - Empty universe saved + summary created")
        return

    if old.empty:
        merged = passed_df.copy()
        removed = 0
    elif passed_df.empty:
        merged = old.copy()
        merged["status"] = "KEPT_OLD - No new pass today"
        removed = 0
    else:
        old_keep = old[["symbol","first_seen"]].drop_duplicates("symbol")
        passed_df = passed_df.drop(columns=["first_seen"], errors="ignore").merge(old_keep, on="symbol", how="left")
        passed_df["first_seen"] = passed_df["first_seen"].fillna(pd.to_datetime(TODAY_STR))
        not_passed = old[~old["symbol"].isin(passed_df["symbol"])].copy()
        not_passed["status"] = "KEPT_OLD - In 60d window"
        merged = pd.concat([passed_df, not_passed], ignore_index=True)
        removed = 0

    cutoff = pd.to_datetime(TODAY) - timedelta(days=KEEP_DAYS)
    before = len(merged)
    merged["last_seen"] = pd.to_datetime(merged["last_seen"], errors="coerce")
    merged["first_seen"] = pd.to_datetime(merged["first_seen"], errors="coerce")
    merged = merged[merged["last_seen"] >= cutoff].copy()
    removed = before - len(merged)
    merged["days_in_universe"] = (pd.to_datetime(TODAY) - merged["first_seen"]).dt.days + 1
    merged["first_seen"] = merged["first_seen"].dt.strftime("%Y-%m-%d")
    merged["last_seen"] = merged["last_seen"].dt.strftime("%Y-%m-%d")
    merged = merged.sort_values(["status","symbol"]).reset_index(drop=True)
    cols = ["symbol","instrument_key","close","ema20","ema50","rsi9","monthly_rsi14","volume","vol_sma20","vol_ratio","pb","first_seen","last_seen","status","days_in_universe"]
    for c in cols:
        if c not in merged.columns:
            merged[c] = ""
    merged = merged[cols]
    merged.to_csv(UNIVERSE_FILE, index=False)
    merged[["symbol","instrument_key"]].to_csv("avwap_universe.csv", index=False)

    new_today = merged[merged["status"] == "PASS_TODAY"]
    kept_old = merged[merged["status"].str.contains("KEPT_OLD", na=False)]
    print(f"\n=== FINAL UNIVERSE {TODAY_STR} ===")
    print(f"Total: {len(merged)} | New Pass: {len(new_today)} | Kept Old: {len(kept_old)} | Removed >60d: {removed}")
    with open("proxy_universe_summary.txt","w") as f:
        f.write(f"PROXY AVWAP UNIVERSE - FULL NSE CASH - {TODAY_STR}\nTotal: {len(merged)} | New Pass Today: {len(new_today)} | Kept Old: {len(kept_old)} | Removed >60d: {removed}\n")
        f.write(f"New: {', '.join(new_today['symbol'].tolist()) if len(new_today) else 'None'}\n")
        f.write(f"Universe: {', '.join(merged['symbol'].tolist()) if len(merged) else 'Empty'}\n")

if __name__ == "__main__":
    main()
