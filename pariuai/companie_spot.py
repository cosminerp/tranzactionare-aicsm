"""[M27] Departamentul „Spot”: (+ portofoliul spot SIMULAT, fără levier, numai LONG — portofoliu_spot.py) observă la secundă piețele spot Kraken (crypto și xStocks cotate în USD, cu volum suficient),
emite prognoze la minut, le verifică la 60 de minute și învață online — exact mecanismul M26, cu date separate în
`date/m26_spot`. Tranzacțiile sunt NUMAI simulate (portofoliu_spot.py): fără ordine, fără legătură cu contul real.

Interconectarea cu cele 195 de contracte perpetue: fiecare pereche spot e legată de contractul cu aceeași monedă
(`legaturi_spot.json`). Prima întrebare măsurată, la oră: când spot-ul și perpetuul aceleiași monede se mișcă diferit
(prima spot–perpetuu), care dintre ele „conduce” — aceasta e baza viitoarelor trăsături încrucișate, care intră în modelul
principal numai după ce câștigă un test pe date noi (generațiile M26), nu prin decizie.

Protecții: firul spot rulează separat de observatorul principal și se rărește singur (o dată la 2 s, apoi la 5 s) dacă
latența observatorului principal crește; se oprește complet sub SPATIU_MINIM și se poate opri din setarea `m27_spot`.
"""
from __future__ import annotations

import json
import math
import threading
import time
from pathlib import Path

import numpy as np

from . import config


def _scrie(f: Path, d):
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, default=str), encoding="utf-8")
    tmp.replace(f)


