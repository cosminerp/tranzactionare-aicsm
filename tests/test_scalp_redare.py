"""TAI-SCALP-01 §12 — cele 12 teste care pot opri un verdict fals. Numai date artificiale: verifică funcționarea, nu profitul."""
import ast
import sys
from decimal import Decimal as D
from pathlib import Path

RAD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAD))
from pariuai import scalp_redare as sr  # noqa: E402

R5 = D("0.0005")


def cot(ts, bid, ask, bc=None, ac=None, nb=(), na=()):
    return sr.Cotatie(ts, D(str(bid)), D(str(ask)), None if bc is None else D(str(bc)), None if ac is None else D(str(ac)),
                      [(D(str(p)), D(str(q))) for p, q in nb], [(D(str(p)), D(str(q))) for p, q in na])


def t01_simetrie():
    lg = sr.rezultat(+1, [(10, 100, R5)], [(10, "100.30", R5)])
    sh = sr.rezultat(-1, [(10, 100, R5)], [(10, "99.70", R5)])
    assert lg["brut"] == sh["brut"] == D("3.00")
    assert lg["net"] == D("1.9985") and sh["net"] == D("2.0015"), (lg["net"], sh["net"])
    # diferența vine numai din comisionul pe noționalul de ieșire: 10 × (100,30 − 99,70) × 0,0005 = 0,003 USD
    assert sh["net"] - lg["net"] == D("0.0030") == 10 * (D("100.30") - D("99.70")) * R5
    # oglindirea prețurilor în jurul intrării întoarce exact semnul brutului
    for p in ("99.10", "100.00", "101.25"):
        a = sr.rezultat(+1, [(3, 100, 0)], [(3, p, 0)])["brut"]
        b = sr.rezultat(-1, [(3, 100, 0)], [(3, D(200) - D(p), 0)])["brut"]
        assert a == b


def t02_costuri_si_unitati():
    c = sr.cost_aprox_pb(5, 5, 3, 3, 5, 5)
    assert c == D(21) and c * sr.PB * 1000 == D("2.1000")                       # 21 pb = 2,10 USD la 1.000 USD
    net = lambda miscare_pb: sr.e_net_pb(+1, miscare_pb, c) * sr.PB * 1000      # noqa: E731
    assert net(20) == D("-0.1000") and net(30) == D("0.9000") and net(-30) == D("-5.1000")
    assert sr.e_net_pb(-1, -30, c) * sr.PB * 1000 == D("0.9000") and sr.e_net_pb(-1, 30, c) * sr.PB * 1000 == D("-5.1000")   # la fel, cu direcția inversată
    # pragul de echilibru în cazul binar simetric ±30 pb: p × 0,90 + (1 − p) × (−5,10) = 0 → p = 85%
    p = D("5.10") / (D("0.90") + D("5.10"))
    assert p == D("0.85")
    assert D("0.55") * D("0.90") + D("0.45") * D("-5.10") == D("-1.8000")
    # la 1.000 USD și 21 pb, +1 USD net cere ≈ 31 pb
    assert sr.miscare_necesara_pb(21, 1, 1000) == D(31)
    assert sr.miscare_necesara_pb(21, 3, 500) == D(81) and sr.miscare_necesara_pb(21, 5, 2500) == D(41)
    # procent ≠ pb: 0,05% = 5 pb
    assert D("0.05") / 100 == 5 * sr.PB
    # lot și multiplicator: 3 contracte × multiplicator 0,1 la 2.000 = noțional 600; zecimalele se păstrează
    r = sr.rezultat(+1, [(3, 2000, R5)], [(3, "2000.07", R5)], multiplicator="0.1")
    assert r["notional"] == D("600.0") and r["brut"] == D("0.021") and r["comisioane"] == D("0.6000105")
    # fracțiuni de oră: 15 s, 60 s și 300 s NU se rotunjesc la zero ore
    assert sr.ore_din_secunde(15) * 240 == 1 and sr.ore_din_secunde(60) * 60 == 1 and sr.ore_din_secunde(300) * 12 == 1
    assert int(sr.ore_din_secunde(300)) == 0 and sr.ore_din_secunde(300) > 0, "int() ar tăia orizontul la zero"


