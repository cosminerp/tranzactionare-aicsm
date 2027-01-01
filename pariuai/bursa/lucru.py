"""O seară de lucru a contului „Bursa”: aduce prețurile, trece contul prin zilele încheiate de la ultima socoteală, hotărăște ce ține mâine și scrie starea pentru ecran."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from ..dirijor.unelte import cate
from . import calcul as C, cont as K, echipa as Ec, yahoo as Y
from .fonduri import CLASE, CONTEXT, FONDURI, NUME_CLASE, TOATE

MARIMI = Path(__file__).with_name("marimi.json")
LUCRU = 200                                                  # câte zile din urmă se trec prin rețele: poziția ține minte circa 60


class Lipsa(Exception):
    """Prețurile nu sunt încă toate; se reia mai târziu."""


def panou(brut: dict, pana_la: str):
    """Toate fondurile pe zilele bursei (ale SPY), până la ultima încheiată."""
    zile = [z for z in brut["SPY"]["zile"] if z <= pana_la]
    k, P = {z: i for i, z in enumerate(zile)}, [p for p in FONDURI]
    M = {x: np.full((len(zile), len(P)), np.nan) for x in "ohlcav"}
    cx = {}
    for s in (*P, *CONTEXT):
        d = brut.get(s)
        if d is None:
            cx.update({s: np.full(len(zile), np.nan)} if s in CONTEXT else {})
            continue
        i = np.array([k.get(z, -1) for z in d["zile"]])
        ok = i >= 0
        if s in CONTEXT:
            x = np.full(len(zile), np.nan)
            x[i[ok]] = d["a"][ok]
            cx[s] = C.curata(np.where(x > 0, x, np.nan)[:, None])[:, 0]
        else:
            for x in "ohlcav":
                M[x][i[ok], P.index(s)] = d[x][ok]
    a = C.curata(np.where(M["a"] > 0, M["a"], np.nan))
    f = a / M["c"]
    return P, zile, a, M["o"] * f, M["h"] * f, M["l"] * f, M["c"] * M["v"], cx


def parti(m: dict, R: list | None, marimi: dict):
    """W[t, j] = partea din cont cerută la închiderea zilei t, cu semn; plus ce spun trendul și rețeaua, fiecare."""
    n, sc, SR, SN = len(m["a"]), C.scala(m), C.trend(m), np.zeros(m["a"].shape)
    if marimi["retea"] and R:
        X, zi, pi = C.intrari(m, np.arange(max(0, n - LUCRU), n))
        SN[zi, pi] = C.raspunde(R, X)
    return C.netezeste((SR * marimi["trend"] + SN * marimi["retea"]) * sc, m["are"]), SR, SN


def _pct(x):
    return None if not np.isfinite(x) else round(100 * float(np.expm1(x)), 1)


def ecran(S: dict, m: dict, SR, SN, acum: float, urmatoarea: float, text: str, regula: str, folosit: dict, echipa: dict) -> dict:
    """Starea pentru pagină, toată din cont și din prețuri."""
    lp, P, t = np.log(pd.DataFrame(m["a"]).ffill(limit=5).to_numpy()), m["P"], len(m["a"]) - 1
    col, z0 = {p: j for j, p in enumerate(P)}, S["zile"][-1] if S["zile"] else None
    misc = lambda p, h: _pct(lp[t, col[p]] - lp[t - h, col[p]])

    def rand(p, x):
        j, c = col[p], FONDURI[p]
        return {"fond": p, "nume": c[1], "clasa": c[0], "sens": "LONG" if x["usd"] > 0 else "SHORT", "usd": round(abs(x["usd"]), 2), "net": round(x["castig"], 2), "de_la": x["de_la"], "luni3": misc(p, 63), "an": misc(p, 252),
                **({"trend": round(float(SR[t, j]), 2)} if folosit["trend"] else {}), **({"retea": round(float(SN[t, j]), 2)} if folosit["retea"] else {})}
    poz = sorted((rand(p, x) for p, x in S["pozitii"].items()), key=lambda r: -r["usd"])
    inchis = {}
    for x in S["tranzactii"]:
        inchis[FONDURI[x["fond"]][0]] = inchis.get(FONDURI[x["fond"]][0], 0.0) + x.get("castig", 0.0)
    clase = [{"id": c, "nume": NUME_CLASE[c], "long_usd": round(sum(r["usd"] for r in poz if r["clasa"] == c and r["sens"] == "LONG")), "short_usd": round(sum(r["usd"] for r in poz if r["clasa"] == c and r["sens"] == "SHORT")),
              "net": round(sum(r["net"] for r in poz if r["clasa"] == c) + inchis.get(c, 0.0), 2)} for c in CLASE]
    ziua = lambda x: {"fond": x["fond"], "nume": FONDURI[x["fond"]][1], "zi": x["zi"], "din": x["din"], "in": x["in"], **({"castig": x["castig"]} if "castig" in x else {})}
    st, v = S["start"]["usd"], S["valoare"]
    return {"versiune": 1, "scris_la": int(acum), "stare": "merge", "text": text, "simulare": True, "regula": regula, "echipa": echipa, "zi": S["zi"], "start": S["start"], "urmatoarea_la": int(urmatoarea),
            "cont": {"valoare": round(v, 2), "net_total": round(v - st, 2), "net_total_pct": round(100 * (v / st - 1), 2), "net_azi": round(v - (S["zile"][-2]["valoare"] if len(S["zile"]) > 1 else st), 2) if z0 else 0.0, "scadere_pct": round(100 * (1 - v / S["varf"]), 2),
                     "levier": round(sum(r["usd"] for r in poz) / v, 2) if v > 0 else 0.0, "pozitii": len(poz), "cost": round(S["total"]["cost"], 2), "dobanda": round(S["total"]["dobanda"], 2), "tranzactii": S["total"]["tranzactii"]},
            "clase": clase, "pozitii": poz, "ordine": [{"fond": p, "nume": FONDURI[p][1], "din": round(S["pozitii"].get(p, {"usd": 0.0})["usd"]), "in": round(u)} for p, u in sorted(S["ordine"].items(), key=lambda x: -abs(x[1] - S["pozitii"].get(x[0], {"usd": 0.0})["usd"]))],
            "curba": [[S["start"]["zi"], st], *([x["zi"], x["valoare"]] for x in S["zile"])][-800:], "tranzactii": [ziua(x) for x in S["tranzactii"][::-1][:60]]}


def seara(dosar, acum=None, aduce=Y.aduce, urmatoarea=None, oprire=lambda: False, noteaza=print) -> dict:
    """Întoarce starea scrisă. Ridică `Lipsa` sau `Refuzat` când nu sunt prețuri; contul rămâne neatins."""
    dosar, acum = Path(dosar), time.time() if acum is None else acum
    dosar.mkdir(parents=True, exist_ok=True)
    brut = aduce(TOATE, noteaza=noteaza, oprire=oprire)
    if "SPY" not in brut:
        raise Lipsa("fără SPY")
    zi = Y.ultima_incheiata(brut["SPY"], acum)
    proaspete = sum(p in brut and zi in brut[p]["zile"][-3:] for p in FONDURI)
    if zi is None or proaspete < .9 * len(FONDURI):
        raise Lipsa(f"au prețul zilei {zi} numai {proaspete} din {len(FONDURI)} de fonduri")
    P, zile, *x, cx = panou(brut, zi)
    m = C.masa(P, *x, cx)
    m["zile"], m["_ieri"] = zile, pd.DataFrame(m["a"]).ffill(limit=5).to_numpy()
    marimi = json.loads(MARIMI.read_text("utf-8"))
    W, SR, SN = parti(m, Ec.citeste(dosar) if marimi["retea"] else None, marimi)
    vol = {p: float(np.nan_to_num(m["volum"][-1, j])) for j, p in enumerate(P)}
    S = K.citeste(dosar / "cont.json")
    if S is None:
        if (dosar / "cont.json").exists():
            raise Lipsa("cont.json nu se poate citi; nu pornesc altul peste el")
        S = K.nou(zi)
        K.hotaraste(S, {P[j]: float(W[-1, j]) for j in np.flatnonzero(W[-1])}, vol)
        text = "Abia a pornit: la următoarea deschidere a bursei americane intră în primele poziții."
    else:
        de = [t for t, z in enumerate(zile) if z > S["zi"]]
        if de and de[0] < len(zile) - LUCRU + 60:
            raise Lipsa("contul n-a mai fost socotit de prea multă vreme")
        K.zile_din_masa(m, de, W, S)
        z = S["zile"][-1] if S["zile"] else None
        text = "Abia a pornit: la următoarea deschidere a bursei americane intră în primele poziții." if z is None else f"Ține {cate(len(S['pozitii']), 'un fond', 'fonduri')}."
    K.scrie(dosar / "cont.json", S, pastreaza=True)
    e = ecran(S, m, SR, SN, acum, urmatoarea or acum + 86400, text, str(marimi.get("spune") or ""), marimi, Ec.starea(dosar, acum))
    Ec._scrie(dosar / "stare.json", json.dumps(e, ensure_ascii=False, allow_nan=False).encode("utf-8"))
    I = Ec.istoricul(dosar / "istoric.npz")                  # din el învață rețelele noi; fără el, contul merge la fel, numai că nu mai învață
    if I is not None and I["SPY"]["zile"][-1] < zi:
        Ec.scrie_istoricul(dosar / "istoric.npz", Ec.lipeste(I, _pana_la(brut, zi)))
    return e


def _pana_la(brut: dict, zi: str) -> dict:
    """Fără bara zilei neîncheiate."""
    o = {}
    for p, d in brut.items():
        n = sum(z <= zi for z in d["zile"])
        if n:
            o[p] = {"zile": d["zile"][:n], **{k: d[k][:n] for k in "ohlcav"}}
    return o


def lectia(dosar, acum=None, oprire=lambda: False, pasi=None) -> dict | None:
    """Învață o rețea nouă din tot istoricul și o pune în echipă. Întoarce rândul ei sau None dacă a fost oprită ori nu are din ce învăța."""
    from . import invata
    dosar, acum = Path(dosar), time.time() if acum is None else acum
    I = Ec.istoricul(dosar / "istoric.npz")
    if I is None or len(I["SPY"]["zile"]) < 1500:
        return None
    P, zile, *x, cx = panou(I, I["SPY"]["zile"][-1])
    e = invata.exemple(C.masa(P, *x, cx))
    r = invata.invata(e, Ec.SAMANTA + Ec.urmatoarea(dosar), pasi or invata.PASI, oprire)
    if r is None:
        return None
    rand = Ec.adauga(dosar, r, zile[-1], acum)
    try:                                                     # ecranul vede echipa de azi fără să aștepte seara
        s = json.loads((dosar / "stare.json").read_text("utf-8"))
        s["echipa"] = Ec.starea(dosar, acum)
        la = (dosar / "stare.json").stat().st_mtime
        Ec._scrie(dosar / "stare.json", json.dumps(s, ensure_ascii=False, allow_nan=False).encode("utf-8"))
        os.utime(dosar / "stare.json", (la, la))             # paznicul știe după ora fișierului când s-a făcut ultima seară
    except (OSError, ValueError):
        pass
    return rand
