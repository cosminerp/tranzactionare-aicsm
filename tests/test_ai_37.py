import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

"""[AI] M4 (mandatul 08 §1): registrul greșelilor mature din „Cine urmează?”.

Pe o bază sintetică cu adevăr cunoscut: fiecare afirmație primește clasa corectă (corect, mișcare consumată în prima oră,
cost peste avantaj, direcție inversă, orizont greșit, fără mișcare), știrea republicată e marcată, abținerea e judecată
pe urmarea sursei după cost, sumele sunt contrafactuale (pierderile înregistrate rămân 0), fotografia ajunge în `uf_puls`
și în `urmeaza.sumar`, iar coordonatorul apelează registrul după „Cine urmează?”. Pe codul vechi modulul nu există."""
import json
import os
import sqlite3
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_sys.path.insert(0, ROOT)

H = 3_600_000
T0 = 1_796_000_400_000  # o bară oarecare, aliniată la oră


def _baza(path):
    from pariuai.company import urmeaza
    con = sqlite3.connect(path)
    con.executescript(urmeaza.SCHEMA)
    con.execute("CREATE TABLE IF NOT EXISTS news (id TEXT PRIMARY KEY, ts INTEGER, title TEXT, source TEXT, url TEXT, symbols TEXT, "
                "sentiment REAL, category TEXT, importance REAL, avail_ts INTEGER, received_ts INTEGER)")
    con.execute("CREATE TABLE IF NOT EXISTS inregistrari (ts INTEGER, symbol TEXT, last REAL, mark REAL, spread REAL, funding REAL, "
                "oi REAL, vol24 REAL, PRIMARY KEY (ts, symbol))")
    return con


def _eveniment(con, k, ts, sursa, sens, afis, stiri=None, abt=0):
    eid = f"{ts}:{sursa}:{sens}:{k}"
    con.execute("INSERT INTO uf_evenimente VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (eid, ts, ts + H, sursa, sens, 3.0, 100.0, 0.0, 100.0, ts + 2 * H, "replay", "rel-x", 10, 9, 0, 0,
                 json.dumps(afis), abt, None, json.dumps(stiri or []), ""))
    return eid


def _rez(con, eid, tinta, h, clasa, prima, r_pb):
    con.execute("INSERT INTO uf_prognoze VALUES (?,?,?,?,?,?,?,?,?)", (eid, tinta, h, 0.5, 0.3, 0.2, 50.0, 1.0, 1))
    con.execute("INSERT INTO uf_rezultate VALUES (?,?,?,?,?,?,?)", (eid, tinta, h, clasa, prima, r_pb, T0 + 30 * H))


