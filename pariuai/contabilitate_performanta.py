"""[CONT] A8, pasul 1 — Măsurători pe stație: cât stau stopurile neverificate, cât durează pașii motorului
(p50 / p95 / p99), cât după închiderea barei e gata decizia, CPU / RAM ale procesului, mărimea bazei.

De ce (10.12): mandatul companiei (§10) cere SLO-uri măsurate (p50/p95/p99: prospețimea datelor, latența deciziei,
timpul de revenire) și spune că „întreruperea feed-ului, restartul, saturarea CPU/disc … nu trebuie să blocheze
controlul pozițiilor”. Până acum nu se măsura nimic din toate astea: stopurile se verifică în `Engine.tick`, în
aceeași buclă cu bara (`on_bar`), știrile și reacțiile; dacă `tick` pică (Kraken 503) sau bucla e ocupată, stopurile
nu sunt verificate și nicio evidență nu arată cât. Pe 10.12 08:15:58–08:24:44 UTC `tick` a picat de 75 de ori la rând
(Kraken 503): 8,8 minute fără verificarea stopurilor, cu 4 poziții deschise, nemarcate de niciun control (C10 vede doar
barele fără aplicație). Protocolul („Cazuri de regresie”): întreruperea feed-ului = fereastra e marcată lipsă.

Ce face (numai măsoară; nu schimbă nicio decizie, ordine, stop, limită sau tranzacție):
  * `instaleaza(engine)` (o linie în `Engine.run`) învelește, numai pentru firul buclei principale, `tick`, `on_bar`,
    `trade`, `check_important_news`, `news.collect` și `news.update_reactions`: aceeași funcție, plus cronometrul;
    excepțiile trec mai departe neschimbate.
  * După fiecare `tick` reușit: intervalul de la verificarea reușită precedentă („bucla”) și, dacă există poziții
    deschise, „stopuri” = cât au stat stopurile neverificate. Peste `PRAG_STOP_S` = un gol, cu cauza: pașii buclei
    care au rulat între timp (bara, știrile, reacțiile), încercările de `tick` eșuate, timpul neexplicat (alte fire /
    blocarea bazei), sau repornirea aplicației (ultimul minut din `equity` al procesului anterior).
  * La fiecare fereastră de 10 minute, un rând pe pas în `performanta` (INSERT OR IGNORE, nimic nu se rescrie):
    n, erori, p50 / p95 / p99 / max exacte pe fereastră și histograma logaritmică (se poate uni pe zile fără a păstra
    fiecare măsurătoare); plus rândul „proces”: CPU % (timp de procesor / timp real), RAM, fire, memorie.db + WAL.
  * `raport(store)` unește ultimele 24 h: controlul C12 („Stopurile verificate la timp”) din testarea controalelor.
"""
import json
import math
import os
import threading
import time

FEREASTRA_MS = 600_000          # un rând pe pas la 10 minute (la o repornire se pierd cel mult 10 minute de măsurători)
PRAG_STOP_S = 60.0              # stopuri neverificate peste 60 s cu poziții deschise = gol (excepție în C12)
ASTEPTARE_BUCLA_S = 2.0         # `Engine.run`: self._stop.wait(2) după fiecare trecere
PAUZA_DUPA_EROARE_S = 5.0       # `Engine.run`: time.sleep(5) după o eroare a trecerii (ex. tick eșuat)
MAX_PROBE = 20_000              # măsurători păstrate pe pas într-o fereastră (bucla trece de ~300 de ori în 10 minute)
TREPTE = 4                      # histogramă: 4 trepte pe dublare (±9%), de la 1 ms la 2^24 ms (4,7 h)
NB = 1 + TREPTE * 24
PASI_BUCLA = ("bara", "stiri", "stiri_rapide", "reactii")   # `trade` rulează în interiorul barei / căii rapide

