# ============================================================
# FNO V9.0 - REGIME ADAPTIVE + CHARTINK + TELEGRAM 400 FIX + B-TIER
# V8.8 Base + V9.0 Patch: Chartink Filter + Friend IDs in Secrets + Instrument Cache
# Timing: 9:45 AM / 3:00 PM BTST / 4:30 PM IST - RUNS ANYTIME
# Data: Upstox Live (V2 Analytical Token) + Yahoo Fallback
# Capital: Rs 5L Paper, Risk 1% = Rs 5000, Max 2 Trades
# PAPER ONLY - No live order, No real GTT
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

# --- V9.0 FIX: FRIEND IDS AB SECRETS SE - CODE ME KOI ID NAHI ---
FRIEND_IDS_ENV = os.getenv("TELEGRAM_FRIEND_IDS", "")
def get_all_ids():
    ids = []
    if CHAT_ID_ENV:
        for x in str(CHAT_ID_ENV).split(","):
            x = x.strip()
            if x and x not in ids: ids.append(x)
    if FRIEND_IDS_ENV:
        for x in str(FRIEND_IDS_ENV).split(","):
            x = x.strip()
            if x and x not in ids: ids.append(x)
    return ids
ALL_IDS = get_all_ids()

YAHOO_MAP = {
    "ZOMATO": "ETERNAL", "ETERNAL": "ETERNAL",
    "MAZAGON": "MAZDOCK", "MAZDOCK": "MAZDOCK", "MCDOWELL-N": "UNITEDSPIRITS", "UNITEDSPIRITS": "UNITEDSPIRITS",
    "AMARAJABAT": "AMARA", "AMARA": "AMARA", "CITYUNION": "CUB", "CUB": "CUB",
    "PIDILIT": "PIDILITIND", "PIDILITIND": "PIDILITIND", "LTIM": "LTIM",
    "JUPITERWAGONS": "JWL", "JWL": "JWL", "FINOLEX": "FINOLEXIND", "FINOLEXIND": "FINOLEXIND",
    "DALMIABHA": "DALBHARAT", "PRISMJOHN": "PRISMJOHNSON", "SAGAR": "SAGCEM", "SOMANY": "SOMANYCERA",
    "KALYAN": "KALYANKJIL", "BANKOFMAHA": "MAHABANK", "KARNATAKA": "KTKBANK", "JANA": "JANASFB",
    "SURYO": "SURYODAY", "ARMAN": "ARMANFIN", "FIVE-STAR": "FIVESTAR", "PIRAMAL": "PEL",
    "GEOJIT": "GEOJITFSL", "SMC": "SMCGLOBAL", "PURAVANKARA": "PURVA", "INDOCOUNT": "ICIL",
    "PAGE": "PAGEIND", "APL": "APLAPOLLO", "GARDENREACH": "GRSE",
    "LAXMI": "LXCHEM", "GANDHARTU": "GANDHAR", "SHAKTI": "SHAKTIPUMP",
    # V9.0: TATAMOTORS hataya - Ab Yahoo pe TATAMOTORS.NS hi sahi hai
}

_INSTRUMENT_MAP = {}
_INSTRUMENT_LOADED = False
_NSE_ISIN_MAP = {}
_NSE_ISIN_LOADED = False

