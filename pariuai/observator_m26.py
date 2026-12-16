"""[M26 §2–§3] Ciclul permanent 60 → 60: observă fiecare secundă, prezice ora următoare în fiecare minut, notează la maturitate,
învață din fiecare etichetă matură, investighează greșelile. Exclusiv simulare: nicio comandă, nicio poziție, niciun cont.

La fiecare secundă (`pas`):
- se verifică TOATE piețele catalogului valabil atunci (inclusiv cele fără poziții și cele fără mesaje): secunda cu o cotație
  nouă (ora cotației mai mare decât ultima văzută) primește mijlocul și spreadul; secunda fără date noi rămâne marcată 0 —
  ultimul preț NU se repetă ca tranzacție; volumul vine numai din tranzacțiile reale (fluxul „trade”), nu din diferența
  volumelor mobile de 24 h;
- cozi circulare de 3.600 de secunde; agregatele de 5 s și 1 minut din coadă, iar barele de minut închise (24 h în memorie,
  toate pe disc) dau agregatele de 5, 15, 60 de minute, 6 și 24 h;
- scorul de anomalie incremental (randament pe 5 s față de volatilitatea EWMA, spread, volatilitatea pe 60 s, participarea
  pieței); la trecerea pragului ÎNGHEȚAT pe sesiune (ziua UTC) se emite imediat o predicție de eveniment, deduplicată pe episod.
La fiecare minut UTC: se închide bara, se emite prognoza pe fiecare pereche cu barele ultimei ore (context lung separat),
se notează prognozele de acum 60 de minute (scor înghețat, ÎNAINTE de actualizare), apoi modelul campion învață online (E26-M41),
cu checkpoint atomic (ponderi + cursor) — o etichetă actualizează o singură dată, și după repornire.
Cohorta de la minutul 00 (ferestre fără suprapunere) primește și execuția virtuală: intrarea la prima cotație STRICT după
emitere + latență, ieșirea la prima cotație după sfârșitul orei, comisioane, spread și finanțare (anunțată; revizuită când
sosește cea decontată). Fișele episoadelor (salt ratat, sens invers, semnal tardiv, semnal fals, captat, pierdere evitată) se
scriu numai pe cohorta 00, cu cauza verificabilă de date/execuție înaintea ipotezelor de model.
"""
from __future__ import annotations

import json
import math
import os
import sqlite3
import threading
import time
import warnings
import zlib
from collections import deque
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from . import model_m26 as MM

SEC = 3600
MIN_BARE_ORA = 45
LATENTA_S = 2
INTRARE_TOLERANTA_S = 30       # [audit §1] prima cotație după emitere + 2 s; mai târziu de atât → intrare incertă (fără preț inventat)
IESIRE_TOLERANTA_S = 300       # ieșirea la prima cotație după termen; mai târziu de 5 min → rezultat incert
SPATIU_MINIM_GB = 2.0          # sub acest spațiu liber pe discul datelor: cercetarea grea se oprește și se semnalează
COHORTA = 3600
NB = 9                      # o, h, l, c, spread_mediu, n_noi, n_verificate, vol_usd, n_tranzactii
PRAG_ALERTA_INITIAL = 9.0
TINTA_ALERTE_ZI = 60
LR_DEFAULT = 0.02


def _zi(t_s: int) -> str:
    return datetime.fromtimestamp(t_s, timezone.utc).strftime("%Y-%m-%d")


def _blob(a, dt=np.float32):
    a = np.ascontiguousarray(np.asarray(a, dt))
    return zlib.compress(a.tobytes(), 1), json.dumps(list(a.shape))


def _arr(b, shape, dt=np.float32):
    return np.frombuffer(zlib.decompress(b), dt).reshape(json.loads(shape))


def _baza(sym: str) -> str:
    s = sym.split("/")[0]
    if s.startswith("PF_"):
        s = s[3:-3] if s.endswith("USD") else s[3:]
    return {"XBT": "BTC"}.get(s.upper(), s.upper())


