**Done Sir - V9.7 bana diya - Sector Regime andar hai. V9.6 wala Smart SL + Sweep + Support Zone sab same hai, sirf Sector Regime upar se joda hai.**

V9.7 me Sector Regime kaise kaam karega

```
Step 1: Har Stock ka Sector Map - 160 Stocks ka
  RELIANCE, ONGC, BPCL -> NIFTY ENERGY
  INFY, TCS, HCLTECH -> NIFTY IT
  HDFCBANK, SBIN -> NIFTY BANK
  ... Sab ka

Step 2: Har Sector ka Regime alag se nikalo
  Sector Index ka EMA20 / EMA50 / ADX / RSI se
  Jaise Nifty ka nikalte hai, waise hi Sector ka

Step 3: Trade tabhi lo jab dono MATCH kare
  Nifty BULL + Sector BULL = BUY ✅
  Nifty BULL + Sector BEAR = SKIP ❌ - Yehi galat Trade rokega
  Nifty TRANSITION + Sector BULL = BUY - Chalega, Score +10
```

File 1 - `main.py` - V9.7 COMPLETE

```python
============================================================
FNO V9.7 COMPLETE - V9.6 + SECTOR REGIME
V9.6: Smart SL Anti-Hunt + Sweep + Support Zone + TRANSITION SL 1.5%/2.0%
V9.7 NEW: Sector Regime - Nifty Regime + Sector Regime dono MATCH hone par hi Trade
PAPER ONLY
============================================================
import os, json, requests, traceback, csv, gzip, warnings, logging, urllib.parse, io
warnings.filterwarnings("ignore")
logging.getLogger("yfinance").setLevel(logging.CRITICAL)
logging.getLogger("urllib3").setLevel(logging.CRITICAL)
from datetime import datetime, timedelta
import pytz
import yfinance as yf
import pandas as pd
import numpy as np

IST = pytz.timezone("Asia/Kolkata")
CAPITAL = 500000
RISK_PER_TRADE = 5000
MAX_TRADES = 2

BOT_TOKEN = os.getenv("TELEGRAM_FNO_BOT_TOKEN", "") or os.getenv("TELEGRAM_BOT_TOKEN", "")
CHAT_ID_ENV = os.getenv("TELEGRAM_FNO_CHAT_ID", "") or os.getenv("TELEGRAM_CHAT_ID", "")
UPSTOX_TOKEN = os.getenv("UPSTOX_ACCESS_TOKEN", "")
UPSTOX_ENABLED = bool(UPSTOX_TOKEN and len(UPSTOX_TOKEN.strip()) > 10)
UPSTOX_BASE = "https://api.upstox.com/v2"
UPSTOX_SUCCESS_COUNT = 0
UPSTOX_FAIL_COUNT = 0

FRIEND_IDS_ENV = os.getenv("TELEGRAM_FRIEND_IDS", "")
def get_all_ids():
    ids = []
    if CHAT_ID_ENV:
        for x in str(CHAT_ID_ENV).split(","):
            x = x.strip()
            if x and x not in ids:
                ids.append(x)
    if FRIEND_IDS_ENV:
        for x in str(FRIEND_IDS_ENV).split(","):
            x = x.strip()
            if x and x not in ids:
                ids.append(x)
    return ids
ALL_IDS = get_all_ids()

YAHOO_MAP = {
    "ZOMATO": "ETERNAL", "ETERNAL": "ETERNAL",
    "MAZAGON": "MAZDOCK", "MAZDOCK": "MAZDOCK",
    "MCDOWELL-N": "UNITEDSPIRITS", "UNITEDSPIRITS": "UNITEDSPIRITS",
    "AMARAJABAT": "AMARA", "AMARA": "AMARA",
    "CITYUNION": "CUB", "CUB": "CUB",
    "PIDILIT": "PIDILITIND", "PIDILITIND": "PIDILITIND",
    "LTIM": "LTIM", "JUPITERWAGONS": "JWL", "JWL": "JWL",
    "FINOLEX": "FINOLEXIND", "FINOLEXIND": "FINOLEXIND",
    "DALMIABHA": "DALBHARAT", "PRISMJOHN": "PRISMJOHNSON",
    "SAGAR": "SAGCEM", "SOMANY": "SOMANYCERA", "KALYAN": "KALYANKJIL",
    "BANKOFMAHA": "MAHABANK", "KARNATAKA": "KTKBANK", "JANA": "JANASFB",
    "SURYO": "SURYODAY", "ARMAN": "ARMANFIN", "FIVE-STAR": "FIVESTAR",
    "PIRAMAL": "PEL", "GEOJIT": "GEOJITFSL", "SMC": "SMCGLOBAL",
    "PURAVANKARA": "PURVA", "INDOCOUNT": "ICIL", "PAGE": "PAGEIND",
    "APL": "APLAPOLLO", "GARDENREACH": "GRSE", "LAXMI": "LXCHEM",
    "GANDHARTU": "GANDHAR", "SHAKTI": "SHAKTIPUMP",
}
UPSTOX_SYMBOL_FIX = {
    "AMARA": "AMARAJABAT", "TATAMOTORS": "TATAMOTORS", "LTIM": "LTIM",
    "ICICIPRULI": "ICICIPRULI", "UNITEDSPIRITS": "MCDOWELL-N",
    "MCDOWELL-N": "MCDOWELL-N", "PIDILITIND": "PIDILITIND",
}

_INSTRUMENT_MAP = {}
_INSTRUMENT_LOADED = False
_NSE_ISIN_MAP = {}
_NSE_ISIN_LOADED = False

def load_instrument_map():
    global _INSTRUMENT_MAP, _INSTRUMENT_LOADED
    if _INSTRUMENT_LOADED:
        return _INSTRUMENT_MAP
    _INSTRUMENT_LOADED = True
    cache_file = "instrument_cache.json"
    try:
        if os.path.exists(cache_file):
            with open(cache_file) as f:
                _INSTRUMENT_MAP = json.load(f)
            if len(_INSTRUMENT_MAP) > 1000:
                print(f"Instrument Master from Cache: {len(_INSTRUMENT_MAP)} symbols")
                return _INSTRUMENT_MAP
    except Exception:
        pass
    try:
        print("Loading Upstox Instrument Master...")
        r = requests.get("https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz", timeout=60)
        if r.status_code != 200:
            return {}
        items = json.loads(gzip.decompress(r.content))
        count = 0
        for it in items:
            try:
                sym = str(it.get("trading_symbol", "")).strip().upper()
                name = str(it.get("name", "")).strip().upper()
                key = str(it.get("instrument_key", ""))
                seg = str(it.get("segment", ""))
                if not key or seg != "NSE_EQ":
                    continue
                if sym and sym not in _INSTRUMENT_MAP:
                    _INSTRUMENT_MAP[sym] = key
                    count += 1
                if name and name not in _INSTRUMENT_MAP:
                    _INSTRUMENT_MAP[name] = key
                clean = sym.replace("-", "").replace("_", "").replace(" ", "")
                if clean and clean not in _INSTRUMENT_MAP:
                    _INSTRUMENT_MAP[clean] = key
            except Exception:
                continue
        print(f"Instrument Master loaded: {count} NSE_EQ symbols")
        try:
            with open(cache_file, "w") as f:
                json.dump(_INSTRUMENT_MAP, f)
        except Exception:
            pass
        return _INSTRUMENT_MAP
    except Exception as e:
        print(f"Instrument Master load err: {e}")
        return {}

def load_nse_isin_map():
    global _NSE_ISIN_MAP, _NSE_ISIN_LOADED
    if _NSE_ISIN_LOADED:
        return _NSE_ISIN_MAP
    _NSE_ISIN_LOADED = True
    try:
        r = requests.get("https://archives.nseindia.com/content/equities/EQUITY_L.csv", headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
        if r.status_code != 200:
            return {}
        df = pd.read_csv(io.StringIO(r.text))
        sym_col = None
        isin_col = None
        for c in df.columns:
            cl = str(c).strip().upper()
            if cl == "SYMBOL":
                sym_col = c
            if "ISIN" in cl:
                isin_col = c
        if not sym_col or not isin_col:
            return {}
        for _, row in df.iterrows():
            try:
                sym = str(row[sym_col]).strip().upper()
                isin = str(row[isin_col]).strip().upper()
                if sym and isin.startswith("INE"):
                    _NSE_ISIN_MAP[sym] = isin
            except Exception:
                continue
        print(f"NSE ISIN map loaded: {len(_NSE_ISIN_MAP)} symbols")
        return _NSE_ISIN_MAP
    except Exception as e:
        print(f"NSE ISIN load err: {e}")
        return {}

def upstox_headers():
    return {"Authorization": f"Bearer {UPSTOX_TOKEN.strip()}", "Accept": "application/json"}

def to_upstox_key(yahoo_sym):
    if yahoo_sym == "^NSEI":
        return "NSE_INDEX|Nifty 50"
    if yahoo_sym == "^NSEBANK":
        return "NSE_INDEX|Nifty Bank"
    if yahoo_sym == "^INDIAVIX":
        return "NSE_INDEX|India VIX"
    # V9.7 - Sector Indices bhi Upstox se
    if yahoo_sym in SECTOR_UPSTOX_MAP:
        return SECTOR_UPSTOX_MAP[yahoo_sym]
    base = yahoo_sym.replace(".NS", "").upper().strip()
    if base in UPSTOX_SYMBOL_FIX:
        base = UPSTOX_SYMBOL_FIX[base]
    m = load_instrument_map()
    cands = []
    if base in YAHOO_MAP:
        cands.append(YAHOO_MAP[base].upper())
    cands.append(base)
    cands.append(base.replace("-", "").replace("_", ""))
    cands.append(base.replace("-", "_"))
    cands.append(base.replace("_", "-"))
    for c in cands:
        if c in m:
            return m[c]
    nse_map = load_nse_isin_map()
    for c in cands:
        if c in nse_map:
            key = f"NSE_EQ|{nse_map[c]}"
            _INSTRUMENT_MAP[c] = key
            _INSTRUMENT_MAP[base] = key
            return key
    return f"NSE_EQ|{base}"

def upstox_candles_to_df(candles):
    if not candles:
        return None
    try:
        if len(candles[0]) > 5:
            cols = ["ts", "Open", "High", "Low", "Close", "Volume", "OI"]
        else:
            cols = ["ts", "Open", "High", "Low", "Close", "Volume"]
        df = pd.DataFrame(candles, columns=cols)
        df = df[["ts", "Open", "High", "Low", "Close", "Volume"]]
        df["ts"] = pd.to_datetime(df["ts"])
        df = df.set_index("ts").sort_index()
        for c in ["Open", "High", "Low", "Close", "Volume"]:
            df[c] = pd.to_numeric(df[c], errors="coerce")
        return df
    except Exception:
        return None

def resample_to_15m(df):
    if df is None or len(df) < 15:
        return None
    try:
        return df.copy().resample("15min").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}).dropna()
    except Exception:
        return None

def resample_to_1h(df):
    if df is None or len(df) < 2:
        return None
    try:
        return df.copy().resample("1h").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}).dropna()
    except Exception:
        return None

def get_upstox_candles(symbol, interval="day", days_back=365):
    global UPSTOX_SUCCESS_COUNT, UPSTOX_FAIL_COUNT
    if not UPSTOX_ENABLED:
        return None
    try:
        ikey = to_upstox_key(symbol)
        ikey_enc = urllib.parse.quote(ikey, safe="")
        now = datetime.now(IST)
        to_date = now.strftime("%Y-%m-%d")
        from_date = (now - timedelta(days=days_back)).strftime("%Y-%m-%d")
        if interval == "15minute":
            r = requests.get(f"{UPSTOX_BASE}/historical-candle/intraday/{ikey_enc}/1minute", headers=upstox_headers(), timeout=25)
            if r.status_code != 200:
                print(f"Upstox 1m fail {symbol} Status {r.status_code} Body {r.text[:200]}")
                return None
            UPSTOX_SUCCESS_COUNT += 1
            df1 = upstox_candles_to_df(r.json().get("data", {}).get("candles", []))
            if df1 is None:
                return None
            return resample_to_15m(df1)
        if interval == "1hour":
            r = requests.get(f"{UPSTOX_BASE}/historical-candle/intraday/{ikey_enc}/30minute", headers=upstox_headers(), timeout=20)
            if r.status_code != 200:
                print(f"Upstox 30m fail {symbol} Status {r.status_code} Body {r.text[:200]}")
                return None
            UPSTOX_SUCCESS_COUNT += 1
            df30 = upstox_candles_to_df(r.json().get("data", {}).get("candles", []))
            if df30 is None:
                return None
            return resample_to_1h(df30)
        if interval == "30minute":
            url = f"{UPSTOX_BASE}/historical-candle/intraday/{ikey_enc}/30minute"
        else:
            url = f"{UPSTOX_BASE}/historical-candle/{ikey_enc}/{interval}/{to_date}/{from_date}"
        r = requests.get(url, headers=upstox_headers(), timeout=25)
        if r.status_code != 200:
            UPSTOX_FAIL_COUNT += 1
            print(f"Upstox candle fail {symbol} Status {r.status_code} Body {r.text[:200]}")
            return None
        UPSTOX_SUCCESS_COUNT += 1
        return upstox_candles_to_df(r.json().get("data", {}).get("candles", []))
    except Exception as e:
        print(f"Upstox candle err {symbol} {e}")
        return None

def upstox_live_price(ikey):
    global UPSTOX_SUCCESS_COUNT
    if not UPSTOX_ENABLED:
        return None
    try:
        r = requests.get(f"{UPSTOX_BASE}/market-quote/ltp", headers=upstox_headers(), params={"instrument_key": ikey}, timeout=10)
        if r.status_code == 200:
            UPSTOX_SUCCESS_COUNT += 1
            q = r.json().get("data", {}).get(ikey, {})
            lp = q.get("last_price") or q.get("ltp")
            if lp:
                return float(lp)
    except Exception:
        pass
    try:
        r = requests.get(f"{UPSTOX_BASE}/market-quote/quotes", headers=upstox_headers(), params={"instrument_key": ikey}, timeout=10)
        if r.status_code == 200:
            UPSTOX_SUCCESS_COUNT += 1
            q = r.json().get("data", {}).get(ikey, {})
            lp = q.get("last_price") or q.get("ltp")
            if lp:
                return float(lp)
    except Exception:
        pass
    return None

def upstox_token_health():
    if not UPSTOX_ENABLED:
        return "OFF - No UPSTOX_ACCESS_TOKEN in Secrets", 0
    try:
        test_df = get_upstox_candles("RELIANCE.NS", "day", 10)
        if test_df is not None and len(test_df) > 0:
            last_close = float(test_df['Close'].iloc[-1])
            return f"OK - Candle Working - Last RELIANCE {last_close:.1f} - UPSTOX_ACCESS_TOKEN Working", 999
        test_price = upstox_live_price("NSE_INDEX|Nifty 50")
        if test_price and test_price > 0:
            return f"OK - Live Price {test_price:.1f} - UPSTOX_ACCESS_TOKEN Working", 999
        return "FAIL - Upstox API No Response - Check UPSTOX_ACCESS_TOKEN", 0
    except Exception as e:
        return f"FAIL - {e}", 0

PAPER_FILE = "paper_trades.csv"
PAPER_QTY_DEFAULT = 100

def btst_gtt_plan(entry, sl, tgt, direction="BUY"):
    entry = float(entry)
    sl = float(sl)
    tgt = float(tgt)
    if direction == "BUY":
        return {"entry": round(entry, 2), "sl_gtt": round(sl * 0.995, 2), "t1": round(entry + (tgt - entry) * 0.5, 2), "t2": round(tgt, 2)}
    return {"entry": round(entry, 2), "sl_gtt": round(sl * 1.005, 2), "t1": round(entry - (entry - tgt) * 0.5, 2), "t2": round(tgt, 2)}

def record_btst_paper(symbol, entry, sl, tgt, direction="BUY", qty=None):
    try:
        plan = btst_gtt_plan(entry, sl, tgt, direction)
        if qty is None:
            qty = PAPER_QTY_DEFAULT
        exists = os.path.exists(PAPER_FILE)
        if exists:
            try:
                with open(PAPER_FILE) as rf:
                    for r in csv.DictReader(rf):
                        if r.get("date") == datetime.now(IST).strftime("%Y-%m-%d") and r.get("bot") == "BOT2_BTST" and r.get("symbol") == symbol and r.get("status") == "OPEN":
                            return plan
            except Exception:
                pass
        with open(PAPER_FILE, "a", newline="") as f:
            w = csv.writer(f)
            if not exists:
                w.writerow(["date", "bot", "symbol", "entry", "sl", "t1", "t2", "qty", "status", "exit_price", "pnl", "exit_reason"])
            w.writerow([datetime.now(IST).strftime("%Y-%m-%d"), "BOT2_BTST", symbol, plan["entry"], plan["sl_gtt"], plan["t1"], plan["t2"], qty, "OPEN", "", "", ""])
        return plan
    except Exception:
        return btst_gtt_plan(entry, sl, tgt, direction)

def check_paper_trades():
    updates = []
    if not os.path.exists(PAPER_FILE):
        return updates
    try:
        with open(PAPER_FILE) as f:
            rows = list(csv.DictReader(f))
        changed = False
        for r in rows:
            if r.get("status") != "OPEN":
                continue
            symbol = r.get("symbol", "")
            try:
                entry = float(r.get("entry") or 0)
                sl = float(r.get("sl") or 0)
                t1 = float(r.get("t1") or 0)
                t2 = float(r.get("t2") or 0)
                qty = float(r.get("qty") or PAPER_QTY_DEFAULT)
                if entry <= 0:
                    continue
                cmp_price = None
                if UPSTOX_ENABLED:
                    cmp_price = upstox_live_price(to_upstox_key(symbol))
                if not cmp_price:
                    df = get_data(symbol if symbol.endswith(".NS") else symbol + ".NS", period="5d", interval="1d")
                    if df is not None and len(df) > 0:
                        cmp_price = float(df['Close'].iloc[-1])
                if not cmp_price:
                    continue
                pnl_pct = (cmp_price - entry) / entry * 100
                if cmp_price <= sl:
                    pnl = round((cmp_price - entry) * qty, 2)
                    r["status"] = "CLOSED_SL"
                    r["exit_price"] = cmp_price
                    r["pnl"] = pnl
                    r["exit_reason"] = "SL HIT"
                    updates.append(f"{symbol} PAPER EXIT - SL HIT at {cmp_price:.0f} P and L {pnl_pct:.1f} pct Rs {pnl:.0f} (PAPER)")
                    changed = True
                elif t2 > 0 and cmp_price >= t2:
                    pnl = round((cmp_price - entry) * qty, 2)
                    r["status"] = "CLOSED_T2"
                    r["exit_price"] = cmp_price
                    r["pnl"] = pnl
                    r["exit_reason"] = "T2 HIT"
                    updates.append(f"{symbol} PAPER EXIT - T2 HIT at {cmp_price:.0f} P and L {pnl_pct:.1f} pct Rs {pnl:.0f} (PAPER)")
                    changed = True
                elif t1 > 0 and cmp_price >= t1 and r.get("exit_reason") != "T1_HIT":
                    pnl_50 = round((t1 - entry) * (qty * 0.5), 2)
                    r["exit_reason"] = "T1_HIT"
                    updates.append(f"{symbol} PAPER T1 HIT at {t1:.0f} Book 50 pct Rs {pnl_50:.0f} | Trail SL to Entry {entry:.0f} (PAPER)")
                    changed = True
            except Exception:
                continue
        if changed:
            with open(PAPER_FILE, "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=["date", "bot", "symbol", "entry", "sl", "t1", "t2", "qty", "status", "exit_price", "pnl", "exit_reason"])
                w.writeheader()
                w.writerows(rows)
        return updates
    except Exception:
        return updates

def format_paper_updates(u):
    if not u:
        return ""
    return "\n--- PAPER TRADE UPDATES (VIRTUAL) ---\n" + "\n".join(u) + "\n-----------------------------------\n"

FNO_STOCKS = ["RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "ICICIBANK.NS", "SBIN.NS", "LT.NS", "ITC.NS", "TITAN.NS", "AXISBANK.NS", "KOTAKBANK.NS", "HINDUNILVR.NS", "ASIANPAINT.NS", "MARUTI.NS", "BAJFINANCE.NS", "BAJAJFINSV.NS", "TATAMOTORS.NS", "TATASTEEL.NS", "JSWSTEEL.NS", "HINDALCO.NS", "NTPC.NS", "POWERGRID.NS", "ONGC.NS", "COALINDIA.NS", "BPCL.NS", "ADANIENT.NS", "ADANIPORTS.NS", "GRASIM.NS", "ULTRACEMCO.NS", "SHRIRAMFIN.NS", "M&M.NS", "EICHERMOT.NS", "HEROMOTOCO.NS", "BAJAJ-AUTO.NS", "DRREDDY.NS", "SUNPHARMA.NS", "CIPLA.NS", "DIVISLAB.NS", "APOLLOHOSP.NS", "WIPRO.NS", "TECHM.NS", "HCLTECH.NS", "LTIM.NS", "TATACONSUM.NS", "NESTLEIND.NS", "BRITANNIA.NS", "VEDL.NS", "SAIL.NS", "NHPC.NS", "TATAPOWER.NS", "SIEMENS.NS", "HAVELLS.NS", "BEL.NS", "HAL.NS", "IRCTC.NS", "ETERNAL.NS", "PAYTM.NS", "NYKAA.NS", "DMART.NS", "TRENT.NS", "PIDILITIND.NS", "AMBUJACEM.NS", "ACC.NS", "BHARTIARTL.NS", "JIOFIN.NS", "HDFCLIFE.NS", "SBILIFE.NS", "ICICIPRULI.NS", "LICI.NS", "RECLTD.NS", "PFC.NS", "CANBK.NS", "PNB.NS", "BANKBARODA.NS", "INDUSINDBK.NS", "FEDERALBNK.NS", "IDFCFIRSTB.NS", "MUTHOOTFIN.NS", "CHOLAFIN.NS", "TATACHEM.NS", "UPL.NS", "SRF.NS", "PIIND.NS", "ALKEM.NS", "TORNTPHARM.NS", "AUROPHARMA.NS", "LUPIN.NS", "BIOCON.NS", "COLPAL.NS", "DABUR.NS", "MARICO.NS", "GODREJCP.NS", "UBL.NS", "INDIGO.NS", "UNITEDSPIRITS.NS", "TATACOMM.NS", "BOSCHLTD.NS", "ABB.NS", "CUMMINSIND.NS", "LTTS.NS", "PERSISTENT.NS", "COFORGE.NS", "MPHASIS.NS", "HINDPETRO.NS", "GAIL.NS", "PETRONET.NS", "IGL.NS", "MGL.NS", "CONCOR.NS", "NMDC.NS", "HINDCOPPER.NS", "JINDALSTEL.NS", "ASHOKLEY.NS", "TVSMOTOR.NS", "BALKRISIND.NS", "MRF.NS", "APOLLOTYRE.NS", "EXIDEIND.NS", "AMARA.NS", "VOLTAS.NS", "BLUESTARCO.NS", "CROMPTON.NS", "DIXON.NS", "KAYNES.NS", "CGPOWER.NS", "SUZLON.NS", "BHEL.NS", "IRFC.NS", "RVNL.NS", "MAZDOCK.NS", "COCHINSHIP.NS", "HUDCO.NS", "IREDA.NS", "NBCC.NS", "PNBHOUSING.NS", "MANAPPURAM.NS", "POONAWALLA.NS", "ABCAPITAL.NS", "AUBANK.NS", "YESBANK.NS", "UNIONBANK.NS", "INDIANB.NS", "BANKINDIA.NS", "MAHABANK.NS", "CENTRALBK.NS", "IOB.NS", "UCOBANK.NS", "PSB.NS", "J&KBANK.NS", "KARURVYSYA.NS", "CUB.NS", "RBLBANK.NS", "BANDHANBNK.NS"]
PB_STOCKS = ["NUVAMA.NS", "ZYDUSLIFE.NS", "TIPSMUSIC.NS", "SHRINGARMS.NS", "MARINE.NS", "DCBBANK.NS", "SAREGAMA.NS", "ADANIPORTS.NS", "PVRINOX.NS", "TITAN.NS", "COFORGE.NS", "LAURUSLABS.NS", "KOVAI.NS", "MANOMAY.NS"]
ALL_SCAN_STOCKS = list(dict.fromkeys(FNO_STOCKS + PB_STOCKS))

============================================================
V9.7 - SECTOR MAP - Har Stock ka Sector
Yahoo Sector Index Ticker + Upstox Key + Display Name
============================================================
SECTOR_UPSTOX_MAP = {
    "^NSEBANK": "NSE_INDEX|Nifty Bank",
    "^CNXIT": "NSE_INDEX|Nifty IT",
    "^CNXAUTO": "NSE_INDEX|Nifty Auto",
    "^CNXPHARMA": "NSE_INDEX|Nifty Pharma",
    "^CNXMETAL": "NSE_INDEX|Nifty Metal",
    "^CNXENERGY": "NSE_INDEX|Nifty Energy",
    "^CNXFMCG": "NSE_INDEX|Nifty FMCG",
    "^CNXFIN": "NSE_INDEX|Nifty Financial Services",
    "^CNXPSUBANK": "NSE_INDEX|Nifty PSU Bank",
    "^CNXREALTY": "NSE_INDEX|Nifty Realty",
    "^CNXINFRA": "NSE_INDEX|Nifty Infra",
    "^CNXMEDIA": "NSE_INDEX|Nifty Media",
    "^CNXCONSUM": "NSE_INDEX|Nifty Consumption",
    "^CNXHEALTH": "NSE_INDEX|Nifty Healthcare Index",
    "^CNXDEFENCE": "NSE_INDEX|Nifty India Defence",
    "^NSEI": "NSE_INDEX|Nifty 50",
}
SECTOR_DISPLAY = {
    "^NSEBANK": "BANK", "^CNXIT": "IT", "^CNXAUTO": "AUTO", "^CNXPHARMA": "PHARMA",
    "^CNXMETAL": "METAL", "^CNXENERGY": "ENERGY", "^CNXFMCG": "FMCG",
    "^CNXFIN": "FINANCIAL", "^CNXPSUBANK": "PSU BANK", "^CNXREALTY": "REALTY",
    "^CNXINFRA": "INFRA", "^CNXMEDIA": "MEDIA", "^CNXCONSUM": "CONSUMPTION",
    "^CNXHEALTH": "HEALTHCARE", "^CNXDEFENCE": "DEFENCE", "^NSEI": "NIFTY",
}
Stock -> Sector Index
SECTOR_MAP = {}
def _build_sector_map():
    m = {}
    bank = ["HDFCBANK", "ICICIBANK", "SBIN", "AXISBANK", "KOTAKBANK", "INDUSINDBK", "FEDERALBNK", "IDFCFIRSTB", "AUBANK", "YESBANK", "BANDHANBNK", "RBLBANK", "DCBBANK", "J&KBANK", "KARURVYSYA", "CUB"]
    psu_bank = ["CANBK", "PNB", "BANKBARODA", "UNIONBANK", "INDIANB", "BANKINDIA", "MAHABANK", "CENTRALBK", "IOB", "UCOBANK", "PSB"]
    fin = ["BAJFINANCE", "BAJAJFINSV", "SHRIRAMFIN", "MUTHOOTFIN", "CHOLAFIN", "RECLTD", "PFC", "MANAPPURAM", "POONAWALLA", "ABCAPITAL", "PNBHOUSING", "HDFCLIFE", "SBILIFE", "ICICIPRULI", "LICI", "JIOFIN", "NUVAMA"]
    it = ["TCS", "INFY", "WIPRO", "TECHM", "HCLTECH", "LTIM", "LTTS", "PERSISTENT", "COFORGE", "MPHASIS"]
    auto = ["MARUTI", "M&M", "EICHERMOT", "HEROMOTOCO", "BAJAJ-AUTO", "TATAMOTORS", "TVSMOTOR", "ASHOKLEY", "BALKRISIND", "MRF", "APOLLOTYRE", "EXIDEIND", "AMARA", "BOSCHLTD"]
    pharma = ["SUNPHARMA", "CIPLA", "DIVISLAB", "DRREDDY", "ALKEM", "TORNTPHARM", "AUROPHARMA", "LUPIN", "BIOCON", "ZYDUSLIFE", "LAURUSLABS"]
    metal = ["TATASTEEL", "JSWSTEEL", "HINDALCO", "VEDL", "SAIL", "NMDC", "HINDCOPPER", "JINDALSTEL"]
    energy = ["RELIANCE", "NTPC", "POWERGRID", "ONGC", "COALINDIA", "BPCL", "HINDPETRO", "GAIL", "PETRONET", "IGL", "MGL", "NHPC", "TATAPOWER", "IREDA"]
    fmcg = ["ITC", "HINDUNILVR", "ASIANPAINT", "NESTLEIND", "BRITANNIA", "TATACONSUM", "COLPAL", "DABUR", "MARICO", "GODREJCP", "UBL", "UNITEDSPIRITS", "PAGE"]
    infra = ["LT", "SIEMENS", "HAVELLS", "BEL", "HAL", "IRCTC", "ADANIPORTS", "GRASIM", "ULTRACEMCO", "AMBUJACEM", "ACC", "CONCOR", "IRFC", "RVNL", "MAZDOCK", "COCHINSHIP", "HUDCO", "NBCC", "BHEL", "SUZLON", "CGPOWER", "CUMMINSIND", "ABB", "DIXON", "KAYNES", "VOLTAS", "BLUESTARCO", "CROMPTON"]
    realty = ["DLF", "PURVA"]
    defence = ["BEL", "HAL", "MAZDOCK", "COCHINSHIP"]
    consumption = ["TITAN", "DMART", "TRENT", "ETERNAL", "PAYTM", "NYKAA", "INDIGO", "PVRINOX", "TATACOMM", "BHARTIARTL"]
    chem = ["TATACHEM", "UPL", "SRF", "PIIND", "PIDILITIND"]
    groups = [(bank, "^NSEBANK"), (psu_bank, "^CNXPSUBANK"), (fin, "^CNXFIN"), (it, "^CNXIT"), (auto, "^CNXAUTO"), (pharma, "^CNXPHARMA"), (metal, "^CNXMETAL"), (energy, "^CNXENERGY"), (fmcg, "^CNXFMCG"), (infra, "^CNXINFRA"), (realty, "^CNXREALTY"), (defence, "^CNXDEFENCE"), (consumption, "^CNXCONSUM"), (chem, "^CNXENERGY")]
    for lst, sec in groups:
        for s in lst:
            m[s + ".NS"] = sec
    # PB Stocks - Default Nifty
    for s in ["TIPSMUSIC", "SHRINGARMS", "MARINE", "SAREGAMA", "KOVAI", "MANOMAY"]:
        m[s + ".NS"] = "^NSEI"
    return m
SECTOR_MAP = _build_sector_map()

def get_regime_params(regime, run_type):
    if regime == "STRONG BULL":
        return {"sector_buy_min": 60, "sector_sell_max": 999, "avwp_tol": 0.015, "max_sl": 1.2 if run_type == "BTST" else 0.9, "smart_sl_pct": 0.012 if run_type == "BTST" else 0.009, "rsi_buy": (50, 70), "rsi_sell": (999, 999), "allow_buy": True, "allow_sell": False, "btst_need_full": False}
    if regime == "STRONG BEAR":
        return {"sector_buy_min": 999, "sector_sell_max": 50, "avwp_tol": 0.015, "max_sl": 1.2 if run_type == "BTST" else 0.9, "smart_sl_pct": 0.012 if run_type == "BTST" else 0.009, "rsi_buy": (999, 999), "rsi_sell": (30, 50), "allow_buy": False, "allow_sell": True, "btst_need_full": False}
    if regime == "SIDEWAYS":
        return {"sector_buy_min": 55, "sector_sell_max": 45, "avwp_tol": 0.004, "max_sl": 0.8 if run_type == "BTST" else 0.6, "smart_sl_pct": 0.008 if run_type == "BTST" else 0.006, "rsi_buy": (0, 40), "rsi_sell": (60, 100), "allow_buy": True, "allow_sell": True, "btst_need_full": True}
    return {"sector_buy_min": 58, "sector_sell_max": 48, "avwp_tol": 0.008, "max_sl": 1.8 if run_type == "BTST" else 1.5, "smart_sl_pct": 0.012 if run_type == "BTST" else 0.010, "rsi_buy": (45, 65), "rsi_sell": (35, 55), "allow_buy": True, "allow_sell": True, "btst_need_full": False}

def send_tg(msg):
    if not BOT_TOKEN:
        print("No BOT_TOKEN")
        return
    for cid in ALL_IDS:
        try:
            r = requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", json={"chat_id": cid, "text": msg, "parse_mode": "HTML"}, timeout=20)
            print(f"Telegram to {cid} {r.status_code}")
            if r.status_code != 200:
                print(f"Telegram error {cid}: {r.text[:500]}")
                r2 = requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", json={"chat_id": cid, "text": msg}, timeout=20)
                print(f"Telegram retry plain to {cid} {r2.status_code}")
        except Exception as e:
            print(f"TG fail {cid} {e}")

def get_data(sym, period="3mo", interval="1d"):
    if UPSTOX_ENABLED and not sym.startswith("^"):
        try:
            mp = {"1d": ("day", 365), "1wk": ("week", 730), "1mo": ("month", 1825), "1h": ("1hour", 30), "15m": ("15minute", 5), "30m": ("30minute", 5)}
            ui, db = mp.get(interval, ("day", 365))
            df_up = get_upstox_candles(sym, ui, db)
            if df_up is not None and len(df_up) >= 20:
                try:
                    live = upstox_live_price(to_upstox_key(sym))
                    if live and live > 0:
                        old = float(df_up['Close'].iloc[-1])
                        if abs(live - old) / old * 100 < 5:
                            df_up.loc[df_up.index[-1], 'Close'] = live
                except Exception:
                    pass
                return df_up
        except Exception as e:
            print(f"Upstox get_data fail {sym} {e}")
    try:
        ticker = sym if sym.startswith("^") else YAHOO_MAP.get(sym.replace(".NS", ""), sym.replace(".NS", "")) + ".NS"
        df = yf.download(ticker, period=period, interval=interval, progress=False, auto_adjust=True, threads=False, timeout=25)
        if df is None or df.empty:
            return None
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = [c[0] for c in df.columns]
        return df
    except Exception:
        return None

def get_data_tf(sym, interval="1wk"):
    if interval == "1wk":
        return get_data(sym, period="2y", interval="1wk")
    if interval == "1mo":
        return get_data(sym, period="5y", interval="1mo")
    if interval == "1h":
        return get_data(sym, period="1mo", interval="1h")
    if interval == "15m":
        return get_data(sym, period="5d", interval="15m")
    if interval == "1d":
        return get_data(sym, period="2y", interval="1d")
    return get_data(sym, period="3mo", interval=interval)

def ema(s, n):
    return s.ewm(span=n, adjust=False).mean()
def rsi_calc(s, n=14):
    d = s.diff()
    g = d.clip(lower=0)
    l = -d.clip(upper=0)
    ag = g.ewm(alpha=1 / n, adjust=False).mean()
    al = l.ewm(alpha=1 / n, adjust=False).mean()
    return 100 - (100 / (1 + (ag / (al + 1e-9))))
def atr_calc(df, n=14):
    h = df['High']
    l = df['Low']
    c = df['Close']
    pc = c.shift(1)
    tr = pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()
def adx_calc(df, n=14):
    h = df['High']
    l = df['Low']
    c = df['Close']
    up = h.diff()
    dn = -l.diff()
    pm = np.where((up > dn) & (up > 0), up, 0)
    mm = np.where((dn > up) & (dn > 0), dn, 0)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / n, adjust=False).mean()
    pdm = pd.Series(pm, index=df.index).ewm(alpha=1 / n, adjust=False).mean()
    mdm = pd.Series(mm, index=df.index).ewm(alpha=1 / n, adjust=False).mean()
    pdi = 100 * pdm / (atr + 1e-9)
    mdi = 100 * mdm / (atr + 1e-9)
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi + 1e-9)
    return dx.ewm(alpha=1 / n, adjust=False).mean(), pdi, mdi
def safe_float(x, default=0.0):
    try:
        if x is None or (isinstance(x, float) and np.isnan(x)):
            return default
        return float(x)
    except Exception:
        return default

============================================================
V9.7 - SECTOR REGIME - Cache ke saath, taaki har Stock pe dobara na nikale
============================================================
_SECTOR_REGIME_CACHE = {}
def get_sector_regime(sec_ticker):
    if sec_ticker in _SECTOR_REGIME_CACHE:
        return _SECTOR_REGIME_CACHE[sec_ticker]
    default = {"regime": "UNKNOWN", "rsi": 0, "adx": 0, "price": 0, "ema20": 0, "ema50": 0}
    if not sec_ticker:
        _SECTOR_REGIME_CACHE[sec_ticker] = default
        return default
    try:
        df = get_data(sec_ticker, period="3mo", interval="1d")
        if df is None or len(df) < 30:
            _SECTOR_REGIME_CACHE[sec_ticker] = default
            return default
        close = df['Close']
        e20 = float(ema(close, 20).iloc[-1])
        e50 = float(ema(close, 50).iloc[-1])
        adx, _, _ = adx_calc(df)
        adx_v = float(adx.iloc[-1])
        rsi_v = float(rsi_calc(close).iloc[-1])
        last = float(close.iloc[-1])
        if UPSTOX_ENABLED and sec_ticker in SECTOR_UPSTOX_MAP:
            lp = upstox_live_price(SECTOR_UPSTOX_MAP[sec_ticker])
            if lp and lp > 0:
                last = lp
        if last > e20 and last > e50 and adx_v > 25:
            regime = "STRONG BULL"
        elif last < e20 and last < e50 and adx_v > 25:
            regime = "STRONG BEAR"
        elif adx_v < 22:
            regime = "SIDEWAYS"
        elif last > e20 and last > e50:
            regime = "BULL"
        elif last < e20 and last < e50:
            regime = "BEAR"
        else:
            regime = "TRANSITION"
        out = {"regime": regime, "rsi": round(rsi_v, 1), "adx": round(adx_v, 1), "price": round(last, 1), "ema20": round(e20, 1), "ema50": round(e50, 1)}
        _SECTOR_REGIME_CACHE[sec_ticker] = out
        print(f"V9.7 SECTOR {SECTOR_DISPLAY.get(sec_ticker, sec_ticker)} Regime {regime} RSI {rsi_v:.1f} ADX {adx_v:.1f} Price {last:.1f} vs EMA20 {e20:.1f}")
        return out
    except Exception as e:
        print(f"Sector regime err {sec_ticker} {e}")
        _SECTOR_REGIME_CACHE[sec_ticker] = default
        return default

def get_sector_rsi(sec):
    info = get_sector_regime(sec)
    return info.get("rsi", 0)

def chartink_filter(sym, df_daily):
    try:
        if df_daily is None or len(df_daily) < 60:
            return False, {"reason": "Data kam"}
        close = df_daily['Close']
        last = safe_float(close.iloc[-1])
        open_p = safe_float(df_daily['Open'].iloc[-1])
        vol = safe_float(df_daily['Volume'].iloc[-1])
        if not (last > open_p):
            return False, {"reason": "Red Day"}
        if not (vol > 100000):
            return False, {"reason": "Vol kam"}
        sma50 = safe_float(close.rolling(50).mean().iloc[-1], 0)
        if not (last > sma50):
            return False, {"reason": "Below SMA50"}
        atr1 = safe_float(atr_calc(df_daily, n=1).iloc[-1], 0)
        hl2 = (safe_float(df_daily['High'].iloc[-1]) + safe_float(df_daily['Low'].iloc[-1])) / 2
        st_lower = hl2 - 2 * atr1
        if not (last > st_lower):
            return False, {"reason": "Supertrend DOWN"}
        mo = get_data(sym, period="5y", interval="1mo")
        if mo is None or len(mo) < 15:
            return False, {"reason": "Monthly data nahi"}
        m_rsi = safe_float(rsi_calc(mo['Close']).iloc[-1], 0)
        if not (m_rsi > 60):
            return False, {"reason": f"Monthly RSI {m_rsi:.1f} below 60"}
        d_rsi = safe_float(rsi_calc(close).iloc[-1], 50)
        p_rsi = safe_float(rsi_calc(close.iloc[:-1]).iloc[-1], 50) if len(close) > 20 else d_rsi
        if not (d_rsi >= p_rsi):
            return False, {"reason": "Daily RSI gir raha"}
        return True, {"sma50": round(sma50, 2), "monthly_rsi": round(m_rsi, 1), "daily_rsi": round(d_rsi, 1), "st_lower": round(st_lower, 2)}
    except Exception as e:
        print(f"Chartink Filter err {sym} {e}")
        return False, {"reason": str(e)}

def ichimoku_daily_check(sym, df_daily):
    try:
        if df_daily is None or len(df_daily) < 60:
            return True, True, False, 0, 0
        high = df_daily['High']
        low = df_daily['Low']
        close = df_daily['Close']
        last = float(close.iloc[-1])
        tenkan = (high.rolling(9).max() + low.rolling(9).min()) / 2
        kijun = (high.rolling(26).max() + low.rolling(26).min()) / 2
        senkou_a = ((tenkan + kijun) / 2).shift(26)
        senkou_b = ((high.rolling(52).max() + low.rolling(52).min()) / 2).shift(26)
        a = float(senkou_a.iloc[-1])
        b = float(senkou_b.iloc[-1])
        if pd.isna(a) or pd.isna(b):
            return True, True, False, 0, 0
        cloud_top = max(a, b)
        cloud_bottom = min(a, b)
        if last > cloud_top:
            return True, False, False, round(cloud_top, 2), round(cloud_bottom, 2)
        if last < cloud_bottom:
            return False, True, False, round(cloud_top, 2), round(cloud_bottom, 2)
        return True, True, True, round(cloud_top, 2), round(cloud_bottom, 2)
    except Exception as e:
        print(f"Ichimoku err {sym} {e}")
        return True, True, False, 0, 0

def get_support_zone(df, entry):
    try:
        if df is None or len(df) < 10:
            return round(entry * 0.99, 2), round(entry * 1.0, 2), round(entry * 0.995, 2)
        lows = df['Low'].iloc[-10:]
        sup_low = float(lows.min())
        sup_high = float(df['Low'].iloc[-1])
        z_low = round(sup_low * 0.996, 2)
        z_high = round(max(sup_high, sup_low * 1.008), 2)
        mid = round((z_low + z_high) / 2, 2)
        return z_low, z_high, mid
    except Exception:
        return round(entry * 0.99, 2), round(entry, 2), round(entry * 0.995, 2)

def detect_sweep_entry(df, direction="BUY"):
    try:
        if df is None or len(df) < 5:
            return False, 0, ""
        last_close = float(df['Close'].iloc[-1])
        last_low = float(df['Low'].iloc[-1])
        last_high = float(df['High'].iloc[-1])
        prev_low = float(df['Low'].iloc[-2])
        prev_high = float(df['High'].iloc[-2])
        prev2_low = float(df['Low'].iloc[-3])
        prev2_high = float(df['High'].iloc[-3])
        if direction == "BUY":
            swept = last_low < min(prev_low, prev2_low) * 0.999
            reclaimed = last_close > min(prev_low, prev2_low)
            if swept and reclaimed:
                return True, round(last_low, 2), f"Sweep Low {last_low:.0f} -> Reclaim {last_close:.0f} - Big Players ka SL kha ke wapas"
            prev_low_val = float(df['Low'].iloc[-2])
            if prev_low_val < prev2_low * 0.999 and last_close > prev2_low:
                return True, round(prev_low_val, 2), f"Kal Sweep Low {prev_low_val:.0f} -> Aaj Reclaim {last_close:.0f}"
            return False, 0, ""
        else:
            swept = last_high > max(prev_high, prev2_high) * 1.001
            reclaimed = last_close < max(prev_high, prev2_high)
            if swept and reclaimed:
                return True, round(last_high, 2), f"Sweep High {last_high:.0f} -> Reclaim Neeche {last_close:.0f}"
            return False, 0, ""
    except Exception:
        return False, 0, ""

def anti_hunt_offset(entry):
    try:
        h = abs(hash(str(round(entry, 2)))) % 25
        return 0.13 + (h / 100.0)
    except Exception:
        return 0.23

def make_smart_sl_v96(entry, sup_zone_low, sup_zone_high, res, atr, direction, run_type, avwp, swing_low, max_sl_pct, sweep_low=0, sweep_high=0):
    try:
        offset_pct = anti_hunt_offset(entry) / 100.0
        buffer_pct = 0.0035
        if direction == "BUY":
            cands = []
            if sweep_low and sweep_low > 0:
                cands.append(sweep_low * (1 - buffer_pct - offset_pct * 0.5))
            if sup_zone_low and sup_zone_low > 0:
                cands.append(sup_zone_low * (1 - buffer_pct - offset_pct))
            if swing_low and swing_low > 0:
                cands.append(swing_low * (1 - buffer_pct - offset_pct))
            if avwp and avwp > 0:
                cands.append(avwp * (1 - buffer_pct - offset_pct))
            if atr and atr > 0:
                cands.append(entry - atr * 1.2)
            cap_sl = entry * (1 - max_sl_pct / 100.0)
            if not cands:
                cands.append(entry * (1 - 0.01))
            raw_sl = min(cands)
            sl = max(raw_sl, cap_sl)
            sl = round(sl, 2)
            if sl % 1 == 0:
                sl -= 0.37
            elif abs(sl - round(sl)) < 0.05:
                sl -= 0.23
            risk = entry - sl
            if risk <= 0:
                risk = round(entry * 0.008, 2)
                sl = round(entry - risk, 2)
            entry_low = round(min(entry, sup_zone_high * 1.002), 2) if sup_zone_high else round(entry * 0.995, 2)
            entry_high = round(entry, 2)
            if sweep_low and sweep_low > 0:
                entry_low = round(sweep_low * 1.002, 2)
                entry_high = round(max(entry, sweep_low * 1.01), 2)
            return {"entry_low": entry_low, "entry_high": entry_high, "sl": sl, "t1": round(entry + risk * 1.5, 2), "t2": round(entry + risk * 2.5, 2), "risk": round(risk, 2), "sl_pct": round(risk / entry * 100, 2), "sl_reason": "Anti-Hunt: Sweep/Support/AVWP - Buffer + Offset + Cap"}
        else:
            cands = []
            if sweep_high and sweep_high > 0:
                cands.append(sweep_high * (1 + buffer_pct + offset_pct * 0.5))
            if res and res > 0:
                cands.append(res * (1 + buffer_pct + offset_pct))
            if atr and atr > 0:
                cands.append(entry + atr * 1.2)
            cap_sl = entry * (1 + max_sl_pct / 100.0)
            if not cands:
                cands.append(entry * (1 + 0.01))
            raw_sl = max(cands)
            sl = min(raw_sl, cap_sl)
            sl = round(sl, 2)
            if sl % 1 == 0:
                sl += 0.37
            elif abs(sl - round(sl)) < 0.05:
                sl += 0.23
            risk = sl - entry
            if risk <= 0:
                risk = round(entry * 0.008, 2)
                sl = round(entry + risk, 2)
            entry_low = round(entry * 0.995, 2)
            entry_high = round(entry, 2)
            if sweep_high and sweep_high > 0:
                entry_low = round(min(entry, sweep_high * 0.99), 2)
                entry_high = round(sweep_high * 0.998, 2)
            return {"entry_low": entry_low, "entry_high": entry_high, "sl": sl, "t1": round(entry - risk * 1.5, 2), "t2": round(entry - risk * 2.5, 2), "risk": round(risk, 2), "sl_pct": round(risk / entry * 100, 2), "sl_reason": "Anti-Hunt SELL: Sweep/Resistance + Buffer + Cap"}
    except Exception as e:
        print(f"V9.7 SL err {e}")
        sl = round(entry * 0.99, 2) if direction == "BUY" else round(entry * 1.01, 2)
        risk = abs(entry - sl)
        return {"entry_low": round(entry * 0.995, 2), "entry_high": round(entry, 2), "sl": sl, "t1": round(entry + risk * 1.5, 2) if direction == "BUY" else round(entry - risk * 1.5, 2), "t2": round(entry + risk * 2.5, 2) if direction == "BUY" else round(entry - risk * 2.5, 2), "risk": round(risk, 2), "sl_pct": 1.0, "sl_reason": "Fallback"}

def is_pb_ck_pullback(df, sym="", direction="BUY"):
    try:
        if df is None or len(df) < 220:
            return False
        close = df['Close']
        e20 = safe_float(ema(close, 20).iloc[-1])
        e50 = safe_float(ema(close, 50).iloc[-1])
        e200 = safe_float(ema(close, 200).iloc[-1])
        c = safe_float(close.iloc[-1])
        l = safe_float(df['Low'].iloc[-1])
        o = safe_float(df['Open'].iloc[-1])
        rsi_d = safe_float(rsi_calc(close).iloc[-1])
        vol_ema20 = safe_float(df['Volume'].ewm(span=20, adjust=False).mean().iloc[-1])
        if not (c > 100 and vol_ema20 > 300000):
            return False
        if direction == "BUY":
            return bool(e20 > e50 and c > e200 and l <= e20 * 1.03 and c >= e20 * 0.97 and c <= e20 * 1.02 and c > o and 42 <= rsi_d <= 63)
        else:
            h = safe_float(df['High'].iloc[-1])
            return bool(e20 < e50 and c < e200 and h >= e20 * 0.97 and c <= e20 * 1.03 and c >= e20 * 0.98 and c < o and 37 <= rsi_d <= 58)
    except Exception:
        return False

def _get_swing_lows(df, left=5, right=5):
    lows = []
    try:
        for i in range(left, len(df) - right):
            w = df['Low'].iloc[i - left:i + right + 1]
            if df['Low'].iloc[i] == w.min():
                lows.append((df.index[i], safe_float(df['Low'].iloc[i])))
    except Exception:
        pass
    return lows

def _anchored_vwap(df, anchor_idx):
    try:
        sub = df.iloc[anchor_idx:].copy()
        tp = (sub['High'] + sub['Low'] + sub['Close']) / 3
        pv = (tp * sub['Volume']).cumsum()
        vv = sub['Volume'].cumsum().replace(0, np.nan)
        return safe_float((pv / vv).iloc[-1])
    except Exception:
        return 0

def bala_day_15m_check(sym):
    try:
        df_15 = get_data_tf(sym, interval="15m")
        if df_15 is None or len(df_15) < 60:
            return None
        swings = _get_swing_lows(df_15, 5, 5)
        if len(swings) < 2:
            return None
        idx = df_15.index.get_loc(swings[-1][0])
        avwp = _anchored_vwap(df_15, idx)
        if avwp <= 0:
            return None
        price = safe_float(df_15['Close'].iloc[-1])
        swing_low = swings[-1][1]
        if abs(price - avwp) / avwp <= 0.004 and price >= avwp:
            sl = round(swing_low * 0.996, 2)
            if sl % 1 == 0:
                sl -= 0.37
            risk = price - sl
            if risk <= 0:
                return None
            return {"type": "DAY", "avwp": round(avwp, 2), "price": round(price, 2), "sl_avwp": sl, "swing_low": swing_low, "t1": round(price + risk * 1.5, 2), "t2": round(price + risk * 2.5, 2)}
        return None
    except Exception:
        return None

def bala_btst_1h_check(sym, regime="STRONG BULL"):
    try:
        df_1h = get_data_tf(sym, interval="1h")
        if df_1h is None or len(df_1h) < 60:
            return {"btst_valid": True, "reason": "No 1H data - allow", "avwp": 0}
        swings = _get_swing_lows(df_1h, 5, 5)
        if len(swings) < 2:
            return {"btst_valid": True, "reason": "No swing - allow", "avwp": 0}
        idx = df_1h.index.get_loc(swings[-1][0])
        avwp = _anchored_vwap(df_1h, idx)
        if avwp <= 0:
            return {"btst_valid": True, "reason": "No AVWP", "avwp": 0}
        price = safe_float(df_1h['Close'].iloc[-1])
        swing_low = swings[-1][1]
        sl = round(swing_low * 0.996, 2)
        if sl % 1 == 0:
            sl -= 0.37
        tol = get_regime_params(regime, "BTST")["avwp_tol"]
        if regime == "STRONG BEAR":
            if price < avwp and abs(price - avwp) / avwp <= max(tol, 0.015):
                return {"btst_valid": True, "avwp": round(avwp, 2), "close": round(price, 2), "sl_avwp": sl, "swing_low": swing_low}
            if price <= avwp * 1.005:
                return {"btst_valid": True, "avwp": round(avwp, 2), "close": round(price, 2), "sl_avwp": sl, "swing_low": swing_low}
            return {"btst_valid": False, "avwp": round(avwp, 2), "close": round(price, 2), "sl_avwp": sl, "reason": "Bear BTST: Close above 1H AVWP - SKIP"}
        else:
            if price > avwp and abs(price - avwp) / avwp <= max(tol, 0.015):
                return {"btst_valid": True, "avwp": round(avwp, 2), "close": round(price, 2), "sl_avwp": sl, "swing_low": swing_low}
            if regime in ["STRONG BULL", "TRANSITION", "VOLATILE"] and price > avwp:
                return {"btst_valid": True, "avwp": round(avwp, 2), "close": round(price, 2), "sl_avwp": sl, "swing_low": swing_low}
            if regime == "SIDEWAYS" and price > avwp and abs(price - avwp) / avwp <= tol:
                return {"btst_valid": True, "avwp": round(avwp, 2), "close": round(price, 2), "sl_avwp": sl, "swing_low": swing_low}
            return {"btst_valid": False, "avwp": round(avwp, 2), "close": round(price, 2), "sl_avwp": sl, "reason": "Close below 1H AVWP - SKIP BTST"}
    except Exception as e:
        return {"btst_valid": True, "reason": str(e), "avwp": 0}

def bala_full_check(sym, df_daily, regime="STRONG BULL"):
    try:
        if df_daily is None or len(df_daily) < 220:
            return None
        df = df_daily.copy()
        close = df['Close']
        e20 = safe_float(ema(close, 20).iloc[-1])
        e50 = safe_float(ema(close, 50).iloc[-1])
        e200 = safe_float(ema(close, 200).iloc[-1])
        e400 = safe_float(ema(close, 400).iloc[-1])
        c = safe_float(close.iloc[-1])
        l = safe_float(df['Low'].iloc[-1])
        o = safe_float(df['Open'].iloc[-1])
        rsi_d = safe_float(rsi_calc(close).iloc[-1])
        vol_ema20 = safe_float(df['Volume'].ewm(span=20, adjust=False).mean().iloc[-1])
        if not (e20 > e50 and c > e200 and l <= e20 * 1.03 and c >= e20 * 0.97 and c <= e20 * 1.04 and c > o and c > 100 and 42 <= rsi_d <= 63 and vol_ema20 > 300000):
            return None
        mo = get_data_tf(sym, interval="1mo")
        if mo is None or len(mo) < 15:
            return None
        if not (safe_float(rsi_calc(mo['Close']).iloc[-1]) > 60):
            return None
        wk = get_data_tf(sym, interval="1wk")
        if wk is None or len(wk) < 50:
            return None
        w200 = safe_float(ema(wk['Close'], 200).iloc[-1])
        w400 = safe_float(ema(wk['Close'], 400).iloc[-1])
        if np.isnan(w400) or w400 == 0:
            w400 = safe_float(ema(wk['Close'], 100).iloc[-1])
        if not (e200 >= e400 and w200 >= w400):
            return None
        bt = bala_btst_1h_check(sym, regime)
        if not bt.get("btst_valid"):
            return None
        df_1h = get_data_tf(sym, interval="1h")
        if df_1h is None:
            return None
        price_1h = safe_float(df_1h['Close'].iloc[-1])
        avwp = bt.get("avwp", 0)
        if avwp > 0 and abs(price_1h - avwp) / avwp > max(get_regime_params(regime, "BTST")["avwp_tol"], 0.015) and regime == "SIDEWAYS":
            return None
        return {"avwp": avwp, "sl_avwp": bt.get("sl_avwp", 0), "rsi_d": round(rsi_d, 1), "rsi_m": round(safe_float(rsi_calc(mo['Close']).iloc[-1]), 1)}
    except Exception:
        return None

def detect_regime_and_choppy():
    nifty = get_data("^NSEI", period="3mo", interval="1d")
    bank = get_data("^NSEBANK", period="3mo", interval="1d")
    vix = get_data("^INDIAVIX", period="1mo", interval="1d")
    if nifty is None:
        return "TRANSITION", 0, 0, 0, "Nifty data fail", False, "Yahoo"
    close = nifty['Close']
    ema20 = ema(close, 20)
    ema50 = ema(close, 50)
    adx, _, _ = adx_calc(nifty)
    last = float(close.iloc[-1])
    e20 = float(ema20.iloc[-1])
    e50 = float(ema50.iloc[-1])
    adx_v = float(adx.iloc[-1])
    vix_v = float(vix['Close'].iloc[-1]) if vix is not None else 14
    vix_prev = float(vix['Close'].iloc[-2]) if vix is not None and len(vix) > 1 else vix_v
    vix_jump = (vix_v - vix_prev) / vix_prev * 100 if vix_prev else 0
    data_source = "Yahoo (Delayed)"
    if UPSTOX_ENABLED:
        ln = upstox_live_price("NSE_INDEX|Nifty 50")
        lv = upstox_live_price("NSE_INDEX|India VIX")
        if ln:
            last = ln
            data_source = "Upstox Live"
        if lv:
            vix_v = lv
            data_source = "Upstox Live"
    rng = (float(nifty['High'].iloc[-5:].max()) - float(nifty['Low'].iloc[-5:].min())) / last * 100
    choppy_score = 0
    reasons = []
    if adx_v < 18:
        choppy_score += 1
        reasons.append(f"ADX {adx_v:.1f} Weak")
    if vix_v > 17 or vix_jump > 10:
        choppy_score += 1
        reasons.append(f"VIX {vix_v:.1f} High")
    if rng < 1.2:
        choppy_score += 1
        reasons.append(f"Range5D {rng:.2f}% Small")
    if bank is not None:
        bclose = bank['Close']
        bema20 = ema(bclose, 20)
        if (last > e20) != (float(bclose.iloc[-1]) > float(bema20.iloc[-1])):
            choppy_score += 1
            reasons.append("Nifty vs Bank Disagree")
    if abs(last - e20) / last * 100 < 0.3 and adx_v < 20:
        choppy_score += 1
        reasons.append("Near EMA20 + Weak ADX")
    is_choppy = choppy_score >= 3
    if is_choppy:
        regime = "CHOPPY - NO TRADE"
    elif last > e20 and last > e50 and adx_v > 25:
        regime = "STRONG BULL"
    elif last < e20 and last < e50 and adx_v > 25:
        regime = "STRONG BEAR"
    elif adx_v < 22:
        regime = "SIDEWAYS"
    elif vix_v > 17:
        regime = "VOLATILE"
    else:
        regime = "TRANSITION"
    info = f"Nifty {last:.1f} | EMA20 {e20:.1f} EMA50 {e50:.1f} | ADX {adx_v:.1f} | VIX {vix_v:.1f} | Range5D {rng:.2f}% | Choppy {choppy_score}/5 | Data: {data_source}"
    return regime, adx_v, vix_v, last, info, is_choppy, data_source

def scan_stocks(regime, run_type, b_tier=False):
    results = []
    params = get_regime_params(regime, run_type)
    if b_tier:
        params = dict(params)
        if params["sector_buy_min"] < 900:
            params["sector_buy_min"] -= 5
        if params["sector_sell_max"] < 900:
            params["sector_sell_max"] += 5
        params["max_sl"] = 2.0
        params["smart_sl_pct"] = 0.015
        print(f"V9.7 B-TIER Scan {regime} {run_type}: SectorBuyMin {params['sector_buy_min']} MaxSL {params['max_sl']}% Qty 50 pct")
    else:
        print(f"V9.7 A-TIER Scan {regime} {run_type}: SectorBuyMin {params['sector_buy_min']} MaxSL {params['max_sl']}%")
    for sym in ALL_SCAN_STOCKS:
        try:
            df = get_data(sym, period="3mo", interval="1d")
            if df is None or len(df) < 60:
                continue
            close = df['Close']
            high = df['High']
            low = df['Low']
            last = float(close.iloc[-1])
            prev = float(close.iloc[-2])
            e20 = float(ema(close, 20).iloc[-1])
            e50 = float(ema(close, 50).iloc[-1])
            rsi = float(rsi_calc(close).iloc[-1])
            atr = float(atr_calc(df).iloc[-1])
            adx, _, _ = adx_calc(df)
            adx_v = float(adx.iloc[-1])
            prev_high = float(high.iloc[-2])
            prev_low = float(low.iloc[-2])
            sup = prev_low
            res = prev_high
            live_price = None
            if UPSTOX_ENABLED:
                live_price = upstox_live_price(to_upstox_key(sym))
                if live_price:
                    last = live_price
            rng_pct = (res - sup) / last * 100 if last else 0
            day_move = abs(last - prev) / prev * 100
            if run_type == "MORNING" and day_move > 2.5:
                continue
            if run_type == "MORNING" and rsi > 72 and regime != "STRONG BEAR":
                continue
            ichi_buy, ichi_sell, in_cloud, cloud_top, cloud_bottom = ichimoku_daily_check(sym, df)
            sup_z_low, sup_z_high, sup_z_mid = get_support_zone(df, last)
            res_z_low = round(res * 0.995, 2)
            res_z_high = round(res * 1.005, 2)
            # V9.7 - SECTOR REGIME - Abhi se nikal lo, baad me Direction se Match karenge
            sec_ticker = SECTOR_MAP.get(sym, "^NSEI")
            sec_info = get_sector_regime(sec_ticker)
            sector_regime = sec_info.get("regime", "UNKNOWN")
            sector_rsi = sec_info.get("rsi", 0)
            sector_name = SECTOR_DISPLAY.get(sec_ticker, sec_ticker)
            if b_tier:
                mo_bt = get_data(sym, period="5y", interval="1mo")
                m_rsi_bt = safe_float(rsi_calc(mo_bt['Close']).iloc[-1], 0) if mo_bt is not None and len(mo_bt) > 15 else 0
                sma50_bt = safe_float(close.rolling(50).mean().iloc[-1], 0)
                atr1_bt = safe_float(atr_calc(df, n=1).iloc[-1], 0)
                hl2_bt = (float(high.iloc[-1]) + float(low.iloc[-1])) / 2
                if not (last > hl2_bt - 2 * atr1_bt and last > sma50_bt and m_rsi_bt > 55):
                    continue
                chartink_info = {"monthly_rsi": round(m_rsi_bt, 1), "sma50": round(sma50_bt, 2)}
            else:
                ck_pass, chartink_info = chartink_filter(sym, df)
                if not ck_pass:
                    continue
            sector_ok = True
            # V9.7 - Sector vs Stock Direction ka purana Check - Ab Sector Regime se hoga
            if sector_rsi > 75:
                pass
            is_pb_buy = False
            is_pb_sell = False
            try:
                df_long = get_data(sym, period="2y", interval="1d")
                if df_long is not None:
                    is_pb_buy = is_pb_ck_pullback(df_long, sym, "BUY")
                    is_pb_sell = is_pb_ck_pullback(df_long, sym, "SELL")
            except Exception:
                pass
            is_pb = is_pb_buy or is_pb_sell
            if sector_rsi > 75 and not is_pb_buy and regime == "STRONG BULL" and not b_tier:
                print(f"V9.7 SECTOR OVERBOUGHT SKIP {sym} - Sector {sector_name} RSI {sector_rsi:.1f} above 75, No PB")
                continue
            score = 0
            direction = None
            strategy = ""
            entry = last
            bala_data = None
            bala_avwp = False
            avwp_val = 0
            swing_low_val = 0
            if run_type == "MORNING" and regime in ["STRONG BULL", "SIDEWAYS", "TRANSITION", "VOLATILE"]:
                bd = bala_day_15m_check(sym)
                if bd:
                    bala_data = bd
                    bala_avwp = True
                    avwp_val = bd["avwp"]
                    swing_low_val = bd["swing_low"]
            if run_type == "BTST":
                bt = bala_btst_1h_check(sym, regime)
                if not bt.get("btst_valid") and not b_tier:
                    print(f"BTST SKIP {sym} - {bt.get('reason')} AVWP {bt.get('avwp')} Close {bt.get('close')}")
                    continue
                df_full = get_data(sym, period="2y", interval="1d")
                bf = bala_full_check(sym, df_full, regime) if df_full is not None else None
                if bf:
                    bala_data = bf
                    bala_avwp = True
                    avwp_val = bf["avwp"]
                    swing_low_val = 0
                elif params["btst_need_full"] and regime == "SIDEWAYS" and not b_tier:
                    print(f"BTST SKIP {sym} - Sideways needs Bala Full")
                    continue
            if regime in ["SIDEWAYS", "VOLATILE"]:
                if rng_pct < 1.2:
                    continue
                if abs(last - sup) / last * 100 < 0.8 and rsi < 40:
                    direction = "BUY"
                    strategy = "Sideways Support Buy"
                    score = 75
                    if sector_ok:
                        score += 10
                    if rsi < 35:
                        score += 5
                elif abs(last - res) / last * 100 < 0.8 and rsi > 60:
                    direction = "SELL"
                    strategy = "Sideways Resistance Sell"
                    score = 75
                    if sector_ok:
                        score += 10
                    if rsi > 65:
                        score += 5
            elif regime == "STRONG BULL":
                lo, hi = params["rsi_buy"]
                if last > e20 and last > e50 and lo < rsi < hi:
                    if last >= res * 0.995:
                        direction = "BUY"
                        strategy = "Bull Breakout"
                        score = 85
                    elif abs(last - e20) / last * 100 < 1.0:
                        direction = "BUY"
                        strategy = "Bull Pullback"
                        score = 80
            elif regime == "STRONG BEAR":
                lo, hi = params["rsi_sell"]
                if last < e20 and last < e50 and lo < rsi < hi:
                    if last <= sup * 1.005:
                        direction = "SELL"
                        strategy = "Bear Breakdown"
                        score = 85
                    elif abs(last - e20) / last * 100 < 1.0:
                        direction = "SELL"
                        strategy = "Bear Pullback"
                        score = 80
            else:
                lo, hi = params["rsi_buy"]
                if last > e20 and last > e50 and lo < rsi < hi:
                    if last >= res * 0.995:
                        direction = "BUY"
                        strategy = "Transition Breakout"
                        score = 82
                    elif abs(last - e20) / last * 100 < 1.0:
                        direction = "BUY"
                        strategy = "Transition Pullback"
                        score = 78
                lo_s, hi_s = params["rsi_sell"]
                if direction is None and last < e20 and last < e50 and lo_s < rsi < hi_s:
                    if last <= sup * 1.005:
                        direction = "SELL"
                        strategy = "Transition Breakdown"
                        score = 82
            if bala_avwp and direction is None and run_type == "MORNING":
                if last > e20 and last > e50 and params["allow_buy"]:
                    direction = "BUY"
                    strategy = "Bala AVWP Day"
                    score = 80
                elif last < e20 and last < e50 and params["allow_sell"]:
                    direction = "SELL"
                    strategy = "Bala AVWP Day Short"
                    score = 80
            if direction == "BUY" and not ichi_buy:
                print(f"V9.7 ICHIMOKU VETO BUY {sym} - Price {last:.0f} Cloud {cloud_bottom:.0f}-{cloud_top:.0f} ke NEECHE hai, BUY nahi")
                continue
            if direction == "SELL" and not ichi_sell:
                print(f"V9.7 ICHIMOKU VETO SELL {sym} - Price {last:.0f} Cloud {cloud_top:.0f} ke UPAR hai, SELL nahi")
                continue
            if in_cloud and direction:
                print(f"V9.7 ICHIMOKU IN-CLOUD {sym} - 50% Size - Cloud {cloud_bottom:.0f}-{cloud_top:.0f}")
            # ============================================================
            # V9.7 - SECTOR REGIME MATCH - Sabse Important Filter
            # BUY tabhi jab Sector BULL / STRONG BULL / TRANSITION ho - BEAR me BUY nahi
            # SELL tabhi jab Sector BEAR / STRONG BEAR / TRANSITION ho - BULL me SELL nahi
            # ============================================================
            sector_match = False
            sector_veto_reason = ""
            if direction == "BUY":
                if sector_regime in ["STRONG BULL", "BULL"]:
                    sector_match = True
                    score += 10
                    strategy = strategy + " + Sector BULL MATCH"
                elif sector_regime in ["TRANSITION", "SIDEWAYS"]:
                    sector_match = True
                    score += 3
                    strategy = strategy + " + Sector TRANSITION"
                elif sector_regime in ["STRONG BEAR", "BEAR"]:
                    sector_veto_reason = f"Sector {sector_name} {sector_regime} hai, BUY nahi banega - Nifty BULL hai par Sector BEAR hai"
                elif sector_regime == "UNKNOWN":
                    sector_match = True
            if direction == "SELL":
                if sector_regime in ["STRONG BEAR", "BEAR"]:
                    sector_match = True
                    score += 10
                    strategy = strategy + " + Sector BEAR MATCH"
                elif sector_regime in ["TRANSITION", "SIDEWAYS"]:
                    sector_match = True
                    score += 3
                    strategy = strategy + " + Sector TRANSITION"
                elif sector_regime in ["STRONG BULL", "BULL"]:
                    sector_veto_reason = f"Sector {sector_name} {sector_regime} hai, SELL nahi banega - Sector BULL hai"
                elif sector_regime == "UNKNOWN":
                    sector_match = True
            if direction and sector_veto_reason:
                print(f"V9.7 SECTOR VETO {direction} {sym} - {sector_veto_reason} | Sector RSI {sector_rsi:.1f} | Nifty {regime}")
                continue
            if direction and sector_match:
                print(f"V9.7 SECTOR MATCH {direction} {sym} - Sector {sector_name} {sector_regime} RSI {sector_rsi:.1f} Score {score}")
            is_sweep = False
            sweep_low = 0
            sweep_high = 0
            sweep_txt = ""
            if direction:
                is_sweep, sweep_val, sweep_txt = detect_sweep_entry(df, direction)
                if direction == "BUY" and is_sweep:
                    sweep_low = sweep_val
                    score += 8
                    score = min(99, score)
                    strategy = strategy + " + SWEEP RECLAIM"
                    print(f"V9.7 SWEEP BUY {sym} {sweep_txt} Score {score}")
                if direction == "SELL" and is_sweep:
                    sweep_high = sweep_val
                    score += 8
                    score = min(99, score)
                    strategy = strategy + " + SWEEP RECLAIM"
                    print(f"V9.7 SWEEP SELL {sym} {sweep_txt} Score {score}")
            if direction == "SELL":
                atr1_g = safe_float(atr_calc(df, n=1).iloc[-1], 0)
                hl2_g = (float(high.iloc[-1]) + float(low.iloc[-1])) / 2
                if last > (hl2_g - 2 * atr1_g):
                    print(f"V9.7 SELL SKIP {sym} - Supertrend UP hai, SELL nahi banega")
                    continue
                if bala_avwp and avwp_val > 0 and last > avwp_val:
                    print(f"V9.7 SELL SKIP {sym} - Price {last:.0f} AVWP {avwp_val:.0f} se upar hai, SELL nahi")
                    continue
                if regime == "TRANSITION" and b_tier:
                    print(f"V9.7 SELL SKIP {sym} - TRANSITION + B-TIER me SELL band")
                    continue
            if direction == "BUY":
                if sector_rsi > 0 and sector_rsi < params["sector_buy_min"]:
                    print(f"V9.7 SECTOR RSI SKIP BUY {sym} - Sector {sector_name} RSI {sector_rsi:.1f} below {params['sector_buy_min']} for {regime}")
                    continue
                if not params["allow_buy"]:
                    continue
            if direction == "SELL":
                if sector_rsi > 0 and sector_rsi > params["sector_sell_max"]:
                    print(f"V9.7 SECTOR RSI SKIP SELL {sym} - Sector {sector_name} RSI {sector_rsi:.1f} above {params['sector_sell_max']} for {regime}")
                    continue
                if not params["allow_sell"]:
                    continue
            if bala_avwp and direction:
                score += 12
                score = min(95, score)
            if bala_avwp and direction and "Bala" not in strategy:
                strategy = strategy + " + Bala AVWP"
            pb_for_dir = is_pb_buy if direction == "BUY" else (is_pb_sell if direction == "SELL" else False)
            if pb_for_dir and direction:
                score += 15
                score = min(98, score)
                strategy = strategy + " + PB-EMA20 Pullback"
                print(f"V9.7 PB BONUS {sym} {direction} SectorRSI {sector_rsi:.1f} Score {score}")
            if direction:
                score += 5
                score = min(99, score)
                strategy = strategy + " + Chartink"
                if in_cloud:
                    strategy = strategy + " [Ichimoku In-Cloud 50%]"
                plan = make_smart_sl_v96(entry, sup_z_low, sup_z_high, res, atr, direction, run_type, avwp_val, swing_low_val, params["max_sl"], sweep_low=sweep_low, sweep_high=sweep_high)
                sl = plan["sl"]
                tgt = plan["t2"]
                sl_pct = plan["sl_pct"]
                if sl_pct < 0.3:
                    print(f"V9.7 SL TOO TIGHT FIX {sym} SL {sl_pct:.2f}% -> 0.5% - Anti-Hunt ke liye thoda door rakha")
                    if direction == "BUY":
                        sl = round(entry * 0.995, 2)
                        if sl % 1 == 0:
                            sl -= 0.37
                    else:
                        sl = round(entry * 1.005, 2)
                        if sl % 1 == 0:
                            sl += 0.37
                    risk_fix = abs(entry - sl)
                    plan["sl"] = sl
                    plan["sl_pct"] = round(risk_fix / entry * 100, 2)
                    plan["t1"] = round(entry + risk_fix * 1.5, 2) if direction == "BUY" else round(entry - risk_fix * 1.5, 2)
                    plan["t2"] = round(entry + risk_fix * 2.5, 2) if direction == "BUY" else round(entry - risk_fix * 2.5, 2)
                    tgt = plan["t2"]
                    sl_pct = plan["sl_pct"]
                qty = int(RISK_PER_TRADE // abs(entry - sl)) if abs(entry - sl) > 0 else 0
                if qty <= 0:
                    continue
                if "Sideways" in strategy:
                    qty = qty // 2
                if in_cloud:
                    qty = max(1, qty // 2)
                if b_tier:
                    qty = max(1, qty // 2)
                    strategy = strategy + " [B-TIER Relaxed]"
                if is_sweep:
                    qty = int(qty * 1.2)
                results.append({"sym": sym.replace(".NS", ""), "entry": round(entry, 2), "entry_low": plan["entry_low"], "entry_high": plan["entry_high"], "sl": sl, "tgt": plan["t2"], "t1": plan["t1"], "sl_pct": sl_pct, "dir": direction, "strat": strategy, "score": score, "rsi": round(rsi, 1), "sup": round(sup, 2), "res": round(res, 2), "rng": round(rng_pct, 2), "qty": qty, "src": "Upstox Live" if live_price else "Yahoo", "bala_avwp": bala_avwp, "bala_data": bala_data, "sector_rsi": round(sector_rsi, 1), "sector_regime": sector_regime, "sector_name": sector_name, "sector_match": sector_match, "is_pb": pb_for_dir, "tier": "B-TIER" if b_tier else "A-TIER", "chartink": chartink_info, "in_cloud": in_cloud, "cloud_top": cloud_top, "cloud_bottom": cloud_bottom, "sup_z_low": sup_z_low, "sup_z_high": sup_z_high, "sup_z_mid": sup_z_mid, "res_z_low": res_z_low, "res_z_high": res_z_high, "is_sweep": is_sweep, "sweep_low": sweep_low, "sweep_high": sweep_high, "sweep_txt": sweep_txt, "sl_reason": plan.get("sl_reason", "")})
        except Exception as e:
            print(f"Scan fail {sym} {e}")
            continue
    return sorted(results, key=lambda x: x['score'], reverse=True)[:MAX_TRADES]

def get_run_type(now):
    total = now.hour * 60 + now.minute
    if 580 <= total <= 610:
        return "MORNING"
    if 895 <= total <= 940:
        return "BTST"
    if 985 <= total <= 1015:
        return "EOD"
    return None

def main():
    now = datetime.now(IST)
    total = now.hour * 60 + now.minute
    run_type = get_run_type(now)
    if run_type is None:
        if total >= 870 and total < 970:
            run_type = "BTST"
        elif total >= 970:
            run_type = "EOD"
        else:
            run_type = "MORNING"
    print(f"Manual run - Treated as {run_type} at {now.strftime('%H:%M IST')} - Time guard disabled - V9.7")
    if run_type == "MORNING":
        run_label = "MORNING ENTRY - 09:45 IST"
    elif run_type == "BTST":
        run_label = "BTST - 15:00 IST - Buy Today Sell Tomorrow"
    else:
        run_label = "EOD REPORT - 16:30 IST"
    token_msg = "Upstox: OFF - Yahoo Only"
    if UPSTOX_ENABLED:
        health, days = upstox_token_health()
        token_msg = f"Upstox: {health} | Base V2 Analytical Token | Success={UPSTOX_SUCCESS_COUNT} Fail={UPSTOX_FAIL_COUNT}"
        print(token_msg)
    else:
        print("No UPSTOX_ACCESS_TOKEN - Using Yahoo only")
    load_instrument_map()
    load_nse_isin_map()
    paper_updates = []
    try:
        paper_updates = check_paper_trades()
        if paper_updates:
            print(f"Paper updates: {paper_updates}")
    except Exception as e:
        print(f"Paper check skip {e}")
    paper_txt = format_paper_updates(paper_updates)
    is_thursday = now.weekday() == 3
    print(f"V9.7 Run {run_type} {now} IST")
    regime, adx_v, vix_v, nifty_last, regime_info, is_choppy, data_src = detect_regime_and_choppy()
    print(regime_info)
    print(f"Upstox Stats after Regime: Success={UPSTOX_SUCCESS_COUNT} Fail={UPSTOX_FAIL_COUNT}")
    # V9.7 - Sector Snapshot - EOD / MORNING me sab Sector ka Regime ek baar print karo
    sector_snapshot_lines = []
    try:
        for sec_t in ["^NSEBANK", "^CNXIT", "^CNXAUTO", "^CNXPHARMA", "^CNXMETAL", "^CNXENERGY", "^CNXFMCG", "^CNXFIN", "^CNXPSUBANK"]:
            si = get_sector_regime(sec_t)
            sector_snapshot_lines.append(f"{SECTOR_DISPLAY.get(sec_t, sec_t)}: {si['regime']} RSI {si['rsi']}")
    except Exception:
        pass
    sector_snapshot_txt = " | ".join(sector_snapshot_lines) if sector_snapshot_lines else ""
    print(f"V9.7 SECTOR SNAPSHOT: {sector_snapshot_txt}")
    if is_choppy and run_type in ["MORNING", "BTST"]:
        msg = (f"🚫 <b>FNO V9.7 - NO TRADE - {run_label}</b>\n📅 {now.strftime('%d-%m-%Y %H:%M IST')}\nRegime: <b>CHOPPY - NO TRADE</b>\n{regime_info}\nSectors: {sector_snapshot_txt}\nReason: 3 plus 5 Choppy Tests True\nAction: <b>PROTECT CAPITAL - No Trade</b>\nNext Check: {'3:00 PM IST BTST' if run_type == 'MORNING' else 'Tomorrow 9:45 AM IST'}\n{paper_txt}{token_msg}")
        send_tg(msg)
        print("Choppy - No Trade")
        return
    if run_type == "EOD":
        msg = (f"📊 <b>FNO V9.7 - EOD REPORT - 16:30 IST</b>\n📅 {now.strftime('%d-%m-%Y')}\nRegime Today: <b>{regime}</b>\n{regime_info}\nSectors: {sector_snapshot_txt}\nTomorrow Plan: {'Sideways - Buy at Support / Sell at Resistance, 50 pct size' if regime == 'SIDEWAYS' else ('Bear - Sell Weak Sectors Only, No Long BTST' if regime == 'STRONG BEAR' else regime)}\nThursday Note: {'Tomorrow is Friday - No BTST Today' if is_thursday else 'BTST allowed tomorrow if not Choppy'}\nV9.7: Sector Regime MATCH + Smart SL Anti-Hunt + Sweep + Support Zone | TRANSITION SL 1.5%/2.0% | Ichimoku Soft Veto\n{paper_txt}{token_msg}\nCapital: Rs 5L Paper")
        send_tg(msg)
        print("EOD Sent")
        return
    if run_type == "BTST" and is_thursday:
        msg = (f"🚫 <b>FNO V9.7 - NO BTST - Thursday - 15:00 IST</b>\nRegime: {regime}\n{regime_info}\nSectors: {sector_snapshot_txt}\nReason: Thursday BTST = Friday Gap Risk High\nAction: Book all BTST, No new BTST\nNext: Tomorrow 9:45 AM IST\n{paper_txt}")
        send_tg(msg)
        print("Thursday No BTST")
        return
    picks = scan_stocks(regime, run_type, b_tier=False)
    print(f"Upstox Stats after A-TIER Scan: Success={UPSTOX_SUCCESS_COUNT} Fail={UPSTOX_FAIL_COUNT}")
    tier_note = "A-TIER"
    if not picks:
        print("V9.7 A-TIER 0 picks - Trying B-TIER Fallback")
        picks = scan_stocks(regime, run_type, b_tier=True)
        tier_note = "B-TIER Relaxed - 50 pct Size"
        print(f"Upstox Stats after B-TIER Scan: Success={UPSTOX_SUCCESS_COUNT} Fail={UPSTOX_FAIL_COUNT}")
    if not picks:
        msg = (f"📊 <b>FNO V9.7 - NO TRADE - {run_label}</b>\n📅 {now.strftime('%d-%m-%Y %H:%M IST')}\nRegime: <b>{regime}</b>\n{regime_info}\nSectors: {sector_snapshot_txt}\nReason: No stock passed - A-TIER and B-TIER both empty - Chartink FAIL / Ichimoku VETO / SECTOR VETO / SELL Guard / Sector Disagree / BTST below AVWP\n{paper_txt}{token_msg}\nCapital: Rs 5L Paper")
        send_tg(msg)
        print("No picks - A and B tier empty")
        return
    btst_plans = {}
    if run_type == "BTST":
        for p in picks:
            try:
                if p['dir'] == "BUY":
                    btst_plans[p['sym']] = record_btst_paper(p['sym'], p['entry'], p['sl'], p['tgt'], direction="BUY", qty=p['qty'])
                else:
                    btst_plans[p['sym']] = btst_gtt_plan(p['entry'], p['sl'], p['tgt'], direction="SELL")
            except Exception:
                pass
    lines = []
    for i, p in enumerate(picks, 1):
        emoji = "🟢" if p['dir'] == "BUY" else "🔴"
        extra = ""
        if run_type == "BTST":
            if p['dir'] == "BUY":
                extra = "\n⏰ Sell: Tomorrow 9:45 AM IST | SL: Close-Based - Exit only if 2x 15-min closes below SL"
            else:
                extra = "\n⏰ Sell BTST Short - Cover Tomorrow 9:45 AM IST - PAPER ONLY, No Real Short"
        if "Sideways" in p['strat']:
            extra += "\n⚠️ Sideways - 50 pct Size - Book at VWAP / Mid"
        paper_line = ""
        if run_type == "BTST":
            plan = btst_plans.get(p['sym'])
            if plan:
                if p['dir'] == "BUY":
                    paper_line = f"\n📝 PAPER BTST: Buy Avg {plan['entry']} | SL GTT {plan['sl_gtt']} (100 pct) | T1 GTT {plan['t1']} (50 pct) | T2 GTT {plan['t2']} (50 pct) | Qty {p['qty']} VIRTUAL - No real order"
                else:
                    paper_line = f"\n📝 PAPER: SELL BTST not tracked as Paper Long - GTT for info only: SL {plan['sl_gtt']} T1 {plan['t1']} T2 {plan['t2']}"
        bala_tag = " 🟢 BALA AVWP" if p.get("bala_avwp") else ""
        pb_tag = " 📌 PB-EMA20" if p.get("is_pb") else ""
        tier_tag = f" [{p.get('tier', 'A-TIER')}]"
        bala_line = ""
        if p.get("bala_data") and p["bala_data"].get("avwp"):
            bala_line = f"\nAVWP Rs {p['bala_data']['avwp']} | SL_AVWP Rs {p['bala_data'].get('sl_avwp', p['sl'])} Early Entry"
        sector_line = f"\n🏭 Sector: {p.get('sector_name', '-')} - {p.get('sector_regime', '-')} | Sector RSI {p.get('sector_rsi', 0)} | Nifty Regime {regime} | MATCH ✅" if p.get("sector_match") else f"\n🏭 Sector: {p.get('sector_name', '-')} - {p.get('sector_regime', '-')} | Sector RSI {p.get('sector_rsi', 0)} | Nifty Regime {regime}"
        ck = p.get("chartink", {})
        chartink_line = f"\nChartink PASS - Monthly RSI {ck.get('monthly_rsi', '-')} | SMA50 {ck.get('sma50', '-')} | Supertrend UP" if ck else ""
        ichi_line = ""
        if p.get("in_cloud"):
            ichi_line = f"\n☁️ Ichimoku In-Cloud {p.get('cloud_bottom', 0)}-{p.get('cloud_top', 0)} - 50% Size - Confusion Zone"
        else:
            ichi_line = f"\n☁️ Ichimoku Cloud {p.get('cloud_bottom', 0)}-{p.get('cloud_top', 0)} - Direction OK - Soft Veto PASS"
        sup_zone_line = f"\n🛡️ Support Zone: Rs {p.get('sup_z_low', p['sup'])} - Rs {p.get('sup_z_high', p['sup'])} | Mid Rs {p.get('sup_z_mid', p['sup'])}"
        res_zone_line = f"\n🎯 Resistance Zone: Rs {p.get('res_z_low', p['res'])} - Rs {p.get('res_z_high', p['res'])}"
        sweep_line = ""
        if p.get("is_sweep"):
            sweep_line = f"\n🧹 SWEEP ENTRY - {p.get('sweep_txt', '')} | Sweep Low Rs {p.get('sweep_low', 0)} | Entry Sweep ke paas lo - Confidence HIGH + Score +8"
        else:
            sweep_line = f"\n🧹 Sweep: Nahi bana - Normal Entry"
        t1_val = p.get("t1", round(p['entry'] + (p['tgt'] - p['entry']) * 0.5, 2))
        lines.append(f"\n{i}. {emoji} <b>{p['dir']} {p['sym']}</b> at Rs {p['entry']} [{p['src']}]{bala_tag}{pb_tag}{tier_tag}\nStrategy: {p['strat']} | Score: {p['score']}/100 | RSI {p['rsi']}{sector_line}{chartink_line}{ichi_line}{bala_line}\n{sup_zone_line}{res_zone_line}{sweep_line}\n✅ ENTRY RANGE: Rs {p.get('entry_low', p['entry'])} - Rs {p.get('entry_high', p['entry'])} - Iske bahar Chase mat karo, Zone ke andar hi lo\n🛑 SMART SL (Anti-Hunt): Rs {p['sl']} ({p['sl_pct']} pct) - {p.get('sl_reason', '')} - Exit sirf 2x 15 Min Close pe\n🎯 T1 Rs {t1_val} (1.5R - Book 50%) | 🎯 T2 Rs {p['tgt']} (2.5R - Book Baaki)\nQty: {p['qty']} (Risk Rs {abs(p['entry'] - p['sl']) * p['qty']:.0f})\nTrailing: Book 50 pct at T1, Move SL to Breakeven{extra}{paper_line}")
    action_note = "BUY TODAY - Sell Tomorrow 9:45 AM IST" if run_type == "BTST" else "Entry Now - 9:45 AM IST - Do NOT Chase if Gap above 1.5 pct - Entry AVWP ke paas hi lo"
    paper_header = "\n<b>PAPER TRADE ONLY - BTST</b> - No real order placed\n" if run_type == "BTST" else ""
    msg = (f"📊 <b>FNO V9.7 - {run_label} - {tier_note}</b>\n📅 {now.strftime('%d-%m-%Y %H:%M IST')}\nRegime: <b>{regime}</b>\n{regime_info}\nSectors: {sector_snapshot_txt}\nAction: {action_note}\nMax Trades: 2 | Capital: Rs 5L Paper | Risk 1 pct per trade\n{paper_header}{paper_txt}{''.join(lines)}\n\n⚠️ SMART SL ANTI-HUNT: SL Hidden hai - Round Number pe nahi, Sweep/Support ke neeche + Buffer + Offset pe hai. Exit only on 2x 15-min closes below SL (Wick ko ignore karo). Sweep Entry mile to wahi Best Entry hai.\n{token_msg}")
    send_tg(msg)
    print(f"V9.7 Complete - {len(picks)} picks sent - {tier_note} | Upstox Final: Success={UPSTOX_SUCCESS_COUNT} Fail={UPSTOX_FAIL_COUNT}")

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(traceback.format_exc())
        try:
            send_tg(f"⚠️ V9.7 Error: {e}")
        except Exception:
            pass
```

