"""Dovada vie: tot ce au spus creierele, păstrat pe disc, și cât au avut dreptate, socotit abia după ce orizontul s-a încheiat.

- `Iesiri`: din 5 în 5 minute, ce a spus fiecare creier despre fiecare piață și orizont, cu amprenta modelului. Ziua de azi stă în bucăți mici (`iesiri/AAAA-LL-ZZ/HHMM.npz`); ziua încheiată, într-un
  singur fișier (`iesiri/AAAA-LL-ZZ.npz`). Nimic nu se rescrie în urmă.
- `IntrariKraken`: din 5 în 5 minute, cele 89 de intrări ale contului curajos, brute. El le socotește în fiecare minut și le uită; de aici va învăța simțul „Ordinele” din zilele vii.
- `Trecut`: ultimele 30 de zile din 15 în 15 minute (grila de învățat), în memorie, cu ce a urmat. Se reface la pornire din fișiere și din bare. Din el învață stratul 2 pe cine să creadă.
- `Scor`: pe fiecare creier, orizont și zi: de câte ori s-a potrivit direcția și cât de legat e ce a spus de ce a urmat. O zi e o singură dovadă, oricâte piețe ar avea: ele se mișcă împreună.

Se judecă cu intrare la UN MINUT după t (r − e). Ultima tranzacție sare între prețul de cumpărare și cel de vânzare, iar săritura se întoarce în primul minut: judecat de la t, orice creier care se uită
la ultimul preț ar părea că are dreptate la 5 și 15 minute, dintr-un câștig pe care nu-l poate lua nimeni."""
from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

import numpy as np

from . import comun as K
from .bare_vii import BARA, MORT

VERSIUNE = 1
PAS_IESIRI, ZILE = 300, 30
RABDARE_S = 600                                              # după sfârșitul orizontului: un gol din flux are timp să fie umplut
SIGUR = 0.2                                                  # „când a fost mai sigur”: cincimea cu cea mai mare medie, în valoare absolută, din fiecare clipă
ZILE_DOVADA = 7                                              # sub atâtea zile întregi nu se spune nimic despre noroc
ZILE_DESE = 90                                               # după atâtea zile rămâne numai grila de 15 minute


