"""Panourile comune ale studiului: pe fiecare sursa si loc, zi x piata: sens, tarie, randament zilnic deschidere-deschidere, cost pe latura, finantare platita de LONG, volatilitate pe 60 de zile, universul.
Randul d = decizie la deschiderea zilei d (numai informatie de pana la d-1). Nu afiseaza niciun rezultat.   greu python3 -W ignore pregateste.py trend|a|m2|f7"""
import sys, warnings; warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
O = '<lucru>/s_convingere/lucru/p/'


def scrie(nume, zile, sim, u, s, x, r, c, f, neutru, x2=None, v=None):
    r = np.asarray(r, float); v = pd.DataFrame(np.where(np.isfinite(r), r, np.nan)).rolling(60, min_periods=20).std().shift(1).to_numpy() if v is None else v
    z = dict(u=np.asarray(u, bool), s=np.asarray(s, np.float32), x=np.asarray(x, np.float32), r=r.astype(np.float32), c=np.asarray(c, np.float32), f=np.asarray(f, np.float32), v=np.asarray(v, np.float32))
    if x2 is not None: z['x2'] = np.asarray(x2, np.float32)
    np.savez_compressed(O + nume + '.npz', zile=np.asarray(zile).astype('datetime64[D]'), sim=np.asarray(sim).astype(str), neutru=neutru, **z); print(nume, z['u'].shape, 'zile cu univers', int(z['u'].any(1).sum()), 'piete medii', round(float(z['u'].sum(1)[z['u'].any(1)].mean()), 1), flush=True)


