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
from . import desks as _desks
from .portfolio import aloca
from .risk_control import evalueaza, versiune_limite
from . import finance as _cfo                       # K2 [CONT]: CFO (registrul contului companiei)
from . import risk_control as _cro                  # K2 [CONT]: starea CRO din equity-ul companiei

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


# [LAB] K3 (A4): manifestul barei la T și starea maturizării, în tabele separate (comp_cicluri își păstrează coloanele:
# alte module scriu în el pozițional). Regula etichetei e cea a academiei (`academy.scoreaza`): pending / partial /
# complete / expired_missing; o etichetă întârziată intră o singură dată; o bară finală nu se mai rescrie.
EXPIRARE_H = 48                       # = academy.REGULI["expirare_eticheta_h"]
SCHEMA_K3 = """
CREATE TABLE IF NOT EXISTS comp_manifest (ts INTEGER, symbol TEXT, desk TEXT, sp0 REAL, ansamblu REAL, eligibil INTEGER,
  scris_la INTEGER, PRIMARY KEY (ts, symbol));
CREATE TABLE IF NOT EXISTS comp_maturizare (ts INTEGER PRIMARY KEY, stare TEXT, n_pozitii INTEGER, n_etichete INTEGER,
  n_univers INTEGER, n_univers_etichete INTEGER, n_generatie INTEGER, n_generatie_etichete INTEGER, manifest TEXT, rev INTEGER,
  actualizat_la INTEGER);
"""


SCHEMA_V2 = """
CREATE TABLE IF NOT EXISTS comp_candidati (ts INTEGER, model TEXT, desk TEXT, symbol TEXT, sens INTEGER, h INTEGER, mu_pb REAL,
  selectie_pb REAL, cost_pb REAL, funding_pb REAL, incertitudine_pb REAL, evidenta INTEGER, experiment INTEGER, spread REAL,
  realizat_pb REAL, schema INTEGER, PRIMARY KEY (ts, model, desk, symbol, sens));
CREATE TABLE IF NOT EXISTS comp_candidati_portofoliu (ts INTEGER, model TEXT, symbol TEXT, sens INTEGER, desk TEXT, mu_pb REAL,
  w_cio REAL, w_cro REAL, realizat_pb REAL, PRIMARY KEY (ts, model, symbol, sens));
CREATE TABLE IF NOT EXISTS comp_candidati_cicluri (ts INTEGER, model TEXT, h INTEGER, prag_pb REAL, prag_detalii TEXT,
  n_idei INTEGER, n_peste_prag INTEGER, bare_antrenare INTEGER, brut_cio REAL, brut_cro REAL, verdict TEXT, motiv_cio TEXT,
  scris_la INTEGER, net_pb REAL, net_generatie_pb REAL, net_aleator_pb REAL, aleator_p REAL, evaluat_la INTEGER,
  PRIMARY KEY (ts, model));
"""


def _con(db) -> sqlite3.Connection:
    con = sqlite3.connect(Path(db), timeout=30)
    con.executescript(SCHEMA)
    con.executescript(SCHEMA_V2)
    con.executescript(SCHEMA_K3)
    con.executescript(_cfo.SCHEMA)
    con.executescript(_cro.SCHEMA_RISC)
    con.executescript(_cro.SCHEMA_VERDICTE)          # P1 [CONT]: setul de limite al fiecărui verdict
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
    if d["sp0"].isna().any():
        # [LAB] K0: fotografia deciziei se scrie acum chiar la bară, înainte ca descărcarea Kraken (la ~6 h) să aducă
        # cotația barei; atunci spreadul e cel înregistrat la decizie (`inregistrari`, aceeași bară; cunoscut la T)
        try:
            r = pd.read_sql("SELECT symbol, spread FROM inregistrari WHERE ts = ?", con, params=(int(ts),))
            r = r[pd.to_numeric(r["spread"], errors="coerce") > 0]
            d["sp0"] = d["sp0"].fillna(d["symbol"].map(dict(zip(r["symbol"], r["spread"].astype(float)))))
        except Exception:
            pass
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


