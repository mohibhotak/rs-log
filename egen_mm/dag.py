#!/usr/bin/env python
# egen_mm/dag.py -- SectorFlows egen Market Monitor: en rad per borsdag i output/market_monitor.csv.
# Laser kursfilen som RS-jobbet redan hamtat (data/price_history.json), ingen egen kurshamtning. Matten: egen_mm/rakna.py (Bondes definitioner).
# FARDIGA DAGAR ANDRAS ALDRIG: bara dagar efter sista raden laggs till. Skalet: omvanda splittar skriver om gamla kurser, sa historik som raknas i
# efterhand far for manga aktier over 5 dollar (manad ned 25 %: 1,3-1,9 ganger for hogt efter nagra manader).
# Source: "live" = raknad samma kvall eller natten efter, "backfill" = raknad i efterhand.
# 2026-12-23 (MBH "Ja!"/Claude): ny fil (samma dag: vantar om dagen fore ar tom hos Yahoo). Korrs som eget steg i output.yml och kan aldrig stoppa RS-jobbet.
# 2026-12-29 (MBH 12:30 "Ja!"/Claude): ADR (utlandska bolag, ca 260) raknas inte langre. Stockbee har dem inte: med ADR var kvartalstalen 4,5 % for hoga.
# Alla dagar fran 2026-12-01 raknades om en gang samma dag, sa att serien ar enhetlig.
# 2027-01-01 (MBH 12:58 "Inkludera dem igen ... De ska inkluderas i statistik"/Claude): ADR raknas igen (ARM, FUTU m.fl., 259 st). 14:06 "kor!": aven 54 som typ() tog for pref/unit (BIDU, NIO, SE m.fl.). Alla dagar fran 2026-12-01 omraknade en gang.
# 2026-12-30 (MBH 23:06/Claude): output/mm_listor.csv = aktierna bakom talen for SENASTE raden (samma matt, samma urval), for klick i Grafer.
import os, sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from egen_mm.fran_rs import las
from egen_mm.hamta import lista
from egen_mm.rakna import matt, typ

UT = Path(__file__).resolve().parent.parent / "output" / "market_monitor.csv"
LISTOR = UT.with_name("mm_listor.csv")
START = "2026-12-01"
ALLA, NYSE = {"aktie", "adr", "trust", "lp", "spac", "fond"}, {"aktie", "adr", "trust", "lp"}
KOL = [("Up4", "up4"), ("Dn4", "dn4"), ("UpQ25", "upq"), ("DnQ25", "dnq"), ("UpM25", "upm25"), ("DnM25", "dnm25"), ("UpM50", "upm50"), ("DnM50", "dnm50"), ("Up13_34", "upd34"), ("Dn13_34", "dnd34"), ("Stocks", "n")]

def rakna(C, V, L):
    """C, V = dag x aktie. L = index aktie, kolumner ty, ex. Ger en rad per dag."""
    ok = C.notna().sum(axis=1) > 0.5 * C.notna().sum(axis=1).median(); C, V = C[ok], V[ok]
    m = matt(C, V); a = L.ty.isin(ALLA).reindex(C.columns, fill_value=False).values
    u = pd.DataFrame({k: m[f].loc[:, a].sum(axis=1) for k, f in KOL}).astype(int)
    for n in (5, 10): u[f"R{n}"] = (u.Up4.rolling(n).sum() / u.Dn4.rolling(n).sum()).round(2)
    b = (L.ty.isin(NYSE) & (L.ex == "N")).reindex(C.columns, fill_value=False).values
    raw = 100 * m["over40"].loc[:, b].sum(axis=1) / m["n40"].loc[:, b].sum(axis=1)
    u["T2108"] = (-0.25 + 0.855 * raw).round(2); u["Above40"] = raw.round(2)   # omraknad till Wordens skala, prov 2026: medianfel 0,7, storsta 3,1
    return u

