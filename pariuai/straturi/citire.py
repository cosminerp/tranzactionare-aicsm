"""Ce spun straturile acum, pentru celelalte procese (contul curajos, Dirijorul): numai citire, din fișierul scris o dată pe minut.

    from pariuai.straturi import citire
    a = citire.acum()                       # None: nu s-a scris nimic, sau e mai vechi de 3 minute
    a.t, a.varsta_s                         # clipa (sfârșitul minutului închis) și câte secunde au trecut de la ea
    a.m, a.ls, a.ok, a.incredere            # [piețe, 5 orizonturi]: media în abateri, ln(abaterea spusă / s), are date, cât au fost crezute legăturile (0–1)
    a.s                                     # [piețe, 5]: abaterea așteptată; mișcarea așteptată în pb = m · s · 10.000
    i = a.ix["PF_FETUSD"]; a.pb(i, 15)      # (mișcarea așteptată, abaterea) în pb la 15 minute, sau None
    a.dovedit                               # True numai dacă stratul 2 a trecut examenul lui (scris în model)

`m` e deja micșorat de îndoială: `incredere` spune numai cu cât; nu se înmulțește încă o dată.
Regula: `ok` = 0 înseamnă „nu știu”, nu „zero”. Cât timp `dovedit` e False, cifrele sunt pentru umbre și pentru ecran, nu pentru bani."""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np

from .comun import ORIZONTURI, scrie_npz

VERSIUNE = 1
VECHI_S = 180
_tine: dict = {}


class Acum:
    def __init__(self, z):
        self.t, self.fel, self.dovedit = int(z["t"]), str(z["fel"]), bool(z["dovedit"])
        self.piete = [str(p) for p in z["piete"]]
        self.ix = {p: i for i, p in enumerate(self.piete)}
        self.m, self.ls, self.incredere, self.s = (np.asarray(z[x], "f4") for x in ("m", "ls", "incredere", "s"))
        self.ok = z["ok"] != 0
        self.spus_la = float(z["scris_la"])

    @property
    def varsta_s(self) -> float:
        return time.time() - self.t

    def pb(self, i, orizont):
        h = ORIZONTURI.index(orizont)
        if not self.ok[i, h] or not np.isfinite(self.s[i, h]):
            return None
        return float(1e4 * self.m[i, h] * self.s[i, h]), float(1e4 * self.s[i, h] * np.exp(self.ls[i, h]))


def _cale(dosar):
    if dosar is None:
        from ..config import DATA_DIR
        dosar = Path(DATA_DIR) / "straturi"
    return Path(dosar) / "acum.npz"


def acum(dosar=None, cel_mult_s=VECHI_S, ceas=time.time) -> Acum | None:
    f = _cale(dosar)
    try:
        st = f.stat()
        semn = (str(f), st.st_mtime_ns, st.st_size)
        if _tine.get("semn") != semn:
            with np.load(f, allow_pickle=False) as z:
                if int(z["versiune"]) != VERSIUNE:
                    return None
                _tine.update(semn=semn, a=Acum(z))
    except (OSError, ValueError, KeyError, EOFError):        # lipsește sau e chiar înlocuit: „nu știu”
        return None
    a = _tine["a"]
    return a if 0 <= ceas() - a.t + 5 <= cel_mult_s + 5 else None


def scrie(dosar, t, piete, L, s, fel="legături", dovedit=False):
    """Scris de procesul straturilor. L: {m, ls, ok, incredere} [M, 5]."""
    scrie_npz(_cale(dosar), {"versiune": VERSIUNE, "t": int(t), "scris_la": time.time(), "fel": np.array(fel), "dovedit": int(dovedit), "piete": np.array(piete), "s": np.asarray(s, "f4"), "ok": np.asarray(L["ok"], "u1"),
                             **{x: np.asarray(L[x], "f4") for x in ("m", "ls", "incredere")}})


def scrie_parere(dosar, t, piete, mu, ok, model=""):
    """`parere.npz`, lângă `acum.npz`: mișcarea așteptată a fiecărei piețe, în pb, spusă de stratul 3 (`hotarare/parere.py`); o citește contul curajos (`curajos/reteta.py`). mu > 0: sus. ok = 0 înseamnă
    „nu știu”, nu „zero”. Se scrie numai când ieșirea chiar a gândit în minutul acesta: altfel fișierul îmbătrânește, iar contul face ca înainte."""
    ok = np.asarray(ok) != 0
    ok = ok.any(1) if ok.ndim == 2 else ok                   # ieșirea dă `ok` pe orizonturi (numai la 240 de minute); contul vrea unul pe piață
    scrie_npz(_cale(dosar).with_name("parere.npz"), {"versiune": VERSIUNE, "t": int(t), "scris_la": time.time(), "model": np.array(str(model or "")[:12]), "piete": np.array(piete),
                                                     "mu": np.asarray(mu, "f4"), "ok": np.asarray(ok, "u1")})
