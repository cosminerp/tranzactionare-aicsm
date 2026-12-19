"""[TAI-SCALP-01 §5] Colector pasiv de cotații la secundă (bid, ask, cantitățile de la primul nivel, ultimul preț).

De ce: pe disc există numai lumânări de un minut (fără bid/ask) și fotografii orare ale spreadului; orizonturile de 15–300 s nu pot
fi evaluate cinstit fără cotații la secundă. Colectorul doar NOTEAZĂ ce primește deja aplicația pe fluxul public; nu trimite nimic.

  * izolat: bază proprie, pe zile, în `date/scalp/zi/AAAA-LL-ZZ.db`; nu atinge memoria aplicației și nu intră în nicio decizie;
  * dezactivat implicit: pornește numai dacă există fișierul `SCALP_COLECTOR` lângă `Porneste.bat`;
  * cele mai tranzacționate N piețe (alese o dată pe oră după volumul pe 24 h, numai din ce se vede atunci);
  * un rând când cotația s-a schimbat (cel mult unul pe secundă și piață) + un rând de control la 10 s, ca golurile să se vadă;
  * respinge și numără: cotații încrucișate (bid > ask), prețuri lipsă sau nepozitive, ceas în viitor, mesaje mai vechi decât ultimul;
  * păstrează ultimele ZILE_PASTRATE zile.
"""
from __future__ import annotations

import datetime as dt
import math
import sqlite3
import threading
import time
from pathlib import Path

