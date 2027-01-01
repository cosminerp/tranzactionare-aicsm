"""Cât din câștig ține după ce trece timpul de la închiderea zilei: intrarea la 0, 1, 2, 4, 8, 12 ore după 00:00 UTC, pe aceleași rânduri Kraken cu prețuri orare."""
import sys; sys.path.insert(0, './arbori_monede/cod'); sys.path.insert(0, './strateg/cod')
from strica2 import *
D = date(); K = kraken(D); q = pd.read_csv('./date/kraken_orar.csv.gz', usecols=['simbol', 'ts', 'o', 'c', 'vol']); ts = pd.to_datetime(q.ts, unit='ms'); kr = {k: j for j, k in enumerate(D['a']['kraken']) if k}; q = q[q.simbol.isin(kr)]; ts = ts[q.index]; H = {}
print('piețe', q.simbol.nunique(), 'de la', ts.min(), 'până la', ts.max(), '| ore fără nicio tranzacție', round(float((q.vol == 0).mean()), 2), flush=True)
for h in (0, 1, 2, 4, 8, 12):
    m = (ts.dt.hour == h).to_numpy(); z = pd.DatetimeIndex(ts[m].dt.normalize()); M = np.full((D['n'] + 2, D['N']), np.nan); t = D['T'].get_indexer(z); ok = t >= 0; M[t[ok], np.array([kr[x] for x in q.simbol[m]])[ok]] = q.o[m].to_numpy()[ok]; e = np.full((D['n'], D['N']), np.nan); e[:-2] = M[2:-2] / M[1:-3] - 1; H[h] = e[D['zi'], D['ac']]
are = np.all([np.isfinite(x) for x in H.values()], 0); print('rânduri Kraken cu toate orele', round(float(are[K['sel'] & (D['T'][D['zi']] >= '2022-07-12')].mean()), 2))
an0 = range(2020, 2025); S = {'arbori h=1': ('N', *arb(1, an0))}
for fel, pas in (('N', 400), ('D', 60)): S[f'Strategul {fel}'] = (fel, *scor(fel, range(2020, 2027), pas))
for nume, (fel, r, s) in S.items():
    s = lin(D, r, s, .3)
    for et, a, b in (('07.2022–2024', '2022-07-12', '2024-12-30'), ('2025–2026', '2024-12-31', '2026-12-22')):
        if nume.startswith('arbori') and a > '2023': continue
        sel = K['sel'] & are & (D['T'][D['zi']] >= a) & (D['T'][D['zi']] <= b); o = []
        for h, x in [('închidere', K['ret'])] + list(H.items()): f, w, (y, p, *_) = portofoliu(D, fel, r, s, sel, ret=np.clip(np.nan_to_num(x), -.9, 3), fin=K['fin'], cost=K['cost']); o.append(f"{h}: {cifre(y)['sharpe']:.2f} ({cifre(p)['sharpe']:.2f})")
        print(f"{nume:12} {et}: net (brut) la ora →", ' | '.join(o), flush=True)
