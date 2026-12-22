"""Registrul oportunităților: toate oportunitățile dinaintea alegerii (și refuzatele), cheie stabilă; imediat / limită / numerar pe
aceleași cotații; limita se umple numai când piața trece prin preț; neumplut = 0, numărat separat; ieșire la orizontul comun;
finanțarea pe segmente, decontată după publicarea ratei; lipsa cotației = date insuficiente; levierul automat din estimare, plafonat
la levierul maxim al proprietarului; numai citire din memorie, fără drum spre bursă."""
import ast
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import registru_oportunitati as RO  # noqa: E402

H, M = RO.H, RO.M
T = 1_797_000_000_000 // H * H + 5 * M
X, Y, Z = "X/USD:USD", "Y/USD:USD", "Z/USD:USD"


def mem_noua(cale):
    c = sqlite3.connect(cale)
    c.executescript("CREATE TABLE m19_decizii (bara_ts INTEGER, simbol TEXT, ts INTEGER, e_long_pb REAL, e_short_pb REAL, e_long_rot REAL, e_short_rot REAL, "
                    "eticheta TEXT, sens INTEGER, grup TEXT, ales INTEGER, motiv TEXT, versiune TEXT, PRIMARY KEY (bara_ts, simbol, ts));"
                    "CREATE TABLE funding (symbol TEXT, ts INTEGER, rate REAL, PRIMARY KEY (symbol, ts));")
    return c


def cot(bid, ask, ts_ms, marime=50.0):
    return {"bid": bid, "ask": ask, "cotatie_bilaterala": True, "ts_primit": ts_ms / 1000, "bid_size": marime, "ask_size": marime}


def stari(db):
    c = sqlite3.connect(db); r = {(k, v): (s, n) for k, v, s, n in c.execute("SELECT cheie, varianta, stare, net_pb FROM ro_variante")}; c.close(); return r


def t01_levier_automat():
    assert RO.levier_auto(-5.0, 2) == 0.0 and RO.levier_auto(0.0, 2) == 0.0 and RO.levier_auto(None, 2) == 0.0
    assert RO.levier_auto(25.0, 2) == 0.5 and RO.levier_auto(50.0, 2) == 1.0 and RO.levier_auto(100.0, 2) == 2.0
    assert RO.levier_auto(400.0, 2) == 2.0 and RO.levier_auto(400.0, 5) == 5.0                 # plafonat la levierul maxim al proprietarului
    print("OK   levierul automat: 0 la estimare ≤ 0 (numerar); 50 pb = 1×, 100 pb = 2×; niciodată peste levierul maxim setat")


