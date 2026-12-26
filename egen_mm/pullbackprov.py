#!/usr/bin/env python
# egen_mm/pullbackprov.py -- rekyl till EMA10/20 pa READY+Actionable, RS High och RS before price, med minutkurser.
# 2026-12-26 (MBH 12:17/Claude): ny fil. Reglerna ar skrivna i forvag i claude/prov-pullback.md. Samma signalformler som ledarprov.py.
# Skriver bara affarer och utfall (inga kurser). Nycklarna lases ur miljon och skrivs aldrig ut.
import os, sys, time
import numpy as np, pandas as pd, requests
sys.path.insert(0, "egen_mm"); sys.path.insert(0, ".")
ZON = 1.005

def signaler(F, ind, wilder, dagar_sedan):
    O, H, L, C, V = (F[f] for f in ("Open", "High", "Low", "Close", "Volume")); spy = C["SPY"]
    c1 = C.shift(1); sma = lambda n: C.rolling(n, min_periods=n).mean(); ema = lambda n: C.ewm(span=n, adjust=False, min_periods=n).mean()
    e5, e10, e20, s50, s200 = ema(5), ema(10), ema(20), sma(50), sma(200)
    TR = np.fmax(np.fmax((H - L).values, (H - c1).abs().values), (L - c1).abs().values); TR[np.isnan(C.values)] = np.nan
    atr = pd.DataFrame(wilder(TR.astype("float64"), 14), C.index, C.columns)
    ext10, ext50 = ((C - e10).abs() / e10) / (atr / C), ((C - s50).abs() / s50) / (atr / C)
    adr = ((H / L).rolling(20, min_periods=20).mean() - 1) * 100
    v30 = V.rolling(30, min_periods=30).mean(); dv50 = C * V.rolling(50, min_periods=50).mean()
    liq = (v30 >= 500_000) & (dv50 >= 30_000_000); dod = (adr < 1) | (((H / L - 1) * 100).rolling(5).mean() < .75)
    r = lambda n: C / C.shift(n) - 1; rs = 1 + .4 * r(62) + .2 * r(125) + .2 * r(188) + .2 * r(251); pct = rs.rank(axis=1, pct=True) * 100
    I = pd.Series({t: ind.get(t) or "?" for t in C.columns}); rl = rs.where(liq & ~dod)
    pos = pd.DataFrame(np.nan, C.index, C.columns, dtype="float32"); gp = pos.copy()
    gpct = rs.T.groupby(I).mean().T.rank(axis=1, pct=True) * 100
    for g, kol in I.groupby(I).groups.items():
        if g == "?": continue
        k = list(kol); pos[k] = rl[k].rank(axis=1, ascending=False, method="first").values; gp[k] = np.repeat(gpct[g].values[:, None], len(k), 1)
    q = C.div(spy, axis=0); ny = q >= q.rolling(250, min_periods=250).max() * (1 - 1e-9); hh = H.rolling(250, min_periods=250).max(); rsh, rsb = ny & (H >= hh), ny & (H < hh)
    rs10 = ny.rolling(10, min_periods=1).max() > 0
    act = (pct >= 70) & (adr >= 3) & (dv50 >= 40_000_000) & (v30 >= 500_000) & (e5 > s50) & (e10 > s50) & (e20 > s50) & (s50 > s200) & (ext10 <= 1) & (ext50 < 4.5) & ((gp >= 70) | rs10)
    # forsta 52-veckorshogsta / hogsta sedan 2017 pa minst 60 borsdagar (MBH 26/12 12:37)
    n52 = H > hh.shift(1); f52 = n52 & ~(n52.shift(1, fill_value=False).rolling(60, min_periods=1).max() > 0)
    nath = H > H.expanding(250).max().shift(1); fath = nath & ~(nath.shift(1, fill_value=False).rolling(60, min_periods=1).max() > 0)
    ben = H.rolling(63).max() / L.rolling(126, min_periods=63).min() - 1; bas = dagar_sedan(H, 63)
    foc = (ben >= .3) & (bas >= 5) & (1 - L.rolling(5).min() / H.rolling(63).max() <= .25) & (C > s50) & (e20 > s50) & (s50 > s200) & (adr >= 3) & (pct >= 70) & (ext10 <= 1) & (ext50 <= 4)
    grund = liq & ~dod & (adr >= 3) & (pct >= 70) & (C > s50) & (e20 > s50)
    return dict(e10=e10, e20=e20, s50=s50, adr=adr, pct=pct, pos=pos, gp=gp, ext10=ext10, ext50=ext50, rsh=rsh, rsb=rsb, f52=f52, fath=fath, act=act, foc=foc, grund=grund)