File 2 - `.github/workflows/trader.yml` - V9.7

```yaml
name: FNO V9.7 - Trader - IST
on:
  schedule:
    - cron: '15 4 * * 1-5'
    - cron: '30 9 * * 1-5'
    - cron: '0 11 * * 1-5'
  workflow_dispatch:
jobs:
  trade:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.11'
      - run: pip install -r requirements.txt
      - run: python main.py
        env:
          TELEGRAM_FNO_BOT_TOKEN: ${{ secrets.TELEGRAM_FNO_BOT_TOKEN }}
          TELEGRAM_FNO_CHAT_ID: ${{ secrets.TELEGRAM_FNO_CHAT_ID }}
          TELEGRAM_FRIEND_IDS: ${{ secrets.TELEGRAM_FRIEND_IDS }}
          UPSTOX_ACCESS_TOKEN: ${{ secrets.UPSTOX_ACCESS_TOKEN }}
```

Telegram me ab aisa dikhega

```
📊 FNO V9.7 - MORNING ENTRY - 09:45 IST
Regime: TRANSITION
Sectors: BANK: STRONG BULL RSI 68 | IT: BEAR RSI 42 | AUTO: BULL RSI 61 | PHARMA: SIDEWAYS RSI 51 ...

1. 🟢 BUY HDFCBANK at Rs 1650
Strategy: Transition Breakout + Sector BULL MATCH + SWEEP RECLAIM + Chartink | Score: 96/100
🏭 Sector: BANK - STRONG BULL | Sector RSI 68 | Nifty Regime TRANSITION | MATCH ✅
🛡️ Support Zone: Rs 1620 - Rs 1640 | Mid Rs 1630
🧹 SWEEP ENTRY - Sweep Low 1615 -> Reclaim 1650
✅ ENTRY RANGE: Rs 1622 - Rs 1650
🛑 SMART SL: Rs 1608.63 (Anti-Hunt)
🎯 T1 Rs 1685 | 🎯 T2 Rs 1710
```

