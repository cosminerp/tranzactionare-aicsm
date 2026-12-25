"""C. Marimea de azi dupa taria portofoliului de azi, fata de un multiplicator fix (protocol.json, partea C).   greu python3 -W ignore azi.py"""
import json, sys, warnings; warnings.filterwarnings('ignore'); sys.path[:0] = ['<lucru>/comun', '<lucru>/s_convingere/lucru']
import numpy as np, pandas as pd, comun as C
from trepte import tranzactii
O = '<lucru>/s_convingere/lucru/'; AN = 365 ** .5; CS = 8e-4; H7 = 7 ** .5; DEV = pd.Timestamp('2024-12-31')


def coef(f, an, camp=True):
    """castigul net pe unitatea de risc (7 zile): (a, b) cu g = a + b x; numai tranzactii incheiate inainte de anul `an`, micsorat cu ani/(ani + 4)"""
    t = _T[f]; t = t[t.zi + np.timedelta64(8, 'D') < np.datetime64(f'{an}-01-01')]; n = (t.zi.max() - t.zi.min()) / np.timedelta64(365, 'D') if len(t) > 100 else 0
    if n < .5: return 0., 0.
    s = n / (n + 4)
    if not camp: return s * float(t.g.mean()), 0.
    x, g = t.x.to_numpy(), t.g.to_numpy(); b = float(np.cov(x, g)[0, 1] / x.var()); return s * float(g.mean() - b * x.mean()), s * b


def pe_zile(W, M, sursa, X, r, idx):
    """riscul de azi si castigul asteptat de azi (pe zi) al pozitiilor T = suma M_s W_s; X[s] = taria pe pozitie sau None"""
    n = len(idx); T = sum(W[s] * M[s][:, None] for s in W); r0 = np.nan_to_num(r); vol = pd.DataFrame(np.where(np.isfinite(r), r, np.nan)).rolling(60, min_periods=15).std().shift(1); vol = vol.fillna(vol.median(axis=1).ffill().bfill().mean()).to_numpy(); sg, mu = np.full(n, np.nan), np.full(n, np.nan); cf = {}
    for d in range(60, n):
        w = T[d]; k = np.flatnonzero(w)
        if not len(k): continue
        h = r0[d - 60:d][:, k] @ w[k]; sg[d] = np.sqrt(.8 * h.var() + .2 * ((w[k] * vol[d, k]) ** 2).sum()); e = 0.; an = idx[d].year
        for s in W:
            f, tarie = sursa[s]
            if (s, an) not in cf: cf[s, an] = coef(f, an, tarie)
            a, b = cf[s, an]; q = np.abs(W[s][d]) * abs(M[s][d]) * vol[d] / H7; e += (a * q).sum() + (b * (q * X[s][d]).sum() if tarie else 0.)          # g pe 7 zile -> pe zi: risc pe zi x radical din 7 / 7
        mu[d] = e
    return T, sg, mu


def variante(net, T, sg, mu, idx, eticheta):
    g = np.abs(T).sum(1); ok = np.isfinite(sg) & np.isfinite(mu) & (sg > 0); i = np.flatnonzero(ok); net, g, sg, mu, ix = net[i], g[i], sg[i], np.maximum(mu[i], 0), idx[i]; K = mu / sg
    med = lambda x: pd.Series(x).expanding(60).median().shift(1).bfill().to_numpy()                 # nivelul obisnuit, numai din trecut
    M_ = {'V0': np.ones(len(i)), 'V1': med(sg) / sg, 'V2': np.clip((mu / sg ** 2) / np.maximum(med(mu / sg ** 2), 1e-9), 0, 3), 'V3': med(sg) / sg * np.clip(K / np.maximum(med(K), 1e-9), .5, 1.5)}; o = {}; print('\n' + eticheta, '| corelatia taria de azi - castigul de azi/risc', round(float(np.corrcoef(K, net / sg)[0, 1]), 3), '| taria de azi, 10-50-90%:', (np.quantile(K, (.1, .5, .9)) * AN).round(2))
    for et, u in (('pana la 2024', ix <= DEV), ('2025-2026', ix > DEV)):
        if u.sum() < 200: continue
        b = {}
        for v, m in M_.items(): m = np.clip(m, 0, 4); x = (m * net - np.abs(np.diff(m, prepend=m[0])) * g * CS)[u]; x = x / x.std() * .10 / AN; b[v] = x
        q = {v: dict(sharpe=round(float(x.mean() / x.std() * AN), 2), net_an_la_10_risc=round(36500 * float(x.mean()), 1), scadere=round(100 * float((np.maximum.accumulate(np.maximum(np.cumsum(x), 0)) - np.cumsum(x)).max()), 1), t_fata_de_V0=round(C.nw_t(x - b['V0']), 2) if v != 'V0' else None, kurtoza=round(float((((x - x.mean()) / x.std()) ** 4).mean()), 1)) for v, x in b.items()}
        o[et] = q; print('  ', et, ' | '.join(f"{v}: S {a['sharpe']} (t {a['t_fata_de_V0']}), scadere {a['scadere']}, cozi {a['kurtoza']}" for v, a in q.items()))
        kk = K[u]; y = (net / sg)[u]; pr = np.quantile(kk, (.2, .4, .6, .8)); gr = np.searchsorted(pr, kk); print('      castig pe zi / risc, pe cincimi ale tariei de azi:', [round(float(y[gr == j].mean() * AN), 2) for j in range(5)]); o[et + ' cincimi'] = [round(float(y[gr == j].mean() * AN), 2) for j in range(5)]
    return o


