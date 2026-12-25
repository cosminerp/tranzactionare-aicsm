"""Hrana creierelor: ce a ieșit din fiecare braț, minut cu minut, și fișierele orare în care se păstrează.

`Socoteala` leagă fiecare intrare de ieșirile ei (primul intrat, primul ieșit) și trece câștigul la minutul, piața, partea și brațul care au umplut ordinul. O folosesc la fel și contul
curajos (pe viu), și tabelul din istoric. Fișierul unei ore: `invatare/AAAA-LL-ZZ_HH.npz` (scriere: gazda contului curajos; citire: fabrica).

Pentru gazdă, pe scurt:
    soc = Socoteala(simboluri, q_usd=1000)                                   # brațele stau cu ordine de q_usd, plafon 3 ordine pe piață, fără plafoane pe total
    soc.umplere(b, simbol, t_ms, sens, pret, cant, comision)                 # la fiecare umplere a brațului b (indicele în intrari.BRATE); sens +1 cumpărare, −1 vânzare
    soc.minut(t_s, marcaje, finantare)                                       # la fiecare început de minut: {simbol: preț de marcaj}, {simbol: finanțarea relativă pe oră}
    if soc.gata(ora_s): scrie(dosar, ora_s, fisa, X_ora, ok_ora, soc.ia(ora_s), q_usd)       # la 90 de minute după sfârșitul orei
Dacă la scriere mai erau poziții deschise din ora aceea, `soc.ia` le socotește la marcajul de acum și `final` e 0; după 26 de ore se scrie o dată încă, cu ieșirile adevărate."""
from __future__ import annotations

import os
import time
from collections import deque
from pathlib import Path

import numpy as np

from . import intrari as I

VERSIUNE = 1
K = len(I.BRATE)
ORA, ZI = 3600, 86400
DUPA_ORA_S = 5400                                            # fișierul orei H se scrie la H + 1 h + 90 min: umplerile ei au marcajul de la 30 de minute și aproape toate au ieșit
FINAL_S = 26 * ORA                                           # nicio poziție nu stă peste 24 h (ieșirea imediată), deci atunci totul e încheiat
ZILE_MAX, OCTETI_MAX = 60, 6 * 1024 ** 3


