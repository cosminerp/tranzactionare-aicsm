"""Cum învață judecata: numai din cum îi merge contului. Două feluri, amândouă măsurate pe zile ascunse:
  * `evolueaza`: o populație în jurul mediei; cei mai buni o mută și îi dau forma mutațiilor (CMA-ES), cu frână;
  * `coboara` (panta cu frână): trăiește fiecare zi de două ori pentru fiecare parametru (puțin mai mult, puțin mai puțin). Diferența, zi cu zi, spune și încotro, și cât de sigur; se face numai pasul pe care îl
    susțin și zilele lăsate deoparte."""
from __future__ import annotations

import numpy as np

from . import motor as Mo

TAIE_USD = 150.0                                             # la învățat, o piață într-o zi nu contează cu mai mult de atât (o singură zi norocoasă nu face un creier)
FRANE = (1.0, 3.0, 10.0, 30.0)


def bucati(zile, n=7):
    """Zilele, în bucăți de zile la rând, cel mult n: contul pornește gol la începutul fiecăreia."""
    o, z, i = [], sorted(int(x) for x in zile), 0
    while i < len(z):
        j = i
        while j + 1 < len(z) and z[j + 1] == z[j] + 1 and j + 1 - i < n:
            j += 1
        o.append((z[i], z[j] + 1))
        i = j + 1
    return o


def pe_zile(L, creier, B, taie=None, **kw):
    """Câștigul pe fiecare zi a bucăților B, cap la cap; `taie` = cât contează cel mult o piață într-o zi."""
    o = []
    for a, b in B:
        r = Mo.traieste(L, creier, a, b, pe_piete=taie is not None, **kw)
        o.append(np.clip(r["piete"], -taie, taie).sum(0) if taie is not None else r["zile"])
    return np.concatenate(o)


# ---------- panta cu frână ----------
def plimba(f, t0, pas, ix=None):
    """f(t) → câștigul pe zile. Întoarce (F0, Fp, Fm): la t0 și la t0 ± pas pe fiecare parametru, [zile] și [zile, n]."""
    t0 = np.asarray(t0, float)
    F0 = f(t0)
    ix = range(len(t0)) if ix is None else ix
    Fp, Fm = np.zeros((len(F0), len(t0))), np.zeros((len(F0), len(t0)))
    for j in ix:
        e = np.zeros(len(t0))
        e[j] = pas[j]
        Fp[:, j], Fm[:, j] = f(t0 + e), f(t0 - e)
    return F0, Fp, Fm


CURBURA_MIN = 4.0                                            # USD pe zi: cu cel puțin atât (pe jumătate) se socotește că se pierde la un pas depărtare, oricât de plată ar părea panta


def curbura(F0, Fp, Fm, grup):
    """Cât se pierde pe zi dacă te depărtezi cu un pas, pe fiecare parametru (diagonala), netezită spre mijlocul grupului ei: singură e plină de zgomot."""
    c = -(Fp + Fm - 2 * F0[:, None]).mean(0)
    o = np.zeros(len(c))
    for g in np.unique(grup):
        k = grup == g
        m = max(float(np.median(c[k])), CURBURA_MIN)
        o[k] = np.sqrt(np.clip(c[k], CURBURA_MIN, 5 * m) * m)
    return o


def pas_cu_frana(F0, Fp, Fm, pas, grup, cor=None, t0=None, falduri=6, frane=FRANE, jos=0.0):
    """(pasul, frâna aleasă, câștigul pe zi pe care îl promit zilele lăsate deoparte). Totul se socotește în pași: un parametru nu se mută niciodată mai departe decât s-a uitat plimbarea.
    cor: cât seamănă între ele direcțiile (matrice de corelație); t0: abaterea de până acum de la naștere (și ea se frânează).
    Frâna se alege pe zile lăsate deoparte, în modelul „drept + curbat”; dacă nicio frână nu dă pe plus, pasul e zero."""
    n, N = Fp.shape[1], len(F0)
    g = (Fp - Fm) / 2                                        # USD pe zi la un pas
    s = np.sqrt(curbura(F0, Fp, Fm, grup))
    C = np.eye(n) if cor is None else cor
    H = C * s[:, None] * s[None]
    t0 = np.zeros(n) if t0 is None else np.asarray(t0, float) / pas
    val, vec = np.linalg.eigh(C)
    val = np.maximum(val, 0.0)

    def rezolva(gm, fr):                                     # maximul lui gm·d − ½ d'Hd − ½ fr·|s(t0 + d)|², cu |d| ≤ un pas
        u = (gm / s - fr * s * t0) @ vec
        return np.clip((vec @ (u / (val + fr))) / s, -1, 1)
    F = np.array_split(np.arange(N), min(falduri, N))
    pr = []
    for fr in frane:
        x = []
        for f in F:
            r = np.ones(N, bool)
            r[f] = False
            d = rezolva(g[r].mean(0), fr)
            x.append((g[f] @ d - 0.5 * d @ H @ d).sum())
        pr.append(sum(x) / N)
    j = int(np.argmax(pr))
    if pr[j] <= jos:
        return np.zeros(n), None, 0.0
    return rezolva(g.mean(0), frane[j]) * pas, frane[j], float(pr[j])


