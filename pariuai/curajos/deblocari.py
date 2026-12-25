"""Brațul „Deblocările”: unele monede își dau echipei și investitorilor monedele blocate la o dată scrisă dinainte. În ultima săptămână dinaintea datei vinde moneda (SHORT) și cumpără, de aceeași valoare,
zece monede mari (LONG), ca să rămână numai diferența dintre ea și restul pieței.

E numai de urmărit: pe trecut a ieșit bine, dar nu a trecut pragul întreg (studiul ORACOL-LUMEA, 25.12.2026: pe 42 de deblocări din 2025–2026, +4,9% net pe deblocare, 79% pe plus, t 2,87; o singură
monedă a adus 41% din câștig, iar limita scrisă dinainte era 30%). Joacă 1.000 USD virtuali ai lui și nu atinge contul curajos.

Regula, cea din studiu, neschimbată:
  * calendarul și volumele de pornire sunt în `deblocari.json`, înghețat; intră numai deblocările de cel puțin 3% din ce circulă, la monede cu volum median pe 30 de zile de cel puțin 20.000 USD pe zi;
  * intră cu 6 zile înaintea datei și iese în ziua datei, amândouă la 00:00 UTC; coșul: primele 10 monede după volumul median, câte 0,1 fiecare, fără BTC, ETH, moneda însăși și monedele aflate între 14
    zile înainte și 7 zile după propria deblocare; 1.000 USD pe fiecare parte, dar cel mult 3% din volumul zilnic al monedei;
  * iese mai devreme numai dacă perechea pierde 20%, văzut la două minute la rând.
Execuția: imediat, din registrul viu, la prima secundă în care toate registrele sunt bune și duc suma la cel mult 1% de mijloc; comisionul întreg, spreadul și finanțarea adevărate (cea din timpul unei opriri,
din istoricul bursei). Dacă aplicația nu mergea la ora intrării, intră în cel mult două ore și scrie întârzierea; mai târziu nu mai intră deloc. La ieșire, după două ore iese oricum: din registru, oricât de
subțire, iar unde nu e registru, la ultimul marcaj bun, cu 1% pierdere.
Marja se ține pe cei 1.000 USD ai brațului: când banii rămași ajung sub 5% din expunere e lichidat, deci o deblocare nu poate pierde mai mult decât are.

Steagul lui e fișierul `DEBLOCARI` din rădăcina aplicației: există = merge; începe cu „0” = închide ce ține și se oprește; lipsește = nu mai intră, dar ce ține merge până la data ei.
Se judecă după 15 deblocări noi sau pe 30.06.2027: trece dacă media netă e de cel puțin +2% și, împreună cu cele 42 din studiu, t e cel puțin 2,73, iar nicio monedă nu aduce peste 30% din câștig.
Se oprește singur la −300 USD adunat."""
from __future__ import annotations

import calendar
import json
import threading
import time
from pathlib import Path

from ..plasa import fluxuri as fx
from ..plasa.conturi import TAKER
from .plasa_mare import cate, mii

STEAG = "DEBLOCARI"
CAPITAL_USD, PICIOR_USD, PICIOR_MINIM, STOP_ADUNAT_USD = 1000.0, 1000.0, 100.0, -300.0
PROCENT_MIN, VOLUM_MIN, PARTE_VOLUM, N_COS, N_ZILE, N_ZILE_MIN = 3.0, 20_000.0, 0.03, 10, 30, 14
FARA = ("PF_XBTUSD", "PF_ETHUSD")
MIN, ORA, ZI = 60_000, 3_600_000, 86_400_000
INTRARE_ZILE, COS_INAINTE, COS_DUPA = 6, 14, 7
STOP, SPREAD_MAX, ABATERE_MAX, FARA_REGISTRU, INTRETINERE = 0.20, 100.0, 0.01, 0.01, 0.05
INTARZIERE_MS, RABDARE_MS, RABDARE_IESIRE_MS = 2 * ORA, 10 * MIN, 30 * MIN      # la intrare: după 10 minute, moneda din coș fără registru bun se înlocuiește cu următoarea; la ieșire: după 30, orice spread
ISTORIC = fx.KRAKEN_REST + "historical-funding-rates?symbol="
PASTRATE = ("vol", "vol_pana_la", "zi", "poz", "facute", "bani", "n", "castigate", "umpleri", "oprit", "pornit_la")
LUNI = "ianuarie februarie martie aprilie mai iunie iulie august septembrie octombrie noiembrie decembrie".split()


