"""TEST, o singură dată, cu tot ce s-a înghețat pe DEV: aceleași praguri, aceleași modele, aceleași costuri. Folosire: test_unic.py <flux_nou.npz> [--proba]   (--proba = verificarea codului pe DEV; nu deschide nimic)"""
import sys, os, json, pickle, time, numpy as np
from collections import defaultdict
import ist, istoria_DE as DE, istoria_B as IB, trasaturi as TR, variante_flux as V, tabel_f
from lovitura import *
from model_flux import esantion, judeca
from pasiv_flux import pasiv
import a45, viata
V.DELTA = {"AC": {"150": -62, "250": 38, "500": 288, "1000": 788}, "BD": {"50": 50, "250": 250, "278": 278, "500": 500, "1000": 1000}}      # ceasul nostru (pe_registru, importat de a45, pune orele de bursă)
LIV = '<lucru>/s_vanator/livrare/'; PROBA = '--proba' in sys.argv; TDEV = (ist.T0 + 53 * 86400) * 1000; SEIF = '<lucru>/s_formator/lucru/seif_inchis/'
def stat(y, g):
    y, g = np.asarray(y, float), np.asarray(g); k = np.isfinite(y); y, g = y[k], g[k]
    if len(y) < 3: return dict(n=int(len(y)), net_pb=round(float(y.mean()), 2) if len(y) else None, t=None)
    m = y.mean(); u, i = np.unique(g, return_inverse=True); se = np.sqrt((np.bincount(i, y - m) ** 2).sum()) / len(y) * np.sqrt(len(u) / max(len(u) - 1, 1)); return dict(n=int(len(y)), net_pb=round(float(m), 2), t=round(float(m / se), 2) if se > 0 else None, mediana=round(float(np.median(y)), 2), pe_plus_pct=round(100 * float((y > 0).mean()), 1), grupuri=int(len(u)))