def trend():
    sys.path.insert(0, '<lucru>/s_manager/livrare'); import fluxuri_baza as F
    B = F.Spot(); D, T = B.saptamani(); ZI = 86400
    def tarii(b, t):                                               # randamentul pe 8 saptamani / (volatilitatea saptamanala x radical din 8)
        W = 7 * ZI; rs = [b[t - k * W][0] / b[t - (k + 1) * W][0] - 1 for k in range(12) if t - k * W in b and t - (k + 1) * W in b]
        return abs(b[t][0] / b[t - 8 * W][0] - 1) / (np.std(rs) * 8 ** .5) if t - 8 * W in b and len(rs) >= 10 and np.std(rs) > 0 else np.nan
    # --- Binance, istorie lunga
    n, m = B.n, B.m; U, S, X, X2 = np.zeros((n, m), bool), np.zeros((n, m)), np.zeros((n, m)), np.full((n, m), np.nan); ix = {q: i for i, q in enumerate(B.nume)}; volr = np.full((n, m), np.nan)
    Ub, Sb, Xb, X2b = np.zeros((n, 2), bool), np.zeros((n, 2)), np.zeros((n, 2)), np.full((n, 2), np.nan)
    for t in T:
        a = t // ZI + 7 - B.z0
        if not 0 <= a < n: continue
        for k, (q, w) in enumerate(F.tinte(D, t).items()):
            j = ix[q]; volr[a:a + 7, j] = 1e9 - k
            if w['trend'] and B.bara[a, j]: U[a, j], S[a, j], X[a, j], X2[a, j] = True, np.sign(w['trend']), abs(w['trend']), tarii(D[q], t)
        for j, q in enumerate(('BTC', 'ETH')):
            b = D[q]; W = 7 * ZI
            if all(t - k * W in b for k in range(17)):
                y = np.mean([np.sign(b[t][0] / b[t - k * W][0] - 1) for k in (2, 4, 8, 16)])
                if y: Ub[a, j], Sb[a, j], Xb[a, j], X2b[a, j] = True, np.sign(y), abs(y), tarii(b, t)
    CT = F.cost_matrice(B.sim, np.where(np.isfinite(volr), volr, 0)); FM = F.fin_matrice(B.sim, np.nan_to_num(B.v), B.idx); r = np.where(np.isfinite(B.P[:-1]) & np.isfinite(B.P[1:]), B.P[1:] / B.P[:-1] - 1, np.nan)
    scrie('TS_bin', B.idx, B.nume, U, S, X, r, CT, FM, False, X2); j = [ix['BTC'], ix['ETH']]; scrie('TB', B.idx, ['BTC', 'ETH'], Ub, Sb, Xb, r[:, j], CT[:, j], FM[:, j], False, X2b)
    # --- Kraken, contractele de atunci (ca trend_kraken)
    K = F.Kraken(B.idx); mb = {}
    for i, x in enumerate(B.sim): mb.setdefault(F.moneda(x), []).append(i)
    n, m = K.n, K.m; U, S, X, X2 = np.zeros((n, m), bool), np.zeros((n, m)), np.zeros((n, m)), np.full((n, m), np.nan); Dk = []; ik = {x: j for j, x in enumerate(K.nume)}
    for j in range(m):
        b = {}
        for i in np.flatnonzero(K.bara[:, j]): q = int(B.zile[i] // 7) * 7 * ZI; x = b.get(q); b[q] = (float(K.c[i, j]), (x[1] if x else 0.) + float(K.usd[i, j]))
        Dk.append(b)
    for t in T:
        a = t // ZI + 7 - B.z0
        if a >= n or a < 1: continue
        u = {}
        for j in np.flatnonzero(K.lichid[a - 1]):
            v = [i for i in mb.get(K.mon[j], []) if B.bara[a - 1, i] and min(abs(np.log(K.c[a - 1, j] / B.c[a - 1, i] / 10.0**p)) for p in (-6, -3, 0, 3, 6)) < .05]
            u[K.nume[j]] = D[B.nume[v[0]]] if v else Dk[j]
        for q, w in F.tinte(u, t).items():
            j = ik[q]
            if w['trend'] and K.bara[a, j]: U[a, j], S[a, j], X[a, j], X2[a, j] = True, np.sign(w['trend']), abs(w['trend']), tarii(u[q], t)
    r = np.where(np.isfinite(K.P[:-1]) & (K.P[:-1] > 0) & np.isfinite(K.P[1:]), K.P[1:] / K.P[:-1] - 1, np.nan); scrie('TS_kr', K.idx, K.nume, U, S, X, r, K.CT, K.FM, False, X2)
    # --- modelul A pe Kraken (ca model_kraken) si pe Binance
    Z = np.load(F.L + 'binance_pentru_kraken.npz'); sc, vm, v6, E, bc, sim = (Z[k] for k in ('sc', 'vm', 'v6', 'E', 'bc', 'sim')); dupa = {}
    for i, x in enumerate(sim): dupa.setdefault(F.moneda(str(x)), []).append(i)
    SV, VM, V6, EL = np.full((n, m), np.nan), np.full((n, m), np.nan), np.full((n, m), np.nan), np.zeros((n, m), bool)
    for j, x in enumerate(K.mon):
        for i in dupa.get(x, []): ra = np.min([np.abs(np.log(K.c[:, j] / bc[:, i] / 10.0**p)) for p in (-6, -3, 0, 3, 6)], 0); w = E[:, i] & K.bara[:, j] & (ra < .05) & ~(VM[:, j] >= vm[:, i]) & K.lichid[:, j]; SV[w, j], VM[w, j], V6[w, j], EL[w, j] = sc[w, i], vm[w, i], v6[w, i], True
    def a40(SC, VO, OK, V):
        n, m = SC.shape; U, S, X, vo = np.zeros((n, m), bool), np.zeros((n, m)), np.zeros((n, m)), np.full((n, m), np.nan)
        for d in range(n - 1):
            j = np.flatnonzero(OK[d] & np.isfinite(SC[d]))
            if len(j) < 15: continue
            j = j[np.argsort(-VO[d, j], kind='stable')][:40]; y = SC[d, j] - np.median(SC[d, j]); U[d + 1, j] = y != 0; S[d + 1, j] = np.sign(y); X[d + 1, j] = np.abs(y); vo[d + 1, j] = V[d, j]        # scorul de la inchiderea lui d se executa la deschiderea lui d+1
        return U, S, X, vo
    U, S, X, vo = a40(SV, VM, EL, V6); scrie('A_kr', K.idx, K.nume, U & np.isfinite(r), S, X, r, K.CT, K.FM, True, None, vo)
    cf = pd.DataFrame(bc).ffill().to_numpy(); rb = np.full(bc.shape, np.nan); rb[1:] = cf[1:] / cf[:-1] - 1; ultim = np.array([np.flatnonzero(np.isfinite(bc[:, i]))[-1] for i in range(bc.shape[1])]); viu = np.arange(len(bc))[:, None] <= ultim[None]; rb = np.where(viu, rb, np.nan)          # inchiderea lui d-1 = deschiderea lui d
    U, S, X, vo = a40(sc, vm, E, v6); CT = F.cost_matrice(sim, vm); FM = F.fin_matrice(sim, vm, K.idx); scrie('A_bin', K.idx, sim, U & np.isfinite(rb), S, X, rb, CT, FM, True, None, vo)


def m2():
    sys.path.insert(0, '<lucru>/s_model2/cod'); import final as G; from evalueaza import Lume, amesteca, standard
    M = Lume('v4', G.CH); S = G.scoruri(M, ('ARB_7', 'LIN_S'))
    for pn, rk, R, d0 in (('kraken', M.rk, M.RK, M.d0k), ('binance', M.rb, M.R, M.d0b)):
        n, N = R.shape; U, Sg, X, V = np.zeros((n, N), bool), np.zeros((n, N)), np.zeros((n, N)), np.full((n, N), np.nan); rg = np.nan_to_num(rk, nan=1e9)
        for d in range(d0, n - 1):
            i = np.flatnonzero(rg[d] <= 100); x = [q[d, i].astype(float) for q in S]; ok = np.isfinite(sum(x)) & np.isfinite(R[d + 1, i])
            if ok.sum() < 20: continue
            i = i[ok]; z = standard(amesteca(*[q[ok] for q in x])); U[d + 1, i], Sg[d + 1, i], X[d + 1, i], V[d + 1, i] = z != 0, np.sign(z), np.abs(z), M.vol[d, i]
        c = M.cost('imediat', 1., pn); c = np.vstack([c[:1], c[:-1]]); f = M.fb if pn == 'binance' else np.where(np.isfinite(M.fkz), M.fkz, M.fb); f = np.where(np.isfinite(f), f, .10 / 365); k = np.flatnonzero(U.any(0)); scrie('M2_' + ('kr' if pn == 'kraken' else 'bin'), M.T, M.kraken[k] if pn == 'kraken' else M.activ[k], U[:, k], Sg[:, k], X[:, k], R[:, k], c[:, k], f[:, k], True, None, V[:, k])


def f7():
    import json; sys.path.insert(0, '<lucru>/s_finantare/livrare'); import motor as G
    ab = json.load(open(G.L + 'kraken_fata_de_binance.json')); Fb = G.finantare_binance()
    for loc in ('kraken', 'binance'):
        P = G.pregateste(G.piata(loc), vmin=25000. if loc == 'kraken' else 0.); F = G.aliniaza(P, Fb); K = G.costuri(P); Fp = F
        if loc == 'kraken': FK = G.finantare_kraken().reindex(index=P['zile'], columns=P['S']).to_numpy(); Fp = np.where(np.isnan(FK), ab['a_zi'] + ab['b'] * F, FK)
        me = G.medie(F, 7); Z = G.rang(me, P['U']); u = np.isfinite(Z); md = np.nanmedian(np.where(u, me, np.nan), 1)[:, None]; X2 = np.abs(me - md) * 365 * 100; k = np.flatnonzero(u.any(0))
        scrie('F7_' + ('kr' if loc == 'kraken' else 'bin'), P['zile'], np.array(P['S'])[k], u[:, k] & (Z[:, k] != 0), np.nan_to_num(-np.sign(Z[:, k])), np.nan_to_num(np.abs(Z[:, k]) * 2), P['r'][:, k], K[:, k], np.nan_to_num(Fp[:, k]), True, np.nan_to_num(X2[:, k]))


if __name__ == '__main__': {'trend': trend, 'm2': m2, 'f7': f7}[sys.argv[1]]()
