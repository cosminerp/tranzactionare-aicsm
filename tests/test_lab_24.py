import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[LAB] 24 — P4 (mandatul 04 §5) partea 1: atribuția „cine adaugă efectiv valoare” pe aceleași oportunități ale
companiei, la capital inițial identic: g1, martorul instalat (coord-ctl-1), regula cost/funding, CASH și 1.000 de
traiectorii aleatoare (activ la aceeași direcție, direcție la același activ); selecția separat de execuție (cost 1×,
1,5×, 2×); E07/E01/E03 în sesiune și în afara ei; contribuția fiecărui birou; setul prospectiv fără reluare.

Pe codul vechi pică: modulul `pariuai.validare_atributie` nu există (E1 compara doar pe poziție, cu 200 de semințe,
fără P&L zilnic la capital identic și fără martorul instalat)."""
import ast
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402

from pariuai import validare_atributie as A  # noqa: E402

H = 3_600_000
ZI = 24 * H
T0 = (1_796_000_000_000 // ZI) * ZI          # miezul nopții UTC
ZILE = 16
COST = 20.0


def ok(m):
    print("OK", m)


def _metoda(modul, clasa, nume):
    """Sursa metodei citită din fișierul de ACUM (ast), nu din linecache cu numerele de linie de la import: un fișier
    înlocuit în timpul rulării testelor (o încărcare a altei sarcini) nu mai mută textul extras."""
    txt = Path(modul.__file__).read_text(encoding="utf-8")
    for n in ast.walk(ast.parse(txt)):
        if isinstance(n, ast.ClassDef) and n.name == clasa:
            for m in n.body:
                if isinstance(m, ast.FunctionDef) and m.name == nume:
                    return ast.get_source_segment(txt, m) or ""
    return ""


def construieste(zile=ZILE, prov="replay", schimba_dupa=None):
    """Două birouri (C01, E07), 5 instrumente fiecare, o decizie la 4 h. „BUN” urcă mereu cu 60 pb, restul ±40 pb
    (la întâmplare, cu sămânță). g1 ia LONG pe BUN; martorul ia LONG pe un instrument tras la întâmplare din cele 5."""
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE acad_decizii (ts INTEGER, desk TEXT, model TEXT, h INTEGER, decizie TEXT, pozitii TEXT, "
                "provenienta TEXT, stare TEXT)")
    con.execute("CREATE TABLE acad_coord_x (ts INTEGER, desk TEXT, symbol TEXT, voturi REAL, pl REAL, ps REAL, cost REAL, "
                "fund REAL, pstres REAL)")
    con.execute("CREATE TABLE lab_scenarii (ts INTEGER, symbol TEXT, h INTEGER, sp0 REAL, sp1 REAL, fund_pb REAL, brut_pb REAL, "
                "net_long_pb REAL, net_short_pb REAL)")
    rng = np.random.default_rng(7)
    for k in range(zile * 6):
        ts = T0 + k * 4 * H
        for desk in ("C01", "E07"):
            sy = [f"{desk}-BUN"] + [f"{desk}-X{i}" for i in range(4)]
            for j, s in enumerate(sy):
                brut = 60.0 if j == 0 else float(rng.choice([-40.0, 40.0]))
                if schimba_dupa is not None and ts >= schimba_dupa:
                    brut = -500.0
                fund = 2.0
                con.execute("INSERT INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)",
                            (ts, s, 6, 10, 10, fund, brut, brut - fund - COST, -brut + fund - COST))
                con.execute("INSERT INTO acad_coord_x VALUES (?,?,?,?,?,?,?,?,?)", (ts, desk, s, 0, 0, 0, 15.0 + j, 0.5, 0))
            ales = sy[int(rng.integers(0, 5))]
            for model, sym in (("coord-g1", sy[0]), ("coord-ctl-1", ales)):
                poz = [{"symbol": sym, "sens": 1, "w_cio": 0.1, "w_cro": 0.1}]
                p = prov if isinstance(prov, str) else prov(k)
                con.execute("INSERT INTO acad_decizii VALUES (?,?,?,?,?,?,?,?)",
                            (ts, desk, model, 6, "LONG", json.dumps(poz), p, "complete"))
    con.commit()
    return con


def acum_final(zile=ZILE):
    return T0 + zile * ZI + 2 * ZI


def test_identitati_si_capital_identic():
    con = construieste()
    r = A.calculeaza(con, acum_final(), seminte=200)
    T = r["toate"]
    assert r["versiune"] == A.VERSIUNE and A.VERSIUNE.startswith("p4-") and r["reguli"] == A.AMPRENTA_REGULI and A.SEMINTE == 1000
    g = T["politici"]["g1"]
    # g1: 96 de bare × 2 birouri, fiecare LONG 0,1 pe BUN: net = 60 − 2 − 20 = 38 pb → 10.000 × 0,1 × 38 / 10.000 = 3,8 USD
    assert g["pozitii"] == 192 and abs(g["total_usd"] - 192 * 3.8) < 1e-6, g
    assert T["politici"]["cash"]["total_usd"] == 0.0
    assert abs(T["diferente"]["g1_minus_cash"]["total_usd"] - g["total_usd"]) < 1e-6
    b = T["birouri"]["g1"]
    assert abs(b["suma_contabila_usd"] - b["total_usd"]) < 1e-6 and set(b["pe_birou"]) == {"C01", "E07"}
    assert all(abs(v["fara_birou_usd"] + v["contabil_usd"] - b["total_usd"]) < 1e-6 for v in b["pe_birou"].values())
    ex = T["executie"]["g1"]
    assert abs(ex["miscare_usd"] + ex["funding_usd"] + ex["cost_usd"] - g["total_usd"]) < 1e-6
    # șocul de cost atinge numai costul (fără dubla scădere a spreadului)
    assert abs(ex["net_usd_cost_x2.0"] - (g["total_usd"] + ex["cost_usd"])) < 1e-6
    assert abs(ex["net_usd_cost_x1.5"] - (g["total_usd"] + 0.5 * ex["cost_usd"])) < 1e-6
    # aceeași expunere și aceeași rotație pentru g1 și martor (aceleași bare, aceleași mărimi)
    m = T["politici"]["martor"]
    assert m["pozitii"] == g["pozitii"] and m["expunere_medie"] == g["expunere_medie"] and m["rotatie_zi"] == g["rotatie_zi"]
    ok("capital identic: P&L zilnic în USD = Σ 10.000 × w × net; birourile însumează totalul; cash 0; șocul doar pe cost")


def test_selectia_buna_bate_martorul_si_aleatorul():
    con = construieste()
    r = A.calculeaza(con, acum_final(), seminte=1000)
    T = r["toate"]
    assert T["zile"] >= A.ZILE_MIN and T["diferente"]["g1_minus_martor"]["stare"] == "evaluabil"
    assert T["diferente"]["g1_minus_martor"]["lcb95"] > 0, T["diferente"]["g1_minus_martor"]
    assert T["diferente"]["g1_minus_aleator_activ"]["lcb95"] > 0
    a = T["aleator"]["activ_g1"]
    assert a["traiectorii"] == 1000 and a["percentila_politicii"] >= 99
    # martorul e el însuși o alegere la întâmplare: nu iese din banda aleatoare
    assert 5 <= T["aleator"]["activ_martor"]["percentila_politicii"] <= 95, T["aleator"]["activ_martor"]
    # direcția aleatoare pe același activ: mișcarea medie ~0, deci g1 o bate
    assert T["diferente"]["g1_minus_aleator_directie"]["lcb95"] > 0
    assert T["verdict"].startswith("g1_adauga_valoare"), T["verdict"]
    # E07: orizonturile care ating sesiunea americană separat de cele din afara ei
    s = T["sesiune"]["g1"]
    assert set(s) == {"in_sesiune", "in_afara"} and s["in_sesiune"]["pozitii"] + s["in_afara"]["pozitii"] == 96
    # semințe fixe: același rezultat la a doua rulare
    r2 = A.calculeaza(con, acum_final(), seminte=1000)
    assert r2["toate"]["aleator"] == T["aleator"]
    # sub 14 zile: „insuficient”, chiar dacă diferența e mare
    r3 = A.calculeaza(construieste(zile=6), acum_final(6), seminte=200)
    assert r3["toate"]["verdict"].startswith("insuficient")
    ok("g1 bate martorul și 1.000 de traiectorii aleatoare (LCB > 0); martorul aleator rămâne în bandă; sub 14 zile insuficient")


def test_fara_viitor_si_prospectiv():
    # deciziile cu T + 7 h > acum nu intră; etichetele lor nu schimbă nimic
    acum = T0 + 10 * ZI
    r1 = A.calculeaza(construieste(), acum, seminte=200)
    r2 = A.calculeaza(construieste(schimba_dupa=acum - 7 * H + 1), acum, seminte=200)
    assert r1["toate"]["politici"] == r2["toate"]["politici"] and r1["n_pozitii"] == r2["n_pozitii"]
    # reluarea se exclude din setul prospectiv
    assert r1["prospectiv"]["stare"] == "fara_date"
    con = construieste(prov=lambda k: "replay" if k < 30 else "shadow_prospectiv")
    r = A.calculeaza(con, acum_final(), seminte=200)
    assert r["prospectiv"]["politici"]["g1"]["pozitii"] == 2 * (ZILE * 6 - 30)
    assert r["toate"]["politici"]["g1"]["pozitii"] == 2 * ZILE * 6
    # sesiunea americană (L–V 14:30–21:00 UTC); 1.1.1970 a fost joi
    mie = 6 * ZI + 13 * 7 * ZI                         # o miercuri (1.1.1970 + 6 zile)
    assert A.in_sesiune(mie + 15 * H) and A.in_sesiune(mie + 10 * H) and not A.in_sesiune(mie + 2 * H)
    assert not A.in_sesiune(mie + 3 * ZI + 15 * H)    # sâmbătă
    ok("fără viitor (etichetele de după acum nu schimbă nimic); reluarea exclusă din prospectiv; sesiunea L–V 14:30–21:00 UTC")


def test_laboratorul_il_ruleaza_si_fotografia():
    from pariuai import contabilitate_schema as CS
    from pariuai import laborator
    con = construieste()
    A._CACHE.clear()

    class _L:
        pass
    lab = _L()
    lab.store, lab._erori, lab._p4 = con, set(), {}
    laborator.Laborator._p4_pas(lab, acum_final() - H)
    assert lab._p4.get("versiune") == A.VERSIUNE and not lab._erori, lab._erori
    assert con.execute("SELECT COUNT(*) FROM lab_atributie").fetchone()[0] == 1
    laborator.Laborator._p4_pas(lab, acum_final() - H)          # aceleași date: nicio fotografie nouă
    A._CACHE.clear()
    A.pas(con, acum_final())                                     # recalculat, aceeași stare: INSERT OR IGNORE
    assert con.execute("SELECT COUNT(*) FROM lab_atributie").fetchone()[0] == 1
    rand = con.execute("SELECT versiune, reguli, n_pozitii FROM lab_atributie").fetchone()
    assert rand == (A.VERSIUNE, A.AMPRENTA_REGULI, 2 * 2 * ZILE * 6), rand
    src = _metoda(laborator, "Laborator", "step") + _metoda(laborator, "Laborator", "validare_raport")
    assert "self._p4_pas(ts)" in src and '"atributie": self._p4' in src
    assert "lab_atributie" in CS.TABELE
    ok("laboratorul rulează P4 la bară; fotografie append-only pe stare nouă; în raport și în schema C11")


if __name__ == "__main__":
    test_identitati_si_capital_identic()
    test_selectia_buna_bate_martorul_si_aleatorul()
    test_fara_viitor_si_prospectiv()
    test_laboratorul_il_ruleaza_si_fotografia()