# ---------- păstrarea ----------
class Iesiri:
    FIXE, PE_T, DESE = ("piete", "creiere", "sha"), ("m", "ls", "ok", "s", "beta", "sf"), ZILE_DESE      # ce e la fel toată ziua; ce vine la fiecare clipă; câte zile rămân din 5 în 5 minute

    def __init__(self, dosar, simboluri):
        self.d, self.simboluri = Path(dosar), list(simboluri)
        self.d.mkdir(parents=True, exist_ok=True)

    def scrie(self, t, creiere, m, ls, ok, s, beta, sf):
        """creiere: [(id, amprenta)]; m, ls, ok [creiere, M, 5]; s, beta, sf [M, 5]."""
        z = time.gmtime(t)
        K.scrie_npz(self.d / time.strftime("%Y-%m-%d", z) / time.strftime("%H%M.npz", z),
                    {"versiune": VERSIUNE, "t": np.array([t], "i8"), "piete": np.array(self.simboluri), "creiere": np.array([c[0] for c in creiere]), "sha": np.array([str(c[1] or "")[:16] for c in creiere]),
                     "m": np.where(ok, m, 0).astype("f2")[None], "ls": np.where(ok, ls, 0).astype("f2")[None], "ok": np.asarray(ok, bool)[None], **{x: np.asarray(v, "f4")[None] for x, v in (("s", s), ("beta", beta), ("sf", sf))}})

    def _zile(self) -> list:
        return sorted(x for x in self.d.glob("20??-??-??") if x.is_dir())      # lângă ele stau și dosarele nopții, câte unul pe creier

    def inchide_zile(self, acum) -> int:
        """Leagă bucățile zilelor încheiate într-un singur fișier. Dacă în zi s-au schimbat creierele sau piețele, câte un fișier pentru fiecare formă (`_2`, `_3`…)."""
        azi, n = time.strftime("%Y-%m-%d", time.gmtime(acum)), 0
        for d in self._zile():
            if d.name >= azi:
                continue
            G: dict = {}
            for f in sorted(d.glob("*.npz")):
                x = _citeste(f)
                if x is not None:
                    G.setdefault(tuple(tuple(x[c]) for c in self.FIXE), []).append(x)
            for i, (_c, L) in enumerate(G.items()):
                K.scrie_npz(self.d / f"{d.name}{f'_{i + 1}' if i else ''}.npz", {**{x: L[0][x] for x in ("versiune", *self.FIXE)}, **{x: np.concatenate([y[x] for y in L]) for x in ("t", *self.PE_T)}})
            shutil.rmtree(d, ignore_errors=True)
            n += 1
        self._rareste(acum)
        return n

    def _rareste(self, acum):
        """Zilele vechi rămân pe grila de 15 minute (o zi pe pas, ca să nu țină mult)."""
        prag = time.strftime("%Y-%m-%d", time.gmtime(acum - self.DESE * K.ZI))
        for f in sorted(self.d.glob("20*.npz")):
            if f.stem[:10] >= prag:
                return
            if f.stat().st_mtime > acum - 3 * K.ZI:          # rărit deja nu demult
                continue
            x = _citeste(f)
            if x is None or (q := x["t"] % K.PAS_S == 0).all():
                continue
            K.scrie_npz(f, {**x, **{c: x[c][q] for c in ("t", *self.PE_T)}})
            return

    def citeste(self, de_la, pana_la):
        """Bucățile scrise între două clipe, în ordinea timpului (dicționare ca în fișier)."""
        a, b = (time.strftime("%Y-%m-%d", time.gmtime(x)) for x in (de_la, pana_la))
        F = [f for f in self.d.glob("20*.npz") if a <= f.stem[:10] <= b] + [f for d in self._zile() if a <= d.name <= b for f in d.glob("*.npz")]
        for f in sorted(F, key=lambda f: (f.parent.name + f.stem) if f.parent != self.d else f.stem):
            x = _citeste(f)
            if x is not None and len(x["t"]) and x["t"][-1] >= de_la and x["t"][0] < pana_la:
                yield x


class IntrariKraken(Iesiri):
    """X [clipe, M, 2, 89] float16, exact cum le-a scris contul curajos (înainte de orice formulă a simțului), și ok [clipe, M]. Se citesc cu `citeste`, ca ieșirile."""
    FIXE, PE_T, DESE = ("piete",), ("X", "ok"), 30

    def scrie(self, t, X, ok):
        z = time.gmtime(t)
        K.scrie_npz(self.d / time.strftime("%Y-%m-%d", z) / time.strftime("%H%M.npz", z),
                    {"versiune": VERSIUNE, "t": np.array([t], "i8"), "piete": np.array(self.simboluri), "X": np.asarray(X, "f2")[None], "ok": np.asarray(ok, bool)[None]})


def _citeste(f):
    try:
        with np.load(f, allow_pickle=False) as z:
            return {k: z[k] for k in z.files} if int(z["versiune"]) == VERSIUNE else None
    except (OSError, ValueError, KeyError, EOFError):
        return None


