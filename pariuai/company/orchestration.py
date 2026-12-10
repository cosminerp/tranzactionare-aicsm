"""COO: un ciclu al companiei pe fiecare bară de decizie, plus evaluarea (CFO/Audit) după maturizare.

Totul e append-only și idempotent: o bară se procesează o singură dată, un rezultat se scrie o singură dată.
Fără viitor: la bara T, specialiștii văd doar scenarii al căror rezultat era cunoscut la T (ts + orizont <= T).
Rulează în umbră: nu trimite ordine și nu atinge contul demo."""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import SCHEMA_VERSION, registry
from .desks import Specialisti, propune, SPREAD_MAX
from .portfolio import aloca
from .risk_control import evalueaza, versiune_limite

H = 3_600_000
ORIZONT = 6
N_ALEATOR = 30
SCHEMA = """
CREATE TABLE IF NOT EXISTS comp_instrumente (symbol TEXT PRIMARY KEY, desk TEXT, clasa TEXT, prima_data INTEGER);
CREATE TABLE IF NOT EXISTS comp_puls (ts INTEGER, desk TEXT, stare TEXT, n_instrumente INTEGER, n_eligibile INTEGER, n_idei INTEGER,
  n_experiment INTEGER, evidenta INTEGER, scris_la INTEGER, PRIMARY KEY (ts, desk));
CREATE TABLE IF NOT EXISTS comp_oportunitati (ts INTEGER, desk TEXT, symbol TEXT, sens INTEGER, h INTEGER, mu_pb REAL, q05_pb REAL,
  q95_pb REAL, p_net_pozitiv REAL, incertitudine_pb REAL, evidenta INTEGER, model TEXT, experiment INTEGER, spread REAL,
  realizat_pb REAL, schema INTEGER, PRIMARY KEY (ts, desk, symbol, sens));
CREATE TABLE IF NOT EXISTS comp_portofoliu (ts INTEGER, symbol TEXT, sens INTEGER, desk TEXT, mu_pb REAL, w_cio REAL, w_cro REAL,
  realizat_pb REAL, PRIMARY KEY (ts, symbol, sens));
CREATE TABLE IF NOT EXISTS comp_cicluri (ts INTEGER PRIMARY KEY, brut_cio REAL, brut_cro REAL, verdict TEXT, motive TEXT, conflicte TEXT,
  motiv_cio TEXT, limite TEXT, n_eligibile INTEGER, scris_la INTEGER,
  net_companie_pb REAL, net_generatie_pb REAL, net_aleator_pb REAL, aleator_p REAL, evaluat_la INTEGER);
"""


def _con(db) -> sqlite3.Connection:
    con = sqlite3.connect(Path(db), timeout=30)
    con.executescript(SCHEMA)
    return con


def _decizii(con, ts: int) -> pd.DataFrame:
    d = pd.read_sql("SELECT symbol, ansamblu, rang, retea FROM lab_scenarii_decizie WHERE ts = ?", con, params=(int(ts),))
    q = pd.read_sql("SELECT symbol, bid, ask FROM spread_istoric WHERE ts = ?", con, params=(int(ts),))
    if not q.empty:
        mid = (q["bid"] + q["ask"]) / 2
        q["sp0"] = np.where((q["bid"] > 0) & (q["ask"] >= q["bid"]), (q["ask"] - q["bid"]) / mid, np.nan)
    else:
        q = pd.DataFrame(columns=["symbol", "sp0"])
    d = d.merge(q[["symbol", "sp0"]], on="symbol", how="left")   # fără cotație la T -> sp0 lipsă -> neeligibil
    d["desk"] = d["symbol"].map(registry.birou)
    return d[d["desk"].notna()]


def _istoric(con, ts: int) -> pd.DataFrame:
    """Scenarii cu rezultat CUNOSCUT la momentul ts (ts_scenariu + orizont <= ts), pe piețe lichide."""
    h = pd.read_sql(
        "SELECT s.ts, s.symbol, d.ansamblu, d.rang, d.retea, s.net_long_pb, s.net_short_pb FROM lab_scenarii s "
        "JOIN lab_scenarii_decizie d ON d.ts = s.ts AND d.symbol = s.symbol "
        "WHERE s.h = ? AND s.ts <= ? AND s.sp0 < ? AND d.ansamblu IS NOT NULL AND s.net_long_pb IS NOT NULL",
        con, params=(ORIZONT, int(ts) - ORIZONT * H, SPREAD_MAX))
    h["desk"] = h["symbol"].map(registry.birou)
    return h[h["desk"].notna()]