def _stare_risc(con, ts, lim, model=None, h=None):
    """(starea contului, necunoscută?) — orice eroare sau răspuns fără cele două pierderi = stare necunoscută.
    `model` / `h` (P1 [CONT]): contul virtual al unei politici candidate (v2), din registrul ei."""
    try:
        st = _cro.stare_cont(con, ts, lim, model=model, h=h) if model else _cro.stare_cont(con, ts, lim)
        if not st or st.get("pierdere_zi_pct") is None or st.get("pierdere_totala_pct") is None:
            return None, True
        return st, False
    except Exception:                          # noqa: BLE001
        return None, True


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
    # K2 [CONT]: stopul zilnic / total din equity-ul companiei (registrul CFO, doar realizat la T); limitele certificate
    # sau ale proprietarului, dacă sunt mai stricte. Mandatul 04 §3: o eroare la citirea stării NU mai înseamnă „pierderi
    # zero” — starea e explicit necunoscută și CRO refuză orice creștere de expunere, cu motivul vizibil.
    # P1 [CONT]: limitele citite cu sursa și momentul; setari.json necitit -> ultimul set salvat, nu cel certificat
    lim, meta_lim = _cro.citeste_limite(con, acum_ms)
    st_cro, necunoscuta = _stare_risc(con, ts, lim)
    spreaduri = dict(zip(d["symbol"], d["sp0"]))
    verdict = evalueaza(intent, spreaduri, acum_ms=int(ts),
                        pierdere_zi_pct=st_cro["pierdere_zi_pct"] if st_cro else 0.0,
                        pierdere_totala_pct=st_cro["pierdere_totala_pct"] if st_cro else 0.0, limite=lim,
                        stare_necunoscuta=necunoscuta)
    con.executemany("INSERT OR IGNORE INTO comp_instrumente VALUES (?,?,?,?)",
                    [(s, k, registry.clasa(k), int(ts)) for s, k in zip(d["symbol"], d["desk"])])
    # [LAB] K3: manifestul barei, la T — universul văzut de companie (pozițiile și ponderile sunt în comp_portofoliu)
    con.executemany("INSERT OR IGNORE INTO comp_manifest VALUES (?,?,?,?,?,?,?)",
                    [(int(ts), s, k, None if sp != sp else float(sp), None if a != a else float(a), int(e), acum_ms)
                     for s, k, sp, a, e in zip(d["symbol"], d["desk"], d["sp0"].astype(float), d["ansamblu"].astype(float),
                                               ((d["sp0"] < SPREAD_MAX) & d["ansamblu"].notna()))])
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
    if st_cro is not None:
        try:
            _cro.scrie_risc(con, ts, st_cro, verdict.approved, acum_ms)
        except Exception:                      # noqa: BLE001
            pass
    try:                                       # P1 [CONT]: setul efectiv de limite + intrările verdictului
        _cro.scrie_verdict(con, ts, _cfo.MODEL, verdict, intent, spreaduri, st_cro, necunoscuta,
                           _cro.limite_aplicate(lim, meta_lim), acum_ms)
    except Exception:                          # noqa: BLE001
        pass
    con.commit()


def _manifest(con, ts: int):
    """Universul barei, cum era la T: din `comp_manifest` (scris la bară); pentru barele de dinainte de K3, reconstituit din
    fotografia deciziei (aceeași funcție pe care a folosit-o bara)."""
    m = pd.read_sql("SELECT symbol, desk, sp0, ansamblu, eligibil FROM comp_manifest WHERE ts = ?", con, params=(int(ts),))
    if len(m):
        return m, "la T"
    d = _decizii(con, ts)
    d["eligibil"] = ((d["sp0"] < SPREAD_MAX) & d["ansamblu"].notna()).astype(int)
    return d[["symbol", "desk", "sp0", "ansamblu", "eligibil"]], "reconstituit"


def _migreaza_k3(con) -> None:
    """Barele închise înainte de K3: complete dacă toate pozițiile au rezultat; altfel redeschise (partial), ca eticheta
    întârziată să intre o dată. Nu rescrie nicio cifră; doar starea."""
    con.execute("INSERT OR IGNORE INTO comp_maturizare (ts, stare, n_pozitii, n_etichete, manifest, rev, actualizat_la) "
                "SELECT c.ts, CASE WHEN c.net_companie_pb IS NULL THEN 'expired_missing' "
                "WHEN (SELECT COUNT(*) FROM comp_portofoliu p WHERE p.ts = c.ts AND p.w_cro > 0 AND p.realizat_pb IS NULL) = 0 "
                "THEN 'complete' ELSE 'partial' END, "
                "(SELECT COUNT(*) FROM comp_portofoliu p WHERE p.ts = c.ts AND p.w_cro > 0), "
                "(SELECT COUNT(*) FROM comp_portofoliu p WHERE p.ts = c.ts AND p.w_cro > 0 AND p.realizat_pb IS NOT NULL), "
                "'vechi', 0, c.evaluat_la FROM comp_cicluri c WHERE c.evaluat_la IS NOT NULL "
                "AND NOT EXISTS (SELECT 1 FROM comp_maturizare m WHERE m.ts = c.ts)")


