"""Jucătorul „Claude”: tranzacțiile pe care le hotărăște el la fiecare gândire, pe bani virtuali.

Dirijorul scrie `date/dirijor/tranzactii.json` (ce deschide, ce închide, fiecare cu număr și oră). Aici se citește, se verifică din nou față de toate limitele (`claude_limite.py`), oricine ar fi scris
fișierul, și se cere gazdei: suma e a lui Claude, tăiată dacă trece de o limită; levierul îl alege codul. Intrarea e imediată; stopul, ținta și orizontul le păzește executantul.
Un lucru care ține numai de clipă (datele pieței, spreadul, o poziție veche care încă se închide) se mai așteaptă, dar nu peste zece minute de la hotărâre. Ce nu se poate rămâne scris, cu motivul, și
Claude îl vede la gândirea următoare.

Martorul: la fiecare tranzacție, una pe hârtie, pe aceeași piață, din aceeași clipă, la același preț față de mijloc, cu același stop, aceeași țintă și același orizont, dar cu sensul tras la sorți
(sămânța e numărul hotărârii). Dacă sorții dau sensul lui Claude, e chiar tranzacția lui, până iese el mai devreme. Diferența dintre ei spune, după destule perechi, dacă alege mai bine decât banul."""
from __future__ import annotations

import json
import math
import random
import time
from pathlib import Path

from ..plasa.conturi import MAKER, TAKER
from . import claude_limite as LIM
from .convingere import Oportunitate, din_siguranta
from .executant import IESE, INTRA
from .jucator import Jucator
from .parcurs import zi_ro

PAS_MS, TINE_MINTE, UITATE_S = 2000, 200, 7200               # cât de des se uită la fișier; câte numere ține minte; ce e mai vechi de două ore nu se mai pomenește
INCHISE, REFUZURI = 30, 20
TAIAT = {"lichiditate": "registrul pieței e subțire", "marja": "marja liberă din cont", "levier": "locul liber din cont"}
CATEGORII = {"xStocks": "actiuni", "Equities": "actiuni", "Pre-IPO": "actiuni", "Indices": "indici", "Commodities": "marfuri", "Forex": "valute"}
CLASE = ("actiuni", "indici", "marfuri", "monede", "valute")
FISIER_PIETE = "piete_acum.json"                             # tabelul din care își alege Claude: toate piețele contului, din minut în minut
COLOANE = ("piata", "clasa", "pret", "h1_pct", "volum_usd", "spread_pb", "finantare_zi_pct", "directia_usd", "se_poate")


def rot(x, n=2):
    return round(x, n) if isinstance(x, (int, float)) and math.isfinite(x) else None


def usd(x) -> str:
    return f"{x:,.0f}".replace(",", ".")


def _gol() -> dict:
    return {"n": 0, "plus": 0, "usd": 0.0, "sens": {"LONG": [0, 0, 0.0], "SHORT": [0, 0, 0.0]}, "clase": {}, "martor": [0, 0.0, 0.0]}      # [câte, pe plus, USD]; martor: [perechi încheiate, Claude, martorul]


