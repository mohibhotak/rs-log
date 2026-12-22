#!/usr/bin/env python
# sector_breadth.py -- bredd per sektor for SectorFlow (Market Monitor, vyn Bredd)
#
# Changelog (senaste forst):
#   2026-12-22 (MBH "NCFD visar 74.19 medan din graf visar 80.7?"/Claude): skriver aven output/above5_nasdaq.csv = samma matt
#       pa ALLA Nasdaq-noterade aktier utan likviditetsgrans, alltsa samma sorts urval som INDEX:NCFD. above5.csv ar oforandrad.
#   2026-12-22 (MBH "Bygg!"/Claude): skriver aven output/above5.csv (Date, N, Above5) = andel likvida aktier over
#       5-dagarssnittet, egen motsvarighet till INDEX:NCFD for FOMO-mataren. Egen fil: sector_breadth.csv ar oforandrad.
#   2026-12-22 (MBH "Kor"/Claude): ny fil. Skriver output/sector_breadth.csv av samma kurser som RS redan hamtar.
#
# Rader: Date, Sector ("ALLA" + 11 sektorer), N, Above20, Above50, Above200 (procent over SMA20/50/200, en decimal).
# Urval per dag, med det som var kant den dagen: snittvolym 30 d >= 500 000 och snittomsattning 50 d >= 30 MUSD
# (samma likviditetsgrans som Flode). Varje matt raknas bara pa aktier som har sa lang historik; N = antal med SMA50.
# Begransning: listan ar dagens noterade bolag, avnoterade saknas bakat. Kurserna ar split- och utdelningsjusterade.
# Datum aldre an nya berakningen behalls ur den gamla filen, sa historiken vaxer.

import json
import os
import pandas as pd

DIR = os.path.dirname(os.path.realpath(__file__))
OUT = os.path.join(DIR, "output", "sector_breadth.csv")
OUT5 = os.path.join(DIR, "output", "above5.csv")
OUT5N = os.path.join(DIR, "output", "above5_nasdaq.csv")
SECTORS = ["Basic Materials", "Communication Services", "Consumer Cyclical", "Consumer Defensive", "Energy",
           "Financial Services", "Healthcare", "Industrials", "Real Estate", "Technology", "Utilities"]
MIN_VOL30, MIN_DV50, KEEP = 500_000, 30_000_000, 325