class DepartamentSpot:
    def __init__(self, engine, obs_principal=None, feed=None):
        self.e = engine
        self.principal = obs_principal                 # observatorul M26 al celor 195 (pentru rărire și legături)
        self.d = config.DATA_DIR / "m26_spot"
        self.d.mkdir(parents=True, exist_ok=True)
        self.feed = feed
        self.obs = None
        self.th = None
        self.stop = threading.Event()
        self.interval = 1.0
        self.eroare = None
        self.ult_raport = 0.0
        self.pasi = 0
        self.port = None                               # portofoliul spot simulat (M27), dacă e activ

    def tranzactioneaza(self) -> bool:
        """Tranzacționarea SIMULATĂ pe spot: numai în modul simulare și cât timp setarea `m27_spot_tranzactii` nu e oprită."""
        s = getattr(self.e, "s", None) or {}
        return s.get("mod") == "simulare" and bool(s.get("m27_spot_tranzactii", True))

    def activ(self) -> bool:
        s = getattr(self.e, "s", None) or {}
        return bool(s.get("m27_spot", True))

    def porneste(self):
        if not self.activ():
            return
        from .observator_m26 import Observator
        from .wsfeed_spot import SpotFeed
        if self.feed is None:
            self.feed = SpotFeed()
            self.feed.start()
        if self.obs is None:
            self.obs = Observator(self.d, finantare=None, stiri=None, log=getattr(self.e.store, "log", None))
        if self.port is None and self.tranzactioneaza():
            from .portofoliu_spot import PortofoliuSpot
            self.port = PortofoliuSpot(self.d, self.e)
        if self.th is None or not self.th.is_alive():
            self.th = threading.Thread(target=self._bucla, name="m27-spot", daemon=True)
            self.th.start()

    def opreste(self):
        self.stop.set()
        if self.feed is not None:
            self.feed.stop()

    # ---------- rărirea: observatorul principal are prioritate ----------
    def _alege_interval(self) -> float:
        p = self.principal
        try:
            st = p.stare() if p is not None else {}
            p99 = float(st.get("intarziere_p99_s") or 0)
        except Exception:  # noqa: BLE001
            p99 = 0.0
        if getattr(p, "spatiu_critic", False):
            return 0.0                                   # fără spațiu: departamentul spot stă
        return 1.0 if p99 < 0.7 else 2.0 if p99 < 0.9 else 5.0

    def _bucla(self):
        urm = math.floor(time.time()) + 1
        while not self.stop.is_set():
            acum = time.time()
            if acum < urm:
                self.stop.wait(urm - acum)
                continue
            if self.pasi % 60 == 0:
                self.interval = self._alege_interval()
            if self.interval <= 0:
                urm = acum + 60
                continue
            urm = math.floor(time.time()) + self.interval
            try:
                tk = self.feed.snapshot()
                if tk:
                    self.obs.pas(tk, time.time())
                    self._portofoliu(tk)
                self.pasi += 1
                if time.time() - self.ult_raport > 3600:
                    self.ult_raport = time.time()
                    self.raport()
                self.eroare = None
            except Exception as e:  # noqa: BLE001 — departamentul spot nu are voie să oprească nimic altceva
                self.eroare = f"{type(e).__name__}: {e}"[:300]

    def _portofoliu(self, tk):
        if self.port is None or not self.tranzactioneaza():
            return
        acum = time.time()
        # Fluxul poate rămâne activ în timp ce o anumită pereche nu mai este actualizată.
        tk = {s: t for s, t in tk.items() if t.get("ts_primit") is not None}
        self.port.pas(acum, tk)
        E = int(acum) // 3600 * 3600
        if E > self.port.ult_decizie and acum - E <= 30:
            with self.obs.lacat:
                P = self.obs.prog.get(E)
                sym = list(self.obs.sym)
            if P is not None:
                self.ult_decizie_spot = self.port.decide(E, P, sym, tk, acum=acum)

    # ---------- interconectare ----------
    def legaturi(self) -> dict:
        from .wsfeed_spot import pereche_perp
        perps = list(getattr(self.principal, "sym", []) or [])
        cat = list(getattr(self.feed, "cat", []) or [])
        return {c["simbol"]: pereche_perp(c["simbol"], perps) for c in cat}

    @staticmethod
    def _inchideri(obs, minute):
        """{minut: (sym_index_map, prețurile de închidere)} din istoricul de bare al observatorului (fără citiri din disc)."""
        with obs.lacat:
            ist = list(obs.ist)[-(minute + 1):]
            ix = dict(obs.ix)
        return {m: b[:, 3].astype(float) for m, b in ist}, ix

    def conducere(self, minute: int = 120) -> dict:
        """Primul studiu de interconectare, pe barele de minut deja calculate de ambii observatori: pentru fiecare pereche
        spot ↔ perpetuu, corelația randamentelor pe 1 minut simultan și decalat cu un minut. „spot conduce” = spot(t) cu
        perpetuu(t+1) mai corelate decât invers. Descriptiv, pe ultimele `minute`: nu e semnal de tranzacționare."""
        if self.obs is None or self.principal is None:
            return {}
        ca, ia = self._inchideri(self.obs, minute)
        cb, ib = self._inchideri(self.principal, minute)
        mins = sorted(set(ca) & set(cb))
        if len(mins) < 30:
            return {"nota": f"{len(mins)} minute comune; studiul începe de la 30"}

        def cor(u, v):
            ok = np.isfinite(u) & np.isfinite(v)
            if ok.sum() < 20 or np.std(u[ok]) == 0 or np.std(v[ok]) == 0:
                return None
            return round(float(np.corrcoef(u[ok], v[ok])[0, 1]), 3)
        out = {}
        for s, p in self.legaturi().items():
            if not p or s not in ia or p not in ib:
                continue
            x = np.array([ca[m][ia[s]] if ia[s] < len(ca[m]) else np.nan for m in mins])
            y = np.array([cb[m][ib[p]] if ib[p] < len(cb[m]) else np.nan for m in mins])
            rx, ry = np.diff(np.log(x)), np.diff(np.log(y))
            out[s] = dict(perpetuu=p, minute=len(rx), simultan=cor(rx, ry), spot_conduce=cor(rx[:-1], ry[1:]),
                          perpetuu_conduce=cor(ry[:-1], rx[1:]))
        return out

    def stare(self) -> dict:
        st = self.obs.stare() if self.obs is not None else {}
        leg = self.legaturi() if self.feed is not None else {}
        return dict(activ=self.activ(), interval_s=self.interval, eroare=self.eroare, flux=self.feed.stare() if self.feed else None,
                    portofoliu=self.port.raport() if self.port is not None else None,
                    observator={k: st.get(k) for k in ("piete", "p99_ms", "intarziere_p99_s", "secunde_ratate", "actualizari_online",
                                                       "ultima_invatare", "prognoze_in_asteptare", "versiune")},
                    legate_de_perpetue=sum(1 for v in leg.values() if v), doar_spot=sum(1 for v in leg.values() if not v),
                    nota="Numai observare și învățare; nicio execuție. Trăsăturile încrucișate intră în modelul principal doar "
                         "după un test câștigat pe date noi.")

    def raport(self):
        d = self.stare()
        d["legaturi"] = self.legaturi()
        d["conducere_60min"] = self.conducere()
        d["calculat_la"] = int(time.time())
        _scrie(self.d / "stare_spot.json", d)
        return d
