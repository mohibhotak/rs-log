#!/usr/bin/env python
# egen_mm/ledarprov.py -- hur gar det for ledare 1-3 i sin grupp nar Flodes sokningar ger traff? Bara manuell korning.
# 2026-12-23 (MBH 12:47/Claude): ny fil (samma dag: slutslingan laser fardiga matriser, var for langsam). Reglerna = Scanners.gs v16.137 (Actionable, DID, L.P, HV1Y, HVE, 3W, RS High, RS Before Price), vektoriserade.
# Kvallen t: signal. Dag t+1: kop om kursen gar over signaldagens hogsta (max av oppning och hogsta + 1 cent).
# Begransningar: dagens aktielista (avnoterade saknas), dagens branschindelning, HVE = hogsta sedan 2017, gruppens penningflode ingar inte.
import json, sys, time
import numpy as np, pandas as pd, yfinance as yf
sys.path.insert(0, "egen_mm"); sys.path.insert(0, ".")
from hamta import lista
from rakna import typ

def hamta(start):
    L = lista(); L["ty"] = [typ(s, n) for s, n in zip(L.Symbol, L["Security Name"])]
    info = json.load(open("data_persist/ticker_info.json", encoding="utf-8"))
    ind = {s: (info.get(s, {}).get("info", {}) or {}).get("industry") for s in L.Symbol}
    T = [s for s, ty in zip(L.Symbol, L.ty) if ty in ("aktie", "adr", "trust", "lp") and ind.get(s) not in (None, "", "n/a", "unknown", "Unknown", "Shell Companies")]
    print(len(T), "aktier"); D = {}
    def ladda(b):
        d = yf.download([x.replace(".", "-") for x in b] + ["SPY"], start=start, auto_adjust=False, progress=False, threads=True, ignore_tz=True)
        for t in b:
            y = t.replace(".", "-")
            try: x = pd.DataFrame({f: d[f][y] for f in ("Open", "High", "Low", "Close", "Volume")}).dropna(subset=["Close"])
            except KeyError: continue
            if len(x) > 60: D[t] = x.astype("float32")
        if "SPY" not in D and d["Close"]["SPY"].notna().sum() > 100: D["SPY"] = pd.DataFrame({f: d[f]["SPY"] for f in ("Open", "High", "Low", "Close", "Volume")}).dropna(subset=["Close"])
    for varv in range(4):
        kvar = [t for t in T if t not in D]; print("varv", varv, "kvar", len(kvar), flush=True)
        if len(kvar) < 60: break
        for i in range(0, len(kvar), 100):
            try: ladda(kvar[i:i + 100])
            except Exception as e: print("fel", i, str(e)[:100]); time.sleep(15)
        time.sleep(20)
    dag = D["SPY"].index
    F = {f: pd.DataFrame({t: x[f] for t, x in D.items()}).reindex(dag).astype("float32") for f in ("Open", "High", "Low", "Close", "Volume")}
    print("hamtade", len(D)); return F, ind

def wilder(TR, n):
    a = np.full_like(TR, np.nan); s = np.full(TR.shape[1], np.nan); k = np.zeros(TR.shape[1]); su = np.zeros(TR.shape[1])
    for i in range(TR.shape[0]):
        x = TR[i]; ok = ~np.isnan(x); forsta = ok & (k < n); su[forsta] += x[forsta]; k[ok] += 1
        ny = ok & (k == n); s[ny] = su[ny] / n; upp = ok & (k > n); s[upp] = (s[upp] * (n - 1) + x[upp]) / n
        a[i] = np.where(ok, s, np.nan)
    return a

def dagar_sedan(H, n):   # borsdagar sedan hogsta (senaste vid lika) i ett fonster om n staplar
    X = H.values; ut = np.full(X.shape, np.nan, dtype="float32")
    for i in range(n - 1, X.shape[0]):
        w = X[i - n + 1:i + 1][::-1]; w = np.where(np.isnan(w), -np.inf, w); ut[i] = np.argmax(w, axis=0)
    return pd.DataFrame(ut, H.index, H.columns)