def kandidater(F, S, fran, bara=""):
    """Kvallen t. Rekyldagen = t+1. Endast dagens lagsta anvands for att valja vilka dagar minutdata ska hamtas for; sjalva berorigen maste ske fore kopet i minutprovet."""
    H, L, C = (F[f].values.astype("float64") for f in ("High", "Low", "Close")); n, m = C.shape
    e10, e20, adr = (S[k].values.astype("float64") for k in ("e10", "e20", "adr"))
    g, ra = S["grund"].values, (S["foc"] & S["act"]).values; rsh, rsb, f52, fath = (S[k].values for k in ("rsh", "rsb", "f52", "fath"))
    uppe = L > e10_igar(e10) * ZON                                   # lagsta hall sig over gardagens EMA10-zon
    lyft = uppe & np.roll(uppe, 1, 0) & np.roll(uppe, 2, 0)
    start = np.searchsorted(F["Close"].index.values, np.datetime64(fran)); ut = []
    for t in range(max(start, 25), n - 1):
        ror = L[t + 1] <= e10[t] * ZON
        for j in np.flatnonzero(g[t] & ror & ~np.isnan(C[t + 1])):
            grp = []
            if ra[t, j]: grp.append("RA")
            if lyft[t, j]:
                rh, rb = np.flatnonzero(rsh[t - 19:t + 1, j]), np.flatnonzero(rsb[t - 19:t + 1, j]); a = adr[t, j] / 100
                def upp(ix):                                         # senaste signaldagen som foljts av minst 2 ADR
                    for k in ix[::-1]:
                        s = t - 19 + k
                        if s < t and np.nanmax(H[s + 1:t + 1, j]) >= C[s, j] * (1 + 2 * a): return True
                    return False
                if upp(rh): grp.append("RSH")
                if upp(rb): grp.append("RSB")
                if len(rh) == 0 and len(rb) == 0 and np.nanmax(H[t - 19:t + 1, j]) >= C[t - 20, j] * (1 + 2 * a): grp.append("UTAN")
                if f52[t - 19:t + 1, j].any(): grp.append("H52")
                if fath[t - 19:t + 1, j].any(): grp.append("ATH")
            if grp and (not bara or set(grp) & set(bara.split(","))): ut.append((t, j, "+".join(grp)))
    return ut

def e10_igar(e): x = np.roll(e, 1, 0); x[0] = np.nan; return x

