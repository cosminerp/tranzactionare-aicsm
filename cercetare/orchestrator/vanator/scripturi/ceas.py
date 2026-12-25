"""Verificarea ceasurilor: la ce oră (a noastră) se mută Kraken față de clipa în care vedem săritura Binance, și la ce oră de bursă o face în registrul întreg. Diferența = cât de târziu vedem noi Binance."""
from lovitura import *
import pe_registru as PR, glob
from viata import evenimente
def curba(p, t, s, D):
    """Fracția din mutarea finală (la +2 s) făcută până la t+D. Numai sărituri după care Kraken chiar s-a mutat."""
    m = lambda x: np.log((la(p.tq, p.bid, x) + la(p.tq, p.ask, x)) / 2)
    m0, m1 = m(t - 1500), m(t + 2000); M = np.array([s * (m(t + d) - m0) for d in D]).T * 1e4; tot = s * (m1 - m0) * 1e4; k = np.isfinite(M).all(1) & np.isfinite(tot) & (tot > 5); return M[k].sum(0), tot[k].sum(), k.sum()
if __name__ == "__main__":
    D = np.arange(-500, 201, 20); A = np.zeros(len(D)); T = 0; n_ = 0
    F = Flux(AICI / "flux_dev.npz")
    for n in F.nume:
        if n in FARA_B: continue
        t, s, J = evenimente(n, 15, w=300)
        if len(t): a, b, c = curba(Piata(F, n), t, s, D); A += a; T += b; n_ += c
    print("flux (ceasul nostru), sărituri >= 15 pb în 300 ms:", n_); print("  ms față de clipa văzută:", D.tolist()); print("  % din mutare făcut:     ", np.round(100 * A / T).astype(int).tolist())
    D2 = np.arange(-200, 401, 20); A = np.zeros(len(D2)); T = 0; n_ = 0
    for f in sorted(glob.glob("<lucru>/s_formator/lucru/ordine/PF_*.npz")):
        G = PR.Reg(f); x = G.P[G.nume[0]]; p = Piata(G, G.nume[0]); tb, b = x["tb"], x["bi"]; J = 1e4 * np.log(b / la(tb, b, tb - 300)); c = np.flatnonzero(np.abs(J) >= 15); o = []; u = -10**12
        for i in c:
            if tb[i] - u >= 5000 and tb[i] > 600000 and tb[i] < G.T - 5000: o.append(i); u = tb[i]
        a, b_, c_ = curba(p, tb[o], np.sign(J[o]), D2); A += a; T += b_; n_ += c_; print("   ", G.nume[0], G.zi, c_, np.round(100 * a / max(b_, 1e-9)).astype(int).tolist())
    print("registru (ore de bursă):", n_); print("  ms după tranzacția Binance:", D2.tolist()); print("  % din mutare făcut:        ", np.round(100 * A / T).astype(int).tolist())