def main(start, fran, ut):
    F, ind = hamta(start); O, H, L, C, V = (F[f] for f in ("Open", "High", "Low", "Close", "Volume")); spy = C["SPY"]
    c1 = C.shift(1); sma = lambda n: C.rolling(n, min_periods=n).mean(); ema = lambda n: C.ewm(span=n, adjust=False, min_periods=n).mean()
    e5, e10, e20, s50, s200 = ema(5), ema(10), ema(20), sma(50), sma(200)
    TR = np.fmax(np.fmax((H - L).values, (H - c1).abs().values), (L - c1).abs().values); TR[np.isnan(C.values)] = np.nan
    atr = pd.DataFrame(wilder(TR.astype("float64"), 14), C.index, C.columns); atrs = pd.DataFrame(TR, C.index, C.columns).rolling(14, min_periods=14).mean()
    ext10, ext50 = ((C - e10).abs() / e10) / (atr / C), ((C - s50).abs() / s50) / (atr / C)
    adr = ((H / L).rolling(20, min_periods=20).mean() - 1) * 100
    v30 = V.rolling(30, min_periods=30).mean(); dv50 = C * V.rolling(50, min_periods=50).mean()
    liq = (v30 >= 500_000) & (dv50 >= 30_000_000); dod = (adr < 1) | (((H / L - 1) * 100).rolling(5).mean() < .75)
    r = lambda n: C / C.shift(n) - 1; st = .4 * r(62) + .2 * r(125) + .2 * r(188) + .2 * r(251); rs = (1 + st); pct = rs.rank(axis=1, pct=True) * 100
    I = pd.Series({t: ind.get(t) or "?" for t in C.columns})
    rl = rs.where(liq & ~dod)
    pos = pd.DataFrame(np.nan, C.index, C.columns, dtype="float32"); nl = pos.copy(); gp = pos.copy()
    gr = rs.T.groupby(I).mean().T; gpct = gr.rank(axis=1, pct=True) * 100
    for g, kol in I.groupby(I).groups.items():
        if g == "?": continue
        k = list(kol); pos[k] = rl[k].rank(axis=1, ascending=False, method="first").values; nl[k] = np.repeat(rl[k].notna().sum(axis=1).values[:, None], len(k), 1); gp[k] = np.repeat(gpct[g].values[:, None], len(k), 1)
    # RS-linjen, 250 staplar (cirkel / triangel)
    q = C.div(spy, axis=0); ny = q >= q.rolling(250, min_periods=250).max() * (1 - 1e-9); hh = H.rolling(250, min_periods=250).max(); rsh, rsb = ny & (H >= hh), ny & (H < hh)
    upp = C > c1; uv = V.where(upp); hv1 = upp & (V > uv.shift(1).rolling(251, min_periods=60).max()); hve = upp & (V > uv.shift(1).expanding(250).max())
    in1 = (H < H.shift(1)) & (L > L.shift(1)); trend = (C >= e20) & (C >= s50) & (e20 > s50) & (s50 > s50.shift(1))
    did = in1 & in1.shift(1, fill_value=False) & trend & (pct >= 70) & (adr >= 3)
    mx, mn = np.fmax(np.fmax(e10, e20), s50), np.fmin(np.fmin(e10, e20), s50)
    lp = ((mx - mn) / mn * 100 <= 4) & (e10 > e20) & (e20 > s50) & (s50 > s50.shift(10)) & (C >= mx) & (pct >= 70) & (adr >= 3)
    # 3W tight: rullande femdagarsveckor som i motorn
    wh, wl = H.rolling(5).max(), L.rolling(5).min(); k0, k1, k2 = C, C.shift(5), C.shift(10); h0, h1, h2, l0, l1, l2, o2 = wh, wh.shift(5), wh.shift(10), wl, wl.shift(5), wl.shift(10), C.shift(14)
    tol = atrs * np.sqrt(5) / (C * 2); nara = lambda a, b: (a - b).abs() / b <= tol
    tc = nara(k0, k1) & nara(k1, k2) & nara(k0, k2); th = nara(h0, h1) & nara(h1, h2); tl = nara(l0, l1) & nara(l1, l2)
    kropp = (k2 - o2).abs(); vek = (h2 - np.fmax(k2, o2)) + (np.fmin(k2, o2) - l2); fc = (vek > 2 * kropp) | ((h2 - l2) < (h1 - l1))
    tight = (tc & (th | tl) & fc) | (((k1 - k2).abs() / k2 <= .05) & ((k0 - k2).abs() / k2 <= .05))
    rs10 = ny.rolling(10, min_periods=1).max() > 0
    act = (pct >= 70) & (adr >= 3) & (dv50 >= 40_000_000) & (v30 >= 500_000) & (e5 > s50) & (e10 > s50) & (e20 > s50) & (s50 > s200) & (ext10 <= 1) & (ext50 < 4.5) & ((gp >= 70) | rs10)
    tw = tight & act
    topp = C.rolling(63).max(); ben = H.rolling(63).max() / L.rolling(126, min_periods=63).min() - 1
    bas = dagar_sedan(H, 63)   # dagar sedan 63-dagarshogsta
    foc = (ben >= .3) & (bas >= 5) & (1 - L.rolling(5).min() / H.rolling(63).max() <= .25) & (C > s50) & (e20 > s50) & (s50 > s200) & (adr >= 3) & (pct >= 70) & (ext10 <= 1) & (ext50 <= 4)
    S = {"ACT": act, "DID": did, "LP": lp, "HV1Y": hv1, "HVE": hve, "3W": tw, "RSH": rsh, "RSB": rsb, "FOC": foc}
    bas_ = liq & ~dod & (nl >= 5) & (pos <= 10) & (C > s50) & (adr >= 3) & (C.index.values[:, None] >= np.datetime64(fran))
    # utfall
    o1, h1_, l1_ = O.shift(-1), H.shift(-1), L.shift(-1); kop = np.fmax(o1, H + .01); traff = h1_ >= kop
    cv, lv, ov, hv, ev = C.values, L.values, O.values, H.values, e10.values; n = len(C); sv = spy.values; rad = []
    ix = np.argwhere(bas_.values); print("kandidatdagar", len(ix))
    M = {k: v.fillna(False).values for k, v in S.items()}; kv, tv, av = kop.values, traff.values, adr.values
    pv, nv, gv, x1, x5 = (np.array(z.values, dtype='float64') for z in (pos, nl, gp, ext10, ext50)); dag = [x.strftime('%Y-%m-%d') for x in C.index]; tick = list(C.columns); t0 = time.time()
    for i, j in ix:
        r_ = [dag[i], tick[j], int(pv[i, j]), int(nv[i, j]), round(gv[i, j], 0), round(x1[i, j], 2), round(x5[i, j], 2), round(float(av[i, j]), 1)] + [int(M[k][i, j]) for k in M]
        def fram(k): return round(100 * (cv[i + k, j] / ov[i + 1, j] - 1), 2) if i + k < n and ov[i + 1, j] > 0 else ""
        def fs(k): return round(100 * (sv[i + k] / sv[i] - 1), 2) if i + k < n else ""
        r_ += [fram(5) if i + 5 < n else "", fram(10) if i + 10 < n else "", fram(20) if i + 20 < n else "", fs(5), fs(10), fs(20)]
        utr = ["", "", "", ""]
        if i + 1 < n and tv[i, j]:
            e = float(kv[i, j]); sl = max(float(lv[i, j]), e * (1 - av[i, j] / 100)); risk = e - sl   # stopp: signaldagens lagsta, dock hogst en ADR bort
            if risk > e * .003:
                res = None; mfe = 0.0
                if cv[i + 1, j] <= sl: res, d = sl, 1   # kopdagen: bara stangning under stoppet raknas sakert (lagsta kan komma fore kopet)
                else:
                    d = 1
                    for m in range(i + 2, min(i + 22, n)):
                        d = m - i
                        if np.isnan(cv[m, j]): continue
                        if ov[m, j] <= sl: res = float(ov[m, j]); break
                        if lv[m, j] <= sl: res = sl; break
                        mfe = max(mfe, (hv[m, j] - e) / risk)
                        if cv[m, j] < ev[m, j]: res = float(cv[m, j]); break
                    if res is None and i + 21 < n: res = float(cv[i + 21, j])
                if res is not None: utr = [round(100 * (res / e - 1), 2), round((res - e) / risk, 2), round(100 * risk / e, 2), d]
        rad.append(r_ + utr)
    K = ["Date", "Ticker", "Pos", "NLiq", "GrpPct", "Ext10", "Ext50", "ADR"] + list(M) + ["F5", "F10", "F20", "S5", "S10", "S20", "Pct", "R", "Risk", "Days"]
    pd.DataFrame(rad, columns=K).to_csv(ut, index=False, compression="gzip"); print(len(rad), "rader", round(time.time() - t0), "s"); print({k: int(M[k][bas_.values].sum()) for k in M})

if __name__ == "__main__": main(*sys.argv[1:4])