# ---------- minutprovet. B1 = array [minut, o, h, l, c] for dagen (09:30 = 0), F5 = 5-minutersstaplar for gardagen ----------
def grupp(B, k):
    b = (B[:, 0] // k).astype(int); ut = []
    for x in np.unique(b):
        s = B[b == x]; ut.append((x * k, s[0, 1], s[:, 2].max(), s[:, 3].min(), s[-1, 4]))
    return np.array(ut)

def pivot30(G5, B1, zon):
    A, D = grupp(G5, 30), grupp(B1, 30); X = np.vstack([A, D]); na = len(A)
    for i in range(na, len(X)):
        if not X[i, 4] > X[i, 1]: continue
        k = i - 1
        while k >= 0 and X[k, 4] < X[k, 1]: k -= 1
        if i - 1 - k < 3: continue
        dagl = X[max(k + 1, na):i + 1, 3].min()                     # zonen maste nas i dag, inom nedgangen eller signalstapeln
        if dagl > zon: continue
        slut = X[i, 0] + 30; sig = X[i, 2]; efter = B1[B1[:, 0] >= slut]; tr = np.flatnonzero(efter[:, 2] > sig)
        if len(tr) == 0: return None
        r = efter[tr[0]]; return int(r[0]), max(r[1], sig + .01), X[i, 3] * .999
    return None

def ema620(G5, B1, zon):
    A, D = grupp(G5, 5), grupp(B1, 5); X = np.vstack([A, D]); na = len(A); s = pd.Series(X[:, 4])
    a, b = s.ewm(span=6, adjust=False).mean().values, s.ewm(span=20, adjust=False).mean().values; ror = False; lagst = np.inf
    for i in range(na, len(X)):
        lagst = min(lagst, X[i, 3]); ror = ror or X[i, 3] <= zon
        if ror and a[i] > b[i] and a[i - 1] <= b[i - 1]:
            e = B1[B1[:, 0] >= X[i, 0] + 5]
            if len(e) == 0: return None
            return int(e[0, 0]), e[0, 1], lagst * .999
    return None

def over_niva(B1, niva, stopp):
    tr = np.flatnonzero(B1[:, 2] >= niva + .01)
    if len(tr) == 0: return None
    r = B1[tr[0]]; return int(r[0]), max(r[1], niva + .01), stopp

def utfall(B1, m0, kop, stopp, D, d, trail, regel, enkel, pa_stang=False):
    """Returnerar (R fore kostnad, antal salda delar-viktad salj/kop, dagar, stoppad dag 1). D = dict med dagsarrayer o,h,l,c for aktien."""
    risk = kop - stopp; kvar, summa, sl, steg = 1.0, 0.0, stopp, 0; n = len(D["c"]); T1, T2 = kop + 3 * risk, kop + 5 * risk
    def salj(del_, p):
        nonlocal kvar, summa
        summa += del_ * (p - kop) / risk; kvar -= del_
    if not pa_stang:
        for r in B1[B1[:, 0] >= m0]:
            if r[3] <= sl:
                salj(kvar, sl if r[0] == m0 else min(r[1], sl)); return summa, 0, True
            if r[0] == m0 or enkel: continue
            if steg == 0 and r[2] >= T1: salj(1 / 3, T1); steg = 1; sl = kop
            if steg == 1 and r[2] >= T2: salj(1 / 3, T2); steg = 2
        st = B1[-1, 4]
        if regel and steg == 0 and st < kop + risk: salj(kvar, st); return summa, 0, False
    for m in range(d + 1, min(d + (21 if enkel else 60), n - 1) + 1):
        o, h, l, c = D["o"][m], D["h"][m], D["l"][m], D["c"][m]
        if np.isnan(c): continue
        if o <= sl: salj(kvar, o); return summa, m - d, False
        if l <= sl: salj(kvar, sl); return summa, m - d, False
        if enkel:
            if c < trail[m]: salj(kvar, c); return summa, m - d, False
            continue
        if steg == 0 and h >= T1: salj(1 / 3, max(o, T1)); steg = 1; sl = kop
        if steg == 1 and h >= T2: salj(1 / 3, max(o, T2)); steg = 2
        if steg == 2 and c < trail[m]: salj(kvar, c); return summa, m - d, False
    e = min(d + (21 if enkel else 60), n - 1)
    if e < d + (21 if enkel else 60): return None                    # inte klar an
    salj(kvar, D["c"][e]); return summa, e - d, False

# ---------- Alpaca ----------
class Alpaca:
    def __init__(s):
        s.h = {"APCA-API-KEY-ID": os.environ["ALPACA_KEY_ID"], "APCA-API-SECRET-KEY": os.environ["ALPACA_SECRET"]}; s.t = 0; s.n = 0; s.s = requests.Session()
    def bars(s, sym, tf, dag):
        off = pd.Timestamp(dag + " 09:30", tz="America/New_York"); a, b = off.tz_convert("UTC"), (off + pd.Timedelta(minutes=389)).tz_convert("UTC"); ut = {}
        for i in range(0, len(sym), 100):
            p = {"symbols": ",".join(sym[i:i + 100]), "timeframe": tf, "start": a.strftime("%Y-%m-%dT%H:%M:%SZ"), "end": b.strftime("%Y-%m-%dT%H:%M:%SZ"), "limit": 10000, "adjustment": "split", "feed": "sip"}
            while True:
                for f in range(12):
                    w = .31 - (time.time() - s.t)
                    if w > 0: time.sleep(w)
                    s.t = time.time(); s.n += 1
                    try: r = s.s.get("https://data.alpaca.markets/v2/stocks/bars", params=p, headers=s.h, timeout=60)
                    except requests.RequestException: time.sleep(5); continue
                    if r.status_code == 200: break
                    if r.status_code == 400 and "invalid symbol" in r.text:   # en okand ticker far inte stoppa resten
                        fel = r.json().get("message", "").split(":")[-1].strip(); q = [x for x in p["symbols"].split(",") if x != fel]
                        if q and len(q) < len(p["symbols"].split(",")): p["symbols"] = ",".join(q); continue
                    if r.status_code in (400, 401, 403, 422): raise SystemExit("Alpaca svarade %d: %s" % (r.status_code, r.text[:200]))
                    time.sleep(5 * (f + 1))
                else: raise SystemExit("Alpaca svarar inte")
                j = r.json()
                for k, v in (j.get("bars") or {}).items(): ut.setdefault(k, []).extend(v)
                if not j.get("next_page_token"): break
                p["page_token"] = j["next_page_token"]
        return {k: np.array([[(pd.Timestamp(x["t"]) - a).total_seconds() / 60, x["o"], x["h"], x["l"], x["c"]] for x in v]) for k, v in ut.items()}

def main(start, fran, till, bara, ut):
    from ledarprov import hamta, wilder, dagar_sedan
    F, ind = hamta(start); S = signaler(F, ind, wilder, dagar_sedan); K = [k for k in kandidater(F, S, fran, bara.replace('ALLA', '')) if str(F["Close"].index[k[0] + 1])[:10] <= till]
    idx, tick = F["Close"].index, list(F["Close"].columns); dag = [str(x)[:10] for x in idx]; print("kandidater", len(K), pd.Series([k[2] for k in K]).value_counts().to_dict(), flush=True)
    A = {f: F[f].values.astype("float64") for f in ("Open", "High", "Low", "Close")}; E1, E2, AD = (S[k].values.astype("float64") for k in ("e10", "e20", "adr")); s50 = S["s50"].values
    P = {k: S[k].values for k in ("pct", "pos", "gp", "ext10", "ext50")}
    per = {}                                                          # dag -> {aktie: roller}
    for t, j, g in K: per.setdefault(t + 1, []).append((j, g))
    ap = Alpaca(); rad = []; ej = dict(ingen_minut=0, avviker=0, ok=0); t0 = time.time(); minut = {}
    ix = {x: i for i, x in enumerate(tick)}
    def hamta1(d, js):
        s = [tick[j] for j in js if (d, j) not in minut]
        if s:
            B = ap.bars(s, "1Min", dag[d])
            for x in s: minut[(d, ix[x])] = B.get(x)
    for nr, d in enumerate(sorted(per)):
        js = [j for j, _ in per[d]]; imorgon = [j for j in js if d + 1 < len(dag) and A["High"][d + 1, j] > A["High"][d, j] and A["Close"][d, j] > s50[d, j]]
        hamta1(d, js); G5 = ap.bars([tick[j] for j in js], "5Min", dag[d - 1])
        if imorgon: hamta1(d + 1, imorgon)
        for j, g in per[d]:
            t = d - 1; B = minut.get((d, j)); G = G5.get(tick[j])
            if B is None or G is None or len(B) < 100 or len(G) < 20: ej["ingen_minut"] += 1; continue
            if abs(B[:, 2].max() / A["High"][d, j] - 1) > .01 or abs(B[:, 3].min() / A["Low"][d, j] - 1) > .01: ej["avviker"] += 1; continue   # kontroll mot Yahoo, bl.a. splittar
            ej["ok"] += 1; z1, z2 = E1[t, j] * ZON, E2[t, j] * ZON; tr = E1[:, j] if AD[t, j] > 4.5 else E2[:, j]; Dg = dict(o=A["Open"][:, j], h=A["High"][:, j], l=A["Low"][:, j], c=A["Close"][:, j])
            kop = [("P30", d, B, pivot30(G, B, z1)), ("E620", d, B, ema620(G, B, z1))]
            if A["Low"][d, j] <= z1 and A["Close"][d, j] > E1[d, j]: kop.append(("STANG", d, B, (390, A["Close"][d, j], A["Low"][d, j] * .999)))
            B2 = minut.get((d + 1, j)) if j in imorgon else None
            if B2 is not None and len(B2) >= 100 and abs(B2[:, 2].max() / A["High"][d + 1, j] - 1) <= .01:
                nv = A["High"][d, j]; kop.append(("NASTA", d + 1, B2, over_niva(B2, nv, max(A["Low"][d, j], (nv + .01) * (1 - AD[d, j] / 100)))))
            for namn, kd, BB, k in kop:
                if k is None: continue
                m0, p, sl = k
                if p - sl < p * .002: continue
                lag = B[B[:, 0] < m0, 3].min() if namn in ("P30", "E620") and (B[:, 0] < m0).any() else A["Low"][d, j]
                r = [utfall(BB, m0, p, sl, Dg, kd, tr, a, b, namn == "STANG") for a, b in ((False, False), (True, False), (False, True), (True, True))]
                f = lambda x: ("", "", "") if x is None else (round(x[0], 3), x[1], int(x[2]))
                rad.append([dag[t], dag[kd], tick[j], g, namn, "EMA20" if lag <= z2 else "EMA10", m0, round(100 * (p - sl) / p, 2), round(AD[t, j], 1), round(float(P["pct"][t, j])), P["pos"][t, j], round(float(P["ext10"][t, j]), 2), round(float(P["ext50"][t, j]), 2)] + [y for x in r for y in f(x)])
        for q in [q for q in minut if q[0] < d]: del minut[q]
        if nr % 100 == 0: print(dag[d], len(rad), "affarer", ap.n, "anrop", round(time.time() - t0), "s", ej, flush=True)
    K_ = ["Signal", "Kopdag", "Ticker", "Grupp", "Entry", "Niva", "Minut", "Risk", "ADR", "RS", "Pos", "Ext10", "Ext50"] + [a + b for a in ("Plan", "Plan1R", "Enkel", "Enkel1R") for b in ("_R", "_D", "_S1")]
    pd.DataFrame(rad, columns=K_).to_csv(ut, index=False, compression="gzip"); print("KLART", len(rad), ej, ap.n, "anrop")
    pd.DataFrame([[k, v] for k, v in ej.items()] + [["kandidater", len(K)]], columns=["vad", "antal"]).to_csv("pullback_status.csv", index=False)

if __name__ == "__main__": main(*sys.argv[1:6])
