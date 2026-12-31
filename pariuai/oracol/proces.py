"""Gazda cititorilor. Două fire: unul singur de rețea, care îi cheamă pe rând (întâi pe cel cu termenul cel mai apropiat) și doarme până la următorul, și firul principal, singurul care scrie în bază:
cifrele în loturi, la 10 secunde; un eveniment, imediat (cel mult o secundă). Starea pentru ecran se scrie tot la 10 secunde.

Un cititor care cade nu îi oprește pe ceilalți; după 5 căderi la rând se întreabă tot mai rar (cel mult o oră) și se vede. Dacă nu răspunde nimeni, e internetul nostru: atunci nu se lungesc
pauzele, ca totul să pornească din nou într-un minut. În ferestrele P+V merg numai cititorii ușori, la jumătate de ritm."""
from __future__ import annotations

import json
import os
import queue
import threading
import time
from collections import deque
from pathlib import Path

from . import citire
from .baza import Baza
from .cititori import Asteapta, incarca
from .ecran import compune
from .net import FaraRaspuns, Net, Oprit, Pauza, Refuz
from .unelte import fereastra_pv, scrie_atomic, zi_ro

STARE_S, LOT_S, INTRETINERE_S, CADERI, PAUZA_MAX_S = 10.0, 10.0, 5.0, 5, 3600.0
FARA_RASPUNS_S, INTERNET_CAZUT_S = 60.0, 90.0                # o gazdă care tace se întreabă cel mult o dată pe minut; atâta vreme fără niciun răspuns de la nimeni = internetul nostru


def memorie_mb() -> float | None:
    """Memoria folosită acum de proces."""
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes as w

            class M(ctypes.Structure):
                _fields_ = [("cb", w.DWORD), ("PageFaultCount", w.DWORD)] + [(n, ctypes.c_size_t) for n in ("PeakWorkingSetSize", "WorkingSetSize", "a", "b", "c", "d", "PagefileUsage", "PeakPagefileUsage")]
            m = M(cb=ctypes.sizeof(M))
            k = ctypes.WinDLL("kernel32")
            k.GetCurrentProcess.restype = w.HANDLE
            k.K32GetProcessMemoryInfo.argtypes = [w.HANDLE, ctypes.POINTER(M), w.DWORD]
            return round(m.WorkingSetSize / 1048576, 1) if k.K32GetProcessMemoryInfo(k.GetCurrentProcess(), ctypes.byref(m), m.cb) else None
        with open("/proc/self/statm") as f:
            return round(int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 1048576, 1)
    except Exception:  # noqa: BLE001 — numai o cifră pentru ecran
        return None


class Rand:
    """Un cititor și socoteala lui."""
    def __init__(self, c):
        self.c = c
        self.urm = 0.0                                       # când se citește din nou
        self.buna = self.incercata = None                    # ultima citire reușită; ultima încercare
        self.rau, self.eroare = 0, None                      # căderi la rând; ultima eroare
        self.pauza = self.refuz = 0.0                        # până când a cerut gazda pauză; până când ne-a refuzat
        self.intarzieri, self.ms = deque(maxlen=60), deque(maxlen=60)
        self.text, self.tinut = "", None