**Aur Log me ab ye dikhega:**
```
V9.7 SECTOR BANK Regime STRONG BULL RSI 68.0
V9.7 SECTOR IT Regime BEAR RSI 42.0
V9.7 SECTOR VETO BUY INFY - Sector IT BEAR hai, BUY nahi banega
V9.7 SECTOR MATCH BUY HDFCBANK - Sector BANK STRONG BULL RSI 68.0
```

**Daal ke Run karo Sir - "Done" likh do.**
_INSTRUMENT_MAP = {}
_INSTRUMENT_LOADED = False
_NSE_ISIN_MAP = {}
_NSE_ISIN_LOADED = False

def load_instrument_map():
    global _INSTRUMENT_MAP, _INSTRUMENT_LOADED
    if _INSTRUMENT_LOADED:
        return _INSTRUMENT_MAP
    _INSTRUMENT_LOADED = True
    cache_file = "instrument_cache.json"
    try:
        if os.path.exists(cache_file):
            with open(cache_file) as f:
                _INSTRUMENT_MAP = json.load(f)
            if len(_INSTRUMENT_MAP) > 1000:
                print(f"Instrument Master from Cache: {len(_INSTRUMENT_MAP)} symbols")
                return _INSTRUMENT_MAP
    except Exception:
        pass
    try:
        print("Loading Upstox Instrument Master...")
        r = requests.get("https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz", timeout=60)
        if r.status_code != 200:
            return {}
        items = json.loads(gzip.decompress(r.content))
        count = 0
        for it in items:
            try:
                sym = str(it.get("trading_symbol", "")).strip().upper()
                name = str(it.get("name", "")).strip().upper()
                key = str(it.get("instrument_key", ""))
                seg = str(it.get("segment", ""))
                if not key or seg != "NSE_EQ":
                    continue
                if sym and sym not in _INSTRUMENT_MAP:
                    _INSTRUMENT_MAP[sym] = key
                    count += 1
                if name and name not in _INSTRUMENT_MAP:
                    _INSTRUMENT_MAP[name] = key
                clean = sym.replace("-", "").replace("_", "").replace(" ", "")
                if clean and clean not in _INSTRUMENT_MAP:
                    _INSTRUMENT_MAP[clean] = key
            except Exception:
                continue
        print(f"Instrument Master loaded: {count} NSE_EQ symbols")
        try:
            with open(cache_file, "w") as f:
                json.dump(_INSTRUMENT_MAP, f)
        except Exception:
            pass
        return _INSTRUMENT_MAP
    except Exception as e:
        print(f"Instrument Master load err: {e}")
        return {}

