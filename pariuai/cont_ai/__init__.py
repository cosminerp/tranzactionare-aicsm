"""Contul AI: un singur cont virtual de 10.000 USD care adună mai multe surse de profit, le dă mărime după risc, le compensează pe piață și execută ieftin.
Regula: protocol.py (înghețată prin inghetat.py). Numai date publice; niciun ordin, nicio cheie; contul motorului și alegerile lui nu sunt atinse.
Firul din motor face numai lucruri ușoare (o cerere de cotații la 5 minute; la 7 secunde cât există ordine); calculul zilnic merge în proces separat (calcul.py)."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import inghetat
from .regula import DOSAR, ORA, P, ZI, e_ora_de_lucru, limite, numar

VERSIUNE, STEAG, SUBDOSAR, FISIER_DB, FISIER_JSON, FISIER_RATE = "cont-ai-3", "CONT_AI", "cont_ai", "cont_ai.db", "stare.json", "rate.json"
INGHETATE = ("protocol.py", "../minim.py", "istoric_surse.json", "instrumente.py", "evenimente.py", "alaturi.py", "burse.py", "perechi/neutru_actiuni.py", "perechi/doua_burse_modul.py", "regula.py", "ponderi.py", "plan.py", "cont.py", "registru.py", "executie.py", "cotatii.py", "date.py", "calcul.py", "m2.py", "siguranta.py",
             "surse/__init__.py", "surse/trend.py", "surse/finantare.py", "surse/finantare_f7.py", "surse/model_a.py", "surse/model2.py", "surse/model2_semnal.py", "surse/model2_date.py", "surse/model2_parametri.json")
PERIOADA_COT, PERIOADA_ORDINE, FARA_COTATIE_S = 300.0, 7.0, 1_800
FISIER_INGHETATE = "inghetate.json"                    # acțiunile al căror preț a sărit, de când și de la ce preț
SPREAD_GOL_PB = 500.0                                  # o carte de ordine cu spread peste 5% e goală: piața se socotește fără cotație (rămâne prețul de dinainte, nu se tranzacționează)
REPORNESTE = "reporneste"                              # fișierul pe care îl pune numai Cosmin, după o oprire a contului
NOTA_PORNIRE = "Contul a pornit la circa jumătate din mărimea din protocol, dintr-un defect al primului calcul: ziua dintre istoricul înghețat și pornire era o joi fără date, iar multiplicatorii au fost luați de la zero. Mărimea crește singură, numai joia, câte jumătate din drumul rămas. Defectul e reparat pentru conturile noi; mărimea acestui cont nu a fost atinsă."
NOTA_3 = "De la 27 decembrie 2026 contul nu mai deschide poziții sub 200 USD și lucrează cu mărimi de 1,7 ori mai mari: ai cerut-o tu, fiindcă o poziție de câțiva dolari nu poate aduce nimic. Pe istoria din iulie 2022 până azi, aceleași semnale ținute în poziții mai puține și mai mari au ieșit mai bine decât în o sută de poziții mici. Pozițiile mici de dinainte rămân până nu le mai vrea sursa lor. Istoricul contului merge mai departe neatins."
PROBA_FARA_S, PROBA_MAX_S = 900, 3_600                 # cât așteaptă o regulă nouă: fără starea supraveghetorului (proba lui are 10 minute) și cel mult
MESAJ_PROBA = "Versiunea nouă a aplicației e în proba de 10 minute. Contul își păstrează pozițiile și continuă îndată după ea."


def amprenta() -> str:
    """SHA-256 pe regulă, surse și contabilitate; sfârșitul de linie Windows nu contează."""
    h = hashlib.sha256()
    for f in INGHETATE:
        h.update(f.encode() + b"\0" + (DOSAR / f).read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()


def declarata(camp, sha) -> bool:
    """Amprenta e trecută în inghetat.py la AMPRENTA sau la CONTINUA? Dacă modulul încărcat spune nu, se citește și textul fișierului: un .pyc rămas de la un fișier la fel de lung, scris în aceeași secundă, ar arăta amprenta veche și ar ține contul oprit degeaba."""
    v = getattr(inghetat, camp)
    if sha in (v if isinstance(v, tuple) else (v,)):
        return True
    m = re.search(rf"(?ms)^{camp} = ([\"(].*?)(?=^\S|\Z)", (DOSAR / "inghetat.py").read_text(encoding="utf-8")); return bool(m) and f'"{sha}"' in m.group(1)


def scrie_atomic(f, o):
    """Fișier întreg sau deloc; pe Windows înlocuirea poate aștepta un cititor."""
    f = Path(f); tmp = f.with_suffix(".tmp"); tmp.write_text(json.dumps(o, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    for i in range(20):
        try:
            tmp.replace(f); return
        except PermissionError:
            if i == 19:
                raise
            time.sleep(.05)


class Copil:
    """Un proces separat: calculul zilnic sau antrenarea lunară. `stare()`: None = lucrează, altfel (cod, rezultat sau mesaj)."""

    def __init__(self, dosar, a, comanda=None, ce="calcul"):
        self.iesire, self.jurnal = Path(dosar) / f"{ce}_iesire.json", Path(dosar) / f"{ce}_eroare.txt"; intrare = Path(dosar) / f"{ce}_intrare.json"; prio = "BELOW_NORMAL_PRIORITY_CLASS" if ce == "calcul" else "IDLE_PRIORITY_CLASS"
        self.iesire.unlink(missing_ok=True); scrie_atomic(intrare, a); self.pana_la = a["pana_la"] + 90; self.f = open(self.jurnal, "wb")
        self.p = subprocess.Popen([sys.executable, "-X", "utf8", *(comanda or ["-m", f"{__name__}.{ce}"]), str(intrare), str(self.iesire)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=self.f, cwd=str(DOSAR.parents[1]),
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, prio, 0) if os.name == "nt" else 0)

    def stare(self, acum):
        c = self.p.poll()
        if c is None and acum <= self.pana_la:
            return None
        if c is None:
            self.opreste(); c = 3
        self.f.close()
        if c == 0:
            return 0, json.loads(self.iesire.read_text(encoding="utf-8"))
        return c, (self.jurnal.read_text(encoding="utf-8", errors="replace").strip().splitlines() or ["fără mesaj"])[-1][:200]

    def opreste(self):
        if self.p.poll() is None:
            self.p.kill()
        self.p.wait(10)


def _rate_istorice(sim) -> dict:
    """{începutul orei (secunde): rata în USD pe unitate} din istoricul public Kraken, pentru orele în care aplicația nu a mers"""
    from ..kraken_public_m31 import FUT, citeste
    from .cotatii import secunde
    return {int(secunde(x["timestamp"]) // ORA * ORA): float(x["fundingRate"]) for x in citeste(FUT + f"historical-funding-rates?symbol={sim}")[0]["rates"]}


class Serviciu:
    def __init__(self, dosar_date, setari=None, cotatii=None, motor=None, porneste=Copil, rate_istorice=_rate_istorice, ceas=time.time, jurnal=lambda m: None, dormi=time.sleep, cotatii_alaturi=None):
        from . import cotatii as Q
        from .cont import Cont
        from .registru import Registru
        self.dosar = Path(dosar_date) / SUBDOSAR; self.dosar.mkdir(parents=True, exist_ok=True); self.setari, self.cotatii, self.motor, self.porneste, self.rate_istorice, self.ceas, self.jurnal, self.dormi = setari or (lambda: {}), cotatii or Q.citeste_kraken, motor or (lambda: {}), porneste, rate_istorice, ceas, jurnal, dormi
        self.semn = amprenta()
        if not declarata("AMPRENTA", self.semn):
            raise RuntimeError("amprenta Contului AI nu se potrivește: un fișier al regulii a fost schimbat")
        self.reg = Registru(self.dosar / FISIER_DB); self.cont = Cont(self.reg.citeste()); self.stricat = False
        if self.cont.start is not None and self.cont.amprenta != self.semn:
            if not declarata("CONTINUA", self.cont.amprenta):
                raise RuntimeError("registrul a fost început cu altă regulă; o schimbare de regulă trebuie declarată în inghetat.py")
            self.reg.copie(self.dosar / f"cont_ai_inainte_{self.cont.amprenta[:8]}.db")
            prima = next((d for _, _, tip, d in self.reg.citeste() if tip == "decizie"), None); start = self.cont.versiuni[0][1] if self.cont.versiuni else self.cont.amprenta
            jumatate = prima and start in inghetat.PORNIRE_LA_JUMATATE and not any(x["cheie"] == "pornire_la_jumatate" for x in self.cont.note)
            trei = self.cont.amprenta in inghetat.INAINTE_DE_3 and not any(x["cheie"] == "regula_3" for x in self.cont.note)
            self._scrie(int(ceas() * 1000), [("versiune", {"amprenta": self.semn})] + ([("nota", {"cheie": "regula_3", "text": NOTA_3})] if trei else []) + ([("nota", {"cheie": "pornire_la_jumatate", "zi": prima["zi"], "m": {k: x for k, x in prima["m"].items() if x}, "text": NOTA_PORNIRE})] if jumatate else []))
        self.cot, self.decalaj, self.urm_cot, self.rate, self.executori, self.copil, self.rez, self.contracte = {}, 0.0, 0.0, {}, {}, None, None, {}; self.antrenor, self.urm_antrenare = None, 0.0; self.fara, self.urm_calcul, self.alarma, self.eroare_calcul, self.refa = {}, 0.0, None, "", bool(self.cont.ordine) or self.cont.alegere_fara_ordine
        self.cotatii_alaturi = cotatii_alaturi or (self._cere_alaturi if cotatii is None else lambda: {}); self.cot_alaturi, self.urm_alaturi, self.vecin, self.rez_vecin, self.urm_vecin, self.urm_lista = {}, 0.0, None, None, 0.0, 0.0
        try:
            self.inghetate = json.loads((self.dosar / FISIER_INGHETATE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.inghetate = {}
        f = self.dosar / "contracte.json"; self.contracte = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        try:                                                   # rata orei curente rămâne pe disc: o repornire peste ora fixă nu cere istoricul
            self.rate = {int(k): v for k, v in json.loads((self.dosar / FISIER_RATE).read_text(encoding="utf-8")).items()}
        except (OSError, ValueError):
            pass

    # ---------- registrul ----------
    def _scrie(self, la, ev):
        """Întâi se socotesc în memorie, apoi se scriu: un rând care nu se poate socoti nu ajunge în registru. Orice eroare pe drum = serviciul se reface din registru."""
        from .registru import canon
        nr = self.cont.nr; self.stricat = True
        for i, (tip, d) in enumerate(ev, 1):                # exact ce s-ar citi înapoi din bază
            self.cont.aplica(nr + i, la, tip, json.loads(canon(d)))
        self.reg.scrie(la, ev); self.stricat = False

    def _mij(self, s):
        from .plan import mijloc
        return mijloc(self.cot[s])

    def _preturi(self, sim):
        return {s: self._mij(s) for s in sorted(sim) if s in self.cot}

    def valoare(self):
        return self.cont.valoare(self._preturi(self.cont.poz))

    def _fise(self, cu_acum=False) -> dict:
        """Fișele surselor, cu starea lor de azi. O sursă scoasă de regula ei de oprire nu mai intră în cont, orice ar spune fișierul de comutare; `cu_acum` = se socotește și valoarea de acum (la calcul și la alegere)."""
        from . import surse
        from .siguranta import oprire_sursa, regula_text
        F, c = surse.descriere(self.dosar), self.cont
        for k, x in F.items():
            x["reguli"] = " ".join(t for t in (x["reguli"], regula_text(k)) if t); b = c.umbra.get(k)      # în cuvinte, și în registru, și în pagină
            if x["stare"] == "in_cont" and b and b["zile"]:
                m = oprire_sursa(k, b["zile"] + ([[b["zile"][-1][0] + 1, c.valoare_umbra(k, self._preturi(b["u"]))]] if cu_acum else []))
                if m:
                    F[k] = {**x, "stare": "in_exercitiu", "scoasa": m}
        return F

    # ---------- un pas ----------
    def pas(self) -> float:
        """Un pas; întoarce peste câte secunde e nevoie de următorul."""
        from . import cotatii as Q
        from .plan import spread_pb
        acum = self.ceas() + self.decalaj
        if self._grabit(acum) or acum >= self.urm_cot:
            q, la = self.cotatii()
            if len(q) < 10:
                raise RuntimeError(f"numai {len(q)} cotații Kraken")
            self.decalaj, acum = la - self.ceas(), la; self.cot = {s: x for s, x in Q.uneste(q, Q.din_motor(self.motor(), la)).items() if spread_pb(x) <= SPREAD_GOL_PB}; self.urm_cot = la + PERIOADA_COT; self._tine_rata(la, q); self._cot_alaturi(la)
            if self.cont.start is None:
                self._deschide_contul(la)
            self._evenimente(la); self._ore(la); self._limite(la); self._ordine_vii(la); self._zi(la); self._scrie_stare(la)
        else:
            self._zi(acum)
        return PERIOADA_ORDINE if self._grabit(acum) else 20.0

    def _grabit(self, acum) -> bool:
        """Cotații la 7 secunde numai cât există ordine ori o alegere gata de trimis în minutele ei de lucru."""
        return bool(self.executori) or (self.rez is not None or self.refa and bool(self.contracte)) and e_ora_de_lucru(acum, True)

    def _deschide_contul(self, la):
        from .cont import CAMPURI_SURSA
        F = self._fise(); self._scrie(int(la * 1000), [("start", {"capital": P["capital"], "amprenta": self.semn, "m": {k: 0.0 for k in F}, "surse": {k: {q: x[q] for q in CAMPURI_SURSA} for k, x in F.items()}}),
                                                                      ("evaluare", {"pret": {}, "btc": self._preturi({"PF_XBTUSD"}).get("PF_XBTUSD")})])

    # ---------- finanțarea și evaluarea pe oră ----------
    def _tine_rata(self, la, q):
        """Prima rată văzută în fiecare oră; se țin orele încă nesocotite."""
        h = int(la // ORA * ORA); noua, prag = h not in self.rate, min(h - ORA, (self.cont.fin_la or la * 1000) / 1000 // ORA * ORA); self.rate = {k: v for k, v in self.rate.items() if k >= prag}
        self.rate[h] = {**{s: x["rata"] for s, x in q.items() if x["rata"] is not None}, **self.rate.get(h, {})}
        if noua:
            scrie_atomic(self.dosar / FISIER_RATE, self.rate); self._noteaza_rate(h // ORA, q)

    def _finantare(self, la) -> list:
        """Rânduri de finanțare de la ultimul până acum, câte unul pe oră, cu rata acelei ore. Pentru orele cu aplicația oprită, piețele din cont o iau din istoricul public Kraken, iar cele numai din exerciții din ora știută cea mai apropiată."""
        ev, t, c, ist = [], self.cont.fin_la / 1000, self.cont, None; sim, in_cont = c.piete_tinute(), set(c.poz) | {s for a in c.aloc.values() for s in a}
        while t < la - 1e-3:
            h = int(t // ORA * ORA); e = min(h + ORA, la); r = self.rate.get(h)
            if r is None:
                ist = self._istoric(in_cont) if ist is None else ist; r = self.rate.get(max((k for k in self.rate if k < h), default=min(self.rate, default=h)), {})
                r = {**{s: x for s, x in r.items() if s not in in_cont}, **{s: x[h] for s, x in ist.items() if h in x}}
            ev.append(("finantare", {"pana_la": round(e * 1000), "rate": {s: x for s, x in r.items() if s in sim}})); t = e
        return ev

    def _istoric(self, sim) -> dict:
        o = {}
        for s in sorted(sim):
            try:
                o[s] = self.rate_istorice(s)
            except Exception:  # noqa: BLE001 — ora fără rată se numără ca lipsă
                o[s] = {}
            self.dormi(.5)
        return o

    def _evaluare(self): return ("evaluare", {"pret": self._preturi(self.cont.piete_tinute()), "btc": self._preturi({"PF_XBTUSD"}).get("PF_XBTUSD")})

    def _ore(self, la):
        t = self.cont.fin_la / 1000
        if la // ORA > t // ORA and (e_ora_de_lucru(la) or not self.cont.poz or all(h in self.rate for h in range(int(t // ORA * ORA), int(la), ORA))):      # istoricul se cere numai în minutele de lucru
            self._scrie(int(la * 1000), self._finantare(la) + [self._evaluare()]); self._marje(la); self._plasa(la)
            if self.cont.poz and not self.executori and (self.cont.oprit or self.cont.pauza == int(la // ZI)):      # o piață fără cotație la oprire se închide când revine
                self.refa = True

    # ---------- limitele ----------
    def _limite(self, la):
        c, lim, v, zi = self.cont, limite(self.setari()), self.valoare(), int(la // ZI); f = self.dosar / REPORNESTE
        if c.oprit and f.exists() and not self.executori:
            self._scrie(int(la * 1000), self._finantare(la) + [self._evaluare(), ("repornire", {"nota": "repornit de Cosmin"})]); f.unlink(missing_ok=True); self.refa = True
            return
        prag = None if c.oprit else ("oprire", {"scadere_pct": round(100 * c.scadere(v), 2), "motiv": f"scădere de {numar(100 * c.scadere(v))}% față de vârf"}) if c.scadere(v) >= lim["oprire"] else \
            ("pauza", {"zi": zi}) if lim["stop_zilnic"] and c.pauza != zi and v <= self._inceput_de_zi(zi) * (1 - lim["stop_zilnic"]) else None
        w = self._verificari(v, zi) if prag is None and e_ora_de_lucru(la, True) else []; motiv = next((m for _, m in w if m), None)
        if motiv and not c.oprit:
            prag = ("oprire", {"scadere_pct": round(100 * c.scadere(v), 2), "motiv": motiv})
        elif w:                                                # nicio regulă călcată sau contul era deja oprit: se scrie numai ce era la data aceasta
            self._scrie(int(la * 1000), self._finantare(la) + [self._evaluare()] + [x for x, _ in w])
        if prag is None:
            self.alarma = None
        elif self.alarma is None:                              # o singură cotație greșită nu închide contul: se citește încă o dată, peste câteva secunde
            self.alarma, self.urm_cot = la, 0.0
        elif la - self.alarma >= 5:
            self.alarma = None; self._inchide(la, [x for x, _ in w] + [prag])

    def _verificari(self, v, zi) -> list:
        """[(rândul de registru, motivul opririi sau None)] pentru datele fixate la pornire care au venit și nu sunt încă scrise: valoarea, costul execuției și cât a adus așteptarea ordinelor"""
        from .siguranta import oprire_cont
        c, e, o = self.cont, self.cont.exec, []
        for s in P["verdicte_sapt"]:
            if zi >= c.start // 1000 // ZI + 7 * s and s not in c.verificari:
                t = v / c.capital - 1; m = oprire_cont(s, t); o.append((("verificare", {"saptamani": s, "valoare": round(v, 2), "total_pct": round(100 * t, 2), "trece": m is None, "tranzactii": e["tranzactii"], "cost_mediu_pb": round(1e4 * e["cost"] / e["valoare"], 2) if e["valoare"] else None,
                                                                                         "economisit_usd": round(e["economisit"], 2), "economisit_t": round(e["economisit"] / e["economisit2"] ** .5, 2) if e["economisit2"] else None}), m))
        return o

    def _inceput_de_zi(self, zi):
        v = [x[1] for x in self.cont.curba if x[0] < zi * ZI * 1000]; return v[-1] if v else self.cont.capital

    def _inchide(self, la, ev):
        """Oprirea sau pauza (rândurile `ev`): ordinele în așteptare se retrag, iar tot ce e deschis se închide imediat."""
        self._scrie(int(la * 1000), self._finantare(la) + [self._evaluare(), *ev] + [("anulare", {"id": i, "motiv": "contul se oprește"}) for i in sorted(self.cont.ordine)]); self.executori, self.rez = {}, None; self._trimite(la, inchide_tot=True)

    # ---------- ordinele ----------
    def _trimite(self, la, inchide_tot=False):
        """Ordinele către ținta surselor, socotite din poziția de acum; chemate din nou nu dublează nimic."""
        from .plan import ordine
        O, X, refuz = ordine(self.cont, self.cot, self.contracte, limite(self.setari()), int(la // ZI), inchide_tot or bool(self.cont.oprit) or self.cont.pauza == int(la // ZI), {k: x["nume"] for k, x in self._fise().items()}, self._analistul(int(la // ZI)))
        ev = ([("ordin", {"ordine": O, "refuzuri": refuz})] if O or refuz else []) + [("incrucisare", x) for x in X]
        if ev:
            self._scrie(int(la * 1000), self._finantare(la) + ev)
        for o in O:
            self._executor(o)
        self.refa = False; self._ordine_vii(la)

    def _analistul(self, zi) -> dict:
        """Ce crede analistul despre fiecare piață; gol cât timp nu și-a trecut examenul. O greșeală a lui nu oprește ordinele."""
        try:
            from ..analist.serviciu import scoruri
            return scoruri(self.dosar.parent, zi)
        except Exception as ex:  # noqa: BLE001
            self.jurnal(f"analistul: {type(ex).__name__}: {ex}"); return {}

    def _executor(self, o):
        from .executie import ExecutorPasiv, Politica
        self.executori[o["id"]] = ExecutorPasiv(1 if o["du"] > 0 else -1, o["tick"], abs(o["du"]) * o["mij"], Politica(limita_s=P["asteptare_s"] if o["fel"] == "asteapta" else 0))

    def _ordine_vii(self, la):
        ev = []
        for i, x in list(self.executori.items()):
            o = self.cont.ordine[i]; q = self.cot.get(o["sim"])
            if q is None or q["oprita"]:
                if la - self.fara.setdefault(i, la) > FARA_COTATIE_S:
                    ev.append(("anulare", {"id": i, "motiv": "piața nu mai are cotație"})); del self.executori[i]
                continue
            self.fara.pop(i, None); r = x.cotatie(int(q["ts"]), q["bid"], q["ask"], q["ultim"], q["ts_tranzactie"], q["ts"], (q["bid_n"] or 0) * q["bid"] or None, (q["ask_n"] or 0) * q["ask"] or None)
            if r.gata:
                ev.append(("umplere", {"id": i, "pret": r.pret, "comision": abs(o["du"]) * r.pret * r.comision_pb / 1e4, "comision_pb": r.comision_pb, "cost_pb": round(r.cost_pb, 4), "imediat_pb": o["imediat_pb"], "secunde": r.secunde, "mutari": r.mutari, "fel": r.stare})); del self.executori[i]
        if ev:
            self._scrie(int(la * 1000), self._finantare(la) + ev)
            if not self.executori:
                self._scrie(int(la * 1000), [self._evaluare()]); self.cont.verifica()

    # ---------- decizia zilnică ----------
    def _zi(self, la):
        zi, sec = int(la // ZI), la % ZI; c = self.cont
        if c.start is None or not self.cot:
            return
        if self.refa and not self.executori and self.contracte and e_ora_de_lucru(la, True):
            if c.ordine:                                       # ordinele rămase dintr-o oprire a aplicației se retrag și se socotesc din nou
                self._scrie(int(la * 1000), [("anulare", {"id": i, "motiv": "aplicația s-a oprit cu ordinul în așteptare"}) for i in sorted(c.ordine)])
            self._trimite(la)
        if zi in c.zile:
            if not self._zi_alaturi(la, zi):
                self._antreneaza(la, zi)
            return
        if sec >= P["pornire_min"] * 60 + P["fereastra_s"] and c.ultima is not None:      # prima alegere se face îndată după pornire, la orice oră de lucru; de a doua zi, numai în fereastră
            self._scrie(int(la * 1000), [("ratata", {"zi": z}) for z in range(max(c.zile) + 1, zi + 1)])
            self._opreste_copilul(); self.rez = None
            return
        if sec < P["pornire_min"] * 60:
            return
        if self.rez is not None:
            if e_ora_de_lucru(la, True) and not self.executori:
                r, self.rez = self.rez, None
                if r["zi"] == zi:
                    self._decide(la, r)
        elif self.copil is not None:
            s = self.copil.stare(la)
            if s is not None:
                self.copil = None
                if s[0] == 0:
                    self.rez = s[1]
                else:
                    self.urm_calcul = (la // ORA + 1) * ORA if s[0] == 3 else la + 600; self.eroare_calcul = "" if s[0] == 3 else str(s[1])
                    if s[0] != 3:
                        self.jurnal(f"calculul zilnic a eșuat: {s[1]}")
        elif la >= self.urm_calcul and e_ora_de_lucru(la, True):
            self.copil = self.porneste(self.dosar, self._intrare(la, zi))

    # ---------- exercițiile alăturate, împărțirile și dividendele ----------
    def _alaturate(self) -> list: return [k for k, x in self._fise().items() if x.get("alaturi") and x["stare"] != "oprita"]

    def _cere_alaturi(self) -> dict:
        """Cotațiile publice ale exercițiilor alăturate, pe lângă perpetuele Kraken: spotul Kraken și contractele OKX Europe. Dacă una dintre surse nu răspunde, cealaltă merge."""
        from . import alaturi as A, burse as B
        V, o, er = self._alaturate(), {}, []
        for k, f in ((A.NEUTRU, _cotatii_alaturi), (B.ID, lambda: B.din_tickere(B.citeste_okx("market/tickers?instType=FUTURES"), self.ceas() + self.decalaj))):
            if k in V:
                try:
                    o.update(f())
                except Exception as ex:  # noqa: BLE001
                    er.append(f"{'spot Kraken' if k == A.NEUTRU else 'OKX'}: {type(ex).__name__}")
        if er and not o:
            raise RuntimeError("; ".join(er))
        if er:
            self.jurnal(f"cotații alăturate lipsă ({'; '.join(er)})")
        return o

    def _noteaza_rate(self, ora, q):
        """Ratele orei, pentru exercițiile alăturate; o bază ocupată nu ține firul pe loc și nu oprește contul"""
        import sqlite3
        from . import alaturi as A
        from .plan import mijloc
        if self._alaturate():
            try:
                A.noteaza_rate(self.dosar / "alaturi.db", ora, {s: x["rata"] / mijloc(x) for s, x in q.items() if x.get("rata") is not None})
            except sqlite3.Error as ex:
                self.jurnal(f"ratele orei nu s-au notat: {ex}")

    def _marje(self, la):
        """La fiecare oră, marja celor două burse: sub 20% se egalează banii, sub 5% exercițiul închide tot și iese"""
        from . import burse as B
        b = self.cont.umbra.get(B.ID)
        if not b or not b["poz"]:
            return
        x = B.verifica_marja(self.cont.pe_burse(B.ID, self._preturi(b["poz"])))
        if x[0] == "mutare":
            self._scrie(int(la * 1000), [("mutare", {"sursa": B.ID, "din": x[1], "in": x[2], "suma": x[3]})])
        elif x[0] == "inchide":
            self._iese(la, B.ID, x[1])

    def _iese(self, la, k, motiv):
        """Un exercițiu alăturat iese definitiv: închide tot, la cotația de acum sau la ultimul preț sigur, cu costul ordinului imediat"""
        from .instrumente import cost_imediat_pb
        from .plan import spread_pb
        c = self.cont; b = c.umbra[k]; pret = {s: self._mij(s) if s in self.cot else c.pret[s] for s in b["u"]}
        self._scrie(int(la * 1000), [("inchidere", {"sursa": k, "zi": int(la // ZI), "pret": pret, "motiv": motiv, "cost": {s: abs(u) * pret[s] * cost_imediat_pb(s, spread_pb(self.cot[s]) if s in self.cot else 20.0) / 1e4 for s, u in b["u"].items()}})]); self.jurnal(f"exercițiul {k} a ieșit: {motiv}")

    def _de_iesit(self, k, zi) -> str | None:
        """Netul pe 8 săptămâni sub zero, dacă în cele mai multe zile a avut poziții"""
        r, b = P["iesire_alaturate"], self.cont.umbra[k]; v = [x for z, x in b["zile"] if z <= zi - r["zile"]]
        if not v or sum(1 for z, e in b["exp"] if z > zi - r["zile"] and e > 0) < r["cu_pozitii"]:
            return None
        n = self.cont.valoare_umbra(k, self._preturi(b["u"])) - v[-1]; return f"netul pe ultimele 8 săptămâni e {numar(n, 2)} USD, sub zero" if n < 0 else None

    def _plasa(self, la):
        """O dată pe zi, câștigul exercițiului „Plasa adâncă”, citit din fișierul procesului ei"""
        from . import burse as B
        zi, L = int(la // ZI), self.cont.extern.get("formator", [])
        if L and L[-1][0] // 1000 // ZI == zi:
            return
        x = B.plasa(self.dosar.parent, la)
        if x and not x["vechi"]:
            self._scrie(int(la * 1000), [("extern", {"sursa": "formator", "zi": zi, "net_total": x["net_total"], "stare": x["stare"], "scris_la": x["scris_la"]})])

    def _cot_alaturi(self, la):
        """Cotațiile spotului: o cerere ușoară la 5 minute, iar după un eșec la 2 minute. Fără ele perechile stau la ultimul preț știut; contul nu depinde de ele."""
        if la >= self.urm_alaturi and self._alaturate():
            try:
                self.cot_alaturi = self.cotatii_alaturi(); self.urm_alaturi = la + PERIOADA_COT - 1
            except Exception as ex:  # noqa: BLE001
                self.cot_alaturi = {}; self.urm_alaturi = la + 120; self.jurnal(f"cotațiile spot nu au venit: {type(ex).__name__}")
        self.cot.update({s: x for s, x in self.cot_alaturi.items() if la - x["ts"] <= 2 * PERIOADA_COT and _spread(x) <= SPREAD_GOL_PB})

    def _evenimente(self, la):
        """O acțiune ținută al cărei preț sare de peste 1,5 ori: împărțirea confirmată se scrie în registru (nici câștig, nici pierdere); până se știe, piața și perechile ei stau la ultimul preț sigur. La monede nu se îngheață nimic."""
        from . import evenimente as V
        from .instrumente import baza, e_actiune
        c, L, ev, adevarat = self.cont, None, [], False; tinute = c.piete_tinute(); I = {s: x for s, x in self.inghetate.items() if s in tinute}
        socotit = e_ora_de_lucru(la) or all(h in self.rate for h in range(int((c.fin_la or la * 1000) / 1000 // ORA * ORA), int(la), ORA))      # finanțarea orelor lipsă se cere numai în minutele de lucru
        for s in sorted(tinute):
            if s not in self.cot or not e_actiune(s):
                continue
            if s not in c.pret or not V.salt(c.pret[s], self._mij(s)):
                I.pop(s, None)
                continue
            L = V.lista(self.dosar) if L is None else L; x = I.setdefault(s, {"de_la": la, "pret": c.pret[s]}); ce, k = V.hotaraste(c.pret[s], self._mij(s), x["de_la"], L.get(baza(s)), self._scrise(s, "impartire")) if socotit else ("inghetat", None)
            if ce == "impartire":
                ev.append(("eveniment", {"fel": "impartire", "sim": s, "zi": k[0], "factor": k[1], "pret": c.pret[s] / k[1]}))
            if ce != "inghetat":
                I.pop(s); adevarat |= ce == "adevarat"
        stau = set(I)
        for b in c.umbra.values():                             # și latura cealaltă, iar o împărțire făcută numai la o latură o ține și pe ea: altfel perechea ar arăta un câștig sau o pierdere care nu există
            for q in b["perechi"].values():
                facute = [self._scrise(s, "impartire") | {e[1]["zi"] for e in ev if e[1]["sim"] == s} if e_actiune(s) else set() for s in q]
                if set(q) & set(I) or e_actiune(q[0]) and e_actiune(q[1]) and any(V.ziua(z) * 86_400_000 > min(b["poz"][s]["de_la"] for s in q) - 86_400_000 for z in facute[0] ^ facute[1]):
                    stau |= set(q)
        for s in stau:
            self.cot.pop(s, None)
        if ev or adevarat:
            self._scrie(int(la * 1000), self._finantare(la) + ev + [self._evaluare()])
        if I != self.inghetate:
            self.inghetate = I; scrie_atomic(self.dosar / FISIER_INGHETATE, I)

    def _scrise(self, s, fel) -> set: return {x["zi"] for x in self.cont.evenimente if x["sim"] == s and x["fel"] == fel}

    def _din_lista(self, la, zi) -> list:
        """Rândurile pentru dividendele de după deschidere și pentru împărțirile care nu s-au văzut ca salt"""
        from . import evenimente as V
        from .instrumente import baza, e_actiune
        c, L, ev = self.cont, V.lista(self.dosar), []; de_la = {}
        for poz in (c.poz, *(b["poz"] for b in c.umbra.values())):
            for s, z in poz.items():
                de_la[s] = min(de_la.get(s, z["de_la"]), z["de_la"])
        for s in sorted(de_la):
            if not e_actiune(s) or s not in self.cot:
                continue
            x, p = L.get(baza(s)), self._mij(s)
            for z, k in V.intarziate(p, de_la[s], x, self._scrise(s, "impartire"), zi):
                ev.append(("eveniment", {"fel": "impartire", "sim": s, "zi": z, "factor": k, "pret": p, "dupa_zi": True}))
            for z, d in V.dividende(de_la[s], x, self._scrise(s, "dividend"), zi) if s[:3] != "OX_" else ():      # OKX nu plătește și nu cere dividende pe aceste contracte
                ev.append(("eveniment", {"fel": "dividend", "sim": s, "zi": z, "suma": d, "impozit": V.IMPOZIT, "pret": p, "dupa_zi": True}))
        return ev

    def _zi_alaturi(self, la, zi) -> bool:
        """O dată pe zi, după ce alegerea contului e scrisă și ordinele ei s-au terminat: procesul alăturat, apoi mutarea exercițiilor. Adevărat = e de lucru aici, antrenarea așteaptă."""
        c = self.cont
        if self.vecin is not None:
            s = self.vecin.stare(la)
            if s is not None:
                self.vecin = None
                if s[0] == 0:
                    self.rez_vecin, self.urm_alaturi, self.urm_cot = s[1] if zi not in c.zile_alaturi else None, 0.0, 0.0      # mutarea se face la cotații citite pe loc
                else:
                    self.urm_vecin = (la // ORA + 1) * ORA
                    if s[0] != 3:
                        self.jurnal(f"exercițiile alăturate: {s[1]}")
            return True
        if self.rez_vecin is not None:
            if e_ora_de_lucru(la, True) and any(la - x["ts"] <= 30 for x in self.cot_alaturi.values()):
                r, self.rez_vecin = self.rez_vecin, None
                if r["zi"] == zi:
                    self._decide_alaturi(la, r)
            return True
        if self.executori or self.copil is not None or self.antrenor is not None or not e_ora_de_lucru(la, True) or not self.cot_alaturi or not self._alaturate():
            return False
        if zi in c.zile_alaturi:                               # a doua oară în zi numai lista evenimentelor, cât timp o acțiune stă înghețată
            if not self.inghetate or la < self.urm_lista:
                return False
            self.urm_lista = la + 6 * ORA; a = {k: v for k, v in self._intrare_alaturi(la, zi).items() if k not in self._alaturate()}
        elif la < self.urm_vecin:
            return False
        else:
            a = self._intrare_alaturi(la, zi); self.urm_lista = la + 6 * ORA
        self.vecin = self.porneste(self.dosar, a, ce="alaturi"); return True

    def _intrare_alaturi(self, la, zi) -> dict:
        from . import alaturi as A, burse as B
        from .instrumente import baza, e_actiune
        c = self.cont; V = [k for k in self._alaturate() if not (c.umbra.get(k) or {"memorie": {}})["memorie"].get("iesit")]; a = {"zi": zi, "amprenta": self.semn, "dosar": str(self.dosar), "db": str(self.dosar / "alaturi.db"), "piete": str(self.dosar / "piete.db"), "pana_la": (la // ORA) * ORA + P["minut_stop"] * 60, "actiuni": sorted({baza(s) for s in c.piete_tinute() if e_actiune(s)})}
        if A.NEUTRU in V:
            a[A.NEUTRU] = A.intrare_neutru(c.umbra.get(A.NEUTRU), self.cot, la, self.inghetate)
        if B.ID in V:
            a[B.ID] = B.intrare(c.umbra.get(B.ID), self.cot, la)
        return a

    def _decide_alaturi(self, la, r):
        """Întâi evenimentele acțiunilor ținute, apoi mutarea fiecărui exercițiu, într-un singur rând. Un exercițiu fără răspuns rămâne cum e."""
        from . import alaturi as A, burse as B
        from .cont import CAMPURI_SURSA
        c, F, ms, U, M, E = self.cont, self._fise(), int(la * 1000), {}, {}, {}
        self._scrie(ms, self._finantare(la) + [self._evaluare()] + [("sursa", {"id": k, **{q: F[k][q] for q in CAMPURI_SURSA}}) for k in self._alaturate() if c.surse.get(k) != {q: F[k][q] for q in CAMPURI_SURSA}])
        ev = self._din_lista(la, r["zi"])
        if ev:
            self._scrie(ms, ev)
        b = c.umbra.get(B.ID); x = r["surse"].get(B.ID) or {}
        if b and "okx" not in b["burse"]:                      # întâi banii de marjă ajung la a doua bursă
            self._scrie(ms, [("mutare", {"sursa": B.ID, "din": "kraken", "in": "okx", "suma": P["baza"] * P["doua_burse"]["parte"] / 2})])
        plati = []
        for n, L in (x.get("plati_okx") or {}).items():
            s = "OX_" + n; de = max(c.platit.get(s, 0), (b["poz"].get(s) or {"de_la": ms})["de_la"]); L = [q for q in L if de < q[0] <= ms]
            if L:
                p = self._mij(s) if s in self.cot else c.pret[s]; plati.append(("plata", {"sim": s, "suma": sum(q[1] for q in L) * p, "pana_la": L[-1][0], "n": len(L)}))
        if plati:
            self._scrie(ms, plati)
        for k, x in r["surse"].items():
            if "eroare" in x:
                E[k] = x["eroare"]
            elif self._de_iesit(k, r["zi"]):
                self._iese(la, k, self._de_iesit(k, r["zi"]))
            elif k == A.NEUTRU:
                U[k], M[k] = A.carte_neutru(c.umbra[k], x, self.cot)
            elif k == B.ID:
                U[k], M[k] = B.carte(c.umbra[k], x, self.cot)
        self._scrie(ms, [("alaturi", {"zi": r["zi"], "pret": self._preturi({s for n in U.values() for s in n["u"]} | c.piete_tinute()), "umbra": U, "motive": M, "erori": E, "lipsa": r.get("lipsa") or {}, "fara_evenimente": r.get("lipsa_evenimente") or {}, "masuri": A.masuri_neutru(self.cot), "fin_30z": {k: x["fin_30z"] for k, x in r["surse"].items() if "fin_30z" in x}})])
        for k, m in E.items():
            self.jurnal(f"exercițiul {k}: {m}")

    def _antreneaza(self, la, zi):
        """Modelul 2 se reface o dată pe lună, din tot istoricul, noaptea, după alegerea zilei. Până e gata, sau dacă nu iese bun, lucrează cel de dinainte."""
        luna, D2 = time.strftime("%Y-%m", time.gmtime(la)), self.dosar / "model2"
        if self.antrenor is not None:
            s = self.antrenor.stare(la)
            if s is not None:
                self.antrenor, self.urm_antrenare = None, la + 6 * ORA if s[0] else la + ZI
                self._noteaza_model(la, s[1] if s[0] == 0 else {"luna": luna, "eroare": str(s[1])})
            return
        ora = la % ZI / ORA
        if la < self.urm_antrenare or self.executori or self.copil is not None or not P["antrenare_ore"][0] <= ora < P["antrenare_ore"][1] or not e_ora_de_lucru(la, True) or not (D2 / "istoric.npz").exists() or self.cont.surse.get("model2", {}).get("stare", "oprita") == "oprita":
            return
        from .m2 import lipseste
        if lipseste(D2, luna):
            self.antrenor = self.porneste(self.dosar, {"zi": zi, "luna": luna, "db": str(self.dosar / "piete.db"), "dosar": str(D2), "pana_la": la + 5400}, ce="antrenare")
        else:
            self.urm_antrenare = la + 6 * ORA

    def _noteaza_model(self, la, r):
        """Jurnalul modelului, pentru pagină și pentru oameni"""
        f = self.dosar / "model2" / "jurnal.json"
        try:
            J = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
        except (OSError, ValueError):
            J = []
        scrie_atomic(f, (J + [{"la": int(la * 1000), **r}])[-60:])
        if "eroare" in r or not r["bun"]:
            self.jurnal(f"antrenarea modelului 2: {r.get('eroare') or 'modelul nou nu a trecut verificarea; rămâne cel vechi'}")

    def _opreste_copilul(self):
        if self.copil is not None:
            self.copil.opreste(); self.copil = None

    def _intrare(self, la, zi) -> dict:
        """Tot ce primește calculul: cărțile-umbră la prețul de acum, exercițiul de până acum, spreadurile. Numai citire."""
        from . import surse
        from .plan import spread_pb
        c, F, B = self.cont, {k: x for k, x in self._fise(True).items() if not x.get("alaturi")}, P["baza"]; carti = {}; kr = [s for s in self.cot if s.startswith("PF_")]
        for k in F:
            if k not in surse.MODULE or F[k]["stare"] == "oprita":
                continue
            b = c.umbra.get(k) or {"u": {}, "memorie": {}}; mem = dict(b["memorie"])
            if "acoperire" in mem and "PF_XBTUSD" in self.cot:      # acoperirea se mișcă odată cu prețul Bitcoin
                mem["acoperire"] *= self._mij("PF_XBTUSD") / mem["pret"]
            carti[k] = {"gol": not b["u"], "ponderi": {s: u * (self._mij(s) if s in self.cot else c.pret[s]) / B for s, u in b["u"].items()}, "memorie": mem}
        return {"zi": zi, "amprenta": self.semn, "db": str(self.dosar / "piete.db"), "pana_la": (la // ORA) * ORA + P["minut_stop"] * 60, "carti": carti, "spreaduri": {s: round(spread_pb(self.cot[s]), 3) for s in kr if not self.cot[s]["oprita"]}, "preturi": {s: self._mij(s) for s in kr}, "m": {k: c.m.get(k, 0.0) for k in F},
                "familii": {k: x["familie"] for k, x in F.items()}, "parti": {k: x["parte"] if x["stare"] == "in_cont" else 0.0 for k, x in F.items()}, "direct": c.ultima is None or any(q > c.ultima and x in inghetat.INAINTE_DE_3 for q, x in c.versiuni), "reia": la % ZI < P["reia_model2_s"] or c.ultima is None and la - c.start / 1000 < P["reia_model2_s"], "joi": zi % 7 == 0, "tinta_vol": P["tinta_vol"], "levier": limite(self.setari())["levier"],
                "exercitiu": {k: c.randamente(k) for k in c.umbra}, "expunere": {k: b["exp"] for k, b in c.umbra.items()}}

    def _decide(self, la, r):
        """O singură dată pe zi, într-o singură tranzacție: cărțile-umbră, multiplicatorii, scara; apoi ordinele."""
        from . import surse
        from .cont import ALATURATE, CAMPURI_SURSA
        from .plan import cost_exercitiu, scara, umbra_noua
        c, F, zi, ms = self.cont, self._fise(True), r["zi"], int(la * 1000); self.contracte = r["contracte"]; scrie_atomic(self.dosar / "contracte.json", self.contracte)
        schimb = [("sursa", {"id": k, **{q: x[q] for q in CAMPURI_SURSA}}) for k, x in F.items() if k not in ALATURATE and c.surse.get(k) != {q: x[q] for q in CAMPURI_SURSA}]
        if schimb:
            self._scrie(ms, schimb)
        vol = {s: x.get("vol") or .05 for s, x in r["piete"].items()}; U = {}
        for k in c.surse:
            b = c.umbra[k]; x = r["surse"].get(k) or {"fel": "eroare", "motiv": "sursa nu a răspuns"}
            if k not in surse.MODULE:
                continue
            n = umbra_noua(b, x, self.cot, zi, self.contracte) if F[k]["stare"] != "oprita" else {"u": {s: u for s, u in b["u"].items() if s not in self.cot and s in self.contracte}, "transe": [], "lipsa": 0}
            n["cost"] = cost_exercitiu(b["u"], n["u"], self.cot, vol); mem = x.get("memorie"); n["memorie"] = {**mem, "pret": self._mij("PF_XBTUSD")} if mem else b["memorie"]; U[k] = n
            if x["fel"] == "eroare" and F[k]["stare"] != "oprita":
                self.jurnal(f"{k}: {x.get('motiv')}")
        tinute = {s for n in U.values() for s in n["u"]} | c.piete_tinute(); pret = self._preturi(tinute); v = c.valoare(pret); m = {k: r["m"].get(k, 0.0) for k in c.surse if k not in ALATURATE}; scala, ref = scara(c, m, limite(self.setari()), v, zi % 7 == 0)
        self._scrie(ms, self._finantare(la) + [self._evaluare(), ("decizie", {"zi": zi, "pret": pret, "umbra": U, "m": m, "scala": scala, "cap_ref": ref, "piete": {s: {"vol": x.get("vol"), "volum": round(x.get("volum") or 0.0)} for s, x in r["piete"].items()}, "motive": {k: x["motive"] for k, x in r["surse"].items() if x.get("motive")},
                                                                               "erori": {k: x.get("motiv") for k, x in r["surse"].items() if x["fel"] == "eroare"}, "eligibile": r["eligibile"], "regim": r["regim"], "lipsa": r["lipsa"]})])
        self.eroare_calcul = ""; self.refa = True; self._deconteaza(la); self._trimite(la)

    def _deconteaza(self, la):
        """O piață scoasă de Kraken (nici cotație, nici contract) se închide la ultimul preț știut, cu comisionul întreg; altfel ar rămâne în cont pentru totdeauna."""
        c, ev, nr = self.cont, [], self.cont.urm_ordin
        for s in sorted(set(c.poz) | {s for a in c.aloc.values() for s in a}):
            if s in self.cot or s in self.contracte:
                continue
            p, H, imp = c.pret[s], c.poz.get(s, {}).get("u", 0.0), {k: -a[s] for k, a in c.aloc.items() if a.get(s)}
            if H:
                ev += [("ordin", {"ordine": [{"id": nr, "sim": s, "du": -H, "imp": imp, "mij": p, "fel": "decontare", "imediat_pb": 5.0, "motiv": "Kraken a scos piața; se închide la ultimul preț știut."}], "refuzuri": c.refuzuri}),
                       ("umplere", {"id": nr, "pret": p, "comision": abs(H) * p * 5e-4, "comision_pb": 5.0, "cost_pb": 5.0, "imediat_pb": 5.0, "secunde": 0, "mutari": 0, "fel": "decontare"})]; nr += 1
            elif imp:
                ev.append(("incrucisare", {"sim": s, "pret": p, "imp": imp}))
        if ev:
            self._scrie(int(la * 1000), ev)

    # ---------- pentru interfață ----------
    def _scrie_stare(self, la):
        from . import stare
        scrie_atomic(self.dosar / FISIER_JSON, stare.construieste(self.cont, self.cot, self._fise(), limite(self.setari()), la, self.executori, self.copil is not None or self.rez is not None, self.eroare_calcul, self.dosar))

    def inchide(self):
        self._opreste_copilul()
        for x in (self.antrenor, self.vecin):
            if x is not None:
                x.opreste()
        self.antrenor = self.vecin = None


def _spread(q):
    from .plan import spread_pb
    return spread_pb(q)


def _cotatii_alaturi() -> dict:
    """Cotațiile publice de care au nevoie exercițiile alăturate, pe lângă perpetuele Kraken"""
    from .alaturi import perechile
    from .cotatii import citeste_spot
    return citeste_spot([x[3:] for x in perechile().values()])


def raspuns(data_dir) -> dict:
    """Pentru /api/cont-ai: fișierul de stare, neatins."""
    f = Path(data_dir) / SUBDOSAR / FISIER_JSON
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"stare": "nepornit"}
    except (OSError, ValueError) as ex:
        return {"stare": "nepornit", "mesaj": f"starea contului nu se poate citi ({type(ex).__name__})"}


def pornit() -> bool:
    """Contul merge numai cu fișierul CONT_AI din rădăcina aplicației, cu conținutul 1; orice altceva îl ține oprit."""
    from .. import config
    try:
        return (config.ROOT / STEAG).read_text(encoding="utf-8-sig", errors="replace").split()[:1] == ["1"]
    except OSError:
        return False


def in_proba(data_dir, pornit_la, acum) -> bool:
    """O versiune cu altă regulă nu scrie în registru cât timp supraveghetorul (run.py) o mai poate da înapoi: codul vechi nu ar mai recunoaște registrul și contul ar rămâne oprit.
    Versiunea e bună când codul de pe disc e chiar „versiunea bună” a supraveghetorului. Fără starea lui se așteaptă 15 minute; mai mult de o oră nu se așteaptă niciodată."""
    from .registru import Registru
    f = Path(data_dir) / SUBDOSAR / FISIER_DB; u = Registru(f).ultima_amprenta() if f.exists() else None
    if u is None or u == amprenta() or acum - pornit_la >= PROBA_MAX_S:
        return False
    try:
        s = json.loads((Path(data_dir) / "supraveghetor.json").read_text(encoding="utf-8")); cod, bun = str(s["cod"]), str(s["versiune_buna"])
    except (OSError, ValueError, KeyError, TypeError):
        return acum - pornit_la < PROBA_FARA_S
    return bool(s.get("proba_pana_la")) or not bun.endswith("-" + cod)


def ruleaza(engine, data_dir, oprire: threading.Event | None = None):
    """Pornit de motor numai cu steagul CONT_AI. Erorile merg în jurnalul local, cel mult o dată la 30 de minute aceeași."""
    from .. import config
    if not pornit():
        return
    vazute, s, oprire, inceput = {}, None, oprire or threading.Event(), time.time()

    def jurnal(m):
        k = str(m)[:160]
        if time.time() - vazute.get(k, 0) > 1800:
            vazute[k] = time.time()
            try:
                engine.store.log(f"contul AI: {k}", "warn")
            except Exception:  # noqa: BLE001
                pass
    while not oprire.is_set():
        t = 30.0
        try:
            if s is None and in_proba(data_dir, inceput, time.time()):
                x = raspuns(data_dir)
                if x.get("mesaj") != MESAJ_PROBA:
                    scrie_atomic(Path(data_dir) / SUBDOSAR / FISIER_JSON, {**x, "mesaj": MESAJ_PROBA})
                oprire.wait(15.0)
                continue
            s = s or Serviciu(data_dir, setari=config.load, motor=lambda: getattr(engine, "tickers", None) or {}, jurnal=jurnal); t = s.pas()
        except Exception as ex:  # noqa: BLE001
            jurnal(f"{type(ex).__name__}: {ex}")
            if s is None:                                      # fără amprenta corectă sau cu registrul stricat nu se face nimic, dar pagina spune de ce
                try:
                    f = Path(data_dir) / SUBDOSAR; f.mkdir(parents=True, exist_ok=True); scrie_atomic(f / FISIER_JSON, {**raspuns(data_dir), "stare": "oprit", "mesaj": str(ex)[:200]})
                except Exception:  # noqa: BLE001
                    pass
            elif s.stricat:                                    # memoria și registrul nu mai sunt la același rând: se recitește registrul
                s.inchide(); s = None
        oprire.wait(t)
    if s:
        s.inchide()
