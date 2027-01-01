#!/usr/bin/env python
# egen_mm/adrprov.py -- ADR20 per aktie och dag sedan 2023, for att dela MBH:s egna affarer efter ADR. Skriver inga kurser och ingen lista over affarer.
# 2027-01-01 (MBH 18:39): ny fil.
import sys; sys.path.insert(0, "egen_mm"); sys.path.insert(0, ".")
import numpy as np
from ledarprov import hamta
F, ind = hamta("2022-10-01"); H, L = F["High"], F["Low"]
adr = (((H / L).rolling(20, min_periods=15).mean() - 1) * 100).loc["2022-12-30":]
a = np.nan_to_num(np.clip(adr.values * 100, 0, 32000)).astype("int16")
np.savez_compressed("adr.npz", a=a, dag=np.array([str(x)[:10] for x in adr.index]), t=np.array(list(adr.columns)))
print("KLART", a.shape, adr.index[0], adr.index[-1], float(np.nanmedian(adr.values)))