def zi_ms(text: str) -> int:
    """„2027-01-18” -> milisecunde la 00:00 UTC."""
    return calendar.timegm(time.strptime(text, "%Y-%m-%d")) * 1000


def zi_om(t: int) -> str:
    x = time.gmtime(t // 1000)
    return f"{x.tm_mday} {LUNI[x.tm_mon - 1]}"


def nume(pf: str) -> str:
    return pf[3:-3]


def calendarul(cale=None) -> dict:
    """Fișierul înghețat, cu orele socotite. `id` = piața și data: după el se știe ce s-a făcut deja."""
    d = json.loads(Path(cale or Path(__file__).with_name("deblocari.json")).read_text(encoding="utf-8"))
    for e in d["evenimente"]:
        e["T"] = zi_ms(e["data"])
        e["id"], e["intrare"] = f"{nume(e['piata'])} {e['data']}", e["T"] - INTRARE_ZILE * ZI
    return d


def steagul(radacina):
    """True = pornit; False = oprit cu „0”; None = lipsește sau nu se poate citi acum."""
    try:
        r = (Path(radacina) / STEAG).read_text(encoding="utf-8-sig", errors="replace").splitlines()
    except OSError:
        return None
    return (r[0].split() if r else [])[:1] != ["0"]


def piete_cerute(reg, radacina, acum: int) -> set:
    """Piețele de care are nevoie brațul în fluxul contului, chiar dacă au volum mic: cele pe care ține ceva și, cât e pornit, monedele din calendar care nu au trecut."""
    o = {pf for z in ((reg.ia("deblocari") or {}).get("poz") or {}).values() for pf in z["q"]}
    if steagul(radacina):
        o |= {e["piata"] for e in calendarul()["evenimente"] if e["T"] > acum and not e.get("amanat")}
    return o


class Deblocarile:
    id, nume = "deblocari", "Deblocările"

    def __init__(self, piete: dict, reg, radacina, date: dict | None = None, get=None):
        """`get(adresa)`: citirea publică a istoricului de finanțare, numai după o oprire mai lungă de o oră; None = se folosește rata de acum pentru toată pauza."""
        d = date or calendarul()
        self.piete, self.reg, self.radacina, self.ev = piete, reg, radacina, d["evenimente"]
        self.vol, self.vol_pana_la = {pf: list(v)[-N_ZILE:] for pf, v in d["volume"].items()}, d["volume_pana_la"]
        self.zi = None                                       # ultima zi UTC văzută (numărul ei)
        self.poz: dict = {}                                  # id -> poziția: moneda și coșul, cantitățile cu semn, prețurile, banii
        self.facute: list = []                               # id-urile hotărâte: intrate sau lăsate; nu se mai intră pe ele
        self.bani = CAPITAL_USD                              # fără pozițiile deschise
        self.n = self.castigate = self.umpleri = 0
        self.oprit = self.pornit_la = None
        self.murdar = False
        self.steag = steagul(radacina)
        self._min, self._asteapta, self._prima, self._goale = None, {}, {}, 0
        self._get, self._istoric = get, {}                   # piața -> None (cerut), sau [(ora, rata relativă)] (venit; gol = bursa nu a răspuns)
        x = reg.ia("deblocari")
        if x:
            noi = self.vol, self.vol_pana_la
            for k in PASTRATE:
                if k in x:
                    setattr(self, k, x[k])
            if self.vol_pana_la != noi[1]:                   # calendar înghețat din nou: volumele lui sunt mai proaspete
                self.vol, self.vol_pana_la = noi

    def stare(self) -> dict:
        return {k: getattr(self, k) for k in PASTRATE}

    # ---------- piața ----------
    @staticmethod
    def _bun(p, spread=True) -> bool:
        return p is not None and bool(p.date_bune and p.mijloc) and 0 < (p.marcaj or 0) < float("inf") and (not spread or p.spread_pb <= SPREAD_MAX)      # fals și la NaN

    @staticmethod
    def _la_piata(p, q, abatere=ABATERE_MAX):
        """Prețul mediu la care se ia acum cantitatea q (cu semn) din registru; None dacă nu e destulă sau dacă prețul mediu iese la peste `abatere` de mijloc (None = oricât)."""
        rest, bani = abs(q), 0.0
        for pr, c in p.niveluri(1 if q > 0 else -1, 5000):
            x = min(c, rest)
            bani += x * pr
            rest -= x
            if rest <= 1e-9 * abs(q):
                pr = bani / abs(q)
                return pr if abatere is None or abs(pr / p.mijloc - 1) <= abatere else None
        return None

    def volum(self, pf) -> float:
        """Mediana volumului pe zi, ultimele 30 de zile (cel puțin 14)."""
        v = sorted(self.vol.get(pf) or ())
        n = len(v)
        return (v[(n - 1) // 2] + v[n // 2]) / 2 if n >= N_ZILE_MIN else 0.0

    def ordinea(self, e) -> list:
        """Monedele pentru coș, de la cea mai tranzacționată; întâi cele scrise în fișier, dacă deblocarea le are."""
        z = e["intrare"] - ZI
        fara = {x["piata"] for x in self.ev if x["T"] - COS_INAINTE * ZI <= z <= x["T"] + COS_DUPA * ZI} | {e["piata"], *FARA}
        scrise = list(e.get("cos") or ())
        return scrise + [pf for v, pf in sorted((-self.volum(pf), pf) for pf in self.vol) if v < 0 and pf not in fara and pf not in scrise]

    def _finantare(self, z, t):
        """Finanțarea fiecărui picior până acum. După o repornire se așteaptă primul ticker (rata din registru ar fi zero); o pauză de peste o oră se socotește din istoricul bursei."""
        for pf, q in z["q"].items():
            p = self.piete.get(pf)
            if p is None or not 0 < (p.marcaj or 0) < float("inf") or not p.t_marcaj:
                continue
            t0, m = z["t_fin"][pf], p.marcaj
            if t - t0 > ORA + 10 * MIN and self._get is not None:
                L = self._istoric_finantare(pf)
                if L is None:
                    continue                                 # cererea e pe drum
                del self._istoric[pf]                        # folosit; la altă pauză se cere din nou
                x = [(h, r) for h, r in L if t0 - ORA < h < t]
                z["fin"] -= sum(q * (m + z["ult"][pf]) / 2 * r * (min(h + ORA, t) - max(h, t0)) / ORA for h, r in x)
                t0 = max([t0, *(min(h + ORA, t) for h, _r in x)])      # ce nu acoperă istoricul (ora în curs) merge cu rata de acum
            z["fin"] -= q * m * p.finantare_ora * (t - t0) / ORA
            z["t_fin"][pf] = t
            if self._bun(p, False):
                z["ult"][pf] = m

    def _istoric_finantare(self, pf):
        """[(ora de început, în ms, rata relativă pe oră)] din istoricul public al bursei; None cât nu a venit. Se cere o singură dată, în alt fir, ca gazda să nu aștepte."""
        if pf not in self._istoric:
            self._istoric[pf] = None

            def ia():
                L = []
                try:
                    for x in self._get(ISTORIC + pf)["rates"]:
                        h, r = calendar.timegm(time.strptime(x["timestamp"][:19], "%Y-%m-%dT%H:%M:%S")) * 1000, float(x["relativeFundingRate"])
                        if abs(r) <= 0.01:
                            L.append((h, r))
                except Exception:  # noqa: BLE001 — fără istoric, pauza se socotește cu rata de acum
                    L = []
                self._istoric[pf] = L
            threading.Thread(target=ia, daemon=True).start()
        return self._istoric[pf]

    def _marcaj(self, z, pf) -> float:
        """Marcajul de acum al unui picior; dacă datele lui nu sunt bune, ultimul marcaj bun."""
        p = self.piete.get(pf)
        return p.marcaj if self._bun(p, False) else z["ult"][pf]

    def _pierdere(self, z):
        """Cât a câștigat perechea de la intrare, din marcaje, ca parte din suma unui picior. Un picior fără date intră cu ultimul lui marcaj bun; None numai când nu e viu niciunul."""
        if not any(self._bun(self.piete.get(pf), False) for pf in z["q"]):
            return None
        return sum(q * (self._marcaj(z, pf) - z["marcaj0"][pf]) for pf, q in z["q"].items()) / z["usd"]

    def _valoare(self, z) -> float:
        """Banii unei deblocări, socotiți la marcajele de acum: ce s-a încasat și plătit până aici, plus ce mai ține."""
        return z["flux"] + z["fin"] + sum(q * self._marcaj(z, pf) for pf, q in z["q"].items())

    def _fara_date(self, z, i, t):
        """O monedă suspendată sau fără date bune de zece minute se spune o dată; când își revine, la fel."""
        for pf in z["q"]:
            p = self.piete.get(pf)
            if self._bun(p, False):
                if z["fara"].pop(pf, [0, False])[1]:
                    self.reg.eveniment(t, "deblocari", f"{i}: {nume(pf)} are din nou date bune")
                continue
            x = z["fara"].setdefault(pf, [t, False])
            if not x[1] and t - x[0] >= 10 * MIN:
                x[1], self.murdar = True, True
                self.reg.eveniment(t, "deblocari", f"{i}: {nume(pf)} nu are date bune de zece minute ({p.motiv if p is not None else 'nu mai e la bursă'}); se socotește cu ultimul marcaj bun")

    def _lichidare(self, t):
        """Marja pe tot brațul: dacă două secunde la rând banii rămași sunt sub 5% din expunere, totul se închide pe loc, iar pierderea se oprește la banii brațului."""
        ramas = self.bani + sum(self._valoare(z) for z in self.poz.values())
        expus = sum(abs(q) * self._marcaj(z, pf) for z in self.poz.values() for pf, q in z["q"].items())
        self._goale = self._goale + 1 if self.poz and ramas <= INTRETINERE * expus else 0
        if self._goale >= 2:
            self._goale = 0
            for i, z in list(self.poz.items()):
                z["iese"] = {"t": t, "motiv": "lichidare"}
                self._inchide(i, t, True)

    # ---------- timpul ----------
    def secunda(self, t):
        if t // MIN != self._min:
            self._min = t // MIN
            self._minutul(t)
        if self.poz:
            self._lichidare(t)
        for i in [i for i, z in self.poz.items() if z["iese"]]:
            self._inchide(i, t)
        if self.steag and not self.oprit:
            for e in self.ev:
                if e["intrare"] + 1000 <= t < e["T"] and e["id"] not in self.facute and not e.get("amanat") and e["procent"] >= PROCENT_MIN:
                    self._intrarea(e, t)

    def _minutul(self, t):
        self.steag = steagul(self.radacina)
        if self.steag and not self.pornit_la:
            self.pornit_la, self.murdar = t, True
        self._volumele(t)
        for i, z in self.poz.items():
            self._finantare(z, t)
            self._fara_date(z, i, t)
            if not z["iese"]:
                r = self._pierdere(z)
                z["rau"] = z["rau"] + 1 if r is not None and r <= -STOP else 0
                ce = "termen" if t >= z["T"] else "oprit din steag" if self.steag is False else "stop" if z["rau"] >= 2 else None
                if ce:
                    z["iese"] = {"t": t, "motiv": ce}
        self.murdar = self.murdar or bool(self.poz) and self._min % 5 == 0

    def _volumele(self, t):
        """În primele zece minute ale zilei, volumul pe 24 de ore din ticker e chiar volumul zilei încheiate: se adaugă la ultimele 30."""
        zi = t // ZI
        if zi == self.zi:
            return
        if t % ZI < 10 * MIN:
            v = {pf: self.piete[pf].vol24 for pf in self.vol if pf in self.piete}
            if sum(x > 0 for x in v.values()) < 0.8 * len(v):
                return                                       # abia pornit: tickerele încă vin; se încearcă la minutul următor
            for pf, x in v.items():
                if x > 0:
                    self.vol[pf] = [*self.vol[pf], round(x)][-N_ZILE:]
        self.zi, self.murdar = zi, True

    # ---------- intrarea ----------
    def _intrarea(self, e, t):
        if t - e["intrare"] > INTARZIERE_MS:
            return self._lasa(e, t, self._asteapta.get(e["id"]) or "aplicația nu mergea la ora intrării")
        de_ce = self._intra(e, t)
        if de_ce:
            self._asteapta[e["id"]] = de_ce

    def _lasa(self, e, t, de_ce):
        self.facute.append(e["id"])
        self.murdar = True
        self.reg.eveniment(t, "deblocari", f"{e['id']}: nu intră; {de_ce}")

    @staticmethod
    def _cantitatea(p, usd) -> float:
        return round(usd / p.mijloc / p.lot) * p.lot

    def _intra(self, e, t):
        """Deschide toate cele 11 poziții în aceeași secundă, ca suma lor să fie zero. Întoarce ce lipsește, dacă nu se poate încă."""
        p, v = self.piete.get(e["piata"]), self.volum(e["piata"])
        if v < VOLUM_MIN or PARTE_VOLUM * v < PICIOR_MINIM:
            self._lasa(e, t, f"volumul e prea mic, {mii(v)} USD pe zi")
            return None
        if p is None:
            return "piața nu e în fluxul contului"
        if not self._bun(p):
            return f"registrul {nume(e['piata'])} nu a fost bun ({p.motiv or 'spread mare'})"
        L = self.ordinea(e)
        ales = [pf for pf in L if pf in self.piete][:N_COS]
        rele = [nume(pf) for pf in ales if not self._bun(self.piete[pf])]
        if rele:
            if t - self._prima.setdefault(e["id"], t) < RABDARE_MS:
                return f"registre care nu erau bune în coș: {', '.join(rele)}"
            ales = [pf for pf in L if self._bun(self.piete.get(pf))][:N_COS]
        if len(ales) < N_COS:
            return "prea puține registre bune pentru coș"
        scrise = e.get("cos") or {}
        w = {pf: scrise[pf] for pf in ales} if set(ales) == set(scrise) else dict.fromkeys(ales, 1 / N_COS)
        usd = min(PICIOR_USD, PARTE_VOLUM * v)
        q = {e["piata"]: -self._cantitatea(p, usd), **{pf: self._cantitatea(self.piete[pf], usd * x) for pf, x in w.items()}}
        if not all(q.values()):
            return "o treaptă de cantitate e prea mare pentru suma aceasta"
        pret = {pf: self._la_piata(self.piete[pf], x) for pf, x in q.items()}
        if None in pret.values():
            return "un registru era prea subțire: suma ar fi ieșit la peste 1% de mijloc"
        com = sum(abs(x) * pret[pf] for pf, x in q.items()) * TAKER
        cos = ", ".join(nume(pf) for pf in w)
        intarziere = (t - e["intrare"]) // 1000
        de_ce = f"pe {zi_om(e['T'])} se deblochează {e['procent']:.0f}% din ce circulă ({e['primesc']})"
        m0 = {pf: self.piete[pf].marcaj for pf in q}
        self.poz[e["id"]] = {"piata": e["piata"], "data": e["data"], "procent": e["procent"], "T": e["T"], "usd": usd, "t_semnal": e["intrare"], "t": t, "intarziere_s": intarziere, "pondere": w, "q": q, "q0": dict(q),
                             "pret": pret, "pret1": {}, "marcaj0": m0, "ult": dict(m0), "t_fin": dict.fromkeys(q, t), "fara": {}, "socotite": [], "fin": 0.0, "com": com, "flux": -sum(x * pret[pf] for pf, x in q.items()) - com, "rau": 0, "iese": None, "de_ce": de_ce}
        self.facute.append(e["id"])
        self.umpleri += len(q)
        self.murdar = True
        self._scrie_rand(e["id"], self.poz[e["id"]])
        self.reg.eveniment(t, "deblocari", f"{e['id']}: vinde {nume(e['piata'])} și cumpără câte o zecime din {cos}, {mii(usd)} USD pe fiecare parte; {de_ce}" + (f"; a intrat cu {cate(round(intarziere / 60), 'un minut', 'minute')} întârziere" if intarziere >= 60 else ""))
        return None

    # ---------- ieșirea ----------
    def _inchide(self, i, t, pe_loc=False):
        """Fiecare poziție se închide când registrul ei e bun; de obicei toate, în aceeași secundă. După două ore (sau la lichidare) se iese oricum."""
        z = self.poz[i]
        self._finantare(z, t)
        asteptat = t - z["iese"]["t"]
        oricum = pe_loc or asteptat > INTARZIERE_MS
        for pf, q in list(z["q"].items()):
            p = self.piete.get(pf)
            pr = self._la_piata(p, -q, None if oricum else ABATERE_MAX) if self._bun(p, not oricum and asteptat < RABDARE_IESIRE_MS) else None
            if pr is None:
                if not oricum:
                    continue
                pr = z["ult"][pf] * (1 - FARA_REGISTRU if q > 0 else 1 + FARA_REGISTRU)
                z["socotite"].append(pf)
            c = abs(q) * pr * TAKER
            z["flux"] += q * pr - c
            z["com"] += c
            z["pret1"][pf] = pr
            del z["q"][pf]
            self.umpleri += 1
            self.murdar = True
        if z["q"]:
            return
        net = z["flux"] + z["fin"]
        limita = -min(CAPITAL_USD, max(self.bani, 0.0))
        if net < limita:                                     # restul pierderii îl acoperă bursa: contul nu poate ajunge sub zero
            z["flux"] += limita - net
            net = limita
        self.bani += net
        self.n += 1
        self.castigate += net > 0
        del self.poz[i]
        self._scrie_rand(i, z, t, net)
        self.reg.eveniment(t, "deblocari", f"{i}: iese ({z['iese']['motiv']}): {net:+.2f} USD, {100 * net / z['usd']:+.1f}%; adunat {self.bani - CAPITAL_USD:+.2f} USD din {cate(self.n, 'o deblocare', 'deblocări')}"
                           + (f"; fără registru, socotite la ultimul marcaj cu 1% pierdere: {', '.join(nume(pf) for pf in z['socotite'])}" if z["socotite"] else ""))
        if self.bani - CAPITAL_USD <= STOP_ADUNAT_USD and not self.oprit:
            self.oprit = f"s-a oprit singur la {self.bani - CAPITAL_USD:+.0f} USD adunat"
            self.reg.eveniment(t, "deblocari", self.oprit)

    def _scrie_rand(self, i, z, t=None, net=None):
        """Un rând pe deblocare: scris la intrare, completat la ieșire. `picioare`: piața -> [ponderea (−1 = moneda vândută), cantitatea, prețul de intrare, prețul de ieșire]."""
        P = {pf: [z["pondere"].get(pf, -1), q, z["pret"][pf], z["pret1"].get(pf)] for pf, q in z["q0"].items()}
        self.reg.adauga("deblocari", i, z["piata"], z["data"], z["procent"], z["usd"], z["t_semnal"], z["t"], t, z["intarziere_s"], json.dumps(P), z["com"], z["fin"], net, 100 * net / z["usd"] if net is not None else None,
                        z["iese"]["motiv"] if t else None, z["de_ce"])

    # ---------- ecran ----------
    def net(self) -> float:
        return self.bani - CAPITAL_USD + sum(self._valoare(z) for z in self.poz.values())

    def se_vede(self) -> bool:
        return bool(self.steag or self.poz or self.n)

    def ecran(self, t) -> dict:
        zile, net = (t - self.pornit_la) / ZI if self.pornit_la else 0.0, self.net()
        tine = [f"SHORT {nume(z['piata'])} până pe {zi_om(z['T'])}" for z in self.poz.values()]
        L = [e for e in self.ev if e["intrare"] + INTARZIERE_MS >= t and e["id"] not in self.facute and not e.get("amanat")]
        urm = min(L, key=lambda e: e["intrare"]) if L else None
        if tine:
            acum = f"ține {', '.join(tine)} și LONG pe câte zece monede mari"
            fara = sorted({nume(pf) for z in self.poz.values() for pf, x in z["fara"].items() if x[1]})
            if fara:
                acum += f" (fără date bune acum: {', '.join(fara)})"
        elif self.oprit:
            acum = self.oprit
        elif not self.steag:
            acum = "oprit din steag"
        else:
            acum = "așteaptă"
        if urm and self.steag and not self.oprit:
            acum += f"; urmează {nume(urm['piata'])}, din {zi_om(urm['intrare'])}" if urm["intrare"] >= t else f"; intră pe {nume(urm['piata'])}: {self._asteapta.get(urm['id']) or 'acum'}"
        elif not L:
            acum += "; calendarul s-a terminat și trebuie refăcut"
        return {"id": self.id, "nume": self.nume, "net_usd": round(net, 2), "umpleri": self.umpleri, "usd_zi": round(net / zile, 2) if zile >= 1 else None, "zile": round(zile, 1),
                "text": f"Vinde moneda care urmează să-și deblocheze echipa și investitorii: {acum}. {cate(self.n, 'O deblocare încheiată', 'deblocări încheiate')}, {self.castigate} pe plus. "
                        f"Numai de urmărit: se oprește la −{mii(STOP_ADUNAT_USD)} USD."}