def t02_captura_imediat_limita_numerar():
    d = tempfile.mkdtemp(); mem, db = d + "/m.db", d + "/ro.db"; c = mem_noua(mem); bara = T // H * H
    RO.pas(mem, db, T - M, {}, 2.0)                                                            # T0 al registrului
    c.executemany("INSERT INTO m19_decizii VALUES (?,?,?,?,?,0,0,'',?,'g',?,?,'v')", [
        (bara, X, T, 80.0, -90.0, 1, 1, "ales"), (bara, Y, T, -30.0, -20.0, -1, 0, "refuzat"), (bara, Z, T, 10.0, -40.0, 1, 0, "refuzat"),
        (bara, X, T + M, 81.0, -91.0, 1, 1, "ales")])                                          # a doua decizie pe aceeași bară: aceeași cheie
    c.executemany("INSERT INTO funding VALUES (?,?,?)", [(s, bara + k * H, 0.0001 if s == X else 0.0) for s in (X, Y, Z) for k in range(8)]); c.commit()
    RO.pas(mem, db, T + 2 * M, {}, 2.0)
    o = sqlite3.connect(db); op = {r[0]: r[1:] for r in o.execute("SELECT simbol, sens, est_pb, ales, levier_auto, cheie FROM ro_oportunitati")}; o.close()
    assert len(op) == 3 and op[X][:4] == (1, 80.0, 1, 1.6) and op[Y][:4] == (-1, -20.0, 0, 0.0) and op[Z][:4] == (1, 10.0, 0, 0.2), op   # și refuzatele; cheie stabilă
    # o cotație DINAINTEA deciziei nu deschide nimic
    RO.pas(mem, db, T + 2 * M, {X: cot(99.9, 100.1, T - 1000)}, 2.0)
    assert all(s == "asteapta" for s, _ in stari(db).values())
    # prima cotație după decizie: imediat intră la ask (LONG) / bid (SHORT); limita se plasează la bid / ask
    t1 = T + 3 * M
    RO.pas(mem, db, t1, {X: cot(99.9, 100.1, t1), Y: cot(49.9, 50.1, t1), Z: cot(9.99, 10.01, t1)}, 2.0)
    st = stari(db); kx, ky, kz = op[X][4], op[Y][4], op[Z][4]
    assert st[(kx, "imediat")][0] == "deschisa" and st[(kx, "limita")][0] == "plasata" and st[(ky, "imediat")][0] == "deschisa"
    o = sqlite3.connect(db)
    assert o.execute("SELECT pret_intrare FROM ro_variante WHERE cheie = ? AND varianta = 'imediat'", (kx,)).fetchone()[0] == 100.1
    assert o.execute("SELECT pret_intrare FROM ro_variante WHERE cheie = ? AND varianta = 'imediat'", (ky,)).fetchone()[0] == 49.9
    assert o.execute("SELECT limita FROM ro_variante WHERE cheie = ? AND varianta = 'limita'", (kx,)).fetchone()[0] == 99.9; o.close()
    # atingerea nu umple (bid rămâne la limită, ask deasupra); trecerea prin preț umple X; Y și Z nu trec → neumplute după 15 min
    t2 = t1 + M
    RO.pas(mem, db, t2, {X: cot(99.9, 100.0, t2), Y: cot(49.8, 50.0, t2), Z: cot(10.0, 10.02, t2)}, 2.0)
    assert stari(db)[(kx, "limita")][0] == "plasata"
    t3 = t1 + 2 * M
    RO.pas(mem, db, t3, {X: cot(99.7, 99.85, t3)}, 2.0)                                       # ask STRICT sub limită: traversare
    assert stari(db)[(kx, "limita")][0] == "deschisa"
    RO.pas(mem, db, t1 + 16 * M, {}, 2.0)
    st = stari(db); assert st[(ky, "limita")] == ("neumpluta", 0.0) and st[(kz, "limita")] == ("neumpluta", 0.0)
    # ieșirea la orizontul comun (decizie + 6 h): prima cotație de după; înainte de orizont nimic
    sc = T + RO.ORIZONT_MS
    RO.pas(mem, db, sc - M, {X: cot(101.0, 101.2, sc - M)}, 2.0)
    assert stari(db)[(kx, "imediat")][0] == "deschisa"
    te = sc + M
    RO.pas(mem, db, te, {X: cot(101.0, 101.2, te), Y: cot(49.0, 49.2, te)}, 2.0)              # Z fără cotație la ieșire
    st = stari(db); assert st[(kx, "imediat")][0] == "inchisa" and st[(ky, "imediat")][0] == "inchisa"       # ratele există deja: decontare imediată
    brut = (101.0 / 100.1 - 1) * 1e4; fin = -0.0001 * 1e4 * ((te - t1) / H)
    assert abs(st[(kx, "imediat")][1] - (brut - 16.0 + fin)) < 1e-6, st[(kx, "imediat")]
    brut_l = (101.0 / 99.9 - 1) * 1e4; fin_l = -0.0001 * 1e4 * ((te - t3) / H)
    assert abs(st[(kx, "limita")][1] - (brut_l - 13.0 + fin_l)) < 1e-6                           # fără alunecare la intrarea pasivă
    assert abs(st[(ky, "imediat")][1] - (-(49.2 / 49.9 - 1) * 1e4 - 16.0)) < 1e-6                 # SHORT: intră la bid, iese la ask
    RO.pas(mem, db, sc + 16 * M, {}, 2.0)
    assert stari(db)[(kz, "imediat")][0] == "date insuficiente"                                 # lipsa cotației nu e zero și nu e abținere
    r = RO.rezumat(db, sc + 17 * M)["ferestre"]["de la T0"]
    p = r["estimare_pozitiva"]; assert p["oportunitati"] == 2 and p["imediat"]["inchise"]["n"] == 1 and p["imediat"]["stari"]["date insuficiente"] == 1
    assert abs(p["imediat"]["inchise"]["net_usd_cu_levier_automat"] - round(st[(kx, "imediat")][1] * 1.6 * 0.1, 2)) < 0.011     # levierul 1,6× pe X
    assert p["limita"]["toate_intentiile"]["n"] == 2 and p["limita"]["umplute_pct"] == 50.0 and p["numerar"]["net_mediu_pb"] == 0.0
    n = r["estimare_negativa_ipotetic"]; assert n["oportunitati"] == 1 and n["imediat"]["inchise"]["levier_mediu"] == 0.0 and n["limita"]["cost_oportunitate_neumplute"]["n"] == 1
    assert r["toate"]["perechi_mature"] == 2 and abs(r["toate"]["limita_minus_imediat_pb"] - ((st[(kx, "limita")][1] - st[(kx, "imediat")][1]) + (0 - st[(ky, "imediat")][1])) / 2) < 0.01
    c.close()
    print("OK   toate oportunitățile (și refuzatele) cu cheie stabilă; imediat la ask / bid; limita se umple numai la trecerea prin preț; neumplut = 0 separat; "
          "ieșire la orizont; finanțare pe segmente; fără cotație = date insuficiente; rezumatul pe grupe, cu levierul automat")


