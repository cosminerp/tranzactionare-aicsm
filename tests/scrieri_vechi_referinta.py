"""Copii ale scrierilor de dinainte de 24.12.2026 (commit 87b3407), numai ca reper pentru `test_scrieri_scurte.py`: aceleași date de
intrare trebuie să lase în bază exact aceleași rânduri. Nu e folosit de aplicație și nu e un fișier de test."""
import time

import numpy as np

from pariuai import dovada_directie
from pariuai.store import Store


class StoreVechi(Store):
    """`Store` cu scrierile vechi: SQLite era așteptat cu lacătul aplicației ținut."""
    def execute(self, sql, params=()):
        with self._lock:
            cur = self.conn.execute(sql, params)
            if not getattr(self, "_in_stop_simulat", False):
                self.conn.commit()
            return cur

    def executemany(self, sql, rows):
        with self._lock:
            self.conn.executemany(sql, rows)
            self.conn.commit()

    def incearca_stop_simulat(self, operatie):
        if self.conn.in_transaction:           # versiunea veche refuza, oricât de veche era tranzacția rămasă
            return False
        return super().incearca_stop_simulat(operatie)

    def scrie_loturi(self, sql, rows, lot=None):
        self.executemany(sql, rows)
        return len(rows)


def reactii(self, candles, classes, leaders):
    """`NewsBrain.update_reactions`, versiunea veche."""
    if candles.empty:
        return 0
    news = self.store.df("SELECT id, avail_ts AS ts, symbols, sentiment, category FROM news WHERE avail_ts < ?",
                         (int(time.time() * 1000) - 3600_000,))
    if news.empty:
        return 0
    done = {(r[0], r[1]) for r in self.store.query("SELECT news_id, symbol FROM reactions WHERE r168 IS NOT NULL")}
    closes = {s: g.set_index("ts")["c"] for s, g in candles.groupby("symbol")}

    def ret(sym, t0, hours):
        ser = closes.get(sym)
        if ser is None:
            return None
        i0 = ser.index.searchsorted(t0)
        i1 = ser.index.searchsorted(t0 + hours * 3600_000)
        if i0 >= len(ser) or i1 >= len(ser):
            return None
        return float(np.log(ser.iloc[i1] / ser.iloc[i0]))

    rows = []
    for _, n in news.iterrows():
        syms = [x for x in n["symbols"].split(",") if x]
        if "MACRO" in syms:
            syms = [x for x in syms if x != "MACRO"] + [v for v in leaders.values() if v]
        for sym in set(syms):
            if sym not in closes or (n["id"], sym) in done:
                continue
            cls = classes.get(sym, "crypto")
            lead = leaders.get(cls)
            out = []
            for hrs in (1, 24, 168):
                a = ret(sym, n["ts"], hrs)
                if a is not None and lead and lead != sym:
                    b = ret(lead, n["ts"], hrs)
                    a = a - b if b is not None else a
                out.append(a)
            if out[0] is None:
                continue
            rows.append((n["id"], sym, n["category"], int(np.sign(n["sentiment"])), cls, *out))
    if rows:
        self.store.executemany("INSERT OR REPLACE INTO reactions VALUES (?,?,?,?,?,?,?,?)", rows)
    return len(rows)


def sterge_studiu(store, limita):
    """Sfârșitul lui `StudyUniverse.update_all`, versiunea veche."""
    return store.execute("DELETE FROM candles_studiu WHERE ts < ?", (int(limita),)).rowcount


def dovada(self, e, s):
    """`Coordonator._dovada_directie`, versiunea veche: citire și calcul cu lacătul bazei ținut."""
    try:
        acum = int(time.time() * 1000)
        ora = acum // 3_600_000
        if getattr(self, "_dov_ora", None) != ora:
            with e.store._lock:
                self._dov = dovada_directie.stare(e.store.conn.execute, acum, int(s.get("orizont_bare", 6)) * int(getattr(e, "bar_ms", 3_600_000)))
            self._dov_ora = ora
    except Exception:  # noqa: BLE001
        if not getattr(self, "_dov", None):
            return {"dovedit": False, "fara_date": False, "eroare": True, "motiv": "dovada direcției nu a putut fi citită"}
    return getattr(self, "_dov", None) or {}
