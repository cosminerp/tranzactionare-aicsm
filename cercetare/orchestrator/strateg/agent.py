"""Agentul de portofoliu: rețeaua învață direct netul portofoliului, după costuri. numpy, un fir pe proces.   python3 agent.py <N|D> <anul de test> <sămânța>"""
import json, os, sys, time
os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
import numpy as np, pandas as pd
L = '/home/claude/orch/s_agent/lucru/'; PASI = tuple(int(x) for x in os.environ.get('PASI', '60,120,200,300,400').split(',')); H1, H2, DROP, WD, LR, COST_ORI, TOP = 32, 16, .25, 1e-3, 3e-3, 1.25, 150
sys.path.insert(0, '/home/claude/orch/comun')
F = np.float32
def date():
    z, a = np.load(L + 'tablou_v5.npz'), np.load(L + 'aux_v5.npz', allow_pickle=False); T = pd.DatetimeIndex(a['T']); n, N = a['R'].shape; rows = z['rows']; zi, ac = rows // N, rows % N
    R = a['R'].astype(float); v = a['v60'].astype(float); lr = np.log1p(np.clip(np.nan_to_num(R), -.95, 5)); cs = np.cumsum(lr, 0); mt = []
    for k in (1, 3, 7, 14, 30, 90): x = cs.copy(); x[k:] -= cs[:-k]; mt.append(np.clip(x[zi, ac] / (v[zi, ac] * k ** .5), -3, 3) / 2)
    X = np.concatenate([np.nan_to_num(z['X']) * 2, np.isfinite(z['X'][:, [list(z['nume']).index('im7')]]).astype(F) - .5, np.stack(mt, 1).astype(F), z['CZ'][zi]], 1).astype(F); X[~np.isfinite(X)] = 0
    vm = np.where(a['E'], np.nan_to_num(a['volm']), -1.); rg = (-vm).argsort(1).argsort(1)[zi, ac]                         # locul după volum între eligibile
    tr = np.r_[R[1:], np.full((1, N), np.nan)][zi, ac]; fb = np.r_[a['fb'].astype(float)[1:], np.full((1, N), np.nan)][zi, ac] if 'fb' in a.files else np.zeros(len(rows))      # câștigul și finanțarea zilei următoare
    cost = np.select([rg < 3, rg < 10, rg < 40, rg < 60, rg < 100, rg < 150], [6.3e-4, 8.1e-4, 9.2e-4, 9.9e-4, 11.7e-4, 18.9e-4], 25e-4)
    return dict(X=X, zi=zi, ac=ac, N=N, n=n, T=T, inv=(1 / np.clip(v[zi, ac], .01, .25)).astype(F), beta=np.nan_to_num(a['b1'][zi, ac], nan=1.).astype(F), rg=rg, ret=np.clip(np.nan_to_num(tr), -.9, 3).astype(F), fin=np.nan_to_num(fb).astype(F), cost=cost.astype(F), rows=rows, a=a)
class Felie:
    """Rândurile alese (zi crescătoare), cu vecinul de ieri și de mâine al aceleiași piețe."""
    def __init__(s, D, sel, neutru, ret=None, fin=None, cost=None):
        s.i = i = np.flatnonzero(sel); pos = np.full(D['n'] * D['N'] + D['N'], -1); pos[D['rows'][i]] = np.arange(len(i)); r = D['rows'][i]; s.ieri = np.where(r >= D['N'], pos[r - D['N']], -1); s.maine = pos[r + D['N']]
        s.z0 = D['zi'][i[0]]; s.d = D['zi'][i] - s.z0; s.nz = int(s.d[-1]) + 1; k = np.bincount(s.d, minlength=s.nz); s.sc = (D['inv'][i] / np.maximum(k, 20)[s.d]).astype(F); s.neutru = neutru; s.are = k > 0
        s.ret, s.fin, s.c = (D[q][i] if x is None else x[i].astype(F) for q, x in (('ret', ret), ('fin', fin), ('cost', cost)))
        if neutru:
            s.b = D['beta'][i]; s.q = D['inv'][i] ** 2; S = lambda x: np.bincount(s.d, x, s.nz); a, b, c = S(s.q), S(s.q * s.b), S(s.q * s.b ** 2) + 1e-9; det = np.maximum(a * c - b * b, 1e-9); s.M = (c / det, -b / det, a / det)
    def S(s, x): return np.bincount(s.d, x, s.nz)
    def proiect(s, u):
        if not s.neutru: return u
        x, y = s.S(u), s.S(u * s.b); a, b = s.M[0] * x + s.M[1] * y, s.M[1] * x + s.M[2] * y; return (u - s.q * (a[s.d] + b[s.d] * s.b)).astype(F)
    def proiect_t(s, g):
        if not s.neutru: return g
        x, y = s.S(g * s.q), s.S(g * s.q * s.b); a, b = s.M[0] * x + s.M[1] * y, s.M[1] * x + s.M[2] * y; return (g - (a[s.d] + b[s.d] * s.b)).astype(F)
    def bani(s, w, ori=1., parti=False):
        """netul pe zile; schimbările, costul la ieșirea unei piețe din listă cu tot"""
        dw = w - np.where(s.ieri >= 0, w[s.ieri], 0); ies = np.where(s.maine < 0, np.abs(w), 0) * s.c; c = s.S(np.abs(dw) * s.c) + np.r_[0, s.S(ies)[:-1]]; p, f = s.S(w * s.ret), -s.S(w * s.fin)
        return (p + f - ori * c, p, f, c, s.S(np.abs(w)), s.S(w), s.S(np.abs(dw))) if parti else p + f - ori * c
