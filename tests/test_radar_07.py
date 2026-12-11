import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""Radar 07 — M11 (mandatul „Generația următoare”): generațiile care concurează, în panou.

Fiecare candidat (umbrele: rangul AI, ponderile pe context, rețeaua orară), fiecare voce și comparatorii simpli și aleatori
sunt puși în ACEEAȘI regulă (primele K / ultimele K piețe tranzacționabile pe bară, net după costul real și funding), față
de generația existentă (ansamblul) și față de aleator, cu cifrele mandatului.

Pe codul vechi pică: `pariuai.radar_generatii` și `/api/generatii` nu există; panoul nu compara generațiile deloc.
Rulează: python tests/test_radar_07.py"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np

TMP = tempfile.mkdtemp(prefix="pariuai_radar07_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
T0 = 1_796_385_600_000          # o oră fixă (UTC), multiplu de 6 h
NB = 36                         # bare cu prețuri; prezicerile merg până la ultima, dar ultimele 6 nu se pot verifica
LICHIDE = [f"L{i}/USD:USD" for i in range(12)]
NELICHIDE = [f"N{i}/USD:USD" for i in range(3)]


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def preturi(seed=7):
    rng = np.random.RandomState(seed)
    px = {}
    for s in LICHIDE + NELICHIDE:
        r = rng.normal(0, 0.006, NB)
        px[s] = 100.0 * np.exp(np.cumsum(r))
    return px


def make_store(nume="g07.db", px=None):
    from pariuai import neuronal
    st = Store(os.path.join(TMP, nume))
    st.conn.executescript(neuronal.SCHEMA)
    px = px or preturi()
    rng = np.random.RandomState(11)
    ir, cd, pr, nn = [], [], [], []
    for b in range(NB):
        t = T0 + b * H
        for s in LICHIDE + NELICHIDE:
            liq = s.startswith("L")
            ir.append((t, s, px[s][b], px[s][b], 0.002 if liq else 0.02, 0.00005, 0.0, 1e6 if liq else 1e3))
            cd.append((s, t, px[s][b], px[s][b], px[s][b], px[s][b], 1.0))
            viit = (px[s][b + 6] / px[s][b] - 1.0) if b + 6 < NB else 0.0      # oracolul testului (numai pentru scoruri)
            pr.append((t, s, "ansamblu", 6, float(rng.normal()), 0.0, px[s][b], None, 0))
            pr.append((t, s, "ansamblu_rang", 6, viit, 0.0, px[s][b], None, 0))     # candidatul care vede viitorul
            pr.append((t, s, "stiri", 6, 0.0, 0.0, px[s][b], None, 0))              # o voce care tace
            nn.append((t, s, -viit, None))                                          # rețeaua inversată
    st.executemany("INSERT INTO inregistrari VALUES (?,?,?,?,?,?,?,?)", ir)
    st.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", cd)
    st.executemany("INSERT INTO predictions (ts, symbol, voice, horizon, signal, expected, price, realized, evaluated) "
                   "VALUES (?,?,?,?,?,?,?,?,?)", pr)
    st.executemany("INSERT INTO neuronal_pred VALUES (?,?,?,?)", nn)
    st.executemany("INSERT INTO neuronal_istoric VALUES (?,?,?,?,?,?,?,?,?,?)",
                   [(T0 + (NB - 1) * H, 4, 9, 0, 0.08, 0.02, 500, 0.51, 12345, 7.5)])
    st.executemany("INSERT INTO models (version, ts, status, n_rows) VALUES (?,?,?,?)", [(1, T0 // 1000 + 600, "campion", 777)])
    st.executemany("INSERT INTO log VALUES (?,?,?)", [(T0 // 1000, "info", "Antrenez creierul pe tot istoricul")])
    return st, px


def test_cifrele_mandatului():
    from pariuai import radar_generatii as G
    st, _ = make_store()
    r = G.raport(st, now_ms=T0 + NB * H, ore=NB + 2, repetari=300)
    assert r["exista"], r
    assert r["bare"] == NB - 6, r["bare"]                       # ultimele 6 bare nu au încă bara de la +6 h
    roluri = {x["rol"] for x in r["randuri"]}
    assert {"existenta", "candidat", "expert", "simplu", "aleator"} <= roluri, roluri
    ex = next(x for x in r["randuri"] if x["rol"] == "existenta")
    for camp in ("pb", "ic95", "percentila", "ic", "long_nimerit_pct", "short_nimerit_pct", "pe_zi", "cost_pb",
                 "cumulat_pct", "scadere_max_pct", "t", "antrenare_s", "aleator_lo", "aleator_hi"):
        assert camp in ex, camp
    assert ex["n"] == 2 * G.K * (NB - 6), ex["n"]              # 5 LONG + 5 SHORT pe fiecare bară verificată
    assert ex["antrenare_s"] == 600 and r["antrenare"]["creier_randuri"] == 777
    assert 0 <= ex["percentila"] <= 100
    ok("fiecare rând are cifrele mandatului (net, ±95%, percentila, IC, LONG/SHORT, frecvența, cost, cumulat, scădere, t, antrenare)")


def test_verdict_fata_de_existenta_si_aleator():
    from pariuai import radar_generatii as G
    st, _ = make_store("g07b.db")
    r = G.raport(st, now_ms=T0 + NB * H, ore=NB + 2, repetari=300)
    R = {x["cheie"]: x for x in r["randuri"]}
    bun, rau = R["ansamblu_rang"], R["retea"]
    assert bun["long_nimerit_pct"] > 75 and bun["short_nimerit_pct"] > 75 and bun["bare_plus_pct"] == 100.0, bun
    assert bun["fata_de_existenta"]["semn"] == 1 and bun["percentila"] >= 97.5 and bun["verdict"] == "mai bun", bun
    assert rau["fata_de_existenta"]["semn"] == -1 and rau["verdict"] == "mai slab", rau
    assert rau["ic"] < -0.9 and bun["ic"] > 0.9
    assert R["retea"]["antrenare_s"] == 7.5 and R["retea"]["ic_validare"] == 0.08
    assert R["stiri"]["n"] == 0                                 # o voce care tace nu alege piețe
    assert R["toate_long"].get("percentila") is None            # toate LONG = exact extragerea aleatoare
    assert r["cel_mai_bun"]["cheie"] == "ansamblu_rang"
    assert R["ansamblu_context"]["n"] == 0 and "stare" in R["ansamblu_context"]
    ok("candidatul care nimerește = „mai bun” (față de existentă și peste 97,5% din aleator), cel inversat = „mai slab”")


def test_netul_calculat_de_mana():
    """2 piețe, o bară: A 100 → 101 (LONG), B 100 → 98 (SHORT); spread 0,2%, funding 0,01%/h.
    cost = 2×5 + 2×3 + (0,2% + 0,2%)/2 = 36 pb; funding LONG = −6 pb pe 6 h.
    LONG A: +100 − 36 − 6 = 58 pb; SHORT B: +200 − 36 + 6 = 170 pb; media 114 pb."""
    from pariuai import radar_generatii as G
    st = Store(os.path.join(TMP, "g07c.db"))
    t1 = T0 + 6 * H
    st.executemany("INSERT INTO inregistrari VALUES (?,?,?,?,?,?,?,?)",
                   [(T0, "A/USD:USD", 100.0, 100.0, 0.002, 0.0001, 0, 1e6), (T0, "B/USD:USD", 100.0, 100.0, 0.002, 0.0001, 0, 1e6),
                    (t1, "A/USD:USD", 101.0, 101.0, 0.002, 0.0001, 0, 1e6), (t1, "B/USD:USD", 98.0, 98.0, 0.002, 0.0001, 0, 1e6)])
    st.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)",
                   [("A/USD:USD", T0, 100, 100, 100, 100, 1), ("B/USD:USD", T0, 100, 100, 100, 100, 1),
                    ("A/USD:USD", t1, 101, 101, 101, 101, 1), ("B/USD:USD", t1, 98, 98, 98, 98, 1)])
    st.executemany("INSERT INTO predictions (ts, symbol, voice, horizon, signal) VALUES (?,?,?,?,?)",
                   [(T0, "A/USD:USD", "ansamblu", 6, 0.5), (T0, "B/USD:USD", "ansamblu", 6, -0.5)])
    r = G.raport(st, now_ms=t1 + H, ore=10, repetari=50)
    ex = next(x for x in r["randuri"] if x["rol"] == "existenta")
    assert ex["n"] == 2 and abs(ex["long_pb"] - 58.0) < 1e-6 and abs(ex["short_pb"] - 170.0) < 1e-6, ex
    assert abs(ex["pb"] - 114.0) < 1e-6 and abs(ex["cost_pb"] - 36.0) < 1e-6, ex
    # cumulat: o singură bară, netul mediu / 6 cohorte = 19 pb = 0,19% din capital
    assert abs(ex["cumulat_pct"] - 0.19) < 1e-6 and ex["scadere_max_pct"] == 0.0, ex
    ok("netul pe tranzacție, costul și câștigul cumulat ies exact ca socotiți de mână (58 / 170 / 114 pb, 0,19%)")


def test_fara_informatii_din_viitor():
    """Impulsul de la bara b folosește doar prețurile de până la b; ultimele 6 bare nu intră până nu există bara de la +6 h."""
    from pariuai import radar_generatii as G
    px = preturi()
    st, _ = make_store("g07d.db", px)
    b0, _ = G._baza(st, T0)
    px2 = {s: v.copy() for s, v in px.items()}
    for s in px2:
        px2[s][20:] *= np.linspace(0.7, 1.3, NB - 20)               # schimbăm doar viitorul de după bara 19
    st2, _ = make_store("g07e.db", px2)
    b2, _ = G._baza(st2, T0)
    t19 = T0 + 19 * H
    a = b0[b0["ts"] == t19].set_index("symbol")["impuls6"]
    b = b2[b2["ts"] == t19].set_index("symbol")["impuls6"]
    assert len(a) == len(LICHIDE) and np.allclose(a.sort_index().to_numpy(), b.sort_index().to_numpy()), (a, b)
    assert int(b0["ts"].max()) == T0 + (NB - 7) * H              # ultima bară verificabilă: cea de la −6 h
    assert set(b0["symbol"]) == set(LICHIDE)                      # piețele nelichide nu intră
    ok("fără informații din viitor: impulsul nu se schimbă când se schimbă viitorul; barele fără +6 h nu intră")


def test_panoul():
    web = (APP / "pariuai" / "web.py").read_text(encoding="utf-8")
    html = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    assert '"/api/generatii"' in web and "radar_generatii.raport" in web
    assert 'id="secGen"' in html and 'id="tGenB"' in html and "function renderGen" in html
    assert "loadGeneratii(); setInterval(loadGeneratii, 300000);" in html
    for t in ("Față de existentă", "Percentila", "Scădere max", "Antrenare", "Verdict"):
        assert t in html, t
    # pachetul [ȘTIRI] (stiri_gata/rularea11) se aplică în continuare: ancorele lui există o singură dată
    import re
    assert html.count('      <div id="news" class="news"></div>\n    </div>\n  </section>\n') == 1
    assert html.count("// ---------- setări ----------") == 1 and html.count("setInterval(loadProb, 300000);") == 1
    assert re.search(r"^loadState\(\); loadRadar\(\);[^\n]*$", html, re.M)
    ok("panoul: /api/generatii, secțiunea „Generațiile care concurează” și ancorele [ȘTIRI] neatinse")


if __name__ == "__main__":
    try:
        test_cifrele_mandatului()
        test_verdict_fata_de_existenta_si_aleator()
        test_netul_calculat_de_mana()
        test_fara_informatii_din_viitor()
        test_panoul()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"\nRadar 07: {len(PASSED)}/5 verificări trecute.")