def load_nse_isin_map():
    global _NSE_ISIN_MAP, _NSE_ISIN_LOADED
    if _NSE_ISIN_LOADED:
        return _NSE_ISIN_MAP
    _NSE_ISIN_LOADED = True
    try:
        r = requests.get("https://archives.nseindia.com/content/equities/EQUITY_L.csv", headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
        if r.status_code != 200:
            return {}
        df = pd.read_csv(io.StringIO(r.text))
        sym_col = None
        isin_col = None
        for c in df.columns:
            cl = str(c).strip().upper()
            if cl == "SYMBOL":
                sym_col = c
            if "ISIN" in cl:
                isin_col = c
        if not sym_col or not isin_col:
            return {}
        for _, row in df.iterrows():
            try:
                sym = str(row[sym_col]).strip().upper()
                isin = str(row[isin_col]).strip().upper()
                if sym and isin.startswith("INE"):
                    _NSE_ISIN_MAP[sym] = isin
            except Exception:
                continue
        print(f"NSE ISIN map loaded: {len(_NSE_ISIN_MAP)} symbols")
        return _NSE_ISIN_MAP
    except Exception as e:
        print(f"NSE ISIN load err: {e}")
        return {}

def upstox_headers():
    return {"Authorization": f"Bearer {UPSTOX_TOKEN.strip()}", "Accept": "application/json"}

def to_upstox_key(yahoo_sym):
    if yahoo_sym == "^NSEI":
        return "NSE_INDEX|Nifty 50"
    if yahoo_sym == "^NSEBANK":
        return "NSE_INDEX|Nifty Bank"
    if yahoo_sym == "^INDIAVIX":
        return "NSE_INDEX|India VIX"
    if yahoo_sym in SECTOR_UPSTOX_MAP:
        return SECTOR_UPSTOX_MAP[yahoo_sym]
    base = yahoo_sym.replace(".NS", "").upper().strip()
    if base in UPSTOX_SYMBOL_FIX:
        base = UPSTOX_SYMBOL_FIX[base]
    m = load_instrument_map()
    cands = []
    if base in YAHOO_MAP:
        cands.append(YAHOO_MAP[base].upper())
    cands.append(base)
    cands.append(base.replace("-", "").replace("_", ""))
    cands.append(base.replace("-", "_"))
    cands.append(base.replace("_", "-"))
    for c in cands:
        if c in m:
            return m[c]
    nse_map = load_nse_isin_map()
    for c in cands:
        if c in nse_map:
            key = f"NSE_EQ|{nse_map[c]}"
            _INSTRUMENT_MAP[c] = key
            _INSTRUMENT_MAP[base] = key
            return key
    return f"NSE_EQ|{base}"

def upstox_candles_to_df(candles):
    if not candles:
        return None
    try:
        if len(candles[0]) > 5:
            cols = ["ts", "Open", "High", "Low", "Close", "Volume", "OI"]
        else:
            cols = ["ts", "Open", "High", "Low", "Close", "Volume"]
        df = pd.DataFrame(candles, columns=cols)
        df = df[["ts", "Open", "High", "Low", "Close", "Volume"]]
        df["ts"] = pd.to_datetime(df["ts"])
        df = df.set_index("ts").sort_index()
        for c in ["Open", "High", "Low", "Close", "Volume"]:
            df[c] = pd.to_numeric(df[c], errors="coerce")
        return df
    except Exception:
        return None

def resample_to_15m(df):
    if df is None or len(df) < 15:
        return None
    try:
        return df.copy().resample("15min").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}).dropna()
    except Exception:
        return None