def coboara(f, t0, pas, grup, cor=None, pasi=2, noteaza=lambda m: None):
    """Câțiva pași cu frână; fiecare pornește de unde a ajuns cel dinainte. Un pas care nu iese mai bine nici pe zilele de învățat nu se face."""
    t, urma = np.asarray(t0, float).copy(), []
    for i in range(pasi):
        F0, Fp, Fm = plimba(f, t, pas)
        d, fr, pr = pas_cu_frana(F0, Fp, Fm, pas, grup, cor, t - np.asarray(t0, float))
        if fr is None:
            noteaza(f"pasul {i + 1}: nimic sigur de schimbat")
            break
        bun = f(t + d).mean() > F0.mean()
        urma.append({"frana": fr, "promis": pr, "inainte": float(F0.mean()), "marime": float(np.abs(d).sum()), "facut": bool(bun)})
        noteaza(f"pasul {i + 1}: frâna {fr:g}, promite {pr:+.1f} USD pe zi" + ("" if bun else "; nu se vede nici pe zilele de învățat, rămâne pe loc"))
        if not bun:
            break
        t = t + d
    return t, urma


# ---------- evoluția ----------
class Evolutie:
    """CMA-ES. Copiii vin în perechi oglindite; `scara` = cât de mari sunt mutațiile pe fiecare parametru."""

    def __init__(self, x0, sigma, copii, samanta, scara=None):
        n = len(x0)
        self.n, self.m, self.sig, self.lam, self.g = n, np.array(x0, float), sigma, copii, np.random.default_rng(samanta)
        self.sc = np.ones(n) if scara is None else np.asarray(scara, float)
        mu = copii // 2
        w = np.log(mu + .5) - np.log(np.arange(1, mu + 1))
        self.w, self.mu = w / w.sum(), mu
        me = 1 / (self.w ** 2).sum()
        self.me, self.cs = me, (me + 2) / (n + me + 5)
        self.ds, self.cc = 1 + self.cs + 2 * max(0, np.sqrt((me - 1) / (n + 1)) - 1), (4 + me / n) / (n + 4 + 2 * me / n)
        self.c1 = 2 / ((n + 1.3) ** 2 + me)
        self.cmu = min(1 - self.c1, 2 * (me - 2 + 1 / me) / ((n + 2) ** 2 + me))
        self.chi = np.sqrt(n) * (1 - 1 / (4 * n) + 1 / (21 * n * n))
        self.ps, self.pc, self.C, self.B, self.D, self.t = np.zeros(n), np.zeros(n), np.eye(n), np.eye(n), np.ones(n), 0

    def cere(self):
        z = self.g.standard_normal((self.lam, self.n))
        z[self.lam // 2:] = -z[:self.lam - self.lam // 2]
        self.y = (z * self.D) @ self.B.T
        return self.m + self.sig * self.sc * self.y

    def spune(self, note):
        o = np.argsort(-np.asarray(note))[:self.mu]
        yw = self.w @ self.y[o]
        self.m = self.m + self.sig * self.sc * yw
        self.t += 1
        self.ps = (1 - self.cs) * self.ps + np.sqrt(self.cs * (2 - self.cs) * self.me) * (self.B @ ((self.B.T @ yw) / self.D))
        h = np.linalg.norm(self.ps) / np.sqrt(1 - (1 - self.cs) ** (2 * self.t)) < (1.4 + 2 / (self.n + 1)) * self.chi
        self.pc = (1 - self.cc) * self.pc + h * np.sqrt(self.cc * (2 - self.cc) * self.me) * yw
        self.C = (1 - self.c1 - self.cmu) * self.C + self.c1 * (np.outer(self.pc, self.pc) + (1 - h) * self.cc * (2 - self.cc) * self.C) + self.cmu * (self.y[o].T * self.w) @ self.y[o]
        self.sig *= np.exp(min(.3, (self.cs / self.ds) * (np.linalg.norm(self.ps) / self.chi - 1)))
        self.C = (self.C + self.C.T) / 2
        d, self.B = np.linalg.eigh(self.C)
        self.D = np.sqrt(np.maximum(d, 1e-12))


def evolueaza(nota, x0, generatii, copii=24, sigma=.1, samanta=0, scara=None, frana=None, la_fiecare=None):
    """nota(t, generația) → câștigul pe zi. frana [n]: USD pe zi pentru o abatere de 1 pe parametrul acela (la pătrat). Întoarce media ultimului sfert de generații."""
    E, x0, M = Evolutie(x0, sigma, copii, samanta, scara), np.asarray(x0, float), []
    fr = np.zeros(E.n) if frana is None else np.asarray(frana, float)
    for i in range(generatii):
        E.spune([nota(x, i) - float(fr @ (x - x0) ** 2) for x in E.cere()])
        M.append(E.m.copy())
        if la_fiecare:
            la_fiecare(i, E)
    return np.mean(M[-max(1, generatii // 4):], 0)