def _bara(con, ts: int, acum_ms: int):
    d = _decizii(con, ts)
    if d.empty:
        return
    sp = Specialisti(_istoric(con, ts))
    ops, puls = [], []
    for desk in registry.BIROURI:
        r = d[d["desk"] == desk]
        st = registry.stare(desk, len(r))
        idei = propune(desk, r, sp, ts, ORIZONT) if st == "shadow" else []
        ops += idei
        el = int(((r["sp0"] < SPREAD_MAX) & r["ansamblu"].notna()).sum())
        puls.append((int(ts), desk, st, len(r), el, len(idei), sum(o.experiment for o in idei), int(sp.n.get(desk, 0)), acum_ms))
    intent = aloca(ops, ts)
    # CRO judecă la momentul deciziei (la reluarea istoricului, „acum” al deciziei e chiar bara ei)
    verdict = evalueaza(intent, dict(zip(d["symbol"], d["sp0"])), acum_ms=int(ts))
    con.executemany("INSERT OR IGNORE INTO comp_instrumente VALUES (?,?,?,?)",
                    [(s, k, registry.clasa(k), int(ts)) for s, k in zip(d["symbol"], d["desk"])])
    con.executemany("INSERT OR IGNORE INTO comp_puls VALUES (?,?,?,?,?,?,?,?,?)", puls)
    con.executemany("INSERT OR IGNORE INTO comp_oportunitati VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,NULL,?)",
                    [(o.decision_ts, o.desk_id, o.instrument_id, o.direction, o.horizon_h, o.expected_net_bps, o.q05_bps, o.q95_bps,
                      o.probability_net_positive, o.uncertainty_bps, o.evidence_n, o.model_id, int(o.experiment), o.spread,
                      SCHEMA_VERSION) for o in ops])
    con.executemany("INSERT OR IGNORE INTO comp_portofoliu VALUES (?,?,?,?,?,?,?,NULL)",
                    [(int(ts), k[0], k[1], intent.desks[k], intent.mu_bps[k], w, verdict.approved.get(k, 0.0))
                     for k, w in intent.weights.items()])
    el_tot = int(((d["sp0"] < SPREAD_MAX) & d["ansamblu"].notna()).sum())
    con.execute("INSERT OR IGNORE INTO comp_cicluri (ts, brut_cio, brut_cro, verdict, motive, conflicte, motiv_cio, limite, n_eligibile, scris_la) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                (int(ts), intent.gross, float(sum(verdict.approved.values())), verdict.status,
                 json.dumps(verdict.reasons, ensure_ascii=False), json.dumps(intent.conflicts, ensure_ascii=False), intent.reason,
                 verdict.risk_limits_version, el_tot, acum_ms))
    con.commit()


def _evalueaza(con, acum_ms: int) -> int:
    """CFO/Audit: rezultatul fiecărei bare, o singură dată, când toate scenariile ei sunt maturizate. Compania față de
    generația existentă (top 2 LONG + 2 SHORT după ansamblu, aceeași expunere) și față de aleator (aceeași expunere)."""
    gata = 0
    for (ts,) in con.execute("SELECT ts FROM comp_cicluri WHERE evaluat_la IS NULL AND ts <= ? ORDER BY ts",
                             (acum_ms - (ORIZONT + 1) * H,)).fetchall():
        s = pd.read_sql("SELECT s.symbol, s.net_long_pb, s.net_short_pb, s.sp0, d.ansamblu FROM lab_scenarii s "
                        "JOIN lab_scenarii_decizie d ON d.ts = s.ts AND d.symbol = s.symbol WHERE s.ts = ? AND s.h = ?",
                        con, params=(int(ts), ORIZONT))
        if s.empty:
            if acum_ms - ts > 48 * H:      # scenariile acestei bare nu vor mai apărea: închidem fără rezultat
                con.execute("UPDATE comp_cicluri SET evaluat_la = ? WHERE ts = ?", (acum_ms, int(ts)))
            continue
        nl, ns = dict(zip(s["symbol"], s["net_long_pb"])), dict(zip(s["symbol"], s["net_short_pb"]))
        rez = lambda sym, sens: (nl if sens > 0 else ns).get(sym)
        for desk, sym, sens in con.execute("SELECT desk, symbol, sens FROM comp_oportunitati WHERE ts = ? AND realizat_pb IS NULL", (int(ts),)).fetchall():
            v = rez(sym, sens)
            if v is not None and v == v:
                con.execute("UPDATE comp_oportunitati SET realizat_pb = ? WHERE ts = ? AND desk = ? AND symbol = ? AND sens = ?",
                            (float(v), int(ts), desk, sym, sens))
        net_c, brut = 0.0, 0.0
        for sym, sens, w in con.execute("SELECT symbol, sens, w_cro FROM comp_portofoliu WHERE ts = ?", (int(ts),)).fetchall():
            v = rez(sym, sens)
            if v is not None and v == v:
                con.execute("UPDATE comp_portofoliu SET realizat_pb = ? WHERE ts = ? AND symbol = ? AND sens = ?", (float(v), int(ts), sym, sens))
                net_c += w * float(v); brut += w
        el = s[(s["sp0"] < SPREAD_MAX) & s["ansamblu"].notna() & s["net_long_pb"].notna()]
        el = el[el["symbol"].map(registry.birou).notna()]
        net_g = net_a = p = None
        if len(el) >= 8:
            o = el.sort_values("ansamblu")
            g = list(o["net_long_pb"].iloc[-2:]) + list(o["net_short_pb"].iloc[:2])
            b = brut if brut > 0 else 1.0                     # aceeași expunere ca portofoliul companiei
            net_g = float(np.mean(g)) * (brut if brut > 0 else 0.0)
            rng = np.random.default_rng(int(ts) % (2 ** 32))
            n_poz = max(1, int(con.execute("SELECT COUNT(*) FROM comp_portofoliu WHERE ts = ? AND w_cro > 0", (int(ts),)).fetchone()[0]))
            L, S = el["net_long_pb"].to_numpy(), el["net_short_pb"].to_numpy()
            trageri = []
            for _ in range(N_ALEATOR):
                i = rng.integers(0, len(el), n_poz)
                sens = rng.integers(0, 2, n_poz)
                trageri.append(float(np.mean(np.where(sens == 1, L[i], S[i]))) * (brut if brut > 0 else 0.0))
            net_a = float(np.mean(trageri))
            p = float(np.mean(np.array(trageri) < net_c)) if brut > 0 else None
        con.execute("UPDATE comp_cicluri SET net_companie_pb = ?, net_generatie_pb = ?, net_aleator_pb = ?, aleator_p = ?, evaluat_la = ? WHERE ts = ?",
                    (net_c, net_g, net_a, p, acum_ms, int(ts)))
        gata += 1
    con.commit()
    return gata


