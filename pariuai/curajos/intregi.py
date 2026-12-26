"""Tranzacțiile întregi, pentru ecran: de la deschidere până când poziția ajunge la zero, oricâte umpleri ar fi avut. Cele cu rezultatul sub 1 USD se strâng la un loc, pe zi: sunt sute și nu spun nimic una
câte una. Banii nu se socotesc aici: rezultatul e cel scris de cont la încheierea poziției."""
from __future__ import annotations

import math
from collections import deque

from .parcurs import zi_ro

MIC_USD, MARI, MICI = 1.0, 40, 30                            # câte se țin pentru ecran din fiecare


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

    def ecran(self, t) -> dict:
        a = self.azi if self.azi["zi"] == zi_ro(t) else {"buc": 0, "n": 0, "net": 0.0, "ale": []}
        return {"mari": list(self.mari)[::-1], "mici": {"umpleri": a["buc"], "n": a["n"], "net": _r(a["net"]), "ale": a["ale"], "lista": [x for x in reversed(self.mici) if zi_ro(1000 * x["inchisa_la"]) == a.get("zi")]}}

    def stare(self) -> dict:
        return {"vii": [[*k, x] for k, x in self.vii.items()], "mari": list(self.mari), "mici": list(self.mici), "azi": self.azi}

    def reia(self, d, c, cont):
        """Din starea scrisă; prima oară, din registru (`c` = legătura la bază): ultimele poziții încheiate, cu umplerile lor."""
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