def t03_spread_lipsa_zero_finantare():
    # spread lipsă = necunoscut (None), nu zero și nu o valoare inventată
    assert sr.cost_aprox_pb(5, 5, 3, 3, None, 5) is None and sr.e_net_pb(+1, 30, None) is None
    assert sr.cost_aprox_pb(5, 5, 3, 3, 0, 0) == D(16)                         # zero VALID: 16 pb
    assert cot(0, 100, 100).spread_pb == 0 and sr.Cotatie(0, None, D(100)).spread_pb is None
    # alunecarea deja inclusă în prețurile efective nu se mai scade o dată
    assert sr.rezultat(+1, [(10, 100, R5)], [(10, "100.30", R5)])["net"] == D("1.9985")
    # finanțare: la rată pozitivă LONG plătește, SHORT încasează; la rată negativă invers
    assert sr.finantare_usd(+1, 1000, "0.0001", 2) == D("-0.2000") and sr.finantare_usd(-1, 1000, "0.0001", 2) == D("0.2000")
    assert sr.finantare_usd(+1, 1000, "-0.0001", 2) == D("0.2000")
    # schimbare de rată în timpul poziției + durată fracționară
    assert sr.finantare_usd(+1, 1000, [("0.0001", 1), ("-0.0003", "0.5")], None) == D("-0.1000") + D("0.1500")
    assert sr.rezultat(+1, [(10, 100, 0)], [(10, 100, 0)], funding_usd=sr.finantare_usd(-1, 1000, "0.0001", 1))["net"] == D("0.1000")
    # comparativ, traseul existent al aplicației (documentat în sesiunea 1): scorul și execuția NU tratează lipsa la fel
    try:
        import pandas as pd
        from pariuai import cost as cost_vechi
        from pariuai import broker as broker_vechi
    except Exception:                     # fără pandas în mediu: partea comparativă nu poate rula, restul testului rămâne valabil
        return
    d = pd.DataFrame({"symbol": ["A", "B", "C"], "semnal": [1.0, 1.0, 1.0], "miscare_asteptata": [0.003, 0.003, 0.003]})
    sc = cost_vechi.scor_economic(d, {"A": {"spread": None}, "B": {"spread": 0.0}, "C": {"spread": 0.0005}}, None, 1)
    cst = [round(float(x), 6) for x in sc["cost_pb"]]
    assert cst[0] == cst[1] == cst[2] == 2 * cost_vechi.FEE_PB + 2 * cost_vechi.SLIP_PB + 5, cst      # lipsă și zero devin amândouă 5 pb
    f = broker_vechi.PaperBroker._fill if hasattr(broker_vechi, "PaperBroker") else None
    if f is not None:                     # execuția simulată socotește lipsa ca zero
        assert f(100, 1, None) == f(100, 1, 0.0) and f(100, 1, 0.0005) > f(100, 1, None)


def t04_tipuri_de_ordine():
    c = cot(0, "99.9", "100.1", 5, 5)
    # limită pasivă: cumpărare sub ask → intră în carte, nimic executat
    o = sr.primeste_limita(sr.OrdinLimita(+1, D(2), D("99.9"), 0), c)
    assert o.stare == "activ" and not o.executat
    # limită agresivă: cumpărare la/peste ask → se execută ca taker, la ask, cu comision de taker
    o = sr.primeste_limita(sr.OrdinLimita(+1, D(2), D("100.2"), 0), c)
    assert o.stare == "executat" and o.executat == [(D(2), D("100.1"), sr.TAKER_PB * sr.PB, "taker")]
    # post-only care ar executa imediat → respins, fără execuție
    o = sr.primeste_limita(sr.OrdinLimita(+1, D(2), D("100.2"), 0, post_only=True), c)
    assert o.stare == "respins" and not o.executat
    # execuție parțială: păstrează riscul numai pe cantitatea executată
    o = sr.primeste_limita(sr.OrdinLimita(+1, D(4), D("99.9"), 0), c)
    assert sr.tranzactie_in_piata(o, 1, "99.9", 1) == D(1) and o.stare == "parțial" and o.ramas == D(3)
    r = sr.rezultat(+1, [(x, p, q) for x, p, q, _t in o.executat], [(1, "100.0", R5)])
    assert r["cantitate_inchisa"] == D(1) and r["ramas"] == D(0) and r["notional"] == D("99.9")
    assert o.executat[0][3] == "maker" and o.executat[0][2] == sr.MAKER_PB * sr.PB


