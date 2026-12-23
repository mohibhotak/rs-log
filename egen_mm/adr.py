#!/usr/bin/env python
# egen_mm/adr.py -- ADR (20 d) och snittomsattning (50 d) for alla noterade aktier, underlag till TradingView-listorna (en gang per ar).
# 2026-12-23 (MBH "uppdatera alla watchlist"/Claude): ny fil. ADR = (snitt av High/Low 20 d - 1) * 100, DolVol50 = Close * snittvolym 50 d (som motorn).
import sys, time
import numpy as np, pandas as pd, yfinance as yf
from hamta import lista

L = lista(); L["y"] = L.Symbol.str.replace(".", "-", regex=False); T = list(L.y); D = []
def hamta(x):
    D.append(yf.download(x, period="6mo", auto_adjust=False, progress=False, threads=True, ignore_tz=True)[["High", "Low", "Close", "Volume"]])
for i in range(0, len(T), 200):
    for f in range(3):
        try: hamta(T[i:i + 200]); break
        except Exception as e: print(i, e); time.sleep(20)
for varv in range(5):   # Yahoo stryper stora hamtningar: ta om det som saknas i sma delar med paus
    har = set().union(*[set(d["Close"].columns[d["Close"].notna().any()]) for d in D]); s = [t for t in T if t not in har]; print("varv", varv, "saknas", len(s), flush=True)
    if len(s) < 100: break
    time.sleep(60)
    for i in range(0, len(s), 50):
        try: hamta(s[i:i + 50])
        except Exception as e: print(i, e)
        time.sleep(2)
rad = {}
for d in D:
    for t in d["Close"].columns:
        x = pd.DataFrame({k: d[k][t] for k in ("High", "Low", "Close", "Volume")}).dropna()
        x = x[(x.Low > 0) & (x.index < pd.Timestamp.now("America/New_York").strftime("%Y-%m-%d"))]   # bara stangda dagar
        if len(x) and (t not in rad or rad[t][0] < len(x)):
            rad[t] = [len(x), str(x.index[-1])[:10], round(x.Close.iloc[-1], 4), round(((x.High / x.Low).tail(20).mean() - 1) * 100, 3) if len(x) >= 20 else "", round(x.Close.iloc[-1] * x.Volume.tail(50).mean()), round(x.Volume.tail(30).mean())]
u = pd.DataFrame([[r.Symbol, r["Security Name"], r["Listing Exchange"], *rad.get(r.y, ["", "", "", "", "", ""])] for _, r in L.iterrows()], columns=["Symbol", "Name", "Ex", "Bars", "Last", "Close", "ADR20", "DolVol50", "AvgVol30"])
u.to_csv(sys.argv[1], index=False); print(len(u), "rader", int((u.Bars != "").sum()), "med kurser")
