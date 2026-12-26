"""Jucătorul „oracol”: strânge semnalele mai multor cititori (`cititori/`: anunțuri, știri, momente) și le dă contului, care le socotește suma și levierul (`convingere.hotaraste`).

Fiecare fel de semnal se verifică separat: ce siguranță a zis, câte au ieșit, câte au fost. Un fel nou joacă întâi într-un cont de probă, câte 200 USD; intră în contul mare după cel puțin 30 de tranzacții
de probă ieșite pe plus la un loc și, dacă nu vine cu un studiu în spate, numai cu destulă dovadă (t peste 1; un cititor poate cere mai mult: `cere`, `dovedit`). Acolo suma o dă `hotaraste`, dar toate tranzacțiile felului țin la un loc cel mult 1× contul
la primele 30, cel mult 2× de la 30 la 100 și abia apoi cât spune regula obișnuită; un fel care la un loc e pe minus în contul mare rămâne la 1×, oricâte tranzacții ar avea. Toate felurile cu un astfel de
plafon țin împreună cel mult 2× contul, oricâte ar fi. Dacă în contul mare ultimele 30 ies pe minus, felul se întoarce la probă și o ia de la capăt.
Fără cititori jucătorul nu există."""
from __future__ import annotations

import copy
import math
from collections import deque

from . import cititori
from .convingere import Oportunitate
from .jucator import Jucator
from .plasa_mare import cate

PROBE, PROBA_USD = 30, 200.0
VECHI = 100                                                  # după atâtea tranzacții în contul mare un fel de semnal nu mai e nou
FEL = {"unde": "proba", "n": 0, "zis": 0.0, "iesit": 0, "net_pb": 0.0, "n_cont": 0, "net_cont": 0.0}
GRESELI_ORA = 20


def _t(L) -> float:
    """t-ul mediei: de câte ori își depășește eroarea."""
    n, m = len(L), sum(L) / len(L)
    ab = math.sqrt(sum((x - m) ** 2 for x in L) / (n - 1)) if n > 1 else 0.0
    return m / ab * math.sqrt(n) if ab > 1e-9 else 99.0 if n > 1 and m > 0 else 0.0