class Claude(Jucator):
    id, nume = "claude", "Claude"

    def __init__(self, piete, dosar, config):
        super().__init__(piete, dosar, config)
        config = config or {}
        self.fisier = Path(config.get("date") or Path(dosar).parent) / "dirijor" / "tranzactii.json"
        self.la_bursa = config.get("la_bursa", {})           # dicționarul gazdei, chiar el: se umple din mers, deci și gol se păstrează
        self.ceas_pc = time.time                             # vârsta unei hotărâri se socotește cu ceasul cu care a fost scrisă, al calculatorului, nu cu al bursei
        self.amprenta, self.uitat = None, 0
        self.luate: list = []                                # numerele hotărârilor văzute: nimic nu se execută de două ori
        self.asteapta: dict = {}                             # număr -> hotărârea încă nedeschisă
        self.iesiri: dict = {}                               # piața -> ieșirea cerută, cât nu s-a putut da
        self.trimise: dict = {}                              # număr -> ce a cerut Claude, cât tranzacția e vie
        self.martori: dict = {}
        self.inchise: list = []
        self.refuzuri: list = []
        self.soc = _gol()                                    # socoteala de la început
        self.zi = {"zi": None, "net0": 0.0, "oprit": False}  # ziua, cu cât a început-o și dacă a pierdut prea mult în ea

    # ---------- fișierul ----------
    def _citeste(self, t):
        try:
            st = self.fisier.stat()
            semn = (st.st_mtime_ns, st.st_size)
            if semn == self.amprenta:
                return
            b = self.fisier.read_bytes()
        except OSError:                                      # încă nescris, sau chiar acum se înlocuiește: data viitoare
            return
        self.amprenta = semn
        try:
            d = json.loads(b.decode("utf-8-sig"))
            L = [[x for x in d.get(k) or () if isinstance(x, dict) and isinstance(x.get("id"), str)] for k in ("inchide", "deschide")]
        except (ValueError, TypeError, AttributeError, RecursionError):
            self.gazda.eroare("tranzacțiile lui Claude", "fișierul nu se poate citi; aștept următorul")
            return
        for i, x in ((i, x) for i in (0, 1) for x in L[i]):  # întâi ieșirile: o piață se poate întoarce în același răspuns
            if x["id"] in self.luate:
                continue
            self.luate = [*self.luate, x["id"]][-TINE_MINTE:]
            v = self._varsta(x)
            if v is not None and v > UITATE_S:
                continue
            if i:
                self.asteapta[x["id"]] = x
            else:
                for y in [y for y in self.asteapta.values() if y.get("piata") == x.get("piata")]:
                    self._refuz(y, "ai cerut să ieși din piață înainte să se poată intra", t)
                self.iesiri[str(x.get("piata"))] = x

    def _varsta(self, x) -> float | None:
        z = x.get("t")
        return self.ceas_pc() - z if isinstance(z, (int, float)) and not isinstance(z, bool) and math.isfinite(z) else None

    # ---------- timpul ----------
    def la_secunda(self, t):
        if not 0 <= t - self.uitat < PAS_MS:
            self.uitat = t
            self._citeste(t)
        self._ziua(t)
        self._iesirile(t)
        self._martorii(t)
        return [op for op in [self._incearca(h, t) for h in list(self.asteapta.values())] if op is not None]

    def la_minut(self, t):
        for m in self.martori.values():
            p = self.piete.get(m["piata"])
            if p is not None and m["net"] is None:
                m["fin"] -= m["sens"] * m["usd"] * (p.finantare_ora or 0.0) / 60
        self.gazda.reg.fisier(FISIER_PIETE, json.dumps({"versiune": 1, "scris_la": t // 1000, "coloane": COLOANE, "randuri": self.tabel()}, ensure_ascii=False, separators=(",", ":")))
        return ()

    @property
    def lim(self) -> LIM.DupaCont:
        return LIM.dupa_cont(self.gazda.cont.valoare)

    def net_azi(self) -> float:
        """Câștigul zilei, cu pozițiile deschise cu tot."""
        return self.gazda.cont.net_total(self.id) - self.zi["net0"]

    def _ziua(self, t):
        z = zi_ro(t)
        if self.zi["zi"] != z:
            self.zi = {"zi": z, "net0": self.gazda.cont.net_total(self.id), "oprit": False}
        elif self.net_azi() <= -self.lim.pierdere_zi:
            self.zi["oprit"] = True                          # ținut minte: dacă pozițiile își revin, tot până mâine nu mai deschide

    def _tine(self) -> dict:
        """Piața -> câți USD ține sau a cerut."""
        o = {h["piata"]: h["usd"] for h in self.trimise.values() if h.get("pe_drum")}
        for pf, x in self.gazda.executant.ale_lui(self.id).items():
            o[pf] = max(x.usd, x.cant * (self.piete[pf].marcaj or 0.0)) if x.stare != INTRA else max(x.h["usd"], x.usd)
        return o

    def _iesirile(self, t):
        for pf, h in list(self.iesiri.items()):
            v, x = self._varsta(h), self.gazda.executant.ale_lui(self.id).get(pf)
            if v is None or v > LIM.VECHI_S:
                self._refuz(h, "ieșirea e mai veche de 10 minute", t)
            elif x is None:
                self._refuz(h, "nu ai nicio poziție pe piața asta", t)
            elif not self.gazda.executant.inchide(self.id, pf, t):
                continue                                     # intrarea e încă pe drum
            del self.iesiri[pf]

    # ---------- deschiderea ----------
    def _refuz(self, h, de_ce, t):
        astepta = self.asteapta.pop(h.get("id"), None)
        x = {"t": t // 1000, "id": h.get("id"), "piata": str(h.get("piata") or "?")[:30], "sens": h.get("sens") if h.get("sens") in ("LONG", "SHORT") else None, "usd": rot(h.get("cerut_usd", h.get("usd")), 0), "de_ce": de_ce}
        self.refuzuri = [*self.refuzuri, x][-REFUZURI:]
        if astepta is not None and x["sens"] and getattr(self.gazda, "captura", None) is not None:
            self.gazda.captura.noteaza(t, x["piata"], 1 if x["sens"] == "LONG" else -1, "refuz", self.id, de_ce)

    def _mai_tarziu(self, h, de_ce):
        h["nu_inca"] = de_ce

    def _incearca(self, h, t) -> Oportunitate | None:
        v, dupa = self._varsta(h), self._mai_tarziu
        if v is None or not -120 <= v <= LIM.VECHI_S:
            return self._refuz(h, "nu are oră" if v is None else "ora ei e în viitor" if v < 0 else f"nu s-a putut deschide în 10 minute: {h['nu_inca']}" if h.get("nu_inca") else "hotărârea era mai veche de 10 minute", t)
        x, nu = LIM.forma(h)
        if nu:
            return self._refuz(h, nu, t)
        pf, p = x["piata"], self.piete.get(x["piata"])
        if p is None:
            return self._refuz(h, "piața nu e printre cele urmărite de cont", t)
        vii, tin = self.gazda.executant.ale_lui(self.id), self._tine()
        se_inchide = any(y.stare == IESE for y in vii.values())      # se face loc peste o clipă
        if pf in tin:
            return dupa(h, "poziția veche de pe piața asta încă se închide") if pf in vii and vii[pf].stare == IESE else self._refuz(h, "ai deja o poziție pe piața asta", t)
        if self.zi["oprit"]:
            return self._refuz(h, f"azi ai ajuns la −{self.lim.pierdere_zi} USD; deschizi din nou mâine", t)
        lim = self.lim
        if lim.usd_max < LIM.USD_MIN:
            return self._refuz(h, f"contul a rămas prea mic: o poziție poate avea cel mult jumătate din el, adică sub {usd(LIM.USD_MIN)} USD", t)
        rest = lim.total - sum(tin.values())
        nu = f"ai deja {len(tin)} poziții deschise, cât e voie" if len(tin) >= LIM.MAX_DESCHISE else f"ții {usd(lim.total - rest)} din {usd(lim.total)} USD; mai încap {usd(max(rest, 0))}" if rest < LIM.USD_MIN else None
        if nu:
            return dupa(h, nu) if se_inchide else self._refuz(h, nu, t)
        volum = min((float(q) for q in ((self.la_bursa.get(pf) or {}).get("volum_usd"), p.adv) if q), default=None)
        if volum is None:
            return self._refuz(h, "nu se știe volumul pieței", t)
        if volum < LIM.VOLUM_MIN:
            return self._refuz(h, f"piața e prea mică: 1% din volumul ei pe 24 de ore înseamnă {usd(LIM.DIN_VOLUM * volum)} USD", t)
        s = p.spread_pb
        if not p.date_bune or s is None or p.inghetata:
            return dupa(h, "nu veneau date bune de pe piața asta")
        if s > LIM.SPREAD_MAX_PB:
            return dupa(h, f"spreadul era de {s:.0f} pb, peste {LIM.SPREAD_MAX_PB}")
        cost = 2e4 * TAKER + s
        limite = ((x["usd"], None), (lim.usd_max, "cel mult jumătate din cont într-o poziție"), (LIM.suma_la_stop(x["stop_pct"], cost, lim.pierdere), f"la stop s-ar fi pierdut peste {lim.pierdere} USD"), (LIM.DIN_VOLUM * volum, "1% din volumul pieței"), (rest, f"plafonul de {usd(lim.total)} USD la un loc"))
        suma, taiat = min(limite, key=lambda q: q[0])
        aduce = LIM.castig_la_tinta(suma, x["tinta_pct"], cost)
        if suma >= LIM.USD_MIN and aduce < LIM.CASTIG_MIN:
            return self._refuz(h, f"la țintă ar aduce numai {aduce:.0f} USD după costuri, sub {LIM.CASTIG_MIN}", t)
        stop, tinta = 100 * x["stop_pct"], 100 * x["tinta_pct"]
        mu, sd = din_siguranta(x["incredere"], tinta - cost, stop + cost)
        self.asteapta.pop(h["id"])
        self.trimise[h["id"]] = {**x, "cerut_usd": x["usd"], "usd": suma, "taiat": taiat, "pe_drum": True}
        return Oportunitate(self.id, pf, 1 if x["sens"] == "LONG" else -1, t, mu, max(sd, 1.0), 3600 * x["orizont_ore"], stop, tinta, valabil_ms=3000, de_ce=x["motiv"], finantare_socotita=True,
                            hotarat={"usd": suma, "minim": LIM.USD_MIN, "siguranta_pct": round(100 * x["incredere"], 1)}, adanc_pb=float(LIM.SPREAD_MAX_PB), id=h["id"])

    def refuzat(self, op, de_ce):
        h = self.trimise.pop(op.id, None)
        if h is not None:
            self._refuz({**h, "id": op.id}, de_ce, self.gazda.ceas_ms())

    # ---------- închiderea ----------
    def rezultat(self, op, rez):
        h, t = self.trimise.pop(op.id, None) or {}, int(rez["inchisa_la"])
        if rez["motiv"] == "neumplut" or not rez["usd"]:
            return self._refuz({**h, "id": op.id, "piata": op.piata, "sens": "LONG" if op.sens > 0 else "SHORT"}, "ordinul nu s-a umplut: prețul a fugit în clipa aceea", t)
        sens, net, clasa, m = "LONG" if op.sens > 0 else "SHORT", rez["net_usd"], self.clasa(op.piata), self.martori.get(op.id)
        S = self.soc
        S["n"] += 1
        S["plus"] += net > 0
        S["usd"] += net
        for q in (S["sens"][sens], S["clase"].setdefault(clasa, [0, 0, 0.0])):
            q[0] += 1
            q[1] += net > 0
            q[2] += net
        self.inchise = [*self.inchise, {"id": op.id, "piata": op.piata, "clasa": clasa, "sens": sens, "usd": rot(rez["usd"], 0), "levier": h.get("levier"), "net": rot(net), "net_pct": rot(rez["net_pb"] / 100), "deschisa_la": rez["deschisa_la"] // 1000,
                                        "inchisa_la": t // 1000, "iesire": rez["motiv"], "stop_pct": op.stop_pb / 100, "tinta_pct": op.tinta_pb / 100, "incredere": rez.get("siguranta_pct"), "motiv": op.de_ce, "martor": None}][-INCHISE:]
        if m is None:
            return
        if rez["motiv"] in ("viata", "scoasa"):              # nu a ieșit prin regulile lui: perechea nu spune nimic
            del self.martori[op.id]
            return
        m["claude"] = net
        if m["net"] is None and m["sens"] == op.sens and rez["motiv"] in ("stop", "tinta", "orizont"):
            m["net"], m["iesire"] = net, rez["motiv"]        # același sens: a fost chiar aceeași tranzacție
        self._perechea(op.id)

    # ---------- martorul ----------
    def _martor_nou(self, id_, x):
        s = 1 if random.Random(f"martor {id_}").random() < 0.5 else -1
        a = abs(x.alunecare) / 1e4                           # cât a plătit intrarea față de mijloc: aceeași cheltuială și de partea cealaltă
        pret = x.mediu if s == x.op.sens else x.mediu / (1 + x.op.sens * a) * (1 + s * a)
        self.martori[id_] = {"piata": x.op.piata, "sens": s, "sens_claude": x.op.sens, "usd": x.usd, "pret": pret, "stop_pb": x.op.stop_pb, "tinta_pb": x.op.tinta_pb, "pana_la": x.t_expira, "fin": 0.0, "net": None, "iesire": None, "claude": None}

    @staticmethod
    def _net_martor(m, pret, rata) -> float:
        q = pret / m["pret"]
        return m["usd"] * (m["sens"] * (q - 1) - TAKER - q * rata) + m["fin"]

    def _martorii(self, t):
        for x in self.gazda.executant.ale_lui(self.id).values():
            h = self.trimise.get(x.op.id)
            if h is not None and x.cant and x.stare != INTRA and h.pop("pe_drum", None):
                h["levier"] = x.h.get("levier")
                self._martor_nou(x.op.id, x)
        for id_, m in list(self.martori.items()):
            p = self.piete.get(m["piata"])
            if p is None:                                    # bursa a scos contractul
                del self.martori[id_]
                continue
            if m["net"] is not None or m["claude"] is None and m["sens"] == m["sens_claude"] or p.inghetata or not p.mijloc or not p.bid or not p.ask:
                continue
            r, iesire = m["sens"] * (p.mijloc / m["pret"] - 1) * 1e4, p.bid if m["sens"] > 0 else p.ask
            if r <= -m["stop_pb"]:
                m["net"], m["iesire"] = self._net_martor(m, iesire, TAKER), "stop"
            elif r >= m["tinta_pb"]:
                m["net"], m["iesire"] = self._net_martor(m, m["pret"] * (1 + m["sens"] * m["tinta_pb"] * 1e-4), MAKER), "tinta"
            elif t >= m["pana_la"]:
                m["net"], m["iesire"] = self._net_martor(m, iesire, TAKER), "orizont"
            else:
                m["acum"] = rot(self._net_martor(m, iesire, TAKER))
                continue
            self._perechea(id_)

    def _perechea(self, id_):
        """Rândul tranzacției închise arată și ce a făcut martorul; când s-au încheiat amândoi, perechea intră în socoteală."""
        m, r = self.martori[id_], next((x for x in self.inchise if x["id"] == id_), None)
        gata = m["net"] is not None and m["claude"] is not None
        if r is not None:
            r["martor"] = {"sens": "LONG" if m["sens"] > 0 else "SHORT", "net": rot(m["net"]), "iesire": m["iesire"]}
        if gata:
            q = self.soc["martor"]
            self.soc["martor"] = [q[0] + 1, q[1] + m["claude"], q[2] + m["net"]]
            del self.martori[id_]

    # ---------- piețele ----------
    def clasa(self, pf) -> str:
        """actiuni, indici, marfuri, monede sau valute; un contract abia listat, după categoria dată de bursă."""
        c = getattr(self.piete.get(pf), "clasa", None) or "monede"
        return CATEGORII.get((self.la_bursa.get(pf) or {}).get("categorie"), c) if c == "monede" else c

    def tabel(self) -> list:
        o, poz, oprite = [], self.gazda.cont.poz, self.gazda.piete_oprite
        for pf, p in self.piete.items():
            b, d, ora = self.la_bursa.get(pf) or {}, poz.get(("directia", pf)), p.miscarea_ora()
            volum, s = b.get("volum_usd") or p.adv or None, p.spread_pb
            if not p.marcaj:
                continue
            bun = bool(p.date_bune and s is not None and s <= LIM.SPREAD_MAX_PB and volum and min(volum, p.adv or volum) >= LIM.VOLUM_MIN and pf not in oprite)
            o.append([pf, self.clasa(pf), float(f"{p.marcaj:.6g}"), rot(ora) if ora is not None else None, rot(volum, 0) if volum else None, rot(s, 1) if s is not None else None,
                      rot(2400 * p.finantare_ora, 3) if p.finantare_ora is not None else None, rot(d.cant * p.marcaj, 0) if d is not None and d.cant else None, int(bun)])
        return o

    # ---------- viața, repornirea, ecranul ----------
    def viata_noua(self, t):
        self.martori, self.asteapta, self.iesiri, self.trimise = {}, {}, {}, {}

    def stare(self):
        return {k: getattr(self, k) for k in ("luate", "asteapta", "iesiri", "trimise", "martori", "inchise", "refuzuri", "soc", "zi")}

    def reia(self, d):
        for k in ("luate", "asteapta", "iesiri", "trimise", "martori", "inchise", "refuzuri", "zi"):
            if k in d:
                setattr(self, k, d[k])
        self.trimise = {k: h for k, h in self.trimise.items() if not h.get("pe_drum")}      # un ordin prins pe drum de oprire nu se reia
        self.soc = {**_gol(), **(d.get("soc") or {})}

    def _pozitie(self, x, h) -> dict:
        s, m, c = x.op.sens, self.piete[x.op.piata].marcaj or x.mediu, self.gazda.cont.poz.get((self.id, x.op.piata))
        net = x.bani + s * x.cant * m + (c.finantare - x.fin0 if c is not None else 0.0)
        return {"id": x.op.id, "piata": x.op.piata, "clasa": self.clasa(x.op.piata), "sens": "LONG" if s > 0 else "SHORT", "usd": rot(x.cant * m, 0), "levier": x.h.get("levier"), "net": rot(net), "net_pct": rot(100 * net / x.usd) if x.usd else None,
                "pret": float(f"{x.mediu:.7g}"), "acum": float(f"{m:.7g}"), "stop": float(f"{x.mediu * (1 - s * x.op.stop_pb * 1e-4):.7g}"), "tinta": float(f"{x.mediu * (1 + s * x.op.tinta_pb * 1e-4):.7g}"), "stop_pct": rot(x.op.stop_pb / 100),
                "tinta_pct": rot(x.op.tinta_pb / 100), "stop_usd": rot(-x.usd * x.op.stop_pb * 1e-4, 0), "tinta_usd": rot(x.usd * x.op.tinta_pb * 1e-4, 0), "deschisa_la": x.t_deschis // 1000, "pana_la": int(x.t_deschis + 1000 * x.op.orizont_s) // 1000,
                "incredere": x.h.get("siguranta_pct"), "motiv": x.op.de_ce, "se_inchide": x.stare == IESE, "taiat": TAIAT.get(x.h.get("taiat_de")) or h.get("taiat"), "cerut_usd": rot(h.get("cerut_usd"), 0)}

    def ecran(self):
        vii = [x for x in self.gazda.executant.ale_lui(self.id).values() if x.cant and x.t_deschis]
        P = sorted((self._pozitie(x, self.trimise.get(x.op.id) or {}) for x in vii), key=lambda q: -(q["net"] or 0))
        tin, S, t = self._tine(), self.soc, self.gazda.ceas_ms()
        oprit, n = self.zi["oprit"] and self.zi["zi"] == zi_ro(t), len(tin)
        text = (f"Ține {'o poziție' if n == 1 else f'{n} poziții'}, {usd(sum(tin.values()))} din {usd(self.lim.total)} USD." if n else "Nu ține nimic acum.") + (f" Azi a ajuns la −{self.lim.pierdere_zi} USD, deci nu mai deschide până mâine." if oprit else "")
        inchise = [{**x, "martor": {**x["martor"], "acum": (self.martori.get(x["id"]) or {}).get("acum")}} if x["martor"] and x["martor"]["net"] is None else x for x in reversed(self.inchise)]
        return {"text": text, "pozitii": P, "inchise": inchise, "refuzuri": self.refuzuri[::-1][:10], "asteapta": [{"piata": h.get("piata"), "sens": h.get("sens"), "de_ce": h.get("nu_inca")} for h in self.asteapta.values()],
                "socoteala": {**S, "usd": rot(S["usd"]), "sens": {k: [*v[:2], rot(v[2])] for k, v in S["sens"].items()}, "clase": {k: [*v[:2], rot(v[2])] for k, v in S["clase"].items()}, "martor": [S["martor"][0], rot(S["martor"][1]), rot(S["martor"][2])]},
                "loc": {"pozitii": n, "pozitii_max": LIM.MAX_DESCHISE, "usd": rot(sum(tin.values()), 0), "usd_max": self.lim.total, "pozitie_max_usd": self.lim.usd_max, "stop_max_usd": self.lim.pierdere, "in_cont_usd": rot(self.gazda.loc_liber(self.id), 0), "azi_usd": rot(self.net_azi()), "azi_min_usd": -self.lim.pierdere_zi, "oprit_azi": oprit}}


JUCATOR = Claude