def _scenariu(path):
    con = _baza(path)
    for s in ("A/USD:USD", "B/USD:USD", "C/USD:USD", "D/USD:USD", "E/USD:USD", "F/USD:USD"):
        con.execute("INSERT INTO inregistrari VALUES (?,?,?,?,?,?,?,?)", (T0 - H, s, 1.0, 1.0, 0.0004, 0.0, 0.0, 1e6))
    af = lambda t, h, d: {"tinta": t, "h": h, "directie": d, "p": 0.5, "obisnuit": 0.3, "abatere": 0.2, "prag_pb": 50.0}
    # 1) corect: LONG anunțat la 3 h, atins în ora 2, +120 pb (cost 16 + 4 = 20 pb) -> net +100
    e1 = _eveniment(con, 1, T0, "S/USD:USD", 1, [af("A/USD:USD", 3, 1)])
    _rez(con, e1, "A/USD:USD", 3, 1, 2, 120.0)
    # 2) mișcare consumată: LONG la 3 h, atins în PRIMA oră
    e2 = _eveniment(con, 2, T0 + 24 * H, "S/USD:USD", 1, [af("B/USD:USD", 3, 1)])
    _rez(con, e2, "B/USD:USD", 3, 1, 1, 80.0)
    # 3) cost peste avantaj: SHORT la 6 h, atins în ora 3, dar la termen doar −10 pb (net 10 − 20 = −10)
    e3 = _eveniment(con, 3, T0 + 48 * H, "S/USD:USD", -1, [af("C/USD:USD", 6, -1)])
    _rez(con, e3, "C/USD:USD", 6, 2, 3, -10.0)
    # 4) direcție inversă: LONG la 1 h, a atins pragul în jos
    e4 = _eveniment(con, 4, T0 + 72 * H, "S/USD:USD", 1, [af("D/USD:USD", 1, 1)])
    _rez(con, e4, "D/USD:USD", 1, 2, 1, -90.0)
    # 5) orizont greșit: LONG la 1 h fără mișcare, dar la 6 h a atins pragul în sus
    e5 = _eveniment(con, 5, T0 + 96 * H, "S/USD:USD", 1, [af("E/USD:USD", 1, 1)])
    _rez(con, e5, "E/USD:USD", 1, 0, 0, 5.0)
    _rez(con, e5, "E/USD:USD", 6, 1, 4, 150.0)
    # 6) fără mișcare la niciun orizont, iar declanșatorul avea o știre veche (republicată)
    st = [{"id": "n2", "primit_la": T0 + 120 * H, "titlu": "Exchange lists token F", "preluari": 1}]
    con.execute("INSERT INTO news VALUES (?,?,?,?,?,?,?,?,?,?,?)", ("n1", T0 + 100 * H, "Exchange lists token F", "x", "", "F/USD:USD", 0, "", 1,
                                                                    T0 + 100 * H, T0 + 100 * H))
    e6 = _eveniment(con, 6, T0 + 120 * H, "S/USD:USD", -1, [af("F/USD:USD", 3, -1)], stiri=st)
    _rez(con, e6, "F/USD:USD", 3, 0, 0, 2.0)
    # 7) abținere: sursa a urcat; ținta A a urmat +100 pb la 1 h (ratată), B a căzut −50 pb (evitată)
    e7 = _eveniment(con, 7, T0 + 144 * H, "S/USD:USD", 1, [], abt=1)
    _rez(con, e7, "A/USD:USD", 1, 1, 1, 100.0)
    _rez(con, e7, "B/USD:USD", 1, 2, 1, -50.0)
    # 8) o afirmație încă nematură nu intră
    _eveniment(con, 8, T0 + 150 * H, "S/USD:USD", 1, [af("A/USD:USD", 6, 1)])
    con.commit()
    return con


def test_clase_prioritate_abtinere_si_fotografie():
    from pariuai.company import registru_erori as R
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        path = os.path.join(d, "m.db")
        con = _scenariu(path)
        acum = T0 + 160 * H
        m = R.afirmatii(con, acum)
        cl = dict(zip(m["tinta"], m["clasa_eroare"]))
        assert cl == {"A/USD:USD": "corect", "B/USD:USD": "miscare_consumata", "C/USD:USD": "cost_peste_avantaj",
                      "D/USD:USD": "directie_inversa", "E/USD:USD": "orizont_gresit", "F/USD:USD": "fara_miscare"}, cl
        net = dict(zip(m["tinta"], m["net_pb"].round(1)))
        assert net["A/USD:USD"] == 100.0 and net["C/USD:USD"] == -10.0, net
        rep = dict(zip(m["tinta"], m["stire_republicata"]))
        assert rep["F/USD:USD"] and not rep["A/USD:USD"], rep
        r = R.registru(con, acum)
        assert r["afirmatii"] == 6 and r["acoperire"]["mature_utile"] == 6, r
        assert r["pierderi_inregistrate_usd"] == 0.0 and "contrafactuale" in r["sume"]
        assert r["clase"]["directie_inversa"]["n"] == 1 and r["clase"]["stire_republicata"]["n"] == 1
        # 1.000 USD noțional: +100 pb = +10 USD contrafactual
        assert abs(r["clase"]["corect"]["usd_contrafactual"] - 10.0) < 1e-6, r["clase"]["corect"]
        assert "corect" not in r["prioritate"] and r["prioritate"][0] == "directie_inversa", r["prioritate"]
        ab = r["abtineri"]
        assert ab["evenimente"] == 1 and ab["h1"]["ratate"] == 1 and ab["h1"]["evitate"] == 1, ab
        assert abs(ab["h1"]["usd_ratat"] - 8.0) < 1e-6 and abs(ab["h1"]["usd_evitat"] - 7.0) < 1e-6, ab
        # fotografia: o singură cheie în uf_puls, citită și de sumar (ca în /api/urmeaza)
        R.pas(con, acum, acum + 1000)
        R.pas(con, acum, acum + 2000)
        n = con.execute("SELECT COUNT(*) FROM uf_puls WHERE cheie = 'registru_erori'").fetchone()[0]
        assert n == 1
        assert R.citeste(con)["afirmatii"] == 6
        con.close()
        from pariuai.company import urmeaza
        s = urmeaza.sumar(path, acum_ms=acum)
        assert s["registru_erori"]["versiune"] == "erori-1" and s["registru_erori"]["afirmatii"] == 6


