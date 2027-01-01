#!/usr/bin/env python
# egen_mm/rakna.py -- raknar Bondes matt (stockbee.blogspot.com 2014-08 och 2011-08) pa radatan, uppdelat pa bors, papperstyp och historiklangd.
# Antalen kan laggas ihop, sa olika urval gar att jamfora utan att radatan lamnar korningen.
# 2026-12-23 (MBH/Claude): ny fil. Samma dag: utrakningen flyttad till matt(), delas med dag.py.
import sys
import numpy as np, pandas as pd

def typ(s, n):
    n = " " + n.lower() + " "
    if "warrant" in n: return "warrant"
    if " right" in n and "rights" in n or n.rstrip().endswith("right"): return "ratt"
    if "american depositary" in n and "prefer" not in n: return "adr"   # 2027-01-01 (MBH 14:06 "kor!"/Claude): fore unit/pref, annars missades 54 ADR (BIDU, NIO, SE ...)
    if " unit" in n and "partner" not in n and "beneficial" not in n: return "unit"
    if "preferred" in n or "preference" in n or "% series" in n or "depositary shares, each" in n or "1/1000" in n: return "pref"
    if " notes" in n or "debenture" in n or "% senior" in n or "subordinated" in n or " due 20" in n: return "obligation"
    if "fund" in n or "closed end" in n or "closed-end" in n: return "fond"
    if "american depositary" in n or " ads" in n or " adr" in n or "depositary" in n: return "adr"
    if "acquisition" in n: return "spac"
    if "trust" in n or "beneficial" in n: return "trust"
    if "partner" in n or " lp " in n or " l.p." in n: return "lp"
    return "aktie"

def matt(C, V):
    """Alla matt som sant/falskt per dag och aktie. C, V = stangning och volym (dag x aktie)."""
    har = C.notna()
    C2 = C.ffill(limit=5)
    dv = C2.rolling(20, min_periods=20).mean() * V.fillna(0).rolling(20, min_periods=20).mean() >= 250_000
    p1 = C2.shift(1); r = 100 * (C / p1 - 1); vol = (V >= 100_000) & (V > V.shift(1))
    m = {"up4": (r >= 4) & vol, "dn4": (r <= -4) & vol, "up4r": (r.round(2) >= 4) & vol, "up4alla": r >= 4, "dn4alla": r <= -4}
    for nm, n, k in (("q", 65, 25), ("d34", 34, 13)):
        lo, hi = C2.rolling(n, min_periods=n).min(), C2.rolling(n, min_periods=n).max()
        m["up" + nm], m["dn" + nm] = (100 * (C - lo) / (lo + .01) >= k) & dv, (100 * (C - hi) / (hi + .01) <= -k) & dv
        lo, hi = C2.rolling(n, min_periods=20).min(), C2.rolling(n, min_periods=20).max()
        m["up" + nm + "k"], m["dn" + nm + "k"] = (100 * (C - lo) / (lo + .01) >= k) & dv, (100 * (C - hi) / (hi + .01) <= -k) & dv
    c20 = C2.shift(20); a = 100 * (C / c20 - 1); b = (c20 >= 5) & dv
    for k in (25, 50): m[f"upm{k}"], m[f"dnm{k}"] = (a >= k) & b, (a <= -k) & b
    for n in (40, 50, 20, 200):
        s = C2.rolling(n, min_periods=n).mean(); m[f"n{n}"], m[f"over{n}"] = s.notna() & har, (C > s) & har
    m["n"] = har; m["ndv"] = har & dv
    return m

def main(npz, lista, ut):
    z = np.load(npz, allow_pickle=False); d = z["d"]; t = [str(x) for x in z["t"]]
    C, V = pd.DataFrame(z["c"].astype(float), d, t), pd.DataFrame(z["v"].astype(float), d, t)
    ok = C.notna().sum(axis=1) > 0.5 * C.notna().sum(axis=1).median(); C, V = C[ok], V[ok]
    L = pd.read_csv(lista, dtype=str, keep_default_na=False); L["t"] = L.Symbol.str.replace(".", "-"); L = L.set_index("t").reindex(t)
    m = matt(C, V)
    kat = [f"{e}|{typ(s, n)}" for s, e, n in zip(L.Symbol, L["Listing Exchange"], L["Security Name"])]
    kat = np.array(kat); rader = []
    for nm, x in m.items():
        g = x.fillna(False).astype("int32").T.groupby(kat).sum().T
        g = g.stack(); rader.append(g.rename(nm))
    u = pd.concat(rader, axis=1); u.index.names = ["Date", "Kat"]; u = u.reset_index(); u = u[u.Date >= sys.argv[4]] if len(sys.argv) > 4 else u
    u.to_csv(ut, index=False); print(u.tail(60).to_string())
    print(pd.Series(kat).value_counts().to_string())
    for ty in ("trust", "adr", "aktie", "lp", "unit", "fond"): print(ty, [n for s, n in zip(L.Symbol, L["Security Name"]) if typ(s, n) == ty][:12])

if __name__ == "__main__": main(*sys.argv[1:4])
