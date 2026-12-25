"""Examenul unui creier: cât ar fi adus hotărârile lui în zile pe care nu le-a văzut, socotit din umplerile celor șase brațe.

Brațele au stat pe toate piețele, tot timpul, cu ordine de 1.000 USD, deci pentru orice hotărâre (ce braț, cât de mare) știm ce s-ar fi umplut și cu ce rezultat; un ordin mai mic ia
partea lui. Se socotesc numai minutele în care vreun braț a fost umplut undeva (cam 220 pe zi): în celelalte nu se câștigă și nu se pierde nimic. În fiecare din ele plafonul pe parte se
împarte între toate piețele, exact ca pe viu, după ce se scade ce mai ținem din umplerile de dinainte; iar după 5% din volumul zilnic al unei piețe nu se mai deschide pe ea.
Aceeași socoteală se face și pentru Bătrânul. E mai simplă decât simulatorul din studiu, dar merge pe stație, din hrană; cât de bine seamănă cu el scrie în README."""
from __future__ import annotations

import numpy as np

from . import intrari as I, retea as R

ZI = 86400
Q_USD, PLAFON_USD, PARTE_VOLUM, MINIM_USD = 1000.0, 15000.0, 0.05, 10.0      # treapta 3
TINERE_S = 26 * 60                                           # cât stă în medie o poziție până iese (măsurat pe Bătrânul, 15.10–22.11); atât ocupă din plafon
IX_VOLUM = I.IX["ln_volum"]


def imparte_multe(g, n, pret, suma, loc, plafon):
    """`retea.imparte` pentru multe grupuri (minut × parte) odată. g: grupul fiecărui rând; plafon: cât încape în fiecare grup."""
    da = (pret > 0) & (loc >= MINIM_USD)
    q = np.where(da, loc, 0.0)
    plin = np.bincount(g, q, n) > plafon
    if plin.any():
        r = np.flatnonzero(da & plin[g])
        gr, u, l0, la = g[r], suma[r], loc[r], np.log(pret[r])
        sus = np.full(n, -np.inf)
        np.maximum.at(sus, gr, la)
        sus = np.where(np.isfinite(sus), sus, 0.0)
        jos = sus - 60
        for _ in range(40):
            mu = 0.5 * (jos + sus)
            peste = np.bincount(gr, np.clip(u * (la - mu[gr]), 0, l0), n) > plafon
            jos, sus = np.where(peste, mu, jos), np.where(peste, sus, mu)
        q[r] = np.clip(u * (la - sus[gr]), 0, l0)
    return np.where((q >= MINIM_USD) & (plafon[g] >= MINIM_USD), q, 0.0)