def t03_finantarea_asteapta_rata_si_numai_citire():
    d = tempfile.mkdtemp(); mem, db = d + "/m.db", d + "/ro.db"; c = mem_noua(mem); bara = T // H * H
    RO.pas(mem, db, T - M, {}, 1.0)
    c.execute("INSERT INTO m19_decizii VALUES (?,?,?,?,?,0,0,'',1,'g',1,'','v')", (bara, X, T, 60.0, -60.0))
    c.executemany("INSERT INTO funding VALUES (?,?,?)", [(X, bara + k * H, 0.0) for k in range(6)]); c.commit()           # ultima oră încă nepublicată
    t1 = T + M; RO.pas(mem, db, t1, {X: cot(99.9, 100.1, t1)}, 1.0)
    te = T + RO.ORIZONT_MS + M; RO.pas(mem, db, te, {X: cot(100.5, 100.7, te)}, 1.0)
    k = f"{bara}|{X}"; assert stari(db)[(k, "imediat")][0] == "iesita"                           # așteaptă rata ultimei ore
    c.execute("INSERT INTO funding VALUES (?,?,?)", (X, bara + 6 * H, 0.0002)); c.commit()
    RO.pas(mem, db, te + H, {}, 1.0); s = stari(db)[(k, "imediat")]
    assert s[0] == "inchisa" and abs(s[1] - ((100.5 / 100.1 - 1) * 1e4 - 16.0 - 0.0002 * 1e4 * ((te - bara - 6 * H) / H))) < 1e-6, s
    # fără rată nici după 3 ore → „finanțare incompletă”, în afara mediilor
    d2 = tempfile.mkdtemp(); mem2, db2 = d2 + "/m.db", d2 + "/ro.db"; c2 = mem_noua(mem2)
    RO.pas(mem2, db2, T - M, {}, 1.0); c2.execute("INSERT INTO m19_decizii VALUES (?,?,?,?,?,0,0,'',1,'g',1,'','v')", (bara, X, T, 60.0, -60.0)); c2.commit()
    RO.pas(mem2, db2, t1, {X: cot(99.9, 100.1, t1)}, 1.0); RO.pas(mem2, db2, te, {X: cot(100.5, 100.7, te)}, 1.0); RO.pas(mem2, db2, te + 3 * H + M, {}, 1.0)
    assert stari(db2)[(k, "imediat")][0] == "inchisa, finantare incompleta"
    assert RO.rezumat(db2, te + 4 * H)["ferestre"]["de la T0"]["toate"]["imediat"]["inchise"]["n"] == 0
    # memoria motorului e deschisă numai pentru citire; fără rețea, fără broker
    src = Path(RO.__file__).read_text(encoding="utf-8"); arb = ast.parse(src)
    imp = {a.name.split(".")[0] for n in ast.walk(arb) if isinstance(n, ast.Import) for a in n.names} | {(n.module or "").split(".")[0] for n in ast.walk(arb) if isinstance(n, ast.ImportFrom)}
    assert not imp & {"requests", "urllib", "http", "socket", "ccxt", "broker", "aiohttp", "websocket"} and "mode=ro" in src
    inainte = sorted(os.listdir(d)); RO.raspuns(d); assert sorted(os.listdir(d)) == inainte
    eng = (Path(RO.__file__).parent / "engine.py").read_text(encoding="utf-8"); assert '("registru_oportunitati", "REGISTRU_OPORTUNITATI"' in eng
    assert '@app.get("/api/monitor/oportunitati")' in (Path(RO.__file__).parent / "web.py").read_text(encoding="utf-8")
    c.close(); c2.close()
    print("OK   decontarea așteaptă rata ultimei ore; fără rată după 3 h → finanțare incompletă (în afara mediilor); memoria numai citită; fir și rută înregistrate")


