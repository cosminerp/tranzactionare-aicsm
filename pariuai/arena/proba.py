"""O piață inventată, mică, scrisă ca fișierele adevărate. Pe ea se verifică la fiecare pornire că biblioteca C a calculatorului acestuia dă aceleași cifre ca varianta Python, și pe ea merg testele."""
from __future__ import annotations

import csv
import gzip
import time
from pathlib import Path

import numpy as np

from ..creiere import intrari as I
from . import lume as Lu, minte as Mi, motor as Mo, pregatire as Pr

T0 = 1782864000                                              # 1.07.2026
CAP = "ts pret cant taker marcaj maker_ts maker_upd maker_cant taker_cant taker_fel reduce plin".split()


def fisiere(dosar, piete=("PF_AAAUSD", "PF_BBBUSD", "PF_CCCUSD"), nz=3, samanta=1, cu_binance=(0,), pe_zi=1500, T=T0, cadere=0.0):
    """Tranzacții cu valuri adânci din când în când, după care prețul se întoarce. `cadere`: cu cât se prăbușește prețul în ora a 13-a (vânzători grăbiți). Scrie fișierele brute și întoarce {piață: pasul de preț}."""
    d, g, pasi = Path(dosar), np.random.default_rng(samanta), {}
    d.mkdir(parents=True, exist_ok=True)
    N = nz * 1440
    for m, pf in enumerate(piete):
        pas = (0.001, 0.01, 0.0001)[m % 3]
        pasi[pf] = pas
        p0 = (12.0, 90.0, 1.3)[m % 3]
        f = p0 * np.exp(np.cumsum(g.normal(0, 6e-4, N + 1)))      # prețul corect la începutul minutului
        if cadere:
            f[780:840] *= np.linspace(1, 1 - cadere, 60)
            f[840:] *= 1 - cadere
        n = pe_zi * nz
        t = np.sort(g.integers(0, N * 60000, n))
        fel = np.where(g.random(n) < .03, 1, 0)
        R_ = []
        for x, val in zip(t, fel):
            i = x // 60000
            corect = f[i] + (f[i + 1] - f[i]) * (x % 60000) / 60000
            s = 1 if g.random() < (.5 if not cadere or not 780 <= i < 840 else .1) else -1
            jum, k = 6e-4, int(g.integers(4, 14)) * (4 if cadere and 780 <= i < 840 else 1) if val else 1
            for j in range(k):
                pr = corect * (1 + s * (jum + j * (6e-4 if val else 0)))
                q = float(np.round(g.exponential(700 if val else 150) / corect, 2)) + .01
                R_.append((T * 1000 + int(x) + (j > 4), round(round(pr / pas) * pas, 6), q, "B" if s > 0 else "S", corect, T * 1000 + int(x) - int(g.integers(1000, 400000)), 0, q * 2, q * k, "Liquidation" if val and g.random() < .3 else "Market", 0, 1))
        R_.sort(key=lambda r: -r[0])
        with gzip.open(d / f"{pf}_executii.csv.gz", "wt", newline="", encoding="utf-8") as h:
            w = csv.writer(h)
            w.writerow(CAP)
            w.writerows([r[:6] + (r[5],) + r[7:] for r in R_])
        with gzip.open(d / f"{pf}_minut.csv.gz", "wt", newline="", encoding="utf-8") as h:
            w = csv.writer(h)
            w.writerow(("ts", "bid", "ask"))
            w.writerows((T + 60 * i, f[i] * (1 - 6e-4), f[i] * (1 + 6e-4)) for i in range(N))
        if m in cu_binance:
            with gzip.open(d / f"{pf}_binance.csv.gz", "wt", newline="", encoding="utf-8") as h:
                w = csv.writer(h)
                w.writerow("ts o h l c vol_usd".split())
                w.writerows((T + 60 * i, f[i], max(f[i], f[i + 1]), min(f[i], f[i + 1]), f[i + 1], 1e5) for i in range(N))
    return pasi


def creier_la_intamplare(L, samanta=0, cont=True):
    """O judecată și niște simțuri inventate, ca să treacă prin toate drumurile motorului."""
    g = np.random.default_rng(samanta)
    F = Mi.Forma(cont=cont, strange=cont)
    t = np.r_[g.normal(0, .3, len(Mi.GLOBALE)), g.normal(0, .1, F.n - len(Mi.GLOBALE))]
    t[Mi.GLOBALE.index("a0")] += 1.0
    bz = np.zeros((L.NR, 2, 16), "f4")
    bz[:, :, :6], bz[:, :, 8:14] = g.normal(-4, .7, (L.NR, 2, 6)), g.normal(-.5, .3, (L.NR, 2, 6))
    return F.creier(t, np.array(L.fisa["med"]), np.array(L.fisa["ab"]), bz)


def lume_mica(dosar, nz=3, **k):
    d = Path(dosar)
    pasi = fisiere(d / "brut", nz=nz, **k)
    return Pr.construieste(d / "brut", d / "lume", T0, nz, pasi, {}, noteaza=lambda m: None)


def verifica_motorul(dosar) -> tuple:
    """(bun, text). Dacă biblioteca C lipsește sau dă altceva decât varianta Python, se lucrează cu varianta Python."""
    if Mo.C is None:
        return False, "motorul: biblioteca C nu se încarcă aici; merge varianta Python, mult mai înceată"
    d, t = Path(dosar), time.time()
    L = Mo.Lume(d / "lume") if (d / "lume" / "batran.npz").exists() else lume_mica(d)
    rau, n = 0.0, 0
    for s, kw in enumerate((dict(), dict(rateaza=.3, zgomot=2.0, scara_q=.7), dict(mm=.05, capital=150.0), dict(x=1, parte=1e15))):
        cr, dat = creier_la_intamplare(L, s) if s < 3 else None, Pr._fix(L, 0) if s == 3 else None
        a = Mo.traieste(L, cr, 0, L.NZ, dat=dat, samanta=5, minute=True, **kw)
        C, Mo.C = Mo.C, None
        try:
            b = Mo.traieste(L, cr, 0, L.NZ, dat=dat, samanta=5, minute=True, **kw)
        finally:
            Mo.C = C
        rau, n = max(rau, float(np.abs(a["eq"] - b["eq"]).max()), abs(a["umpleri"] - b["umpleri"])), n + int(a["umpleri"])
    return rau < .02 and n > 50, f"motorul: biblioteca C dă aceleași cifre ca varianta Python (cea mai mare diferență {rau:.5f} USD, {n} umpleri, {time.time() - t:.1f} s)" if rau < .02 else f"motorul: biblioteca C dă altceva decât varianta Python (diferență {rau:.3f} USD): merge varianta Python"