def resample_to_1h(df):
    if df is None or len(df) < 2:
        return None
    try:
        return df.copy().resample("1h").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}).dropna()
    except Exception:
        return None

def get_upstox_candles(symbol, interval="day", days_back=365):
    global UPSTOX_SUCCESS_COUNT, UPSTOX_FAIL_COUNT
    if not UPSTOX_ENABLED:
        return None
    try:
        ikey = to_upstox_key(symbol)
        ikey_enc = urllib.parse.quote(ikey, safe="")
        now = datetime.now(IST)
        to_date = now.strftime("%Y-%m-%d")
        from_date = (now - timedelta(days=days_back)).strftime("%Y-%m-%d")
        if interval == "15minute":
            r = requests.get(f"{UPSTOX_BASE}/historical-candle/intraday/{ikey_enc}/1minute", headers=upstox_headers(), timeout=25)
            if r.status_code != 200:
                print(f"Upstox 1m fail {symbol} Status {r.status_code} Body {r.text[:200]}")
                return None
            UPSTOX_SUCCESS_COUNT += 1
            df1 = upstox_candles_to_df(r.json().get("data", {}).get("candles", []))
            if df1 is None:
                return None
            return resample_to_15m(df1)
        if interval == "1hour":
            r = requests.get(f"{UPSTOX_BASE}/historical-candle/intraday/{ikey_enc}/30minute", headers=upstox_headers(), timeout=20)
            if r.status_code != 200:
                print(f"Upstox 30m fail {symbol} Status {r.status_code} Body {r.text[:200]}")
                return None
            UPSTOX_SUCCESS_COUNT += 1
            df30 = upstox_candles_to_df(r.json().get("data", {}).get("candles", []))
            if df30 is None:
                return None
            return resample_to_1h(df30)
        if interval == "30minute":
            url = f"{UPSTOX_BASE}/historical-candle/intraday/{ikey_enc}/30minute"
        else:
            url = f"{UPSTOX_BASE}/historical-candle/{ikey_enc}/{interval}/{to_date}/{from_date}"
        r = requests.get(url, headers=upstox_headers(), timeout=25)
        if r.status_code != 200:
            UPSTOX_FAIL_COUNT += 1
            print(f"Upstox candle fail {symbol} Status {r.status_code} Body {r.text[:200]}")
            return None
        UPSTOX_SUCCESS_COUNT += 1
        return upstox_candles_to_df(r.json().get("data", {}).get("candles", []))
    except Exception as e:
        print(f"Upstox candle err {symbol} {e}")
        return None

def upstox_live_price(ikey):
    global UPSTOX_SUCCESS_COUNT
    if not UPSTOX_ENABLED:
        return None
    try:
        r = requests.get(f"{UPSTOX_BASE}/market-quote/ltp", headers=upstox_headers(), params={"instrument_key": ikey}, timeout=10)
        if r.status_code == 200:
            UPSTOX_SUCCESS_COUNT += 1
            q = r.json().get("data", {}).get(ikey, {})
            lp = q.get("last_price") or q.get("ltp")
            if lp:
                return float(lp)
    except Exception:
        pass
    try:
        r = requests.get(f"{UPSTOX_BASE}/market-quote/quotes", headers=upstox_headers(), params={"instrument_key": ikey}, timeout=10)
        if r.status_code == 200:
            UPSTOX_SUCCESS_COUNT += 1
            q = r.json().get("data", {}).get(ikey, {})
            lp = q.get("last_price") or q.get("ltp")
            if lp:
                return float(lp)
    except Exception:
        pass
    return None

def upstox_token_health():
    if not UPSTOX_ENABLED:
        return "OFF - No UPSTOX_ACCESS_TOKEN in Secrets", 0
    try:
        test_df = get_upstox_candles("RELIANCE.NS", "day", 10)
        if test_df is not None and len(test_df) > 0:
            last_close = float(test_df['Close'].iloc[-1])
            return f"OK - Candle Working - Last RELIANCE {last_close:.1f} - UPSTOX_ACCESS_TOKEN Working", 999
        test_price = upstox_live_price("NSE_INDEX|Nifty 50")
        if test_price and test_price > 0:
            return f"OK - Live Price {test_price:.1f} - UPSTOX_ACCESS_TOKEN Working", 999
        return "FAIL - Upstox API No Response - Check UPSTOX_ACCESS_TOKEN", 0
    except Exception as e:
        return f"FAIL - {e}", 0

PAPER_FILE = "paper_trades.csv"
PAPER_QTY_DEFAULT = 100

def btst_gtt_plan(entry, sl, tgt, direction="BUY"):
    entry = float(entry)
    sl = float(sl)
    tgt = float(tgt)
    if direction == "BUY":
        return {"entry": round(entry, 2), "sl_gtt": round(sl * 0.995, 2), "t1": round(entry + (tgt - entry) * 0.5, 2), "t2": round(tgt, 2)}
    return {"entry": round(entry, 2), "sl_gtt": round(sl * 1.005, 2), "t1": round(entry - (entry - tgt) * 0.5, 2), "t2": round(tgt, 2)}

def record_btst_paper(symbol, entry, sl, tgt, direction="BUY", qty=None):
    try:
        plan = btst_gtt_plan(entry, sl, tgt, direction)
        if qty is None:
            qty = PAPER_QTY_DEFAULT
        exists = os.path.exists(PAPER_FILE)
        if exists:
            try:
                with open(PAPER_FILE) as rf:
                    for r in csv.DictReader(rf):
                        if r.get("date") == datetime.now(IST).strftime("%Y-%m-%d") and r.get("bot") == "BOT2_BTST" and r.get("symbol") == symbol and r.get("status") == "OPEN":
                            return plan
            except Exception:
                pass
        with open(PAPER_FILE, "a", newline="") as f:
            w = csv.writer(f)
            if not exists:
                w.writerow(["date", "bot", "symbol", "entry", "sl", "t1", "t2", "qty", "status", "exit_price", "pnl", "exit_reason"])
            w.writerow([datetime.now(IST).strftime("%Y-%m-%d"), "BOT2_BTST", symbol, plan["entry"], plan["sl_gtt"], plan["t1"], plan["t2"], qty, "OPEN", "", "", ""])
        return plan
    except Exception:
        return btst_gtt_plan(entry, sl, tgt, direction)

