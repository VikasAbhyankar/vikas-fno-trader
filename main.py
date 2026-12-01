#============================================================
# FNO V8.8 FINAL - REGIME ADAPTIVE + TELEGRAM 400 FIX + B-TIER FALLBACK
# Timing: 9:45 AM / 3:00 PM BTST / 4:30 PM IST - RUNS ANYTIME - NO TIME GUARD
# Data: Upstox Live (V2 Analytical Token) + Yahoo Fallback
# Capital: Rs 5L Paper, Risk 1% = Rs 5000, Max 2 Trades
# V8.6: Sector Strength (Screener 1) + PB CK EMA20 Pullback (Screener 2) +15
# V8.7: Regime-Adaptive - Sector / SL / AVWP / RSI change by Regime
# V8.8 NEW:
#  1. Telegram 400 FIX - send_tg retries plain text if HTML fails, prints real error
#  2. No raw < > in ANY Telegram message - only words min/max/above/below - fixes EOD 400
#  3. B-TIER Fallback - If A-Tier 0 picks, re-scan relaxed: Sector -5, SL up to 1.5%, Qty 50%
# PAPER TRADING ONLY - BTST only. No live order, No real GTT.
# ============================================================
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
UPSTOX_TOKEN = os.getenv("UPSTOX_ANALYTICAL_TOKEN", "") or os.getenv("UPSTOX_ACCESS_TOKEN", "")
UPSTOX_EXPIRY = os.getenv("UPSTOX_TOKEN_EXPIRY", "2027-11-14")
UPSTOX_ENABLED = bool(UPSTOX_TOKEN and len(UPSTOX_TOKEN.strip()) > 10)
UPSTOX_BASE = "https://api.upstox.com/v2"
UPSTOX_SUCCESS_COUNT = 0
UPSTOX_FAIL_COUNT = 0

FRIEND_IDS = ["5239892901", "9000971028"]
def get_all_ids():
    ids = []
    if CHAT_ID_ENV:
        for x in str(CHAT_ID_ENV).split(","):
            x = x.strip()
            if x and x not in ids:
                ids.append(x)
    for f in FRIEND_IDS:
        if f not in ids:
            ids.append(f)
    return ids
ALL_IDS = get_all_ids()

