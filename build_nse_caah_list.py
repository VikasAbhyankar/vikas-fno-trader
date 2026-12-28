# build_nse_cash_list.py - Build full NSE Cash universe once
# Source: Upstox Instrument Master - https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz
import requests, gzip, json, pandas as pd

URL = "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz"

print("Downloading NSE Instrument Master...")
r = requests.get(URL, timeout=120)
data = json.loads(gzip.decompress(r.content))

rows = []
for inst in data:
    # Only NSE Cash Equity - NSE_EQ, EQ type, not SME / not Futures / not Options
    # Upstox fields: exchange, instrument_type, segment, name, trading_symbol, instrument_key
    if inst.get("exchange") != "NSE":
        continue
    if inst.get("segment") != "NSE_EQ":
        continue
    if inst.get("instrument_type") not in ["EQ", "EQUITY"]:
        # Some files use "EQ", some use empty - keep EQ only
        continue
    sym = inst.get("trading_symbol", "")
    # Skip SME / test / debentures - keep only normal equity symbols
    # SME symbols often have no extra marker, but we filter by lot_size / tick etc if needed
    # Keep all, Chartink filters (Close >100, Volume etc) will remove junk later
    if not sym or sym.endswith("-SM") or "-BE" in sym:
        continue
    rows.append({
        "symbol": sym,
        "instrument_key": inst.get("instrument_key"),
        "name": inst.get("name", ""),
        "lot_size": inst.get("lot_size", 1),
        "tick_size": inst.get("tick_size", 0.05),
        "exchange": inst.get("exchange"),
        "segment": inst.get("segment"),
    })

df = pd.DataFrame(rows).drop_duplicates("symbol").sort_values("symbol")
df.to_csv("nse_cash_list.csv", index=False)
print(f"Total NSE Cash Equity stocks: {len(df)}")
print(df.head(10).to_string())
print(f"Saved to nse_cash_list.csv")