def initializeaza(p, g): return [g.normal(0, (1.5 / a) ** .5, (a, b)).astype(F) if b else np.zeros(a, F) for a, b in ((p, H1), (H1, 0), (H1, H2), (H2, 0), (H2, 1), (1, 0))]
def raspunde(W, X):
    h = np.tanh(X @ W[0] + W[1]); h = np.tanh(h @ W[2] + W[3]); return np.tanh((h @ W[4] + W[5])[:, 0])
def invata(D, sel, neutru, samanta, pasi=PASI):
    """Întoarce rețelele de la pașii ceruți."""
    f = Felie(D, sel, neutru); g = np.random.default_rng(samanta); X = D['X'][f.i]; W = initializeaza(X.shape[1], g); W[4] *= .1; m, v = [np.zeros_like(w) for w in W], [np.zeros_like(w) for w in W]; out = {}
    bl = g.random(f.nz // 45 + 1) < .75; tin = bl[np.arange(f.nz) // 45] & f.are; tin[:90] &= True; nk = tin.sum(); eps = 1e-5
    for pas in range(1, max(pasi) + 1):
        cz = (g.random(X.shape[1]) > .1).astype(F); X_ = X * cz; h1 = np.tanh(X_ @ W[0] + W[1]); m1 = (g.random(h1.shape, F) > DROP).astype(F) / (1 - DROP); h1d = h1 * m1; h2 = np.tanh(h1d @ W[2] + W[3]); m2 = (g.random(h2.shape, F) > DROP).astype(F) / (1 - DROP); h2d = h2 * m2
        s = np.tanh((h2d @ W[4] + W[5])[:, 0]); w = f.proiect(s * f.sc); are_i, are_m = f.ieri >= 0, f.maine >= 0; dw = w - np.where(are_i, w[f.ieri], 0); sg = dw / np.sqrt(dw * dw + eps ** 2); c = COST_ORI * f.c
        ies = np.where(are_m, 0, np.abs(w)) * c; net = f.S(w * (f.ret - f.fin)) - f.S(dw * sg * c) - np.r_[0, f.S(ies)[:-1]]; y = net[tin]; mu, sd = y.mean(), y.std() + 1e-9
        q = np.zeros(f.nz); q[tin] = (1 / sd - mu * (y - mu) / sd ** 3) / nk; q1 = np.r_[q[1:], 0]                     # dSharpe / dnet pe zi
        gw = q[f.d] * (f.ret - f.fin) - q[f.d] * c * sg + np.where(are_m, q1[f.d] * c[f.maine] * sg[f.maine], -q1[f.d] * c * np.sign(w)); gs = f.proiect_t(gw.astype(F)) * f.sc * (1 - s * s)
        gs = -(gs * 19.1).astype(F)[:, None]; G = [None] * 6; G[4], G[5] = h2d.T @ gs, gs.sum(0); d2 = (gs @ W[4].T) * m2 * (1 - h2 * h2); G[2], G[3] = h1d.T @ d2, d2.sum(0); d1 = (d2 @ W[2].T) * m1 * (1 - h1 * h1); G[0], G[1] = X_.T @ d1, d1.sum(0)
        for j in range(6):
            m[j] = .9 * m[j] + .1 * G[j]; v[j] = .99 * v[j] + .01 * G[j] ** 2; W[j] = (W[j] - LR * (m[j] / (1 - .9 ** pas) / (np.sqrt(v[j] / (1 - .99 ** pas)) + 1e-8) + (WD * 10 * W[j] if j % 2 == 0 else 0))).astype(F)
        if pas in pasi: out[pas] = [x.copy() for x in W]; print(pas, 'Sharpe pe antrenare', round(float(mu / sd * 365 ** .5), 2), flush=True)
    return out
def alege_antrenare(D, an, top=TOP): return (D['T'][D['zi']] >= pd.Timestamp('2018-03-01')) & (D['T'][D['zi']] <= min(pd.Timestamp(f'{an - 1}-12-29'), pd.Timestamp('2026-12-21'))) & (D['rg'] < top)
if __name__ == '__main__':
    fel, an, sam = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); t0 = time.time(); D = date(); o = invata(D, alege_antrenare(D, an), fel == 'N', 1000 * an + sam); te = np.flatnonzero(D['T'][D['zi']].year == an)
    np.savez(L + f'r_{fel}_{an}_{sam}.npz', rand=D['rows'][te], **{f's{k}': raspunde(W, D['X'][te]) for k, W in o.items()}, **{f'W{k}_{j}': w for k, W in o.items() for j, w in enumerate(W)}); print(fel, an, sam, 'gata', round(time.time() - t0), 's', flush=True)