YAHOO_MAP = {
    "TATAMOTORS": "TATACARS", "TATACARS": "TATACARS", "ZOMATO": "ETERNAL", "ETERNAL": "ETERNAL",
    "MAZAGON": "MAZDOCK", "MAZDOCK": "MAZDOCK", "MCDOWELL-N": "UNITEDSPIRITS", "UNITEDSPIRITS": "UNITEDSPIRITS",
    "AMARAJABAT": "AMARA", "AMARA": "AMARA", "CITYUNION": "CUB", "CUB": "CUB",
    "PIDILIT": "PIDILITIND", "PIDILITIND": "PIDILITIND", "LTIM": "LTIM", "ICICIPRULI": "ICICIPRULI",
    "JUPITERWAGONS": "JWL", "JWL": "JWL", "FINOLEX": "FINOLEXIND", "FINOLEXIND": "FINOLEXIND",
    "DALMIABHA": "DALBHARAT", "PRISMJOHN": "PRISMJOHNSON", "SAGAR": "SAGCEM", "SOMANY": "SOMANYCERA",
    "KALYAN": "KALYANKJIL", "BANKOFMAHA": "MAHABANK", "KARNATAKA": "KTKBANK", "JANA": "JANASFB",
    "SURYO": "SURYODAY", "ARMAN": "ARMANFIN", "FIVE-STAR": "FIVESTAR", "PIRAMAL": "PEL",
    "GEOJIT": "GEOJITFSL", "SMC": "SMCGLOBAL", "PURAVANKARA": "PURVA", "INDOCOUNT": "ICIL",
    "PAGE": "PAGEIND", "APL": "APLAPOLLO", "JBF": "JBFIND", "GARDENREACH": "GRSE",
    "LAXMI": "LXCHEM", "GANDHARTU": "GANDHAR", "SHAKTI": "SHAKTIPUMP",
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
    try:
        print("Loading Upstox Instrument Master...")
        url = "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz"
        r = requests.get(url, timeout=60)
        if r.status_code != 200:
            print(f"Instrument Master download failed: {r.status_code}")
            return {}
        data = gzip.decompress(r.content)
        items = json.loads(data)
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
                clean_name = name.replace("-", "").replace("_", "").replace(" ", "")
                if clean_name and clean_name not in _INSTRUMENT_MAP:
                    _INSTRUMENT_MAP[clean_name] = key
            except Exception:
                continue
        print(f"Instrument Master loaded: {count} NSE_EQ symbols")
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
        print("Loading NSE EQUITY_L.csv for missing symbols...")
        url = "https://archives.nseindia.com/content/equities/EQUITY_L.csv"
        headers = {"User-Agent": "Mozilla/5.0", "Accept": "text/csv", "Accept-Language": "en-US"}
        r = requests.get(url, headers=headers, timeout=30)
        if r.status_code != 200:
            print(f"NSE EQUITY_L download failed: {r.status_code}")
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
        if sym_col is None or isin_col is None:
            return {}
        count = 0
        for _, row in df.iterrows():
            try:
                sym = str(row[sym_col]).strip().upper()
                isin = str(row[isin_col]).strip().upper()
                if sym and isin and isin.startswith("INE"):
                    _NSE_ISIN_MAP[sym] = isin
                    count += 1
            except Exception:
                continue
        print(f"NSE ISIN map loaded: {count} symbols")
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
    base = yahoo_sym.replace(".NS", "").upper().strip()
    m = load_instrument_map()
    candidates = []
    if base in YAHOO_MAP:
        candidates.append(YAHOO_MAP[base].upper())
    candidates.append(base)
    candidates.append(base.replace("-", "").replace("_", ""))
    candidates.append(base.replace("-", "_"))
    candidates.append(base.replace("_", "-"))
    for c in candidates:
        if c in m:
            return m[c]
    nse_map = load_nse_isin_map()
    for c in candidates:
        if c in nse_map:
            isin = nse_map[c]
            key = f"NSE_EQ|{isin}"
            _INSTRUMENT_MAP[c] = key
            _INSTRUMENT_MAP[base] = key
            return key
    return f"NSE_EQ|{base}"

def upstox_live_price(instrument_key):
    global UPSTOX_SUCCESS_COUNT, UPSTOX_FAIL_COUNT
    if not UPSTOX_ENABLED:
        return None
    try:
        r = requests.get(f"{UPSTOX_BASE}/market-quote/quotes", headers=upstox_headers(), params={"instrument_key": instrument_key}, timeout=10)
        if r.status_code == 200:
            UPSTOX_SUCCESS_COUNT += 1
            data = r.json().get("data", {})
            q = data.get(instrument_key, {})
            lp = q.get("last_price") or q.get("ltp") or q.get("last_traded_price")
            if lp:
                return float(lp)
    except Exception as e:
        print(f"Upstox quotes error {instrument_key} {e}")
    try:
        r2 = requests.get(f"{UPSTOX_BASE}/market-quote/ltp", headers=upstox_headers(), params={"instrument_key": instrument_key}, timeout=10)
        if r2.status_code == 200:
            data = r2.json().get("data", {})
            q = data.get(instrument_key, {})
            lp = q.get("last_price") or q.get("ltp") or q.get("last_traded_price")
            if lp:
                return float(lp)
    except Exception as e:
        print(f"Upstox LTP error {instrument_key} {e}")
    return None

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
    except Exception as e:
        print(f"Upstox df convert err {e}")
        return None

def resample_to_15m(df_1m):
    if df_1m is None or len(df_1m) < 15:
        return None
    try:
        ohlc = {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}
        return df_1m.copy().resample("15min").agg(ohlc).dropna()
    except Exception as e:
        print(f"Resample 15m err {e}")
        return None

def resample_to_1h(df_30m):
    if df_30m is None or len(df_30m) < 2:
        return None
    try:
        ohlc = {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}
        return df_30m.copy().resample("1h").agg(ohlc).dropna()
    except Exception as e:
        print(f"Resample 1h err {e}")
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
            url = f"{UPSTOX_BASE}/historical-candle/intraday/{ikey_enc}/1minute"
            r = requests.get(url, headers=upstox_headers(), timeout=25)
            if r.status_code != 200:
                if r.status_code == 400 and "Invalid Instrument" in r.text:
                    return None
                UPSTOX_FAIL_COUNT += 1
                return None
            UPSTOX_SUCCESS_COUNT += 1
            candles = r.json().get("data", {}).get("candles", [])
            df1 = upstox_candles_to_df(candles)
            if df1 is None:
                return None
            return resample_to_15m(df1)
        if interval == "1hour":
            url = f"{UPSTOX_BASE}/historical-candle/intraday/{ikey_enc}/30minute"
            r = requests.get(url, headers=upstox_headers(), timeout=20)
            if r.status_code != 200:
                if r.status_code == 400 and "Invalid Instrument" in r.text:
                    return None
                UPSTOX_FAIL_COUNT += 1
                return None
            UPSTOX_SUCCESS_COUNT += 1
            candles = r.json().get("data", {}).get("candles", [])
            df30 = upstox_candles_to_df(candles)
            if df30 is None:
                return None
            return resample_to_1h(df30)
        if interval == "30minute":
            url = f"{UPSTOX_BASE}/historical-candle/intraday/{ikey_enc}/30minute"
            r = requests.get(url, headers=upstox_headers(), timeout=20)
        else:
            url = f"{UPSTOX_BASE}/historical-candle/{ikey_enc}/{interval}/{to_date}/{from_date}"
            r = requests.get(url, headers=upstox_headers(), timeout=25)
        if r.status_code != 200:
            if r.status_code == 400 and "Invalid Instrument" in r.text:
                return None
            UPSTOX_FAIL_COUNT += 1
            if UPSTOX_FAIL_COUNT <= 5:
                print(f"Upstox candle fail {symbol} key={ikey} interval={interval} Status {r.status_code} Body {r.text[:200]}")
            return None
        UPSTOX_SUCCESS_COUNT += 1
        candles = r.json().get("data", {}).get("candles", [])
        return upstox_candles_to_df(candles)
    except Exception as e:
        print(f"Upstox candle err {symbol} {e}")
        return None

def upstox_candles(instrument_key, interval="15minute"):
    if not UPSTOX_ENABLED:
        return None
    try:
        ikey_enc = urllib.parse.quote(instrument_key, safe="")
        if interval == "15minute":
            url = f"{UPSTOX_BASE}/historical-candle/intraday/{ikey_enc}/1minute"
            r = requests.get(url, headers=upstox_headers(), timeout=15)
            if r.status_code != 200:
                return None
            candles = r.json().get("data", {}).get("candles", [])
            df = upstox_candles_to_df(candles)
            if df is None:
                return None
            df15 = resample_to_15m(df)
            if df15 is None:
                return None
            out = []
            for idx, row in df15.iterrows():
                out.append([idx.isoformat(), row["Open"], row["High"], row["Low"], row["Close"], row["Volume"]])
            return out
        else:
            url = f"{UPSTOX_BASE}/historical-candle/intraday/{ikey_enc}/30minute"
            r = requests.get(url, headers=upstox_headers(), timeout=15)
            if r.status_code != 200:
                return None
            return r.json().get("data", {}).get("candles", [])
    except:
        return None

def upstox_token_health():
    try:
        clean = str(UPSTOX_EXPIRY).strip().strip('"').strip("'").strip()
        if " " in clean:
            clean = clean.split(" ")[0]
        exp = datetime.strptime(clean, "%Y-%m-%d").date()
        today = datetime.now(IST).date()
        days = (exp - today).days
        if days < 0:
            return "EXPIRED", days
        if days < 30:
            return f"EXPIRING in {days}d - Renew Soon", days
        return f"OK - {days}d left", days
    except Exception as e:
        print(f"Expiry parse fail {e} - treating as OK")
        return "OK", 999

PAPER_FILE = "paper_trades.csv"
PAPER_QTY_DEFAULT = 100

def btst_gtt_plan(entry, sl, tgt, direction="BUY"):
    try:
        entry = float(entry); sl = float(sl); tgt = float(tgt)
        if direction == "BUY":
            sl_gtt = round(sl * 0.995, 2); t1 = round(entry + (tgt - entry) * 0.5, 2); t2 = round(tgt, 2)
        else:
            sl_gtt = round(sl * 1.005, 2); t1 = round(entry - (entry - tgt) * 0.5, 2); t2 = round(tgt, 2)
        return {"entry": round(entry, 2), "sl_gtt": sl_gtt, "t1": t1, "t2": t2}
    except Exception as e:
        print(f"btst_gtt_plan err {e}")
        return {"entry": round(float(entry), 2), "sl_gtt": round(float(sl), 2), "t1": round(float(tgt), 2), "t2": round(float(tgt), 2)}

def record_btst_paper(symbol, entry, sl, tgt, direction="BUY", qty=None):
    try:
        plan = btst_gtt_plan(entry, sl, tgt, direction)
        if qty is None:
            qty = PAPER_QTY_DEFAULT
        file_exists = os.path.exists(PAPER_FILE)
        if file_exists:
            try:
                with open(PAPER_FILE, "r") as rf:
                    rows = list(csv.DictReader(rf))
                    today = datetime.now(IST).strftime("%Y-%m-%d")
                    for r in rows:
                        if r.get("date") == today and r.get("bot") == "BOT2_BTST" and r.get("symbol") == symbol and r.get("status") == "OPEN":
                            print(f"Paper duplicate skip BOT2_BTST {symbol}")
                            return plan
            except Exception:
                pass
        with open(PAPER_FILE, "a", newline="") as f:
            w = csv.writer(f)
            if not file_exists:
                w.writerow(["date", "bot", "symbol", "entry", "sl", "t1", "t2", "qty", "status", "exit_price", "pnl", "exit_reason"])
            w.writerow([datetime.now(IST).strftime("%Y-%m-%d"), "BOT2_BTST", symbol, plan["entry"], plan["sl_gtt"], plan["t1"], plan["t2"], qty, "OPEN", "", "", ""])
        print(f"Paper BTST recorded {symbol} Entry {plan['entry']} SL {plan['sl_gtt']} T1 {plan['t1']} T2 {plan['t2']}")
        return plan
    except Exception as e:
        print(f"record_btst_paper err {e}")
        return btst_gtt_plan(entry, sl, tgt, direction)

def check_paper_trades():
    updates = []
    if not os.path.exists(PAPER_FILE):
        return updates
    try:
        with open(PAPER_FILE, "r") as f:
            rows = list(csv.DictReader(f))
        if not rows:
            return updates
        changed = False
        for r in rows:
            if r.get("status") != "OPEN":
                continue
            symbol = r.get("symbol", "")
            try:
                entry = float(r.get("entry") or 0); sl = float(r.get("sl") or 0); t1 = float(r.get("t1") or 0); t2 = float(r.get("t2") or 0); qty = float(r.get("qty") or PAPER_QTY_DEFAULT)
                if entry <= 0:
                    continue
                cmp_price = None
                try:
                    if UPSTOX_ENABLED:
                        yahoo_sym = symbol if symbol.endswith(".NS") else symbol + ".NS"
                        cmp_price = upstox_live_price(to_upstox_key(yahoo_sym))
                except Exception:
                    cmp_price = None
                if not cmp_price:
                    try:
                        yahoo_sym = symbol if symbol.endswith(".NS") else symbol + ".NS"
                        df = get_data(yahoo_sym, period="5d", interval="1d")
                        if df is not None and len(df) > 0:
                            cmp_price = float(df['Close'].iloc[-1])
                    except Exception:
                        cmp_price = None
                if not cmp_price or cmp_price <= 0:
                    continue
                pnl_pct = (cmp_price - entry) / entry * 100 if entry else 0
                if cmp_price <= sl:
                    pnl = round((cmp_price - entry) * qty, 2); r["status"] = "CLOSED_SL"; r["exit_price"] = cmp_price; r["pnl"] = pnl; r["exit_reason"] = "SL HIT"
                    updates.append(f"{symbol} ({r.get('bot')}) PAPER EXIT - SL HIT at {cmp_price:.0f} P and L {pnl_pct:.1f} pct Rs {pnl:.0f} (PAPER)"); changed = True
                elif t2 > 0 and cmp_price >= t2:
                    pnl = round((cmp_price - entry) * qty, 2); r["status"] = "CLOSED_T2"; r["exit_price"] = cmp_price; r["pnl"] = pnl; r["exit_reason"] = "T2 HIT"
                    updates.append(f"{symbol} ({r.get('bot')}) PAPER EXIT - T2 HIT at {cmp_price:.0f} P and L {pnl_pct:.1f} pct Rs {pnl:.0f} (PAPER)"); changed = True
                elif t1 > 0 and cmp_price >= t1:
                    if r.get("exit_reason") != "T1_HIT":
                        pnl_50 = round((t1 - entry) * (qty * 0.5), 2); r["exit_reason"] = "T1_HIT"
                        updates.append(f"{symbol} ({r.get('bot')}) PAPER T1 HIT at {t1:.0f} P and L {pnl_pct:.1f} pct Book 50 pct Rs {pnl_50:.0f} | Trail SL to Entry {entry:.0f} (PAPER)"); changed = True
            except Exception as e:
                print(f"check_paper {symbol} err {e}")
                continue
        if changed:
            with open(PAPER_FILE, "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=["date", "bot", "symbol", "entry", "sl", "t1", "t2", "qty", "status", "exit_price", "pnl", "exit_reason"])
                w.writeheader(); w.writerows(rows)
        return updates
    except Exception as e:
        print(f"check_paper_trades err {e}")
        return updates

def format_paper_updates(paper_updates):
    if not paper_updates:
        return ""
    txt = "\n--- PAPER TRADE UPDATES (VIRTUAL) ---\n"
    for u in paper_updates:
        txt += f"{u}\n"
    txt += "-----------------------------------\n"
    return txt

FNO_STOCKS = ["RELIANCE.NS","TCS.NS","HDFCBANK.NS","INFY.NS","ICICIBANK.NS","SBIN.NS","LT.NS","ITC.NS","TITAN.NS","AXISBANK.NS","KOTAKBANK.NS","HINDUNILVR.NS","ASIANPAINT.NS","MARUTI.NS","BAJFINANCE.NS","BAJAJFINSV.NS","TATACARS.NS","TATASTEEL.NS","JSWSTEEL.NS","HINDALCO.NS","NTPC.NS","POWERGRID.NS","ONGC.NS","COALINDIA.NS","BPCL.NS","ADANIENT.NS","ADANIPORTS.NS","GRASIM.NS","ULTRACEMCO.NS","SHRIRAMFIN.NS","M&M.NS","EICHERMOT.NS","HEROMOTOCO.NS","BAJAJ-AUTO.NS","DRREDDY.NS","SUNPHARMA.NS","CIPLA.NS","DIVISLAB.NS","APOLLOHOSP.NS","WIPRO.NS","TECHM.NS","HCLTECH.NS","LTIM.NS","TATACONSUM.NS","NESTLEIND.NS","BRITANNIA.NS","VEDL.NS","SAIL.NS","NHPC.NS","TATAPOWER.NS","SIEMENS.NS","HAVELLS.NS","BEL.NS","HAL.NS","IRCTC.NS","ETERNAL.NS","PAYTM.NS","NYKAA.NS","DMART.NS","TRENT.NS","PIDILITIND.NS","AMBUJACEM.NS","ACC.NS","BHARTIARTL.NS","JIOFIN.NS","HDFCLIFE.NS","SBILIFE.NS","ICICIPRULI.NS","LICI.NS","RECLTD.NS","PFC.NS","CANBK.NS","PNB.NS","BANKBARODA.NS","INDUSINDBK.NS","FEDERALBNK.NS","IDFCFIRSTB.NS","MUTHOOTFIN.NS","CHOLAFIN.NS","TATACHEM.NS","UPL.NS","SRF.NS","PIIND.NS","ALKEM.NS","TORNTPHARM.NS","AUROPHARMA.NS","LUPIN.NS","BIOCON.NS","COLPAL.NS","DABUR.NS","MARICO.NS","GODREJCP.NS","UBL.NS","INDIGO.NS","UNITEDSPIRITS.NS","TATACOMM.NS","BOSCHLTD.NS","ABB.NS","CUMMINSIND.NS","LTTS.NS","PERSISTENT.NS","COFORGE.NS","MPHASIS.NS","HINDPETRO.NS","GAIL.NS","PETRONET.NS","IGL.NS","MGL.NS","CONCOR.NS","NMDC.NS","HINDCOPPER.NS","JINDALSTEL.NS","ASHOKLEY.NS","TVSMOTOR.NS","BALKRISIND.NS","MRF.NS","APOLLOTYRE.NS","EXIDEIND.NS","AMARA.NS","VOLTAS.NS","BLUESTARCO.NS","CROMPTON.NS","DIXON.NS","KAYNES.NS","CGPOWER.NS","SUZLON.NS","BHEL.NS","IRFC.NS","RVNL.NS","MAZDOCK.NS","COCHINSHIP.NS","HUDCO.NS","IREDA.NS","NBCC.NS","PNBHOUSING.NS","MANAPPURAM.NS","POONAWALLA.NS","ABCAPITAL.NS","AUBANK.NS","YESBANK.NS","UNIONBANK.NS","INDIANB.NS","BANKINDIA.NS","MAHABANK.NS","CENTRALBK.NS","IOB.NS","UCOBANK.NS","PSB.NS","J&KBANK.NS","KARURVYSYA.NS","CUB.NS","RBLBANK.NS","BANDHANBNK.NS"]
PB_STOCKS = ["NUVAMA.NS","ZYDUSLIFE.NS","TIPSMUSIC.NS","SHRINGARMS.NS","MARINE.NS","DCBBANK.NS","SAREGAMA.NS","ADANIPORTS.NS","PVRINOX.NS","TITAN.NS","COFORGE.NS","LAURUSLABS.NS","KOVAI.NS","MANOMAY.NS"]
ALL_SCAN_STOCKS = list(dict.fromkeys(FNO_STOCKS + PB_STOCKS))

SECTOR_MAP = {"RELIANCE.NS":"^CNXENERGY","HDFCBANK.NS":"^NSEBANK","ICICIBANK.NS":"^NSEBANK","SBIN.NS":"^NSEBANK","AXISBANK.NS":"^NSEBANK","KOTAKBANK.NS":"^NSEBANK","INFY.NS":"^CNXIT","TCS.NS":"^CNXIT","WIPRO.NS":"^CNXIT","TECHM.NS":"^CNXIT","HCLTECH.NS":"^CNXIT","TATACARS.NS":"^CNXAUTO","TATAMOTORS.NS":"^CNXAUTO","M&M.NS":"^CNXAUTO","MARUTI.NS":"^CNXAUTO","BAJAJ-AUTO.NS":"^CNXAUTO","HEROMOTOCO.NS":"^CNXAUTO","TATASTEEL.NS":"^CNXMETAL","JSWSTEEL.NS":"^CNXMETAL","HINDALCO.NS":"^CNXMETAL","SUNPHARMA.NS":"^CNXPHARMA","DRREDDY.NS":"^CNXPHARMA","CIPLA.NS":"^CNXPHARMA","DIVISLAB.NS":"^CNXPHARMA","ITC.NS":"^CNXFMCG","HINDUNILVR.NS":"^CNXFMCG","NESTLEIND.NS":"^CNXFMCG","TATAPOWER.NS":"^CNXENERGY","NTPC.NS":"^CNXENERGY","ONGC.NS":"^CNXENERGY","POWERGRID.NS":"^CNXENERGY",
"ZYDUSLIFE.NS":"^CNXPHARMA","LAURUSLABS.NS":"^CNXPHARMA","AUROPHARMA.NS":"^CNXPHARMA","LUPIN.NS":"^CNXPHARMA","TORNTPHARM.NS":"^CNXPHARMA","ALKEM.NS":"^CNXPHARMA","BIOCON.NS":"^CNXPHARMA",
"APOLLOHOSP.NS":"^CNXHEALTHCARE","KOVAI.NS":"^CNXHEALTHCARE",
"DCBBANK.NS":"^NSEBANK","FEDERALBNK.NS":"^NSEBANK","IDFCFIRSTB.NS":"^NSEBANK","INDUSINDBK.NS":"^NSEBANK","PNB.NS":"^NSEBANK","CANBK.NS":"^NSEBANK","BANKBARODA.NS":"^NSEBANK","YESBANK.NS":"^NSEBANK","AUBANK.NS":"^NSEBANK","CUB.NS":"^NSEBANK","RBLBANK.NS":"^NSEBANK","BANDHANBNK.NS":"^NSEBANK",
"NUVAMA.NS":"^CNXFINANCE","BAJFINANCE.NS":"^CNXFINANCE","BAJAJFINSV.NS":"^CNXFINANCE","SHRIRAMFIN.NS":"^CNXFINANCE","CHOLAFIN.NS":"^CNXFINANCE","MUTHOOTFIN.NS":"^CNXFINANCE","RECLTD.NS":"^CNXFINANCE","PFC.NS":"^CNXFINANCE","JIOFIN.NS":"^CNXFINANCE",
"TITAN.NS":"^CNXFMCG","BRITANNIA.NS":"^CNXFMCG","DABUR.NS":"^CNXFMCG","MARICO.NS":"^CNXFMCG","COLPAL.NS":"^CNXFMCG","GODREJCP.NS":"^CNXFMCG","TATACONSUM.NS":"^CNXFMCG","UBL.NS":"^CNXFMCG","UNITEDSPIRITS.NS":"^CNXFMCG","MANOMAY.NS":"^CNXFMCG",
"MARINE.NS":"^CNXDEFENCE","BEL.NS":"^CNXDEFENCE","HAL.NS":"^CNXDEFENCE","MAZDOCK.NS":"^CNXDEFENCE","COCHINSHIP.NS":"^CNXDEFENCE",
"COFORGE.NS":"^CNXIT","LTIM.NS":"^CNXIT","LTTS.NS":"^CNXIT","PERSISTENT.NS":"^CNXIT","MPHASIS.NS":"^CNXIT",
"ADANIPORTS.NS":"^CNXINFRA","ADANIENT.NS":"^CNXINFRA","LT.NS":"^CNXINFRA","GRASIM.NS":"^CNXINFRA","ULTRACEMCO.NS":"^CNXINFRA","AMBUJACEM.NS":"^CNXINFRA","ACC.NS":"^CNXINFRA",
"PVRINOX.NS":"^CNXMEDIA","TIPSMUSIC.NS":"^CNXMEDIA","SAREGAMA.NS":"^CNXMEDIA",
"SHRINGARMS.NS":"^CNXFINANCE","EICHERMOT.NS":"^CNXAUTO","TVSMOTOR.NS":"^CNXAUTO","ASHOKLEY.NS":"^CNXAUTO","EXIDEIND.NS":"^CNXAUTO","APOLLOTYRE.NS":"^CNXAUTO","BALKRISIND.NS":"^CNXAUTO","MRF.NS":"^CNXAUTO","AMARA.NS":"^CNXAUTO","BOSCHLTD.NS":"^CNXAUTO",
"VEDL.NS":"^CNXMETAL","SAIL.NS":"^CNXMETAL","NMDC.NS":"^CNXMETAL","HINDCOPPER.NS":"^CNXMETAL","JINDALSTEL.NS":"^CNXMETAL",
"COALINDIA.NS":"^CNXENERGY","BPCL.NS":"^CNXENERGY","HINDPETRO.NS":"^CNXENERGY","GAIL.NS":"^CNXENERGY","PETRONET.NS":"^CNXENERGY","IGL.NS":"^CNXENERGY","MGL.NS":"^CNXENERGY","NHPC.NS":"^CNXENERGY","SIEMENS.NS":"^CNXENERGY","HAVELLS.NS":"^CNXENERGY","BHEL.NS":"^CNXENERGY","CGPOWER.NS":"^CNXENERGY","SUZLON.NS":"^CNXENERGY","DIXON.NS":"^CNXENERGY","KAYNES.NS":"^CNXENERGY","VOLTAS.NS":"^CNXENERGY","BLUESTARCO.NS":"^CNXENERGY","CROMPTON.NS":"^CNXENERGY","ABB.NS":"^CNXENERGY","CUMMINSIND.NS":"^CNXENERGY",
"IRCTC.NS":"^CNXINFRA","IRFC.NS":"^CNXFINANCE","RVNL.NS":"^CNXINFRA","HUDCO.NS":"^CNXFINANCE","IREDA.NS":"^CNXFINANCE","NBCC.NS":"^CNXINFRA","PNBHOUSING.NS":"^CNXFINANCE","MANAPPURAM.NS":"^CNXFINANCE","POONAWALLA.NS":"^CNXFINANCE","ABCAPITAL.NS":"^CNXFINANCE",
"ETERNAL.NS":"^CNXFMCG","PAYTM.NS":"^CNXFINANCE","NYKAA.NS":"^CNXFMCG","DMART.NS":"^CNXFMCG","TRENT.NS":"^CNXFMCG","PIDILITIND.NS":"^CNXFMCG","BHARTIARTL.NS":"^CNXENERGY","HDFCLIFE.NS":"^CNXFINANCE","SBILIFE.NS":"^CNXFINANCE","ICICIPRULI.NS":"^CNXFINANCE","LICI.NS":"^CNXFINANCE","TATACHEM.NS":"^CNXMETAL","UPL.NS":"^CNXMETAL","SRF.NS":"^CNXMETAL","PIIND.NS":"^CNXMETAL","INDIGO.NS":"^CNXINFRA","TATACOMM.NS":"^CNXENERGY","CONCOR.NS":"^CNXINFRA"}

def get_regime_params(regime, run_type):
    if regime == "STRONG BULL":
        return {"sector_buy_min": 60, "sector_sell_max": 999, "avwp_tol": 0.015, "max_sl": 1.2 if run_type == "BTST" else 0.9, "smart_sl_pct": 0.012 if run_type == "BTST" else 0.009, "rsi_buy": (50, 70), "rsi_sell": (999, 999), "allow_buy": True, "allow_sell": False, "btst_need_full": False}
    if regime == "STRONG BEAR":
        return {"sector_buy_min": 999, "sector_sell_max": 50, "avwp_tol": 0.015, "max_sl": 1.2 if run_type == "BTST" else 0.9, "smart_sl_pct": 0.012 if run_type == "BTST" else 0.009, "rsi_buy": (999, 999), "rsi_sell": (30, 50), "allow_buy": False, "allow_sell": True, "btst_need_full": False}
    if regime == "SIDEWAYS":
        return {"sector_buy_min": 55, "sector_sell_max": 45, "avwp_tol": 0.004, "max_sl": 0.8 if run_type == "BTST" else 0.6, "smart_sl_pct": 0.008 if run_type == "BTST" else 0.006, "rsi_buy": (0, 40), "rsi_sell": (60, 100), "allow_buy": True, "allow_sell": True, "btst_need_full": True}
    return {"sector_buy_min": 58, "sector_sell_max": 48, "avwp_tol": 0.008, "max_sl": 1.0 if run_type == "BTST" else 0.8, "smart_sl_pct": 0.010 if run_type == "BTST" else 0.008, "rsi_buy": (45, 65), "rsi_sell": (35, 55), "allow_buy": True, "allow_sell": True, "btst_need_full": False}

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
                print(f"Telegram retry plain to {cid} {r2.status_code} {r2.text[:200]}")
        except Exception as e:
            print(f"TG fail {cid} {e}")

def get_data(sym, period="3mo", interval="1d"):
    if UPSTOX_ENABLED and not sym.startswith("^"):
        try:
            upstox_interval = "day"; days_back = 365
            if interval == "1d":
                upstox_interval = "day"; days_back = 365
            elif interval == "1wk":
                upstox_interval = "week"; days_back = 730
            elif interval == "1mo":
                upstox_interval = "month"; days_back = 1825
            elif interval == "1h":
                upstox_interval = "1hour"; days_back = 30
            elif interval == "15m":
                upstox_interval = "15minute"; days_back = 5
            elif interval == "30m":
                upstox_interval = "30minute"; days_back = 5
            df_up = get_upstox_candles(sym, upstox_interval, days_back)
            if df_up is not None and len(df_up) >= 20:
                try:
                    live = upstox_live_price(to_upstox_key(sym))
                    if live and live > 0:
                        old_close = float(df_up['Close'].iloc[-1])
                        if abs(live - old_close) / old_close * 100 < 5:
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
    except:
        return None

def get_data_tf(sym, interval="1wk"):
    try:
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
    except:
        return None

def ema(s, n):
    return s.ewm(span=n, adjust=False).mean()

def rsi_calc(s, n=14):
    d = s.diff(); g = d.clip(lower=0); l = -d.clip(upper=0)
    ag = g.ewm(alpha=1/n, adjust=False).mean(); al = l.ewm(alpha=1/n, adjust=False).mean()
    rs = ag / (al + 1e-9)
    return 100 - (100 / (1 + rs))

def atr_calc(df, n=14):
    h = df['High']; l = df['Low']; c = df['Close']; pc = c.shift(1)
    tr = pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1/n, adjust=False).mean()

def adx_calc(df, n=14):
    h = df['High']; l = df['Low']; c = df['Close']
    up = h.diff(); dn = -l.diff()
    pm = np.where((up > dn) & (up > 0), up, 0); mm = np.where((dn > up) & (dn > 0), dn, 0)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1/n, adjust=False).mean()
    pdm = pd.Series(pm, index=df.index).ewm(alpha=1/n, adjust=False).mean()
    mdm = pd.Series(mm, index=df.index).ewm(alpha=1/n, adjust=False).mean()
    pdi = 100 * pdm / (atr + 1e-9); mdi = 100 * mdm / (atr + 1e-9)
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi + 1e-9)
    return dx.ewm(alpha=1/n, adjust=False).mean(), pdi, mdi