def load_instrument_map():
    global _INSTRUMENT_MAP, _INSTRUMENT_LOADED
    if _INSTRUMENT_LOADED: return _INSTRUMENT_MAP
    _INSTRUMENT_LOADED = True
    # V9.0: Pehle Local Cache check karo - Har Run me Download mat karo
    cache_file = "instrument_cache.json"
    try:
        if os.path.exists(cache_file):
            with open(cache_file) as f:
                _INSTRUMENT_MAP = json.load(f)
            if len(_INSTRUMENT_MAP) > 1000:
                print(f"Instrument Master from Cache: {len(_INSTRUMENT_MAP)} symbols")
                return _INSTRUMENT_MAP
    except: pass
    try:
        print("Loading Upstox Instrument Master...")
        r = requests.get("https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz", timeout=60)
        if r.status_code != 200: return {}
        items = json.loads(gzip.decompress(r.content))
        count = 0
        for it in items:
            try:
                sym = str(it.get("trading_symbol","")).strip().upper()
                name = str(it.get("name","")).strip().upper()
                key = str(it.get("instrument_key","")); seg = str(it.get("segment",""))
                if not key or seg != "NSE_EQ": continue
                if sym and sym not in _INSTRUMENT_MAP:
                    _INSTRUMENT_MAP[sym] = key; count += 1
                if name and name not in _INSTRUMENT_MAP: _INSTRUMENT_MAP[name] = key
                clean = sym.replace("-","").replace("_","").replace(" ","")
                if clean and clean not in _INSTRUMENT_MAP: _INSTRUMENT_MAP[clean] = key
            except: continue
        print(f"Instrument Master loaded: {count} NSE_EQ symbols")
        try:
            with open(cache_file,"w") as f: json.dump(_INSTRUMENT_MAP,f)
        except: pass
        return _INSTRUMENT_MAP
    except Exception as e:
        print(f"Instrument Master load err: {e}"); return {}

def load_nse_isin_map():
    global _NSE_ISIN_MAP, _NSE_ISIN_LOADED
    if _NSE_ISIN_LOADED: return _NSE_ISIN_MAP
    _NSE_ISIN_LOADED = True
    try:
        r = requests.get("https://archives.nseindia.com/content/equities/EQUITY_L.csv", headers={"User-Agent":"Mozilla/5.0"}, timeout=30)
        if r.status_code != 200: return {}
        df = pd.read_csv(io.StringIO(r.text))
        sym_col = next((c for c in df.columns if str(c).strip().upper()=="SYMBOL"), None)
        isin_col = next((c for c in df.columns if "ISIN" in str(c).strip().upper()), None)
        if not sym_col or not isin_col: return {}
        for _, row in df.iterrows():
            try:
                sym=str(row[sym_col]).strip().upper(); isin=str(row[isin_col]).strip().upper()
                if sym and isin.startswith("INE"): _NSE_ISIN_MAP[sym]=isin
            except: continue
        print(f"NSE ISIN map loaded: {len(_NSE_ISIN_MAP)} symbols")
        return _NSE_ISIN_MAP
    except Exception as e:
        print(f"NSE ISIN load err: {e}"); return {}

def upstox_headers(): return {"Authorization": f"Bearer {UPSTOX_TOKEN.strip()}", "Accept": "application/json"}
def to_upstox_key(yahoo_sym):
    if yahoo_sym == "^NSEI": return "NSE_INDEX|Nifty 50"
    if yahoo_sym == "^NSEBANK": return "NSE_INDEX|Nifty Bank"
    if yahoo_sym == "^INDIAVIX": return "NSE_INDEX|India VIX"
    base = yahoo_sym.replace(".NS","").upper().strip()
    m = load_instrument_map()
    cands = []
    if base in YAHOO_MAP: cands.append(YAHOO_MAP[base].upper())
    cands += [base, base.replace("-","").replace("_",""), base.replace("-","_"), base.replace("_","-")]
    for c in cands:
        if c in m: return m[c]
    nse_map = load_nse_isin_map()
    for c in cands:
        if c in nse_map:
            key=f"NSE_EQ|{nse_map[c]}"; _INSTRUMENT_MAP[c]=key; _INSTRUMENT_MAP[base]=key; return key
    return f"NSE_EQ|{base}"

def upstox_live_price(ikey):
    global UPSTOX_SUCCESS_COUNT
    if not UPSTOX_ENABLED: return None
    try:
        r = requests.get(f"{UPSTOX_BASE}/market-quote/quotes", headers=upstox_headers(), params={"instrument_key":ikey}, timeout=10)
        if r.status_code==200:
            UPSTOX_SUCCESS_COUNT+=1
            q=r.json().get("data",{}).get(ikey,{})
            lp=q.get("last_price") or q.get("ltp")
            if lp: return float(lp)
    except: pass
    return None

