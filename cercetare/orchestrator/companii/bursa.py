"""Arborii la costurile unei burse americane (nu Kraken), numai 2013–2022. python3 cod/bursa.py"""
import sys; sys.path.insert(0, './companii/cod')
from masoara import *
R2 = './companii/lucru/r2/'
def strange(D, m, ani=(2012, 2014, 2016, 2018, 2020)): Z = [np.load(f'{R2}{m}_{an}.npz') for an in ani]; return scor(D, np.concatenate([q['rows'] for q in Z]), np.concatenate([q['s'] for q in Z]))
def alege(S, E, K, tampon, sens=1):
    """K companii cu scorul cel mai mare, ținute până ies din primele tampon·K; câte 1/K fiecare"""
    n, N = S.shape; W = np.zeros((n, N)); tin = np.zeros(N, bool); X = np.where(E, S * sens, -9.)
    for i in range(n):
        o = (-X[i]).argsort(kind='stable'); rg = np.empty(N, int); rg[o] = np.arange(N); tin &= (rg < tampon * K) & E[i]; lip = K - tin.sum()
        if lip > 0: c = o[~tin[o] & E[i][o]][:lip]; tin[c] = True
        W[i, tin] = 1 / K
    return W
def banii(W, fw, c, imprumut=.005 / 252): dP = np.abs(np.diff(W, axis=0, prepend=np.zeros((1, W.shape[1])))); br = (W * fw).sum(1); co = c * dP.sum(1); return br - co - imprumut * np.maximum(-W, 0).sum(1), br, dP.sum(1)
def spune(D, z, x, br, sc): a = D['T'][z].year.to_numpy(); eq = np.cumsum(x); return f"net {sh(x):5.2f} (t {sh(x) * (len(x) / 252) ** .5:4.1f}) fără costuri {sh(br):5.2f} | {252 * 100 * x.mean():5.1f}% pe an, mișcare {100 * x.std() * 252 ** .5:4.1f}%, cădere {100 * (np.maximum.accumulate(eq) - eq).max():4.1f}% | schimbă {100 * sc.mean():4.1f}% pe zi | " + str({int(y) % 100: round(sh(x[a == y]), 1) for y in np.unique(a)})
if __name__ == '__main__':
    D = date(); z = zile(D, '2013-01-01', '2022-12-28'); E = (D['E'] & (D['rg'] < 300))[z]; fw = np.where(E, D['fw'][z], 0); fwt = D['fw'][z]; M = {m: strange(D, m) for m in ('L5', 'L21', 'G5', 'G21')}; M['G5+G21'] = (M['G5'] + M['G21']) / 2; M['tot'] = (M['G5'] + M['G21'] + M['L21']) / 3
    med = np.where(E, 1, 0) / np.maximum(E.sum(1), 1)[:, None]; piata = (med * fwt).sum(1); spy = fwt[:, D['ix']['SPY']]; print('toate 300 la fel', round(252 * 100 * piata.mean(), 1), '% pe an | SPY', round(252 * 100 * spy.mean(), 1), flush=True)
    for m, S in M.items():
        S = S[z]
        for K, t in ((20, 1), (20, 3), (50, 2)):
            a, b = alege(S, E, K, t), alege(S, E, K, t, -1); x = banii(a - b, fwt, 3e-4); l = banii(a, fwt, 3e-4); print(f"{m:6} K={K} tampon {t} LONG+SHORT {spune(D, z, *x)}", flush=True); d = l[0] - piata; print(f"{'':6} numai LONG {252 * 100 * l[0].mean():5.1f}% pe an; peste media celor 300: {252 * 100 * d.mean():5.1f}% pe an (t {d.mean() / d.std() * len(d) ** .5:4.1f})", flush=True)
