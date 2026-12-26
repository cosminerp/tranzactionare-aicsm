"""Tranzacțiile întregi, pentru ecran: de la deschidere până când poziția ajunge la zero, oricâte umpleri ar fi avut. Cele cu rezultatul sub 1 USD se strâng la un loc, pe zi: sunt sute și nu spun nimic una
câte una. Banii nu se socotesc aici: rezultatul e cel scris de cont la încheierea poziției."""
from __future__ import annotations

import math
from collections import deque
from statistics import median

from .parcurs import zi_ro

MIC_USD, MARI, MICI = 1.0, 40, 30                            # câte se țin pentru ecran din fiecare
PRAGURI, MASURA = (20, 50, 100), 400                         # USD; câte încheieri se țin pentru măsură, la fiecare jucător
CERUTA = "viață nouă cerută"                                 # așa începe motivul unei vieți oprite din comenzi (`casa.VIATA`)


def _r(x, n=2):
    return round(x, n) if x is not None and math.isfinite(x) else None


def _din_registru(c, cont, j, pf, s, a, b) -> dict:
    """Câți USD au intrat, din câte umpleri, de ce și cu ce levier: din registru, între orele ei (ms)."""
    n, bani = c.execute("SELECT COUNT(*), SUM(CASE WHEN sens=? THEN usd END) FROM umpleri WHERE t BETWEEN ? AND ? AND cont=? AND jucator=? AND piata=?", (s, a, b, cont, j, pf)).fetchone()
    q = c.execute("SELECT de_ce, levier FROM tranzactii WHERE t BETWEEN ? AND ? AND cont=? AND jucator=? AND piata=? AND ce='deschide' LIMIT 1", (a, b, cont, j, pf)).fetchone() or ("", None)
    return {"usd": bani, "buc": max(n - 1, 0), "de_ce": q[0], "levier": q[1]}