def safe_float(x, default=0.0):
    try:
        if x is None or (isinstance(x, float) and np.isnan(x)):
            return default
        return float(x)
    except:
        return default

_SECTOR_RSI_CACHE = {}
def get_sector_rsi(sector_symbol):
    if sector_symbol in _SECTOR_RSI_CACHE:
        return _SECTOR_RSI_CACHE[sector_symbol]
    try:
        df = get_data(sector_symbol, period="3mo", interval="1d")
        if df is None or len(df) < 20:
            _SECTOR_RSI_CACHE[sector_symbol] = 0
            return 0
        v = safe_float(rsi_calc(df['Close']).iloc[-1], 0)
        _SECTOR_RSI_CACHE[sector_symbol] = v
        return v
    except Exception as e:
        print(f"Sector RSI err {sector_symbol} {e}")
        _SECTOR_RSI_CACHE[sector_symbol] = 0
        return 0

def is_pb_ck_pullback(df, sym="", direction="BUY"):
    try:
        if df is None or len(df) < 220:
            return False
        close = df['Close']
        e20 = safe_float(ema(close, 20).iloc[-1]); e50 = safe_float(ema(close, 50).iloc[-1]); e200 = safe_float(ema(close, 200).iloc[-1])
        c = safe_float(close.iloc[-1]); l = safe_float(df['Low'].iloc[-1]); h = safe_float(df['High'].iloc[-1]); o = safe_float(df['Open'].iloc[-1])
        rsi_d = safe_float(rsi_calc(close).iloc[-1]); vol_ema20 = safe_float(df['Volume'].ewm(span=20, adjust=False).mean().iloc[-1])
        if not (c > 100 and vol_ema20 > 300000):
            return False
        if direction == "BUY":
            if not (e20 > e50 and c > e200 and l <= e20 * 1.03 and c >= e20 * 0.97 and c <= e20 * 1.02 and c > o and 42 <= rsi_d <= 63):
                return False
        else:
            if not (e20 < e50 and c < e200 and h >= e20 * 0.97 and c <= e20 * 1.03 and c >= e20 * 0.98 and c < o and 37 <= rsi_d <= 58):
                return False
        return True
    except Exception as e:
        print(f"PB CK err {sym} {e}")
        return False

