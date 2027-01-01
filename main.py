# ============================================================
# FNO V9.1 COMPLETE - REGIME + CHARTINK + BALA AVWP + B-TIER + SELL GUARD
# V9.0 Base + V9.1 Fix: Token 3 Naam + SELL Contradiction Guard + Yahoo Stale Block
# PAPER ONLY - No live order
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
# V9.1 FIX: Teenon naam try karo
UPSTOX_TOKEN = os.getenv("UPSTOX_ANALYTICAL_TOKEN", "") or os.getenv("UPSTOX_ACCESS_TOKEN", "") or os.getenv("UPSTOX_TOKEN", "")
UPSTOX_EXPIRY = os.getenv("UPSTOX_TOKEN_EXPIRY", "2027-11-14")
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
    "LTIM": "LTIM",
    "JUPITERWAGONS": "JWL", "JWL": "JWL",
    "FINO
