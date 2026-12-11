import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[LAB] 26 — N3 (mandatul 03 §2.1, extins de mandatul 04 §1): experimentul preînregistrat E07/E01/E03, efectul sesiunii
și costul execuției măsurate separat; `coord-ctl-1` față de `coord-ctl-2` (refuză când costul estimat cu ieșirea din
cotațiile ANTERIOARE, pe sesiunea ieșirii, depășește bugetul R04), cu refuzul aleator de același număr ca martor.

Pe codul vechi pică: `pariuai.validare_n3` nu există, laboratorul nu-l rulează și raportul n-are „n3”."""
import ast
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402

from pariuai import experiment_scenarii as ES  # noqa: E402
from pariuai import validare_n3 as N  # noqa: E402

H = 3_600_000
ZI = 24 * H
_z = 1_796_000_000_000 // ZI
Z0 = _z + ((-(_z + 3)) % 7)                    # o zi de luni (1.1.1970 a fost joi)
T0 = Z0 * ZI
ZILE = 20
SP_SES, SP_AFARA = 0.0040, 0.0005              # spreadul în sesiunea bursei americane / în afara ei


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


def _sp(t):
    return SP_SES if N.clasa(t) == "sesiune" else SP_AFARA


def construieste(zile=ZILE, prov_replay_zile=2, fara_cotatii=()):
    """E07 (simbol XA) și C01 (simbol CA), câte o decizie a martorului la 2 h, LONG, pondere 0,1. Mijlocul nu se mișcă:
    toată pierderea e execuția. Cotațiile au spread 40 pb în sesiune și 5 pb în rest, deci intrarea în afara sesiunii
    cu ieșirea în sesiune costă mai mult decât bugetul R04 (16 + spreadul de la decizie)."""
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE acad_decizii (ts INTEGER, desk TEXT, model TEXT, h INTEGER, decizie TEXT, pozitii TEXT, "
                "provenienta TEXT, stare TEXT)")
    con.execute("CREATE TABLE acad_coord_x (ts INTEGER, desk TEXT, symbol TEXT, voturi REAL, pl REAL, ps REAL, cost REAL, "
                "fund REAL, pstres REAL)")
    con.execute("CREATE TABLE lab_scenarii (ts INTEGER, symbol TEXT, h INTEGER, sp0 REAL, sp1 REAL, fund_pb REAL, brut_pb REAL, "
                "net_long_pb REAL, net_short_pb REAL)")
    con.execute("CREATE TABLE spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, PRIMARY KEY (symbol, ts))")
    for sym in ("XA", "CA"):
        if sym in fara_cotatii:
            continue
        for k in range(-15 * 24, (zile + 2) * 24):
            t = T0 + k * H
            sp = _sp(t)
            con.execute("INSERT INTO spread_istoric VALUES (?,?,?,?,?)", (sym, t, 100 * (1 - sp / 2), 100 * (1 + sp / 2), sp))
    for k in range(zile * 12):
        ts = T0 + k * 2 * H
        sp0, sp1 = _sp(ts), _sp(ts + 6 * H)
        prov = "replay" if ts < T0 + prov_replay_zile * ZI else "shadow_prospectiv"
        for desk, sym in (("E07", "XA"), ("C01", "CA")):
            nl, ns = ES.net_pb(100.0, 100.0, sp0, sp1, 0.0)
            con.execute("INSERT INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)", (ts, sym, 6, sp0, sp1, 0.0, 0.0, float(nl), float(ns)))
            con.execute("INSERT INTO acad_coord_x VALUES (?,?,?,?,?,?,?,?,?)", (ts, desk, sym, 2, 0.6, 0.4, 16 + sp0 * 1e4, 0, 0.2))
            poz = [{"symbol": sym, "sens": 1, "w_cio": 0.1, "w_cro": 0.1}, {"symbol": "ZZ", "sens": -1, "w_cio": 0.1, "w_cro": 0.0}]
            for model in ("coord-ctl-1", "coord-g1"):
                con.execute("INSERT INTO acad_decizii VALUES (?,?,?,?,?,?,?,?)",
                            (ts, desk, model, 6, "LONG", json.dumps(poz if model == "coord-ctl-1" else []), prov, "complete"))
    con.commit()
    return con


def acum_final(zile=ZILE):
    return T0 + zile * ZI + 2 * ZI


def test_descompunerea_exacta_si_sesiunea():
    rng = np.random.default_rng(3)
    for _ in range(300):
        s = int(rng.choice([-1, 1]))
        brut, sp0, sp1, f = rng.normal(0, 300), rng.uniform(0, 0.03), rng.uniform(0, 0.03), rng.normal(0, 20)
        nl, ns = ES.net_pb(100.0, 100.0 * (1 + brut / 1e4), sp0, sp1, f / 1e4)
        c = N.descompune(s, brut, sp0, sp1, f)
        assert abs(c["net"] - (nl if s > 0 else ns)) < 1e-9, (c, nl, ns)
        assert abs(c["mis"] - s * brut) < 1e-9 and abs(c["funding"] + s * f) < 1e-9
        assert c["intrare"] < 0 and c["iesire"] < 0 and c["comision"] < 0
    luni = T0
    assert N.clasa(luni + 15 * H) == "sesiune" and N.clasa(luni + 14 * H + 29 * 60_000) == "afara"
    assert N.clasa(luni + 14 * H + 30 * 60_000) == "sesiune" and N.clasa(luni + 21 * H) == "afara"
    assert N.clasa(luni + 4 * ZI + 20 * H + 59 * 60_000) == "sesiune"            # vineri 20:59
    assert N.clasa(luni + 5 * ZI + 15 * H) == "weekend" and N.clasa(luni + 6 * ZI + 15 * H) == "weekend"
    ok("descompunerea mișcare + intrare + ieșire + comision + funding = eticheta (300 de cazuri, LONG și SHORT); clasele de sesiune")


def test_ctl2_evita_costul_iesirii_in_sesiune():
    con = construieste()
    A = acum_final()
    rez = N.calculeaza(con, A, creat_la=T0 + 3 * ZI)
    t = rez["toate"]
    assert rez["n_pozitii"] == ZILE * 12 and t["rest_descompunere_max_pb"] < 1e-6, (rez["n_pozitii"], t["rest_descompunere_max_pb"])
    d = t["descompunere_usd"]
    assert abs(d["miscare"]) < 1e-6 and d["iesire"] < d["intrare"] < 0 and abs(d["net"] - (d["intrare"] + d["iesire"] + d["comision"])) < 0.02
    c = t["celule"]
    assert c["afara->sesiune"]["iesire_pb"] < -20 and c["afara->afara"]["iesire_pb"] > -6 and c["sesiune->afara"]["intrare_pb"] < -20
    e = t["estimare_iesire"]
    assert e["cotatie_lipsa"] == 0 and e["eroare_abs_mediana_pb"] < 0.01, e
    k = t["ctl2_minus_ctl1"]
    n_as = c["afara->sesiune"]["n"]
    assert k["refuzate"] == n_as == c["afara->sesiune"]["refuzate_ctl2"] and c["sesiune->afara"]["refuzate_ctl2"] == 0, (k, n_as)
    assert k["evitate_pierderi"] == n_as and k["ratate_castiguri"] == 0 and k["evitate_usd"] > 0
    assert abs(k["evitat_din_miscare_usd"]) < 1e-6 and k["evitat_din_executie_usd"] > 0
    assert k["ctl2_usd"] > k["ctl1_usd"] and k["ctl2_pb_pozitie"] > k["ctl1_pb_pozitie"]
    assert k["percentila_fata_de_aleator"] <= 5, k
    p = rez["preinregistrat"]
    assert p["zile"] >= 14 and p["ctl2_minus_ctl1"]["diferenta_zilnica"]["lcb95"] > 0, p["ctl2_minus_ctl1"]
    assert p["verdict"] == rez["verdict"] == "ctl2_adauga_valoare", p["verdict"]
    assert rez["toate_birourile"]["pozitii"] == 2 * ZILE * 12 and rez["birouri"] == ["E07", "E01", "E03"]
    # setul preînregistrat: numai decizii prospective luate după preînregistrare; reluarea e exclusă din prospectiv
    n_rep = 2 * 12
    assert rez["prospectiv"]["pozitii"] == ZILE * 12 - n_rep and p["pozitii"] == ZILE * 12 - 3 * 12
    # o regulă care nu ține seama de sesiune nu e premiată: dacă spreadul e același peste tot, ctl-2 nu refuză nimic
    con2 = construieste()
    con2.execute("UPDATE spread_istoric SET bid = 100 * (1 - 0.0005 / 2), ask = 100 * (1 + 0.0005 / 2), spread = 0.0005")
    con2.execute("UPDATE lab_scenarii SET sp0 = 0.0005, sp1 = 0.0005")
    con2.execute("UPDATE acad_coord_x SET cost = 16 + 5")
    r2 = N.calculeaza(con2, A, creat_la=T0 + 3 * ZI)
    assert r2["toate"]["ctl2_minus_ctl1"]["refuzate"] == 0 and r2["verdict"] == "neconcludent", r2["verdict"]
    ok(f"ctl-2 refuză exact cele {n_as} intrări afară → ieșire în sesiune, evită {k['evitate_usd']} USD din execuție, "
       f"percentila {k['percentila_fata_de_aleator']} față de refuzul aleator; verdict pe setul preînregistrat")


def test_fara_viitor_si_cotatii_lipsa():
    con = construieste()
    A = acum_final()
    tot = N.calculeaza(con, A, creat_la=T0)["n_pozitii"]
    part = N.calculeaza(con, T0 + 5 * ZI, creat_la=T0)["n_pozitii"]
    # deciziile cu T + 7 h ≤ acum și etichetele cu T + 6 h ≤ acum
    assert part == len([k for k in range(ZILE * 12) if T0 + k * 2 * H + 7 * H <= T0 + 5 * ZI]), part
    assert tot == ZILE * 12
    P = N._pozitii(con, A, N.BIROURI)
    Ta = int(P["ts"].iloc[40])
    inainte = float(P.loc[P["ts"] == Ta, "sp1_est"].iloc[0])
    con.execute("UPDATE spread_istoric SET ask = bid * 1.04 WHERE ts > ?", (Ta,))          # viitorul se schimbă brutal
    P2 = N._pozitii(con, A, N.BIROURI)
    assert float(P2.loc[P2["ts"] == Ta, "sp1_est"].iloc[0]) == inainte
    Tb = Ta + 10 * ZI                                                                      # 10 din 14 zile schimbate
    assert float(P2.loc[P2["ts"] == Tb, "sp1_est"].iloc[0]) > float(P.loc[P["ts"] == Tb, "sp1_est"].iloc[0])
    con3 = construieste(fara_cotatii=("XA",))
    r3 = N.calculeaza(con3, A, creat_la=T0)
    e3 = r3["toate"]["estimare_iesire"]
    assert e3["cotatie_lipsa"] == ZILE * 12 and r3["toate"]["ctl2_minus_ctl1"]["refuzate"] == 0
    assert r3["toate_birourile"]["ctl2_minus_ctl1"]["refuzate"] > 0           # C01 are cotații: regula lucrează acolo
    ok("fără viitor: decizii T + 7 h ≤ acum, estimarea ieșirii numai din cotațiile cu ts ≤ T; cotație lipsă = etichetă explicită, decizia martorului")


def test_preinregistrarea_si_laboratorul():
    from pariuai import laborator
    con = construieste()
    N._CACHE.clear()
    r0 = N.pas(con, T0 + 3 * ZI)                                 # preînregistrarea, înaintea intervalului
    row = con.execute("SELECT id, comparatie, creat_la, stare FROM acad_experimente").fetchone()
    assert row[0] == N.ID and N.AMPRENTA_REGULI in row[1] and row[2] == T0 + 3 * ZI and row[3] == "in_desfasurare", row
    assert r0["creat_la"] == T0 + 3 * ZI

    class _L:
        pass
    lab = _L()
    lab.store, lab._erori, lab._n3 = con, set(), {}
    laborator.Laborator._n3_pas(lab, acum_final() - H)
    assert lab._n3.get("versiune") == N.VERSIUNE and not lab._erori, lab._erori
    assert con.execute("SELECT creat_la FROM acad_experimente WHERE id = ?", (N.ID,)).fetchone()[0] == T0 + 3 * ZI   # nu se rescrie
    rz = json.loads(con.execute("SELECT rezultat FROM acad_experimente WHERE id = ?", (N.ID,)).fetchone()[0])
    assert rz["verdict"] == "ctl2_adauga_valoare" and rz["date_sha"] == lab._n3["date_sha"]
    assert con.execute("SELECT COUNT(*) FROM acad_experimente").fetchone()[0] == 1
    src = _metoda(laborator, "Laborator", "step") + _metoda(laborator, "Laborator", "validare_raport")
    assert "self._n3_pas(ts)" in src and '"n3": self._n3' in src
    ok("preînregistrarea scrisă o dată (amprenta regulilor, creat_la neschimbat); laboratorul rulează N3 la bară; „n3” în raport")


if __name__ == "__main__":
    test_descompunerea_exacta_si_sesiunea()
    test_ctl2_evita_costul_iesirii_in_sesiune()
    test_fara_viitor_si_cotatii_lipsa()
    test_preinregistrarea_si_laboratorul()