def make_early_entry_small_sl(entry, avwp, atr, swing_low, run_type, max_sl_pct_override=None):
    max_sl_pct = max_sl_pct_override if max_sl_pct_override else (0.006 if run_type == "MORNING" else 0.008)
    entry_low = round(entry * (1 - 0.005), 2) if not avwp else round(min(avwp, entry) * 0.998, 2)
    entry_high = round(entry, 2)
    candidates = []
    if swing_low and swing_low > 0:
        candidates.append(swing_low * 0.996)
    if atr and atr > 0:
        candidates.append(entry - atr * 1.0)
    candidates.append(entry * (1 - max_sl_pct))
    sl = round(min(candidates), 2)
    if sl > entry * 0.997:
        sl = round(entry * 0.997, 2)
    if sl % 1 == 0:
        sl -= 0.30
    risk = entry - sl
    if risk <= 0:
        risk = round(entry * 0.005, 2); sl = round(entry - risk, 2)
    t1 = round(entry + risk * 1.5, 2); t2 = round(entry + risk * 2.5, 2); sl_pct = round(risk / entry * 100, 2)
    return {"entry_low": entry_low, "entry_high": entry_high, "sl": sl, "t1": t1, "t2": t2, "risk": round(risk, 2), "sl_pct": sl_pct}

