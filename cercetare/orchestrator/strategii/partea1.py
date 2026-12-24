"""Partea 1: regula înghețată pe Binance, cu perechile delistate. python3 partea1.py -> rezultat_p1.json"""
import json, os, sys
import numpy as np
A = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [A, "/home/claude/orch/strategii/copie"]
from pariuai.directia_lenta import tinte, STAB          # regula înghețată, nemodificată
from date_binance import citeste, Panou, ZI, W
from masura import sumar, an_zi, PER, m1, m2


def ponderi(D, nume, T):
    ix = {s: i for i, s in enumerate(nume)}; w = np.zeros((len(T), len(nume))); U = np.zeros_like(w, bool); LQ = np.zeros_like(U)
    for i, t in enumerate(T):
        x = tinte(D, t)                                  # ordinea dicționarului = ordinea volumului
        for k, (s, q) in enumerate(x.items()):
            U[i, ix[s]] = True; w[i, ix[s]] = q["pondere"]; LQ[i, ix[s]] = k < 5
    return w, U, LQ


def cont(w, LQ, Y, k=1.):
    """w[i] decis la închiderea săptămânii i, Y[i] randamentul săptămânii următoare. Cost ca în lent.py."""
    d = np.abs(np.diff(np.vstack([np.zeros(w.shape[1]), w]), axis=0)); y = np.where(np.isfinite(Y), Y, 0.)
    return w * y, k * (d * np.where(LQ, 10.5, 18.) * 1e-4 + np.maximum(w, 0) * .10 / 52)


def Y_binance(P, T, intarziere=0):
    """Intrare la deschiderea zilei T+7+întârziere (numai cu bară în acea zi), ieșire după 7 zile sau la ultima închidere."""
    n = len(T); Y = np.full((n, P.m), np.nan); del_ = np.zeros((n, P.m), bool)
    for i, t in enumerate(T):
        a = t // ZI + 7 + intarziere - P.z0; b = min(a + 7, P.n)
        if a < P.n:
            Y[i] = np.where(P.bara[a], P.P[b] / P.P[a] - 1, np.nan); del_[i] = P.bara[a] & (P.ultima < min(b, P.n - 1)) & (P.ultima >= a)
    return Y, del_


