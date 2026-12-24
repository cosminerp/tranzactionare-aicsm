"""Reluare independentă a codului din aplicație (pariuai/cont_ai, nemodificat): eu îi dau ceasul, cotațiile (din barele orare Kraken), spreadul zilei, finanțarea pe oră, fișele contractelor și lumânările.
Scorurile MODEL2 vin din studiu (verificate separat); tot restul - portofoliul lui, trendurile, mărimile, ordinele, registrul - e codul din aplicație."""
import sys, os, json, time, sqlite3, math, warnings; warnings.filterwarnings('ignore'); sys.dont_write_bytecode = True
APP = os.environ.get('APP_CONT', '/home/claude/orch/integrare_cont'); sys.path.insert(0, APP); sys.path.insert(1, '/home/claude/orch/s_judecator/livrare/model2'); sys.path.insert(2, '/home/claude/orch/s_judecator/livrare')
import numpy as np, pandas as pd
from portofoliul_meu import Lume, L, D, M2, LM
LCA = '/home/claude/orch/s_judecator/lucru/cont_ai/'; ZI, ORA = 86400, 3600; E0 = pd.Timestamp('1970-01-01')
def ore_kraken():
    """preț la fiecare oră fixă (deschiderea barei orare), zi x oră x contract, pentru 2024-11 .. 2026-12; float32"""
    f = LCA + 'ore24.npz'
    if os.path.exists(f): z = np.load(f, allow_pickle=False); return z['p'], [str(x) for x in z['s']], int(z['z0'])
    S, P = {}, []; z0 = (pd.Timestamp('2024-11-01') - E0).days; nz = (pd.Timestamp('2026-12-24') - E0).days - z0
    for g in ('kraken_orar.csv.gz', 'kraken_scoase_orar.csv.gz'):
        noi = set()
        for t in pd.read_csv(D + g, usecols=['simbol', 'ts', 'o'], dtype={'simbol': 'category', 'o': 'float32'}, chunksize=1_500_000):
            t = t[(t.ts >= z0 * ZI * 1000) & (t.ts < (z0 + nz) * ZI * 1000)]; h = (t.ts // 3600000).to_numpy(); c = t.simbol.astype(str).to_numpy()
            for s in np.unique(c):
                if s in S and s not in noi: continue                          # relistat: rămâne lista vie
                noi.add(s); j = S.setdefault(s, len(S)); P.append((j, h[c == s], t.o.to_numpy()[c == s]))
    p = np.full((nz, 24, len(S)), np.nan, 'float32')
    for j, h, o in P: d = h // 24 - z0; p[d, h % 24, j] = o
    np.savez(f, p=p, s=np.array(list(S)), z0=z0); return p, list(S), z0
class Piata:
    def __init__(s):
        s.p, s.sim, s.z0 = ore_kraken(); s.ix = {x: i for i, x in enumerate(s.sim)}; W = s.W = Lume(); s.kix = {k: i for i, k in enumerate(W.kr) if k}; sp = pd.read_pickle(L + 'spread.pkl'); mid = (sp['bid'] + sp['ask']) / 2; q = ((sp['ask'] - sp['bid']) / mid * 1e4); s.sp = q.where((q >= 0) & (q < 2000)).rolling(30, min_periods=5).median().shift(1).reindex(pd.date_range(sp['bid'].index[0], '2026-12-24')).ffill(limit=30).bfill()
        f = pd.read_csv(D + 'finantare_zilnica_kraken.csv.gz', index_col=0, parse_dates=True); s.fz = f; k = pd.read_csv(D + 'kraken_finantare.csv.gz', usecols=['simbol', 'ts', 'rata'], dtype={'simbol': 'category'}); k['h'] = pd.to_datetime(k.ts).dt.tz_localize(None).astype('datetime64[s]').astype('int64') // 3600; s.fo = {a: dict(zip(b.h, b.rata)) for a, b in k.groupby('simbol', observed=True)}
        K = pd.read_pickle(L + 'kraken.pkl'); s.K = K; s.inst = {x['symbol']: x for x in json.load(open(D + 'kraken_instrumente.json'))}; c = K['k_c']; s.viata = {x: ((c[x].first_valid_index() - E0).days, (c[x].last_valid_index() - E0).days) for x in c}
        s.fise = {}
        for x in c:
            i = s.inst.get(x)
            if i: s.fise[x] = {'symbol': x, 'tickSize': i['tickSize'], 'contractValueTradePrecision': i['contractValueTradePrecision'], 'tradeable': True, 'isExpired': False}
            else: u = float(c[x].dropna().iloc[-1]); s.fise[x] = {'symbol': x, 'tickSize': 10. ** (math.floor(math.log10(u)) - 4), 'contractValueTradePrecision': int(max(-6, min(6, math.ceil(math.log10(u))))), 'tradeable': True, 'isExpired': False}
    def pret(s, x, t):
        """linie dreaptă între orele fixe"""
        h = t / ORA; h0 = int(h); d, o = h0 // 24 - s.z0, h0 % 24; j = s.ix.get(x)
        if j is None or not 0 <= d < len(s.p): return None
        a = float(s.p[d, o, j]); h1 = h0 + 1; d1, o1 = h1 // 24 - s.z0, h1 % 24; b = float(s.p[d1, o1, j]) if d1 < len(s.p) else a
        return None if not a > 0 else a if not b > 0 else a + (b - a) * (h - h0)
    def rata(s, x, h, p):
        """USD pe unitate și oră; reală din 17.12.2025, înainte zilnica estimată / 24"""
        r = s.fo.get(x, {}).get(h)
        if r is not None: return float(r)
        z = E0 + pd.Timedelta(days=h // 24)
        try: v = float(s.fz.at[z, x])
        except KeyError: return None
        return v / 24 * p if v == v else None
    def vii(s, zi): return [x for x, (a, b) in s.viata.items() if a <= zi <= b and x in s.ix]
    def tickere(s, t):
        zi = int(t // ZI); T = []; ts = time.strftime('%Y-%m-%dT%H:%M:%S.000Z', time.gmtime(t)); z = E0 + pd.Timedelta(days=zi); S = s.sp.loc[z] if z in s.sp.index else None; med = float(np.nanmedian(S)) if S is not None else 12.
        for x in s.vii(zi):
            p = s.pret(x, t)
            if not p: continue
            v = S.get(x, np.nan) if S is not None else np.nan; v = min(max(float(v) if v == v else med, .05), 400.); a = p * v / 2e4; T.append({'symbol': x, 'bid': p - a, 'ask': p + a, 'bidSize': 1e9, 'askSize': 1e9, 'last': p, 'markPrice': p, 'lastTime': ts, 'fundingRate': s.rata(x, int(t // ORA), p), 'change24h': 0.0, 'volumeQuote': 1e6, 'suspended': False, 'postOnly': False})
        return T
def baza_piete(M, db):
    """piete.db cu toate lumânările zilnice (codul citește numai zi < azi)"""
    from pariuai.cont_ai.date import deschide
    with deschide(db) as c:
        K = M.K; R = []
        for x in K['k_c']:
            o, h, l, cl, v = (K['k_' + q][x].to_numpy(float) for q in ('o', 'h', 'l', 'c', 'vol')); k = np.flatnonzero(np.isfinite(cl) & (cl > 0)); z = (K['k_c'].index[k] - E0).days; R += [(x, int(a), float(o[i]), float(h[i]), float(l[i]), float(cl[i]), float(v[i] * cl[i])) for a, i in zip(z, k)]
        with c: c.executemany('INSERT OR REPLACE INTO bare VALUES (?,?,?,?,?,?,?)', R); c.executemany('INSERT OR REPLACE INTO cerut VALUES (?,?)', [(x, 10 ** 6) for x in K['k_c']])
class _Arbore:
    def predict(s, M): return M[:, 0]
def model2_din_scoruri(M):
    """ce ar întoarce m2.pentru_calcul: aceleași mărimi de risc ca în studiu, cu scorurile deja calculate în locul trăsăturilor"""
    W = M.W; a = np.load(M2 + 'aux_v4.npz'); A = {k: a[k] for k in ('E', 'v60', 'b1', 'b2', 'bm', 'gama', 'kvm', 'kviu', 'kvarsta')}; R, kc = a['R'], a['kc']; sA, sL = W.sc['ARB_7'], W.sc['LIN_S']
    def f(dosar, db, zi):
        d = W.T.get_loc(E0 + pd.Timedelta(days=zi - 1)); u = slice(d - 129, d + 1); n = 130; i = np.flatnonzero(A['E'][d].astype(bool) & np.isfinite(sA[d] + sL[d])); X = np.stack([sA[d, i], sL[d, i]], 1).astype(np.float32); q = {'P': {'T': W.T[u], 'nume': W.act.astype(object), 'kraken': W.kr.astype(object), 'kc': kc[u]}, 'A': {k: (v[u].astype(bool) if k == 'E' else v[u]) for k, v in A.items()}, 'R': R[u], 'N': W.N, 'X': X, 'rows': (n - 1) * W.N + i, 'zi': np.full(len(i), n - 1), 'nume': ['a', 'b'], 'G': {'G0': ['a', 'b']}, 'C': pd.DataFrame(index=range(n)), 'fara': set()}
        z = E0 + pd.Timedelta(days=zi - 1); return {'q': q, 'model': {'luna': z.replace(day=1), 'arb': [_Arbore()], 'lin': np.array([0., 1.])}, 'luna_model': str(z)[:7], 'spread': M.sp.loc[[z]] if z in M.sp.index else M.sp.iloc[[-1]], 'ziua': z, 'piete_min': 60}
    return f
if __name__ == '__main__':
    t0 = time.time(); p, s, z0 = ore_kraken(); print('ore', p.shape, len(s), round(time.time() - t0, 1), 's')
