"""Ce se știe la clipa t: ce primește fiecare creier în fiecare minut (vezi VIU.md). Aici nu e nicio rețea și niciun fir: barele vin din `bare_vii`, oracolul și minutul Kraken se citesc din
fișierele scrise de procesele lor. Nimic aflat după t nu se vede."""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path

import numpy as np

from ..oracol.baza import despacheteaza, eveniment
from . import comun as K
from .bare_vii import BARA, CONTRACT, MIN, N1, N5, SPOT, Bare, Cinci, Minute, pret, reface

ZI = 86400
ORACOL_ZILE = 35


# ---------- oracolul, din memorie ----------
class _Serie:
    """O serie care crește: t_aflat și valoarea. Ultimele două zile, întregi; mai în urmă, ultima cifră din fiecare cinci minute (o serie scrisă la minut, pentru o sută de monede, ar ocupa altfel
    aproape o sută de MB). La orice clipă din cinci în cinci minute răspunsul e același ca din seria întreagă."""
    DESE_S = 2 * ZI

    def __init__(self, R=()):
        self.n = len(R)
        self.t = np.array([r[0] for r in R], "i8")
        self.v = np.array([np.nan if r[2] is None else r[2] for r in R], "f8")
        self._strange()

    def _strange(self):
        """Rărește ce e vechi, aruncă ce nu mai cere nimeni și lasă loc pentru ce vine."""
        t = self.t[:self.n]
        if self.n:
            k = (t - 1) // 300
            q = (np.r_[k[1:] != k[:-1], True] | (t > t[-1] - self.DESE_S)) & (t > t[-1] - (ORACOL_ZILE + 5) * ZI)
            q[-1] = True
            t, v = t[q], self.v[:self.n][q]
        else:
            v = self.v[:0]
        gol = max(64, len(t) // 4)
        self.n, self.t, self.v = len(t), np.concatenate([t, np.zeros(gol, "i8")]), np.concatenate([v, np.zeros(gol)])

    def adauga(self, t, v):
        if self.n and t <= self.t[self.n - 1]:
            return
        if self.n == len(self.t):
            self._strange()
        self.t[self.n], self.v[self.n], self.n = t, np.nan if v is None else v, self.n + 1

    def la(self, t, cel_mult_s=None):
        i = int(np.searchsorted(self.t[:self.n], t, "right")) - 1
        return None if i < 0 or (cel_mult_s is not None and t - self.t[i] > cel_mult_s) or not np.isfinite(self.v[i]) else float(self.v[i])


class OracolViu:
    """Seriile cerute de simțuri, ținute în memorie: prima cerere aduce istoria din `oracol.db`, apoi vin numai rândurile noi, o dată pe minut, dintr-o singură întrebare."""

    def __init__(self, dosar, monede):
        self.cale, self.monede = Path(dosar) / "oracol.db", list(monede)
        self.S: dict = {}                                    # (serie, piață) -> _Serie
        self.k: dict = {}                                    # numărul din bază -> cheia
        self.nume: dict = {}                                 # cheia -> numărul din bază, pentru toate seriile
        self.E, self.E_id, self.E_zile = [], None, 8
        self.t = self.t_citit = 0
        self.inceput, self.eroare = None, None

    def _c(self):
        c = sqlite3.connect(self.cale.resolve().as_uri() + "?mode=ro", uri=True, timeout=3, isolation_level=None)
        c.execute("PRAGMA query_only=1")
        return c

    def la_zi(self, t):
        """Ce s-a aflat până la t. O bază lipsă sau ocupată = se merge cu ce se știa."""
        self.t = int(t)
        if not self.cale.is_file():
            self.eroare = "colectorul nu a scris încă nimic"
            return
        try:
            with closing(self._c()) as c:
                self.nume = {(s, p): k for k, s, p in c.execute("SELECT k, serie, piata FROM nume")}
                if self.inceput is None:
                    a, b = c.execute("SELECT MIN(zi) FROM pachete").fetchone()[0], c.execute("SELECT MIN(t_aflat) FROM cifre").fetchone()[0]
                    self.inceput = a * ZI if a is not None else b
                if self.k:
                    for k, ta, v in c.execute("SELECT k, t_aflat, valoare FROM cifre WHERE t_aflat > ? AND t_aflat <= ? ORDER BY t_aflat", (self.t_citit - 120, self.t)):      # cu două minute în urmă: un lot scris târziu
                        if k in self.k:
                            self.S[self.k[k]].adauga(ta, v)
                self.t_citit = self.t
                if self.E_id is not None:
                    self._evenimente(c)
            self.eroare = None
        except sqlite3.Error as e:
            self.eroare = f"{type(e).__name__}: {str(e)[:120]}"

    def _evenimente(self, c):
        q = "SELECT id, t_produs, t_aflat, sursa, fel, piete, sens, tarie, titlu, date FROM evenimente WHERE "
        R = c.execute(q + "id > ? ORDER BY id", (self.E_id,)) if self.E_id else c.execute(q + "t_aflat >= ? ORDER BY id", (self.t - self.E_zile * ZI,))
        noi = [eveniment(r) for r in R]
        if noi:
            self.E_id = noi[-1]["id"]
            self.E = sorted((e for e in self.E + noi if e["t_aflat"] >= self.t - self.E_zile * ZI), key=lambda e: (e["t_aflat"], e["id"]))

    def _ia(self, serie, piata):
        s = self.S.get((serie, piata))
        if s is not None:
            return s
        k = self.nume.get((serie, piata))
        if k is None:
            return None
        try:
            with closing(self._c()) as c:
                c.execute("BEGIN")
                de = self.t - ORACOL_ZILE * ZI
                P = c.execute("SELECT date FROM pachete WHERE k=? AND zi >= ? ORDER BY zi", (k, de // ZI)).fetchall()
                R = [r for (x,) in P for r in despacheteaza(x)] + c.execute("SELECT t_aflat, t_produs, valoare FROM cifre WHERE k=? ORDER BY t_aflat", (k,)).fetchall()
        except sqlite3.Error as e:
            self.eroare = f"{type(e).__name__}: {str(e)[:120]}"
            return None
        self.S[serie, piata] = s = _Serie(R)
        self.k[k] = (serie, piata)
        return s

    # ---------- pentru simțuri ----------
    def la(self, serie, piata, cel_mult_s=None, inapoi_s=0):
        s = self._ia(serie, piata)
        return None if s is None else s.la(self.t - inapoi_s, cel_mult_s)

    def vector(self, serie, cel_mult_s=None, inapoi_s=0):
        return np.array([np.nan if (v := self.la(serie, m, cel_mult_s, inapoi_s)) is None else v for m in self.monede])

    def serie(self, serie, piata, ore=24):
        s = self._ia(serie, piata)
        if s is None:
            return np.zeros(0, "i8"), np.zeros(0)
        a, b = np.searchsorted(s.t[:s.n], [self.t - int(ore * 3600), self.t], "right")
        return s.t[a:b].copy(), s.v[a:b].copy()

    def evenimente(self, ore=24, feluri=None):
        """Ce s-a aflat în ultimele `ore`, cele mai noi la urmă."""
        if self.E_id is None or ore * 3600 > self.E_zile * ZI:
            self.E, self.E_id, self.E_zile = [], 0, max(self.E_zile, int(ore // 24) + 1)
            try:
                if self.cale.is_file():
                    with closing(self._c()) as c:
                        self._evenimente(c)
            except sqlite3.Error as e:
                self.eroare = f"{type(e).__name__}: {str(e)[:120]}"
        return [e for e in self.E if self.t - ore * 3600 <= e["t_aflat"] <= self.t and (feluri is None or e["fel"] in feluri)]

    @property
    def zile(self) -> float:
        return 0.0 if self.inceput is None else max(0.0, (self.t - self.inceput) / ZI)


# ---------- minutul Kraken ----------
class OrdineVii:
    """Cele 89 de intrări pe care le strânge contul curajos (`date/curajos/ordine_minut.npz`, scris la începutul fiecărui minut), puse pe lista de piețe a straturilor."""

    def __init__(self, dosar, simboluri):
        self.cale, self.ix = Path(dosar) / "ordine_minut.npz", {s: i for i, s in enumerate(simboluri)}
        self.M, self._semn, self.t, self.X, self.ok, self.eroare = len(simboluri), None, None, None, None, "contul curajos nu a scris încă intrările lui"

    def la(self, t):
        try:
            st = self.cale.stat()
        except OSError:
            return None
        if self._semn != (st.st_mtime_ns, st.st_size):
            try:
                with np.load(self.cale, allow_pickle=False) as z:
                    X, ok = np.full((self.M, 2, z["X"].shape[2]), np.nan, "f4"), np.zeros(self.M, bool)
                    q = [(j, self.ix[str(p)]) for j, p in enumerate(z["piete"]) if str(p) in self.ix]
                    a, b = [x[0] for x in q], [x[1] for x in q]
                    X[b], ok[b] = z["X"][a], z["ok"][a] != 0
                    self.t, self.X, self.ok = int(z["t"]), X, ok
                self._semn = st.st_mtime_ns, st.st_size
            except Exception as e:  # noqa: BLE001 — pe jumătate scris: la minutul următor
                self.eroare = f"{type(e).__name__}: {str(e)[:100]}"
                return None
        if self.t != t:
            self.eroare = "contul curajos nu a scris minutul acesta" if self.t < t else "minutul Kraken e din viitor"
            return None
        self.eroare = None
        return self.X, self.ok


# ---------- clipa ----------
def cauta_piete(cale=None) -> list:
    return K.citeste_piete(cale or Path(__file__).with_name("piete.json"))


def abateri_simple(c):
    """Până vine funcția din `simturi/bare.py`: abaterea din ultimele două zile × radical din orizont; fără factor."""
    s = pret(c.bare(577)["c"])
    with np.errstate(all="ignore"):
        r = np.diff(np.log(s), axis=0)
    n = np.isfinite(r).sum(0)
    v = np.sqrt(np.where(n >= 144, np.nansum(r ** 2, 0) / np.maximum(n, 1), np.nan))
    s = (v[:, None] * np.sqrt(np.array(K.ORIZONTURI) / 5)).astype("f4")
    return s, np.full_like(s, np.nan), np.full_like(s, np.nan)


class Clipa:
    """Ce se știa la sfârșitul minutului închis `t`. Numai pentru citit; totul se socotește la prima cerere și rămâne până la minutul următor."""

    def __init__(self, t, piete, cinci: Cinci, minute: Minute, finantare=(), oracol=None, ordine=None, abateri=None):
        self.t, self.piete, self.M, self.clasa = int(t), piete, len(piete), K.clase(piete)
        self._cinci, self._minute, self._fin, self.oracol, self.ordine = cinci, minute, finantare, oracol, ordine
        self._abateri, self._s, self._b, self._nou = abateri or abateri_simple, None, {}, None

    def bare(self, n) -> Bare:
        n = int(min(max(n, 1), N5))
        if n not in self._b:
            if self.t % BARA and self._nou is None:
                self._nou = reface(self._cinci, self._minute, self.t, N1 // 5 - 1)
            self._b[n] = Bare(self._cinci, self._minute, self.t, n, self._nou)
        return self._b[n]

    def minute(self, n) -> dict:
        n, b = int(min(max(n, 1), N1)), self.t // MIN
        return {"t": np.arange(b - n + 1, b + 1, dtype="i8") * MIN, **{x: self._minute.felie(x, b - n, b) for x in CONTRACT + SPOT}}

    @property
    def finantare(self) -> list:
        """[M] de (t [k] secunde, ore [k], rata [k]): decontările de până la t."""
        o = []
        for f in self._fin:
            f = np.asarray(f, "f8").reshape(-1, 3)
            o.append(tuple(f[(f[:, 0] <= self.t) & (f[:, 0] > self.t - 30 * ZI)].T))
        return o

    def _socoteste(self):
        if self._s is None:
            self._s = tuple(np.asarray(x, "f4") for x in self._abateri(self))
        return self._s

    s = property(lambda self: self._socoteste()[0])
    beta = property(lambda self: self._socoteste()[1])
    sf = property(lambda self: self._socoteste()[2])


# ---------- unelte ----------
def citeste_json(f):
    try:
        return json.loads(Path(f).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