def upstox_candles_to_df(candles):
    if not candles: return None
    try:
        cols=["ts","Open","High","Low","Close","Volume","OI"] if len(candles[0])>5 else ["ts","Open","High","Low","Close","Volume"]
        df=pd.DataFrame(candles,columns=cols); df=df[["ts","Open","High","Low","Close","Volume"]]
        df["ts"]=pd.to_datetime(df["ts"]); df=df.set_index("ts").sort_index()
        for c in ["Open","High","Low","Close","Volume"]: df[c]=pd.to_numeric(df[c],errors="coerce")
        return df
    except: return None
def resample_to_15m(df):
    if df is None or len(df)<15: return None
    try: return df.copy().resample("15min").agg({"Open":"first","High":"max","Low":"min","Close":"last","Volume":"sum"}).dropna()
    except: return None
def resample_to_1h(df):
    if df is None or len(df)<2: return None
    try: return df.copy().resample("1h").agg({"Open":"first","High":"max","Low":"min","Close":"last","Volume":"sum"}).dropna()
    except: return None

def get_upstox_candles(symbol, interval="day", days_back=365):
    global UPSTOX_SUCCESS_COUNT, UPSTOX_FAIL_COUNT
    if not UPSTOX_ENABLED: return None
    try:
        ikey=to_upstox_key(symbol); ikey_enc=urllib.parse.quote(ikey,safe="")
        now=datetime.now(IST); to_date=now.strftime("%Y-%m-%d"); from_date=(now-timedelta(days=days_back)).strftime("%Y-%m-%d")
        if interval=="15minute":
            r=requests.get(f"{UPSTOX_BASE}/historical-candle/intraday/{ikey_enc}/1minute", headers=upstox_headers(), timeout=25)
            if r.status_code!=200: return None
            UPSTOX_SUCCESS_COUNT+=1; df1=upstox_candles_to_df(r.json().get("data",{}).get("candles",[]))
            return resample_to_15m(df1) if df1 is not None else None
        if interval=="1hour":
            r=requests.get(f"{UPSTOX_BASE}/historical-candle/intraday/{ikey_enc}/30minute", headers=upstox_headers(), timeout=20)
            if r.status_code!=200: return None
            UPSTOX_SUCCESS_COUNT+=1; df30=upstox_candles_to_df(r.json().get("data",{}).get("candles",[]))
            return resample_to_1h(df30) if df30 is not None else None
        if interval=="30minute": url=f"{UPSTOX_BASE}/historical-candle/intraday/{ikey_enc}/30minute"
        else: url=f"{UPSTOX_BASE}/historical-candle/{ikey_enc}/{interval}/{to_date}/{from_date}"
        r=requests.get(url, headers=upstox_headers(), timeout=25)
        if r.status_code!=200:
            UPSTOX_FAIL_COUNT+=1; return None
        UPSTOX_SUCCESS_COUNT+=1
        return upstox_candles_to_df(r.json().get("data",{}).get("candles",[]))
    except: return None

def upstox_token_health():
    try:
        clean=str(UPSTOX_EXPIRY).strip().strip('"').strip("'").split(" ")[0]
        exp=datetime.strptime(clean,"%Y-%m-%d").date(); days=(exp-datetime.now(IST).date()).days
        if days<0: return "EXPIRED",days
        if days<30: return f"EXPIRING in {days}d - Renew Soon",days
        return f"OK - {days}d left",days
    except: return "OK",999

