"""Firul Dirijorului: răspunde la mesajele lui Cosmin, gândește singur din când în când, citește cutia coordonatorului, scrie comenzile și starea pentru ecran.
Când Claude nu e conectat (sau nu are net, sau abonamentul a ajuns la limită), totul merge mai departe fără el: setările se aplică, cutia se citește, mesajele rămân scrise.
Un singur apel odată, într-un fir al lui; firul principal nu așteaptă niciodată după Claude."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
from pathlib import Path

from ..antrenare import e_voie
from . import activ, atelierul, elev, hotarari as H, rezerva, rol, stare as S_, trader, urme
from .baza import IMPLICIT, Baza
from .punte import MODELE, NT, TIMP_MAX_S, Punte, nume_model
from .unelte import ORA, ZI, ascunde, cate, citeste_json, curata, durata, inceputul_zilei, miezul_noptii, nr, ora, pare_secret, scrie_atomic, vorba

RITM_S, RITM_DES_S, RITM_MINIM_S = 3600, 1800, 900      # gândirea programată: o dată pe oră; în primele zile de două ori, dar numai ziua; mai des, numai dacă a cerut Cosmin mai multe apeluri
ZILE_DESE, ORE_DESE = 5, (9, 23)   # câte zile de la primul răspuns gândește des, și între ce ore (ceasul calculatorului)
INCALZIRE_S = 1200                 # după o repornire a contului curajos: abia atunci are toate piețele, creierele și primele tranzacții; înainte, o gândire e irosită
CADERE = .05                       # cât din cont pierdut de la ultima gândire îl cheamă la orice oră
RABDARE_S = 600                    # cât are voie un modul pornit să nu meargă până se spune: la pornire toate au nevoie de câteva minute
REZERVA = 12                       # a douăsprezecea parte din apelurile zilei (2 din 30) nu o ia gândirea programată: rămâne discuției
PLAFON_ZI = 200                    # nici discuția nu trece de atât într-o zi (o buclă greșită nu are voie să golească abonamentul)
PAUZE_S = (60, 300, 900, 3600)     # după eșecuri la rând
SCRISE_SINGUR_MAX = 8              # câte mesaje îi poate scrie Claude lui Cosmin neîntrebat, pe zi
VERIFICA_S = 12                    # cât ține „Verifică” pagina în loc (ea renunță la 20 s); dacă programul răspunde mai târziu, starea se schimbă singură
TEXTE = {
    "neinstalat": "Programul Claude nu e instalat pe calculatorul acesta. Apasă „Conectează” și urmează pașii din fereastra care se deschide.",
    "neconectat": "Claude nu e conectat. Apasă „Conectează”: te conectezi în fereastra oficială, cu contul tău; aplicația nu vede parola.",
    "alt_cont": "Claude e conectat cu o cheie plătită separat, nu cu abonamentul tău, deci nu îl folosesc. Apasă „Conectează” și intră cu contul care are abonament.",
    "eroare_stare": "Programul Claude e pe calculator, dar nu răspunde. Mai încerc singur; dacă ține, apasă „Verifică”.",
    "limita": "Abonamentul a atins limita pentru acum. Claude revine singur {cand}.",
    "credit": "S-a consumat ce e inclus în abonament, iar creditul suplimentar din claude.ai a ajuns la plafon. Mai încerc {cand}.",
    "respins": "Claude nu mai primește conectarea de pe calculatorul acesta. Apasă „Conectează” și conectează-te din nou în fereastra care se deschide.",
    "fara_acces": "Contul conectat nu are acces la Claude Code: îi trebuie un abonament plătit. Apasă „Conectează” și intră cu contul care are abonament.",
    "fara_internet": "Nu am ajuns la Claude; pare o problemă de internet. Reîncerc {cand}.",
    "server": "Serverele Claude sunt aglomerate. Reîncerc {cand}.",
    "timp": "Claude nu a răspuns în 4 minute. Reîncerc {cand}.",
    "refuz": "Filtrul de siguranță al lui Claude nu a primit cererea de acum. Nu o trec pe alt model; încerc din nou {cand}, cu datele de atunci.",
    "raspuns_gresit": "Răspunsul lui Claude nu s-a putut citi, așa că nu am schimbat nimic. Reîncerc {cand}.",
    "vechi": "Programul Claude de pe calculator e prea vechi pentru legătura asta; îl aduce la zi coordonatorul.",
    "eroare": "Programul Claude s-a oprit cu o eroare. Reîncerc {cand}."}
PASTRAT = "Mesajul a rămas scris aici. {motiv} Până atunci îl citește coordonatorul la următoarea verificare."


class Refuz(Exception):
    """O comandă din pagină care nu se face: codul HTTP și propoziția pentru Cosmin."""

    def __init__(self, cod, text):
        super().__init__(text)
        self.cod, self.text = cod, text


class Dirijor:
    def __init__(self, engine, data_dir, radacina, punte=None, ceas=time.time):
        self.engine, self.data, self.rad, self.ceas = engine, Path(data_dir), Path(radacina), ceas
        self.dosar = self.data / "dirijor"
        (self.dosar / "cutie" / "facute").mkdir(parents=True, exist_ok=True)
        self.lacat, self._l_jurnal, self.semnal = threading.RLock(), threading.Lock(), threading.Event()
        self.baza = Baza(self.dosar)
        self.punte = punte or Punte(self.dosar, self.jurnal)
        self.pornit, self.fir, self.lucreaza, self.cerut = activ(self.rad), None, None, False
        self.necaz, self.caderi = None, 0                    # necaz = {fel, la, revine_la, pana_la}: de ce nu se poate apela acum; ce oră se arată; când se încearcă din nou
        self.conect = {"fel": self.baza.ia("conect"), "expira": self.baza.ia("conect_expira"), "plan": None, "la": 0.0}      # ultima stare știută, până la prima verificare
        self.verifica, self.veghe_pana, self.deschis_la = None, 0.0, 0.0
        self.vazut_la = self.vecini_la = self.publicat_la = self.scris_la = self.cutie_la = 0.0
        self.murdar, self.corp, self._ultim_fisier, self._spus, self._nr_scris, self.comenzi_la, self._reluari = True, b"", None, {}, None, 0.0, {}
        self.F = S_.citeste(self.data)
        self.L = S_.lume(self.F, engine)
        self.lab, self.lab_la, self.atelier_la, self.refaceri_la = None, 0.0, 0.0, 0.0
        self.elev = elev.Elev(self.baza, self.data, self.jurnal)      # rețeaua care învață din notele lui Claude
        self.tranzactii_de_scris = True                      # `tranzactii.json` se pune la zi la pornire și după fiecare răspuns
        self.de_cand, self.bine_de, self.nemerse, self.rabdare_s = {}, {}, [], RABDARE_S      # ce e pornit și nu merge: de când se vede așa; de când merge iar ce fusese spus; cele care țin de cel puțin rabdare_s
        self._plasa("rezerva", rezerva.seamana, self.baza, self.ceas())
        self._plasa("cereri rezolvate", H.inchide_rezolvate, self.baza, self.ceas())
        self._reia_mesajele()                                # un apel întrerupt de o repornire se reia; hotărârile lui nu s-au scris, deci nu se dublează
        rol.scrie(self.dosar)

    def _reia_mesajele(self):
        """La pornire: mesajele prinse într-un apel întrerupt se reiau; al treilea apel întrerupt la rând nu mai e o întâmplare."""
        self._renunta((), self.ceas())
        self.baza.pune("UPDATE mesaje SET stare='trimis' WHERE stare='gandeste'")

    # ---------- jurnalul tehnic ----------
    def jurnal(self, m: str):
        f = self.dosar / "jurnal.log"
        try:
            with self._l_jurnal:
                if f.exists() and f.stat().st_size > 1_000_000:
                    os.replace(f, f.with_suffix(".vechi.log"))
                with f.open("a", encoding="utf-8") as x:
                    x.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {curata(m, 600)}\n")
        except OSError:
            pass

    def _o_data(self, cheie, m):
        """Aceeași defecțiune se scrie o dată pe oră, nu la fiecare pas."""
        t = time.monotonic()
        if t - self._spus.get(cheie, -1e9) > ORA:
            self._spus[cheie] = t
            self.jurnal(m)

    def _plasa(self, unde, f, *a):
        """Un pas al buclei sau o bucată de ecran: ceva neprevăzut se scrie în jurnal (o dată pe oră), iar restul merge mai departe. Răspunsurile către Cosmin nu stau niciodată după o eroare din altă parte."""
        try:
            return f(*a)
        except Exception as e:  # noqa: BLE001
            self._o_data(f"{unde}{type(e).__name__}", f"eroare la {unde}: {type(e).__name__}: {ascunde(str(e), 200)}")
            return None

    # ---------- bucla ----------
    def ruleaza(self, oprire: threading.Event, pas_s=1.0):
        self.jurnal("pornit")
        while not oprire.is_set():
            try:
                self.pas()
            except Exception as e:  # noqa: BLE001 — firul trăiește cât aplicația; o eroare se scrie și se merge mai departe
                self._o_data(f"{type(e).__name__}{str(e)[:60]}", f"eroare în buclă: {type(e).__name__}: {ascunde(str(e), 200)}")
                oprire.wait(4)
            self.semnal.wait(pas_s if self.lucreaza or self.ceas() - self.vazut_la < 60 else 2 * pas_s)
            self.semnal.clear()
        self.punte.opreste()
        self.jurnal("oprit")

    def pas(self):
        t, inainte = self.ceas(), self.pornit
        self.pornit = activ(self.rad)
        if self.pornit != inainte:
            self.murdar = True
            self.jurnal("pornit din steag" if self.pornit else "oprit din steag")
        if t - self.vecini_la >= (5 if t - self.vazut_la < 60 else 15) or t < self.vecini_la:
            self.vecini_la = t
            self._plasa("celelalte module", self._vecini, t)
        if not self.pornit:
            if self.lucreaza:
                self.punte.opreste()
        else:
            if t - self.cutie_la >= 3 or t < self.cutie_la:
                self.cutie_la = t
                self._plasa("cutie", self._cutia, t)
            if t - self.atelier_la >= 10 or t < self.atelier_la:
                self.atelier_la = t
                self._plasa("atelier", self._atelier, t)
            S = self.baza.setari()
            self._plasa("conectare", self._conectarea, S, t)
            self._plasa("apel", self._apeleaza, S, t)
        self._plasa("comenzi", self.comenzi, t)
        if self.elev.de_scris:
            self.tranzactii_de_scris, self.elev.de_scris = True, False
        if self.tranzactii_de_scris:
            self.tranzactii_de_scris = not self._plasa("tranzacțiile lui Claude", trader.scrie, self.baza, self.dosar, t)
        self._plasa("stare", self.publica, t)

    def _vecini(self, t):
        """Ce mai fac celelalte module: nașteri preluate, viață nouă, campion nou, efectul hotărârilor după 24 de ore."""
        self.F = S_.citeste(self.data)
        self.L = S_.lume(self.F, self.engine)
        self._plasa("ce nu merge", self._nemerse, t)
        if not self.pornit:
            return
        self._plasa("urmele", urme.noteaza, self.baza, self.F.get("curajos"), t)
        self._plasa("confirmarea hotărârilor", H.confirma, self.baza, self.L, t)
        self._plasa("măsurarea hotărârilor", H.masoara, self.baza, self.L, t)
        self._plasa("rezerva", self._rezerva, t)
        self._plasa("elevul", self.elev.pas, t)
        with self.baza:                                      # anunțul și „l-am văzut” intră împreună: o eroare nu îl repetă la fiecare pas
            self._noutati(t)
        self.murdar = True

    def _nemerse(self, t):
        """Modulele pornite (steag, buton) care nu merg de cel puțin zece minute. Raportul lui Claude începe cu ele, iar pagina le poate arăta."""
        L = S_.nu_merge(self.F, self.baza.setari(), self.rad, self.data, t)
        self.de_cand = {x["id"]: min(self.de_cand.get(x["id"], t), t) for x in L}
        self.nemerse = [{**x, "de_la": self.de_cand[x["id"]]} for x in L if t - self.de_cand[x["id"]] >= self.rabdare_s]
        s = self.baza.ia("nu_merge_spus") or {}
        self.bine_de = {k: min(self.bine_de.get(k, t), t) for k in s.get("ce", ()) if k not in self.de_cand}
        uita = [k for k, z in self.bine_de.items() if t - z >= ORA]      # merge de o oră: dacă mai cade o dată, e o știre nouă (unul care cade și se ridică mereu nu cheamă pe nimeni la fiecare cădere)
        if uita:
            self.baza.seteaza("nu_merge_spus", {**s, "ce": [k for k in s["ce"] if k not in uita]}, t=t)

    def _despre_nemerse(self, t) -> list[dict]:
        """Cu semn la cele despre care Claude i-a spus deja lui Cosmin în ultima zi."""
        s = self.baza.ia("nu_merge_spus") or {}
        return [{**x, "spus": x["id"] in s.get("ce", ()) and t - s.get("la", 0) < ZI} for x in self.nemerse]

    def _atelier(self, t):
        """Simulările: cererile noi pleacă la motor, rezultatele gata mută ideile; la zece minute, ce a refăcut sau a oprit motorul singur."""
        spune = lambda text: self._anunta(text, t)
        atelierul.trimite(self.baza, t, self.jurnal)
        atelierul.aduna(self.baza, t, spune, self.jurnal)
        if not 0 <= t - self.refaceri_la < 600:
            self.refaceri_la = t
            atelierul.urmareste(self.baza, t, spune, self.jurnal)
        if atelierul.gata(self.data, self.rad):
            atelierul.reia_rezerva(self.baza, t, self.jurnal)

    def _rezerva(self, t):
        """Ce s-a oprit și începe să iasă pe plus se trezește singur: laboratorul lunar (citit la zece minute) și umbrele din contul curajos."""
        if not 0 <= t - self.lab_la < 600:
            from ..company.lucrari import radacina
            self.lab, self.lab_la = citeste_json(radacina() / "laborator" / "stare.json"), t
        with self.baza:
            for text in rezerva.verifica(self.baza, t, self.lab, S_._d(self.F.get("curajos"))):
                self._anunta(text, t)

    def _noutati(self, t):
        c, v, n = S_._d(self.F.get("curajos")), self.baza.ia("vazut", {}), {}
        cap = S_.conduce(c)
        if self.L.viata is not None:
            n["viata"] = self.L.viata
            if isinstance(v.get("viata"), int) and self.L.viata > v["viata"]:
                x = next((q for q in reversed(S_._l(c.get("vieti"))) if q.get("nr") == self.L.viata - 1), {})
                self._anunta(f"Viața {self.L.viata - 1} a contului curajos s-a încheiat; a început viața {self.L.viata}. {curata(x.get('motiv'), 400)}", t)
                H.lectie(self.baza, x.get("lectie"), "aplicatia", t)
        if cap:
            n["creier"], n["creier_la"] = v.get("creier"), v.get("creier_la", 0)
            if cap[0] != v.get("creier") and (v.get("creier") is None or t - n["creier_la"] > 6 * ORA):
                n["creier"], n["creier_la"] = cap[0], t
                if v.get("creier"):
                    self._anunta("Plasa mare din contul curajos nu mai deschide nimic: pe viu a pierdut. Creierele ei se antrenează mai departe pe hârtie." if cap[0] == S_.NIMENI else f"{cap[1]} conduce acum plasa mare din contul curajos.", t)
        if {**v, **n} != v:
            self.baza.seteaza("vazut", {**v, **n}, t=t)

    def _anunta(self, text, t):
        self.baza.mesaj("aplicatia", vorba(text, 700), "raspuns", t)
        self.murdar = True

    # ---------- cutia coordonatorului ----------
    def _cutia(self, t):
        """`cutie/*.json`: aceeași formă ca răspunsul lui Claude, aceeași verificare, cine = orchestrator. Fiecare fișier se aplică o singură dată, și după o cădere între scriere și mutare.
        Unul care nu se poate aplica trece în `gresite/`, cu motivul alături, și nu îi ține în loc pe ceilalți."""
        c = self.dosar / "cutie"
        for f in sorted(c.glob("*.json"))[:20]:
            try:
                x = f.lstat()
                varsta = time.time() - x.st_mtime
                if f.is_symlink() or not f.is_file() or x.st_size > 256_000:
                    self._gresit(f, "nu e un fișier obișnuit sau trece de 256 KB")
                    continue
                if 0 <= varsta < 1:
                    continue                                 # poate se mai scrie
                b = f.read_bytes()
                amp = hashlib.sha256(f"{f.name}|{x.st_mtime_ns}|".encode() + b).hexdigest()
                if not self.baza.una("SELECT 1 FROM cutie WHERE amprenta=?", amp):
                    try:
                        d = json.loads(b.decode("utf-8-sig"))
                    except (ValueError, RecursionError):
                        if 0 <= varsta <= 30:
                            continue                         # poate se mai scrie
                        raise
                    d = {"hotarari": d} if isinstance(d, list) else {"hotarari": [d]} if isinstance(d, dict) and "ce" in d else d
                    if not isinstance(d, dict):
                        raise ValueError("nu e un dicționar")
                    la = [i for i in (d.get("la") if isinstance(d.get("la"), list) else []) if H.numar_de_rand(i)][:50]
                    self.L = S_.lume(self.F, self.engine)
                    with self.baza:
                        self.baza.pune("INSERT INTO cutie (amprenta, t, fisier) VALUES (?,?,?)", amp, t, f.name[:120])
                        r = H.primeste(self.baza, self.L, d, "orchestrator", t, None, la, 10)
                        if r["raspuns"]:
                            self.baza.seteaza("explicat", 0, t=t)
                    self.murdar = True
                    self.jurnal(f"cutie {f.name}: " + self._pe_scurt(r))
                self._muta(f, "facute")
                self._reluari.pop(f.name, None)
            except (OSError, sqlite3.Error) as e:            # fișierul e prins de altcineva sau baza e ocupată: se reia, dar nu la nesfârșit
                n = self._reluari[f.name] = self._reluari.get(f.name, 0) + 1
                self._o_data("cutie" + f.name, f"cutie {f.name}: {type(e).__name__}, reiau")
                if n >= 40:
                    self._gresit(f, f"nu s-a putut aplica nici după {cate(n, 'o încercare', 'încercări')}: {type(e).__name__}: {e}")
            except Exception as e:  # noqa: BLE001 — orice altceva: de vină e fișierul; nimic din el nu s-a aplicat
                self._gresit(f, f"nu se poate citi: {type(e).__name__}: {e}")

    def _muta(self, f: Path, unde) -> Path:
        d = f.parent / unde
        d.mkdir(exist_ok=True)
        g = d / f.name
        g = g if not g.exists() else d / f"{f.stem}_{time.time_ns()}{f.suffix}"
        os.replace(f, g)
        return g

    def _gresit(self, f: Path, motiv):
        """Mută fișierul în `gresite/` și lasă lângă el motivul (`nume.json.motiv.txt`)."""
        motiv = ascunde(motiv, 300)
        self._o_data(f"gresit{f.name}{motiv}", f"cutie {f.name}: neaplicat, trece la greșite ({motiv})")
        try:
            g = self._muta(f, "gresite")
            g.with_name(g.name + ".motiv.txt").write_text(motiv + "\n", encoding="utf-8")
            self._reluari.pop(f.name, None)
        except OSError as e:
            self._o_data("mut" + f.name, f"cutie {f.name}: nu se poate muta ({type(e).__name__})")

    @staticmethod
    def _pe_scurt(r) -> str:
        return "; ".join([f"{h['ce']} → {h['stare']}{': ' + h['motiv'] if h['motiv'] else ''}" for h in r["hotarari"]] + r["note"] + (["răspuns scris"] if r["raspuns"] else [])) or "nimic de schimbat"

    # ---------- conectarea ----------
    def _conectarea(self, S, t):
        """Când întrebăm programul dacă e conectat: la pornire, des cât timp Cosmin e în fereastra de conectare, rar în rest. Se face într-un fir separat."""
        if self.verifica or self.lucreaza or not S["claude_pornit"]:
            return
        gata, veghe, varsta = self.conect["fel"] == "gata", t < self.veghe_pana, t - self.conect["la"]
        if varsta >= ((20 if veghe else 6 * ORA) if gata else 6 if veghe else 60 if t - self.vazut_la < 120 else 900) or varsta < 0:
            self._verifica()

    def _verifica(self) -> threading.Thread:
        f = self.verifica = threading.Thread(target=self.vezi_conectarea, daemon=True, name="dirijor-conectare")
        f.start()
        return f

    def vezi_conectarea(self):
        try:
            self._conect(self.punte.starea(True))
        except Exception as e:  # noqa: BLE001
            self._o_data("conectare", f"verificarea conectării: {type(e).__name__}")
            self._conect({"fel": "eroare", "expira": None})
        finally:
            if self.verifica is threading.current_thread():
                self.verifica = None
            self.semnal.set()

    def _conect(self, s):
        t, v = self.ceas(), self.conect
        n = self.conect = {"fel": s["fel"], "expira": s.get("expira"), "plan": s.get("plan"), "la": t}
        if (n["fel"], n["expira"]) != (v["fel"], v["expira"]):
            self.baza.seteaza("conect", n["fel"], t=t)
            self.baza.seteaza("conect_expira", n["expira"], t=t)
        if n["fel"] != v["fel"]:
            self.jurnal(f"conectare: {v['fel']} → {n['fel']}")
            if n["fel"] == "gata":
                self.baza.seteaza("explicat", 0, t=t)
        if n["fel"] == "gata" and (v["fel"] != "gata" or v["la"] and (n["expira"], n["plan"]) != (v["expira"], v["plan"])):
            self.necaz, self.caderi, self.veghe_pana = None, 0, 0.0                        # conectare nouă, poate cu alt cont sau alt abonament: ce nu mergea înainte nu mai contează
        self.murdar = True

    # ---------- când se cheamă Claude ----------
    def _azi(self, t, gandiri=False) -> int:
        """Apelurile de azi care au consumat ceva din abonament, cu tot cu cele întrerupte (nu se știe cât au consumat); `gandiri` = fără cele la care a răspuns în discuție."""
        return self.baza.una("SELECT COUNT(*) FROM apeluri WHERE (consumat=1 OR rezultat IS NULL) AND t>=?" + (" AND fel!='mesaj'" if gandiri else ""), inceputul_zilei(t)) or 0

    def _des_acum(self, t) -> bool:
        """Primele zile: aplicația e nouă, iar fiecare jumătate de oră arată ceva ce nu s-a mai văzut."""
        u = self.baza.una("SELECT MIN(t) FROM apeluri WHERE rezultat='raspuns'")
        return u is None or t - u < ZILE_DESE * ZI

    @staticmethod
    def _pasul(S, des=False) -> tuple[int, float]:
        """(câte gândiri programate încap într-o zi, la câte secunde cel mai des)."""
        n, pas, ziua = S["apeluri_max"], RITM_DES_S if des else RITM_S, (ORE_DESE[1] - ORE_DESE[0]) * ORA if des else ZI
        return n - n // REZERVA, pas if n <= IMPLICIT["apeluri_max"] else max(RITM_MINIM_S, min(pas, ziua / n))

    @staticmethod
    def _fereastra(t, des) -> tuple[float, float]:
        """Intervalul de azi în care gândește: ziua întreagă, sau numai orele dese."""
        a, b = inceputul_zilei(t), miezul_noptii(t)
        return (a + ORE_DESE[0] * ORA, a + ORE_DESE[1] * ORA) if des else (a, b)

    def urmatorul(self, S, t) -> float | None:
        """Clipa gândirii programate: la cel puțin un pas după ultimul apel, rărită singură ca apelurile zilei să ajungă până la capătul ei. None cât timp contul curajos nu merge;
        dacă l-a oprit chiar Claude (nu Cosmin), se uită mai departe la trei ore, altfel nu l-ar mai porni nimeni."""
        oprit = self._oprit_de_claude(S)
        if not oprit and (self.L.curajos_stare != "merge" or not 0 <= t - self.L.curajos_la < 600):
            return None
        des = self._des_acum(t)
        (incap, pas), (a, b) = self._pasul(S, des), self._fereastra(t, des)
        ramase, maine = incap - self._azi(t), self._fereastra(miezul_noptii(t) + 1, des)[0]
        if ramase <= 0 or t >= b:
            return maine + (0 if des else 60)
        u = self.baza.una("SELECT MAX(t) FROM apeluri")
        x = t if u is None else u + max(3 * RITM_S if oprit else pas, (b - max(u, a)) / (ramase + 1))
        pornit = nr(S_._d(self.F.get("curajos")).get("pornit_la"))
        if pornit is not None and 0 <= t - pornit < INCALZIRE_S and u is not None and t - u < ZI / 2:      # nu la nesfârșit: un cont care tot repornește trebuie și el văzut
            x = max(x, pornit + INCALZIRE_S)
        return max(x, a) if x < b else maine

    def _oprit_de_claude(self, S) -> bool:
        return not S["curajos_pornit"] and "curajos_pornit" not in self.baza.fixate()

    def _ce_urmeaza(self, S, t):
        """(felul, mesajele, ideile) apelului de făcut acum, sau None."""
        m = [r["id"] for r in self.baza.randuri("SELECT id FROM mesaje WHERE cine='cosmin' AND stare='trimis' ORDER BY id")]
        i = [r["id"] for r in self.baza.randuri("SELECT id FROM idei WHERE cine='cosmin' AND vazuta=0 AND stare='noua' ORDER BY id")]
        if self._azi(t) >= PLAFON_ZI:
            return None
        if m or i:
            return "mesaj", m, i
        if self.cerut:
            return "cerut", [], []
        if not self.baza.una("SELECT 1 FROM apeluri WHERE rezultat='raspuns' LIMIT 1"):
            return "prima", [], []
        u = self.baza.una("SELECT MAX(t) FROM apeluri") or 0
        if t - u >= RITM_MINIM_S and self._azi(t) < self._pasul(S)[0]:      # la orice oră, în afara programului
            if self._cadere(t):
                return "cadere", [], []
            if any(not x["spus"] for x in self._despre_nemerse(t)):
                return "gandire", [], []                     # ceva pornit nu merge și încă nu a spus-o: merită un apel chiar când contul curajos stă
        u = self.urmatorul(S, t)
        return ("gandire", [], []) if u is not None and t >= u and (self._oprit_de_claude(S) or atelierul.noi(self.baza) or S_.semn(self.F, self.baza) != self.baza.ia("semn")) else None

    def _cadere(self, t) -> float | None:
        """Cât a pierdut contul curajos de la ultima gândire, dacă e mult; None = nimic neobișnuit."""
        u = self.baza.una("SELECT MAX(t) FROM apeluri WHERE rezultat='raspuns'")
        x = urme.urma(self.baza, u) if u and self.L.valoare is not None and 0 <= t - self.L.curajos_la < 600 else None
        if x is None or abs(x[0] - u) > 2 * urme.PAS_S or x[1]["v"] != self.L.viata:
            return None
        d = x[1]["val"] - self.L.valoare
        return d if d > CADERE * x[1]["val"] else None

    def _apeleaza(self, S, t):
        if self.lucreaza:
            if not S["claude_pornit"]:
                self.punte.opreste()
            return
        if not S["claude_pornit"] or self.conect["fel"] != "gata" or self.necaz and t < self.necaz["pana_la"]:
            self._explica(S, t)
            return
        ce = self._ce_urmeaza(S, t)
        if ce is None:
            return
        self.lucreaza, self.cerut = ce[0], False
        try:
            for m in ce[1]:
                self.baza.pune("UPDATE mesaje SET stare='gandeste', incercari=incercari+1 WHERE id=?", m)      # se numără dinainte: și o cădere a aplicației în mijlocul apelului e o încercare
            self.murdar = True
            self.fir = threading.Thread(target=self._apel, args=ce, daemon=True, name="dirijor-apel")
            self.fir.start()
        except Exception:                                    # firul nu a pornit: nu rămâne „gândește” pentru totdeauna
            self.lucreaza = None
            self.baza.pune("UPDATE mesaje SET stare='trimis' WHERE stare='gandeste'")
            raise

    def _explica(self, S, t):
        """Un mesaj al lui Cosmin care nu poate primi curând răspuns: i se spune de ce, cel mult o dată pe zi, nu la fiecare mesaj."""
        if self.conect["la"] == 0.0 and S["claude_pornit"] or self.necaz and self.conect["fel"] == "gata" and self.necaz["pana_la"] - t < 600:
            return
        u = self.baza.una("SELECT MAX(t) FROM mesaje WHERE cine='cosmin' AND stare='trimis'")
        spus = self.baza.ia("explicat", 0)
        if u is None or u <= spus or t - spus < ZI:
            return
        with self.baza:
            self._anunta(PASTRAT.format(motiv=self.claude(S, t)["text"]), t)
            self.baza.seteaza("explicat", t, t=t)

    def _apel(self, fel, mesaje, idei):
        """Un apel întreg, în firul lui: verificarea contului, raportul, întrebarea, aplicarea răspunsului."""
        r = None
        try:
            s = self.punte.starea()                          # înainte de fiecare apel: numai abonamentul, niciodată o cheie
            self._conect(s)
            if s["fel"] != "gata":
                self._nu_e_vina(mesaje)
                return
            t = self.ceas()
            F = S_.citeste(self.data)
            L = S_.lume(F, self.engine)
            singur = self.baza.una("SELECT COUNT(*) FROM mesaje m JOIN apeluri a ON m.apel=a.id WHERE m.cine='claude' AND a.fel='gandire' AND m.t>=?", inceputul_zilei(t)) or 0
            sim = atelierul.noi(self.baza)
            nemerse, poate = self._despre_nemerse(t), atelierul.gata(self.data, self.rad)
            proba = poate and fel in ("gandire", "cerut") and atelierul.e_loc(self.baza, t)      # fără nimic de hotărât, să ceară o simulare nouă
            tranz = self._plasa("tabelul piețelor", trader.capitole, F, self.baza, self.engine, self.data, t) or ""      # gol cât timp jucătorul lui nu merge: atunci nici nu i se cer tranzacții
            lectie = bool(tranz) and (nr((self.baza.ia("lectie_refuzata") or {}).get("la")) or 0) < inceputul_zilei(t)
            capitol = ""
            if lectie:                                       # elevul răspunde primul, din aceleași cifre
                self._plasa("elevul", self.elev.intreaba, t)
                capitol = self._plasa("elevul", self.elev.capitol, t) or ""
            intreb = lambda cu: S_.raport(F, L, self.baza, self.engine, t, fel, mesaje, idei, singur, nemerse=nemerse, pierdut=self._cadere(t) if fel == "cadere" else None, proba=proba, tranzactii=tranz + (capitol if cu else ""), lectie=cu)
            id_ = self.baza.pune("INSERT INTO apeluri (t, fel) VALUES (?,?)", t, fel)
            for cu in (True, False) if lectie else (False,):
                q = intreb(cu)
                self._plasa("ultima întrebare", scrie_atomic, self.dosar / "intrebare.txt", q.encode("utf-8"))      # ce a văzut și ce a răspuns la ultima gândire: numai pe calculatorul acesta, pentru coordonator
                r = self.punte.intreaba(rol.scrie(self.dosar, poate, bool(tranz), cu), q, H.schema(poate, bool(tranz), cu), timp_max=TIMP_MAX_S)
                if r["fel"] != "refuz" or not cu:
                    break
                self.elev.pe_ecran = None
                self.baza.seteaza("lectie_refuzata", {"la": t}, t=t)      # la un refuz se cere mai puțin, nu altui model: lecția se lasă deoparte până mâine
                self.jurnal("cererea a fost refuzată de filtru; cer din nou fără lecția elevului, iar lecția o las pentru mâine")
            if r["fel"] == "raspuns":                        # un apel fără răspuns nu îl șterge pe cel bun; de ce nu a mers scrie în jurnal
                self._plasa("ultimul răspuns", scrie_atomic, self.dosar / "raspuns.json", {"apel": id_, "t": round(t), "fel": fel, "model": r["model"], "raspuns": r["date"]})
            self.incheie(id_, fel, mesaje, idei, r, singur, sim, nemerse, proba)
        except Exception as e:  # noqa: BLE001 — o eroare aici lasă mesajele la loc și motorul neatins
            self.jurnal(f"apelul nu s-a încheiat: {type(e).__name__}: {ascunde(str(e), 200)}")
            self._pauza("eroare", None)
            self._plasa("încercări", self._renunta, idei, self.ceas())
        finally:
            for m in mesaje:
                self.baza.pune("UPDATE mesaje SET stare='trimis' WHERE id=? AND stare='gandeste'", m)
            self.lucreaza, self.murdar = None, True
            self.semnal.set()

    def incheie(self, id_, fel, mesaje, idei, r, singur=0, sim=(), nemerse=(), proba=False):
        """Răspunsul se aplică într-o singură tranzacție; un eșec lasă totul cum era și pune o pauză."""
        t = self.ceas()
        if r["fel"] == "raspuns":
            d = dict(r["date"])
            d.pop("cine", None)
            if fel == "gandire" and singur >= SCRISE_SINGUR_MAX:
                d["raspuns"] = ""
            if (mesaje or idei or fel != "gandire") and not curata(d.get("raspuns"), 10):
                d["raspuns"] = curata(d.get("bilant"), 600) or "Am citit. Nu am nimic de schimbat acum."
            F = S_.citeste(self.data)
            L = S_.lume(F, self.engine)
            try:
                with self.baza:
                    x = H.primeste(self.baza, L, d, "claude", t, id_, mesaje)
            except Exception as e:  # noqa: BLE001 — ceva neprevăzut în hotărâri, idei sau lecții: Cosmin primește oricum răspunsul
                self.jurnal(f"{fel}: numai răspunsul, restul nu s-a putut aplica ({type(e).__name__}: {ascunde(str(e), 200)})")
                with self.baza:
                    x = H.primeste(self.baza, L, {"raspuns": d.get("raspuns")}, "claude", t, id_, mesaje)
            x["note"] += self._plasa("tranzacțiile lui Claude", trader.primeste, self.baza, self.data, d, t) or []
            x["note"] += [y for y in [self._plasa("elevul", self.elev.lectia, d.get("lectia"), t)] if y]
            self.tranzactii_de_scris = not self._plasa("tranzacțiile lui Claude", trader.scrie, self.baza, self.dosar, t)      # pe loc: peste zece minute nu mai e bună
            with self.baza:
                atelierul.vazute(self.baza, sim)
                if proba:                                    # i s-a cerut o simulare dacă nu are ce hotărî; „nimic de schimbat” și atunci se numără și i se spune data viitoare
                    self.baza.seteaza("fara_proba", 0 if any(y["tip"] == "simulare" or y["stare"] in ("aplicata", "asteapta") for y in x["hotarari"]) else (self.baza.ia("fara_proba") or 0) + 1, t=t)
                if any(not y["spus"] for y in nemerse) or not nemerse:      # „spus” ține o zi de la clipa în care a fost nou, nu se prelungește cu fiecare apel
                    self.baza.seteaza("nu_merge_spus", {"ce": [y["id"] for y in nemerse], "la": t}, t=t)
                for i in idei:
                    self.baza.pune("UPDATE idei SET vazuta=1 WHERE id=?", i)
                self.baza.pune("UPDATE apeluri SET rezultat=?, consumat=1, model=?, durata_s=?, cost_estimat_usd=?, intrare=?, iesire=?, nota=? WHERE id=?", "raspuns", r["model"], r["durata_s"], r["cost"], r["intrare"], r["iesire"],
                               self._pe_scurt(x)[:1000], id_)
                if b := vorba(d.get("bilant"), 900):
                    self.baza.seteaza("bilant", b, t=t)
                    self.baza.seteaza("bilanturi", [*(self.baza.ia("bilanturi") or [])[-5:], {"t": t, "text": b}], t=t)
                self.baza.seteaza("semn", S_.semn(F, self.baza), t=t)
                self.baza.seteaza("explicat", 0, t=t)
            self.necaz, self.caderi = None, 0
            self.jurnal(f"{fel}: " + self._pe_scurt(x))
            return
        if r["fel"] not in ("raspuns_gresit", "timp", "eroare", "refuz"):
            self._nu_e_vina(mesaje)
        self.baza.pune("UPDATE apeluri SET rezultat=?, consumat=?, model=?, durata_s=?, cost_estimat_usd=?, intrare=?, iesire=?, nota=? WHERE id=?", r["fel"], int(r["consumat"]), r["model"], r["durata_s"], r["cost"], r["intrare"],
                       r["iesire"], r["detaliu"][:400], id_)
        if r["fel"] in ("oprit", "ocupat"):
            return
        if r["fel"] in ("neinstalat", "neconectat"):
            s = self.punte.starea(True) if r["fel"] == "neconectat" else r
            if s["fel"] != "gata":
                self._conect({"fel": s["fel"], "expira": None})
                return
            r = {**r, "fel": "respins"}                      # programul se știe conectat, dar Claude nu îi mai primește conectarea (parola schimbată, cont închis)
        self._pauza(r["fel"], r["reia_la"])
        if r["fel"] in ("raspuns_gresit", "timp", "eroare", "refuz"):
            self._renunta(idei, t)

    def _nu_e_vina(self, mesaje):
        """Fără net, la limită, oprit de Cosmin: apelul nu se pune la socoteala mesajului."""
        for m in mesaje:
            self.baza.pune("UPDATE mesaje SET incercari=MAX(0,incercari-1) WHERE id=?", m)

    def _renunta(self, idei, t):
        """Același mesaj nu se reîncearcă la nesfârșit: după trei apeluri din care nu a ieșit nimic, i se spune."""
        with self.baza:
            if self.baza.una("SELECT 1 FROM mesaje WHERE stare='gandeste' AND incercari>=3 LIMIT 1"):
                self.baza.pune("UPDATE mesaje SET stare='eroare' WHERE stare='gandeste' AND incercari>=3")
                self._anunta("Am încercat de trei ori și Claude nu a dat un răspuns pe care să-l pot citi. Scrie-mi din nou, mai scurt sau altfel.", t)
        for i in idei if self.caderi >= 3 else ():
            self.baza.pune("UPDATE idei SET vazuta=1 WHERE id=?", i)                                              # rămâne pe listă; o vede la gândirea următoare

    def _pauza(self, fel, reia_la):
        t = self.ceas()
        self.caderi += 1
        p = PAUZE_S[min(self.caderi, len(PAUZE_S)) - 1]
        revine = t + {"limita": max(1800, p), "credit": 6 * ORA, "fara_acces": 6 * ORA, "vechi": 6 * ORA, "respins": ORA, "refuz": ORA}.get(fel, p)
        if fel in ("limita", "credit") and reia_la and t < reia_la < t + (9 if fel == "limita" else 40) * ZI:
            revine = reia_la + 90
        self.necaz = {"fel": fel, "la": t, "revine_la": revine, "pana_la": min(revine, t + 6 * ORA)}      # la o limită lungă se încearcă și mai devreme: abonamentul se poate schimba, iar o încercare refuzată nu consumă nimic
        self.murdar = True

    # ---------- comenzile din pagină ----------
    def comanda(self, d: dict) -> bytes:
        """O comandă a lui Cosmin. Întoarce starea întreagă (ca la GET) sau ridică Refuz."""
        if not self.pornit:
            raise Refuz(409, "Dirijorul e oprit.")
        t, tip = self.ceas(), d.get("tip")
        try:
            if tip == "mesaj":
                self._mesaj(d.get("text"), t)
            elif tip == "idee":
                text = self._text(d.get("text"))
                if not H.idee(self.baza, None, text, "cosmin", t):
                    raise Refuz(409, "Ideea asta e deja pe listă.")
                self._din_nou()
            elif tip == "idee_stare":
                H.idee_stare(self.baza, d.get("id"), d.get("stare"), d.get("motiv"), "cosmin", t)
            elif tip == "setare":
                H.setare(self.baza, self.L, d.get("cheie"), d.get("valoare"), t)
                if d.get("cheie") == "claude_pornit":
                    self._comutat(d.get("valoare"))
            elif tip == "elibereaza":
                H.elibereaza(self.baza, d.get("cheie") if isinstance(d.get("cheie"), str) else "", t)
            elif tip == "claude":
                self._claude_cere(d.get("ce"), t)
            elif tip == "rezerva" and d.get("ce") == "trezeste":
                H.aplica(self.baza, self.L, [{"ce": "rezerva.trezeste", "valoare": d.get("id")}], "cosmin", t)
            elif tip == "curajos" and d.get("ce") == "viata_noua":
                H.aplica(self.baza, self.L, [{"ce": "curajos.viata_noua", "valoare": True}], "cosmin", t)
            else:
                raise Refuz(400, "Comandă necunoscută.")
        except H.Respins as e:
            raise Refuz(400, str(e)) from None
        self._plasa("comenzi", self.comenzi, t)
        self.murdar = True
        self.semnal.set()
        return self.publica(t, True)

    @staticmethod
    def _text(x) -> str:
        if not isinstance(x, str) or not x.strip():
            raise Refuz(400, "Scrie ceva întâi.")
        if len(x) > 4000:
            raise Refuz(400, "Textul e prea lung: cel mult 4.000 de semne.")
        if pare_secret(x):
            raise Refuz(400, "Pare să fie o parolă sau o cheie, așa că nu am păstrat textul. La Claude te conectezi numai în fereastra oficială; aici nu scrie parole.")
        x = curata(x, 4000, True)
        if not x:
            raise Refuz(400, "Scrie ceva întâi.")
        return x

    def _mesaj(self, x, t):
        x = self._text(x)
        if self.baza.una("SELECT 1 FROM mesaje WHERE cine='cosmin' AND text=? AND t>? AND stare IN ('trimis','gandeste')", x, t - 15):
            return                                           # butonul apăsat de două ori
        if (self.baza.una("SELECT COUNT(*) FROM mesaje WHERE cine='cosmin' AND stare='trimis'") or 0) >= 30:
            raise Refuz(429, "Sunt deja 30 de mesaje care așteaptă răspuns.")
        self.baza.mesaj("cosmin", x, "trimis", t)
        self._din_nou()

    def _din_nou(self):
        """Cosmin a scris ceva: o pauză după o cădere trecătoare nu îl face să aștepte."""
        if self.necaz and self.necaz["fel"] in ("fara_internet", "server", "timp", "eroare", "raspuns_gresit") and self.ceas() - self.necaz["la"] > 15:
            self.necaz["pana_la"] = 0

    def _comutat(self, pornit):
        self.baza.seteaza("explicat", 0, t=self.ceas())
        if not pornit:
            self.cerut = False
            self.punte.opreste()

    def _claude_cere(self, ce, t):
        S = self.baza.setari()
        if ce in ("porneste", "opreste"):
            H.setare(self.baza, self.L, "claude_pornit", ce == "porneste", t)
            self._comutat(ce == "porneste")
        elif ce == "verifica":
            self._verifica().join(VERIFICA_S)
            self.necaz = None
        elif ce == "gandeste_acum":
            if self.lucreaza:
                raise Refuz(409, "Claude gândește deja.")
            c = self.claude(S, t)
            if c["stare"] != "gata" and not (self.conect["fel"] == "gata" and self.necaz and self.necaz["fel"] != "limita" and S["claude_pornit"]):
                raise Refuz(409, c["text"])
            self.cerut, self.necaz = True, None
        elif ce == "conecteaza":
            self._deschide(t)
        else:
            raise Refuz(400, "Comandă necunoscută.")

    def _deschide(self, t):
        """Fereastra de conectare: fișierul nostru .bat, la vedere, ca la dublu click. Numai pe Windows și numai când o cere Cosmin; nimic din cerere nu ajunge în ea."""
        f = self.rad / "Conecteaza_Claude.bat"
        if not NT:
            raise Refuz(409, "Fereastra de conectare se deschide numai pe calculatorul cu Windows.")
        if not f.is_file():
            raise Refuz(409, "Lipsește fișierul Conecteaza_Claude.bat din dosarul aplicației.")
        if 0 <= t - self.deschis_la < 15:
            return
        try:
            os.startfile(str(f))                             # exact ce face „start”
        except OSError as e:
            self.jurnal(f"fereastra de conectare nu s-a deschis: {type(e).__name__}")
            raise Refuz(409, "Fereastra nu s-a deschis. Deschide tu fișierul Conecteaza_Claude.bat din dosarul aplicației, cu dublu click.") from None
        self.deschis_la, self.veghe_pana = t, t + 20 * 60
        self.jurnal("fereastra de conectare deschisă")

    # ---------- ce se scrie și ce se arată ----------
    def comenzi(self, t):
        """La fiecare schimbare (și când pagina se deschide sau se închide, dacă antrenarea depinde de ea), iar altfel o verificare la 30 de secunde: fișierul lipsă sau rămas în urmă se scrie din nou."""
        with self.lacat:
            S = self.baza.setari()
            n = (S["nr"], e_voie(S["creiere_pornit"], S["antrenare_cand"], t))
            if n == self._nr_scris and 0 <= t - self.comenzi_la < 30:
                return
            if H.scrie_comenzi(self.baza, self.dosar, t, citeste_json(self.dosar / "comenzi.json")):
                self._nr_scris, self.comenzi_la = n, t
            else:
                self._o_data("comenzi", "comenzi.json e ținut de altcineva; reiau")

    def claude(self, S, t) -> dict:
        """Starea lui Claude, cu propoziția ei."""
        n, fel, cand = self.necaz if self.necaz and t < self.necaz["pana_la"] else None, self.conect["fel"], ""
        if n:
            o = ora(n["revine_la"], t)
            cand = f"la {o}" if len(o) == 5 else f"pe {o}"
        u = self.urmatorul(S, t) if S["claude_pornit"] and fel == "gata" else None
        if not self.pornit:
            st, tx = "oprit", "Dirijorul e oprit."
        elif not S["claude_pornit"]:
            st, tx = "oprit", "L-ai oprit pe Claude. Îl pornești din butonul lui."
        elif self.lucreaza:
            st, tx = "gandeste", {"mesaj": "Claude citește starea aplicației și îți scrie răspunsul.", "prima": "Claude tocmai s-a conectat și se uită prin aplicație."}.get(self.lucreaza, "Claude se uită la cont și hotărăște ce e de făcut.")
        elif fel is None:
            st, tx = "neconectat", "Verific dacă Claude e conectat."
        elif fel != "gata":
            st, tx = ("eroare", TEXTE["eroare_stare"]) if fel == "eroare" else ("neinstalat" if fel == "neinstalat" else "neconectat", TEXTE[fel])
        elif n:
            st, tx = {"limita": "limita", "credit": "limita", "respins": "neconectat", "fara_acces": "neconectat"}.get(n["fel"], "eroare"), TEXTE.get(n["fel"], TEXTE["eroare"]).replace("{cand}", cand)
        elif self._azi(t) >= PLAFON_ZI:
            st, tx = "limita", f"Azi s-au făcut deja {PLAFON_ZI} de apeluri; continui după miezul nopții."
        else:
            st, tx = "gata", "Claude e conectat cu abonamentul tău. " + (f"Se uită singur la cont {self._cat_de_des(S, t)}." if u is not None else "Îți răspunde aici; la cont se uită singur când pornește contul curajos.")
        if t < self.veghe_pana and fel and (st in ("neinstalat", "neconectat") or st == fel == "eroare"):
            tx = "S-a deschis o fereastră: urmează pașii din ea. Când ești conectat, aici se schimbă singur."
        x = self.conect.get("expira") if fel == "gata" else None
        if x and st in ("gata", "limita") and x - t < 7 * ZI:
            tx += f" Conectarea expiră pe {ora(x, t).split(',')[0]}: apasă „Conectează” înainte." if x > t + ZI else " Conectarea expiră azi: apasă „Conectează”."
        l = self.baza.rand("SELECT t, model FROM apeluri WHERE rezultat='raspuns' ORDER BY id DESC LIMIT 1") or {}
        de_ce = self.punte.de_ce_nu() if st == "gata" and l.get("model") not in (None, nume_model(MODELE[0])) else None
        if de_ce:
            tx += f" Răspunde {l['model']}: " + {"vechi": f"pentru {nume_model(MODELE[0])}, programul Claude de pe calculator trebuie adus la zi.", "limita": "limita Opus e atinsă deocamdată."}.get(de_ce, f"{nume_model(MODELE[0])} nu se poate folosi încă pe contul acesta.")
        return {"stare": st, "text": tx, "model": l.get("model"), "apeluri_azi": self._azi(t, True), "apeluri_max": S["apeluri_max"], "raspunsuri_azi": self._azi(t) - self._azi(t, True), "ultimul_la": _s(l.get("t")),
                "urmatorul_la": _s(n["revine_la"]) if n and st in ("limita", "eroare") else _s(u if u > t else (t // 300 + 1) * 300) if u is not None and st in ("gata", "gandeste") else None, "conectare_expira": _s(x)}

    def _cat_de_des(self, S, t) -> str:
        des = self._des_acum(t)
        (incap, pas), (a, b) = self._pasul(S, des), self._fereastra(t, des)
        p = max(pas, (b - a) / incap)
        cat = "de două ori pe oră" if 1500 <= p <= 2100 else "o dată pe oră" if 2700 <= p < 5400 else "o dată la " + durata(p if p >= 5400 else round(p / 300) * 300)
        return f"cam {cat}" + (f", între {ORE_DESE[0]} și {ORE_DESE[1]}" if des else "")

    def ecran(self, t) -> dict:
        """Exact forma din contract, plus: la hotărâri `gresit_daca` și `efect`, la setări `campion` și `ritm_ore`, la claude `raspunsuri_azi` (cele din discuție; `apeluri_azi` numără numai gândirile lui)."""
        B, S = self.baza, self.baza.setari()

        def efect(r):
            if r["cont_la"] is None or r["stare"] == "respinsa":
                return None
            g = r["masurat_la"] is not None
            v, vi, rep, la = (r["cont_dupa"], r["viata_dupa"], r["reper_dupa"], r["masurat_la"]) if g else (self.L.valoare, self.L.viata, self.L.reper, t)
            if v is None or vi != r["viata"]:
                return None
            return {"usd": round(v - r["cont_la"], 2), "ore": round((la - r["t"]) / ORA, 1), "batranul_usd": round(rep - r["reper_la"], 2) if rep is not None and r["reper_la"] is not None else None}

        def lista(unde, sql, f):
            """Un rând stricat lipsește de pe ecran; celelalte rămân."""
            return [y for y in (self._plasa(unde, f, r) for r in self._plasa(unde, B.randuri, sql) or ()) if y is not None]
        sim = self._plasa("atelier", atelierul.ale_ideilor, B) or {}
        cl = self._plasa("starea lui Claude", self.claude, S, t) or {"stare": "eroare", "text": TEXTE["eroare_stare"], "model": None, "apeluri_azi": None, "apeluri_max": S["apeluri_max"], "raspunsuri_azi": None, "ultimul_la": None, "urmatorul_la": None, "conectare_expira": None}
        return {"versiune": 1, "scris_la": _s(t), "simulare": True, "claude": cl, "tinta": S_.tinta(self.F.get("curajos"), t),
                "setari": {**{k: S[k] for k in ("indrazneala", "piete_favorite", "piete_oprite", "putere", "surse", "curajos_pornit", "creiere_pornit", "claude_pornit", "apeluri_max", "campion", "ritm_ore")}, "antrenare_cand": S["antrenare_cand"] if S["creiere_pornit"] else "nu", "fixate": B.fixate()},
                "antrenarea": {"voie": e_voie(S["creiere_pornit"], S["antrenare_cand"], t)},
                "discutie": lista("discuție", "SELECT * FROM mesaje ORDER BY id DESC LIMIT 60", lambda r: {"id": r["id"], "t": _s(r["t"]), "cine": r["cine"], "text": r["text"], "stare": r["stare"]})[::-1],
                "hotarari": lista("hotărâri", "SELECT * FROM hotarari ORDER BY id DESC LIMIT 60",
                                  lambda r: {"id": r["id"], "t": _s(r["t"]), "cine": r["cine"], "ce": r["ce"], "de_ce": r["de_ce"], "stare": r["stare"], "motiv": r["motiv"], "gresit_daca": r["gresit_daca"], "efect": self._plasa("efectul hotărârilor", efect, r)}),
                "idei": lista("idei", "SELECT * FROM idei WHERE stare!='rezolvata' ORDER BY stare IN ('cont','rezerva','respinsa'), id DESC LIMIT 60",
                              lambda r: {"id": r["id"], "t": _s(r["t"]), "cine": r["cine"], "titlu": r["titlu"], "text": r["text"], "stare": r["stare"], "motiv": r["motiv"], "schimbat_la": _s(r["schimbat_la"]), "simulare": sim.get(r["id"])}),
                "nu_merge": [{"id": x["id"], "nume": x["nume"], "text": f"{x['nume']} {x['ce']}.", "de_la": _s(x["de_la"])} for x in self.nemerse],
                "elev": self._plasa("elevul", self.elev.ecran, t), "rezerva": self._plasa("rezerva", rezerva.lista, B) or [], "atelier": self._plasa("atelier", atelierul.starea, B, t),
                "lectii": lista("lecții", "SELECT * FROM lectii ORDER BY id DESC LIMIT 40", lambda r: {"id": r["id"], "t": _s(r["t"]), "cine": r["cine"], "text": r["text"]})}

    def publica(self, t, acum=False) -> bytes:
        """Face starea pentru ecran (în memorie) și o scrie în `stare.json`: la schimbare, altfel la 30 de secunde."""
        with self.lacat:
            if acum or self.murdar or not self.corp or t < self.publicat_la or t - self.publicat_la >= (2 if t - self.vazut_la < 60 else 15):
                self.murdar = False
                d = self.ecran(t)
                self.corp, self.publicat_la = json.dumps(d, ensure_ascii=False, allow_nan=False).encode("utf-8"), t
                fara_ora = {k: v for k, v in d.items() if k != "scris_la"}
                if t - self.scris_la >= 30 or t < self.scris_la or fara_ora != self._ultim_fisier and (acum or t - self.scris_la >= 2):
                    if scrie_atomic(self.dosar / "stare.json", self.corp, 4):
                        self.scris_la, self._ultim_fisier = t, fara_ora
                elif fara_ora != self._ultim_fisier:
                    self.murdar = True                       # se scrie la pasul următor
            return self.corp

    def vezi(self) -> bytes:
        """GET: numai din memorie."""
        self.vazut_la = self.ceas()
        return self.corp or self.publica(self.vazut_la, True)


def _s(x) -> int | None:
    return int(x) if nr(x) is not None else None
