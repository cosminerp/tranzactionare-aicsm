import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""Radar 08 — generațiile în timp: aceeași regulă și aceleași costuri ca în M11, pe ferestre glisante de 24 h (pas 6 h),
ca să se vadă când se schimbă clasamentul (verdictul pe toată săptămâna poate ascunde o sursă care tocmai a încetat să
meargă).

Pe codul vechi pică: raportul `/api/generatii` nu are `in_timp`, rândurile nu au `in_timp` / `stabilitate`, iar panoul nu
are tabelul „În timp”.
Rulează: python tests/test_radar_08.py"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np

TMP = tempfile.mkdtemp(prefix="pariuai_radar08_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
T0 = 1_796_385_600_000          # o oră fixă (UTC), multiplu de 6 h
NB = 60                         # bare cu prețuri; ultimele 6 nu se pot verifica → 54 de bare verificate
SCHIMBARE = 30                  # de la bara 30, candidatul „oracol” se inversează (o schimbare de regim)
LICHIDE = [f"L{i}/USD:USD" for i in range(12)]


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def make_store(nume, lipsa=()):
    from pariuai import neuronal
    st = Store(os.path.join(TMP, nume))
    st.conn.executescript(neuronal.SCHEMA)
    rng = np.random.RandomState(7)
    px = {s: 100.0 * np.exp(np.cumsum(rng.normal(0, 0.006, NB))) for s in LICHIDE}
    rn = np.random.RandomState(11)
    ir, cd, pr = [], [], []
    for b in range(NB):
        t = T0 + b * H
        for s in LICHIDE:
            if b not in lipsa:                                   # aplicația oprită: nicio înregistrare la bara b
                ir.append((t, s, px[s][b], px[s][b], 0.002, 0.00005, 0.0, 1e6))
            cd.append((s, t, px[s][b], px[s][b], px[s][b], px[s][b], 1.0))
            viit = (px[s][b + 6] / px[s][b] - 1.0) if b + 6 < NB else 0.0     # oracolul testului (numai pentru scoruri)
            pr.append((t, s, "ansamblu", 6, float(rn.normal()), 0.0, px[s][b], None, 0))
            pr.append((t, s, "ansamblu_rang", 6, viit if b < SCHIMBARE else -viit, 0.0, px[s][b], None, 0))
    st.executemany("INSERT INTO inregistrari VALUES (?,?,?,?,?,?,?,?)", ir)
    st.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", cd)
    st.executemany("INSERT INTO predictions (ts, symbol, voice, horizon, signal, expected, price, realized, evaluated) "
                   "VALUES (?,?,?,?,?,?,?,?,?)", pr)
    return st


def raport(st, **kw):
    from pariuai import radar_generatii as G
    return G.raport(st, now_ms=T0 + NB * H, ore=NB + 2, repetari=300, **kw)


def test_ferestrele_arata_schimbarea():
    from pariuai import radar_generatii as G
    r = raport(make_store("g08a.db"))
    T = r["in_timp"]
    F = T["ferestre"]
    assert T["fereastra_ore"] == G.FEREASTRA == 24 and T["pas_ore"] == G.PAS == 6
    assert len(F) == (NB - 6 - 24) // 6 + 1 == 6, len(F)                 # 54 de bare verificate, pas 6 h
    assert F[-1]["pana_la"] == T0 + (NB - 7) * H, F[-1]                    # ultima bară verificată, nu mai târziu
    assert all(b["pana_la"] - b["de_la"] == 23 * H for b in F) and all(f["bare"] == 24 for f in F)
    assert all(F[i + 1]["pana_la"] - F[i]["pana_la"] == 6 * H for i in range(len(F) - 1))
    R = {x["cheie"]: x for x in r["randuri"]}
    c = R["ansamblu_rang"]["in_timp"]
    assert len(c) == len(F)
    prima, ultima = c[0], c[-1]                                           # bare 0–23: oracol; bare 30–53: inversat
    assert prima["pb"] > 0 and prima["percentila"] >= 97.5 and prima["fata_de_existenta"] > 0, prima
    assert ultima["pb"] < 0 and ultima["percentila"] <= 2.5 and ultima["fata_de_existenta"] < 0, ultima
    s = R["ansamblu_rang"]["stabilitate"]
    assert s["ferestre"] == len(F) and s["peste_aleator"] >= 1 and s["sub_aleator"] >= 1, s
    assert s["peste_aleator"] + s["sub_aleator"] <= s["ferestre"] and s["ultima_pb"] == ultima["pb"]
    # pe toată perioada verdictul nu vede schimbarea; ferestrele o arată (liderul se schimbă)
    assert F[0]["lider"] == "ansamblu_rang" and F[-1]["lider"] != "ansamblu_rang", [f["lider"] for f in F]
    assert T["schimbari_lider"] >= 1
    assert R["toate_long"]["in_timp"][0].get("percentila") is None       # toate LONG = exact extragerea aleatoare
    for f in F:
        assert f["aleator_lo"] <= f["aleator_pb"] <= f["aleator_hi"], f
    ok("ferestrele de 24 h (pas 6 h) arată candidatul bun la început (peste aleator) și inversat la sfârșit (sub aleator); liderul se schimbă")


def test_o_fereastra_cat_toata_perioada_da_tabelul_de_sus():
    """Consecvență: cu o singură fereastră cât toate barele, netul pe tranzacție și diferența față de existentă din
    ferestre sunt exact cele din tabelul de sus (aceleași tranzacții, aceeași ponderare)."""
    from pariuai import radar_generatii as G
    st = make_store("g08b.db")
    r = raport(st)
    t0 = T0 + NB * H - (NB + 2 + G.ORIZONT) * H
    baza, _ = G._baza(st, t0)
    sc = G._scoruri(st, t0, baza)
    rez = {"ansamblu": G._evalueaza(baza, sc["ansamblu"], G.K), "ansamblu_rang": G._evalueaza(baza, sc["ansamblu_rang"], G.K),
           "impuls6": G._evalueaza(baza, sc["impuls6"], G.K), "toate_long": G._evalueaza(baza, None, G.K, toate_long=True)}
    randuri = [{"rol": "existenta", "cheie": "ansamblu", "nume": "e"}, {"rol": "candidat", "cheie": "ansamblu_rang", "nume": "c"},
               {"rol": "simplu", "cheie": "impuls6", "nume": "i"}, {"rol": "simplu", "cheie": "toate_long", "nume": "t"}]
    T = G._in_timp(rez, randuri, baza, G._Aleator(baza, 200), G.K, fereastra=NB - 6, pas=6)
    assert len(T["ferestre"]) == 1 and T["ferestre"][0]["bare"] == NB - 6, T["ferestre"]
    R = {x["cheie"]: x for x in r["randuri"]}
    for x in randuri:
        cel = x["in_timp"][0]
        assert abs(cel["pb"] - R[x["cheie"]]["pb"]) < 0.051, (x["cheie"], cel, R[x["cheie"]]["pb"])
        assert cel["n"] == R[x["cheie"]]["n"]
    f = R["ansamblu_rang"]["fata_de_existenta"]["pb"]
    assert abs(randuri[1]["in_timp"][0]["fata_de_existenta"] - f) < 0.051, (randuri[1]["in_timp"][0], f)
    ok("o fereastră cât toată perioada dă exact netul, numărul de tranzacții și diferența față de existentă din tabelul de sus")


def test_golurile_nu_fac_ferestre_false():
    """Aplicația oprită (barele 12–29 fără înregistrări): ferestrele cu sub 12 bare verificate nu apar."""
    from pariuai import radar_generatii as G
    r = raport(make_store("g08c.db", lipsa=set(range(12, 30))))
    F = r["in_timp"]["ferestre"]
    assert F and all(f["bare"] >= G.BARE_MIN for f in F), F
    assert r["bare"] == NB - 6 - 18, r["bare"]                            # fără mark la ieșire, contează închiderea
    t = {x["cheie"]: x for x in r["randuri"]}["ansamblu"]["in_timp"]
    assert len(t) == len(F) and all(c is None or c["n"] > 0 for c in t)
    ok("golurile (aplicația oprită) nu produc ferestre cu prea puține bare: toate au ≥ 12 bare verificate")


def test_raportul_ramane_intreg_la_eroare():
    from pariuai import radar_generatii as G
    st = make_store("g08d.db")
    vechi = G._in_timp
    try:
        def rau(*a, **k):
            raise RuntimeError("test")
        G._in_timp = rau
        r = raport(st)
    finally:
        G._in_timp = vechi
    assert r["exista"] and r["in_timp"]["ferestre"] == [] and "eroare" in r["in_timp"]
    assert any(x.get("verdict") for x in r["randuri"])                   # tabelul de sus rămâne întreg
    ok("o eroare în ferestre nu strică tabelul generațiilor")


def test_panoul():
    html = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    assert 'id="tGenT"' in html and 'id="tGenTH"' in html and 'id="tGenTB"' in html and 'id="genTFoot"' in html
    assert "function renderGenT" in html and "renderGen(X); renderGenT(X);" in html
    assert "Peste / sub noroc" in html and "fl ${k}${f.lider===r.cheie?' ld':''}" in html
    assert "#tPozT th,#tPozT td{padding:3px 4px}" in html and '<table id="tPozT">' in html   # pozițiile încap la 1366 px
    assert "loadGeneratii(); setInterval(loadGeneratii, 300000);" in html
    # pachetul [ȘTIRI] (stiri_gata/rularea11) se aplică în continuare: ancorele lui există o singură dată
    import re
    assert html.count('      <div id="news" class="news"></div>\n    </div>\n  </section>\n') == 1
    assert html.count("// ---------- setări ----------") == 1 and html.count("setInterval(loadProb, 300000);") == 1
    assert re.search(r"^loadState\(\); loadRadar\(\);[^\n]*$", html, re.M)
    ok("panoul: tabelul „În timp” (beculețe pe ferestre, liderul, peste / sub noroc) și ancorele [ȘTIRI] neatinse")


if __name__ == "__main__":
    try:
        test_ferestrele_arata_schimbarea()
        test_o_fereastra_cat_toata_perioada_da_tabelul_de_sus()
        test_golurile_nu_fac_ferestre_false()
        test_raportul_ramane_intreg_la_eroare()
        test_panoul()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"\nRadar 08: {len(PASSED)}/5 verificări trecute.")