class Oracol(Jucator):
    id, nume = "oracol", "Oracolul"

    def __init__(self, piete, dosar, config, clase=()):
        super().__init__(piete, dosar, config)
        self.cititori = [c(piete, dosar, config) for c in clase]
        self.proba = None                                    # contul de probă, pus de gazdă
        self.feluri: dict = {}                               # „cititor.fel” -> {unde, n, zis (suma siguranțelor), iesit (câte pe plus), net_pb (suma), n_cont și net_cont (de când a intrat în contul mare),
        #                                                      proba: rezultatele probei de acum, cont: ultimele 30 din contul mare}
        self.opriti: dict = {}
        self._greseli: dict = {}

    # ---------- cititorii ----------
    def _cheama(self, c, f, *a):
        """O greșeală a unui cititor nu îi atinge pe ceilalți; după 20 într-o oră tace până la repornire."""
        if c.id in self.opriti:
            return ()
        try:
            return f(*a) or ()
        except Exception as e:  # noqa: BLE001
            t = self.gazda.ceas_ms()
            L = self._greseli.setdefault(c.id, deque(maxlen=GRESELI_ORA))
            L.append(t)
            self.gazda.eroare(f"cititorul {c.nume}", e)
            if len(L) == GRESELI_ORA and t - L[0] < 3600000:
                self.opriti[c.id] = f"oprit după {GRESELI_ORA} erori într-o oră"
            return ()

    def _aduna(self, t, ce, *a) -> list:
        o = []
        for c in self.cititori:
            for op in self._cheama(c, getattr(c, ce), t, *a):
                if not isinstance(op, Oportunitate) or not op.fel.startswith(c.id + ".") or op.piata not in self.piete:
                    self.gazda.eroare(f"cititorul {c.nume}", f"semnal nepotrivit: {op!r}"[:200])
                    continue
                op = self._drumul(op, t)
                if op is not None:
                    o.append(op)
        return o

    def la_secunda(self, t_ms):
        return self._aduna(t_ms, "la_secunda")

    # ---------- probă sau contul mare ----------
    def _cere(self, fel) -> tuple:
        """(câte tranzacții de probă, peste ce t, dovada proprie a cititorului) ca un fel de semnal să intre în contul mare."""
        c = next((c for c in self.cititori if fel.startswith(c.id + ".")), None)
        n, t = getattr(c, "cere", None) or (PROBE, 1.0)
        return n, t, getattr(c, "dovedit", None) or (lambda _fel: True)

    def _fel(self, fel) -> dict:
        return self.feluri.setdefault(fel, {**FEL, "proba": [], "cont": []})

    def plafon_fel(self, fel):
        f = self._fel(fel)
        return 1.0 if f["n_cont"] < PROBE or f["net_cont"] <= 0 else 2.0 if f["n_cont"] < VECHI else None

    def _drumul(self, op, t):
        """Semnalul, pregătit pentru contul mare, sau None dacă felul lui e încă la probă (atunci se joacă acolo)."""
        f = self._fel(op.fel)
        op.jucator = self.id
        if f["unde"] == "proba":
            if self.proba is not None:
                self.proba.executant.primeste([copy.copy(op)], t)
            if self.gazda.povesti is not None:
                self.gazda.povesti("refuz", op, f"semnal de fel nou: se verifică întâi pe sume mici ({min(len(f['proba']), self._cere(op.fel)[0])} din {self._cere(op.fel)[0]})", None, t)
            return None
        if not op.n_dovezi:                                  # fără studiu în spate: dovada lui e proba
            op.n_dovezi, op.t_sursa = len(f["proba"]), _t(f["proba"])
        if self.proba is not None:
            op.mu_pb *= min(self.proba.calibrare.corectie(op.cheie), 1.0)      # cât din câștigul zis s-a adeverit la probă; mai departe corectează calibrarea contului mare
        return op

    def _noteaza(self, op, rez, unde):
        """Un rezultat, din contul mare sau de la probă."""
        for c in self.cititori:
            if op.fel.startswith(c.id + "."):
                self._cheama(c, c.rezultat, op, rez)
        if rez["motiv"] in ("neumplut", "viata") or not rez["usd"]:
            return
        f, net = self._fel(op.fel), float(rez["net_pb"])
        f["n"] += 1
        f["zis"] += rez.get("siguranta_pct") or 0.0
        f["iesit"] += net > 0
        f["net_pb"] += net
        f[unde].append(round(net, 2))
        f["proba"] = f["proba"][-500:]
        cate_, t_, dovedit = self._cere(op.fel)
        if unde == "proba" and f["unde"] == "proba" and len(f["proba"]) >= cate_ and sum(f["proba"]) > 0 and (op.n_dovezi or _t(f["proba"]) > t_) and dovedit(op.fel):
            f.update(unde="cont", cont=[], n_cont=0, net_cont=0.0)
            self._spune(f"{op.fel}: a trecut proba, intră în contul mare")
        elif unde == "cont":
            f["cont"] = f["cont"][-PROBE:]
            f["n_cont"] += 1
            f["net_cont"] += net
            if f["unde"] == "cont" and len(f["cont"]) >= PROBE and sum(f["cont"]) <= 0:
                f["unde"], f["proba"] = "proba", []
                self._spune(f"{op.fel}: ultimele {PROBE} au ieșit pe minus în contul mare, se întoarce la probă")

    def _spune(self, text):
        self.gazda.reg.eveniment(self.gazda.ceas_ms(), "oracol", text)
        if self.gazda.povesti is not None:
            self.gazda.povesti("invatat", text)

    def rezultat(self, op, rez):
        self._noteaza(op, rez, "cont")

    def opreste(self):
        for c in self.cititori:
            self._cheama(c, c.opreste)

    # ---------- repornire și ecran ----------
    def stare(self):
        return {"feluri": self.feluri, "cititori": {c.id: self._cheama(c, c.stare) or {} for c in self.cititori}}

    def reia(self, d):
        self.feluri = {k: {**FEL, **f} for k, f in (d.get("feluri") or {}).items()}
        for c in self.cititori:
            v = (d.get("cititori") or {}).get(c.id)
            if v:
                self._cheama(c, c.reia, v)

    def ecran(self):
        L = [{"fel": k, "unde": "contul mare" if f["unde"] == "cont" else "probă", "zis_pct": round(f["zis"] / f["n"], 1) if f["n"] else None, "iesit_pct": round(100 * f["iesit"] / f["n"], 1) if f["n"] else None, "n": f["n"],
              "net_pb": round(f["net_pb"] / f["n"], 1) if f["n"] else None, "proba": f"{min(len(f['proba']), self._cere(k)[0])} din {self._cere(k)[0]}", "cel_mult_ori_contul": self.plafon_fel(k) if f["unde"] == "cont" else None} for k, f in sorted(self.feluri.items())]
        mari = sum(f["unde"] == "cont" for f in self.feluri.values())
        cum = f"{cate(mari, 'Un fel de semnal joacă', 'feluri de semnale joacă')} în contul mare, {cate(len(L) - mari, 'unul se verifică', 'se verifică')} pe sume mici." if L else "Încă niciun semnal."
        return {"text": f"Citește {cate(len(self.cititori), 'o sursă', 'surse')}: {', '.join(c.nume for c in self.cititori)}. {cum}", "semnale": L, "cititori_opriti": self.opriti}


class OracolViu(Oracol):
    """Cu cel puțin un cititor care se uită la fiecare schimbare a pieței."""
    def la_eveniment(self, t_ms, pf, fel):
        return self._aduna(t_ms, "la_eveniment", pf, fel)


class Probator(Jucator):
    """Stă în contul de probă în locul Oracolului și îi trimite rezultatele."""
    id, nume = "oracol", "Oracolul, la probă"

    def __init__(self, oracol):
        super().__init__(oracol.piete, oracol.dosar, oracol.config)
        self.oracol = oracol

    def rezultat(self, op, rez):
        self.oracol._noteaza(op, rez, "proba")


def JUCATOR(piete, dosar, config):
    """Gazda cheamă asta ca pe o clasă; None dacă nu e niciun cititor."""
    clase = config.get("cititori") if config.get("cititori") is not None else cititori.gaseste(config["eroare"])
    if not clase:
        return None
    return (OracolViu if any(c.la_eveniment is not cititori.Cititor.la_eveniment for c in clase) else Oracol)(piete, dosar, config, clase)
