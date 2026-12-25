"""Bursa simulată a contului curajos: un singur loc prin care trec ordinele tuturor jucătorilor. Nu trimite nimic nicăieri.

Regulile de umplere sunt cele din `plasa/bursa.py`, cu ce schimbă mărimea și faptul că mai mulți jucători stau pe același cont:
  * un ordin are efect după 250 ms (plus cât e fluxul în urmă și cât așteaptă la limita de mesaje); un ordin imediat, și după fereastra de protecție a pieței (20 ms);
  * în așteptare: numai post-only, comision 2 pb. O tranzacție publică umple întâi ordinele noastre cu preț mai bun decât al ei, apoi, la preț egal, numai după ce s-a consumat cantitatea
    care stătea în față; TOATE ordinele noastre la un loc iau cel mult cantitatea tranzacționată;
  * dacă piața trece peste ordinul nostru fără tranzacții, ne umple cantitatea care a ajuns cu adevărat la prețul nostru sau dincolo de el (nu tot ordinul: la mii de USD ar fi o invenție);
  * imediat: ia din registru nivel cu nivel, până la prețul-limită, comision 5 pb; ce nu găsește se anulează;
  * cât legătura e ruptă, mesajele noastre nu ajung la bursă, iar ordinele rămân acolo: la întoarcere le lovesc întâi tranzacțiile din pauză și prețul de acum, abia apoi ajung anulările;
  * cât piața e suspendată (sau a tăcut de tot), registrul e înghețat: din el nu se ia nimic și niciun ordin nou nu e primit; ce stătea deja rămâne, iar anulările ajung;
  * ce am luat din registru rămâne luat: nivelul nu ni se mai oferă un minut sau până dispare din registrul adevărat."""
from __future__ import annotations

import heapq

from ..plasa.conturi import MAKER, TAKER

JOS, SUS = "B", "S"
INF = 1 << 62
TRECUT, EGAL, ATINS, LUAT = 0, 1, 2, 4                       # 0 trecut prin noi, 1 la rând, 2 piața a trecut peste noi, 4 luat imediat din registru
REFACERE_MS = 60000


class Ordin:
    """Un ordin care stă la bursă."""
    __slots__ = ("loc", "jucator", "pf", "parte", "P", "rest", "t_viu", "inchide", "fata", "info")

    def __init__(self, m, rest, t, fata):
        self.loc, self.jucator, self.pf, self.parte, self.P, self.inchide, self.info = m.loc, m.jucator, m.pf, m.parte, m.P, m.inchide, m.info
        self.rest, self.t_viu, self.fata = rest, t, fata


class Mesaj:
    """Un mesaj plecat spre bursă."""
    __slots__ = ("fel", "loc", "jucator", "pf", "parte", "P", "cant", "umplut", "inchide", "info", "pana_la")

    def __init__(self, fel, loc, jucator, pf, parte, P=None, cant=0.0, inchide=False, info=None):
        self.fel, self.loc, self.jucator, self.pf, self.parte, self.P, self.cant, self.inchide, self.info = fel, loc, jucator, pf, parte, P, cant, inchide, info
        self.umplut, self.pana_la = 0.0, None


