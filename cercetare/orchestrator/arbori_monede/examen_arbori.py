"""Examenul 2025–2026 al amestecului Strategul de azi + arborii h=1. O singură rulare."""
import sys; sys.path.insert(0, './arbori_monede/cod'); sys.path.insert(0, './strateg/cod')
from strica2 import *
def serii(D, K, ret=None, sel0=None):
    an = range(2020, 2027); R = {'N': scor('N', an, 400), 'D': scor('D', an, 60), 'G': arb(1, an)}; o = {}
    for k, (r, s) in R.items(): sel = K['sel'] & (D['T'][D['zi']] >= '2022-07-12') & (True if sel0 is None else sel0); f, w, (y, p, *_) = portofoliu(D, 'D' if k == 'D' else 'N', r, lin(D, r, s, .3), sel, ret=K['ret'] if ret is None else ret, fin=K['fin'], cost=K['cost']); o[k] = (pd.Series(y, D['T'][f.z0:f.z0 + f.nz] + pd.Timedelta(days=1)), f, w)
    return o
def amestec(o): d = slice('2022-07-13', '2024-12-31'); y = {k: v[0] / v[0][d].std() for k, v in o.items()}; az = y['N'] + y['D']; return az / az[d].std(), y['G'], az / az[d].std() + y['G'].reindex(az.index).fillna(0)
def rez(x): v = x['2025':'2026-12-23']; return f"{cifre(v)['sharpe']:.2f} (t {cifre(v)['t']}) | 2025 {cifre(v['2025'])['sharpe']:.2f}, 2026 {cifre(v['2026'])['sharpe']:.2f} | 07.2022–2024 {cifre(x[:'2024'])['sharpe']:.2f} | tot {cifre(x[:'2026-12-23'])['sharpe']:.2f}"
if __name__ == '__main__':
    D = date(); K = kraken(D); o = serii(D, K); az, g, am = amestec(o); print('Strategul de azi ', rez(az)); print('arborii h=1      ', rez(g)); print('AMESTECUL        ', rez(am), flush=True)
    s = pd.read_csv('./s_intrare/lucru/net_directia.csv'); e = pd.Series(s.net.to_numpy(), pd.to_datetime(s.zi, unit='D'))
    for nume, y in (('azi', az), ('amestecul', am)):
        q = pd.concat([e.rename('e'), y.rename('a')], axis=1).dropna()['2022-07-13':'2026-12-23']; ke, ka = q.e[:'2024'].std(), q.a[:'2024'].std()
        for p in (0, .25, .35): x = (1 - p) * q.e / ke + p * q.a / ka; print('lângă Direcția,', nume, p, {n: (cifre(x[a:b])['sharpe'], cifre(x[a:b])['scadere']) for n, a, b in (('tot', None, None), ('până în 2024', None, '2024-12-31'), ('2025–26', '2025-01-01', None))}, flush=True)
    h1 = ret_ora(D, K, 1); h0 = ret_ora(D, K, 0); are = np.isfinite(h0) & np.isfinite(h1)
    for et, h in (('00:00 UTC', h0), ('01:00 UTC', h1)): a, b, c = amestec(serii(D, K, np.clip(np.nan_to_num(h), -.9, 3), are)); print('intrare', et, '| azi', rez(a), '\n                   amestec', rez(c), flush=True)