if __name__ == '__main__':
    _T = {f: tranzactii(f) for f in ('TB', 'TS_bin', 'M2_bin', 'A_bin')}; R = {}
    z = np.load(O + 'portofoliu.npz'); idx = pd.DatetimeIndex(z['zile']); sim = z['sim']; S = ['trend_btc_eth', 'trend_saptamanal', 'model2']; W = {s: z['W_' + s].astype(float) for s in S}; M = {s: z['M'][:, j] for j, s in enumerate(S)}
    m = np.load(O + 'p/M2_kr.npz'); X = np.zeros(W['model2'].shape); u = pd.DatetimeIndex(m['zile']).get_indexer(idx); ps = {x: j for j, x in enumerate(m['sim'])}
    for j, x in enumerate(sim):
        if x in ps: X[:, j] = np.nan_to_num(m['x'][u, ps[x]])
    q = np.load(O + 'p/TS_kr.npz'); u = pd.DatetimeIndex(q['zile']).get_indexer(idx); ps = {x: j for j, x in enumerate(q['sim'])}; r = np.full(X.shape, np.nan)
    for j, x in enumerate(sim):
        if x in ps: r[:, j] = q['r'][u, ps[x]]
    T, sg, mu = pe_zile(W, M, {'trend_btc_eth': ('TB', False), 'trend_saptamanal': ('TS_bin', False), 'model2': ('M2_bin', True)}, {'model2': X}, r, idx); R['Kraken, contul de trei surse'] = variante(z['net'].astype(float), T, sg, mu, idx, 'Kraken, contul de trei surse')
    np.savez_compressed(O + 'azi_kraken.npz', zile=z['zile'], sg=sg, mu=mu)
    # istoria lunga: trendurile si modelul A pe Binance, 2018-2024 (si vazuti)
    L = '<lucru>/s_manager/lucru/'; FX = '<lucru>/comun/fluxuri/'; Z = {s: np.load(L + f'poz_{f}.npz', allow_pickle=True) for s, f in (('TB', 'trend_btc_eth'), ('TS', 'trend_saptamanal'), ('A', 'model_A'))}; nume = sorted(set().union(*[set(map(str, z['nume'])) | set() for z in ()])) if False else None
    chei = {}; cols = {s: [f'{s2}|{str(k).split("#")[1] if "#" in str(k) else "1"}' for s2, k in zip(z['sim'], z['nume'])] for s, z in Z.items()}; tot = sorted(set().union(*cols.values())); ix = pd.DatetimeIndex(Z['A']['idx']); n = len(ix); W, r = {}, np.full((n, len(tot)), np.nan); p = {c: j for j, c in enumerate(tot)}
    for s, z in Z.items():
        W[s] = np.zeros((n, len(tot)))
        for j, c_ in enumerate(cols[s]): W[s][:, p[c_]] = z['V'][:, j]; r[:, p[c_]] = np.where(np.isfinite(r[:, p[c_]]), r[:, p[c_]], z['r'][:, j])
    F = pd.DataFrame({s: pd.read_csv(FX + f + '.csv', index_col=0, parse_dates=True).net for s, f in (('TB', 'trend_btc_eth'), ('TS', 'trend_saptamanal'), ('A', 'model_A'))}).reindex(ix); v = F.rolling(60, min_periods=30).std().shift(1); lu = v.resample('W-WED').last().reindex(ix, method='ffill'); M = {'TB': .5, 'TS': .5, 'A': .7}; M = {s: np.nan_to_num((a * .10 / AN / lu[s].clip(lower=.05 / AN)).to_numpy()) for s, a in M.items()}
    a = np.load(O + 'p/A_bin.npz'); X = np.zeros((n, len(tot))); u = pd.DatetimeIndex(a['zile']).get_indexer(ix)
    pa = {}
    for j, x in enumerate(a['sim']): pa.setdefault(x, []).append(j)
    for c_, j in p.items():
        s2, k = c_.split('|'); q = pa.get(s2, [])
        if q: X[:, j] = np.nan_to_num(np.nanmax(np.where(a['u'][:, q], a['x'][:, q], np.nan), 1))[u]
    for d in range(1, n): X[d] = np.where((X[d] == 0) & (W['A'][d] != 0), X[d - 1], X[d])          # transele vechi pastreaza ultima tarie stiuta
    net = sum(np.nan_to_num(F[s].to_numpy()) * M[s] for s in W); k = np.flatnonzero(ix >= '2019-01-01'); T, sg, mu = pe_zile(W, M, {'TB': ('TB', False), 'TS': ('TS_bin', False), 'A': ('A_bin', True)}, {'A': X}, r, ix); R['Binance, trenduri + modelul A'] = variante(net[k], T[k], sg[k], mu[k], ix[k], 'Binance, trenduri + modelul A, din 2019')
    json.dump(R, open(O + 'azi.json', 'w'), indent=1, ensure_ascii=False, default=float)
