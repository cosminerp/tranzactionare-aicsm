"""Reproducerea fluxului din semnal.py si proba de scurgere: aceeasi zi, date taiate la ziua respectiva, viitorul stricat. Ruleaza: python3 test_semnal.py [zile]
Zilele de dinainte de 15.03.2024 difera putin (pana la 10% din pozitii): in studiu, FTT si STRAX nu aveau prima si finantarea inainte de ruptura seriei lor (365 de randuri din 553.903, niciunul in primele 100 Kraken), iar LightGBM e sensibil la orice rand. Vezi scripturi/defect_segmente.py."""
import os, sys, time; A = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, A); sys.path.insert(1, os.path.join(A, '..', 'cod')); sys.path.insert(2, '/home/claude/orch/comun')
import numpy as np, pandas as pd, semnal
from date_m2 import incarca_date, spread_istoric_pb; from context_m2 import context_extra
def date_complete(): d = incarca_date(); d['extra'] = context_extra(); d['spread'] = spread_istoric_pb(); return d
def strica(d, zi, seed=0):
    """tot ce e dupa `zi` devine zgomot; daca semnalul s-ar uita in viitor, ponderile s-ar schimba"""
    g = np.random.default_rng(seed); zi = pd.Timestamp(zi)
    def s(x):
        m = np.asarray(x.index > zi); y = x.to_numpy(dtype='float64' if x.ndim == 1 else 'float32', copy=True); y[m] = y[m] * np.exp(g.normal(0, 1, y[m].shape)).astype(y.dtype) if x.ndim == 2 else g.normal(0, 1, m.sum()); return pd.DataFrame(y, x.index, x.columns) if x.ndim == 2 else pd.Series(y, x.index)
    return {k: ({a: s(b) for a, b in v.items()} if isinstance(v, dict) else s(v)) for k, v in d.items()}
if __name__ == '__main__':
    z = np.load(os.path.join(A, '..', 'lucru', os.environ.get('W_FIS', 'W_final.npz'))); T = pd.DatetimeIndex(z['T']); kr = z['kraken']; W = pd.DataFrame(z['W'], index=T); RK = pd.DataFrame(z['RK'], index=T); d = date_complete(); zile = sys.argv[1:] or ['2024-10-31', '2026-06-10']; bine = True
    for zi in zile:
        zi = pd.Timestamp(zi); t0 = time.time(); m = zi + pd.Timedelta(days=1); h = (W.loc[zi] * (1 + RK.loc[zi].fillna(0))).where(RK.loc[zi].notna(), 0.); det = {kr[i]: float(v) for i, v in h.items() if v != 0 and kr[i]}; asteptat = {kr[i]: float(v) for i, v in W.loc[m].items() if v != 0 and kr[i]}
        x = strica(d, zi); q = semnal.pregateste(x, zi); mo = semnal.antreneaza(q); w, st = semnal.calculeaza(x, zi, det, mo, q); ch = set(w) | set(asteptat); dif = {c: abs(w.get(c, 0) - asteptat.get(c, 0)) for c in ch}; x = max(dif.values()); s = sum(dif.values()); ok = s < .01; bine &= ok
        print(zi.date(), 'piete', len(w), 'fata de', len(asteptat), '| dif maxima', round(x, 6), 'suma dif', round(s, 5), '| expunere', round(st['expunere'], 3), 'net', round(st['net'], 4), 'beta', round(st['beta_btc'], 4), '|', 'OK' if ok else 'DIFERIT', round(time.time() - t0, 1), 's', flush=True)
    print('TEST', 'TRECUT' if bine else 'PICAT'); sys.exit(0 if bine else 1)
