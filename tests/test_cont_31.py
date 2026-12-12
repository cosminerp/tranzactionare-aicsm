import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[CONT] 31 — mandatul 10 §2: deciziile politicilor evaluate la prima cotație executabilă de după emitere (la minut), cu
estimările separate de dovezi (`contabilitate_cotatie`, `cotatie-1`).

Adevăr cunoscut, pe o bază sintetică (1–2.12.2026, în trecut la orice oră a rulării): emiterea la T + 4,26 min, intrarea
orară la T + 60 min (regula din `invatare`), rezultatele scrise de codul real (`invatare._maturizeaza`):
  1. AAA LONG: la minut (T + 5 min) prețul e 100, la ora întreagă 102, ieșirea 103 → brut 300,00 pb la minut față de
     98,04 pb la oră; costul rezoluției orare = −201,96 pb − finanțarea în plus [T + 5 min, T + 60 min);
  2. minutul în curs la emitere (început la T + 4 min, deschis la 50) NU se folosește: intrarea e la T + 5 min (100);
  3. piață fără lumânări de 1 minut și piață cu un gol de 8 minute → „numai ora” (cotația orară reală rămâne);
  4. intrarea orară lipsă → ESTIMARE (pol_rezultate.estimare = 1): raportată separat, scoasă din „numai dovezi”;
  5. controlul: netul orar recalculat = pol_rezultate.net_pb (codul real), abatere ≤ 1e-6 pb;
  6. diferența pe zi candidat − campion „ca acum” = invatare.comparatie (codul real), apoi „numai dovezi” și „la prima cotație”;
  7. eticheta orei la finanțare: (intrare, ieșire] față de Kraken [intrare, ieșire) → +4 pb pe AAA (rata 5 pb la ora ieșirii);
  8. reluarea: emiterea = T, minutul nu se folosește;
  9. `pas` (chemat din contabilitate_pereche.pas): un rând în `cont_cotatie`, al doilea pe aceeași cotație nimic; `/api/firma`
     → cotatie; ruta; schema documentată.
