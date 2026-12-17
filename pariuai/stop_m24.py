"""M24 · A — traseul fiecărui stop și comparația reintrării după stop. Exclusiv simulare.

1. Jurnalul stopurilor (`stop_ev`): inițializarea, fiecare mutare (înainte/după, motivul, prețul observat și ora lui),
   declanșarea (prețul de referință, cotația, execuția efectivă, întârzierea). Scrierea nu blochează protecția: stopul se
   aplică întâi, evenimentul se scrie după, orice eroare de scriere e înghițită și marcată ca lacună la citire.
2. `traseu(con, trade_id)` leagă în ambele sensuri intenția M15, ordinul simulat (rândul din trades), execuțiile, finanțarea,
   decizia (cronologia M20) și stopurile; lacunele sunt scrise explicit. Compensările orfanelor (M23) rămân separate de
   execuțiile observate. Ora ultimei finanțări nu e tratată ca ora ieșirii.
3. `clasifica_reintrare` + `compara_reintrari`: reintrarea pe același activ și sens ≤ 60.000 ms după o ieșire, cu motivul
   ieșirii precedente; comparația cu varianta „refuz” (pierderi evitate, profit abandonat, cost).
Migrarea e reversibilă: o tabelă nouă, doar adăugată (DROP TABLE stop_ev o elimină fără efect asupra rest).
"""
from __future__ import annotations

import json
import time

H = 3_600_000
PRAG_REINTRARE_MS = 60_000
STOP_MOTIVE = ("stop-loss", "stop de protecție a profitului")

SCHEMA = """
CREATE TABLE IF NOT EXISTS stop_ev (id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER, mod TEXT, trade_id INTEGER, simbol TEXT,
  faza TEXT, stop_inainte REAL, stop_dupa REAL, motiv TEXT, pret_observat REAL, ts_pret INTEGER, pret_referinta REAL,
  bid REAL, ask REAL, pret_executie REAL, intarziere_ms INTEGER, cheie TEXT UNIQUE);
CREATE INDEX IF NOT EXISTS ix_stop_ev_trade ON stop_ev (trade_id);
"""


def migreaza(con) -> None:
    con.executescript(SCHEMA)


def inregistreaza(store, mod, trade_id, simbol, faza, *, stop_inainte=None, stop_dupa=None, motiv=None, pret_observat=None,
                  ts_pret=None, pret_referinta=None, bid=None, ask=None, pret_executie=None, intarziere_ms=None, ts=None) -> bool:
    """Un eveniment de stop; idempotent pe cheie (trade, fază, stop după, ora prețului): un eveniment dublat nu se scrie de două ori.
    Nu ridică excepții (protecția nu așteaptă jurnalul)."""
    try:
        ts = int(ts if ts is not None else time.time() * 1000)
        cheie = f"{trade_id}:{faza}:{stop_dupa!r}:{ts_pret if ts_pret is not None else ts}"
        with store._lock:
            if not getattr(store, "_stop_ev_ok", False):
                migreaza(store.conn)
                store._stop_ev_ok = True
            store.conn.execute("INSERT OR IGNORE INTO stop_ev (ts, mod, trade_id, simbol, faza, stop_inainte, stop_dupa, motiv, pret_observat, "
                               "ts_pret, pret_referinta, bid, ask, pret_executie, intarziere_ms, cheie) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                               (ts, mod, trade_id, simbol, faza, stop_inainte, stop_dupa, motiv, pret_observat, ts_pret, pret_referinta,
                                bid, ask, pret_executie, intarziere_ms, cheie))
            if not getattr(store,"_in_stop_simulat",False):
                store.conn.commit()
        return True
    except Exception:  # noqa: BLE001
        return False


def _are(con, t):
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone() is not None


