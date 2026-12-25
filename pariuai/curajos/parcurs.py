"""Drumul creierului, de la informație la faptă și la învățătură: `date/curajos/parcurs.json`, pentru ecranul Creier (contract: contract_parcurs.md).

Se strânge din mers, la gazdă, numai pentru contul care se vede: câte noutăți au venit azi și de unde, ce a înțeles, ce a hotărât (și la ce a zis „nu”, cu motivul), ce a făcut, ce a ieșit și ce a
învățat. Fără citiri din registru cât merge; după o repornire continuă din fișierul însuși. Textele sunt pentru om. O greșeală de aici se notează și nu atinge contul."""
from __future__ import annotations

import json
import math
from collections import deque
from datetime import datetime, timedelta, timezone

from ..plasa.bursa import ATINS
from ..plasa.formator import JOS, SUS
from ..plasa.piata_vie import S_MINIM
from .plasa_mare import cate, mii

MIN = 60000
CATE, CATE_NU = 60, 15                                       # drumuri în fișier; din ele, cel mult atâtea oprite la „nu”
CHEI = ("aflate", "intelese", "hotarate", "facute", "iesite", "iesite_plus", "invatate")
SURSE = {"kraken": "Kraken, preț și ordine", "binance": "Binance, preț", "cont_ai": "Contul AI, alegerile pe zile"}


# ---------- cum se scriu lucrurile, pentru om ----------
def numele(pf: str) -> str:
    return {"XBT": "BTC"}.get(pf[3:-3], pf[3:-3])


def cifra(x: float, semnificative: int = 5) -> str:
    """0,812 · 3,4567 · 47.012 · 1.230: cel mult cinci cifre care contează."""
    if not x:
        return "0"
    z = max(semnificative - 1 - math.floor(math.log10(abs(x))), 0)
    a, _, b = f"{abs(x):,.{z}f}".partition(".")
    b = b.rstrip("0")
    return a.replace(",", ".") + ("," + b if b else "")


def bani(x: float) -> str:
    return ("−" if x < 0 else "+") + f"{abs(x):,.2f} USD".translate(str.maketrans(",.", ".,"))


def durata(s: float) -> str:
    return "sub un minut" if s < 60 else cate(round(s / 60), "un minut", "minute") if s < 5400 else cate(round(s / 3600), "o oră", "ore") if s < 129600 else cate(round(s / 86400), "o zi", "zile")


def zi_ro(t_ms: int) -> str:
    """Ziua contului, „2026-12-26”, după calendarul României: UTC+3 între ultima duminică din martie și ultima din octombrie (01:00 UTC), altfel UTC+2. Pe Windows fusurile cer un pachet în plus."""
    t = datetime.fromtimestamp(t_ms / 1000, timezone.utc)

    def duminica(luna):
        d = datetime(t.year, luna, 31, 1, tzinfo=timezone.utc)
        return d - timedelta(days=(d.weekday() + 1) % 7)
    return (t + timedelta(hours=3 if duminica(3) <= t < duminica(10) else 2)).strftime("%Y-%m-%d")