def flux(cale):
    R = {}; F = Flux(cale); R['ore'] = round(F.T / 3.6e6, 2); PF = {n: Piata(F, n) for n in F.nume}; O = []
    for n in F.nume:
        for v in V.SEMNALE: O += V.joaca(PF[n], v)
    G = defaultdict(list)
    for o in O: G[(o['v'], o['ies'], o['R'])].append(o)
    R['variante'] = {"%s|%s|%s" % k: dict(umplute=sum(o['umplut'] for o in L), **stat([o['net'] for o in L], [o['t'] // 300000 for o in L])) for k, L in sorted(G.items())}
    # A4, A5
    for nume, J0, m in (("A4", 5, 10), ("A5", 10, 15)):
        for r, d in {"250": 38, "500": 288, "1000": 788}.items():
            y, g = [], []
            for n in F.nume:
                if n in FARA_B: continue
                t, s = a45.semnal(PF[n], J0, m); k = t + 70000 < F.T; t, s = t[k], s[k]
                if len(t): a = judeca(PF[n], t, s, d); y += list(np.where(a[0] > 0, a[3], 0)); g += list(t // 300000)
            R['variante']["%s|asteptare|%s" % (nume, r)] = stat(y, g)
    # E1, E2 pe lichidările văzute în flux
    for nume, prag, Te in (("E1", 10., 30000), ("E2", 40., 60000)):
        y, g, nl = [], [], 0
        for n in F.nume:
            p = PF[n]; x = F.P[n]; k = np.flatnonzero((x["ft"] == ord("l")) & F.bun(n, x["tt"]) & (x["tt"] < F.T - 400000)) if len(x["tt"]) else []; lib = -1; nl += len(k)
            for q in k:
                t = int(x["tt"][q])
                if t < lib: continue
                s = -int(x["st"][q]); Fc = p.F_la(t); P = (min(x["pt"][q], Fc * (1 - prag / 1e4)) if s > 0 else max(x["pt"][q], Fc * (1 + prag / 1e4))) if nume == "E1" else Fc * (1 - s * prag / 1e4)
                if not P == P: continue
                o = pasiv(p, np.array([t]), np.array([s]), np.array([P]), 278, Te, 300000)
                if o[2][0] >= 1: y.append(float(o[0][0])); g.append(t // 300000); lib = int(o[3][0] + o[1][0] * 1000)
                else: lib = t + Te
        R['variante']["%s|asteptare|278" % nume] = dict(lichidari=nl, **stat(y, g))
    # modelul M înghețat
    M = pickle.load(open(LIV + 'modele/m_flux.pkl', 'rb')); X, Y, t, I, s, um, pa = esantion(F); R['M'] = {}
    for c, nm in ((1, 'imediat60'), (2, 'asteptare60')):
        k = np.flatnonzero(um & np.isfinite(Y[:, c])); m = np.concatenate([M[nm][0].predict(X[a]) for a in np.array_split(k, 20)]); pr = np.concatenate([M[nm][1].predict_proba(X[a])[:, 1] for a in np.array_split(k, 20)]); y = Y[k, c]; r = dict(clipe=int(len(k)), net_la_intamplare=round(float(y.mean()), 2))
        for q in (0, 2, 5): z = m >= q; r['calculat>=%d' % q] = stat(y[z], t[k][z] // 300000)
        z = np.argsort(-m)[:max(10, len(m) // 5000)]; r['cele_mai_bune_0,02%'] = dict(calculat=round(float(m[z].mean()), 2), **stat(y[z], t[k][z] // 300000)); r['siguranta'] = [dict(zis=round(100 * float(pr[w].mean()), 1), iesit=round(100 * float((y[w] > 0).mean()), 1), n=int(w.sum())) for a, b in ((0, .02), (.02, .05), (.05, .1), (.1, .2), (.2, .4), (.4, 1)) for w in [(pr >= a) & (pr < b)] if w.sum() > 30]; R['M'][nm] = r
    return R, F
def viata_flux(F):
    """Cât din mutarea Kraken e deja făcută când vedem săritura."""
    viata.F = F; R = {}; TAU = [-240, 0, 288, 1000, 5000]
    for J0 in (10, 20):
        A = []; 
        for n in F.nume:
            if n in FARA_B: continue
            t, s, J = viata.evenimente(n, J0)
            if not len(t): continue
            p = F.P[n]; b, _, _, _ = baza(F, n, 120); Fc = la(p["tb"], p["bi"], t) * np.exp(b[np.minimum(t // 1000, len(b) - 1)] / 1e4); A.append(np.array([s * 1e4 * np.log(Fc / np.where(s > 0, la(p["tq"], p["ask"], t + d), la(p["tq"], p["bid"], t + d))) for d in TAU]).T)
        A = np.concatenate(A) if A else np.zeros((0, len(TAU))); A = A[np.isfinite(A).all(1)]; R['J>=%d' % J0] = dict(ocazii=int(len(A)), ms=TAU, diferenta_medie_pb=np.round(A.mean(0), 2).tolist(), cu_diferenta_peste_12pb_pct=np.round(100 * (A >= 12).mean(0), 2).tolist())
    return R
def istorie(W_, zile, tmin):
    R = {}; nz = zile - (tmin // 1000 - ist.T0) // 86400
    for n in ist.piete():
        try: e = ist.exec_(n, W_)
        except FileNotFoundError: continue
        if len(e['t']) < 2000: continue
        S = DE.S_zi(ist.exec_(n)); S = S if S == S else DE.SPR.get(n, 15.)
        for v, f in (("D1", lambda: DE.imediat(e, S, 20, 0, 278)), ("D2", lambda: DE.imediat(e, S, 40, 5, 278)), ("D3", lambda: DE.asteapta(e, S, "D3", 278)), ("E1", lambda: DE.asteapta(e, S, "E1", 278)), ("E2", lambda: DE.asteapta(e, S, "E2", 278))): R.setdefault(v, []).extend((n, o) for o in f() if o['t'] >= tmin and o['umplut'])
        if n in IB.L_:
            for v, J0, m in (("B1", 5, 0), ("B2", 10, 5)): R.setdefault(v, []).extend((n, dict(t=o['t'], net=o['imed10'], usd=o['usd'])) for o in IB.piata(n, J0, m, 278, W_) if o['t'] >= tmin and o['umplut'])
    o = {}
    for v, L in R.items():
        y = np.array([x['net'] for _, x in L], float); u = np.array([x['usd'] for _, x in L]); g = np.array([(x['t'] // 1000 - ist.T0) // 86400 for _, x in L]); k = np.isfinite(y); o[v] = dict(pe_zi=round(len(y) / nz, 1), usd_pe_zi=round(float((y[k] * u[k]).sum() / 1e4 / nz), 2), **stat(y, g))
    M = pickle.load(open(LIV + 'modele/m_istorie.pkl', 'rb')); fac = TR.factor_piata(W_, zile); A = []
    for i, n in enumerate(ist.piete()):
        r = TR.piata(n, fac, W_=W_, zile=zile)
        if r is not None: k = r[2] >= tmin; A.append([x[k] for x in r])
    X, Y, T, U = [np.concatenate([a[k] for a in A]) for k in range(4)]; g = (T // 1000 - ist.T0) // 86400; o['M'] = {}
    for c, h in enumerate((10, 60, 300)):
        k = np.flatnonzero(np.isfinite(Y[:, c])); m = M[h][0].predict(X[k]); pr = M[h][1].predict_proba(X[k])[:, 1]; y = Y[k, c]; r = dict(net_la_intamplare=round(float(y.mean()), 2))
        for q in (0, 2, 5, 10): z = m >= q; r['calculat>=%d' % q] = dict(pe_zi=round(float(z.sum() / nz / .35), 1), usd_pe_zi=round(float((y[z] * U[k][z]).sum() / 1e4 / nz / .35), 2), **stat(y[z], g[k][z]))
        r['siguranta'] = [dict(zis=round(100 * float(pr[w].mean()), 1), iesit=round(100 * float((y[w] > 0).mean()), 1), n=int(w.sum())) for a, b in ((0, .1), (.1, .2), (.2, .3), (.3, .4), (.4, .5), (.5, .6), (.6, 1)) for w in [(pr >= a) & (pr < b)] if w.sum() > 30]; o['M'][str(h)] = r
    return o
if __name__ == "__main__":
    urma = LIV + 'TEST_DESCHIS.json'
    if not PROBA:
        if os.path.exists(urma): sys.exit("TEST a fost deja deschis: " + open(urma).read())
        json.dump({"cand": time.strftime("%Y-%m-%d %H:%M:%S"), "flux": sys.argv[1]}, open(urma, 'w'))
    t0 = time.time(); R, F = flux(sys.argv[1]); R['viata'] = viata_flux(F); print('flux', round(time.time() - t0), 's', flush=True); R['istorie'] = istorie(ist.W, 53, (ist.T0 + 42 * 86400) * 1000) if PROBA else istorie(SEIF, 84, TDEV); print('istorie', round(time.time() - t0), 's', flush=True); json.dump(R, open(('<lucru>/s_vanator/lucru/proba_test.json' if PROBA else LIV + 'rezultat_test.json'), 'w'), ensure_ascii=False, indent=1); print(json.dumps(R, ensure_ascii=False)[:6000])