Pe codul vechi: ImportError (modulul lipsește), iar `/api/firma` nu are cheia `cotatie`.
Baza de test e în folderul temporar al sistemului; nimic din `date\\` nu se atinge. Nicio conexiune nu rămâne deschisă."""
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pariuai import contabilitate_cotatie as C      # noqa: E402
from pariuai.company import invatare as I            # noqa: E402

H = 3_600_000
MIN = 60_000
ZI = 24 * H
T0 = 1_796_083_200_000            # 1.12.2026 00:00 UTC
TMP = Path(tempfile.mkdtemp(prefix="test_cont_31_"))
PASSED = []
SIMB = ["AAA/USD:USD", "BBB/USD:USD", "CCC/USD:USD", "DDD/USD:USD", "EEE/USD:USD"]
EMIS = 255_600                     # 4,26 minute după T
A, B = "pol-A", "pol-B"


def ok(msg):
    PASSED.append(msg)
    print("  ok:", msg)


def _hour_prices():
    """Prețul orar de bază: 100 pe toate piețele; excepțiile din scenariu."""
    p = {}
    for s in SIMB:
        for i in range(0, 72):
            p[(s, T0 + i * H)] = (100.0, 100.0)            # (o, c)
    T1 = T0 + 11 * H
    p[("AAA/USD:USD", T1 + H)] = (102.0, 102.5)              # bara 12:00: deschide la 102
    p[("AAA/USD:USD", T1 + 2 * H)] = (102.5, 103.0)          # bara 13:00: închide la 103 (ieșirea la 14:00)
    p[("AAA/USD:USD", T1 + 3 * H)] = (103.0, 103.5)          # bara 14:00: închide la 103,5 (pol_rezultate ia ieșirea de aici)
    p[("BBB/USD:USD", T1 + 2 * H)] = (100.0, 101.0)
    p[("CCC/USD:USD", T1 + 2 * H)] = (100.0, 99.0)
    p[("DDD/USD:USD", T1 + H)] = (101.0, 101.0)
    p[("DDD/USD:USD", T1 + 2 * H)] = (101.0, 104.0)
    p[("EEE/USD:USD", T1 - H)] = (100.0, 99.5)               # bara declanșatorului: închide la 99,5 (estimarea)
    p[("EEE/USD:USD", T1 + 2 * H)] = (100.0, 101.5)
    T2 = T1 + ZI
    p[("AAA/USD:USD", T2 - H)] = (200.0, 200.0)
    p[("AAA/USD:USD", T2)] = (200.0, 199.0)
    p[("AAA/USD:USD", T2 + H)] = (196.0, 195.0)              # ora întreagă după emitere: 196
    p[("AAA/USD:USD", T2 + 2 * H)] = (195.0, 194.0)          # ieșirea: 194
    return p


def construieste(cale: Path):
    con = sqlite3.connect(str(cale))
    try:
        con.executescript(I.SCHEMA)
        con.executescript("CREATE TABLE candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts));"
                          "CREATE TABLE candles_1m (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts));"
                          "CREATE TABLE inregistrari (ts INTEGER, symbol TEXT, last REAL, mark REAL, spread REAL, funding REAL, oi REAL, vol24 REAL, PRIMARY KEY (ts, symbol));"
                          "CREATE TABLE funding (symbol TEXT, ts INTEGER, rate REAL, PRIMARY KEY (symbol, ts));"
                          "CREATE TABLE spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, PRIMARY KEY (symbol, ts));"
                          "CREATE TABLE uf_rezultate (event_id TEXT, tinta TEXT, h INTEGER, clasa INTEGER, prima_ora INTEGER, r_pb REAL, scris_la INTEGER, "
                          "PRIMARY KEY (event_id, tinta, h));"
                          "CREATE TABLE acad_puls (cheie TEXT PRIMARY KEY, valoare TEXT, ts INTEGER);")
        p = _hour_prices()
        rows = [(s, t, o, max(o, c), min(o, c), c, 1.0) for (s, t), (o, c) in p.items()
                if not (s == "EEE/USD:USD" and t == T0 + 12 * H)]                     # EEE: lipsește bara de intrare (12:00)
        con.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", rows)
        con.executemany("INSERT INTO inregistrari VALUES (?,?,?,?,?,?,?,?)",
                        [(T0 + i * H, s, 100.0, 100.0, 0.001, 0.0, 1e6, 1e7) for s in SIMB for i in range(0, 60)])
        con.executemany("INSERT INTO spread_istoric VALUES (?,?,?,?,?)",
                        [(s, T0 + i * H, 99.95, 100.05, 0.001) for s in SIMB for i in range(0, 60)])
        T1, T2 = T0 + 11 * H, T0 + 35 * H
        m1 = [("AAA/USD:USD", T1 + 5 * MIN, 100.0), ("AAA/USD:USD", T1 + 6 * MIN, 100.5), ("AAA/USD:USD", T1 + 30 * MIN, 101.0),
              ("CCC/USD:USD", T1 + 13 * MIN, 100.0),                                  # gol de 8 minute după emitere
              ("DDD/USD:USD", T1 + 4 * MIN, 50.0),                                    # minutul în curs la emitere: exclus
              ("DDD/USD:USD", T1 + 5 * MIN, 100.0),
              ("EEE/USD:USD", T1 + 5 * MIN, 100.0),                                   # estimarea rămâne estimare
              ("AAA/USD:USD", T2 + 5 * MIN, 200.0)]
        con.executemany("INSERT INTO candles_1m VALUES (?,?,?,?,?,?,?)", [(s, t, o, o, o, o, 1.0) for s, t, o in m1])
        con.executemany("INSERT INTO funding VALUES (?,?,?)", [("AAA/USD:USD", T1, 0.0001), ("AAA/USD:USD", T1 + H, 0.0001),
                                                               ("AAA/USD:USD", T1 + 2 * H, 0.0001), ("AAA/USD:USD", T1 + 3 * H, 0.0005)])
        con.executemany("INSERT INTO pol_versiuni (pol_id, rol, creat_la) VALUES (?,?,?)", [(A, "campion", T0), (B, "candidat", T0)])
        dec = []
        # (cheie, simbol, zi, țintă A, țintă B, clasa)
        plan = [("k1", "AAA/USD:USD", 0, "LONG", "CASH", 1), ("k2", "BBB/USD:USD", 0, "LONG", "LONG", 1),
                ("k3", "CCC/USD:USD", 0, "SHORT", "SHORT", 2), ("k4", "DDD/USD:USD", 0, "LONG", "CASH", 1),
                ("k5", "EEE/USD:USD", 0, "LONG", "LONG", 1), ("k6", "AAA/USD:USD", 1, "SHORT", "SHORT", 2)]
        for k, s, z, ta, tb, cl in plan:
            tb_ = T0 + 10 * H + z * ZI
            T = tb_ + H
            em = T + EMIS
            ti = ((em + H - 1) // H) * H
            for pol, t in ((A, ta), (B, tb)):
                dec.append((pol, k, s, 3, tb_, em, "shadow_prospectiv", 0.6, 0.6 if t != "SHORT" else 0.4, 50.0, 26.0, 10.0, t,
                            1000.0 if t != "CASH" else 0.0, None, "{}", ti, 0))
            con.execute("INSERT INTO uf_rezultate VALUES (?,?,?,?,?,?,?)", (k, s, 3, cl, None, None, T0))
        # reluarea: emisă la 3 zile după T, intrarea la T (regula din invatare); k8 (T = 12:00) pune 15:00 printre momentele
        # lotului, deci pol_rezultate găsește „ieșirea” zilei 1 (bara care ÎNCEPE la 14:00); ziua 2 n-are vecin → rezultat gol
        for k, tb_ in (("k7", T0 + 10 * H), ("k8", T0 + 11 * H)):
            dec.append((A, k, "AAA/USD:USD", 3, tb_, tb_ + H + 3 * ZI, "replay", 0.6, 0.6, 50.0, 26.0, 10.0, "LONG", 1000.0, None, "{}", tb_ + H, 0))
            con.execute("INSERT INTO uf_rezultate VALUES (?,?,?,?,?,?,?)", (k, "AAA/USD:USD", 3, 1, None, None, T0))
        con.executemany("INSERT INTO pol_decizii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", dec)
        con.commit()
        n = I._maturizeaza(con, T0 + 3 * ZI)                 # codul real scrie pol_rezultate
        con.commit()
        assert n == 14, n
    finally:
        con.close()


CALE = TMP / "memorie.db"


def _e():
    con = sqlite3.connect(str(CALE))
    try:
        d = C.decizii_mature(con, "shadow_prospectiv", [A])
        return C.evalueaza(con, d).set_index("cheie")
    finally:
        con.close()


def test_minut_fata_de_ora():
    e = _e()
    k1 = e.loc["k1"]
    assert k1["clasa"] == "minut" and int(k1["t_min"]) == T0 + 11 * H + 5 * MIN, (k1["clasa"], k1["t_min"])
    assert abs(k1["brut_min_pb"] - 300.0) < 1e-9 and abs(k1["brut_ora_pb"] - (103 / 102 - 1) * 1e4) < 1e-9, (k1["brut_min_pb"], k1["brut_ora_pb"])
    extra = 1.0 * 55 / 60                                     # [T + 5 min, T + 60 min) la rata orei T (1 pb/h)
    assert abs(k1["fu_min_pb"] - (k1["fu_pb"] + extra)) < 1e-9, (k1["fu_min_pb"], k1["fu_pb"])
    # pol_rezultate (codul real) ia ieșirea de la 15:00 (103,5), nu de la 14:00 (103)
    assert abs(k1["net_pb"] - ((103.5 / 102 - 1) * 1e4 - k1["cost_pb"] - k1["fu_pb"])) < 1e-9, k1["net_pb"]
    assert abs(k1["net_ora_pb"] - ((103 / 102 - 1) * 1e4 - k1["cost_pb"] - k1["fu_pb"])) < 1e-9, k1["net_ora_pb"]
    cr = k1["net_ora_pb"] - k1["net_min_pb"]
    assert abs(cr - ((103 / 102 - 1) * 1e4 - 300.0 + extra)) < 1e-9, cr
    assert abs(k1["intarziere_ora_min"] - (60 - 4.26)) < 1e-9 and abs(k1["intarziere_min_min"] - 0.74) < 1e-9
    k6 = e.loc["k6"]                                         # ziua 2, SHORT: 200 la minut, 196 la oră, ieșirea 194
    assert k6["clasa"] == "minut" and abs(k6["brut_min_pb"] - 300.0) < 1e-9 and abs(k6["brut_ora_pb"] - (1 - 194 / 196) * 1e4) < 1e-9
    assert k6["net_pb"] != k6["net_pb"] and bool(k6["rezultat_lipsa"])      # pol_rezultate gol (ziua 2 fără vecin la 15:00)
    ok(f"AAA LONG: brut la minut 300,00 pb față de {k1['brut_ora_pb']:.2f} pb la oră; costul rezoluției orare {cr:.2f} pb "
       f"(finanțarea în plus {extra:.4f} pb); intrarea după emitere 55,74 → 0,74 min")


def test_fara_minut_in_curs_si_goluri():
    e = _e()
    k4 = e.loc["k4"]
    assert k4["clasa"] == "minut" and k4["p_min"] == 100.0 and int(k4["t_min"]) == T0 + 11 * H + 5 * MIN, (k4["p_min"], k4["t_min"])
    assert e.loc["k2", "clasa"] == "ora" and e.loc["k3", "clasa"] == "ora", (e.loc["k2", "clasa"], e.loc["k3", "clasa"])
    assert e.loc["k2", "net_prima_pb"] == e.loc["k2", "net_ora_pb"]
    ok("minutul început înaintea emiterii (deschis la 50) exclus → 100 la T + 5 min; fără lumânări de 1 minut și cu gol de 8 min → numai ora")


def test_estimare_separata_si_control():
    e = _e()
    k5 = e.loc["k5"]
    assert k5["clasa"] == "estimare" and int(k5["est"]) == 1 and k5["net_pb"] == k5["net_pb"], (k5["clasa"], k5["est"])
    assert abs(k5["brut_ora_pb"] - (101.5 / 99.5 - 1) * 1e4) < 1e-9                   # estimarea corectă: închiderea la T
    assert abs(k5["net_pb"] - ((100 / 100 - 1) * 1e4 - k5["cost_pb"] - k5["fu_pb"])) < 1e-9  # pol: închiderile de la T + 1 h și T + h + 1 h
    ab = e["abatere_control_pb"].abs()
    assert ab.notna().sum() == 5 and ab.max() <= 1e-6, ab.to_dict()
    con = sqlite3.connect(str(CALE))
    try:
        r = C.raport(con, acum_ms=T0 + 3 * ZI)
    finally:
        con.close()
    pa = r["provenienta"]["shadow_prospectiv"]["politici"][A]
    assert (pa["minut"], pa["numai_ora"], pa["estimare"], pa["rezultate_lipsa"]) == (3, 2, 1, 1), pa
    cu = pa["cascada_usd"]
    tot = round(float(e["net_usd"].sum()), 2)
    est = round(float(e.loc["k5", "net_usd"]), 2)
    dov = e[e["clasa"] != "estimare"]
    assert abs(cu["1_ca_acum"] - tot) < 0.006 and abs(cu["estimari_separat"] - est) < 0.006, (cu, tot, est)
    assert abs(cu["2_numai_dovezi"] - (tot - est)) < 0.011, cu
    assert abs(cu["3_iesirea_la_T_plus_h"] - float(dov["net_usd_ora"].sum())) < 0.006 and dov["net_usd_ora"].notna().all(), cu
    assert abs(cu["4_prima_cotatie"] - float(dov["net_usd_prima"].sum())) < 0.006, cu
    ctl = r["provenienta"]["shadow_prospectiv"]["control_pol_rezultate"]
    assert ctl["peste_0_01_pb"] == 0 and ctl["decizii"] >= 5 and ctl["rezultate_lipsa"] >= 1, ctl
    ok(f"cascada campionului (USD): ca acum {cu['1_ca_acum']} → numai dovezi {cu['2_numai_dovezi']} → ieșirea la T + h "
       f"{cu['3_iesirea_la_T_plus_h']} → prima cotație {cu['4_prima_cotatie']}; estimări separat {cu['estimari_separat']}; "
       f"controlul față de pol_rezultate (codul real): abatere max {ctl['abatere_max_pb']} pb, rezultate lipsă {ctl['rezultate_lipsa']}")


def test_distincte_si_pereche():
    con = sqlite3.connect(str(CALE))
    try:
        r = C.raport(con, acum_ms=T0 + 3 * ZI)
        cmp = I.comparatie(con, A, B, "shadow_prospectiv")
    finally:
        con.close()
    b = r["provenienta"]["shadow_prospectiv"]
    di = b["distincte"]
    assert di["tranzactii"] == 3 and di["zile"] == 2 and di["cost_rezolutie_pb"] < -100, di
    dz = b["diferenta_pe_zi"]
    assert abs(dz["ca_acum"]["medie_usd"] - cmp["diferenta_pe_zi"]["medie_usd"]) < 0.006, (dz["ca_acum"], cmp["diferenta_pe_zi"])
    assert dz["ca_acum"]["zile"] == cmp["diferenta_pe_zi"]["zile"] == 2
    e = _e()
    u5 = float(e.loc["k5", "net_usd"])                       # ambele politici au estimarea k5 (LONG): se anulează în diferență
    assert abs(dz["numai_dovezi"]["campion_usd"] - (dz["ca_acum"]["campion_usd"] - u5)) < 0.011, dz
    assert dz["estimari"] == {"campion": 1, "candidat": 1}, dz["estimari"]
    # la prima cotație: campionul câștigă k1 + k4 la minut (candidatul e CASH acolo) → diferența scade
    assert dz["dovezi_prima_cotatie"]["campion_usd"] > dz["numai_dovezi"]["campion_usd"], dz
    ok(f"distincte 3 pe 2 zile: costul rezoluției orare {di['cost_rezolutie_pb']} pb; diferența pe zi „ca acum” "
       f"{dz['ca_acum']['medie_usd']} USD = invatare.comparatie {cmp['diferenta_pe_zi']['medie_usd']}; numai dovezi "
       f"{dz['numai_dovezi']['medie_usd']}; la prima cotație {dz['dovezi_prima_cotatie']['medie_usd']}")


def test_eticheta_finantarii_si_reluarea():
    con = sqlite3.connect(str(CALE))
    try:
        r = C.raport(con, acum_ms=T0 + 3 * ZI)
        e = C.evalueaza(con, C.decizii_mature(con, "replay", [A])).set_index("cheie")
    finally:
        con.close()
    f = r["provenienta"]["shadow_prospectiv"]["finantare_eticheta"]
    assert f["decizii_diferite"] == 1 and abs(f["diferenta_usd"] - 0.4) < 1e-9, f    # AAA k1: (13 + 5) − (1 + 1) = +4 pb × 1000 USD
    assert e.loc["k7", "clasa"] == "ora" and e["t_min"].isna().all(), e[["clasa", "t_min"]]
    assert "replay" in r["provenienta"] and r["provenienta"]["replay"]["politici"][A]["minut"] == 0
    ok("eticheta orei: (intrare, ieșire] față de Kraken [intrare, ieșire) → +4 pb / +0,40 USD pe AAA; reluarea: minutul nu se folosește")


def test_pas_din_pereche_si_ruta():
    from pariuai import contabilitate_pereche as CP
    vechi = CP.raport
    CP.raport = lambda con, **k: {"campion": A, "candidat": B, "durata_ms": 1, "provenienta": {}}
    con = sqlite3.connect(str(CALE))
    try:
        CP.pas(con, T0 + 3 * ZI, T0 + 3 * ZI)
        n = con.execute("SELECT COUNT(*) FROM cont_cotatie").fetchone()[0]
        assert n == 1, n
        assert C.pas(con, T0 + 3 * ZI, T0 + 3 * ZI) is None                    # aceeași cotație: nimic nou
        assert con.execute("SELECT COUNT(*) FROM cont_cotatie").fetchone()[0] == 1
        assert con.execute("SELECT COUNT(*) FROM acad_puls WHERE cheie = 'eroare_cotatie'").fetchone()[0] == 0
        u = C.ultimul(con)
        assert u["versiune"] == "cotatie-1" and "campion prospectiv" in u["text"], u.get("text")
    finally:
        CP.raport = vechi
        con.close()
    from pariuai.company import positions as P
    con = sqlite3.connect(str(CALE))
    try:
        P.migreaza(con)
        con.execute("INSERT INTO pm_marcaje (cont, ts, capital, numerar, evaluare, brut, net, stare, detalii) VALUES "
                    "('firma:regula-simpla', ?, 10000, 10000, 0, 0, 0, 'ok', '{}')", (T0,))
        con.commit()
    finally:
        con.close()
    s = P.sumar(CALE, T0 + 3 * ZI)
    assert (s.get("cotatie") or {}).get("versiune") == "cotatie-1", s.get("cotatie")

    class _St:
        path = CALE

    class _Eng:
        store = _St()
    d = C.din_motor(_Eng(), live=True)
    assert d["ultimul"]["versiune"] == "cotatie-1" and d["acum"]["provenienta"]["shadow_prospectiv"]["politici"][A]["decizii"] == 6
    from pariuai import contabilitate_schema as cs
    cols = [c[0] for c in cs.TABELE["cont_cotatie"]["coloane"]]
    con = sqlite3.connect(str(CALE))
    try:
        assert cols == [r[1] for r in con.execute("PRAGMA table_info(cont_cotatie)")], cols
    finally:
        con.close()
    src = (Path(__file__).resolve().parent.parent / "pariuai" / "web.py").read_text(encoding="utf-8")
    assert '"/api/cotatie"' in src
    ok(f"pas din contabilitate_pereche.pas: un rând în cont_cotatie, al doilea pe aceeași cotație nimic; /api/firma → cotatie; "
       f"/api/cotatie (ultimul + live); schema documentată. Text: {u['text'][:120]}…")


if __name__ == "__main__":
    print("[CONT] 31 — mandatul 10 §2: prima cotație executabilă după emitere (minut) și estimările separate de dovezi")
    try:
        construieste(CALE)
        test_minut_fata_de_ora()
        test_fara_minut_in_curs_si_goluri()
        test_estimare_separata_si_control()
        test_distincte_si_pereche()
        test_eticheta_finantarii_si_reluarea()
        test_pas_din_pereche_si_ruta()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"OK — {len(PASSED)} verificări")