SCHEMA = """CREATE TABLE IF NOT EXISTS performanta (
    fereastra INTEGER, pas TEXT, n INTEGER, erori INTEGER, p50_ms REAL, p95_ms REAL, p99_ms REAL, max_ms REAL,
    total_ms REAL, hist TEXT, detalii TEXT, scris_la INTEGER, PRIMARY KEY (fereastra, pas))"""

DESCRIERE_PASI = {
    "bucla": "intervalul dintre două verificări reușite ale stopurilor (`tick`), cu sau fără poziții",
    "stopuri": "cât au stat stopurile neverificate (același interval, numai cu poziții deschise)",
    "tick": "durata `tick` (prețuri + verificarea stopurilor); erori = `tick` eșuat (ex. Kraken 503)",
    "bara": "durata `on_bar` (lumânări, voci, decizie, tranzacționare, laborator); din rularea 17 [CONT] fără descărcarea "
            "lumânărilor, care rulează în firul ei (pasul „lumanari”)",
    "lumanari": "descărcarea lumânărilor barei (`update_candles`, ~178 de piețe, 8 fire); din rularea 17 în firul ei, "
                "bucla verifică stopurile între timp",
    "trasaturi": "trăsăturile barei (`build_features`, cu știrile), în firul buclei",
    "voci": "vocile (`brain.voices`), la bară și pe calea rapidă a știrilor, în firul buclei",
    "laborator": "pasul laboratorului la bară (`lab.step`: poziții de studiu, brațe, scenarii), în firul buclei",
    "bara_pana_la_decizie": "de la începutul `on_bar` până la tranzacționarea barei noi",
    "decizie_dupa_inchidere": "de la închiderea barei până la decizia ei (bare noi; fără prima bară după repornire)",
    "tranzactionare": "durata `trade` (intrări, ieșiri, acoperire)",
    "stiri": "durata `news.collect` (din 10.12, rularea 16: în firul știrilor, nu mai ține bucla; înainte: în buclă)",
    "stiri_rapide": "durata `check_important_news` (calea rapidă la știri importante)",
    "reactii": "durata `news.update_reactions` (o dată pe oră; din rularea 17 [CONT] în firul ei, nu mai ține bucla)",
    "decizia": "media vocilor și contextul lor (`brain.decide`), la bară și pe calea rapidă",
    "invatare": "învățarea din rezultate (`brain.learn_from_outcomes`), înaintea tranzacționării",
    "masuratori": "măsurătorile barei care nu intră în decizie (`brain.masoara_amanate`), după tranzacționare",
    "portofolii_m17": "portofoliile paralele M17, la bară", "comparatie_m11": "conturile de comparație M11, la bară",
    "stiri_citire": "citirea fluxurilor (`news.fetch_rss`: rețea și desfacerea XML)", "stiri_scriere": "legarea și scrierea știrilor (`news.ingest`)",
    "stiri_sanatate": "starea surselor după fiecare ciclu",
    "proces": "proba procesului la închiderea ferestrei (CPU, RAM, fire, mărimea bazei; din 24.12 și procesorul pe fir) — în `detalii`",
}


def _bin(ms: float) -> int:
    if ms < 1.0:
        return 0
    return min(NB - 1, 1 + int(TREPTE * math.log2(ms)))


def _val_bin(b: int) -> float:
    """Mijlocul geometric al treptei b (b ≥ 1 acoperă [2^((b-1)/T), 2^(b/T)) ms)."""
    return 0.5 if b <= 0 else 2.0 ** ((b - 0.5) / TREPTE)


def cuantila(valori, q: float):
    """Cuantila exactă (interpolare liniară, ca numpy) pe o listă; None dacă e goală."""
    if not valori:
        return None
    v = sorted(valori)
    if len(v) == 1:
        return float(v[0])
    k = (len(v) - 1) * q
    i = int(math.floor(k))
    j = min(i + 1, len(v) - 1)
    return float(v[i] + (v[j] - v[i]) * (k - i))