def t05_adancime_si_coada():
    # fără adâncime cunoscută nu se inventează lichiditate
    ex, ramas = sr.executa_taker(+1, 3, cot(0, 99, 101))
    assert ex == [] and ramas == D(3)
    # volum consumat la două niveluri: preț mediu ponderat, restul neexecutat
    c = cot(0, 99, 101, 5, 2, na=[(102, 3)])
    ex, ramas = sr.executa_taker(+1, 6, c)
    assert [(q, p) for q, p, _r in ex] == [(D(2), D(101)), (D(3), D(102))] and ramas == D(1)
    # același volum nu se dă de două ori la două ordine simulate
    luat = {}
    sr.executa_taker(+1, 2, c, consumat=luat)
    ex2, r2 = sr.executa_taker(+1, 2, c, consumat=luat)
    assert [(q, p) for q, p, _r in ex2] == [(D(2), D(102))] and r2 == D(0)
    # atingerea limitei fără tranzacție nu execută; tranzacție LA preț consumă întâi coada din față
    o = sr.primeste_limita(sr.OrdinLimita(+1, D(2), D(99), 0, in_fata=D(5)), cot(0, 99, 101, 5, 5))
    assert not o.executat                                    # cotația „atinge” 99, dar nu s-a tranzacționat nimic
    assert sr.tranzactie_in_piata(o, 1, 99, 4) == 0 and o.in_fata == D(1)
    assert sr.tranzactie_in_piata(o, 2, 99, 2) == D(1) and o.stare == "parțial"
    assert sr.tranzactie_in_piata(o, 3, "98.9", 9) == D(1) and o.stare == "executat"    # prețul a trecut de noi
    # anulare întârziată: până ajunge anularea la bursă, ordinul încă se poate executa
    o = sr.primeste_limita(sr.OrdinLimita(+1, D(2), D(99), 0, anulat_la=5.0), cot(0, 99, 101, 5, 5))
    assert sr.tranzactie_in_piata(o, 4.9, "98.9", 1) == D(1)
    assert sr.tranzactie_in_piata(o, 5.0, "98.9", 9) == 0 and o.stare == "parțial" and o.ramas == D(1)


def t06_ceas_duplicate_secventa():
    import sqlite3
    import tempfile
    from pariuai import scalp_colector as sc
    d = Path(tempfile.mkdtemp())
    c = sc.Colector(d, n_piete=1)
    T = 1_797_700_000.0
    q = lambda b, a, **k: {"A": dict({"bid": b, "ask": a, "bid_size": 1.0, "ask_size": 1.0, "last": (b + a) / 2, "vol24": 1e6, "ts_server": None}, **k)}  # noqa: E731
    assert c.pas(q(100, 100.1, ts_server=T), T) == 1
    assert c.pas(q(100, 100.1, ts_server=T), T + 1) == 0                         # duplicat: nimic nou
    assert c.pas(q(100.2, 100.3, ts_server=T + 2 + 60), T + 2) == 0             # ceas decalat în viitor: respins
    assert c.pas(q(100.2, 100.3, ts_server=T + 3), T + 3) == 1
    assert c.pas(q(100.4, 100.5, ts_server=T + 1), T + 4) == 0                  # mesaj întârziat: nu rescrie trecutul
    assert c.pas(q(100.6, 100.7, ts_server=T + 200), T + 200) == 1              # reluare după întrerupere
    c.inchide()
    con = sqlite3.connect(next((d / "zi").glob("*.db")))
    assert con.execute("SELECT sec, bid FROM l1 ORDER BY sec").fetchall() == [(int(T), 100.0), (int(T) + 3, 100.2), (int(T) + 200, 100.6)]
    assert con.execute("SELECT de_la, pana_la FROM goluri").fetchall() == [(int(T) + 5, int(T) + 199)]      # golul e vizibil, nu umplut
    con.close()
    # repornire: colectorul nou nu dublează rândul aceleiași secunde
    c2 = sc.Colector(d, n_piete=1)
    c2.pas(q(100.6, 100.7, ts_server=T + 200), T + 200)
    c2.inchide()
    con = sqlite3.connect(next((d / "zi").glob("*.db")))
    assert con.execute("SELECT COUNT(*) FROM l1 WHERE sec = ?", (int(T) + 200,)).fetchone()[0] == 1
    con.close()