def _o_limita(sens=1):
    d = tempfile.mkdtemp(); mem, db = d + "/m.db", d + "/ro.db"; c = mem_noua(mem); bara = T // H * H
    RO.pas(mem, db, T - M, {}, 2.0)
    c.execute("INSERT INTO m19_decizii VALUES (?,?,?,?,?,0,0,'',?,'g',0,'','v')", (bara, X, T, 30.0 if sens > 0 else -30.0, -30.0 if sens > 0 else 30.0, sens)); c.commit(); c.close()
    t1 = T + M; RO.pas(mem, db, t1, {X: cot(100.0, 101.0, t1)}, 2.0)                           # limita LONG la 100 (bid) / SHORT la 101 (ask)
    return mem, db, f"{bara}|{X}", t1


def t04_atingere_flux_intrerupt_si_prag_900():
    """Contraauditul din 22.12 seara: (1) atingerea limitei, cu mărime afișată 0,01, nu e execuție integrală; (2) fără nicio cotație după
    plasare → date insuficiente, nu zero; (3) costul de oportunitate numără toate neumplutele, și la 899, 900, 901."""
    for sens in (1, -1):
        mem, db, k, t1 = _o_limita(sens)
        q = cot(99.0, 100.0, t1 + M, 0.01) if sens > 0 else cot(101.0, 102.0, t1 + M, 0.01)    # ask = limită (LONG) / bid = limită (SHORT)
        RO.pas(mem, db, t1 + M, {X: q}, 2.0)
        assert stari(db)[(k, "limita")][0] == "plasata", (sens, stari(db)[(k, "limita")])        # atinsă, NU executată
        o = sqlite3.connect(db); assert o.execute("SELECT atinsa, marime_atinsa FROM ro_variante WHERE cheie = ? AND varianta = 'limita'", (k,)).fetchone() == (1, 0.01); o.close()
        RO.pas(mem, db, t1 + 16 * M, {}, 2.0)
        assert stari(db)[(k, "limita")] == ("neumpluta", 0.0)
        r = RO.rezumat(db, t1 + 17 * M)["ferestre"]["de la T0"]["toate"]["limita"]; assert r["neumplute_atinse_netraversate"] == 1, r
        mem, db, k, t1 = _o_limita(sens)                                                         # traversarea strictă umple
        RO.pas(mem, db, t1 + M, {X: cot(98.0, 99.0, t1 + M) if sens > 0 else cot(102.0, 103.0, t1 + M)}, 2.0)
        assert stari(db)[(k, "limita")][0] == "deschisa"
    mem, db, k, t1 = _o_limita(1)                                                                # flux întrerupt: nicio cotație după plasare
    RO.pas(mem, db, t1 + 16 * M, {}, 2.0)
    assert stari(db)[(k, "limita")] == ("date insuficiente", None), stari(db)[(k, "limita")]
    r = RO.rezumat(db, t1 + 17 * M)["ferestre"]["de la T0"]["toate"]["limita"]; assert r["toate_intentiile"] == {"n": 0} and r["stari"] == {"date insuficiente": 1}
    d = tempfile.mkdtemp(); db = d + "/ro.db"; c = RO._db(db); RO._pune(c, "T0_ms", T - M)
    for i in range(901):
        c.execute("INSERT INTO ro_oportunitati (cheie, ts_decizie, est_pb, levier_auto) VALUES (?,?,1,0.02)", (str(i), T))
        c.execute("INSERT INTO ro_variante (cheie, varianta, stare, net_pb) VALUES (?, 'imediat', 'inchisa', 8)", (str(i),))
        c.execute("INSERT INTO ro_variante (cheie, varianta, stare, net_pb) VALUES (?, 'limita', 'neumpluta', 0)", (str(i),))
        if i >= 898:
            v = RO.rezumat(db, T + 7 * H)["ferestre"]["de la T0"]["toate"]; z = v["limita"]["cost_oportunitate_neumplute"]
            assert (v["perechi_mature"], z["n"], z["net_mediu_imediat_pb"]) == (i + 1, i + 1, 8.0), (i, z)
    c.close()
    print("OK   atingerea limitei (mărime 0,01) nu e execuție: se notează separat; traversarea strictă umple; fără cotații după plasare = date "
          "insuficiente; costul de oportunitate complet la 899 / 900 / 901")