def desc(w, U, LQ, Y, T, martori=False, k=1., Y2=None):
    g, c = cont(w, LQ, Y, k); g = g if Y2 is None else Y2
    act = U.any(1); an = an_zi(np.array(T) // ZI + 7); net = (g - c).sum(1)
    o = {"total": sumar(net[act]), "brut_pct_an": round(5200 * g.sum(1)[act].mean(), 1), "cost_pct_an": round(5200 * c.sum(1)[act].mean(), 1), "expunere_medie": round(float(np.abs(w[act]).sum(1).mean()), 3),
         "perioade": {q: sumar(net[act & (an >= a) & (an <= b)]) for q, (a, b) in PER.items()}, "pe_an_pct": {int(a): round(100 * net[act & (an == a)].sum(), 1) for a in np.unique(an[act])}}
    if martori:
        per = np.digitize(an, [2021, 2024]); s1, r1 = m1(w[act], Y[act], U[act], per[act]); o["peste_M1_pct"] = round(100 * float((s1 < r1).mean()), 1); o["M1_medie_brut_pct_an"] = round(5200 * s1.mean() / act.sum(), 1)
        s2 = m2(g.sum(1)[act], c.sum(1)[act]); o["peste_M2_pct"] = round(100 * float((s2 < net[act].mean()).mean()), 1)
    return o, net, act


def main():
    rez = {}
    # 0. verificarea codului pe Kraken
    K = json.load(open("/home/claude/orch/date/saptamanal.json"))
    K = {s: {int(r[0]): (r[1], r[2], r[3]) for r in v if r[1] > 0 and r[2] > 0} for s, v in K.items()}
    nk = sorted(K); T = sorted({t for v in K.values() for t in v}); T = list(range(T[0], T[-1] + W, W))
    w, U, LQ = ponderi({s: {t: (x[1], x[2]) for t, x in v.items()} for s, v in K.items()}, nk, T)
    O = np.array([[K[s].get(t, (np.nan,))[0] for s in nk] for t in T + [T[-1] + W]]); Y = np.full((len(T), len(nk)), np.nan); Y[:-1] = O[2:] / O[1:-1] - 1
    U[-2:] = False; w[-2:] = 0                           # ca în lent.py: ultimele două rânduri nu au rezultat
    o, nk_net, act = desc(w, U, LQ, Y, T); rez["verificare_kraken_tot"] = o; kr = {t + W: x for t, x, a in zip(T, nk_net, act) if a}
    # 1. Binance
    d, scoase = citeste(STAB); P = Panou(d); rez["date"] = {"monede": P.m, "scoase": scoase, "delistate_folosite": int((P.ultima < P.n - 1).sum())}
    D = P.saptamani(0); T = [int(q) * W for q in range(-(-P.z0 // 7), (P.z1 + 1) // 7 - 1)]
    w, U, LQ = ponderi(D, P.nume, T); Y, dl = Y_binance(P, T)
    o, net, act = desc(w, U, LQ, Y, T, True); rez["T_trend_saptamanal"] = o
    an = an_zi(np.array(T) // ZI + 7); rez["univers_mediu_pe_an"] = {int(a): round(float(U[an == a].sum(1).mean()), 1) for a in np.unique(an)}
    np.savez_compressed(os.path.join("/tmp", "p1.npz"), w=w, U=U, LQ=LQ, T=np.array(T), net=net, act=act, Y=Y)
    x = {}
    for n, f in (("LONG", np.maximum), ("SHORT", np.minimum)):
        v = f(w, 0); g, c = cont(v, LQ, Y); q = (g - c).sum(1); x[n] = {"total": sumar(q[act]), "perioade": {k: sumar(q[act & (an >= a) & (an <= b)]) for k, (a, b) in PER.items()}, "brut_pct_an": round(5200 * g.sum(1)[act].mean(), 1)}
    rez["sensuri"] = x
    rez["intarziere_zile"] = {}
    for z in range(1, 8):
        yz, _ = Y_binance(P, T, z); a = act & np.array([t // ZI + 14 + z - P.z0 <= P.n for t in T]); g, c = cont(w, LQ, yz); q = (g - c).sum(1); rez["intarziere_zile"][z] = {"total": sumar(q[a]), "perioade": {k: sumar(q[a & (an >= u) & (an <= b)]) for k, (u, b) in PER.items()}}
    rez["alta_zi_de_inceput"] = {}
    zi = ["joi", "vineri", "sâmbătă", "duminică", "luni", "marți", "miercuri"]
    for h in range(1, 7):
        Th = [(int(q) * 7 + h) * ZI for q in range(-(-(P.z0 - h) // 7), (P.z1 + 1 - h) // 7 - 1)]
        wh, Uh, Lh = ponderi(P.saptamani(h), P.nume, Th); yh, _ = Y_binance(P, Th); oh, _, _ = desc(wh, Uh, Lh, yh, Th); rez["alta_zi_de_inceput"][zi[h]] = {"total": oh["total"], "perioade": oh["perioade"]}
    st = json.load(open("/home/claude/orch/date/istoric.json"))["stari"]; baza = [s.split("#")[0] for s in P.nume]; viu = np.array([st[b + "USDT"] == "TRADING" and P.ultima[j] == P.n - 1 for j, b in enumerate(baza)])
    al = {"XBT": "BTC", "XDG": "DOGE"}; inK = {al.get(s, s) for s in nk}; pk = np.array([b in inK for b in baza])
    for n, m in (("numai_supravietuitoare", viu), ("numai_monede_din_fisierul_Kraken", pk)):
        N2 = [s for s, q in zip(P.nume, m) if q]; w2, U2, L2 = ponderi({s: D[s] for s in N2}, N2, T); o, _, _ = desc(w2, U2, L2, Y[:, m], T); rez[n] = o
    g, c = cont(w, LQ, Y); t0 = {t + W: x for t, x, a in zip(T, net, act) if a}; com = sorted(set(t0) & set(kr)); a, b = np.array([t0[t] for t in com]), np.array([kr[t] for t in com])
    rez["aceeasi_fereastra"] = {"saptamani": len(com), "Binance": sumar(a), "Kraken": sumar(b), "corelatie": round(float(np.corrcoef(a, b)[0, 1]), 3), "Kraken_inainte_de_fereastra": sumar(np.array([v for t, v in kr.items() if t < com[0]]))}
    rez["cost_x1_5"] = desc(w, U, LQ, Y, T, k=1.5)[0]["total"]
    q = np.sort(net[act]); rez["fara_cele_mai_bune_10_sapt"] = sumar(net[act][net[act] < q[-10]])
    ev = dl & (w != 0); rez["delistari_in_pozitie"] = {"n": int(ev.sum()), "LONG": int((ev & (w > 0)).sum()), "SHORT": int((ev & (w < 0)).sum()), "aport_LONG_pct": round(100 * float(g[ev & (w > 0)].sum()), 2), "aport_SHORT_pct": round(100 * float(g[ev & (w < 0)].sum()), 2)}
    y3 = np.where(ev & (w > 0), (1 + np.nan_to_num(Y)) * .5 - 1, np.where(ev & (w < 0), np.maximum(np.nan_to_num(Y), 0), Y)); rez["stres_delistare"] = desc(w, U, LQ, y3, T)[0]["total"]
    aport = (g - c).sum(0); rez["aport_net_total_pct"] = {"monede_vii": round(100 * float(aport[viu].sum()), 1), "monede_delistate": round(100 * float(aport[~viu].sum()), 1)}
    o = np.argsort(-aport); rez["cele_mai_mari_aporturi"] = {P.nume[j]: round(100 * float(aport[j]), 1) for j in [*o[:6], *o[-4:]]}
    json.dump(rez, open(os.path.join(A, "rezultat_p1.json"), "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
