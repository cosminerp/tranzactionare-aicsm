"""Jucătorul „plasa mare”: regula R5 a plasei adânci, cu ordine de până la 1.000 USD în loc de 100. Motorul e formatorul din studiu (`plasa/formator.py`, neschimbat), extins aici numai cu
lățime și mărime separate pe parte și cu un loc dat fiecărui ordin din suma permisă pe o parte. Cu lățimi egale, fără locuri, dă exact ce dă formatorul (vezi testul).

Cine conduce (ce lățime, pe ce piață și parte) hotărăște gazda: Bătrânul (alegerea zilnică) sau creierul campion, la fiecare minut."""
from __future__ import annotations

import json
import math
from itertools import zip_longest
from pathlib import Path

from ..plasa.bursa import ATINS, cotatie_ev
from ..plasa.conturi import RAR
from ..plasa.formator import JOS, SUS, Formator
from .jucator import Jucator

LIPSA = object()
FISA = Path(__file__).with_name("marimi.json")
PARTI_CERUTE = 1                                             # 2 = plasa își rezervă loc pe amândouă părțile: taie 5–17% din câștigul calculat al unei zile obișnuite și nu schimbă plafonul ținut
ORIZONT_S, O_ZI_S = 4 * 3600, 24 * 3600                      # patru ore așteaptă ieșirea la prețul bun; apoi iese la prețul corect, iar după 24 h imediat; o poziție care ascultă straturile poate aștepta până la 24 h


