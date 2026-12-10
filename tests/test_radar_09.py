import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""Radar 09 — brațele M8 (conturi conduse de rețele) în clasamentul laboratorului din panou.

Pe codul vechi pică: grupul „M8” nu avea nume și ajungea la sfârșitul tabelului, fără control (CONTROL nu avea „M8”),
deci rețelele nu se comparau cu nimic; iar dacă s-ar fi comparat pe grup, D2 aleator (tranzacții din 8.12) ar fi intrat
cu toată istoria lui. Acum fiecare braț M8 are perechea lui din `laborator.M8_PERECHI` (control aleator + comparator simplu),
iar diferența se ia numai pe tranzacțiile deschise de la prima rebalansare a brațului (`m8_de_la`).
Rulează: python tests/test_radar_09.py"""
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_radar09_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
T0 = 1_796_385_600_000            # prima rebalansare M8 (multiplu de 6 h, UTC)
NOW = T0 + 48 * H


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _serie(strategie, pb, n=12, de_la=T0, mijloc_pb=None, durata_h=6):
    """n tranzacții deschise de la `de_la`, în 4 blocuri de 6 h, cu pb ± 4 (media exact pb)."""
    tr, mj = [], []
    for k in range(n):
        t0 = de_la + (k // 3) * 6 * H + (k % 3) * H
        t1 = t0 + durata_h * H
        r = (pb + (4 if k % 2 else -4)) / 1e4
        tr.append((strategie, "X/USD:USD", 1 if k % 2 else -1, t0, t1, r, r * 1000, "rebalansare"))
        if mijloc_pb is not None:
            mj.append((strategie, "X/USD:USD", 1, t0, t1, 1000.0, r * 1000, (mijloc_pb + (4 if k % 2 else -4)) / 10, "rebalansare"))
    return tr, mj


def make_store(nume="r09.db"):
    from pariuai.laborator import Laborator
    st = Store(os.path.join(TMP, nume))
    Laborator(st)  # tabelele laboratorului
    tr, mj = [], []
    for args in (("exp_d2_aleator", -500.0, 10, T0 - 40 * H),   # istoria veche a controlului D2: NU intră în M8
                 ("exp_d2_aleator", -20.0, 12, T0),             # aceeași perioadă cu M8
                 ("exp_d2_b04_rez", 0.0, 12, T0),
                 ("exp_d2_rang_ai", -100.0, 12, T0 - 40 * H),   # D2 obișnuit: față de controlul grupului, toată istoria
                 ("exp_m8_retea_ora", 10.0, 12, T0)):
        a, b = _serie(*args)
        tr += a; mj += b
    # rețeaua la minut: tranzacții de 1 h, cu umbra la mijloc pentru ea și pentru controlul ei
    for sid, pb, pm in (("exp_m8_retea_minut", 15.0, 12.0), ("exp_m8_aleator_1h", -5.0, -8.0), ("exp_m8_b04_1h", 25.0, 30.0)):
        a, b = _serie(sid, pb, 12, T0, mijloc_pb=pm, durata_h=1)
        tr += a; mj += b
    st.executemany("INSERT INTO lab_tranzactii VALUES (?,?,?,?,?,?,?,?)", tr)
    st.executemany("INSERT INTO lab_mijloc VALUES (?,?,?,?,?,?,?,?,?)", mj)
    return st


STRATEGII = [{"id": "exp_d2_rang_ai", "nume": "D2: rangul AI (semnal_rang)"},
             {"id": "exp_d2_aleator", "nume": "D2 control aleator (seed 20261207)"},
             {"id": "exp_d2_b04_rez", "nume": "D2: B04 rezidual"},
             {"id": "exp_m8_retea_ora", "nume": "M8: rețeaua orară (prezice 6 h față de piață), 2 LONG + 2 SHORT la 00/06/12/18 UTC"},
             {"id": "exp_m8_retea_minut", "nume": "M8: rețeaua la minut (prezice 60 min), 2 LONG + 2 SHORT"},
             {"id": "exp_m8_aleator_1h", "nume": "M8 control aleator: aceleași piețe și ore ca rețeaua la minut"},
             {"id": "exp_m8_b04_1h", "nume": "M8 comparator simplu: B04 rezidual (24 h, skip 1)"},
             {"id": "productie", "nume": "Producție (setările de acum)"}]
STARI = {"exp_m8_retea_ora": {"m8_de_la": T0, "pos": {"A": {}, "B": {}, "C": {}, "D": {}}},
         "exp_m8_retea_minut": {"m8_de_la": T0, "pos": {}}, "exp_m8_b04_1h": {"m8_de_la": T0, "pos": {}}}


def test_grupul_m8_si_perechile():
    from pariuai import radar_laborator as RL
    C = RL.clasament(make_store(), STRATEGII, STARI, "simulare", 10000.0, now_ms=NOW)
    R = C["randuri"]
    ids, grupuri = [r["id"] for r in R], [r["grup"] for r in R]
    assert "M8" in C["grupuri"] and "rețele" in C["grupuri"]["M8"], C["grupuri"]
    m8 = [i for i, g in enumerate(grupuri) if g == "M8"]
    assert len(m8) == 4 and m8 == list(range(m8[0], m8[0] + 4)), grupuri               # un singur bloc M8
    assert max(i for i, g in enumerate(grupuri) if g == "Cont") < m8[0] < ids.index("productie") < ids.index("exp_d2_rang_ai"), ids
    D = {r["id"]: r for r in R}
    assert D["exp_m8_aleator_1h"]["este_control"] and ids[m8[-1]] == "exp_m8_aleator_1h", ids   # controlul la sfârșit
    assert (D["exp_m8_retea_ora"]["control"], D["exp_m8_retea_ora"]["comparator"]) == ("exp_d2_aleator", "exp_d2_b04_rez")
    assert (D["exp_m8_retea_minut"]["control"], D["exp_m8_retea_minut"]["comparator"]) == ("exp_m8_aleator_1h", "exp_m8_b04_1h")
    assert D["exp_m8_b04_1h"]["control"] == "exp_m8_aleator_1h" and D["exp_m8_b04_1h"]["comparator"] is None
    assert not D["exp_m8_retea_ora"]["este_control"] and D["exp_d2_aleator"]["este_control"]
    ok("grupul M8 are nume, stă după contul principal, iar fiecare braț are perechea lui (control + comparator)")
    return D


def test_aceeasi_perioada(D):
    o = D["exp_m8_retea_ora"]
    # +10 față de controlul D2 de după T0 (−20) = +30; cu toată istoria D2 (10 × −500) ar fi ieșit ≈ +245
    assert abs(o["fata_de_control_pb"] - 30.0) < 1e-6 and o["fata_de_control_semn"] == 1, o
    assert abs(o["fata_de_comparator_pb"] - 10.0) < 1e-6 and o["fata_de_comparator_semn"] == 1, o
    assert o["fata_de_control_n"] == [12, 12] and o["de_la"] == T0, o
    m = D["exp_m8_retea_minut"]       # pe mijloc (ambele au umbra): +12 − (−8) = +20; față de B04: 12 − 30 = −18
    assert abs(m["fata_de_control_pb"] - 20.0) < 1e-6 and m["fata_de_control_semn"] == 1, m
    assert abs(m["fata_de_comparator_pb"] + 18.0) < 1e-6 and m["fata_de_comparator_semn"] == -1, m
    # D2 obișnuit rămâne ca înainte: față de controlul grupului, cu toată istoria controlului
    d2, ctl = D["exp_d2_rang_ai"], D["exp_d2_aleator"]
    assert abs(d2["fata_de_control_pb"] - (d2["pb"] - ctl["pb"])) < 0.15 and ctl["inchise"] == 22, (d2, ctl)
    ok("M8 față de control și comparator numai pe tranzacțiile deschise de la prima rebalansare (+30 și +10 pb, nu +245); "
       "la minut pe mijloc (+20 față de aleator, −18 față de B04); D2 neschimbat")


def test_fara_rebalansare_fara_comparatie():
    from pariuai import radar_laborator as RL
    C = RL.clasament(make_store("r09b.db"), STRATEGII, {}, "simulare", 10000.0, now_ms=NOW)
    o = {r["id"]: r for r in C["randuri"]}["exp_m8_retea_ora"]
    assert o["de_la"] is None and o["fata_de_control_pb"] is None and o["fata_de_comparator_pb"] is None, o
    assert o["inchise"] == 12 and abs(o["pb"] - 10.0) < 1e-6, o
    ok("fără `m8_de_la` (brațul n-a rebalansat încă) nu se inventează o comparație; cifrele proprii rămân")


def test_tabele_vechi_fara_t0():
    from pariuai import radar_laborator as RL
    st = Store(os.path.join(TMP, "r09c.db"))
    st.execute("CREATE TABLE lab_tranzactii (strategie TEXT, symbol TEXT, side INTEGER, t1 INTEGER, ret REAL, pnl REAL, motiv TEXT)")
    st.execute("INSERT INTO lab_tranzactii VALUES ('exp_m8_retea_ora','X',1,?,0.001,1.0,'timp')", (T0 + 6 * H,))
    C = RL.clasament(st, [], {"exp_m8_retea_ora": {"m8_de_la": T0}}, "simulare", 10000.0, now_ms=NOW)
    o = {r["id"]: r for r in C["randuri"]}["exp_m8_retea_ora"]
    assert o["inchise"] == 1 and o["fata_de_control_pb"] is None, o
    ok("tabelele vechi (fără t0) nu strică clasamentul")


def test_panoul():
    html = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    assert "replace(/^(U3|D\\d+|M8)\\s*:?\\s*/,'')" in html
    assert "r.fata_de_comparator_pb" in html and "${vs}${vc}</td>" in html and "prima rebalansare" in html
    # ancorele celorlalte culoare există o singură dată
    assert html.count('      <div id="news" class="news"></div>\n    </div>\n  </section>\n') == 1
    assert html.count("// ---------- setări ----------") == 1 and html.count("setInterval(loadProb, 300000);") == 1
    assert re.search(r"^loadState\(\); loadRadar\(\);[^\n]*$", html, re.M)
    ok("panoul: rândul mic „cmp” (față de comparatorul simplu) și perioada în tooltip; ancorele neatinse")


if __name__ == "__main__":
    try:
        D = test_grupul_m8_si_perechile()
        test_aceeasi_perioada(D)
        test_fara_rebalansare_fara_comparatie()
        test_tabele_vechi_fara_t0()
        test_panoul()
        print(f"OK — {len(PASSED)} verificări")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
