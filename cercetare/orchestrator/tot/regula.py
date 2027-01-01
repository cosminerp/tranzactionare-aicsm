"""Contul „Bursa” pe istoric, cu toate regulile lui. python3 regula.py <varianta: R | N60 | N200 | N400, cu sau fără +R> <semințe> [examen]"""
import sys, time, json; sys.path[:0] = ['../../..', '.']
import numpy as np, pandas as pd, pickle, os
from pariuai.bursa import calcul as C, cont as K, fonduri as Fo
from par_bursa import panoul
L = 'lucru/'; BL = ['2008', '2010', '2012', '2014', '2016', '2018', '2020', '2022']; EXB = ['2023', '2025']
def masa_toata():
    P, T, a, o, h, l, dv, cx = panoul(); m = C.masa(P, a, o, h, l, dv, cx); m['zile'] = T; m['_ieri'] = pd.DataFrame(m['a']).ffill(limit=5).to_numpy(); return m
def retele(m, pasi, sem, blocuri):
    S = np.zeros(m['a'].shape)
    for b in blocuri:
        for s in sem: z = np.load(f'{L}N_{b}_{s}.npz'); S[z['zi'], z['pi']] += z[f's{pasi}'] / len(sem)
    return S
def liniar(m, Q):
    """câștigul peste dobândă, după costuri, fără pragurile contului"""
    a, o = m['_ieri'], m['o']; n, N = a.shape; on = np.vstack([np.zeros((1, N)), np.clip(np.nan_to_num(o[1:] / a[:-1] - 1), -.5, .5)]); idz = np.clip(np.nan_to_num(m['a'] / o - 1), -.5, .5); tot = np.vstack([np.zeros((1, N)), np.nan_to_num(a[1:] / a[:-1] - 1)]); ru = ~np.isfinite(o); on[ru] = tot[ru]; idz[ru] = 0
    v = np.nan_to_num(m['volum']); c = np.where(v > 5e7, 2, np.where(v > 1e7, 4, 8)) * 1e-4; V = np.vstack([np.zeros((1, N)), Q[:-1]]); U = np.vstack([np.zeros((2, N)), Q[:-2]]); return (U * on + V * idz - V * m['rf'][:, None] - np.maximum(-V, 0) * .01 / 252 - np.abs(V - U) * c).sum(1)
sh = lambda x: float(np.mean(x) / np.std(x) * 252 ** .5)
if __name__ == '__main__':
    var, sem, ex = sys.argv[1], [int(x) for x in sys.argv[2].split(',')], len(sys.argv) > 3 and sys.argv[3] == 'examen'; blo = [b for b in BL if os.path.exists(f'{L}N_{b}_{sem[-1]}.npz')] if 'N' in var else BL
    m = masa_toata(); SC = C.scala(m); T = pd.DatetimeIndex(m['zile']); cuR, cuN, cuL = 'R' in var, 'N' in var, var == 'L'; pasi = int(var.split('+')[0][1:]) if cuN else 0
    alg = (T >= '2008-01-01') & (T <= (f'{int(blo[-1]) + 1}-12-31' if int(blo[-1]) < 2022 else '2022-12-31')); SR = C.trend(m); SN = retele(m, pasi, sem, blo + (EXB if ex else [])) if cuN else None
    QR = C.netezeste((SR if not cuL else m['are'] * 1.) * SC, m['are']); cuR = cuR or cuL; QN = C.netezeste(SN * SC, m['are']) if cuN else None; kR = 1 / liniar(m, QR)[alg].std() if cuR else 0.; kN = 1 / liniar(m, QN)[alg].std() if cuN else 0.; Q = (QR * kR if cuR else 0) + (QN * kN if cuN else 0); k = .12 / 252 ** .5 / liniar(m, Q)[alg].std(); Q = Q * k
    fer = (T >= '2023-01-01') if ex else alg; lin = liniar(m, Q)[fer]; zile = np.flatnonzero(fer); S = K.nou(str(m['zile'][zile[0] - 1])); K.hotaraste(S, {m['P'][j]: float(Q[zile[0] - 1, j]) for j in np.flatnonzero(Q[zile[0] - 1])}, {p: float(np.nan_to_num(m['volum'])[zile[0] - 1, j]) for j, p in enumerate(m['P'])}); t0 = time.time(); K.zile_din_masa(m, zile, Q, S)
    V = np.r_[1e4, [x['valoare'] for x in S['zile']]]; r = np.diff(V) / V[:-1]; x = pd.Series(r - m['rf'][zile], T[fer]); an = x.groupby(x.index.year); cu = pd.Series(V); z = S['zile']
    print(f"{var} {'EXAMEN 2023–2026' if ex else 'alegere ' + blo[0] + '–' + str(T[fer][-1].year)}: contul Sharpe {sh(x):.2f} (fără praguri {sh(lin):.2f}); {100 * (V[-1] / V[0]) ** (252 / len(r)) - 100:.1f}%/an, mișcare {100 * r.std() * 252 ** .5:.1f}%, scădere maximă {100 * (1 - cu / cu.cummax()).max():.1f}%; expunere {np.mean([y['in_pozitii'] / v for y, v in zip(z, V)]):.2f}×, {np.mean([y['pozitii'] for y in z]):.0f} poziții, cost {100 * S['total']['cost'] / np.mean(V) / (len(r) / 252):.2f}%/an, tranzacții/zi {S['total']['tranzactii'] / len(r):.1f}; zile pe plus {100 * (r > 0).mean():.0f}; {time.time() - t0:.0f} s")
    print('  ', {int(a): (round(sh(y), 2), f'{100 * ((1 + pd.Series(r, T[fer])[T[fer].year == a]).prod() - 1):+.0f}%') for a, y in an}); pickle.dump((x, k * kN, k * kR, S), open(f"{L}regula_{var}{'_ex' if ex else ''}.pkl", 'wb')); print('   mărimi: rețeaua', round(k * kN, 4), 'trendul', round(k * kR, 4))
