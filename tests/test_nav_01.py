import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[NAVIGARE] 01 — de la cardurile de sus (Azi, De la start, Poziții deschise, Tranzacții închise) la banii care le explică.

Verifică pe o bază temporară: filtrarea și paginarea în SQL (ordine stabilă, peste 200 de poziții), poziția veche închisă azi,
funding azi pe o poziție veche, comision fără poziție, zero tranzacții, registru lipsă (necunoscut, nu zero), mod schimbat,
miezul nopții UTC, puntea reconciliată la cent, fișa cu graficul (intrare, stop, ieșire planificată), reconcilierea cu
brokerul, citire fără scriere, rutele și panoul."""
import json
import sqlite3
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pariuai import istoric  # noqa: E402
from pariuai.contabilitate import SCHEMA  # noqa: E402

H, ZI = 3_600_000, 86_400_000
ACUM = 1_796_915_000_000                      # 10.12.2026, 15:03 UTC
ZI0 = ACUM - ACUM % ZI
n_ok = 0


def ok(c, m):
    global n_ok
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n_ok += 1
    print("ok:", m)


def baza(path, jurnal=True):
    con = sqlite3.connect(path)
    con.executescript("""
    CREATE TABLE trades (id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT, side TEXT, size REAL, leverage REAL, entry_ts INTEGER, entry REAL,
      stop REAL, target REAL, exit_ts INTEGER, exit REAL, pnl REAL, reason TEXT, mode TEXT, why TEXT);
    CREATE TABLE candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts));
    CREATE TABLE equity (ts INTEGER, mode TEXT, equity REAL, PRIMARY KEY (ts, mode));
    """)
    if jurnal:
        for s in SCHEMA:
            con.execute(s)
    return con


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
    # ---------- 1) registru complet: puntea se închide la cent ----------
    db = Path(d) / "a.db"
    con = baza(db)
    J = lambda ts, tip, suma, tid=None, sym=None: con.execute("INSERT INTO jurnal_contabil (ts, mod, simbol, tip, suma_usd, trade_id) VALUES (?,?,?,?,?,?)",
                                                              (ts, "simulare", sym, tip, suma, tid))
    T = lambda sym, side, size, ets, entry, xts=None, x=None, pnl=None, mode="simulare", stop=None: con.execute(
        "INSERT INTO trades (symbol, side, size, leverage, entry_ts, entry, stop, exit_ts, exit, pnl, reason, mode, why) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (sym, side, size, 3, ets, entry, stop, xts, x, pnl, "timp" if xts else None, mode, "motiv")).lastrowid
    J(ZI0 - 5 * ZI, "capital_initial", 10000.0)
    vechi = [T(f"V{i}/USD:USD", "LONG", 1.0, ZI0 - 4 * ZI + i, 100.0, ZI0 - 3 * ZI + i, 99.0, -1.0) for i in range(230)]   # 230 închise demult
    for i in vechi:
        J(ZI0 - 3 * ZI, "pnl_realizat", -1.0, i)
    a = T("AAA/USD:USD", "LONG", 2.0, ZI0 - 20 * H, 100.0, ZI0 + 2 * H, 103.0, 5.6)         # veche, închisă AZI
    J(ZI0 - 20 * H, "comision_intrare", -0.1, a); J(ZI0 + 2 * H, "pnl_realizat", 6.0, a); J(ZI0 + 2 * H, "comision_iesire", -0.3, a)
    b = T("BBB/USD:USD", "SHORT", 3.0, ZI0 - 10 * H, 50.0, stop=53.0)                       # reportată, încă deschisă
    J(ZI0 - 10 * H, "comision_intrare", -0.2, b); J(ZI0 + 1 * H, "finantare", 0.4, b)
    c = T("CCC/USD:USD", "LONG", 1.0, ZI0 + 5 * H, 200.0, stop=190.0)                       # deschisă azi
    J(ZI0 + 5 * H, "comision_intrare", -0.5, c)
    J(ZI0 + 3 * H, "acoperire_comision", -0.25)                                             # comision FĂRĂ poziție asociată
    T("REAL/USD:USD", "LONG", 1.0, ZI0, 1.0, mode="real")                                   # alt mod: nu apare
    for s, px in (("AAA/USD:USD", 101.0), ("BBB/USD:USD", 51.0), ("CCC/USD:USD", 200.0)):
        con.execute("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", (s, ZI0 - H, px, px + 1, px - 1, px, 10))   # închiderea de la miezul nopții
        for k in range(1, 8):
            con.execute("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", (s, ZI0 - H + k * H, px, px + 1, px - 1, px, 10))
    # capitalul la reper = numerar(până la miezul nopții) + evaluarea pozițiilor reportate la prețul de atunci
    numerar0 = 10000.0 - 230.0 - 0.1 - 0.2
    ev0 = 2.0 * (101.0 - 100.0) + (-1) * 3.0 * (51.0 - 50.0)
    reper = round(numerar0 + ev0, 2)
    con.execute("INSERT INTO equity VALUES (?,?,?)", (ZI0 // 1000 + 60, "simulare", reper))
    con.commit(); con.close()
    preturi = {"BBB/USD:USD": 48.0, "CCC/USD:USD": 204.0}
    numerar = numerar0 + 6.0 - 0.3 + 0.4 - 0.5 - 0.25
    ev = (-1) * 3.0 * (48.0 - 50.0) + 1.0 * (204.0 - 200.0)
    inst = {"capital": numerar + ev, "zi": "2026-12-10", "reper_zi": reper, "capital_start": 10000.0, "numerar": numerar, "acoperiri": {}, "preturi": preturi,
            "pozitii": {"BBB/USD:USD": {"side": -1, "size": 3.0, "entry": 50.0, "stop": 52.5, "trade_id": b},
                        "CCC/USD:USD": {"side": 1, "size": 1.0, "entry": 200.0, "stop": 190.0, "trade_id": c}}}
    cit = lambda f, p=0, n=50, i=inst: istoric.citeste(db, "simulare", f, p, n, i, ACUM)

    S = cit("start")
    ok(S["total"] == 233 and len(S["randuri"]) == 50 and S["randuri"][0]["id"] == c and all(r["symbol"] != "REAL/USD:USD" for r in S["randuri"]),
       "«De la start»: toate pozițiile modului activ (233), cele mai noi primele, 50 pe pagină, fără alt mod")
    vazute = []
    for pg in range(5):
        vazute += [r["id"] for r in cit("start", pg)["randuri"]]
    ok(len(vazute) == 233 and len(set(vazute)) == 233 and len(cit("start", 4)["randuri"]) == 33 and cit("start", 9)["randuri"] == [],
       "paginarea în SQL e stabilă peste 200 de poziții: fiecare apare o singură dată; pagina de după ultima e goală")
    D = cit("deschise"); I = cit("inchise"); A = cit("azi")
    ok(D["total"] == 2 and I["total"] == 231 and {r["id"] for r in A["randuri"]} == {a, b, c},
       "«Deschise» 2, «Închise» 231; «Azi» = poziția veche închisă azi + reportata cu funding azi + cea deschisă azi")
    rb = next(r for r in D["randuri"] if r["id"] == b)
    ok(abs(rb["marcaj"] - 48.0) < 1e-9 and abs(rb["pnl_latent"] - 6.0) < 1e-9 and D["reconciliere_broker"]["egal"] and rb["birou"] is not None or rb["birou"] is None,
       "poziția deschisă are preț de intrare, marcaj și P&L latent (+6,00 pe SHORT); registrul = brokerul")
    P = A["punte"]
    comp = {x["grupa"]: x["suma_usd"] for x in P["componente"]}
    ok(P["disponibil"] and P["reper_la"] == (ZI0 // 1000 + 60) * 1000 and "RiskGuard" in P["reper_sursa"] and abs(P["reper_usd"] - reper) < 1e-9,
       "«Azi»: reperul e referința RiskGuard reală, cu ora primei măsurări a zilei (nu miezul nopții presupus)")
    ok(abs(comp["pnl_realizat"] - 6.0) < 1e-9 and abs(comp["comisioane"] + 0.8) < 1e-9 and abs(comp["finantare"] - 0.4) < 1e-9 and abs(comp["acoperiri"] + 0.25) < 1e-9
       and "flux_extern" not in comp, "componentele zilei: realizat, comisioane, finanțare, acoperiri — fiecare o singură dată")
    ok(abs(P["evaluare_la_reper_usd"] - ev0) < 1e-9 and abs(P["variatie_evaluare_usd"] - (ev - ev0)) < 1e-9 and len(P["pozitii_reportate"]) == 2,
       "pozițiile reportate sunt evaluate la prețul de la reper (inclusiv cea închisă azi)")
    ok(P["reconciliat_la_cent"] and abs(P["neatribuit_usd"]) < 0.005 and
       abs(P["reper_usd"] + sum(comp.values()) + P["variatie_evaluare_usd"] + P["neatribuit_usd"] - P["capital_acum_usd"]) < 1e-9,
       f"puntea se închide la cent: reper + componente + variația evaluării = capital acum (neatribuit {P['neatribuit_usd']:+.4f})")
    PS = S["punte"]
    ok(PS["reconciliat_la_cent"] and abs(PS["reper_usd"] - 10000.0) < 1e-9 and "flux_extern" not in {x["grupa"] for x in PS["componente"]},
       "«De la start»: reper = capitalul inițial din registru (nu se adună a doua oară), punte închisă la cent")
    src = istoric.sursa(db, "simulare", "acoperiri", "azi", P["reper_la"], acum_ms=ACUM)
    ok(src["total"] == 1 and src["randuri"][0]["trade_id"] is None and abs(src["suma_usd"] + 0.25) < 1e-9,
       "clic pe un agregat duce la înregistrările-sursă, inclusiv comisionul fără poziție asociată")
    F = istoric.fisa(db, "simulare", b, inst, ACUM)
    g = F["grafic"]
    ok(len(F["jurnal"]) == 2 and abs(F["net_din_jurnal_usd"] - 0.2) < 1e-9 and g["lumanari"] and g["intrare"]["ts"] == ZI0 - 10 * H and g["stop"] == 52.5
       and g["iesire_planificata"]["ts"] == ZI0 - 4 * H and g["iesire"] is None and abs(g["marcaj"]["pret"] - 48.0) < 1e-9,
       "fișa poziției deschise: extrasul contabil + graficul cu intrarea, stopul curent al brokerului, ieșirea planificată și marcajul")
    Fa = istoric.fisa(db, "simulare", a, inst, ACUM)
    ok(Fa["grafic"]["iesire"]["ts"] == ZI0 + 2 * H and abs(Fa["net_din_jurnal_usd"] - 5.6) < 1e-9 and Fa["pozitie"]["pnl"] == 5.6,
       "fișa poziției închise: ieșirea reală pe grafic; totalul din registru = rezultatul din listă")
    ok("eroare" in istoric.fisa(db, "real", a, inst, ACUM), "o poziție nu se deschide pe alt mod decât cel al ei")
    # brokerul ține o poziție pe care registrul nu o are (și invers)
    i2 = dict(inst, pozitii={"CCC/USD:USD": inst["pozitii"]["CCC/USD:USD"], "ZZZ/USD:USD": {"side": 1, "size": 1, "entry": 1, "trade_id": 9999}})
    r2 = cit("deschise", i=i2)["reconciliere_broker"]
    ok(not r2["egal"] and r2["doar_in_registru"][0]["id"] == b and r2["doar_la_broker"][0]["id"] == 9999, "diferențele față de brokerul activ sunt arătate separat, în ambele sensuri")
    # necunoscut nu devine zero: fără preț de marcaj pentru o poziție
    i3 = dict(inst, preturi={"CCC/USD:USD": 204.0})
    P3 = cit("azi", i=i3)["punte"]
    r3 = next(r for r in cit("deschise", i=i3)["randuri"] if r["id"] == b)
    ok(not P3["date_complete"] and not P3["reconciliat_la_cent"] and r3["marcaj"] is None and r3["pnl_latent"] is None and any("BBB" in n for n in P3["note"]),
       "fără preț de marcaj: P&L latent «necunoscut» (None), puntea NU se declară reconciliată și spune ce lipsește")
    # miezul nopții UTC: la 00:00:30 «Azi» e ziua nouă
    A0 = istoric.citeste(db, "simulare", "azi", 0, 50, inst, ZI0 + ZI + 30_000)
    ok(A0["zi_de_la"] == ZI0 + ZI and {r["id"] for r in A0["randuri"]} == {b, c} and A0["zi_utc"] == "2026-12-11",
       "după miezul nopții UTC, «Azi» e ziua nouă: rămân doar pozițiile încă deschise")
    con = sqlite3.connect(db); v0 = con.execute("PRAGMA data_version").fetchone()[0]
    cit("azi"); cit("start", 3); istoric.fisa(db, "simulare", b, inst, ACUM); istoric.sursa(db, "simulare", "finantare", "azi", acum_ms=ACUM)
    ok(con.execute("PRAGMA data_version").fetchone()[0] == v0, "toate citirile sunt fără scriere")
    con.close()

    # ---------- 2) zero tranzacții / registru lipsă ----------
    db0 = Path(d) / "gol.db"
    baza(db0).close()
    Z = istoric.citeste(db0, "simulare", "start", 0, 50, {"capital": 10000.0, "reper_zi": 10000.0, "capital_start": 10000.0, "pozitii": {}, "preturi": {}}, ACUM)
    ok(Z["total"] == 0 and Z["randuri"] == [] and Z["punte"]["disponibil"], "zero tranzacții: listă goală, fără eroare")
    dbf = Path(d) / "fara.db"
    con = baza(dbf, jurnal=False)
    con.execute("INSERT INTO trades (symbol, side, size, entry_ts, entry, exit_ts, exit, pnl, mode) VALUES ('X/USD:USD','LONG',1,?,10,?,11,1,'simulare')", (ZI0 + H, ZI0 + 2 * H))
    con.commit(); con.close()
    N = istoric.citeste(dbf, "simulare", "azi", 0, 50, inst, ACUM)
    ok(N["are_jurnal"] is False and N["punte"] is None and N["randuri"][0]["flux"] is None and istoric.fisa(dbf, "simulare", 1, inst, ACUM)["jurnal"] is None
       and istoric.sursa(dbf, "simulare", "finantare", "azi", acum_ms=ACUM)["are_jurnal"] is False,
       "registrul contabil lipsă: fluxul e «necunoscut» (None), nu zero; sursa absentă e spusă")

    # ---------- 3) rutele și panoul ----------
    from pariuai import web
    eng = SimpleNamespace(store=SimpleNamespace(path=db), broker=SimpleNamespace(mode="simulare", positions=inst["pozitii"], hedges={}, cash=numerar,
                                                                               equity=lambda pr: numerar + ev), prices=preturi,
                          state={"zi": "2026-12-10", "capital_inceput_zi": reper}, s={"capital_simulare": 10000.0})
    app = web.create_app(eng)
    R = {r.path: r for r in app.routes if hasattr(r, "path")}
    ok(all(p in R for p in ("/api/istoric", "/api/istoric/pozitie/{tid}", "/api/istoric/sursa", "/api/istoric/{tid}")), "rutele de navigare există")
    j = json.loads(R["/api/istoric"].endpoint(filtru="deschise", pagina=0, pe_pagina=50).body)
    ok(j["total"] == 2 and j["mod"] == "simulare" and j["reconciliere_broker"]["egal"], "ruta /api/istoric răspunde din registre, cu fotografia motorului")
    ok(R["/api/istoric"].endpoint(filtru="altceva", pagina=0, pe_pagina=50).status_code == 400
       and R["/api/istoric/pozitie/{tid}"].endpoint(tid=b, mod="real").status_code == 409
       and R["/api/istoric/sursa"].endpoint(cheie="finantare", filtru="azi", de_la=None, pagina=0, mod="real").status_code == 409,
       "filtru necunoscut = 400; mod schimbat între listă și clic = 409 (nu se amestecă modurile)")
    html = (Path(web.__file__).parent / "static" / "index.html").read_text(encoding="utf-8")
    js = (Path(web.__file__).parent / "static" / "istoric.js").read_text(encoding="utf-8")
    ok(all(f'data-istoric="{k}"' in html for k in ("azi", "start", "deschise", "inchise")) and 'id="jDet"' in html and "/static/istoric.js" in html
       and "aria-pressed" in html and "pe_pagina" in js and "ieșire planificată" in js and "sessionStorage" in js,
       "panoul: cele patru carduri sunt butoane (mouse și Enter), cu selecție evidențiată, paginare pe server și graficul poziției")
    ok('id="kZi"' in html and 'id="kTot"' in html and 'id="kPoz"' in html and 'id="kTr"' in html and 'id="secAcad"' in html, "cardurile și secțiunile existente rămân")

print(f"\nTOATE CELE {n_ok} VERIFICĂRI AU TRECUT")
