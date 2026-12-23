#!/usr/bin/env python
# egen_mm/fran_rs.py -- gor om RS-jobbets kursfil (data/price_history.json) till samma format som hamta.py. Ingen egen hamtning.
# 2026-12-23 (MBH/Claude): ny fil. Samma dag: las() delas med dag.py.
import json, sys
import numpy as np, pandas as pd

def las():
    from pathlib import Path
    pj = json.load(open(Path(__file__).resolve().parent.parent / "data" / "price_history.json", encoding="utf-8"))
    C, V = {}, {}
    for t, x in pj.items():
        k = x.get("candles") or []
        if not k: continue
        i = [c["datetime"] // 86400 for c in k]
        for M, f in ((C, "close"), (V, "volume")):
            s = pd.Series([c[f] for c in k], index=i, dtype="float64"); M[t] = s[~s.index.duplicated(keep="last")]
    ref = [c["datetime"] // 86400 for c in pj["SPY"]["candles"]]
    c, v = pd.DataFrame(C).reindex(ref), pd.DataFrame(V).reindex(ref); c, v = c.drop(columns="SPY"), v.drop(columns="SPY")
    d = [pd.Timestamp(x * 86400, unit="s").strftime("%Y-%m-%d") for x in ref]
    return c, v, d, pd.Series([k['close'] for k in pj['SPY']['candles']], index=[pd.Timestamp(k['datetime'] // 86400 * 86400, unit='s').strftime('%Y-%m-%d') for k in pj['SPY']['candles']])

def main(ut):
    c, v, d, _ = las()
    np.savez_compressed(ut, c=c.values.astype("float32"), v=v.values.astype("float32"), d=np.array(d), t=np.array(list(c.columns)))
    print(c.shape, d[0], d[-1], "sista dagen", int(c.iloc[-1].notna().sum()))

if __name__ == "__main__": main(sys.argv[1])