PAPER_FILE="paper_trades.csv"; PAPER_QTY_DEFAULT=100
def btst_gtt_plan(entry,sl,tgt,direction="BUY"):
    entry=float(entry); sl=float(sl); tgt=float(tgt)
    if direction=="BUY": return {"entry":round(entry,2),"sl_gtt":round(sl*0.995,2),"t1":round(entry+(tgt-entry)*0.5,2),"t2":round(tgt,2)}
    return {"entry":round(entry,2),"sl_gtt":round(sl*1.005,2),"t1":round(entry-(entry-tgt)*0.5,2),"t2":round(tgt,2)}
def record_btst_paper(symbol,entry,sl,tgt,direction="BUY",qty=None):
    try:
        plan=btst_gtt_plan(entry,sl,tgt,direction); qty=qty or PAPER_QTY_DEFAULT
        exists=os.path.exists(PAPER_FILE)
        if exists:
            try:
                with open(PAPER_FILE) as rf:
                    for r in csv.DictReader(rf):
                        if r.get("date")==datetime.now(IST).strftime("%Y-%m-%d") and r.get("bot")=="BOT2_BTST" and r.get("symbol")==symbol and r.get("status")=="OPEN":
                            return plan
            except: pass
        with open(PAPER_FILE,"a",newline="") as f:
            w=csv.writer(f)
            if not exists: w.writerow(["date","bot","symbol","entry","sl","t1","t2","qty","status","exit_price","pnl","exit_reason"])
            w.writerow([datetime.now(IST).strftime("%Y-%m-%d"),"BOT2_BTST",symbol,plan["entry"],plan["sl_gtt"],plan["t1"],plan["t2"],qty,"OPEN","","",""])
        return plan
    except: return btst_gtt_plan(entry,sl,tgt,direction)
def check_paper_trades():
    updates=[]
    if not os.path.exists(PAPER_FILE): return updates
    try:
        with open(PAPER_FILE) as f: rows=list(csv.DictReader(f))
        changed=False
        for r in rows:
            if r.get("status")!="OPEN": continue
            symbol=r.get("symbol","")
            try:
                entry=float(r.get("entry") or 0); sl=float(r.get("sl") or 0); t1=float(r.get("t1") or 0); t2=float(r.get("t2") or 0); qty=float(r.get("qty") or PAPER_QTY_DEFAULT)
                if entry<=0: continue
                cmp_price=None
                if UPSTOX_ENABLED:
                    # V9.0 FIX: .NS hatake bhejo - Pehle galat Key ban raha tha
                    clean_sym=symbol.replace(".NS","")
                    cmp_price=upstox_live_price(to_upstox_key(clean_sym))
                if not cmp_price:
                    df=get_data(symbol if symbol.endswith(".NS") else symbol+".NS", period="5d", interval="1d")
                    if df is not None and len(df)>0: cmp_price=float(df['Close'].iloc[-1])
                if not cmp_price: continue
                pnl_pct=(cmp_price-entry)/entry*100
                if cmp_price<=sl:
                    pnl=round((cmp_price-entry)*qty,2); r["status"]="CLOSED_SL"; r["exit_price"]=cmp_price; r["pnl"]=pnl; r["exit_reason"]="SL HIT"
                    updates.append(f"{symbol} PAPER EXIT - SL HIT at {cmp_price:.0f} P and L {pnl_pct:.1f} pct Rs {pnl:.0f} (PAPER)"); changed=True
                elif t2>0 and cmp_price>=t2:
                    pnl=round((cmp_price-entry)*qty,2); r["status"]="CLOSED_T2"; r["exit_price"]=cmp_price; r["pnl"]=pnl; r["exit_reason"]="T2 HIT"
                    updates.append(f"{symbol} PAPER EXIT - T2 HIT at {cmp_price:.0f} P and L {pnl_pct:.1f} pct Rs {pnl:.0f} (PAPER)"); changed=True
                elif t1>0 and cmp_price>=t1 and r.get("exit_reason")!="T1_HIT":
                    pnl_50=round((t1-entry)*(qty*0.5),2); r["exit_reason"]="T1_HIT"
                    updates.append(f"{symbol} PAPER T1 HIT at {t1:.0f} Book 50 pct Rs {pnl_50:.0f} | Trail SL to Entry {entry:.0f} (PAPER)"); changed=True
            except: continue
        if changed:
            with open(PAPER_FILE,"w",newline="") as f:
                w=csv.DictWriter(f,fieldnames=["date","bot","symbol","entry","sl","t1","t2","qty","status","exit_price","pnl","exit_reason"]); w.writeheader(); w.writerows(rows)
        return updates
    except: return updates
