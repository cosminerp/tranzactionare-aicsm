"""[CONT] Mandatul 10 §4 — „repornire din checkpoint fără dublarea ordinelor”, pe registrele contului virtual al firmei
(`company/positions.py`, tabelele `pm_*`). Versiunea `repornire-1`. SIMULARE, numai raport; influența pe ordine: zero.

Trei părți:
  1. `control(con)` — citire independentă a registrelor REALE (numai SELECT): ordinele față de ținte (o țintă ordonată o
     singură dată), execuțiile față de ordine (nimic executat peste cantitatea ordinului), jurnalul pe execuție (un comision,
     cel mult un P&L realizat), finanțarea pe (cont, oră, instrument) o singură dată, capitalul inițial o dată, reconcilierea
     numerar / poziții; golurile: barele coordonatorului fără decizia contului (sărite) și orele fără nicio decizie a
     coordonatorului (aplicația oprită), legate de repornirile din `date\\supraveghetor.json`; după o recuperare, orele
     deținute fără finanțare decontată (cu motivul: rata lipsă în ambele surse sau nedecontată).
  2. `proba(con)` — proba controlată, pe o COPIE în fișiere temporare (în afara proiectului și a `date\\`): ultimele 24 de
     bare ale coordonatorilor rulate o dată fără întrerupere (referința) și o dată cu opriri forțate în mijlocul tranzacției
     (după ținte, între execuții, după finanțare, înaintea deciziei, la commit), livrări duble și ore cu workerul oprit;
     după fiecare oprire conexiunea se închide fără commit și se redeschide (repornire din ultimul checkpoint). Două variante:
     conexiunea obișnuită și una în modul autocommit. Se compară ordinele, execuțiile, finanțările, deciziile, pozițiile
     și capitalul marcat, la cent. Verdict: „trece” = 0 ordine / execuții / finanțări dublate, 0 decizii pierdute, capital
     identic.
  3. `pas(con, acum, emis)` — din `coordinator.pas`, cel mult o dată la 6 ore de decizii (sau la versiune nouă): un rând în
     `cont_repornire` (append-only) cu controlul și proba. `/api/repornire` arată ultimul rând și controlul de acum.

Reparația din aceeași rulare (r32, `positions.pas`): partida fiecărui cont e O SINGURĂ tranzacție, cu blocarea scrierii luată
înainte de a citi ce e deja făcut (`BEGIN IMMEDIATE`). Înainte, pe o conexiune în autocommit, o oprire între ordine și decizie
lăsa ordinele scrise fără decizie, iar la repornire contul se bloca (cheie duplicată) sau dubla ținta; două instanțe care
rulau deodată puteau deconta aceeași oră de finanțare de două ori (citire, apoi scriere, fără blocare)."""
from __future__ import annotations

import json
import os
import random
import shutil
import sqlite3
import tempfile
import time
from pathlib import Path

from .company import positions as P

VERSIUNE = "repornire-1"
H = 3_600_000
ORE_PROBA = 24                 # barele coordonatorilor din fereastra probei
CADENTA_ORE = 6                # un rând nou în `cont_repornire` la cel mult 6 ore de decizii
EPS = 1e-9
PUNCTE = {                     # unde se oprește forțat procesul (în mijlocul tranzacției), după prefixul instrucțiunii
    "dupa_tinte": "INSERT INTO PM_TINTE",
    "intre_executii": "INSERT INTO PM_EXECUTII",
    "dupa_finantare": "INSERT INTO PM_JURNAL (CONT, TS, TIP, SYMBOL, SUMA_USD) VALUES",
    "inainte_de_decizie": "INSERT INTO PM_DECIZII",
    "la_commit": None,
}

SCHEMA = ("CREATE TABLE IF NOT EXISTS cont_repornire (ts INTEGER PRIMARY KEY, creat_la INTEGER, versiune TEXT, verdict TEXT, "
          "durata_ms INTEGER, raport TEXT);")


def _exista(con, t: str) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (t,)).fetchone() is not None


def _ora(ts) -> str:
    import datetime as _dt
    return _dt.datetime.fromtimestamp(int(ts) / 1000, _dt.timezone.utc).strftime("%d.%m %H:%M UTC") if ts is not None else "—"


# ------------------------------------------------------------------------------------------------ repornirile cunoscute
def reporniri(cale=None) -> list:
    """Momentele (ms) în care supraveghetorul a (re)pornit aplicația: instalare, revenire la versiunea bună, repornire.
    Numai citire din `date\\supraveghetor.json` (ultimele 100 de evenimente); repornirile din afara lui nu se văd aici."""
    try:
        if cale is None:
            from .config import DATA_DIR
            cale = DATA_DIR / "supraveghetor.json"
        ev = json.loads(Path(cale).read_text(encoding="utf-8")).get("evenimente") or []
    except Exception:                                  # noqa: BLE001
        return []
    out = []
    for e in ev:
        m = str(e.get("msg") or "")
        if any(k in m for k in ("Actualizare instalată", "Revin la versiunea", "repornesc", "Repornesc", "Pornesc aplicația")):
            try:
                out.append({"ts": int(float(e["ts"]) * 1000), "mesaj": m[:160]})
            except Exception:                          # noqa: BLE001
                continue
    return sorted(out, key=lambda x: x["ts"])


