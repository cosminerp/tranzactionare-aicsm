"""Strategul pe tot: rețeaua învață direct banii rămași după costuri, pe fonduri din toate clasele. python3 retea.py <blocuri> <semințe>"""
import os, sys; BLO, SEM = sys.argv[1].split(','), [int(x) for x in sys.argv[2].split(',')]; os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
from tot import *
PASI = (60, 200, 400); H1, H2, DROP, WD, LR, CO = 32, 16, .25, 1e-3, 3e-3, 1.25
def date():
    f = np.load(L + 'fonduri.npz'); q = np.load(L + 'piata.npz'); q = {k: q[k] for k in q.files}; a, o, v, cl, adv = D(q['a']).ffill(limit=5).to_numpy(), q['o'], q['v'], q['cl'], np.nan_to_num(q['adv']); n, N = a.shape; rf = np.nan_to_num(q['rf']) / 100 / 252
    o = np.where(np.isfinite(o), o, a); r = np.full((n, N), 0.); r[:n - 2] = np.clip(np.nan_to_num(o[2:] / o[1:-1] - 1), -.5, .5); zi, pi = f['zi'], f['pi']; bun = adv[zi, pi] > 3e6; X, zi, pi = f['X'][bun], zi[bun], pi[bun]; nm = [str(x) for x in f['nume']]
    are = np.zeros((n, N), bool); are[zi, pi] = True; sc = np.zeros((n, N)); tot = np.vstack([np.zeros((1, N)), np.nan_to_num(a[1:] / a[:-1] - 1)])
    for c in range(5):
        j = np.flatnonzero(cl == c); k = are[:, j].sum(1, keepdims=True); w = np.where((k >= 2) & are[:, j], 1 / np.maximum(v[:, j], 5e-4) / np.maximum(k, 1), 0.); b = np.r_[0, (w[:-1] * tot[1:, j]).sum(1)]; s = pd.Series(np.where(k[:, 0] >= 2, b, np.nan)).rolling(252, min_periods=126).std().to_numpy(); sc[:, j] = w * np.nan_to_num(.10 / 252 ** .5 / np.maximum(s, 1e-9) * np.isfinite(s))[:, None]
    X = np.concatenate([X[:, :-1], np.eye(5, dtype=F)[X[:, -1].astype(int)]], 1); cst = np.where(adv > 5e7, 2, np.where(adv > 1e7, 4, 8)) * 1e-4; return dict(X=X, zi=zi, pi=pi, n=n, N=N, sc=sc[zi, pi].astype(F), ret=(r - rf[:, None])[zi, pi].astype(F), c=cst[zi, pi].astype(F), T=q['T'], SC=sc)
def invata(d, z1, sam, pasi=PASI):
    i = np.flatnonzero((d['zi'] <= z1) & (d['sc'] > 0)); zi, pi = d['zi'][i], d['pi'][i]; z0 = zi[0]; t = zi - z0; nz = int(t[-1]) + 1; pos = np.full((nz + 2, d['N']), -1); pos[t, pi] = np.arange(len(i)); maine = pos[t + 1, pi]; pos0 = np.vstack([np.full((1, d['N']), -1), pos]); ieri = pos0[t, pi]; X = d['X'][i]; mu, sd = np.nanmean(X, 0), np.nanstd(X, 0) + 1e-6; X = np.clip(np.nan_to_num((X - mu) / sd), -4, 4).astype(F)
    sc, ret, c = d['sc'][i], d['ret'][i], d['c'][i] * CO; S = lambda x: np.bincount(t, x, nz); g = np.random.default_rng(sam); W = [g.normal(0, (1.5 / a) ** .5, (a, b)).astype(F) if b else np.zeros(a, F) for a, b in ((X.shape[1], H1), (H1, 0), (H1, H2), (H2, 0), (H2, 1), (1, 0))]; W[4] *= .1; m, v = [np.zeros_like(w) for w in W], [np.zeros_like(w) for w in W]; out = {}; are = S(np.ones(len(i))) > 0; tin = (g.random(nz // 45 + 1) < .75)[np.arange(nz) // 45] & are; nk = tin.sum(); ai, am = ieri >= 0, maine >= 0
    for pas in range(1, max(pasi) + 1):
        X_ = X * (g.random(X.shape[1]) > .1).astype(F); h1 = np.tanh(X_ @ W[0] + W[1]); m1 = (g.random(h1.shape, F) > DROP).astype(F) / (1 - DROP); a1 = h1 * m1; h2 = np.tanh(a1 @ W[2] + W[3]); m2 = (g.random(h2.shape, F) > DROP).astype(F) / (1 - DROP); a2 = h2 * m2; s = np.tanh((a2 @ W[4] + W[5])[:, 0]); w = s * sc; dw = w - np.where(ai, w[ieri], 0); sg = dw / np.sqrt(dw * dw + 1e-10)
        net = S(w * ret) - S(np.abs(dw) * c) - np.r_[0, S(np.where(am, 0, np.abs(w)) * c)[:-1]]; y = net[tin]; me, de = y.mean(), y.std() + 1e-9; q = np.zeros(nz); q[tin] = (1 / de - me * (y - me) / de ** 3) / nk; q1 = np.r_[q[1:], 0]
        gw = q[t] * ret - q[t] * c * sg + np.where(am, q1[t] * c[maine] * sg[maine], -q1[t] * c * np.sign(w)); gs = -(gw * sc * (1 - s * s) * 15.9).astype(F)[:, None]; G = [None] * 6; G[4], G[5] = a2.T @ gs, gs.sum(0); d2 = (gs @ W[4].T) * m2 * (1 - h2 * h2); G[2], G[3] = a1.T @ d2, d2.sum(0); d1 = (d2 @ W[2].T) * m1 * (1 - h1 * h1); G[0], G[1] = X_.T @ d1, d1.sum(0)
        for j in range(6): m[j] = .9 * m[j] + .1 * G[j]; v[j] = .99 * v[j] + .01 * G[j] ** 2; W[j] = (W[j] - LR * (m[j] / (1 - .9 ** pas) / (np.sqrt(v[j] / (1 - .99 ** pas)) + 1e-8) + (WD * 10 * W[j] if j % 2 == 0 else 0))).astype(F)
        if pas in pasi: out[pas] = ([x.copy() for x in W], round(float(me / de * 252 ** .5), 2))
    return out, mu, sd
def raspunde(W, X): h = np.tanh(X @ W[0] + W[1]); h = np.tanh(h @ W[2] + W[3]); return np.tanh((h @ W[4] + W[5])[:, 0])
if __name__ == '__main__':
    d = date(); print('rânduri', len(d['zi']), flush=True)
    for b in BLO:
        z0, z1 = np.searchsorted(d['T'], np.datetime64(BL[b][0])), np.searchsorted(d['T'], np.datetime64(BL[b][1]), 'right'); te = np.flatnonzero((d['zi'] >= z0 - 1) & (d['zi'] < z1))
        for sam in SEM:
            t0 = time.time(); o, mu, sd = invata(d, z0 - 15, 1000 * int(b) + sam); X = np.clip(np.nan_to_num((d['X'][te] - mu) / sd), -4, 4).astype(F); np.savez_compressed(f'{L}N_{b}_{sam}.npz', zi=d['zi'][te], pi=d['pi'][te], **{f's{k}': raspunde(W, X) for k, (W, _) in o.items()}); print(b, sam, 'pe antrenare', {k: x[1] for k, x in o.items()}, round(time.time() - t0), 's', flush=True)
