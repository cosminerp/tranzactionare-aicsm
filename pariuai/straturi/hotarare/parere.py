"""Părerea: mișcarea așteptată a fiecărei piețe, în pb, din simțurile dovedite. O sumă simplă, fără nimic învățat în stratul 3:

    mu = s15 · m15 + s60 · m60                 mulțimea, partea ei proprie, minus media clasei în aceeași clipă (m e deja strâns de creierul ei)
       + x · (g60 · s60 + g240 · s240)         suratele: x = minus depărtarea de surate în ultimele 4 ore (oprită la ±4), numai la monede; g240 după volumul pieței pe Binance

mu e aceeași pentru cine ține LONG și, cu semn schimbat, pentru cine ține SHORT. Un simț fără date intră cu 0; când lipsesc amândouă, mu = 0 și ok = 0.
Aceeași funcție (`din_cadru`) la istoric și pe viu: primește cadrul din `simturi/bare.py`."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .. import comun as C, retea as R
from ..simturi import bare as B, multime

W_SURATE, TAIE = 48, 4.0                                     # 4 ore de bare de 5 minute
H15, H60, H240 = 1, 2, 3                                     # locurile orizonturilor în comun.ORIZONTURI
# Suratele: cu cât se întoarce, în medie, o depărtare de o abatere (în abateri ale orizontului): panta = c0 + c1 · ln(volum / 10 milioane USD), oprită jos la 0; ln oprit între −2,5 și 3. Cifrele sunt ale
# SIMȚURILOR (livrare/surate_greutate_iun2.json, cu piețele scoase între timp, și surate_greutate.json), numai monede. La 60 de minute rămâne panta simplă.
GREUTATI = {
    # cu ele se judecă iulie–septembrie: numai din date de până la 29.06.2026
    "iulie": {"g60": (0.00954, 0.0), "g240": (0.00903, 0.0), "din": "10.01.2024 – 29.06.2026, aceeași pantă la toate monedele"},
    "iulie_volum": {"g60": (0.00954, 0.0), "g240": (0.01244, -0.00472), "din": "10.01.2024 – 29.06.2026, la 240 de minute după volum"},
    # din tot ce e până la 14.10.2026: pentru 15.10–22.11 și pentru viu
    "viu": {"g60": (0.01468, 0.0), "g240": (0.0195, -0.0059), "din": "10.01.2024 – 14.10.2026, la 240 de minute după volum"},
}


def greutate(volum_usd_zi, c) -> np.ndarray:
    """Panta pentru un volum pe zi."""
    return np.maximum(c[0] + c[1] * np.clip(np.log(np.maximum(volum_usd_zi, 1.0) / 1e7), -2.5, 3.0), 0.0)


def surate(q) -> np.ndarray:
    """x [rânduri, piețe]: minus cât s-a depărtat moneda de suratele ei în 4 ore, în mișcări obișnuite; NaN la ce nu e monedă sau nu se știe."""
    w, g = W_SURATE, q.F["grup"]
    with np.errstate(all="ignore"):
        ram = (q.miscare(w) - q.Z.beta * q.suma("f", w)[:, g]) / q.sigma(w)
        sur = np.where(np.isfinite(q.Z.sig) & (q.Z.W.sum(1) > 0), np.clip(np.nan_to_num(ram), -6, 6) @ q.Z.W.T, np.nan)
    return np.where(g == 0, -np.clip(ram - np.nan_to_num(sur), -TAIE, TAIE), np.nan)


def volum_zi(q) -> np.ndarray:
    """USD pe zi pe Binance, media ultimei săptămâni."""
    return q.suma_o("qv", 168) / np.maximum(q.suma_o("nh", 168), 1) * 24


def multimea(q, P) -> tuple:
    """(m15, m60) [rânduri, piețe]: partea proprie a mulțimii, minus media clasei (piețele care au date acum); NaN unde nu se știe."""
    if multime.INTRARI["propriu"] != P["intrari"]:
        raise ValueError("mulțimea din model a fost făcută pentru alte intrări")
    X, _, ok = multime.din_cadru(q)
    m = R.spune(P, X.reshape(-1, X.shape[-1]))[0].reshape(*X.shape[:2], C.H)[..., [H15, H60]].astype("f8")
    m[~(ok & np.isfinite(m).all(-1))] = np.nan
    for g in range(3):
        k = q.F["grup"] == g
        n = np.isfinite(m[:, k, 0]).sum(1)
        m[:, k] -= np.where(n > 0, np.nansum(m[:, k], 1).T / np.maximum(n, 1), np.nan).T[:, None]
    return m[..., 0], m[..., 1]


def din_cadru(q, P, greutati="viu", alaturi=None) -> dict:
    """{"mu", "mu_multime", "mu_surate" [rânduri, piețe] în pb, "ok"}: 0 unde un simț nu are date. P = partea „propriu” a mulțimii (din modelul `iesirea.npz`).
    alaturi: alte greutăți ale suratelor, pentru comparat; părerea cu ele iese în „mu_alaturi”."""
    gata = q.gata & B.vii(q.F, q.tr)
    s = np.where(gata[..., None], q.s, np.nan) * 1e4
    a, b = multimea(q, P)
    x, v = surate(q), volum_zi(q)
    pb = lambda G: x * (greutate(v, G["g60"]) * s[..., H60] + greutate(v, G["g240"]) * s[..., H240])
    mm, ms = a * s[..., H15] + b * s[..., H60], pb(GREUTATI[greutati])
    k1, k2 = np.isfinite(mm), np.isfinite(ms)
    mm, ms = np.where(k1, mm, 0.0), np.where(k2, ms, 0.0)
    o = {"mu": (mm + ms).astype("f4"), "mu_multime": mm.astype("f4"), "mu_surate": ms.astype("f4"), "ok": k1 | k2, "s240": np.nan_to_num(s[..., H240]).astype("f4")}
    if alaturi:
        o["mu_alaturi"] = (mm + np.nan_to_num(pb(GREUTATI[alaturi]))).astype("f4")
    return o


def acum(c, P, greutati="viu") -> dict:
    """Pe viu: aceleași câmpuri [M], pentru toată lista de piețe a clipei; ținute minte pe clipă, că le cer și ieșirea, și plasa."""
    tinut = getattr(c, "_parere", None)
    if tinut is None or tinut[0] != (c.t, greutati):
        q, sel = B.din_clipa(c)
        o, M = {}, len(c.piete)
        for k, v in din_cadru(q, P, greutati).items():
            o[k] = np.zeros(M, v.dtype)
            o[k][sel] = v[-1]
        tinut = c._parere = ((c.t, greutati), o)
    return tinut[1]


def istoric(ist: B.Istoric, P, de_la, pana_la, pas=300, greutati="viu", alaturi=None, deschide=None, viu=False, spune=None) -> dict:
    """Părerea la fiecare `pas` secunde din [de_la, pana_la): {"t" [n], "simbol" [M], câmpurile din `din_cadru` [n, M]}, numai piețele care au existat în perioada aceea."""
    C.pazeste([pana_la - 1], deschide, viu)
    L = []
    for i, d0 in enumerate(B.zile(de_la, pana_la)):
        b = ist.m.felie(d0 - C.ZI - B.ORA_S, min(d0 + C.ZI, pana_la))
        r = np.flatnonzero((b["t"] > d0) & (b["t"] % pas == 0) & (b["t"] >= de_la) & (b["t"] < pana_la))
        if len(r):
            q = B.Cadru(b, *ist.ore(d0 + C.ZI), ist.F, r)
            L.append((q.tr, din_cadru(q, P, greutati, alaturi)))
        if spune and i % 30 == 29:
            spune(f"părerea: {i + 1} zile")
    D = {k: np.concatenate([x[1][k] for x in L]) for k in L[0][1]}
    au = D["ok"].any(0)
    return {"t": np.concatenate([x[0] for x in L]), "simbol": np.array(ist.F["simbol"])[au], **{k: v[:, au] for k, v in D.items()}}


def pentru_arena(L, D, camp="mu", tine_min=10) -> np.ndarray:
    """Părerea așezată pe minutele și piețele unei lumi a Arenei [NM, M] float32 (pb). Clipa t se folosește din minutul care începe la t; ce e mai vechi de `tine_min` minute nu se mai crede (0)."""
    o = np.zeros((L.NM, L.M), "f4")
    loc = {s: j for j, s in enumerate(D["simbol"])}
    j = np.array([loc.get(p, -1) for p in L.piete])
    t = L.T0 + 60 * np.arange(L.NM)
    i = np.searchsorted(D["t"], t, "right") - 1
    bun = (i >= 0) & (t - D["t"][np.maximum(i, 0)] < tine_min * 60)
    a = np.flatnonzero(j >= 0)
    o[np.ix_(bun, a)] = np.where(D["ok"], D[camp], 0)[i[bun]][:, j[a]]
    return o


def model(cale_multime, cale, **meta) -> dict:
    """Modelul stratului 3, de sine stătător: partea proprie a mulțimii, înghețată, plus rețeta. Se scrie ca orice creier (`retea.salveaza`); îl citesc și ieșirea, și plasa."""
    P = R.incarca(cale_multime)
    Cr = R.creier("iesirea", "hotarare", {"multime": P["parti"]["propriu"]}, reteta={"greutati": GREUTATI, "taie": TAIE}, multime_din=P["meta"].get("pasi"), **meta)
    R.salveaza(cale, Cr)
    return Cr


def protocol(cale=None) -> dict:
    """Protocolul sigilat al probei pe iulie–septembrie (`protocol_iulie.json`, lângă acest fișier)."""
    return json.loads(Path(cale or Path(__file__).with_name("protocol_iulie.json")).read_text(encoding="utf-8"))
