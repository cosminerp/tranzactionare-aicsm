"""Cine conduce plasa mare și ce parte din ea ascultă straturile, după fișierul de hotărâre al coordonatorului, `date/curajos/reteta.json`. Se citește din mers, la 5 secunde; fără el totul e ca înainte.

    {"mod": "oprit" | "umbra" | "jumatati" | "tot", "reteta": "intreaga" | "iesirea", "conducator": "batranul" | "vera-1" | "nimeni", "pe": "tot" | "jumatate", "motiv": "pe scurt, de ce; se vede pe ecran",
     "supra": {"batranul": {"k": 2, "ordin": 2000, "piata": 4000}, "vera-1": {"k": 2, "ordin": 1000, "piata": 2000}}, "supra_umbra": la fel, sau câte o listă de astfel de variante}

mod: rețeta straturilor (`reteta.py`).
  * „oprit”: nimic; o poziție care ieșea după rețetă trece pe loc la ieșirea obișnuită;
  * „umbra”: numai pe hârtie, lângă umbra Bătrânului și lângă a Verei: „rețeta întreagă” și „numai ieșirea mai departe”, pe toate piețele, cu aceleași hotărâri, sume și plafoane ca martorul lor;
  * „jumatati”: în contul adevărat, jumătate din piețe, trase la sorți în fiecare zi UTC (`reteta.la_sorti`); conturile pe hârtie merg mai departe;
  * „tot”: toate piețele.
apoi: {"mod": "tot", "zile": 7} = la „umbra” și la „jumatati”, numai ieșirea mai departe trece singură la modul acesta după atâtea zile întregi în care, pe hârtie, a adus la un loc mai mult decât martorul ei.
reteta: ce se pune în contul adevărat la „jumatati” și „tot”: „intreaga” (cu părerea straturilor) sau numai „iesirea” mai departe, care nu are nevoie de nicio părere.
conducator: lipsă = ca înainte (fabrica își alege campionul); „batranul” = chiar Bătrânul; un creier = el, de la prima oră liniștită, pe toate piețele sau pe jumătate din ele („pe”), Bătrânul cu restul.
  „nimeni” = plasa nu mai deschide nimic; ce ține se închide după regulile lui, iar toate conturile pe hârtie merg mai departe.
  O alegere a lui Cosmin din pagină trece peste fișier; a lui Claude din aplicație, nu. Dacă pozițiile creierului pierd 400 USD într-o zi sau dacă el rămâne cu 600 USD în urma Bătrânului în cinci zile
  (nu mai devreme de două), Bătrânul se întoarce pe loc și rămâne până se scrie altă hotărâre (alt „motiv” sau alt „pe”).

intoarce: {"zile": 7} = la „nimeni”, plasa pornește din nou singură, condusă de primul creier care, pe hârtie, cu ieșirea mai departe, are atâtea zile întregi la rând pe plus la un loc, din care cel
  puțin șapte din zece pe plus fiecare. Dacă apoi creierul nu poate conduce sau îl întoarce paza, nu vine Bătrânul: iar nu mai deschide nimeni nimic.

supra: suprascrierea în contul adevărat, oricare ar fi `mod`, pentru fiecare conducător a lui: trec pe loc cele ale celui care conduce chiar atunci, iar pe jumătate din piețe fiecare jumătate le are pe ale ei.
  * „k” (κ), între 1 și 4: ordinele de intrare ale unei părți însumează κ × (plafonul − stocul); stocul se oprește tot la plafon. 1 = ca înainte;
  * „ordin”, USD pe ordin, și „piata”, cel mult câți USD pe o piață: la treapta 3; la altă treaptă de îndrăzneală, în aceeași proporție.
  Ce lipsește e ca înainte: κ 1, 1.000 pe ordin, 3.000 pe piață.
supra_umbra: la fel, pentru conturile pe hârtie, oricare ar fi `mod`: o variantă sau cel mult trei de fiecare; lipsă = niciuna. Fiecare stă lângă martorul ei (Bătrânul, creierul), simplă și, cât rețeta nu e oprită,
  cu ieșirea mai departe; are limita de mesaje a bursei și garanția ei, ca în cont.

O poziție rămâne până la capăt cu eticheta cu care s-a deschis: cine conducea piața și dacă iese după rețetă. Schimbările nu închid nimic; pe o piață cu poziția altui conducător, cel nou intră după ce ea
se închide. Când piețele se împart în jumătăți, fiecare are partea ei din plafon: aceleași sume, iar una nu ia locul celeilalte. Laolaltă nu trec niciodată de plafoanele de până acum.

În registru: `reteta_umpleri` (eticheta și părerea la fiecare umplere), `reteta_zile` (câștigul plasei pe zi, piață și etichetă) și `reteta_perechi` (pe zile UTC, „cu” față de „fără”)."""
from __future__ import annotations

import json
import math
import re
import statistics

from ..plasa.formator import JOS, SUS
from .brate import Umbra
from .casa import GARANTIE_MAX, LIBER_SUPRA, LINISTE_PCT, UNITATI_ASTEPTARE, UNITATI_IMEDIAT
from .casierie import ziua_de
from .invatare import semnatura
from .plasa_mare import cate, mii
from .poarta import Poarta
from .reteta import Iesirea, Parerea, cu_parte, la_sorti

BATRANUL, VERA, NIMENI = "batranul", "vera-1", "nimeni"
VALORI = {"mod": ("oprit", "umbra", "jumatati", "tot"), "reteta": ("intreaga", "iesirea"), "pe": ("tot", "jumatate")}
FARA_HOTARARE = {"mod": "oprit", "reteta": "intreaga", "conducator": None, "pe": "tot", "motiv": "", "supra": {}, "supra_umbra": {}, "apoi": {}, "intoarce": {}, "altfel": None}
AZI = {"k": 1.0, "ordin": 1000, "piata": 3000}               # fără suprascriere, la treapta 3
SUPRA_MAX, ORDIN_USD, PIATA_USD, VARIANTE_MAX = 4.0, (1000, 2000), 4000, 3      # ce s-a măsurat în Arena: κ până la 4, ordine de 1.000 și de 2.000 USD, cel mult 4.000 pe piață
CINE = r"[a-z0-9][a-z0-9_-]{0,29}"
SARE_RETETA, SARE_CONDUCATOR = "reteta-1", "conducator-1"
PAGUBA_ZI_USD = 400.0                                        # cât are voie să piardă creierul într-o zi (ziua României sau ultimele 24 de ore, care e mai rea)
RAMANERE_USD, RAMANERE_ZILE, RAMANERE_DUPA_ORE = 600.0, 5, 48      # cât are voie să rămână în urma Bătrânului, în câte zile și de când se judecă
LIPSURI = 3                                                  # după atâtea citiri la rând fără fișier, hotărârea e retrasă (o clipă lipsește și cât e înlocuit)
ZI, ORA = 86400000, 3600000
ACOPERIRE, ZILE_PUTINE = 0.75, 30                            # o zi intră la socoteală numai cu date bune trei sferturi din ea; sub atâtea zile se spune că sunt puține
FELURI = {"r": "Rețeta straturilor", "d": "Numai ieșirea mai departe"}      # conturile pe hârtie: „r:batranul”, „d:vera-1”, …
ZERO = (0.0, 0)


