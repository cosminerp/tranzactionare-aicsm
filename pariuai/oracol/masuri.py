"""Ce iese din comun pe o listă de piețe citită cam o dată pe minut: prețul, volumul, pozițiile deschise, finanțarea. Fiecare piață se compară cu ea însăși, nu cu altele.

- prețul: mișcarea pe 5 minute, de cel puțin 6 ori cât abaterea ei obișnuită (și cel puțin 0,6%);
- volumul: cât a crescut într-un sfert de oră volumul pe 24 de ore, față de un sfert de oră mediu (de cel puțin 5 ori). E o margine de jos: ce iese din urma celor 24 de ore se scade;
- pozițiile deschise: bucăți, nu dolari (ca prețul să nu le miște), pe jumătate de oră, cel puțin 10%;
- finanțarea: peste 0,05% pe oră.
Tăria 2–5 crește cu depărtarea de obișnuit. Aceeași piață nu e pomenită de două ori într-o oră pentru același lucru, decât dacă devine clar mai tare sau se întoarce."""
from __future__ import annotations

import math
from collections import deque

from .cititori import ev
from .unelte import ZI, bani, cate, de_ori, pret, procent

PRET, VOLUM, POZITII, FINANTARE = (6, 8, 12, 18), (5, 8, 15, 30), (10, 18, 30, 50), (.05, .1, .2, .4)


def tarie(x: float, praguri) -> float:
    """Sub primul prag 0; pragurile înseamnă 2, 3, 4 și 5, iar între ele crește drept."""
    if x < praguri[0]:
        return 0.0
    for i, (a, b) in enumerate(zip(praguri, praguri[1:])):
        if x < b:
            return round(2 + i + (x - a) / (b - a), 1)
    return 5.0


