"""Ceasul de 4 ore: aceeași rețetă, dar suratele contează numai în jurul orelor fixe 0, 4, 8, 12, 16, 20 UTC (când Binance împarte finanțarea).

SIMȚURILE au găsit pe 1.07–14.10.2026 că o monedă depărtată de suratele ei se întoarce aproape numai în ora de după ora fixă; între ferestre, aproape deloc. Pe 15.10–22.11 forma a ținut (panta în ora de după: 0,064
de abatere, t 6; la mijlocul ciclului 0,007, t 0,9). De aceea:
  * de la o oră înainte până la o oră după: ne așezăm de partea întoarcerii și ținem poziția care e de partea ei;
  * în rest suratele tac: rămân mulțimea și ieșirea la trei jumătăți de spread, deci banii se eliberează mai repede.
E numai umbră. Se judecă pe viu, de la 26.12.2026, și o dată pe luna închisă, după `protocol_ceas.json`; pe zilele văzute aduce cam cât rețeta."""
from __future__ import annotations

import time

import numpy as np

from .. import comun as C
from ..simturi import bare as B
from . import parere

ID, NUME, MODEL = "ceasul", "Ceasul de 4 ore", "iesirea"     # fără model al lui: mulțimea o ia din al ieșirii
CE = "cât de tare ne așezăm și cât ținem în jurul orelor fixe, când monedele se întorc spre suratele lor"
CICLU, INAINTE, DUPA = 240, 60, 60                           # minute
PANTA = 0.05                                                 # cât se întoarce într-o oră din fereastră o depărtare de o abatere, în abateri ale unei ore (SIMȚURI, 1.07–14.10.2026: 0,056 la ora fixă, 0,038 după zece minute)
CEL_MULT = 40


def minutul(t) -> np.ndarray:
    """Câte minute au trecut de la ultima oră fixă."""
    return np.asarray(t, np.int64) % (CICLU * 60) // 60


def fereastra(t) -> np.ndarray:
    u = minutul(t)
    return (u >= CICLU - INAINTE) | (u < DUPA)


def din_cadru(q, P, o=None) -> dict:
    """Ca `parere.din_cadru`: {"mu", "mu_ceas", "mu_multime" [rânduri, piețe] în pb, "ok", "s60"}; mu = mulțimea + în fereastră PANTA · x · s60. o = părerea obișnuită a aceluiași cadru, dacă e deja făcută."""
    o = parere.din_cadru(q, P) if o is None else o
    with np.errstate(all="ignore"):
        s60 = np.where(q.gata & B.vii(q.F, q.tr), q.s[..., parere.H60], np.nan) * 1e4
        x = PANTA * parere.surate(q) * s60
    mc = np.where(fereastra(q.tr)[:, None] & np.isfinite(x), x, 0.0)
    return {"mu": (o["mu_multime"] + mc).astype("f4"), "mu_ceas": mc.astype("f4"), "mu_multime": o["mu_multime"], "ok": o["ok"], "s60": np.nan_to_num(s60).astype("f4")}


def acum(c, P) -> dict:
    """Pe viu: aceleași câmpuri [M], pentru toată lista de piețe a clipei."""
    q, sel = B.din_clipa(c)
    a = parere.acum(c, P)
    o, M = {}, len(c.piete)
    for k, v in din_cadru(q, P, {n: a[n][sel][None] for n in ("mu_multime", "ok")}).items():
        o[k] = np.zeros(M, v.dtype)
        o[k][sel] = v[-1]
    return o


def istoric(ist: B.Istoric, P, de_la, pana_la, pas=300, deschide=None, viu=False) -> dict:
    """Părerea ceasului la fiecare `pas` secunde din [de_la, pana_la), în forma lui `parere.istoric` (deci merge în `parere.pentru_arena`)."""
    C.pazeste([pana_la - 1], deschide, viu)
    L = []
    for d0 in B.zile(de_la, pana_la):
        b = ist.m.felie(d0 - C.ZI - B.ORA_S, min(d0 + C.ZI, pana_la))
        r = np.flatnonzero((b["t"] > d0) & (b["t"] % pas == 0) & (b["t"] >= de_la) & (b["t"] < pana_la))
        if len(r):
            q = B.Cadru(b, *ist.ore(d0 + C.ZI), ist.F, r)
            L.append((q.tr, din_cadru(q, P)))
    D = {k: np.concatenate([x[1][k] for x in L]) for k in L[0][1]}
    au = D["ok"].any(0)
    return {"t": np.concatenate([x[0] for x in L]), "simbol": np.array(ist.F["simbol"])[au], **{k: v[:, au] for k, v in D.items()}}