class BursaCont:
    """`loc` = numele locului unui ordin (de exemplu ("plasa", "PF_XMRUSD", "B")): într-un loc stă cel mult un ordin, iar un mesaj nou pentru același loc îl mută pe cel vechi, care rămâne
    valabil până ajunge mesajul. Jucătorul află prin `la_ordin(t, loc, ev)`: ev = {"fel": "confirmare", "pret": …|None, "respins": …} · {"fel": "umplere", "sens", "pret", "cant", "cum", "inchide"} ·
    {"fel": "gata", "umplut", "pret", "rest"} (numai la ordinele imediate)."""

    def __init__(self, piete: dict, latenta, cont, poarta=None, poarta_imediat=None):
        self.piete, self.lat, self.cont, self.poarta, self.poarta_imediat = piete, latenta, cont, poarta, poarta_imediat
        self.jucatori: dict = {}                             # id -> cine primește `la_ordin`
        self.viu: dict = {}                                  # loc -> Ordin
        self.asezate = {pf: {JOS: [], SUS: []} for pf in piete}      # ordinele care stau, în ordinea în care le-ar lovi piața
        self.drum: list = []                                 # [(ora sosirii, nr, Mesaj)], cel mai devreme întâi
        self.pe_drum: dict = {}                              # loc -> mesajele lui în zbor
        self.urm = INF                                       # ora următoarei sosiri
        self.rupte: dict = {}                                # pf -> mesajele care așteaptă să se întoarcă legătura
        self.consum: dict = {}                               # pf -> {(parte a registrului, preț): [cantitate luată de noi, ora]}
        self._nr = 0
        self.n = dict.fromkeys(("asteapta", "muta", "anuleaza", "imediat", "respinse", "fara_marja", "nimic_de_luat"), 0)

    # ---------- plecarea ----------
    def _pleaca(self, t, m: Mesaj, imediat=False):
        p = self.poarta_imediat if imediat else self.poarta
        ora = p.pleaca(t) if p is not None else t
        ora += self.lat.ms + (self.piete[m.pf].protectie_ms if imediat else 0)
        self._nr += 1
        heapq.heappush(self.drum, (ora, self._nr, m))
        self.pe_drum.setdefault(m.loc, []).append(m)
        self.urm = self.drum[0][0]

    def rotunjit(self, pf, cant) -> float:
        lot = self.piete[pf].lot
        return int(cant / lot + 1e-6) * lot

    def asteapta(self, t, loc, jucator, pf, parte, P, cant, inchide=False, info=None) -> bool:
        """Pune (sau mută, dacă locul are deja ordin) un ordin post-only la prețul P, în pași. False dacă e sub treapta de cantitate a bursei."""
        q = self.rotunjit(pf, cant)
        if q <= 0:
            return False
        self.n["muta" if loc in self.viu or loc in self.pe_drum else "asteapta"] += 1
        self._pleaca(t, Mesaj("pune", loc, jucator, pf, parte, P, q, inchide, info))
        return True

    def anuleaza(self, t, loc, jucator, pf, parte):
        """Pleacă întotdeauna, chiar dacă între timp ordinul s-a umplut: jucătorul primește o confirmare pentru fiecare mesaj."""
        self.n["anuleaza"] += 1
        self._pleaca(t, Mesaj("anuleaza", loc, jucator, pf, parte))

    def imediat(self, t, loc, jucator, pf, parte, cant, limita=None, inchide=False, info=None, pana_la=None) -> bool:
        """Ordin care ia din registru (IoC). `limita`: cel mai prost preț acceptat, în pași; `pana_la`: dacă ajunge la bursă mai târziu, nu mai ia nimic."""
        q = self.rotunjit(pf, cant)
        if q <= 0:
            return False
        self.n["imediat"] += 1
        m = Mesaj("imediat", loc, jucator, pf, parte, limita, q, inchide, info)
        m.pana_la = pana_la
        self._pleaca(t, m, imediat=True)
        return True

    # ---------- sosirea ----------
    def pana_la(self, t):
        """Lasă mesajele plecate să ajungă la bursă până la ora t inclusiv."""
        while self.drum and self.drum[0][0] <= t:
            ta, _n, m = heapq.heappop(self.drum)
            if m.pf in self.rupte:
                self.rupte[m.pf].append(m)
            else:
                self._ajunge(ta, m)
        self.urm = self.drum[0][0] if self.drum else INF

    def _ajunge(self, t, m: Mesaj):
        L = self.pe_drum[m.loc]
        L.remove(m)
        if not L:
            del self.pe_drum[m.loc]
        self._soseste(t, m)

    # ---------- piețe adăugate și scoase pe viu ----------
    def adauga_piata(self, pf):
        self.asezate[pf] = {JOS: [], SUS: []}
        if self.rupte:
            self.rupte[pf] = []

    def scoate_piata(self, pf):
        """Numai după ce nu mai e nimic pe ea (`Casa.libera`)."""
        for d in (self.asezate, self.rupte, self.consum):
            d.pop(pf, None)

    # ---------- legătura ruptă ----------
    def rupe(self):
        """De acum nimic din ce trimitem nu mai ajunge la bursă; ordinele care stau rămân acolo."""
        self.rupte = {pf: self.rupte.get(pf, []) for pf in self.piete}

    def intoarce(self, pf, t, tranz=()):
        """Legătura pieței s-a întors. `tranz`: tranzacțiile publice din pauză, [(cumpărare, preț în pași, cantitate)]."""
        if pf not in self.rupte:
            return
        for cumparare, P, q in tranz:
            self.tranzactie(pf, t, cumparare, P, q)
        self.cotatie(pf, t)
        for m in self.rupte.pop(pf):
            self._ajunge(t, m)

    def _scoate(self, o: Ordin):
        if self.viu.get(o.loc) is o:
            del self.viu[o.loc]
        L = self.asezate[o.pf][o.parte]
        if o in L:
            L.remove(o)
        self.cont.ordin_schimbat(o.pf, o.parte, -o.rest)

    def _soseste(self, t, m: Mesaj):
        if m.fel == "imediat":
            return self._ia(t, m)
        vechi = self.viu.get(m.loc)
        if vechi is not None:
            self._scoate(vechi)
        ev = {"fel": "confirmare", "pret": None, "respins": False}
        if m.fel == "pune":
            p = self.piete[m.pf]
            c, rest = p.carte, m.cant - m.umplut
            bid, ask = c.bb, c.ba or INF
            if not c.ok or p.inghetata:                      # registrul se reface: nu se știe câți stau în față, deci ordinul nu se poate confirma; o piață suspendată nu primește ordine
                ev["respins"] = "piața e suspendată" if c.ok else "registrul nu e valid"
                self.n["respinse"] += 1
            elif (m.P >= ask if m.parte == JOS else m.P <= bid) or rest <= 1e-12:
                ev["respins"] = "ar trece peste piață" if rest > 1e-12 else "umplut între timp"
                self.n["respinse"] += rest > 1e-12
            elif not m.inchide and not self.cont.incape(m.pf, m.parte, rest, p.marcaj or m.P * p.pas):
                ev["respins"] = "marjă"
                self.n["fara_marja"] += 1
            else:
                o = Ordin(m, rest, t, (c.b if m.parte == JOS else c.a).get(m.P, 0.0))
                self.viu[m.loc] = o
                L = self.asezate[m.pf][m.parte]
                i = len(L)
                while i and (L[i - 1].P < o.P if m.parte == JOS else L[i - 1].P > o.P):
                    i -= 1
                L.insert(i, o)
                self.cont.ordin_schimbat(m.pf, m.parte, rest)
                ev["pret"] = m.P * p.pas
        self._spune(t, m.jucator, m.loc, ev)

    def _spune(self, t, jucator, loc, ev):
        j = self.jucatori.get(jucator)
        if j is not None:
            j.la_ordin(t, loc, ev)

    # ---------- registrul, minus ce am luat deja ----------
    def disponibil(self, pf, parte, P, q, t) -> float:
        """Cât mai e la un nivel pentru noi. parte = partea registrului (JOS cumpărări, SUS vânzări)."""
        C = self.consum.get(pf)
        x = C.get((parte, P)) if C else None
        if x is None:
            return q
        if t - x[1] > REFACERE_MS:
            del C[(parte, P)]
            return q
        return max(q - x[0], 0.0)

    def _consuma(self, pf, parte, P, q, t):
        C = self.consum.setdefault(pf, {})
        x = C.get((parte, P))
        C[(parte, P)] = [q + (x[0] if x else 0.0), t]

    def nivel_disparut(self, pf, parte, P):
        """Nivelul a dispărut din registrul adevărat: dacă reapare, e cantitate nouă."""
        C = self.consum.get(pf)
        if C:
            C.pop((parte, P), None)

    def _ia(self, t, m: Mesaj):
        """Un ordin imediat ajunge la bursă: ia nivel cu nivel, până la limită și cât duce marja."""
        p, parte_reg = self.piete[m.pf], SUS if m.parte == JOS else JOS
        c, vrem, luat, bani = p.carte, m.cant, 0.0, 0.0
        if m.inchide:
            vrem = min(vrem, self._de_inchis(m))
        else:
            vrem = self.rotunjit(m.pf, self.cont.cat_incape(m.pf, m.parte, m.cant, p.marcaj or p.mijloc or 0.0))
            self.n["fara_marja"] += vrem < m.cant * (1 - 1e-9)
        if c.ok and not p.inghetata and vrem > 0 and (m.pana_la is None or t <= m.pana_la):
            D = c.a if m.parte == JOS else c.b
            for P in sorted(D, reverse=m.parte == SUS):
                if vrem - luat <= 1e-12 or (m.P is not None and (P > m.P if m.parte == JOS else P < m.P)):
                    break
                q = min(self.disponibil(m.pf, parte_reg, P, D[P], t), vrem - luat)
                if q > 0:
                    self._consuma(m.pf, parte_reg, P, q, t)
                    luat += q
                    bani += q * P
        pret = bani / luat * p.pas if luat else None
        if luat:
            self._umplere(t, m.jucator, m.loc, m.pf, m.parte, pret, luat, LUAT, m.inchide, m.info, TAKER)
        else:
            self.n["nimic_de_luat"] += 1
        self._spune(t, m.jucator, m.loc, {"fel": "gata", "umplut": luat, "pret": pret, "rest": m.cant - luat})

    # ---------- piața ----------
    def _de_inchis(self, o) -> float:
        """Cât mai are de închis cel al cui e ordinul: un ordin de închidere nu deschide niciodată poziția opusă (la bursă: „reduce only”)."""
        x = self.cont.poz.get((o.info.get("jucator") or o.jucator if isinstance(o.info, dict) else o.jucator, o.pf))
        return 0.0 if x is None else max(-x.cant if o.parte == JOS else x.cant, 0.0)

    def _umple(self, o: Ordin, q, t, cum):
        q = min(o.rest, q) if not o.inchide else min(o.rest, q, self._de_inchis(o))
        if q <= 1e-12:
            return 0.0
        pret = o.P * self.piete[o.pf].pas
        o.rest -= q
        self.cont.ordin_schimbat(o.pf, o.parte, -q)
        if o.rest * pret <= 1e-6:
            self._scoate(o)
        for m in self.pe_drum.get(o.loc, ()):
            m.umplut += q
        self._umplere(t, o.jucator, o.loc, o.pf, o.parte, pret, q, cum, o.inchide, o.info, MAKER)
        return q

    def _umplere(self, t, jucator, loc, pf, parte, pret, q, cum, inchide, info, comision):
        """`jucator` primește răspunsul; banii și poziția sunt ale celui din `info` (executantul lucrează în numele altora). `info` poate fi o funcție: ce se scrie la umplere se socotește atunci."""
        sens = 1 if parte == JOS else -1
        if callable(info):
            info = info(t, pf, parte, pret, cum) if not inchide else None
        self.cont.umplere((info or {}).get("jucator") or jucator, pf, sens, pret, q, t, cum, comision, info)
        self._spune(t, jucator, loc, {"fel": "umplere", "sens": sens, "pret": pret, "cant": q, "cum": cum, "inchide": inchide})

    def tranzactie(self, pf, t, cumparare, P, cant):
        """O tranzacție publică: cine a cumpărat grăbit lovește vânzările noastre, cine a vândut, cumpărările."""
        parte = SUS if cumparare else JOS
        L = self.asezate[pf][parte]
        if not L:
            return
        luat = 0.0
        for o in list(L):
            strict = o.P > P if parte == JOS else o.P < P
            if not strict and o.P != P:
                break
            if t <= o.t_viu:
                continue
            q = cant - luat
            if not strict:
                fata, o.fata = o.fata, max(o.fata - cant, 0.0)
                q -= fata
            if q > 1e-12:
                luat += self._umple(o, q, t, TRECUT if strict else EGAL)

    def cotatie(self, pf, t):
        """S-a schimbat registrul: dacă partea opusă a ajuns la prețul nostru, ne umple cantitatea care chiar e acolo."""
        c = self.piete[pf].carte
        if not c.buna:
            return
        A = self.asezate[pf]
        for parte, cel, reg, parte_reg in ((JOS, c.ba, c.a, SUS), (SUS, c.bb, c.b, JOS)):
            L = A[parte]
            if not L or (cel > L[0].P if parte == JOS else cel < L[0].P):
                continue
            for o in list(L):
                if cel > o.P if parte == JOS else cel < o.P:
                    break
                if t <= o.t_viu:
                    continue
                rest = o.rest
                for P in sorted((x for x in reg if (x <= o.P if parte == JOS else x >= o.P)), reverse=parte == SUS):
                    q = min(self.disponibil(pf, parte_reg, P, reg[P], t), rest)
                    if q > 0:
                        self._consuma(pf, parte_reg, P, q, t)
                        rest -= q
                    if rest <= 1e-12:
                        break
                if o.rest - rest > 1e-12:
                    self._umple(o, o.rest - rest, t, ATINS)

    def traversat(self, pf) -> bool:
        """Un ordin de-al nostru stă acum la un preț la care a ajuns partea opusă (deci orice schimbare a registrului contează, nu numai a celui mai bun preț)."""
        c, A = self.piete[pf].carte, self.asezate[pf]
        return bool(c.buna and ((A[JOS] and c.ba <= A[JOS][0].P) or (A[SUS] and c.bb >= A[SUS][0].P)))

    # ---------- curățenie ----------
    def uita(self, jucator=None, pf=None):
        """Scoate fără mesaje tot ce stă și tot ce e pe drum (la renaștere, la lichidare, la repornire)."""
        bun = lambda x: (jucator is None or x.jucator == jucator) and (pf is None or x.pf == pf)
        for o in [o for o in self.viu.values() if bun(o)]:
            self._scoate(o)
        self.drum = [x for x in self.drum if not bun(x[2])]
        heapq.heapify(self.drum)
        self.pe_drum, self.rupte = {}, {q: [m for m in L if not bun(m)] for q, L in self.rupte.items()}
        for m in [m for L in self.rupte.values() for m in L] + [x[2] for x in self.drum]:
            self.pe_drum.setdefault(m.loc, []).append(m)
        self.urm = self.drum[0][0] if self.drum else INF

    def suma_ordine(self) -> dict:
        usd, n = {JOS: 0.0, SUS: 0.0}, 0
        for o in self.viu.values():
            n += 1
            if not o.inchide:
                usd[o.parte] += o.rest * (self.piete[o.pf].marcaj or o.P * self.piete[o.pf].pas)
        return {"n": n, "cumparare_usd": usd[JOS], "vanzare_usd": usd[SUS]}
