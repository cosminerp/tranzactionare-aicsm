"""M43-net (mandatul R07/Net §1): netul contabil al episodului în locul ultimei închideri, noționalul inițial din prima execuție
confruntată cu intenția, excluderea datelor incomplete, calibrarea C-net nouă (fișierul C vechi neatins), schimbările de semn."""
import json
import os
import sqlite3
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import contabilitate as K  # noqa: E402
from pariuai import portofoliu_m15 as P  # noqa: E402
from pariuai import selectie_m43 as S  # noqa: E402
from pariuai import selectie_m43_net as SN  # noqa: E402

H = 3_600_000
T0 = 1_797_000_000_000 // H * H
ERORI = []
threading.excepthook = lambda a: ERORI.append(repr(a.exc_value))


def baza(cale):
    c = sqlite3.connect(cale)
    c.executescript("""CREATE TABLE trades (id INTEGER PRIMARY KEY, symbol TEXT, side TEXT, size REAL, leverage REAL, entry_ts INTEGER, entry REAL, stop REAL,
        target REAL, exit_ts INTEGER, exit REAL, pnl REAL, reason TEXT, mode TEXT, why TEXT);
        CREATE TABLE funding (symbol TEXT, ts INTEGER, rate REAL, PRIMARY KEY (symbol, ts));
        CREATE TABLE equity (ts INTEGER, mode TEXT, equity REAL, PRIMARY KEY (ts, mode));""")
    for sql in K.SCHEMA: c.execute(sql)                                         # jurnalul și execuțiile, ca în aplicație (append-only)
    P.migreaza(c)                                                                 # m15_intentii, m23_enet, m43_legatura
    c.commit()
    return c


