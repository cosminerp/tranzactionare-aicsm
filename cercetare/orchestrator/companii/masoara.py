"""Măsura agentului pe companii: netul pe zile al scorurilor, pe lista largă (primele 300 după volum), pe lista Kraken cu acoperire în SPY și QQQ, și pe liste trase la sorți."""
import json, sys
import numpy as np, pandas as pd
L = './companii/lucru/'; LONG_P, SHORT_P = .15 / 252, .13 / 252; AS = (1., .5, .3, .2, .1, .05)
KR = ["NVDA", "TSLA", "GOOGL", "AAPL", "MSTR", "MU", "COIN", "META", "INTC", "HOOD", "AMZN", "MRVL", "AMD", "PLTR", "SNDK", "CRCL", "NBIS"]
def date(f='tablou.npz', X=False):
    z = np.load(L + f, allow_pickle=False); D = {k: z[k] for k in z.files if k != 'X' or X}; D['P'] = [str(x) for x in D['P']]; D['T'] = pd.DatetimeIndex(D['T']); D['ix'] = {p: j for j, p in enumerate(D['P'])}; D['n'], D['N'] = D['E'].shape
    dv = np.where(D['E'], np.nan_to_num(D['dv60']), -1); D['rg'] = (-dv).argsort(1).argsort(1); D['inv'] = 1 / np.clip(np.nan_to_num(D['v60'], nan=.02), .006, .12); D['fw'] = np.clip(np.nan_to_num(D['fw']), -.9, 2.3)
    c = json.load(open('./date/cost_kraken.json'))['piete']; D['cost'] = {p: next((c[k]['spread_pb'] for k in (f'PF_{p}XUSD', f'PF_{p}USD') if k in c), 12.) / 2e4 + 6e-4 for p in KR + ['SPY', 'QQQ']}; return D
def scor(D, rows, s): S = np.zeros(D['n'] * D['N'], np.float32); S[rows] = s; return S.reshape(D['n'], D['N'])
def neutru(W, E, q, b):
    q = q * E; aa, bb, cc = q.sum(1), (q * b).sum(1), (q * b * b).sum(1) + 1e-9; det = np.maximum(aa * cc - bb * bb, 1e-9); x, y = W.sum(1), (W * b).sum(1); return W - q * (((cc * x - bb * y) / det)[:, None] + ((aa * y - bb * x) / det)[:, None] * b)
def lent(W, a):
    if a >= 1: return W
    P = np.zeros_like(W); p = np.zeros(W.shape[1])
    for i in range(len(W)): p = (1 - a) * p + a * W[i]; P[i] = p
    return P
def bani(P, fw, c):
    dP = np.abs(np.diff(P, axis=0, prepend=np.zeros((1, P.shape[1])))); br = (P * fw).sum(1); co = (dP * c).sum(1); fi = LONG_P * np.maximum(P, 0).sum(1) - SHORT_P * np.maximum(-P, 0).sum(1); return br - co - fi, br, co, fi, np.abs(P).sum(1), dP.sum(1)
def larg(D, S, z, a, top=300, fel='N', cost=8e-4):
    E = (D['E'] & (D['rg'] < top))[z]; k = np.maximum(E.sum(1), 20)[:, None]; W = np.where(E, S[z], 0) * D['inv'][z] / k; W = neutru(W, E, D['inv'][z] ** 2, D['b1'][z]) if fel == 'N' else W; return bani(lent(W, a), D['fw'][z], cost)
def lista(D, S, z, a, P=KR, fel='N', cost=None):
    j = [D['ix'][p] for p in P if p in D['ix']]; E = D['E'][np.ix_(z, j)]; k = np.maximum(E.sum(1), 5)[:, None]; W = np.where(E, S[np.ix_(z, j)], 0) * D['inv'][np.ix_(z, j)] / k; c = np.array([(cost or D['cost'].get(D['P'][q], 1.2e-3)) for q in j]); h = [D['ix']['SPY'], D['ix']['QQQ']]
    if fel == 'N': W = W - np.where(E, 1, 0) * 0; A = -(W * D['b1'][np.ix_(z, j)]).sum(1); B = -(W * D['bq'][np.ix_(z, j)]).sum(1); H = np.stack([A - B, B], 1)                  # beta la SPY și la diferența QQQ − SPY
    else: H = np.zeros((len(z), 2))
    return bani(lent(np.concatenate([W, H], 1), a), D['fw'][np.ix_(z, j + h)], np.r_[c, D['cost']['SPY'], D['cost']['QQQ']])
def sh(x): x = np.asarray(x); return float(x.mean() / (x.std() + 1e-12) * 252 ** .5)
def ani(D, z, x): a = D['T'][z].year.to_numpy(); return {int(y): round(sh(x[a == y]), 2) for y in np.unique(a)}
def scurt(D, z, r, detalii=True):
    n, b, c, f, g, t = r; o = f"net {sh(n):5.2f} (t {sh(n) * (len(n) / 252) ** .5:4.1f}) | fără costuri {sh(b):5.2f} | cost/câștig {c.sum() / max(1e-12, abs(b.sum())):4.2f} | schimbă {100 * t.mean() / g.mean():4.1f}% pe zi"; return o + (f" | {ani(D, z, n)}" if detalii else '')
def zile(D, a, b): return np.flatnonzero((D['T'] >= pd.Timestamp(a)) & (D['T'] <= pd.Timestamp(b)) & (np.arange(D['n']) < D['n'] - 2))
