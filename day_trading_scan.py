# day_trading_scan.py - DAY TRADING + GAP TRAP SHORT + SL SWEEP ENTRY - V2 - 9:45 AM Settled Scan - Paper Only
# Universe: (Proxy AVWAP UNION F&O) MINUS Common
# Long: Chartink 1D AGO - Hilega-Milega - SAME, kuch nahi badla
# Short: Chirag Gap Trap - Gap Up + 1st Candle High Fail + 2nd Candle VWAP ke neeche Close - SAME
# NEW: Sweep Entry - SL Sweep + Reclaim - SL ke paas se kharido, Breakout se nahi
# Run: Every day 9:45 AM IST, Telegram to all 3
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
    try:
        if interval == "day":
            from_date = (TODAY - timedelta(days=220)).strftime("%Y-%m-%d")
        elif interval == "15minute":
            from_date = (TODAY - timedelta(days=3)).strftime("%Y-%m-%d")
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

# ---------- VWAP + GAP TRAP SHORT - SAME ----------
def vwap_today(df_today):
    tp = (df_today["high"] + df_today["low"] + df_today["close"]) / 3
    return (tp * df_today["volume"]).cumsum() / df_today["volume"].cumsum()

def gap_trap_short(sym, key, prev_close, m15=None):
    try:
        if m15 is None:
            m15 = get_candles(key, "15minute")
        if m15 is None or len(m15) < 3:
            return None
        m15_today = m15[m15["ts"].dt.date == TODAY]
        if len(m15_today) < 2:
            return None
        c1 = m15_today.iloc[0]
        c2 = m15_today.iloc[1]
        gap_pct = (float(c1["open"]) - prev_close) / prev_close * 100
        if gap_pct < 0.8:
            return None
        v = vwap_today(m15_today)
        vwap_2nd = float(v.iloc[1])
        c1_high = float(c1["high"])
        c2_close = float(c2["close"])
        c2_low = float(c2["low"])
        cond1 = c2_close < c1_high
        cond2 = c2_close < vwap_2nd
        if not (cond1 and cond2):
            return None
        entry = round(c2_low, 2)
        sl = round(c1_high * 1.001, 2)
        risk = sl - entry
        if risk <= 0:
            return None
        t1 = round(entry - risk * 2, 2)
        t2 = round(entry - risk * 3, 2)
        return {"Symbol": sym, "Entry": entry, "SL": sl, "T1": t1, "T2": t2, "Risk%": round(risk/entry*100, 2), "Gap%": round(gap_pct, 2), "VWAP": round(vwap_2nd, 2)}
    except Exception:
        return None

# ---------- NEW: SL SWEEP ENTRY - V2 ----------
def sweep_calc(sym, sl, breakout_entry, m15=None, key=None):
    # Sweep Level = SL hi hai - Wahi jahan sabka SL laga hai
    # Sweep Entry = SL * 1.01 - Reclaim ke baad kharido
    # Sweep Low = SL * 0.99 - Yahan tak gir ke wapas aana chahiye
    # Sweep SL = Sweep Low * 0.995 - Agar Sweep fail hua to nikal jao
    sweep_level = round(sl, 2)
    sweep_low_est = round(sl * 0.99, 2)
    sweep_entry = round(sl * 1.01, 2)
    sweep_sl = round(sweep_low_est * 0.995, 2)
    sweep_risk = sweep_entry - sweep_sl
    if sweep_risk <= 0:
        sweep_risk = (breakout_entry - sl) * 0.4
        sweep_sl = round(sweep_entry - sweep_risk, 2)
    # Sweep T1 / T2 - Sweep Entry se - Risk kam hai isliye 2x aur 4x
    sweep_t1 = round(sweep_entry + sweep_risk * 2.0, 2)
    sweep_t2 = round(sweep_entry + sweep_risk * 4.0, 2)
    # Sweep Trigger check - Aaj ke 15-min candle se - 9:45 AM tak
    # Condition: Aaj ka Low <= SL gaya, aur Last Close > SL wapas aaya = Sweep + Reclaim
    sweep_trigger = False
    sweep_low_actual = sweep_low_est
    try:
        if m15 is None and key:
            m15 = get_candles(key, "15minute")
        if m15 is not None and len(m15) > 0:
            m15_today = m15[m15["ts"].dt.date == TODAY]
            if len(m15_today) > 0:
                today_low = float(m15_today["low"].min())
                today_close = float(m15_today["close"].iloc[-1])
                sweep_low_actual = round(today_low, 2)
                if today_low <= sl and today_close > sl:
                    sweep_trigger = True
    except:
        pass
    if sweep_trigger:
        status = "SWEEP HO GAYA - Reclaim ho gaya - Sweep Entry se lo"
    else:
        status = "Sweep ka wait karo - Price SL tak aaye to dekhna"
    return {
        "SweepEntry": sweep_entry, "SweepSL": sweep_sl,
        "SweepLow": sweep_low_est, "SweepLowActual": sweep_low_actual,
        "SweepLevel": sweep_level,
        "SweepT1": sweep_t1, "SweepT2": sweep_t2,
        "SweepTrigger": sweep_trigger, "SweepStatus": status,
        "SweepRisk": round(sweep_risk, 2),
    }

