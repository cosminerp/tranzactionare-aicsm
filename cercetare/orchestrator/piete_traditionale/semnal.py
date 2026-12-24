"""Semnalul variantei alese din familia C: SHORT SOXL + SHORT SOXS. ATENTIE: C3 NU a trecut pragurile (vezi README.md). Fisierul exista pentru verificare si, daca se doreste, urmarire cu bani virtuali.
Functie pura: tinte(date, zi) -> {simbol Kraken: pondere}. date = {'SOXL': Series, 'SOXS': Series} cu inchiderile zilnice (index = ziua sedintei); foloseste numai sedinte cu eticheta < zi, adica stiute la 00:00 UTC in ziua 'zi'.
Ponderea = cea tinuta in ziua 'zi': -0,5 si -0,5 la ultima readucere, apoi deriva cu pretul. La inchiderea din ziua de readucere (joi) se revine la -0,5/-0,5 daca la inchiderea dinainte un picior derivase cu peste 20%.
zile_readucere=(0, 1, 2, 3, 4) = varianta in 5 transe egale, ipoteza nascuta DUPA seif (nedovedita)."""
import numpy as np, pandas as pd
BANDA, START = .20, -.5
def tinte(date, zi, zile_readucere=(3,)):
    x = pd.concat([date['SOXL'], date['SOXS']], axis=1, keys=['PF_SOXLUSD', 'PF_SOXSUSD']).sort_index(); x = x[x.index < pd.Timestamp(zi)].dropna(); x = x[x.index.weekday < 5]
    if len(x) < 2: return {}
    x = x.reindex(pd.date_range(x.index[0], x.index[-1], freq='B')).ffill(limit=5).dropna(); p = x.to_numpy(); s0 = np.array([START, START]); tot = np.zeros(2)
    for z in zile_readucere:
        w = ieri = s0
        for i in range(1, len(p)):
            nou = w * p[i] / p[i - 1]; w = ieri = s0 if x.index[i].weekday() == z and np.abs(ieri - START).max() > -BANDA * START else nou
        tot = tot + w / len(zile_readucere)
    return dict(zip(x.columns, tot.tolist()))
