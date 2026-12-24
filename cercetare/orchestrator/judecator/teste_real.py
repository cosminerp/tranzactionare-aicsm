from repro import *
from teste_comune import an, linie
import gzip, time
t0 = time.time(); X = Date(); P = pregateste(X); FIN = finantare_tinere(X); REZ = {}
def scrie(k, o): REZ[k] = an(o) | {'tot': masura(o.net['2022-04-22':])}; print(linie(k, REZ[k]), '| tot S', REZ[k]['tot']['sharpe'], 't', REZ[k]['tot']['t'])
# 1) costul folosit fata de pretul real al unui ordin de 1.000 USD (analitica Kraken 'slippage': pretul mediu de executie) si fata de spreadul masurat orar in oct-dec 2026
n = lambda x: float(x) if x not in (None, '') else np.nan; A, B = {}, {}
l0 = json.loads(gzip.open(D + 'analitice/slippage_86400.jsonl.gz', 'rt').readline()); print('campuri slippage:', list(l0['V'][0]['bid'].keys()))
for l in gzip.open(D + 'analitice/slippage_86400.jsonl.gz', 'rt'):
    q = json.loads(l); a, b = {}, {}
    for T, V in zip(q['T'], q['V']):
        for t, x, y in zip(T, V['ask'].get('slippage_1k', []), V['bid'].get('slippage_1k', [])): a[t], b[t] = n(x), n(y)
    A[q['s']], B[q['s']] = a, b
a, b = pd.DataFrame(A), pd.DataFrame(B); a.index = pd.to_datetime(a.index, unit='s'); b.index = pd.to_datetime(b.index, unit='s'); s1k = ((a - b) / ((a + b) / 2) * 1e4); s1k = s1k.where((s1k >= 0) & (s1k < 2000)); m1k = s1k.rolling(30, min_periods=5).median().shift(1).reindex(index=X.zile, columns=X.k)
H = pd.read_pickle(L + 'baza.pkl')['H']; i = np.arange(X.zile.get_loc(pd.Timestamp('2025-01-01')), X.T - 1); tr = np.abs(np.diff(H, axis=0))[i - 1]; s0 = X.sp[i]; s1 = m1k.to_numpy()[i]; ok = np.isfinite(s0) & np.isfinite(s1); w = tr * ok
print('spread mediu ponderat cu ce se tranzactioneaza, 2025-26: folosit in cost %.1f pb, ordin de 1.000 USD %.1f pb (acoperire %.0f%% din tranzactii)' % ((w * np.nan_to_num(s0)).sum() / w.sum(), (w * np.nan_to_num(s1)).sum() / w.sum(), 100 * w.sum() / tr.sum()))
mas = json.load(open(D + 'cost_kraken.json'))['piete']; sm = np.array([(mas.get(k) or {}).get('spread_pb') or np.nan for k in X.k], float); i3 = np.arange(X.zile.get_loc(pd.Timestamp('2026-10-09')), X.T - 1); t3 = np.abs(np.diff(H, axis=0))[i3 - 1]; q0 = X.sp[i3]; qm = np.tile(sm, (len(i3), 1)); ok = np.isfinite(q0) & np.isfinite(qm); w = t3 * ok; print('oct-dec 2026: spread folosit %.1f pb, masurat orar %.1f pb (acoperire %.0f%%)' % ((w * np.nan_to_num(q0)).sum() / w.sum(), (w * np.nan_to_num(qm)).sum() / w.sum(), 100 * w.sum() / t3.sum()))
# spreadul la ora 00:00 poate fi altfel decat peste zi: costul cu maximul dintre cele doua surse
sp_max = np.fmax(X.sp, m1k.to_numpy())
# 2) loturi si ordin minim
I = {x['symbol']: x for x in json.load(open(D + 'kraken_instrumente.json'))}; lot = np.array([10.0 ** (-(I[k].get('contractValueTradePrecision') or 0)) if k in I else np.nan for k in X.k]); val = lot * X.c[-2]; v = pd.Series(val, X.k).dropna(); print('valoarea unui lot azi, USD: mediana %.2f, p95 %.2f, cele mai mari' % (v.median(), v.quantile(.95)), v.sort_values().tail(5).round(1).to_dict())
def ruleaza_real(cap=None, pret=None, R=None, sp=None, minim=5.0, elig=None):
    """motorul din repro.py, cu tintele rotunjite la lot si ordine de cel putin `minim` USD pentru un capital `cap`"""
    X.sp, vechi = (X.sp if sp is None else sp), X.sp
    if cap is None: o = ruleaza(X, P, R, FIN, pret=pret, elig_extra=elig); X.sp = vechi; return o
    import repro; vt = repro.tinta; q = X.o if pret is None else pret; st = {'d': None}
    # rotunjirea se face in tinta: aflam ziua dupa vectorul de volatilitate primit
    idx = {P['vz'][d][np.isfinite(P['vz'][d])].tobytes()[:64]: d for d in range(X.T)}
    o, HH, rz, cost = ruleaza(X, P, R, FIN, pret=pret, elig_extra=elig, detalii=True); LT = np.where(np.isfinite(lot), lot, 1.0 / np.where(np.isfinite(X.c[-2]), X.c[-2], 1)); unit = LT * q / cap; W = np.where(np.isfinite(unit) & (unit > 0), np.round(HH / unit) * unit, HH); W = np.nan_to_num(W); pas = np.zeros_like(W); p = np.zeros(X.S); G = []
    for d in range(X.T - 1):
        n_ = W[d].copy(); mic = (np.abs(n_ - p) * cap < minim) & (n_ != 0); n_[mic] = p[mic]; tr = np.abs(n_ - p); G.append((np.nansum(n_ * np.nan_to_num(rz[d])), np.nansum(tr * np.nan_to_num(cost[d])), -np.nansum(n_ * FIN[d]), (tr * cap)[tr > 0].sum(), (tr > 0).sum(), np.median((tr * cap)[tr > 0]) if (tr > 0).any() else np.nan)); p = n_ * (1 + np.nan_to_num(rz[d]))
    g = pd.DataFrame(G, X.zile[:-1], ['brut', 'cost', 'finantare', 'usd', 'ordine', 'ordin_median']).loc[o.index]; g[['brut', 'cost', 'finantare']] /= R.norma; g['net'] = g.brut - g.cost + g.finantare; X.sp = vechi; return g