def cuantila_hist(hist: dict, q: float, maxim=None):
    """Cuantila dintr-o histogramă unită ({treaptă: număr}); rezoluție ±9%, plafonată la maximul exact."""
    tot = sum(int(n) for n in hist.values())
    if tot <= 0:
        return None
    tinta = q * tot
    acc = 0
    for b in sorted(int(k) for k in hist):
        acc += int(hist[str(b)] if str(b) in hist else hist[b])
        if acc >= tinta:
            v = _val_bin(b)
            return min(v, maxim) if maxim is not None else v
    return maxim


def _ram_mb():
    """Memoria rezidentă a procesului (MB) sau None; fără pachete noi (psutil dacă există, altfel ctypes / /proc)."""
    try:
        import psutil  # noqa: F401
        return psutil.Process().memory_info().rss / 1e6
    except Exception:
        pass
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes as w

            class _PMC(ctypes.Structure):
                _fields_ = [("cb", w.DWORD), ("PageFaultCount", w.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                            ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                            ("PeakPagefileUsage", ctypes.c_size_t)]
            k32 = ctypes.WinDLL("kernel32")
            k32.GetCurrentProcess.restype = w.HANDLE
            k32.K32GetProcessMemoryInfo.argtypes = [w.HANDLE, ctypes.POINTER(_PMC), w.DWORD]
            k32.K32GetProcessMemoryInfo.restype = w.BOOL
            pmc = _PMC()
            pmc.cb = ctypes.sizeof(_PMC)
            if k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
                return pmc.WorkingSetSize / 1e6
            return None
        with open("/proc/self/statm") as f:
            return int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 1e6
    except Exception:
        return None


class Cronometru:
    """Măsurătorile buclei principale, ținute în memorie pe fereastra curentă de 10 minute și scrise la schimbarea ei."""

    def __init__(self, store=None, ceas=None, fereastra_ms: int = FEREASTRA_MS, prag_s: float = PRAG_STOP_S,
                 mod: str = "simulare"):
        self.store = store
        self.ceas = ceas or time.time
        self.fereastra_ms = int(fereastra_ms)
        self.prag_s = float(prag_s)
        self.mod = mod
        self.fir = threading.current_thread()
        self._lock = threading.RLock()
        self._fer = self._fereastra(self.ceas())
        self._probe = {}          # pas → [ms]
        self._erori = {}          # pas → n
        self._max = {}
        self._goluri = []         # golurile ferestrei curente
        self._intre = {}          # pas → ms, de la ultima verificare reușită a stopurilor
        self._incercari = 0       # tick-uri încercate de la ultima verificare reușită
        self._esuate = 0
        self._ultim_ok = None     # (ceas, poziții) la ultima verificare reușită
        self._prima = True        # primul tick reușit al procesului: golul repornirii se măsoară din `equity`
        self._cpu0 = (time.process_time(), time.time())
        self._bara_reluata = False
        self._t_bara = None
        self._ultima_bara = None
        self.scrise = 0
        self.ultimul_gol = None
        self.harta = None         # harta_fire.Harta, pornită numai de aplicație (engine.start)

    # ---------- ferestre ----------
    def _fereastra(self, acum_s: float) -> int:
        return int(acum_s * 1000) // self.fereastra_ms * self.fereastra_ms

    def _al_buclei(self) -> bool:
        return threading.current_thread() is self.fir

    # ---------- înregistrare ----------
    def inregistreaza(self, pas: str, ms: float, eroare: bool = False, in_bucla: bool = True):
        with self._lock:
            lst = self._probe.setdefault(pas, [])
            if len(lst) < MAX_PROBE:
                lst.append(float(ms))
            self._max[pas] = max(self._max.get(pas, 0.0), float(ms))
            if eroare:
                self._erori[pas] = self._erori.get(pas, 0) + 1
            if in_bucla and pas in PASI_BUCLA:
                self._intre[pas] = self._intre.get(pas, 0.0) + float(ms)

    def tick_terminat(self, reusit: bool, pozitii: int, durata_ms: float, acum: float = None, ultim_equity_s=None):
        """După fiecare `tick` al buclei: durata și, la reușită, intervalul de la verificarea reușită precedentă."""
        acum = self.ceas() if acum is None else float(acum)
        self.inregistreaza("tick", durata_ms, eroare=not reusit, in_bucla=False)
        with self._lock:
            self._incercari += 1
            if not reusit:
                self._esuate += 1
                return
            pozitii = int(pozitii or 0)
            if self._ultim_ok is None:
                if self._prima and ultim_equity_s is not None and pozitii > 0:
                    # repornire: procesul anterior a scris ultimul minut din `equity`; limita de jos a golului
                    gol = acum - (float(ultim_equity_s) + 60.0)
                    if gol > self.prag_s:
                        self._gol(acum - gol, acum, gol, pozitii, cauza="repornire")
                self._prima = False
            else:
                t_prev, poz_prev = self._ultim_ok
                dt = acum - t_prev
                self.inregistreaza("bucla", dt * 1000.0, in_bucla=False)
                pz = max(pozitii, poz_prev)
                if pz > 0:
                    self.inregistreaza("stopuri", dt * 1000.0, in_bucla=False)
                    if dt > self.prag_s:
                        self._gol(t_prev, acum, dt, pz)
            self._ultim_ok = (acum, pozitii)
            self._intre, self._incercari, self._esuate = {}, 0, 0

    def _gol(self, de_la, pana_la, s, pozitii, cauza=None):
        pasi = {k: round(v / 1000.0, 1) for k, v in sorted(self._intre.items(), key=lambda kv: -kv[1])[:4] if v > 0}
        expl = (sum(self._intre.values()) / 1000.0 + ASTEPTARE_BUCLA_S * max(self._incercari - 1, 0)
                + PAUZA_DUPA_EROARE_S * self._esuate)
        if cauza is None:
            if self._esuate:
                cauza = "tick eșuat"
            elif pasi and max(pasi.values()) >= 0.5 * s:
                cauza = "bucla ocupată: " + max(pasi, key=pasi.get)
            else:
                cauza = "neexplicat (alte fire / baza blocată)"
        g = {"de_la": int(de_la), "pana_la": int(pana_la), "s": round(float(s), 1), "pozitii": int(pozitii),
             "cauza": cauza, "pasi_s": pasi, "tick_esuate": int(self._esuate),
             "neexplicat_s": round(max(0.0, float(s) - expl), 1) if cauza != "repornire" else None}
        if len(self._goluri) < 50:
            self._goluri.append(g)
        self.ultimul_gol = g

    # ---------- proba procesului ----------
    def proba_proces(self) -> dict:
        cpu1 = (time.process_time(), time.time())
        dcpu, dwall = cpu1[0] - self._cpu0[0], cpu1[1] - self._cpu0[1]
        self._cpu0 = cpu1
        out = {"cpu_pct": round(100.0 * dcpu / dwall, 1) if dwall > 0 else None, "nuclee": os.cpu_count(),
               "ram_mb": None, "fire": threading.active_count(), "db_mb": None, "wal_mb": None}
        r = _ram_mb()
        out["ram_mb"] = round(r, 1) if r is not None else None
        try:
            p = str(getattr(self.store, "path", "") or "")
            if p and os.path.exists(p):
                out["db_mb"] = round(os.path.getsize(p) / 1e6, 1)
                out["wal_mb"] = round(os.path.getsize(p + "-wal") / 1e6, 1) if os.path.exists(p + "-wal") else 0.0
        except Exception:
            pass
        try:   # [24.12] cine consumă procesorul și cât se așteaptă după GIL, pe fereastra încheiată
            if self.harta is not None:
                out.update(self.harta.ia())
        except Exception:
            pass
        return out

    # ---------- scrierea ferestrei ----------
    def randuri(self, fereastra: int = None) -> list:
        """Rândurile ferestrei curente (fără a le scrie)."""
        fer = self._fer if fereastra is None else fereastra
        now_ms = int(self.ceas() * 1000)
        rows = []
        with self._lock:
            for pas, lst in sorted(self._probe.items()):
                if not lst:
                    continue
                hist = {}
                for x in lst:
                    b = _bin(x)
                    hist[str(b)] = hist.get(str(b), 0) + 1
                det = None
                if pas == "stopuri" and self._goluri:
                    det = json.dumps({"goluri": self._goluri, "prag_s": self.prag_s}, ensure_ascii=False)
                rows.append((fer, pas, len(lst), int(self._erori.get(pas, 0)), cuantila(lst, 0.50), cuantila(lst, 0.95),
                             cuantila(lst, 0.99), float(self._max.get(pas, max(lst))), float(sum(lst)),
                             json.dumps(hist, separators=(",", ":")), det, now_ms))
            if self._goluri and not any(r[1] == "stopuri" for r in rows):   # gol de repornire fără alte măsurători
                rows.append((fer, "stopuri", 0, 0, None, None, None, None, 0.0, "{}",
                             json.dumps({"goluri": self._goluri, "prag_s": self.prag_s}, ensure_ascii=False), now_ms))
        return rows

    def scrie(self, acum: float = None, fortat: bool = False) -> int:
        """La schimbarea ferestrei (sau forțat): rândurile ferestrei încheiate + proba procesului. Nu ridică excepții."""
        acum = self.ceas() if acum is None else float(acum)
        fer_noua = self._fereastra(acum)
        if fer_noua == self._fer and not fortat:
            return 0
        rows = self.randuri()
        rows.append((self._fer, "proces", 1, 0, None, None, None, None, None, None,
                     json.dumps(self.proba_proces(), ensure_ascii=False), int(acum * 1000)))
        n = 0
        if self.store is not None:
            try:
                self.store.execute(SCHEMA)
                self.store.executemany("INSERT OR IGNORE INTO performanta VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", rows)
                n = len(rows)
                self.scrise += n
            except Exception:
                n = 0
        with self._lock:
            self._fer = fer_noua
            self._probe, self._erori, self._max, self._goluri = {}, {}, {}, []
        return n


def instaleaza(engine):
    """Învelește pașii buclei principale cu cronometrul (o singură dată). Se cheamă din `Engine.run`, în firul buclei,
    deci testele care cheamă direct `tick` / `on_bar` nu sunt atinse. Nu ridică excepții."""
    c = getattr(engine, "_cronometru", None)
    if c is not None:
        return c
    try:
        mod = (getattr(engine, "s", None) or {}).get("mod", "simulare")
    except Exception:
        mod = "simulare"
    c = Cronometru(getattr(engine, "store", None), mod=mod)
    engine._cronometru = c
    if getattr(engine, "fast_test", True) is False:
        try:
            from .harta_fire import Harta
            c.harta = Harta().porneste()
        except Exception:  # noqa: BLE001 — harta lipsește, restul cronometrului merge
            c.harta = None
    perf = time.perf_counter

    def _pozitii():
        try:
            return len(engine.broker.positions)
        except Exception:
            return 0

    def _ultim_equity():
        try:
            r = engine.store.query("SELECT MAX(ts) FROM equity WHERE mode=?", (engine.s.get("mod", "simulare"),))
            return float(r[0][0]) if r and r[0][0] is not None else None
        except Exception:
            return None

    def _inveleste(obj, nume, pas, orice_fir=False):
        orig = getattr(obj, nume, None)
        if orig is None or getattr(orig, "_cronometrat", False):
            return

        def f(*a, **k):
            bucla = c._al_buclei()
            if not bucla and not orice_fir:
                return orig(*a, **k)
            t0, ok = perf(), False
            try:
                r = orig(*a, **k)
                ok = True
                return r
            finally:
                try:  # (A8 pasul 2) în alt fir: durata se măsoară, dar nu mai intră în timpul buclei
                    c.inregistreaza(pas, (perf() - t0) * 1000.0, eroare=not ok, in_bucla=bucla)
                except Exception:
                    pass
        f._cronometrat = True
        setattr(obj, nume, f)

    orig_tick = engine.tick

    def tick(*a, **k):
        if not c._al_buclei() and threading.current_thread() is not getattr(engine, "_fir_control", None):
            return orig_tick(*a, **k)
        t0, ok = perf(), False
        try:
            r = orig_tick(*a, **k)
            ok = True
            return r
        finally:
            try:
                ue = _ultim_equity() if (ok and c._prima) else None
                c.tick_terminat(ok, _pozitii(), (perf() - t0) * 1000.0, ultim_equity_s=ue)
                if not hasattr(engine, "_masurari"):
                    c.scrie()
            except Exception:
                pass
    tick._cronometrat = True
    engine.tick = tick

    orig_on_bar = engine.on_bar

    def on_bar(*a, **k):
        if not c._al_buclei():
            return orig_on_bar(*a, **k)
        c._bara_reluata = getattr(engine, "_funded_bar", None) is None   # prima bară după repornire: deja decisă
        c._t_bara = perf()
        t0, ok = perf(), False
        try:
            r = orig_on_bar(*a, **k)
            ok = True
            return r
        finally:
            try:
                c.inregistreaza("bara", (perf() - t0) * 1000.0, eroare=not ok)
            except Exception:
                pass
            c._t_bara = None
    on_bar._cronometrat = True
    engine.on_bar = on_bar

    orig_trade = engine.trade

    def trade(*a, **k):
        if not c._al_buclei():
            return orig_trade(*a, **k)
        t0, ok = perf(), False
        try:
            r = orig_trade(*a, **k)
            ok = True
            return r
        finally:
            try:
                c.inregistreaza("tranzactionare", (perf() - t0) * 1000.0, eroare=not ok)
                lb = getattr(engine, "last_bar_ts", None)
                if c._t_bara is not None and lb and lb != c._ultima_bara:
                    c._ultima_bara = lb
                    if not c._bara_reluata:
                        c.inregistreaza("bara_pana_la_decizie", (perf() - c._t_bara) * 1000.0, in_bucla=False)
                        c.inregistreaza("decizie_dupa_inchidere",
                                        max(0.0, c.ceas() * 1000.0 - (lb + engine.bar_ms)), in_bucla=False)
            except Exception:
                pass
    trade._cronometrat = True
    engine.trade = trade

    _inveleste(engine, "check_important_news", "stiri_rapide")
    news = getattr(engine, "news", None)
    if news is not None:
        _inveleste(news, "collect", "stiri", orice_fir=True)   # (A8 pasul 2) citirea rulează în firul știrilor
        _inveleste(news, "update_reactions", "reactii", orice_fir=True)   # (A8 pasul 3) în firul reacțiilor
    # (A8 pasul 3) etapele barei: unde se duc cele 12–21 s (ținta mandatului: decizia sub 1 s p95)
    _inveleste(engine, "update_candles", "lumanari", orice_fir=True)    # în firul lumânărilor (sau în bară, forțat)
    _inveleste(engine, "build_features", "trasaturi")
    if getattr(engine, "brain", None) is not None:
        _inveleste(engine.brain, "voices", "voci")
    if getattr(engine, "lab", None) is not None:
        _inveleste(engine.lab, "step", "laborator")
    # [24.12] restul barei și al știrilor, pe bucăți: din „bara” și „stiri” se vedea numai totalul (până la 1.091 s și 957 s)
    if getattr(engine, "brain", None) is not None:
        for nume, pas in (("decide", "decizia"), ("learn_from_outcomes", "invatare"), ("masoara_amanate", "masuratori")):
            _inveleste(engine.brain, nume, pas)
    for nume, pas in (("_m17_pas", "portofolii_m17"), ("_m11_pas", "comparatie_m11")):
        _inveleste(engine, nume, pas)
    if news is not None:
        for nume, pas in (("fetch_rss", "stiri_citire"), ("ingest", "stiri_scriere"), ("sanatate_dupa_ciclu", "stiri_sanatate")):
            _inveleste(news, nume, pas, orice_fir=True)
    return c


# ---------- raportul pe 24 h (C12 și panoul) ----------
def _q(store, sql, params=()):
    try:
        return store.query(sql, params)
    except Exception:
        return []


def raport(store, acum_ms: int = None, ore: int = 24) -> dict:
    """Unește ferestrele din ultimele `ore`: cuantile din histograme, golurile stopurilor, procesul și baza."""
    acum = int(acum_ms or time.time() * 1000)
    t0 = acum - ore * 3_600_000
    rows = _q(store, "SELECT fereastra, pas, n, erori, max_ms, total_ms, hist, detalii FROM performanta "
                     "WHERE fereastra >= ? AND fereastra <= ? ORDER BY fereastra", (t0, acum))
    if not rows:
        return {"ferestre": 0}
    pasi, goluri, proc = {}, [], []
    ferestre = set()
    for fer, pas, n, err, mx, tot, hist, det in rows:
        ferestre.add(int(fer))
        if pas == "proces":
            try:
                d = json.loads(det or "{}")
                d["fereastra"] = int(fer)
                proc.append(d)
            except Exception:
                pass
            continue
        p = pasi.setdefault(pas, {"n": 0, "erori": 0, "max_ms": 0.0, "total_ms": 0.0, "hist": {}})
        p["n"] += int(n or 0)
        p["erori"] += int(err or 0)
        p["max_ms"] = max(p["max_ms"], float(mx or 0.0))
        p["total_ms"] += float(tot or 0.0)
        try:
            for k, v in json.loads(hist or "{}").items():
                p["hist"][k] = p["hist"].get(k, 0) + int(v)
        except Exception:
            pass
        if pas == "stopuri" and det:
            try:
                goluri += json.loads(det).get("goluri", [])
            except Exception:
                pass
    out = {"ferestre": len(ferestre), "de_la": min(ferestre), "pana_la": max(ferestre), "pasi": {}, "goluri": goluri,
           "prag_s": PRAG_STOP_S}
    for pas, p in pasi.items():
        mx = p["max_ms"] or None
        out["pasi"][pas] = {"n": p["n"], "erori": p["erori"], "p50_ms": cuantila_hist(p["hist"], 0.50, mx),
                            "p95_ms": cuantila_hist(p["hist"], 0.95, mx), "p99_ms": cuantila_hist(p["hist"], 0.99, mx),
                            "max_ms": mx, "total_ms": round(p["total_ms"], 1),
                         "peste_5s": numar_peste(p["hist"], 5000.0), "peste_10s": numar_peste(p["hist"], 10000.0)}
    if proc:
        cpu = [d["cpu_pct"] for d in proc if d.get("cpu_pct") is not None]
        ram = [d["ram_mb"] for d in proc if d.get("ram_mb") is not None]
        db = [(d["fereastra"], (d.get("db_mb") or 0.0) + (d.get("wal_mb") or 0.0)) for d in proc
              if d.get("db_mb") is not None]
        out["proces"] = {"cpu_pct_mediu": round(sum(cpu) / len(cpu), 1) if cpu else None,
                         "cpu_pct_max": max(cpu) if cpu else None, "ram_mb_max": max(ram) if ram else None,
                         "fire_max": max((d.get("fire") or 0) for d in proc), "nuclee": proc[-1].get("nuclee"),
                         "db_mb": db[-1][1] if db else None}
        if len(db) >= 2 and db[-1][0] > db[0][0]:
            zile = (db[-1][0] - db[0][0]) / 86_400_000
            out["proces"]["db_crestere_mb_zi"] = round((db[-1][1] - db[0][1]) / zile, 1) if zile >= 1 / 24 else None
    return out


def _s(ms):
    return None if ms is None else round(ms / 1000.0, 1)


def numar_peste(hist: dict, prag_ms: float) -> int:
    """Câte măsurători dintr-o histogramă unită trec de `prag_ms` (mijlocul treptei; rezoluție ±9%)."""
    n = 0
    for k, v in (hist or {}).items():
        try:
            if _val_bin(int(k)) > float(prag_ms):
                n += int(v)
        except Exception:
            pass
    return n


def control_c12(store, acum_ms: int = None) -> tuple:
    """(populație, excepții, detalii, cifra, de_proiectare) pentru C12 pe ultimele 24 h."""
    r = raport(store, acum_ms)
    if not r.get("ferestre"):
        return 0, 0, [], {"ferestre": 0, "nota": "nicio măsurătoare încă (cronometrul pornește cu bucla aplicației)"}, False
    P = r["pasi"]
    st, bu, tk = P.get("stopuri", {}), P.get("bucla", {}), P.get("tick", {})
    goluri = sorted(r["goluri"], key=lambda g: g.get("de_la", 0))
    det = []
    for g in goluri[:8]:
        a = time.strftime("%d.%m %H:%M:%S", time.gmtime(g["de_la"]))
        b = time.strftime("%H:%M:%S", time.gmtime(g["pana_la"]))
        extra = []
        if g.get("tick_esuate"):
            extra.append(f"tick eșuat ×{g['tick_esuate']}")
        if g.get("pasi_s"):
            extra.append(", ".join(f"{k} {v:.1f} s" for k, v in g["pasi_s"].items()))
        if g.get("neexplicat_s"):
            extra.append(f"neexplicat {g['neexplicat_s']:.1f} s")
        det.append(f"{a}–{b} UTC: stopuri neverificate {g['s']:.0f} s, {g['pozitii']} poziții deschise; "
                   f"cauza: {g['cauza']}" + (f" ({'; '.join(extra)})" if extra else ""))
    cifra = {"ferestre": r["ferestre"], "ore_masurate": round(r["ferestre"] * FEREASTRA_MS / 3_600_000, 1),
             "prag_s": PRAG_STOP_S, "goluri": len(goluri),
             "goluri_s": round(sum(g["s"] for g in goluri), 1),
             "stopuri_p50_s": _s(st.get("p50_ms")), "stopuri_p95_s": _s(st.get("p95_ms")),
             "stopuri_p99_s": _s(st.get("p99_ms")), "stopuri_max_s": _s(st.get("max_ms")),
             "verificari_cu_pozitii": st.get("n", 0), "bucla_p95_s": _s(bu.get("p95_ms")),
             "stopuri_peste_5s": st.get("peste_5s", 0), "stopuri_peste_10s": st.get("peste_10s", 0),
             "tick_p95_ms": round(tk["p95_ms"], 1) if tk.get("p95_ms") is not None else None,
             "tick_esuate": tk.get("erori", 0)}
    for pas in ("decizie_dupa_inchidere", "bara_pana_la_decizie", "bara", "lumanari", "trasaturi", "voci", "laborator",
                "stiri", "stiri_rapide", "reactii"):
        if pas in P:
            cifra[f"{pas}_p50_s"], cifra[f"{pas}_p95_s"] = _s(P[pas]["p50_ms"]), _s(P[pas]["p95_ms"])
    if "proces" in r:
        cifra.update(r["proces"])
    pop = int(st.get("n", 0)) + sum(1 for g in goluri if g.get("cauza") == "repornire")
    # de proiectare: toate golurile vin din pașii buclei (stopurile stau în același fir cu bara / știrile / reacțiile)
    proiectare = bool(goluri) and all(str(g.get("cauza", "")).startswith("bucla ocupată") for g in goluri)
    return max(pop, len(goluri)), len(goluri), det, cifra, proiectare