def _evalueaza(con, acum_ms: int) -> int:
    """CFO/Audit: rezultatul fiecărei bare față de generația existentă (top 2 LONG + 2 SHORT după ansamblu, aceeași
    expunere) și față de aleator (aceeași expunere), pe universul din manifestul barei la T.
    [LAB] K3: bara nu se mai închide la primele rezultate. Stări (ca `academy.scoreaza`):
      pending          — nicio etichetă încă;
      partial          — o parte din etichete: cifrele se scriu provizoriu, `evaluat_la` rămâne NULL;
      complete         — toate pozițiile aprobate (w_cro > 0) și cele 4 alegeri ale generației au eticheta: final;
      expired_missing  — după 48 h de la maturizare tot lipsesc etichete: final, cu ce există (numărul lipsă e scris).
    O etichetă întârziată intră o singură dată (realizat_pb se completează doar unde e NULL); o bară finală nu se rescrie.
    Întoarce numărul de bare a căror stare sau ale căror etichete s-au schimbat."""
    _migreaza_k3(con)
    gata = 0
    exp = EXPIRARE_H * H
    stari = {r[0]: r[1:] for r in con.execute("SELECT ts, stare, n_etichete, n_univers_etichete, n_generatie_etichete, rev "
                                                "FROM comp_maturizare").fetchall()}
    for (ts,) in con.execute("SELECT c.ts FROM comp_cicluri c LEFT JOIN comp_maturizare m ON m.ts = c.ts "
                             "WHERE c.ts <= ? AND (m.stare IS NULL OR m.stare IN ('pending', 'partial')) ORDER BY c.ts",
                             (acum_ms - (ORIZONT + 1) * H,)).fetchall():
        ts = int(ts)
        vechi = stari.get(ts)
        expirat = acum_ms - (ts + ORIZONT * H) > exp
        s = pd.read_sql("SELECT symbol, net_long_pb, net_short_pb FROM lab_scenarii WHERE ts = ? AND h = ? AND net_long_pb IS NOT NULL",
                        con, params=(ts, ORIZONT))
        poz = con.execute("SELECT symbol, sens, w_cro FROM comp_portofoliu WHERE ts = ?", (ts,)).fetchall()
        n_poz = sum(1 for _, _, w in poz if (w or 0) > 0)
        m, sursa = _manifest(con, ts)
        U = m[(m["eligibil"] == 1) & m["desk"].notna()]
        rev = 0 if vechi is None or vechi[4] is None else int(vechi[4]) + 1
        if s.empty:
            st = "expired_missing" if expirat else "pending"
            if vechi is None or vechi[0] != st:
                con.execute("INSERT OR REPLACE INTO comp_maturizare VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                            (ts, st, n_poz, 0, int(len(U)), 0, None, None, sursa, rev, acum_ms))
                if st == "expired_missing":      # scenariile acestei bare nu vor mai apărea: închidem fără rezultat
                    con.execute("UPDATE comp_cicluri SET evaluat_la = ? WHERE ts = ?", (acum_ms, ts))
                gata += 1
            continue
        nl, ns = dict(zip(s["symbol"], s["net_long_pb"])), dict(zip(s["symbol"], s["net_short_pb"]))
        rez = lambda sym, sens: (nl if sens > 0 else ns).get(sym)
        # universul la T, în ordinea etichetelor (aceeași ordine ca înainte de K3, deci aceleași trageri aleatoare)
        ordine = {sym: i for i, sym in enumerate(s["symbol"])}
        U = U.assign(_o=U["symbol"].map(ordine).fillna(pd.Series(len(ordine) + np.arange(len(U)), index=U.index)))
        U = U.sort_values("_o", kind="mergesort")
        U = U.assign(net_long_pb=U["symbol"].map(nl), net_short_pb=U["symbol"].map(ns))
        el = U[U["net_long_pb"].notna()]
        n_et = sum(1 for sym, sens, w in poz if (w or 0) > 0 and rez(sym, sens) is not None and rez(sym, sens) == rez(sym, sens))
        gen_n = gen_et = None
        if len(U) >= 8:
            o = U.sort_values("ansamblu")
            g = list(zip(o["symbol"].iloc[-2:], [1, 1])) + list(zip(o["symbol"].iloc[:2], [-1, -1]))
            gv = [rez(sym, sens) for sym, sens in g]
            gv = [float(v) for v in gv if v is not None and v == v]
            gen_n, gen_et = 4, len(gv)
        complet = n_et == n_poz and (gen_n is None or gen_et == gen_n)
        st = "complete" if complet else ("expired_missing" if expirat else "partial")
        if vechi is not None and vechi[0] == st and vechi[1] == n_et and vechi[2] == len(el) and vechi[3] == gen_et:
            continue                                   # nimic nou de la ultima evaluare
        for desk, sym, sens in con.execute("SELECT desk, symbol, sens FROM comp_oportunitati WHERE ts = ? AND realizat_pb IS NULL", (ts,)).fetchall():
            v = rez(sym, sens)
            if v is not None and v == v:
                con.execute("UPDATE comp_oportunitati SET realizat_pb = ? WHERE ts = ? AND desk = ? AND symbol = ? AND sens = ?",
                            (float(v), ts, desk, sym, sens))
        net_c, brut = 0.0, 0.0
        for sym, sens, w in poz:
            v = rez(sym, sens)
            if v is not None and v == v:
                con.execute("UPDATE comp_portofoliu SET realizat_pb = ? WHERE ts = ? AND symbol = ? AND sens = ? AND realizat_pb IS NULL",
                            (float(v), ts, sym, sens))
                net_c += w * float(v); brut += w
        net_g = net_a = p = None
        if len(U) >= 8 and gen_et:
            net_g = float(np.mean(gv)) * (brut if brut > 0 else 0.0)
        if len(el) >= 8:
            rng = np.random.default_rng(ts % (2 ** 32))
            L, S = el["net_long_pb"].to_numpy(dtype=float), el["net_short_pb"].to_numpy(dtype=float)
            trageri = []
            for _ in range(N_ALEATOR):
                i = rng.integers(0, len(el), max(1, n_poz))
                sens = rng.integers(0, 2, max(1, n_poz))
                trageri.append(float(np.mean(np.where(sens == 1, L[i], S[i]))) * (brut if brut > 0 else 0.0))
            net_a = float(np.mean(trageri))
            p = float(np.mean(np.array(trageri) < net_c)) if brut > 0 else None
        final = st in ("complete", "expired_missing")
        con.execute("UPDATE comp_cicluri SET net_companie_pb = ?, net_generatie_pb = ?, net_aleator_pb = ?, aleator_p = ?, evaluat_la = ? "
                    "WHERE ts = ?", (net_c, net_g, net_a, p, acum_ms if final else None, ts))
        con.execute("INSERT OR REPLACE INTO comp_maturizare VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (ts, st, n_poz, n_et, int(len(U)), int(len(el)), gen_n, gen_et, sursa, rev, acum_ms))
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
        rez = {"bare_noi": len(noi), "evaluate": ev}
        try:                                   # K2 [CONT]: CFO înregistrează pozițiile maturizate în registrul companiei
            rez["cfo"] = _cfo.inregistreaza(con, acum)
        except Exception as e:                 # noqa: BLE001
            rez["cfo"] = {"eroare": repr(e)[:300]}
        try:                                   # K1: candidatul generația 2, separat; o eroare a lui nu oprește v1
            rez["candidat_v2"] = ciclu_v2(con, toate, acum, max_bare)
        except Exception as e:                 # noqa: BLE001
            rez["candidat_v2"] = {"eroare": repr(e)[:300]}
        return rez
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
        return {"total": tot, "birouri": birouri, "limite": versiune_limite(), "schema": SCHEMA_VERSION,
                "maturizare": _raport_maturizare(con)}
    finally:
        con.close()


def _raport_maturizare(con) -> dict:
    """[LAB] K3: câte bare sunt în fiecare stare, câte au primit o etichetă întârziată și câte etichete lipsesc la final."""
    m = pd.read_sql("SELECT ts, stare, n_pozitii, n_etichete, n_univers, n_univers_etichete, manifest, rev FROM comp_maturizare", con)
    n = int(con.execute("SELECT COUNT(*) FROM comp_cicluri").fetchone()[0])
    stari = {k: int((m["stare"] == k).sum()) for k in ("pending", "partial", "complete", "expired_missing")}
    stari["neevaluate_inca"] = n - int(len(m))
    lips = m[m["stare"] == "expired_missing"]
    return {"stari": stari, "etichete_tarzii_intrate": int(((m["rev"].fillna(0) > 0) & (m["stare"] == "complete")).sum()),
            "pozitii_fara_eticheta_la_final": int((lips["n_pozitii"].fillna(0) - lips["n_etichete"].fillna(0)).clip(lower=0).sum()),
            "manifest_la_T": int((m["manifest"] == "la T").sum()), "manifest_reconstituit": int((m["manifest"] == "reconstituit").sum()),
            "expirare_h": EXPIRARE_H, "regula": "ca academy.scoreaza: pending / partial / complete / expired_missing"}


# ---------------------------------------------------------------------------------------------------------------------
# K1 — candidatul generația 2 (specialist-v2-h1 / h6 / h24), în același flux: birouri → CIO → CRO → evidență → evaluare.
# Nu înlocuiește v1: are tabelele lui (comp_candidati*, cu coloana `model`), aceeași regulă de evaluare și același
# comparator aleator; față de v1 se compară bară cu bară (h = 6).
# ---------------------------------------------------------------------------------------------------------------------
def _panel_v2(con, ts_max: int) -> pd.DataFrame:
    """Toate barele de decizie până la ts_max: vocile, spreadul cotat la bară, ultima rată de funding de DINAINTEA barei,
    biroul și rangul vocilor pe bară (printre piețele eligibile la acea bară). Nimic de după bară."""
    d = pd.read_sql("SELECT ts, symbol, " + ", ".join(_desks.VOCI_V2) + " FROM lab_scenarii_decizie WHERE ts <= ?",
                    con, params=(int(ts_max),))
    if d.empty:
        return d
    t0 = int(d["ts"].min())
    q = pd.read_sql("SELECT symbol, ts, bid, ask FROM spread_istoric WHERE ts >= ? AND ts <= ?", con, params=(t0, int(ts_max)))
    if not q.empty:
        mid = (q["bid"] + q["ask"]) / 2
        q["sp0"] = np.where((q["bid"] > 0) & (q["ask"] >= q["bid"]), (q["ask"] - q["bid"]) / mid, np.nan)
        d = d.merge(q[["symbol", "ts", "sp0"]].drop_duplicates(["symbol", "ts"]), on=["symbol", "ts"], how="left")
    else:
        d["sp0"] = np.nan
    if d["sp0"].isna().any():
        # ca la v1 ([LAB] K0): bara proaspătă n-are încă cotația Kraken; spreadul e cel înregistrat la decizie (aceeași bară)
        try:
            r = pd.read_sql("SELECT symbol, ts, spread FROM inregistrari WHERE ts >= ? AND ts <= ?", con, params=(t0, int(ts_max)))
            r = r[pd.to_numeric(r["spread"], errors="coerce") > 0].drop_duplicates(["symbol", "ts"], keep="last")
            r = r.rename(columns={"spread": "_sp_inreg"})
            d = d.merge(r, on=["symbol", "ts"], how="left")
            d["sp0"] = d["sp0"].fillna(pd.to_numeric(d["_sp_inreg"], errors="coerce"))
            d = d.drop(columns=["_sp_inreg"])
        except Exception:                      # noqa: BLE001
            pass
    try:
        f = pd.read_sql("SELECT symbol, ts AS tf, rate FROM funding WHERE ts >= ? AND ts <= ?", con,
                        params=(t0 - 12 * H, int(ts_max)))
    except Exception:                          # noqa: BLE001
        f = pd.DataFrame(columns=["symbol", "tf", "rate"])
    d = d.sort_values("ts").reset_index(drop=True)
    if not f.empty:
        f = f.dropna().sort_values("tf")
        f["tf"] = f["tf"].astype("int64")
        d["ts"] = d["ts"].astype("int64")
        d = pd.merge_asof(d, f, left_on="ts", right_on="tf", by="symbol", direction="backward",
                          allow_exact_matches=False, tolerance=12 * H)
    d["rata"] = d["rata"] if "rata" in d else d.get("rate", np.nan)
    d["rata"] = pd.to_numeric(d["rata"], errors="coerce").fillna(0.0)
    # K1 r28: rata VĂZUTĂ LA DECIZIE (tickerul Kraken, `inregistrari` la bara ts; egală cu eticheta ts + 1 din `funding` în
    # 99,1% din 15.315 perechi), ca în E_net-ul producției; eticheta < ts rămâne doar când bara n-are înregistrare.
    try:
        fi = pd.read_sql("SELECT symbol, ts, funding AS _f_dec FROM inregistrari WHERE ts >= ? AND ts <= ?", con,
                         params=(t0, int(ts_max)))
        fi["_f_dec"] = pd.to_numeric(fi["_f_dec"], errors="coerce")
        fi = fi[fi["_f_dec"].notna() & (fi["_f_dec"] != 0)].drop_duplicates(["symbol", "ts"], keep="last")
        if not fi.empty:
            fi["ts"] = fi["ts"].astype("int64")
            d = d.merge(fi, on=["symbol", "ts"], how="left")
            d["rata"] = d["_f_dec"].fillna(d["rata"])
            d = d.drop(columns=["_f_dec"])
    except Exception:                          # noqa: BLE001  (fără `inregistrari`: ca până acum)
        pass
    d["desk"] = d["symbol"].map(registry.birou)
    d = d[d["desk"].notna()].copy()
    d["eligibil"] = (d["sp0"] < SPREAD_MAX) & d["ansamblu"].notna()
    el = d[d["eligibil"]]
    r = _desks.ranguri_bara(el)
    d = d.join(r)
    for c in r.columns:
        d[c] = d[c].fillna(0.0)
    return d.reset_index(drop=True)


def _rezultate_v2(con, h: int, ts_max: int) -> pd.DataFrame:
    return pd.read_sql("SELECT ts, symbol, brut_pb, net_long_pb, net_short_pb FROM lab_scenarii WHERE h = ? AND ts <= ? "
                       "AND net_long_pb IS NOT NULL", con, params=(int(h), int(ts_max)))


def _funding_pivot(con, t0: int, t1: int) -> pd.DataFrame | None:
    """Ratele orare din `funding`, pivotate (index = eticheta, coloane = piețe), pentru transmisia învățată (K1 r28)."""
    try:
        f = pd.read_sql("SELECT symbol, ts, rate FROM funding WHERE ts >= ? AND ts <= ?", con, params=(int(t0), int(t1)))
    except Exception:                          # noqa: BLE001
        return None
    f = f.dropna()
    if f.empty:
        return None
    f["ts"] = f["ts"].astype("int64")
    return f.pivot_table(index="ts", columns="symbol", values="rate", aggfunc="last").sort_index()


def _bara_v2(con, panel: pd.DataFrame, rez: pd.DataFrame, ts: int, h: int, acum_ms: int, F: pd.DataFrame | None = None,
             lim: dict | None = None, meta_lim: dict | None = None, registru_ok: bool = True) -> None:
    model = _desks.MODEL_V2.format(h=h)
    T = int(ts)
    tr = panel[(panel["ts"] <= T - h * H) & panel["eligibil"]].merge(
        rez[rez["ts"] <= T - h * H][["ts", "symbol", "brut_pb"]], on=["ts", "symbol"], how="inner")
    transmisie = _desks.transmisie_invatata(F, h, T) if F is not None else None
    sp = _desks.SpecialistV2(tr, h, transmisie=transmisie)
    # pragul: din ideile proprii cu rezultat CUNOSCUT la T
    trecut = pd.read_sql("SELECT c.ts, c.mu_pb, CASE WHEN c.sens > 0 THEN s.net_long_pb ELSE s.net_short_pb END AS realizat_pb "
                         "FROM comp_candidati c JOIN lab_scenarii s ON s.ts = c.ts AND s.symbol = c.symbol AND s.h = c.h "
                         "WHERE c.model = ? AND c.ts <= ?", con, params=(model, T - h * H))
    prag, det = _desks.prag_invatat(trecut)
    if transmisie is not None:
        det = {**det, "transmisie": {str(k): (None if v is None else round(v, 3)) for k, v in transmisie.items()}}
    d = panel[panel["ts"] == T]
    rg = d[[c for c in d.columns if c.startswith("r_")]]
    ops = []
    for desk in registry.BIROURI:
        r = d[d["desk"] == desk]
        if registry.stare(desk, len(r)) != "shadow":
            continue
        ops += _desks.propune_v2(desk, r, rg, sp, T, prag)
    intent = aloca(ops, T)
    # P1 [CONT] (mandatul 04 §3): v2 e judecat din contul LUI virtual (registrul comp_registru_candidati, realizat la T),
    # cu aceleași limite ca v1; starea necunoscută (registrul necitit / neactualizat) = nicio creștere de expunere.
    if lim is None:
        lim, meta_lim = _cro.citeste_limite(con, acum_ms)
    st_v2, nec_v2 = _stare_risc(con, T, lim, model=model, h=h)
    if not registru_ok:
        st_v2, nec_v2 = None, True
    spreaduri = dict(zip(d["symbol"], d["sp0"]))
    verdict = evalueaza(intent, spreaduri, acum_ms=T,
                        pierdere_zi_pct=st_v2["pierdere_zi_pct"] if st_v2 else 0.0,
                        pierdere_totala_pct=st_v2["pierdere_totala_pct"] if st_v2 else 0.0, limite=lim,
                        stare_necunoscuta=nec_v2)
    try:
        _cro.scrie_verdict(con, T, model, verdict, intent, spreaduri, st_v2, nec_v2, _cro.limite_aplicate(lim, meta_lim), acum_ms)
    except Exception:                          # noqa: BLE001
        pass
    con.executemany("INSERT OR IGNORE INTO comp_candidati VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,NULL,?)",
                    [(T, model, o.desk_id, o.instrument_id, o.direction, h, o.expected_net_bps, *getattr(o, "componente", (None,) * 3),
                      o.uncertainty_bps, o.evidence_n, int(o.experiment), o.spread, SCHEMA_VERSION) for o in ops])
    con.executemany("INSERT OR IGNORE INTO comp_candidati_portofoliu VALUES (?,?,?,?,?,?,?,?,NULL)",
                    [(T, model, k[0], k[1], intent.desks[k], intent.mu_bps[k], w, verdict.approved.get(k, 0.0))
                     for k, w in intent.weights.items()])
    con.execute("INSERT OR IGNORE INTO comp_candidati_cicluri (ts, model, h, prag_pb, prag_detalii, n_idei, n_peste_prag, "
                "bare_antrenare, brut_cio, brut_cro, verdict, motiv_cio, scris_la) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (T, model, h, prag, json.dumps({str(k): v for k, v in det.items()}), len(ops), sum(not o.experiment for o in ops),
                 sp.bare, intent.gross, float(sum(verdict.approved.values())), verdict.status, intent.reason, int(acum_ms)))


def _evalueaza_v2(con, acum_ms: int) -> int:
    gata = 0
    for ts, model, h in con.execute("SELECT ts, model, h FROM comp_candidati_cicluri WHERE evaluat_la IS NULL ORDER BY ts").fetchall():
        if ts > acum_ms - (h + 1) * H:
            continue
        s = pd.read_sql("SELECT s.symbol, s.net_long_pb, s.net_short_pb, s.sp0, d.ansamblu FROM lab_scenarii s "
                        "JOIN lab_scenarii_decizie d ON d.ts = s.ts AND d.symbol = s.symbol WHERE s.ts = ? AND s.h = ?",
                        con, params=(int(ts), int(h)))
        if s.empty:
            if acum_ms - ts > (h + 48) * H:
                con.execute("UPDATE comp_candidati_cicluri SET evaluat_la = ? WHERE ts = ? AND model = ?", (acum_ms, int(ts), model))
            continue
        nl, ns = dict(zip(s["symbol"], s["net_long_pb"])), dict(zip(s["symbol"], s["net_short_pb"]))
        rez = lambda sym, sens: (nl if sens > 0 else ns).get(sym)
        for desk, sym, sens in con.execute("SELECT desk, symbol, sens FROM comp_candidati WHERE ts = ? AND model = ? "
                                           "AND realizat_pb IS NULL", (int(ts), model)).fetchall():
            v = rez(sym, sens)
            if v is not None and v == v:
                con.execute("UPDATE comp_candidati SET realizat_pb = ? WHERE ts = ? AND model = ? AND desk = ? AND symbol = ? "
                            "AND sens = ?", (float(v), int(ts), model, desk, sym, sens))
        net_c, brut, n_poz = 0.0, 0.0, 0
        for sym, sens, w in con.execute("SELECT symbol, sens, w_cro FROM comp_candidati_portofoliu WHERE ts = ? AND model = ?",
                                        (int(ts), model)).fetchall():
            v = rez(sym, sens)
            if v is not None and v == v:
                con.execute("UPDATE comp_candidati_portofoliu SET realizat_pb = ? WHERE ts = ? AND model = ? AND symbol = ? AND sens = ?",
                            (float(v), int(ts), model, sym, sens))
                net_c += w * float(v); brut += w
                n_poz += int(w > 0)
        el = s[(s["sp0"] < SPREAD_MAX) & s["ansamblu"].notna() & s["net_long_pb"].notna()]
        el = el[el["symbol"].map(registry.birou).notna()]
        net_g = net_a = p = None
        if len(el) >= 8:
            o = el.sort_values("ansamblu")
            g = list(o["net_long_pb"].iloc[-2:]) + list(o["net_short_pb"].iloc[:2])
            net_g = float(np.mean(g)) * brut
            rng = np.random.default_rng((int(ts) + int(h)) % (2 ** 32))
            L, S = el["net_long_pb"].to_numpy(), el["net_short_pb"].to_numpy()
            trageri = []
            for _ in range(N_ALEATOR):
                i = rng.integers(0, len(el), max(1, n_poz))
                sens = rng.integers(0, 2, max(1, n_poz))
                trageri.append(float(np.mean(np.where(sens == 1, L[i], S[i]))) * brut)
            net_a = float(np.mean(trageri))
            p = float(np.mean(np.array(trageri) < net_c)) if brut > 0 else None
        con.execute("UPDATE comp_candidati_cicluri SET net_pb = ?, net_generatie_pb = ?, net_aleator_pb = ?, aleator_p = ?, "
                    "evaluat_la = ? WHERE ts = ? AND model = ?", (net_c, net_g, net_a, p, acum_ms, int(ts), model))
        gata += 1
    con.commit()
    return gata


def ciclu_v2(con, toate: list, acum_ms: int, max_bare: int = 400) -> dict:
    """Barele neprocesate ale candidatului (pe fiecare orizont), în ordine, apoi evaluarea celor maturizate."""
    facute = {}
    for model, ts in con.execute("SELECT model, ts FROM comp_candidati_cicluri").fetchall():
        facute.setdefault(model, set()).add(ts)
    de_facut = {h: [t for t in toate if t not in facute.get(_desks.MODEL_V2.format(h=h), set())][:max_bare]
                for h in _desks.ORIZONTURI_V2}
    noi = 0
    if any(de_facut.values()):
        ts_max = max(max(v) for v in de_facut.values() if v)
        ts_min = min(min(v) for v in de_facut.values() if v)
        panel = _panel_v2(con, ts_max)
        F = _funding_pivot(con, ts_min - (_desks.ZILE_TRANSMISIE + 1) * 24 * H, ts_max)
        lim, meta_lim = _cro.citeste_limite(con, acum_ms)          # P1 [CONT]: o citire pe ciclu, cu sursa și ora
        for h, bare in de_facut.items():
            rez = _rezultate_v2(con, h, ts_max)
            model = _desks.MODEL_V2.format(h=h)
            for t in bare:
                try:                           # P1: contul v2 la zi cu tot ce s-a realizat până la bara t (ts + h ≤ t)
                    _cfo.inregistreaza_candidat(con, model, h, t, acum_ms)
                    reg_ok = True
                except Exception:              # noqa: BLE001  (registrul necitit = stare necunoscută, nu pierderi zero)
                    reg_ok = False
                _bara_v2(con, panel, rez, t, h, acum_ms, F, lim=lim, meta_lim=meta_lim, registru_ok=reg_ok)
                noi += 1
            con.commit()
    ev = _evalueaza_v2(con, acum_ms)
    cont = {}
    for h in _desks.ORIZONTURI_V2:                # P1: contul fiecărei politici, la zi până acum
        model = _desks.MODEL_V2.format(h=h)
        try:
            cont[model] = _cfo.inregistreaza_candidat(con, model, h, acum_ms, acum_ms).get("pozitii_noi", 0)
        except Exception as e:                 # noqa: BLE001
            cont[model] = {"eroare": repr(e)[:200]}
    con.commit()
    return {"bare_noi": noi, "evaluate": ev, "conturi": cont}


def raport_v2(db) -> dict:
    """Candidatul față de v1 (h = 6, bară cu bară), de generația existentă și de aleator (aceeași expunere), pe fiecare
    orizont; plus cash (0). Numai bare evaluate."""
    con = _con(db)
    try:
        c = pd.read_sql("SELECT * FROM comp_candidati_cicluri WHERE evaluat_la IS NOT NULL AND net_generatie_pb IS NOT NULL", con)
        v1 = pd.read_sql("SELECT ts, net_companie_pb AS net_v1_pb, brut_cro AS brut_v1 FROM comp_cicluri "
                         "WHERE evaluat_la IS NOT NULL AND net_generatie_pb IS NOT NULL", con)
        idei = pd.read_sql("SELECT model, sens, mu_pb, experiment, realizat_pb FROM comp_candidati WHERE realizat_pb IS NOT NULL", con)
    finally:
        con.close()

    def _t(x):
        x = np.asarray(x, dtype=float)
        x = x[np.isfinite(x)]
        return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))) if len(x) > 5 and x.std(ddof=1) > 0 else None

    out = {}
    for model, g in c.groupby("model"):
        g = g.sort_values("ts")
        h = int(g["h"].iloc[0])
        r = {"h": h, "bare_evaluate": int(len(g)), "bare_cu_pozitii": int((g["brut_cro"] > 0).sum()),
             "expunere_medie": float(g["brut_cro"].mean()), "net_pb_pe_bara": float(g["net_pb"].mean()),
             "t": _t(g["net_pb"]), "net_generatie_pb_pe_bara": float(g["net_generatie_pb"].mean()),
             "net_aleator_pb_pe_bara": float(g["net_aleator_pb"].mean()), "cash_pb_pe_bara": 0.0,
             "dif_aleator_t": _t(g["net_pb"] - g["net_aleator_pb"]), "dif_generatie_t": _t(g["net_pb"] - g["net_generatie_pb"]),
             "prag_ultim": None if pd.isna(g["prag_pb"].iloc[-1]) else float(g["prag_pb"].iloc[-1])}
        if h == 6 and len(v1):
            m = g.merge(v1, on="ts", how="inner")
            r.update({"bare_comune_v1": int(len(m)), "net_v1_pb_pe_bara": float(m["net_v1_pb"].mean()) if len(m) else None,
                      "net_v2_pb_pe_aceleasi_bare": float(m["net_pb"].mean()) if len(m) else None,
                      "dif_v1_t": _t(m["net_pb"] - m["net_v1_pb"]) if len(m) else None})
        k = idei[idei["model"] == model]
        b = k[k["experiment"] == 0]
        r.update({"idei_evaluate": int(len(k)), "net_idei_pb": float(k["realizat_pb"].mean()) if len(k) else None,
                  "idei_peste_prag": int(len(b)), "net_peste_prag_pb": float(b["realizat_pb"].mean()) if len(b) else None,
                  "long_pb": float(k[k["sens"] > 0]["realizat_pb"].mean()) if (k["sens"] > 0).any() else None,
                  "short_pb": float(k[k["sens"] < 0]["realizat_pb"].mean()) if (k["sens"] < 0).any() else None})
        out[model] = r
    return out