def _bare(n=400, samanta=7):
    import random
    r = random.Random(samanta)
    out, p = [], 100.0
    for i in range(n):
        o = p
        p *= 1 + r.gauss(0, 0.002)
        out.append((i * 60, o, max(o, p) * 1.0005, min(o, p) * 0.9995, p))
    return out


def _intentii(bare):
    """O regulă de probă care folosește numai trecutul: după 3 bare crescătoare LONG, după 3 descrescătoare SHORT."""
    out = {}
    for i in range(3, len(bare) - 1):
        sus = all(bare[k][4] > bare[k][1] for k in (i - 2, i - 1, i))
        jos = all(bare[k][4] < bare[k][1] for k in (i - 2, i - 1, i))
        if sus or jos:
            out[i] = (1 if sus else -1, D("0.004"), D("0.006"), 20)
    return out


def t07_viitorul_nu_schimba_trecutul():
    b = _bare()
    r1 = sr.redare_bare(b, _intentii(b))
    taie = 250
    b2 = b[:taie] + [(ts, o * 3, h * 3, l * 3, c * 3) for ts, o, h, l, c in b[taie:]]
    assert {k: v for k, v in _intentii(b2).items() if k < taie - 1} == {k: v for k, v in _intentii(b).items() if k < taie - 1}, "deciziile vechi rămân identice"
    r2 = sr.redare_bare(b2, _intentii(b2))
    vechi = lambda r: [(x["intrare_la"], x["iesire_la"], x["s"], x["net"]) for x in r["tranzactii"] if x["iesire_la"] < taie - 1]  # noqa: E731
    assert vechi(r1) and vechi(r1) == vechi(r2), "tranzacțiile închise înainte nu depind de ce urmează"
    assert [j for j in r1["jurnal"] if j[1] < taie - 1] == [j for j in r2["jurnal"] if j[1] < taie - 1]


def t08_stop_si_tinta_in_aceeasi_bara():
    assert sr.stop_tinta_pe_bara(+1, 100, 99, 101, (100, 101.5, 98.5, 100)) == "ambele"
    assert sr.stop_tinta_pe_bara(+1, 100, 99, 101, (100, 100.5, 98.5, 99)) == "stop"
    assert sr.stop_tinta_pe_bara(-1, 100, 101, 99, (100, 100.5, 98.5, 99)) == "țintă"
    assert sr.stop_tinta_pe_bara(-1, 100, 101, 99, (100, 100.5, 99.5, 100)) is None
    # redare: bara 2 atinge și stopul, și ținta → raportul principal socotește stopul; cealaltă limită e păstrată, cazul e numărat
    b = [(0, 100, 100.1, 99.9, 100), (60, 100, 100.2, 99.9, 100.1), (120, 100.1, 101.5, 98.5, 100), (180, 100, 100.1, 99.9, 100)]
    r = sr.redare_bare(b, {0: (1, D("0.01"), D("0.01"), 50)}, slip_pb=0, fee_in=0, fee_out=0)
    assert r["ambigue"] == 1 and len(r["tranzactii"]) == 1
    x = r["tranzactii"][0]
    assert x["cum"] == "stop (ambiguu)" and x["net"] == D("-1.00") and x["net_daca_tinta_intai"] == D("1.00"), x
    # poziția rămasă se închide la sfârșitul perioadei, la închiderea ultimei bare, nu rămâne „pe hârtie”
    b = [(0, 100, 100.1, 99.9, 100), (60, 100, 100.2, 99.9, 100.1), (120, 100.1, 100.3, 100, 100.2)]
    r = sr.redare_bare(b, {0: (1, D("0.05"), D("0.05"), 50)}, slip_pb=0, fee_in=0, fee_out=0)
    assert r["tranzactii"][0]["cum"] == "sfârșitul perioadei" and r["tranzactii"][0]["net"] == D("0.2") and r["deschisa_la_sfarsit"] is False


