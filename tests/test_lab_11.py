import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[LAB] 11 — M3 (mandatul „Generația următoare”): motorul de scenarii virtuale.

Pe fiecare piață și bară, LONG și SHORT, la 1/6/24 h, după toate costurile pe mijlocul cotației (comision, alunecare,
jumătate de spread la intrare și la ieșire, funding), executate sau nu, într-un tabel permanent; contextul deciziei
(vocile, ansamblul, rețeaua, ce s-a executat) alături; raportul orar față de alegerea la întâmplare.
Pe codul vechi pică: modulul `experiment_scenarii` nu există, iar laboratorul nu are `_scenarii_pas`.
Rulează: python tests/test_lab_11.py"""
import ast
import inspect
import math
import os
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_lab11_")
os.environ["PARIUAI_DATA"] = TMP
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402

from pariuai import experiment_scenarii as S  # noqa: E402
from pariuai.laborator import Laborator  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
T0 = 1_796_000_000_000 // H * H
SYMS = [f"{c}/USD:USD" for c in "ABCDEFGH"]
NB = 40


def _sursa(modul, *cale):
    """Sursa unei clase / metode / funcții citită din fișierul de ACUM (ast), nu cu `inspect.getsource`, care ia
    numerele de linie de la import: un fișier înlocuit în timpul testelor (încărcarea altei sarcini) muta textul extras
    și testul pica fără motiv (rularea 28 [LAB], 19:20:49 UTC)."""
    txt = Path(modul.__file__).read_text(encoding="utf-8")
    noduri, gasit = ast.parse(txt).body, None
    for nume in cale:
        gasit = next((n for n in noduri if isinstance(n, (ast.ClassDef, ast.FunctionDef)) and n.name == nume), None)
        if gasit is None:
            return ""
        noduri = gasit.body
    return ast.get_source_segment(txt, gasit) or ""


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def baza(nume):
    st = Store(os.path.join(TMP, nume))
    S.asigura(st)
    st.execute("CREATE TABLE IF NOT EXISTS spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, "
               "PRIMARY KEY (symbol, ts))")
    st.execute("CREATE TABLE IF NOT EXISTS neuronal_pred (ts INTEGER, symbol TEXT, pred REAL, realizat REAL, "
               "PRIMARY KEY (ts, symbol))")
    rows, fund, pred, neur = [], [], [], []
    for j, s in enumerate(SYMS):
        mid = 100.0
        for i in range(NB):
            ts = T0 + i * H
            # A și B scad 5% pe oră, G și H urcă 5%: o ordine alfabetică la egalitate ar părea un avantaj uriaș
            mid *= 0.95 if j < 2 else (1.05 if j >= 6 else 1.0 + 0.001 * ((i + j) % 3 - 1))
            sp = 0.002 + 0.001 * j
            bid, ask = mid * (1 - sp / 2), mid * (1 + sp / 2)
            if s == SYMS[3] and i == 10:
                bid, ask = ask, bid  # cotație greșită (ask < bid): piața lipsește la bara aceea
            rows.append((s, ts, bid, ask, sp))
            fund.append((s, ts, 0.0001 * (j + 1)))
            pred += [(ts, s, "ansamblu", 6, 0.01 * (j - 3.5)), (ts, s, "trend", 6, -0.02 * j),
                     (ts, s, "istoric", 6, 0.068)]  # „istoric”: aceeași valoare pe toate piețele (egalitate)
            neur.append((ts, s, 0.001 * j, None))
    st.executemany("INSERT INTO spread_istoric VALUES (?,?,?,?,?)", rows)
    st.executemany("INSERT INTO funding VALUES (?,?,?)", fund)
    st.executemany("INSERT INTO predictions (ts, symbol, voice, horizon, signal) VALUES (?,?,?,?,?)", pred)
    st.executemany("INSERT INTO neuronal_pred VALUES (?,?,?,?)", neur)
    st.execute("INSERT INTO trades (symbol, side, size, leverage, entry_ts, entry, mode, why) VALUES (?,?,?,?,?,?,?,?)",
               (SYMS[6], "long", 1, 1, T0 + 5 * H + 600_000, 100.0, "simulare", "[învățare] LONG test"))
    return st


def test_formula():
    nl, ns = S.net_pb(100.0, 101.0, 0.002, 0.004, 0.0001)
    e_l, f_l = 100 * (1 + 0.0003 + 0.001), 101 * (1 - 0.0003 - 0.002)
    e_s, f_s = 100 * (1 - 0.0003 - 0.001), 101 * (1 + 0.0003 + 0.002)
    exp_l = ((f_l - e_l) / e_l - 0.0005 - 0.0005 * f_l / e_l - 0.0001) * 1e4
    exp_s = ((e_s - f_s) / e_s - 0.0005 - 0.0005 * f_s / e_s + 0.0001) * 1e4
    assert abs(float(nl) - exp_l) < 1e-9 and abs(float(ns) - exp_s) < 1e-9, (nl, ns, exp_l, exp_s)
    # fără mișcare și fără funding: ambele laturi pierd exact costul (comision + alunecare + spread), ~ 2×8 + 30 pb
    nl0, ns0 = S.net_pb(100.0, 100.0, 0.003, 0.003, 0.0)
    assert -50 < float(nl0) < -44 and -50 < float(ns0) < -44, (nl0, ns0)
    ok("netul LONG/SHORT = umplerea la mijloc ± (alunecare + spread/2), comision pe fiecare umplere, funding")


def test_scenarii():
    st = baza("a.db")
    now = T0 + (NB - 1) * H + 60_000
    r = S.actualizeaza(st, now)
    # așteptat: perechile (ts, ts + h) cu cotație validă la ambele capete; D lipsește la bara 10
    exp = 0
    for h in S.ORIZONTURI:
        for s in SYMS:
            for i in range(NB - h):
                if s == SYMS[3] and (i == 10 or i + h == 10):
                    continue
                exp += 1
    n = st.query("SELECT COUNT(*) FROM lab_scenarii")[0][0]
    assert r["noi"] == n == exp, (r, n, exp)
    assert S.actualizeaza(st, now)["noi"] == 0, "al doilea pas pe aceleași date nu scrie nimic (idempotent)"
    ok(f"toate piețele × toate barele × 1/6/24 h: {n} rânduri = {2 * n} scenarii; cotația greșită lipsește; idempotent")
    # funding: Σ ratelor cu etichetele ts + 1 … ts + h; LONG plătește, SHORT primește
    f6 = st.query("SELECT fund_pb, net_long_pb, net_short_pb, brut_pb, sp0, sp1 FROM lab_scenarii "
                  "WHERE symbol=? AND h=6 AND ts=?", (SYMS[2], T0 + 3 * H))[0]
    assert abs(f6[0] - 6 * 0.0003 * 1e4) < 1e-9, f6
    nl, ns = S.net_pb(100.0, 100.0 * (1 + f6[3] / 1e4), f6[4], f6[5], f6[0] / 1e4)
    assert abs(float(nl) - f6[1]) < 1e-6 and abs(float(ns) - f6[2]) < 1e-6
    ok("fundingul pe 6 h = Σ celor 6 rate orare de după decizie; netul scris = formula")


def test_fara_viitor():
    st = baza("b.db")
    now = T0 + 20 * H + 1
    S.actualizeaza(st, now)
    mx = st.query("SELECT MAX(ts + h * ?) FROM lab_scenarii", (H,))[0][0]
    assert mx <= now, (mx, now)
    assert st.query("SELECT COUNT(*) FROM lab_scenarii WHERE h=24")[0][0] == 0
    ok("fără informații din viitor: niciun scenariu nu se încheie după ultima cotație cunoscută")


def test_decizie_si_raport():
    st = baza("c.db")
    S.actualizeaza(st, T0 + (NB - 1) * H + 60_000)
    d = st.query("SELECT ansamblu, trend, retea, exec_latura, exec_invatare FROM lab_scenarii_decizie "
                 "WHERE ts=? AND symbol=?", (T0 + 5 * H, SYMS[6]))[0]
    assert abs(d[0] - 0.025) < 1e-12 and abs(d[1] + 0.12) < 1e-12 and abs(d[2] - 0.006) < 1e-12, d
    # [LAB] K0 (rularea 17): tranzacția din T0 + 5 h + 10 min e decizia barei T0 + 4 h (lumânarea ei s-a închis la
    # T0 + 5 h); până la rularea 17 era pusă pe bara T0 + 5 h, o bară mai târziu
    e = st.query("SELECT exec_latura, exec_invatare FROM lab_scenarii_decizie WHERE ts=? AND symbol=?",
                 (T0 + 4 * H, SYMS[6]))[0]
    assert e[0] == 1 and e[1] == 1, e
    assert st.query("SELECT COUNT(*) FROM lab_scenarii_decizie WHERE exec_latura != 0")[0][0] == 1
    ok("contextul deciziei: vocile, ansamblul, rețeaua și execuția contului principal pe bara deciziei")
    rap = S.raport(st, T0 + NB * H)
    n = st.query("SELECT COUNT(*) FROM lab_scenarii")[0][0]
    assert rap["scenarii"] == 2 * n and set(rap["pe_orizont"]) == {1, 6, 24}, rap.keys()
    a = rap["semnale_toate"]["ansamblu"]
    assert a["bare"] > 20 and a["fata_de_aleator_pb"] > 300, a  # ansamblul pune G/H sus și A/B jos: chiar ghicește
    ist = rap["semnale_toate"]["istoric"]
    assert abs(ist["fata_de_aleator_pb"]) < 0.6 * a["fata_de_aleator_pb"], ist  # egalitățile se rup la întâmplare
    ex = rap["executate"]
    assert ex["n"] == 1 and ex["long"] == 1 and ex["invatare"] == 1 and ex["net_ales_pb"] > 0, ex
    sl = S.set_invatare(st, 0, 6)
    assert len(sl) == st.query("SELECT COUNT(*) FROM lab_scenarii WHERE h=6")[0][0] and "ansamblu" in sl.columns
    ok("raportul: scenarii pe orizont, semnal față de aleator (egalitățile rupte la întâmplare), executate vs opuse")


def test_laborator():
    st = baza("d.db")
    lab = Laborator(st)
    assert "_scenarii_pas" in _sursa(sys.modules[Laborator.__module__], "Laborator", "step"), "pasul laboratorului trebuie să ruleze M3"
    lab._scenarii_pas()
    v = lab.validare_raport()
    assert v.get("scenarii") and v["scenarii"]["scenarii"] > 0, v.get("scenarii")
    assert not math.isnan(float(v["scenarii"]["pe_orizont"][6]["cost_pb"]))
    ok("laboratorul rulează motorul o dată pe bară; raportul intră în panou (validare.scenarii)")


if __name__ == "__main__":
    for f in (test_formula, test_scenarii, test_fara_viitor, test_decizie_si_raport, test_laborator):
        f()
    print(f"test_lab_11: {len(PASSED)} verificări trecute")
