"""Pasul 0: scoate din kraken_orar si kraken_finantare numai pietele ne-crypto (+BTC, ETH) in lucru/, ca restul sa ruleze usor. Rulare: greu python3 pregatire.py"""
from baza_trad import *
S = [k for k in comun._C if not e_moneda(k)]
t = pd.concat([x[x.simbol.isin(S + ['PF_XBTUSD', 'PF_ETHUSD'])] for x in pd.read_csv(D + 'kraken_orar.csv.gz', chunksize=1_000_000)]); t['dt'] = pd.to_datetime(t.ts, unit='ms'); t[t.dt < TAIERE].to_pickle(LU + 'orar_trad.pkl')
f = pd.read_csv(D + 'kraken_finantare.csv.gz'); f = f[f.simbol.isin(S)].copy(); f['dt'] = pd.to_datetime(f.ts, utc=True).dt.tz_localize(None); f[f.dt < TAIERE].to_pickle(LU + 'fin_trad.pkl')