def hotararea(d) -> dict:
    """Fișierul, verificat. O valoare care nu se înțelege îl face nul pe tot: mai bine rămâne hotărârea dinainte decât jumătate din una nouă."""
    if not isinstance(d, dict):
        raise ValueError("nu e un obiect")
    o = {**FARA_HOTARARE, **{k: d[k] for k in FARA_HOTARARE if d.get(k) is not None}}
    if o["conducator"] in ("", "automat"):
        o["conducator"] = None
    for k, L in VALORI.items():
        if o[k] not in L:
            raise ValueError(f"{k}: {o[k]!r} nu e printre {', '.join(L)}")
    if o["conducator"] is not None and not (isinstance(o["conducator"], str) and re.fullmatch(CINE, o["conducator"])):
        raise ValueError(f"conducator {o['conducator']!r}: nu e un nume de creier")
    o["motiv"] = " ".join(str(o["motiv"]).split())[:300]
    for camp in ("supra", "supra_umbra"):
        if not isinstance(o[camp], dict) or not all(re.fullmatch(CINE, c) for c in o[camp]):
            raise ValueError(f"{camp}: aștept, pe conducători, ceva ca {{\"vera-1\": {{\"k\": 2, \"ordin\": 1000, \"piata\": 2000}}}}")
    a = o["apoi"]
    if a and not (isinstance(a, dict) and set(a) == {"mod", "zile"} and a["mod"] in ("jumatati", "tot") and type(a["zile"]) is int and 3 <= a["zile"] <= 60):
        raise ValueError("apoi: aștept ceva ca {\"mod\": \"tot\", \"zile\": 7}")
    a = o["intoarce"]
    if a and not (isinstance(a, dict) and set(a) == {"zile"} and type(a["zile"]) is int and 5 <= a["zile"] <= 60):
        raise ValueError("intoarce: aștept ceva ca {\"zile\": 7}")
    if o["altfel"] not in (None, NIMENI):
        raise ValueError("altfel: lipsește sau e „nimeni”")
    o["supra"] = {c: v for c, x in o["supra"].items() if (v := supra(x)) != AZI}
    o["supra_umbra"] = {c: list(v.values())[:VARIANTE_MAX] for c, L in o["supra_umbra"].items() if (v := {varianta(y): y for x in (L if isinstance(L, list) else [L]) if (y := supra(x)) != AZI})}
    return o


def supra(d) -> dict:
    """O suprascriere, verificată: {"k": κ, "ordin": USD pe ordin, "piata": USD pe piață}, la treapta 3; ce lipsește e ca azi."""
    if not isinstance(d, dict) or set(d) - set(AZI) or any(isinstance(x, bool) or not isinstance(x, (int, float)) for x in d.values()):
        raise ValueError(f"supra {d!r}: aștept k, ordin și piata, ca numere")
    o = {**AZI, **d}
    if not (1 <= o["k"] <= SUPRA_MAX and ORDIN_USD[0] <= o["ordin"] <= ORDIN_USD[1] and o["ordin"] <= o["piata"] <= PIATA_USD):
        raise ValueError(f"supra {d!r}: k stă între 1 și {SUPRA_MAX:g}, ordin între {ORDIN_USD[0]} și {ORDIN_USD[1]}, piata între ordin și {PIATA_USD}")
    return {"k": round(float(o["k"]), 2), "ordin": round(o["ordin"]), "piata": round(o["piata"])}


def varianta(x: dict) -> str:
    """Numele scurt al unei suprascrieri: „2x1000x2000”."""
    return f"{x['k']:g}x{x['ordin']}x{x['piata']}"


def din_nume(f: str) -> dict | None:
    """„s2x1000x2000” sau „sd2x1000x2000” (felul unui cont pe hârtie) -> suprascrierea lui; None la celelalte feluri."""
    if f[0] != "s":
        return None
    k, ordin, piata = f.lstrip("sd").split("x")
    return {"k": float(k), "ordin": int(ordin), "piata": int(piata)}


def marimea(m: dict, x: dict) -> dict:
    """Mărimile unei trepte, cu ordinul și plafonul pe piață ale suprascrierii: în aceeași proporție la orice treaptă."""
    if (x["ordin"], x["piata"]) == (AZI["ordin"], AZI["piata"]):
        return m
    return {**m, "usd_pe_ordin": m["usd_pe_ordin"] * x["ordin"] / AZI["ordin"], "usd_pe_piata": m["usd_pe_piata"] * x["piata"] / AZI["piata"]}


def spusa(x: dict) -> str:
    """Suprascrierea, pentru om."""
    return f"{x['k']:g}×, ordine de {mii(x['ordin'])} USD, cel mult {mii(x['piata'])} pe piață".replace(".", ",", 1 if x["k"] % 1 else 0)


def bani(x: float) -> str:
    """12,4 -> „+12 USD”; −0,3 -> „−0,30 USD”."""
    x = round(x, 0 if abs(x) >= 10 else 2) or 0.0
    return f"{'+' if x > 0 else '−' if x < 0 else ''}{mii(x) if abs(x) >= 10 else f'{abs(x):.2f}'.replace('.', ',')} USD"


def pct(x: float) -> str:
    return f"{x:.1f}%".replace(".", ",")


def t_perechi(L) -> float | None:
    """t-ul diferenței dintre „cu” și „fără”, pereche pe zile: de câte ori își depășește eroarea."""
    d = [a - b for _zi, a, b in L]
    s = statistics.stdev(d) if len(d) > 2 else 0.0
    return statistics.fmean(d) / s * math.sqrt(len(d)) if s > 1e-9 else None


class Celula:
    """Motorul plasei, văzut numai pe câteva piețe: un creier își face astfel ordinele pentru partea lui de piață și de plafon."""

    def __init__(self, motor, piete, stoc, supra=1.0):
        self.P, self.F, self.supra, self._m, self._piete, self._stoc = motor.P, motor.F, supra, motor, piete, stoc

    def poate(self, x, parte) -> bool:
        return x.nume in self._piete and self._m.poate(x, parte)

    def stoc_parte(self) -> dict:
        return self._stoc


