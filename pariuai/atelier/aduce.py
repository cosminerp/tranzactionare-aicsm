"""Datele noi ale Atelierului, din API-ul public Kraken Futures: fără cheie, numai citire, cel mult 4 cereri pe secundă, nimic în ferestrele P+V. O dată pe zi, pe fiecare piață: lumânările orare și finanțarea;
pentru piețele cu volum, și zilnicele (poziții deschise, conturi LONG, prima, lichidări, agresori, spread). La oră, numai când sunt brațe vii: o singură cerere cu prețurile tuturor piețelor."""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request

import numpy as np

from . import fereastra
from .clase import clasa
from .panou import INCEPUT, Panou

GAZDA = "https://futures.kraken.com/"
ORA_S = 3600
ANALITICE = {"oi": ("open-interest", lambda v: [x[3] for x in v]), "raport_long": ("long-short-ratio", lambda v: v), "prima": ("future-basis", lambda v: v["basis"]), "lichidari": ("liquidation-volume", lambda v: v),
             "agresor": ("aggressor-differential", lambda v: v)}


def _numar(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return float("nan")


class Oprit(RuntimeError):
    """Aplicația se închide sau a început o fereastră P+V."""


class Retea:
    """Toate cererile trec pe aici; `get(url) -> octeți` se poate înlocui în teste."""

    def __init__(self, get=None, pe_s=4.0, oprire=None, dormi=None, ceas=time.time):
        self.get, self.pas, self.oprire, self.ceas = get or self._get, 1 / pe_s, oprire, ceas
        self.dormi = dormi or (oprire.wait if oprire is not None else time.sleep)          # la oprire nu se mai așteaptă
        self.urm, self.cereri, self.caderi = 0.0, 0, 0

    @staticmethod
    def _get(url):
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
            return r.read()

    def cere(self, cale, **par):
        url = GAZDA + cale + ("?" + urllib.parse.urlencode(par) if par else "")
        for k in range(4):
            if (self.oprire is not None and self.oprire.is_set()) or fereastra(self.ceas()):
                raise Oprit()
            w = self.urm - self.ceas()
            if w > 0:
                self.dormi(min(w, 5))
            self.urm = self.ceas() + self.pas
            self.cereri += 1
            try:
                d = json.loads(self.get(url))
                self.caderi = 0
                return d
            except Exception as e:  # noqa: BLE001
                cod = getattr(e, "code", 0)
                if cod in (400, 404):
                    return None
                self.caderi += 1
                if self.caderi >= 12:
                    raise ConnectionError("Kraken nu răspunde") from e
                if k == 3:
                    return None
                self.dormi(60 if cod in (403, 418, 429) else 2 * (k + 1))

    # ---------- ce se citește ----------
    def piete(self) -> dict:
        """{simbol: categorie} pentru contractele perpetue care se tranzacționează acum."""
        d = self.cere("derivatives/api/v3/instruments") or {}
        return {x["symbol"].upper(): str(x.get("category") or "") for x in d.get("instruments", []) if str(x.get("symbol", "")).upper().startswith("PF_") and x.get("tradeable", True) and not x.get("isExpired")}

    def preturi(self) -> dict:
        d = self.cere("derivatives/api/v3/tickers") or {}
        o = {}
        for x in d.get("tickers", []):
            s = str(x.get("symbol", "")).upper()
            if s.startswith("PF_") and _numar(x.get("last")) > 0 and _numar(x.get("bid")) > 0 and _numar(x.get("ask")) >= _numar(x.get("bid")):
                marcaj = _numar(x.get("markPrice"))
                o[s] = {"ultim": _numar(x["last"]), "bid": _numar(x["bid"]), "ask": _numar(x["ask"]), "vol24": _numar(x.get("vol24h")), "oprit": bool(x.get("suspended")),
                        "fin": _numar(x.get("fundingRate")) / marcaj if marcaj > 0 else float("nan")}
        return o

    def lumanari(self, s, de_la, pana_la):
        """Barele orare încheiate, de la ora `de_la` până înainte de `pana_la`: (g0, c, h, l, volum USD) sau None."""
        R, g = {}, de_la
        for _ in range(40):
            d = self.cere(f"api/charts/v1/trade/{s}/1h", **{"from": (g + INCEPUT) * ORA_S, "to": (pana_la + INCEPUT) * ORA_S - 1})
            C = (d or {}).get("candles") or []
            for x in C:
                R[int(x["time"]) // 3_600_000 - INCEPUT] = (_numar(x["close"]), _numar(x["high"]), _numar(x["low"]), _numar(x["volume"]))
            if not C or not d.get("more_candles") or int(C[-1]["time"]) // 3_600_000 - INCEPUT < g:
                break
            g = int(C[-1]["time"]) // 3_600_000 - INCEPUT + 1
        R = {g: x for g, x in R.items() if de_la <= g < pana_la and x[0] > 0}
        if not R:
            return None
        g0, g1 = min(R), max(R)
        a = np.full((g1 - g0 + 1, 4), np.nan)
        for g, x in R.items():
            a[g - g0] = x
        return g0, a[:, 0], np.maximum(a[:, 1], a[:, 0]), np.minimum(a[:, 2], a[:, 0]), a[:, 3] * a[:, 0]

    def _analitic(self, s, tip, de_la_s, interval):
        d = self.cere(f"api/charts/v1/analytics/{s}/{tip}", since=int(de_la_s), interval=interval)
        q = (d or {}).get("result") or {}
        return q.get("timestamp") or [], q.get("data")

    def finantare(self, s, de_la) -> dict:
        """{ora: finanțarea acelei ore}, fracție; verificat pe istoricul nostru: e aceeași cifră ca în lista oficială a finanțărilor."""
        T, v = self._analitic(s, "funding", (de_la + INCEPUT) * ORA_S, 3600)
        v = (v or {}).get("relativeRate") or (v or {}).get("relative_rate") or []
        return {int(t if t < 1e11 else t / 1000) // ORA_S - INCEPUT: _numar(x[3]) for t, x in zip(T, v)}

    def zilnice(self, s, de_la_zi) -> dict:
        """{serie: {zi: valoare}}"""
        o, t0 = {}, (de_la_zi * 24 + INCEPUT) * ORA_S
        for k, (tip, alege) in ANALITICE.items():
            T, v = self._analitic(s, tip, t0, 86400)
            if T and v:
                o[k] = {(int(t if t < 1e11 else t / 1000) // ORA_S - INCEPUT) // 24: _numar(x) for t, x in zip(T, alege(v))}
        return o


def adu_la_zi(P: Panou, net: Retea, ora: int, exact: int | None = None, facute=()) -> tuple[dict, list]:
    """Aduce toate piețele până la ora `ora` (exclusiv) și scrie coada pe disc. Ce s-a adus până la o întrerupere se păstrează. `exact` = ora ultimei aduceri întregi: barele puse de atunci la oră, din
    prețuri, se înlocuiesc cu cele adevărate. `facute` = piețele aduse deja de o trecere întreruptă, puțin mai devreme."""
    vii = net.piete()
    if not vii:
        raise ConnectionError("lista piețelor a venit goală")
    pret = net.preturi()
    lipsa, noi, oprit, gata = 0, 0, False, list(facute)
    P.vii = np.array([s in vii for s in P.S])
    zi = ora // 24
    P.ora_max = max(P.ora_max, ora)
    if zi + 2 > P.zile:                                      # loc pentru zilele noi
        P.zi = {k: np.vstack([x, np.full((zi + 2 - P.zile, x.shape[1]), np.nan, "f4")]) for k, x in P.zi.items()}
        P.zile = zi + 2
    rand = [P.S[m] for m in sorted(np.flatnonzero(P.vii), key=lambda m: -P.med[-1, m])] + sorted(s for s in vii if s not in P.nr and clasa(s, vii[s]))
    try:
        for s in rand:                                       # întâi cele cu volum mare; piețele noi, la urmă
            if s in facute:
                continue
            m = P.nr.get(s)
            capat = ora - 24 * 400 if m is None else min(int(P.t0[m]) + len(P.c[m]), ora if exact is None else exact) - 26
            L = net.lumanari(s, max(capat, 0), ora)
            if L is None:
                lipsa += 1
                if m is None:
                    continue
            else:
                g0, c, h, l, v = L
                F = net.finantare(s, g0)
                if m is None:
                    m, noi = P.piata_noua(s, clasa(s, vii[s])), noi + 1
                P.adauga(m, g0, c, h, l, v, [F.get(g0 + i, float("nan")) for i in range(len(c))])
            P.intinde(m, ora)
            x = pret.get(s)
            if x and x["bid"] > 0 and zi < P.zile:
                sp = 1e4 * (x["ask"] - x["bid"]) / ((x["ask"] + x["bid"]) / 2)
                vechi = P.zi["spread"][max(zi - 7, 0):zi, m]
                vechi = vechi[np.isfinite(vechi)]
                P.zi["spread"][zi, m] = .9 * vechi[-1] + .1 * sp if len(vechi) else sp      # mijlocia se mută încet: o clipă cu registrul gol nu o strică
            if m >= P.med.shape[1] or P.med[-1, m] >= 50_000 or P.clase[m] != "monede":
                for k, d in net.zilnice(s, max(zi - 12, 0) if m < P.med.shape[1] else max(zi - 60, 0)).items():
                    for z, y in d.items():
                        if 0 <= z < min(zi, P.zile) and np.isfinite(y):
                            P.zi[k][z, m] = y
            gata.append(s)
    except Oprit:
        oprit = True
    P.aseaza()
    P.scrie_coada()
    return {"piete": int(P.vii.sum()), "noi": noi, "fara_date": lipsa, "cereri": net.cereri, "oprit": oprit}, gata


def adu_ora(P: Panou, net: Retea, g: int, piete: list, exact: bool) -> tuple[dict, dict]:
    """Bara g (tocmai încheiată) pentru `piete`: din prețul de acum, dacă suntem la câteva secunde după ora fixă și nu lipsește nimic înainte; altfel din lumânări. Întoarce (prețurile de acum, împărțirile văzute)."""
    pret, imp = net.preturi(), {}
    for m in piete:
        s, t0, n = P.S[m], int(P.t0[m]), len(P.c[m])
        x = pret.get(s)
        capat = t0 + n
        if capat > g:
            continue
        if exact or capat < g or x is None or not n:
            L = net.lumanari(s, max(capat - 1, 0), g + 1)
            if L:
                r = P.adauga(m, *L)
                if r:
                    imp[s] = r
        elif x["ultim"] > 0:
            c0 = float(P.c[m][-1])
            v = 0.0
            if n > 24 and x["vol24"] >= 0:                   # volumul pe 24 de ore al bursei minus cele 23 de ore știute
                v = max(x["vol24"] * x["ultim"] - float(P.v[m][-23:].sum()), 0.0)
            c = x["ultim"]
            r = P.adauga(m, g, [c], [max(c, c0) if .5 < c / c0 < 2 else c], [min(c, c0) if .5 < c / c0 < 2 else c], [v], [x["fin"]])
            if r:
                imp[s] = r
    P.aseaza()
    P.scrie_coada()
    return pret, imp