# ---------- trecutul din memorie ----------
def inchideri(cinci, t):
    """ln(prețul contractului) la clipele t (multipli de 5 minute), [n, M]; NaN unde nu se știe."""
    i, k = cinci.rand(np.asarray(t) // BARA - 1)
    o = np.full((len(i), cinci.M), np.nan)
    if k.any():
        c = cinci.A["c"][i[k]]
        o[k] = np.where(c == MORT, np.nan, c / 1e6)
    return o


def primul_minut(cinci, t):
    """ln(prețul la un minut după t / prețul la t) [n, M], din bara care începe la t (deschiderea și primul ei minut); NaN unde piața nu are preț."""
    i, k = cinci.rand(np.asarray(t) // BARA)
    o = np.full((len(i), cinci.M), np.nan)
    if k.any():
        i = i[k]
        o[k] = np.where(cinci.A["c"][i] == MORT, np.nan, (cinci.A["o"][i].astype("f8") + cinci.A["m1"][i]) / 1e5)
    return o


def factor_simplu(r, s, clasa):
    """Mișcarea clasei fiecărei piețe: media ponderată cu 1/s. r, s [..., M, 5] → [..., M, 5]. Până vine funcția din `simturi/bare.py`."""
    o = np.full(np.shape(r), np.nan)
    with np.errstate(all="ignore"):
        for q in np.unique(clasa):
            j = clasa == q
            w = np.where(np.isfinite(r[..., j, :]) & (s[..., j, :] > 0), 1.0 / s[..., j, :], 0.0)
            o[..., j, :] = (np.nansum(w * np.nan_to_num(r[..., j, :]), -2) / w.sum(-2))[..., None, :]
    return o


class Trecut:
    """O clipă din 15 în 15 minute. Rândurile sunt în ordinea timpului; `v()` dă numai ce e plin."""

    def __init__(self, creiere, M, clasa, zile=ZILE, factor=None):
        self.creiere, self.M, self.clasa, self.R, self.factor = list(creiere), M, np.asarray(clasa), zile * K.ZI // K.PAS_S, factor or factor_simplu
        C, R = len(self.creiere), self.R + 96
        self.n = 0
        self.t = np.zeros(R, "i8")
        self.sha = np.full((R, C), "", "U16")
        self.A = {"m": np.full((R, C, M, K.H), np.nan, "f2"), "e": np.full((R, M), np.nan, "f4"), **{x: np.full((R, M, K.H), np.nan, "f4") for x in ("s", "beta", "sf", "r", "f")}}

    def adauga(self, t, sha, m, ok, s, beta, sf):
        if self.n and t <= self.t[self.n - 1]:
            return
        if self.n == len(self.t):                            # plin: ultimele R rânduri trec în față
            for a in (self.t, self.sha, *self.A.values()):
                a[:self.R] = a[self.n - self.R:self.n].copy()
            self.n = self.R
        i, self.n = self.n, self.n + 1
        self.t[i], self.sha[i] = t, [str(x or "")[:16] for x in sha]
        self.A["m"][i] = np.where(ok, m, np.nan)
        for x, v in (("s", s), ("beta", beta), ("sf", sf), ("r", np.nan), ("f", np.nan), ("e", np.nan)):
            self.A[x][i] = v

    def completeaza(self, cinci, acum) -> int:
        """Pune ce a urmat la orizonturile încheiate până la `acum`. Cele încheiate în ultimele două ore se refac: o lumânare întârziată poate să fi venit între timp. Întoarce câte s-au (re)făcut."""
        n, facute = self.n, 0
        if not n:
            return 0
        t, r = self.t[:n], self.A["r"][:n]
        gol = ~np.isfinite(r).any(1)                         # [n, 5]
        for h in range(K.H):
            sf = t + K.H_S[h]
            q = np.flatnonzero((sf <= acum) & (gol[:, h] | (sf > acum - 7200)))
            if len(q):
                r[q, :, h] = inchideri(cinci, t[q] + K.H_S[h]) - inchideri(cinci, t[q])
                self.A["e"][q] = primul_minut(cinci, t[q])
                facute += len(q)
                x, s = r[q][:, :, h:h + 1], self.A["s"][q][:, :, h:h + 1]
                self.A["f"][q, :, h] = self.factor(x, s, self.clasa)[..., 0]
        return facute

    def reia(self, iesiri: Iesiri, simboluri, acum):
        """După o repornire: din fișierele scrise. Piețele se potrivesc după nume, creierele după id."""
        ix = {s: j for j, s in enumerate(simboluri)}
        for x in iesiri.citeste(acum - self.R * K.PAS_S, acum + 1):
            jn = [(a, ix[str(p)]) for a, p in enumerate(x["piete"]) if str(p) in ix]
            cn = [(a, self.creiere.index(str(c))) for a, c in enumerate(x["creiere"]) if str(c) in self.creiere]
            a, b, c, d = [q[0] for q in jn], [q[1] for q in jn], [q[0] for q in cn], [q[1] for q in cn]
            for i in np.flatnonzero(x["t"] % K.PAS_S == 0):
                C = len(self.creiere)
                m, ok, sha = np.zeros((C, self.M, K.H), "f4"), np.zeros((C, self.M, K.H), bool), [""] * C
                for u, w in zip(c, d):
                    m[w][b], ok[w][b], sha[w] = x["m"][i, u][a], x["ok"][i, u][a], str(x["sha"][u])
                S = {y: np.full((self.M, K.H), np.nan, "f4") for y in ("s", "beta", "sf")}
                for y in S:
                    S[y][b] = x[y][i][a]
                self.adauga(int(x["t"][i]), sha, m, ok, **S)

    def v(self, creiere=None) -> dict:
        """Vederi numai pentru citit: {"t", "m" [n, creiere, M, 5], "s", "beta", "sf", "r", "f" [n, M, 5], "e" [n, M]}, ultimele 30 de zile. r = mișcarea de la t; r − e = de la un minut după t."""
        a, n = max(0, self.n - self.R), self.n
        j = slice(None) if creiere is None else [self.creiere.index(c) for c in creiere]
        if isinstance(j, list) and j == list(range(j[0], j[0] + len(j))):
            j = slice(j[0], j[0] + len(j))                   # la rând: vedere, fără copiere
        o = {"t": self.t[a:n], **{x: (self.A[x][a:n][:, j] if x == "m" else self.A[x][a:n]) for x in self.A}}
        for v in o.values():
            v.flags.writeable = False
        return o


# ---------- scorul ----------
CIFRE = ("n", "bune", "n_sigur", "bune_sigur", "x", "y", "xx", "yy", "xy")


def masoara(m, y) -> list:
    """O clipă, un orizont: m [M] ce a spus creierul (NaN = nimic), y [M] ce a urmat, în abateri. Cifrele se adună între clipe."""
    q = np.isfinite(m) & np.isfinite(y) & (y != 0)
    m, y = m[q].astype("f8"), y[q].astype("f8")
    zis = m != 0
    bun = np.sign(m) == np.sign(y)
    k = int(round(SIGUR * zis.sum()))
    top = np.argsort(-np.abs(m), kind="stable")[:k] if k else []
    y1 = np.clip(y, -8, 8)                                   # un salt uriaș nu hotărăște singur
    return [int(zis.sum()), int((bun & zis).sum()), int(k), int(bun[top].sum()) if k else 0, float(m.sum()), float(y1.sum()), float((m * m).sum()), float((y1 * y1).sum()), float((m * y1).sum()), int(q.sum())]


def corelatie(v) -> float | None:
    """Legătura din cifrele adunate ale unei zile."""
    n, x, y, xx, yy, xy = v[9], v[4], v[5], v[6], v[7], v[8]
    a, b = n * xx - x * x, n * yy - y * y
    return float((n * xy - x * y) / np.sqrt(a * b)) if n > 30 and a > 0 and b > 0 else None


def pe_zile(L) -> tuple:
    """(media, eroarea, t) a unor valori pe zile; zilele vecine pot fi legate (orizontul de 24 de ore), deci eroarea ține seama de ziua dinainte."""
    x = np.array([v for v in L if v is not None], float)
    if len(x) < 2:
        return (float(x.mean()) if len(x) else None), None, None
    e = x - x.mean()
    var = (e @ e + 2 * .5 * max(0.0, e[1:] @ e[:-1])) / len(x)
    er = float(np.sqrt(var / (len(x) - 1)))
    return float(x.mean()), er, (float(x.mean() / er) if er > 0 else None)


class Scor:
    """`scor.json`: pentru fiecare creier (cu amprenta lui), pe zile UTC și orizonturi. Un model nou începe de la zero; cel vechi rămâne la `inainte`."""

    def __init__(self, cale):
        self.cale = Path(cale)
        try:
            q = json.loads(self.cale.read_text(encoding="utf-8"))
            q = q if q.get("versiune") == VERSIUNE else {}
        except (OSError, ValueError, AttributeError):
            q = {}
        self.C, self.pana = q.get("creiere") or {}, {int(k): int(v) for k, v in (q.get("judecat_pana") or {}).items()}

    def judeca(self, T: Trecut, acum) -> int:
        """Clipele al căror orizont s-a încheiat de cel puțin zece minute și care nu au fost judecate încă."""
        n = 0
        if not T.n:
            return 0
        t, r, s, e = T.t[:T.n], T.A["r"], T.A["s"], T.A["e"]
        for h, o in enumerate(K.ORIZONTURI):
            for i in np.flatnonzero((t > self.pana.get(o, 0)) & (t + K.H_S[h] + RABDARE_S <= acum)):
                with np.errstate(all="ignore"):
                    y = (r[i, :, h] - e[i]) / s[i, :, h]
                if not np.isfinite(y).any() and acum - int(t[i]) - K.H_S[h] < 6 * 3600:
                    break                                    # prețul de la capăt lipsește încă: poate vine din umplere
                if np.isfinite(y).any():
                    zi = time.strftime("%Y-%m-%d", time.gmtime(int(t[i])))
                    for c, id_ in enumerate(T.creiere):
                        m = T.A["m"][i, c, :, h]
                        if np.isfinite(m).any():
                            v = self._loc(id_, str(T.sha[i, c]), int(t[i]))["zile"].setdefault(zi, {})
                            x = masoara(m, y)
                            v[str(o)] = [a + b for a, b in zip(v[str(o)], x)] if str(o) in v else x
                            n += 1
                self.pana[o] = int(t[i])
        return n

    def _loc(self, id_, sha, t):
        """Locul unde se adună cifrele modelului `sha`. La orizonturile lungi se judecă încă ce a spus cel dinaintea lui: acelea merg la `inainte`."""
        c = self.C.get(id_)
        if c is not None:
            if c["sha"] == sha:
                return c
            x = next((x for x in c["inainte"] if x["sha"] == sha), None)
            if x is not None:
                return x
            if t < c["de_la"]:
                c["inainte"].append({"sha": sha, "de_la": t, "zile": {}})
                return c["inainte"][-1]
        self.C[id_] = {"sha": sha, "de_la": t, "zile": {}, "inainte": [] if c is None else [*c["inainte"], {x: c[x] for x in ("sha", "de_la", "zile")}][-10:]}
        return self.C[id_]

    def scrie(self):
        tmp = self.cale.with_suffix(".tmp")
        tmp.write_text(json.dumps({"versiune": VERSIUNE, "creiere": self.C, "judecat_pana": self.pana}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        K.inlocuieste(tmp, self.cale)

    def fisa(self, id_, sha=None) -> list:
        """Pentru ecran, pe orizonturi: cât a avut dreptate, față de aruncatul banului, și cât de sigur e lucrul acesta."""
        c, o = self.C.get(id_), []
        if c is None or (sha and c["sha"] != str(sha)[:16]):
            return o
        for h in K.ORIZONTURI:
            Z = [z[str(h)] for _zi, z in sorted(c["zile"].items()) if str(h) in z]
            if not Z:
                continue
            v = [sum(x) for x in zip(*Z)]
            p, er, _ = pe_zile([x[1] / x[0] if x[0] else None for x in Z])
            _r, _e, t = pe_zile([corelatie(x) for x in Z])
            o.append({"orizont": h, "zile": len(Z), "cazuri": v[0], "dreptate_pct": round(100 * v[1] / v[0], 2) if v[0] else None, "eroare_pct": round(100 * er, 2) if er is not None else None,
                      "sigur_pct": round(100 * v[3] / v[2], 2) if v[2] else None, "legatura": None if _r is None else round(_r, 4), "t": None if t is None else round(t, 2),
                      "dovada": "prea devreme" if len(Z) < ZILE_DOVADA else "bună" if t is not None and t >= 3 else "semn bun" if t is not None and t >= 2 else "greșește" if t is not None and t <= -2 else "nu se vede"})
        return o
