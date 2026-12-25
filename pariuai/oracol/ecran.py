"""`date/oracol/stare.json`: ce vede omul. Fără nume de variabile, fără engleză în afara titlurilor de știri; sub 150 KB."""
from __future__ import annotations

import json
import math
from collections import defaultdict

from .cititori import FELURI
from .unelte import cate, curata, fereastra_pv, ora_ro

MAXIM_OCTETI, ULTIMELE, FIERBINTI_ORE = 150_000, 60, 6


def stare_sursa(r, t, pornit_la) -> tuple[str, str]:
    """(vie | tace | cazuta | refuzata | oprita, de ce)"""
    if t < r.refuz:
        return "refuzata", "sursa nu ne lasă să o citim; mai încerc o dată pe zi"
    if t < r.pauza:
        return "tace", f"a cerut pauză până la {ora_ro(r.pauza)}"
    rabdare = max(5 * r.c.ritm_s, 300)
    if fereastra_pv(t) and not r.c.usor:
        rabdare += 1200
    if r.buna is None:
        return ("tace", "abia a pornit") if not r.rau and t - pornit_la < rabdare else ("cazuta", "nu a răspuns încă niciodată")
    if r.rau >= 3 or t - r.buna > rabdare:
        return "cazuta", f"ultima citire bună la {ora_ro(r.buna, t)}"
    return "vie", ""


def fierbinti(E: list, t: float, n: int = 12) -> list:
    """Piețele despre care s-au aflat cele mai multe și mai tari lucruri în ultimele ore, cu o propoziție."""
    P = defaultdict(list)
    for e in E:
        if 0 < len(e["piete"]) <= 5:
            for p in e["piete"]:
                P[p].append(e)
    o = []
    for p, L in P.items():
        scor = sum(((e["tarie"] or 0) + .5) * math.exp(-max(0.0, t - e["t_aflat"]) / 10800) for e in L)
        g = [(e["sens"], (e["tarie"] or 0) + .5) for e in L if e["sens"] is not None]
        fel = defaultdict(list)
        for e in L:
            fel[e["fel"]].append(e)
        parti = []
        for f, X in sorted(fel.items(), key=lambda x: -max((e["tarie"] or 0) for e in x[1])):
            scurt = max(X, key=lambda e: e["tarie"] or 0)["date"].get("pe_scurt") if len(X) == 1 else None
            unul, multe, feminin = FELURI.get(f, (f, f, False))
            parti.append(scurt or cate(len(X), unul, multe, feminin))
        text = parti[0] if len(parti) == 1 else ", ".join(parti[:3][:-1]) + " și " + parti[:3][-1] if parti else ""
        o.append((scor, {"piata": p, "nr": len(L), "sens": round(sum(s * w for s, w in g) / sum(w for _, w in g), 2) if g else None, "text": text}))
    return [x for _, x in sorted(o, key=lambda x: -x[0])[:n]]


def compune(p, t: float) -> dict:
    surse, vii = [], 0
    for r in p.randuri:
        st, de_ce = stare_sursa(r, t, p.pornit_la)
        vii += st == "vie"
        a, i = p.azi.get(r.c.id, [0, 0, 0, 0]), sorted(r.intarzieri)
        surse.append({"id": r.c.id, "nume": r.c.nume, "fel": r.c.fel, "stare": st, "ultima_la": round(r.buna, 1) if r.buna else 0, "azi": a[0], "intarziere_s": round(i[len(i) // 2], 1) if i else None,
                      "text": curata(r.text if st == "vie" else f"{de_ce}" + (f"; {r.text}" if r.text else ""), 240), "evenimente_azi": a[2], "cifre_azi": a[3], "erori_azi": a[1], "ritm_s": r.c.ritm_s,
                      "eroare": curata(r.eroare, 160) or None if st != "vie" else None})
    for nume, e in p.rele:
        surse.append({"id": nume, "nume": nume, "fel": "?", "stare": "oprita", "ultima_la": 0, "azi": 0, "intarziere_s": None, "text": "cititorul nu se poate încărca", "eroare": curata(e, 160)})
    if t - p.fierbinti[0] >= 30 or t < p.fierbinti[0]:
        p.fierbinti = (t, fierbinti(p.baza.ultimele(3000, t - FIERBINTI_ORE * 3600), t))
    ult = [{"id": e["id"], "t": e["t_aflat"], "t_produs": e["t_produs"], "sursa": e["sursa"], "fel": e["fel"], "piete": e["piete"][:12], "sens": e["sens"], "tarie": e["tarie"], "titlu": e["titlu"]} for e in p.baza.ultimele(ULTIMELE)]
    pornire = t - p.pornit_la < 90 and vii < len(surse) / 2
    intarzieri = sorted(p.tarziu)
    d = {"versiune": 1, "scris_la": round(t, 1), "stare": "pornire" if pornire else "merge" if vii else "fara_surse",
         "text": f"{cate(vii, 'sursă vie', 'surse vii', True)} din {len(surse)}", "surse": surse, "ultimele": ult,
         "azi": {"evenimente": sum(v[2] for v in p.azi.values()), "cifre": sum(v[3] for v in p.azi.values()), "surse_vii": vii, "surse_total": len(surse)}, "piete_fierbinti": p.fierbinti[1],
         "oprite": [{"nume": c.nume, "motiv": c.oprit} for c in p.opriti],      # surse care există în depozit, dar nu se citesc, și de ce
         "proces": {"pornit_la": round(p.pornit_la, 1), "procesor_pct": p.cpu_pct, "retea_ocupata_pct": p.ocupat_pct, "chemare_tarzie_s": round(intarzieri[int(.95 * len(intarzieri))], 1) if intarzieri else 0, "memorie_mb": _mem(), "baza_mb": round(p.baza.octeti() / 1048576, 1), "erori_scriere": p.erori_scriere}}
    while len(json.dumps(d, ensure_ascii=False).encode("utf-8")) > MAXIM_OCTETI and len(d["ultimele"]) > 5:
        d["ultimele"] = d["ultimele"][:len(d["ultimele"]) // 2]
    return d


def _mem():
    from .proces import memorie_mb
    return memorie_mb()
