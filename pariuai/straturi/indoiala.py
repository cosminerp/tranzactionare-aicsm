"""Îndoiala: o rețea separată, care nu spune încotro merge piața, ci cât merită crezute legăturile acum. Învață din greșelile lor: când au dreptate și când nu.

Ce intră: situația clipei (ca la legături), cât de tare trage fiecare legătură și cât de sigură e, cât se înțeleg simțurile între ele și câte au ceva de spus, cât au avut dreptate legăturile în
ultimele 7 și 30 de zile. Ce iese, pe fiecare orizont: încrederea q, între 0 și 1, și abaterea, socotită din nou.
    media de la capătul stratului 2 = q · media legăturii;  semnul nu se schimbă niciodată, iar tăria numai scade
Învață din 1.07–14.10.2026, din ce au spus modelele feliilor (`<legătura>_x`: nu au văzut rândul), tot pe felii de timp, cu aceeași mașină ca legăturile (`legatura.invata_pe_felii`)."""
from __future__ import annotations

import numpy as np

from . import comun as C, examen as E, invatare as L, legatura as G, retea as R

ID = "indoiala"
GENE = {**G.GENE, "straturi": [12, 6], "straturi_ls": [12, 6], "strange": 2.0}
TOATE = list(range(C.H))


def intrari(t, clasa, s, beta, sf, S, leg, drept=None, spread=None):
    """(X [n, d], nume, grup, nume pe românește). S = ce au spus simțurile [6, n, 5]; leg = {"m", "ls", "ok"} [n, 5]: ce au spus legăturile, fiecare la orizonturile ei; drept [n, 1, 5, 2]:
    cât au avut dreptate (`legatura.dreptate_la`). Aceeași funcție la istoric și pe viu."""
    n = len(s)
    X, nume, grup, om = G.intrari("legatura_scurta", t, clasa, s, beta, sf, S, None, spread)
    q = [i for i, g in enumerate(grup) if g in ("clipa", "ora", "clasa")]      # situația comună, fără părerile simțurilor
    col = [(nume[i], grup[i], om[i], X[:, i]) for i in q]
    ok, m = leg["ok"] != 0, np.where(leg["ok"] != 0, leg["m"], 0.0)
    cat = {5: "5 minute", 15: "15 minute", 60: "o oră", 240: "4 ore", 1440: "o zi"}
    so = S["ok"] != 0
    sm = np.where(so, S["m"], 0.0)
    for j, x in enumerate(C.ORIZONTURI):
        tot = np.abs(sm[:, :, j]).sum(0)
        for a, b, v in (("tare", "cât de tare trage legătura", np.minimum(np.abs(m[:, j]) / G.UNITATE_M, 5)), ("abat", "cât de agitată crede că va fi piața", np.where(ok[:, j], leg["ls"][:, j], np.nan)),
                        ("acord", "cât se înțeleg simțurile între ele", np.where(tot > 0, np.abs(sm[:, :, j].sum(0)) / np.maximum(tot, 1e-9), 0)), ("cate", "câte simțuri au ceva de spus", so[:, :, j].sum(0))):
            col.append((f"{a}{x}", "legaturi", f"{b}, pentru {cat[x]}", v))
        for k, w in enumerate(G.ZILE_DREPTATE):
            col.append((f"drept{w}_{x}", "dreptate", f"cât a avut dreptate legătura în ultimele {'7' if w == 7 else str(w) + ' de'} zile, pentru {cat[x]}", np.full(n, np.nan) if drept is None else drept[:, 0, j, k]))
    return np.stack([np.asarray(c[3], "f4") for c in col], 1), [c[0] for c in col], [c[1] for c in col], [c[2] for c in col]


def _impreuna(iesiri: dict, n) -> dict:
    """Ce spun cele două legături, puse la un loc: fiecare la orizonturile ei."""
    o = {"m": np.zeros((n, C.H), "f4"), "ls": np.zeros((n, C.H), "f4"), "ok": np.zeros((n, C.H), bool)}
    for leg, h in C.LEGATURI.items():
        if leg in iesiri:
            for c in o:
                o[c][:, list(h)] = np.asarray(iesiri[leg][c])[:, list(h)]
    return o


def calculeaza(Cr, X, leg) -> dict:
    """{"m", "ls", "ok", "incredere"} [n, 5]: capătul stratului 2."""
    P = Cr["parti"]["incredere"]
    m, ls, ok, _ = G.aplica(P, X, {"m": leg["m"][None], "ok": leg["ok"][None]}, G._prag)
    q = np.clip(P["a"] * G._prag(R.brut(P, X)[:, :C.H])[0], 0, 1)
    return {"m": np.where(ok, m, 0).astype("f4"), "ls": np.where(ok, ls, 0).astype("f4"), "ok": ok, "incredere": np.where(ok, q, 0).astype("f4")}


