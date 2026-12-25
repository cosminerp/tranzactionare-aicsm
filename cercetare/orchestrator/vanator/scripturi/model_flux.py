"""Modelul M pe flux, cu registrul adevărat: la fiecare 2 s, pe fiecare piață și parte, «dacă lovim acum (ordinul ajunge în 278 ms), cât iese?». Antrenat pe 06:16-10:00, judecat pe 10:00-12:00 (ora României), totul DEV."""
from lovitura import *
import variante_flux as V, ctypes as ct, sys, time
Lb = ct.CDLL(str(AICI / "libsimf.so")); p_ = lambda a: a.ctypes.data_as(ct.c_void_p); ll = ct.c_int64
def judeca(p, t, s, d, h1=10000, h2=60000, Hm=60000, egal=0):
    A = [np.ascontiguousarray(v) for v in (p.tq.astype("i8"), p.bid, p.ask, p.ok.astype("i1"), p.tt.astype("i8"), p.pt.astype("f8"), p.st.astype("i1"), t.astype("i8"), s.astype("i1"))]; n = len(t); o = [np.empty(n) for _ in range(5)] + [np.empty(n, "i1")]; Lb.judeca(ll(len(p.tq)), *[p_(a) for a in A[:4]], ll(len(p.tt)), *[p_(a) for a in A[4:7]], ct.c_double(p.pas), ll(n), p_(A[7]), p_(A[8]), ll(d), ll(h1), ll(h2), ll(Hm), egal, *[p_(a) for a in o]); return o