class FormatorMare(Formator):
    """k_parte[parte][piata]: lățimea pe partea aceea (None = nu deschide); lipsă = k_piata, ca la formator. q_parte: USD pe ordin; plafon_pe: USD pe piață.
    alocat[parte][piata]: câți USD de ordin de intrare încap acum pe partea aceea (vezi `aloca`); None = plafoanele formatorului.
    supra: suprascrierea, ca la avioane. Ordinele de intrare ale unei părți însumează supra × (plafonul − stocul), fiindcă rareori se umplu multe deodată; stocul se oprește tot la plafon. 1 = numai cât încape."""

    def __init__(s, pasi, param=None, cota_usd_zi=None):
        super().__init__(pasi, param, cota_usd_zi)
        s.k_parte = {JOS: {}, SUS: {}}
        s.q_parte = {JOS: {}, SUS: {}}
        s.plafon_pe: dict = {}
        s.alocat = None
        s.supra = 1.0
        s.inchise: set = set()                               # piețele pe care acum numai se închide (spread obișnuit sub 5 pb, ieșite din comun, oprite din comenzi)
        s.fara_long = frozenset()                            # piețele pe care acum nu se pun ordine LONG (`paza.FaraLong`); ieșirile și ordinele SHORT rămân
        s.reteta = None                                      # `reteta.Iesirea`: cum ies pozițiile care ascultă straturile; None = toate după regula din studiu
        s.ocupate: dict = {}                                 # piețele cu poziție sau cu ordine: numai ele contează la plafoane

    def k_de(s, nume, parte):
        if nume in s.inchise or parte == JOS and nume in s.fara_long:
            return None
        k = s.k_parte[parte].get(nume, LIPSA)
        return s.k_piata.get(nume, s.p['k']) if k is LIPSA else k

    def _plin(s, x, parte, q_usd):
        """Ca la formator, dar adună numai piețele ocupate (sunt sute de piețe și zeci de conturi)."""
        c = s.p
        if not c['plafon_net_usd'] and not c['plafon_parte_usd']:
            return False
        toate, s.P = s.P, s.ocupate
        try:
            return super()._plin(x, parte, q_usd)
        finally:
            s.P = toate

    def tinta(s, x, parte, t):
        c, sg = s.p, 1 if parte == JOS else -1
        if x.poz * sg < 0:                                   # partea care închide: exact regula din studiu, iar la pozițiile care ascultă straturile, a rețetei
            T = super().tinta(x, parte, t)
            return T if T is None or s.reteta is None else s.reteta.tinta(x, parte, t, T, s.F(x))
        F = s.F(x)
        if not F or not x.bid or not x.ask or x.ask <= x.bid or not x.S or not x.sigma:
            return None
        pas = x.pas
        b, a, pu, k = round(x.bid / pas), round(x.ask / pas), abs(x.poz) * F, s.k_de(x.nume, parte)
        plafon = s.plafon_pe.get(x.nume, c['plafon'])
        w = max(c['w_min_pb'], c['a'] * x.S / 2 + (k or 0) * x.sigma)
        w *= 1 + c['inclinare'] * min(pu / plafon, 1)
        q = min(s.q_parte[parte].get(x.nume, c['Q']), plafon - pu)
        if s.alocat is not None:
            q = min(q, s.alocat[parte].get(x.nume, 0.0))
        if q < c['minim_usd'] or k is None or not s.deschide or t < x.oprit[parte] or x.rulat >= x.cota or s._plin(x, parte, q):
            return None
        if c['gol'] and x.ad_med[parte] and x.ad[parte] < c['gol'] * x.ad_med[parte]:
            return None
        v1, v2 = (b if parte == JOS else a) * pas * (1 - sg * c['sub_cel_mai_bun_pb'] * 1e-4), F * (1 - sg * w * 1e-4)
        return (math.floor(min(v1, v2) / pas + 1e-6) if parte == JOS else math.ceil(max(v1, v2) / pas - 1e-6)), q / F, False

    def iese_imediat(s, nume, t):
        return super().iese_imediat(nume, t) or (s.reteta.de_inchis(s.P[nume], t) if s.reteta is not None else 0.0)

    def la_eveniment(s, ev):
        x = s.P[ev['piata']]
        if s.reteta is not None and ev['fel'] == 'umplere':
            s.reteta.inainte(x, 1 if ev['parte'] == JOS else -1, ev['cant'], ev['pret'], ev['t'])
        A = super().la_eveniment(ev)
        if x.poz or x.cred[JOS] or x.cred[SUS]:
            s.ocupate[x.nume] = x
        else:
            s.ocupate.pop(x.nume, None)
        return A

    def _decide(s, nume, x, k, t):
        """Ca la formator; în plus, când locul s-a micșorat, ordinul prea mare se micșorează și el."""
        o = x.cred[k]
        if s.alocat is not None and o is not None and not o[2] and x.poz * (1 if k == JOS else -1) >= 0:
            T = s.tinta(x, k, t)
            if T is not None and o[1] > 1.1 * T[1]:
                P, q, inch = T
                x.cred[k] = (P, q, inch)
                x.zbor[k].append('muta')
                x.ult[k] = t
                return [dict(piata=nume, parte=k, fel='muta', pret=P * x.pas, cant=q, inchide=inch)]
        return super()._decide(nume, x, k, t)

    def stoc_parte(s) -> dict:
        """Câți USD ținem pe fiecare parte (LONG la cumpărare, SHORT la vânzare)."""
        o = {JOS: 0.0, SUS: 0.0}
        for x in s.ocupate.values():
            if x.poz:
                o[JOS if x.poz > 0 else SUS] += abs(x.poz) * (s.F(x) or 0.0)
        return o

    def stoc_celule(s, celula: dict) -> dict:
        """La fel, pe celule: {celula: {parte: USD}}. celula: {piața: celula ei}."""
        o = {z: {JOS: 0.0, SUS: 0.0} for z in celula.values()}
        for pf, x in s.ocupate.items():
            if x.poz and pf in celula:
                o[celula[pf]][JOS if x.poz > 0 else SUS] += abs(x.poz) * (s.F(x) or 0.0)
        return o

    def poate(s, x, parte) -> bool:
        """Acum poate sta un ordin de intrare pe partea asta? Altfel piața nu ocupă un loc: fără date bune, închisă, ținând poziția opusă sau cu limita de volum a zilei atinsă."""
        return (bool(x.bid and x.ask and x.S and x.sigma and x.bin) and x.nume not in s.inchise and not (parte == JOS and x.nume in s.fara_long)
                and x.poz * (1 if parte == JOS else -1) >= 0 and x.rulat < x.cota)

    def aloca(s, plafon_parte: float, ordinea: dict, loc_brut: float | None = None, celule: tuple | None = None, garantie=None):
        """Dă locurile: pe fiecare parte, plafonul minus stocul ținut se împarte ordinelor de intrare, în ordinea dată ({parte: [piețe]}); cel care nu încape întreg se micșorează.
        loc_brut: cât mai încape în contul întreg (plafonul pe expunere minus tot ce se ține acum, LONG și SHORT, la toți jucătorii); ordinele unei părți nu trec nici de el.
        celule: ({piața: celula ei}, câte sunt, {celula: κ ei}, …), când piețele sunt împărțite pentru o probă: fiecare celulă are partea ei din plafon și din loc, iar toate la un loc nu trec de ele.
        garantie: ce ține deja contul (`cont.Garantia`); ordinele de intrare iau din ce rămâne, pe rând de pe amândouă părțile, cele mai bune întâi."""
        stoc, al = s.stoc_parte(), {JOS: {}, SUS: {}}
        brut = math.inf if loc_brut is None else loc_brut
        celula, n, ks = (*(celule or ({}, 1)), {})[:3]
        pe = s.stoc_celule(celula)
        for parte, L in ordinea.items():
            tot = min(plafon_parte - stoc[parte], brut)
            liber = {z: ks.get(z, s.supra) * min(plafon_parte / n - x[parte], tot, brut / n) for z, x in pe.items()} or {None: s.supra * tot}
            for pf in L:
                z = celula.get(pf)
                if liber.get(z, 0.0) < s.p['minim_usd']:
                    if celule is None:
                        break
                    continue
                x = s.P[pf]
                if s.k_de(pf, parte) is None or not s.poate(x, parte):
                    continue
                q = min(s.q_parte[parte].get(pf, s.p['Q']), s.plafon_pe.get(pf, s.p['plafon']) - abs(x.poz) * s.F(x), liber[z])
                if q >= s.p['minim_usd']:
                    al[parte][pf] = q
                    liber[z] -= q
        if garantie is not None:
            L = [[(parte, pf) for pf in ordinea[parte] if pf in al[parte]] for parte in ordinea]
            for parte, pf in (x for r in zip_longest(*L) for x in r if x is not None):
                al[parte][pf] = garantie.ia(pf, parte, al[parte][pf], s.p['minim_usd'])
        s.alocat = al

    def strange(s, t) -> list:
        """La suprascriere, după ce locurile s-au împărțit din nou: ordinele de intrare care nu mai au loc (sau au prea puțin) nu așteaptă următoarea mișcare a pieței lor. Întoarce [(piața, acțiunea)]."""
        prea_mari = [(pf, x, k) for pf, x in s.ocupate.items() for k in (JOS, SUS) if x.cred[k] and not x.cred[k][2] and x.cred[k][1] * (s.F(x) or 0.0) > 1.1 * s.alocat[k].get(pf, 0.0)]
        return [(pf, a) for pf, x, k in prea_mari for a in s._decide(pf, x, k, t)]


