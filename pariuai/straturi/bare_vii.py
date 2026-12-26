"""Barele vii: lumânările Binance la un minut (contract și spot), adunate la 5 minute exact ca în T1 (`date_t1.aduna5`): aceleași câmpuri, aceleași unități întregi, aceleași semne pentru „lipsă”.
Așa, aceeași funcție de desfacere și aceleași intrări merg și pe istoric, și pe viu.

`Cinci` ține ultimele 31 de zile de bare obișnuite (care încep la multiplu de 5 minute), `Minute` ultimele două zile la minut. `Bare` e ce vede un simț: ultimele n bare, ultima terminată exact
la clipa cerută. La un minut care nu e multiplu de 5, ultimele două zile se refac din minute; mai în urmă rămân barele obișnuite."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

VERSIUNE = 1
MIN, BARA, ZI = 60, 300, 86400
N1, N5 = 2880, 8640                                          # cât se poate cere: două zile la minut, treizeci la 5 minute
REZERVA1, REZERVA5 = 240, 576                                # rânduri în plus, ca fereastra să nu se mute la fiecare pas
MORT, FARA = -2_000_000_000, -32768                          # „nu exista” la c și oi; „lipsă” la sc și ga
CONTRACT = ("o", "h", "l", "c", "q", "n", "b")               # lumânarea contractului: preț, volum în USD, tranzacții, volumul cumpărătorilor grăbiți
SPOT = ("sc", "sq", "sb")                                    # închiderea spotului, volumul lui, volumul cumpărătorilor grăbiți
TIPURI = {"c": ("i4", MORT), "ok": ("u1", 0), "o": ("i2", 0), "h": ("i2", 0), "l": ("i2", 0), "v": ("i2", 0), "b": ("u1", 125), "n": ("i2", 0), "s": ("i2", 0), "r1": ("i2", 0), "v1": ("u1", 50),
          "b1": ("u1", 125), "vx": ("u1", 50), "m1": ("i2", 0), "sc": ("i2", FARA), "sv": ("i2", 0), "sb": ("u1", 125), "oi": ("i4", MORT), "oi_ok": ("u1", 0), "ga": ("i2", FARA), "pr_ok": ("u1", 0),
          "ph": ("i2", 0), "pl": ("i2", 0), "pc": ("i2", 0)}
DIN_MINUTE = ("c", "ok", "o", "h", "l", "v", "b", "n", "s", "r1", "v1", "b1", "vx", "m1")
DIN_SPOT = ("sc", "sv", "sb")
RARE = ("oi", "oi_ok", "ga", "pr_ok", "ph", "pl", "pc")      # vin gata făcute la 5 minute


def q16(x, s, lo=-32767, hi=32767):
    return np.clip(np.rint(np.nan_to_num(np.asarray(x, "f8") * s, nan=0.0, posinf=hi, neginf=lo)), lo, hi)


def umple(c, dinainte=None):
    """Ultima valoare cunoscută, înainte în timp, pe coloane; `dinainte` = ce se știa înaintea primului rând."""
    i = np.where(np.isfinite(c), np.arange(len(c))[:, None], -1)
    np.maximum.accumulate(i, 0, out=i)
    y = np.take_along_axis(c, np.maximum(i, 0), 0)
    return np.where(i >= 0, y, np.nan if dinainte is None else dinainte)


def aduna5(P, dinainte=None) -> dict:
    """P [7, 5k, M]: minutele contractului (o h l c q n b), NaN = lumânare lipsă; `dinainte` [M]: ultima închidere știută înaintea lor. Aceeași socoteală ca în T1, pe toate piețele deodată.
    „_ce” = închiderile adevărate, nerotunjite (pentru raportul cu spotul)."""
    o, h, l, c, q, n, b = P
    k, M = P.shape[1] // 5, P.shape[2]
    ok = np.isfinite(c) & (c > 0)
    cf = umple(np.where(ok, c, np.nan), dinainte)
    pc = np.concatenate([np.full((1, M), np.nan) if dinainte is None else np.asarray(dinainte, "f8")[None], cf[:-1]])
    pcf = np.where(np.isfinite(pc), pc, cf)
    R = lambda x: x.reshape(k, 5, M)
    o1, h1, l1, q1, b1 = np.where(ok, o, cf), np.where(ok, h, cf), np.where(ok, l, cf), np.where(ok, q, 0.0), np.where(ok, b, 0.0)
    C, Q, B = R(cf), R(q1), R(b1)
    ce, sq, viu = C[:, 4], Q.sum(1), np.isfinite(C[:, 4])
    with np.errstate(all="ignore"):
        r1 = R(np.log(cf / pcf))
        H = np.where(np.isfinite(R(h1)), R(h1), -np.inf).max(1)
        L = np.where(np.isfinite(R(l1)), R(l1), np.inf).min(1)
        op = R(o1)[:, 0]
        d = {"c": np.where(viu, np.rint(np.log(np.where(viu, ce, 1.0)) * 1e6), MORT), "ok": R(ok).sum(1), "o": q16(np.log(op / R(pcf)[:, 0]), 1e5), "h": q16(np.log(H / ce), 5e4, 0), "l": q16(np.log(ce / L), 5e4, 0),
             "v": q16(np.log1p(sq), 200, 0), "b": q16(np.where(sq > 0, B.sum(1) / sq, .5), 250, 0, 250), "n": q16(np.log1p(R(np.where(ok, n, 0.0)).sum(1)), 50, 0),
             "s": q16(np.log1p(1e5 * np.sqrt(np.nansum(r1 ** 2, 1))), 100, 0), "r1": q16(r1[:, 4], 1e5), "v1": q16(np.where(sq > 0, Q[:, 4] / sq, .2), 250, 0, 250),
             "b1": q16(np.where(Q[:, 4] > 0, B[:, 4] / Q[:, 4], .5), 250, 0, 250), "vx": q16(np.where(sq > 0, Q.max(1) / sq, .2), 250, 0, 250), "m1": q16(np.log(C[:, 0] / op), 1e5)}
    return {"_ce": ce, **{x: v.astype(TIPURI[x][0]) for x, v in d.items()}}


def scara_spot(raport) -> float:
    """De câte ori e mai mare contractul decât spotul (1000PEPE = 1.000): puterea lui 10 cea mai apropiată."""
    r = np.nanmedian(raport) if np.isfinite(raport).any() else np.nan
    return 10.0 ** round(float(np.log10(r))) if np.isfinite(r) and r > 0 else 1.0


def aduna_spot(X, ce, scari) -> dict:
    """X [3, k, M]: barele spotului (închidere, volum, volumul cumpărătorilor grăbiți), NaN = lipsă; ce [k, M]: închiderea contractului; scari [M]."""
    scari = np.where(np.asarray(scari) > 0, scari, np.nan)   # scara încă neștiută = raportul cu spotul lipsește
    with np.errstate(all="ignore"):
        d = {"sc": np.where(np.isfinite(X[0] * scari) & np.isfinite(ce), q16(np.log(X[0] * scari / ce), 1e5), FARA), "sv": q16(np.log1p(X[1]), 200, 0), "sb": q16(np.where(X[1] > 0, X[2] / np.where(X[1] > 0, X[1], 1), .5), 250, 0, 250)}
    return {x: v.astype(TIPURI[x][0]) for x, v in d.items()}


def spot5(S, dinainte=None):
    """S [3, 5k, M]: minutele spotului → barele lui de 5 minute [3, k, M]: închiderea e ultima știută, volumele se adună. O bară fără nicio lumânare rămâne lipsă."""
    k, M = S.shape[1] // 5, S.shape[2]
    are = np.isfinite(S[0]).reshape(k, 5, M).any(1)
    c = umple(S[0], dinainte).reshape(k, 5, M)[:, 4]
    v = np.nan_to_num(S[1:]).reshape(2, k, 5, M).sum(2)
    return np.where(are, np.concatenate([c[None], v]), np.nan)


def pozitii(oi, ga) -> dict:
    """Pozițiile deschise (contracte) și raportul conturilor LONG / SHORT, [k, M], NaN = lipsă la ora aceea. Umplerea înainte se face la citire (`Cinci.pune_rare`)."""
    are = np.isfinite(oi) & (oi > 0)
    with np.errstate(all="ignore"):
        return {"oi": np.where(are, np.rint(np.log(np.where(are, oi, 1.0)) * 1e5), MORT).astype("i4"), "oi_ok": are.astype("u1"), "ga": np.where(ga > 0, q16(np.log(np.where(ga > 0, ga, 1.0)), 2000), FARA).astype("i2"),
                "_ga_ok": (ga > 0).astype("u1")}


def prima(ph, pl, pc) -> dict:
    return {"pr_ok": np.isfinite(pc).astype("u1"), **{n: q16(x, 1e5).astype("i2") for n, x in (("ph", ph), ("pl", pl), ("pc", pc))}}


def decontari(stiute, noi) -> np.ndarray:
    """Decontările [k, 3] (secunda, orele intervalului, rata) știute deja plus cele venite acum, în ordinea timpului. Aceeași decontare (același minut, aceeași rată) rămâne cum s-a aflat întâi: un răspuns
    scurt nu știe durata primului interval. Două în același minut cu rate diferite se țin amândouă: așa vine dividendul unei acțiuni, iar arhiva o folosește pe ultima."""
    a = np.concatenate([np.asarray(x, "f8").reshape(-1, 3) for x in (stiute, noi)])
    a = a[np.unique(np.stack([a[:, 0] // MIN, a[:, 2]]), axis=1, return_index=True)[1]]
    return a[np.argsort(a[:, 0], kind="stable")]


class _Fereastra:
    """Tablouri [rânduri, M] care alunecă în timp: rândul i ține pasul `baza + i`; ultimul rând plin e `cap` (exclusiv). Feliile sunt vederi, fără copiere.
    Cu `dosar`, tablourile stau chiar în fișiere (mapate în memorie), deci o repornire nu pierde nimic; cât e bun din ele spune fișa scrisă de `Pastrare`, după ce datele au ajuns pe disc."""

    def __init__(self, n, rezerva, M, campuri, dosar=None):
        self.n, self.R, self.M, self.campuri = n, n + rezerva, M, campuri      # campuri: nume -> (tip, gol)
        self.baza = self.cap = None
        self.fisiere = None if dosar is None else {x: Path(dosar) / f"{type(self).__name__.lower()}_{x}.bin" for x in campuri}
        self.A = {}
        for x, (t, g) in campuri.items():
            if self.fisiere is None:
                self.A[x] = np.full((self.R, M), g, t)
                continue
            f, octeti = self.fisiere[x], self.R * M * np.dtype(t).itemsize
            vechi = f.is_file() and f.stat().st_size == octeti
            self.A[x] = np.memmap(f, t, "r+" if vechi else "w+", shape=(self.R, M))
            if not vechi:
                self.A[x][:] = g

    def scrie_pe_disc(self):
        for a in self.A.values():
            if isinstance(a, np.memmap):
                a.flush()

    def reia(self, baza, cap):
        """După o repornire: rândurile de dinainte de `cap` sunt bune, ce e după ele se golește."""
        self.baza, self.cap = int(baza), int(cap)
        for x, (_t, g) in self.campuri.items():
            self.A[x][self.cap - self.baza:] = g

    def pana(self, cap):
        """Face loc până la pasul `cap` (exclusiv); rândurile noi sunt goale."""
        if self.cap is None or cap - self.n - self.baza >= self.R:
            for x, (_t, g) in self.campuri.items():
                self.A[x][:] = g
            self.baza, self.cap = cap - self.n, cap
            return
        if cap <= self.cap:
            return
        if cap - self.baza > self.R:                         # s-a umplut: ultimele n rânduri trec în față
            sar = cap - self.n - self.baza
            for x, (_t, g) in self.campuri.items():
                a = self.A[x]
                a[:self.R - sar] = a[sar:].copy()
                a[self.R - sar:] = g
            self.baza += sar
        self.cap = cap

    def rand(self, pas):
        """Rândurile pașilor ceruți și care dintre ei încap."""
        i = np.asarray(pas) - self.baza
        return i, (i >= 0) & (i < self.cap - self.baza)

    def felie(self, x, de_la, pana):
        """Vedere numai pentru citit pe pașii [de_la, pana); trebuie să încapă."""
        a = np.asarray(self.A[x])[de_la - self.baza:pana - self.baza]
        a.flags.writeable = False
        return a


class Minute(_Fereastra):
    """Ultimele două zile la minut. Pasul = minutul (secunda lui de început / 60)."""

    def __init__(self, M, dosar=None):
        super().__init__(N1 + 1, REZERVA1, M, {x: ("f8", np.nan) for x in CONTRACT + SPOT}, dosar)
        self.murdar: set = set()                             # barele obișnuite de refăcut: a venit ceva nou în minutele lor

    def pune(self, minute, j, campuri, V):
        """Lumânări pentru piața j. minute [k], V [len(campuri), k]. Întoarce câte au încăput."""
        i, k = self.rand(minute)
        for x, v in zip(campuri, V):
            self.A[x][i[k], j] = np.asarray(v, "f8")[k]
        self.murdar.update((np.asarray(minute)[k] // 5).tolist())
        return int(k.sum())

    def bloc(self, campuri, de_la, pana):
        return np.stack([self.A[x][de_la - self.baza:pana - self.baza] for x in campuri])

    def inchideri(self, camp, inainte_de):
        """Ultima închidere știută înaintea minutului dat, pe piață."""
        a = self.A[camp][:max(0, inainte_de - self.baza)]
        return umple(a)[-1] if len(a) else np.full(self.M, np.nan)


class Cinci(_Fereastra):
    """Barele obișnuite, 31 de zile. Pasul = secunda de început a barei / 300."""

    def __init__(self, M, dosar=None):
        super().__init__(N5 + 2, REZERVA5, M, {**TIPURI, "_ga_ok": ("u1", 0)}, dosar)      # un rând în față: bara care nu s-a încheiat, unde cad pozițiile cu ora ei de început
        self.scari = np.zeros(M)                             # de câte ori e contractul mai mare decât spotul; 0 = încă nu se știe
        self.vechi = True                                    # au venit rapoarte în rânduri mai vechi: umplerea înainte se reface peste tot

    def pune(self, pasi, d: dict, j=None):
        """Bare gata făcute: d[camp] [k, M] sau, pentru o singură piață j, [k]."""
        i, k = self.rand(pasi)
        for x, v in d.items():
            self.A[x][i[k] if j is None else (i[k], j)] = v[k]
        if "oi" in d and k.any() and i[k].min() < self.cap - self.baza - 290:
            self.vechi = True
        return int(k.sum())

    def pline(self, zile, pasul_de_azi) -> np.ndarray:
        """[M, zile]: ce parte din barele fiecărei zile UTC e știută; prima coloană = ziua lui `pasul_de_azi`, socotită numai până la el."""
        azi, o = pasul_de_azi // 288, np.zeros((self.M, zile))
        for z in range(zile):
            a, b = (azi - z) * 288, min((azi - z + 1) * 288, pasul_de_azi)
            i, k = self.rand(np.arange(a, b))
            o[:, z] = (self.A["ok"][i[k]] > 0).sum(0) / max(b - a, 1) if k.any() else b <= a
        return o

    def din_minute(self, minute: Minute, pana):
        """Reface barele în ale căror minute a venit ceva, dintre cele încheiate până la minutul `pana` și aflate cu totul în fereastra minutelor."""
        P = sorted(b for b in minute.murdar if b * 5 >= minute.baza + 1 and b * 5 + 5 <= min(pana, minute.cap))
        minute.murdar = {b for b in minute.murdar if b * 5 + 5 > pana}
        while P:                                             # pe șiruri de bare la rând: cele mai multe treceri au una singură
            n = 1
            while n < len(P) and P[n] == P[n - 1] + 1:
                n += 1
            a, b, P = P[0], P[n - 1] + 1, P[n:]
            self._reface(minute, a, b)

    def _reface(self, minute, a, b):
        m0 = a * 5
        X = minute.bloc(CONTRACT, m0, m0 + 5 * (b - a))
        are = np.isfinite(X[3]).reshape(b - a, 5, self.M).any(1)
        d = aduna5(X, minute.inchideri("c", m0))
        s = aduna_spot(spot5(minute.bloc(SPOT, m0, m0 + 5 * (b - a)), minute.inchideri("sc", m0)), d.pop("_ce"), self.scari)
        i, k = self.rand(np.arange(a, b))
        for x, v in {**d, **s}.items():                      # o piață fără nicio lumânare în bara asta rămâne cum era (poate a venit din arhivă)
            w = self.A[x][i[k]]
            self.A[x][i[k]] = np.where(are[k], v[k], w)

    def rare_la(self, pasi):
        """Pozițiile, raportul și prima știute la barele cerute, umplute înainte în timp (rândurile goale iau ultima valoare)."""
        return {x: self.A[x][self.rand(pasi)[0]] for x in RARE}

    def umple_rare(self, inapoi=300):
        """Duce înainte ultima valoare știută a pozițiilor și a raportului, pe ultimele rânduri, ca `umple` din T1. Pornește mereu de la valorile sosite cu adevărat, deci una întârziată le îndreaptă pe
        toate cele de după ea."""
        z = self.cap - self.baza
        a = 1 if self.vechi else max(1, z - inapoi)
        self.vechi = False
        for x, gol, sosit in (("oi", MORT, "oi_ok"), ("ga", FARA, "_ga_ok")):
            v, u = self.A[x][a:z].astype("f8"), self.A[x][a - 1].astype("f8")
            v = umple(np.where(self.A[sosit][a:z] > 0, v, np.nan), np.where(u == gol, np.nan, u))
            self.A[x][a:z] = np.nan_to_num(v, nan=gol).astype(self.A[x].dtype)


def pret(c):
    """Din unitățile lui c înapoi în preț; NaN unde piața nu exista."""
    c = np.asarray(c)
    with np.errstate(all="ignore"):
        return np.where(c == MORT, np.nan, np.exp(c / 1e6))


class Bare:
    """Ultimele n bare, ultima terminată exact la t. `b.t` [n] = sfârșitul fiecăreia (secunde), `b["c"]` [n, M] în unitățile din T1. Numai pentru citit."""

    def __init__(self, cinci: Cinci, minute: Minute, t, n, refacute=None):
        self.n, self.M, self._c, self._o = int(n), cinci.M, cinci, {}
        r = t % BARA
        if not r:
            self._a, self._b, self._nou = t // BARA - n, t // BARA, None
            self.t = np.arange(self._a + 1, self._b + 1, dtype="i8") * BARA
            return
        k = min(n, N1 // 5 - 1)                              # atâtea se refac din minute
        capat = (t - k * BARA) // BARA                       # barele obișnuite, până la ultima terminată înaintea lor
        self._a, self._b, self._nou = capat - (n - k), capat, refacute if refacute is not None else reface(cinci, minute, t, k)
        self.t = np.concatenate([np.arange(self._a + 1, capat + 1, dtype="i8") * BARA, t - BARA * np.arange(k - 1, -1, -1, dtype="i8")])
        self._k = k

    def __getitem__(self, x):
        if x not in self._o:
            a = self._c.felie(x, self._a, self._b)
            if self._nou is not None:
                a = np.concatenate([a, self._nou[x][-self._k:]])
                a.flags.writeable = False
            self._o[x] = a
        return self._o[x]

    def __len__(self):
        return self.n


def reface(cinci: Cinci, minute: Minute, t, k) -> dict:
    """Ultimele k bare terminate la t (care nu e multiplu de 5 minute), din minute. Pozițiile și prima: ce se știa la sfârșitul fiecărei bare."""
    m1 = t // MIN
    m0 = m1 - 5 * k
    d = aduna5(minute.bloc(CONTRACT, m0, m1), minute.inchideri("c", m0))
    d.update(aduna_spot(spot5(minute.bloc(SPOT, m0, m1), minute.inchideri("sc", m0)), d.pop("_ce"), cinci.scari))
    d.update(cinci.rare_la((t - BARA * np.arange(k - 1, -1, -1)) // BARA - 1))
    return d


class Pastrare:
    """Cele două ferestre pe disc, în `date/straturi/bare/`: `fisa.json` spune pentru ce piețe sunt și până unde sunt bune. O listă nouă de piețe păstrează coloanele celor știute."""

    def __init__(self, dosar, simboluri):
        self.d, self.simboluri = Path(dosar), list(simboluri)
        self.d.mkdir(parents=True, exist_ok=True)
        q = self._fisa()
        vechi = self._scoate(q) if q and q["simboluri"] != self.simboluri else None
        if not q or vechi is not None:
            for f in self.d.glob("*.bin"):
                f.unlink()
        self.minute, self.cinci = Minute(len(self.simboluri), self.d), Cinci(len(self.simboluri), self.d)
        if vechi is not None:
            self._pune(q, vechi)
        elif q:
            for x in ("minute", "cinci"):
                getattr(self, x).reia(*q[x])
        if q:
            sc = dict(zip(q["simboluri"], q["scari"]))
            self.cinci.scari[:] = [sc.get(s, 0.0) for s in self.simboluri]

    def _fisa(self):
        try:
            q = json.loads((self.d / "fisa.json").read_text(encoding="utf-8"))
            M = len(q["simboluri"])
            bun = q["versiune"] == VERSIUNE and all((self.d / f"{n}_{x}.bin").stat().st_size == R * M * np.dtype(t).itemsize
                                                    for n, R, C in (("minute", N1 + 1 + REZERVA1, {x: ("f8", 0) for x in CONTRACT + SPOT}), ("cinci", N5 + 2 + REZERVA5, TIPURI)) for x, (t, _g) in C.items())
            return q if bun else None
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def _scoate(self, q) -> dict:
        """Ce era pe disc pentru vechea listă de piețe, copiat în memorie."""
        M, o = len(q["simboluri"]), {}
        for f in self.d.glob("*.bin"):
            n, x = f.stem.split("_", 1)
            t = "f8" if n == "minute" else {**TIPURI, "_ga_ok": ("u1", 0)}[x][0]
            o[n, x] = np.fromfile(f, t).reshape(-1, M)
        return o

    def _pune(self, q, vechi):
        ix = {s: i for i, s in enumerate(q["simboluri"])}
        P = [(j, ix[s]) for j, s in enumerate(self.simboluri) if s in ix]
        nou, din = [p[0] for p in P], [p[1] for p in P]
        for n in ("minute", "cinci"):
            w = getattr(self, n)
            for x in w.A:
                if (n, x) in vechi:
                    w.A[x][:, nou] = vechi[n, x][:, din]
            w.reia(*q[n])

    def scrie(self):
        """Întâi datele, apoi fișa: o cădere de curent lasă cel mult ultimele minute neștiute, niciodată rânduri vechi luate drept noi."""
        from .comun import inlocuieste
        self.minute.scrie_pe_disc()
        self.cinci.scrie_pe_disc()
        tmp = self.d / "fisa.json.tmp"
        tmp.write_text(json.dumps({"versiune": VERSIUNE, "simboluri": self.simboluri, "scari": self.cinci.scari.tolist(), "minute": [self.minute.baza, self.minute.cap], "cinci": [self.cinci.baza, self.cinci.cap]}), encoding="utf-8")
        inlocuieste(tmp, self.d / "fisa.json")

    def inchide(self):
        self.scrie()
        for w in (self.minute, self.cinci):
            w.A.clear()                                      # Windows nu lasă fișierele mapate șterse sau înlocuite
