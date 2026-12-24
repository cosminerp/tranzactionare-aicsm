"""C. Realism. Ore: preturile Kraken la 01:00 si 02:00 (contractele vii); cele scoase raman la 00:00 pana sosesc orele lor."""
from rapid_m2 import *
import gzip
t0 = time.time(); W = Lume(); K = Rapid(W); inc = np.load(LM + 'inc_baza.npy'); K.inc = inc; R = {}
def sc(k, f): R[k] = fisa(f); print(linie(k, R[k]))
b, H = K.fa(H=True); sc('BAZA', b)
from motorul_meu import Date
X = Date(); z = np.load(L + 'ore.npz'); cx = {k: i for i, k in enumerate(X.k)}; t_ = X.zile.get_indexer(W.T); P1, P2 = np.full((W.n, W.N), np.nan), np.full((W.n, W.N), np.nan)
for i, k in enumerate(W.kr):
    if k in cx: ok = t_ >= 0; P1[ok, i] = z['o'][1][t_[ok], cx[k]]; P2[ok, i] = z['o'][2][t_[ok], cx[k]]
are = np.isfinite(W.ko); m12 = np.nanmean(np.stack([P1, P2]), 0); cov = np.isfinite(m12) & are; print('acoperire ore: %.0f%% din expunerea 2025-26, %.0f%% din DEV' % tuple(100 * np.abs(H[s][cov[s]]).sum() / np.abs(H[s]).sum() for s in (slice(W.T.get_loc(pd.Timestamp('2025-01-01')), None), slice(0, W.T.get_loc(pd.Timestamp('2025-01-01'))))))
ore = {h: np.where(cov, p, W.ko) for h, p in (('01:00', P1), ('02:00', P2), ('media 01:00-02:00', m12))}
for h, p in ore.items(): k = Rapid(W, pret=p); k.inc = inc; sc('C executie la ' + h, k.fa())
sc('C o zi intarziere', K.fa(lag=1)); [sc(f'C cost x{s}', K.fa(stres=s)) for s in (1.5, 2.0)]
# spreadul unui ordin de 1.000 USD
n = lambda x: float(x) if x not in (None, '') else np.nan; A, B = {}, {}
for l in gzip.open(D + 'analitice/slippage_86400.jsonl.gz', 'rt'):
    q = json.loads(l); a, c = {}, {}
    for T, V in zip(q['T'], q['V']):
        for t, x, y in zip(T, V['ask'].get('slippage_1k', []), V['bid'].get('slippage_1k', [])): a[t], c[t] = n(x), n(y)
    A[q['s']], B[q['s']] = a, c
a, c = pd.DataFrame(A), pd.DataFrame(B); a.index = pd.to_datetime(a.index, unit='s'); c.index = pd.to_datetime(c.index, unit='s'); s1 = (a - c) / ((a + c) / 2) * 1e4; s1 = s1.where((s1 >= 0) & (s1 < 2000)).rolling(30, min_periods=5).median().shift(1); sp1 = np.fmax(W.sp, W.g(s1)); np.save(LM + 'sp1k.npy', sp1)
k1 = Rapid(W, sp=sp1); k1.inc = inc; sc('C spreadul unui ordin de 1.000 USD', k1.fa()); sc('C la fel, cost x1,5', k1.fa(stres=1.5))
# preturi Binance pe aceleasi pozitii
rb = np.where(np.isfinite(W.R), W.R, K.r * 0); f = b.copy(); ii = W.T.get_indexer(f.index); rk = np.where(np.isfinite(W.ko), np.vstack([W.ko[1:], np.full((1, W.N), np.nan)]) / W.ko - 1, np.nan); rr = np.where(np.isfinite(W.R), W.R, np.nan_to_num(rk)); f['brut'] = (H[ii] * rr[ii]).sum(1); f['net'] = f.brut - f.cost + f.finantare; sc('C aceleasi pozitii la preturile Binance', f)
# finantarea cea mai proasta pe fiecare pozitie: cea Kraken sau cea Binance
fb = np.where(np.isfinite(W.fb), W.fb, W.fk); fr = np.where(H > 0, np.maximum(W.fk, fb), np.minimum(W.fk, fb)); f = b.copy(); f['finantare'] = -(H[ii] * fr[ii]).sum(1); f['net'] = f.brut - f.cost + f.finantare; sc('C finantarea cea mai proasta', f); f = b.copy(); f['net'] = f.brut - f.cost; sc('   (descriere) fara finantare', f)
for v in (50e3, 200e3, 1e6): sc(f'C volum minim {v:.0f}', Rapid(W, volmin=v).factor().fa())
json.dump(R, open(LM + 'rez_c.json', 'w'), default=float, indent=1); np.savez(LM + 'ore_m2.npz', m12=ore['media 01:00-02:00'], p1=ore['01:00'], p2=ore['02:00']); print('timp', round(time.time() - t0, 1))