def test_fara_date_si_fara_viitor():
    from pariuai.company import registru_erori as R
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        path = os.path.join(d, "m.db")
        con = _scenariu(path)
        # la momentul primei emiteri, rezultatul nu e încă scris în fereastră? Afirmațiile emise după `acum` nu intră.
        r = R.registru(con, T0 + 30 * H)
        assert r["afirmatii"] == 2, r["afirmatii"]   # numai e1 și e2 erau emise
        gol = sqlite3.connect(":memory:")
        r0 = R.registru(gol, T0)
        assert r0["afirmatii"] == 0 and r0["pierderi_inregistrate_usd"] == 0.0
        con.close()


def test_coordonatorul_apeleaza_registrul():
    src = open(os.path.join(ROOT, "pariuai", "company", "coordinator.py"), encoding="utf-8").read()
    i_u, i_r = src.find("urmeaza.pas(con, acum, emis"), src.find("registru_erori.pas(con, acum, emis)")
    assert i_u > 0 and i_r > i_u, "registrul greșelilor trebuie apelat după „Cine urmează?”"
    assert "eroare_registru_erori" in src



def test_intrarea_reala_coordinator_pas():
    """Mandatul 09 §A (sesiunea principală): registrul rulează prin intrarea REALĂ `coordinator.pas` (nu doar prin text-sursă):
    schema magazinului + a academiei, apoi un pas al coordonatorului → fotografia `registru_erori` în `uf_puls`, fără
    eroarea `eroare_registru_erori`; un al doilea pas lasă o singură fotografie (fără dubluri la repornire)."""
    import time
    import pandas as pd
    from pariuai.store import Store
    from pariuai.company import academy as A, coordinator as C
    d = tempfile.mkdtemp()
    p = os.path.join(d, "m.db")
    try:
        Store(p)
        con = sqlite3.connect(p)
        con.executescript(A.SCHEMA)
        E = pd.DataFrame(columns=["ts", "symbol", "h", "net_long_pb", "net_short_pb"])
        acum = int(time.time() * 1000)
        C.pas(con, E, acum, acum)
        C.pas(con, E, acum + 1000, acum + 1000)
        f = con.execute("SELECT valoare FROM uf_puls WHERE cheie = 'registru_erori'").fetchall()
        assert len(f) == 1, f
        assert json.loads(f[0][0])["versiune"] == "erori-1"
        assert con.execute("SELECT COUNT(*) FROM acad_puls WHERE cheie = 'eroare_registru_erori'").fetchone()[0] == 0
        con.close()
    finally:
        import shutil
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    test_clase_prioritate_abtinere_si_fotografie()
    test_fara_date_si_fara_viitor()
    test_coordonatorul_apeleaza_registrul()
    test_intrarea_reala_coordinator_pas()
    print("test_ai_37: OK (4 verificări)")