class Miscari:
    def __init__(self, unde="pe Kraken", volum_min=50_000.0, pozitii_min=100_000.0, multe=12):
        self.unde, self.volum_min, self.pozitii_min, self.multe = unde, volum_min, pozitii_min, multe
        self.p, self.var, self.spus = {}, {}, {}             # piața -> ultimele ~40 de minute; piața -> [media pătratelor mișcărilor pe 5 minute, câte]; (piața, fel) -> (când, tăria, sensul)

    def reia(self, piata, R):
        """Din istoria la minut a prețului [(t_aflat, t_produs, preț)]: cât se mișcă de obicei piața asta."""
        L = [(r[0], r[2]) for r in R if r[2] and r[2] > 0]
        j = 0
        for t, v in L:
            while L[j][0] < t - 330:
                j += 1
            if 270 <= t - L[j][0] <= 330:
                self._invata(piata, 100 * math.log(v / L[j][1]))

    def _invata(self, piata, r):
        v = self.var.setdefault(piata, [0.0, 0])
        v[1] += 1
        a = max(1 / v[1], 1 / 1000)                          # la început media simplă, apoi cu uitare (~11 ore la o citire pe minut)
        r = max(-5.0, min(5.0, r)) if v[1] > 30 else r       # o mișcare uriașă nu are voie să ridice mult ștacheta
        v[0] += a * (r * r - v[0])

    def _nou(self, t, piata, fel, tar, semn):
        u = self.spus.get((piata, fel))
        if u and t - u[0] < 3600 and tar < u[1] + 1 and (semn == u[2] or not semn):
            return False
        self.spus[piata, fel] = (t, tar, semn)
        return True

    @staticmethod
    def _acum(d, t, s):
        """Starea de acum `s` secunde (cu o toleranță de jumătate): None dacă nu era nicio citire pe atunci."""
        for x in reversed(d):
            if x[0] <= t - .9 * s:
                return x if t - x[0] <= 1.5 * s else None
        return None

    def vezi(self, t: float, piete: dict, cu_pret=lambda p: True) -> list:
        """`piete`: {piața: (preț, volumul pe 24 h în USD sau None, pozițiile deschise în bucăți sau None)}. Întoarce evenimentele. `cu_pret(piața)`: dacă mișcările de preț se spun de aici."""
        P, E = [], []
        for p, (x, vol, poz) in piete.items():
            if not x or x <= 0:
                continue
            d = self.p.setdefault(p, deque(maxlen=45))
            a = self._acum(d, t, 300)
            if a:
                r = 100 * math.log(x / a[1])
                v = self.var.get(p)
                if v and v[1] >= 60 and abs(r) >= .6:
                    z = tarie(abs(r) / max(math.sqrt(v[0]), .1), PRET)
                    z = max(z, 4.0 if abs(r) >= 10 else 0, 5.0 if abs(r) >= 20 else 0) if z else (3.0 if abs(r) >= 10 else 0)
                    if z and cu_pret(p) and self._nou(t, p, "preț", z, 1 if r > 0 else -1):
                        P.append((z, p, r, x))
                elif abs(r) >= 5 and cu_pret(p) and self._nou(t, p, "preț", 3.0, 1 if r > 0 else -1):      # încă nu știm cât se mișcă de obicei
                    P.append((3.0, p, r, x))
                self._invata(p, r)
            a = self._acum(d, t, 900)
            if a and vol and a[2] and vol - a[2] >= self.volum_min:
                ori = (vol - a[2]) / max(a[2] / 96, 1.0)
                z, r = tarie(ori, VOLUM), 100 * math.log(x / a[1])
                semn = (1 if r > 0 else -1) if abs(r) >= 1 else 0
                if z and self._nou(t, p, "volum", z, semn):
                    E.append(ev("volum", f"{p}: în 15 minute s-au tranzacționat {self.unde} cel puțin {bani(vol - a[2])}, {de_ori(ori)} mai mult ca de obicei"
                                + (f", iar prețul {'a urcat' if r > 0 else 'a coborât'} cu {procent(abs(r), 1, False)}" if semn else ""),
                                [p], semn or None, z, t, f"{p}|{int(t) // 60}", pe_scurt=f"un volum {de_ori(ori)} mai mare", ori=round(ori, 1), usd=round(vol - a[2]), pret_pct=round(r, 2)))
            a = self._acum(d, t, 1800)
            if a and poz and a[3] and abs(poz - a[3]) * x >= self.pozitii_min:
                s = 100 * (poz / a[3] - 1)
                z, r = tarie(abs(s), POZITII), 100 * math.log(x / a[1])
                if z and self._nou(t, p, "poziții", z, 1 if s > 0 else -1):
                    E.append(ev("poziții", f"{p}: pozițiile deschise {self.unde} {'au crescut' if s > 0 else 'au scăzut'} cu {procent(abs(s), 0, False)} în jumătate de oră, la {bani(poz * x)}"
                                f"; prețul {procent(r)}", [p], None, z, t, f"{p}|{int(t) // 60}", pe_scurt=f"poziții deschise cu {procent(abs(s), 0, False)} mai {'multe' if s > 0 else 'puține'}",
                                pozitii_pct=round(s, 1), usd=round(poz * x), pret_pct=round(r, 2)))
            d.append((t, x, vol, poz))
        for p in [p for p in self.p if p not in piete]:
            del self.p[p]
        P.sort(key=lambda q: (-q[0], -abs(q[2])))
        sus = sum(q[2] > 0 for q in P)
        if len(P) >= self.multe and max(sus, len(P) - sus) >= .7 * len(P):      # s-a mișcat toată piața: un singur eveniment, nu zeci
            semn, med = (1 if sus * 2 > len(P) else -1), sorted(abs(q[2]) for q in P)[len(P) // 2]
            return E + [ev("preț", f"Toată piața {'urcă' if semn > 0 else 'coboară'} deodată: {cate(len(P), 'piață', 'piețe', True)} {self.unde}, cu {procent(med, 1, False)} în 5 minute la mijlocul listei; "
                           f"cel mai mult {P[0][1]}, {procent(P[0][2])}", [], semn, min(5.0, max(3.0, P[len(P) // 2][0] + 1)), t, f"toate|{int(t) // 60}", cate=len(P), mijloc_pct=round(med * semn, 2),
                           miscari={q[1]: round(q[2], 2) for q in P[:40]})]
        return [ev("preț", f"{p} {'a urcat' if r > 0 else 'a coborât'} cu {procent(abs(r), 1, False)} în 5 minute {self.unde}, la {pret(x)}", [p], 1 if r > 0 else -1, z, t, f"{p}|{int(t) // 60}",
                   pe_scurt=f"o {'urcare' if r > 0 else 'coborâre'} de {procent(abs(r), 1, False)} în 5 minute", pret_pct=round(r, 2), pret=x) for z, p, r, x in P] + E


def finantare(p: str, pe_ora: float, unde: str, t: float) -> dict | None:
    """Eveniment când finanțarea (fracțiune pe oră, + = plătește LONG) iese din comun. Cel mult unul pe zi pentru fiecare treaptă de tărie: cheia lui o spune, deci nici o repornire nu îl repetă."""
    z = tarie(abs(100 * pe_ora), FINANTARE)
    if not z:
        return None
    return ev("finanțare", f"{p}: {unde}, cine stă {'LONG' if pe_ora > 0 else 'SHORT'} plătește {procent(abs(100 * pe_ora), 2, False)} pe oră (cam {procent(abs(2400 * pe_ora), 1, False)} pe zi)", [p], None, z, t,
              f"{p}|{int(t) // ZI}|{int(z)}|{pe_ora > 0}", pe_scurt=f"o finanțare de {procent(100 * pe_ora, 2)} pe oră", pe_ora_pct=round(100 * pe_ora, 4))


__all__ = ["Miscari", "finantare", "tarie"]