class Conducerea:
    def __init__(self, P):
        self.P, self.fisier = P, P.dosar / "reteta.json"
        self.hot, self._semn, self._lipsa = dict(FARA_HOTARARE), None, 0
        self.parerea = Parerea(P.date / "straturi" / "parere.npz", P.eroare)
        self.iesirea = Iesirea(self.parere, self.eticheta, False)      # la plasa contului adevărat
        self.umbre: dict = {}                                # numele -> contul pe hârtie al rețetei
        self.gol = False                                     # nu conduce nimeni: plasa nu deschide nimic (vezi `nimeni`)
        self.cine, self.hotarat_de = None, "fabrica"         # creierul care conduce acum (None = Bătrânul) și cine a hotărât așa: „cosmin”, „coordonatorul”, „paza” (întoarcerea singură), „claude” sau „fabrica”
        self.preluat = None                                  # cât conduce un creier din fișier: de când, ce au adus pozițiile lui și ce a făcut Bătrânul de atunci
        self.intors = None                                   # {semn, t, text}: hotărârea de la care Bătrânul s-a întors singur, și de ce
        self.asteapta = ""                                   # de ce nu conduce chiar acum cel scris în fișier
        self.alta_supra = False                              # la ultima hotărâre s-au schimbat κ sau mărimile ordinelor
        self._zar: tuple = (None, {})
        self.net = None                                      # piața -> netul plasei la ultima socoteală; None până la reluarea contului
        self.azi: dict = {}                                  # (cine, cu rețeta) -> câștigul plasei în ziua României de acum
        self.utc: dict = {}                                  # (piața, cine, cu rețeta) -> [câștigul, umpleri] în ziua UTC de acum
        self.start: dict = {}                                # contul pe hârtie -> netul lui și al martorului la începutul zilei României
        self.intregi: set = set()                            # perechile care merg de la 00:00 UTC
        self.minute = [0, 0]                                 # în ziua UTC de acum: câte minute au trecut și în câte au avut straturile o părere
        self._zi_scrisa = False                              # s-a încheiat o zi: la citirea următoare se vede dacă ieșirea a ajuns să intre în cont
        self.zile: dict = {}                                 # perechea -> [(ziua, cu, fără)], zilele întregi, din registru
        for p, zi, a, b in P.reg.c.execute("SELECT pereche, zi, cu, fara FROM reteta_perechi WHERE intreaga=1 ORDER BY zi"):
            self.zile.setdefault(p, []).append((zi, a, b))

    # ---------- fișierul ----------
    def _ajunsa(self, h) -> dict:
        """„apoi”: numai ieșirea mai departe intră singură în cont, după atâtea zile întregi în care, pe hârtie, a adus la un loc mai mult decât martorul ei, la Bătrânul și la creierul hotărât, fiecare în parte.
        Se socotește mereu din registru, de la prima zi: odată ajunsă, rămâne ajunsă și după reporniri. La „nimeni”, la fel, întoarcerea plasei."""
        if h["conducator"] == NIMENI:
            return self._intoarsa(h)
        a = h["apoi"]
        if not a or h["reteta"] != "iesirea" or h["mod"] not in ("umbra", "jumatati"):
            return h
        L = [self.zile.get(f"d:{c}") or () for c in {BATRANUL, h["conducator"] or BATRANUL}]
        for k in range(a["zile"], min(map(len, L)) + 1):
            if all(sum(x[1] - x[2] for x in l[:k]) > 0 for l in L):
                return {**h, "mod": a["mod"], "apoi": {}}
        return h

    def _intoarsa(self, h) -> dict:
        """„intoarce”: primul creier ale cărui zile pe hârtie, cu ieșirea mai departe, trec pragul scris în capul fișierului. La egalitate de zi, cel cu câștigul mai mare."""
        n = (h["intoarce"] or {}).get("zile")
        if not n:
            return h
        bune = []
        for p, L in self.zile.items():
            if p.startswith("d:") and p[2:] != BATRANUL:
                for k in range(n, len(L) + 1):
                    u = [x[1] for x in L[k - n:k]]
                    if sum(u) > 0 and sum(x > 0 for x in u) >= math.ceil(0.7 * n):
                        bune.append((L[k - 1][0], -sum(u), p[2:]))
                        break
        if not bune:
            return h
        _zi, usd, cine = min(bune)
        return {**h, "conducator": cine, "mod": "tot", "reteta": "iesirea", "pe": "tot", "apoi": {}, "intoarce": {}, "altfel": NIMENI, "motiv": f"pe hârtie, cu ieșirea mai departe, a adus {bani(-usd)} în {cate(n, '', 'zile întregi')}"}

    def citeste(self, t):
        """`reteta.json`. Lipsă = nicio hotărâre; stricat = rămâne cea dinainte, iar greșeala se scrie o dată."""
        if self._zi_scrisa:
            self._zi_scrisa = False
            if (h := self._ajunsa(self.hot)) != self.hot:
                self._schimba(t, h)
        try:
            s = semnatura(self.fisier)
            self._lipsa = 0
            if s == self._semn:
                return
            text = self.fisier.read_text(encoding="utf-8-sig")
        except FileNotFoundError:
            self._lipsa += 1
            if self._lipsa >= LIPSURI and self.hot != FARA_HOTARARE:
                self._semn = None
                self._schimba(t, dict(FARA_HOTARARE))
            return
        except (OSError, UnicodeDecodeError):
            return                                           # e scris chiar acum
        self._semn = s
        try:
            nou = self._ajunsa(hotararea(json.loads(text)))
        except ValueError as e:
            self.P.eroare("reteta.json", e)
            return
        if nou != self.hot:
            self._schimba(t, nou)

    def _schimba(self, t, nou):
        P, vechi = self.P, self.hot
        self._aduna_tot()                                    # ce s-a câștigat până acum ține de hotărârea dinainte
        self.hot = nou
        if (nou["mod"], nou["reteta"]) != (vechi["mod"], vechi["reteta"]):
            self.intregi.discard("jumatati")
        if (nou["conducator"], nou["pe"]) != (vechi["conducator"], vechi["pe"]):
            self.intregi.discard("conducator")
        self.iesirea.pornita = nou["mod"] in ("jumatati", "tot")
        pe = ", pe jumătate din piețe" if nou["conducator"] not in (None, BATRANUL) and nou["pe"] == "jumatate" else ""
        P.eveniment(t, "hotarare", f"rețeta straturilor: {nou['mod']}{', numai ieșirea mai departe' if nou['reteta'] == 'iesirea' else ''}; conducătorul plasei: {nou['conducator'] or 'după regula fabricii'}{pe}{''.join(f'; suprascriere la {self.nume(c)}: {spusa(x)}' for c, x in nou['supra'].items())}{'. ' + nou['motiv'] if nou['motiv'] else ''}")
        self.potriveste_umbrele(t)
        if P.alegere_zi is not None:
            P._cine_conduce(t)

    def supra(self, cine) -> dict:
        """Suprascrierea hotărâtă pentru un conducător (None = Bătrânul)."""
        return self.hot["supra"].get(cine or BATRANUL, AZI)

    def pune_supra(self) -> bool:
        """Suprascrierea celui care conduce acum trece la plasa contului adevărat: câte ordine, cât de mari, și poarta de mesaje care duce mai multe. Pe jumătate din piețe, ale Bătrânului le pune `alege`.
        Întoarce True dacă s-a schimbat ceva."""
        P, k = self.P, self.P.casa
        j, x = k.jucatori["plasa"], self.supra(self.cine)
        m, supra_max = marimea(P.marimi_plasa[P.comenzi["indrazneala"]], x), max(x["k"], self.supra(None)["k"] if self.pe_jumatate else 1.0)
        nou = supra_max != j.motor.supra or any(m[c] != j.marime[c] for c in ("usd_pe_ordin", "usd_pe_piata", "usd_pe_parte"))
        j.motor.supra = supra_max
        j.pune_marimea(m)
        k.poarta.liber = LIBER_SUPRA if supra_max > 1 else Poarta(k.poarta.limita).liber
        return nou

    def parere(self, pf) -> float | None:
        """Părerea după care iese o poziție din contul adevărat; la „numai ieșirea mai departe” e mereu 0: nimic nu se retrage, totul stă mai departe."""
        return 0.0 if self.hot["reteta"] == "iesirea" else self.parerea.acum.get(pf)

    # ---------- eticheta ----------
    def _sorti(self, pf, t) -> tuple:
        """(jumătatea conducătorului, jumătatea rețetei) ale pieței în ziua UTC de la ora t."""
        if self._zar[0] != t // ZI:
            self._zar = (t // ZI, {})
        z = self._zar[1].get(pf)
        if z is None:
            zi = ziua_de(t)
            z = self._zar[1][pf] = la_sorti(pf, zi, SARE_CONDUCATOR), la_sorti(pf, zi, SARE_RETETA)
        return z

    @property
    def pe_jumatate(self) -> bool:
        return self.cine is not None and self.din_fisier and self.hot["pe"] == "jumatate"

    @property
    def din_fisier(self) -> bool:
        return self.hotarat_de in ("coordonatorul", "paza")

    def eticheta(self, pf, t) -> tuple:
        """Cine conduce piața acum și dacă o poziție care se deschide pe ea iese după rețetă."""
        a, b = self._sorti(pf, t)
        return self.cine if self.cine and (a or not self.pe_jumatate) else BATRANUL, self.hot["mod"] == "tot" or self.hot["mod"] == "jumatati" and b

    # ---------- cine conduce ----------
    def _cine_hotaraste(self) -> str:
        """Omul din pagină, apoi fișierul coordonatorului, apoi Claude din aplicație, apoi fabrica."""
        C = self.P.comenzi
        ales = C["campion"] != "automat"
        return "cosmin" if ales and C["campion_cine"] == "cosmin" else "coordonatorul" if self.hot["conducator"] is not None else "claude" if ales else "fabrica"

    def conducatorul(self, t):
        """Creierul care conduce în minutul acesta sau None (Bătrânul)."""
        self.hotarat_de = self._cine_hotaraste()
        if self.hotarat_de == "coordonatorul":
            c = self._din_fisier(t)
        else:
            self.preluat, self.asteapta = None, ""
            c = self.P.inv.conducator(self.P.comenzi["campion"])
        self.cine = c.id if c is not None else None
        self.gol = c is None and self.din_fisier and NIMENI in (self.hot["conducator"], self.hot["altfel"])
        return c

    def sef(self):
        """La fel, fără să schimbe nimic: pentru desenul minutului, care se face înaintea hotărârii."""
        inv = self.P.inv
        return inv.conducator(self.P.comenzi["campion"] if self._cine_hotaraste() != "coordonatorul" else self.preluat["creier"] if self.preluat is not None else None)

    def de_ce(self) -> str:
        """De ce conduce cel care conduce acum, când nu e după regula de fiecare zi."""
        h = self.hot
        if self.hotarat_de == "paza":
            return self.intors["text"]
        if self.hotarat_de != "coordonatorul":
            return ""
        return f"{self.nume(h['conducator'])} {self.asteapta}" if self.asteapta else f"hotărârea coordonatorului{f' ({motiv})' if (motiv := h['motiv'].rstrip('.')) else ''}"

    def nume(self, id_) -> str:
        c = self.P.inv.creiere.get(id_) if self.P.inv is not None else None
        return "Nimeni" if id_ == NIMENI else "Bătrânul" if id_ in (None, BATRANUL) else c.nume if c is not None else (self.preluat or {}).get("nume") or id_

    def _din_fisier(self, t):
        P, h, p = self.P, self.hot, self.preluat
        semn = [h["conducator"], h["pe"], h["motiv"]]
        if h["conducator"] in (BATRANUL, NIMENI) or self.intors is not None and self.intors["semn"] == semn:
            self.preluat, self.asteapta = None, ""
            self.hotarat_de = "coordonatorul" if h["conducator"] in (BATRANUL, NIMENI) else "paza"
            return None
        c = P.inv.creiere.get(h["conducator"])
        if p is None or p["creier"] != h["conducator"]:
            self.preluat, self.asteapta = None, self._de_ce_nu(c)
            if self.asteapta:
                return None
            self._preia(t)
        elif p["pe"] != h["pe"]:
            self._preia(t)                                   # altă întindere, alt martor: socoteala o ia de la capăt
        else:
            text = self._paza(t)
            if text:
                self.intors, self.preluat, self.asteapta, self.hotarat_de = {"semn": semn, "t": int(t), "text": text}, None, "", "paza"
                return None
        gata = c is not None and c.k is not None
        self.asteapta = "" if gata else "nu poate hotărî chiar acum"
        return c if gata else None

    def _de_ce_nu(self, c) -> str:
        """De ce nu poate prelua acum; gol = poate."""
        k = self.P.casa
        if c is None:
            return "nu e printre creierele vii"
        if c.k is None:
            return "strânge încă date și nu poate hotărî"
        if k.pauza is not None:
            return "așteaptă, după golirea contului, să se liniștească piața"
        x = k.miscarea_orei()
        if x is None:
            return "așteaptă o oră întreagă de prețuri Bitcoin"
        return f"așteaptă o oră liniștită (Bitcoin s-a mișcat cu {pct(100 * x)} în ultima; pragul e {pct(LINISTE_PCT)})" if 100 * x >= LINISTE_PCT else ""

    def _preia(self, t):
        h = self.hot
        self.preluat, self.intors = {"creier": h["conducator"], "nume": self.nume(h["conducator"]), "pe": h["pe"], "de_la": int(t), "net": 0.0, "azi": 0.0, "batran": 0.0, "umbra": 0.0,
                                     "umbra_ult": self.P.batran.net_acum(), "probe": [[int(t), 0.0, 0.0]]}, None

    def _martor(self) -> float:
        """Ce a făcut Bătrânul de la preluare: pe umbra lui, pe toate piețele, sau, când conduce și el, pe jumătatea lui din cont."""
        return self.preluat["batran" if self.preluat["pe"] == "jumatate" else "umbra"]

    def _paza(self, t) -> str:
        """Motivul pentru care se întoarce Bătrânul; gol = creierul conduce mai departe."""
        self._aduna_tot()
        p = self.preluat
        V, M, L = p["net"], self._martor(), p["probe"]
        if t - L[-1][0] >= ORA:
            L.append([int(t), round(V, 2), round(M, 2)])
        while len(L) > 1 and L[1][0] <= t - RAMANERE_ZILE * ZI:
            L.pop(0)

        def atunci(zile):                                    # (ora, el, martorul) acum atâtea zile; nimic înainte de preluare
            return next((x for x in reversed(L) if x[0] <= t - zile * ZI), (0, 0.0, 0.0))
        ultimele = V - atunci(1)[1]
        if min(p["azi"], ultimele) <= -PAGUBA_ZI_USD:
            return f"{p['nume']} a pierdut {mii(min(p['azi'], ultimele))} USD {'azi' if p['azi'] <= ultimele else 'în 24 de ore'}, iar limita e {mii(PAGUBA_ZI_USD)}"
        _t, v, m = atunci(RAMANERE_ZILE)
        d, trecut = (V - v) - (M - m), t - p["de_la"]
        if trecut >= RAMANERE_DUPA_ORE * ORA and d <= -RAMANERE_USD:
            return (f"{p['nume']} a rămas cu {mii(d)} USD în urma {'jumătății Bătrânului' if p['pe'] == 'jumatate' else 'umbrei Bătrânului'} în {cate(round(min(trecut / ZI, RAMANERE_ZILE)), '', 'zile')}, "
                    f"iar limita e {mii(RAMANERE_USD)}")
        return ""

    # ---------- ordinele plasei ----------
    def alege(self, t, c) -> tuple:
        """Ce primește plasa mare acum, când conduce c (None = Bătrânul): ((lățimile jos, sus, ordinea la locuri, sumele jos, sus), celulele). Celulele = ({piața: jumătatea ei}, câte sunt, {jumătatea: κ},
        {piața: cel mult câți USD pe ea}); None = plafonul e al tuturor. Fără fișier e exact alegerea Bătrânului sau a campionului, ca înainte."""
        self.alta_supra = self.pune_supra()
        P, inv, pl = self.P, self.P.inv, self.P.casa.jucatori["plasa"]
        m, plafon, brut = pl.motor, pl.plafon_parte, P.casa.brut_liber()
        intreaga = self.hot["reteta"] == "intreaga"
        aplica = self.iesirea.pornita and (not intreaga or bool(self.parerea.acum))      # fără nicio părere plasa e cea de azi, cu plafonul al tuturor
        pe_c, pe_r, fisier = self.pe_jumatate, aplica and self.hot["mod"] == "jumatati", self.din_fisier
        if not (pe_r or fisier or aplica and c is not None):
            return P.alegere if c is None else c.alegere(inv.R, inv.simboluri, m, pl.marime, plafon, brut), None
        et = {}                                              # piața -> eticheta poziției de pe ea sau, dacă nu ținem nimic, a zilei
        for pf in P.fixe:
            p = self.iesirea.P.get(pf) if m.P[pf].poz else None
            et[pf] = p[0] if p is not None else self.eticheta(pf, t)
        azi = c.id if c is not None else BATRANUL
        activi = (azi, BATRANUL) if pe_c else (azi,)
        cine = {pf: (e[0] if e[0] in activi else None) if fisier else azi for pf, e in et.items()}      # None: poziția altui conducător; piața așteaptă să se închidă
        celula = {pf: (pe_c and e[0] != BATRANUL, pe_r and e[1]) for pf, e in et.items()}
        n = (2 if pe_c else 1) * (2 if pe_r else 1)
        if c is not None and aplica and intreaga:
            c = cu_parte(inv.R, c, inv.X, inv.bune, inv.simboluri, {pf: x for pf, x in self.parerea.acum.items() if pf in et and et[pf][1]})
        K, Q, O = {JOS: dict.fromkeys(P.fixe), SUS: dict.fromkeys(P.fixe)}, {JOS: {}, SUS: {}}, {JOS: [], SUS: []}
        tot, pe = m.stoc_parte(), m.stoc_celule(celula)
        ks, m_batran, plafon_pe = {b: self.supra(b)["k"] for b in activi}, marimea(P.marimi_plasa[P.comenzi["indrazneala"]], self.supra(None)), {}
        for z in dict.fromkeys(celula.values()):
            for cine_z in dict.fromkeys(activi):
                ale = {pf for pf in P.fixe if celula[pf] == z and cine[pf] == cine_z}
                if not ale:
                    continue
                if cine_z == BATRANUL:
                    a = P.alegere
                    if m_batran != pl.marime:                # pe jumătate din piețe: motorul are mărimile creierului, iar aici merg ale Bătrânului
                        a = (*a[:3], *(dict.fromkeys(ale, m_batran["usd_pe_ordin"]) for _ in (JOS, SUS)))
                        plafon_pe.update(dict.fromkeys(ale, m_batran["usd_pe_piata"]))
                else:                                        # partea celulei din plafon, dar nici peste ce mai încape în plafonul întreg
                    stoc = {parte: max(pe[z][parte], tot[parte] - plafon + plafon / n) for parte in (JOS, SUS)}
                    a = c.alegere(inv.R, inv.simboluri, Celula(m, ale, stoc, ks[cine_z]), pl.marime, plafon / n, brut / n)
                for parte, k, q in ((JOS, a[0], a[3]), (SUS, a[1], a[4])):
                    K[parte].update((pf, k.get(pf)) for pf in ale)
                    Q[parte].update((pf, q[pf]) for pf in ale if pf in q)
                    O[parte] += [pf for pf in a[2][parte] if pf in ale]
        return (K[JOS], K[SUS], O, Q[JOS], Q[SUS]), (celula, n, {z: ks[BATRANUL if pe_c and not z[0] else azi] for z in pe}, plafon_pe) if n > 1 else None

    # ---------- conturile pe hârtie ----------
    @staticmethod
    def martorul(nume) -> str:
        """Umbra cu care se compară un cont pe hârtie: aceleași hotărâri, fără rețetă; la suprascrierea cu ieșirea mai departe, cea cu aceeași ieșire."""
        f, b = nume.split(":", 1)
        return "d:" + b if f.startswith("sd") else b if b == BATRANUL else "c:" + b

    def _umbra(self, nume):
        c = self.P.inv.creiere.get(nume[2:]) if self.P.inv is not None and nume.startswith("c:") else None
        return self.P.batran if nume == BATRANUL else c.umbra if c is not None else self.umbre.get(nume)

    def potriveste_umbrele(self, t=None):
        """Conturile pe hârtie apar odată cu martorul lor și dispar odată cu el, când rețeta se oprește sau când suprascrierea nu se mai cere. Fără oră: la pornire, înainte ca umbrele să-și reia pozițiile."""
        P, vera = self.P, self.hot["conducator"] if self.hot["conducator"] not in (None, BATRANUL, NIMENI) else VERA
        vii = {BATRANUL, *(P.inv.creiere if P.inv is not None else ())}
        cu_reteta = [b for b in (BATRANUL, vera) if b in vii] if self.hot["mod"] != "oprit" else []
        vrem = []
        for b in dict.fromkeys([*cu_reteta, *(b for b in self.hot["supra_umbra"] if b in vii)]):
            feluri, S = FELURI if b in cu_reteta else (), [varianta(x) for x in self.hot["supra_umbra"].get(b, ())]
            vrem += [f"{f}:{b}" for f in (*feluri, *(s + x for x in S for s in ("s", "sd")[:1 + bool(feluri)]))]      # „d:” înaintea lui „sd…:”, care e martorul lui
        plecate, noi = [n for n in self.umbre if n not in vrem], [n for n in vrem if n not in self.umbre]
        for nume in plecate:
            P.uita_umbra(self.umbre.pop(nume))
            self.start.pop(nume, None)
            self.intregi.discard(nume)
        for nume in noi:
            f, b = nume.split(":", 1)
            x, m = din_nume(f), P.marime_umbra
            if x is not None:
                m1 = marimea(P.marimi_plasa[3], x)
                m = {**m, "q_usd": m1["usd_pe_ordin"], "plafon_piata": m1["usd_pe_piata"]}
            u = self.umbre[nume] = Umbra(nume, f"{self.felul(f)}, peste {self.nume(b)}", P.fixe, P.lat, P.cota, la_umplere=P._la_umplere_umbra, **m)
            if x is not None:
                u.motor.supra, u.poarta, u.poarta_imediat = x["k"], Poarta(UNITATI_ASTEPTARE, LIBER_SUPRA), Poarta(UNITATI_IMEDIAT)
                u.garantie_usd = self._garantie_umbra()
            if f == "r" or "d" in f:
                u.motor.reteta = Iesirea((lambda pf: self.parerea.acum.get(pf)) if f == "r" else (lambda pf: 0.0), lambda pf, t, b=b: (b, True))
            if t is not None:
                P.reia_umbra(u)
                P.arata_umbrei(u, t)
                self.start.setdefault(nume, [u.net_acum(), self._umbra(self.martorul(nume)).net_acum()])
        if t is not None and (plecate or noi):
            P.leaga_umbrele()

    @staticmethod
    def felul(f) -> str:
        """Numele pentru om al unui fel de cont pe hârtie."""
        return FELURI[f] if f in FELURI else f"Suprascriere {spusa(din_nume(f))}{', cu ieșirea mai departe' if f.startswith('sd') else ''}"

    def _garantie_umbra(self) -> float:
        """Câtă garanție poate cere un cont pe hârtie cu suprascriere: partea plasei din limita contului adevărat, după ce și-au luat-o pe a lor ceilalți jucători, cu ordinele lor cu tot."""
        return GARANTIE_MAX * self.P.casa.cont.valoare - self.P.casa.garantia("plasa", pozitii=False).tot

    def hartie(self, t):
        """La fiecare minut, după ce creierele au hotărât: conturile pe hârtie primesc aceleași hotărâri ca martorul lor; la „rețeta straturilor” peste un creier, și partea."""
        self.potriveste_umbrele(t)
        self.minute = [self.minute[0] + 1, self.minute[1] + bool(self.parerea.acum)]
        inv, garantie = self.P.inv, self._garantie_umbra()
        for nume, u in self.umbre.items():
            f, b = nume.split(":", 1)
            x = din_nume(f)
            if x is not None:
                u.garantie_usd = garantie
            if b == BATRANUL:
                u.condu(*self.P.alegere)
                continue
            c = inv.creiere[b]
            if c.k is not None:
                d = cu_parte(inv.R, c, inv.X, inv.bune, inv.simboluri, self.parerea.acum) if f == "r" else c
                u.condu(*d.alegere(inv.R, inv.simboluri, u.motor, marimea(self.P.marimi_plasa[3], x or AZI), u.plafon_parte))

    # ---------- banii, pe etichete ----------
    def _aduna(self, pf, et):
        """Cât s-a schimbat netul plasei pe o piață de la ultima socoteală merge la eticheta poziției ținute."""
        c, e, p = self.P.casa.cont, (et[0], bool(et[1])), self.preluat
        n = c.net(("plasa", pf)) if ("plasa", pf) in c.poz else 0.0
        d, self.net[pf] = n - self.net.get(pf, 0.0), n
        if d:
            self.azi[e] = self.azi.get(e, 0.0) + d
            self.utc.setdefault((pf, *e), [0.0, 0])[0] += d
        if d and p is not None:
            if e[0] == p["creier"]:
                p["net"] += d
                p["azi"] += d
            else:
                p["batran"] += d

    def _aduna_tot(self):
        if self.net is None:
            return
        for pf, x in self.iesirea.P.items():
            self._aduna(pf, x[0])
        p = self.preluat
        if p is not None:                                    # umbra stă mereu la treapta 3; la o treaptă mai mică a contului se socotește pe măsura ei
            n, m = self.P.batran.net_acum(), self.P.casa.jucatori["plasa"].marime
            p["umbra"] += (n - p["umbra_ult"]) * min(m["usd_pe_parte"] / self.P.marime_umbra["plafon_parte"], 1.0)
            p["umbra_ult"] = n

    def la_umplere(self, d):
        """O umplere a plasei în contul adevărat, înainte să afle motorul. O greșeală de aici se notează și nu o oprește."""
        try:
            self._umplere(d)
        except Exception as e:  # noqa: BLE001
            self.P.eroare("rețeta, la o umplere", e)

    def _umplere(self, d):
        if self.net is None:
            return
        pf, t, dupa = d["piata"], d["t"], d["poz_dupa"]
        inainte, p, x = dupa - d["sens"] * d["cant"], self.iesirea.P.get(pf), self.P.casa.jucatori["plasa"].motor.P.get(pf)
        incepe = p is None or abs(inainte) * d["pret"] < 1e-6 or inainte * dupa < 0
        et = self.eticheta(pf, t) if incepe else p[0]
        self._aduna(pf, et if p is None else p[0])           # la o trecere peste zero, banii sunt ai poziției care se încheie
        self.utc.setdefault((pf, et[0], bool(et[1])), [0.0, 0])[1] += 1
        if self.hot["mod"] == "oprit" and self.hot["conducator"] is None:
            return
        r, mu = None, self.parerea.acum.get(pf)
        if self.hot["mod"] != "oprit" and x is not None and x.S:      # ce ar face rețeta cu poziția aceasta acum, chiar dacă nu e pusă la treabă
            r = self.iesirea.regula(pf, 1 if (dupa or inainte) > 0 else -1, x.S, 0.0 if incepe else (t - x.t_poz) / 60000)
        self.P.reg.adauga("reteta_umpleri", "curajos", d["nr"], t, pf, d["sens"], et[0], int(et[1]), mu, None if mu is None else round(self.parerea.varsta_s(t), 1), None if r is None else int(r[0]),
                          None if r is None or r[1] is None else round(r[1], 2))

    # ---------- zilele ----------
    def viata_noua(self):
        """Pozițiile vieții dinainte s-au închis și s-au socotit; netul pe piețe o ia de la zero."""
        self.net = {}

    def zi_cont_noua(self):
        """Miezul nopții, ora României: „azi” de pe ecran o ia de la zero."""
        self._aduna_tot()
        self.azi = {}
        self.start = {n: [u.net_acum(), self._umbra(self.martorul(n)).net_acum()] for n, u in self.umbre.items()}
        if self.preluat is not None:
            self.preluat["azi"] = 0.0

    def zi_noua(self, ieri, umbre: dict, acoperire: float):
        """00:00 UTC. umbre: numele -> (câștigul, umplerile) zilei încheiate; acoperire: cât din ea a avut date bune. O zi în care straturile au tăcut mult nu spune nimic despre rețetă."""
        self._aduna_tot()
        A, S = self.P.reg.adauga, {}
        au_spus = self.minute[1] >= ACOPERIRE * self.minute[0] > 0
        cu_straturi = lambda p: p.startswith("r:") or p == "jumatati" and self.hot["reteta"] == "intreaga"
        for (pf, cine, cu), (net, n) in self.utc.items():
            A("reteta_zile", ieri, "curajos", pf, cine, int(cu), net, n)
            for k in (("jumatati", cu), ("conducator", cine != BATRANUL)):
                a = S.get(k, ZERO)
                S[k] = (a[0] + net, a[1] + n)
        L = {n: (umbre.get(n), umbre.get(self.martorul(n))) for n in self.umbre}
        L.update({c: (umbre.get(c), umbre.get(BATRANUL)) for c in map(self.martorul, self.umbre) if c.startswith("c:")})      # creierul însuși față de Bătrânul, tot pe hârtie
        L.update({p: (S.get((p, True), ZERO), S.get((p, False), ZERO)) for p, merge in (("jumatati", self.hot["mod"] == "jumatati"), ("conducator", self.pe_jumatate)) if merge})
        for p, (a, b) in L.items():
            intreaga = acoperire >= ACOPERIRE and p in self.intregi and (au_spus or not cu_straturi(p))
            if a is not None and b is not None:
                A("reteta_perechi", ieri, p, a[0], b[0], a[1], b[1], int(intreaga))
                if intreaga:
                    self.zile.setdefault(p, []).append((ieri, a[0], b[0]))
        self.utc, self.intregi, self.minute = {}, set(L), [0, 0]
        self._zi_scrisa = True

    # ---------- ecran ----------
    def azi_pereche(self, p) -> tuple:
        """(cu, fără) azi, în ziua României."""
        if p in ("jumatati", "conducator"):
            cu = {True: 0.0, False: 0.0}
            for (cine, r), v in self.azi.items():
                cu[r if p == "jumatati" else cine != BATRANUL] += v
            return cu[True], cu[False]
        s, m = self.start.get(p) or [0.0, 0.0], self._umbra(self.martorul(p))
        return self.umbre[p].net_acum() - s[0], m.net_acum() - s[1] if m is not None else 0.0

    def _in_zile(self, p) -> str:
        L = self.zile.get(p) or ()
        if not L:
            return "O singură zi nu arată nimic."
        cand = "Într-o zi întreagă" if len(L) == 1 else f"În {cate(len(L), '', 'zile întregi')}"
        return f"{cand}: {bani(sum(x[1] for x in L))} față de {bani(sum(x[2] for x in L))}{', dar e încă prea puțin ca să arate ceva' if len(L) < ZILE_PUTINE else ''}."

    def _despre_conducator(self) -> str:
        h, p = self.hot, self.preluat
        if not self.din_fisier:
            return ""
        motiv, nume = f": {h['motiv'].rstrip('.')}" if h["motiv"] else "", self.nume(h["conducator"])
        if h["conducator"] == NIMENI:
            o = f"Nu mai deschide nimic{motiv}. Ce ține se închide după regulile lui, iar creierele ei se antrenează mai departe pe hârtie."
            if n := (h["intoarce"] or {}).get("zile"):
                L = {p[2:]: v for p, v in self.zile.items() if p.startswith("d:") and p[2:] != BATRANUL}
                o += f" Pornește din nou singură când unul din ele, cu ieșirea mai departe, are {n} zile întregi pe plus la un loc, cel puțin {math.ceil(0.7 * n)} din ele pe plus"
                o += f"; {self.nume(c)} are {cate(len(L[c]), 'o zi', 'zile')}, {bani(sum(x[1] for x in L[c][-n:]))}." if (c := max(L, key=lambda q: len(L[q]), default=None)) else "."
            return o
        inlocuitor = "nu mai deschide nimeni nimic" if h["altfel"] == NIMENI else "conduce Bătrânul"
        if self.hotarat_de == "paza":
            return f"{'Plasa stă din nou' if h['altfel'] == NIMENI else 'Conduce din nou Bătrânul'}: {self.intors['text']}."
        if p is None and h["conducator"] != BATRANUL:
            return f"Hotărârea coordonatorului e să o conducă {nume}{motiv}. Deocamdată {inlocuitor}: {nume} {self.asteapta}."
        if p is None:
            return f"O conduce Bătrânul, din hotărârea coordonatorului{motiv}."
        jumatate = p["pe"] == "jumatate"
        return (f"O conduce {nume}{', pe jumătate din piețe, trase la sorți în fiecare zi' if jumatate else ''}, din hotărârea coordonatorului{motiv}. De la preluare: {bani(p['net'])}, față de {bani(self._martor())} la "
                f"{'jumătatea Bătrânului' if jumatate else 'umbra Bătrânului'}.{f' {nume} {self.asteapta}: ' + ('nu mai deschide nimeni nimic.' if h['altfel'] == NIMENI else 'ține locul Bătrânul.') if self.asteapta else ''}")

    def _despre_reteta(self, t) -> str:
        """„Jumătate din piețe ascultă straturile: azi +X față de +Y. O singură zi nu arată nimic.”"""
        mod, b = self.hot["mod"], self.cine if f"r:{self.cine}" in self.umbre else BATRANUL
        departe = mod != "umbra" and self.hot["reteta"] == "iesirea"      # în cont merge numai ieșirea mai departe, fără straturi
        if mod == "oprit":
            return ""
        p, face = "jumatati" if mod == "jumatati" else f"{'d' if departe else 'r'}:{b}", "stau mai departe la ieșire" if departe else "ascultă straturile"
        cu, fara = self.azi_pereche(p) if p == "jumatati" or p in self.umbre else ZERO
        o = f"Jumătate din piețe {face}: azi {bani(cu)} față de {bani(fara)}." if mod == "jumatati" else \
            f"{f'Toate piețele {face}. Pe' if mod == 'tot' else 'Straturile se ascultă deocamdată numai pe'} hârtie, peste {self.nume(b)}: azi {bani(cu)}, față de {bani(fara)} fără asta."
        o += " " + self._in_zile(p)
        if not self.parerea.acum and not departe:
            v = self.parerea.varsta_s(t)
            de_cand = "nu au scris încă nimic" if v is None else f"tac de {cate(max(round(v / 60), 1), 'un minut', 'minute')}"
            o += f" Straturile {de_cand}, deci ieșirea e cea obișnuită."
        if a := self.hot["apoi"]:
            n = min(len(self.zile.get(f"d:{c}") or ()) for c in {BATRANUL, self.hot["conducator"] or BATRANUL})
            o += f" Numai ieșirea mai departe intră singură în cont după {cate(a['zile'], '', 'zile întregi')} pe plus; are {n}."
        return o

    def propozitii(self, t) -> str:
        """Ce se adaugă la textul plasei mari, pentru om: rețeta, iar despre conducător numai de ce nu conduce cel hotărât."""
        return " ".join(x for x in (self._despre_conducator() if self.preluat is None and self.hot["conducator"] != BATRANUL else "", self._despre_reteta(t)) if x)

    def ecran(self, t) -> dict:
        self._aduna_tot()
        v, p, r2, L = self.parerea.varsta_s(t), self.preluat, lambda x: None if x is None else round(x, 2), []
        for q in [*self.umbre, *(["jumatati"] if self.hot["mod"] == "jumatati" else []), *(["conducator"] if self.pe_jumatate else [])]:
            z, (cu, fara) = self.zile.get(q) or [], self.azi_pereche(q)
            L.append({"id": q, "nume": self.umbre[q].titlu if q in self.umbre else "Jumătatea cu straturile, în cont" if q == "jumatati" else f"Jumătatea condusă de {self.nume(self.cine)}, în cont", "azi_cu": r2(cu), "azi_fara": r2(fara),
                      "zile": len(z), "zile_mai_bune": sum(x[1] > x[2] for x in z), "cu_usd": r2(sum(x[1] for x in z)), "fara_usd": r2(sum(x[2] for x in z)), "t": r2(t_perechi(z))})
        return {**self.hot, "hotarat_de": self.hotarat_de, "text": " ".join(x for x in (self._despre_conducator(), self._despre_reteta(t)) if x), "perechi": L,
                "parerea": {"varsta_s": None if v is None else round(v), "piete": len(self.parerea.acum), "model": self.parerea.model}, "asteapta": self.asteapta or None,
                "preluat": None if p is None else {"creier": p["creier"], "de_la": p["de_la"] // 1000, "net_usd": r2(p["net"]), "azi_usd": r2(p["azi"]), "batranul_usd": r2(self._martor())},
                "intors": None if self.intors is None else {"la": self.intors["t"] // 1000, "text": self.intors["text"]}}

    # ---------- repornire ----------
    def stare(self) -> dict:
        return {"hot": self.hot, "preluat": self.preluat, "intors": self.intors, "pozitii": self.iesirea.P, "net": self.net or {}, "azi": [[*e, v] for e, v in self.azi.items()], "utc": [[*e, *v] for e, v in self.utc.items()],
                "start": self.start, "intregi": sorted(self.intregi), "minute": self.minute}

    def reia(self, d):
        """Înaintea conturilor: închiderea unui contract scos de bursă cât am fost opriți se socotește deja la eticheta lui."""
        if d:
            self.hot, self.preluat, self.intors = hotararea(d["hot"]), d["preluat"], d["intors"]
            self.azi, self.utc = {(c, bool(k)): v for c, k, v in d["azi"]}, {(pf, c, bool(k)): [v, n] for pf, c, k, v, n in d["utc"]}
            self.start, self.intregi, self.minute, self.net = d["start"], set(d["intregi"]), d["minute"], d["net"]
            self.iesirea.P = {pf: [tuple(e), t0, atinsa] for pf, (e, t0, atinsa) in d["pozitii"].items()}
            self.iesirea.pornita = self.hot["mod"] in ("jumatati", "tot")

    def dupa_reluare(self, conduce):
        """După conturi: o poziție deschisă înainte să existe etichete e a celui care conducea atunci, iar ce a câștigat până acum nu e de azi."""
        c = self.P.casa.cont
        self.iesirea.reia(self.iesirea.P, {pf: x.t0 or x.t for (j, pf), x in c.poz.items() if j == "plasa" and x.cant}, (conduce or BATRANUL, False))
        if self.net is None:
            self.net = {pf: c.net((j, pf)) for j, pf in c.poz if j == "plasa"}