def traseu(con, trade_id: int) -> dict:
    """Legăturile unei tranzacții, în ambele sensuri, cu lacunele explicite."""
    o = {"trade_id": int(trade_id), "lacune": []}
    t = con.execute("SELECT id, symbol, side, size, entry_ts, entry, stop, exit_ts, exit, pnl, reason, mode FROM trades WHERE id = ?",
                    (trade_id,)).fetchone()
    if t is None:
        o["lacune"].append("tranzacția nu există")
        return o
    k = ("id", "simbol", "sens", "cantitate", "intrare_ts", "intrare", "stop_tabel", "iesire_ts", "iesire", "pnl", "motiv", "mod")
    o["ordin"] = dict(zip(k, t))
    o["ordin"]["nota_stop"] = "valoarea din trades e stopul inițial; traseul real e în stop_ev"
    if not _are(con, "m15_intentii"):
        o["lacune"].append("fără intenție M15 (tabela intențiilor lipsește)")
    else:
        it = con.execute("SELECT cheie, bara_ts, tip, sens, risc_usd, notional, versiune FROM m15_intentii WHERE trade_id = ?", (trade_id,)).fetchall()
        o["intentii"] = [dict(zip(("cheie", "bara_ts", "tip", "sens", "risc_usd", "notional", "versiune"), r)) for r in it]
        if len(it) == 1 and _are(con, "m20_cronologie"):
            d = con.execute("SELECT decizie_id, bara_ts, decizie_ts, cotatie_ts, origine FROM m20_cronologie WHERE decizie_id = ?",
                            (it[0][0],)).fetchone()
            o["decizie"] = dict(zip(("decizie_id", "bara_ts", "decizie_ts", "cotatie_ts", "origine"), d)) if d else None
            if d is None:
                o["lacune"].append("decizia lipsește din cronologia M20")
        elif not it:
            o["lacune"].append("fără intenție M15 (în afara portofoliului M15)")
        elif len(it) > 1:
            o["lacune"].append("mai multe intenții pentru aceeași tranzacție")
    if _are(con, "executii"):
        ex = con.execute("SELECT ts, faza, sens, cantitate, pret_ref, mijloc, pret_executie, spread FROM executii WHERE trade_id = ? ORDER BY ts",
                         (trade_id,)).fetchall()
        o["executii"] = [dict(zip(("ts", "faza", "sens", "cantitate", "pret_ref", "mijloc", "pret_executie", "spread"), r)) for r in ex]
        faze = [e["faza"] for e in o["executii"]]
        if "intrare" not in faze:
            o["lacune"].append("execuția de intrare lipsește")
        if t[7] is not None and "iesire" not in faze:
            o["lacune"].append("execuția de ieșire lipsește")
    j = con.execute("SELECT ts, tip, suma_usd, nota FROM jurnal_contabil WHERE trade_id = ? ORDER BY ts, id", (trade_id,)).fetchall() \
        if _are(con, "jurnal_contabil") else []
    o["compensari"] = [dict(ts=r[0], tip=r[1], suma=r[2], nota=r[3]) for r in j if "M23 compensare" in (r[3] or "")]
    o["jurnal"] = [dict(ts=r[0], tip=r[1], suma=r[2]) for r in j if "M23 compensare" not in (r[3] or "")]
    fin = [r[0] for r in j if r[1] == "finantare"]
    o["ultima_finantare_ts"] = max(fin) if fin else None
    if o["compensari"]:
        o["lacune"].append("ieșire reconstituită prin compensare (nu execuție observată); ora ieșirii = ultima mișcare, incertă")
    if _are(con, "stop_ev"):
        se = con.execute("SELECT ts, faza, stop_inainte, stop_dupa, motiv, pret_observat, ts_pret, pret_referinta, bid, ask, pret_executie, "
                         "intarziere_ms FROM stop_ev WHERE trade_id = ? ORDER BY ts, id", (trade_id,)).fetchall()
        o["stopuri"] = [dict(zip(("ts", "faza", "stop_inainte", "stop_dupa", "motiv", "pret_observat", "ts_pret", "pret_referinta",
                                  "bid", "ask", "pret_executie", "intarziere_ms"), r)) for r in se]
    else:
        o["stopuri"] = []
    if not any(s["faza"] == "init" for s in o["stopuri"]):
        o["lacune"].append("inițializarea stopului neînregistrată (tranzacție de dinaintea M24)")
    if t[10] in STOP_MOTIVE and not any(s["faza"] == "declansare" for s in o["stopuri"]):
        o["lacune"].append("declanșarea stopului neînregistrată: ordinea intrabar necunoscută (OHLC nu o stabilește), interval incert")
    return o