# ------------------------------------------------------------------------------------------------ 1. controlul registrelor
def _cont(con, model: str, cont: str, rep: list) -> dict | None:
    dec = [int(r[0]) for r in con.execute("SELECT ts FROM pm_decizii WHERE cont = ? ORDER BY ts", (cont,))]
    if not dec:
        return None
    t0, t1 = dec[0], dec[-1]
    # (a) ordinele față de ținte: Σ ordinelor noi ale unei decizii pe un instrument = cantitatea de executat, o singură dată
    tinte = {(d, s): float(q or 0.0) for d, s, q in con.execute(
        "SELECT t.decizie_id, t.symbol, t.de_executat FROM pm_tinte t JOIN pm_decizii d ON d.decizie_id = t.decizie_id WHERE d.cont = ?", (cont,))}
    ordine, exec_ord = {}, {}
    for oid, d, s, q, ex, st in con.execute("SELECT ordin_id, decizie_id, symbol, cantitate, executat, stare FROM pm_ordine WHERE cont = ?", (cont,)):
        ordine.setdefault((d, s), []).append((oid, float(q or 0.0), float(ex or 0.0), st))
        exec_ord[oid] = (float(q or 0.0), float(ex or 0.0))
    ord_dublate, ord_fara_tinta, ex_tinte = [], [], []
    for (d, s), lst in ordine.items():
        tot = sum(x[1] for x in lst)
        q = tinte.get((d, s))
        if q is None:
            ord_fara_tinta.append({"decizie": d, "symbol": s, "ordine": len(lst)})
        elif abs(tot - q) > EPS * max(1.0, abs(q)):
            ord_dublate.append({"decizie": d, "symbol": s, "de_executat": q, "in_ordine": tot, "ordine": len(lst)})
    neordonate = sum(1 for k, q in tinte.items() if abs(q) > 0 and k not in ordine)
    # (b) execuțiile față de ordine: Σ execuțiilor = „executat” din ordin și nimic peste cantitatea ordinului
    ex_sum = {oid: float(q) for oid, q in con.execute("SELECT ordin_id, SUM(cantitate) FROM pm_executii WHERE cont = ? GROUP BY ordin_id", (cont,))}
    ex_peste, ex_nepotrivite = [], []
    for oid, (q, ex) in exec_ord.items():
        e = ex_sum.get(oid, 0.0)
        if abs(e - ex) > EPS * max(1.0, abs(q)):
            ex_nepotrivite.append({"ordin": oid, "executat_in_ordin": ex, "suma_executiilor": e})
        if abs(e) > abs(q) * (1 + 1e-9) + 1e-12 or (q and e and (e > 0) != (q > 0)):
            ex_peste.append({"ordin": oid, "cantitate": q, "executat": e})
    ex_orfane = [oid for oid in ex_sum if oid not in exec_ord]
    # (c) jurnalul pe execuție: exact un comision, cel mult un P&L realizat
    jur = {}
    for eid, tip, n in con.execute("SELECT exec_id, tip, COUNT(*) FROM pm_jurnal WHERE cont = ? AND exec_id IS NOT NULL GROUP BY exec_id, tip", (cont,)):
        jur[(eid, tip)] = int(n)
    n_ex = con.execute("SELECT COUNT(*) FROM pm_executii WHERE cont = ?", (cont,)).fetchone()[0]
    ids_ex = [r[0] for r in con.execute("SELECT exec_id FROM pm_executii WHERE cont = ?", (cont,))]
    com_lipsa = sum(1 for e in ids_ex if jur.get((e, "comision"), 0) == 0)
    com_dublu = sum(n - 1 for (e, t), n in jur.items() if t == "comision" and n > 1)
    pnl_dublu = sum(n - 1 for (e, t), n in jur.items() if t == "pnl_realizat" and n > 1)
    # (d) finanțarea: o singură dată pe (cont, oră decontată, instrument)
    fin_dubl = [{"ts": int(t), "ora": _ora(t), "symbol": s, "inregistrari": int(n), "suma_usd": float(v)} for t, s, n, v in con.execute(
        "SELECT ts, symbol, COUNT(*), SUM(suma_usd) FROM pm_jurnal WHERE cont = ? AND tip = 'finantare' GROUP BY ts, symbol HAVING COUNT(*) > 1", (cont,))]
    ci = con.execute("SELECT COUNT(*) FROM pm_jurnal WHERE cont = ? AND tip = 'capital_initial'", (cont,)).fetchone()[0]
    # (e) reconcilierea (citire independentă: numerar = capital + P&L − comisioane + finanțare; poziții = Σ execuții)
    rc = P.reconciliaza(con, cont)
    # (f) golurile: barele coordonatorului fără decizia contului (în intervalul în care contul lucra) și orele fără nicio decizie
    acad = [int(r[0]) for r in con.execute("SELECT DISTINCT ts FROM acad_decizii WHERE model = ? AND desk != '-' AND ts >= ? AND ts <= ? ORDER BY ts",
                                           (model, t0, t1))] if _exista(con, "acad_decizii") else []
    facute = set(dec)
    sarite = [t for t in acad if t not in facute]
    cu_cot = set()
    if sarite and _exista(con, "spread_istoric"):                # o singură citire (spread_istoric nu are index pe ts)
        cot = {int(r[0]) for r in con.execute("SELECT DISTINCT ts FROM spread_istoric WHERE ts >= ? AND ts <= ? AND bid > 0",
                                              (min(sarite), max(sarite)))}
        cu_cot = {t for t in sarite if t in cot}
    grila = set(range((t0 // H) * H, t1 + 1, H))
    fara_coord = sorted(grila - set(acad) - facute)
    intervale = []
    for t in fara_coord:
        if intervale and t == intervale[-1][1] + H:
            intervale[-1][1] = t
        else:
            intervale.append([t, t])
    goluri = []
    for a, b in intervale:
        r = [x for x in rep if a - 2 * H <= x["ts"] <= b + 2 * H]
        goluri.append({"de_la": a, "pana_la": b, "ore": (b - a) // H + 1, "text": f"{_ora(a)} → {_ora(b)}",
                       "repornire_aproape": bool(r), "repornire": r[0]["mesaj"] if r else None})
    # (g) după goluri: fiecare oră deținută trebuie decontată o singură dată la decizia următoare (regula din aplica_finantare)
    fin_scrise = {(int(t), s) for t, s in con.execute("SELECT ts, symbol FROM pm_jurnal WHERE cont = ? AND tip = 'finantare'", (cont,))}
    ex_rows = con.execute("SELECT symbol, ts, cantitate FROM pm_executii WHERE cont = ? ORDER BY ts, rowid", (cont,)).fetchall()
    cant, la_bara = {}, {}
    for s, ts, q in ex_rows:
        cant[s] = cant.get(s, 0.0) + float(q)
        la_bara[(s, int(ts))] = cant[s]
    simb = sorted({r[0] for r in ex_rows})
    rate = set()
    if simb:
        qs = ",".join("?" * len(simb))
        for tab in ("funding", "st_funding_oficial"):
            if _exista(con, tab):
                col = "rate" if tab == "funding" else "absolut"
                rate |= {(s, int(t)) for s, t in con.execute(
                    f"SELECT symbol, ts FROM {tab} WHERE symbol IN ({qs}) AND ts >= ? AND ts <= ? AND {col} IS NOT NULL", [*simb, t0 - H, t1])}
    import bisect
    pe_simb = {}
    for (s, t), v in sorted(la_bara.items(), key=lambda z: (z[0][0], z[0][1])):
        pe_simb.setdefault(s, ([], []))
        pe_simb[s][0].append(t)
        pe_simb[s][1].append(v)

    def detinut(s, L):                                  # cantitatea ținută în ora [L, L + 1 h) = după execuțiile de la ≤ L
        ts_, qs_ = pe_simb.get(s, ([], []))
        i = bisect.bisect_right(ts_, L) - 1
        return qs_[i] if i >= 0 else 0.0

    asteptate, lipsa_rata, lipsa_alta, in_plus = 0, 0, [], 0
    for s in simb:
        for L in range((t0 // H) * H, t1, H):
            if abs(detinut(s, L)) <= 1e-12:
                continue
            asteptate += 1
            if (L + H, s) in fin_scrise:
                continue
            if (s, L) not in rate:
                lipsa_rata += 1
            else:
                lipsa_alta.append({"ora": _ora(L), "symbol": s})
    for (t, s) in fin_scrise:                          # o decontare fără poziție ținută în ora ei = în plus
        if abs(detinut(s, t - H)) <= 1e-12:
            in_plus += 1
    dubluri = len(ord_dublate) + len(ex_peste) + com_dublu + pnl_dublu + sum(d["inregistrari"] - 1 for d in fin_dubl) + max(0, ci - 1)
    return {
        "cont": cont, "politica": model, "decizii": len(dec), "de_la": t0, "pana_la": t1,
        "ordine": {"tinte_ordonate": len(ordine), "dublate": len(ord_dublate), "exemple_dublate": ord_dublate[:5],
                   "fara_tinta": len(ord_fara_tinta), "neordonate_fara_cotatie": int(neordonate)},
        "executii": {"total": int(n_ex), "peste_ordin": len(ex_peste), "exemple_peste": ex_peste[:5], "nepotrivite_cu_ordinul": len(ex_nepotrivite),
                     "fara_ordin": len(ex_orfane), "comision_lipsa": int(com_lipsa), "comision_dublu": int(com_dublu), "pnl_dublu": int(pnl_dublu)},
        "finantare": {"ore_detinute": int(asteptate), "decontate": int(asteptate - lipsa_rata - len(lipsa_alta)), "fara_rata": int(lipsa_rata),
                      "nedecontate_cu_rata": len(lipsa_alta), "exemple_nedecontate": lipsa_alta[:5], "fara_pozitie": int(in_plus),
                      "dublate": len(fin_dubl), "exemple_dublate": fin_dubl[:5]},
        "capital_initial_inregistrari": int(ci),
        "reconciliere": {"ok": bool(rc.get("ok")), "abatere_numerar": rc.get("abatere_numerar"), "pozitii_diferite": rc.get("pozitii_diferite")},
        "goluri": {"bare_sarite_cu_cotatie": len(cu_cot), "bare_sarite_fara_cotatie": len(sarite) - len(cu_cot),
                   "exemple_sarite": [_ora(t) for t in sarite[:6]], "ore_fara_decizia_coordonatorului": len(fara_coord),
                   "intervale": goluri[-8:], "intervale_total": len(goluri)},
        "dubluri_total": int(dubluri),
    }


def control(con, acum_ms: int | None = None, rep: list | None = None) -> dict:
    """Controlul registrelor reale `pm_*` (numai citire)."""
    t = time.time()
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    if not _exista(con, "pm_decizii"):
        return {"versiune": VERSIUNE, "as_of": acum, "stare": "fara_registre", "conturi": []}
    rep = reporniri() if rep is None else rep
    conturi = [c for c in (_cont(con, m, k, rep) for m, k in P.CONTURI.items()) if c]
    if conturi:
        t0 = min(c["de_la"] for c in conturi)
        t1 = max(c["pana_la"] for c in conturi)
    else:
        t0 = t1 = None
    rep_in = [r for r in rep if t0 is not None and t0 <= r["ts"] <= t1 + H]
    return {"versiune": VERSIUNE, "as_of": acum, "stare": "ok", "conturi": conturi,
            "reporniri_supraveghetor": {"in_fereastra": len(rep_in), "ultimele": [{"ora": _ora(r["ts"]), "mesaj": r["mesaj"]} for r in rep_in[-6:]]},
            "dubluri_total": sum(c["dubluri_total"] for c in conturi),
            "reconciliere_ok": all(c["reconciliere"]["ok"] for c in conturi),
            "durata_ms": int((time.time() - t) * 1000)}


# ------------------------------------------------------------------------------------------------ 2. proba controlată
class _Prabusire(Exception):
    """Oprirea forțată simulată (procesul moare în mijlocul tranzacției)."""


class _ConProba:
    """Conexiunea văzută de `positions.pas`, cu o oprire forțată la a k-a instrucțiune de un anumit fel (sau la commit).
    Nu atinge nimic global: pasul real al coordonatorului, din alt fir, nu e afectat."""

    def __init__(self, con, punct: str | None = None, k: int = 1):
        self._c, self.punct, self.ramase, self.lovit = con, punct, max(1, int(k)), False

    def _verifica(self, sql: str):
        pref = PUNCTE.get(self.punct) if self.punct else None
        if pref and not self.lovit and " ".join(sql.split()).upper().startswith(pref):
            self.ramase -= 1
            if self.ramase <= 0:
                self.lovit = True
                raise _Prabusire(self.punct)

    def execute(self, sql, par=()):
        self._verifica(sql)
        return self._c.execute(sql, par)

    def executemany(self, sql, rows):
        self._verifica(sql)
        return self._c.executemany(sql, rows)

    def executescript(self, s):
        return self._c.executescript(s)

    def commit(self):
        if self.punct == "la_commit" and not self.lovit:
            self.lovit = True
            raise _Prabusire("la_commit")
        return self._c.commit()

    def rollback(self):
        return self._c.rollback()

    @property
    def in_transaction(self):
        return self._c.in_transaction

    def __getattr__(self, n):
        return getattr(self._c, n)


def _deschide(cale, autocommit: bool):
    c = sqlite3.connect(str(cale), timeout=30)
    if autocommit:
        c.isolation_level = None
    return c


def _baza_probei(sursa, cale, ore: int, acum_ms: int | None):
    """Copia minimă pentru `positions.pas`: deciziile coordonatorilor (ultimele `ore` bare cu cotație), cotațiile și ratele
    instrumentelor lor; registrele `pm_*` goale. Numai citire din sursă."""
    modele = list(P.CONTURI)
    q = ",".join("?" * len(modele))
    lim = int(acum_ms) if acum_ms is not None else 1 << 62
    cand = [int(r[0]) for r in sursa.execute(
        f"SELECT DISTINCT ts FROM acad_decizii WHERE model IN ({q}) AND desk != '-' AND ts <= ? ORDER BY ts DESC LIMIT ?",
        [*modele, lim, int(ore) * 3])]
    cot = {}
    if cand:                                     # aceeași condiție ca în pas (EXISTS cotație la bară), dintr-o singură citire
        for sy, t, b, a in sursa.execute("SELECT symbol, ts, bid, ask FROM spread_istoric WHERE ts >= ? AND ts <= ? AND bid > 0 AND ask >= bid",
                                         (min(cand), max(cand))):
            cot.setdefault(int(t), (sy, int(t), b, a))
        cot_toate = {int(r[0]) for r in sursa.execute("SELECT DISTINCT ts FROM spread_istoric WHERE ts >= ? AND ts <= ?", (min(cand), max(cand)))}
    else:
        cot_toate = set()
    bare = [t for t in cand if t in cot_toate][:int(ore)][::-1]
    m = sqlite3.connect(str(cale), timeout=30)
    try:
        m.execute("PRAGMA journal_mode=WAL")
        m.executescript(P.SCHEMA)
        m.executescript("CREATE TABLE acad_decizii (ts INTEGER, desk TEXT, model TEXT, pozitii TEXT, PRIMARY KEY (ts, desk, model));"
                        "CREATE TABLE spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, PRIMARY KEY (symbol, ts));"
                        "CREATE INDEX ix_p_spread_ts ON spread_istoric (ts);"
                        "CREATE TABLE funding (symbol TEXT, ts INTEGER, rate REAL, PRIMARY KEY (symbol, ts));"
                        "CREATE TABLE st_funding_oficial (symbol TEXT, ts INTEGER, absolut REAL, relativ REAL, PRIMARY KEY (symbol, ts));")
        if not bare:
            m.commit()
            return bare, []
        t0, t1 = bare[0], bare[-1]
        rows = sursa.execute(f"SELECT ts, desk, model, pozitii FROM acad_decizii WHERE model IN ({q}) AND desk != '-' AND ts >= ? AND ts <= ?",
                             [*modele, t0, t1]).fetchall()
        m.executemany("INSERT OR IGNORE INTO acad_decizii VALUES (?,?,?,?)", rows)
        simb = set()
        for _, _, _, pj in rows:
            try:
                simb |= {p["symbol"] for p in json.loads(pj or "[]") if p.get("w_cro", 0) > 0}
            except Exception:                          # noqa: BLE001
                continue
        simb = sorted(simb)
        if simb:
            qs = ",".join("?" * len(simb))
            m.executemany("INSERT OR IGNORE INTO spread_istoric VALUES (?,?,?,?)", sursa.execute(
                f"SELECT symbol, ts, bid, ask FROM spread_istoric WHERE symbol IN ({qs}) AND ts >= ? AND ts <= ? AND bid > 0 AND ask >= bid",
                [*simb, t0 - 3 * H, t1]).fetchall())
            for tab, cols in (("funding", "symbol, ts, rate"), ("st_funding_oficial", "symbol, ts, absolut, relativ")):
                if _exista(sursa, tab):
                    m.executemany(f"INSERT OR IGNORE INTO {tab} VALUES ({','.join('?' * len(cols.split(',')))})", sursa.execute(
                        f"SELECT {cols} FROM {tab} WHERE symbol IN ({qs}) AND ts >= ? AND ts <= ?", [*simb, t0 - 2 * H, t1]).fetchall())
        # barele fără cotație pentru instrumentele propuse rămân bare (EXISTS din pas): un rând-marcaj din sursă
        for t in bare:
            if t in cot:
                m.execute("INSERT OR IGNORE INTO spread_istoric VALUES (?,?,?,?)", cot[t])
            elif m.execute("SELECT 1 FROM spread_istoric WHERE ts = ?", (t,)).fetchone() is None:
                m.execute("INSERT OR IGNORE INTO spread_istoric VALUES (?,?,?,?)", ("__marcaj__", t, 0.0, 0.0))
        m.commit()
        return bare, simb
    finally:
        m.close()


def instantaneu(con) -> dict:
    """Starea registrelor pe fiecare cont, comparabilă la cent."""
    out = {}
    for cont in P.CONTURI.values():
        r = {"decizii": {int(t) for (t,) in con.execute("SELECT ts FROM pm_decizii WHERE cont = ?", (cont,))},
             "ordine": {o: (s, f, round(q, 12), round(e, 12), st) for o, s, f, q, e, st in con.execute(
                 "SELECT ordin_id, symbol, fel, cantitate, executat, stare FROM pm_ordine WHERE cont = ?", (cont,))},
             "executii": {e: (round(q, 12), round(px, 10), round(c, 10), round(p or 0.0, 10)) for e, q, px, c, p in con.execute(
                 "SELECT exec_id, cantitate, pret, comision_usd, pnl_realizat_usd FROM pm_executii WHERE cont = ?", (cont,))},
             "jurnal": {t: (int(n), round(v, 6)) for t, n, v in con.execute(
                 "SELECT tip, COUNT(*), COALESCE(SUM(suma_usd), 0) FROM pm_jurnal WHERE cont = ? GROUP BY tip", (cont,))},
             "fin_dublate": sum(int(n) - 1 for (n,) in con.execute(
                 "SELECT COUNT(*) FROM pm_jurnal WHERE cont = ? AND tip = 'finantare' GROUP BY ts, symbol HAVING COUNT(*) > 1", (cont,))),
             "pozitii": {s: round(q, 12) for s, q in con.execute("SELECT symbol, cantitate FROM pm_pozitii WHERE cont = ? AND ABS(cantitate) > 1e-12", (cont,))},
             "marcaje": {int(t): c for t, c in con.execute("SELECT ts, capital FROM pm_marcaje WHERE cont = ?", (cont,))},
             "idei": con.execute("SELECT COUNT(*) FROM pm_idei WHERE cont = ?", (cont,)).fetchone()[0],
             "numerar": P._numerar(con, cont)}
        out[cont] = r
    return out


def compara(ref: dict, rep: dict) -> dict:
    """Diferențele dintre referință (fără opriri) și rularea cu opriri / reporniri."""
    out, total = {}, 0
    for cont, a in ref.items():
        b = rep.get(cont) or {"decizii": set(), "ordine": {}, "executii": {}, "jurnal": {}, "fin_dublate": 0, "pozitii": {}, "marcaje": {},
                              "idei": 0, "numerar": 0.0}
        ord_plus = [o for o in b["ordine"] if o not in a["ordine"]]
        ord_dif = [o for o in b["ordine"] if o in a["ordine"] and b["ordine"][o] != a["ordine"][o]]
        ex_plus = [e for e in b["executii"] if e not in a["executii"]]
        ex_dif = [e for e in b["executii"] if e in a["executii"] and b["executii"][e] != a["executii"][e]]
        fin_a, fin_b = a["jurnal"].get("finantare", (0, 0.0)), b["jurnal"].get("finantare", (0, 0.0))
        jur_dif = {t: {"referinta": a["jurnal"].get(t), "cu_reporniri": b["jurnal"].get(t)} for t in set(a["jurnal"]) | set(b["jurnal"])
                   if a["jurnal"].get(t) != b["jurnal"].get(t)}
        comune = set(a["marcaje"]) & set(b["marcaje"])
        dm = max((abs((a["marcaje"][t] or 0.0) - (b["marcaje"][t] or 0.0)) for t in comune), default=0.0)
        u_a = a["marcaje"][max(a["marcaje"])] if a["marcaje"] else None
        u_b = b["marcaje"][max(b["marcaje"])] if b["marcaje"] else None
        d_cap = (u_b - u_a) if (u_a is not None and u_b is not None) else (None if u_a != u_b else 0.0)
        r = {"decizii_referinta": len(a["decizii"]), "decizii_cu_reporniri": len(b["decizii"]),
             "decizii_pierdute": len(a["decizii"] - b["decizii"]), "decizii_in_plus": len(b["decizii"] - a["decizii"]),
             "ordine_referinta": len(a["ordine"]), "ordine_cu_reporniri": len(b["ordine"]),
             "ordine_dublate": len(ord_plus), "ordine_lipsa": len([o for o in a["ordine"] if o not in b["ordine"]]), "ordine_diferite": len(ord_dif),
             "executii_referinta": len(a["executii"]), "executii_dublate": len(ex_plus),
             "executii_lipsa": len([e for e in a["executii"] if e not in b["executii"]]), "executii_diferite": len(ex_dif),
             "finantari_referinta": fin_a[0], "finantari_cu_reporniri": fin_b[0], "finantari_dublate": int(b["fin_dublate"]),
             "finantare_usd_dif": round(fin_b[1] - fin_a[1], 6), "jurnal_diferit": jur_dif,
             "pozitii_diferite": {s: (a["pozitii"].get(s), b["pozitii"].get(s)) for s in set(a["pozitii"]) | set(b["pozitii"])
                                  if a["pozitii"].get(s) != b["pozitii"].get(s)},
             "capital_final_referinta": u_a, "capital_final_cu_reporniri": u_b, "capital_final_dif": d_cap,
             "marcaje_abatere_max": dm, "numerar_dif": b["numerar"] - a["numerar"]}
        r["abateri"] = int(r["decizii_pierdute"] + r["decizii_in_plus"] + r["ordine_dublate"] + r["ordine_lipsa"] + r["ordine_diferite"]
                           + r["executii_dublate"] + r["executii_lipsa"] + r["executii_diferite"] + r["finantari_dublate"]
                           + (fin_a[0] != fin_b[0]) + len(r["pozitii_diferite"]) + (d_cap is None or abs(d_cap) > 0.005)
                           + (dm > 0.005) + (abs(r["numerar_dif"]) > 0.005))
        total += r["abateri"]
        out[cont] = r
    return {"conturi": out, "abateri": total}


def _plan(n: int, seed: int) -> list:
    """Pe fiecare pas: normal / oprire forțată (punct, a câta instrucțiune) / livrare dublă / worker oprit. Primele opriri trec
    prin toate punctele, ca fiecare să fie încercat cel puțin o dată."""
    rnd = random.Random(seed)
    puncte = list(PUNCTE)
    out, k = [], 0
    for i in range(n):
        x = rnd.random()
        if i == n - 1:
            out.append(("normal",))
        elif x < 0.45:
            if k < len(puncte):                         # prima trecere: fiecare punct la prima lui instrucțiune
                p, a_cata = puncte[k], 1
            else:
                p, a_cata = rnd.choice(puncte), rnd.randint(1, 3)
            k += 1
            out.append(("oprire", p, a_cata))
        elif x < 0.60:
            out.append(("dubla",))
        elif x < 0.75:
            out.append(("oprit",))
        else:
            out.append(("normal",))
    return out


def _ruleaza(cale, bare: list, plan: list | None, autocommit: bool, ref_pas=None) -> dict:
    """Pașii coordonatorului bară cu bară. `plan` None = referința (fără opriri). După o oprire forțată: conexiunea se închide
    fără commit (procesul a murit), apoi se redeschide și pasul se reia (repornire din ultimul checkpoint)."""
    pas = ref_pas or P.pas
    st = {"opriri_planificate": 0, "opriri_efective": 0, "pe_punct": {}, "livrari_duble": 0, "ore_oprit": 0, "reporniri": 0,
          "erori_la_reluare": [], "blocat_de_la": None}
    con = _deschide(cale, autocommit)
    try:
        for i, T in enumerate(bare):
            act = plan[i] if plan else ("normal",)
            if act[0] == "oprit":
                st["ore_oprit"] += 1
                continue
            if act[0] == "oprire":
                st["opriri_planificate"] += 1
                px = _ConProba(con, act[1], act[2])
                try:
                    pas(px, int(T), int(T))
                except _Prabusire:
                    st["opriri_efective"] += 1
                    st["pe_punct"][act[1]] = st["pe_punct"].get(act[1], 0) + 1
                    con.close()                                    # procesul a murit: nimic necomis nu rămâne
                    con = _deschide(cale, autocommit)              # repornire din ultimul checkpoint
                    st["reporniri"] += 1
                except Exception as e:                             # noqa: BLE001
                    st["erori_la_reluare"].append(f"{_ora(T)}: {repr(e)[:160]}")
                    st["blocat_de_la"] = st["blocat_de_la"] or _ora(T)
                    try:
                        con.rollback()
                    except Exception:                              # noqa: BLE001
                        pass
            try:
                pas(con, int(T), int(T))
                if act[0] == "dubla":
                    st["livrari_duble"] += 1
                    pas(con, int(T), int(T))
            except Exception as e:                                 # noqa: BLE001 — un cont blocat după o repornire: se notează, se continuă
                st["erori_la_reluare"].append(f"{_ora(T)}: {repr(e)[:160]}")
                st["blocat_de_la"] = st["blocat_de_la"] or _ora(T)
                try:
                    con.rollback()
                except Exception:                                  # noqa: BLE001
                    pass
        st["stare"] = instantaneu(con)
    finally:
        con.close()
    st["erori_la_reluare"] = st["erori_la_reluare"][:8]
    return st


def _sterge(d):
    for _ in range(5):
        try:
            shutil.rmtree(d)
            return True
        except FileNotFoundError:
            return True
        except Exception:                                          # noqa: BLE001 — Windows: fișierul se eliberează cu o mică întârziere
            time.sleep(0.2)
    shutil.rmtree(d, ignore_errors=True)
    return not os.path.exists(d)


def proba(sursa, acum_ms: int | None = None, ore: int = ORE_PROBA, seed: int = 32, variante=("implicita", "autocommit"),
          director=None, ref_pas=None) -> dict:
    """Proba controlată pe o copie. `sursa`: conexiunea (citire) la baza reală sau la una de test."""
    d = tempfile.mkdtemp(prefix="repornire_", dir=director)
    rez = {}
    try:
        base = Path(d) / "baza.db"
        bare, simb = _baza_probei(sursa, base, ore, acum_ms)
        if len(bare) < 3:
            rez = {"stare": "insuficient", "motiv": f"{len(bare)} bare ale coordonatorilor cu cotație (trebuie ≥ 3)", "bare": len(bare)}
            return rez
        ref_cale = Path(d) / "referinta.db"
        shutil.copyfile(base, ref_cale)
        ref = _ruleaza(ref_cale, bare, None, False, ref_pas)
        plan = _plan(len(bare), seed)
        rezultate = {}
        for v in variante:
            c = Path(d) / f"{v}.db"
            shutil.copyfile(base, c)
            r = _ruleaza(c, bare, plan, v == "autocommit", ref_pas)
            cmp = compara(ref["stare"], r.pop("stare"))
            trece = cmp["abateri"] == 0 and not r["erori_la_reluare"] and r["opriri_efective"] >= 1
            sume = {k: sum(x[k] for x in cmp["conturi"].values()) for k in ("ordine_dublate", "executii_dublate", "finantari_dublate", "decizii_pierdute")}
            rezultate[v] = {"verdict": "trece" if trece else "pică", **sume, **r, **cmp}
        rez.update({"stare": "ok", "bare": len(bare), "de_la": _ora(bare[0]), "pana_la": _ora(bare[-1]), "instrumente": len(simb),
                    "plan": {"opriri": sum(1 for a in plan if a[0] == "oprire"), "duble": sum(1 for a in plan if a[0] == "dubla"),
                             "oprit": sum(1 for a in plan if a[0] == "oprit"), "seed": seed},
                    "referinta": {c: {"decizii": len(s["decizii"]), "ordine": len(s["ordine"]), "executii": len(s["executii"]),
                                      "finantari": s["jurnal"].get("finantare", (0, 0.0))[0],
                                      "capital_final": (s["marcaje"][max(s["marcaje"])] if s["marcaje"] else None)} for c, s in ref["stare"].items()},
                    "variante": rezultate,
                    "verdict": "trece" if all(x["verdict"] == "trece" for x in rezultate.values()) else "pică"})
        return rez
    finally:
        if not _sterge(d):                                          # un fișier rămas = semnalat, nu ascuns
            rez["fisiere_ramase"] = d


def raport(con, acum_ms: int | None = None, cu_proba: bool = True, director=None) -> dict:
    t = time.time()
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    rep = reporniri()
    c = control(con, acum, rep)
    out = {"versiune": VERSIUNE, "as_of": acum, "control": c}
    if cu_proba and c.get("stare") == "ok":
        try:
            out["proba"] = proba(con, acum_ms=acum, director=director)
        except Exception as e:                                     # noqa: BLE001 — proba eșuată se vede, nu se ascunde
            out["proba"] = {"stare": "eroare", "eroare": repr(e)[:300]}
    p = out.get("proba") or {}
    if c.get("stare") != "ok":
        v = "fara_registre"
    elif c["dubluri_total"] > 0 or not c["reconciliere_ok"]:
        v = "abateri_in_registre"
    elif cu_proba and p.get("stare") == "ok" and p.get("verdict") != "trece":
        v = "proba_pica"
    elif cu_proba and p.get("stare") != "ok":
        v = "proba_neefectuata"
    else:
        v = "trece"
    out["verdict"] = v
    out["durata_ms"] = int((time.time() - t) * 1000)
    out["text"] = text_scurt(out)
    return out


def text_scurt(r: dict | None) -> str:
    if not r:
        return "Proba repornirii: încă nu a rulat."
    c, p = r.get("control") or {}, r.get("proba") or {}
    parti = []
    for x in c.get("conturi") or []:
        parti.append(f"{x['cont']}: {x['decizii']} decizii, dubluri {x['dubluri_total']}, bare sărite {x['goluri']['bare_sarite_cu_cotatie']}"
                     f"+{x['goluri']['bare_sarite_fara_cotatie']}, ore fără coordonator {x['goluri']['ore_fara_decizia_coordonatorului']}, "
                     f"finanțare {x['finantare']['decontate']}/{x['finantare']['ore_detinute']} ore")
    if p.get("stare") == "ok":
        v = p.get("variante") or {}
        parti.append("proba: " + "; ".join(f"{k} {x['verdict']} ({x['opriri_efective']} opriri, ordine dublate {x['ordine_dublate']}, "
                                           f"finanțări dublate {x['finantari_dublate']}, decizii pierdute {x['decizii_pierdute']})" for k, x in v.items()))
    elif p:
        parti.append(f"proba: {p.get('stare')} {p.get('motiv') or p.get('eroare') or ''}".strip())
    return f"[{r.get('verdict')}] " + " · ".join(parti)


# ------------------------------------------------------------------------------------------------ 3. pasul și citirea
def pas(con, acum: int, emis: int) -> dict | None:
    """Din `coordinator.pas`: cel mult o dată la 6 ore de decizii ale contului (sau la versiune nouă), un rând nou."""
    con.executescript(SCHEMA)
    if not _exista(con, "pm_decizii"):
        return None
    u = con.execute("SELECT MAX(ts) FROM pm_decizii").fetchone()[0]
    if u is None:
        return None
    ant = con.execute("SELECT ts, versiune FROM cont_repornire ORDER BY ts DESC LIMIT 1").fetchone()
    if ant and ant[1] == VERSIUNE and int(u) - int(ant[0]) < CADENTA_ORE * H:
        return None
    r = raport(con, acum_ms=emis)
    con.execute("INSERT OR IGNORE INTO cont_repornire VALUES (?,?,?,?,?,?)",
                (int(u), int(emis), VERSIUNE, r["verdict"], int(r["durata_ms"]), json.dumps(r, default=str, ensure_ascii=False)))
    con.commit()
    return r


def ultimul(con) -> dict | None:
    if not _exista(con, "cont_repornire"):
        return None
    r = con.execute("SELECT ts, creat_la, raport FROM cont_repornire ORDER BY ts DESC LIMIT 1").fetchone()
    if not r:
        return None
    d = json.loads(r[2])
    d["rand_ts"], d["scris_la"] = int(r[0]), int(r[1])
    return d


def rezumat(con) -> dict | None:
    """Pentru `/api/firma`: verdictul și textul ultimului rând."""
    u = ultimul(con)
    return None if u is None else {"verdict": u.get("verdict"), "scris_la": u.get("scris_la"), "text": u.get("text")}


def din_motor(engine, proba_acum: bool = False) -> dict:
    """`/api/repornire`: ultimul rând salvat + controlul de acum (numai citire); `proba=1` rulează și proba pe loc (copie)."""
    db = Path(engine.store.path)
    con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True, timeout=10)
    try:
        out = {"ultimul": ultimul(con)}
        out["acum"] = raport(con, cu_proba=bool(proba_acum))
        return out
    finally:
        con.close()