def main():
    print(f"=== DAY TRADING SCAN - {TODAY_STR} - V2 Sweep ===")
    uni, proxy_syms = build_universe()
    uni.to_csv("day_trading_universe.csv", index=False)
    out = []
    shorts = []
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
            # 15-min ek baar lo - Gap Trap aur Sweep dono ke liye
            m15 = get_candles(key, "15minute")
            # --- GAP TRAP SHORT - SAME ---
            prev_close_for_gap = float(d["close"].iloc[-2])
            s = gap_trap_short(sym, key, prev_close_for_gap, m15=m15)
            if s:
                shorts.append(s)
                print(f"SHORT PASS {sym} Gap {s['Gap%']}% Entry {s['Entry']} SL {s['SL']}")
            # --- LONG - Purana logic - SAME, kuch nahi badla ---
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
            # --- NEW: SWEEP CALC - Purane SL se hi banao ---
            sw = sweep_calc(sym, sl, entry, m15=m15, key=key)
            out.append({"Symbol": sym, "Close": entry, "PrevHigh": round(h1, 2), "Entry": entry, "SL": sl, "T1": t1, "T2": t2, "Risk%": round(risk, 2),
                        "SweepEntry": sw["SweepEntry"], "SweepSL": sw["SweepSL"], "SweepLow": sw["SweepLow"], "SweepT1": sw["SweepT1"], "SweepT2": sw["SweepT2"],
                        "SweepTrigger": sw["SweepTrigger"], "SweepStatus": sw["SweepStatus"], "SweepRisk": sw["SweepRisk"],
                        "EMA8": round(ema8, 2), "EMA20": round(ema20, 2), "RSI9": round(rsi9, 1), "MonthlyRSI14": round(m_rsi14, 1), "VolRatio": round(vol_last / vol_sma20, 2) if vol_sma20 else 0, "PB": pb, "Source": source})
            print(f"PASS {sym} Close {c:.2f} PrevHigh {h1:.2f} RSI9 {rsi9:.1f} M-RSI {m_rsi14:.1f} | Sweep Entry {sw['SweepEntry']} SL {sw['SweepSL']} Trigger {sw['SweepTrigger']}")
        except Exception as e:
            print(f"Skip {sym}: {e}")
            continue
    if out:
        df = pd.DataFrame(out).sort_values("Risk%", ascending=True)
    else:
        df = pd.DataFrame()
    df.to_csv("day_trading_today.csv", index=False)
    df_short = pd.DataFrame(shorts).sort_values("Risk%") if shorts else pd.DataFrame()
    df_short.to_csv("day_gap_trap_short.csv", index=False)
    print(f"TOTAL DAY LONG PICKS: {len(df)} | TOTAL GAP TRAP SHORT: {len(df_short)}")
    with open("day_trading_telegram.txt", "w") as f:
        f.write(f"DAY TRADING - {TODAY_STR} - 9:45 AM Settled Scan - Paper Only\nUniverse: {len(uni)} (Proxy+F&O-Common)\n\n")
        f.write(f"--- LONG - HILEGA-MILEGA - V2 - 2 Entry ---\n")
        if len(df) == 0:
            f.write(f"NO LONG TRADE\n")
        else:
            f.write(f"{len(df)} LONG PICKS:\n")
            for _, r in df.iterrows():
                f.write(f"{r['Symbol']} - Breakout Entry {r['Entry']} | SL {r['SL']} | T1 {r['T1']} | T2 {r['T2']} | RSI9 {r['RSI9']} | M-RSI {r['MonthlyRSI14']} | Vol {r['VolRatio']}x | {r['Source']}\n")
                f.write(f"  -> SWEEP ENTRY {r['SweepEntry']} | Sweep SL {r['SweepSL']} | Sweep Low {r['SweepLow']} | Sweep T1 {r['SweepT1']} | Sweep T2 {r['SweepT2']} | {r['SweepStatus']}\n")
        f.write(f"\n--- SHORT - GAP TRAP ---\n")
        if len(df_short) == 0:
            f.write(f"NO GAP TRAP SHORT TODAY\nKoi stock Gap Up karke VWAP ke neeche close nahi hua.\n")
        else:
            f.write(f"{len(df_short)} GAP TRAP SHORT PICKS - Exit 3:15 PM Same Day:\n")
            for _, r in df_short.iterrows():
                f.write(f"{r['Symbol']} - SHORT Entry (Below) {r['Entry']} | SL {r['SL']} | T1 {r['T1']} | T2 {r['T2']} | Risk {r['Risk%']}% | Gap {r['Gap%']}% | VWAP {r['VWAP']}\n")
        f.write("\nRule BREAKOUT: Buy ONLY if price crosses Breakout Entry. SL hard. Book 50% at T1.\nRule SWEEP: Buy ONLY if price dips to Sweep Low (SL ke neeche) then closes BACK ABOVE SL. Entry = Sweep Entry. SL = Sweep SL. Risk kam, Reward zyada. Reclaim ke bina mat lena.\nRule SHORT: Short ONLY below Entry. SL hard. Exit 3:15 PM same day. SL kabhi mat hatana.")
    print(df.to_string() if len(df) > 0 else "No long picks")
    print(df_short.to_string() if len(df_short) > 0 else "No short picks")

if __name__ == "__main__":
    main()