def t09_lectie_o_singura_data():
    import sqlite3
    import tempfile
    from pariuai import vwap_m39 as vw
    # reluarea aceleiași perioade nu dublează nicio tranzacție (lecția se scrie o singură dată) și e deterministă
    d = Path(tempfile.mkdtemp())
    con = sqlite3.connect(d / "m.db")
    con.execute("CREATE TABLE candles_1m (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts))")
    b = _bare(3 * 1440, 3)
    T0 = 20_000 * vw.ZI
    con.executemany("INSERT INTO candles_1m VALUES ('A/USD:USD',?,?,?,?,?,1)", [(T0 + i * 60_000, o, h, l, c) for i, (_t, o, h, l, c) in enumerate(b)])
    con.commit(); con.close()
    for nume in ("r1.db", "r2.db"):
        vw.pas(d / "m.db", d / nume, T0 + vw.ZI + 60_000)
        vw.pas(d / "m.db", d / nume, T0 + 3 * vw.ZI - 60_000)
    n1 = sqlite3.connect(d / "r1.db").execute("SELECT COUNT(*) FROM vwap_tranzactii").fetchone()[0]
    assert vw.pas(d / "m.db", d / "r1.db", T0 + 3 * vw.ZI - 60_000)["tranzactii_noi"] == 0
    assert sqlite3.connect(d / "r1.db").execute("SELECT COUNT(*) FROM vwap_tranzactii").fetchone()[0] == n1
    q = "SELECT carte, simbol, sens, ts_intrare, ts_iesire, round(net_usd, 6) FROM vwap_tranzactii ORDER BY id"
    assert sqlite3.connect(d / "r1.db").execute(q).fetchall() == sqlite3.connect(d / "r2.db").execute(q).fetchall()
    # candidatul nu poate schimba evaluatorul: modulul de redare nu scrie în el însuși și nu are stare globală modificabilă din intenții
    b2 = _bare(200, 5)
    i1 = _intentii(b2)
    r_a = sr.redare_bare(b2, i1)
    i1.clear()
    assert sr.redare_bare(b2, _intentii(b2))["amprenta"] == r_a["amprenta"]


def t10_reconciliere():
    # numerar: start + Σ net = final, cu taxe, finanțare, reducere parțială; nimic numărat de două ori
    start = D(10000)
    intr = [(4, 100, R5)]
    red = sr.rezultat(+1, intr, [(1, 101, R5)])                                   # reducere: 1 din 4
    assert red["cantitate_inchisa"] == D(1) and red["ramas"] == D(3)
    fin = sr.finantare_usd(+1, 400, "0.0001", 3)
    inch = sr.rezultat(+1, intr, [(1, 101, R5), (3, 102, R5)], funding_usd=fin)   # închiderea completă, cu aceeași reducere inclusă
    com_asteptat = D(400) * R5 + D(101) * R5 + D(306) * R5
    assert inch["ramas"] == D(0) and inch["comisioane"] == com_asteptat
    assert inch["brut"] == D(1) + D(6) and inch["net"] == D(7) - com_asteptat + fin
    assert start + inch["net"] == D(10000) + D(7) - com_asteptat - D("0.1200")
    # realizat + nerealizat nu se adună ca două câștiguri: partea închisă (1) + partea deschisă marcată la 102 = întregul la 102/101
    nerealizat = 3 * (D(102) - D(100))
    assert red["brut"] + nerealizat == inch["brut"]
    # comisionul de intrare al părții deschise nu e trecut în contul reducerii
    assert red["comisioane"] == D(400) * R5 / 4 + D(101) * R5
    # întoarcerea din LONG în SHORT nu se face într-o singură execuție: ieșirea nu poate depăși intrarea
    try:
        sr.rezultat(+1, [(1, 100, 0)], [(2, 100, 0)])
        raise AssertionError("ieșire mai mare decât intrarea trebuie refuzată")
    except ValueError:
        pass


