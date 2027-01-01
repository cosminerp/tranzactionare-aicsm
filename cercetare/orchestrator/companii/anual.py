"""Modelul înghețat (G5, 5 semințe, antrenat în fiecare an). python3 cod/anual.py <primul an de test> <ultimul> <unde scriu> [seif]   Fără «seif» vede numai până la 31.12.2022."""
import sys, time, os; sys.path.insert(0, './companii/cod'); sys.path.insert(0, './companii/cod')
from pathlib import Path
import numpy as np, pandas as pd, lightgbm as lgb, comp_tablou as CT
from masoara import KR
BAZA = './companii/lucru/'
def totul(seif):
    if not seif:
        z = np.load(BAZA + 'tablou.npz', allow_pickle=False); D = {k: z[k] for k in z.files if k != 'seq'}; p = np.load(BAZA + 'pret.npz')
    else:
        import shutil; d = Path('/dev/shm/seif_companii'); d.mkdir(exist_ok=True); [shutil.copy(a, d / b) for a, b in (('./calculator/companii/pret.npz', 'pret.npz'), (BAZA + 'companii_membri.csv', 'companii_membri.csv'))]
        T, P, Q, M = CT.incarca(d); D = CT.tablou(T, P, Q, M); D.pop('seq', None); D['T'] = np.array([str(x.date()) for x in T]); D['P'] = np.array(P); p = np.load(d / 'pret.npz')
    D['P'] = [str(x) for x in D['P']]; D['T'] = pd.DatetimeIndex(D['T']); D['n'], D['N'] = D['E'].shape; n = D['n']; ix = [[str(x) for x in p['piete']].index(q) for q in D['P']]; k = p['a'][:n] / p['c'][:n]; D['o'] = pd.DataFrame(np.log(np.where(p['o'][:n] > 0, p['o'][:n] * k, np.nan))[:, ix]).ffill(limit=5).to_numpy(); D['a'] = pd.DataFrame(np.where(p['a'][:n] > 0, p['a'][:n], np.nan)[:, ix]).ffill(limit=5).to_numpy()
    M = np.zeros((D['n'], D['N']), bool); m = pd.read_csv(BAZA + 'companii_membri.csv', parse_dates=['opt_in', 'opt_out'])      # numai membrii din ziua aceea: listele Kraken de azi sunt alese după ce au crescut
    for s_, a_, b_ in zip(m.symbol, m.opt_in, m.opt_out):
        q = str(s_).replace('.', '-')
        if q in D['P']: M[D['T'].searchsorted(a_):(D['n'] if pd.isna(b_) else D['T'].searchsorted(b_)), D['P'].index(q)] = True
    f = M.ravel()[D['rows']]; print('rânduri', len(f), 'membri', int(f.sum()), flush=True); D['X'] = D['X'][f]; D['rows'] = D['rows'][f]; D['E'] = D['E'] & M; return D
def tinta(D, h=5):
    o, n = D['o'], D['n']; b = np.nan_to_num(D['b1'], nan=1.); j = D['P'].index('SPY'); y = np.full_like(o, np.nan); y[:n - 1 - h] = o[1 + h:n] - o[1:n - h]; y = y - b * y[:, [j]]; y = y / (np.clip(np.nan_to_num(D['v60'], nan=.02), .006, .12) * h ** .5); y[~D['E']] = np.nan; y -= np.nanmean(y, 1, keepdims=True); return np.clip(y, -3, 3).ravel()[D['rows']].astype(np.float32)
def rang(D, r, s): x = np.full(D['n'] * D['N'], np.nan); x[r] = s; return (pd.DataFrame(x.reshape(D['n'], D['N'])).rank(axis=1, pct=True).to_numpy().ravel()[r] * 2 - 1).astype(np.float32)
if __name__ == '__main__':
    a0, a1, unde, seif = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3], len(sys.argv) > 4; os.makedirs(unde, exist_ok=True); t0 = time.time(); D = totul(seif); X, y, zi = D['X'], tinta(D), D['rows'] // D['N']; ok = np.isfinite(y); print(X.shape, str(D['T'][-1].date()), round(time.time() - t0), 's', flush=True)
    np.savez(f'{unde}/baza.npz', T=np.array([str(x.date()) for x in D['T']]), P=np.array(D['P']), E=D['E'], dv60=D['dv60'].astype(np.float32), fw=D['fw'].astype(np.float32), a=D['a'].astype(np.float32), v60=np.nan_to_num(D['v60']).astype(np.float32))
    for an in range(a0, a1 + 1):
        z0, z1 = np.searchsorted(D['T'], pd.Timestamp('2006-07-01')), np.searchsorted(D['T'], pd.Timestamp(f'{an - 1}-12-31'), 'right') - 7; tr = np.flatnonzero((zi >= z0) & (zi < z1) & ok); a, b = np.searchsorted(D['T'], pd.Timestamp(f'{an}-01-01')), np.searchsorted(D['T'], pd.Timestamp(f'{an}-12-31'), 'right'); te = np.flatnonzero((zi >= a) & (zi < b)); S = lgb.Dataset(X[tr], y[tr], params=dict(max_bin=63, verbose=-1), free_raw_data=True).construct(); p = 0
        for sam in range(5): M = lgb.train(dict(objective='regression', num_leaves=31, min_data_in_leaf=3000, learning_rate=.03, feature_fraction=.5, bagging_fraction=.5, bagging_freq=1, lambda_l2=10., max_bin=63, num_threads=2, verbose=-1, seed=sam), S, 300); p = p + M.predict(X[te])
        r = D['rows'][te]; np.savez_compressed(f'{unde}/{an}.npz', rows=r, s=rang(D, r, p)); g = ok[te]; print(an, 'rânduri de învățare', len(tr), '| corelație pe anul nevăzut', '(ascunsă)' if seif else round(float(np.corrcoef(p[g], y[te][g])[0, 1]), 4), '|', round(time.time() - t0), 's', flush=True)