def skriv_listor(C, V, L, rad, ny=True):
    """rad = sista raden i market_monitor.csv. En rad per matt: Key,Count,Tickers,Row (Row = talet i raden). ny = raden skrevs i samma korning: antalen maste vara lika.
    Kors jobbet om senare kan enstaka kurser vara rattade. Raden andras aldrig, sa da far listan skilja hogst 10 aktier eller 5 % (Row visar talet)."""
    ok = C.notna().sum(axis=1) > 0.5 * C.notna().sum(axis=1).median(); C, V = C[ok], V[ok]
    x = str(rad["Date"])
    if x not in C.index: print("listor: dagen saknas", x); return False
    m = matt(C, V); a = L.ty.isin(ALLA).reindex(C.columns, fill_value=False).values; ut = [f"Date,{x},,"]
    for k, f in KOL:
        if k == "Stocks": continue
        t = m[f].loc[x]; t = sorted(t.index[(t.fillna(False).astype(bool)).values & a])
        n = int(float(rad[k]))
        if len(t) != n:
            print("listor: antalet skiljer", k, len(t), n)
            if ny or abs(len(t) - n) > max(10, 0.05 * n): return False
        ut.append(f"{k},{len(t)},{' '.join(t)},{n}")
    LISTOR.write_text("\n".join(ut) + "\n"); print("listor:", x, len(ut) - 1, "matt"); return True

def klar_dag(nu=None):
    """Senaste dag som far skrivas: i dag forst 16:20 New York."""
    n = nu or datetime.now(ZoneInfo("America/New_York"))
    return (n if n.hour * 60 + n.minute >= 980 else n - timedelta(days=1)).strftime("%Y-%m-%d")

def main():
    gammal = pd.read_csv(UT, dtype=str) if UT.exists() else pd.DataFrame()
    sist = gammal.Date.max() if len(gammal) else ""
    try: C, V, d, spy = las()
    except FileNotFoundError: print("ingen kursfil (RS-jobbet hoppade over) -- inget att gora"); return
    C.index = V.index = d; grans = klar_dag()
    nya = [x for x in d if x > sist and x >= START and x <= grans]
    if not nya and not len(gammal): return
    L = lista(); L.index = L.Symbol.str.replace(".", "-"); L["ty"] = [typ(s, n) for s, n in zip(L.Symbol, L["Security Name"])]; L["ex"] = L["Listing Exchange"]
    if not nya:
        print("inga nya dagar efter", sist)
        if not LISTOR.exists() or LISTOR.read_text()[:16] != f"Date,{sist}"[:16]: skriv_listor(C, V, L, gammal.iloc[-1], ny=False)
        return
    u = rakna(C, V, L); u = u.loc[[x for x in nya if x in u.index]]
    med = u.Stocks.median() if not len(gammal) else pd.to_numeric(gammal.Stocks).tail(10).median()
    # Lucka hos Yahoo dagen fore (tom stangning): da blir "4 % i dag" en tvadagarsrorelse. Vanta, dagen tas nasta natt.
    har = C.notna().sum(axis=1); hel = har.median(); fore = {x: d[d.index(x) - 1] for x in u.index if d.index(x)}
    lucka = [x for x in u.index if x in fore and har.get(fore[x], 0) < 0.9 * hel]
    dalig = u.index[(u.Stocks < 0.95 * med) | u.index.isin(lucka)]
    if lucka: print("dagen fore har for fa kurser:", lucka)
    if len(dalig): print("for fa aktier, vantar:", list(dalig)); u = u.loc[:dalig[0]].iloc[:-1]
    if not len(u): return
    u["SPY"] = spy.reindex(u.index).round(2)
    u["Source"] = ["live" if (datetime.strptime(grans, "%Y-%m-%d") - datetime.strptime(x, "%Y-%m-%d")).days <= (3 if datetime.strptime(x, "%Y-%m-%d").weekday() == 4 else 1) else "backfill" for x in u.index]
    u.insert(2, "R5", u.pop("R5")); u.insert(3, "R10", u.pop("R10")); u.index.name = "Date"; u = u.reset_index().astype(str)
    alla = pd.concat([gammal, u], ignore_index=True)
    assert alla.Date.is_monotonic_increasing and alla.Date.is_unique
    tmp = UT.with_suffix(".tmp"); alla.to_csv(tmp, index=False); os.replace(tmp, UT); print(u.to_string())
    skriv_listor(C, V, L, alla.iloc[-1])

if __name__ == "__main__": main()