def frames(price_data, ref):
    days = [c["datetime"] // 86400 for c in price_data[ref]["candles"]]
    C, V = {}, {}
    for t, d in price_data.items():
        if t == ref or d.get("sector") not in SECTORS:
            continue
        k = [c["datetime"] // 86400 for c in d["candles"]]
        C[t] = pd.Series([c["close"] for c in d["candles"]], index=k)
        V[t] = pd.Series([c["volume"] for c in d["candles"]], index=k)
        if not C[t].index.is_unique:
            C[t], V[t] = C[t].groupby(level=0).last(), V[t].groupby(level=0).last()
    C, V = pd.DataFrame(C).reindex(days), pd.DataFrame(V).reindex(days)
    C.index = V.index = [pd.Timestamp(x * 86400, unit="s").strftime("%Y-%m-%d") for x in days]
    return C.astype(float), V.astype(float)


def liquid(C, V):
    return (V.rolling(30, min_periods=30).mean() >= MIN_VOL30) & ((C * V).rolling(50, min_periods=50).mean() >= MIN_DV50) & C.notna()


def nasdaq_common(t, d):
    # Nasdaq Composite tar med stamaktier och ADR, inte warranter, units, ratter och preferensaktier (femte bokstaven)
    return d.get("universe") == "NASDAQ" and not (len(t) == 5 and t[4] in "WRUPONMLZ")


def above5_all(price_data, ref):
    days = [c["datetime"] // 86400 for c in price_data[ref]["candles"]]
    C = {}
    for t, d in price_data.items():
        if t != ref and nasdaq_common(t, d):
            x = pd.Series([c["close"] for c in d["candles"]], index=[c["datetime"] // 86400 for c in d["candles"]])
            C[t] = x[~x.index.duplicated(keep="last")]
    C = pd.DataFrame(C).reindex(days).astype(float)
    C.index = [pd.Timestamp(x * 86400, unit="s").strftime("%Y-%m-%d") for x in days]
    m = C.rolling(5, min_periods=5).mean()
    ok = C.notna() & m.notna()
    n = ok.sum(axis=1)
    d = pd.DataFrame({"Date": C.index, "N": n.values, "Above5": (100 * ((C > m) & ok).sum(axis=1) / n.where(n >= 5)).round(1).values})
    return d[d.Above5.notna()]


def above5(C, V):
    m = C.rolling(5, min_periods=5).mean()
    ok = liquid(C, V) & m.notna()
    n = ok.sum(axis=1)
    d = pd.DataFrame({"Date": C.index, "N": n.values, "Above5": (100 * ((C > m) & ok).sum(axis=1) / n.where(n >= 5)).round(1).values})
    return d[d.Above5.notna()]


def breadth(C, V, sector):
    liq = liquid(C, V)
    sma = {n: C.rolling(n, min_periods=n).mean() for n in (20, 50, 200)}
    rows = []
    for s in ["ALLA"] + SECTORS:
        cols = list(C.columns) if s == "ALLA" else [t for t in C.columns if sector[t] == s]
        L, r = liq[cols], {}
        for n, m in sma.items():
            ok = L & m[cols].notna()
            cnt = ok.sum(axis=1)
            r[n] = (100 * ((C[cols] > m[cols]) & ok).sum(axis=1) / cnt.where(cnt >= 5)).round(1)
            if n == 50:
                r["N"] = cnt
        rows.append(pd.DataFrame({"Date": C.index, "Sector": s, "N": r["N"].values, "Above20": r[20].values,
                                  "Above50": r[50].values, "Above200": r[200].values}))
    d = pd.concat(rows)
    return d[d.Above50.notna()]


def main():
    from rs_data import PRICE_DATA_FILE, REFERENCE_TICKER
    with open(PRICE_DATA_FILE, encoding="utf-8") as f:
        pdj = json.load(f)
    C, V = frames(pdj, REFERENCE_TICKER)
    X = {}
    for t, q in pdj.items():
        if q.get("universe") != "NASDAQ":
            continue
        k = [pd.Timestamp(c["datetime"], unit="s").strftime("%Y-%m-%d") for c in q["candles"]]
        a = pd.Series([c["close"] for c in q["candles"]], index=k); v = pd.Series([c["volume"] for c in q["candles"]], index=k)
        a = a[~a.index.duplicated(keep="last")]; v = v[~v.index.duplicated(keep="last")]
        w = [x for x in a.index if x >= "2026-11-20" or "2026-02-01" <= x <= "2026-02-14"]
        r = {"t": t, "ind": q.get("industry"), "sec": q.get("sector"), "n": len(a), "v": float(v.tail(30).mean())}
        r.update({x: a[x] for x in w}); X[t] = r
    CC, VV = {}, {}
    for t, q in pdj.items():
        if q.get("universe") == "NASDAQ":
            k = [pd.Timestamp(c["datetime"], unit="s").strftime("%Y-%m-%d") for c in q["candles"]]
            a = pd.Series([c["close"] for c in q["candles"]], index=k); v = pd.Series([c["volume"] for c in q["candles"]], index=k)
            CC[t] = a[~a.index.duplicated(keep="last")]; VV[t] = v[~v.index.duplicated(keep="last")]
    CC, VV = pd.DataFrame(CC).sort_index(), pd.DataFrame(VV).sort_index()
    m = CC.rolling(5, min_periods=5).mean(); ok = CC.notna() & m.notna(); v30 = VV.rolling(30, min_periods=5).mean()
    T = CC.columns; bas = pd.Series([not (len(t) == 5 and t[4] in "WRUPONMLZ") for t in T], index=T)
    ind = pd.Series([str(pdj[t].get("industry")) for t in T], index=T); spac = ind.str.contains("Shell"); kand = ~ind.isin(["Unknown", "n/a", "None", "", "nan"])
    M = {"alla": ok, "bas": ok & bas, "utanSPAC": ok & bas & ~spac, "kand": ok & bas & ~spac & kand}
    b = M["kand"]
    for x in (1, 2, 5, 10): M[f"pris{x}"] = b & (CC >= x)
    for x in (10, 25, 50, 100, 200, 300, 500, 1000): M[f"vol{x}k"] = b & (v30 >= x * 1000)
    for x in (1, 5): M[f"pris{x}vol100k"] = b & (CC >= x) & (v30 >= 1e5)
    out = {"Date": CC.index}
    for k, z in M.items():
        n = z.sum(axis=1); out[k] = (100 * ((CC > m) & z).sum(axis=1) / n).round(2).values; out[k + "_n"] = n.values
    pd.DataFrame(out).to_csv(os.path.join(DIR, "output", "prov_varianter.csv"), index=False)
    d = breadth(C, V, {t: pdj[t]["sector"] for t in C.columns})
    d = d[d.Date.isin(sorted(d.Date.unique())[-KEEP:])]
    if d.empty or d[d.Sector == "ALLA"].N.iloc[-1] < 800:
        raise ValueError("for fa aktier i sektorbredden, gamla filen behalls")
    if os.path.exists(OUT):
        o = pd.read_csv(OUT)
        d = pd.concat([o[o.Date < d.Date.min()], d])
    d.sort_values(["Date", "Sector"]).to_csv(OUT, index=False)
    print(f"sector_breadth.csv: {len(d)} rader, {d.Date.min()} till {d.Date.max()}")
    e = above5(C, V)
    if e.empty or e.N.iloc[-1] < 800:
        raise ValueError("for fa aktier i above5, gamla filen behalls")
    if os.path.exists(OUT5):
        o = pd.read_csv(OUT5)
        e = pd.concat([o[o.Date < e.Date.min()], e])
    e.sort_values("Date").to_csv(OUT5, index=False)
    print(f"above5.csv: {len(e)} dagar, {e.Date.min()} till {e.Date.max()}")
    q = above5_all(pdj, REFERENCE_TICKER)
    if q.empty or q.N.iloc[-1] < 1500:
        raise ValueError("for fa aktier i above5_nasdaq, gamla filen behalls")
    if os.path.exists(OUT5N):
        o = pd.read_csv(OUT5N)
        q = pd.concat([o[o.Date < q.Date.min()], q])
    q.sort_values("Date").to_csv(OUT5N, index=False)
    print(f"above5_nasdaq.csv: {len(q)} dagar, {q.Date.min()} till {q.Date.max()}, {q.N.iloc[-1]} aktier")


if __name__ == "__main__":
    main()
