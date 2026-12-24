from portofoliul_meu import *
rng = np.random.default_rng(5); NS, Z = 6000, 728; b = pd.read_pickle(LM + 'repro.pkl')['f'].net; g = pd.read_csv(LM + 'flux_cinstit_m2.csv', index_col=0, parse_dates=True).net
def drum(sh, x): e = (x - x.mean()).to_numpy(); v = e.std(); i = rng.integers(0, len(e) - 10, (NS, Z // 10 + 1)); return e[(i[..., None] + np.arange(10)).reshape(NS, -1)[:, :Z]] + sh * v / 365 ** .5
def reg(c, dd, p): 
    sc = (np.maximum(np.maximum.accumulate(c, 1), 0) - c) >= dd; st = np.where(sc.any(1), sc.argmax(1), 10 ** 6)
    for zi, pr in p: rau = (c[:, min(zi, c.shape[1]) - 1] < pr) & (st >= zi) if c.shape[1] >= zi else np.zeros(len(c), bool); st = np.where(rau, zi, st)
    return st
P = ((182, -.03), (364, .0)); R = []
print('volatilitate pe an: %.1f%%; reguli: scadere, 26 sapt < -3%%, 52 sapt < 0' % (100 * b.std() * 365 ** .5))
for sh in (-.5, 0, .5, .9, 1.5, 2.):
    c = drum(sh, b).cumsum(1); r = [sh]
    for dd in (.08, .10, .12): st = reg(c, dd, P); r += [100 * (st <= 91).mean(), 100 * (st <= 182).mean(), 100 * (st <= 364).mean()]
    R.append(r)
T = pd.DataFrame(R, columns=['Sharpe'] + [f'dd{d}_{w}s' for d in (8, 10, 12) for w in (13, 26, 52)]); print(T.round(1).to_string(index=False)); T.to_json(LM + 'oprire_m2.json', orient='records')
for n, f in (('publicat', b), ('cinstit', g)):
    q = []
    for a in pd.date_range('2022-07-13', '2025-12-01', freq='MS'):
        x = f[a:].to_numpy()[:Z][None]; c = x.cumsum(1); st = int(reg(c, .12, P)[0]); q.append((a, st if st < 10 ** 6 else None, 100 * c[0, min(st, c.shape[1] - 1)]))
    q = pd.DataFrame(q, columns=['a', 'st', 'rez']); q['an'] = np.where(q.a < '2024', '2022-2023', np.where(q.a < '2025', '2024', '2025')); print(n); print(q.groupby('an').agg(porniri=('rez', 'size'), oprite=('st', 'count'), rez_min=('rez', 'min'), rez_median=('rez', 'median'), zile=('st', 'median')).round(1).to_string())