def clasifica_reintrare(dt_ms, acelasi_sens: bool, motiv_anterior: str | None) -> str:
    """Pragul e inclusiv: 60.000 ms intră, 60.001 nu. Sens schimbat = nu e reintrare pe aceeași teză."""
    if dt_ms is None:
        return "fara_precedent"
    if dt_ms < 0:
        return "suprapunere_de_verificat"
    if not acelasi_sens:
        return "schimbare_sens"
    if dt_ms > PRAG_REINTRARE_MS:
        return "peste_60s"
    if motiv_anterior in STOP_MOTIVE:
        return "dupa_stop"
    if motiv_anterior == "timp expirat":
        return "dupa_expirare"
    return "dupa_alt_motiv"


def compara_reintrari(con, start: int, end: int) -> dict:
    """Reintrările ≤ 60 s în fereastră, după motivul ieșirii precedente, cu netul din registru. Varianta „refuz” ar fi evitat
    pierderile și ar fi abandonat profiturile acelor episoade; costul refuzului = profitul abandonat. Episoadele fără registru
    complet sau compensate (orfane) sunt numărate separat, fără net."""
    tr = con.execute("SELECT id, symbol, side, entry_ts, exit_ts, reason FROM trades WHERE mode = 'simulare' AND entry_ts <= ? "
                     "AND (exit_ts IS NULL OR exit_ts >= ?) ORDER BY entry_ts, id", (end, start - PRAG_REINTRARE_MS)).fetchall()
    j = {}
    for tid, tip, s, nota in con.execute("SELECT trade_id, tip, suma_usd, nota FROM jurnal_contabil WHERE mod = 'simulare' AND trade_id IS NOT NULL "
                                         "AND tip IN ('pnl_realizat','comision_intrare','comision_iesire','finantare')"):
        d = j.setdefault(tid, {"tipuri": set(), "net": 0.0, "comp": False})
        d["tipuri"].add(tip)
        d["net"] += float(s or 0)
        d["comp"] |= "M23 compensare" in (nota or "")
    prev, vazute, out = {}, set(), {}
    for tid, sym, side, te, tx, r in tr:
        if tid in vazute:            # evenimente duplicate
            continue
        vazute.add(tid)
        a = prev.get(sym)
        prev[sym] = (tid, side, tx, r)
        if te < start or tx is None or tx > end:
            continue
        dt = (te - a[2]) if (a and a[2] is not None) else None
        cat = clasifica_reintrare(dt, bool(a and a[1] == side), a[3] if a else None)
        d = j.get(tid, {})
        complet = {"pnl_realizat", "comision_intrare", "comision_iesire"} <= d.get("tipuri", set()) and not d.get("comp")
        g = out.setdefault(cat, {"n": 0, "cu_net": 0, "net_usd": 0.0, "pierderi_evitate_usd": 0.0, "profit_abandonat_usd": 0.0, "fara_net": 0})
        g["n"] += 1
        if complet:
            g["cu_net"] += 1
            g["net_usd"] += d["net"]
            if d["net"] < 0:
                g["pierderi_evitate_usd"] += -d["net"]
            else:
                g["profit_abandonat_usd"] += d["net"]
        else:
            g["fara_net"] += 1
    for g in out.values():
        for k in ("net_usd", "pierderi_evitate_usd", "profit_abandonat_usd"):
            g[k] = round(g[k], 6)
        g["refuz_minus_referinta_usd"] = round(-g["net_usd"], 6) if g["cu_net"] else None
        g["cost_refuz_usd"] = g["profit_abandonat_usd"]
    return {"de_la": start, "pana_la": end, "pe_categorie": out, "prag_ms": PRAG_REINTRARE_MS,
            "nota": "Refuzul reintrării după stop rulează separat ca braț opt-in (m23_stop_semnal_nou); aici, comparația pe aceleași "
                    "episoade: refuz = numerar în locul episodului. Fără atribuirea automată a tuturor reintrărilor stopurilor."}