def check_paper_trades():
    updates = []
    if not os.path.exists(PAPER_FILE):
        return updates
    try:
        with open(PAPER_FILE) as f:
            rows = list(csv.DictReader(f))
        changed = False
        for r in rows:
            if r.get("status") != "OPEN":
                continue
            symbol = r.get("symbol", "")
            try:
                entry = float(r.get("entry") or 0)
                sl = float(r.get("sl") or 0)
                t1 = float(r.get("t1") or 0)
                t2 = float(r.get("t2") or 0)
                qty = float(r.get("qty") or PAPER_QTY_DEFAULT)
                if entry <= 0:
                    continue
                cmp_price = None
                if UPSTOX_ENABLED:
                    cmp_price = upstox_live_price(to_upstox_key(symbol))
                if not cmp_price:
                    df = get_data(symbol if symbol.endswith(".NS") else symbol + ".NS", period="5d", interval="1d")
                    if df is not None and len(df) > 0:
                        cmp_price = float(df['Close'].iloc[-1])
                if not cmp_price:
                    continue
                pnl_pct = (cmp_price - entry) / entry * 100
                if cmp_price <= sl:
                    pnl = round((cmp_price - entry) * qty, 2)
                    r["status"] = "CLOSED_SL"
                    r["exit_price"] = cmp_price
                    r["pnl"] = pnl
                    r["exit_reason"] = "SL HIT"
                    updates.append(f"{symbol} PAPER EXIT - SL HIT at {cmp_price:.0f} P and L {pnl_pct:.1f} pct Rs {pnl:.0f} (PAPER)")
                    changed = True
                elif t2 > 0 and cmp_price >= t2:
                    pnl = round((cmp_price - entry) * qty, 2)
                    r["status"] = "CLOSED_T2"
                    r["exit_price"] = cmp_price
                    r["pnl"] = pnl
                    r["exit_reason"] = "T2 HIT"
                    updates.append(f"{symbol} PAPER EXIT - T2 HIT at {cmp_price:.0f} P and L {pnl_pct:.1f} pct Rs {pnl:.0f} (PAPER)")
                    changed = True
                elif t1 > 0 and cmp_price >= t1 and r.get("exit_reason") != "T1_HIT":
                    pnl_50 = round((t1 - entry) * (qty * 0.5), 2)
                    r["exit_reason"] = "T1_HIT"
                    updates.append(f"{symbol} PAPER T1 HIT at {t1:.0f} Book 50 pct Rs {pnl_50:.0f} | Trail SL to Entry {entry:.0f} (PAPER)")
                    changed = True
            except Exception:
                continue
        if changed:
            with open(PAPER_FILE, "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=["date", "bot", "symbol", "entry", "sl", "t1", "t2", "qty", "status", "exit_price", "pnl", "exit_reason"])
                w.writeheader()
                w.writerows(rows)
        return updates
    except Exception:
        return updates

def format_paper_updates(u):
    if not u:
        return ""
    return "\n--- PAPER TRADE UPDATES (VIRTUAL) ---\n" + "\n".join(u) + "\n-----------------------------------\n"
    FNO_STOCKS = ["RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "ICICIBANK.NS", "SBIN.NS", "LT.NS", "ITC.NS", "TITAN.NS", "AXISBANK.NS", "KOTAKBANK.NS", "HINDUNILVR.NS", "ASIANPAINT.NS", "MARUTI.NS", "BAJFINANCE.NS", "BAJAJFINSV.NS", "TATAMOTORS.NS", "TATASTEEL.NS", "JSWSTEEL.NS", "HINDALCO.NS", "NTPC.NS", "POWERGRID.NS", "ONGC.NS", "COALINDIA.NS", "BPCL.NS", "ADANIENT.NS", "ADANIPORTS.NS", "GRASIM.NS", "ULTRACEMCO.NS", "SHRIRAMFIN.NS", "M&M.NS", "EICHERMOT.NS", "HEROMOTOCO.NS", "BAJAJ-AUTO.NS", "DRREDDY.NS", "SUNPHARMA.NS", "CIPLA.NS", "DIVISLAB.NS", "APOLLOHOSP.NS", "WIPRO.NS", "TECHM.NS", "HCLTECH.NS", "LTIM.NS", "TATACONSUM.NS", "NESTLEIND.NS", "BRITANNIA.NS", "VEDL.NS", "SAIL.NS", "NHPC.NS", "TATAPOWER.NS", "SIEMENS.NS", "HAVELLS.NS", "BEL.NS", "HAL.NS", "IRCTC.NS", "ETERNAL.NS", "PAYTM.NS", "NYKAA.NS", "DMART.NS", "TRENT.NS", "PIDILITIND.NS", "AMBUJACEM.NS", "ACC.NS", "BHARTIARTL.NS", "JIOFIN.NS", "HDFCLIFE.NS", "SBILIFE.NS", "ICICIPRULI.NS", "LICI.NS", "RECLTD.NS", "PFC.NS", "CANBK.NS", "PNB.NS", "BANKBARODA.NS", "INDUSINDBK.NS", "FEDERALBNK.NS", "IDFCFIRSTB.NS", "MUTHOOTFIN.NS", "CHOLAFIN.NS", "TATACHEM.NS", "UPL.NS", "SRF.NS", "PIIND.NS", "ALKEM.NS", "TORNTPHARM.NS", "AUROPHARMA.NS", "LUPIN.NS", "BIOCON.NS", "COLPAL.NS", "DABUR.NS", "MARICO.NS", "GODREJCP.NS", "UBL.NS", "INDIGO.NS", "UNITEDSPIRITS.NS", "TATACOMM.NS", "BOSCHLTD.NS", "ABB.NS", "CUMMINSIND.NS", "LTTS.NS", "PERSISTENT.NS", "COFORGE.NS", "MPHASIS.NS", "HINDPETRO.NS", "GAIL.NS", "PETRONET.NS", "IGL.NS", "MGL.NS", "CONCOR.NS", "NMDC.NS", "HINDCOPPER.NS", "JINDALSTEL.NS", "ASHOKLEY.NS", "TVSMOTOR.NS", "BALKRISIND.NS", "MRF.NS", "APOLLOTYRE.NS", "EXIDEIND.NS", "AMARA.NS", "VOLTAS.NS", "BLUESTARCO.NS", "CROMPTON.NS", "DIXON.NS", "KAYNES.NS", "CGPOWER.NS", "SUZLON.NS", "BHEL.NS", "IRFC.NS", "RVNL.NS", "MAZDOCK.NS", "COCHINSHIP.NS", "HUDCO.NS", "IREDA.NS", "NBCC.NS", "PNBHOUSING.NS", "MANAPPURAM.NS", "POONAWALLA.NS", "ABCAPITAL.NS", "AUBANK.NS", "YESBANK.NS", "UNIONBANK.NS", "INDIANB.NS", "BANKINDIA.NS", "MAHABANK.NS", "CENTRALBK.NS", "IOB.NS", "UCOBANK.NS", "PSB.NS", "J&KBANK.NS", "KARURVYSYA.NS", "CUB.NS", "RBLBANK.NS", "BANDHANBNK.NS"]
PB_STOCKS = ["NUVAMA.NS", "ZYDUSLIFE.NS", "TIPSMUSIC.NS", "SHRINGARMS.NS", "MARINE.NS", "DCBBANK.NS", "SAREGAMA.NS", "ADANIPORTS.NS", "PVRINOX.NS", "TITAN.NS", "COFORGE.NS", "LAURUSLABS.NS", "KOVAI.NS", "MANOMAY.NS"]
ALL_SCAN_STOCKS = list(dict.fromkeys(FNO_STOCKS + PB_STOCKS))

# V9.7 - SECTOR MAP
SECTOR_UPSTOX_MAP = {
    "^NSEBANK": "NSE_INDEX|Nifty Bank",
    "^CNXIT": "NSE_INDEX|Nifty IT",
    "^CNXAUTO": "NSE_INDEX|Nifty Auto",
    "^CNXPHARMA": "NSE_INDEX|Nifty Pharma",
    "^CNXMETAL": "NSE_INDEX|Nifty Metal",
    "^CNXENERGY": "NSE_INDEX|Nifty Energy",
    "^CNXFMCG": "NSE_INDEX|Nifty FMCG",
    "^CNXFIN": "NSE_INDEX|Nifty Financial Services",
    "^CNXPSUBANK": "NSE_INDEX|Nifty PSU Bank",
    "^CNXREALTY": "NSE_INDEX|Nifty Realty",
    "^CNXINFRA": "NSE_INDEX|Nifty Infra",
    "^CNXMEDIA": "NSE_INDEX|Nifty Media",
    "^CNXCONSUM": "NSE_INDEX|Nifty Consumption",
    "^CNXHEALTH": "NSE_INDEX|Nifty Healthcare Index",
    "^CNXDEFENCE": "NSE_INDEX|Nifty India Defence",
    "^NSEI": "NSE_INDEX|Nifty 50",
}
SECTOR_DISPLAY = {
    "^NSEBANK": "BANK", "^CNXIT": "IT", "^CNXAUTO": "AUTO", "^CNXPHARMA": "PHARMA",
    "^CNXMETAL": "METAL", "^CNXENERGY": "ENERGY", "^CNXFMCG": "FMCG",
    "^CNXFIN": "FINANCIAL", "^CNXPSUBANK": "PSU BANK", "^CNXREALTY": "REALTY",
    "^CNXINFRA": "INFRA", "^CNXMEDIA": "MEDIA", "^CNXCONSUM": "CONSUMPTION",
    "^CNXHEALTH": "HEALTHCARE", "^CNXDEFENCE": "DEFENCE", "^NSEI": "NIFTY",
}
SECTOR_MAP = {}
def _build_sector_map():
    m = {}
    bank = ["HDFCBANK", "ICICIBANK", "SBIN", "AXISBANK", "KOTAKBANK", "INDUSINDBK", "FEDERALBNK", "IDFCFIRSTB", "AUBANK", "YESBANK", "BANDHANBNK", "RBLBANK", "DCBBANK", "J&KBANK", "KARURVYSYA", "CUB"]
    psu_bank = ["CANBK", "PNB", "BANKBARODA", "UNIONBANK", "INDIANB", "BANKINDIA", "MAHABANK", "CENTRALBK", "IOB", "UCOBANK", "PSB"]
    fin = ["BAJFINANCE", "BAJAJFINSV", "SHRIRAMFIN", "MUTHOOTFIN", "CHOLAFIN", "RECLTD", "PFC", "MANAPPURAM", "POONAWALLA", "ABCAPITAL", "PNBHOUSING", "HDFCLIFE", "SBILIFE", "ICICIPRULI", "LICI", "JIOFIN", "NUVAMA"]
    it = ["TCS", "INFY", "WIPRO", "TECHM", "HCLTECH", "LTIM", "LTTS", "PERSISTENT", "COFORGE", "MPHASIS"]
    auto = ["MARUTI", "M&M", "EICHERMOT", "HEROMOTOCO", "BAJAJ-AUTO", "TATAMOTORS", "TVSMOTOR", "ASHOKLEY", "BALKRISIND", "MRF", "APOLLOTYRE", "EXIDEIND", "AMARA", "BOSCHLTD"]
    pharma = ["SUNPHARMA", "CIPLA", "DIVISLAB", "DRREDDY", "ALKEM", "TORNTPHARM", "AUROPHARMA", "LUPIN", "BIOCON", "ZYDUSLIFE", "LAURUSLABS"]
    metal = ["TATASTEEL", "JSWSTEEL", "HINDALCO", "VEDL", "SAIL", "NMDC", "HINDCOPPER", "JINDALSTEL"]
    energy = ["RELIANCE", "NTPC", "POWERGRID", "ONGC", "COALINDIA", "BPCL", "HINDPETRO", "GAIL", "PETRONET", "IGL", "MGL", "NHPC", "TATAPOWER", "IREDA"]
    fmcg = ["ITC", "HINDUNILVR", "ASIANPAINT", "NESTLEIND", "BRITANNIA", "TATACONSUM", "COLPAL", "DABUR", "MARICO", "GODREJCP", "UBL", "UNITEDSPIRITS", "PAGE"]
    infra = ["LT", "SIEMENS", "HAVELLS", "BEL", "HAL", "IRCTC", "ADANIPORTS", "GRASIM", "ULTRACEMCO", "AMBUJACEM", "ACC", "CONCOR", "IRFC", "RVNL", "MAZDOCK", "COCHINSHIP", "HUDCO", "NBCC", "BHEL", "SUZLON", "CGPOWER", "CUMMINSIND", "ABB", "DIXON", "KAYNES", "VOLTAS", "BLUESTARCO", "CROMPTON"]
    realty = ["DLF", "PURVA"]
    defence = ["BEL", "HAL", "MAZDOCK", "COCHINSHIP"]
    consumption = ["TITAN", "DMART", "TRENT", "ETERNAL", "PAYTM", "NYKAA", "INDIGO", "PVRINOX", "TATACOMM", "BHARTIARTL"]
    chem = ["TATACHEM", "UPL", "SRF", "PIIND", "PIDILITIND"]
    groups = [(bank, "^NSEBANK"), (psu_bank, "^CNXPSUBANK"), (fin, "^CNXFIN"), (it, "^CNXIT"), (auto, "^CNXAUTO"), (pharma, "^CNXPHARMA"), (metal, "^CNXMETAL"), (energy, "^CNXENERGY"), (fmcg, "^CNXFMCG"), (infra, "^CNXINFRA"), (realty, "^CNXREALTY"), (defence, "^CNXDEFENCE"), (consumption, "^CNXCONSUM"), (chem, "^CNXENERGY")]
    for lst, sec in groups:
        for s in lst:
            m[s + ".NS"] = sec
    for s in ["TIPSMUSIC", "SHRINGARMS", "MARINE", "SAREGAMA", "KOVAI", "MANOMAY"]:
        m[s + ".NS"] = "^NSEI"
    return m
SECTOR_MAP = _build_sector_map()

def get_regime_params(regime, run_type):
    if regime == "STRONG BULL":
        return {"sector_buy_min": 60, "sector_sell_max": 999, "avwp_tol": 0.015, "max_sl": 1.2 if run_type == "BTST" else 0.9, "smart_sl_pct": 0.012 if run_type == "BTST" else 0.009, "rsi_buy": (50, 70), "rsi_sell": (999, 999), "allow_buy": True, "allow_sell": False, "btst_need_full": False}
    if regime == "STRONG BEAR":
        return {"sector_buy_min": 999, "sector_sell_max": 50, "avwp_tol": 0.015, "max_sl": 1.2 if run_type == "BTST" else 0.9, "smart_sl_pct": 0.012 if run_type == "BTST" else 0.009, "rsi_buy": (999, 999), "rsi_sell": (30, 50), "allow_buy": False, "allow_sell": True, "btst_need_full": False}
    if regime == "SIDEWAYS":
        return {"sector_buy_min": 55, "sector_sell_max": 45, "avwp_tol": 0.004, "max_sl": 0.8 if run_type == "BTST" else 0.6, "smart_sl_pct": 0.008 if run_type == "BTST" else 0.006, "rsi_buy": (0, 40), "rsi_sell": (60, 100), "allow_buy": True, "allow_sell": True, "btst_need_full": True}
    return {"sector_buy_min": 58, "sector_sell_max": 48, "avwp_tol": 0.008, "max_sl": 1.8 if run_type == "BTST" else 1.5, "smart_sl_pct": 0.012 if run_type == "BTST" else 0.010, "rsi_buy": (45, 65), "rsi_sell": (35, 55), "allow_buy": True, "allow_sell": True, "btst_need_full": False}

def send_tg(msg):
    if not BOT_TOKEN:
        print("No BOT_TOKEN")
        return
    for cid in ALL_IDS:
        try:
            r = requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", json={"chat_id": cid, "text": msg, "parse_mode": "HTML"}, timeout=20)
            print(f"Telegram to {cid} {r.status_code}")
            if r.status_code != 200:
                print(f"Telegram error {cid}: {r.text[:500]}")
                r2 = requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", json={"chat_id": cid, "text": msg}, timeout=20)
                print(f"Telegram retry plain to {cid} {r2.status_code}")
        except Exception as e:
            print(f"TG fail {cid} {e}")

def get_data(sym, period="3mo", interval="1d"):
    if UPSTOX_ENABLED and not sym.startswith("^"):
        try:
            mp = {"1d": ("day", 365), "1wk": ("week", 730), "1mo": ("month", 1825), "1h": ("1hour", 30), "15m": ("15minute", 5), "30m": ("30minute", 5)}
            ui, db = mp.get(interval, ("day", 365))
            df_up = get_upstox_candles(sym, ui, db)
            if df_up is not None and len(df_up) >= 20:
                try:
                    live = upstox_live_price(to_upstox_key(sym))
                    if live and live > 0:
                        old = float(df_up['Close'].iloc[-1])
                        if abs(live - old) / old * 100 < 5:
                            df_up.loc[df_up.index[-1], 'Close'] = live
                except Exception:
                    pass
                return df_up
        except Exception as e:
            print(f"Upstox get_data fail {sym} {e}")
    try:
        ticker = sym if sym.startswith("^") else YAHOO_MAP.get(sym.replace(".NS", ""), sym.replace(".NS", "")) + ".NS"
        df = yf.download(ticker, period=period, interval=interval, progress=False, auto_adjust=True, threads=False, timeout=25)
        if df is None or df.empty:
            return None
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = [c[0] for c in df.columns]
        return df
    except Exception:
        return None

def get_data_tf(sym, interval="1wk"):
    if interval == "1wk":
        return get_data(sym, period="2y", interval="1wk")
    if interval == "1mo":
        return get_data(sym, period="5y", interval="1mo")
    if interval == "1h":
        return get_data(sym, period="1mo", interval="1h")
    if interval == "15m":
        return get_data(sym, period="5d", interval="15m")
    if interval == "1d":
        return get_data(sym, period="2y", interval="1d")
    return get_data(sym, period="3mo", interval=interval)

def ema(s, n):
    return s.ewm(span=n, adjust=False).mean()
def rsi_calc(s, n=14):
    d = s.diff()
    g = d.clip(lower=0)
    l = -d.clip(upper=0)
    ag = g.ewm(alpha=1 / n, adjust=False).mean()
    al = l.ewm(alpha=1 / n, adjust=False).mean()
    return 100 - (100 / (1 + (ag / (al + 1e-9))))
def atr_calc(df, n=14):
    h = df['High']
    l = df['Low']
    c = df['Close']
    pc = c.shift(1)
    tr = pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()
def adx_calc(df, n=14):
    h = df['High']
    l = df['Low']
    c = df['Close']
    up = h.diff()
    dn = -l.diff()
    pm = np.where((up > dn) & (up > 0), up, 0)
    mm = np.where((dn > up) & (dn > 0), dn, 0)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / n, adjust=False).mean()
    pdm = pd.Series(pm, index=df.index).ewm(alpha=1 / n, adjust=False).mean()
    mdm = pd.Series(mm, index=df.index).ewm(alpha=1 / n, adjust=False).mean()
    pdi = 100 * pdm / (atr + 1e-9)
    mdi = 100 * mdm / (atr + 1e-9)
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi + 1e-9)
    return dx.ewm(alpha=1 / n, adjust=False).mean(), pdi, mdi
def safe_float(x, default=0.0):
    try:
        if x is None or (isinstance(x, float) and np.isnan(x)):
            return default
        return float(x)
    except Exception:
        return default

# V9.7 - SECTOR REGIME
_SECTOR_REGIME_CACHE = {}
def get_sector_regime(sec_ticker):
    if sec_ticker in _SECTOR_REGIME_CACHE:
        return _SECTOR_REGIME_CACHE[sec_ticker]
    default = {"regime": "UNKNOWN", "rsi": 0, "adx": 0, "price": 0, "ema20": 0, "ema50": 0}
    if not sec_ticker:
        _SECTOR_REGIME_CACHE[sec_ticker] = default
        return default
    try:
        df = get_data(sec_ticker, period="3mo", interval="1d")
        if df is None or len(df) < 30:
            _SECTOR_REGIME_CACHE[sec_ticker] = default
            return default
        close = df['Close']
        e20 = float(ema(close, 20).iloc[-1])
        e50 = float(ema(close, 50).iloc[-1])
        adx, _, _ = adx_calc(df)
        adx_v = float(adx.iloc[-1])
        rsi_v = float(rsi_calc(close).iloc[-1])
        last = float(close.iloc[-1])
        if UPSTOX_ENABLED and sec_ticker in SECTOR_UPSTOX_MAP:
            lp = upstox_live_price(SECTOR_UPSTOX_MAP[sec_ticker])
            if lp and lp > 0:
                last = lp
        if last > e20 and last > e50 and adx_v > 25:
            regime = "STRONG BULL"
        elif last < e20 and last < e50 and adx_v > 25:
            regime = "STRONG BEAR"
        elif adx_v < 22:
            regime = "SIDEWAYS"
        elif last > e20 and last > e50:
            regime = "BULL"
        elif last < e20 and last < e50:
            regime = "BEAR"
        else:
            regime = "TRANSITION"
        out = {"regime": regime, "rsi": round(rsi_v, 1), "adx": round(adx_v, 1), "price": round(last, 1), "ema20": round(e20, 1), "ema50": round(e50, 1)}
        _SECTOR_REGIME_CACHE[sec_ticker] = out
        print(f"V9.7 SECTOR {SECTOR_DISPLAY.get(sec_ticker, sec_ticker)} Regime {regime} RSI {rsi_v:.1f} ADX {adx_v:.1f} Price {last:.1f} vs EMA20 {e20:.1f}")
        return out
    except Exception as e:
        print(f"Sector regime err {sec_ticker} {e}")
        _SECTOR_REGIME_CACHE[sec_ticker] = default
        return default

def get_sector_rsi(sec):
    info = get_sector_regime(sec)
    return info.get("rsi", 0)
    def chartink_filter(sym, df_daily):
    try:
        if df_daily is None or len(df_daily) < 60:
            return False, {"reason": "Data kam"}
        close = df_daily['Close']
        last = safe_float(close.iloc[-1])
        open_p = safe_float(df_daily['Open'].iloc[-1])
        vol = safe_float(df_daily['Volume'].iloc[-1])
        if not (last > open_p):
            return False, {"reason": "Red Day"}
        if not (vol > 100000):
            return False, {"reason": "Vol kam"}
        sma50 = safe_float(close.rolling(50).mean().iloc[-1], 0)
        if not (last > sma50):
            return False, {"reason": "Below SMA50"}
        atr1 = safe_float(atr_calc(df_daily, n=1).iloc[-1], 0)
        hl2 = (safe_float(df_daily['High'].iloc[-1]) + safe_float(df_daily['Low'].iloc[-1])) / 2
        st_lower = hl2 - 2 * atr1
        if not (last > st_lower):
            return False, {"reason": "Supertrend DOWN"}
        mo = get_data(sym, period="5y", interval="1mo")
        if mo is None or len(mo) < 15:
            return False, {"reason": "Monthly data nahi"}
        m_rsi = safe_float(rsi_calc(mo['Close']).iloc[-1], 0)
        if not (m_rsi > 60):
            return False, {"reason": f"Monthly RSI {m_rsi:.1f} below 60"}
        d_rsi = safe_float(rsi_calc(close).iloc[-1], 50)
        p_rsi = safe_float(rsi_calc(close.iloc[:-1]).iloc[-1], 50) if len(close) > 20 else d_rsi
        if not (d_rsi >= p_rsi):
            return False, {"reason": "Daily RSI gir raha"}
        return True, {"sma50": round(sma50, 2), "monthly_rsi": round(m_rsi, 1), "daily_rsi": round(d_rsi, 1), "st_lower": round(st_lower, 2)}
    except Exception as e:
        print(f"Chartink Filter err {sym} {e}")
        return False, {"reason": str(e)}

def ichimoku_daily_check(sym, df_daily):
    try:
        if df_daily is None or len(df_daily) < 60:
            return True, True, False, 0, 0
        high = df_daily['High']
        low = df_daily['Low']
        close = df_daily['Close']
        last = float(close.iloc[-1])
        tenkan = (high.rolling(9).max() + low.rolling(9).min()) / 2
        kijun = (high.rolling(26).max() + low.rolling(26).min()) / 2
        senkou_a = ((tenkan + kijun) / 2).shift(26)
        senkou_b = ((high.rolling(52).max() + low.rolling(52).min()) / 2).shift(26)
        a = float(senkou_a.iloc[-1])
        b = float(senkou_b.iloc[-1])
        if pd.isna(a) or pd.isna(b):
            return True, True, False, 0, 0
        cloud_top = max(a, b)
        cloud_bottom = min(a, b)
        if last > cloud_top:
            return True, False, False, round(cloud_top, 2), round(cloud_bottom, 2)
        if last < cloud_bottom:
            return False, True, False, round(cloud_top, 2), round(cloud_bottom, 2)
        return True, True, True, round(cloud_top, 2), round(cloud_bottom, 2)
    except Exception as e:
        print(f"Ichimoku err {sym} {e}")
        return True, True, False, 0, 0

def get_support_zone(df, entry):
    try:
        if df is None or len(df) < 10:
            return round(entry * 0.99, 2), round(entry * 1.0, 2), round(entry * 0.995, 2)
        lows = df['Low'].iloc[-10:]
        sup_low = float(lows.min())
        sup_high = float(df['Low'].iloc[-1])
        z_low = round(sup_low * 0.996, 2)
        z_high = round(max(sup_high, sup_low * 1.008), 2)
        mid = round((z_low + z_high) / 2, 2)
        return z_low, z_high, mid
    except Exception:
        return round(entry * 0.99, 2), round(entry, 2), round(entry * 0.995, 2)

def detect_sweep_entry(df, direction="BUY"):
    try:
        if df is None or len(df) < 5:
            return False, 0, ""
        last_close = float(df['Close'].iloc[-1])
        last_low = float(df['Low'].iloc[-1])
        last_high = float(df['High'].iloc[-1])
        prev_low = float(df['Low'].iloc[-2])
        prev_high = float(df['High'].iloc[-2])
        prev2_low = float(df['Low'].iloc[-3])
        prev2_high = float(df['High'].iloc[-3])
        if direction == "BUY":
            swept = last_low < min(prev_low, prev2_low) * 0.999
            reclaimed = last_close > min(prev_low, prev2_low)
            if swept and reclaimed:
                return True, round(last_low, 2), f"Sweep Low {last_low:.0f} -> Reclaim {last_close:.0f} - Big Players ka SL kha ke wapas"
            prev_low_val = float(df['Low'].iloc[-2])
            if prev_low_val < prev2_low * 0.999 and last_close > prev2_low:
                return True, round(prev_low_val, 2), f"Kal Sweep Low {prev_low_val:.0f} -> Aaj Reclaim {last_close:.0f}"
            return False, 0, ""
        else:
            swept = last_high > max(prev_high, prev2_high) * 1.001
            reclaimed = last_close < max(prev_high, prev2_high)
            if swept and reclaimed:
                return True, round(last_high, 2), f"Sweep High {last_high:.0f} -> Reclaim Neeche {last_close:.0f}"
            return False, 0, ""
    except Exception:
        return False, 0, ""

def anti_hunt_offset(entry):
    try:
        h = abs(hash(str(round(entry, 2)))) % 25
        return 0.13 + (h / 100.0)
    except Exception:
        return 0.23