class Intregi:
    def __init__(self):
        self.vii: dict = {}                                  # (jucător, piață) -> poziția deschisă acum: {usd intrați, buc, de_ce, levier, siguranta_pct}
        self.mari, self.mici = deque(maxlen=MARI), deque(maxlen=MICI)
        self.azi = {"zi": None, "buc": 0, "n": 0, "net": 0.0, "ale": []}
        self.masura: dict = {}                               # jucător -> ultimele încheieri, [net, ore]; fără cele tăiate de o viață nouă, care nu spun cât aduce o poziție lăsată până la capăt
        self.taiate, self.taiem = 0, False

    def _masoara(self, j, net, a, b):
        self.masura.setdefault(j, deque(maxlen=MASURA)).append([net, max(b - (a or b), 0) / 3.6e6])

    def umplere(self, d):
        """Chemată după fiecare umplere (și după `pozitie`, dacă ea a încheiat una)."""
        k, s, dupa = (d["jucator"], d["piata"]), d["sens"], d["poz_dupa"]
        if abs(dupa) * d["pret"] < 1e-6:
            return
        x = self.vii.setdefault(k, {"usd": 0.0, "buc": 0})
        x["buc"] += 1
        if dupa * s > 0:
            i = d["info"] or {}
            x["usd"] += min(d["cant"], abs(dupa)) * d["pret"]
            for c in ("de_ce", "levier", "siguranta_pct"):
                if x.get(c) is None and i.get(c) not in (None, ""):
                    x[c] = i[c]

    def pozitie(self, d, x=None):
        """O poziție a ajuns la zero; umplerea care a încheiat-o nu a trecut încă prin `umplere`."""
        if x is None and self.taiem:
            self.taiate += 1
        elif x is None:
            self._masoara(d["jucator"], d["net"], d["deschisa_la"], d["inchisa_la"])
        x = x or self.vii.pop((d["jucator"], d["piata"]), None) or {}
        r = {"piata": d["piata"], "sens": "LONG" if d["sens"] > 0 else "SHORT", "jucator": d["jucator"], "usd": _r(x.get("usd")), "net": _r(d["net"]), "deschisa_la": d["deschisa_la"] // 1000, "inchisa_la": d["inchisa_la"] // 1000,
             "buc": x.get("buc", 1) + 1, "levier": x.get("levier"), "siguranta_pct": _r(d["siguranta_pct"], 1), "de_ce": x.get("de_ce") or ""}
        if abs(d["net"]) >= MIC_USD:
            self.mari.append(r)
            return
        self.mici.append(r)
        z = zi_ro(d["inchisa_la"])
        if self.azi["zi"] != z:
            self.azi = {"zi": z, "buc": 0, "n": 0, "net": 0.0, "ale": []}
        a = self.azi
        a.update(buc=a["buc"] + r["buc"], n=a["n"] + 1, net=a["net"] + d["net"], ale=a["ale"] if d["jucator"] in a["ale"] else [*a["ale"], d["jucator"]])

    def _cifre(self, j, L) -> dict:
        N = [x[0] for x in L]
        jum = lambda v: _r(median(v)) if v else None  # noqa: E731
        return {"id": j, "sub_1": sum(abs(x) < 1 for x in N), "castig": jum([x for x in N if x > 0]), "pierdere": jum([x for x in N if x < 0]),  "n": len(N), "plus": sum(x > 0 for x in N), "net": _r(math.fsum(N)), "obisnuit": _r(median(map(abs, N))), "ore": _r(median(x[1] for x in L), 1),
                "praguri": [[p, sum(x >= p for x in N), sum(x <= -p for x in N)] for p in PRAGURI]}

    def ecran(self, t) -> dict:
        a = self.azi if self.azi["zi"] == zi_ro(t) else {"buc": 0, "n": 0, "net": 0.0, "ale": []}
        return {"masura": {"ale": [self._cifre(j, L) for j, L in sorted(self.masura.items(), key=lambda q: -len(q[1])) if L], "taiate": self.taiate,
                           "toate": self._cifre("toate", [x for L in self.masura.values() for x in L]) if any(self.masura.values()) else None}, "mari": list(self.mari)[::-1], "mici": {"umpleri": a["buc"], "n": a["n"], "net": _r(a["net"]), "ale": a["ale"], "lista": [x for x in reversed(self.mici) if zi_ro(1000 * x["inchisa_la"]) == a.get("zi")]}}

    def stare(self) -> dict:
        return {"vii": [[*k, x] for k, x in self.vii.items()], "mari": list(self.mari), "mici": list(self.mici), "azi": self.azi, "masura": {j: list(L) for j, L in self.masura.items()}, "taiate": self.taiate}

    def reia(self, d, c, cont):
        """Din starea scrisă; prima oară, din registru (`c` = legătura la bază): ultimele poziții încheiate, cu umplerile lor."""
        if d and "masura" in d:
            self.masura, self.taiate = {j: deque(L, maxlen=MASURA) for j, L in d["masura"].items()}, d["taiate"]
        elif c is not None:
            for j, net, a, b, cum, motiv in c.execute("SELECT p.jucator, p.net, p.deschisa_la, p.inchisa_la, u.cum, v.motiv FROM pozitii_inchise p LEFT JOIN umpleri u ON u.cont=p.cont AND u.nr=p.nr "
                                                      "LEFT JOIN vieti v ON v.cont=p.cont AND v.nr=p.viata WHERE p.cont=? AND p.net IS NOT NULL ORDER BY p.nr", (cont,)).fetchall():
                if cum == 5 and (motiv or "").startswith(CERUTA):
                    self.taiate += 1
                else:
                    self._masoara(j, net, a, b)
        if d:
            self.vii = {(j, pf): x for j, pf, x in d["vii"]}
            self.mari.extend(d["mari"])
            self.mici.extend(d["mici"])
            self.azi = d["azi"]
            for r in (r for r in (*self.mari, *self.mici) if r["usd"] is None):      # deschisă înainte să existe lista: suma și motivul stau în registru
                x = _din_registru(c, cont, r["jucator"], r["piata"], 1 if r["sens"] == "LONG" else -1, 1000 * r["deschisa_la"], 1000 * r["inchisa_la"] + 999)
                r.update(usd=_r(x["usd"]), buc=x["buc"] + 1, levier=x["levier"], de_ce=x["de_ce"] or "")
            return
        L = c.execute("SELECT jucator, piata, sens, deschisa_la, inchisa_la, siguranta_pct, net FROM pozitii_inchise WHERE cont=? ORDER BY nr DESC LIMIT 300", (cont,)).fetchall()
        mari = 0
        for j, pf, s, a, b, sig, net in L:
            mari += abs(net) >= MIC_USD
            if mari > MARI:
                break
            self.vii[(j, pf, b)] = _din_registru(c, cont, j, pf, s, a, b)
        for j, pf, s, a, b, sig, net in reversed(L):
            x = self.vii.pop((j, pf, b), None)
            if x is not None:
                self.pozitie({"jucator": j, "piata": pf, "sens": s, "deschisa_la": a or b, "inchisa_la": b, "siguranta_pct": sig, "net": net}, x)
