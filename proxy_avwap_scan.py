# proxy_avwap_scan.py - PROXY AVWAP 20112026 - Chartink replica
# Output: proxy_avwap_universe.csv -> becomes universe for hilega_scan.py
import os, time, requests, pandas as pd, numpy as np, yfinance as yf

TOKEN = os.getenv("UPSTOX_ACCESS_TOKEN")
HEADERS = {"Authorization": f"Bearer {TOKEN}", "Accept": "application/json"}
BASE = "https://api.upstox.com/v2/historical-candle"

def get_candles(instrument_key, interval="day", days=400):
    # interval: day for daily, month for monthly
    url = f"{BASE}/{instrument_key}/{interval}/1/{'2026-12-28'}"  # end date auto-handled below
    # Use NSE historical API with to_date = today
    from datetime import date, timedelta
    to_date = date.today().strftime("%Y-%m-%d")
    url = f"{BASE}/{instrument_key}/{interval}/1/{to_date}"
    # Upstox returns max ~400 candles, we need pagination via from/to - use simple call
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

def ema(s, n): return s.ewm(span=n, adjust=False).mean()
def rsi(s, n=9):
    d = s.diff()
    up = d.clip(lower=0); dn = -d.clip(upper=0)
    ru = up.ewm(alpha=1/n, adjust=False).mean()
    rd = dn.ewm(alpha=1/n, adjust=False).mean()
    rs = ru / rd.replace(0, np.nan)
    return 100 - (100/(1+rs))

def get_pb(symbol):
    # symbol like DIVISLAB -> DIVISLAB.NS
    try:
        t = yf.Ticker(symbol + ".NS")
        pb = t.info.get("priceToBook")
        return float(pb) if pb else None
    except:
        return None

def main():
    uni = pd.read_csv("nifty500_list.csv")
    # nifty500_list.csv must have: symbol, instrument_key
    # symbol = DIVISLAB, instrument_key = NSE_EQ|INE...
    out = []
    for _, row in uni.iterrows():
        sym = str(row["symbol"]).strip()
        key = str(row["instrument_key"]).strip()
        try:
            d = get_candles(key, "day")
            if d is None or len(d) < 60: continue
            m = get_candles(key, "month")
            if m is None or len(m) < 15: continue

            close = d["close"]; high = d["high"]; vol = d["volume"]
            c = close.iloc[-1]
            c1 = close.iloc[-2]
            h1 = high.iloc[-2]
            h5 = high.iloc[-6]  # 5 days ago high = high 5 bars back
            ema20 = ema(close, 20).iloc[-1]
            ema50 = ema(close, 50).iloc[-1]
            vol_sma20 = vol.rolling(20).mean().iloc[-1]
            rsi9 = rsi(close, 9).iloc[-1]
            m_rsi14 = rsi(m["close"], 14).iloc[-1]

            # Chartink filters from your screenshot
            f1 = c > h1                    # Close > 1d ago High
            f2 = c > h5                    # Close > 5d ago High
            f3 = c > ema20                 # Close > EMA20
            f4 = ema20 > ema50             # EMA20 > EMA50
            f5 = vol.iloc[-1] > 1.5 * vol_sma20  # Volume > 1.5x SMA20
            f6 = rsi9 > 55
            f7 = c > 100
            f8 = c > c1                    # Close > 1d ago Close
            f9 = m_rsi14 > 60             # Monthly RSI14 > 60

            if not (f1 and f2 and f3 and f4 and f5 and f6 and f7 and f8 and f9):
                continue

            # P/B > 1 - yfinance, skip if not available
            pb = get_pb(sym)
            if pb is not None and pb <= 1:
                continue

            out.append({
                "symbol": sym, "instrument_key": key,
                "close": round(c,2), "ema20": round(ema20,2), "ema50": round(ema50,2),
                "rsi9": round(rsi9,1), "monthly_rsi14": round(m_rsi14,1),
                "volume": int(vol.iloc[-1]), "vol_sma20": int(vol_sma20),
                "vol_ratio": round(vol.iloc[-1]/vol_sma20,2), "pb": pb,
                "reason": "PROXY_AVWAP_PASS"
            })
            print(f"PASS {sym} Close {c} RSI9 {rsi9:.1f} M-RSI {m_rsi14:.1f} Vol {vol.iloc[-1]/vol_sma20:.2f}x PB {pb}")
        except Exception as e:
            print(f"SKIP {sym} {e}")
            continue
        time.sleep(0.1)

    df = pd.DataFrame(out)
    df.to_csv("proxy_avwap_universe.csv", index=False)
    print(f"TOTAL PROXY AVWAP UNIVERSE: {len(df)} stocks")
    # Also overwrite nifty500 filtered list for next step
    if len(df) > 0:
        df[["symbol","instrument_key"]].to_csv("avwap_universe.csv", index=False)

if __name__ == "__
