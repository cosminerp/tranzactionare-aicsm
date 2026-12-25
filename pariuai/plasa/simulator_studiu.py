"""Simulatorul studiului (sim3.c, varianta R), scris în Python pentru o singură piață, ca proba live să se compare cu el pe tranzacțiile acelorași zile. Aceleași formule, aceeași ordine.

Ce presupune: cunoaște cel mai bun preț la începutul valului (prima tranzacție a valului), marcajul Kraken de acum o secundă, stă cu 7 pb în spatele lui și cu S/2 + k·sigma sub marcaj;
se umple numai când o tranzacție trece STRICT prin prețul lui; iese la cel mai bun preț al părții opuse, nu sub marcaj; după o umplere ordinul se reface după o secundă.
Verificat umplere cu umplere față de programul C din studiu (vezi testul)."""
from __future__ import annotations

import math

PAR = dict(Q=100.0, cap=300.0, fm=2.0, ft=5.0, slip=1.0, k_inc=1.0, A1=240.0, A2=1440.0, part=0.05, min_usd=10.0, dbb=7.0, lat=1000)


class StareSim:
    __slots__ = ("pos", "bani", "tdes", "rest", "tr", "rulat", "f", "eq")

    def __init__(self, d=None):
        self.pos = self.bani = self.tdes = self.rulat = self.f = self.eq = 0.0
        self.rest, self.tr = [-1.0, -1.0], [0, 0]
        for k, v in (d or {}).items():
            setattr(self, k, v)

    def dict(self):
        return {k: getattr(self, k) for k in self.__slots__}


def simuleaza(s: StareSim, tr, minute, pas, adv, par=PAR, umpleri=None):
    """Rulează minutele date, în ordine. Întoarce lista câștigurilor pe zile UTC încheiate și umplerile.

    tr: listă de (t ms, parte 0 = vânzare grăbită / 1 = cumpărare grăbită / 2, 3 = ordin nou care ne-ar lovi, preț în pași, primul preț al valului, cantitate, marcajul din clipa aceea)
        (cele dinaintea primului minut nu se execută, dar spun marcajul de acum o secundă la început)
    minute: listă de (T ms, V = prețul de evaluare la T, w = distanța în pb sau 0, hs = jumătate de spread, deschide 0/1, rata de finanțare dacă începe o oră, V la T + 1 min)"""
    o = [] if umpleri is None else umpleri
    Q, cap, A1, A2, dbb, lat = par["Q"], par["cap"], par["A1"], par["A2"], par["dbb"], par["lat"]
    i, n, k2 = 0, len(tr), 0.0
    zile = []
    for T, V, w, hs, deschide, rata, V1 in minute:
        if T % 86400000 == 0:
            s.rulat = 0.0
        if V > 0:
            s.f = V
        else:
            w = 0.0
        if rata and s.pos:
            s.bani -= s.pos * V * rata
        if s.pos and (T - s.tdes) / 60000.0 >= A2:
            sg = 1 if s.pos > 0 else -1
            px, qv = V * (1 - sg * (hs + par["slip"]) * 1e-4), abs(s.pos)
            s.bani += s.pos * px - qv * px * par["ft"] * 1e-4
            o.append((T + lat, -sg, 4, px, qv, 1))
            s.pos, s.rest, s.tr = 0.0, [-1.0, -1.0], [T + lat, T + lat]
        while i < n and tr[i][0] < T:
            i += 1
        while i < n and tr[i][0] < T + 60000:
            t, fe, pr, ep0, qe, mk = tr[i]
            i += 1
            if fe < 2 and mk > 0:
                k2 = mk
            if not w > 0 and s.pos == 0:
                continue
            if not k2 > 0:
                continue
            if fe >= 2:
                f = k2
            else:                                            # marcajul de acum o secundă, interpolat între marcajele tranzacțiilor vecine
                j, e = i - 2, i - 1
                while j >= 0 and e - j < 400 and not (tr[j][1] < 2 and tr[j][5] > 0 and tr[j][0] <= t - lat):
                    j -= 1
                if j < 0 or e - j >= 400:
                    continue
                tp, kp = tr[j][0], tr[j][5]
                j += 1
                while j < e and not (tr[j][1] < 2 and tr[j][5] > 0):
                    j += 1
                kn = tr[j][5] if tr[j][5] > 0 and tr[j][1] < 2 else mk
                tn = tr[j][0]
                f = kp + (kn - kp) * ((t - lat - tp) / (tn - tp)) if tn > tp else kp
            sid = fe & 1                                     # 0: cumpărarea noastră, lovită de vânzători; 1: vânzarea noastră
            sg = 1 if sid == 0 else -1
            pu = s.pos * f
            v = (t - s.tdes) / 60000.0 if s.pos else 0.0
            ww = w if w > 0 else hs + 5
            u = max(-1.0, min(1.0, pu / cap))
            inch = pu * sg < 0
            d = 0.0 if inch else max(ww + sg * par["k_inc"] * u * ww, 0.5 * ww)
            P, g = f * (1 - sg * d * 1e-4), ep0 * (1 - sg * (0.0 if inch else dbb) * 1e-4)
            if sid == 0:
                iP = min(math.floor(P / pas + 1e-6), math.floor(g + 1e-6))
            else:
                iP = max(math.ceil(P / pas - 1e-6), math.ceil(g - 1e-6))
            if inch:
                Qd = abs(pu)
            else:
                Qd = min(Q, cap - abs(pu)) if deschide and w > 0 and s.rulat < par["part"] * adv else 0.0
                if Qd < par["min_usd"]:
                    Qd = 0.0
            if s.rest[sid] < 0 or t >= s.tr[sid] or s.rest[sid] > Qd / f:
                s.rest[sid] = Qd / f
            if not s.rest[sid] > 0:
                continue
            if not ((iP > pr if sid == 0 else iP < pr) if fe < 2 else (iP >= pr if sid == 0 else iP <= pr)):
                continue
            q = min(s.rest[sid], qe)
            px, a = iP * pas, abs(s.pos)
            s.rest[sid] -= q
            s.tr[sid] = t + lat
            if s.pos * sg >= 0:
                s.tdes = (s.tdes * a + t * q) / (a + q)
            elif q > a:
                s.tdes = t
            s.pos += sg * q
            if abs(s.pos) * px < 1e-6:
                s.pos = 0.0
            s.bani -= sg * q * px + q * px * par["fm"] * 1e-4
            s.rulat += q * px
            o.append((t, sg, fe & 2, px, q, int(inch)))
        if (T + 60000) % 86400000 == 0:
            e = s.bani + s.pos * V1
            zile.append(e - s.eq)
            s.eq = e
    return zile, o


def valuri(tr):
    """Din (t, parte, preț, cantitate, marcaj): adaugă primul preț al valului (aceeași parte, pauze de cel mult 10 ms), ca în studiu."""
    o, ant, p0 = [], None, None
    for t, fe, pr, q, mk in tr:
        if ant is None or fe != ant[1] or t - ant[0] > 10:
            p0 = pr
        ant = (t, fe)
        o.append((t, fe, pr, p0, q, mk))
    return o