def smart_sl(entry, support, resistance, atr, direction, run_type="MORNING", avwp=0, swing_low=0, max_sl_pct_override=None):
    if direction == "BUY":
        plan = make_early_entry_small_sl(entry, avwp, atr, swing_low, run_type, max_sl_pct_override)
        return plan["sl"], plan["t2"], plan["sl_pct"], plan
    else:
        max_sl_pct = max_sl_pct_override if max_sl_pct_override else (0.006 if run_type == "MORNING" else 0.008)
        sl = round(entry * (1 + max_sl_pct), 2)
        if resistance and resistance > 0:
            sl = round(min(sl, resistance + atr * 0.5), 2)
        if sl < entry * 1.003:
            sl = round(entry * 1.003, 2)
        risk = sl - entry; tgt = round(entry - risk * 2.5, 2); sl_pct = round(risk / entry * 100, 2)
        plan = {"entry_low": round(entry * 0.995, 2), "entry_high": round(entry, 2), "sl": sl, "t1": round(entry - risk * 1.5, 2), "t2": tgt, "risk": round(risk, 2), "sl_pct": sl_pct}
        return sl, tgt, sl_pct, plan

def _get_swing_lows(df, left=5, right=5):
    lows = []
    try:
        for i in range(left, len(df) - right):
            window = df['Low'].iloc[i-left:i+right+1]
            if df['Low'].iloc[i] == window.min():
                lows.append((df.index[i], safe_float(df['Low'].iloc[i])))
    except Exception as e:
        print(f"Bala swing err {e}")
    return lows

def _anchored_vwap(df, anchor_idx):
    try:
        sub = df.iloc[anchor_idx:].copy()
        tp = (sub['High'] + sub['Low'] + sub['Close']) / 3
        pv = (tp * sub['Volume']).cumsum(); vv = sub['Volume'].cumsum().replace(0, np.nan)
        return safe_float((pv / vv).iloc[-1])
    except:
        return 0

def bala_day_15m_check(sym):
    try:
        df_15 = get_data_tf(sym, interval="15m")
        if df_15 is None or len(df_15) < 60:
            return None
        swings = _get_swing_lows(df_15, 5, 5)
        if len(swings) < 2:
            return None
        latest_idx = df_15.index.get_loc(swings[-1][0])
        avwp = _anchored_vwap(df_15, latest_idx)
        if avwp <= 0:
            return None
        price = safe_float(df_15['Close'].iloc[-1]); swing_low = swings[-1][1]
        if abs(price - avwp) / avwp <= 0.004 and price >= avwp:
            sl = round(swing_low * 0.996, 2)
            if sl % 1 == 0:
                sl -= 0.30
            risk = price - sl
            if risk <= 0:
                return None
            return {"type": "DAY", "avwp": round(avwp, 2), "price": round(price, 2), "sl_avwp": sl, "swing_low": swing_low, "t1": round(price + risk * 1.5, 2), "t2": round(price + risk * 2.5, 2)}
        return None
    except Exception as e:
        print(f"Bala Day {sym} err {e}")
        return None

