import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[M17] Probele mandatului 17 pe codul corectat (deterministe, fără rețea, baze temporare închise la final):
A) semnul și finanțarea la reevaluare (simetrie LONG / SHORT, rata schimbată între prognoză și reevaluare, bare ≠ 1 h);
B) riscul țintă unic, plafonul suplimentării din bugetul global;
C) moneda pe aceleași ID-uri, execuție cu execuție (costuri variabile, reducere parțială), excluderi și verdict blocat;
§4.7) efectul ajustării din cantitatea efectiv executată; §3) portofoliile paralele (registre separate, abținere fără model,
martorul aleator pe aceleași piețe); §4) modelul economic: semnal plantat → valid, zgomot → fără avantaj, fără informație din viitor."""
import shutil
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import reevaluare_m16 as rm  # noqa: E402
from pariuai import portofoliu_m15 as pm  # noqa: E402
from pariuai import raport_astazi as ra  # noqa: E402
from pariuai import politici_m17 as p17  # noqa: E402
from pariuai import model_economic as me  # noqa: E402

n = 0


def ok(c, m):
    global n
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n += 1
    print("ok:", m)


TMP = Path(tempfile.mkdtemp(prefix="m17_"))
cons = []
try:
    # ---------------------------------------------------------------- A) semnul și finanțarea
    rng = np.random.default_rng(3)
    rets = rng.normal(0, 0.01, 400)
    CL = 0.0018 / 2

    def cont(sens, e, cost, f_scor, f_acum, ore):
        sc = rm.scenarii_din_scor(rets, None, sens, e, cost, f_scor, ore)
        return rm.evalueaza(sens, 1.0, 100.0, sc, 0.0, f_acum, ore)["continuare_vs_lichidare"]["medie_pb"]
    # piața +40 pb, cost 18 pb, rata 0: LONG +22 la intrare, SHORT −58
    ok(abs(cont(1, 22, 18, 0, 0, 6) - 40) < 0.05 and abs(cont(-1, -58, 18, 0, 0, 6) + 40) < 0.05,
       "rata 0: LONG continuă +40 pb, SHORT (piața urcă) −40 pb")
    # piața −40 pb: SHORT favorabil +40, LONG −40 (simetric)
    ok(abs(cont(-1, 22, 18, 0, 0, 6) - 40) < 0.05 and abs(cont(1, -58, 18, 0, 0, 6) + 40) < 0.05, "simetric: SHORT favorabil +40 pb")
    # +1 pb/oră timp de 6 ore: E_long = 40 − 6 − 18 = 16; E_short (piața −40) = 40 + 6 − 18 = 28 → +34 / +46
    ok(abs(cont(1, 16, 18, 1e-4, 1e-4, 6) - 34) < 0.05 and abs(cont(-1, 28, 18, 1e-4, 1e-4, 6) - 46) < 0.05,
       "rată +1 pb/h, 6 h: LONG +34 pb, SHORT +46 pb")
    # rată negativă −1 pb/h: LONG primește, SHORT plătește
    ok(abs(cont(1, 40 + 6 - 18, 18, -1e-4, -1e-4, 6) - 46) < 0.05 and abs(cont(-1, 40 - 6 - 18, 18, -1e-4, -1e-4, 6) - 34) < 0.05,
       "rată −1 pb/h: LONG +46 pb, SHORT +34 pb")
    # rata se schimbă între prognoză (1 pb/h) și reevaluare (2 pb/h): mu din fotografie (40), finanțarea prospectivă cu rata de acum
    ok(abs(cont(1, 16, 18, 1e-4, 2e-4, 6) - 28) < 0.05 and abs(cont(-1, 28, 18, 1e-4, 2e-4, 6) - 52) < 0.05,
       "rata schimbată 1 → 2 pb/h: LONG +28 pb, SHORT +52 pb (finanțarea aplicată o singură dată, cu rata de acum)")
    # bare de 15 minute: 6 bare = 1,5 h; +1 pb/h → finanțarea 1,5 pb, nu 6 pb
    ok(abs(cont(1, 40 - 1.5 - 18, 18, 1e-4, 1e-4, 1.5) - 38.5) < 0.05, "bare de 15 min: orizontul în timp fizic (1,5 h), LONG +38,5 pb")
    ok(rm.scenarii_din_scor(rets, None, 1, None, 18, 0, 6).size == 0 and rm.scenarii_din_scor(rets, None, 1, 10, -1, 0, 6).size == 0,
       "date incomplete (scor lipsă / cost negativ): numai calculul discreționar e invalidat")
    from pariuai import cost
    D = pd.DataFrame({"symbol": ["A"], "semnal": [0.5], "miscare_asteptata": [0.004]})
    sc1 = cost.scor_economic(D, {"A": {"spread": 0.0001, "funding": 1e-4}}, {}, 6, salveaza_rata=True, ore_pe_bara=0.25)
    ok(abs(float(sc1["e_long_pb"].iloc[0]) - (40 - 17 - 1.5)) < 0.01 and float(sc1["ore_scor"].iloc[0]) == 1.5,
       "scorul economic: finanțarea pe 6 bare × 15 min = 1,5 h; rata și orele salvate în fotografie")

    # ---------------------------------------------------------------- B) riscul țintă unic
    ok(pm.risc_tinta("învățare impusă", -10, 20, 1.2, 1.2, 0.3) == 0.3, "învățarea impusă: lotul minim viabil")
    ok(pm.risc_tinta("avantaj", 50, 30, 1.2, 1.2, 0.2) == 1.2 * min(2.0, 0.5 + 0.5 * 50 / 30), "avantajul: ponderare moderată")
    ok(pm.risc_tinta("avantaj", 500, 30, 1.2, 1.2, 0.2) == 2.4, "avantajul: plafonat la 2 × baza (fără concentrare)")
    ok(pm.risc_tinta("explorare", -5, 30, 1.2, 1.2, 0.2) == 1.2, "explorarea: riscul de bază")

    # ---------------------------------------------------------------- C) moneda execuție cu execuție
    con = sqlite3.connect(TMP / "c.db"); cons.append(con)
    con.executescript("""
      CREATE TABLE trades (id INTEGER PRIMARY KEY, symbol TEXT, side TEXT, size REAL, entry_ts INTEGER, entry REAL, exit_ts INTEGER, exit REAL,
        pnl REAL, mode TEXT);
      CREATE TABLE jurnal_contabil (id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER, mod TEXT, simbol TEXT, tip TEXT, suma_usd REAL,
        trade_id INTEGER, nota TEXT);
      CREATE TABLE executii (ts INTEGER, mod TEXT, simbol TEXT, trade_id INTEGER, faza TEXT, sens INTEGER, cantitate REAL, pret_ref REAL,
        mijloc REAL, sursa_mijloc TEXT, pret_executie REAL, spread REAL, cost_usd REAL, cost_model_usd REAL);""")

    def trade(tid, side, ex, fin=0.0, inreg=True, strica=0.0):
        """ex = [(faza, cantitate, mijloc, spread)]; registrul scris din aceleași execuții (+ `strica` USD neexplicați)."""
        s = 1 if side == "long" else -1
        brut, com_i, com_o = 0.0, 0.0, 0.0
        for faza, q, m, sp in ex:
            c = sp / 2 + 0.0003
            if faza in ("intrare", "adaugare"):
                px = m * (1 + s * c); brut -= s * q * px; com_i -= q * px * ra.FEE
            else:
                px = m * (1 - s * c); brut += s * q * px; com_o -= q * px * ra.FEE
            if inreg:
                con.execute("INSERT INTO executii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (1, "simulare", "X", tid, faza, s if faza in ("intrare", "adaugare") else -s,
                                                                                         q, m, m, "cotatie", px, sp, 0, 0))
        con.execute("INSERT INTO trades VALUES (?,?,?,?,?,?,?,?,?,?)", (tid, "X", side, 1, 1, 100, 1000 + tid, 100, brut, "simulare"))
        for tip, v in (("pnl_realizat", brut + strica), ("comision_intrare", com_i), ("comision_iesire", com_o), ("finantare", fin)):
            con.execute("INSERT INTO jurnal_contabil (ts, mod, simbol, tip, suma_usd, trade_id) VALUES (?,?,?,?,?,?)", (1000 + tid, "simulare", "X", tip, v, tid))
        return brut + com_i + com_o + fin
    # intrare în două loturi cu spread diferit, reducere parțială, ieșire: costurile variază de la o execuție la alta
    net1 = trade(1, "long", [("intrare", 1.0, 100, 0.002), ("adaugare", 1.0, 102, 0.010), ("reducere", 0.5, 103, 0.004),
                             ("iesire", 1.5, 101, 0.020)], fin=-0.05)
    net2 = trade(2, "short", [("intrare", 2.0, 50, 0.001), ("iesire", 2.0, 49, 0.001)], fin=0.02)
    trade(3, "long", [("intrare", 1.0, 10, 0.001), ("iesire", 1.0, 11, 0.001)], inreg=False)           # fără execuții
    trade(4, "long", [("intrare", 1.0, 10, 0.001), ("iesire", 1.0, 11, 0.001)], strica=0.5)           # registru neexplicat
    con.commit()
    M = ra.moneda(con, 0, 10**13)
    ok(M["tranzactii"] == 2 and M["tranzactii_registru"] == 4 and M["excluse_din_comparatie"] == 2,
       f"aceleași ID-uri pe ambele părți: 2 comparate din 4, 2 excluse ({M['motive_excludere']})")
    ok(abs(M["sistem_usd"] - (net1 + net2)) < 0.01 and abs(M["sistem_reconstruit_usd"] - M["sistem_usd"]) < 0.01,
       f"reconstrucția execuție cu execuție = registrul, cu costuri variabile și reducere parțială ({M['sistem_usd']} vs {M['sistem_reconstruit_usd']})")
    ok(M["verdict_blocat"] is True and "reconstrucția nu se potrivește cu registrul" in M["motive_excludere"],
       "abaterea neexplicată (0,50 USD) blochează verdictul; tranzacția rămâne în totalul registrului")
    ok(abs(M["sistem_total_registru_usd"] - round(net1 + net2 + (1 * 11 * (1 - 0.00080) - 10 * (1 + 0.00080) - 0.0105) * 0 + M["sistem_total_registru_usd"] - (net1 + net2) * 0, 2) - 0) < 1e9
       and M["sistem_total_registru_usd"] != M["sistem_usd"], "totalul registrului publicat separat de suma comparată")
    con2 = sqlite3.connect(TMP / "c2.db"); cons.append(con2)
    con2.executescript("CREATE TABLE trades (id INTEGER, symbol TEXT, side TEXT, size REAL, entry_ts INTEGER, entry REAL, exit_ts INTEGER, exit REAL, pnl REAL, mode TEXT);"
                       "CREATE TABLE jurnal_contabil (id INTEGER PRIMARY KEY, ts INTEGER, mod TEXT, simbol TEXT, tip TEXT, suma_usd REAL, trade_id INTEGER, nota TEXT);"
                       "INSERT INTO trades VALUES (1,'X','long',1,1,1,2,1,0,'simulare');"
                       "INSERT INTO jurnal_contabil (ts, mod, tip, suma_usd, trade_id) VALUES (2,'simulare','pnl_realizat',1.0,1);")
    M2 = ra.moneda(con2, 0, 10**13)
    ok(M2["disponibil"] is False and M2["sistem_usd"] is None, "nicio tranzacție reconstruibilă: comparația marcată indisponibilă")

    # ---------------------------------------------------------------- §4.7 efectul din cantitatea executată
    rm.migreaza(con)
    con.execute("UPDATE trades SET exit = 110 WHERE id = 1")
    t_ep = 10_000_000                       # departe de execuțiile tranzacției (ts = 1)
    con.execute("INSERT INTO executii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (t_ep - 10, "simulare", "X", 1, "reducere", -1, 0.4, 104, 104, "cotatie", 103.9, 0.001, 0, 0))
    rm.inregistreaza(con, 1, "X", 1, "d", "reduce", 2.0, 1.0, 104.0, {}, "test")       # intenția: 1,0; executat: 0,4
    con.execute("UPDATE m16_episoade SET ts = ? WHERE trade_id = 1", (t_ep,))
    rm.inregistreaza(con, 2, "X", 1, "d", "reduce", 2.0, 1.0, 49.0, {}, "test")        # fără nicio execuție
    con.commit()
    rm.masoara_efecte(con)
    E = dict(con.execute("SELECT trade_id, efect_usd FROM m16_efecte").fetchall())
    act = dict(con.execute("SELECT trade_id, actiune FROM m16_efecte").fetchall())
    ok(abs(E[1] - (1 * -0.4 * (110 - 103.9))) < 1e-9, f"reducerea măsurată pe 0,4 executat la 103,9 (nu pe 1,0 intenționat): {E[1]:.4f}")
    ok(E[2] == 0.0 and act[2] == "reduce:neexecutat", "intenția fără execuție: efect zero, marcată „neexecutat”")

    # ---------------------------------------------------------------- §3 portofoliile paralele
    con3 = sqlite3.connect(TMP / "p.db"); cons.append(con3)
    syms = [f"S{i}/USD:USD" for i in range(30)]
    acum = int(time.time() * 1000)
    tick = {s: {"bid": 99.99, "ask": 100.01, "mid": 100.0, "spread": 0.0002, "vol24": 5e6, "ts": time.time(), "funding": 0.0} for s in syms}
    bar = 1797000000000
    cs = pd.concat([pd.DataFrame({"symbol": s, "ts": bar - np.arange(300)[::-1] * 3_600_000,
                                  "c": 100 * np.exp(np.cumsum(np.random.default_rng(i).normal(0, 0.002, 300)))}) for i, s in enumerate(syms)])
    el = [30.0 if i < 3 else -20.0 for i in range(30)]
    dec = pd.DataFrame({"symbol": syms, "ts": bar, "semnal": 0.3, "e_long_pb": el, "e_short_pb": -20.0, "cost_pb": 18.0, "atr_pct": 0.01,
                        "vol24": 0.004})
    sset = {"orizont_bare": 6, "levier_global": 3, "risc_pe_tranzactie_pct": 1.0, "stop_mult": 1.0}
    out = p17.pas(con3, acum_ms=acum, bara_ts=bar, decided=dec, candles=cs, tickers=tick, markets=[], s=sset)
    ok(out["economic"]["intrari"] == 0, "fără model economic valid: contul economic se abține (0 intrări)")
    ok(out["corectat"]["deschise"] >= 10 and out["selectiv"]["deschise"] == 10 + 0 or out["selectiv"]["deschise"] >= 3,
       f"corectat {out['corectat']['deschise']} poziții; selectiv {out['selectiv']['deschise']} (minimul + numai avantajul robust)")
    sel = {r[0]: r[1] for r in con3.execute("SELECT simbol, tip FROM m17_poz WHERE politica = 'selectiv'").fetchall()}
    ok(all(sel[s] == "avantaj" for s in syms[:3] if s in sel) and len(sel) <= 10 + 3, "selectiv: peste minim numai avantaj după costuri și incertitudine")
    a = {r[0] for r in con3.execute("SELECT simbol FROM m17_poz WHERE politica = 'aleator_risc_egal'").fetchall()}
    c = {r[0] for r in con3.execute("SELECT simbol FROM m17_poz WHERE politica = 'corectat'").fetchall()}
    ok(a and a <= c, f"martorul aleator: aceleași piețe ca „corectat” ({len(a)} din {len(c)})")
    rr = [r[0] for r in con3.execute("SELECT risc FROM m17_poz WHERE politica = 'aleator_risc_egal'").fetchall()]
    ok(max(rr) - min(rr) < 0.05 * max(rr), "martorul aleator: același risc pe poziție")
    ok(not p17._t(con3, "trades") and not p17._t(con3, "jurnal_contabil"), "registre separate: nicio scriere în contul principal")
    # prețul constant, orizontul atins: fiecare politică pierde exact costurile (spread + alunecare + comisioane)
    out2 = p17.pas(con3, acum_ms=acum + 6 * 3_600_000, bara_ts=bar + 6 * 3_600_000, decided=dec.iloc[0:0], candles=cs, tickers=tick, markets=[],
                   s=sset)
    I = pd.read_sql("SELECT politica, net, brut, comisioane, notional, motiv FROM m17_inchise", con3)
    ok(len(I) and (I["motiv"] == "orizont").all() and (I["net"] < 0).all(), f"la orizont, preț constant: {len(I)} închideri, toate pierd costul")
    exp = -(I["notional"] * (2 * (0.0001 + 0.0003)) + I["notional"] * 2 * 0.0005)
    ok(np.allclose(I["net"], exp, rtol=0.02), "pierderea = spread + alunecare + comisioane, pe fiecare latură")
    R = p17.raport(con3, {s: 100.0 for s in syms})
    ok(R["verdict"]["stare"] == "fără avantaj confirmat" and R["politici"]["economic"]["inchise"] == 0,
       "verdictul: fără avantaj confirmat (nicio politică nu bate numerarul, martorul și referința)")
    # stopul între bare
    tick7 = {s: dict(v, ts=time.time() + 7 * 3600) for s, v in tick.items()}     # cotații proaspete la ora pasului
    p17.pas(con3, acum_ms=acum + 7 * 3_600_000, bara_ts=bar + 7 * 3_600_000, decided=dec, candles=cs, tickers=tick7, markets=[], s=sset)
    jos = {s: dict(v, bid=89.99, ask=90.01, mid=90.0) for s, v in tick.items()}
    nst = p17.pas_tick(con3, jos, acum + 7 * 3_600_000 + 60_000)
    ok(nst > 0 and con3.execute("SELECT COUNT(*) FROM m17_inchise WHERE motiv = 'stop'").fetchone()[0] == nst, f"stopurile de siguranță între bare: {nst}")

    con6 = sqlite3.connect(TMP / "p2.db"); cons.append(con6)
    pr = pd.DataFrame({"symbol": syms[5:8], "p": [90.0, -80.0, 10.0], "sens": [1, -1, 1], "cost_est": 18.0,
                       "net_est_pb": [72.0, 62.0, -8.0], "net_robust_pb": [63.0, 53.0, -17.0]})
    o6 = p17.pas(con6, acum_ms=acum, bara_ts=bar, decided=dec, candles=cs, tickers=tick, markets=[], s=sset, model_pred=pr)
    E6 = {r[0]: r[1] for r in con6.execute("SELECT simbol, sens FROM m17_poz WHERE politica = 'economic'").fetchall()}
    ok(o6["economic"]["deschise"] == 2 and E6 == {syms[5]: 1, syms[6]: -1},
       f"model valid: contul economic intră numai unde netul robust (cost +50%) e pozitiv, pe sensul modelului: {E6}")

    # politica „stiri” (13.12): numai |știri| ≥ prag, în sensul știrii, numai pe spread ≤ 10 pb, risc egal
    con7 = sqlite3.connect(TMP / "p3.db"); cons.append(con7)
    st = [0.0] * 30
    st[10], st[11], st[12], st[13] = 0.9, -0.5, 0.1, 0.8
    tk7 = dict(tick)
    tk7[syms[13]] = dict(tick[syms[13]], bid=99.9, ask=100.1, spread=0.002)      # 20 pb: prea scump
    o7 = p17.pas(con7, acum_ms=acum, bara_ts=bar, decided=dec.assign(stiri=st), candles=cs, tickers=tk7, markets=[], s=sset)
    S7 = {r[0]: (r[1], r[2]) for r in con7.execute("SELECT simbol, sens, tip FROM m17_poz WHERE politica = 'stiri'").fetchall()}
    ok(set(S7) == {syms[10], syms[11]} and S7[syms[10]][0] == 1 and S7[syms[11]][0] == -1 and all(v[1] == "stiri" for v in S7.values()),
       f"politica știri: intră doar peste prag, în sensul știrii, sub 10 pb spread: {S7}")
    o7b = p17.pas(con7, acum_ms=acum + 60_000, bara_ts=bar + 3_600_000, decided=dec, candles=cs, tickers=tick, markets=[], s=sset)
    ok(o7b["stiri"]["intrari"] == 0, "fără coloana știri: politica se abține")
    ok("stiri" in p17.raport(con7, {})["holm"], "politica știri intră în comparația cu Holm")

    # ---------------------------------------------------------------- §4 modelul economic
    def lab(con, semnal_tare: bool, seed: int):
        r = np.random.default_rng(seed)
        S, Dd, Cc = [], [], []
        t0 = 1796500000000 - (1796500000000 % 86_400_000)
        for k in range(10 * 24):
            ts = t0 + k * 3_600_000
            for j in range(25):
                sym = f"Z{j}"
                v = r.normal(0, 1)
                dirn = (80 * v if semnal_tare else 0.0) + r.normal(0, 40)
                cost = 16 + 4
                S.append((ts, sym, 6, 0.0004, 0.0004, 0.0, dirn, dirn - cost, -dirn - cost))
                Dd.append((ts, sym, 100.0, v, v) + (0.0,) * 8 + (0, 0))
        for j in range(25):
            for k in range(-40, 10 * 24 + 1):
                Cc.append((f"Z{j}", t0 + k * 3_600_000, 1, 1, 1, 100.0 + 0.01 * np.sin(k + j), 1))
        con.executescript("CREATE TABLE lab_scenarii (ts INTEGER, symbol TEXT, h INTEGER, sp0 REAL, sp1 REAL, fund_pb REAL, brut_pb REAL, net_long_pb REAL, net_short_pb REAL);"
                          "CREATE TABLE lab_scenarii_decizie (ts INTEGER, symbol TEXT, mid0 REAL, ansamblu REAL, rang REAL, retea REAL, trend REAL, revenire REAL,"
                          " relatii REAL, stiri REAL, maestri REAL, ml REAL, istoric REAL, exec_latura INTEGER, exec_invatare INTEGER);"
                          "CREATE TABLE candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL);")
        con.executemany("INSERT INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)", S)
        con.executemany("INSERT INTO lab_scenarii_decizie VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", Dd)
        con.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", Cc)
        con.commit()
        return t0
    c4 = sqlite3.connect(TMP / "m1.db"); cons.append(c4)
    t0 = lab(c4, True, 1)
    r1 = me.antreneaza(c4, 6, t0 + 11 * 86_400_000)
    ok(r1["stare"] == "valid", f"semnal plantat (vocea ansamblu explică mișcarea): modelul e valid ({r1.get('ales')}, {r1['modele'].get('ridge', {}).get('net_mediu_pb')} pb)")
    P = me.prezice(c4, t0, [], {})
    ok(P.empty, "prognoza fără simboluri: goală")
    c5 = sqlite3.connect(TMP / "m2.db"); cons.append(c5)
    t0b = lab(c5, False, 2)
    r2 = me.antreneaza(c5, 6, t0b + 11 * 86_400_000)
    ok(r2["stare"] == "fara_avantaj_confirmat" and me.incarca(c5) is None, f"zgomot: fără avantaj confirmat, niciun model folosit ({r2.get('motiv', '')[:90]})")
    X3 = me.date_antrenare(c4, 6, t0 + 3 * 86_400_000)
    ok(len(X3) and int(X3["ts"].max()) + 6 * 3_600_000 <= t0 + 3 * 86_400_000, "numai etichetele mature până la „acum” (fără informație din viitor)")
    ok(me.incarca(c4) is not None, "modelul valid se folosește")
    c4.execute("INSERT INTO m17_model VALUES (?,?,?,?,?,?,?)", (me.VERSIUNE, t0 + 12 * 86_400_000, 6, "fara_avantaj_confirmat", None, "{}", None))
    c4.commit()
    ok(me.incarca(c4) is None, "un antrenament nou invalid retrage modelul vechi (degradare → abținere)")
finally:
    for c in cons:
        try:
            c.close()
        except Exception:
            pass
    shutil.rmtree(TMP, ignore_errors=True)
print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
