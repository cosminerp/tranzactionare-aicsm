"""Procesul Atelierului: face tot ce e la rând (brațele la oră, simulările cerute, datele zilei, refacerile lunare), scrie `stare.json` și iese. Nimic în ferestrele P+V."""
from __future__ import annotations

import json
import os
import threading
import time
import traceback
from pathlib import Path

from . import ORA_MS, PE_ZI, _coada, acoperire, aduce, brat, calcul, de_facut, dovada, fereastra, registru, teste_in_curs
from .clase import CU_ACTIV
from .limbaj import in_cuvinte
from .panou import INCEPUT, Panou

LIMITA_S = 180                                               # cel mult 3 minute de procesor pe simulare; cu prioritatea cea mai mică, pe un calculator plin, ele pot ține și un sfert de oră


class PreaPutin(RuntimeError):
    """Regula nu are din ce fi judecată: nu se calculează și nu se numără la prag."""


class Proces:
    """`ceas` (ms), `net` și `limita_s` se pot înlocui în teste."""

    def __init__(self, dosar, net=None, ceas=registru.acum_ms, oprire=None, limita_s=LIMITA_S):
        self.d, self.ceas, self.oprire, self.limita_s = Path(dosar), ceas, oprire or threading.Event(), limita_s
        self.net = net or aduce.Retea(oprire=self.oprire)
        self.R = registru.Registru(self.d, scrie=True)
        self.st = registru.citeste_json(self.d / "stare.json", {}) or {}
        self._P, self.lucreaza, self._acoperit = None, None, None

    @property
    def P(self) -> Panou:
        if self._P is None:
            self._P = Panou(self.d / "panou")
            if self.st.get("istoric") != self._P.istoric:    # istoric mai lung decât la calculul lor: cele care nu au avut din ce fi judecate se refac acum, nu la data lor, cu numărul de ordine pe care îl au
                for x in self.R.toate("SELECT id, regula, rezultat FROM simulari WHERE stare IN ('gata','esec')"):
                    r = json.loads(x["rezultat"] or "{}")
                    if r.get("istoric") or "n" in r and (r["n"] < acoperire.MIN_VAZUT or json.loads(x["regula"])["univers"]["clasa"] in CU_ACTIV):
                        self.R.db.execute("UPDATE simulari SET urmatoarea=? WHERE id=?", (self.ceas(), x["id"]))
                self.st["istoric"] = self._P.istoric
        return self._P

    # ---------- stare ----------
    def scrie_stare(self, **nou):
        R, t = self.R, self.ceas()
        self.st.update(nou)
        cerute, trecute = R.cate("SELECT COUNT(*) n FROM simulari WHERE NOT (stare='esec' AND nr IS NULL)"), R.cate("SELECT COUNT(*) n FROM simulari WHERE trece=1")      # ce nu s-a putut judeca nu ridică pragul
        u = R.una("SELECT * FROM simulari WHERE gata_la IS NOT NULL ORDER BY gata_la DESC LIMIT 1")
        u = registru.curat(u, R) if u else None
        rez = R.toate("SELECT id, nume, rezultat, urmatoarea FROM simulari WHERE rezerva=1 ORDER BY urmatoarea LIMIT 40")
        urm = R.una("SELECT MIN(urmatoarea) x FROM simulari WHERE stare IN ('gata','esec')")["x"]
        vii = R.brate()
        if self._P is not None:
            if self._acoperit != self._P.ora_max // 24:      # o dată pe zi
                self._acoperit, self.st["acoperire"] = self._P.ora_max // 24, acoperire.socoteste(self._P, dovada.ASCUNS_ZILE)
            self.st.update(serii=self._P.cu_istoric(), piete=int(self._P.vii.sum()), piete_istoric=int((~self._P.activ).sum()), ore=int(self._P.ora_max), date_pana=dovada.zi_text(self._P.ora_max))
        text = "Nu s-a cerut încă nicio simulare." if not cerute else f"{cerute} {'simulare cerută' if cerute == 1 else 'simulări cerute'}, {trecute} {'a trecut' if trecute == 1 else 'au trecut'}; {len(vii)} {'braț viu' if len(vii) == 1 else 'brațe vii'}."
        self.st.update(versiune=1, scris_la=t, stare="lucreaza" if self.lucreaza else "gata", text=("Se calculează acum: " + self.lucreaza["nume"] + ". " if self.lucreaza else "") + text, cerute=cerute, trecute=trecute,
                       azi=R.cate("SELECT COUNT(*) n FROM simulari WHERE ceruta_la>=?", t - t % 86_400_000), cel_mult_azi=PE_ZI, prag_t=round(dovada.prag(max(cerute, 1)), 2), lucreaza=self.lucreaza,
                       in_coada=R.toate("SELECT id, nume, ceruta_la FROM simulari WHERE stare='asteapta' ORDER BY ceruta_la, rowid"),
                       ultima={k: u[k] for k in ("id", "nume", "in_cuvinte", "cine", "gata_la", "stare", "trece", "simulare", "text")} if u else None,
                       brate=[{k: b[k] for k in ("id", "nume", "in_cuvinte", "pornit_la", "capital", "net_usd", "tranzactii", "net_pb", "castigatoare_pct", "asteptat_pb", "porniri", "deschise")} for b in vii],
                       asteapta_brat=[{"id": x["id"], "nume": x["nume"], "de_la": x["trece_din"]} for x in R.asteapta_brat()], de_inchis=R.cate("SELECT COUNT(*) n FROM brat_tranzactii t JOIN brate b ON b.id=t.brat WHERE t.inchisa_la IS NULL AND b.oprit_la IS NOT NULL"),
                       rezerva=[{"id": x["id"], "nume": x["nume"], "t": (json.loads(x["rezultat"] or "{}")).get("t"), "urmatoarea": x["urmatoarea"]} for x in rez], urmatoarea_rezerva=urm)
        registru.scrie_json(self.d / "stare.json", self.st)

    def _liber(self) -> bool:
        return not self.oprire.is_set() and not fereastra(self.ceas() / 1000, 30) and not teste_in_curs(self.d.parent, self.ceas() / 1000)

    # ---------- lucrările ----------
    def ia_coada(self):
        """Cererile din dosar intră în registru (acolo capătă număr), apoi fișierele lor dispar."""
        for f in _coada(self.d):
            x = registru.citeste_json(f)
            if isinstance(x, dict) and {"id", "regula", "cine", "de_ce", "ceruta_la"} <= set(x):
                self.R.adauga(x)
                self.R.db.execute("UPDATE simulari SET stare='asteapta' WHERE id=? AND stare='esec'", (x["id"],))
            for _ in range(20):
                try:
                    f.unlink(missing_ok=True)
                    break
                except PermissionError:
                    time.sleep(0.05)

    def simuleaza(self, x: dict):
        r, t0, c0 = json.loads(x["regula"]), time.monotonic(), time.process_time()
        self.lucreaza = {"id": x["id"], "nume": x["nume"], "de_la": self.ceas()}
        self.R.db.execute("UPDATE simulari SET stare='lucreaza' WHERE id=?", (x["id"],))
        self.scrie_stare()

        def puls():
            if time.process_time() - c0 > self.limita_s or time.monotonic() - t0 > 5 * self.limita_s:
                raise calcul.PreaMult(f"a cerut mai mult de {self.limita_s:g} secunde de calcul")
            if self.oprire.is_set():
                raise aduce.Oprit()
        try:
            P = self.P
            lipsa = acoperire.verdict(r, acoperire.exact(P, r, dovada.ASCUNS_ZILE), self.ceas() / 1000, self.st.get("acoperire"))
            if lipsa:
                raise PreaPutin(lipsa["motiv"], lipsa["de_la"])
            T = calcul.tranzactii(P, r, calcul.semnale(P, r, puls=puls), puls)
            nr = x["nr"] or self.R.cate("SELECT COUNT(*) n FROM simulari WHERE nr IS NOT NULL") + 1
            rez, ascuns = dovada.judeca(P, T, r, max(nr, self.R.cate("SELECT COUNT(*) n FROM simulari WHERE nr IS NOT NULL")))
            rez["nr"] = nr
            self.R.gata(x["id"], rez, ascuns, time.monotonic() - t0, self.ceas())
            if not rez["trece"] and rez["t"] <= 1:
                self.R.opreste_brat(x["id"], "la refacerea lunară nu mai ține", self.ceas())
            self.R.da_brate(self.ceas())
        except aduce.Oprit:
            self.R.db.execute("UPDATE simulari SET stare='asteapta' WHERE id=?", (x["id"],))
            raise
        except PreaPutin as e:
            self.R.prea_putin(x["id"], *e.args, self.ceas())
        except Exception as e:  # noqa: BLE001 — o simulare stricată nu le oprește pe celelalte
            if not isinstance(e, calcul.PreaMult):
                traceback.print_exc()
            self.R.esec(x["id"], str(e) if isinstance(e, calcul.PreaMult) else f"eroare de calcul ({type(e).__name__})", self.ceas())
        finally:
            self.lucreaza = None
        self.scrie_stare()

    def coada(self):
        self.ia_coada()
        self.R.db.execute("UPDATE simulari SET stare='asteapta' WHERE stare='lucreaza'")                                        # rămase de la o oprire bruscă
        for x in self.R.toate("SELECT * FROM simulari WHERE stare='asteapta' ORDER BY ceruta_la, rowid"):
            if not self._liber():
                return
            self.simuleaza(x)
        if not self.st.get("serii") or not self.st.get("acoperire") or self.st.get("istoric") != acoperire.fisiere(self.d / "panou"):
            _ = self.P
        self.scrie_stare()

    def ora(self):
        t = self.ceas()
        try:
            o = brat.ora(self.R, self.P, self.net, self.d, t)
            self.R.da_brate(t)                               # un braț oprit pe pierdere a lăsat un loc
            self.scrie_stare(ora_facuta=t // ORA_MS, eroare_ora=None)
            print(time.strftime("%Y-%m-%d %H:%M:%S"), "ora", o, flush=True)
        except (ConnectionError, OSError) as e:
            self.scrie_stare(ora_facuta=t // ORA_MS, eroare_ora=f"nu au venit prețurile ({type(e).__name__})")              # ora asta se sare; la următoarea se reia

    def zi(self):
        t, f = self.ceas(), self.st.get("zi_inceputa") or {}
        if not 0 <= t - f.get("la", 0) < 6 * ORA_MS:         # o aducere întreruptă de curând continuă de unde a rămas; una mai veche se ia de la capăt
            f = {"la": t, "piete": []}
        self.scrie_stare(panou_incercat_la=t)
        try:
            o, gata = aduce.adu_la_zi(self.P, self.net, t // ORA_MS - INCEPUT, self.st["panou_la"] // ORA_MS - INCEPUT if self.st.get("panou_la") else None, set(f["piete"]))
        except (ConnectionError, OSError) as e:
            self.scrie_stare(eroare_zi=f"datele zilei nu au venit ({type(e).__name__})")
            return
        self.scrie_stare(**({"panou_incercat_la": 0, "zi_inceputa": {"la": f["la"], "piete": gata}} if o["oprit"] else {"panou_la": f["la"], "zi_inceputa": None}), eroare_zi=None, ultima_aducere=o)      # întreruptă: se reia la prima pornire
        print(time.strftime("%Y-%m-%d %H:%M:%S"), "zi", o, flush=True)

    def rezerva(self):
        """Refacerile, pe istoricul adus la zi: ce trece și ce e în rezervă, la 30 de zile; restul, la 90; ce nu avea destul istoric, când are. Una care trece acum primește singură un braț, sau se așază la rând pentru unul."""
        for x in self.R.toate("SELECT * FROM simulari WHERE urmatoarea<=? AND stare IN ('gata','esec') ORDER BY urmatoarea", self.ceas()):
            if not self._liber():
                return
            self.simuleaza(x)

    def ruleaza(self) -> int:
        """Face pe rând ce e de făcut, până nu mai e nimic. Întoarce câte lucrări a făcut."""
        n = 0
        facute = set()
        while self._liber():
            L = [x for x in de_facut(self.d, self.ceas()) if x == "coada" or x not in facute]
            if not L:
                break
            k = next(x for x in ("ora", "coada", "zi", "rezerva") if x in L)
            if k != "coada":
                facute.add(k)
            try:
                getattr(self, k)()
            except aduce.Oprit:
                break
            n += 1
            if n > 200:
                break
        return n

    def inchide(self):
        self.lucreaza = None
        try:
            self.scrie_stare()
        finally:
            self.R.inchide()


def ruleaza(dosar, oprire) -> int:
    p = Proces(dosar, oprire=oprire)
    try:
        n = p.ruleaza()
        print(time.strftime("%Y-%m-%d %H:%M:%S"), "gata, lucrări:", n, "proces", os.getpid(), flush=True)
    finally:
        p.inchide()
    return 0


__all__ = ["Proces", "ruleaza", "in_cuvinte"]
