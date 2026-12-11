import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[LAB] 25 — P4 partea 2 (mandatul 04 §5): martorul „politica întreagă” (aleator potrivit ca frecvență de intrare,
inclusiv abținerea) și scăderea maximă marcată ORAR la mijloc.

Pe codul vechi (p4-1) pică: reperele aleatoare trag doar instrumentul sau sensul pe EXACT barele unde politica a intrat,
deci valoarea alegerii momentului (inclusiv a abținerii) nu se vede; scăderea maximă se măsoară doar pe P&L-ul realizat
zilnic, deci o poziție care coboară 2,2% în timpul celor 6 h și închide pe plus arată 0%."""
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import validare_atributie as A  # noqa: E402

H = 3_600_000
ZI = 24 * H
T0 = (1_796_000_000_000 // ZI) * ZI
ZILE = 16
COST = 20.0
HC_ORE = 6


def ok(m):
    print("OK", m)


def construieste(zile=ZILE):
    """Un birou (C01), 5 instrumente care se mișcă ÎMPREUNĂ: barele „bune” +60 pb, cele „rele” −60 pb (la întâmplare,
    cu sămânță). g1 intră LONG (pe un instrument oarecare) numai pe barele bune și se abține pe cele rele; martorul intră
    LONG pe o bară din două, fără legătură cu piața. Alegerea instrumentului nu valorează nimic; momentul, totul."""
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE acad_decizii (ts INTEGER, desk TEXT, model TEXT, h INTEGER, decizie TEXT, pozitii TEXT, "
                "provenienta TEXT, stare TEXT)")
    con.execute("CREATE TABLE acad_coord_x (ts INTEGER, desk TEXT, symbol TEXT, voturi REAL, pl REAL, ps REAL, cost REAL, "
                "fund REAL, pstres REAL)")
    con.execute("CREATE TABLE lab_scenarii (ts INTEGER, symbol TEXT, h INTEGER, sp0 REAL, sp1 REAL, fund_pb REAL, brut_pb REAL, "
                "net_long_pb REAL, net_short_pb REAL)")
    rng = np.random.default_rng(11)
    sy = [f"C01-X{i}" for i in range(5)]
    n_g1 = 0
    for k in range(zile * 6):
        ts = T0 + k * 4 * H
        bun = bool(rng.random() < 0.5)
        brut = 60.0 if bun else -60.0
        for s in sy:
            con.execute("INSERT INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)",
                        (ts, s, 6, 10, 10, 0.0, brut, brut - COST, -brut - COST))
            con.execute("INSERT INTO acad_coord_x VALUES (?,?,?,?,?,?,?,?,?)", (ts, "C01", s, 0, 0, 0, 15.0, 0.0, 0))
        sym = sy[int(rng.integers(0, 5))]
        poz_g1 = [{"symbol": sym, "sens": 1, "w_cio": 0.1, "w_cro": 0.1}] if bun else []
        n_g1 += bool(bun)
        poz_m = [{"symbol": sy[int(rng.integers(0, 5))], "sens": 1, "w_cio": 0.1, "w_cro": 0.1}] if rng.random() < 0.5 else []
        for model, poz in (("coord-g1", poz_g1), ("coord-ctl-1", poz_m)):
            con.execute("INSERT INTO acad_decizii VALUES (?,?,?,?,?,?,?,?)",
                        (ts, "C01", model, 6, "LONG" if poz else "CASH", json.dumps(poz), "replay", "complete"))
    con.commit()
    return con, n_g1


def acum_final(zile=ZILE):
    return T0 + zile * ZI + 2 * ZI


def test_politica_intreaga_vede_momentul_si_abtinerea():
    con, n_g1 = construieste()
    r = A.calculeaza(con, acum_final(), seminte=1000)
    T = r["toate"]
    assert r["versiune"] == "p4-2" and A.VERSIUNE == "p4-2", r["versiune"]
    assert r["n_locuri"] == ZILE * 6, r["n_locuri"]                   # toate barele × biroul, și cele cu abținere
    a, p = T["aleator"]["activ_g1"], T["aleator"]["politica_g1"]
    # vechiul reper (instrument tras pe aceleași bare) nu vede nimic: toate instrumentele se mișcă la fel
    assert abs(a["medie_usd"] - T["politici"]["g1"]["total_usd"]) < 1e-6, (a, T["politici"]["g1"])
    # politica întreagă trasă la întâmplare: aceeași frecvență de intrare, dar și pe barele rele
    assert p["intrari_politica"] == n_g1 and abs(p["intrari_medii"] - n_g1) <= 0.1 * n_g1, p
    assert p["locuri"] == ZILE * 6 and p["birouri"] == 1, p
    assert p["percentila_politicii"] >= 99.0, p
    d = T["diferente"]["g1_minus_aleator_politica"]
    assert d["lcb95"] is not None and d["lcb95"] > 0, d
    # martorul (intrare la întâmplare) rămâne în banda politicii aleatoare
    pm = T["aleator"]["politica_martor"]
    assert 2.5 <= pm["percentila_politicii"] <= 97.5, pm
    # verdictul cere toate reperele: aici momentul e real, dar alegerea instrumentului nu adaugă nimic → nu trece
    assert not T["verdict"].startswith("g1_adauga_valoare"), T["verdict"]
    # semințe fixe pe bară: același rezultat la a doua rulare
    r2 = A.calculeaza(con, acum_final(), seminte=1000)
    assert r2["toate"]["aleator"] == T["aleator"]
    ok(f"politica întreagă: g1 la percentila {p['percentila_politicii']} (vechiul reper vede 0 avantaj), "
       f"LCB {d['lcb95']} USD/zi > 0; martorul la {pm['percentila_politicii']}")


def test_fara_avantaj_de_moment_nu_trece():
    """Un g1 care intră la întâmplare (copiază martorul) rămâne în banda politicii aleatoare și nu primește verdictul
    „g1_adauga_valoare”."""
    con, _ = construieste()
    con.execute("UPDATE acad_decizii SET pozitii = (SELECT d2.pozitii FROM acad_decizii d2 WHERE d2.ts = acad_decizii.ts "
                "AND d2.model = 'coord-ctl-1') WHERE model = 'coord-g1'")
    con.commit()
    r = A.calculeaza(con, acum_final(), seminte=1000)
    T = r["toate"]
    assert 2.5 <= T["aleator"]["politica_g1"]["percentila_politicii"] <= 97.5, T["aleator"]["politica_g1"]
    assert not T["verdict"].startswith("g1_adauga_valoare"), T["verdict"]
    ok(f"fără avantaj de moment: percentila {T['aleator']['politica_g1']['percentila_politicii']}, verdict „{T['verdict'][:30]}…”")


def test_scaderea_orara_la_mijloc():
    """O poziție LONG cu w = 1: mijlocul coboară −100, −100, 0, +100, +150 pb pe ore (+50 la 6 h), cost 20 pb.
    Pe P&L-ul realizat: +30 pb, scăderea 0. Marcat orar: −20 (costul la intrare), −120, −220, −220, −120, +30 →
    minimul 10.000 × (1 − 0,022), scăderea 2,2%."""
    P = pd.DataFrame([{"ts": T0, "symbol": "X", "sens": 1, "w": 1.0, "mis": 50.0, "fun": 0.0, "cost": -20.0}])
    tr = {(T0 + k * H, "X"): b for k, b in enumerate([-100.0, -100.0, 0.0, 100.0, 150.0])}
    dd, fara = A.scadere_orara(P, tr)
    assert abs(dd - 2.2) < 1e-9 and fara == 0, (dd, fara)
    # fără traseu: interpolare liniară a mișcării de 6 h, doar costul de intrare apare ca scădere (0,2%)
    dd2, fara2 = A.scadere_orara(P, {})
    assert abs(dd2 - 0.2) < 1e-9 and fara2 == 1, (dd2, fara2)
    # SHORT pe același traseu: câștigă în primele ore, apoi închide pe minus
    Ps = P.assign(sens=-1, mis=-50.0)
    dd3, _ = A.scadere_orara(Ps, tr)
    assert abs(dd3 - 250 / 10_180 * 100) < 1e-9, dd3                # −20, +80, +180, +180, +80, −70: din vârful 10.180 la 9.930
    ok(f"scăderea marcată orar: {dd:.1f}% (realizat 0%); fără traseu {dd2:.1f}%; SHORT {dd3:.1f}%")


def test_fara_viitor_si_in_raport():
    """Etichetele de 1 h de după `acum` nu intră în marcaj; raportul are scăderea orară pe ambele politici."""
    con, _ = construieste(zile=4)
    acum = acum_final(4)
    sy = [f"C01-X{i}" for i in range(5)]
    for k in range(4 * 6 * 4 + HC_ORE):
        ts = T0 + k * H
        for s in sy:
            con.execute("INSERT INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)", (ts, s, 1, 10, 10, 0.0, -30.0, 0, 0))
    con.commit()
    r1 = A.calculeaza(con, acum, seminte=200)
    D = pd.read_sql("SELECT ts FROM acad_decizii", con)
    tr = A._traseu(con, D, T0 + 10 * H)
    assert tr and max(t for t, _ in tr) + H <= T0 + 10 * H, max(t for t, _ in tr)
    for k in ("martor", "g1"):
        v = r1["toate"]["politici"][k]
        assert "scadere_max_pct_orar_mijloc" in v and v["fara_traseu"] == 0, v
        assert v["scadere_max_pct_orar_mijloc"] >= 0
    # un traseu din viitor (după acum) nu schimbă nimic
    for k in range((acum - T0) // H, (acum - T0) // H + 48):
        for s in sy:
            con.execute("INSERT INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)", (T0 + k * H, s, 1, 10, 10, 0.0, -900.0, 0, 0))
    con.commit()
    r2 = A.calculeaza(con, acum, seminte=200)
    assert r2["toate"]["politici"] == r1["toate"]["politici"]
    ok(f"marcaj orar fără viitor; scăderea orară g1 {r1['toate']['politici']['g1']['scadere_max_pct_orar_mijloc']}%")


if __name__ == "__main__":
    test_politica_intreaga_vede_momentul_si_abtinerea()
    test_fara_avantaj_de_moment_nu_trece()
    test_scaderea_orara_la_mijloc()
    test_fara_viitor_si_in_raport()
    print("TOATE OK — test_lab_25")
