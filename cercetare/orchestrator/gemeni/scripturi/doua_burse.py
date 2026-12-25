"""Familia 9: același contract pe Kraken și pe OKX Europe. Bare orare de tranzacții pe amândouă (numai ore cu volum pe amândouă). A = Kraken, B = OKX."""
from baza import *
from motor import *
import sys; sys.path.insert(0, '<lucru>/s_finantare/livrare')
_fis = {f[:-11] for f in os.listdir(D + 'okx') if f.endswith('_ora.csv.gz')}
def nume_okx(s):
    m = C.moneda(s)
    if m in ('ANTX', 'OPENAIX', 'WTIOIL', 'BRENTOIL'): return {'ANTX': 'ANTHROPIC', 'OPENAIX': 'OPENAI', 'WTIOIL': 'CL', 'BRENTOIL': 'BZ'}[m]
    return m[:-1] if m.endswith('X') and m[:-1] in _fis and not C.e_moneda(s) else m
_M = {}
def _brut(b):
    if b not in _M:
        t = pd.read_csv(D + f'okx/{b}_ora.csv.gz'); t.index = pd.DatetimeIndex(pd.to_datetime(t.ts, unit='ms')); f = pd.read_csv(D + f'okx/{b}_fin.csv.gz'); f.index = pd.DatetimeIndex(pd.to_datetime(f.ts.astype('int64'), unit='ms')).round('h'); _M[b] = (t, f[~f.index.duplicated()])
    return _M[b]
def okx(b, test):
    t, f = _brut(b); t = t[t.index < (TEST_FIN if test else DEV_FIN)]
    return t.inchidere.where(t.usd > 0), t.usd, pd.to_numeric(f.realizat, errors='coerce').dropna()
def spread_okx():
    x = json.load(open(D + 'locuri/okx_eea_tick_FUTURES.json'))['d']; x = x['data'] if isinstance(x, dict) else x; o = {}
    for a in x:
        if 'XPERP' not in a['instId']: continue
        try: b, k = float(a['bidPx']), float(a['askPx']); o[a['instId'].split('-')[0]] = (k - b) / (k + b) * 2e4
        except Exception: pass
    return o
SO = spread_okx(); SK = {k: x.get('spread_pb') for k, x in C._C.items()}
def lista(prag=1e5):
    H = orar(False); c, v = H['c'], H['vol']; o = []
    for s in c.columns:
        b = nume_okx(s)
        if b not in _fis or s in ('PF_SNDKUSD',): continue
        _, u, _ = okx(b, False)
        if len(u) < 240: continue
        kv = (v[s] * c[s])[u.index[0]:].resample('D').sum()[-30:].median()
        if u.resample('D').sum()[-30:].median() >= prag and kv >= prag and (SK.get(s) or 99) <= 20 and SO.get(b, 99) <= 20: o.append((s, b))
    return o
_P = {}
def date_pereche(s, b, test=False):
    if (s, b, test) in _P: return _P[s, b, test]
    H = orar(test); a, va = H['c'][s], H['vol'][s]; q, u, f = okx(b, test); i0 = max(q.first_valid_index(), a.first_valid_index()); ix = pd.date_range(i0, a.index[-1], freq='h'); a, va, q, u = (y.reindex(ix) for y in (a, va, q, u)); bun = ((va > 0) & (u > 0)).to_numpy()
    t = (ix - pd.Timestamp(0)).total_seconds().to_numpy().astype('int64') + 3600; pa, pb = a.to_numpy(float), q.to_numpy(float); x = np.where(bun, np.log(pa / pb), np.nan); FN = finantare([s]); of = (FN.index - pd.Timestamp(0)).total_seconds().to_numpy().astype('int64')
    rA, fA = finantare_la(t, of, FN[s].to_numpy()) if s in FN else (np.zeros(len(t)),) * 2
    per = 8 if len(f) < 3 else int(max(1, round(pd.Series(f.index).diff().median() / pd.Timedelta(hours=1)))); fo = f.reindex(pd.date_range(ix[0].floor('D'), ix[-1] + pd.Timedelta(hours=9), freq='h')); ro = fo.bfill(limit=per - 1) / per; ofo = (ro.index - pd.Timedelta(hours=1) - pd.Timestamp(0)).total_seconds().to_numpy().astype('int64')      # plata de la ora T acoperă orele (T−per, T]
    rB, fB = finantare_la(t, ofo, ro.to_numpy()); fB = pd.Series(fB).shift(per).fillna(0).to_numpy()
    ha, hb = SK[s] / 2e4, SO[b] / 2e4; va_ = float(pd.Series(np.log(pa[bun])).diff().std() * 1e4)
    L = [Picior(s, pa * (1 - ha), pa * (1 + ha), rA, fA, 1., va_, 3600), Picior(b, pb * (1 - hb), pb * (1 + hb), rB, fB, -1., va_, 3600)]; _P[s, b, test] = (t, x, L, bun, {W: reper(t, x, W, 3600) for W in (12, 48, 168)}); return _P[s, b, test]
def pereche(s, b, W, k, cost, test=False, vechi=False, stres=1., exec_=1):
    t, x, L, bun, MS = date_pereche(s, b, test); m, sg = MS[W]
    return ruleaza(t, x, L, W, k, 3600, cost=cost, stres=stres, bun=bun, pas_exec=0 if vechi else exec_, max_intarziere_s=3600 * 3, m=m, s=sg), len(t) / 24 / 30.4
if __name__ == '__main__':
    P = lista(); print(len(P), 'contracte comune', [b for _, b in P])
    for cost in ('imediat', 'formula'):
        for vechi in (True, False):
            for W, k in ((12, 2), (12, 4), (48, 2), (48, 4), (168, 2), (168, 4)):
                S = [pereche(s, b, W, k, cost, vechi=vechi) for s, b in P]; T = pd.concat([x[0] for x in S]); print(cost, 'ACELAȘI preț' if vechi else 'ora următoare', W, k, {a: (float(c) if isinstance(c, (np.floating,)) else c) for a, c in sumar(T, max(x[1] for x in S)).items()})
