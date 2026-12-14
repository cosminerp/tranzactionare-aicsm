"""[M26 §1] Verificarea reconcilierii registru – broker simulat, a pozițiilor orfane, a orelor stopurilor, a dublurilor, a
întreruperilor și a blocajelor SQLite. Numai citire. Un incident e „activ” numai dacă dovada lui e din ultimele 24 h de date;
altfel „istoric” — o captură veche nu se declară incident activ. Testat cu date de test înainte de orice remediere
(tests/test_m26_generatii.py). Nu repară nimic singur: raportează, cu exemple.
"""
from __future__ import annotations

import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path

ZI_MS = 86_400_000


def _ro(p):
    return sqlite3.connect(Path(p).resolve().as_uri() + "?mode=ro", uri=True, timeout=20)


def _tabele(c):
    return {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def verifica(memorie_db, simulare_json=None, acum_ms: int | None = None, mod: str = "simulare") -> dict:
    acum = int(acum_ms or time.time() * 1000)
    rez = {}

    def pune(k, gasit, ultima_ts, detalii):
        stare = "ok" if not gasit else ("activ" if ultima_ts and acum - ultima_ts < ZI_MS else "istoric")
        rez[k] = dict(stare=stare, ultima_dovada=ultima_ts, detalii=detalii)

    with closing(_ro(memorie_db)) as c:
        T = _tabele(c)
        if "reconciliere" in T:
            r = c.execute("SELECT ts, sold_registru, numerar, abatere FROM reconciliere WHERE mod = ? ORDER BY ts DESC LIMIT 1", (mod,)).fetchone()
            if r:
                ab = r[3] if r[3] is not None else (r[2] - r[1] if r[1] is not None and r[2] is not None else None)
                gas = ab is not None and abs(ab) > 0.01
                pune("registru_broker", gas, r[0] if gas else None, dict(abatere_usd=ab, la=r[0]))
        poz = {}
        if simulare_json and Path(simulare_json).exists():
            try:
                poz = json.loads(Path(simulare_json).read_text(encoding="utf-8")).get("positions") or {}
            except Exception:  # noqa: BLE001
                poz = {}
        if "trades" in T and simulare_json:
            deschise = {int(i): (s, e) for i, s, e in c.execute("SELECT id, symbol, entry_ts FROM trades WHERE exit_ts IS NULL AND mode = ?", (mod,))}
            tin = {int(p.get("trade_id")) for p in poz.values() if p.get("trade_id") is not None}
            orf_db = sorted(set(deschise) - tin)
            orf_br = sorted(tin - set(deschise))
            ult = max([deschise[i][1] or 0 for i in orf_db] or [0]) or None
            pune("pozitii_orfane", bool(orf_db or orf_br), ult if orf_db else (acum if orf_br else None),
                 dict(deschise_in_registru_fara_broker=orf_db[:20], in_broker_fara_registru=orf_br[:20]))
        if "stop_ev" in T and "trades" in T:
            rows = c.execute("SELECT s.trade_id, s.ts, t.exit_ts, s.faza FROM stop_ev s JOIN trades t ON t.id = s.trade_id "
                             "WHERE s.mod = ? AND t.exit_ts IS NOT NULL AND s.ts > t.exit_ts + 5000 AND s.faza != 'declansare'", (mod,)).fetchall()
            pune("ore_stopuri", bool(rows), max([x[1] for x in rows] or [0]) or None,
                 dict(mutari_dupa_inchidere=len(rows), exemple=[dict(trade_id=a, ts=b, iesire=x, faza=f) for a, b, x, f in rows[:5]]))
        if "trades" in T:
            d = c.execute("SELECT symbol, entry_ts, side, COUNT(*), MAX(entry_ts) FROM trades WHERE mode = ? GROUP BY symbol, entry_ts, side "
                          "HAVING COUNT(*) > 1", (mod,)).fetchall()
            de = []
            if "executii" in T:
                de = c.execute("SELECT trade_id, faza, COUNT(*), MAX(ts) FROM executii WHERE mod = ? AND faza IN ('intrare', 'iesire') "
                               "GROUP BY trade_id, faza HAVING COUNT(*) > 1", (mod,)).fetchall()
            pune("dubluri", bool(d or de), max([x[4] for x in d] + [x[3] for x in de] or [0]) or None,
                 dict(tranzactii=len(d), executii=len(de), exemple=[list(x[:3]) for x in (d or de)[:5]]))
        if "equity" in T:
            mins = [r[0] for r in c.execute("SELECT ts FROM equity WHERE mode = ? AND ts > ? ORDER BY ts", (mod, (acum - ZI_MS) // 1000))]
            goluri = [(a, b) for a, b in zip(mins, mins[1:]) if b - a > 300]
            pune("intreruperi", bool(goluri), (goluri[-1][1] * 1000) if goluri else None,
                 dict(goluri_peste_5_min=len(goluri), cel_mai_lung_min=max([(b - a) // 60 for a, b in goluri] or [0]), minute_24h=len(mins)))
        if "log" in T:
            rows = c.execute("SELECT ts, msg FROM log WHERE ts > ? AND (msg LIKE '%database is locked%' OR msg LIKE 'Baza de date ținută ocupată%') "
                             "ORDER BY ts DESC", ((acum - 7 * ZI_MS) // 1000,)).fetchall()
            ult = rows[0][0] * 1000 if rows else None                      # jurnalul ține secunde
            pune("blocaje_sqlite", bool(rows), ult, dict(aparitii_7_zile=len(rows), recente=[m[:160] for _, m in rows[:3]]))
    rez["sumar"] = {k: v["stare"] for k, v in rez.items()}
    rez["active"] = [k for k, v in rez["sumar"].items() if v == "activ"]
    return rez