class Socoteala:
    """Rezultatul intrărilor, pe (minut, piață, parte, braț)."""

    def __init__(self, simboluri, q_usd=1000.0, brate=I.BRATE):
        self.simboluri, self.ix, self.q_usd, self.K = list(simboluri), {s: j for j, s in enumerate(simboluri)}, float(q_usd), len(brate)
        self.loturi: dict = {}                               # (piață, braț) -> coadă de [cheia minutului, parte, cantitate rămasă, preț, indicele finanțării]
        self.rez: dict = {}                                  # (minut, piață, parte, braț) -> [USD umpluți, câștig cu ieșirea reală, câștig marcat la 30 de minute]
        self.dup30: deque = deque()                          # [ora la care se marchează (ms), cheie, sens, cantitate, preț, comision]
        self.fin = np.zeros(len(self.simboluri))             # cât a plătit până acum o unitate cumpărată, USD
        self.mk = np.full(len(self.simboluri), np.nan)
        self.t_min = None

    def umplere(self, b, simbol, t_ms, sens, pret, cant, comision=0.0):
        j = self.ix[simbol]
        L = self.loturi.setdefault((j, b), deque())
        parte = 0 if sens > 0 else 1
        rest, q0 = float(cant), float(cant)
        while rest > 1e-12 and L and L[0][1] != parte:       # întâi închide ce e deschis invers, în ordinea intrării
            x = L[0]
            q = min(rest, x[2])
            s = 1 if x[1] == 0 else -1
            self.rez[x[0]][1] += s * q * (pret - x[3]) - comision * q / q0 - s * q * (self.fin[j] - x[4])
            x[2] -= q
            rest -= q
            if x[2] <= 1e-9 * q0:
                L.popleft()
        if rest * pret > 1e-6:
            c = comision * rest / q0
            cheie = (int(t_ms) // 60000 * 60, j, parte, b)
            r = self.rez.setdefault(cheie, [0.0, 0.0, 0.0])
            r[0] += rest * pret
            r[1] -= c
            L.append([cheie, parte, rest, float(pret), self.fin[j]])
            self.dup30.append((int(t_ms) + 1800000, cheie, sens, rest, float(pret), c))

    def minut(self, t_s, marcaje, finantare=None):
        """La începutul fiecărui minut. marcaje / finantare: dicționar pe simbol sau vector în ordinea piețelor (NaN = necunoscut)."""
        m = self._vector(marcaje, np.nan)
        ok = np.isfinite(m) & (m > 0)
        n = 1.0 if self.t_min is None else max((t_s - self.t_min) / 60.0, 0.0)
        self.mk = np.where(ok, m, self.mk)
        if finantare is not None:
            f = np.nan_to_num(self._vector(finantare, 0.0))
            self.fin += np.nan_to_num(self.mk) * f * n / 60.0
        self.t_min = t_s
        while self.dup30 and self.dup30[0][0] <= t_s * 1000:
            _, cheie, s, q, p, c = self.dup30.popleft()
            v = self.mk[cheie[1]]
            if cheie in self.rez:
                self.rez[cheie][2] += s * q * ((v if v == v else p) - p) - 2 * c      # comisionul intrării și încă unul la fel pentru ieșire

    def _vector(self, x, lipsa):
        if isinstance(x, dict):
            v = np.full(len(self.simboluri), lipsa)
            for s, y in x.items():
                if s in self.ix and y is not None:
                    v[self.ix[s]] = y
            return v
        return np.asarray(x, float)

    def gata(self, ora_s, final=False) -> bool:
        """Ora care începe la ora_s se poate scrie?"""
        return self.t_min is not None and self.t_min >= ora_s + ORA + (FINAL_S if final else DUPA_ORA_S)

    def ia(self, ora_s, sterge=False) -> dict:
        """{usd, rez, rez30: [60, piețe, 2, brațe] float32, deschise: numărul loturilor încă deschise}. Loturile deschise intră la marcajul de acum."""
        n = len(self.simboluri)
        o = np.zeros((3, 60, n, 2, self.K), "f4")
        a, b = int(ora_s), int(ora_s) + ORA
        for (m, j, p, k), v in self.rez.items():
            if a <= m < b:
                o[:, (m - a) // 60, j, p, k] = v
        deschise = 0
        for (j, k), L in self.loturi.items():
            for cheie, p, q, pret, f0 in L:
                if a <= cheie[0] < b:
                    s = 1 if p == 0 else -1
                    v = self.mk[j]
                    o[1, (cheie[0] - a) // 60, j, p, k] += s * q * ((v if v == v else pret) - pret) - s * q * (self.fin[j] - f0)
                    deschise += 1
        if sterge:
            tine = {x[0] for L in self.loturi.values() for x in L} | {x[1] for x in self.dup30}
            for c in [c for c in self.rez if c[0] < b and c not in tine]:
                del self.rez[c]
        return {"usd": o[0], "rez": o[1], "rez30": o[2], "deschise": deschise}

    # ---------- repornirea (JSON) ----------
    def stare(self) -> dict:
        return {"versiune": VERSIUNE, "simboluri": self.simboluri, "q_usd": self.q_usd, "t_min": self.t_min, "fin": self.fin.tolist(), "mk": [None if x != x else x for x in self.mk.tolist()],
                "loturi": [[j, b, [[list(x[0]), *x[1:]] for x in L]] for (j, b), L in self.loturi.items() if L], "rez": [[list(c), v] for c, v in self.rez.items()],
                "dup30": [[x[0], list(x[1]), *x[2:]] for x in self.dup30]}

    def reia(self, d) -> bool:
        if not d or d.get("versiune") != VERSIUNE or d["simboluri"] != self.simboluri or d["q_usd"] != self.q_usd:
            return False
        self.t_min, self.fin, self.mk = d["t_min"], np.array(d["fin"], float), np.array([np.nan if x is None else x for x in d["mk"]], float)
        self.loturi = {(j, b): deque([[tuple(x[0]), *x[1:]] for x in L]) for j, b, L in d["loturi"]}
        self.rez = {tuple(c): list(v) for c, v in d["rez"]}
        self.dup30 = deque((x[0], tuple(x[1]), *x[2:]) for x in d["dup30"])
        return True


# ---------- fișierele orare ----------
def nume_fisier(ora_s: int) -> str:
    return time.strftime("%Y-%m-%d_%H.npz", time.gmtime(int(ora_s)))


def inlocuieste(tmp, cale, incercari=20):
    """os.replace, cu răbdare pe Windows (un cititor poate ține fișierul o clipă)."""
    for n in range(incercari):
        try:
            os.replace(tmp, cale)
            return
        except PermissionError:
            if n == incercari - 1:
                raise
            time.sleep(0.1)


def scrie(dosar, ora_s, fisa, X, ok, soc, q_usd, final=None):
    """O oră încheiată. X [60, piețe, 2, D] (ce a dat `Colector.minut`; NaN sau 0 unde lipsește), ok [60, piețe] = 1 dacă în minutul acela piața a avut date bune și brațele au stat pe ea,
    soc = `Socoteala.ia(ora_s)`. Întoarce calea."""
    d = Path(dosar)
    d.mkdir(parents=True, exist_ok=True)
    cale = d / nume_fisier(ora_s)
    X = np.asarray(X, "f4")
    ok = np.asarray(ok).astype("u1") * np.isfinite(X).all((2, 3))
    M = len(fisa["simboluri"])
    if X.shape != (60, M, 2, I.D) or ok.shape != (60, M) or soc["usd"].shape != (60, M, 2, K):
        raise ValueError(f"forme greșite: X {X.shape}, ok {ok.shape}, usd {soc['usd'].shape}; aștept 60 × {M} × 2 × {I.D} și {K} brațe")
    tmp = cale.with_name(cale.name + ".tmp")
    with open(tmp, "wb") as f:
        np.savez_compressed(f, versiune=VERSIUNE, intrari=I.VERSIUNE, ora=int(ora_s), nume=np.array(I.NUME), piete=np.array(fisa["simboluri"]), brate=np.array(I.BRATE), q_usd=float(q_usd),
                            final=int(soc["deschise"] == 0 if final is None else final), deschise=int(soc["deschise"]), X=np.clip(np.nan_to_num(X), -100, 100).astype("f2"), ok=ok,
                            usd=soc["usd"].astype("f4"), rez=soc["rez"].astype("f4"), rez30=soc["rez30"].astype("f4"))
    inlocuieste(tmp, cale)
    return cale


def citeste(cale) -> dict:
    with np.load(cale, allow_pickle=False) as z:
        return {k: z[k] for k in z.files}


def verifica(cale) -> list:
    """Lista problemelor (goală = bun). Un fișier cu alte intrări sau brațe nu se amestecă cu cele de acum."""
    try:
        z = citeste(cale)
    except Exception as e:  # noqa: BLE001 — fișier rupt sau pe jumătate scris
        return [f"nu se poate citi: {type(e).__name__}: {str(e)[:100]}"]
    p = []
    lipsa = {"versiune", "intrari", "ora", "nume", "piete", "brate", "q_usd", "X", "ok", "usd", "rez", "rez30"} - set(z)
    if lipsa:
        return [f"lipsesc câmpurile {sorted(lipsa)}"]
    if int(z["versiune"]) != VERSIUNE or int(z["intrari"]) != I.VERSIUNE:
        p.append(f"altă versiune ({int(z['versiune'])}/{int(z['intrari'])})")
    if list(z["nume"]) != I.NUME:
        p.append("altă listă de intrări")
    if list(z["brate"]) != list(I.BRATE):
        p.append("alte brațe")
    M = len(z["piete"])
    for c, f in (("X", (60, M, 2, I.D)), ("ok", (60, M)), ("usd", (60, M, 2, K)), ("rez", (60, M, 2, K)), ("rez30", (60, M, 2, K))):
        if z[c].shape != f:
            p.append(f"{c} are forma {z[c].shape}, nu {f}")
        elif not np.isfinite(z[c]).all():
            p.append(f"{c} are valori lipsă")
    if int(z["ora"]) % ORA or Path(cale).name != nume_fisier(int(z["ora"])):
        p.append("ora nu se potrivește cu numele")
    return p


def _la_sorti(minut, piata, parte):
    """Un număr „la întâmplare” între 0 și 1, mereu același pentru același rând: aceleași rânduri goale intră de fiecare dată în tabel."""
    x = (np.asarray(minut, np.uint64) // np.uint64(60)) * np.uint64(2) + np.asarray(parte, np.uint64)
    x = x * np.uint64(1000003) + np.asarray(piata, np.uint64)
    x = (x ^ (x >> np.uint64(31))) * np.uint64(0x9E3779B97F4A7C15)
    x = (x ^ (x >> np.uint64(29))) * np.uint64(0xBF58476D1CE4E5B9)
    return ((x ^ (x >> np.uint64(32))) >> np.uint64(11)).astype(float) / 2 ** 53


def cifra_piata(simbol: str) -> int:
    """Numărul fix al unei piețe, din nume (nu din ordinea ei în fișier)."""
    h = 1469598103934665603
    for c in simbol.encode():
        h = (h ^ c) * 1099511628211 % 2 ** 64
    return h % 1000000007


def randuri(z: dict, rata_goale=0.02) -> dict:
    """Rândurile de învățat dintr-o oră: toate cele în care s-a umplut ceva la vreun braț (greutate 1) și o parte din cele goale (greutate 1/rata). Aceeași formă are și „sămânța”."""
    M = len(z["piete"])
    n = z["X"].shape[0]
    mi, pj, pa = np.meshgrid(int(z["ora"]) + 60 * np.arange(n), np.arange(M), np.arange(2), indexing="ij")
    cif = np.array([cifra_piata(str(s)) for s in z["piete"]])
    ok = np.repeat((z["ok"] > 0)[:, :, None], 2, 2)
    plin = (z["usd"] > 0).any(-1) & ok
    gol = ok & ~plin & (_la_sorti(mi, cif[pj], pa) < rata_goale)
    k = plin | gol
    return {"X": z["X"][k], "usd": z["usd"][k].astype("f4"), "rez": z["rez"][k].astype("f4"), "rez30": z["rez30"][k].astype("f4"), "gre": np.where(plin[k], 1.0, 1.0 / rata_goale).astype("f4"),
            "minut": mi[k].astype("i8"), "piata": np.array(z["piete"])[pj[k]], "parte": pa[k].astype("i1")}


def randuri_examen(z: dict) -> dict:
    """Pentru examen, dintr-o oră: toate piețele bune, pe ambele părți, dar numai în minutele în care s-a umplut ceva la vreun braț; în celelalte nu se câștigă și nu se pierde nimic."""
    ok = z["ok"] > 0
    mn = ((z["usd"] > 0).any((2, 3)) & ok).any(1)
    mi, pj = np.nonzero(ok & mn[:, None])
    n = len(mi)
    lat = lambda a: a[mi, pj].reshape(2 * n, -1)
    return {"X": lat(z["X"]), "usd": lat(z["usd"]).astype("f4"), "rez": lat(z["rez"]).astype("f4"), "minut": np.repeat(int(z["ora"]) + 60 * mi, 2).astype("i8"), "parte": np.tile([0, 1], n).astype("i1"),
            "piata": np.repeat(np.array(z["piete"])[pj], 2)}


def uneste(L: list) -> dict:
    return {c: np.concatenate([x[c] for x in L]) for c in L[0]} if L else {}


def tabel(dosar, de_la=0, pana_la=1 << 62, rata_goale=0.02, noteaza=lambda m: None) -> dict:
    """Toate orele bune din dosar cu de_la ≤ oră < pana_la, ca un singur tabel de rânduri."""
    L = []
    for f in sorted(Path(dosar).glob("*_[0-9][0-9].npz")):
        try:
            z = citeste(f)
            if not de_la <= int(z["ora"]) < pana_la:
                continue
        except Exception as e:  # noqa: BLE001
            noteaza(f"hrana: {f.name} nu se poate citi ({type(e).__name__})")
            continue
        p = verifica(f)
        if p:
            noteaza(f"hrana: {f.name} lăsat afară: {'; '.join(p)[:200]}")
            continue
        L.append(randuri(z, rata_goale))
    return uneste(L)


def curata(dosar, zile=ZILE_MAX, octeti=OCTETI_MAX, acum=None):
    """Șterge orele mai vechi de `zile` și, dacă dosarul tot trece de `octeti`, pe cele mai vechi. O cheamă gazda, o dată pe zi. Întoarce câte a șters."""
    F = sorted(Path(dosar).glob("*_[0-9][0-9].npz"))
    prag = nume_fisier((acum or time.time()) - zile * ZI)
    s, total = 0, sum(f.stat().st_size for f in F)
    for f in F:
        if f.name >= prag and total <= octeti:
            break
        total -= f.stat().st_size
        f.unlink(missing_ok=True)
        s += 1
    return s
