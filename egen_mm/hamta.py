#!/usr/bin/env python
# egen_mm/hamta.py -- radata till egen Market Monitor (SectorFlow). Stangning och volym per aktie och dag, split- men INTE utdelningsjusterat (som TC2000).
# 2026-12-23 (MBH "Ja! Bygg"/Claude): ny fil. Provet lagger radata som artefakt, inget i output/.
import io, re, sys, time
import numpy as np, pandas as pd, requests, yfinance as yf

def lista():
    for u in ("https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqtraded.txt", "https://ftp.nasdaqtrader.com/SymbolDirectory/nasdaqtraded.txt"):
        try:
            r = requests.get(u, timeout=60); r.raise_for_status()
            d = pd.read_csv(io.StringIO(r.text), sep="|", dtype=str, keep_default_na=False)
            d = d[(d["Test Issue"] == "N") & (d["ETF"] == "N") & d["Symbol"].str.match(r"^[A-Z]+(\.[A-Z])?$")]
            return d[["Symbol", "Security Name", "Listing Exchange", "Market Category"]].drop_duplicates("Symbol").reset_index(drop=True)
        except Exception as e:
            print("lista", u, e)
    sys.exit("ingen aktielista")

def main(start, ut):
    L = lista(); print(len(L), "symboler"); T = [s.replace(".", "-") for s in L.Symbol]; C, V = [], []
    def hamta(del_):
        d = yf.download(del_, start=start, auto_adjust=False, progress=False, threads=True, ignore_tz=True)
        C.append(d["Close"].astype("float32")); V.append(d["Volume"].astype("float32"))
    for i in range(0, len(T), 200):
        for f in range(3):
            try: hamta(T[i:i + 200]); break
            except Exception as e: print(i, e); time.sleep(20)
        if i % 1000 == 0: print(i, flush=True)
    c = pd.concat(C, axis=1); saknas = [t for t in T if t not in c.columns or c[t].notna().sum() == 0]; print("saknas", len(saknas))
    if saknas:
        for i in range(0, len(saknas), 100): hamta(saknas[i:i + 100])
    c, v = (pd.concat(x, axis=1) for x in (C, V))
    ok = c.notna().any(); c, v = c.loc[:, ok], v.loc[:, ok]; k = ~c.columns.duplicated(); c, v = c.loc[:, k], v.loc[:, k]
    np.savez_compressed(ut, c=c.values, v=v.values, d=np.array([str(x)[:10] for x in c.index]), t=np.array(list(c.columns)))
    L.to_csv("lista.csv", index=False); print(c.shape, c.index[0], c.index[-1], "sista dagen", int(c.iloc[-1].notna().sum()))

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