def marimi(cale=None) -> dict:
    """Treptele de îndrăzneală, din studiul de mărime al agentului FORMATOR. Treptele 4 și 5 nu măresc plasa peste treapta 3: acolo nu câștigă mai mult, iar o zi ca 10.10.2025 ar goli contul.
    Ce costă căderile stă într-un singur loc, blocul „caderi” al fișei; fiecare treaptă ia de acolo partea ei, după cât ține pe o parte: pierderile, costul pe zi și creșterea."""
    d = json.loads(Path(cale or FISA).read_text(encoding="utf-8"))
    T = {int(k): v for k, v in d["trepte"].items()}
    c, V = d["caderi"], d["capital_usd"]

    def cu_caderi(m, treapta):
        k = m["usd_pe_parte"] / c["la_usd_pe_parte"]
        jos = c["zi_ca_10_10_la_inchidere_usd"] * k
        creste = lambda prins: 100 * (prins * m["usd_zi_istoric"] / V - (m["abatere_zi"] / V) ** 2 / 2 + math.log(max(1 - jos / V, 0.01)) / c["zi_ca_10_10_la_cate_zile"])
        return {**m, "treapta": treapta, "pierdere_zi_10_10": -jos, "la_minimul_zilei": -c["zi_ca_10_10_la_minim_usd"] * k, "caderi_zi_usd": c["usd_pe_zi"] * k, "caderi_masurate": bool(c["masurat"]),
                "crestere_pct_zi": creste(1.0), "crestere_pct_zi_daca_viul_prinde_jumatate": creste(0.5)}
    o = {k: cu_caderi(T[min(k, 3)], k) for k in range(1, 6)}
    o["prudent"] = cu_caderi(d["varianta_prudenta_cu_dovada_de_azi"], "prudent")
    return o