def episod(c, i, sym="X/USD:USD", sens=1, px=1000.0, q=1.0, brut=1.20, ci=-0.50, ce=-0.5006, fin=-0.40, ets=None, xts=None, why="[învățare] [portofoliu] [avantaj] LONG",
           pnl=None, scor=2.0, intentie=True, risc=2.0, cu_m23=True, executii=True, iq=None, rate=True):
    ets = T0 + 60_000 if ets is None else ets; xts = ets + 60_000 if xts is None else xts
    if rate:   # [rev. 2] ratele (zero confirmat) ale tuturor orelor din [intrare, ieșire), inclusiv prima — înainte lipseau
        for L, _ in SN.CF.segmente(ets, xts): c.execute("INSERT OR IGNORE INTO funding VALUES (?,?,0.0)", (sym, L))
    c.execute("INSERT INTO trades VALUES (?,?,?,?,1,?,?,?,NULL,?,?,?,?,?,?)", (i, sym, "long" if sens > 0 else "short", q, ets, px, px * 0.99, xts, px, round(brut + ce, 2) if pnl is None else pnl,
              "timp", "simulare", why))
    for tip, v, ts in (("comision_intrare", ci, ets), ("finantare", fin, xts), ("pnl_realizat", brut, xts), ("comision_iesire", ce, xts)):
        if v is not None: c.execute("INSERT INTO jurnal_contabil (ts, mod, simbol, tip, suma_usd, trade_id, nota) VALUES (?,?,?,?,?,?,'')", (ts, "simulare", sym, tip, v, i))
    if executii:
        c.execute("INSERT INTO executii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (ets, "simulare", sym, i, "intrare", sens, q, px, px, "cotatie", px, 0.0002, 0.1, 0.1))
        c.execute("INSERT INTO executii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (xts, "simulare", sym, i, "iesire", -sens, q, px, px, "cotatie", px, 0.0002, 0.1, 0.1))
    if intentie:
        c.execute("INSERT INTO m15_intentii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (f"k{i}", ets, sym, ets // H * H, sens, q if iq is None else iq, risc, px * q, "avantaj", "executat", i, "", "t"))
    if cu_m23:
        c.execute("INSERT INTO m23_enet VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (f"m{i}", i, sym, sens, "avantaj", scor, 30.0, 16.0, 2.0, 0.0, 0.0002, ets))


def t01_testul_obligatoriu_episodul_de_1000_usd():
    d = tempfile.mkdtemp(); c = baza(d + "/m.db"); episod(c, 1); c.commit()
    e = SN.colecteaza(c, T0 + H)[0]
    assert e["pnl_A"] == 0.70 and abs(e["net"] - (-0.2006)) < 1e-12, e
    assert abs(e["pb_A"] - 7.0) < 1e-9 and abs(e["pb_B"] - (-2.006)) < 1e-9 and abs(e["pb_C"] - (-2.006)) < 1e-9 and abs(e["R_C"] - (-0.1003)) < 1e-12
    assert e["eligibil_lectie"] and e["eligibil_selectiv"] and e["intentie_verificata"] is True and e["clasa"] == "avantaj explicit"
    assert SN.schimbari_semn([e])["plus_devenit_minus"] == 1
    print("OK   ultima închidere +0,70 USD; episodul −0,2006 USD (−2,006 pb pe 1.000 USD; −0,10 R la risc 2 USD); semnul se schimbă")


def t02_cele_250_de_exemple_c_vechi_5_grupe_c_net_zero():
    d = tempfile.mkdtemp(); c = baza(d + "/m.db")
    for i in range(1, 251): episod(c, i, scor=float(i % 5 + 1))
    c.commit()
    eps = SN.colecteaza(c, T0 + H)
    vechi = S.calibreaza([{"est_pb": e["est_vechi"], "net_pb": e["pb_A"], "t_iesire": e["t_iesire"]} for e in eps], T0 + H)
    nou = SN.calibrare_net(d, eps, T0 + H)
    assert sum(g["accepta"] for g in vechi["grupe"]) == 5 and sum(g["accepta"] for g in nou["grupe"]) == 0, (vechi["grupe"], nou["grupe"])
    m = SN.schimbari_semn(eps); assert m["schimbate"] == 250 and m["plus_devenit_minus"] == 250
    print("OK   250 de exemple, 5 scoruri: C vechi (ultima închidere) acceptă 5/5 grupe, C-net 0/5; 250 de semne schimbate (sintetic, nu contul)")


def t03_reducere_si_suplimentare_noțional_initial():
    d = tempfile.mkdtemp(); c = baza(d + "/m.db")
    episod(c, 1, q=2.0, px=500.0)                                                  # noțional inițial 1.000 USD
    c.execute("UPDATE trades SET size = 0.5 WHERE id = 1")                         # după reducere: rămân 0,5 → size × entry = 250
    c.execute("INSERT INTO jurnal_contabil (ts, mod, simbol, tip, suma_usd, trade_id, nota) VALUES (?,?,?,?,?,?,?)", (T0 + 90_000, "simulare", "X/USD:USD", "pnl_realizat", 0.9, 1, "reducere parțială"))
    c.execute("INSERT INTO jurnal_contabil (ts, mod, simbol, tip, suma_usd, trade_id, nota) VALUES (?,?,?,?,?,?,?)", (T0 + 90_000, "simulare", "X/USD:USD", "comision_iesire", -0.4, 1, "reducere parțială"))
    c.execute("INSERT INTO executii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (T0 + 90_000, "simulare", "X/USD:USD", 1, "reducere", -1, 1.5, 500, 500, "cotatie", 500, 0.0002, 0.1, 0.1))
    c.commit()
    e = SN.colecteaza(c, T0 + H)[0]
    assert e["notional_A"] == 250.0 and e["notional_C"] == 1000.0 and e["reduceri"] == 1 and e["eligibil_lectie"], e
    assert abs(e["net"] - (-0.2006 + 0.5)) < 1e-12 and abs(e["pb_B"] / e["pb_C"] - 4.0) < 1e-9
    episod(c, 2, sym="Y/USD:USD"); c.execute("INSERT INTO executii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (T0 + 70_000, "simulare", "Y/USD:USD", 2, "adaugare", 1, 1.0, 1000, 1000, "cotatie", 1000, 0.0002, 0.1, 0.1))
    c.commit()
    e2 = [x for x in SN.colecteaza(c, T0 + H) if x["id"] == 2][0]
    assert e2["adaugari"] == 1 and any("comisioane de intrare fără execuții" in p for p in e2["probleme"]) and not e2["eligibil_lectie"]
    print("OK   reducere: size × entry = 250 USD, noționalul inițial 1.000 USD din prima execuție; fluxul reducerii rămâne în net; "
          "suplimentare fără comision → exclusă din lecții")


def t04_datele_incomplete_nu_dau_lectii():
    d = tempfile.mkdtemp(); c = baza(d + "/m.db")
    episod(c, 1, ci=None)                                                          # fără comision de intrare
    episod(c, 2, sym="B/USD:USD", executii=False)                                  # comisioane fără execuții
    episod(c, 3, sym="C/USD:USD", iq=1.5)                                          # cantitatea inițială ≠ intenția
    episod(c, 4, sym="D/USD:USD", ets=T0 - 2 * H + 10, xts=T0 + 10, rate=False)    # [intrare, ieșire) cere T0−2h, T0−1h, T0
    c.execute("INSERT INTO funding VALUES ('D/USD:USD', ?, 0.0)", (T0 - H,))      # zero confirmat la o oră; celelalte două lipsă
    episod(c, 5, sym="E/USD:USD")
    c.execute("INSERT INTO jurnal_contabil (ts, mod, simbol, tip, suma_usd, trade_id, nota) VALUES (?,?,?,?,?,?,?)", (T0 + 30 * 60_000, "simulare", "E/USD:USD", "finantare", -0.1, 5, ""))
    episod(c, 6, sym="F/USD:USD", cu_m23=False, why="[învățare] [portofoliu] [explorare] LONG (crește): E_net -3.0 pb")
    episod(c, 7, sym="G/USD:USD", intentie=False, why="LONG primar")
    c.commit()
    ep = {e["id"]: e for e in SN.colecteaza(c, T0 + H)}
    assert ep[1]["net"] is None and not ep[1]["eligibil_lectie"]
    assert any("comisioane" in p for p in ep[2]["probleme"]) and ep[2]["notional_C"] is None
    assert ep[3]["notional_C"] is None and any("≠ intenția" in p for p in ep[3]["probleme"])
    assert {k: ep[4]["ore_finantare"][k] for k in ("aplicabila", "etichete", "cu_rata", "zero_confirmat", "lipsa")} == {"aplicabila": True, "etichete": 3, "cu_rata": 1, "zero_confirmat": 1, "lipsa": 2} and not ep[4]["eligibil_lectie"]
    assert any("tardivă" in p for p in ep[5]["probleme"]) and not ep[5]["eligibil_lectie"]
    assert ep[6]["eligibil_lectie"] and not ep[6]["eligibil_selectiv"] and ep[6]["est_vechi"] == -3.0 and ep[6]["estimari"]["text"] == -3.0 and ep[6]["clasa"] == "explorare"
    assert ep[7]["intentie_verificata"] is False and ep[7]["notional_C"] == 1000.0 and ep[7]["R_C"] is None and ep[7]["primara"] and ep[7]["clasa"] == "neclasificat"
    v = SN.variante(list(ep.values()), {"margini": [], "grupe": []}, None)
    assert v["A"]["tranzactii"] == 2 and v["excluse_din_lectii"] == 5 and "indisponibil" in v["C_vechi_martor"]["stare"]
    print("OK   fără comision de intrare, comisioane fără execuții, cantitate ≠ intenție, oră de finanțare fără rată (≠ zero confirmat), "
          "revizie tardivă: fără lecții; fără estimare înainte de plafon: neeligibil selectiv; fără intenție: risc lipsă")


def t05_ora_observatiei_si_calibrarile():
    d = tempfile.mkdtemp(); cale = d + "/m.db"; c = baza(cale)
    for i in range(1, 251): episod(c, i, scor=float(i % 5 + 1), brut=3.0 if i % 5 == 4 else 1.2)
    c.execute("INSERT INTO jurnal_contabil (ts, mod, simbol, tip, suma_usd, trade_id, nota) VALUES (?,?,?,?,?,?,?)", (T0 + 5 * H, "simulare", "X/USD:USD", "finantare", -50.0, 1, "postat târziu"))
    c.commit(); c.close()
    vechi = Path(d) / S.CALIBRARE; vechi.write_text(json.dumps({"inghetat_la_ms": 1, "margini": [1.5, 2.5, 3.5, 4.5], "grupe": [{"accepta": True}] * 5, "amprenta": "v"}), encoding="utf-8")
    octeti = vechi.read_bytes()
    r = SN.scrie(cale, d, acum_ms=T0 + H)
    assert r["toate"]["trei_coloane"]["episoade"] == 250 and r["toate"]["schimbari_semn"]["episoade"] == 250       # rândul de la T0+5h nu se vede la T0+1h
    cal = json.loads((Path(d) / SN.CALIBRARE).read_text(encoding="utf-8")); assert cal["T0_ms"] == T0 + H and sum(g["accepta"] for g in cal["grupe"]) == 1
    v = r["toate"]["variante"]; assert v["C_net"]["tranzactii"] == 50 and v["C_vechi_martor"]["tranzactii"] == 250
    r2 = SN.scrie(cale, d, acum_ms=T0 + 6 * H)
    assert json.loads((Path(d) / SN.CALIBRARE).read_text(encoding="utf-8")) == cal and vechi.read_bytes() == octeti      # nicio recalibrare, C vechi neatins
    assert any("tardivă" in p for p in [e for e in SN.colecteaza(sqlite3.connect(cale), T0 + 6 * H) if e["id"] == 1][0]["probleme"])
    assert r2["ferestre_inchidere"]["ISTORIC"]["inchise"] == 250 and r2["ferestre_inchidere"]["PROSPECTIV"]["inchise"] == 0
    print("OK   nicio valoare publicată după ora observației; C-net scris o dată cu T0 propriu (1/5 grupe aici); C vechi neatins, păstrat ca martor")


def t07_orele_de_finantare_pe_segmente():
    """Grila din mandatul rev. 2: deschideri la 0, 1, 15, 59 min, închideri la 45…180 min, 16 combinații de rate zero
    prezente/absente în primele patru ore → 496 de cazuri; etichetele cerute = segmente pe [intrare, ieșire)."""
    O = T0; wa = wr = n = 0
    for om in (0, 1, 15, 59):
        for cm in (45, 60, 61, 75, 120, 121, 179, 180):
            if cm <= om: continue
            for mask in range(16):
                rates = {O + k * H: 0.0 for k in range(4) if mask >> k & 1}
                ets, xts = O + om * 60_000, O + cm * 60_000
                cerute = {L for L, _ in SN.CF.segmente(ets, xts)}
                nou = SN.acoperire_finantare(rates, ets, xts, "X/USD:USD")
                assert (nou["lipsa"] == 0) == cerute.issubset(rates) and nou["etichete"] == len(cerute) and nou["zero_confirmat"] == len(cerute & set(rates))
                a, b = (ets // H + 1) * H, (xts // H) * H                       # regula v1: ora următoare intrării … ora ieșirii inclusiv
                vechi = all(rates.get(k) is not None for k in range(a, b + 1, H)) if b >= a else True
                n += 1; wa += vechi and not nou["lipsa"] == 0; wr += (nou["lipsa"] == 0) and not vechi
    assert (n, wa, wr) == (496, 100, 28), (n, wa, wr)
    f = SN.acoperire_finantare
    assert [L - T0 for L, _ in SN.CF.segmente(T0 + 15 * 60_000, T0 + 45 * 60_000)] == [0]                      # 10:15–10:45 → 10:00
    assert [L - T0 for L, _ in SN.CF.segmente(T0 + 15 * 60_000, T0 + H)] == [0]                                # 10:15–11:00 → 10:00
    assert [L - T0 for L, _ in SN.CF.segmente(T0 + 15 * 60_000, T0 + H + 15 * 60_000)] == [0, H]               # 10:15–11:15 → 10:00, 11:00
    assert f({}, T0 + H, T0 + H, "X/USD:USD")["motiv"] == "interval nevalid" and f({}, T0 + H, T0, "X/USD:USD")["lipsa"] is None
    assert f({}, T0, T0 + 3 * H, "BTC/USD")["aplicabila"] is False and f({}, T0, T0 + 3 * H, "BTC/USD:USD-261226")["lipsa"] == 0
    d = tempfile.mkdtemp(); c = baza(d + "/m.db")
    episod(c, 1, ets=T0 + 15 * 60_000, xts=T0 + H, rate=False); c.execute("INSERT INTO funding VALUES ('X/USD:USD', ?, 0.0)", (T0,))
    episod(c, 2, sym="Y/USD:USD", ets=T0 + 10, xts=T0 + 2 * H + 5, rate=False); c.execute("INSERT INTO funding VALUES ('Y/USD:USD', ?, 0.0)", (T0,))
    c.execute("INSERT INTO funding VALUES ('Y/USD:USD', ?, 0.0)", (T0 + H,))
    c.execute("INSERT INTO funding VALUES ('Y/USD:USD', ?, 0.0)", (T0 + 2 * H,))                           # rata ultimei ore (5 ms ținute) …
    episod(c, 3, sym="Z/USD", ets=T0 + 10, xts=T0 + 2 * H, rate=False)                                     # spot: fără ore cerute
    episod(c, 4, sym="W/USD:USD", ets=T0 + 10, xts=T0 + 10, rate=False)                                    # interval nevalid
    c.execute("UPDATE trades SET exit_ts = entry_ts - 1 WHERE id = 4")
    c.commit()
    ep = {e["id"]: e for e in SN.colecteaza(c, T0 + 2 * H + 10)}
    assert ep[1]["ore_finantare"]["etichete"] == 1 and ep[1]["eligibil_lectie"]
    assert ep[2]["ore_finantare"]["etichete"] == 3 and ep[2]["eligibil_lectie"]
    assert ep[3]["ore_finantare"]["aplicabila"] is False and ep[3]["eligibil_lectie"]
    assert any("interval nevalid" in p for p in ep[4]["probleme"]) and not ep[4]["eligibil_lectie"]
    print("OK   orele de finanțare pe segmente [intrare, ieșire): 496 de cazuri (v1: 100 acceptări și 28 respingeri eronate); "
          "sub o oră, ieșire la fix, interval nevalid, spot/scadență fără finanțare")


def t08_rata_sosita_dupa_observatie():
    """Sugestia TAI-10H H01: episod DEJA închis; observația T după ieșire; la T+1 min sosește rata zero a unei ore anterioare,
    cu ora recepției în registrul separat. La T (și la reluarea evaluării la T) episodul e neeligibil; la T+1 min rata e zero
    confirmat. Fără registrul recepției, disponibilitatea e „necunoscută”."""
    d = tempfile.mkdtemp(); c = baza(d + "/m.db")
    c.execute("CREATE TABLE funding_receptie (symbol TEXT, ts INTEGER, primit_la INTEGER, PRIMARY KEY (symbol, ts))")
    ets, xts = T0 + 15 * 60_000, T0 + H + 15 * 60_000                       # cere etichetele T0 și T0+1h
    episod(c, 1, ets=ets, xts=xts, rate=False)
    c.execute("INSERT INTO funding VALUES ('X/USD:USD', ?, 0.0001)", (T0 + H,)); c.execute("INSERT INTO funding_receptie VALUES ('X/USD:USD', ?, ?)", (T0 + H, T0 + H + 5))
    c.commit()
    T = xts + 30 * 60_000
    e = SN.colecteaza(c, T)[0]
    assert e["id"] == 1 and not e["eligibil_lectie"] and e["ore_finantare"]["lipsa"] == 1 and e["ore_finantare"]["disponibilitate"]["dovedita"] == 1
    c.execute("INSERT INTO funding VALUES ('X/USD:USD', ?, 0.0)", (T0,)); c.execute("INSERT INTO funding_receptie VALUES ('X/USD:USD', ?, ?)", (T0, T + 60_000)); c.commit()
    r = SN.colecteaza(c, T)[0]                                               # reluarea evaluării la T: rata sosită după T nu contează
    assert not r["eligibil_lectie"] and r["ore_finantare"]["disponibilitate"]["dupa_observatie"] == 1 and r["ore_finantare"]["lipsa"] == 1
    u = SN.colecteaza(c, T + 60_000)[0]
    assert u["eligibil_lectie"] and u["ore_finantare"]["zero_confirmat"] == 1 and u["ore_finantare"]["lipsa"] == 0 and u["ore_finantare"]["disponibilitate"]["dovedita"] == 2
    c.execute("DROP TABLE funding_receptie"); c.commit()
    n = SN.colecteaza(c, T + 60_000)[0]
    assert n["ore_finantare"]["disponibilitate"]["necunoscuta"] == 2 and n["ore_finantare"]["disponibilitate"]["dovedita"] == 0
    print("OK   rata sosită după observație: episodul închis rămâne neeligibil la T (și la reluare), devine zero confirmat la T+1 min; "
          "fără registrul recepției disponibilitatea e „necunoscută”")


def t09_motorul_noteaza_receptia_ratei():
    import types
    from pariuai import engine as EN
    from pariuai.store import Store
    d = tempfile.mkdtemp(); st = Store(Path(d) / "m.db")
    ns = types.SimpleNamespace(store=st, bar_ms=H, tickers={"X/USD:USD": {"funding": 0.0}, "Y/USD:USD": {"funding": 0.0002}, "Z/USD:USD": {}})
    EN.Engine._record_funding(ns, T0)
    r = st.conn.execute("SELECT symbol, ts, primit_la FROM funding_receptie ORDER BY symbol").fetchall()
    assert [x[:2] for x in r] == [("X/USD:USD", T0 + H), ("Y/USD:USD", T0 + H)] and all(abs(x[2] / 1000 - __import__("time").time()) < 60 for x in r)
    EN.Engine._record_funding(ns, T0)                                        # a doua scriere nu schimbă ora primei recepții
    assert st.conn.execute("SELECT COUNT(*) FROM funding_receptie").fetchone()[0] == 2
    assert st.conn.execute("SELECT rate FROM funding WHERE symbol = 'X/USD:USD'").fetchone()[0] == 0.0           # zero confirmat, înregistrat
    print("OK   motorul notează separat ora recepției fiecărei rate (prima scriere rămâne); rata zero se păstrează ca zero confirmat")


def t06_pagina_firul_si_fara_drum_spre_bursa():
    d = tempfile.mkdtemp()
    assert "în așteptare" in SN.raspuns(d)["stare"] and not os.listdir(d)
    cale = d + "/m.db"; c = baza(cale); episod(c, 1); c.commit(); c.close()
    class St:
        path = cale; jurnal = []
        def log(self, m, n): self.jurnal.append((m, n))
    class Mot: store = St()
    o = threading.Event(); f = threading.Thread(target=SN.ruleaza, args=(Mot(), d), kwargs={"perioada_s": 0.05, "oprire": o}, daemon=True)
    f.start(); o.wait(0.4); o.set(); f.join(5)
    assert SN.raspuns(d)["versiune"] == SN.VERSIUNE
    Mot.store.path = d + "/lipsa.db"; o2 = threading.Event()
    f2 = threading.Thread(target=SN.ruleaza, args=(Mot(), d), kwargs={"perioada_s": 0.05, "oprire": o2}, daemon=True)
    f2.start(); o2.wait(0.3); o2.set(); f2.join(5)
    assert Mot.store.jurnal and Mot.store.jurnal[0][1] == "warn"
    s = Path(SN.__file__).read_text(encoding="utf-8")
    for x in ("ccxt", "create_order", "urllib", "socket", "requests", "INSERT INTO trades", "UPDATE trades", "INSERT INTO jurnal", "marime_ai"):
        assert x not in s, x
    e = (Path(SN.__file__).parent / "engine.py").read_text(encoding="utf-8"); assert '("selectie_m43_net", "SELECTIE_M43_NET", "selectie-m43-net")' in e
    print("OK   pagina doar citește; firul scrie fără browser; eroarea se notează local; nimic spre bursă, marime_ai neatins")


if __name__ == "__main__":
    for f in (t01_testul_obligatoriu_episodul_de_1000_usd, t02_cele_250_de_exemple_c_vechi_5_grupe_c_net_zero, t03_reducere_si_suplimentare_noțional_initial,
              t04_datele_incomplete_nu_dau_lectii, t05_ora_observatiei_si_calibrarile, t07_orele_de_finantare_pe_segmente,
              t08_rata_sosita_dupa_observatie, t09_motorul_noteaza_receptia_ratei, t06_pagina_firul_si_fara_drum_spre_bursa):
        f()
    assert not ERORI, ERORI
    print("REZULTAT: TOATE OK")