R0 = type('R0', (Reg,), {'iesire': 120}); zz = np.load(L + 'ore.npz'); o1 = zz['o'][1].astype(float); p1 = np.where(np.isfinite(o1), o1, X.o); V = lambda **k: type('V', (R0,), k)
scrie('baza', ruleaza_real(None, None, R0)); scrie('cost din ordinul real de 1.000 USD (maximul surselor)', ruleaza_real(None, None, R0, sp_max))
for cap in (10000, 5000, 2500): g = ruleaza_real(cap, None, R0); scrie(f'loturi si ordin minim 5 USD, capital {cap}', g); print('     ordine pe zi %.0f, ordin median %.0f USD, rulaj pe zi %.0f USD' % (g.ordine['2025':].mean(), g.ordin_median['2025':].median(), g.usd['2025':].mean()))
RC = V(stres=1.5, volmin=50e3, spread_max=60, fara_short_sub=60); c = ruleaza_real(10000, p1, RC); scrie('C TOATE DEODATA (01:00, cost x1,5, 50k, 60 pb, 60 zile, loturi)', c); c.to_pickle(L + 'realist.pkl')
ci = ruleaza_real(5000, p1, V(stres=1.5, volmin=50e3, spread_max=60, fara_short_sub=60), sp_max); scrie('   la fel, cost din ordin real, capital 5000', ci)
# la fel + o zi intarziere
o = ruleaza(X, P, V(stres=1.5, volmin=50e3, spread_max=60, fara_short_sub=60), FIN, pret=p1, intarziere=1); scrie('   la fel + o zi intarziere (fara loturi)', o)
json.dump(REZ, open(L + 'rez_real.json', 'w'), default=float, indent=1); print('timp', round(time.time() - t0, 1)); 
