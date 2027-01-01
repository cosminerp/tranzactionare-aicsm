"""Contul „Bursa”, pe hârtie: 10.000 USD, fonduri pe tot ce există, hotărâri o dată pe zi, după închiderea bursei americane.

O zi: pozițiile trec prin noapte până la deschidere; la deschidere se fac schimbările hotărâte aseară, cu costul lor; apoi trec prin zi până la închidere, când se hotărăsc cele de mâine. Câștigul vine din prețuri ajustate, deci cu
dividende cu tot. Banii liberi primesc dobânda statului american la trei luni, cei împrumutați plătesc cu un punct mai mult, iar SHORT-urile plătesc 1% pe an. Aceleași funcții fac și istoricul din studiu, și contul viu."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import numpy as np

from .. import minim
from .calcul import ZI_AN
from .fonduri import FONDURI

CAPITAL, LEVIER, PE_FOND, DIN_VOLUM, BANDA = 10_000.0, 3.0, 0.30, 0.01, 0.20
SHORT_AN, IMPRUMUT_AN = 0.01, 0.01
TRANZACTII, ZILE = 400, 4000                                 # cât istoric se ține în fișier


def cost(volum) -> float:
    """Pe o latură, din suma mutată: 0,02% la fondurile mari, 0,04% la cele mijlocii, 0,08% la cele mici."""
    return 2e-4 if volum > 5e7 else 4e-4 if volum > 1e7 else 8e-4


def nou(zi: str, capital=CAPITAL) -> dict:
    return {"versiune": 1, "start": {"zi": zi, "usd": capital}, "zi": zi, "valoare": capital, "varf": capital, "pozitii": {}, "ordine": {}, "zile": [], "tranzactii": [], "total": {"cost": 0.0, "dobanda": 0.0, "tranzactii": 0}}


def trece_ziua(S: dict, zi: str, noapte: dict, ziua: dict, rf: float, volum: dict) -> dict:
    """noapte[p] = deschiderea față de închiderea de ieri, ziua[p] = închiderea față de deschidere (lipsă = fondul n-a avut preț azi: nu se mișcă și nu se schimbă). Schimbă S pe loc și întoarce rândul zilei."""
    E, P = S["valoare"], S["pozitii"]
    liber = E - sum(x["usd"] for x in P.values())
    dob = liber * (rf + (IMPRUMUT_AN / ZI_AN if liber < 0 else 0.0)) - sum(-x["usd"] for x in P.values() if x["usd"] < 0) * SHORT_AN / ZI_AN
    castig = platit = 0.0
    for p, x in P.items():
        g = x["usd"] * noapte.get(p, 0.0)
        x["usd"], x["castig"], castig = x["usd"] + g, x["castig"] + g, castig + g
    for p, t in S["ordine"].items():
        if p not in ziua:
            continue
        x = P.get(p)
        h = x["usd"] if x else 0.0
        if t == h:
            continue
        k = abs(t - h) * cost(volum.get(p, 0.0))
        platit += k
        S["tranzactii"].append({"zi": zi, "fond": p, "din": round(h, 2), "in": round(t, 2)})
        S["total"]["tranzactii"] += 1
        if not t:
            S["tranzactii"][-1]["castig"] = round(x["castig"] - k, 2)
            del P[p]
        elif x and h * t > 0:
            x["usd"], x["castig"] = t, x["castig"] - k
        else:
            if x:
                S["tranzactii"][-1]["castig"] = round(x["castig"], 2)
            P[p] = {"usd": t, "de_la": zi, "castig": -k}
    for p, x in P.items():
        g = x["usd"] * ziua.get(p, 0.0)
        x["usd"], x["castig"], castig = x["usd"] + g, x["castig"] + g, castig + g
    E1 = E + castig - platit + dob
    S.update(valoare=E1, zi=zi, ordine={}, varf=max(S["varf"], E1))
    S["total"]["cost"] += platit
    S["total"]["dobanda"] += dob
    rand = {"zi": zi, "valoare": round(E1, 2), "castig": round(castig, 2), "cost": round(platit, 2), "dobanda": round(dob, 2), "in_pozitii": round(sum(abs(x["usd"]) for x in P.values()), 0), "pozitii": len(P)}
    S["zile"].append(rand)
    del S["zile"][:-ZILE], S["tranzactii"][:-TRANZACTII]
    return rand


def hotaraste(S: dict, parti: dict, volum: dict) -> dict:
    """parti[p] = partea din cont cerută, cu semn. Scrie în S["ordine"] cât trebuie ținut din fiecare, numai unde se schimbă ceva care contează."""
    E, tinut = max(S["valoare"], 0.0), {p: x["usd"] for p, x in S["pozitii"].items()}
    dorit = {p: w * E for p, w in parti.items() if w}
    tot = sum(map(abs, dorit.values()))
    if tot > LEVIER * E:
        dorit = {p: u * LEVIER * E / tot for p, u in dorit.items()}
    limita = {p: min(PE_FOND * E, DIN_VOLUM * volum.get(p, 0.0)) for p in {*dorit, *tinut}}
    t = minim.tinte(dorit, tinut, limita, minim.MINIM, lambda p: FONDURI[p][0])
    S["ordine"] = {p: round(t.get(p, 0.0), 2) for p in {*t, *tinut} if minim.se_muta(t.get(p, 0.0), tinut.get(p, 0.0), minim.MINIM, BANDA)}
    return S["ordine"]


def zile_din_masa(m: dict, zile, W, S: dict, fiecare=None):
    """Trece contul prin zilele date (indici în masă, la rând). W[t] = părțile cerute la închiderea zilei t. Înainte de prima zi, S are ordinele serii dinainte."""
    P, a, o, v = m["P"], m["a"], m["o"], np.nan_to_num(m["volum"])
    ult = {p: k for k, p in enumerate(P)}
    for t in zile:
        ieri, N, Z = m["_ieri"][t - 1], {}, {}
        for p in {*S["pozitii"], *S["ordine"]}:
            j = ult[p]
            if np.isfinite(a[t, j]) and np.isfinite(ieri[j]):
                d = o[t, j] if np.isfinite(o[t, j]) and o[t, j] > 0 else ieri[j]
                N[p], Z[p] = float(np.clip(d / ieri[j] - 1, -.5, .5)), float(np.clip(a[t, j] / d - 1, -.5, .5))
        vol = {p: float(v[t, ult[p]]) for p in P}
        trece_ziua(S, str(m["zile"][t]), N, Z, float(m["rf"][t]), vol)
        hotaraste(S, {P[j]: float(W[t, j]) for j in np.flatnonzero(W[t])}, vol)
        if fiecare:
            fiecare(t, S)
    return S


def citeste(cale) -> dict | None:
    """Starea contului; un fișier stricat nu se înlocuiește singur cu unul gol, ci se caută copia de ieri."""
    for f in (Path(cale), Path(cale).with_suffix(".ieri.json")):
        try:
            S = json.loads(f.read_text("utf-8"))
            if S.get("versiune") == 1 and isinstance(S["pozitii"], dict) and S["valoare"] > 0:
                return S
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return None


def inlocuieste(tmp, f, incercari=60):
    """Pe Windows, un fișier citit chiar atunci de pagină nu se poate înlocui: se încearcă din nou, cel mult trei secunde."""
    for k in range(incercari):
        try:
            os.replace(tmp, f)
            return
        except PermissionError:
            if k == incercari - 1:
                raise
            time.sleep(0.05)


def scrie(cale, S: dict, pastreaza=True):
    cale = Path(cale)
    tmp = cale.with_suffix(".tmp")
    tmp.write_text(json.dumps(S, ensure_ascii=False, allow_nan=False), "utf-8")
    if pastreaza and cale.is_file():
        inlocuieste(cale, cale.with_suffix(".ieri.json"))
    inlocuieste(tmp, cale)
