import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[LAB] 28 — N3c (rularea 30): ctl-3 (intrare numai în sesiunea americană) și ctl-4 (intrarea din afara sesiunii amânată
la prima bară din sesiune, fără să taie tranzacții), preînregistrate pe aceleași decizii ale martorului `coord-ctl-1`
(E07/E01/E03), cu martorii lor aleatori și Holm pe familia {ctl-2, ctl-3, ctl-4}.

Pe codul vechi pică: `pariuai.validare_n3c` nu există, laboratorul nu-l rulează și raportul n-are „n3c”."""
import ast
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pariuai import experiment_scenarii as ES  # noqa: E402
from pariuai import validare_n3 as N  # noqa: E402
from pariuai import validare_n3c as C  # noqa: E402

H = 3_600_000
ZI = 24 * H
_z = 1_796_000_000_000 // ZI
Z0 = _z + ((-(_z + 3)) % 7)                    # o zi de luni (1.1.1970 a fost joi)
T0 = Z0 * ZI
ZILE = 20
SP = 0.0005


def ok(m):
    print("OK", m)


def _metoda(cale, clasa, nume):
    """Sursa metodei din fișierul de ACUM (ast), ca să nu depindă de momentul în care alt culoar încarcă fișiere."""
    txt = Path(cale).read_text(encoding="utf-8")
    for n in ast.walk(ast.parse(txt)):
        if isinstance(n, ast.ClassDef) and n.name == clasa:
            for m in n.body:
                if isinstance(m, ast.FunctionDef) and m.name == nume:
                    return ast.get_source_segment(txt, m) or ""
    return ""


def _brut(t, depinde_de_sesiune=True):
    if not depinde_de_sesiune:
        return 0.0
    return 30.0 if N.clasa(t) == "sesiune" else -200.0      # LONG: câștigă intrat în sesiune, pierde în afara ei


def construieste(zile=ZILE, depinde_de_sesiune=True, prov_replay_zile=2):
    """E07 (simbol XA): o decizie LONG a martorului la 2 h, pondere 0,1; etichetele `lab_scenarii` pe FIECARE oră
    (amânarea are nevoie de bara 15:00). Mișcarea la mijloc depinde de clasa de sesiune a intrării."""
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE acad_decizii (ts INTEGER, desk TEXT, model TEXT, h INTEGER, decizie TEXT, pozitii TEXT, "
                "provenienta TEXT, stare TEXT)")
    con.execute("CREATE TABLE acad_coord_x (ts INTEGER, desk TEXT, symbol TEXT, voturi REAL, pl REAL, ps REAL, cost REAL, "
                "fund REAL, pstres REAL)")
    con.execute("CREATE TABLE lab_scenarii (ts INTEGER, symbol TEXT, h INTEGER, sp0 REAL, sp1 REAL, fund_pb REAL, brut_pb REAL, "
                "net_long_pb REAL, net_short_pb REAL)")
    con.execute("CREATE TABLE spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, PRIMARY KEY (symbol, ts))")
    for k in range(-15 * 24, (zile + 5) * 24):
        t = T0 + k * H
        con.execute("INSERT INTO spread_istoric VALUES (?,?,?,?,?)", ("XA", t, 100 * (1 - SP / 2), 100 * (1 + SP / 2), SP))
    for k in range((zile + 4) * 24):
        t = T0 + k * H
        b = _brut(t, depinde_de_sesiune)
        nl, ns = ES.net_pb(100.0, 100.0 * (1 + b / 1e4), SP, SP, 0.0)
        con.execute("INSERT INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)", (t, "XA", 6, SP, SP, 0.0, b, float(nl), float(ns)))
    for k in range(zile * 12):
        ts = T0 + k * 2 * H
        prov = "replay" if ts < T0 + prov_replay_zile * ZI else "shadow_prospectiv"
        con.execute("INSERT INTO acad_coord_x VALUES (?,?,?,?,?,?,?,?,?)", (ts, "E07", "XA", 2, 0.6, 0.4, 100.0, 0, 0.2))
        poz = [{"symbol": "XA", "sens": 1, "w_cio": 0.1, "w_cro": 0.1}]
        con.execute("INSERT INTO acad_decizii VALUES (?,?,?,?,?,?,?,?)",
                    (ts, "E07", "coord-ctl-1", 6, "LONG", json.dumps(poz), prov, "complete"))
    con.commit()
    return con


def acum_final(zile=ZILE):
    return T0 + zile * ZI + 4 * ZI


def test_prima_bara_din_sesiune():
    L = T0                                             # luni 00:00 UTC
    assert C.prima_bara_sesiune(L) == L + 15 * H                       # 14:00 e încă „afară” (sesiunea de la 14:30)
    assert C.prima_bara_sesiune(L + 14 * H) == L + 15 * H
    assert C.prima_bara_sesiune(L + 15 * H) == L + 15 * H and C.prima_bara_sesiune(L + 20 * H) == L + 20 * H
    assert C.prima_bara_sesiune(L + 21 * H) == L + ZI + 15 * H                  # după închidere → a doua zi 15:00
    vin = L + 4 * ZI + 21 * H                                                    # vineri 21:00 → luni 15:00 (66 h)
    assert C.prima_bara_sesiune(vin) == L + 7 * ZI + 15 * H and (C.prima_bara_sesiune(vin) - vin) // H == 66
    assert C.prima_bara_sesiune(L + 5 * ZI + 10 * H) == L + 7 * ZI + 15 * H     # sâmbătă → luni 15:00
    ok("prima bară din sesiune: luni 00/14 → 15:00, 15/20 rămân, 21:00 → a doua zi 15:00, vineri 21:00 → luni (66 h)")


def test_ctl3_ctl4_pe_un_birou_unde_sesiunea_conteaza():
    con = construieste()
    A = acum_final()
    rez = C.calculeaza(con, A, creat_la=T0 + 3 * ZI)
    t = rez["toate"]
    n = ZILE * 12
    assert rez["n_pozitii"] == n == t["pozitii"], (rez["n_pozitii"], t["pozitii"])
    c3, c4 = t["ctl3_minus_ctl1"], t["ctl4_minus_ctl1"]
    n_afara = sum(1 for k in range(n) if N.clasa(T0 + k * 2 * H) != "sesiune")
    assert c3["refuzate"] == n_afara and c3["pastrate"] == n - n_afara and c3["refuzate_pb"] < -200, c3
    assert c3["percentila_fata_de_aleator"] <= 1.0, c3
    # ctl-4 NU taie tranzacții: toate deciziile din afara sesiunii sunt amânate și au eticheta la bara amânată
    assert c4["tranzactii"] == n and c4["amanate"] == n_afara and c4["cotatie_lipsa"] == 0, c4
    assert c4["amanate_ctl1_pb"] < -200 < 0 < c4["amanate_ctl4_pb"], c4
    assert c4["ctl4_usd"] > t["ctl1_usd"] and c4["percentila_fata_de_aleator"] <= 1.0, c4
    # familia Holm (ctl-2 din N3, ctl-3, ctl-4): p ajustat ≥ p, toate trei raportate
    for c in (t["ctl2_minus_ctl1"], c3, c4):
        assert c["p"] is not None and c["holm_p"] >= c["p"] - 1e-12, c
    p = rez["preinregistrat"]
    assert p["zile"] >= 14 and p["ctl4_minus_ctl1"]["diferenta_zilnica"]["lcb95"] > 0, p["ctl4_minus_ctl1"]
    assert rez["verdict"] == {"ctl3": "ctl3_adauga_valoare", "ctl4": "ctl4_adauga_valoare"}, rez["verdict"]
    # setul preînregistrat: numai decizii prospective de după preînregistrare
    assert p["pozitii"] == n - 3 * 12 and rez["prospectiv"]["pozitii"] == n - 2 * 12, (p["pozitii"], rez["prospectiv"]["pozitii"])
    # LONG / SHORT separat
    assert t["long_short"]["long"]["n"] == n and t["long_short"]["short"]["n"] == 0
    ok(f"ctl-3 refuză cele {n_afara} intrări din afara sesiunii (percentila {c3['percentila_fata_de_aleator']}); ctl-4 le "
       f"amână, păstrează {c4['tranzactii']} tranzacții, {c4['amanate_ctl1_pb']} → {c4['amanate_ctl4_pb']} pb, percentila "
       f"{c4['percentila_fata_de_aleator']} față de aceleași amânări la întâmplare; verdicte pe setul preînregistrat")


def test_fara_avantaj_de_sesiune_neconcludent():
    con = construieste(depinde_de_sesiune=False)
    rez = C.calculeaza(con, acum_final(), creat_la=T0 + 3 * ZI)
    c3, c4 = rez["preinregistrat"]["ctl3_minus_ctl1"], rez["preinregistrat"]["ctl4_minus_ctl1"]
    # toate pozițiile pierd la fel: ctl-3 „evită” pierderi doar pentru că taie, iar tăierea aleatoare face la fel
    assert c3["percentila_fata_de_aleator"] > C.PERCENTILA_MAX, c3
    assert abs(c4["diferenta_zilnica"]["total_usd"]) < 1e-6 and c4["amanate_ctl1_pb"] == c4["amanate_ctl4_pb"], c4
    assert rez["verdict"] == {"ctl3": "neconcludent", "ctl4": "neconcludent"}, rez["verdict"]
    ok("fără efect de sesiune: ctl-3 nu bate tăierea aleatoare, ctl-4 nu schimbă nimic → amândouă „neconcludent”")


def test_fara_viitor_si_cotatie_lipsa():
    con = construieste()
    A = T0 + 10 * ZI + 12 * H                           # miercuri 12:00 (săptămâna a doua)
    r1 = C.calculeaza(con, A, creat_la=T0)
    # o decizie intră numai dacă și bara amânată + 7 h ≤ acum (aceleași decizii pentru toate variantele)
    P = C._pozitii(con, A, N.BIROURI)
    assert len(P) and (P["ts"] + 7 * H <= A).all() and (P["t4"] + 7 * H <= A).all()
    # etichetele de după „acum” (inclusiv cele încă nematurizate) schimbate nu mută nimic
    con.execute("UPDATE lab_scenarii SET net_long_pb = net_long_pb + 5000 WHERE ts + 6 * ? > ?", (H, A))
    r2 = C.calculeaza(con, A, creat_la=T0)
    assert r1["date_sha"] == r2["date_sha"] and json.dumps(r1["toate"], sort_keys=True) == json.dumps(r2["toate"], sort_keys=True)
    # eticheta lipsă la bara amânată → `cotatie_lipsa`: varianta păstrează poziția martorului (nu taie, nu inventează)
    t4 = int(P.loc[P["amanare_h"] > 0, "t4"].iloc[0])
    con.execute("DELETE FROM lab_scenarii WHERE ts = ?", (t4,))
    P2 = C._pozitii(con, A, N.BIROURI)
    m = P2["t4"] == t4
    assert m.any() and (P2.loc[m & (P2["amanare_h"] > 0), "eticheta4"] == "cotatie_lipsa").all()
    assert (P2.loc[m & (P2["amanare_h"] > 0), "net4"] == P2.loc[m & (P2["amanare_h"] > 0), "net"]).all()
    ok(f"fără viitor ({len(P)} de decizii cu bara amânată maturizată; etichetele de după „acum” nu mută nimic); "
       "eticheta lipsă la bara amânată → cotatie_lipsa, poziția martorului")


def test_preinregistrarea_o_data_si_laboratorul():
    con = construieste()
    A1 = T0 + 5 * ZI
    con.execute(N.DDL)
    con.execute("INSERT INTO acad_experimente VALUES ('alt', 'x', 'y', 'z', 'w', 1, 'in_desfasurare', NULL)")
    C._CACHE.clear()
    r1 = C.pas(con, A1)
    rows = {r[0]: r for r in con.execute("SELECT id, creat_la, stare, rezultat, comparatie FROM acad_experimente")}
    assert C.ID3 in rows and C.ID4 in rows and rows[C.ID3][1] == rows[C.ID4][1] == A1, rows.keys()
    assert C.AMPRENTA_REGULI in rows[C.ID3][4] and json.loads(rows[C.ID3][3])["versiune"] == "n3c-1"
    r2 = C.pas(con, A1 + 3 * ZI)
    assert con.execute("SELECT creat_la FROM acad_experimente WHERE id = ?", (C.ID4,)).fetchone()[0] == A1
    assert r2["creat_la"] == A1 and r1["creat_la"] == A1
    assert con.execute("SELECT rezultat FROM acad_experimente WHERE id = 'alt'").fetchone()[0] is None   # celelalte rânduri neatinse
    assert con.execute("SELECT COUNT(*) FROM acad_experimente").fetchone()[0] == 3
    # laboratorul rulează N3c la fiecare bară și îl pune în raport (sursa citită din fișierul de acum)
    lab = Path(__file__).resolve().parent.parent / "pariuai" / "laborator.py"
    step = _metoda(lab, "Laborator", "step")
    assert "self._n3c_pas(ts)" in step, "laboratorul nu rulează N3c"
    assert "validare_n3c.pas(" in _metoda(lab, "Laborator", "_n3c_pas")
    txt = lab.read_text(encoding="utf-8")
    assert txt.count('"n3c": self._n3c') >= 2, "raportul laboratorului nu are „n3c”"
    ok("preînregistrarea ctl-3 / ctl-4 scrisă o singură dată (creat_la neschimbat), alte rânduri neatinse; laboratorul o rulează la bară")


if __name__ == "__main__":
    test_prima_bara_din_sesiune()
    test_ctl3_ctl4_pe_un_birou_unde_sesiunea_conteaza()
    test_fara_avantaj_de_sesiune_neconcludent()
    test_fara_viitor_si_cotatie_lipsa()
    test_preinregistrarea_o_data_si_laboratorul()
    print("test_lab_28: toate verificările au trecut")