def ciclu(db, acum_ms: int | None = None, max_bare: int = 400) -> dict:
    """Procesează barele de decizie neprocesate (și istoricul, la prima rulare), apoi evaluează ce s-a maturizat."""
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    con = _con(db)
    try:
        try:
            toate = [r[0] for r in con.execute("SELECT DISTINCT ts FROM lab_scenarii_decizie WHERE ts <= ? ORDER BY ts", (acum,)).fetchall()]
        except sqlite3.OperationalError:
            return {"sarit": "motorul de scenarii încă nu are date"}
        facute = {r[0] for r in con.execute("SELECT ts FROM comp_cicluri").fetchall()}
        noi = [t for t in toate if t not in facute][:max_bare]
        for t in noi:
            _bara(con, t, acum)
        ev = _evalueaza(con, acum)
        return {"bare_noi": len(noi), "evaluate": ev}
    finally:
        con.close()


def raport(db) -> dict:
    """Cifrele companiei, din registre: total, pe birou, față de generația existentă și față de aleator."""
    con = _con(db)
    try:
        c = pd.read_sql("SELECT * FROM comp_cicluri WHERE evaluat_la IS NOT NULL AND net_generatie_pb IS NOT NULL ORDER BY ts", con)
        o = pd.read_sql("SELECT desk, sens, mu_pb, experiment, realizat_pb FROM comp_oportunitati WHERE realizat_pb IS NOT NULL", con)
        p = pd.read_sql("SELECT ts, desk, stare, n_instrumente, n_eligibile, evidenta FROM comp_puls WHERE ts = (SELECT MAX(ts) FROM comp_puls)", con)
        tot = {"bare_evaluate": int(len(c))}
        if len(c):
            activ = c[c["brut_cro"] > 0]
            tot.update({
                "bare_cu_pozitii": int(len(activ)), "expunere_medie": float(c["brut_cro"].mean()),
                "net_companie_pb_pe_bara": float(c["net_companie_pb"].mean()),
                "net_generatie_pb_pe_bara": float(c["net_generatie_pb"].mean()),
                "net_aleator_pb_pe_bara": float(c["net_aleator_pb"].mean()),
                "net_companie_total_pb": float(c["net_companie_pb"].sum()),
                "t_companie": float(c["net_companie_pb"].mean() / (c["net_companie_pb"].std() / np.sqrt(len(c)) + 1e-12)) if len(c) > 5 else None,
                "percentila_vs_aleator": float(activ["aleator_p"].mean()) if len(activ) else None,
                "veto": int((c["verdict"] == "veto").sum()), "reduse": int((c["verdict"] == "reduced").sum()),
            })
        birouri = []
        for desk, nume in registry.BIROURI.items():
            pr = p[p["desk"] == desk]
            g = o[o["desk"] == desk]
            b = g[g["experiment"] == 0]
            birouri.append({
                "desk": desk, "nume": nume, "stare": pr["stare"].iloc[0] if len(pr) else "fără date",
                "instrumente": int(pr["n_instrumente"].iloc[0]) if len(pr) else 0,
                "eligibile": int(pr["n_eligibile"].iloc[0]) if len(pr) else 0,
                "evidenta": int(pr["evidenta"].iloc[0]) if len(pr) else 0,
                "idei_evaluate": int(len(g)), "net_idei_pb": float(g["realizat_pb"].mean()) if len(g) else None,
                "idei_cu_avantaj": int(len(b)), "net_cu_avantaj_pb": float(b["realizat_pb"].mean()) if len(b) else None,
                "net_long_pb": float(g[g["sens"] > 0]["realizat_pb"].mean()) if (g["sens"] > 0).any() else None,
                "net_short_pb": float(g[g["sens"] < 0]["realizat_pb"].mean()) if (g["sens"] < 0).any() else None,
            })
        return {"total": tot, "birouri": birouri, "limite": versiune_limite(), "schema": SCHEMA_VERSION}
    finally:
        con.close()