def t11_pret_constant():
    b = [(i * 60, 100.0, 100.0, 100.0, 100.0) for i in range(200)]
    it = {i: (1 if i % 2 else -1, D("0.01"), D("0.01"), 5) for i in range(1, 190, 7)}
    cu_cost = sr.redare_bare(b, it, spread_pb=5)
    assert cu_cost["tranzactii"] and all(x["net"] < 0 for x in cu_cost["tranzactii"]), "preț constant + costuri pozitive = pierdere la fiecare tranzacție agresivă"
    assert all(x["net_pb"] < -15 for x in cu_cost["tranzactii"])
    fara = sr.redare_bare(b, it, fee_in=0, fee_out=0, slip_pb=0, spread_pb=0)
    assert all(x["net"] == 0 for x in fara["tranzactii"]), "execuție perfectă, fără costuri, pe preț constant = exact zero"
    # fără spread cunoscut, rezultatul e etichetat ca atare (nu „zero pe ascuns”)
    assert sr.redare_bare(b, it)["tranzactii"][0]["spread"] == "fără spread" and cu_cost["tranzactii"][0]["spread"] == "inclus"


def t12_jurnal_identic_si_fara_ordine_reale():
    b = _bare(300, 11)
    a1, a2 = sr.redare_bare(b, _intentii(b)), sr.redare_bare(list(b), dict(_intentii(b)))
    assert a1["amprenta"] == a2["amprenta"] and a1["jurnal"] == a2["jurnal"]
    assert sr.redare_bare(_bare(300, 12), _intentii(_bare(300, 12)))["amprenta"] != a1["amprenta"]
    # nicio cale spre ordine reale: modulele de cercetare nu importă broker, bursă sau rețea
    interzise = {"broker", "exchange", "wsfeed", "ccxt", "requests", "urllib", "socket", "http", "websocket", "websockets", "aiohttp", "keyring"}
    for nume in ("scalp_redare.py", "scalp_colector.py", "vwap_m39.py", "viu_m40.py"):
        arbore = ast.parse((RAD / "pariuai" / nume).read_text(encoding="utf-8"))
        for nod in ast.walk(arbore):
            mod = [a.name for a in nod.names] if isinstance(nod, ast.Import) else ([nod.module or ""] + [a.name for a in nod.names] if isinstance(nod, ast.ImportFrom) else [])
            for m in mod:
                assert m.split(".")[0] not in interzise, f"{nume} importă {m}"
        text = (RAD / "pariuai" / nume).read_text(encoding="utf-8")
        assert "LiveBroker" not in text and "create_order" not in text and "api_key" not in text, nume
    # pe durata testelor, orice încercare de a deschide o conexiune e blocată și redarea tot merge
    import socket
    vechi = socket.socket.connect

    def blocat(*_a, **_k):
        raise AssertionError("conexiune de rețea în timpul redării")
    socket.socket.connect = blocat
    try:
        assert sr.redare_bare(b, _intentii(b))["amprenta"] == a1["amprenta"]
        c1, c2 = cot(0, "99.9", "100.1", 5, 5), cot(10, "100.2", "100.4", 5, 5)
        p = sr.patru_trasee(+1, 1, c1, c2, [(1, "99.8", 3), (11, "100.5", 3)])
        assert p["fără tranzacție"]["net"] == 0
        assert p["taker/taker"]["net"] == (D("100.2") - D("100.1")) - (D("100.1") + D("100.2")) * R5
        assert p["maker/taker"]["net"] == (D("100.2") - D("99.9")) - D("99.9") * sr.MAKER_PB * sr.PB - D("100.2") * R5
        assert p["maker/maker"]["net"] == (D("100.4") - D("99.9")) - (D("99.9") + D("100.4")) * sr.MAKER_PB * sr.PB
        # dacă piața nu trece prin ordinul nostru, traseele pasive nu au tranzacție (nu PnL fictiv)
        p2 = sr.patru_trasee(+1, 1, c1, c2, [(1, "100.0", 3)])
        assert p2["maker/taker"]["motiv"] == "ordinul limită nu s-a executat" and p2["maker/taker"]["net"] == 0
    finally:
        socket.socket.connect = vechi


def main():
    teste = [t01_simetrie, t02_costuri_si_unitati, t03_spread_lipsa_zero_finantare, t04_tipuri_de_ordine, t05_adancime_si_coada,
             t06_ceas_duplicate_secventa, t07_viitorul_nu_schimba_trecutul, t08_stop_si_tinta_in_aceeasi_bara, t09_lectie_o_singura_data,
             t10_reconciliere, t11_pret_constant, t12_jurnal_identic_si_fara_ordine_reale]
    for t in teste:
        t()
    print("OK test_scalp_redare (12 teste)")


if __name__ == "__main__":
    main()