class Proces:
    def __init__(self, dosar, date=None, cititori=None, rele=(), net=None, ceas=time.time, proba=None):
        """`dosar` = date/oracol; `date` = dosarul `date` al aplicației (de unde se citesc știrile). `cititori`: listă gata făcută (teste); altfel se găsesc singuri în `cititori/`."""
        self.dosar, self.ceas, self.oprire = Path(dosar), ceas, threading.Event()
        self.dosar.mkdir(parents=True, exist_ok=True)
        self.baza = Baza(self.dosar)
        self.opriti = []
        if cititori is None:
            cititori, rele = incarca(opriti=self.opriti)
        self.rele, gazde, comun = list(rele), {}, {}
        for c in cititori:
            for g, p in c.gazde.items():
                gazde[g] = max(gazde.get(g, 0.0), float(p))  # aceeași gazdă la doi cititori: pauza mai lungă
        self.net = net or Net(gazde, self.oprire, ceas, proba)
        self.randuri = [Rand(c) for c in sorted(cititori, key=lambda c: (not c.usor, c.ritm_s, c.id))]
        for r in self.randuri:
            r.c.comun, r.c.date = comun, Path(date) if date else self.dosar.parent
            r.c.istoric = lambda s, p, de_la: citire.serie(s, p, de_la, dosar=self.dosar)
            r.c.tine = self.baza.ia("cititor|" + r.c.id, {}) or {}
            try:
                r.c.porneste()
            except Exception as e:  # noqa: BLE001 — o memorie stricată nu îl oprește: începe fără ea
                r.c.tine, r.eroare = {}, f"{type(e).__name__}: {str(e)[:200]}"
        self.coada, self.fire, self.grabit = queue.Queue(), {}, threading.Event()
        self.paznic = None                                   # paza_proces.Paznic, pus de __main__
        self.retea_buna = self.t_urma = ceas()               # ultima citire reușită din rețea, a oricui; ultima privire la ceas
        self.pornit_la, self.zi = ceas(), zi_ro(ceas())
        self.azi = self.baza.zile(self.zi)                   # sursa -> [citiri, erori, evenimente, cifre]
        self.t_stare = self.t_scris = self.urm_intretinere = 0.0
        self._cpu, self.cpu_pct, self.ocupat, self.ocupat_pct = (time.process_time(), time.perf_counter(), 0.0), 0.0, 0.0, 0.0
        self.tarziu = deque(maxlen=300)                      # cu câte secunde după termen a fost chemat un cititor: arată dacă un singur fir de rețea ajunge
        self.erori_scriere, self.fierbinti = 0, (0.0, [])

    # ---------- citirea ----------
    def o_citire(self, r) -> bool:
        """O citire a unui cititor; rezultatul merge în coadă. True dacă a reușit."""
        c, t, a = r.c, self.ceas(), time.perf_counter()
        r.incercata, ritm, c.continua = t, c.ritm_s * (2 if fereastra_pv(t) else 1), None
        try:
            E, C = c.citeste(self.net, t)
            E, C = [e for e in E or () if e], list(C or ())
            for e in E:
                if not e.get("fel") or not e.get("titlu") or not e.get("cheie"):
                    raise ValueError("eveniment fără fel, titlu sau cheie")
            tinut = json.dumps(c.tine, ensure_ascii=False, sort_keys=True)
        except Oprit:
            return False
        except Asteapta as e:
            r.urm = t + e.secunde
            return False
        except Pauza as e:
            self.retea_buna = self.ceas()                    # și un „nu acum” e un răspuns: internetul nostru merge
            r.pauza, r.eroare, r.urm = e.pana_la, str(e), max(e.pana_la + 1, t + ritm)
            return False
        except Refuz as e:
            self.retea_buna = self.ceas()
            r.refuz, r.eroare, r.urm = e.pana_la, str(e), e.pana_la + 1
            return False
        except Exception as e:  # noqa: BLE001 — orice eroare a unui cititor e a lui
            tace = isinstance(e, FaraRaspuns)
            noi = tace and self.ceas() - self.retea_buna > INTERNET_CAZUT_S
            if c.gazde and not tace:
                self.retea_buna = self.ceas()
            r.rau = min(r.rau + 1, CADERI - 1) if noi else r.rau + 1
            r.eroare = "fără internet" if noi else f"{type(e).__name__}: {str(e)[:200]}"
            ritm = max(ritm, FARA_RASPUNS_S) if tace else ritm
            r.urm = t + max(ritm, min(PAUZA_MAX_S, ritm * 2 ** (r.rau - CADERI + 1)) if r.rau >= CADERI else ritm)
            self.coada.put((c.id, t, None, (), {}, None, True))
            return False
        gata = self.ceas()
        r.ms.append((time.perf_counter() - a) * 1000)
        zilnice = 1 in c.serii.values()                      # o cifră „a zilei” are dată, nu oră: nu se poate spune cu cât am întârziat
        for tp in [] if zilnice else [e["t_produs"] for e in E if e.get("t_produs") and not e.get("t_aflat")] + [x[2] for x in C[:1] if x[2]]:
            if 0 <= gata - tp < 86400:
                r.intarzieri.append(gata - tp)
        r.rau, r.pauza, r.refuz, r.eroare, r.buna = 0, 0.0, 0.0, None, gata
        if c.gazde:
            self.retea_buna = gata
        felie, c.continua = c.continua, None
        r.urm = t + max(.5, felie) if felie is not None else t + ritm if c.faza is None else (t - c.faza) // ritm * ritm + ritm + c.faza
        r.text = (c.text or (E[-1]["titlu"] if E else r.text))[:300]
        nou = tinut if tinut != r.tinut else None
        r.tinut = tinut
        self.coada.put((c.id, gata, E, C, c.serii, nou, felie is None))
        if E:
            self.grabit.set()
        return True

    def urmatorul(self, t):
        """(cititorul de chemat acum sau None, câte secunde se poate dormi)"""
        if t < self.t_urma - 5:                              # ceasul calculatorului a fost dat înapoi
            for r in self.randuri:
                r.urm = min(r.urm, t + r.c.ritm_s)
        self.t_urma, pv = t, fereastra_pv(t)
        L = [r for r in self.randuri if r.c.usor or not pv]
        gata = [r for r in L if r.urm <= t]
        if gata:
            return min(gata, key=lambda r: r.urm + r.c.ritm_s), 0.0
        return None, min([5.0] + [r.urm - t for r in L]) + .01

    def _retea(self):
        while not self.oprire.is_set():
            r = None
            try:
                r, somn = self.urmatorul(self.ceas())
                if r is None:
                    self.oprire.wait(somn)
                elif (w := self.net.ragaz(r.c.gazde)) > .3:  # altcineva tocmai a întrebat aceeași gazdă: nu ținem firul în loc
                    r.urm = self.ceas() + w
                else:
                    t0 = time.perf_counter()
                    if r.urm and not fereastra_pv(r.urm):
                        self.tarziu.append(max(0.0, self.ceas() - r.urm))
                    self.o_citire(r)
                    self.ocupat += time.perf_counter() - t0
            except Exception as e:  # noqa: BLE001 — e singurul fir de rețea: nimic nu are voie să îl omoare
                print(time.strftime("%Y-%m-%d %H:%M:%S"), f"firul de rețea, la {r.c.id if r else '?'}: {type(e).__name__}: {str(e)[:200]}", flush=True)
                if r:
                    r.rau, r.eroare, r.urm = r.rau + 1, f"{type(e).__name__}: {str(e)[:200]}", self.ceas() + max(60, r.c.ritm_s)
                self.oprire.wait(1)

    # ---------- scrierea ----------
    def scrie_lotul(self) -> dict:
        """Tot ce au adus cititorii de la ultima scriere, într-o singură tranzacție."""
        L, t = [], self.ceas()
        while True:
            try:
                L.append(self.coada.get_nowait())
            except queue.Empty:
                break
        if zi_ro(t) != self.zi:
            self.zi, self.azi = zi_ro(t), {}
        if not L:
            return {}
        azi = {k: list(v) for k, v in self.azi.items()}
        for s, _t, E, _C, _P, _m, intreaga in L:             # o felie dintr-o tură nu e încă o citire
            azi.setdefault(s, [0, 0, 0, 0])[1 if E is None else 0] += intreaga
        loturi, tinute = [(s, ta, E, C, P) for s, ta, E, C, P, _, _ in L if E is not None], {"cititor|" + s: json.loads(m) for s, _, _, _, _, m, _ in L if m is not None}
        for i in range(3):
            try:
                o = self.baza.scrie(loturi, tinute)
                break
            except Exception as e:  # noqa: BLE001 — disc plin, bază ținută de altcineva: se mai încearcă; pierderea se vede
                self.erori_scriere += 1
                print(time.strftime("%Y-%m-%d %H:%M:%S"), f"scrierea a dat eroare: {type(e).__name__}: {str(e)[:200]}", flush=True)
                if i == 2 or self.oprire.wait(1 + i):
                    return {}
        for s, (e, n) in o["scrise"].items():
            azi[s][2] += e
            azi[s][3] += n
        self.azi = azi
        self.baza.scrie([], None, [(self.zi, s, *v) for s, v in azi.items() if any(x[0] == s for x in L)])
        return o

    def scrie_stare(self) -> dict:
        p, w, o = self._cpu
        a, b, c = time.process_time(), time.perf_counter(), self.ocupat
        if b - w >= 60 or not self.cpu_pct:
            self.cpu_pct, self.ocupat_pct, self._cpu = round(100 * (a - p) / max(b - w, .001), 2), round(100 * (c - o) / max(b - w, .001)), (a, b, c)
        d = compune(self, self.ceas())
        scrie_atomic(self.dosar / "stare.json", d)
        return d

    # ---------- viața ----------
    def porneste(self):
        self.fire["retea"] = f = threading.Thread(target=self._retea, daemon=True, name="oracol-retea")
        f.start()

    def pas(self):
        """Ce face firul principal o dată pe secundă."""
        t = self.ceas()
        if self.grabit.is_set() or not 0 <= t - self.t_scris < LOT_S:
            self.grabit.clear()
            self.t_scris = t
            self.scrie_lotul()
        if t - self.t_stare >= STARE_S or t < self.t_stare:
            self.t_stare = t
            self.scrie_stare()
        if not self.urm_intretinere - 1200 < t < self.urm_intretinere and not fereastra_pv(t):
            self.urm_intretinere = t + (INTRETINERE_S if self.baza.intretine(t) else 600)

    def ruleaza(self, oprire, durata=None):
        t0 = time.monotonic()
        while not oprire.wait(1.0):
            if self.paznic is not None:
                self.paznic.bate()
            try:
                self.pas()
            except Exception as e:  # noqa: BLE001 — o stare nescrisă nu oprește cititul
                print(time.strftime("%Y-%m-%d %H:%M:%S"), f"pasul a dat eroare: {type(e).__name__}: {str(e)[:200]}", flush=True)
            if durata and time.monotonic() - t0 >= durata:
                break

    def inchide(self):
        self.oprire.set()
        t = time.monotonic() + 3
        for f in self.fire.values():                         # cine e în mijlocul unei cereri nu ține în loc oprirea
            f.join(max(0.0, t - time.monotonic()))
        try:
            self.scrie_lotul()
            self.scrie_stare()
        finally:
            self.baza.inchide()