N_PIETE = 20
CONTROL_S = 10
ZILE_PASTRATE = 5
CEAS_VIITOR_S = 5.0
_SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS l1 (sec INTEGER, simbol TEXT, bid REAL, ask REAL, bid_cant REAL, ask_cant REAL, ultim REAL,
  ts_server REAL, ts_cotatie REAL, ts_tranzactie REAL, primit REAL, control INTEGER, PRIMARY KEY (sec, simbol)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS stare (cheie TEXT PRIMARY KEY, valoare TEXT);
CREATE TABLE IF NOT EXISTS goluri (de_la INTEGER, pana_la INTEGER, motiv TEXT, PRIMARY KEY (de_la, pana_la));
"""


def activ(radacina) -> bool:
    return (Path(radacina) / "SCALP_COLECTOR").is_file()


def _fin(x) -> bool:
    return isinstance(x, (int, float)) and math.isfinite(x)


class Colector:
    def __init__(self, dosar, n_piete: int = N_PIETE):
        self.dosar = Path(dosar) / "zi"
        self.dosar.mkdir(parents=True, exist_ok=True)
        self.n = int(n_piete)
        self.piete: list = []
        self._alese_la = 0.0
        self._ultim: dict = {}          # simbol -> (bid, ask, bid_cant, ask_cant, ultim)
        self._scris: dict = {}          # simbol -> ultima secundă scrisă
        self._server: dict = {}         # simbol -> ultima oră a serverului acceptată
        self._con = None
        self._zi = None
        self._ult_sec = None
        self.numaratori = {"scrise": 0, "control": 0, "incrucisate": 0, "fara_pret": 0, "ceas_viitor": 0, "vechi": 0, "unilaterale": 0}
        self._lock = threading.Lock()

    def _baza(self, sec: int):
        zi = dt.datetime.fromtimestamp(sec, dt.timezone.utc).strftime("%Y-%m-%d")
        if zi != self._zi:
            if self._con is not None:
                self._con.commit()
                self._con.close()
            self._con = sqlite3.connect(str(self.dosar / f"{zi}.db"), timeout=10, check_same_thread=False)
            self._con.executescript(_SCHEMA)
            self._zi = zi
            vechi = sorted(self.dosar.glob("*.db"))[:-ZILE_PASTRATE]
            for f in vechi:
                for sufix in ("", "-wal", "-shm"):
                    try:
                        Path(str(f) + sufix).unlink()
                    except OSError:
                        pass
        return self._con

    def alege(self, cotatii: dict, acum: float) -> list:
        """Cele mai tranzacționate piețe cu cotație pe ambele părți, din ce se vede ACUM; realese cel mult o dată pe oră."""
        if self.piete and acum - self._alese_la < 3600:
            return self.piete
        cand = [(float(v.get("vol24") or 0.0), k) for k, v in cotatii.items() if _fin(v.get("bid")) and _fin(v.get("ask"))]
        self.piete = [k for _v, k in sorted(cand, reverse=True)[:self.n]]
        self._alese_la = acum
        return self.piete

    def pas(self, cotatii: dict, acum: float) -> int:
        """Notează o secundă. Întoarce câte rânduri a scris."""
        with self._lock:
            sec = int(acum)
            con = self._baza(sec)
            if self._ult_sec is not None and sec - self._ult_sec > CONTROL_S:
                con.execute("INSERT OR IGNORE INTO goluri VALUES (?,?,?)", (self._ult_sec + 1, sec - 1, "colectorul nu a rulat"))
            scrise = 0
            for sym in self.alege(cotatii, acum):
                x = cotatii.get(sym)
                if not x:
                    continue
                bid, ask, ultim = x.get("bid"), x.get("ask"), x.get("last")
                if not _fin(ultim) or ultim <= 0:
                    self.numaratori["fara_pret"] += 1
                    continue
                if not (_fin(bid) and _fin(ask)):
                    self.numaratori["unilaterale"] += 1      # fără cotație pe ambele părți: nu se inventează un spread
                    continue
                if bid <= 0 or ask <= 0 or bid > ask:
                    self.numaratori["incrucisate"] += 1
                    continue
                ts_srv = x.get("ts_server")
                if any(_fin(x.get(k)) and x[k] > acum + CEAS_VIITOR_S for k in ("ts_server", "ts_primit", "ts_cotatie")):
                    self.numaratori["ceas_viitor"] += 1
                    continue
                if _fin(ts_srv) and _fin(self._server.get(sym)) and ts_srv < self._server[sym]:
                    self.numaratori["vechi"] += 1            # mesaj sosit în ordine greșită: nu rescrie trecutul
                    continue
                if _fin(ts_srv):
                    self._server[sym] = ts_srv
                stare = (bid, ask, x.get("bid_size"), x.get("ask_size"), ultim)
                schimbat = stare != self._ultim.get(sym)
                control = not schimbat and sec - self._scris.get(sym, 0) >= CONTROL_S
                if not schimbat and not control:
                    continue
                if self._scris.get(sym) == sec:
                    continue
                con.execute("INSERT OR IGNORE INTO l1 VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                            (sec, sym, bid, ask, x.get("bid_size"), x.get("ask_size"), ultim, ts_srv, x.get("ts_cotatie"),
                             x.get("ts_tranzactie"), x.get("ts_primit"), 1 if control else 0))
                self._ultim[sym] = stare
                self._scris[sym] = sec
                scrise += 1
                self.numaratori["control" if control else "scrise"] += 1
            self._ult_sec = sec
            if sec % 5 == 0:
                con.execute("INSERT OR REPLACE INTO stare VALUES ('numaratori', ?)", (repr(self.numaratori),))
                con.execute("INSERT OR REPLACE INTO stare VALUES ('piete', ?)", (",".join(self.piete),))
                con.commit()
            return scrise

    def inchide(self):
        with self._lock:
            if self._con is not None:
                self._con.commit()
                self._con.close()
                self._con = None
                self._zi = None


def ruleaza(engine, data_dir, pauza_s: float = 1.0):
    """Firul colectorului. Citește numai instantaneul fluxului public pe care aplicația îl primește oricum."""
    col = Colector(Path(data_dir) / "scalp")
    engine._scalp_colector = col
    try:
        while not engine._stop.wait(pauza_s):
            feed = getattr(engine, "feed", None)
            if feed is None:
                continue
            try:
                col.pas(feed.snapshot("scalp"), time.time())
            except Exception as ex:  # noqa: BLE001 — colectorul nu are voie să oprească nimic din aplicație
                col.numaratori["erori"] = col.numaratori.get("erori", 0) + 1
                col.ultima_eroare = str(ex)[:200]
    finally:
        col.inchide()
