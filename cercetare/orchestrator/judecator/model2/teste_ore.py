"""Executia la 01:00, 02:00 si la media lor, cu orarul complet (si contractele scoase), pentru MODEL2 si pentru F7."""
from rapid_m2 import *
from motorul_meu import Date
t0 = time.time(); W = Lume(); inc = np.load(LM + 'inc_baza.npy'); K = Rapid(W); K.inc = inc; b, H = K.fa(H=True); R = {'BAZA': fisa(b)}; X = Date(); z = np.load(L + 'ore.npz'); cx = {k: i for i, k in enumerate(X.k)}; t_ = X.zile.get_indexer(W.T); P1, P2 = np.full((W.n, W.N), np.nan), np.full((W.n, W.N), np.nan)
for i, k in enumerate(W.kr):
    if k in cx: ok = t_ >= 0; P1[ok, i] = z['o'][1][t_[ok], cx[k]]; P2[ok, i] = z['o'][2][t_[ok], cx[k]]
m = np.nanmean(np.stack([P1, P2]), 0); are = np.isfinite(W.ko); cov = np.isfinite(m) & are; i25 = W.T.get_loc(pd.Timestamp('2025-01-01')); print('acoperire ore: %.1f%% din expunerea 2025-26, %.1f%% din DEV' % tuple(100 * np.abs(H[s][cov[s]]).sum() / np.abs(H[s]).sum() for s in (slice(i25, None), slice(0, i25))))
for n, p in (('01:00', P1), ('02:00', P2), ('media 01:00-02:00', m)): k = Rapid(W, pret=np.where(cov, p, W.ko)); k.inc = inc; f = k.fa(); R['executie ' + n] = fisa(f); print(linie('executie ' + n, fisa(f)))
k = Rapid(W, pret=np.where(cov, m, W.ko)); k.inc = inc; f = k.fa(lag=1); R['media 01-02, o zi intarziere'] = fisa(f); print(linie('media 01-02, o zi intarziere', fisa(f))); json.dump(R, open(LM + 'rez_ore.json', 'w'), default=float, indent=1); np.savez(LM + 'ore_m2.npz', m12=np.where(cov, m, W.ko)); print('timp', round(time.time() - t0, 1))
