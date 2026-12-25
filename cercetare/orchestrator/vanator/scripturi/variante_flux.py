"""Toate variantele din protocol, pe un flux (npz). -> ocazii: listă de dict. Nimic nu se alege aici."""
from lovitura import *
import json, sys, pickle
BETA = {k[3:-3]: v.get("beta") or 1.0 for k, v in json.load(open("<lucru>/pk2/pariuai/plasa/seminte.json"))["piete"].items()}
DELTA = {"AC": {"150": -62, "250": 38, "500": 288, "1000": 788}, "BD": {"50": 50, "250": 250, "278": 278, "500": 500, "1000": 1000}}
def semnal_A(p, J0, m):
    x = p.F.P[p.n]; k = ~x["bA"]; tb, b = x["tb"][k], x["bi"][k]
    if not p.are_b or not len(tb): return []
    J = 1e4 * np.log(b / la(x["tb"], x["bi"], tb - 1000)); c = np.flatnonzero(np.abs(J) >= J0); c = c[p.F.bun(p.n, tb[c])]; i = np.minimum(tb[c] // 1000, len(p.b) - 1); Fc = b[c] * np.exp(p.b[i] / 1e4); s = np.sign(J[c]); P = np.where(s > 0, la(p.tq, p.ask, tb[c]), la(p.tq, p.bid, tb[c])); e = s * 1e4 * np.log(Fc / P) - 12 - p.S[i] / 2; g = np.isfinite(e) & (e >= m); return [(int(t), int(z), float(u), float(v)) for t, z, u, v in zip(tb[c][g], s[g], e[g], J[c][g])]
def semnal_B(p, J0, m):
    tm, mk = p.tm, p.mk; J = np.r_[0, 1e4 * np.log(mk[1:] / mk[:-1])]; dt = np.r_[1e9, np.diff(tm)]; c = np.flatnonzero((np.abs(J) >= J0) & (dt <= 2500)); c = c[p.F.bun(p.n, tm[c])]; i = np.minimum(tm[c] // 1000, len(p.bm) - 1); Fc = mk[c] * np.exp(p.bm[i] / 1e4); s = np.sign(J[c]); P = np.where(s > 0, la(p.tq, p.ask, tm[c]), la(p.tq, p.bid, tm[c])); e = s * 1e4 * np.log(Fc / P) - 12 - p.S[i] / 2; g = np.isfinite(e) & (e >= m); return [(int(t), int(z), float(u), float(v)) for t, z, u, v in zip(tm[c][g], s[g], e[g], J[c][g])]
_f = {}
def factor(F, w=2000):
    """Mediana mișcărilor Binance pe w ms ale monedelor des tranzacționate; grilă de 100 ms."""
    if (id(F), w) in _f: return _f[(id(F), w)]
    g = np.arange(0, F.T // 100 + 1) * 100; X = []
    for n in F.nume:
        if n in FARA_B or n in ACTIUNI or len(F.P[n]["tb"]) / (F.T / 1000) < .2: continue
        x = F.P[n]; v = np.log(la(x["tb"], x["bi"], g)); u = np.full(len(g), np.nan); k = w // 100; u[k:] = 1e4 * (v[k:] - v[:-k]); X.append(u.astype("f4"))
    f = np.nanmedian(np.array(X), axis=0); _f[(id(F), w)] = (g, f, len(X)); return _f[(id(F), w)]
def semnal_C(p, J0, m):
    if p.n in ACTIUNI: return []
    g, f, _ = factor(p.F); be = BETA.get(p.n, 1.0) / .9; c = np.flatnonzero(np.abs(be * f) >= J0); c = c[p.F.bun(p.n, g[c])]; t = g[c]; s = np.sign(f[c]); m1 = (la(p.tq, p.bid, t) + la(p.tq, p.ask, t)) / 2; m0 = (la(p.tq, p.bid, t - 2000) + la(p.tq, p.ask, t - 2000)) / 2; i = np.minimum(t // 1000, len(p.S) - 1); e = s * (be * f[c] - 1e4 * np.log(m1 / m0)) - 12 - p.S[i]; k = np.isfinite(e) & (e >= m); return [(int(a), int(z), float(u), float(v)) for a, z, u, v in zip(t[k], s[k], e[k], f[c][k])]
def semnal_D(p, D0, m):
    """Prima tranzacție a unui val care ajunge la D0 pb dincolo de F; m=None: fără cerința de preț (intrare în așteptare)."""
    o = []; t0 = -10**12; tu = -10**12; su = 0; dat = False; bun = p.F.bun(p.n, p.tt)
    for k in range(len(p.tt)):
        t, s, P = int(p.tt[k]), int(p.st[k]), p.pt[k]
        if s != su or t - tu > 1000: t0, dat = t, False
        su, tu = s, t
        if dat or not bun[k]: continue
        F0 = p.F_la(t0 - 1); D = s * 1e4 * np.log(P / F0) if F0 == F0 else np.nan
        if not D >= D0: continue
        a, b = bisect_right(p.ltr, t) - 1, bisect_right(p.ltr, t0 - 1000) - 1
        if a < 0 or b < 0 or abs(1e4 * np.log(p.r[a] / p.r[b])) > D / 3: continue
        dat = True; sens = -s; bid, ask, ok = p.bbo(t); Fc = p.F_la(t); e = sens * 1e4 * np.log(Fc / (ask if sens > 0 else bid)) - 12 - p.S[min(t // 1000, len(p.S) - 1)] / 2
        if m is None or e >= m: o.append((t, sens, float(e), float(D)))
    return o
SEMNALE = {"A1": (semnal_A, 5, 0), "A2": (semnal_A, 10, 5), "A3": (semnal_A, 10, 15), "B1": (semnal_B, 5, 0), "B2": (semnal_B, 10, 5), "C1": (semnal_C, 5, 0), "C2": (semnal_C, 10, 5), "D1": (semnal_D, 20, 0), "D2": (semnal_D, 40, 5), "D3": (semnal_D, 20, None)}
IESIRI = ("timp", "intoarcere", "asteptare")
def joaca(p, nume, reactii=None, egal=False, pauza=5000):
    f, J0, m = SEMNALE[nume]; fam = nume[0]; o = f(p, J0, m); O = []
    if fam == "B" and not (p.n in ACTIUNI or p.n in FARA_B): return []
    H1, H2 = (60000, 300000) if fam == "D" else (10000, 60000); mk = fam == "B"
    for R, d in DELTA["AC" if fam in "AC" else "BD"].items():
        if reactii and R not in reactii: continue
        for ies in IESIRI:
            if nume == "D3" and ies != "asteptare": continue
            liber = -10**12
            for t, s, e, J in o:
                if t < liber: continue
                r = dict(v=nume, R=R, ies=ies, n=p.n, t=t, s=s, e=e, J=J, umplut=False, net=0.0, dur=0.0)
                if nume == "D3":
                    b, a, ok = p.bbo(t); Fc = p.F_la(t); P = min(b + p.pas, Fc * (1 - 5e-4)) if s > 0 else max(a - p.pas, Fc * (1 + 5e-4)); P = np.floor(P / p.pas + 1e-6) * p.pas if s > 0 else np.ceil(P / p.pas - 1e-6) * p.pas; ta = t + d; b2, a2, ok2 = p.bbo(ta)
                    if not ok or not ok2 or (P >= a2 if s > 0 else P <= b2): liber = t + pauza; O.append(r); continue
                    tu = None; i, j = bisect_right(p.ltt, ta), bisect_right(p.ltt, ta + 10000)
                    for k in range(i, j):
                        if p.st[k] == -s and ((p.pt[k] < P - p.pas / 2) if s > 0 else (p.pt[k] > P + p.pas / 2) ) or (egal and p.st[k] == -s and abs(p.pt[k] - P) <= p.pas / 2): tu = int(p.tt[k]); break
                    i, j = bisect_right(p.ltq, ta), bisect_right(p.ltq, ta + 10000); w = p.ask[i:j] <= P + p.pas / 2 if s > 0 else p.bid[i:j] >= P - p.pas / 2
                    if w.any(): q = int(p.tq[i + int(np.argmax(w))]); tu = q if tu is None else min(tu, q)
                    if tu is None: liber = ta + 10000; O.append(r); continue
                    tf, pi, ci = tu, P, C_A
                else:
                    z = p.intra(t, s, d)
                    if z is None: liber = t + pauza; O.append(r); continue
                    tf, pi = z; ci = C_I + ALU
                if tf + H2 > p.F.sfarsit[int(np.searchsorted(p.F.inceput, tf, side="right")) - 1]: continue     # nu ajunge până la capătul datelor
                if ies == "timp": net, du = p.ies_timp(tf, s, pi, H1, ci)
                elif ies == "intoarcere": net, du = p.ies_intoarcere(tf, s, pi, H2, max(d, 50), mk, ci)
                else: net, du = p.ies_asteptare(tf, s, pi, H2, max(d, 50), egal, ci)
                r.update(umplut=True, net=float(net), dur=float(du), pi=float(pi)); O.append(r); liber = tf + du * 1000 + pauza
    return O
if __name__ == "__main__":
    F = Flux(sys.argv[1]); O = []
    for n in F.nume:
        p = Piata(F, n)
        for v in SEMNALE: O += joaca(p, v)
    pickle.dump(O, open(sys.argv[2], "wb")); print(len(O), "ocazii x ieșiri x reacții")