def indoiala(dosar_tinte, dosar_iesiri, clasa, gene=None, spread=None, model=None, scrie=True, zar=0, cost_pb=E.COST_PB, incercari=1, spune=print, perioade=("alegere",), pana_la=C.T_PROBA, dosar_scris=None, **meta) -> dict:
    """Învață îndoiala după ce amândouă legăturile și-au scris ieșirile (`legatura.legatura`). Examenul: capătul stratului 2 față de legătura singură. Scrie ca legăturile: `indoiala` de la 15.10
    încolo, `indoiala_x` pe 1.07–14.10."""
    gn = {**GENE, **(gene or {})}
    D0 = G.pregateste("legatura_scurta", dosar_tinte, dosar_iesiri, clasa, C.T_ALEGERE, pana_la)      # aceleași păreri, fără media lor, ca la legături
    T, S = D0["T"], D0["S"]
    del D0
    n, t = len(T["t"]), T["t"]
    ie = {}
    for leg in C.LEGATURI:
        x = [C.citeste_iesiri(dosar_iesiri, leg + c, C.T_ALEGERE, pana_la) for c in ("_x", "")]
        x = {c: np.concatenate([v[c] for v in x]) for c in ("t", "piata", "m", "ls", "ok")}
        if len(x["t"]):
            ie[leg] = E.potriveste(T, x)
    if not ie:
        raise ValueError("legăturile nu au scris încă nimic")
    leg = _impreuna(ie, n)
    tabel = G.tabel_dreptate({**T, "clasa": np.asarray(clasa)[T["piata"]]}, {"m": leg["m"][None], "ok": leg["ok"][None]})
    X, nume, grup, om = intrari(t, np.asarray(clasa)[T["piata"]], T["s"], T["beta"], T["sf"], S, leg, G.dreptate_la(t, tabel), None if spread is None else np.asarray(spread, float)[T["piata"]])
    y = (T["r0"] / np.where(T["s"] > 0, T["s"], np.nan)).astype("f4")
    A = G.invata_pe_felii(X, y, t, T["piata"], leg["m"][None], leg["ok"][None], TOATE, [list(range(len(nume)))], gn, G._prag, zar=zar, spune=spune)
    P = A["parte"]
    P.update({"intrari": nume, "grup": grup, "om": om, "iesiri": [f"incredere{x}" for x in C.ORIZONTURI] + [f"ls{x}" for x in C.ORIZONTURI]})
    Cr = R.creier(ID, "indoiala", {"incredere": P}, gene=gn, de_la=int(t[0]), zile=len(np.unique(t[:len(A["m"])] // C.ZI)), pasi=A["pasi"], calibrare=A["calibrare"], incercari=int(incercari), zar=int(zar), **meta)
    n1 = len(A["m"])
    O = {"t": t, "piata": T["piata"], **calculeaza(Cr, X, leg)}
    ok = np.isfinite(A["m"]) & np.isfinite(A["ls"]) & (leg["ok"][:n1] != 0)
    O["m"][:n1], O["ls"][:n1], O["ok"][:n1] = np.where(ok, A["m"], 0), np.where(ok, A["ls"], 0), ok
    ex = {}
    for p in perioade:
        a, b = np.searchsorted(t, C.PERIOADE[p])
        if b - a >= 1000:
            Tq = {k: v[a:b] if k != "orizonturi" else v for k, v in T.items()}
            cost = cost_pb if np.ndim(cost_pb) == 0 else np.asarray(cost_pb)[Tq["piata"]]
            Oq, Lq = {k: v[a:b] for k, v in O.items()}, {"t": Tq["t"], "piata": Tq["piata"], **{k: v[a:b] for k, v in leg.items()}}
            ex[p] = {"ea": E.examineaza(Tq, Oq, clasa, cost, zar=zar), "fata_de": {"legătura singură": E.compara(Tq, Oq, Lq, cost)}}
            if spune:
                spune(E.raport(ex[p]["ea"], f"{ID}, {p}"))
                spune("  față de legătura singură: " + "; ".join(f"{o} min: scor {v['scor'][0]:+.2f} (t {v['scor'][1]:.1f})" for o, v in ex[p]["fata_de"]["legătura singură"].items()))
    Cr["meta"]["examen"] = ex
    if scrie:
        for nm, q, vazut in ((ID + "_x", slice(0, n1), None), (ID, slice(n1, n), C.T_HOTARARE)):
            if n > n1 or vazut is None:
                C.scrie_iesiri(dosar_scris or dosar_iesiri, nm, **{k: O[k][q] for k in ("t", "piata", "m", "ls", "ok")}, invatat_pana=t[q] if vazut is None else vazut, incrucisat=vazut is None, incercari=int(incercari))
        if model is not None:
            R.salveaza(model, Cr)
    return {"creier": Cr, "iesiri": O, "examen": ex, "pasi": A["pasi"], "tabel": tabel, "legaturi": leg, "S": S, "T": T}


def pas(modele: dict, S: dict, leg: dict, c):
    """Un minut: S = simțurile [6, M, 5]; leg = ce a întors `legatura.pas`; c = clipa (și, dacă este, `c.dreptate_legaturi`, tabelul strâns din ieșirile vii ale legăturilor).
    → {"m", "ls", "ok", "incredere" [M, 5], "X"}: capătul stratului 2. Fără modelul ei: legăturile, cu încrederea 1. Pe viu o cheamă `legatura.pas`."""
    L2 = _impreuna(leg, len(c.s))
    if ID not in modele:
        return {**L2, "incredere": L2["ok"].astype("f4")}
    tab = getattr(c, "dreptate_legaturi", None)
    dr = None if tab is None else np.repeat(G.dreptate_la([c.t], tab), len(c.s), 0)
    X, nume, _, _ = intrari(c.t, c.clasa, c.s, c.beta, c.sf, S, L2, dr, getattr(c, "spread", None))
    if nume != modele[ID]["parti"]["incredere"]["intrari"]:
        raise ValueError("îndoiala a fost făcută pentru alte intrări")
    return {**calculeaza(modele[ID], X, L2), "X": X}