def t05_versiune_noua_t0_propriu():
    d = tempfile.mkdtemp(); mem, db = d + "/m.db", d + "/ro.db"; c = mem_noua(mem); bara = T // H * H
    RO.pas(mem, db, T - M, {}, 2.0)
    o = RO._db(db); p = RO._meta(o, "protocol"); p["versiune"] = "registru-oportunitati-1"; RO._pune(o, "protocol", p)        # bază lăsată de versiunea 1
    o.execute("INSERT INTO ro_oportunitati (cheie, ts_decizie, est_pb, levier_auto) VALUES ('vechi', ?, 5, 0.1)", (T,))
    o.execute("INSERT INTO ro_variante (cheie, varianta, stare, net_pb) VALUES ('vechi', 'limita', 'neumpluta', 0)"); o.close()
    RO.pas(mem, db, T + H, {}, 2.0)
    r = RO.rezumat(db, T + 2 * H)
    assert r["T0_ms"] == T + H and r["versiuni_anterioare"] == [{"versiune": "registru-oportunitati-1", "T0_ms": T - M, "pana_la_ms": T + H}], r["versiuni_anterioare"]
    assert r["oportunitati"][0] == 0 and r["ferestre"]["24 h"]["toate"]["oportunitati"] == 0 and r["ferestre"]["de la T0"]["toate"]["limita"]["stari"] == {}
    o = sqlite3.connect(db); assert o.execute("SELECT COUNT(*) FROM ro_oportunitati").fetchone()[0] == 1; o.close()                  # istoricul nu se șterge
    c.close()
    print("OK   regulă nouă de umplere → T0 propriu; rândurile versiunii vechi rămân în bază, dar în afara ferestrelor și a totalurilor")


if __name__ == "__main__":
    for f in (t01_levier_automat, t02_captura_imediat_limita_numerar, t03_finantarea_asteapta_rata_si_numai_citire, t04_atingere_flux_intrerupt_si_prag_900,
              t05_versiune_noua_t0_propriu):
        f()
    print("REZULTAT: TOATE OK")