def bala_btst_1h_check(sym, regime="STRONG BULL"):
    try:
        df_1h = get_data_tf(sym, interval="1h")
        if df_1h is None or len(df_1h) < 60:
            return {"btst_valid": True, "reason": "No 1H data - allow", "avwp": 0}
        swings = _get_swing_lows(df_1h, 5, 5)
        if len(swings) < 2:
            return {"btst_valid": True, "reason": "No swing - allow", "avwp": 0}
        latest_idx = df_1h.index.get_loc(swings[-1][0])
        avwp = _anchored_vwap(df_1h, latest_idx)
        if avwp <= 0:
            return {"btst_valid": True, "reason": "No AVWP", "avwp": 0}
        price = safe_float(df_1h['Close'].iloc[-1]); swing_low = swings[-1][1]
        sl = round(swing_low * 0.996, 2)
        if sl % 1 == 0:
            sl -= 0.30
        params = get_regime_params(regime, "BTST")
        tol = params["avwp_tol"]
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
        print(f"Bala BTST {sym} err {e}")
        return {"btst_valid": True, "reason": str(e), "avwp": 0}

def bala_full_check(sym, df_daily, regime="STRONG BULL"):
    try:
        if df_daily is None or len(df_daily) < 220:
            return None
        df = df_daily.copy(); close = df['Close']
        e20 = safe_float(ema(close, 20).iloc[-1]); e50 = safe_float(ema(close, 50).iloc[-1]); e200 = safe_float(ema(close, 200).iloc[-1]); e400 = safe_float(ema(close, 400).iloc[-1])
        c = safe_float(close.iloc[-1]); l = safe_float(df['Low'].iloc[-1]); o = safe_float(df['Open'].iloc[-1]); rsi_d = safe_float(rsi_calc(close).iloc[-1]); vol_ema20 = safe_float(df['Volume'].ewm(span=20, adjust=False).mean().iloc[-1])
        if not (e20 > e50 and c > e200 and l <= e20 * 1.03 and c >= e20 * 0.97 and c <= e20 * 1.04 and c > o and c > 100 and 42 <= rsi_d <= 63 and vol_ema20 > 300000):
            return None
        mo = get_data_tf(sym, interval="1mo")
        if mo is None or len(mo) < 15:
            return None
        rsi_m = safe_float(rsi_calc(mo['Close']).iloc[-1])
        if not (rsi_m > 60):
            return None
        wk = get_data_tf(sym, interval="1wk")
        if wk is None or len(wk) < 50:
            return None
        w200 = safe_float(ema(wk['Close'], 200).iloc[-1]); w400 = safe_float(ema(wk['Close'], 400).iloc[-1])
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
        price_1h = safe_float(df_1h['Close'].iloc[-1]); avwp = bt.get("avwp", 0)
        params = get_regime_params(regime, "BTST")
        if avwp > 0 and abs(price_1h - avwp) / avwp > max(params["avwp_tol"], 0.015):
            if regime == "SIDEWAYS":
                return None
        return {"avwp": avwp, "sl_avwp": bt.get("sl_avwp", 0), "rsi_d": round(rsi_d, 1), "rsi_m": round(rsi_m, 1)}
    except Exception as e:
        print(f"Bala Full {sym} err {e}")
        return None