class Partitii:
    """Stocare coloanară partiționată pe zile: un rând pe minut cu tablouri comprimate pe toate piețele; scriere în loturi."""

    def __init__(self, dosar: Path):
        self.dosar = Path(dosar) / "zi"
        self.dosar.mkdir(parents=True, exist_ok=True)
        self._con = {}
        self._lock = threading.Lock()

    def con(self, zi: str):
        with self._lock:
            c = self._con.get(zi)
            if c is None:
                c = sqlite3.connect(str(self.dosar / f"{zi}.db"), timeout=10, check_same_thread=False)
                c.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS bare (minut INTEGER PRIMARY KEY, simboluri_v INTEGER, forma TEXT, blob BLOB);
                CREATE TABLE IF NOT EXISTS prognoza (minut INTEGER PRIMARY KEY, versiune TEXT, simboluri_v INTEGER, emis_la REAL,
                    feature_hash TEXT, f_forma TEXT, f BLOB, o_forma TEXT, o BLOB, alegere BLOB, motiv BLOB, prag BLOB, calitate BLOB);
                CREATE TABLE IF NOT EXISTS eticheta (minut INTEGER PRIMARY KEY, label_end INTEGER, label_available_at REAL,
                    forma TEXT, blob BLOB);
                CREATE TABLE IF NOT EXISTS scor_minut (minut INTEGER PRIMARY KEY, versiune TEXT, cohorta INTEGER, n INTEGER,
                    brier REAL, ll REAL, bu REAL, bu_baza REAL, saltur INTEGER, alarme_false INTEGER, ratate INTEGER, prinse INTEGER);
                CREATE TABLE IF NOT EXISTS alerta (episode_id TEXT PRIMARY KEY, t INTEGER, simbol TEXT, scor REAL, sens INTEGER,
                    mid REAL, prag REAL, componente TEXT, p_continuare REAL);
                CREATE TABLE IF NOT EXISTS alerta_eval (episode_id TEXT PRIMARY KEY, t_eval INTEGER, miscare_pb REAL, continua INTEGER);
                CREATE TABLE IF NOT EXISTS economic (forecast_id TEXT, revizie INTEGER, simbol TEXT, emitted_at INTEGER,
                    first_executable_at REAL, label_end INTEGER, iesire_la REAL, alegere INTEGER, net_long REAL, net_short REAL,
                    net_ales REAL, r60 REAL, finantare TEXT, costs TEXT, data_quality TEXT, version_id TEXT, disponibil_la REAL,
                    PRIMARY KEY (forecast_id, revizie));
                CREATE TABLE IF NOT EXISTS episod (id TEXT PRIMARY KEY, minut INTEGER, simbol TEXT, tip TEXT, cauza TEXT,
                    ipoteze TEXT, corp TEXT);
                CREATE TABLE IF NOT EXISTS econ_viu (fid TEXT PRIMARY KEY, E INTEGER, corp TEXT, intrare TEXT);
                """)
                self._con[zi] = c
                for k in [k for k in sorted(self._con) if k != zi][:-2]:   # cel mult 3 zile deschise, niciodată cea cerută acum
                    try:
                        self._con.pop(k).close()
                    except Exception:  # noqa: BLE001
                        pass
            return c

    def zile(self):
        return sorted(p.stem for p in self.dosar.glob("*.db"))

    def octeti(self, zi: str) -> int:
        return sum(f.stat().st_size for f in self.dosar.glob(f"{zi}.db*") if f.exists())

    def sterge_vechi(self, pastreaza_zile: int, azi: str, log=None) -> dict:
        """Curăță telemetria brută veche NUMAI după importul verificat al rezultatelor economice în registrul durabil
        (registru_m26). Import eșuat → partiția rămâne și se semnalează."""
        from . import registru_m26
        rez = {"sterse": [], "pastrate": []}
        for z in self.zile():
            if z < azi and (datetime.fromisoformat(azi) - datetime.fromisoformat(z)).days > pastreaza_zile:
                with self._lock:
                    c = self._con.get(z)
                    if c is not None:
                        try:
                            c.commit()
                        except Exception:  # noqa: BLE001
                            pass
                imp = registru_m26.importa_zi(self.dosar.parent, self.dosar / f"{z}.db")
                if not imp["ok"]:
                    rez["pastrate"].append({"zi": z, "motiv": imp["motiv"]})
                    if log:
                        log(f"M26: partiția {z} NU a fost ștearsă — {imp['motiv']}", "warn")
                    continue
                rez["sterse"].append(z)
                with self._lock:
                    c = self._con.pop(z, None)
                    if c is not None:
                        c.close()
                for f in self.dosar.glob(f"{z}.db*"):
                    try:
                        f.unlink()
                    except OSError:
                        pass
        return rez


class Observator:
    prag_sesiune = PRAG_ALERTA_INITIAL   # valoare de pornire până la prima înghețare a pragului zilei (observatorul spot nu trece prin _sesiune)
    def __init__(self, dosar, finantare=None, stiri=None, log=None, pastreaza_zile: int = 21):
        self.dosar = Path(dosar)
        self.dosar.mkdir(parents=True, exist_ok=True)
        self.p = Partitii(self.dosar)
        self.finantare = finantare
        self.stiri = stiri
        self.log = log or (lambda m, n="info": None)
        self.pastreaza_zile = pastreaza_zile
        self.lacat = threading.RLock()              # firul secundei și lucrătorul (revizii, generații) nu scriu simultan
        self.meta = sqlite3.connect(str(self.dosar / "observator.db"), timeout=10, check_same_thread=False)
        self.meta.executescript("""
        CREATE TABLE IF NOT EXISTS simboluri (v INTEGER PRIMARY KEY, ts INTEGER, lista TEXT);
        CREATE TABLE IF NOT EXISTS goluri (de_la INTEGER, pana_la INTEGER, motiv TEXT, PRIMARY KEY (de_la, pana_la));
        CREATE TABLE IF NOT EXISTS sesiune (zi TEXT PRIMARY KEY, prag REAL, motiv TEXT, inghetat_la INTEGER);
        CREATE TABLE IF NOT EXISTS puls (k TEXT PRIMARY KEY, v INTEGER);
        """)
        r0 = self.meta.execute("SELECT v FROM puls WHERE k = 'ultima_secunda'").fetchone()
        self._puls_anterior = r0[0] if r0 else None
        self.sym, self.ix, self.sym_v = [], {}, 0
        r = self.meta.execute("SELECT v, lista FROM simboluri ORDER BY v DESC LIMIT 1").fetchone()
        if r:
            self.sym_v = r[0]
            self.sym = json.loads(r[1])
            self.ix = {s: i for i, s in enumerate(self.sym)}
        n = len(self.sym)
        self.mid = np.full((SEC, n), np.nan, np.float32)
        self.spr = np.full((SEC, n), np.nan, np.float32)
        self.flag = np.zeros((SEC, n), np.int8)
        self.ult_t = np.zeros(n)
        self.ult_mid = np.full(n, np.nan)
        self.var1 = np.full(n, np.nan)
        self.n1 = np.zeros(n)
        self.sp_m = np.full(n, np.nan)
        self.sp_v = np.full(n, np.nan)
        self.ep_activ = {}                          # simbol -> (episode_id, ultima secundă peste prag/2)
        self.alerte_ora = deque()                   # (t, i) pentru anomalii_1h
        self.bara = None                            # bara minutului curent
        self.bara_min = None
        self.ist = deque(maxlen=1440)               # (minut, n×NB)
        self.ist_sym_v = deque(maxlen=1440)
        self.prog = {}                              # minut -> dict (ultimele ~70 de minute, pentru etichete și fișe)
        self.econ = {}                              # forecast_id -> stare
        self.ult_sec = None
        self.durate = deque(maxlen=3600)
        self.intarzieri = deque(maxlen=3600)
        self.carte = {}
        self.vol_sec = None
        self.secunde_ratate = 0
        self.alerte_noi = 0
        self.suspendat_antrenare = False
        self.histo = np.zeros(200)                  # histograma maximelor de scor pe simbol-minut (sesiunea curentă)
        self.max_min = np.zeros(n)
        self.fmin = None
        # Diagnostic în RAM. Un singur scriitor. Prognozele și etichetele publicate sunt imuabile.
        self.monitor_pasi = deque(maxlen=60)
        self.monitor_prognoza = self.monitor_notare = None
        self._ckpt_f = self.dosar / "model_curent.json"
        self.stare_ckpt = self._incarca_checkpoint()
        self._reincarca_bare()

    # ------------------------------------------------------------------ checkpoint
    def _incarca_checkpoint(self):
        for f in [self._ckpt_f] + sorted(self.dosar.glob("model_curent.*.bak"), reverse=True):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
                if d.get("sha") == MM.sha_model(d["model"]) and MM.sanatos(d["model"]):
                    if f != self._ckpt_f:
                        self.log(f"M26: checkpoint stricat, restaurat {f.name}", "warn")
                        d["restaurat_din"] = f.name
                    return d
            except Exception:  # noqa: BLE001
                continue
        m = MM.model_nou(MM.config_baza())
        return dict(model=m, sha=MM.sha_model(m), versiune="campion-0", parinte=None, cursor=0, n_up=0, n_baza=0,
                    alerta_beta={"1": [1, 1], "-1": [1, 1]}, ultima_invatare=None, restaurari=0)

    def _scrie_checkpoint(self):
        d = self.stare_ckpt
        d["sha"] = MM.sha_model(d["model"])
        if not MM.sanatos(d["model"]):
            raise ValueError("model nesănătos (NaN/inf): nu se scrie")
        tmp = self._ckpt_f.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, default=float), encoding="utf-8")
        os.replace(tmp, self._ckpt_f)
        minut = int(d.get("cursor") or 0)
        if minut and minut % 3600 == 0:                 # o copie sănătoasă pe oră, ultimele 6
            bak = self.dosar / f"model_curent.{minut}.bak"
            bak.write_text(json.dumps(d, default=float), encoding="utf-8")
            for f in sorted(self.dosar.glob("model_curent.*.bak"))[:-6]:
                f.unlink(missing_ok=True)

    def inlocuieste_campion(self, model: dict, versiune: str, parinte: str | None, motiv: str):
        """Folosit de generații la termenul fix (sau la restaurare): ponderile noi, același cursor (nicio etichetă refolosită)."""
        if not MM.sanatos(model):
            return False
        if (model.get("cfg") or {}).get("segment"):
            # [audit §2] observatorul aplică un singur model pe toate piețele; un specialist pe segment ar decide și în afara
            # segmentului altfel decât la evaluare (unde în afara lui răspunde părintele) → refuzat până la paritate
            self.log(f"M26: specialistul {versiune} nu înlocuiește campionul (paritate evaluare/observator)", "warn")
            return False
        with self.lacat:
            return self._inlocuieste(model, versiune, parinte, motiv)

    def _inlocuieste(self, model, versiune, parinte, motiv):
        self.stare_ckpt.update(model=model, versiune=versiune, parinte=parinte, motiv_versiune=motiv)
        self._scrie_checkpoint()
        return True

    # ------------------------------------------------------------------ catalog
    def set_catalog(self, simboluri, acum_s: int):
        noi = [s for s in sorted(set(simboluri)) if s not in self.ix]
        if not noi:
            return
        self.sym = self.sym + noi
        self.ix = {s: i for i, s in enumerate(self.sym)}
        self.sym_v += 1
        self.meta.execute("INSERT OR REPLACE INTO simboluri VALUES (?,?,?)", (self.sym_v, int(acum_s), json.dumps(self.sym)))
        self.meta.commit()
        k = len(noi)
        self.mid = np.c_[self.mid, np.full((SEC, k), np.nan, np.float32)]
        self.spr = np.c_[self.spr, np.full((SEC, k), np.nan, np.float32)]
        self.flag = np.c_[self.flag, np.zeros((SEC, k), np.int8)]
        for a in ("ult_t", "n1", "max_min"):
            setattr(self, a, np.r_[getattr(self, a), np.zeros(k)])
        for a in ("ult_mid", "var1", "sp_m", "sp_v"):
            setattr(self, a, np.r_[getattr(self, a), np.full(k, np.nan)])
        if self.bara is not None:
            self.bara = np.r_[self.bara, self._bara_goala(k)]
        self.vol60 = None

    def _bara_goala(self, n):
        b = np.full((n, NB), np.nan)
        b[:, 5:] = 0.0
        return b

    def _reincarca_bare(self):
        """După repornire: barele ultimelor 24 h din partiții (trăsăturile depind numai de bare închise)."""
        n = len(self.sym)
        for z in self.p.zile()[-2:]:
            c = self.p.con(z)
            for minut, v, forma, b in c.execute("SELECT minut, simboluri_v, forma, blob FROM bare ORDER BY minut"):
                a = _arr(b, forma).astype(float)
                if a.shape[0] < n:
                    a = np.r_[a, self._bara_goala(n - a.shape[0])]
                self.ist.append((minut, a))
        for z in self.p.zile()[-2:]:
            c = self.p.con(z)
            for row in c.execute("SELECT minut, versiune, f_forma, f, o_forma, o, alegere, motiv, prag, calitate FROM prognoza "
                                 "ORDER BY minut DESC LIMIT 70"):
                self.prog[row[0]] = self._prog_din(row)
        self._reincarca_econ()

    def _reincarca_econ(self):
        """[audit §1] Execuțiile virtuale în curs la repornire: aceleași identificatoare și ore originale, fiecare caz
        reconciliat o singură dată (numai cele fără rând `economic`). Intrarea pierdută / ieșirea târzie → incert, în _econ_pas."""
        for z in self.p.zile()[-2:]:
            c = self.p.con(z)
            for fid, E, corp, intr in c.execute("SELECT fid, E, corp, intrare FROM econ_viu v WHERE NOT EXISTS "
                                                "(SELECT 1 FROM economic x WHERE x.forecast_id = v.fid)"):
                try:
                    e = json.loads(corp)
                    e["intrare"] = json.loads(intr) if intr else None
                    e["restaurat"] = True
                    if e.get("s") in self.ix:
                        e["i"] = self.ix[e["s"]]
                        self.econ[fid] = e
                except Exception:  # noqa: BLE001
                    continue

    def _verifica_spatiu(self) -> bool:
        """[audit §1] Lipsă de spațiu: oprește întâi cercetarea grea (suspendat_antrenare) și semnalează."""
        import shutil
        try:
            liber = shutil.disk_usage(str(self.dosar)).free / 2**30
        except OSError:
            return True
        self.spatiu_critic = liber < SPATIU_MINIM_GB
        if self.spatiu_critic:
            self.suspendat_antrenare = True
            self.log(f"M26: spațiu liber {liber:.1f} GiB < {SPATIU_MINIM_GB:g} GiB — cercetarea grea e oprită", "warn")
        return not self.spatiu_critic

    def _prog_din(self, row):
        minut, ver, ff, f, of, o, a, m, p, q = row
        return dict(minut=minut, versiune=ver, F=_arr(f, ff).astype(float), out=_arr(o, of).astype(float),
                    alegere=np.frombuffer(zlib.decompress(a), np.int8), motiv=np.frombuffer(zlib.decompress(m), np.int8),
                    prag=np.frombuffer(zlib.decompress(p), np.float32).astype(float), calitate=np.frombuffer(zlib.decompress(q), np.int8))

    # ------------------------------------------------------------------ secunda
    def pas(self, tickers: dict, acum: float, tranzactii: dict | None = None, carte: dict | None = None) -> dict:
        with self.lacat:
            return self._pas(tickers, acum, tranzactii, carte)

    def _pas(self, tickers, acum, tranzactii=None, carte=None) -> dict:
        t0 = time.perf_counter()
        sec = int(acum)
        self._t = float(acum)                       # ceasul (real sau virtual): toate orele scrise vin din el, nu din time.time()
        if self.ult_sec is not None and sec <= self.ult_sec:
            return {}
        if not self.sym:
            self.set_catalog(list(tickers), sec)
        elif any(s not in self.ix for s in tickers):
            self.set_catalog(list(tickers), sec)
        n = len(self.sym)
        if self.ult_sec is None and self._puls_anterior is not None and sec > self._puls_anterior + 1:
            self.meta.execute("INSERT OR IGNORE INTO goluri VALUES (?,?,?)",          # repornire: golul de la ultimul puls salvat
                              (self._puls_anterior + 1, sec - 1, "repornire (cădere sau oprire); minutul în curs pierdut"))
            self.meta.commit()
            self.secunde_ratate += sec - self._puls_anterior - 1
        if self.ult_sec is not None and sec > self.ult_sec + 1:
            lipsa = sec - self.ult_sec - 1
            self.secunde_ratate += lipsa
            for s_ in range(self.ult_sec + 1, min(sec, self.ult_sec + 1 + SEC)):
                self.mid[s_ % SEC] = np.nan
                self.spr[s_ % SEC] = np.nan
                self.flag[s_ % SEC] = 0
            if lipsa >= 5:
                self.meta.execute("INSERT OR IGNORE INTO goluri VALUES (?,?,?)", (self.ult_sec + 1, sec - 1, "secunde fără verificare"))
                self.meta.commit()
        m_nou = sec // 60 * 60
        if self.bara_min is None:
            self.bara_min = m_nou
            self.bara = self._bara_goala(n)
            self._sesiune(sec)
        elif m_nou > self.bara_min:
            self._la_minut(m_nou, sec)
        # cotațiile noi
        mid = np.full(n, np.nan)
        spr = np.full(n, np.nan)
        noi = np.zeros(n, bool)
        for s, x in tickers.items():
            i = self.ix.get(s)
            if i is None:
                continue
            b, a = x.get("bid"), x.get("ask")
            t = x.get("ts_server") or x.get("ts_primit") or x.get("ts")
            if not b or not a or b <= 0 or a < b or t is None or t <= self.ult_t[i] or t > acum + 5:
                continue
            self.ult_t[i] = t
            mid[i] = (a + b) / 2
            spr[i] = (a - b) / mid[i]
            noi[i] = True
        k = sec % SEC
        self.mid[k] = mid
        self.spr[k] = spr
        self.flag[k] = noi
        rapid = getattr(self, "rapid", None)
        if rapid is not None:
            try:
                rapid.pas(sec, self.sym, mid, spr, noi, self.ult_t)
            except Exception as exc:  # Cercetarea scurtă nu oprește observatorul de o oră.
                rapid.stare = dict(ts=sec, eroare=type(exc).__name__)
        B = self.bara
        if B.shape[0] < n:
            self.bara = B = np.r_[B, self._bara_goala(n - B.shape[0])]
        B[:, 6] += 1
        if noi.any():
            v = noi
            B[v, 0] = np.where(np.isnan(B[v, 0]), mid[v], B[v, 0])
            B[v, 1] = np.fmax(B[v, 1], mid[v])
            B[v, 2] = np.fmin(B[v, 2], mid[v])
            B[v, 3] = mid[v]
            B[v, 4] = np.where(np.isnan(B[v, 4]), spr[v], B[v, 4] + (spr[v] - B[v, 4]) / (B[v, 5] + 1))
            B[v, 5] += 1
        for s, L in (tranzactii or {}).items():
            i = self.ix.get(s)
            if i is not None and L:
                B[i, 7] += sum(px * q for _, _, px, q, _ in L)
                B[i, 8] += len(L)
        if carte:
            self.carte = {s: v for s, v in carte.items()}
        alerte = self._anomalii(sec, mid, spr, noi)
        self._econ_pas(sec, tickers, mid, spr, noi)
        self.ult_sec = sec
        d = time.perf_counter() - t0
        self.durate.append(d)
        self.intarzieri.append(max(0.0, time.time() - acum) if abs(time.time() - acum) < 3600 else 0.0)
        self.monitor_pasi.append((sec, n, int(noi.sum()), round(d * 1000, 3), len(alerte)))
        return {"alerte": alerte, "durata_s": d}

    def _anomalii(self, sec, mid, spr, noi):
        """Scorul ușor: |r5| / σ1s·√5 + 0,3·z(spread) + max(0, ln(σ60/σ1s)) + 2·participare; prag înghețat pe sesiune."""
        prev = self.ult_mid
        r1 = np.where(noi & np.isfinite(prev), np.log(np.where(noi, mid, 1.0) / np.where(np.isfinite(prev), prev, 1.0)) * 1e4, np.nan)
        ok = np.isfinite(r1)
        self.var1 = np.where(ok, np.where(np.isfinite(self.var1), 0.999 * self.var1 + 0.001 * r1 ** 2, r1 ** 2 + 1.0), self.var1)
        self.n1 = self.n1 + ok
        self.ult_mid = np.where(noi, mid, prev)
        spb = spr * 1e4
        oks = np.isfinite(spb)
        dm = np.where(oks, spb - np.nan_to_num(self.sp_m, nan=0.0), 0.0)
        self.sp_m = np.where(oks, np.where(np.isfinite(self.sp_m), self.sp_m + 0.002 * dm, spb), self.sp_m)
        self.sp_v = np.where(oks, np.where(np.isfinite(self.sp_v), 0.998 * self.sp_v + 0.002 * dm ** 2, 1.0), self.sp_v)
        W = self.mid[[(sec - j) % SEC for j in range(5, 15)]]          # ultima cotație cunoscută de acum 5…14 s
        okw = np.isfinite(W)
        first = np.argmax(okw, axis=0)
        m5 = np.where(okw.any(0), W[first, np.arange(W.shape[1])], np.nan)
        r5 = np.where(noi & np.isfinite(m5), np.log(np.where(noi, mid, 1.0) / np.where(np.isfinite(m5), m5, 1.0)) * 1e4, np.nan)
        sig = np.sqrt(np.maximum(self.var1, 1e-6))
        z5 = np.abs(r5) / (sig * math.sqrt(5))
        zsp = np.maximum(0.0, (spb - self.sp_m) / np.sqrt(np.maximum(self.sp_v, 1e-6)))
        cald = self.n1 >= 120
        sem = np.sign(np.nan_to_num(r5))
        tari = np.nan_to_num(z5) > 2
        nv = max(int(np.isfinite(r5).sum()), 1)
        part_sus, part_jos = float((tari & (sem > 0)).sum()) / nv, float((tari & (sem < 0)).sum()) / nv
        part = np.where(sem > 0, part_sus, part_jos)
        if sec % 10 == 0:                               # volatilitatea pe 60 s (la 10 s, ieftin)
            w = self.mid[[(sec - j) % SEC for j in range(60, -1, -1)]].astype(float)
            with np.errstate(all="ignore"):
                lw = np.log(w)
                ok = np.isfinite(lw)
                idx = np.maximum.accumulate(np.where(ok, np.arange(len(lw))[:, None], 0), axis=0)
                lf = np.take_along_axis(lw, idx, 0)
                rr = np.where(ok[1:], np.diff(lf, axis=0), np.nan) * 1e4
                cnt = np.isfinite(rr).sum(0)
                self.vol60 = np.where(cnt >= 10, np.sqrt(np.nansum(rr ** 2, 0) / np.maximum(cnt, 1)), np.nan)
        v60 = getattr(self, "vol60", None)
        svol = np.zeros(len(sig)) if v60 is None else np.maximum(0.0, np.log(np.nan_to_num(v60, nan=0.0) / sig + 1e-9))
        scor = np.where(cald & np.isfinite(z5), z5 + 0.3 * np.minimum(zsp, 10) + np.minimum(svol, 5) + 2 * part, 0.0)
        self.max_min = np.maximum(self.max_min[:len(scor)], scor)
        prag = self.prag_sesiune
        out = []
        for i in np.nonzero(scor >= prag)[0]:
            s = self.sym[i]
            ep = self.ep_activ.get(s)
            if ep is not None:
                self.ep_activ[s] = (ep[0], sec)
                continue
            dirr = int(sem[i])
            beta = self.stare_ckpt["alerta_beta"].get(str(dirr), [1, 1])
            eid = f"{s}:{sec}"
            comp = {"z5": round(float(z5[i]), 2), "spread_z": round(float(zsp[i]), 2), "vol": round(float(svol[i]), 2),
                    "participare": round(float(part[i]), 3)}
            self.p.con(_zi(sec)).execute("INSERT OR IGNORE INTO alerta VALUES (?,?,?,?,?,?,?,?,?)",
                                         (eid, sec, s, float(scor[i]), dirr, float(mid[i]), prag, json.dumps(comp), beta[0] / sum(beta)))
            self.ep_activ[s] = (eid, sec)
            self.alerte_ora.append((sec, i))
            self.alerte_noi += 1
            out.append(eid)
        for s, (eid, ultima) in list(self.ep_activ.items()):
            i = self.ix[s]
            if scor[i] >= prag / 2:
                self.ep_activ[s] = (eid, sec)
            elif sec - ultima > 120:
                self.ep_activ.pop(s)
        while self.alerte_ora and self.alerte_ora[0][0] < sec - 3600:
            self.alerte_ora.popleft()
        return out

    def _sesiune(self, sec):
        """Pragul alertelor se îngheață la începutul zilei UTC (din histograma zilei anterioare, pentru ~60 de episoade/zi)."""
        z = _zi(sec)
        r = self.meta.execute("SELECT prag FROM sesiune WHERE zi = ?", (z,)).fetchone()
        if r:
            self.prag_sesiune = r[0]
            return
        h = self.histo
        prag, motiv = PRAG_ALERTA_INITIAL, "valoare inițială (fără istoric)"
        if h.sum() > 1000:
            cum = np.cumsum(h[::-1])[::-1]
            j = int(np.argmax(cum <= TINTA_ALERTE_ZI)) if (cum <= TINTA_ALERTE_ZI).any() else len(h) - 1
            prag, motiv = max(4.0, j * 0.5), f"din histograma zilei anterioare ({int(h.sum())} simbol-minute)"
        self.prag_sesiune = prag
        self.meta.execute("INSERT OR IGNORE INTO sesiune VALUES (?,?,?,?)", (z, prag, motiv, sec))
        self.meta.commit()
        self.histo = np.zeros(200)

    # ------------------------------------------------------------------ minutul
    def _la_minut(self, m_nou, sec):
        m0 = self.bara_min
        if self.max_min.size:
            self.histo += np.bincount(np.clip((self.max_min * 2).astype(int), 0, 199), minlength=200)[:200]
            self.max_min[:] = 0
        b = self.bara
        z = _zi(m0)
        con = self.p.con(z)
        bl, fo = _blob(b)
        con.execute("INSERT OR IGNORE INTO bare VALUES (?,?,?,?)", (m0, self.sym_v, fo, bl))
        self.ist.append((m0, b.copy()))
        for mm in range(m0 + 60, m_nou, 60):                   # minute fără nicio secundă verificată (oprire): bare goale
            g = self._bara_goala(len(self.sym))
            bl, fo = _blob(g)
            self.p.con(_zi(mm)).execute("INSERT OR IGNORE INTO bare VALUES (?,?,?,?)", (mm, self.sym_v, fo, bl))
            self.ist.append((mm, g))
        if m_nou - m0 > 60:
            self.meta.execute("INSERT OR IGNORE INTO goluri VALUES (?,?,?)", (m0 + 60, m_nou - 1, "minute fără date (oprire sau blocaj)"))
        self.meta.execute("INSERT OR REPLACE INTO puls VALUES ('ultima_secunda', ?)", (int(sec - 1),))
        self.meta.commit()
        con.commit()
        self.bara = self._bara_goala(len(self.sym))
        self.bara_min = m_nou
        if _zi(m_nou) != _zi(m0):
            self._sesiune(m_nou)
            self.p.sterge_vechi(self.pastreaza_zile, _zi(m_nou), self.log)
            self._verifica_spatiu()
        t1 = time.perf_counter()
        self._prognoza(m_nou)
        self._etichete(m_nou)
        self._eval_alerte(m_nou)
        self.fmin = time.perf_counter() - t1
        self.monitor_prognoza = (self.sym, self.prog.get(m_nou))

    def _matrice(self):
        """Barele ultimelor 24 h ca tablou (T × n × NB), cu închiderile reportate înainte (fără tranzacții inventate)."""
        n = len(self.sym)
        if not self.ist:
            return None, None
        mins = np.array([m for m, _ in self.ist])
        A = np.full((len(self.ist), n, NB), np.nan)
        for j, (_, b) in enumerate(self.ist):
            A[j, :b.shape[0]] = b
        return mins, A

    def trasaturi(self, E: int):
        """Trăsăturile la emiterea E (secunde, început de minut): numai bare închise înainte de E."""
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return self._trasaturi(E)

    def _trasaturi(self, E: int):
        mins, A = self._matrice()
        n = len(self.sym)
        F = np.full((n, len(MM.TRASATURI)), np.nan)
        cal = np.zeros(n, np.int8)
        if mins is None:
            return F, cal, None
        sel = mins < E
        mins, A = mins[sel], A[sel]
        if len(mins) < 61:
            return F, cal, None
        C = A[:, :, 3]
        valid = np.isfinite(C)
        idx = np.where(valid, np.arange(len(C))[:, None], 0)
        idx = np.maximum.accumulate(idx, axis=0)
        Cf = np.take_along_axis(C, idx, 0)
        Cf[~np.maximum.accumulate(valid, axis=0)] = np.nan
        ora = mins >= E - 3600
        nb = valid[ora].sum(0)
        cal = (nb >= MIN_BARE_ORA).astype(np.int8)
        ref = Cf[~ora][-1] if (~ora).any() else np.full(n, np.nan)
        end = Cf[-1]
        with np.errstate(all="ignore"):
            lg = lambda a, b: np.log(a / b) * 1e4
            F[:, MM.IDX["r60"]] = lg(end, ref)
            F[:, MM.IDX["r15"]] = lg(end, Cf[-16]) if len(Cf) > 16 else np.nan
            F[:, MM.IDX["r5"]] = lg(end, Cf[-6])
            R = np.diff(np.log(Cf), axis=0) * 1e4
            F[:, MM.IDX["rv60"]] = np.sqrt(np.nansum(R[-60:] ** 2, 0))
            nret = np.isfinite(R).sum(0)
            sig_ctx = np.nanstd(R, 0) * math.sqrt(60)
            sig_ctx = np.where(nret >= 360, sig_ctx, np.nan)
            F[:, MM.IDX["ctx_sigma"]] = sig_ctx
            F[:, MM.IDX["compresie"]] = F[:, MM.IDX["rv60"]] / sig_ctx
            S = A[:, :, 4] * 1e4
            F[:, MM.IDX["spread_pb"]] = np.nanmean(S[-5:], 0)
            F[:, MM.IDX["spread_rel"]] = F[:, MM.IDX["spread_pb"]] / np.nanmedian(S, 0)
            F[:, MM.IDX["activ"]] = A[ora, :, 5].sum(0) / np.maximum(A[ora, :, 6].sum(0), 1)
            vh = A[ora, :, 7].sum(0)
            vz = np.nansum(A[:, :, 7], 0) / max(len(A) / 60, 1)
            F[:, MM.IDX["vol_rel"]] = np.where(vz > 0, vh / np.where(vz > 0, vz, 1), 0.0)
            r60 = F[:, MM.IDX["r60"]]
            fin = np.isfinite(r60)
            for i in range(n):
                alt = r60[fin & (np.arange(n) != i)]
                if len(alt) >= 3:
                    F[i, MM.IDX["piata_r60"]] = np.median(alt)
                    F[i, MM.IDX["dispersie"]] = np.std(alt)
            bi = next((self.ix[s] for s in self.sym if _baza(s) == "BTC"), None)
            if bi is not None:
                F[:, MM.IDX["btc_r60"]] = r60[bi]
                F[bi, MM.IDX["btc_r60"]] = 0.0
                F[:, MM.IDX["rel_btc"]] = r60 - F[:, MM.IDX["btc_r60"]]
                if len(Cf) > 31:
                    F[:, MM.IDX["lider_r15_lag"]] = lg(Cf[-16, bi], Cf[-31, bi])
                    F[bi, MM.IDX["lider_r15_lag"]] = 0.0
        an = np.zeros(n)
        for t, i in self.alerte_ora:
            if t >= E - 3600 and i < n:
                an[i] += 1
        F[:, MM.IDX["anomalii_1h"]] = an
        if self.stiri is not None:
            try:
                vec = self.stiri(E * 1000)
                for i, s in enumerate(self.sym):
                    nv, tv = vec.get(_baza(s), (0, 0.0))
                    F[i, MM.IDX["stiri_n"]] = nv
                    F[i, MM.IDX["stiri_ton"]] = tv
            except Exception:  # noqa: BLE001
                pass
        for s, v in (self.carte or {}).items():
            i = self.ix.get(s)
            if i is not None and v.get("primit") and E - v["primit"] < 60:
                F[i, MM.IDX["carte"]] = v["dezechilibru"]
        cal = np.where(np.isfinite(F[:, MM.IDX["r60"]]) & np.isfinite(F[:, MM.IDX["spread_pb"]]), cal, 0).astype(np.int8)
        return F, cal, end

    def _prognoza(self, E):
        F, cal, _ = self.trasaturi(E)
        m = self.stare_ckpt["model"]
        sig = F[:, MM.IDX["ctx_sigma"]]
        sig = np.where(np.isfinite(sig), sig, F[:, MM.IDX["rv60"]])
        prag = MM.prag_pb(sig)
        out = MM.prezice(m, F, F[:, MM.IDX["spread_pb"]])
        a, mot = MM.alegere(out)
        a = np.where(cal > 0, a, 0).astype(np.int8)
        mot = np.where(cal > 0, mot, 3).astype(np.int8)               # 3 = date insuficiente în ultima oră
        out[cal == 0] = np.nan
        fh = MM.sha_model({"cfg": m["cfg"], "mu": [], "var": [], "wj": [], "wd": [], "wu": [], "wq": []})
        fb, ff = _blob(F)
        ob, of = _blob(out)
        c = self.p.con(_zi(E))
        c.execute("INSERT OR IGNORE INTO prognoza VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (E, self.stare_ckpt["versiune"], self.sym_v, self._t, fh, ff, fb, of, ob,
                   zlib.compress(a.tobytes(), 1), zlib.compress(mot.tobytes(), 1), zlib.compress(prag.astype(np.float32).tobytes(), 1),
                   zlib.compress(cal.tobytes(), 1)))
        c.commit()
        self.prog[E] = dict(minut=E, versiune=self.stare_ckpt["versiune"], F=F, out=out, alegere=a, motiv=mot, prag=prag, calitate=cal)
        for k in [k for k in self.prog if k < E - 7200]:
            self.prog.pop(k)
        # Parametri la emitere, înaintea învățării. Doar pentru atribuirea locală a medianei.
        # Fereastra self.prog este deja limitată la două ore. Nu salvăm greutăți în registrul SQL.
        self.prog[E]["monitor_model"] = dict(cfg={"trasaturi": tuple(m["cfg"]["trasaturi"]),
                                                  "lider": m["cfg"].get("lider"), "motive": m["cfg"].get("motive")},
                                             mu=tuple(m["mu"]), var=tuple(m["var"]),
                                             wq=tuple(tuple(w) for w in m["wq"]))
        if E % COHORTA == 0:                                              # execuția virtuală a cohortei fără suprapunere
            for i, s in enumerate(self.sym):
                if cal[i]:
                    self.econ[f"{E}:{s}"] = dict(i=i, s=s, E=E, a=int(a[i]), r60=float(F[i, MM.IDX["r60"]]), intrare=None,
                                                 versiune=self.stare_ckpt["versiune"], sm=int(np.sign(out[i, MM.IE["q50"]])))
            vii = [(f, e["E"], json.dumps({k: v for k, v in e.items() if k != "intrare"})) for f, e in self.econ.items() if e["E"] == E]
            if vii:                                   # [audit §1] evenimentul de emitere persistat: supraviețuiește repornirii
                c.executemany("INSERT OR IGNORE INTO econ_viu (fid, E, corp) VALUES (?,?,?)", vii)
                c.commit()

    def _inchideri(self, L, E, mins, A):
        """Închiderea mijlocului la L și la E (bare închise), excursiile intre ele, numărul de bare cu date."""
        if mins is None:
            return None
        n = len(self.sym)
        sel0 = mins < L
        sel1 = (mins >= L) & (mins < E)
        if not sel0.any() or sel1.sum() < 1:
            return None
        C = A[:, :, 3]

        def ult(mask):
            out = np.full(n, np.nan)
            for j in np.nonzero(mask)[0]:
                v = C[j]
                out = np.where(np.isfinite(v), v, out)
            return out
        c0 = ult(sel0 & (mins >= L - 3600))
        c1 = ult(sel1 | sel0 & (mins >= L - 3600))
        with np.errstate(all="ignore"):
            hi = np.fmax.reduce(A[sel1, :, 1], axis=0, initial=np.nan)
            lo = np.fmin.reduce(A[sel1, :, 2], axis=0, initial=np.nan)
            nb = np.isfinite(C[sel1]).sum(0)
            mv = np.log(c1 / c0) * 1e4
            mfe = np.log(hi / c0) * 1e4
            mae = np.log(lo / c0) * 1e4
        return mv, mfe, mae, nb, c0

    def _etichete(self, E):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return self.__etichete(E)

    def __etichete(self, E):
        cur = int(self.stare_ckpt.get("cursor") or 0)
        L0 = max(cur + 60, E - 3 * 3600) if cur else E - 3600
        mins, A = self._matrice()
        for L in range(L0, E - 3600 + 1, 60):
            P = self.prog.get(L)
            if P is None:
                continue
            r = self._inchideri(L, L + 3600, mins, A)
            if r is None:
                continue
            mv, mfe, mae, nb, c0 = r
            n = len(P["alegere"])
            mv, mfe, mae, nb, c0 = mv[:n], mfe[:n], mae[:n], nb[:n], c0[:n]
            valid = (P["calitate"] > 0) & np.isfinite(mv) & (nb >= MIN_BARE_ORA)
            mv = np.where(valid, mv, np.nan)
            cls = np.where(valid, MM.eticheta(np.nan_to_num(mv), P["prag"]), 1)
            temp = valid & (cls == 1) & ((mfe >= P["prag"]) | (mae <= -P["prag"]))
            lb, lf = _blob(np.c_[mv, cls, temp, mfe, mae])
            c = self.p.con(_zi(L))
            c.execute("INSERT OR IGNORE INTO eticheta VALUES (?,?,?,?,?)", (L, L + 3600, self._t, lf, lb))
            v = np.nonzero(valid)[0]
            if len(v):
                br, ll, bu = MM.scoruri(P["out"][v], cls[v].astype(int), mv[v])
                nb_ = self.stare_ckpt.get("n_baza", 0)
                up_ = self.stare_ckpt.get("up_baza", 0)
                base = []
                for x in mv[v]:                                  # martorul: frecvența cumulată a creșterilor (înainte de exemplu)
                    pb = (up_ + 1) / (nb_ + 2)
                    base.append((pb - (1.0 if x > 0 else 0.0)) ** 2)
                    nb_ += 1
                    up_ += 1 if x > 0 else 0
                salt = cls[v] != 1
                ps = P["out"][v][:, MM.IE["p_salt"]]
                a = P["alegere"][v]
                c.execute("INSERT OR IGNORE INTO scor_minut VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                          (L, P["versiune"], int(L % COHORTA == 0), len(v), float(br.sum()), float(ll.sum()), float(bu.sum()), float(sum(base)),
                           int(salt.sum()), int(((a != 0) & ~salt).sum()), int((salt & (ps < 0.3)).sum()),
                           int((salt & (a == np.where(cls[v] == 2, 1, -1))).sum())))
                if L % COHORTA == 0:
                    self._fise(L, P, v, mv, cls, mfe, mae, c0, mins, A)
                c.commit()
                # E26-M41: întâi notarea (mai sus, cu probabilitățile înghețate), apoi actualizarea, o singură dată
                MM.actualizeaza(self.stare_ckpt["model"], P["F"][v], mv[v], P["prag"][v])
                self.stare_ckpt["n_baza"], self.stare_ckpt["up_baza"] = nb_, up_
                self.stare_ckpt["n_up"] = self.stare_ckpt.get("n_up", 0) + len(v)
                self.stare_ckpt["ultima_invatare"] = E
            else:
                c.commit()
            self.stare_ckpt["cursor"] = L
            self._scrie_checkpoint()
            self.monitor_notare = (self.sym, P, mv)

    def _fise(self, L, P, v, mv, cls, mfe, mae, c0, mins, A):
        """Fișele episoadelor (numai cohorta 00, fără ferestre suprapuse): cauza verificabilă întâi, apoi ipoteze concurente."""
        c = self.p.con(_zi(L))
        F, out, a = P["F"], P["out"], P["alegere"]
        with np.errstate(all="ignore"):
            sig_med = np.nanmedian(F[:, MM.IDX["ctx_sigma"]]) if np.isfinite(F[:, MM.IDX["ctx_sigma"]]).any() else np.nan
        for i in v:
            s = self.sym[i]
            big = cls[i] != 1
            d = 1 if cls[i] == 2 else (-1 if cls[i] == 0 else 0)
            ps = float(out[i, MM.IE["p_salt"]])
            cost = float(MM.cost_pb(F[i, MM.IDX["spread_pb"]]))
            net_est = float(a[i] * mv[i] - cost) if a[i] else 0.0
            tip = None
            if big and a[i] == d:
                tip = "captat"
            elif big and a[i] == -d:
                tip = "sens_invers"
            elif big and a[i] == 0:
                tip = "salt_ratat"
            elif not big and a[i] != 0 and net_est < 0:
                tip = "semnal_fals"
            elif not big and a[i] == 0 and ps >= 0.3 and abs(mv[i]) < cost:
                tip = "pierdere_evitata"
            if tip is None:
                continue
            # prima atingere (minutul) și prima alertă din fereastră
            prima_alerta = None
            for (eid, t) in c.execute("SELECT episode_id, t FROM alerta WHERE simbol = ? AND t >= ? AND t < ? ORDER BY t LIMIT 1",
                                      (s, L - 3600, L + 3600)):
                prima_alerta = t
            atingere = None
            if big and np.isfinite(c0[i]):                  # primul minut în care excursia a trecut pragul în sensul saltului
                for j in np.nonzero((mins >= L) & (mins < L + 3600))[0]:
                    x = A[j, i, 1] if d > 0 else A[j, i, 2]
                    if np.isfinite(x) and d * math.log(x / c0[i]) * 1e4 >= P["prag"][i]:
                        atingere = int(mins[j])
                        break
            tardiv = prima_alerta is not None and atingere is not None and prima_alerta > atingere
            if tip in ("salt_ratat", "sens_invers") and tardiv:
                tip_t = "semnal_tardiv"
            else:
                tip_t = tip
            act = float(F[i, MM.IDX["activ"]])
            cauza = None
            if np.isfinite(act) and act < 0.2:
                cauza = "date: cotații rare (sub 20% din secunde cu cotație nouă)"
            elif F[i, MM.IDX["spread_rel"]] > 3:
                cauza = "execuție: spread de peste 3× mediana zilei"
            ip = []
            if tip_t not in ("captat", "pierdere_evitata"):
                lid = F[i, MM.IDX["lider_r15_lag"]]
                if np.isfinite(lid) and d and np.sign(lid) == d and abs(lid) >= 20:
                    ip.append("lider: BTC se mișcase deja în sensul saltului (−30…−15 min), recepționat la emitere")
                if F[i, MM.IDX["compresie"]] < 0.5:
                    ip.append("compresie: ora dinainte foarte calmă față de 24 h")
                pm = F[i, MM.IDX["piata_r60"]]
                if d and np.isfinite(pm) and np.sign(pm) == d and abs(pm) > 20:
                    ip.append("piața: mediana celorlalte piețe se mișca deja în același sens")
                if F[i, MM.IDX["anomalii_1h"]] > 0:
                    ip.append("anomalie la secundă ignorată de prognoza de minut")
                if np.isfinite(sig_med) and F[i, MM.IDX["ctx_sigma"]] > 2 * sig_med:
                    ip.append("regim: volatilitate de peste 2× mediana pieței")
                if F[i, MM.IDX["stiri_n"]] > 0:
                    ip.append("text: știre nouă disponibilă la emitere")
                if not ip:
                    ip.append("necunoscut")
            corp = dict(minut=L, simbol=s, prima_informatie=dict(prima_alerta=prima_alerta, emitere=L, prima_atingere=atingere),
                        predictii_anterioare=[round(float(self.prog[k]["out"][i, MM.IE["p_salt"]]), 3)
                                              for k in (L - 3600, L - 2700, L - 1800, L - 900) if k in self.prog
                                              and i < len(self.prog[k]["out"]) and np.isfinite(self.prog[k]["out"][i, MM.IE["p_salt"]])],
                        p_salt=round(ps, 3), actiune=int(a[i]), miscare_pb=round(float(mv[i]), 1), prag_pb=round(float(P["prag"][i]), 1),
                        alternativa=dict(numerar=0.0, opus=round(float(-a[i] * mv[i] - cost), 1) if a[i] else
                                         round(float(abs(mv[i]) - cost), 1)),
                        costuri=dict(spread_pb=round(float(F[i, MM.IDX["spread_pb"]]), 2), comision_pb=2 * MM.COST_PB_LATURA),
                        excursie=dict(maxim_pb=round(float(mfe[i]), 1), minim_pb=round(float(mae[i]), 1)),
                        trasaturi={k: (round(float(F[i, MM.IDX[k]]), 3) if np.isfinite(F[i, MM.IDX[k]]) else None) for k in MM.TRASATURI})
            c.execute("INSERT OR IGNORE INTO episod VALUES (?,?,?,?,?,?,?)",
                      (f"{L}:{s}", L, s, tip_t, cauza, json.dumps(ip, ensure_ascii=False), json.dumps(corp, ensure_ascii=False)))

    def _eval_alerte(self, E):
        """Reacția: după alertă, numai porțiunea rămasă — mișcarea de la mijlocul alertei la +60 min, în sensul alertei, peste cost."""
        for z in {_zi(E - 3660), _zi(E)}:
            c = self.p.con(z)
            rows = c.execute("SELECT a.episode_id, a.t, a.simbol, a.sens, a.mid FROM alerta a LEFT JOIN alerta_eval e ON e.episode_id = a.episode_id "
                             "WHERE e.episode_id IS NULL AND a.t <= ?", (E - 3600,)).fetchall()
            for eid, t, s, d, m0 in rows:
                i = self.ix.get(s)
                if i is None or not m0:
                    continue
                k = (t + 3600) % SEC
                mm = None
                for j in range(0, 60):
                    v = self.mid[(k - j) % SEC, i]
                    if np.isfinite(v):
                        mm = float(v)
                        break
                if mm is None:
                    c.execute("INSERT OR IGNORE INTO alerta_eval VALUES (?,?,?,?)", (eid, E, None, None))
                    continue
                mv = math.log(mm / m0) * 1e4 * (d or 1)
                cont = int(mv > 2 * MM.COST_PB_LATURA)
                c.execute("INSERT OR IGNORE INTO alerta_eval VALUES (?,?,?,?)", (eid, E, mv, cont))
                b = self.stare_ckpt["alerta_beta"].setdefault(str(d), [1, 1])
                b[0 if cont else 1] += 1
            c.commit()

    # ------------------------------------------------------------------ execuția virtuală (cohorta 00)
    def _econ_pas(self, sec, tickers, mid, spr, noi):
        if not self.econ:
            return
        gata, intrari = [], []
        for fid, e in self.econ.items():
            i = e["i"]
            if i >= len(noi) or not noi[i]:
                continue
            q = tickers.get(e["s"]) or {}
            b, a = q.get("bid"), q.get("ask")
            if not b or not a:
                continue
            if e["intrare"] is None and sec >= e["E"] + LATENTA_S:
                if sec > e["E"] + LATENTA_S + INTRARE_TOLERANTA_S:
                    gata.append((fid, "incert: momentul executabil al intrării s-a pierdut (prima cotație la "
                                      f"+{int(sec - e['E'])} s{', după repornire' if e.get('restaurat') else ''})"))
                    continue
                e["intrare"] = dict(t=sec, bid=b, ask=a, funding=q.get("funding"))
                intrari.append((json.dumps(e["intrare"]), fid))
            elif e["intrare"] is not None and sec > e["E"] + 3600:
                if sec > e["E"] + 3600 + IESIRE_TOLERANTA_S:
                    gata.append((fid, f"incert: prima cotație de ieșire la +{int(sec - e['E'] - 3600)} s după termen"
                                      f"{' (după repornire)' if e.get('restaurat') else ''}"))
                else:
                    gata.append((fid, dict(t=sec, bid=b, ask=a)))
        if intrari:
            c = self.p.con(_zi(self.econ[intrari[0][1]]["E"]))
            c.executemany("UPDATE econ_viu SET intrare = ? WHERE fid = ?", intrari)
            c.commit()
        for fid, ies in gata:
            e = self.econ.pop(fid)
            if isinstance(ies, str):
                self._econ_incert(fid, e, ies)
            else:
                self._scrie_econ(fid, e, ies)
        for fid in [f for f, e in self.econ.items() if sec > e["E"] + 3 * 3600]:
            e = self.econ.pop(fid)                                         # fără cotație: incert, nu inventat
            self._econ_incert(fid, e, "incert: fără cotație executabilă")

    def _econ_incert(self, fid, e, motiv):
        """Rezultat incert, fără preț inventat: rândul economic păstrează identitatea și orele originale, net = NULL."""
        c = self.p.con(_zi(e["E"]))
        x = e.get("intrare")
        c.execute("INSERT OR IGNORE INTO economic VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (fid, 0, e["s"], e["E"], x["t"] if x else None, e["E"] + 3600, None, e["a"], None, None, None, e["r60"],
                   "lipsă", None, motiv, e["versiune"], self._t))
        c.commit()

    def _scrie_econ(self, fid, e, ies, finantare_pb=None, revizie=0, sursa_fin=None):
        x = e["intrare"]
        m0 = (x["bid"] + x["ask"]) / 2
        fee = MM.COST_PB_LATURA / 1e4
        brut_l = (ies["bid"] - x["ask"]) / m0
        brut_s = (x["bid"] - ies["ask"]) / m0
        com = fee * (x["ask"] + ies["bid"]) / m0
        com_s = fee * (x["bid"] + ies["ask"]) / m0
        if finantare_pb is None:
            fr = x.get("funding")
            ore = (ies["t"] - x["t"]) / 3600
            finantare_pb = None if fr is None else fr * 1e4 * ore
            sursa_fin = "anunțată la intrare (provizorie)" if fr is not None else "lipsă"
        fl = 0.0 if finantare_pb is None else finantare_pb
        nl = (brut_l - com) * 1e4 - fl
        ns = (brut_s - com_s) * 1e4 + fl
        na = nl if e["a"] == 1 else (ns if e["a"] == -1 else 0.0)
        cost = dict(spread_intrare_pb=round((x["ask"] - x["bid"]) / m0 * 1e4, 3), spread_iesire_pb=round((ies["ask"] - ies["bid"]) / m0 * 1e4, 3),
                    comision_pb_latura=MM.COST_PB_LATURA, finantare_pb=finantare_pb, sens_model=e.get("sm", 0))
        self.p.con(_zi(e["E"])).execute(
            "INSERT OR IGNORE INTO economic VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (fid, revizie, e["s"], e["E"], x["t"], e["E"] + 3600, ies["t"], e["a"], nl, ns, na, e["r60"], sursa_fin, json.dumps(cost),
             "complet" if finantare_pb is not None else "provizoriu: finanțare lipsă", e["versiune"], self._t))
        self.p.con(_zi(e["E"])).commit()

    def revizuieste_finantare(self, acum_s: int) -> int:
        """Revizii append-only: finanțarea orară înregistrată de motor înlocuiește pe cea anunțată; aceleași prețuri și ore.
        Citirea și calculul se fac pe o conexiune proprie, fără lacăt; numai scrierea, scurtă, ține lacătul firului secundei."""
        if self.finantare is None:
            return 0
        noi = []
        for z in self.p.zile()[-3:]:
            with closing(sqlite3.connect(str(self.p.dosar / f"{z}.db"), timeout=10)) as c:
                rows = c.execute("SELECT e.* FROM economic e WHERE e.revizie = (SELECT MAX(revizie) FROM economic x WHERE x.forecast_id = e.forecast_id) "
                                 "AND e.finantare NOT LIKE 'orară%' AND e.first_executable_at IS NOT NULL AND e.iesire_la < ?", (acum_s - 600,)).fetchall()
            for r in rows:
                fid, rv, s, E, t_in, le, t_out, a, nl, ns, na, r60, fin, costs, dq, ver, _ = r
                rate = self.finantare(s, int(t_in * 1000), int(t_out * 1000))
                if rate is None:
                    continue
                fpb = sum(rt for _, rt, _ in rate) * 1e4
                old = json.loads(costs)
                f_old = old.get("finantare_pb") or 0.0
                nl2, ns2 = nl - (fpb - f_old), ns + (fpb - f_old)
                old["finantare_pb"] = fpb
                noi.append((z, (fid, rv + 1, s, E, t_in, le, t_out, a, nl2, ns2, nl2 if a == 1 else (ns2 if a == -1 else 0.0), r60,
                                "orară înregistrată (aceleași prețuri și ore)", json.dumps(old), "complet", ver, float(acum_s))))
        with self.lacat:
            for z, row in noi:
                self.p.con(z).execute("INSERT OR IGNORE INTO economic VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", row)
            for z in {z for z, _ in noi}:
                self.p.con(z).commit()
        return len(noi)

    # ------------------------------------------------------------------ stare pentru panou
    def stare(self) -> dict:
        with self.lacat:
            return self._stare()

    def _stare(self) -> dict:
        d = np.array(self.durate) if self.durate else np.zeros(1)
        lag = np.array(self.intarzieri) if self.intarzieri else np.zeros(1)
        k = [(self.ult_sec - j) % SEC for j in range(60)] if self.ult_sec else []
        cu_date = float(self.flag[k].mean()) if k and self.flag.size else 0.0
        z = _zi(self.ult_sec or int(time.time()))
        ck = self.stare_ckpt
        return dict(piete=len(self.sym), catalog_v=self.sym_v, ultima_secunda=self.ult_sec, secunde_cu_date_ultimul_minut=round(cu_date, 4),
                    p95_ms=round(float(np.percentile(d, 95)) * 1000, 2), p99_ms=round(float(np.percentile(d, 99)) * 1000, 2),
                    intarziere_p99_s=round(float(np.percentile(lag, 99)), 3), minut_ms=round((self.fmin or 0) * 1000, 1),
                    secunde_ratate=self.secunde_ratate, prag_alerta_sesiune=self.prag_sesiune, alerte=self.alerte_noi,
                    episoade_active=len(self.ep_activ), prognoze_in_asteptare=sum(1 for m in self.prog if m > (ck.get("cursor") or 0)),
                    executii_virtuale_in_curs=len(self.econ), versiune=ck.get("versiune"), parinte=ck.get("parinte"),
                    actualizari_online=ck.get("n_up", 0), ultima_invatare=ck.get("ultima_invatare"), cursor=ck.get("cursor"),
                    octeti_azi=self.p.octeti(z), restaurat_din=ck.get("restaurat_din"))


class Fir:
    """Firul permanent al observatorului: o dată pe secundă, independent de bucla motorului (care poate dura mai mult)."""

    def __init__(self, obs: Observator, sursa, dupa_minut=None, log=None):
        self.obs = obs
        self.sursa = sursa                   # () -> (tickers, tranzactii, carte)
        self.dupa_minut = dupa_minut
        self.log = log or (lambda m, n="info": None)
        self.stop = threading.Event()
        self.th = None
        self.eroare = None

    def porneste(self):
        if self.th is None or not self.th.is_alive():
            self.th = threading.Thread(target=self._bucla, name="m26-observator", daemon=True)
            self.th.start()

    def _bucla(self):
        urm = math.floor(time.time()) + 1
        ult_min = None
        while not self.stop.is_set():
            acum = time.time()
            if acum < urm:
                self.stop.wait(urm - acum)
                continue
            urm = math.floor(time.time()) + 1
            try:
                tk, tr, ct = self.sursa()
                if tk:
                    self.obs.pas(tk, time.time(), tr, ct)
                m = int(time.time()) // 60
                if m != ult_min:
                    ult_min = m
                    if self.dupa_minut:
                        self.dupa_minut(self.obs)
                self.eroare = None
            except Exception as e:  # noqa: BLE001 — observatorul nu are voie să oprească nimic altceva
                if str(e) != str(self.eroare):
                    self.log(f"M26 observator: {e}", "warn")
                self.eroare = e
