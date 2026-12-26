"""Paza, în procesul viu: un model pus noaptea trecută, care pe viu spune prostii, pleacă singur, iar părintele se întoarce, fără repornire.

Prostii = o oră la rând (patru sferturi): aceeași părere la toate piețele; aceeași părere mereu, deși intrările se schimbă; păreri de zece ori mai mari decât i-au fost măsurate la punere; sau erori.
A patra regulă, scorul clar mai prost decât al părintelui după 7 zile vii, o judecă noaptea (`lucru.s_veghe`), din aceleași intrări păstrate; tot cu `intoarce` de aici.

`noapte/pusi.json`: {creierul: {"nr", "sha", "la", "parinte": fișierul din `noapte/rezerva` sau null, "parinte_sha", "rms": [5] cât de mari sunt de obicei părerile lui}}, scris când e pus un model.
`noapte/intoarceri.json`: [{"t", "creier", "sha", "motiv"}], citit de noaptea următoare, care scrie motivul în arbore."""
from __future__ import annotations

import time
from collections import deque
from pathlib import Path

import numpy as np

from .. import comun as K
from .unelte import citeste, copiaza, inlocuieste, scrie

LA_RAND, DE_ORI, MINIM_PIETE = 4, 10.0, 20
PODEA = 1e-3                                                 # sub atâtea abateri, „de zece ori mai mare” nu înseamnă nimic


def intoarce(dosar, id_, motiv, acum=time.time) -> bool:
    """Părintele înapoi pe viu. dosar = date/straturi. → False dacă modelul acela nu mai e cel pus."""
    N = Path(dosar) / "noapte"
    P = citeste(N / "pusi.json", {})
    p = P.pop(id_, None)
    if p is None:
        return False
    f, r = Path(dosar) / "modele" / f"{id_}.npz", p.get("parinte") and N / p["parinte"]
    if r and r.is_file():
        copiaza(r, f)
    elif f.exists():                                         # primul din linia lui: nu are cine să se întoarcă
        (N / "rezerva").mkdir(parents=True, exist_ok=True)
        inlocuieste(f, N / "rezerva" / f"{id_}-intors.npz")
    scrie(N / "intoarceri.json", [*(citeste(N / "intoarceri.json") or []), {"t": int(acum()), "creier": id_, "sha": p["sha"], "motiv": motiv}][-200:])
    scrie(N / "pusi.json", P)
    return True


class Paza:
    def __init__(self, dosar, noteaza=print):
        self.d, self.noteaza, self.semn, self.P, self.V = Path(dosar), noteaza, None, {}, {}

    def _pusi(self):
        f = self.d / "noapte" / "pusi.json"
        try:
            st = f.stat()
        except OSError:
            return {}
        if self.semn != (st.st_mtime_ns, st.st_size):
            self.semn, self.P = (st.st_mtime_ns, st.st_size), citeste(f, {})
        return self.P

    def vezi(self, t, trecere, E):
        """Chemată după fiecare minut; se uită din sfert în sfert de oră."""
        if t % K.PAS_S:
            return
        try:
            for id_, p in list(self._pusi().items()):
                cr = next((c for c in trecere.toate if c.id == id_), None)
                if cr is not None and cr.sha == p.get("sha"):
                    self._unul(id_, p, cr, E)
        except Exception as e:  # noqa: BLE001 — paza nu are voie să strice minutul
            self.noteaza(f"paza creierelor noi: {type(e).__name__}: {str(e)[:160]}")

    def _unul(self, id_, p, cr, E):
        v = self.V.get(id_)
        if v is None or v["sha"] != cr.sha:
            v = self.V[id_] = {"sha": cr.sha, "rele": deque(maxlen=LA_RAND), "m": None, "X": None}
        d = {"m": E["S"]["m"][K.SIMTURI.index(id_)], "ok": E["S"]["ok"][K.SIMTURI.index(id_)]} if id_ in K.SIMTURI else E["L"].get(id_)
        rau = ""
        if cr.stare == "eroare":
            rau = f"dă eroare: {cr.text}"
        elif d is not None:
            m, ok, X = np.asarray(d["m"], "f8"), np.asarray(d["ok"]) != 0, None if cr.X is None else np.nan_to_num(np.asarray(cr.X, "f4"))
            H = [h for h in range(K.H) if ok[:, h].sum() >= MINIM_PIETE]
            if not H:
                return                                       # fără date acum: nu e vina lui
            rms, imp = ([float(f(m[ok[:, h], h])) for h in H] for f in (lambda x: np.sqrt((x ** 2).mean()), np.std))
            mari = [r / max(float(p["rms"][h]), PODEA) for h, r in zip(H, rms) if p.get("rms")]
            y = np.where(ok, m, np.nan)
            if max(imp) < 1e-7:
                rau = "aceeași părere la toate piețele"
            elif v["m"] is not None and X is not None and v["X"] is not None and X.shape == v["X"].shape and not np.array_equal(X, v["X"]) and np.nanmax(np.abs(np.nan_to_num(y) - np.nan_to_num(v["m"]))) < 1e-7:
                rau = "aceeași părere mereu, deși intrările se schimbă"
            elif mari and max(mari) > DE_ORI:
                rau = f"păreri de {max(mari):.0f} ori mai mari decât de obicei"
            v["m"], v["X"] = y, X
        v["rele"].append(rau)
        if len(v["rele"]) == LA_RAND and all(v["rele"]):
            motiv = f"pe viu, o oră la rând: {rau}"
            if intoarce(self.d, id_, motiv):
                self.noteaza(f"{cr.nume}: modelul nou a plecat, s-a întors părintele ({motiv})")
            self.V.pop(id_, None)
            self.semn = None
