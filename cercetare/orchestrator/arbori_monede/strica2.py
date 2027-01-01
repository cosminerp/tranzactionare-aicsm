"""Încerc să stric arborii h=1, numai pe anii de alegere (Binance 2020–2024, Kraken 07.2022–2024). python3 cod/strica2.py"""
import sys; sys.path.insert(0, './arbori_monede/cod'); sys.path.insert(0, './strateg/cod')
from masoara2 import *
CUT = '2024-12-31'
def arb(h, ani): Z = [np.load(f'./arbori_monede/lucru/arbori/G{h}_{an}.npz') for an in ani]; return np.concatenate([z['rand'] for z in Z]), np.concatenate([z['s'] for z in Z])
def intarziat(D, r, s, zile=1):
    i = np.searchsorted(D['rows'], r); v = np.zeros(len(D['rows']), F); v[i] = s; pos = np.full(D['n'] * D['N'], -1); pos[D['rows']] = np.arange(len(D['rows'])); q = r - zile * D['N']; k = np.where(q >= 0, pos[np.maximum(q, 0)], -1); return np.where(k >= 0, v[k], 0).astype(F)
def ret_ora(D, K, ore=1):
    """randamentul zilnic pe Kraken de la ora `ore` UTC la aceeași oră a zilei următoare, pe rândurile tabelului (rândul zilei d = câștigul zilei d+1, început cu `ore` ore mai târziu)"""
    q = pd.read_csv('./date/kraken_orar.csv.gz', usecols=['simbol', 'ts', 'o', 'c']); ts = pd.to_datetime(q.ts, unit='ms' if q.ts.iloc[0] > 1e11 else 's'); kr = {k: j for j, k in enumerate(D['a']['kraken']) if k}; m = (ts.dt.hour == ore) & q.simbol.isin(kr); z, p, o = ts[m].dt.normalize(), q.simbol[m], q.o[m]
    M = np.full((D['n'] + 2, D['N']), np.nan); t = D['T'].get_indexer(pd.DatetimeIndex(z)); ok = t >= 0; M[t[ok], [kr[x] for x in p[ok]]] = o[ok]; e = np.full((D['n'], D['N']), np.nan); e[:-2] = M[2:-2] / M[1:-3] - 1; return e[D['zi'], D['ac']]
if __name__ == '__main__':
    D = date(); K = kraken(D); ani = range(2020, 2025); r, s0 = arb(1, ani); s = lin(D, r, s0, .3); bk = K['sel'] & (D['T'][D['zi']] >= '2022-07-12') & (D['T'][D['zi']] <= CUT)
    def B(s, sel=None, c=1.): f, w, (y, *_) = portofoliu(D, 'N', r, s, (D['rg'] < 100) if sel is None else sel, cost=D['cost'] * c); return zi_(pd.Series(y, D['T'][f.z0:f.z0 + f.nz])['2020':])
    def Q(s, sel=None, c=1., ret=None): f, w, (y, *_) = portofoliu(D, 'N', r, s, bk if sel is None else sel, ret=K['ret'] if ret is None else ret, fin=K['fin'], cost=K['cost'] * c); return zi_(pd.Series(y, D['T'][f.z0:f.z0 + f.nz]))
    print('așa cum e            Binance', B(s), '| Kraken', Q(s), flush=True); print('o zi întârziere      Binance', B(intarziat(D, r, s)), '| Kraken', Q(intarziat(D, r, s)), flush=True); print('cost ×1,5            Binance', B(s, c=1.5), '| Kraken', Q(s, c=1.5), flush=True)
    e = ret_ora(D, K, 1); are = np.isfinite(e); k0 = np.where(are, K['ret'], 0); k1 = np.where(are, np.clip(np.nan_to_num(e), -.9, 3), 0); print('zile cu preț orar', round(float(are[bk].mean()), 3), '| corelația celor două randamente', round(float(np.corrcoef(k0[bk & are], k1[bk & are])[0, 1]), 3)); print('intrare la 00:00 UTC (numai unde am ora) Kraken', Q(s, ret=k0), '\nintrare la 01:00 UTC                      Kraken', Q(s, ret=k1), flush=True)
    kvm = np.where(np.isfinite(D['a']['kvm']), D['a']['kvm'], -1)[D['zi'], D['ac']]; lk = np.full(len(kvm), 999)
    for z in np.unique(D['zi'][bk]): i = np.flatnonzero(bk & (D['zi'] == z)); lk[i] = (-kvm[i]).argsort().argsort()
    print('Kraken, primele 30 după volum', Q(s, bk & (lk < 30)), '| locurile 31–100', Q(s, bk & (lk >= 30)), '\nBinance, primele 30', B(s, D['rg'] < 30), '| 31–100', B(s, (D['rg'] >= 30) & (D['rg'] < 100)), flush=True)
    g0 = np.random.default_rng(7); i = np.searchsorted(D['rows'], r); ac = D['ac'][i]; m = []
    for _ in range(8): p = g0.permutation(D['N']); x = np.zeros(D['n'] * D['N'], F); x[r] = s; m.append(float(B(x[(r // D['N']) * D['N'] + p[ac]]).split()[0]))
    print('8 martori cu scorurile altor piețe, Binance', m)