NUME = ["dif_F", "dif_Fm", "spread", "S_ob", "J100", "J500", "J1000", "J5000", "J60", "f2", "mk1", "mk5", "mk60", "k05", "k5", "k60", "flux1", "flux10", "flux60", "varsta_q", "varsta_t", "varsta_b", "sigma", "ora", "actiune", "nq10"]
def trasaturi(F, p, t, s, fac):
    n = p.n; c = NUME.index; X = np.full((len(t), len(NUME)), np.nan, "f4"); i = np.minimum(t // 1000, len(p.b) - 1); a, b = la(p.tq, p.ask, t), la(p.tq, p.bid, t); mid = (a + b) / 2; P = np.where(s > 0, a, b); x = F.P[n]; pb = 1e4
    r = la(p.tr, p.r, t); X[:, c("dif_F")] = s * pb * np.log(r * np.exp(p.b[i] / 1e4) / P); mk = la(p.tm, p.mk, t); X[:, c("dif_Fm")] = s * pb * np.log(mk * np.exp(p.bm[i] / 1e4) / P); X[:, c("spread")] = pb * (a - b) / mid; X[:, c("S_ob")] = p.S[i]
    for nm, w in (("J100", 100), ("J500", 500), ("J1000", 1000), ("J5000", 5000), ("J60", 60000)): X[:, c(nm)] = s * pb * np.log(r / la(p.tr, p.r, t - w))
    g = np.clip(t // 100, 0, len(fac) - 1); X[:, c("f2")] = s * fac[g]
    for nm, w in (("mk1", 1100), ("mk5", 5000), ("mk60", 60000)): X[:, c(nm)] = s * pb * np.log(mk / la(p.tm, p.mk, t - w))
    for nm, w in (("k05", 500), ("k5", 5000), ("k60", 60000)): X[:, c(nm)] = s * pb * np.log(mid / ((la(p.tq, p.ask, t - w) + la(p.tq, p.bid, t - w)) / 2))
    q = p.st * p.pt * p.qt; cu = np.r_[0, np.cumsum(q)]; med = 10 * np.median(np.abs(q)) if len(q) else 1.; e = np.searchsorted(p.tt, t, side="right")
    for nm, w in (("flux1", 1000), ("flux10", 10000), ("flux60", 60000)): f = s * (cu[e] - cu[np.searchsorted(p.tt, t - w, side="right")]) / max(med, 1e-9); X[:, c(nm)] = np.sign(f) * np.log1p(np.abs(f))
    X[:, c("varsta_q")] = np.log10(1 + (t - la(p.tq, p.tq.astype(float), t)) / 100); X[:, c("varsta_t")] = np.log10(1 + (t - la(p.tt, p.tt.astype(float), t)) / 100) if len(p.tt) else np.nan; X[:, c("varsta_b")] = np.log10(1 + (t - la(p.tr, p.tr.astype(float), t)) / 100)
    y = np.r_[0, np.diff(p.mid)] / p.mid * 1e4; y[~np.isfinite(y)] = 0; al = .5 ** (1 / 300); X[:, c("sigma")] = np.sqrt(60 * lfilter([1 - al], [1, -al], y ** 2))[np.maximum(i - 1, 0)]; X[:, c("ora")] = t / 3.6e6; X[:, c("actiune")] = n in ACTIUNI; nq = np.searchsorted(p.tq, t, side="right") - np.searchsorted(p.tq, t - 10000, side="right"); X[:, c("nq10")] = np.log1p(nq); return X
def esantion(F, pas_ms=2000, d=278, H=(10000, 60000, 60000), piete=None):
    _, fac, _ = V.factor(F); L = []
    for i, n in enumerate(F.nume):
        if piete and n not in piete: continue
        p = Piata(F, n); t = np.arange(120000, F.T - 400000, pas_ms) + (i * 37) % pas_ms; t = t[F.bun(n, t, 120000) & F.bun(n, t + d + max(H), 0)]
        if not len(t): continue
        for s in (1, -1):
            S = np.full(len(t), s); o = judeca(p, t, S, d, *H); X = trasaturi(F, p, t, S, fac); L.append((X, np.stack(o[1:4], 1).astype("f4"), t, np.full(len(t), i, "i2"), S.astype("i1"), o[0] > 0, o[5] == 1))
    return [np.concatenate([a[k] for a in L]) for k in range(7)]
if __name__ == "__main__":
    t0 = time.time(); F = Flux(AICI / "flux_dev.npz"); X, Y, t, I, s, um, pa = esantion(F); np.savez(AICI / "M_flux.npz", X=X, Y=Y, t=t, I=I, s=s, um=um, pa=pa); print(X.shape, round(time.time() - t0, 1), "s; umplute %.3f; net mediu al unei lovituri la întâmplare: 10 s %.1f, 60 s %.1f, în așteptare 60 s %.1f (umplute în așteptare %.2f)" % (um.mean(), *np.nanmean(Y[um], 0), pa[um].mean()))
    from sklearn.ensemble import HistGradientBoostingRegressor as G
    tr, te = t < 3.7 * 3.6e6, t >= 3.75 * 3.6e6
    for h, nm in enumerate(("imediat după 10 s", "imediat după 60 s", "în așteptare, cel mult 60 s")):
        a = np.flatnonzero(tr & um & np.isfinite(Y[:, h])); b = np.flatnonzero(te & um & np.isfinite(Y[:, h])); g = G(max_iter=200, learning_rate=.05, max_leaf_nodes=31, min_samples_leaf=300, l2_regularization=10., random_state=0).fit(X[a], np.clip(Y[a, h], -150, 150)); m = g.predict(X[b]); y = Y[b, h]; print("\n%s: antrenat %d, judecat %d, corelație %.3f, net mediu %.1f" % (nm, len(a), len(b), np.corrcoef(m, np.clip(y, -150, 150))[0, 1], y.mean()))
        for q in (.5, .1, .02, .005, .001, .0002): k = np.argsort(-m)[:max(int(q * len(m)), 10)]; print("   cele mai bune %6.2f%%: calculat %6.1f, a ieșit %6.1f (mediana %6.1f), pe plus %.0f%%, piețe %d" % (100 * q, m[k].mean(), y[k].mean(), np.median(y[k]), 100 * (y[k] > 0).mean(), len(np.unique(I[b][k]))))
        for q in (0, 2, 5): k = m >= q; print("   net calculat >= %d: %d clipe (din %d), a ieșit %.1f" % (q, k.sum(), len(m), y[k].mean() if k.any() else np.nan))
    print(round(time.time() - t0, 1), "s")