def detect_regime_and_choppy():
    nifty = get_data("^NSEI", period="3mo", interval="1d")
    bank = get_data("^NSEBANK", period="3mo", interval="1d")
    vix = get_data("^INDIAVIX", period="1mo", interval="1d")
    if nifty is None:
        return "TRANSITION", 0, 0, 0, "Nifty data fail", False, "Yahoo"
    close = nifty['Close']; ema20 = ema(close, 20); ema50 = ema(close, 50); adx, _, _ = adx_calc(nifty)
    last = float(close.iloc[-1]); e20 = float(ema20.iloc[-1]); e50 = float(ema50.iloc[-1]); adx_v = float(adx.iloc[-1])
    vix_v = float(vix['Close'].iloc[-1]) if vix is not None else 14
    vix_prev = float(vix['Close'].iloc[-2]) if vix is not None and len(vix) > 1 else vix_v
    vix_jump = (vix_v - vix_prev) / vix_prev * 100 if vix_prev else 0
    data_source = "Yahoo (Delayed)"
    if UPSTOX_ENABLED:
        live_nifty = upstox_live_price("NSE_INDEX|Nifty 50"); live_vix = upstox_live_price("NSE_INDEX|India VIX")
        if live_nifty:
            last = live_nifty; data_source = "Upstox Live"
        if live_vix:
            vix_v = live_vix; data_source = "Upstox Live"
    rng = (float(nifty['High'].iloc[-5:].max()) - float(nifty['Low'].iloc[-5:].min())) / last * 100
    choppy_score = 0; reasons = []
    if adx_v < 18:
        choppy_score += 1; reasons.append(f"ADX {adx_v:.1f} Weak")
    if vix_v > 17 or vix_jump > 10:
        choppy_score += 1; reasons.append(f"VIX {vix_v:.1f} High")
    if rng < 1.2:
        choppy_score += 1; reasons.append(f"Range5D {rng:.2f}% Small")
    if bank is not None:
        bclose = bank['Close']; bema20 = ema(bclose, 20); nifty_up = last > e20; bank_up = float(bclose.iloc[-1]) > float(bema20.iloc[-1])
        if nifty_up != bank_up:
            choppy_score += 1; reasons.append("Nifty vs Bank Disagree")
    if abs(last - e20) / last * 100 < 0.3 and adx_v < 20:
        choppy_score += 1; reasons.append("Near EMA20 + Weak ADX")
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
            params["sector_buy_min"] = params["sector_buy_min"] - 5
        if params["sector_sell_max"] < 900:
            params["sector_sell_max"] = params["sector_sell_max"] + 5
        params["max_sl"] = 1.5
        params["smart_sl_pct"] = 0.015
        print(f"V8.8 B-TIER Scan {regime} {run_type}: SectorBuyMin {params['sector_buy_min']} SectorSellMax {params['sector_sell_max']} MaxSL {params['max_sl']}% Qty 50 pct")
    else:
        print(f"V8.8 A-TIER Scan {regime} {run_type}: SectorBuyMin {params['sector_buy_min']} SectorSellMax {params['sector_sell_max']} MaxSL {params['max_sl']}%")
    for sym in ALL_SCAN_STOCKS:
        try:
            df = get_data(sym, period="3mo", interval="1d")
            if df is None or len(df) < 60:
                continue
            close = df['Close']; high = df['High']; low = df['Low']
            last = float(close.iloc[-1]); prev = float(close.iloc[-2])
            e20 = float(ema(close, 20).iloc[-1]); e50 = float(ema(close, 50).iloc[-1])
            rsi = float(rsi_calc(close).iloc[-1]); atr = float(atr_calc(df).iloc[-1]); adx, _, _ = adx_calc(df); adx_v = float(adx.iloc[-1])
            prev_high = float(high.iloc[-2]); prev_low = float(low.iloc[-2]); sup = prev_low; res = prev_high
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
            sector_ok = True; sector_rsi = 0; sec_sym = SECTOR_MAP.get(sym)
            if sec_sym:
                sector_rsi = get_sector_rsi(sec_sym)
                sec = get_data(sec_sym, period="1mo", interval="1d")
                if sec is not None:
                    sc = sec['Close']; se20 = float(ema(sc, 20).iloc[-1]); slast = float(sc.iloc[-1])
                    if (slast > se20) != (last > e20):
                        sector_ok = False
            is_pb_buy = False; is_pb_sell = False
            try:
                df_long = get_data(sym, period="2y", interval="1d")
                if df_long is not None:
                    is_pb_buy = is_pb_ck_pullback(df_long, sym, "BUY")
                    is_pb_sell = is_pb_ck_pullback(df_long, sym, "SELL")
            except Exception:
                pass
            is_pb = is_pb_buy or is_pb_sell
            if sector_rsi > 75 and is_pb_buy == False and regime == "STRONG BULL" and not b_tier:
                print(f"V8.8 SECTOR OVERBOUGHT SKIP {sym} - Sector RSI {sector_rsi:.1f} above 75, No PB")
                continue
            score = 0; direction = None; strategy = ""; entry = last; bala_data = None; bala_avwp = False; avwp_val = 0; swing_low_val = 0
            if run_type == "MORNING" and regime in ["STRONG BULL", "SIDEWAYS", "TRANSITION", "VOLATILE"]:
                bd = bala_day_15m_check(sym)
                if bd:
                    bala_data = bd; bala_avwp = True; avwp_val = bd["avwp"]; swing_low_val = bd["swing_low"]
            if run_type == "BTST":
                bt = bala_btst_1h_check(sym, regime)
                if not bt.get("btst_valid") and not b_tier:
                    print(f"BTST SKIP {sym} - {bt.get('reason')} AVWP {bt.get('avwp')} Close {bt.get('close')}")
                    continue
                df_full = get_data(sym, period="2y", interval="1d")
                bf = bala_full_check(sym, df_full, regime) if df_full is not None else None
                if bf:
                    bala_data = bf; bala_avwp = True; avwp_val = bf["avwp"]; swing_low_val = 0
                elif params["btst_need_full"] and regime == "SIDEWAYS" and not b_tier:
                    print(f"BTST SKIP {sym} - Sideways needs Bala Full")
                    continue
            if regime in ["SIDEWAYS", "VOLATILE"]:
                if rng_pct < 1.2:
                    continue
                if abs(last - sup) / last * 100 < 0.8 and rsi < 40:
                    direction = "BUY"; strategy = "Sideways Support Buy"; score = 75
                    if sector_ok: score += 10
                    if rsi < 35: score += 5
                elif abs(last - res) / last * 100 < 0.8 and rsi > 60:
                    direction = "SELL"; strategy = "Sideways Resistance Sell"; score = 75
                    if sector_ok: score += 10
                    if rsi > 65: score += 5
            elif regime == "STRONG BULL":
                lo, hi = params["rsi_buy"]
                if last > e20 and last > e50 and lo < rsi < hi:
                    if last >= res * 0.995:
                        direction = "BUY"; strategy = "Bull Breakout"; score = 85
                    elif abs(last - e20) / last * 100 < 1.0:
                        direction = "BUY"; strategy = "Bull Pullback"; score = 80
            elif regime == "STRONG BEAR":
                lo, hi = params["rsi_sell"]
                if last < e20 and last < e50 and lo < rsi < hi:
                    if last <= sup * 1.005:
                        direction = "SELL"; strategy = "Bear Breakdown"; score = 85
                    elif abs(last - e20) / last * 100 < 1.0:
                        direction = "SELL"; strategy = "Bear Pullback"; score = 80
            else:
                lo, hi = params["rsi_buy"]
                if last > e20 and last > e50 and lo < rsi < hi:
                    if last >= res * 0.995:
                        direction = "BUY"; strategy = "Transition Breakout"; score = 82
                    elif abs(last - e20) / last * 100 < 1.0:
                        direction = "BUY"; strategy = "Transition Pullback"; score = 78
                lo_s, hi_s = params["rsi_sell"]
                if direction is None and last < e20 and last < e50 and lo_s < rsi < hi_s:
                    if last <= sup * 1.005:
                        direction = "SELL"; strategy = "Transition Breakdown"; score = 82
            if bala_avwp and direction is None and run_type == "MORNING":
                if last > e20 and last > e50 and params["allow_buy"]:
                    direction = "BUY"; strategy = "Bala AVWP Day"; score = 80
                elif last < e20 and last < e50 and params["allow_sell"]:
                    direction = "SELL"; strategy = "Bala AVWP Day Short"; score = 80
            if direction == "BUY":
                if sector_rsi > 0 and sector_rsi < params["sector_buy_min"]:
                    print(f"V8.8 SECTOR SKIP BUY {sym} - Sector {sec_sym} RSI {sector_rsi:.1f} below {params['sector_buy_min']} for {regime}")
                    continue
                if not params["allow_buy"]:
                    continue
            if direction == "SELL":
                if sector_rsi > 0 and sector_rsi > params["sector_sell_max"]:
                    print(f"V8.8 SECTOR SKIP SELL {sym} - Sector {sec_sym} RSI {sector_rsi:.1f} above {params['sector_sell_max']} for {regime} (Sector too strong to short)")
                    continue
                if not params["allow_sell"]:
                    continue
            if bala_avwp and direction == "BUY":
                score += 12; score = min(95, score)
                if "Bala" not in strategy:
                    strategy = strategy + " + Bala AVWP"
            if bala_avwp and direction == "SELL":
                score += 12; score = min(95, score)
                if "Bala" not in strategy:
                    strategy = strategy + " + Bala AVWP"
            pb_for_dir = is_pb_buy if direction == "BUY" else (is_pb_sell if direction == "SELL" else False)
            if pb_for_dir and direction:
                score += 15; score = min(98, score); strategy = strategy + " + PB-EMA20 Pullback"
                print(f"V8.8 PB BONUS {sym} {direction} SectorRSI {sector_rsi:.1f} Score {score}")
            if direction:
                sl, tgt, sl_pct, plan = smart_sl(entry, sup, res, atr, direction, run_type, avwp_val, swing_low_val, max_sl_pct_override=params["smart_sl_pct"])
                max_allowed = params["max_sl"]
                if sl_pct > max_allowed or sl_pct < 0.3:
                    print(f"V8.8 SL SKIP {sym} SL {sl_pct:.2f} pct above Max {max_allowed} pct for {regime}")
                    continue
                entry_low = plan["entry_low"]; entry_high = plan["entry_high"]; tgt = plan["t2"]
                qty = int(RISK_PER_TRADE // abs(entry - sl)) if abs(entry - sl) > 0 else 0
                if qty <= 0:
                    continue
                if "Sideways" in strategy:
                    qty = qty // 2
                if b_tier:
                    qty = max(1, qty // 2)
                    strategy = strategy + " [B-TIER Relaxed]"
                results.append({"sym": sym.replace(".NS", ""), "entry": round(entry, 2), "entry_low": entry_low, "entry_high": entry_high, "sl": sl, "tgt": tgt, "t1": plan["t1"], "sl_pct": sl_pct, "dir": direction, "strat": strategy, "score": score, "rsi": round(rsi, 1), "sup": round(sup, 2), "res": round(res, 2), "rng": round(rng_pct, 2), "qty": qty, "src": "Upstox Live" if live_price else "Yahoo", "bala_avwp": bala_avwp, "bala_data": bala_data, "sector_rsi": round(sector_rsi, 1), "is_pb": pb_for_dir, "tier": "B-TIER" if b_tier else "A-TIER"})
        except Exception as e:
            print(f"Scan fail {sym} {e}")
            continue
    results = sorted(results, key=lambda x: x['score'], reverse=True)
    return results[:MAX_TRADES]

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
    print(f"Manual run - Treated as {run_type} at {now.strftime('%H:%M IST')} - Time guard disabled - V8.8")
    if run_type == "MORNING":
        run_label = "MORNING ENTRY - 09:45 IST"
    elif run_type == "BTST":
        run_label = "BTST - 15:00 IST - Buy Today Sell Tomorrow"
    else:
        run_label = "EOD REPORT - 16:30 IST"
    token_msg = "Upstox: OFF - Yahoo Only"
    if UPSTOX_ENABLED:
        health, days = upstox_token_health()
        token_msg = f"Upstox: {health} | Exp {UPSTOX_EXPIRY.strip()} | Base V2 Analytical Token | Success={UPSTOX_SUCCESS_COUNT} Fail={UPSTOX_FAIL_COUNT}"
        print(token_msg)
    else:
        print("No UPSTOX_ANALYTICAL_TOKEN - Using Yahoo only")
    load_instrument_map(); load_nse_isin_map()
    paper_updates = []
    try:
        paper_updates = check_paper_trades()
        if paper_updates:
            print(f"Paper updates: {paper_updates}")
    except Exception as e:
        print(f"Paper check skip {e}")
    paper_txt = format_paper_updates(paper_updates)
    is_thursday = now.weekday() == 3
    print(f"V8.8 Run {run_type} {now} IST")
    regime, adx_v, vix_v, nifty_last, regime_info, is_choppy, data_src = detect_regime_and_choppy()
    print(regime_info)
    print(f"Upstox Stats after Regime: Success={UPSTOX_SUCCESS_COUNT} Fail={UPSTOX_FAIL_COUNT}")
    if is_choppy and run_type in ["MORNING", "BTST"]:
        msg = (f"🚫 <b>FNO V8.8 - NO TRADE - {run_label}</b>\n📅 {now.strftime('%d-%m-%Y %H:%M IST')}\nRegime: <b>CHOPPY - NO TRADE</b>\n{regime_info}\nReason: 3 plus 5 Choppy Tests True\nAction: <b>PROTECT CAPITAL - No Trade</b>\nNext Check: {'3:00 PM IST BTST' if run_type == 'MORNING' else 'Tomorrow 9:45 AM IST'}\n{paper_txt}{token_msg}")
        send_tg(msg); print("Choppy - No Trade"); return
    if run_type == "EOD":
        msg = (f"📊 <b>FNO V8.8 - EOD REPORT - 16:30 IST</b>\n📅 {now.strftime('%d-%m-%Y')}\nRegime Today: <b>{regime}</b>\n{regime_info}\nTomorrow Plan: {'Sideways - Buy at Support / Sell at Resistance, 50 pct size' if regime == 'SIDEWAYS' else ('Bear - Sell Weak Sectors Only, No Long BTST' if regime == 'STRONG BEAR' else regime)}\nThursday Note: {'Tomorrow is Friday - No BTST Today' if is_thursday else 'BTST allowed tomorrow if not Choppy'}\nV8.8 Adaptive: Bull SL 0.9/1.2 pct | Sideways SL 0.6/0.8 pct | Bear SL 0.9/1.2 pct | Sector BUY min 60 Bull / 55 Sideways | Sector SELL max 50 Bear / 45 Sideways\n{paper_txt}{token_msg}\nCapital: Rs 5L Paper")
        send_tg(msg); print("EOD Sent"); return
    if run_type == "BTST" and is_thursday:
        msg = (f"🚫 <b>FNO V8.8 - NO BTST - Thursday - 15:00 IST</b>\nRegime: {regime}\n{regime_info}\nReason: Thursday BTST = Friday Gap Risk High\nAction: Book all BTST, No new BTST\nNext: Tomorrow 9:45 AM IST\n{paper_txt}")
        send_tg(msg); print("Thursday No BTST"); return
    picks = scan_stocks(regime, run_type, b_tier=False)
    print(f"Upstox Stats after A-TIER Scan: Success={UPSTOX_SUCCESS_COUNT} Fail={UPSTOX_FAIL_COUNT}")
    tier_note = "A-TIER"
    if not picks:
        print("V8.8 A-TIER 0 picks - Trying B-TIER Fallback")
        picks = scan_stocks(regime, run_type, b_tier=True)
        tier_note = "B-TIER Relaxed - 50 pct Size"
        print(f"Upstox Stats after B-TIER Scan: Success={UPSTOX_SUCCESS_COUNT} Fail={UPSTOX_FAIL_COUNT}")
    if not picks:
        msg = (f"📊 <b>FNO V8.8 - NO TRADE - {run_label}</b>\n📅 {now.strftime('%d-%m-%Y %H:%M IST')}\nRegime: <b>{regime}</b>\n{regime_info}\nReason: No stock passed - A-TIER and B-TIER both empty - SL too high / Gap above 1.5 pct / Sector Disagree / Range too small / BTST below AVWP / RSI Overheated\n{paper_txt}{token_msg}\nCapital: Rs 5L Paper")
        send_tg(msg); print("No picks - A and B tier empty"); return
    btst_plans = {}
    if run_type == "BTST":
        for p in picks:
            try:
                if p['dir'] == "BUY":
                    plan = record_btst_paper(p['sym'], p['entry'], p['sl'], p['tgt'], direction="BUY", qty=p['qty']); btst_plans[p['sym']] = plan
                else:
                    btst_plans[p['sym']] = btst_gtt_plan(p['entry'], p['sl'], p['tgt'], direction="SELL")
            except Exception as e:
                print(f"Paper BTST record skip {p['sym']} {e}")
    lines = []
    for i, p in enumerate(picks, 1):
        emoji = "🟢" if p['dir'] == "BUY" else "🔴"
        extra = ""
        if run_type == "BTST":
            extra = "\n⏰ Sell: Tomorrow 9:45 AM IST | SL: Close-Based - Exit only if 2x 15-min closes below SL" if p['dir'] == "BUY" else "\n⏰ Sell BTST Short - Cover Tomorrow 9:45 AM IST - PAPER ONLY, No Real Short"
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
        bala_tag = " 🟢 BALA AVWP" if p.get("bala_avwp") else ""; pb_tag = " 📌 PB-EMA20" if p.get("is_pb") else ""; tier_tag = f" [{p.get('tier','A-TIER')}]"
        bala_line = ""
        if p.get("bala_data") and p["bala_data"].get("avwp"):
            bala_line = f"\nAVWP Rs {p['bala_data']['avwp']} | SL_AVWP Rs {p['bala_data'].get('sl_avwp', p['sl'])} Early Entry"
        sector_line = f"\nSector RSI {p.get('sector_rsi', 0)} | Regime {regime}" if p.get('sector_rsi', 0) else f"\nRegime {regime}"
        t1_val = p.get("t1", round(p['entry'] + (p['tgt'] - p['entry']) * 0.5, 2))
        lines.append(f"\n{i}. {emoji} <b>{p['dir']} {p['sym']}</b> at Rs {p['entry']} [{p['src']}]{bala_tag}{pb_tag}{tier_tag}\nStrategy: {p['strat']} | Score: {p['score']}/100 | RSI {p['rsi']}{sector_line}{bala_line}\nEntry: {p.get('entry_low', p['entry'])}-{p.get('entry_high', p['entry'])} (Early) | Support Rs {p['sup']} | Resistance Rs {p['res']} | Range {p['rng']} pct\nSmart SL Rs {p['sl']} ({p['sl_pct']} pct - Adaptive, Buffered, Anti-Hunt, Non-Round)\nT1 Rs {t1_val} (1.5R) | Target Rs {p['tgt']} (2.5R)\nQty: {p['qty']} (Risk Rs {abs(p['entry']-p['sl'])*p['qty']:.0f})\nTrailing: Book 50 pct at T1, Move SL to Breakeven{extra}{paper_line}")
    action_note = "BUY TODAY - Sell Tomorrow 9:45 AM IST" if run_type == "BTST" else "Entry Now - 9:45 AM IST - Do NOT Chase if Gap above 1.5 pct - Entry AVWP ke paas hi lo"
    paper_header = "\n<b>PAPER TRADE ONLY - BTST</b> - No real order placed\n" if run_type == "BTST" else ""
    msg = (f"📊 <b>FNO V8.8 - {run_label} - {tier_note}</b>\n📅 {now.strftime('%d-%m-%Y %H:%M IST')}\nRegime: <b>{regime}</b>\n{regime_info}\nAction: {action_note}\nMax Trades: 2 | Capital: Rs 5L Paper | Risk 1 pct per trade\n{paper_header}{paper_txt}{''.join(lines)}\n\n⚠️ Smart SL: Adaptive - Bull 0.9/1.2 pct / Sideways 0.6/0.8 pct / Bear 0.9/1.2 pct / B-TIER up to 1.5 pct. SL is hidden below Support + Buffer. Exit only on 2x 15-min closes below SL (ignore wick).\n{token_msg}")
    send_tg(msg)
    print(f"V8.8 Complete - {len(picks)} picks sent - {tier_note} | Upstox Final: Success={UPSTOX_SUCCESS_COUNT} Fail={UPSTOX_FAIL_COUNT}")

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(traceback.format_exc())
        try:
            send_tg(f"⚠️ V8.8 Error: {e}")
        except:
            pass

