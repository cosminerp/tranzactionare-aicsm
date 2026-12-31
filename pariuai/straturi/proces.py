"""Procesul straturilor: în fiecare minut strânge ce se știe, trece toate creierele prin toate piețele și scrie ce au spus. Un singur fir hotărăște și scrie; legăturile și umplerea trecutului au
firele lor și pun totul într-o coadă. Nicio cheie, niciun ordin, nicio dată trimisă în afară.

Minutul T (sfârșitul ultimului minut închis) se socotește la câteva secunde după el, ca lumânările să apuce să se încheie. Un minut pierdut (calculatorul a dormit) nu se inventează: se sare, iar
lumânările lui se cer din urmă."""
from __future__ import annotations

import json
import queue
import threading
import time
from collections import deque
from pathlib import Path

import numpy as np

from ..oracol.proces import memorie_mb
from ..oracol.unelte import cate, fereastra_pv, ora_ro
from . import citire, comun as K, ecran, lumanari as Lu, scor as Sc, texte as Te, trecere as Tr
from .bare_vii import BARA, CONTRACT, MIN, SPOT, Pastrare, decontari, pozitii, scara_spot
from .viu import Clipa, OracolViu, OrdineVii, cauta_piete
from .crestere.arhiva import Arhiva
from .crestere.paza import Paza

ASTEAPTA_S, CEL_MULT_S = 1.0, 4.5                            # minutul se socotește când au venit toate lumânările lui, dar nu mai târziu de atât. Pe stație (25.12): toate cele 182, la 1,5–4,2 s după minut
TARZIU_S = 45.0                                              # un minut nu se mai socotește dacă au trecut atâtea secunde: vine imediat următorul
GOL_MAX_MIN = 180                                            # o piață fără nicio tranzacție de atâta vreme nu mai primește lumânări goale: poate nu se mai tranzacționează
GOL_CERUT_MIN = 720
STARE_S, PASTREAZA_S = 20.0, 300.0