def format_paper_updates(u):
    if not u: return ""
    return "\n--- PAPER TRADE UPDATES (VIRTUAL) ---\n" + "\n".join(u) + "\n-----------------------------------\n"

# --- STOCK LISTS - V8.8 wali hi ---
FNO_STOCKS = ["RELIANCE.NS","TCS.NS","HDFCBANK.NS","INFY.NS","ICICIBANK.NS","SBIN.NS","LT.NS","ITC.NS","TITAN.NS","AXISBANK.NS","KOTAKBANK.NS","HINDUNILVR.NS","ASIANPAINT.NS","MARUTI.NS","BAJFINANCE.NS","BAJAJFINSV.NS","TATAMOTORS.NS","TATASTEEL.NS","JSWSTEEL.NS","HINDALCO.NS","NTPC.NS","POWERGRID.NS","ONGC.NS","COALINDIA.NS","BPCL.NS","ADANIENT.NS","ADANIPORTS.NS","GRASIM.NS","ULTRACEMCO.NS","SHRIRAMFIN.NS","M&M.NS","EICHERMOT.NS","HEROMOTOCO.NS","BAJAJ-AUTO.NS","DRREDDY.NS","SUNPHARMA.NS","CIPLA.NS","DIVISLAB.NS","APOLLOHOSP.NS","WIPRO.NS","TECHM.NS","HCLTECH.NS","LTIM.NS","TATACONSUM.NS","NESTLEIND.NS","BRITANNIA.NS","VEDL.NS","SAIL.NS","NHPC.NS","TATAPOWER.NS","SIEMENS.NS","HAVELLS.NS","BEL.NS","HAL.NS","IRCTC.NS","ETERNAL.NS","PAYTM.NS","NYKAA.NS","DMART.NS","TRENT.NS","PIDILITIND.NS","AMBUJACEM.NS","ACC.NS","BHARTIARTL.NS","JIOFIN.NS","HDFCLIFE.NS","SBILIFE.NS","ICICIPRULI.NS","LICI.NS","RECLTD.NS","PFC.NS","CANBK.NS","PNB.NS","BANKBARODA.NS","INDUSINDBK.NS","FEDERALBNK.NS","IDFCFIRSTB.NS","MUTHOOTFIN.NS","CHOLAFIN.NS","TATACHEM.NS","UPL.NS","SRF.NS","PIIND.NS","ALKEM.NS","TORNTPHARM.NS","AUROPHARMA.NS","LUPIN.NS","BIOCON.NS","COLPAL.NS","DABUR.NS","MARICO.NS","GODREJCP.NS","UBL.NS","INDIGO.NS","UNITEDSPIRITS.NS","TATACOMM.NS","BOSCHLTD.NS","ABB.NS","CUMMINSIND.NS","LTTS.NS","PERSISTENT.NS","COFORGE.NS","MPHASIS.NS","HINDPETRO.NS","GAIL.NS","PETRONET.NS","IGL.NS","MGL.NS","CONCOR.NS","NMDC.NS","HINDCOPPER.NS","JINDALSTEL.NS","ASHOKLEY.NS","TVSMOTOR.NS","BALKRISIND.NS","MRF.NS","APOLLOTYRE.NS","EXIDEIND.NS","AMARA.NS","VOLTAS.NS","BLUESTARCO.NS","CROMPTON.NS","DIXON.NS","KAYNES.NS","CGPOWER.NS","SUZLON.NS","BHEL.NS","IRFC.NS","RVNL.NS","MAZDOCK.NS","COCHINSHIP.NS","HUDCO.NS","IREDA.NS","NBCC.NS","PNBHOUSING.NS","MANAPPURAM.NS","POONAWALLA.NS","ABCAPITAL.NS","AUBANK.NS","YESBANK.NS","UNIONBANK.NS","INDIANB.NS","BANKINDIA.NS","MAHABANK.NS","CENTRALBK.NS","IOB.NS","UCOBANK.NS","PSB.NS","J&KBANK.NS","KARURVYSYA.NS","CUB.NS","RBLBANK.NS","BANDHANBNK.NS"]
PB_STOCKS = ["NUVAMA.NS","ZYDUSLIFE.NS","TIPSMUSIC.NS","SHRINGARMS.NS","MARINE.NS","DCBBANK.NS","SAREGAMA.NS","ADANIPORTS.NS","PVRINOX.NS","TITAN.NS","COFORGE.NS","LAURUSLABS.NS","KOVAI.NS","MANOMAY.NS"]
ALL_SCAN_STOCKS = list(dict.fromkeys(FNO_STOCKS + PB_STOCKS))
SECTOR_MAP = {"RELIANCE.NS":"^CNXENERGY","HDFCBANK.NS":"^NSEBANK","ICICIBANK.NS":"^NSEBANK","SBIN.NS":"^NSEBANK","AXISBANK.NS":"^NSEBANK","KOTAKBANK.NS":"^NSEBANK","INFY.NS":"^CNXIT","TCS.NS":"^CNXIT","WIPRO.NS":"^CNXIT","TECHM.NS":"^CNXIT","HCLTECH.NS":"^CNXIT","TATAMOTORS.NS":"^CNXAUTO","M&M.NS":"^CNXAUTO","MARUTI.NS":"^CNXAUTO","BAJAJ-AUTO.NS":"^CNXAUTO","HEROMOTOCO.NS":"^CNXAUTO","TATASTEEL.NS":"^CNXMETAL","JSWSTEEL.NS":"^CNXMETAL","HINDALCO.NS":"^CNXMETAL","SUNPHARMA.NS":"^CNXPHARMA","DRREDDY.NS":"^CNXPHARMA","CIPLA.NS":"^CNXPHARMA","DIVISLAB.NS":"^CNXPHARMA","ITC.NS":"^CNXFMCG","HINDUNILVR.NS":"^CNXFMCG","NESTLEIND.NS":"^CNXFMCG","TATAPOWER.NS":"^CNXENERGY","NTPC.NS":"^CNXENERGY","ONGC.NS":"^CNXENERGY","POWERGRID.NS":"^CNXENERGY","ZYDUSLIFE.NS":"^CNXPHARMA","LAURUSLABS.NS":"^CNXPHARMA","AUROPHARMA.NS":"^CNXPHARMA","LUPIN.NS":"^CNXPHARMA","TORNTPHARM.NS":"^CNXPHARMA","ALKEM.NS":"^CNXPHARMA","BIOCON.NS":"^CNXPHARMA","APOLLOHOSP.NS":"^CNXHEALTHCARE","KOVAI.NS":"^CNXHEALTHCARE","DCBBANK.NS":"^NSEBANK","FEDERALBNK.NS":"^NSEBANK","IDFCFIRSTB.NS":"^NSEBANK","INDUSINDBK.NS":"^NSEBANK","PNB.NS":"^NSEBANK","CANBK.NS":"^NSEBANK","BANKBARODA.NS":"^NSEBANK","YESBANK.NS":"^NSEBANK","AUBANK.NS":"^NSEBANK","CUB.NS":"^NSEBANK","RBLBANK.NS":"^NSEBANK","BANDHANBNK.NS":"^NSEBANK","NUVAMA.NS":"^CNXFINANCE","BAJFINANCE.NS":"^CNXFINANCE","BA
