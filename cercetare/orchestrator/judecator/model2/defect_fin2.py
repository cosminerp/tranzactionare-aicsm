"""Confirmare directa: in panoul taiat la 17.05.2023, FTT are finantare in 04-11.2022; in panoul facut pe toata istoria nu are."""
import sys; sys.path.insert(0, '/home/claude/orch/s_model2/livrare'); sys.path.insert(1, '/home/claude/orch/s_model2/cod'); sys.path.insert(2, '/home/claude/orch/comun'); sys.argv = ['x']
import numpy as np, pandas as pd, semnal; from comun import panou, kraken_zilnic; from date_m2 import finantare_zi
zi = pd.Timestamp('2023-05-17'); t = lambda x: {k: v[v.index <= zi] for k, v in x.items()}; f = finantare_zi('binance_finantare.csv.gz'); P = semnal.panou_comun({'spot': t(panou('zilnic.csv.gz')), 'perp': t(panou('binance_perp_zilnic.csv.gz')), 'kraken': t(kraken_zilnic()), 'fin_binance': f[f.index <= zi]}); a = np.load('/home/claude/orch/s_model2/lucru/aux_v4.npz'); T = pd.DatetimeIndex(a['T']); n = len(P['T']); off = int(np.searchsorted(T, P['T'][0])); act = {str(x): i for i, x in enumerate(a['activ'])}; dif = {}
for j, x in enumerate(P['nume']):
    i = act.get(str(x), act.get(str(x).replace('~s', '')))
    if i is None: continue
    u, v = P['fb'][:, j].astype(float), a['fb'][off:off + n, i].astype(float); e = a['E'][off:off + n, i].astype(bool); k = e & (np.nan_to_num(u, nan=9) != np.nan_to_num(v, nan=9)); c = e & np.isfinite(P['c'][:, j]) & (np.nan_to_num(P['vs'][:, j]) != np.nan_to_num(a['vs'][off:off + n, i]))
    if k.any() or c.any(): dif[str(x)] = (int(k.sum()), str(T[off + np.flatnonzero(k)[0]].date()) if k.any() else '', str(T[off + np.flatnonzero(k)[-1]].date()) if k.any() else '', 'volum spot diferit', int(c.sum()))
print('monede cu date diferite intre panoul taiat si cel intreg (zile eligibile):', dif)