def make_smart_sl_v96(entry, sup_zone_low, sup_zone_high, res, atr, direction, run_type, avwp, swing_low, max_sl_pct, sweep_low=0, sweep_high=0):
    try:
        offset_pct = anti_hunt_offset(entry) / 100.0
        buffer_pct = 0.0035
        if direction == "BUY":
            cands = []
            if sweep_low and sweep_low > 0:
                cands.append(sweep_low * (1 - buffer_pct - offset_pct * 0.5))
            if sup_zone_low and sup_zone_low > 0:
                cands.append(sup_zone_low * (1 - buffer_pct - offset_pct))
            if swing_low and swing_low > 0:
                cands.append(swing_low * (1 - buffer_pct - offset_pct))
            if avwp and avwp > 0:
                cands.append(avwp * (1 - buffer_pct - offset_pct))
            if atr and atr > 0:
                cands.append(entry - atr * 1.2)
            cap_sl = entry * (1 - max_sl_pct / 100.0)
            if not cands:
                cands.append(entry * (1 - 0.01))
            raw_sl = min(cands)
            sl = max(raw_sl, cap_sl)
            sl = round(sl, 2)
            if sl % 1 == 0:
                sl -= 0.37
            elif abs(sl - round(sl)) < 0.05:
                sl -= 0.23
            risk = entry - sl
            if risk <= 0:
                risk = round(entry * 0.008, 2)
                sl = round(entry - risk, 2)
            entry_low = round(min(entry, sup_zone_high * 1.002), 2) if sup_zone_high else round(entry * 0.995, 2)
            entry_high = round(entry, 2)
            if sweep_low and sweep_low > 0:
                entry_low = round(sweep_low * 1.002, 2)
                entry_high = round(max(entry, sweep_low * 1.01), 2)
            return {"entry_low": entry_low, "entry_high": entry_high, "sl": sl, "t1": round(entry + risk * 1.5, 2), "t2": round(entry + risk * 2.5, 2), "risk": round(risk, 2), "sl_pct": round(risk / entry * 100, 2), "sl_reason": "Anti-Hunt: Sweep/Support/AVWP - Buffer + Offset + Cap"}
        else:
            cands = []
            if sweep_high and sweep_high > 0:
                cands.append(sweep_high * (1 + buffer_pct + offset_pct * 0.5))
            if res and res > 0:
                cands.append(res * (1 + buffer_pct + offset_pct))
            if atr and atr > 0:
                cands.append(entry + atr * 1.2)
            cap_sl = entry * (1 + max_sl_pct / 100.0)
            if not cands:
                cands.append(entry * (1 + 0.01))
            raw_sl = max(cands)
            sl = min(raw_sl, cap_sl)
            sl = round(sl, 2)
            if sl % 1 == 0:
                sl += 0.37
            elif abs(sl - round(sl)) < 0.05:
                sl += 0.23
            risk = sl - entry
            if risk <= 0:
                risk = round(entry * 0.008, 2)
                sl = round(entry + risk, 2)
            entry_low = round(entry * 0.995, 2)
            entry_high = round(entry, 2)
            if sweep_high and sweep_high > 0:
                entry_low = round(min(entry, sweep_high * 0.99), 2)
                entry_high = round(sweep_high * 0.998, 2)
            return {"entry_low": entry_low, "entry_high": entry_high, "sl": sl, "t1": round(entry - risk * 1.5, 2), "t2": round(entry - risk * 2.5, 2), "risk": round(risk, 2), "sl_pct": round(risk / entry * 100, 2), "sl_reason": "Anti-Hunt SELL: Sweep/Resistance + Buffer + Cap"}
    except Exception as e:
        print(f"V9.7 SL err {e}")
        sl = round(entry * 0.99, 2) if direction == "BUY" else round(entry * 1.01, 2)
        risk = abs(entry - sl)
        return {"entry_low": round(entry * 0.995, 2), "entry_high": round(entry, 2), "sl": sl, "t1": round(entry + risk * 1.5, 2) if direction == "BUY" else round(entry - risk * 1.5, 2), "t2": round(entry + risk * 2.5, 2) if direction == "BUY" else round(entry - risk * 2.5, 2), "risk": round(risk, 2), "sl_pct": 1.0, "sl_reason": "Fallback"}

def is_pb_ck_pullback(df, sym="", direction="BUY"):
    try:
        if df is None or len(df) < 220:
            return False
        close = df['Close']
        e20 = safe_float(ema(close, 20).iloc[-1])
        e50 = safe_float(ema(close, 50).iloc[-1])
        e200 = safe_float(ema(close, 200).iloc[-1])
        c = safe_float(close.iloc[-1])
        l = safe_float(df['Low'].iloc[-1])
        o = safe_float(df['Open'].iloc[-1])
        rsi_d = safe_float(rsi_calc(close).iloc[-1])
        vol_ema20 = safe_float(df['Volume'].ewm(span=20, adjust=False).mean().iloc[-1])
        if not (c > 100 and vol_ema20 > 300000):
            return False
        if direction == "BUY":
            return bool(e20 > e50 and c > e200 and l <= e20 * 1.03 and c >= e20 * 0.97 and c <= e20 * 1.02 and c > o and 42 <= rsi_d <= 63)
        else:
            h = safe_float(df['High'].iloc[-1])
            return bool(e20 < e50 and c < e200 and h >= e20 * 0.97 and c <= e20 * 1.03 and c >= e20 * 0.98 and c < o and 37 <= rsi_d <= 58)
    except Exception:
        return False

def _get_swing_lows(df, left=5, right=5):
    lows = []
    try:
        for i in range(left, len(df) - right):
            w = df['Low'].iloc[i - left:i + right + 1]
            if df['Low'].iloc[i] == w.min():
                lows.append((df.index[i], safe_float(df['Low'].iloc[i])))
    except Exception:
        pass
    return lows

def _anchored_vwap(df, anchor_idx):
    try:
        sub = df.iloc[anchor_idx:].copy()
        tp = (sub['High'] + sub['Low'] + sub['Close']) / 3
        pv = (tp * sub['Volume']).cumsum()
        vv = sub['Volume'].cumsum().replace(0, np.nan)
        return safe_float((pv / vv).iloc[-1])
    except Exception:
        return 0

def bala_day_15m_check(sym):
    try:
        df_15 = get_data_tf(sym, interval="15m")
        if df_15 is None or len(df_15) < 60:
            return None
        swings = _get_swing_lows(df_15, 5, 5)
        if len(swings) < 2:
            return None
        idx = df_15.index.get_loc(swings[-1][0])
        avwp = _anchored_vwap(df_15, idx)
        if avwp <= 0:
            return None
        price = safe_float(df_15['Close'].iloc[-1])
        swing_low = swings[-1][1]
        if abs(price - avwp) / avwp <= 0.004 and price >= avwp:
            sl = round(swing_low * 0.996, 2)
            if sl % 1 == 0:
                sl -= 0.37
            risk = price - sl
            if risk <= 0:
                return None
            return {"type": "DAY", "avwp": round(avwp, 2), "price": round(price, 2), "sl_avwp": sl, "swing_low": swing_low, "t1": round(price + risk * 1.5, 2), "t2": round(price + risk * 2.5, 2)}
        return None
    except Exception:
        return None

def bala_btst_1h_check(sym, regime="STRONG BULL"):
    try:
        df_1h = get_data_tf(sym, interval="1h")
        if df_1h is None or len(df_1h) < 60:
            return {"btst_valid": True, "reason": "No 1H data - allow", "avwp": 0}
        swings = _get_swing_lows(df_1h, 5, 5)
        if len(swings) < 2:
            return {"btst_valid": True, "reason": "No swing - allow", "avwp": 0}
        idx = df_1h.index.get_loc(swings[-1][0])
        avwp = _anchored_vwap(df_1h, idx)
        if avwp <= 0:
            return {"btst_valid": True, "reason": "No AVWP", "avwp": 0}
        price = safe_float(df_1h['Close'].iloc[-1])
        swing_low = swings[-1][1]
        sl = round(swing_low * 0.996, 2)
        if sl % 1 == 0:
            sl -= 0.37
        tol = get_regime_params(regime, "BTST")["avwp_tol"]
        if regime == "STRONG BEAR":
            if price < avwp and abs(price - avwp) / avwp <= max(tol, 0.015):
                return {"btst_valid": True, "avwp": round(avwp, 2), "close": round(price, 2), "sl_avwp": sl, "swing_low": swing_low}
            if price <= avwp * 1.005:
                return {"btst_valid": True, "avwp": round(avwp, 2), "close": round(price, 2), "sl_avwp": sl, "swing_low": swing_low}
            return {"btst_valid": False, "avwp": round(avwp, 2), "close": round(price, 2), "sl_avwp": sl, "reason": "Bear BTST: Close above 1H AVWP - SKIP"}
        else:
            if price > avwp and abs(price - avwp) / avwp <= max(tol, 0.015):
                return {"btst_valid": True, "avwp": round(avwp, 2), "close": round(price, 2), "sl_avwp": sl, "swing_low": swing_low}
            if regime in ["STRONG BULL", "TRANSITION", "VOLATILE"] and price > avwp:
                return {"btst_valid": True, "avwp": round(avwp, 2), "close": round(price, 2), "sl_avwp": sl, "swing_low": swing_low}
            if regime == "SIDEWAYS" and price > avwp and abs(price - avwp) / avwp <= tol:
                return {"btst_valid": True, "avwp": round(avwp, 2), "close": round(price, 2), "sl_avwp": sl, "swing_low": swing_low}
            return {"btst_valid": False, "avwp": round(avwp, 2), "close": round(price, 2), "sl_avwp": sl, "reason": "Close below 1H AVWP - SKIP BTST"}
    except Exception as e:
        return {"btst_valid": True, "reason": str(e), "avwp": 0}

def bala_full_check(sym, df_daily, regime="STRONG BULL"):
    try:
        if df_daily is None or len(df_daily) < 220:
            return None
        df = df_daily.copy()
        close = df['Close']
        e20 = safe_float(ema(close, 20).iloc[-1])
        e50 = safe_float(ema(close, 50).iloc[-1])
        e200 = safe_float(ema(close, 200).iloc[-1])
        e400 = safe_float(ema(close, 400).iloc[-1])
        c = safe_float(close.iloc[-1])
        l = safe_float(df['Low'].iloc[-1])
        o = safe_float(df['Open'].iloc[-1])
        rsi_d = safe_float(rsi_calc(close).iloc[-1])
        vol_ema20 = safe_float(df['Volume'].ewm(span=20, adjust=False).mean().iloc[-1])
        if not (e20 > e50 and c > e200 and l <= e20 * 1.03 and c >= e20 * 0.97 and c <= e20 * 1.04 and c > o and c > 100 and 42 <= rsi_d <= 63 and vol_ema20 > 300000):
            return None
        mo = get_data_tf(sym, interval="1mo")
        if mo is None or len(mo) < 15:
            return None
        if not (safe_float(rsi_calc(mo['Close']).iloc[-1]) > 60):
            return None
        wk = get_data_tf(sym, interval="1wk")
        if wk is None or len(wk) < 50:
            return None
        w200 = safe_float(ema(wk['Close'], 200).iloc[-1])
        w400 = safe_float(ema(wk['Close'], 400).iloc[-1])
        if np.isnan(w400) or w400 == 0:
            w400 = safe_float(ema(wk['Close'], 100).iloc[-1])
        if not (e200 >= e400 and w200 >= w400):
            return None
        bt = bala_btst_1h_check(sym, regime)
        if not bt.get("btst_valid"):
            return None
        df_1h = get_data_tf(sym, interval="1h")
        if df_1h is None:
            return None
        price_1h = safe_float(df_1h['Close'].iloc[-1])
        avwp = bt.get("avwp", 0)
        if avwp > 0 and abs(price_1h - avwp) / avwp > max(get_regime_params(regime, "BTST")["avwp_tol"], 0.015) and regime == "SIDEWAYS":
            return None
        return {"avwp": avwp, "sl_avwp": bt.get("sl_avwp", 0), "rsi_d": round(rsi_d, 1), "rsi_m": round(safe_float(rsi_calc(mo['Close']).iloc[-1]), 1)}
    except Exception:
        return None