class Proces:
    def __init__(self, dosar, date=None, piete=None, ceas=time.time, net=None, urls=None, t1=None, simturi=None, legatura=None, hotarari=None, umple=True, noteaza=None):
        """`dosar` = date/straturi; `date` = dosarul `date` al aplicației. `urls` = (contracte, spot), numai pentru teste; `simturi` = {id: modul}, numai pentru teste."""
        self.d, self.ceas, self.oprire = Path(dosar), ceas, threading.Event()
        self.date = Path(date) if date else self.d.parent
        self.d.mkdir(parents=True, exist_ok=True)
        self.noteaza = noteaza or (lambda m: print(time.strftime("%Y-%m-%d %H:%M:%S"), m, flush=True))
        P = cauta_piete() if piete is None else piete
        ix = [i for i, p in enumerate(P) if not p.get("scoasa")]
        self.piete, self.index, self.M = [{**P[i], "spot": P[i].get("spot") if P[i].get("are_spot") else None} for i in ix], np.array(ix), len(ix)
        self.simboluri, self.clasa = [p["simbol"] for p in self.piete], K.clase(self.piete)
        self.jc, self.js = {}, {}                            # simbolul Binance -> piețele Kraken care îl urmează (aurul are două)
        for j, p in enumerate(self.piete):
            if p.get("binance"):
                self.jc.setdefault(p["binance"], []).append(j)
                if p["spot"]:
                    self.js.setdefault(p["spot"], []).append(j)
        self.pastrare = Pastrare(self.d / "bare", self.simboluri)
        self.minute, self.cinci = self.pastrare.minute, self.pastrare.cinci
        self.fin = [np.zeros((0, 3)) for _ in range(self.M)]
        self.oracol = OracolViu(self.date / "oracol", [p.get("baza") or p["simbol"][3:-3] for p in self.piete])
        self.ordine = OrdineVii(self.date / "curajos", self.simboluri)
        puse = Tr.aduce_modelele(self.d / "modele", noteaza=self.noteaza)
        if puse:
            self.noteaza(f"modele venite cu codul: {', '.join(puse)}")
        self.trecere = Tr.Trecere(self.d / "modele", self.M, simturi, legatura, hotarari, self.noteaza)
        self.iesiri, self.kraken = Sc.Iesiri(self.d / "iesiri", self.simboluri), Sc.IntrariKraken(self.d / "kraken", self.simboluri)
        self.arhiva, self.paza = Arhiva(self.d, self.simboluri, self.noteaza), Paza(self.d, self.noteaza)      # pentru noapte: ce s-a văzut azi; și paznicul modelelor puse azi-noapte
        self.abateri, factor = self._functii_bare()
        self.scor, self.trecut = Sc.Scor(self.d / "scor.json"), Sc.Trecut(self._cine(), self.M, self.clasa, factor=factor)
        self.texte, self.texte_acum = Te.Texte(self.d, self.date, self.noteaza), {}      # la ce se uită fiecare creier și ce a văzut, în cuvinte
        self.spread_obisnuit = self._spread_obisnuit()
        self.coada = queue.SimpleQueue()
        self.paznic = None                                   # paza_proces.Paznic, pus de __main__
        self.umple = umple
        self.fluxuri = Lu.fluxuri(self.coada, sorted(self.jc), sorted(self.js), *(urls or (Lu.CONTRACTE_WS, Lu.SPOT_WS)))
        self.umplere = Lu.Umplere(self.coada, self.piete, net, self.oprire, ceas, t1)
        self.pornit_la, self.t_ult, self.ultimul, self.t_stare, self.t_pastrat = ceas(), None, None, 0.0, ceas()
        self.urm = int(ceas() // MIN + 1) * MIN
        self.raport_t = 0                                    # până unde s-au citit pozițiile și rapoartele din oracol
        self.din_oracol = np.zeros(self.M)                   # ora ultimei fotografii a pozițiilor venite din el, pe piață
        self.cerute: dict = {}                               # (fel, piața) -> (până la ce minut s-a cerut, în ce minut s-a cerut golul întreg)
        self.ms, self.erori, self.stare = deque(maxlen=60), 0, "pornire"
        self.nescrise: dict = {}                             # fișierul -> de câte ori la rând nu s-a putut înlocui
        self._cpu, self.cpu_pct = (time.process_time(), time.perf_counter()), 0.0
        self.trecut.reia(self.iesiri, self.simboluri, ceas())
        ecran.scrie(self.d / "valori.json", ecran._json(ecran.valori(self.trecere)))

    # ---------- pornirea ----------
    def _functii_bare(self):
        """Abaterile și factorul din `simturi/bare.py`, aceleași ca la ținte; până le are, cele simple de aici."""
        try:
            b = Tr.modul("simturi.bare")
        except Exception as e:  # noqa: BLE001
            self.noteaza(f"simturi/bare.py nu se încarcă: {type(e).__name__}: {str(e)[:160]}")
            b = None
        if b is None:
            return None, None
        F = b.fisa(self.piete)                               # aceeași mască a factorului ca la ținte: fără dubluri și fără cele care urcă invers
        cine = ~F["invers"] & ~F["dublura"]
        return b.abateri, lambda r, s, _clasa: np.moveaxis(b.factor(np.moveaxis(np.asarray(r, "f8"), -1, 0), np.moveaxis(np.asarray(s, "f8"), -1, 0), F["grup"], cine), 0, -1)

    def _cine(self) -> list:
        """Creierele cu ieșiri pe piețe și orizonturi, în ordinea în care se păstrează."""
        return [*K.SIMTURI, *K.STRAT2, "iesirea", "ceasul"]

    def _spread_obisnuit(self):
        try:
            P = json.loads((Path(__file__).parents[1] / "curajos" / "piete.json").read_text(encoding="utf-8"))["piete"]
        except (OSError, ValueError, KeyError):
            P = {}
        return np.array([float((P.get(s) or {}).get("S") or np.nan) for s in self.simboluri])

    def porneste(self):
        for _s, f in self.fluxuri.values():
            f.start()
        if self.umple:
            m = int(self.ceas() // MIN)
            self.minute.pana(m)
            self.cinci.pana(m * MIN // BARA + 1)
            self.umplere.planuieste(self.cinci.pline(self.umplere.zile, m // 5))
            self.umplere.start()

    # ---------- ce vine în coadă ----------
    def primeste(self, x):
        fel = x[0]
        if fel in ("contracte", "spot"):
            if len(x) == 2:
                s, m, _gata, V = Lu.desface(x[1])
                self._lumanare(fel, s, m, V)
            else:
                self.noteaza(f"legătura cu Binance ({fel}): {'sus' if x[2] == 'sus' else 'jos, ' + str(x[3])[:120]}")
        elif fel == "minute":
            self.minute.pune(x[3], x[1], x[2], x[4])
        elif fel == "bare":
            self.cinci.pune(x[2], x[3], x[1])
        elif fel == "finantare":
            a = decontari(self.fin[x[1]], x[2])
            self.fin[x[1]] = a[a[:, 0] > self.ceas() - 35 * K.ZI]
        elif fel == "ce_lipseste":
            m = int(self.ceas() // MIN)
            self.cinci.din_minute(self.minute, m)
            x[1].put(self.cinci.pline(self.umplere.zile, m // 5))

    def _lumanare(self, fel, s, m, V):
        if self.minute.cap is None or m >= self.minute.cap:  # minutul tocmai s-a încheiat, înainte să fi făcut loc pentru el
            self.minute.pana(m + 1)
        for j in (self.jc if fel == "contracte" else self.js).get(s, ()):
            self.minute.pune([m], j, CONTRACT if fel == "contracte" else SPOT, [[v] for v in (V if fel == "contracte" else (V[3], V[4], V[6]))])

    def goleste_coada(self, sec=0.0):
        """Tot ce a venit; la nevoie așteaptă până la `sec` primul lucru."""
        while True:
            try:
                x = self.coada.get(timeout=sec) if sec > 0 else self.coada.get_nowait()
            except queue.Empty:
                return
            sec = 0.0
            try:
                self.primeste(x)
            except Exception as e:  # noqa: BLE001 — un mesaj stricat nu oprește bucla
                self.erori += 1
                self.noteaza(f"mesaj {x[0]}: {type(e).__name__}: {str(e)[:160]}")

    # ---------- încheierea minutului ----------
    def _au_venit(self, t) -> bool:
        """Tot ce ține de minutul încheiat la t: lumânările piețelor care au scris și în ultimele trei minute, și intrările contului curajos, dacă le-a scris pe cele dinainte."""
        m = t // MIN - 1
        if self.minute.cap is None or not self.minute.baza + 3 <= m < self.minute.cap:
            return False                                     # nu a venit încă nimic din el
        i = m - self.minute.baza
        for fel, J, camp in (("contracte", self.jc, "c"), ("spot", self.js, "sc")):
            if fel in self.fluxuri and J:
                a = np.isfinite(self.minute.A[camp][i - 3:i + 1][:, [Q[0] for Q in J.values()]])
                if not a[-1][a[:-1].any(0)].all():
                    return False
        return self.ordine.la(t) is not None or self.ordine.t is None or t - self.ordine.t > 3 * MIN

    def _incheie(self, m, acum):
        """Lumânările care încă lipsesc din minutul m: din ultimul cuvânt al fluxului; altfel, dacă fluxul e viu, una goală: nu s-a tranzacționat nimic. Restul rămân goluri (`_goluri`)."""
        i = m - self.minute.baza
        for fel, J, camp in (("contracte", self.jc, "c"), ("spot", self.js, "sc")):
            if fel not in self.fluxuri:
                continue
            sita = self.fluxuri[fel][0]
            for s, x in list(sita.neincheiate.items()):
                if s in J and not np.isfinite(self.minute.A[camp][i, J[s][0]]):
                    try:
                        _s, m2, _g, V = Lu.desface(x)
                    except (ValueError, KeyError, TypeError):
                        continue
                    if m2 == m:
                        self._lumanare(fel, s, m, V)
            lipsa = [j for Q in J.values() for j in Q if not np.isfinite(self.minute.A[camp][i, j])]
            if not lipsa:
                continue
            if sita.viu(acum - m * MIN):                     # legat de dinaintea minutului: chiar nu s-a tranzacționat nimic
                a = max(0, i - GOL_MAX_MIN)
                u = self.minute.A[camp][a:i]
                for j in lipsa:
                    k = np.flatnonzero(np.isfinite(u[:, j]))
                    if len(k):
                        p = float(u[k[-1], j])
                        self.minute.pune([m], j, *((CONTRACT, [[p], [p], [p], [p], [0.0], [0.0], [0.0]]) if fel == "contracte" else (SPOT, [[p], [0.0], [0.0]])))

    def _goluri(self, m):
        """Minutele fără lumânare din ultimele 12 ore (legătură căzută, repornire) se cer din urmă prin REST. O piață care nu răspunde se întreabă din nou abia peste zece minute."""
        if not self.umple or self.umplere.lucrari or self.umplere.grabite.qsize() > 20:
            return                                           # umplerea de la pornire le aduce oricum; peste un minut se mai uită o dată
        b = m - self.minute.baza
        a = max(0, b - GOL_CERUT_MIN)
        for fel, J, camp, f in (("contracte", self.jc, "c", self.umplere.minute_contract), ("spot", self.js, "sc", self.umplere.minute_spot)):
            Q = np.array([j for q in J.values() for j in q], int)
            if not len(Q):
                continue
            lipsa = ~np.isfinite(self.minute.A[camp][a:b, Q])
            for k in np.flatnonzero(lipsa.any(0)):
                x = np.flatnonzero(lipsa[:, k])
                j, de_la, pana = int(Q[k]), int(self.minute.baza + a + x[0]), int(self.minute.baza + a + x[-1]) + 1
                cerut, cand = self.cerute.get((fel, j), (0, 0))
                if m - cand >= 10:                           # tot golul, din nou: poate nu s-a răspuns
                    cand, cerut = m, 0
                if pana > cerut:                             # altfel numai ce s-a adăugat de la ultima cerere
                    self.cerute[fel, j] = pana, cand
                    self.umplere.cere(f, j, max(de_la, cerut), pana)

    def _decontari(self, t):
        """O decontare apare la Binance după ora ei, iar simțurile o folosesc de la cinci minute: se cere la două minute și, dacă tot n-a venit, la patru. Din 4 în 4 ore se cere tuturor (intervalul unei
        piețe se poate scurta oricând); altfel, numai celor cărora le-a venit sorocul."""
        if not self.umple or t % 3600 not in (120, 240):
            return
        ora = t // 3600 * 3600
        tuturor = ora % 14400 == 0 and t % 3600 == 120
        for j in [j for Q in self.jc.values() for j in Q]:
            f = self.fin[j]
            trecut, interval = (ora - f[-1, 0], 3600 * f[-1, 1]) if len(f) else (1e9, 0)      # secundele de la ultima decontare știută până la ora asta
            if trecut > MIN and (tuturor or trecut > interval - MIN):
                self.umplere.cere(self.umplere.finantare, j, 20)

    def _pozitii(self, t):
        """Colectorul citește pozițiile numai la monedele care au același nume pe ambele burse. Ale celorlalte (acțiuni, petrol, cupru: 20 de piețe) ar rămâne cum erau la pornire, deci se cer de aici, la două
        minute după fiecare fotografie: cel mult 30 de piețe odată (60 de întrebări), întâi cele cu știrea cea mai veche."""
        if not self.umple or t % BARA != 120 or self.umplere.lucrari:
            return
        J = np.array([j for Q in self.jc.values() for j in Q if t - self.din_oracol[j] > 900], int)
        z = self.cinci.cap - self.cinci.baza
        ok = np.minimum(self.cinci.A["oi_ok"][max(0, z - 300):z, J], self.cinci.A["_ga_ok"][max(0, z - 300):z, J])
        for k in np.argsort(-(ok[::-1] > 0).argmax(0) - 1000 * ~(ok > 0).any(0), kind="stable")[:30]:
            self.umplere.cere(self.umplere.rapoarte, int(J[k]), 12)

    def _rapoarte(self, t):
        """Pozițiile deschise și raportul conturilor, din oracol (le citește deja la 5 minute): în contracte = dolarii / prețul de la ora lor."""
        if not self.oracol.cale.is_file():
            return
        try:
            c = self.oracol._c()
            try:
                R = c.execute("SELECT n.serie, n.piata, c.t_aflat, c.t_produs, c.valoare FROM cifre c JOIN nume n ON n.k=c.k WHERE c.t_aflat > ? AND c.t_aflat <= ? AND n.serie IN ('binance_pozitii','binance_long_short')", (self.raport_t - 120, t)).fetchall()
            finally:
                c.close()
        except Exception as e:  # noqa: BLE001
            self.oracol.eroare = f"{type(e).__name__}: {str(e)[:120]}"
            return
        self.raport_t, J, o = t, {}, {}
        for j, b in enumerate(self.oracol.monede):
            if self.piete[j].get("binance"):
                J.setdefault(b, []).append(j)
        for serie, piata, _ta, tp, v in R:
            for j in J.get(piata, ()) if tp is not None and v else ():
                x = o.setdefault((j, int(tp) // BARA), [np.nan, np.nan])
                if serie == "binance_long_short":
                    x[1] = v
                    continue
                i = int(tp) // MIN - 1 - self.minute.baza
                p = self.minute.A["c"][i, j] if 0 <= i < self.minute.cap - self.minute.baza else np.nan
                x[0] = v / p if np.isfinite(p) and p > 0 else np.nan
        for (j, pas), (oi, ga) in o.items():
            self.din_oracol[j] = max(self.din_oracol[j], pas * BARA)
            d = pozitii(np.array([oi]), np.array([ga]))
            self.cinci.pune([pas], {x: d[x] for x in (("oi", "oi_ok") if np.isfinite(oi) else ()) + (("ga", "_ga_ok") if np.isfinite(ga) else ())}, j)

    # ---------- un minut ----------
    def pas(self, t, acum=None):
        """Toată treaba minutului încheiat la t."""
        t0, acum = time.perf_counter(), self.ceas() if acum is None else acum
        m = t // MIN
        self.minute.pana(m)
        self.cinci.pana(t // BARA + 1)
        self._incheie(m - 1, acum)
        self._goluri(m)
        self._decontari(t)
        self._pozitii(t)
        self.cinci.din_minute(self.minute, m)
        self._scari()
        self.oracol.la_zi(t)
        self._rapoarte(t)
        self.cinci.umple_rare()
        o = self.ordine.la(t)
        c = Clipa(t, self.piete, self.cinci, self.minute, self.fin, self.oracol, o, self.abateri)
        c.index, c.trecut, c.trecut_legaturi = self.index, self.trecut.v(K.SIMTURI), self.trecut.v(K.LEGATURI)
        c.spread = self._spread(o)
        c.pozitii = self._cuvinte(self.texte.pozitii, c)     # ce poziții ține plasa: Ieșirea arată ce ar face cu ele; părerea scrisă pentru cont nu atârnă de asta
        E = self.trecere.treci(c)
        L = Tr.aduna_legaturile(E["L"], self.M)              # numai cele ascultate; observatorii (`E["O"]`) nu ajung aici
        self.ultimul, self.t_ult = E, t
        self.texte_acum = self._cuvinte(self.texte.fa, c, E, self.trecere, self.scor) or {}
        self._scrie(c, E, L, acum)
        self.paza.vezi(t, self.trecere, E)
        self.arhiva.pas(c, self.trecere, self.cinci, self.fin, not self.umple or self.umplere.gata_pct >= 100)
        self.ms.append(1000 * (time.perf_counter() - t0))
        self.stare = "merge" if any(cr.stare == "gandeste" for cr in self.trecere.toate) else "fara_creiere"
        return c, E

    def _cuvinte(self, f, *a):
        """Ceva numai pentru ecran: dacă nu merge, minutul merge."""
        try:
            return f(*a)
        except Exception as e:  # noqa: BLE001
            self.noteaza(f"textele creierelor: {type(e).__name__}: {str(e)[:160]}")
            return None

    def _scari(self):
        """De câte ori e contractul mai mare decât spotul (1000PEPE), pentru piețele la care încă nu se știe: din ultimele prețuri."""
        nou = False
        for j in np.flatnonzero(self.cinci.scari == 0):
            with np.errstate(all="ignore"):
                r = self.minute.A["c"][:, j] / self.minute.A["sc"][:, j]
            if np.isfinite(r).any():
                self.cinci.scari[j], nou = scara_spot(r), True
        if nou:                                              # barele din fereastra minutelor se refac cu scara aflată
            self.minute.murdar.update(range(self.minute.baza // 5 + 1, self.minute.cap // 5))
            self.cinci.din_minute(self.minute, self.minute.cap)

    def _spread(self, o):
        """Diferența cumpărare–vânzare de acum, în pb: din intrările Kraken (ln_S), altfel cea obișnuită."""
        s = self.spread_obisnuit.copy()
        if o is not None:
            x = 10.0 * np.exp(o[0][:, 0, 0].astype("f8"))
            s = np.where(o[1] & np.isfinite(x), x, s)
        return s

    def _pune(self, ce, f, *a):
        """Un fișier citit de alții, scris pe cont propriu. Pe Windows, cât îl ține cineva deschis, nu se poate înlocui: se reia două secunde (`comun.inlocuieste`), apoi se renunță. Rămâne cel vechi, cu
        clipa lui, iar restul minutului merge mai departe."""
        try:
            f(*a)
            self.nescrise.pop(ce, None)
        except OSError as e:
            n = self.nescrise[ce] = self.nescrise.get(ce, 0) + 1
            if n in (1, 10, 100) or n % 1000 == 0:
                self.noteaza(f"{ce} nu s-a putut scrie (a {n}-a oară la rând): {type(e).__name__}: {str(e)[:160]}")

    def _scrie(self, c, E, L, acum):
        S = E["S"]
        s = np.asarray(c.s)
        self._pune("acum.npz", citire.scrie, self.d, c.t, self.simboluri, L if L is not None else {"m": np.zeros((self.M, K.H)), "ls": np.zeros((self.M, K.H)), "ok": np.zeros((self.M, K.H)), "incredere": np.zeros((self.M, K.H))}, s,
                     "legături" if L is not None else "niciuna", bool(L is not None and all((cr.C or {}).get("meta", {}).get("dovedit") for cr in self.trecere.legaturi[:2])))
        h = E["H"].get("iesirea")
        if isinstance(h, dict) and h.get("mu_pb") is not None:
            self._pune("parere.npz", citire.scrie_parere, self.d, c.t, self.simboluri, h["mu_pb"], h["ok"], next((cr.sha for cr in self.trecere.hotarari if cr.id == "iesirea"), ""))
        self._pune("minut.json", ecran.scrie, self.d / "minut.json", ecran.minut(c, E, self.trecere.toate, L, self.texte_acum))
        for cr in (*self.trecere.simturi, *self.trecere.legaturi):
            b = ecran.intrari(c, cr)
            if b is not None:
                self._pune(f"intrari/{cr.id}.json", ecran.scrie, self.d / "intrari" / f"{cr.id}.json", b)
        if c.t % Sc.PAS_IESIRI:
            return
        if c.ordine is not None:
            self.kraken.scrie(c.t, *c.ordine)
        cine = self._cine()
        fise = {cr.id: cr for cr in self.trecere.toate}
        A = [(S["m"][i], S["ls"][i], S["ok"][i]) for i in range(len(K.SIMTURI))]
        for i in cine[len(K.SIMTURI):]:
            d = E["L"].get(i) or E["O"].get(i) or E["H"].get(i)      # observatorii se judecă pe viu ca toți ceilalți; ieșirea și ceasul (stratul 3) își dau părerea în aceeași formă: m, ls, ok
            d = d if isinstance(d, dict) and d.get("m") is not None else None
            A.append((np.asarray(d["m"]), np.asarray(d["ls"]), np.asarray(d["ok"]) != 0) if d else (np.full((self.M, K.H), np.nan), np.full((self.M, K.H), np.nan), np.zeros((self.M, K.H), bool)))
        m, ls, ok = (np.stack([a[k] for a in A]) for k in range(3))
        sha = [fise[i].amprenta if i in fise else None for i in cine]
        if ok.any():
            self.iesiri.scrie(c.t, list(zip(cine, sha)), np.nan_to_num(m), np.nan_to_num(ls), ok, s, c.beta, c.sf)
        if c.t % K.PAS_S == 0:
            if ok.any():
                self.trecut.adauga(c.t, sha, m, ok, s, c.beta, c.sf)
            self.trecut.completeaza(self.cinci, c.t)
            if self.scor.judeca(self.trecut, c.t):
                self._pune("scor.json", self.scor.scrie)
            self.iesiri.inchide_zile(acum)
            self.kraken.inchide_zile(acum)
        if self.umple:
            J = [j for Q in self.jc.values() for j in Q]
            for j in J:
                self.umplere.cere(self.umplere.prima, j)

    # ---------- starea ----------
    def text(self) -> str:
        v = [cr.nume for cr in self.trecere.toate if cr.stare == "gandeste"]
        if self.t_ult is None:
            return "Pornește: strânge lumânările ultimelor zile."
        if not v:
            return "Strânge date în fiecare minut; creierele încă învață, niciunul nu spune nimic."
        n = len(self.trecere.simturi)
        t = f"{cate(len(v), 'creier gândește', 'creiere gândesc')} în fiecare minut, pe {cate(self.M, 'piață', 'piețe', True)}; simțuri vii: {sum(cr.stare == 'gandeste' for cr in self.trecere.simturi)} din {n}."
        return t[0].upper() + t[1:]

    def hrana(self, acum) -> dict:
        ok = self.cinci.A["ok"]
        z = self.cinci.cap - self.cinci.baza if self.cinci.cap else 0
        proaspete = int((ok[max(0, z - 3):z] > 0).any(0).sum()) if z else 0
        zile = float((ok[:z] > 0).sum(0).max() / 288) if z else 0.0
        return {"piete_binance": len(self.jc), "piete_spot": len(self.js), "proaspete": proaspete, "zile_de_bare": round(zile, 1), "umplere_pct": self.umplere.gata_pct if self.umple else 100,
                "umplere_eroare": self.umplere.ultima_eroare[:200], "legaturi": {n: ("sus" if s.viu() else "jos") for n, (s, _f) in self.fluxuri.items()},
                "reconectari": {n: f.reconectari for n, (_s, f) in self.fluxuri.items()}, "mb_primiti": {n: round(f.octeti / 1e6, 1) for n, (_s, f) in self.fluxuri.items()},
                "ordine": self.ordine.eroare or "la zi", "oracol": self.oracol.eroare or "la zi", "oracol_zile": round(self.oracol.zile, 1), "decontari": int(sum(len(f) for f in self.fin))}

    def proces(self) -> dict:
        a, b = time.process_time(), time.perf_counter()
        if b - self._cpu[1] >= 60 or not self.cpu_pct:
            self.cpu_pct, self._cpu = round(100 * (a - self._cpu[0]) / max(b - self._cpu[1], .001), 1), (a, b)
        q = sorted(self.ms)
        return {"pornit_la": int(self.pornit_la), "procesor_pct": self.cpu_pct, "memorie_mb": memorie_mb(), "minut_ms": round(q[len(q) // 2]) if q else None, "minut_ms_cel_mult": round(q[-1]) if q else None, "erori": self.erori}

    def scrie_stare(self, acum):
        self.t_stare = acum
        self._pune("stare.json", ecran.scrie, self.d / "stare.json", ecran._json(ecran.curat(ecran.harta(self, acum))))

    # ---------- viața ----------
    def bataie(self):
        """O trecere a buclei: coada, minutul dacă i-a venit vremea, starea, păstrarea."""
        self.goleste_coada(0.25)
        acum = self.ceas()
        if acum < self.urm - 120:                            # ceasul calculatorului a fost dat înapoi
            self.urm = int(acum // MIN + 1) * MIN
        if acum >= self.urm + CEL_MULT_S or (acum >= self.urm + ASTEAPTA_S and self._au_venit(self.urm)):
            t = self.urm
            if acum - t > TARZIU_S:                          # am rămas în urmă: minutul acela a trecut
                t = int(acum // MIN) * MIN
                if acum - t < CEL_MULT_S:
                    self.urm = t
                    return
                if acum - t > TARZIU_S:
                    self.urm = t + MIN
                    return
            self.urm = t + MIN
            try:
                self.pas(t, acum)
            except Exception as e:  # noqa: BLE001 — un minut ratat nu oprește procesul
                import traceback
                self.erori += 1
                self.noteaza(f"minutul {ora_ro(t)}: {type(e).__name__}: {str(e)[:200]}\n{traceback.format_exc()[-1200:]}")
        acum = self.ceas()
        if not 0 <= acum - self.t_stare < STARE_S:
            self.scrie_stare(acum)
        if not 0 <= acum - self.t_pastrat < PASTREAZA_S and self.minute.cap is not None:
            self.t_pastrat = acum
            self.pastrare.scrie()

    def ruleaza(self, oprire, durata=None):
        t0 = time.monotonic()
        while not oprire.is_set() and not (durata and time.monotonic() - t0 >= durata):
            if self.paznic is not None:
                self.paznic.bate()
            try:
                self.bataie()
            except Exception as e:  # noqa: BLE001
                self.erori += 1
                self.noteaza(f"bucla: {type(e).__name__}: {str(e)[:200]}")
                oprire.wait(1)

    def inchide(self):
        self.oprire.set()
        for _s, f in self.fluxuri.values():
            f.opreste()
        try:
            self.goleste_coada()
            self.stare = "oprit"
            self.scrie_stare(self.ceas())
        finally:
            if self.minute.cap is not None:
                self.pastrare.inchide()