LANGA, DEPARTE = (CICLU - 15, 15), (60, 180)                 # minutele din ciclu între care se judecă forma: lângă ora fixă; departe de ea


def judeca(ist: B.Istoric, de_la, pana_la, deschide=None, viu=False) -> dict:
    """Ține forma pe zile noi? Numai prețuri: cât se întoarce în 60 de minute o depărtare de suratele ei (abateri ale unei ore la o abatere de depărtare), cu intrare la un minut, față de media monedelor.
    {"zile", "langa": (panta, t), "departe": (panta, t), "diferenta": (panta, t)}. Nu citește nimic de la `pana_la` încolo."""
    C.pazeste([pana_la - 1], deschide, viu)
    H, a, d = parere.H60, [], []
    for d0 in B.zile(de_la, pana_la):
        b = ist.m.felie(d0 - C.ZI - B.ORA_S, min(d0 + C.ZI, pana_la))
        r = np.flatnonzero((b["t"] > d0) & (b["t"] >= de_la) & (b["t"] <= pana_la - 3900))
        if not len(r):
            continue
        q = B.Cadru(b, *ist.ore(d0 + C.ZI), ist.F, r)
        y = B.tinte(q, ist.m.felie(d0, min(d0 + C.ZI + 3900, pana_la), B.CAMP_VIITOR))
        with np.errstate(all="ignore"):
            x, z = parere.surate(q), np.clip((y["r0"][..., H] - y["e1"]) / q.s[..., H], -20, 20)
        k = q.gata & y["viu"] & (q.s[..., H] > 0) & np.isfinite(x) & np.isfinite(z)
        n = np.maximum(k.sum(1), 1)[:, None]
        x, z = np.where(k, x, 0), np.where(k, z, 0)
        x, z = np.where(k, x - x.sum(1, keepdims=True) / n, 0), np.where(k, z - z.sum(1, keepdims=True) / n, 0)
        u = minutul(q.tr)
        f = [(u >= LANGA[0]) | (u < LANGA[1]), (u >= DEPARTE[0]) & (u < DEPARTE[1])]
        a.append([(x * z)[g].sum() for g in f])
        d.append([(x * x)[g].sum() for g in f])
    a, d = np.array(a, "f8"), np.array(d, "f8")
    p = a.sum(0) / d.sum(0)
    e = (a - p * d) / d.sum(0)

    def cu_t(v, e):
        return float(v), float(v / np.sqrt(max(e @ e + 2 * (e[1:] @ e[:-1]), e @ e, 1e-300)))      # zilele vecine seamănă între ele
    return {"zile": len(a), "langa": cu_t(p[0], e[:, 0]), "departe": cu_t(p[1], e[:, 1]), "diferenta": cu_t(p[0] - p[1], e[:, 0] - e[:, 1])}


def pas(modele, S, L, c):
    """Numai arată. În fereastră: monedele pe care le-ar ține, cea mai mare mișcare așteptată întâi. Părerea iese și ca m, la 60 de minute, ca să se poată păstra și judeca."""
    if MODEL not in modele:
        return None
    o = acum(c, modele[MODEL]["parti"]["multime"])
    mc, u = o["mu_ceas"], int(minutul(c.t))
    inauntru = bool(fereastra(c.t))
    ora = lambda t: time.strftime("%H:%M", time.localtime(t))      # ora calculatorului
    fix = c.t // 60 * 60 - u * 60 + (CICLU * 60 if u >= DUPA else 0)      # ora fixă a ferestrei de acum sau a celei care vine
    rand = []
    if inauntru:
        ramas = (DUPA - u) % CICLU
        for i in np.argsort(-np.abs(mc))[:CEL_MULT]:
            if mc[i] != 0:
                rand.append({"piata": int(i), "parte": 1 if mc[i] > 0 else -1, "fapta": "tine", "asteptat_pb": float(abs(mc[i])), "tine_min": int(ramas)})
        text = f"fereastra orei {ora(fix)}: ar ține LONG pe {int((mc > 0).sum())} monede și SHORT pe {int((mc < 0).sum())}, până la {ora(fix + DUPA * 60)}"
    else:
        text = f"între ferestre suratele tac; următoarea fereastră se deschide la {ora(fix - INAINTE * 60)}"
    m, bun = np.zeros((len(mc), C.H), "f4"), np.zeros((len(mc), C.H), bool)
    bun[:, parere.H60] = o["ok"] & (mc != 0) & (o["s60"] > 0)
    m[:, parere.H60] = np.where(bun[:, parere.H60], mc / np.where(o["s60"] > 0, o["s60"], 1), 0)
    return {"mod": "umbra", "text": text, "randuri": rand, "mu_pb": o["mu"], "m": m, "ls": np.zeros_like(m), "ok": bun}
