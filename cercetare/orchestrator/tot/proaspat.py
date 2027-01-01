"""Rețele antrenate cu un an mai mult, pentru al doilea an al fiecărui bloc. python3 proaspat.py <ani> <semințe> | python3 proaspat.py masoara"""
import sys; AN = sys.argv[1]; SEMINTE_ALE_MELE = sys.argv[2] if len(sys.argv) > 2 else ''; sys.argv = ['retea.py', '2008', '0']
exec(open('retea.py').read().split("if __name__")[0])
if AN != 'masoara':
    d = date()
    for an in AN.split(','):
        z0, z1 = np.searchsorted(d['T'], np.datetime64(f'{an}-01-01')), np.searchsorted(d['T'], np.datetime64(f'{an}-12-31'), 'right'); te = np.flatnonzero((d['zi'] >= z0 - 1) & (d['zi'] < z1))
        for sam in [int(x) for x in SEMINTE_ALE_MELE.split(',')]: o, mu, sd = invata(d, z0 - 15, 1000 * int(an) + sam, (400,)); X = np.clip(np.nan_to_num((d['X'][te] - mu) / sd), -4, 4).astype(F); np.savez_compressed(f'{L}P_{an}_{sam}.npz', zi=d['zi'][te], pi=d['pi'][te], s=raspunde(o[400][0], X)); print(an, sam, flush=True)
else:
    src = open('masoara_n.py').read(); a = src.index("a, o, adv ="); b = src.index("sR = np.zeros"); d = date(); q = np.load(L + 'piata.npz'); q = {k: q[k] for k in q.files}; T = pd.DatetimeIndex(q['T']); n, N = q['a'].shape; exec(src[a:b])
    V, P = np.zeros((n, N)), np.zeros((n, N)); ani = [2009, 2011, 2013, 2015, 2017, 2019, 2021]
    for b in ('2008', '2010', '2012', '2014', '2016', '2018', '2020'):
        for s in range(4): z = np.load(f'{L}N_{b}_{s}.npz'); V[z['zi'], z['pi']] += z['s400'] / 4
    P[:] = V
    for an in ani:
        k = np.flatnonzero((T.year == an)); P[k] = 0
        for s in range(4): z = np.load(f'{L}P_{an}_{s}.npz'); m_ = T[z['zi']].year == an; P[z['zi'][m_], z['pi'][m_]] += z['s'][m_] / 4
    m = np.isin(T.year, ani); v, p = (merge(x)[0].sum(1) for x in (V, P)); print('vechi', round(sh(v[m]), 2), 'proaspete', round(sh(p[m]), 2), {a: (round(sh(v[T.year == a]), 1), round(sh(p[T.year == a]), 1)) for a in ani})