def cererea(m: dict) -> dict:
    """Cererea plasei la mărimea m, pentru împărțirea contului: tot plafonul pe o parte (o zi ca 10.10.2025 umple numai una; când se umplu amândouă, plafonul contului îl ține `Casa.brut_liber`); câștigul din
    studiu pe jumătate (atât s-a prins pe registrul adevărat); pierderea de la minimul unei zile ca 10.10.2025. Abaterea și costul căderilor pe zi le citește numai casierul."""
    return {"jucator": "plasa", "brut_usd": PARTI_CERUTE * m["usd_pe_parte"], "castig_zi_usd": 0.5 * (m.get("usd_zi_istoric") or 13.0), "pierdere_soc_usd": abs(m.get("la_minimul_zilei") or 0.49 * m["usd_pe_parte"]),
            "abatere_zi_usd": m.get("abatere_zi"), "caderi_zi_usd": m.get("caderi_zi_usd"), "caderi_masurate": m.get("caderi_masurate", False)}


def mii(x) -> str:
    """1234567 -> „1.234.567”."""
    return f"{abs(x):,.0f}".replace(",", ".")


def cate(n: int, una: str, multe: str) -> str:
    """„o poziție”, „2 poziții”, „23 de poziții”, „105 poziții”, „120 de poziții”."""
    n = int(n)
    return una if n == 1 else f"{mii(n)} {'de ' if n % 100 >= 20 or n and n % 100 == 0 else ''}{multe}"


