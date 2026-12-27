import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""Radar 04 — detaliul pieței: E_net la decizie pe fiecare bară (cu netul realizat după 6 h, pe mark, după costul real)
și precizia fiecărei voci PE ACEA PIAȚĂ, acum (ultimele 24 de bare verificate, ziua dinainte, toate), prima copie a barei,
fără vocile care tac și fără informații din viitor; tranzacțiile pe grafic, cu „învățare” marcată separat.
Rulează: python tests/test_radar_04.py"""
import json
import math
import os
import shutil
import sys
import tempfile
import time
import types
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_radar04_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
T0 = 1_796_500_800_000           # o oră fixă (UTC)
NB = 54                          # bare cu predicții: 0..53
NOW = T0 + 56 * H                # verificate: barele 0..50 (t + 6 h ≤ acum); 51..53 încă nu
FARA_MARK = 16                   # bara 16 nu are mark: bara 10 (ieșirea) și bara 16 (intrarea) folosesc închiderea


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def mark(k):
    return 100.0 * (1.0 + 0.001 * k)          # prețul mark urcă mereu


def make_store():
    st = Store(os.path.join(TMP, "r04.db"))
    ir, pr = [], []
    for k in range(NB + 10):
        ts = T0 + k * H
        if ts > NOW:
            break
        ir.append((ts, "A", mark(k), None if k == FARA_MARK else mark(k), 0.0010, 0.0001, 0.0, 1e7))
    # „viitorul” (după acum): cotații absurde; nu au voie să schimbe nimic din ce se vede acum
    for k in range(57, 70):
        ir.append((T0 + k * H, "A", 1.0, 1.0, 0.05, 0.01, 0.0, 1e7))
    st.executemany("INSERT INTO inregistrari VALUES (?,?,?,?,?,?,?,?)", ir)

    def pred(k, voce, sig, exp=None):
        ts = T0 + k * H
        ev = 1 if ts + 6 * H <= NOW else 0
        pr.append((ts, "A", voce, 6, sig, exp, 1.0, -0.002 if ev else None, ev, -1))  # închiderea: mereu în jos

    for k in range(NB):
        up = k < 30
        pred(k, "ansamblu", 0.40 if up else -0.40, 0.0050 if up else -0.0050)   # mișcarea așteptată ±50 pb
        pred(k, "trend", 0.30)                         # spune mereu LONG
        pred(k, "revenire", -0.25)                     # spune mereu SHORT
        pred(k, "stiri", 0.30 if k % 2 else 0.0)       # tace pe barele pare
        pred(k, "trend", -0.90)                        # a doua copie a barei (repornire): ignorată
        if k == 40:
            pred(k, "ansamblu", 0.9, 0.0500)           # copie ignorată și pentru ansamblu
    st.executemany("INSERT INTO predictions (ts, symbol, voice, horizon, signal, expected, price, realized, evaluated, "
                   "regime) VALUES (?,?,?,?,?,?,?,?,?,?)", pr)
    st.execute("INSERT INTO trades (symbol, side, size, leverage, entry_ts, entry, stop, exit_ts, exit, pnl, reason, mode, why) "
               "VALUES ('A','long',1,1,?,100,99,NULL,NULL,NULL,NULL,'simulare','[învățare] E_net maxim pe LONG')", (T0 + 50 * H + 60_000,))
    st.execute("INSERT INTO trades (symbol, side, size, leverage, entry_ts, entry, stop, exit_ts, exit, pnl, reason, mode, why) "
               "VALUES ('A','short',1,1,?,100,101,?,100.5,-5.0,'stop-loss','simulare','semnal -0.40 peste prag')",
               (T0 + 5 * H + 60_000, T0 + 9 * H + 60_000))
    st.execute("CREATE TABLE IF NOT EXISTS studiu_pozitii (symbol TEXT, side INTEGER, t0 INTEGER, t1 INTEGER, ret REAL, motiv TEXT, semnal REAL)")
    st.execute("INSERT INTO studiu_pozitii VALUES ('A', -1, ?, ?, -0.0123, 'stop', -0.3)", (T0 + 20 * H, T0 + 26 * H))
    return st


def test_istoric(st):
    from pariuai import radar_piata as rp
    I = rp.istoric(st, "A", NOW)
    B = {b[0]: b for b in I["bare"]}
    assert len(I["bare"]) == NB, len(I["bare"])
    # E_net la decizie: cost = 2×5 + 2×3 + (spread acum + mediana trecută) / 2 = 16 + 10 = 26 pb; funding LONG = −6 pb pe 6 h
    b3, b40 = B[T0 + 3 * H], B[T0 + 40 * H]
    assert abs(b3[1] - (50 - 26 - 6)) < 0.05 and abs(b3[2] - (-50 - 26 + 6)) < 0.05 and b3[3] == 1, b3
    assert abs(b40[1] - (-50 - 26 - 6)) < 0.05 and abs(b40[2] - (50 - 26 + 6)) < 0.05 and b40[3] == -1, b40  # prima copie
    # netul realizat pe sensul ales: mișcarea pe mark − costul real (spreadul de la ieșire) + fundingul pe sens
    mv3 = (mark(9) / mark(3) - 1) * 1e4
    assert abs(b3[4] - round(mv3, 1)) < 0.06 and abs(b3[5] - round(mv3 - 26 - 6, 1)) < 0.06, (b3, mv3)
    mv40 = (mark(46) / mark(40) - 1) * 1e4
    assert abs(b40[5] - round(-mv40 - 26 + 6, 1)) < 0.06, b40
    b10 = B[T0 + 10 * H]                      # fără mark la ieșire: închiderea lumânării (log-randamentul salvat)
    assert abs(b10[4] - round((math.exp(-0.002) - 1) * 1e4, 1)) < 0.06, b10
    for k in (51, 52, 53):                    # încă neverificate: E_net da, rezultat nu
        b = B[T0 + k * H]
        assert b[1] is not None and b[4] is None and b[5] is None, b
    ok(f"E_net la decizie pe {len(I['bare'])} bare (formula din cost.py); după 6 h: mișcarea pe mark − costul real + funding; "
       "prima copie a barei; barele neverificate fără rezultat")
    D = I["dec"]
    assert D["n"] == 51 and D["verde_n"] == 51, D            # toate barele aveau E_net > +2 pe un sens
    nets = [b[5] for b in I["bare"] if b[5] is not None]
    assert abs(D["net_pb"] - round(sum(nets) / len(nets), 1)) < 0.11, (D, sum(nets) / len(nets))
    # sensul ales a nimerit pe 0..29 (LONG, piața urcă) în afară de barele 10 și 16 (închiderea în jos) → 28/51
    assert abs(D["nimerit_pct"] - round(100 * 28 / 51, 1)) < 1e-9, D
    ok(f"AI-ul pe piață: nimerit {D['nimerit_pct']}%, net realizat {D['net_pb']} pb pe bară, DEC verde pe {D['verde_n']} bare")
    V = {v["voce"]: v for v in I["voci"]}
    assert set(V) == {"ansamblu", "trend", "revenire", "stiri"}, set(V)
    assert I["ferestre"]["bare"] == 51
    assert I["ferestre"]["ultimele"] == [T0 + 27 * H, T0 + 50 * H] and I["ferestre"]["dinainte"] == [T0 + 3 * H, T0 + 26 * H]
    t = V["trend"]                             # prima copie (+0,30), pe mark: corect mereu, în afară de barele 10 și 16
    assert t["ultimele"] == {"n": 24, "nimerit_pct": 100.0, "long_pct": 100.0}, t
    assert t["dinainte"]["n"] == 24 and abs(t["dinainte"]["nimerit_pct"] - round(100 * 22 / 24, 1)) < 1e-9, t
    assert t["toate"]["n"] == 51 and abs(t["toate"]["nimerit_pct"] - round(100 * 49 / 51, 1)) < 1e-9, t
    r = V["revenire"]
    assert r["ultimele"]["nimerit_pct"] == 0.0 and r["ultimele"]["long_pct"] == 0.0
    s = V["stiri"]                             # tace pe barele pare: numai barele impare 27..49 se judecă
    assert s["ultimele"]["n"] == 12 and s["ultimele"]["nimerit_pct"] == 100.0, s
    a = V["ansamblu"]                          # 27..29 LONG (corect), 30..50 SHORT (greșit, piața urcă)
    assert a["ultimele"]["n"] == 24 and abs(a["ultimele"]["nimerit_pct"] - round(100 * 3 / 24, 1)) < 1e-9, a
    assert I["referinta"]["ultimele"] == {"n": 24, "nimerit_pct": 100.0}, I["referinta"]
    assert I["pe_mark_pct"] is not None and I["pe_mark_pct"] < 100
    ok("precizia pe piață: ultimele 24 de bare verificate / ziua dinainte / toate, pe mark, prima copie, fără vocile care tac; "
       "referința „toate LONG”")
    # fără informații din viitor: același „acum” dă exact același rezultat, oricâte cotații apar după
    I2 = rp.istoric(st, "A", NOW)
    assert I2 == I
    st.executemany("INSERT INTO inregistrari VALUES (?,?,?,?,?,?,?,?)",
                   [(T0 + k * H, "A", 5.0, 5.0, 0.2, 0.05, 0.0, 1e7) for k in range(70, 80)])
    assert rp.istoric(st, "A", NOW) == I
    json.dumps(I, allow_nan=False)
    ok("fără informații din viitor: cotațiile de după „acum” nu schimbă E_net, rezultatele sau procentele")
    G = rp.tranzactii_grafic(st, "A", NOW)
    tip = sorted((g["sursa"], g["tip"], g["directie"]) for g in G)
    assert tip == [("cont", "peste prag", "SHORT"), ("cont", "învățare", "LONG"), ("studiu", "studiu", "SHORT")], tip
    inv = [g for g in G if g["tip"] == "învățare"][0]
    assert inv["t1"] is None and inv["pnl"] is None
    sh = [g for g in G if g["tip"] == "peste prag"][0]
    assert sh["pnl"] == -5.0 and sh["t1"] == T0 + 9 * H + 60_000
    assert [g for g in G if g["sursa"] == "studiu"][0]["ret_pct"] == -1.23
    ok("graficul pieței: tranzacțiile contului (învățare / peste prag) și pozițiile de studiu, cu intrare și ieșire")
    return I


def test_api_ui(st):
    from pariuai import panou, radar_familii, radar_piata as rp

    class Eng:
        pass
    eng = Eng()
    eng.store = st
    vechi_piata, vechi_fam, vechi_ceas = panou.piata, radar_familii.familii, rp.time
    rp.time = types.SimpleNamespace(time=lambda: NOW / 1000)      # [27.12.2026] ora probei, nu a calculatorului: datele ei sunt din 5 decembrie, iar pagina privește 21 de zile în urmă, deci de azi le-ar fi socotit prea vechi
    panou.piata = lambda e, s: {"simbol": s, "radar": None, "precizie": []}
    radar_familii.familii = lambda e: {}
    try:
        P = radar_familii.piata_completa(eng, "A")
    finally:
        panou.piata, radar_familii.familii, rp.time = vechi_piata, vechi_fam, vechi_ceas
    assert P["precizie"] == [] and P["istoric"]["voci"] and P["istoric"]["bare"] and len(P["grafic"]) == 3, P.keys()
    from pariuai.web import clean
    json.dumps(clean(P), allow_nan=False)
    ok("API: /api/piata trimite și istoricul E_net, precizia vocilor pe piață și tranzacțiile pentru grafic (răspunsul vechi rămâne)")
    html = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    for need in ("semEL", "semES", "E_net la decizie", "dDec", "Piața a urcat (toate LONG)", "Ultimele 24 h", "Ziua dinainte",
                 "Spune LONG", "învățare", "P.grafic", "studiu"):
        assert need in html, need
    assert "<th>Cazuri</th><th>A nimerit direcția</th>" not in html   # tabelul vechi (toată istoria, cu copii) a ieșit
    ok("panoul: E_net LONG/SHORT pe graficul semnalului, netul realizat la hover, precizia vocilor pe piață pe 24 h, "
       "învățarea marcată pe grafic")


if __name__ == "__main__":
    t0 = time.time()
    st = None
    try:
        print("Radar 04 — detaliul pieței: E_net în timp și precizia vocilor pe piață:")
        st = make_store()
        test_istoric(st)
        test_api_ui(st)
        print(f"\nTOATE CELE {len(PASSED)} VERIFICĂRI RADAR 04 AU TRECUT ({time.time() - t0:.0f}s)")
    finally:
        try:
            st.conn.close()
        except Exception:
            pass
        shutil.rmtree(TMP, ignore_errors=True)
