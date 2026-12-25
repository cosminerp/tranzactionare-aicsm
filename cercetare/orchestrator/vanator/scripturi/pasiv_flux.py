"""Explorare DEV: intrare în așteptare la cel mai bun preț (sau cu un pas mai bun), aleasă de model. Umplere strictă, ieșire în așteptare. Registru adevărat, 278 ms."""
from model_flux import *
LP = ct.CDLL(str(AICI / "libsimp.so"))
def pasiv(p, t, s, P, d=278, Te=10000, Hm=60000, egal=0):
    A = [np.ascontiguousarray(v) for v in (p.tq.astype("i8"), p.bid, p.ask, p.ok.astype("i1"), p.tt.astype("i8"), p.pt.astype("f8"), p.st.astype("i1"), t.astype("i8"), s.astype("i1"), P.astype("f8"))]; n = len(t); o = [np.empty(n), np.empty(n), np.empty(n, "i1"), np.empty(n, "i8")]; LP.pasiv(ll(len(p.tq)), *[p_(a) for a in A[:4]], ll(len(p.tt)), *[p_(a) for a in A[4:7]], ct.c_double(p.pas), ll(n), *[p_(a) for a in A[7:]], ll(d), ll(Te), ll(Hm), egal, *[p_(a) for a in o]); return o
if __name__ == "__main__":
    t0 = time.time(); F = Flux(AICI / "flux_dev.npz"); _, fac, _ = V.factor(F); L = []
    for i, n in enumerate(F.nume):
        p = Piata(F, n); t = np.arange(120000, F.T - 500000, 2000) + (i * 37) % 2000; t = t[F.bun(n, t, 120000) & F.bun(n, t + 71000, 0)]
        if not len(t): continue
        for s in (1, -1):
            S = np.full(len(t), s); a, b = la(p.tq, p.ask, t), la(p.tq, p.bid, t); X = trasaturi(F, p, t, S, fac)
            for fel, P in ((0, b if s > 0 else a), (1, np.where(a - b > 1.5 * p.pas, b + p.pas, b) if s > 0 else np.where(a - b > 1.5 * p.pas, a - p.pas, a)), (2, b * (1 - 7e-4) if s > 0 else a * (1 + 7e-4))):
                o = pasiv(p, t, S, P); oe = pasiv(p, t, S, P, egal=1); L.append((X, o[0].astype("f4"), o[2], oe[0].astype("f4"), oe[2], t, np.full(len(t), i, "i2"), np.full(len(t), fel, "i1"), S.astype("i1")))
    X, net, um, ne, ue, t, I, fel, s = [np.concatenate([a[k] for a in L]) for k in range(9)]; print(X.shape, round(time.time() - t0, 1), "s")
    from sklearn.ensemble import HistGradientBoostingRegressor as G
    for f, nf in enumerate(("la cel mai bun preț", "cu un pas mai bun", "la 7 pb sub cel mai bun")):
        for U_, N_, nu in ((um, net, "umplere strictă"), (ue, ne, "umplere și la preț egal (optimist)")):
            k = fel == f; w = k & (U_ >= 1); print("\n%s, %s: umplute %.2f%% din ordinele de 10 s; net mediu pe umplere %.1f pb (mediana %.1f), ieșite în așteptare %.0f%%" % (nf, nu, 100 * w.sum() / k.sum(), N_[w].mean(), np.median(N_[w]), 100 * (U_[w] == 2).mean()))
            tr, te = t < 3.7 * 3.6e6, t >= 3.75 * 3.6e6; a = np.flatnonzero(w & tr); b = np.flatnonzero(w & te)
            if len(a) < 1000: continue
            g = G(max_iter=120, learning_rate=.05, max_leaf_nodes=15, min_samples_leaf=100, l2_regularization=20., random_state=0).fit(X[a], np.clip(N_[a], -100, 100)); m = g.predict(X[b]); y = N_[b]; print("   judecat pe %d umpleri: corelație %.2f; " % (len(b), np.corrcoef(m, y)[0, 1]) + "; ".join("cele mai bune %g%%: calc %.1f, ieșit %.1f (%d piețe)" % (100 * q, m[j].mean(), y[j].mean(), len(np.unique(I[b][j]))) for q in (.5, .2, .05, .01) for j in [np.argsort(-m)[:max(int(q * len(m)), 5)]]))
    print(round(time.time() - t0, 1), "s")