class PlasaMare(Jucator):
    id, nume = "plasa", "Plasa mare"

    def __init__(self, piete, dosar, config):
        super().__init__(piete, dosar, config)
        self.motor = FormatorMare({pf: p.pas for pf, p in piete.items()}, {**RAR, "plafon_net_usd": None, "plafon_parte_usd": None}, config.get("cota") or {})
        self.motor.k_piata = {pf: None for pf in piete}
        self.marime = None
        self.ordinea = {JOS: [], SUS: []}                    # cine primește loc întâi
        self.celule = None                                   # jumătățile unei probe, fiecare cu partea ei din plafon (`conducere.py`)
        self.pornit = True
        self.fara_sef = False                                # nu conduce nimeni (`conducere.py`): nu deschide și nu cere loc în cont
        self.k_ordin: dict = {}                              # (piața, partea) -> lățimea cu care a fost pus ordinul de intrare
        self.sansa, self.rau_pb = config.get("sansa") or (lambda pf, k: None), config.get("rau_pb") or {}
        self.pune_marimea(config["marime"])

    # ---------- cine conduce și cât de mare ----------
    def pune_marimea(self, m: dict):
        self.marime = m
        self.motor.p.update(Q=float(m["usd_pe_ordin"]), plafon=float(m["usd_pe_piata"]))

    def condu(self, k_jos: dict, k_sus: dict, ordinea: dict, q_jos: dict | None = None, q_sus: dict | None = None, celule: tuple | None = None):
        """Lățimile pe parte ({piață: k | None}), ordinea la locuri și, dacă un creier vrea, mărimile (USD pe ordin); celule: vezi `FormatorMare.aloca`."""
        self.motor.k_parte = {JOS: k_jos, SUS: k_sus}
        self.motor.q_parte = {JOS: q_jos or {}, SUS: q_sus or {}}
        self.motor.plafon_pe = (*(celule or ()), {}, {}, {}, {})[3]
        self.ordinea, self.celule = ordinea, celule

    def cerere(self):
        """La treapta de acum (vezi `cererea`). None = nu cere nimic."""
        return None if self.fara_sef else {**cererea(self.marime), "jucator": self.id}

    @property
    def plafon_parte(self) -> float:
        """Plafonul treptei, micșorat cât cer împărțirea contului și, după pierderi, valoarea lui."""
        loc = (self.gazda.loc if self.gazda else {}).get(self.id)
        return self.marime["usd_pe_parte"] if loc is None else min(self.marime["usd_pe_parte"], loc / PARTI_CERUTE)

    def aloca(self):
        k = self.gazda
        self.motor.aloca(self.plafon_parte if self.pornit and (k is None or k.joaca) else 0.0, self.ordinea, k.brut_liber() if k else None, self.celule, k.garantia(self.id) if k and self.motor.supra > 1 else None)

    def strange(self, t):
        """La suprascriere, fiecare USD intrat în stoc scoate pe loc `supra` USD din ordine, de la coada listei; când stocul a ajuns la plafon, pleacă toate ordinele de intrare ale părții. La fiecare secundă, tot
        așa se face loc și pentru ce au deschis ceilalți jucători."""
        self.aloca()
        plecate, plin = [], not all(self.motor.alocat.values())
        for pf, a in self.motor.strange(t):
            if a["fel"] == "anuleaza":
                plecate.append((pf, a["parte"]))
            else:
                self._trimite(t, pf, [a])
        if plecate or plin:
            self.gazda.bursa.retrage(t, self.id, plecate, plin)

    # ---------- ce se scrie la o umplere ----------
    def motiv(self, t, pf, parte, pret, cum) -> dict:
        """Siguranța = câte umpleri de felul ăsta (aceeași piață, aceeași lățime) au ieșit pe plus până acum; riscul = cât pierd cele mai rele 5% din ele; levierul = cât poate ține plasa pe o parte
        față de cont."""
        k, F = self.k_ordin.get((pf, parte)), self.motor.F(self.motor.P[pf]) or pret
        d = 100 * abs(pret / F - 1)
        jos, r = parte == JOS, self.motor.reteta
        asteapta = r is not None and r.pornita and (r.P[pf][0] if pf in r.P else r.eticheta(pf, t))[1] and (r.parere(pf) or 0.0) * (1 if jos else -1) > 0      # straturile sunt de partea ei: ordinul de ieșire se retrage
        cine = "Prețul a trecut peste ordinul nostru, care aștepta" if cum == ATINS else f"Cineva a {'vândut' if jos else 'cumpărat'} în grabă; ordinul nostru aștepta"
        v = self.gazda.cont.valoare
        return {"siguranta_pct": self.sansa(pf, k) if k else None, "risc_pb": self.rau_pb.get(f"{k:g}") if k else None, "levier": round(self.plafon_parte / v, 1) if v > 0 else None, "orizont_s": O_ZI_S if asteapta else ORIZONT_S,
                "de_ce": f"{cine} cu {f'{d:.{1 if d >= 1 else 2}f}'.replace('.', ',')}% mai {'jos' if jos else 'sus'}"}

    # ---------- piața ----------
    def _hraneste(self, t, pf, ev):
        A = self.motor.la_eveniment(ev)
        if A:
            self._trimite(t, pf, A)

    def _trimite(self, t, pf, A):
        b, p = self.gazda.bursa, self.piete[pf]
        for a in A:
            k = a["parte"]
            loc = (self.id, pf, k)
            if a["fel"] == "anuleaza":
                b.anuleaza(t, loc, self.id, pf, k)
                continue
            x = self.motor.P[pf]
            if not a["inchide"]:
                self.k_ordin[(pf, k)] = self.motor.k_de(pf, k)
            if b.asteapta(t, loc, self.id, pf, k, round(a["pret"] / p.pas), a["cant"], a["inchide"], self.motiv):
                P, _q, i = x.cred[k]
                x.cred[k] = (P, b.rotunjit(pf, a["cant"]), i)      # bursa primește numai multipli ai treptei de cantitate
            else:
                x.zbor[k].pop()
                x.cred[k] = None

    def la_eveniment(self, t_ms, pf, fel):
        if pf not in self.motor.P:
            return ()                                        # piață adăugată pe viu: fără istorie, plasa nu stă pe ea
        p = self.piete[pf]
        if fel == "carte":
            c = p.carte
            bune = p.date_bune and c.buna
            self._hraneste(t_ms, pf, cotatie_ev(pf, t_ms, c.bb if bune else 0, c.ba if bune else 0, p.pas))      # fără date bune motorul își retrage ordinele
        elif (fel == "marcaj" or fel == "binance" and p.cu_binance) and p.date_bune and p.reper():
            self._hraneste(t_ms, pf, dict(fel="binance", piata=pf, t=t_ms, pret=p.reper()))
        return ()

    def date_schimbate(self, t_ms, pf, bune):
        self.la_eveniment(t_ms, pf, "carte")

    def marimi_noi(self, t, pf):
        """Mărimile pieței (spread obișnuit, abatere, diferență) sau starea ei s-au schimbat."""
        p = self.piete[pf]
        self.motor.la_eveniment(dict(fel="marime", piata=pf, t=t, S=p.S, sigma=p.sigma, baza=p.baza if p.baza is not None else 0.0))

    def reper_schimbat(self, pf):
        """Reperul a trecut de pe Binance pe marcaj (sau invers): prețurile vechi se uită, ca schimbarea să nu pară o mișcare."""
        x = self.motor.P[pf]
        x.bin, x.ist = None, []

    def pas_nou(self, pf):
        """Treapta de preț s-a schimbat: ordinele au fost scoase de gazdă."""
        x = self.motor.P[pf]
        x.pas = self.piete[pf].pas
        x.cred, x.zbor = {JOS: None, SUS: None}, {JOS: [], SUS: []}

    def la_secunda(self, t_ms):
        self.strange(t_ms) if self.motor.supra > 1 else self.aloca()
        return ()

    def la_minut(self, t_ms):
        """O poziție mai veche de 24 de ore se închide imediat (regula R5): ordinul ia din registru, iar cel care aștepta la ieșire se retrage după el."""
        b = self.gazda.bursa
        for pf, x in list(self.motor.ocupate.items()):
            q, loc = self.motor.iese_imediat(pf, t_ms), (self.id, pf, "ieșire")
            if q and self.piete[pf].date_bune and loc not in b.pe_drum:
                b.imediat(t_ms, loc, self.id, pf, JOS if q > 0 else SUS, abs(q), inchide=True)
        return ()

    # ---------- bursa răspunde ----------
    def la_ordin(self, t, loc, ev):
        _j, pf, k = loc
        if k == "ieșire":
            if ev["fel"] == "umplere":
                self._hraneste(t, pf, dict(fel="umplere", piata=pf, t=t, parte=JOS if ev["sens"] > 0 else SUS, pret=ev["pret"], cant=ev["cant"]))
            elif ev["fel"] == "gata":                        # ordinul care aștepta la ieșire e mai mare decât ce a rămas de închis: se retrage, iar motorul pune altul dacă mai e nevoie
                for parte in (JOS, SUS):
                    o = self.gazda.bursa.viu.get((self.id, pf, parte))
                    if o is not None and o.inchide and self.motor.P[pf].cred[parte] is None:
                        self.motor.P[pf].zbor[parte].append("anuleaza")
                        self.gazda.bursa.anuleaza(t, o.loc, self.id, pf, parte)
            return
        if ev["fel"] == "confirmare":
            self._hraneste(t, pf, dict(fel="confirmare", piata=pf, t=t, parte=k, pret=ev["pret"], respins=bool(ev["respins"])))
        elif ev["fel"] == "umplere":
            x = self.motor.P[pf]
            sg = ev["sens"]
            intra = x.poz * sg >= 0
            if intra and self.motor.alocat is not None:      # stocul crește: locurile se împart din nou înainte ca motorul să mai ceară ceva
                a = self.motor.alocat[k]
                if pf in a:
                    a[pf] = max(a[pf] - ev["pret"] * ev["cant"], 0.0)
            self._hraneste(t, pf, dict(fel="umplere", piata=pf, t=t, parte=k, pret=ev["pret"], cant=ev["cant"]))
            if intra and self.motor.supra > 1:
                self.strange(t)

    # ---------- viața, repornirea ----------
    def piata_scoasa(self, t_ms, pf):
        x = self.motor.P.get(pf)
        if x is not None:
            x.poz, x.t_poz, x.cred, x.zbor = 0.0, 0, {JOS: None, SUS: None}, {JOS: [], SUS: []}
            self.motor.ocupate.pop(pf, None)
            if self.motor.reteta is not None:
                self.motor.reteta.P.pop(pf, None)

    def viata_noua(self, t_ms):
        for x in self.motor.P.values():
            x.poz, x.t_poz, x.rulat = 0.0, 0, 0.0
            x.cred, x.zbor = {JOS: None, SUS: None}, {JOS: [], SUS: []}
        self.motor.ocupate.clear()
        if self.motor.reteta is not None:
            self.motor.reteta.P.clear()

    def stare(self):
        return {"poz": {pf: [x.poz, x.t_poz] for pf, x in self.motor.P.items() if x.poz}, "rulat": {pf: [x.zi, x.rulat] for pf, x in self.motor.P.items() if x.rulat}}

    def reia(self, d):
        for pf, (q, t) in (d.get("poz") or {}).items():
            if pf in self.motor.P:
                x = self.motor.P[pf]
                x.poz, x.t_poz = q, t
                self.motor.ocupate[pf] = x
        for pf, (zi, r) in (d.get("rulat") or {}).items():
            if pf in self.motor.P:
                self.motor.P[pf].zi, self.motor.P[pf].rulat = zi, r

    def ecran(self):
        L = [o for o in self.gazda.bursa.stau() if o.jucator == self.id and not o.inchide] if self.gazda else []
        n, m, k, stoc = len(L), self.marime, self.motor.supra, self.motor.stoc_parte()
        usd = {p: sum(o.rest * (self.piete[o.pf].marcaj or 0.0) for o in L if o.parte == p) for p in (JOS, SUS)}
        text = f"{'Ține ' + cate(n, 'un ordin adânc', 'ordine adânci') if n else 'Nu are niciun ordin pe piață acum; ar pune ordine'}{',' if n else ''} de cel mult {mii(m['usd_pe_ordin'])} USD fiecare"
        text += f" și {mii(self.plafon_parte)} USD pe o parte." if k == 1 else \
            f". Rar se umplu multe deodată, deci pe o parte pune de {f'{k:g}'.replace('.', ',')} ori cât mai încape până la {mii(self.plafon_parte)} USD; când ține atât, le retrage pe toate."
        return {"text": text, "supra": k, "usd_pe_ordin": m["usd_pe_ordin"], "usd_pe_piata": m["usd_pe_piata"], "stoc_long_usd": round(stoc[JOS], 2), "stoc_short_usd": round(stoc[SUS], 2), "ordine_long_usd": round(usd[JOS], 2), "ordine_short_usd": round(usd[SUS], 2)}
