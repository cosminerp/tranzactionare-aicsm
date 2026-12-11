import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""Radar 16 — pagina pozițiilor (MANDAT_COMPANIE §11): pe fiecare poziție deschisă, de ce a intrat, ce credea atunci,
ce crede acum, ce s-a schimbat, stopul / protecția, P&L-ul, următoarea evaluare și verdictul regulii motorului.

Verifică pe registre sintetice cu valori cunoscute: rândul „atunci” (bara de dinaintea intrării) și „acum” (ultima
bară), E_net pe sensul poziției cu formula detaliului pieței, vocile întoarse / apărute, știrile apărute DUPĂ intrare
(fără cele de dinainte, din viitor sau ale altei piețe), mișcarea BTC, P&L în USD și în R, pierderea la stop, pragul de
zero pierdere; regula motorului (stop → schimbarea direcției numai peste prag → timpul, învățarea pe orizontul ei);
controlul regulii pe ieșirile reale (inclusiv ieșirile întârziate de oprirea aplicației); datele lipsă scrise ca
lipsă; numai citire (baza identică octet cu octet, nicio tabelă pe o bază goală, nicio bază creată); ruta /api/pozitii
fără nicio cheie și secțiunea din panou, cu ancorele altor culoare neatinse. Date sintetice: verifică traseul cifrelor.
Rulează: python tests/test_radar_16.py"""
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_radar16_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

PASSED = []
H = 3_600_000
M = 60_000
T = 1_796_900_000_000 // H * H            # ora fixă curentă
ACUM = T + 30 * M
E_TS = T - 2 * H + 20 * M                 # intrarea poziției A (învățare, LONG)
SETARI = {"prag_semnal": 0.35, "tinere_max_bare": 24, "orizont_bare": 6, "urmarire_k": 1.5}
POZ = {
    "AAA/USD:USD": {"side": 1, "size": 10.0, "entry": 100.0, "stop": 98.0, "stop0": 98.0, "best": 100.0, "leverage": 3,
                    "entry_ts": E_TS, "trade_id": 7, "risk_usd": 21.5, "notional": 1000.0,
                    "why": "[învățare] LONG (crește): E_net -6.5 pb, cel mai bun LONG din 9 piețe lichide | semnal AI -0.10"},
    "BBB/USD:USD": {"side": -1, "size": 2.0, "entry": 50.0, "stop": 52.0, "stop0": 52.0, "best": 50.0, "leverage": 3,
                    "entry_ts": T - 5 * H, "trade_id": 8, "risk_usd": 4.4, "notional": 100.0,
                    "why": "SHORT (scade): trend -0.40, revenire -0.30"},
}
PRET = {"AAA/USD:USD": 101.0}
VOCI = ("trend", "revenire", "relatii", "stiri", "maestri", "ml", "kronos", "istoric")


def ok(m):
    PASSED.append(m)
    print("  ✔", m)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _jurnal(con):
    con.execute("CREATE TABLE IF NOT EXISTS jurnal_ai (ts INTEGER, symbol TEXT, semnal REAL, consens REAL, vol24 REAL, "
                "atr_pct REAL, spread REAL, clasa_cod REAL, regim REAL, ora REAL, trend REAL, revenire REAL, relatii REAL, "
                "stiri REAL, maestri REAL, ml REAL, kronos REAL, istoric REAL, price REAL, horizon INTEGER, realized REAL, "
                "evaluated INTEGER DEFAULT 0)")


def _j(con, ts, sym, semnal, **voci):
    v = [voci.get(k, 0.0) for k in VOCI]
    con.execute(f"INSERT INTO jurnal_ai (ts, symbol, semnal, {', '.join(VOCI)}, price) VALUES (?,?,?,{','.join('?' * 8)},?)",
                (ts, sym, semnal, *v, 100.0))


def make_db(path):
    from pariuai.store import Store
    st = Store(Path(path))
    con = st.conn
    _jurnal(con)
    A = "AAA/USD:USD"
    # rândul barei X se scrie la X + 1 h: la intrare (T − 2 h + 20 min) se vedea bara T − 3 h
    _j(con, T - 4 * H, A, -0.05, trend=0.3)                                   # mai veche: nu e bara deciziei
    _j(con, T - 3 * H, A, -0.10, trend=0.20, stiri=-0.30, revenire=0.02)      # bara deciziei
    _j(con, T - 2 * H, A, -0.99, trend=0.99)                                  # scrisă la T − 1 h, DUPĂ intrare: capcană
    _j(con, T - H, A, -0.20, trend=-0.15, stiri=-0.30, maestri=0.10)          # acum: trend întors, maeștri apar
    _j(con, T, A, 0.99, trend=0.99)                                           # bara în curs (n-ar exista live): capcană
    # prognozele ansamblului + cotația la bară (E_net = ±μ − cost + funding, cost = 2×5 + 2×3 + spread)
    for ts, mu in ((T - 3 * H, 0.0020), (T - 2 * H, 0.0500), (T - H, 0.0010), (T, 0.0500)):
        con.execute("INSERT INTO predictions (ts, symbol, voice, horizon, signal, expected, price) VALUES (?,?,?,?,?,?,?)",
                    (ts, A, "ansamblu", 6, -0.1, mu, 100.0))
        con.execute("INSERT INTO inregistrari VALUES (?,?,?,?,?,?,?,?)", (ts, A, 100.0, 100.0, 0.0010, 0.0, 0.0, 1e6))
    # știri: înainte de intrare (nu), după (da), altă piață (nu), din viitor (nu)
    news = [("n1", E_TS - H, "Știre veche AAA", A), ("n2", E_TS + 30 * M, "AAA listată pe o bursă nouă", A),
            ("n3", E_TS + 40 * M, "Altă piață", "XAAA/USD:USD"), ("n4", ACUM + 10 * M, "Din viitor AAA", A)]
    con.executemany("INSERT INTO news (id, ts, title, source, url, symbols, sentiment, category, importance, avail_ts, "
                    "received_ts) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    [(i, t, ti, "x", "u", s, 0.5, "c", 1.0, t, t) for i, t, ti, s in news])
    B = "BTC/USD:USD"
    con.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)",
                    [(B, T - 3 * H, 1, 1, 1, 50000.0, 1), (B, T - 2 * H, 1, 1, 1, 50200.0, 1), (B, T - H, 1, 1, 1, 50500.0, 1)])
    # ieșirile reale (controlul regulii); fiecare într-o perioadă a ei
    D = 86_400_000
    t1, t2, t3, t4 = T - 10 * D, T - 8 * D, T - 6 * D, T - 4 * D
    tr = [  # symbol, side, entry_ts, entry, stop, exit_ts, exit, reason, why
        ("C1", "long", t1, 100.0, 98.0, t1 + int(6.1 * H), 100.5, "timp expirat", "[învățare] LONG"),
        ("C2", "long", t2, 100.0, 98.0, t2 + 9 * H, 100.5, "timp expirat", "[învățare] LONG"),        # oprire
        ("C3", "long", t3, 100.0, 98.0, t3 + 9 * H, 100.5, "timp expirat", "[învățare] LONG"),        # fără oprire
        ("C4", "long", t1, 100.0, 98.0, t1 + 2 * H, 97.9, "stop-loss", "[învățare] LONG"),
        ("C5", "long", t1, 100.0, 98.0, t1 + 3 * H, 99.0, "stop-loss", "[învățare] LONG"),            # nu e la stop
        ("C6", "long", t4, 100.0, 98.0, t4 + 5 * H + 5 * M, 99.5, "schimbare direcție", "LONG (crește)"),
        ("C7", "long", t4 + D, 100.0, 98.0, t4 + D + 5 * H + 5 * M, 99.5, "schimbare direcție", "LONG (crește)"),
        ("C8", "long", t1, 100.0, 98.0, t1 + 4 * H, 101.5, "stop de protecție a profitului", "[învățare] LONG"),
    ]
    con.executemany("INSERT INTO trades (symbol, side, size, leverage, entry_ts, entry, stop, target, exit_ts, exit, pnl, "
                    "reason, mode, why) VALUES (?,?,1,3,?,?,?,NULL,?,?,0,?,'simulare',?)",
                    [(s + "/USD:USD", sd, e, en, stp, x, xp, r, w) for s, sd, e, en, stp, x, xp, r, w in tr])
    # [RADAR] r20: ieșirea de la 5 h + 5 min s-a decis pe bara 4 h (rândul barei 5 h se scrie la 6 h, după ieșire)
    _j(con, t4 + 4 * H, "C6/USD:USD", -0.30)                                  # −0,30 < −0,6 × 0,35 = −0,21
    _j(con, t4 + D + 4 * H, "C7/USD:USD", -0.10)                              # −0,10: nu explică ieșirea
    # capitalul la minut (la 5 min): continuu, cu o pauză de 7 h în perioada C2
    eq = []
    for start, end in ((t2, t2 + 5 * H), (t2 + 12 * H, t2 + 13 * H), (t3, t3 + 12 * H)):
        eq += [(x // 1000, "simulare", 10000.0) for x in range(start, end, 5 * M)]
    con.executemany("INSERT OR IGNORE INTO equity VALUES (?,?,?)", eq)
    con.commit()
    con.close()


def test_regula():
    from pariuai.radar_pozitii import evaluare
    L = {"side": 1, "entry": 100.0, "stop": 98.0, "stop0": 98.0, "entry_ts": T, "why": "LONG (crește)"}
    I = dict(L, why="[învățare] LONG")
    v = evaluare(L, 100.5, -0.25, SETARI, T + 2 * H)
    assert v["verdict"] == "IESE" and v["declansator"] == "directie" and v["prag_iesire_semnal"] == -0.21, v
    v = evaluare(L, 100.5, -0.20, SETARI, T + 2 * H)
    assert v["verdict"] == "ȚINE" and v["tinere_bare"] == 24 and v["iesire_timp_ts"] == T + 24 * H, v
    v = evaluare(I, 100.5, -0.90, SETARI, T + 2 * H)
    assert v["verdict"] == "ȚINE" and v["prag_iesire_semnal"] is None and v["tinere_bare"] == 6, v
    v = evaluare(I, 100.5, 0.5, SETARI, T + 6 * H + M)
    assert v["verdict"] == "IESE" and v["declansator"] == "timp" and v["iesire_timp_max_ts"] == T + 8 * H, v
    assert evaluare(L, 100.5, 0.1, SETARI, T + 24 * H - M)["verdict"] == "ȚINE"
    assert evaluare(L, 100.5, 0.1, SETARI, T + 24 * H)["declansator"] == "timp"
    S = {"side": -1, "entry": 50.0, "stop": 52.0, "stop0": 52.0, "entry_ts": T, "why": "SHORT"}
    v = evaluare(S, 52.1, 0.9, SETARI, T + H)                     # stopul are prioritate față de direcție
    assert v["verdict"] == "IESE" and v["declansator"] == "stop", v
    v = evaluare(L, 100.5, -0.1, SETARI, T + H)
    assert abs(v["prag_zero_pierdere"] - 102.0) < 1e-9 and "REDUCE" not in v["verdict"] and v["reduce"], v
    v = evaluare(dict(L, stop=100.5), 103.0, 0.1, SETARI, T + H)  # stopul mutat de protecție
    assert "prag_zero_pierdere" not in v and any("urmărește" in m for m in v["motive"]), v
    v = evaluare(L, None, None, SETARI, T + H)
    assert v["verdict"] == "ȚINE" and set(v["lipsa"]) == {"prețul de acum", "semnalul AI pe ultima bară"}, v
    ok("regula motorului: stop → schimbarea direcției (numai peste prag, −0,6 × prag) → timpul (24 de bare; învățarea 6, "
       "amânare ≤ 2 bare); pragul de zero pierdere; REDUCE nu există; datele lipsă sunt numite")


def test_pagina(path):
    from pariuai import radar_pozitii
    from pariuai.radar_probabilitate import FEE_PB, SLIP_PB
    P = radar_pozitii.pagina(path, "simulare", POZ, PRET, SETARI, ACUM)
    R = {r["simbol"]: r for r in P["pozitii"]}
    assert [r["simbol"] for r in P["pozitii"]] == ["BBB/USD:USD", "AAA/USD:USD"]          # după ora intrării
    a = R["AAA/USD:USD"]
    assert a["atunci"]["bara"] == T - 3 * H and a["atunci"]["semnal_la_sens"] == -0.10, a["atunci"]      # nu bara de după intrare
    assert a["acum"]["bara"] == T - H and a["acum"]["semnal_la_sens"] == -0.20, a["acum"]               # nu bara în curs
    cost = 2 * FEE_PB + 2 * SLIP_PB + 0.0010 * 1e4
    assert abs(a["atunci"]["e_net"] - round(20.0 - cost, 1)) < 1e-9 and abs(a["acum"]["e_net"] - round(10.0 - cost, 1)) < 1e-9
    assert a["atunci"]["e_net_motiv"] == -6.5 and a["schimbat"]["teza"] == "mai slabă"
    S = a["schimbat"]
    assert [v["voce"] for v in S["intoarse"]] == ["trend"] and [v["voce"] for v in S["aparute"]] == ["maestri"]
    assert [v["voce"] for v in S["tacute"]] == [] and S["stiri_n"] == 1 and S["stiri"][0]["titlu"] == "AAA listată pe o bursă nouă"
    assert S["miscare_pct"] == 1.0 and S["btc_pct"] == 1.0, S
    assert a["pnl"] == {"usd": 10.0, "r": 0.5, "pret": 101.0, "sursa_pret": "live", "noțional_usd": 1000.0}, a["pnl"]
    st = a["stop"]
    assert st["la_stop_usd"] == -20.0 and st["distanta_pct"] == round(3 / 101 * 100, 2) and abs(st["prag_zero_pierdere"] - 102) < 1e-9
    e = a["evaluare"]
    assert e["verdict"] == "ȚINE" and e["tinere_bare"] == 6 and e["iesire_timp_ts"] == E_TS + 6 * H and not a["lipsa"], e
    b = R["BBB/USD:USD"]
    assert b["tip"] == "peste prag" and b["pnl"]["usd"] is None and b["evaluare"]["verdict"] == "ȚINE"
    assert "prețul de acum" in b["lipsa"] and "rândul jurnal_ai al ultimei bare" in b["lipsa"], b["lipsa"]
    Z = P["rezumat"]
    assert Z["n"] == 2 and Z["invatare"] == 1 and Z["tin"] == 2 and Z["pnl_usd"] == 10.0 and Z["cu_lipsa"] == 1
    assert Z["la_stop_usd"] == -20.0 + (-1) * 2.0 * (52.0 - 50.0) and Z["teza_slabita"] == 1 and Z["cu_stiri_noi"] == 1
    ok("pagina: atunci = bara vizibilă la intrare (nu cea scrisă după), acum = ultima bară încheiată; E_net pe sens cu formula detaliului; trend "
       "întors, maeștri apăruți; 1 știre după intrare (fără cea veche, din viitor sau a altei piețe); BTC +1%; P&L +10 $ = "
       "0,5 R; la stop −20 $; zero pierdere de la 102; datele lipsă scrise ca lipsă")


def test_control(path):
    from pariuai import radar_pozitii
    C = radar_pozitii.pagina(path, "simulare", {}, {}, SETARI, ACUM)["control"]
    assert C["n"] == 8 and C["explicate"] == 5, C
    assert sorted(x["simbol"].split("/")[0] for x in C["exceptii"]) == ["C3", "C5", "C7"], C["exceptii"]
    assert C["prin_oprire"]["n"] == 1 and len(C["prin_oprire"]["intervale"]) == 1, C["prin_oprire"]
    assert C["pe_motiv"]["timp expirat"] == {"n": 3, "explicate": 2} and C["pe_motiv"]["stop-loss"] == {"n": 2, "explicate": 1}
    assert C["pe_motiv"]["schimbare direcție"] == {"n": 2, "explicate": 1}
    assert C["pe_motiv"]["stop de protecție a profitului"] == {"n": 1, "explicate": 1}
    ok("controlul regulii pe ieșirile reale: 5/8 explicate; prinse exact o ieșire la timp prea târzie fără oprire, un "
       "stop-loss departe de stop și o schimbare de direcție cu semnal sub prag; ieșirea întârziată de oprirea "
       "aplicației (fără capital la minut) e explicată ca atare")


def test_doar_citire(path):
    from pariuai import radar_pozitii
    h0 = sha(path)
    radar_pozitii.pagina(path, "simulare", POZ, PRET, SETARI, ACUM)
    assert sha(path) == h0
    gol = os.path.join(TMP, "gol.db")
    sqlite3.connect(gol).close()
    P = radar_pozitii.pagina(gol, "simulare", POZ, {}, SETARI, ACUM)
    con = sqlite3.connect(gol)
    n = con.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()[0]
    con.close()
    assert n == 0 and P["control"]["n"] == 0 and all(r["lipsa"] for r in P["pozitii"]), P
    lipsa = os.path.join(TMP, "nu_exista.db")
    try:
        radar_pozitii.pagina(lipsa, "simulare", POZ, {}, SETARI, ACUM)
        raise AssertionError("o bază inexistentă trebuia refuzată")
    except sqlite3.OperationalError:
        pass
    assert not os.path.exists(lipsa)
    ok("numai citire: baza rămâne identică octet cu octet; pe o bază goală nu creează nicio tabelă (totul „lipsă”); "
       "o bază inexistentă nu e creată")


def test_web_si_panou(path):
    from pariuai.web import create_app

    class E:
        pass
    e = E()
    e.store = E()
    e.store.path = path
    e.broker = E()
    e.broker.mode = "simulare"
    e.broker.positions = POZ
    e.prices = PRET
    e.bar_ms = H
    e.s = dict(SETARI, mod="simulare", kraken_api_key="NU-SE-CITESTE", kraken_api_secret="NU-SE-CITESTE")
    app = create_app(e)
    routes = {r.path: r for r in app.routes if hasattr(r, "path")}
    for r in ("/api/pozitii", "/api/ceo", "/api/companie", "/api/tranzactii", "/api/academie/lant/{desk}", "/api/radar"):
        assert r in routes, r
    body = routes["/api/pozitii"].endpoint().body
    d = json.loads(body)
    assert "NU-SE-CITESTE" not in body.decode("utf-8") and set(d["setari"]) == set(SETARI), d["setari"]
    assert d["rezumat"]["n"] == 2 and d["control"]["n"] == 8, d["rezumat"]
    assert POZ["AAA/USD:USD"]["stop"] == 98.0 and "e_net" not in POZ["AAA/USD:USD"]          # pozițiile nu sunt atinse
    html = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    for a in ('id="secPoz"', 'id="tPgB"', 'id="pgVer"', 'id="pgInfo"', 'id="pgD"', "function renderPg", "get('/api/pozitii')",
              "loadPg(); setInterval(loadPg, 60000);", "#tPg{table-layout:fixed;width:100%}"):
        assert a in html, a
    assert html.index('id="tPoz"') < html.index('id="secPoz"') < html.index('id="secTrz"')
    for a in ('id="secCeo"', "function renderCeo", 'id="secAcad"', 'id="lnVer"', 'id="secComp"', "get('/api/companie')",
              'id="secGen"', 'id="tLab"', 'id="secMiscari"', 'id="pnlSub"', 'id="detaliu"', 'id="secRetea"', 'id="tPoz"',
              "setInterval(loadProb"):
        assert a in html, a
    ok("ruta /api/pozitii (fără nicio cheie; din setări doar pragul, timpii și urmărirea); secțiunea „Pozițiile "
       "deschise” sub capital și înaintea tranzacțiilor; ancorele altor culoare rămân")


if __name__ == "__main__":
    print("Radar 16 — pagina pozițiilor (MANDAT_COMPANIE §11), numai din registre")
    try:
        path = os.path.join(TMP, "pozitii.db")
        make_db(path)
        test_regula()
        test_pagina(path)
        test_control(path)
        test_doar_citire(path)
        test_web_si_panou(path)
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"Toate cele {len(PASSED)} verificări au trecut.")