def detect_regime_and_choppy():
    nifty = get_data("^NSEI", period="3mo", interval="1d")
    bank = get_data("^NSEBANK", period="3mo", interval="1d")
    vix = get_data("^INDIAVIX", period="1mo", interval="1d")
    if nifty is None:
        return "TRANSITION", 0, 0, 0, "Nifty data fail", False, "Yahoo"
    close = nifty['Close']
    ema20 = ema(close, 20)
    ema50 = ema(close, 50)
    adx, _, _ = adx_calc(nifty)
    last = float(close.iloc[-1])
    e20 = float(ema20.iloc[-1])
    e50 = float(ema50.iloc[-1])
    adx_v = float(adx.iloc[-1])
    vix_v = float(vix['Close'].iloc[-1]) if vix is not None else 14
    vix_prev = float(vix['Close'].iloc[-2]) if vix is not None and len(vix) > 1 else vix_v
    vix_jump = (vix_v - vix_prev) / vix_prev * 100 if vix_prev else 0
    data_source = "Yahoo (Delayed)"
    if UPSTOX_ENABLED:
        ln = upstox_live_price("NSE_INDEX|Nifty 50")
        lv = upstox_live_price("NSE_INDEX|India VIX")
        if ln:
            last = ln
            data_source = "Upstox Live"
        if lv:
            vix_v = lv
            data_source = "Upstox Live"
    rng = (float(nifty['High'].iloc[-5:].max()) - float(nifty['Low'].iloc[-5:].min())) / last * 100
    choppy_score = 0
    reasons = []
    if adx_v < 18:
        choppy_score += 1
        reasons.append(f"ADX {adx_v:.1f} Weak")
    if vix_v > 17 or vix_jump > 10:
        choppy_score += 1
        reasons.append(f"VIX {vix_v:.1f} High")
    if rng < 1.2:
        choppy_score += 1
        reasons.append(f"Range5D {rng:.2f}% Small")
    if bank is not None:
        bclose = bank['Close']
        bema20 = ema(bclose, 20)
        if (last > e20) != (float(bclose.iloc[-1]) > float(bema20.iloc[-1])):
            choppy_score += 1
            reasons.append("Nifty vs Bank Disagree")
    if abs(last - e20) / last * 100 < 0.3 and adx_v < 20:
        choppy_score += 1
        reasons.append("Near EMA20 + Weak ADX")
    is_choppy = choppy_score >= 3
    if is_choppy:
        regime = "CHOPPY - NO TRADE"
    elif last > e20 and last > e50 and adx_v > 25:
        regime = "STRONG BULL"
    elif last < e20 and last < e50 and adx_v > 25:
        regime = "STRONG BEAR"
    elif adx_v < 22:
        regime = "SIDEWAYS"
    elif vix_v > 17:
        regime = "VOLATILE"
    else:
        regime = "TRANSITION"
    info = f"Nifty {last:.1f} | EMA20 {e20:.1f} EMA50 {e50:.1f} | ADX {adx_v:.1f} | VIX {vix_v:.1f} | Range5D {rng:.2f}% | Choppy {choppy_score}/5 | Data: {data_source}"
    return regime, adx_v, vix_v, last, info, is_choppy, data_source
    def scan_stocks(regime, run_type, b_tier=False):
    results = []
    params = get_regime_params(regime, run_type)
    if b_tier:
        params = dict(params)
        if params["sector_buy_min"] < 900:
            params["sector_buy_min"] -= 5
        if params["sector_sell_max"] < 900:
            params["sector_sell_max"] += 5
        params["max_sl"] = 2.0
        params["smart_sl_pct"] = 0.015
        print(f"V9.7 B-TIER Scan {regime} {run_type}: SectorBuyMin {params['sector_buy_min']} MaxSL {params['max_sl']}% Qty 50 pct")
    else:
        print(f"V9.7 A-TIER Scan {regime} {run_type}: SectorBuyMin {params['sector_buy_min']} MaxSL {params['max_sl']}%")
    for sym in ALL_SCAN_STOCKS:
        try:
            df = get_data(sym, period="3mo", interval="1d")
            if df is None or len(df) < 60:
                continue
            close = df['Close']
            high = df['High']
            low = df['Low']
            last = float(close.iloc[-1])
            prev = float(close.iloc[-2])
            e20 = float(ema(close, 20).iloc[-1])
            e50 = float(ema(close, 50).iloc[-1])
            rsi = float(rsi_calc(close).iloc[-1])
            atr = float(atr_calc(df).iloc[-1])
            adx, _, _ = adx_calc(df)
            adx_v = float(adx.iloc[-1])
            prev_high = float(high.iloc[-2])
            prev_low = float(low.iloc[-2])
            sup = prev_low
            res = prev_high
            live_price = None
            if UPSTOX_ENABLED:
                live_price = upstox_live_price(to_upstox_key(sym))
                if live_price:
                    last = live_price
            rng_pct = (res - sup) / last * 100 if last else 0
            day_move = abs(last - prev) / prev * 100
            if run_type == "MORNING" and day_move > 2.5:
                continue
            if run_type == "MORNING" and rsi > 72 and regime != "STRONG BEAR":
                continue
            ichi_buy, ichi_sell, in_cloud, cloud_top, cloud_bottom = ichimoku_daily_check(sym, df)
            sup_z_low, sup_z_high, sup_z_mid = get_support_zone(df, last)
            res_z_low = round(res * 0.995, 2)
            res_z_high = round(res * 1.005, 2)
            sec_ticker = SECTOR_MAP.get(sym, "^NSEI")
            sec_info = get_sector_regime(sec_ticker)
            sector_regime = sec_info.get("regime", "UNKNOWN")
            sector_rsi = sec_info.get("rsi", 0)
            sector_name = SECTOR_DISPLAY.get(sec_ticker, sec_ticker)
            if b_tier:
                mo_bt = get_data(sym, period="5y", interval="1mo")
                m_rsi_bt = safe_float(rsi_calc(mo_bt['Close']).iloc[-1], 0) if mo_bt is not None and len(mo_bt) > 15 else 0
                sma50_bt = safe_float(close.rolling(50).mean().iloc[-1], 0)
                atr1_bt = safe_float(atr_calc(df, n=1).iloc[-1], 0)
                hl2_bt = (float(high.iloc[-1]) + float(low.iloc[-1])) / 2
                if not (last > hl2_bt - 2 * atr1_bt and last > sma50_bt and m_rsi_bt > 55):
                    continue
                chartink_info = {"monthly_rsi": round(m_rsi_bt, 1), "sma50": round(sma50_bt, 2)}
            else:
                ck_pass, chartink_info = chartink_filter(sym, df)
                if not ck_pass:
                    continue
            sector_ok = True
            is_pb_buy = False
            is_pb_sell = False
            try:
                df_long = get_data(sym, period="2y", interval="1d")
                if df_long is not None:
                    is_pb_buy = is_pb_ck_pullback(df_long, sym, "BUY")
                    is_pb_sell = is_pb_ck_pullback(df_long, sym, "SELL")
            except Exception:
                pass
            is_pb = is_pb_buy or is_pb_sell
            if sector_rsi > 75 and not is_pb_buy and regime == "STRONG BULL" and not b_tier:
                print(f"V9.7 SECTOR OVERBOUGHT SKIP {sym} - Sector {sector_name} RSI {sector_rsi:.1f} above 75, No PB")
                continue
            score = 0
            direction = None
            strategy = ""
            entry = last
            bala_data = None
            bala_avwp = False
            avwp_val = 0
            swing_low_val = 0
            if run_type == "MORNING" and regime in ["STRONG BULL", "SIDEWAYS", "TRANSITION", "VOLATILE"]:
                bd = bala_day_15m_check(sym)
                if bd:
                    bala_data = bd
                    bala_avwp = True
                    avwp_val = bd["avwp"]
                    swing_low_val = bd["swing_low"]
            if run_type == "BTST":
                bt = bala_btst_1h_check(sym, regime)
                if not bt.get("btst_valid") and not b_tier:
                    print(f"BTST SKIP {sym} - {bt.get('reason')} AVWP {bt.get('avwp')} Close {bt.get('close')}")
                    continue
                df_full = get_data(sym, period="2y", interval="1d")
                bf = bala_full_check(sym, df_full, regime) if df_full is not None else None
                if bf:
                    bala_data = bf
                    bala_avwp = True
                    avwp_val = bf["avwp"]
                    swing_low_val = 0
                elif params["btst_need_full"] and regime == "SIDEWAYS" and not b_tier:
                    print(f"BTST SKIP {sym} - Sideways needs Bala Full")
                    continue
            if regime in ["SIDEWAYS", "VOLATILE"]:
                if rng_pct < 1.2:
                    continue
                if abs(last - sup) / last * 100 < 0.8 and rsi < 40:
                    direction = "BUY"
                    strategy = "Sideways Support Buy"
                    score = 75
                    if sector_ok:
                        score += 10
                    if rsi < 35:
                        score += 5
                elif abs(last - res) / last * 100 < 0.8 and rsi > 60:
                    direction = "SELL"
                    strategy = "Sideways Resistance Sell"
                    score = 75
                    if sector_ok:
                        score += 10
                    if rsi > 65:
                        score += 5
            elif regime == "STRONG BULL":
                lo, hi = params["rsi_buy"]
                if last > e20 and last > e50 and lo < rsi < hi:
                    if last >= res * 0.995:
                        direction = "BUY"
                        strategy = "Bull Breakout"
                        score = 85
                    elif abs(last - e20) / last * 100 < 1.0:
                        direction = "BUY"
                        strategy = "Bull Pullback"
                        score = 80
            elif regime == "STRONG BEAR":
                lo, hi = params["rsi_sell"]
                if last < e20 and last < e50 and lo < rsi < hi:
                    if last <= sup * 1.005:
                        direction = "SELL"
                        strategy = "Bear Breakdown"
                        score = 85
                    elif abs(last - e20) / last * 100 < 1.0:
                        direction = "SELL"
                        strategy = "Bear Pullback"
                        score = 80
            else:
                lo, hi = params["rsi_buy"]
                if last > e20 and last > e50 and lo < rsi < hi:
                    if last >= res * 0.995:
                        direction = "BUY"
                        strategy = "Transition Breakout"
                        score = 82
                    elif abs(last - e20) / last * 100 < 1.0:
                        direction = "BUY"
                        strategy = "Transition Pullback"
                        score = 78
                lo_s, hi_s = params["rsi_sell"]
                if direction is None and last < e20 and last < e50 and lo_s < rsi < hi_s:
                    if last <= sup * 1.005:
                        direction = "SELL"
                        strategy = "Transition Breakdown"
                        score = 82
            if bala_avwp and direction is None and run_type == "MORNING":
                if last > e20 and last > e50 and params["allow_buy"]:
                    direction = "BUY"
                    strategy = "Bala AVWP Day"
                    score = 80
                elif last < e20 and last < e50 and params["allow_sell"]:
                    direction = "SELL"
                    strategy = "Bala AVWP Day Short"
                    score = 80
            if direction == "BUY" and not ichi_buy:
                print(f"V9.7 ICHIMOKU VETO BUY {sym} - Price {last:.0f} Cloud {cloud_bottom:.0f}-{cloud_top:.0f} ke NEECHE hai, BUY nahi")
                continue
            if direction == "SELL" and not ichi_sell:
                print(f"V9.7 ICHIMOKU VETO SELL {sym} - Price {last:.0f} Cloud {cloud_top:.0f} ke UPAR hai, SELL nahi")
                continue
            if in_cloud and direction:
                print(f"V9.7 ICHIMOKU IN-CLOUD {sym} - 50% Size - Cloud {cloud_bottom:.0f}-{cloud_top:.0f}")
            sector_match = False
            sector_veto_reason = ""
            if direction == "BUY":
                if sector_regime in ["STRONG BULL", "BULL"]:
                    sector_match = True
                    score += 10
                    strategy = strategy + " + Sector BULL MATCH"
                elif sector_regime in ["TRANSITION", "SIDEWAYS"]:
                    sector_match = True
                    score += 3
                    strategy = strategy + " + Sector TRANSITION"
                elif sector_regime in ["STRONG BEAR", "BEAR"]:
                    sector_veto_reason = f"Sector {sector_name} {sector_regime} hai, BUY nahi banega - Nifty BULL hai par Sector BEAR hai"
                elif sector_regime == "UNKNOWN":
                    sector_match = True
            if direction == "SELL":
                if sector_regime in ["STRONG BEAR", "BEAR"]:
                    sector_match = True
                    score += 10
                    strategy = strategy + " + Sector BEAR MATCH"
                elif sector_regime in ["TRANSITION", "SIDEWAYS"]:
                    sector_match = True
                    score += 3
                    strategy = strategy + " + Sector TRANSITION"
                elif sector_regime in ["STRONG BULL", "BULL"]:
                    sector_veto_reason = f"Sector {sector_name} {sector_regime} hai, SELL nahi banega - Sector BULL hai"
                elif sector_regime == "UNKNOWN":
                    sector_match = True
            if direction and sector_veto_reason:
                print(f"V9.7 SECTOR VETO {direction} {sym} - {sector_veto_reason} | Sector RSI {sector_rsi:.1f} | Nifty {regime}")
                continue
            if direction and sector_match:
                print(f"V9.7 SECTOR MATCH {direction} {sym} - Sector {sector_name} {sector_regime} RSI {sector_rsi:.1f} Score {score}")
            is_sweep = False
            sweep_low = 0
            sweep_high = 0
            sweep_txt = ""
            if direction:
                is_sweep, sweep_val, sweep_txt = detect_sweep_entry(df, direction)
                if direction == "BUY" and is_sweep:
                    sweep_low = sweep_val
                    score += 8
                    score = min(99, score)
                    strategy = strategy + " + SWEEP RECLAIM"
                    print(f"V9.7 SWEEP BUY {sym} {sweep_txt} Score {score}")
                if direction == "SELL" and is_sweep:
                    sweep_high = sweep_val
                    score += 8
                    score = min(99, score)
                    strategy = strategy + " + SWEEP RECLAIM"
                    print(f"V9.7 SWEEP SELL {sym} {sweep_txt} Score {score}")
            if direction == "SELL":
                atr1_g = safe_float(atr_calc(df, n=1).iloc[-1], 0)
                hl2_g = (float(high.iloc[-1]) + float(low.iloc[-1])) / 2
                if last > (hl2_g - 2 * atr1_g):
                    print(f"V9.7 SELL SKIP {sym} - Supertrend UP hai, SELL nahi banega")
                    continue
                if bala_avwp and avwp_val > 0 and last > avwp_val:
                    print(f"V9.7 SELL SKIP {sym} - Price {last:.0f} AVWP {avwp_val:.0f} se upar hai, SELL nahi")
                    continue
                if regime == "TRANSITION" and b_tier:
                    print(f"V9.7 SELL SKIP {sym} - TRANSITION + B-TIER me SELL band")
                    continue
            if direction == "BUY":
                if sector_rsi > 0 and sector_rsi < params["sector_buy_min"]:
                    print(f"V9.7 SECTOR RSI SKIP BUY {sym} - Sector {sector_name} RSI {sector_rsi:.1f} below {params['sector_buy_min']} for {regime}")
                    continue
                if not params["allow_buy"]:
                    continue
            if direction == "SELL":
                if sector_rsi > 0 and sector_rsi > params["sector_sell_max"]:
                    print(f"V9.7 SECTOR RSI SKIP SELL {sym} - Sector {sector_name} RSI {sector_rsi:.1f} above {params['sector_sell_max']} for {regime}")
                    continue
                if not params["allow_sell"]:
                    continue
            if bala_avwp and direction:
                score += 12
                score = min(95, score)
            if bala_avwp and direction and "Bala" not in strategy:
                strategy = strategy + " + Bala AVWP"
            pb_for_dir = is_pb_buy if direction == "BUY" else (is_pb_sell if direction == "SELL" else False)
            if pb_for_dir and direction:
                score += 15
                score = min(98, score)
                strategy = strategy + " + PB-EMA20 Pullback"
                print(f"V9.7 PB BONUS {sym} {direction} SectorRSI {sector_rsi:.1f} Score {score}")
            if direction:
                score += 5
                score = min(99, score)
                strategy = strategy + " + Chartink"
                if in_cloud:
                    strategy = strategy + " [Ichimoku In-Cloud 50%]"
                plan = make_smart_sl_v96(entry, sup_z_low, sup_z_high, res, atr, direction, run_type, avwp_val, swing_low_val, params["max_sl"], sweep_low=sweep_low, sweep_high=sweep_high)
                sl = plan["sl"]
                tgt = plan["t2"]
                sl_pct = plan["sl_pct"]
                if sl_pct < 0.3:
                    print(f"V9.7 SL TOO TIGHT FIX {sym} SL {sl_pct:.2f}% -> 0.5% - Anti-Hunt ke liye thoda door rakha")
                    if direction == "BUY":
                        sl = round(entry * 0.995, 2)
                        if sl % 1 == 0:
                            sl -= 0.37
                    else:
                        sl = round(entry * 1.005, 2)
                        if sl % 1 == 0:
                            sl += 0.37
                    risk_fix = abs(entry - sl)
                    plan["sl"] = sl
                    plan["sl_pct"] = round(risk_fix / entry * 100, 2)
                    plan["t1"] = round(entry + risk_fix * 1.5, 2) if direction == "BUY" else round(entry - risk_fix * 1.5, 2)
                    plan["t2"] = round(entry + risk_fix * 2.5, 2) if direction == "BUY" else round(entry - risk_fix * 2.5, 2)
                    tgt = plan["t2"]
                    sl_pct = plan["sl_pct"]
                qty = int(RISK_PER_TRADE // abs(entry - sl)) if abs(entry - sl) > 0 else 0
                if qty <= 0:
                    continue
                if "Sideways" in strategy:
                    qty = qty // 2
                if in_cloud:
                    qty = max(1, qty // 2)
                if b_tier:
                    qty = max(1, qty // 2)
                    strategy = strategy + " [B-TIER Relaxed]"
                if is_sweep:
                    qty = int(qty * 1.2)
                results.append({"sym": sym.replace(".NS", ""), "entry": round(entry, 2), "entry_low": plan["entry_low"], "entry_high": plan["entry_high"], "sl": sl, "tgt": plan["t2"], "t1": plan["t1"], "sl_pct": sl_pct, "dir": direction, "strat": strategy, "score": score, "rsi": round(rsi, 1), "sup": round(sup, 2), "res": round(res, 2), "rng": round(rng_pct, 2), "qty": qty, "src": "Upstox Live" if live_price else "Yahoo", "bala_avwp": bala_avwp, "bala_data": bala_data, "sector_rsi": round(sector_rsi, 1), "sector_regime": sector_regime, "sector_name": sector_name, "sector_match": sector_match, "is_pb": pb_for_dir, "tier": "B-TIER" if b_tier else "A-TIER", "chartink": chartink_info, "in_cloud": in_cloud, "cloud_top": cloud_top, "cloud_bottom": cloud_bottom, "sup_z_low": sup_z_low, "sup_z_high": sup_z_high, "sup_z_mid": sup_z_mid, "res_z_low": res_z_low, "res_z_high": res_z_high, "is_sweep": is_sweep, "sweep_low": sweep_low, "sweep_high": sweep_high, "sweep_txt": sweep_txt, "sl_reason": plan.get("sl_reason", "")})
        except Exception as e:
            print(f"Scan fail {sym} {e}")
            continue
    return sorted(results, key=lambda x: x['score'], reverse=True)[:MAX_TRADES]

def get_run_type(now):
    total = now.hour * 60 + now.minute
    if 580 <= total <= 610:
        return "MORNING"
    if 895 <= total <= 940:
        return "BTST"
    if 985 <= total <= 1015:
        return "EOD"
    return None

def main():
    now = datetime.now(IST)
    total = now.hour * 60 + now.minute
    run_type = get_run_type(now)
    if run_type is None:
        if total >= 870 and total < 970:
            run_type = "BTST"
        elif total >= 970:
            run_type = "EOD"
        else:
            run_type = "MORNING"
    print(f"Manual run - Treated as {run_type} at {now.strftime('%H:%M IST')} - Time guard disabled - V9.7")
    if run_type == "MORNING":
        run_label = "MORNING ENTRY - 09:45 IST"
    elif run_type == "BTST":
        run_label = "BTST - 15:00 IST - Buy Today Sell Tomorrow"
    else:
        run_label = "EOD REPORT - 16:30 IST"
    token_msg = "Upstox: OFF - Yahoo Only"
    if UPSTOX_ENABLED:
        health, days = upstox_token_health()
        token_msg = f"Upstox: {health} | Base V2 Analytical Token | Success={UPSTOX_SUCCESS_COUNT} Fail={UPSTOX_FAIL_COUNT}"
        print(token_msg)
    else:
        print("No UPSTOX_ACCESS_TOKEN - Using Yahoo only")
    load_instrument_map()
    load_nse_isin_map()
    paper_updates = []
    try:
        paper_updates = check_paper_trades()
        if paper_updates:
            print(f"Paper updates: {paper_updates}")
    except Exception as e:
        print(f"Paper check skip {e}")
    paper_txt = format_paper_updates(paper_updates)
    is_thursday = now.weekday() == 3
    print(f"V9.7 Run {run_type} {now} IST")
    regime, adx_v, vix_v, nifty_last, regime_info, is_choppy, data_src = detect_regime_and_choppy()
    print(regime_info)
    print(f"Upstox Stats after Regime: Success={UPSTOX_SUCCESS_COUNT} Fail={UPSTOX_FAIL_COUNT}")
    sector_snapshot_lines = []
    try:
        for sec_t in ["^NSEBANK", "^CNXIT", "^CNXAUTO", "^CNXPHARMA", "^CNXMETAL", "^CNXENERGY", "^CNXFMCG", "^CNXFIN", "^CNXPSUBANK"]:
            si = get_sector_regime(sec_t)
            sector_snapshot_lines.append(f"{SECTOR_DISPLAY.get(sec_t, sec_t)}: {si['regime']} RSI {si['rsi']}")
    except Exception:
        pass
    sector_snapshot_txt = " | ".join(sector_snapshot_lines) if sector_snapshot_lines else ""
    print(f"V9.7 SECTOR SNAPSHOT: {sector_snapshot_txt}")
    if is_choppy and run_type in ["MORNING", "BTST"]:
        msg = (f"🚫 <b>FNO V9.7 - NO TRADE - {run_label}</b>\n📅 {now.strftime('%d-%m-%Y %H:%M IST')}\nRegime: <b>CHOPPY - NO TRADE</b>\n{regime_info}\nSectors: {sector_snapshot_txt}\nReason: 3 plus 5 Choppy Tests True\nAction: <b>PROTECT CAPITAL - No Trade</b>\nNext Check: {'3:00 PM IST BTST' if run_type == 'MORNING' else 'Tomorrow 9:45 AM IST'}\n{paper_txt}{token_msg}")
        send_tg(msg)
        print("Choppy - No Trade")
        return
    if run_type == "EOD":
        msg = (f"📊 <b>FNO V9.7 - EOD REPORT - 16:30 IST</b>\n📅 {now.strftime('%d-%m-%Y')}\nRegime Today: <b>{regime}</b>\n{regime_info}\nSectors: {sector_snapshot_txt}\nTomorrow Plan: {'Sideways - Buy at Support / Sell at Resistance, 50 pct size' if regime == 'SIDEWAYS' else ('Bear - Sell Weak Sectors Only, No Long BTST' if regime == 'STRONG BEAR' else regime)}\nThursday Note: {'Tomorrow is Friday - No BTST Today' if is_thursday else 'BTST allowed tomorrow if not Choppy'}\nV9.7: Sector Regime MATCH + Smart SL Anti-Hunt + Sweep + Support Zone | TRANSITION SL 1.5%/2.0% | Ichimoku Soft Veto\n{paper_txt}{token_msg}\nCapital: Rs 5L Paper")
        send_tg(msg)
        print("EOD Sent")
        return
    if run_type == "BTST" and is_thursday:
        msg = (f"🚫 <b>FNO V9.7 - NO BTST - Thursday - 15:00 IST</b>\nRegime: {regime}\n{regime_info}\nSectors: {sector_snapshot_txt}\nReason: Thursday BTST = Friday Gap Risk High\nAction: Book all BTST, No new BTST\nNext: Tomorrow 9:45 AM IST\n{paper_txt}")
        send_tg(msg)
        print("Thursday No BTST")
        return
    picks = scan_stocks(regime, run_type, b_tier=False)
    print(f"Upstox Stats after A-TIER Scan: Success={UPSTOX_SUCCESS_COUNT} Fail={UPSTOX_FAIL_COUNT}")
    tier_note = "A-TIER"
    if not picks:
        print("V9.7 A-TIER 0 picks - Trying B-TIER Fallback")
        picks = scan_stocks(regime, run_type, b_tier=True)
        tier_note = "B-TIER Relaxed - 50 pct Size"
        print(f"Upstox Stats after B-TIER Scan: Success={UPSTOX_SUCCESS_COUNT} Fail={UPSTOX_FAIL_COUNT}")
    if not picks:
        msg = (f"📊 <b>FNO V9.7 - NO TRADE - {run_label}</b>\n📅 {now.strftime('%d-%m-%Y %H:%M IST')}\nRegime: <b>{regime}</b>\n{regime_info}\nSectors: {sector_snapshot_txt}\nReason: No stock passed - A-TIER and B-TIER both empty - Chartink FAIL / Ichimoku VETO / SECTOR VETO / SELL Guard / Sector Disagree / BTST below AVWP\n{paper_txt}{token_msg}\nCapital: Rs 5L Paper")
        send_tg(msg)
        print("No picks - A and B tier empty")
        return
    btst_plans = {}
    if run_type == "BTST":
        for p in picks:
            try:
                if p['dir'] == "BUY":
                    btst_plans[p['sym']] = record_btst_paper(p['sym'], p['entry'], p['sl'], p['tgt'], direction="BUY", qty=p['qty'])
                else:
                    btst_plans[p['sym']] = btst_gtt_plan(p['entry'], p['sl'], p['tgt'], direction="SELL")
            except Exception:
                pass
    lines = []
    for i, p in enumerate(picks, 1):
        emoji = "🟢" if p['dir'] == "BUY" else "🔴"
        extra = ""
        if run_type == "BTST":
            if p['dir'] == "BUY":
                extra = "\n⏰ Sell: Tomorrow 9:45 AM IST | SL: Close-Based - Exit only if 2x 15-min closes below SL"
            else:
                extra = "\n⏰ Sell BTST Short - Cover Tomorrow 9:45 AM IST - PAPER ONLY, No Real Short"
        if "Sideways" in p['strat']:
            extra += "\n⚠️ Sideways - 50 pct Size - Book at VWAP / Mid"
        paper_line = ""
        if run_type == "BTST":
            plan = btst_plans.get(p['sym'])
            if plan:
                if p['dir'] == "BUY":
                    paper_line = f"\n📝 PAPER BTST: Buy Avg {plan['entry']} | SL GTT {plan['sl_gtt']} (100 pct) | T1 GTT {plan['t1']} (50 pct) | T2 GTT {plan['t2']} (50 pct) | Qty {p['qty']} VIRTUAL - No real order"
                else:
                    paper_line = f"\n📝 PAPER: SELL BTST not tracked as Paper Long - GTT for info only: SL {plan['sl_gtt']} T1 {plan['t1']} T2 {plan['t2']}"
        bala_tag = " 🟢 BALA AVWP" if p.get("bala_avwp") else ""
        pb_tag = " 📌 PB-EMA20" if p.get("is_pb") else ""
        tier_tag = f" [{p.get('tier', 'A-TIER')}]"
        bala_line = ""
        if p.get("bala_data") and p["bala_data"].get("avwp"):
            bala_line = f"\nAVWP Rs {p['bala_data']['avwp']} | SL_AVWP Rs {p['bala_data'].get('sl_avwp', p['sl'])} Early Entry"
        sector_line = f"\n🏭 Sector: {p.get('sector_name', '-')} - {p.get('sector_regime', '-')} | Sector RSI {p.get('sector_rsi', 0)} | Nifty Regime {regime} | MATCH ✅" if p.get("sector_match") else f"\n🏭 Sector: {p.get('sector_name', '-')} - {p.get('sector_regime', '-')} | Sector RSI {p.get('sector_rsi', 0)} | Nifty Regime {regime}"
        ck = p.get("chartink", {})
        chartink_line = f"\nChartink PASS - Monthly RSI {ck.get('monthly_rsi', '-')} | SMA50 {ck.get('sma50', '-')} | Supertrend UP" if ck else ""
        ichi_line = ""
        if p.get("in_cloud"):
            ichi_line = f"\n☁️ Ichimoku In-Cloud {p.get('cloud_bottom', 0)}-{p.get('cloud_top', 0)} - 50% Size - Confusion Zone"
        else:
            ichi_line = f"\n☁️ Ichimoku Cloud {p.get('cloud_bottom', 0)}-{p.get('cloud_top', 0)} - Direction OK - Soft Veto PASS"
        sup_zone_line = f"\n🛡️ Support Zone: Rs {p.get('sup_z_low', p['sup'])} - Rs {p.get('sup_z_high', p['sup'])} | Mid Rs {p.get('sup_z_mid', p['sup'])}"
        res_zone_line = f"\n🎯 Resistance Zone: Rs {p.get('res_z_low', p['res'])} - Rs {p.get('res_z_high', p['res'])}"
        sweep_line = ""
        if p.get("is_sweep"):
            sweep_line = f"\n🧹 SWEEP ENTRY - {p.get('sweep_txt', '')} | Sweep Low Rs {p.get('sweep_low', 0)} | Entry Sweep ke paas lo - Confidence HIGH + Score +8"
        else:
            sweep_line = f"\n🧹 Sweep: Nahi bana - Normal Entry"
        t1_val = p.get("t1", round(p['entry'] + (p['tgt'] - p['entry']) * 0.5, 2))
        lines.append(f"\n{i}. {emoji} <b>{p['dir']} {p['sym']}</b> at Rs {p['entry']} [{p['src']}]{bala_tag}{pb_tag}{tier_tag}\nStrategy: {p['strat']} | Score: {p['score']}/100 | RSI {p['rsi']}{sector_line}{chartink_line}{ichi_line}{bala_line}\n{sup_zone_line}{res_zone_line}{sweep_line}\n✅ ENTRY RANGE: Rs {p.get('entry_low', p['entry'])} - Rs {p.get('entry_high', p['entry'])} - Iske bahar Chase mat karo, Zone ke andar hi lo\n🛑 SMART SL (Anti-Hunt): Rs {p['sl']} ({p['sl_pct']} pct) - {p.get('sl_reason', '')} - Exit sirf 2x 15 Min Close pe\n🎯 T1 Rs {t1_val} (1.5R - Book 50%) | 🎯 T2 Rs {p['tgt']} (2.5R - Book Baaki)\nQty: {p['qty']} (Risk Rs {abs(p['entry'] - p['sl']) * p['qty']:.0f})\nTrailing: Book 50 pct at T1, Move SL to Breakeven{extra}{paper_line}")
    action_note = "BUY TODAY - Sell Tomorrow 9:45 AM IST" if run_type == "BTST" else "Entry Now - 9:45 AM IST - Do NOT Chase if Gap above 1.5 pct - Entry AVWP ke paas hi lo"
    paper_header = "\n<b>PAPER TRADE ONLY - BTST</b> - No real order placed\n" if run_type == "BTST" else ""
    msg = (f"📊 <b>FNO V9.7 - {run_label} - {tier_note}</b>\n📅 {now.strftime('%d-%m-%Y %H:%M IST')}\nRegime: <b>{regime}</b>\n{regime_info}\nSectors: {sector_snapshot_txt}\nAction: {action_note}\nMax Trades: 2 | Capital: Rs 5L Paper | Risk 1 pct per trade\n{paper_header}{paper_txt}{''.join(lines)}\n\n⚠️ SMART SL ANTI-HUNT: SL Hidden hai - Round Number pe nahi, Sweep/Support ke neeche + Buffer + Offset pe hai. Exit only on 2x 15-min closes below SL (Wick ko ignore karo). Sweep Entry mile to wahi Best Entry hai.\n{token_msg}")
    send_tg(msg)
    print(f"V9.7 Complete - {len(picks)} picks sent - {tier_note} | Upstox Final: Success={UPSTOX_SUCCESS_COUNT} Fail={UPSTOX_FAIL_COUNT}")

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(traceback.format_exc())
        try:
            send_tg(f"⚠️ V9.7 Error: {e}")
        except Exception:
            pass