class Parcurs:
    def __init__(self, P):
        self.P, self.k = P, P.casa
        self.zi, self.azi = None, dict.fromkeys(CHEI, 0)
        self.surse = {"kraken": 0, "binance": 0, "cont_ai": 0}      # câte noutăți azi, de la fiecare
        self.acum: dict = {}
        self.nr = 0
        self.drumuri: deque = deque(maxlen=CATE)
        self.nu: deque = deque(maxlen=CATE)
        self.deschise: dict = {}                             # (jucător, piață) -> drumul poziției de acum
        self.iesite: dict = {}                               # (jucător, piață) -> ultimul drum încheiat, cât mai vine prețul ieșirii
        self.info: dict = {}                                 # (jucător, piață) -> ce s-a scris la ultima intrare
        self.vazut: dict = {}                                # (piață, parte) -> ora ultimului moment văzut
        self.tranz: dict = {}                                # piața -> tranzacții publice în minutul de acum
        self.ult_tranz = 0
        self._alegere = 0                                    # secunda ultimei alegeri a Contului AI numărate la „surse”
        self._citit: dict = {}                               # numărătorile fluxului și ale bursei la ultima scriere
        self.trepte: dict = {}                               # treapta de siguranță -> [poziții, suma siguranței spuse, câte pe plus], la plasă
        for s, net in P.reg.c.execute("SELECT siguranta_pct, net FROM pozitii_inchise WHERE cont=? AND jucator='plasa' AND siguranta_pct IS NOT NULL", (self.k.id,)):
            self._treapta(s, net)
        self._reia()

    def __call__(self, ce, *a):
        """Tot ce vine de la gazdă trece pe aici: o greșeală din povești nu are voie să atingă contul."""
        try:
            getattr(self, ce)(*a)
        except Exception as e:  # noqa: BLE001
            self.P.eroare("parcurs", e)

    def _reia(self):
        try:
            d = json.loads((self.P.dosar / "parcurs.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if d.get("versiune") != 1:
            return
        self.zi = d.get("zi") or zi_ro(d["scris_la"] * 1000)
        self.azi.update({c: int(d["azi"].get(c) or 0) for c in CHEI})
        self.surse.update({x["id"]: x["azi"] for x in d["surse"]})
        self._alegere = next((x.get("ultima_la") or 0 for x in d["surse"] if x["id"] == "cont_ai"), 0)
        self.acum = d["acum"]
        for x in reversed(d["drumuri"]):
            self.nr = max(self.nr, x["id"])
            pf = x["pf"] = next((q for q in self.P.piete if numele(q) == x["piata"]), None)
            if x["stare"] == "refuzata":
                x["_aproape"] = 0.5
                self.nu.append(x)
                continue
            self.drumuri.append(x)
            if x["stare"] == "deschisa":
                poz = self.k.cont.poz.get((x["jucator"], pf))
                if poz is None or not poz.cant:
                    x["stare"] = "inchisa"
                    self._din_registru(x)
                else:
                    x["_intrat"] = {0: (abs(poz.cant) * poz.mediu, abs(poz.cant))}
                    self.deschise[(x["jucator"], pf)] = x

        c = self.k.cont
        if self.zi == self.P.zi_cont:
            self.azi["facute"] = c.nr_tranz - c.zi0["tranzactii"]      # același număr ca la cont, și după o oprire bruscă

    def _din_registru(self, x):
        """O poziție care s-a încheiat fără să mai ajungă în poveste (oprire bruscă, contract scos de bursă cât aplicația era închisă): cum a ieșit scrie în registru."""
        pf = f"PF_{'XBT' if x['piata'] == 'BTC' else x['piata']}USD"
        r = self.P.reg.c.execute("SELECT net, deschisa_la, inchisa_la FROM pozitii_inchise WHERE cont=? AND jucator=? AND piata=? AND inchisa_la>=? ORDER BY inchisa_la LIMIT 1", (self.k.id, x["jucator"], pf, x["t"] * 1000)).fetchone()
        if r is not None:
            net, a, b = r
            usd = x["hotaraste"].get("usd")
            x["iese"] = {"t": b // 1000, "text": self._iesirea(x), "net_usd": round(net, 2), **({"net_pct": round(100 * net / usd, 2)} if usd else {}), "durata_s": int(max(b - a, 0) / 1000)}
            self.azi["iesite"] += 1
            self.azi["iesite_plus"] += net > 0

    def _treapta(self, s, net) -> tuple:
        k = min(int(s // 5) * 5, 95)
        x = self.trepte.setdefault(k, [0, 0.0, 0])
        x[0] += 1
        x[1] += s
        x[2] += net > 0
        return k, x

    # ---------- ce se întâmplă pe piață ----------
    def tranzactie(self, p, t, cumparare, P):
        """O tranzacție publică. Dacă a împins prețul departe de cel corect (peste cea mai mică distanță din studiu), e un moment: ori am intrat, ori spunem de ce nu."""
        pf = p.simbol
        self.tranz[pf] = self.tranz.get(pf, 0) + 1
        F, m = p.corect, self.k.jucatori["plasa"].motor.p
        if not F or not p.sigma or not p.date_bune:
            return
        d = 1e4 * (P * p.pas / F - 1)
        if abs(d) < max(m["w_min_pb"], m["a"] * p.S / 2 + p.sigma) or (d > 0) != cumparare:
            return
        parte = SUS if cumparare else JOS
        if t - self.vazut.get((pf, parte), -MIN) < MIN:
            return
        self.vazut[(pf, parte)] = t
        self.azi["intelese"] += 1
        poz = self.k.cont.poz.get(("plasa", pf))
        if poz is None or poz.cant * (1 if parte == JOS else -1) <= 0:
            self._nu_plasa(p, t, parte, P, d)

    def _nu_plasa(self, p, t, parte, P, d):
        k, pf = self.k, p.simbol
        pl = k.jucatori["plasa"]
        M, o, lat = pl.motor, k.bursa.viu.get(("plasa", pf, parte)), pl.motor.k_de(pf, parte)
        x, aproape = M.P[pf], None
        if not k.deschide:
            nu = "contul e oprit din comenzi"
        elif k.pauza is not None:
            nu = "după golire așteaptă să se liniștească piața"
        elif pf in k.piete_oprite:
            nu = "piața e oprită din comenzi"
        elif p.afara:
            nu = "finanțarea ei e ieșită din comun acum" if p.afara.startswith("finan") else "diferența dintre cumpărare și vânzare e mult peste cea obișnuită"
        elif p.S < S_MINIM:
            nu = "diferența dintre cumpărare și vânzare e prea mică pentru costuri"
        elif x.poz:
            nu = "ține deja piața în sens opus; întâi o închide"
        elif parte == JOS and pf in M.fara_long:
            nu = "Binance a anunțat că scoate moneda: câteva ore nu pune ordine LONG pe ea"
        elif lat is None:
            nu = "aici câștigul din trecut nu acoperă costurile și riscul"
        elif x.rulat >= x.cota:
            nu = "a tranzacționat cât are voie într-o zi pe piața asta"
        elif o is None and pf not in (M.alocat or {}).get(parte, ()):
            nu = "nu mai e loc: banii stau pe piețe care aduc mai mult"
        elif o is None:
            nu = "ordinul nu ajunsese încă la bursă"
        elif o.P == P:
            nu, aproape = "la același preț stăteau alții înaintea noastră", 1.0
        else:
            do = 1e4 * (o.P * p.pas / p.corect - 1)
            nu, aproape = f"așteaptă un preț mai bun, la {cifra(abs(do) / 100, 2)}% de cel corect", min(abs(d / do), 1.0) if do else 0.5
        s = self.P.sansa(pf, lat or 1.0)
        self._refuzat(t, "plasa", pf, 1 if parte == JOS else -1, f"{'o cumpărare' if parte == SUS else 'o vânzare'} a împins prețul cu {cifra(abs(d) / 100, 2)}% {'peste' if parte == SUS else 'sub'} cel corect",
                      "de obicei prețul se întoarce spre cel corect", s, None, nu, aproape if aproape is not None else (s or 50.0) / 100, "kraken")

    def _refuzat(self, t, jucator, pf, sens, afla, intelege, siguranta, tine_s, nu, aproape, sursa):
        self.azi["hotarate"] += 1
        piata = numele(pf)
        self.acum["hotaraste"] = f"{piata}: nu intră, {nu}"
        for x in self.nu:                                    # aceeași poveste, din nou: se aduce la zi, nu se adună
            if x["pf"] == pf and x["intelege"]["sens"] == ("LONG" if sens > 0 else "SHORT") and x["jucator"] == jucator:
                self.nu.remove(x)
                break
        s = t // 1000
        x = {"id": self._id(), "piata": piata, "pf": pf, "jucator": jucator, **self._creier(jucator, pf, t), "t": s, "afla": {"t": s, "text": afla, "sursa": sursa},
             "intelege": {"t": s, "text": intelege, "sens": "LONG" if sens > 0 else "SHORT", **({"siguranta_pct": round(siguranta, 1)} if siguranta is not None else {}), **({"tine_s": int(tine_s)} if tine_s else {})},
             "hotaraste": {"t": s, "text": "nu intră", "nu": nu}, "stare": "refuzata", "_aproape": aproape}
        self.nu.append(x)

    def refuz(self, op, de_ce, h, t):
        """O oportunitate cerută de un jucător, la care gazda a zis nu."""
        self.azi["intelese"] += 1
        s = (h or {}).get("siguranta_pct")
        self._refuzat(t, op.jucator, op.piata, op.sens, op.de_ce or "un semnal", "mișcarea nu e încheiată", s, op.orizont_s, de_ce, (s or 0.0) / 100, op.fel.split(".")[0] or op.jucator)

    def _id(self) -> int:
        self.nr += 1
        return self.nr

    def _creier(self, jucator, pf, t) -> dict:
        """Cine conduce plasa pe piața asta: când doi își împart piețele, nu e peste tot același."""
        return {"creier": self.P.conducerea.nume(self.P.conducerea.eticheta(pf, t)[0])} if jucator == "plasa" else {}

    # ---------- ce facem noi ----------
    def umplere(self, d):
        if d["info"]:
            self.info[(d["jucator"], d["piata"])] = d

    def tranzactia_noastra(self, u):
        """`u` = tranzacția în curs de unire: vine din nou, mai mare, la fiecare umplere a ei."""
        k, pf = (u["jucator"], u["piata"]), u["piata"]
        if u["nr"] > self.ult_tranz:
            self.ult_tranz = u["nr"]
            self.azi["facute"] += 1
        t, piata, pret = u["t"] // 1000, numele(pf), u["pret"]
        ce = f"{'cumpărat' if u['sens'] > 0 else 'vândut'} {cifra(u['cant'], 4)} {piata} la {cifra(pret)}"
        self.acum["face"] = "a " + ce
        if u["ce"] == "deschide":
            x = self.deschise.get(k)
            if x is None:
                x = self.deschise[k] = self._drum_nou(u, t)
                self.drumuri.append(x)
            x["_intrat"][u["nr"]] = (u["usd"], u["cant"])
            usd, cant = (sum(v[i] for v in x["_intrat"].values()) for i in (0, 1))
            c = self.k.cont
            lev = c.expunere()["la_bursa"] / c.valoare if c.valoare > 0 else None
            x["hotaraste"] = {"t": x["hotaraste"]["t"], "text": f"{mii(usd)} USD ({cifra(100 * usd / c.valoare, 2)}% din cont); tot contul e la levier {cifra(lev, 2)}×" if lev else f"{mii(usd)} USD", "usd": round(usd, 2),
                              "levier": round(lev, 2) if lev else None, "risc_pct": u["risc_pct"], "nu": None}
            x["face"] = {"t": t, "text": f"{'cumpărat' if u['sens'] > 0 else 'vândut'} {cifra(cant, 4)} {piata} la {cifra(usd / cant)}", "pret": float(f"{usd / cant:.7g}")}
            self.acum["hotaraste"] = f"{piata}: intră {x['intelege']['sens']} cu {mii(usd)} USD"
        else:
            x = self.deschise.get(k) or self.iesite.get(k)
            if x is not None:
                x.setdefault("_iesit", {})[u["nr"]] = (u["usd"], u["cant"])
                if "iese" in x:
                    x["iese"]["text"] = self._iesirea(x)

    def _iesirea(self, x) -> str:
        L = list((x.get("_iesit") or {}).values())
        cum = "vândut" if x["intelege"]["sens"] == "LONG" else "cumpărat înapoi"
        return f"{cum} la {cifra(sum(v[0] for v in L) / sum(v[1] for v in L))}" if L else cum

    def _drum_nou(self, u, t) -> dict:
        j, pf, d = u["jucator"], u["piata"], self.info.get((u["jucator"], u["piata"])) or {}
        self.azi["hotarate"] += 1
        if j == "plasa":
            jos, pl = u["sens"] > 0, self.k.jucatori["plasa"]
            F = pl.motor.F(pl.motor.P[pf]) or u["pret"]
            cat = f"cu {cifra(100 * abs(u['pret'] / F - 1), 2)}% {'sub' if jos else 'peste'} cel corect"
            afla = f"prețul a {'coborât' if jos else 'urcat'} dintr-odată {cat}" if d.get("cum") == ATINS else f"{'o vânzare' if jos else 'o cumpărare'} grăbită a împins prețul {cat}"
            intelege, sursa = "de obicei prețul se întoarce spre cel corect", "kraken"
        elif j == "directia":
            self.azi["intelese"] += 1
            afla, intelege, sursa = "alegerea Contului AI, din prețurile și modelele pe zile", u["de_ce"] or "direcția zilei", "cont_ai"
        else:
            self.azi["intelese"] += 1
            afla, intelege, sursa = u["de_ce"] or "un semnal", "mișcarea nu e încheiată", ((d.get("info") or {}).get("fel") or j).split(".")[0]
        return {"id": self._id(), "piata": numele(pf), "pf": pf, "jucator": j, **self._creier(j, pf, u["t"]), "t": t, "afla": {"t": t, "text": afla, "sursa": sursa},
                "intelege": {"t": t, "text": intelege, "sens": "LONG" if u["sens"] > 0 else "SHORT", **({"siguranta_pct": u["siguranta_pct"]} if u["siguranta_pct"] is not None else {}),
                             **({"tine_s": int(u["orizont_s"])} if u["orizont_s"] else {})},
                "hotaraste": {"t": t}, "stare": "deschisa", "_intrat": {}}

    def pozitie(self, d):
        """O poziție a noastră a ajuns la zero."""
        k, piata = (d["jucator"], d["piata"]), numele(d["piata"])
        self.azi["iesite"] += 1
        self.azi["iesite_plus"] += d["net"] > 0
        s = max((d["inchisa_la"] - d["deschisa_la"]) / 1000, 0)
        self.acum["iese"] = f"{piata}: {bani(d['net'])} după {durata(s)}"
        x, t = self.deschise.pop(k, None), d["inchisa_la"] // 1000
        if x is not None:
            usd = sum(v[0] for v in x["_intrat"].values())
            x["iese"] = {"t": t, "text": self._iesirea(x), "net_usd": round(d["net"], 2), **({"net_pct": round(100 * d["net"] / usd, 2)} if usd else {}), "durata_s": int(s)}
            x["stare"] = "inchisa"
            self.iesite[k] = x
        if d["jucator"] == "plasa" and d["siguranta_pct"] is not None:
            a = self.trepte.get(min(int(d["siguranta_pct"] // 5) * 5, 95), (0, 0.0, 0))
            inainte = round(100 * a[2] / a[0]) if a[0] else None
            tr, (n, _zis, w) = self._treapta(d["siguranta_pct"], d["net"])
            text = f"la siguranță {tr}–{tr + 5}%: {round(100 * w / n)} din 100 pe plus, din {n}"
            if x is not None:
                x["invata"] = {"t": t, "text": text}
            self.acum["invata"] = text
            self.azi["invatate"] += round(100 * w / n) != inainte      # numai când se schimbă ce știam

    def invatat(self, text):
        """Altceva învățat: alegerea zilei, alt creier la conducere."""
        self.azi["invatate"] += 1
        self.acum["invata"] = text

    # ---------- timpul ----------
    def _departe(self) -> str:
        """Câte piețe stau acum la peste cea mai mică distanță din studiu de prețul corect."""
        m, L = self.k.jucatori["plasa"].motor.p, []
        for pf, p in self.P.piete.items():
            F = p.corect if p.date_bune and p.sigma else None
            if F and p.mijloc:
                d = 1e4 * (p.mijloc / F - 1)
                if abs(d) >= max(m["w_min_pb"], m["a"] * p.S / 2 + p.sigma):
                    L.append((abs(d), pf, d))
        if not L:
            return "toate piețele stau aproape de prețul corect"
        x = max(L)
        return f"{cate(len(L), 'o piață stă', 'piețe stau')} departe de prețul corect; cel mai mult {numele(x[1])}, cu {cifra(x[0] / 100, 2)}% {'peste' if x[2] > 0 else 'sub'}"

    def minut(self, t):
        self.azi["intelese"] += sum(p.date_bune for p in self.P.piete.values())      # în fiecare minut fiecare piață cu date bune e judecată din nou: prețul corect, lățimea, siguranța
        if self.tranz:
            pf, n = max(self.tranz.items(), key=lambda v: v[1])
            self.acum["afla"] = f"{numele(pf)}: {cate(n, 'o tranzacție', 'tranzacții')} în ultimul minut"
        self.tranz = {}
        for k in [k for k, x in self.iesite.items() if t // 1000 - x["t"] > 600]:
            del self.iesite[k]

    def _de_cand(self, cheie, n) -> int:
        """Cât a crescut o numărătoare de la ultima scriere (după o repornire o ia de la zero)."""
        v = self._citit.get(cheie, 0)
        self._citit[cheie] = n
        return n - v

    def scrie(self, t):
        z = self.P.zi_cont or zi_ro(t)                       # aceeași zi ca la cont, oricând s-ar citi cele două fișiere
        if self.zi and z != self.zi:                         # numerele o iau de la zero odată cu ziua contului
            self.azi, self.surse = dict.fromkeys(CHEI, 0), dict.fromkeys(self.surse, 0)
        self.zi = z
        f, b = self.P.flux, self.k.bursa.n
        k, bi = self._de_cand("k", f.n["registru"] + f.n["tranzactii"] + f.n["ticker"]), self._de_cand("b", f.n["binance"])
        self.surse["kraken"] += k
        self.surse["binance"] += bi
        S = [{"id": "kraken", "nume": SURSE["kraken"], "azi": self.surse["kraken"], "ultima_la": f.t_ult_k // 1000, "intarziere_ms": round(f.lag_k), "stare": "ruptă" if not f.k_sus else "în urmă" if f.veche_k else "vie"},
             {"id": "binance", "nume": SURSE["binance"], "azi": self.surse["binance"], "ultima_la": f.t_ult_b // 1000, "intarziere_ms": round(f.lag_b), "stare": "ruptă" if not f.b_sus else "în urmă" if f.veche_b else "vie"}]
        j = self.k.jucatori.get("directia")
        if j is not None:
            a = int((getattr(j, "alegerea", None) or 0) // 1000)
            if a != self._alegere and a and zi_ro(a * 1000) == z:
                self.surse["cont_ai"] += 1
                self.azi["aflate"] += 1
            self._alegere = a
            S.append({"id": "cont_ai", "nume": SURSE["cont_ai"], "azi": self.surse["cont_ai"], "stare": "vie" if a and not getattr(j, "eroare", None) else "așteaptă", **({"ultima_la": a} if a else {})})
        for c in getattr(self.k.jucatori.get("oracol"), "cititori", ()):
            n = self._de_cand("c:" + c.id, c.citite)
            self.surse[c.id] = self.surse.get(c.id, 0) + n
            self.azi["aflate"] += n
            S.append({"id": c.id, "nume": c.nume, "azi": self.surse[c.id], "stare": "oprită" if c.id in self.k.jucatori["oracol"].opriti else "vie", **({"ultima_la": int(c.ultima_la)} if c.ultima_la else {})})
        self.azi["aflate"] += k + bi
        self.azi["hotarate"] += self._de_cand("ordine", b["asteapta"] + b["imediat"])
        self.acum["intelege"] = self._departe()
        da = list(self.drumuri)
        nu = sorted((x for x in self.nu if t // 1000 - x["t"] < 6 * 3600), key=lambda x: (-x["_aproape"], -x["t"]))[:CATE_NU]
        L = sorted(da[-(CATE - len(nu)):] + nu, key=lambda x: (-x["t"], -x["id"]))
        self.P._fisier("parcurs.json", {"versiune": 1, "scris_la": t // 1000, "zi": self.zi, "azi": self.azi, "surse": S, "acum": self.acum, "drumuri": [{a: v for a, v in x.items() if a[0] != "_" and a != "pf"} for x in L]})