def socoteste(T, k, pret, suma, plafon=PLAFON_USD, q_max=Q_USD, parte_volum=PARTE_VOLUM, treceri=4):
    """Câștigul și suma umplută pe fiecare rând. T: rânduri în ordinea timpului (toate piețele bune ale fiecărui minut); k, pret, suma: hotărârea pe rând, ca din `retea.calculeaza`.
    Ce s-a umplut înainte schimbă locul rămas și închide piețele care și-au atins partea din volum, deci se trece de câteva ori, până se așază."""
    minut, parte = np.asarray(T["minut"]), np.asarray(T["parte"]).astype(int)
    um, g = np.unique(minut * 2 + parte, return_inverse=True)
    n, r = len(um), np.flatnonzero(k >= 0)
    u0, rez = np.zeros(len(k)), np.zeros(len(k))
    u0[r], rez[r] = T["usd"][r, k[r]], T["rez"][r, k[r]]
    pin = np.where(u0 > 0, rez / np.maximum(u0, 1e-9), 0.0)
    f = np.flatnonzero(u0 > 0)                               # rândurile care se umplu dacă stăm acolo
    _, cod = np.unique(T["piata"], return_inverse=True)
    zp = cod * 10 ** 6 + minut // ZI
    o = f[np.argsort(zp[f], kind="stable")]                  # pe piață și zi, în ordinea timpului
    lim = parte_volum * np.exp(T["X"][:, IX_VOLUM].astype(float)) * 1e6
    nou = np.r_[True, zp[o][1:] != zp[o][:-1]] if len(o) else np.zeros(0, bool)
    zi_o = zp[o]
    # de când e închisă fiecare piață în ziua ei (minutul de la care rulajul a trecut de limită)
    uzp, izp = np.unique(zp, return_inverse=True)
    inchis = np.full(len(uzp), np.iinfo(np.int64).max)
    stoc = np.zeros(n)
    v = np.zeros(len(k))
    for _ in range(treceri):
        loc = np.where((k >= 0) & (minut < inchis[izp]), q_max, 0.0)
        q = imparte_multe(g, n, pret, suma, loc, np.maximum(plafon - stoc, 0.0))
        v = np.minimum(q, u0)
        # rulajul de dinaintea fiecărui rând, pe piață și zi (intrarea și ieșirea)
        c = np.cumsum(2 * v[o])
        inainte = c - 2 * v[o] - np.maximum.accumulate(np.where(nou, c - 2 * v[o], 0.0))
        peste = inainte + 2 * v[o] >= lim[o]
        inchis[:] = np.iinfo(np.int64).max
        np.minimum.at(inchis, np.searchsorted(uzp, zi_o[peste]), minut[o][peste] + 1)
        # ce mai ținem la începutul fiecărui minut, pe parte
        for s in (0, 1):
            fs = f[parte[f] == s]
            cs, ts = np.r_[0.0, np.cumsum(v[fs])], minut[fs]
            gs = np.flatnonzero(um % 2 == s)
            tg = um[gs] // 2
            stoc[gs] = cs[np.searchsorted(ts, tg, "left")] - cs[np.searchsorted(ts, tg - TINERE_S, "left")]
    return pin * v, v


def hotarari_batran(T, alegeri):
    """Alegerea zilnică a Bătrânului, scrisă ca o hotărâre pe rând: brațul lui, ordine întregi, locurile date în ordinea scorului. alegeri: {ziua epoch: {piața: (k, locul 1…)}}."""
    zi, k, loc = np.asarray(T["minut"]) // ZI, np.full(len(T["minut"]), -1), np.zeros(len(T["minut"]))
    pf, cod = np.unique(np.asarray(T["piata"], str), return_inverse=True)
    ib = {b: j for j, b in enumerate(I.BRATE)}
    for z in np.unique(zi):
        a = alegeri.get(int(z)) or {}
        kk = np.array([ib[float(a[p][0])] if p in a else -1 for p in pf])
        ll = np.array([float(a[p][1]) if p in a else 0.0 for p in pf])
        r = zi == z
        k[r], loc[r] = kk[cod[r]], ll[cod[r]]
    return k, np.where(k >= 0, np.exp(-loc / 4), 0.0), np.full(len(k), 1e6)


def pe_zile(x, T, zile):
    z = np.asarray(T["minut"]) // ZI
    return np.array([x[z == int(d)].sum() for d in zile])


def da_examen(model, T, zile, alegeri) -> dict:
    """T: rândurile minutelor de examen (`hrana.randuri_examen`), în ordinea timpului; zile: zilele epoch."""
    net, v = socoteste(T, *R.calculeaza(model, T["X"], T["piata"]))
    nb, _ = socoteste(T, *hotarari_batran(T, alegeri))
    a, b = pe_zile(net, T, zile), pe_zile(nb, T, zile)
    d = a - b
    es = d.std(ddof=1) / np.sqrt(len(d)) if len(d) > 1 else 0.0
    return {"zile": len(zile), "usd_zi": float(a.mean()), "usd_zi_batran": float(b.mean()), "t": float(d.mean() / es) if es > 0 else 0.0, "pe_zile": [a.tolist(), b.tolist()],
            "umplut_zi": float(v.sum() / len(zile))}
