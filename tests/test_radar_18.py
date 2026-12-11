import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""Radar 18 — vocile la intrare fără informații din viitor („Tranzacțiile din 24 h, voce cu voce”, U4).

Rândul `jurnal_ai` al barei X se scrie la decizia de după închiderea ei (X + 1 bară). La intrare se vedea deci cel mult
bara „intrare − 1 bară”. Regula veche („ultimul rând ≤ intrare”) lua, după ce se scria bara următoare, rândul barei
intrării: scris DUPĂ intrare. Verifică pe registre sintetice cu capcane:
- bara deciziei (nu cea de după intrare, nu una mai veche), cu verdictul fiecărei voci pe ea;
- intrarea din mijlocul barei fără rând vizibil: vocile din motiv, nu din rândul scris după;
- stabilitatea: ce arată panoul despre o tranzacție nu se schimbă când se scriu barele de după ea;
- controlul pe toate tranzacțiile contului (numerele din bara aleasă = cele scrise în motiv), cu abaterile exacte;
- aceeași regulă în controlul ieșirilor „schimbare direcție” din pagina pozițiilor;
- numai citire; ruta /api/tranzactii (fără chei) și insigna din panou, cu ancorele altor culoare neatinse.
Rulează: python tests/test_radar_18.py"""
import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_radar18_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
M = 60_000
T0 = 1_796_500_800_000 // H * H
NOW = T0 + 40 * H
VOCI = ("trend", "revenire", "relatii", "stiri", "maestri", "ml", "kronos", "istoric")
JURNAL = ("CREATE TABLE IF NOT EXISTS jurnal_ai (ts INTEGER, symbol TEXT, semnal REAL, consens REAL, vol24 REAL, "
          "atr_pct REAL, spread REAL, clasa_cod REAL, regim REAL, ora REAL, trend REAL, revenire REAL, relatii REAL, "
          "stiri REAL, maestri REAL, ml REAL, kronos REAL, istoric REAL, price REAL, horizon INTEGER, realized REAL, "
          "evaluated INTEGER DEFAULT 0, PRIMARY KEY (ts, symbol))")
X, Y, Z, W = "X/USD:USD", "Y/USD:USD", "Z/USD:USD", "W/USD:USD"
E_A = T0 + 30 * H + 13_000             # intrare la începutul barei 30 h: decisă pe bara 29 h
E_B = T0 + 33 * H + 25 * M             # intrare în mijlocul barei 33 h, fără rândul barei 32 h
E_C = T0 + 20 * H + 40 * M             # intrare în mijlocul barei: semnalul recalculat ≠ rândul barei 19 h


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest() if Path(p).exists() else None


def _j(st, ts, sym, semnal, **v):
    st.execute(f"INSERT INTO jurnal_ai (ts, symbol, semnal, {', '.join(VOCI)}, price) VALUES (?,?,?,{','.join('?' * 8)},?)",
               (int(ts), sym, semnal, *[v.get(k, 0.0) for k in VOCI], 100.0))


def make_store(name, capcane=True):
    st = Store(os.path.join(TMP, name))
    st.execute(JURNAL)
    c = []
    for k in range(41):   # X urcă 100 → 120, Y coboară 10 → 8, BTC urcă
        ts = T0 + k * H
        c += [(X, ts, 0, 0, 0, 100.0 + 0.5 * k, 1), (Y, ts, 0, 0, 0, 10.0 - 0.05 * k, 1),
              (Z, ts, 0, 0, 0, 50.0 + 0.2 * k, 1), ("BTC/USD:USD", ts, 0, 0, 0, 50_000.0 + 25.0 * k, 1)]
    st.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", c)
    tr = [
        # A: LONG pe X, închisă; motivul are vocile și semnalul AI ale barei 29 h
        (X, "long", 10.0, 3.0, E_A, 115.0, 110.0, None, T0 + 36 * H + M, 118.0, 30.0, "timp expirat", "simulare",
         "LONG (crește): trend +0.30, revenire -0.20, ml +0.15 | semnal AI +0.12"),
        # B: SHORT pe Y, deschisă; nicio bară vizibilă la intrare: vocile din motiv
        (Y, "short", 50.0, 2.0, E_B, 8.35, 8.70, None, None, None, None, None, "simulare",
         "SHORT (scade): trend -0.18, revenire -0.39, relatii +0.17 | semnal AI -0.40"),
        # C: LONG pe Z, închisă; intrare în mijlocul barei: semnalul scris (−0.09) ≠ rândul barei 19 h (−0.20)
        (Z, "long", 1.0, 2.0, E_C, 54.1, 53.0, None, T0 + 26 * H, 55.2, 1.1, "timp expirat", "simulare",
         "[învățare] LONG (crește): E_net -9.0 pb, cel mai bun LONG din 9 piețe | trend +0.20 | semnal AI -0.09"),
        # alt mod (nu se numără) și o intrare de după NOW (nu se vede)
        (X, "long", 1.0, 2.0, T0 + 31 * H + 13_000, 116.0, 110.0, None, None, None, None, None, "real",
         "LONG (crește): trend +0.90 | semnal AI +0.90"),
        (W, "long", 1.0, 2.0, NOW + 2 * H, 10.0, 9.0, None, None, None, None, None, "simulare", "LONG (crește): trend +0.90"),
    ]
    st.executemany("INSERT INTO trades (symbol, side, size, leverage, entry_ts, entry, stop, target, exit_ts, exit, pnl, "
                   "reason, mode, why) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", tr)
    _j(st, T0 + 26 * H, X, 0.80, trend=-0.80, revenire=0.80)                  # mai veche: nu e bara deciziei
    _j(st, T0 + 29 * H, X, 0.12, trend=0.30, revenire=-0.20, ml=0.15)          # bara deciziei lui A
    _j(st, T0 + 19 * H, Z, -0.20, trend=0.20)                                  # bara lui C (semnalul recalculat diferă)
    if capcane:
        add_capcane(st)
    return st


def add_capcane(st):
    """Rândurile scrise DUPĂ intrări (bara intrării se scrie la sfârșitul ei): regula veche le lua."""
    _j(st, T0 + 30 * H, X, -0.70, trend=-0.90, revenire=0.60, ml=-0.50, maestri=0.40)
    _j(st, T0 + 33 * H, Y, 0.55, trend=0.70, revenire=0.20, relatii=-0.60)
    _j(st, T0 + 20 * H, Z, -0.09, trend=0.20)                                  # ar „potrivi” motivul lui C: e din viitor


def test_bara_deciziei(st):
    from pariuai import radar_tranzactii as rt
    T = rt.tranzactii_azi(st, "simulare", now_ms=NOW, preturi={Y: 8.0})
    R = {r["simbol"]: r for r in T["randuri"]}
    assert set(R) == {X, Y, Z}, list(R)
    a, b = R[X], R[Y]
    assert a["voci_sursa"] == "jurnal_ai" and a["bara_decizie"] == T0 + 29 * H, (a["voci_sursa"], a["bara_decizie"])
    va = {v["k"]: v for v in a["voci"]}
    assert va["trend"]["semnal"] == 0.30 and va["revenire"]["semnal"] == -0.20 and va["ml"]["semnal"] == 0.15, va
    assert "maestri" not in va                                     # vocea apărută abia în rândul de după intrare
    assert va["ansamblu"]["semnal"] == 0.12 and va["ansamblu"]["verdict"] == "corect"
    assert va["trend"]["verdict"] == "corect" and va["revenire"]["verdict"] == "gresit" and va["ml"]["verdict"] == "corect"
    assert b["voci_sursa"] == "motiv" and b["bara_decizie"] is None, (b["voci_sursa"], b["bara_decizie"])
    vb = {v["k"]: v for v in b["voci"]}
    assert vb["trend"]["semnal"] == -0.18 and vb["relatii"]["semnal"] == 0.17 and vb["ansamblu"]["semnal"] == -0.40, vb
    assert vb["trend"]["verdict"] == "corect" and vb["relatii"]["verdict"] == "gresit"
    Zr = T["rezumat"]["voci"]
    assert Zr["trend"]["corect"] == 3 and Zr["trend"]["judecate"] == 3, Zr["trend"]
    assert Zr["revenire"]["corect"] == 1 and Zr["revenire"]["judecate"] == 2, Zr["revenire"]
    ok("bara deciziei = intrare − 1 bară: vocile și semnalul AI ale barei 29 h (nu ale barei 30 h, scrisă după intrare, "
       "nici ale celei mai vechi); intrarea din mijlocul barei fără rând vizibil ia vocile din motiv")


def test_stabil():
    """Ce arată panoul despre A la o oră după intrare (bara 30 h încă nescrisă) = ce arată după ce se scrie."""
    from pariuai import radar_tranzactii as rt
    st = make_store("stabil.db", capcane=False)
    t1 = rt.tranzactii_azi(st, "simulare", now_ms=E_A + 20 * M, preturi={X: 116.0})
    add_capcane(st)
    t2 = rt.tranzactii_azi(st, "simulare", now_ms=E_A + 20 * M, preturi={X: 116.0})
    a1 = {r["simbol"]: r for r in t1["randuri"]}[X]
    a2 = {r["simbol"]: r for r in t2["randuri"]}[X]
    assert a1["bara_decizie"] == a2["bara_decizie"] == T0 + 29 * H
    assert [(v["k"], v["semnal"]) for v in a1["voci"]] == [(v["k"], v["semnal"]) for v in a2["voci"]], (a1["voci"], a2["voci"])
    ok("stabil în timp: vocile unei tranzacții nu se rescriu când apar barele de după ea")


def test_control(st):
    from pariuai import radar_tranzactii as rt
    C = rt.control_intrari(st, "simulare", NOW)
    assert C["tranzactii"] == 3 and C["cu_rand"] == 2 and C["din_motiv"] == 1, C   # fără „real” și fără cea de după NOW
    assert C["dupa_intrare_excluse"] == 3, C                     # rândurile 30 h (X), 33 h (Y) și 20 h (Z)
    # A: trend, revenire, ml = 3/3 + semnal 1/1; C: trend 1/1, semnal −0.09 ≠ −0.20
    assert (C["voci_n"], C["voci_egale"], C["semnal_n"], C["semnal_egal"]) == (4, 4, 2, 1), C
    assert len(C["abateri"]) == 1, C["abateri"]
    ab = C["abateri"][0]
    assert ab["simbol"] == Z and ab["bara"] == T0 + 19 * H and ab["mijlocul_barei"] is True, ab
    assert ab["dif"] == ["semnal AI -0.09 → -0.20"], ab["dif"]
    T = rt.tranzactii_azi(st, "simulare", now_ms=NOW)
    assert T["control"]["voci_egale"] == 4 and T["control"]["tranzactii"] == 3
    ok("controlul pe toate tranzacțiile contului: voci = motivul 4/4, semnal AI 1/2, 3 rânduri de după intrare excluse; "
       "singura abatere e intrarea din mijlocul barei, prinsă exact")


def test_pozitii_directie():
    """Aceeași regulă în controlul ieșirilor „schimbare direcție” (radar_pozitii.regula_iesiri)."""
    from pariuai import radar_pozitii
    st = Store(os.path.join(TMP, "poz.db"))
    st.execute(JURNAL)
    t4, D = T0, 86_400_000
    tr = [("P1/USD:USD", "long", t4, 100.0, 98.0, t4 + 5 * H + 5 * M, 99.5, "schimbare direcție", "LONG (crește)"),
          ("P2/USD:USD", "long", t4 + D, 100.0, 98.0, t4 + D + 5 * H + 5 * M, 99.5, "schimbare direcție", "LONG (crește)")]
    st.executemany("INSERT INTO trades (symbol, side, size, leverage, entry_ts, entry, stop, target, exit_ts, exit, pnl, "
                   "reason, mode, why) VALUES (?,?,1,3,?,?,?,NULL,?,?,0,?,'simulare',?)", tr)
    _j(st, t4 + 4 * H, "P1/USD:USD", -0.30)        # bara pe care s-a decis ieșirea: explică (−0,30 < −0,21)
    _j(st, t4 + 5 * H, "P1/USD:USD", 0.50)         # scrisă la 6 h, după ieșire: capcană
    _j(st, t4 + D + 4 * H, "P2/USD:USD", -0.10)    # nu explică
    _j(st, t4 + D + 5 * H, "P2/USD:USD", -0.90)    # capcană: ar „explica” din viitor
    C = radar_pozitii.regula_iesiri(st, "simulare", {"prag_semnal": 0.35}, H, t4 + 3 * D)
    assert C["pe_motiv"]["schimbare direcție"] == {"n": 2, "explicate": 1}, C["pe_motiv"]
    assert [x["simbol"] for x in C["exceptii"]] == ["P2/USD:USD"], C["exceptii"]
    ok("pagina pozițiilor: ieșirea „schimbare direcție” se verifică pe bara văzută la ieșire, nu pe cea scrisă după")


def test_doar_citire(st):
    from pariuai import radar_tranzactii as rt
    st.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    p = Path(st.path)
    h0 = (sha(p), sha(str(p) + "-wal"))
    rt.tranzactii_azi(st, "simulare", now_ms=NOW)
    rt.control_intrari(st, "simulare", NOW)
    assert (sha(p), sha(str(p) + "-wal")) == h0
    ok("numai citire: baza rămâne identică octet cu octet")


def test_web_si_panou(st):
    from pariuai.web import create_app

    class E:
        pass
    e = E()
    e.store = st
    e.broker = E()
    e.broker.mode = "simulare"
    e.broker.positions = {}
    e.prices = {Y: 8.0}
    e.bar_ms = H
    e.s = {"mod": "simulare", "prag_semnal": 0.35, "kraken_api_key": "NU-SE-CITESTE", "kraken_api_secret": "NU-SE-CITESTE"}
    app = create_app(e)
    routes = {r.path: r for r in app.routes if hasattr(r, "path")}
    for r in ("/api/tranzactii", "/api/pozitii", "/api/ceo", "/api/companie", "/api/radar"):
        assert r in routes, r
    body = routes["/api/tranzactii"].endpoint().body
    assert "NU-SE-CITESTE" not in body.decode("utf-8")
    d = json.loads(body)
    # ruta citește la ora reală: intră și W (intrarea „de după NOW” a datelor sintetice), fără rând, din motiv
    assert d["control"]["tranzactii"] == 4 and d["control"]["din_motiv"] == 2 and d["control"]["dupa_intrare_excluse"] == 3, d.get("control")
    html = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    for a in ('id="trzVer"', 'id="trzD"', "function trzVer(T)", "function trzVerT(refresh)", "trzVer(T);",
              "bara deciziei ${hh(r.bara_decizie)}", "#trzD{", 'id="tTrz"', 'id="trzFoot"', "function renderTrz"):
        assert a in html, a
    assert html.index('id="tTrz"') < html.index('id="trzVer"') < html.index('id="trzFoot"') < html.index('id="trzD"')
    for a in ('id="secPoz"', 'id="pgVer"', 'id="secCeo"', 'id="secAcad"', 'id="lnVer"', 'id="secComp"', 'id="secGen"',
              'id="tLab"', 'id="secMiscari"', 'id="detaliu"', 'id="secRetea"', 'id="tPoz"', 'id="secTrz"',
              "setInterval(loadProb"):
        assert a in html, a
    ok("ruta /api/tranzactii are controlul (fără chei); insigna controlului (sub tabel, lângă legendă; antetul nu crește) și abaterile; "
       "ancorele altor culoare rămân")


if __name__ == "__main__":
    print("Radar 18 — vocile la intrare fără informații din viitor")
    try:
        st = make_store("r18.db")
        test_bara_deciziei(st)
        test_stabil()
        test_control(st)
        test_pozitii_directie()
        test_doar_citire(st)
        test_web_si_panou(st)
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"Toate cele {len(PASSED)} verificări au trecut.")
