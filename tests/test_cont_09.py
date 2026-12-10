import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[CONT] 09 — P0.6: schema datelor (SCHEMA_DATE.md) și controlul C11 care o verifică pe baza reală.

Pe codul vechi pică: nu există `pariuai/contabilitate_schema.py` (niciun tabel descris, nicio unitate, nicio interogare
standard) și testarea controalelor are 11 controale, fără C11.
Pe copia reală din 10.12 05:53 UTC: 44 de tabele, 365 de coloane, toate documentate (plus 8 tabele noi din aceeași dimineață:
comp_*, levier_*, lab_univers, descrise din definițiile lor); 52 de coloane de timp verificate
(43 în ms, 6 în secunde: equity, log, models, lab_incercari, lab_strategii.adaugat, studiu_piete.adaugat), 0 greșite;
16/16 interogări standard rulează (toate împreună sub 0,15 s); verificarea C11 durează 0,01 s.
Rulează: python tests/test_cont_09.py"""
import os
import shutil
import sys
import tempfile

TMP = tempfile.mkdtemp(prefix="pariuai_cont09_")
os.environ["PARIUAI_DATA"] = TMP
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pariuai.contabilitate import Registru  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
T0 = 1796875200000  # 10.12.2026 04:00 UTC
SETARI = {"mod": "simulare", "capital_simulare": 10000.0, "levier_global": 3, "risc_pe_tranzactie_pct": 1.0,
          "stop_zilnic_pct": 3.0, "stop_total_pct": 10.0, "acoperire_btc": True}


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _store(tag):
    """Baza creată cu instrucțiunile CREATE TABLE ale aplicației (nu cu documentația), ca verificarea să nu fie circulară."""
    from pariuai import contabilitate_controale as cc, cost, experiment_scenarii as es, neuronal
    st = Store(os.path.join(TMP, f"{tag}.db"))
    Registru(st)  # jurnal_contabil, reconciliere, executii
    st.execute(cc.SCHEMA)
    st.execute("CREATE TABLE IF NOT EXISTS acoperire (ts INTEGER, symbol TEXT, delta REAL, price REAL, pnl REAL, fee REAL, mode TEXT)")
    st.execute(cost.SCHEMA_SPREAD)
    st.execute(es.SCHEMA_SCENARII)
    st.execute(es.SCHEMA_DECIZIE)
    st.conn.executescript(neuronal.SCHEMA + neuronal.SCHEMA_1M)
    st.conn.executescript(neuronal.SCHEMA.replace("neuronal_pred", "neuronal_pred_1m")
                          .replace("neuronal_istoric", "neuronal_istoric_1m"))
    # tabelele noi din 10.12 dimineață, cu definiția modulelor lor (dacă modulele sunt în această versiune)
    for mod, attr in (("pariuai.levier", "SCHEMA"), ("pariuai.company.orchestration", "SCHEMA"),
                      ("pariuai.validare_oportunitati", "SCHEMA_UNIVERS")):
        try:
            import importlib
            st.conn.executescript(getattr(importlib.import_module(mod), attr))
        except ImportError:
            pass
    return st


def test_documentatia_acopera_schema_aplicatiei():
    from pariuai import contabilitate_schema as cs
    st = _store("curat")
    r = cs.verifica(st)
    assert r["tabele"] >= 22 and r["tabele_documentate"] == r["tabele"], r
    assert r["coloane_documentate"] == r["coloane"] and not r["coloane_disparute"], r
    assert r["exceptii"] == [], r["exceptii"]
    # fiecare unitate folosită e explicată; tabelele cheie ale contabilității sunt descrise complet
    folosite = {u for d in cs.TABELE.values() for _, u, _ in d["coloane"]}
    assert folosite <= set(cs.UNITATI), folosite - set(cs.UNITATI)
    for t in ("jurnal_contabil", "reconciliere", "executii", "controale_test", "trades", "equity", "acoperire"):
        d = cs.TABELE[t]
        assert d["scrie"] and d["regim"] and d["scop"] and all(x for _, _, x in d["coloane"]), t
    secunde = sorted(f"{t}.{c}" for t, d in cs.TABELE.items() for c, u, _ in d["coloane"] if u == "s")
    assert secunde == ["equity.ts", "lab_incercari.ts", "lab_strategii.adaugat", "log.ts", "models.ts",
                       "studiu_piete.adaugat"], secunde
    assert len(cs.TABELE) >= 52 and len(cs.INTEROGARI) == 16   # 44 pe copia de la 05:53 + 8 noi (comp_*, levier_*, lab_univers)
    ok(f"{r['tabele']} tabele create de codul aplicației: toate documentate ({r['coloane']} coloane, 0 excepții); "
       f"timpul în secunde doar în cele 6 coloane știute")


def test_abaterile_sunt_prinse():
    from pariuai import contabilitate_schema as cs
    st = _store("abateri")
    st.execute("INSERT INTO equity VALUES (?,?,?)", (T0 // 1000, "simulare", 10000.0))  # corect: secunde
    st.execute("INSERT INTO reconciliere VALUES (?,?,?,?,?,?,?)", (T0, "simulare", 1.0, 1.0, 0.0, 1, 1))
    assert cs.verifica(st)["exceptii"] == []
    # 1) un culoar adaugă un tabel și o coloană fără să le descrie
    st.execute("CREATE TABLE tabel_nou (ts INTEGER, x REAL)")
    st.execute("ALTER TABLE trades ADD COLUMN eticheta TEXT")
    # 2) secunde într-o coloană de ms, ms într-una de secunde, o zi greșită
    st.execute("INSERT INTO reconciliere VALUES (?,?,?,?,?,?,?)", (T0 // 1000 + 3600, "simulare", 1.0, 1.0, 0.0, 1, 1))
    st.execute("INSERT INTO equity VALUES (?,?,?)", (T0 + H, "simulare", 10000.0))
    st.execute("INSERT INTO controale_test VALUES (?,?,?,?,?,?,?,?)", ("10.12.2026", "C0", T0, "x", 1, 0, "eficient", "{}"))
    # 3) o coloană documentată dispare (redenumire): interogarea standard care o folosește nu mai rulează
    st.execute("ALTER TABLE executii RENAME COLUMN cost_model_usd TO cost_model")
    r = cs.verifica(st)
    e = r["exceptii"]
    assert "tabel nedocumentat: tabel_nou" in e, e
    assert "coloană nedocumentată: trades.eticheta" in e and "coloană nedocumentată: executii.cost_model" in e, e
    assert "coloană dispărută: executii.cost_model_usd" in e, e
    assert any(x.startswith("unitate: reconciliere.ts: 1796878800 nu e în ms") for x in e), e
    assert any(x.startswith("unitate: equity.ts: 1796878800000 nu e în s") for x in e), e
    assert any(x.startswith("unitate: controale_test.zi: 10.12.2026") for x in e), e
    assert any(x.startswith("interogarea cost_executie:") for x in e), e
    assert r["interogari_ok"] == r["interogari_verificate"] - 1 and r["tabele_documentate"] == r["tabele"] - 1, r
    assert r["interogari_rele"] == ["interogarea cost_executie: no such column: cost_model_usd"], r
    assert len(e) == 8, e
    ok("prinse: tabel și coloană nedocumentate, coloană redenumită (+ interogarea ei), secunde ↔ ms, zi greșită (8 excepții)")


def test_c11_in_testarea_controalelor():
    from pariuai import contabilitate_controale as cc, contabilitate_schema as cs
    st = _store("c11")
    st.executemany("INSERT INTO reconciliere VALUES (?,?,?,?,?,?,?)", [(T0, "simulare", 1.0, 1.0, 0.0, 1, 1),
                                                                     (T0 + H, "simulare", 1.0, 1.0, 0.0, 1, 1)])
    t = cc.TesterControale(st)
    rez = t.testeaza("simulare", SETARI, {}, {}, {}, acum_ms=T0 + H + 600_000)
    c11 = [r for r in rez["controale"] if r["control"] == "C11"][0]
    v = cs.verifica(st)
    assert [r["control"] for r in rez["controale"]][-1] == "C11" and len(rez["controale"]) == 12
    assert c11["rezultat"] == "eficient" and c11["exceptii"] == 0, c11
    k = c11["cifra"]   # populația: tabelele + coloanele de timp cu date + interogările ale căror tabele există
    assert c11["populatie"] == k["tabele"] + k["coloane_timp_verificate"] + k["interogari_verificate"], c11
    assert k["tabele"] == v["tabele"] and k["coloane_timp_verificate"] >= 1, (k, v)
    assert c11["cifra"]["interogari_ok"] == v["interogari_verificate"] >= 13, c11   # 3 cer tabele de laborator / știri
    assert c11["cifra"]["tabele_documentate"] == v["tabele"], c11
    # un tabel nou nedocumentat: deficiență, o singură dată în log, rândul C11 în controale_test
    st.execute("CREATE TABLE experiment_x (ts INTEGER)")
    rez2 = t.testeaza("simulare", SETARI, {}, {}, {}, acum_ms=T0 + H + 700_000)
    t.testeaza("simulare", SETARI, {}, {}, {}, acum_ms=T0 + H + 800_000)
    c11b = [r for r in rez2["controale"] if r["control"] == "C11"][0]
    assert c11b["rezultat"] == "deficiență" and c11b["detalii"] == ["tabel nedocumentat: experiment_x"], c11b
    loguri = [m for (m,) in st.query("SELECT msg FROM log WHERE level='warn'") if "C11" in m]
    assert len(loguri) == 1 and "experiment_x" in loguri[0], loguri
    row = st.query("SELECT rezultat, exceptii FROM controale_test WHERE control='C11'")
    assert row == [("deficiență", 1)], row
    ok(f"C11 în testarea controalelor: eficient pe baza curată (populație {c11['populatie']}), deficiență la un tabel "
       f"nedocumentat, o singură dată în log")


def test_interogarile_standard_pe_date_sintetice():
    from pariuai import contabilitate_schema as cs
    st = _store("interogari")
    ts = T0 + 600_000
    st.execute("INSERT INTO trades (id, symbol, side, size, leverage, entry_ts, entry, stop, exit_ts, exit, pnl, reason, "
               "mode, why) VALUES (1,'ETH/USD:USD','long',1,3,?,3000,2940,?,2990,-10.0,'timp expirat','simulare','t')",
               (T0, T0 + 6 * H))
    rows = [(T0 - H, "simulare", None, "capital_initial", 10000.0, None, None),
            (T0, "simulare", "ETH/USD:USD", "comision_intrare", -1.5, 1, None),
            (T0 + H, "simulare", "ETH/USD:USD", "finantare", -0.2, 1, None),
            (T0 + 6 * H, "simulare", "ETH/USD:USD", "pnl_realizat", -10.0, 1, None),
            (T0 + 6 * H, "simulare", "ETH/USD:USD", "comision_iesire", -1.495, 1, None)]
    st.executemany("INSERT INTO jurnal_contabil (ts, mod, simbol, tip, suma_usd, trade_id, nota) VALUES (?,?,?,?,?,?,?)", rows)
    st.execute("INSERT INTO equity VALUES (?,?,?)", (ts // 1000, "simulare", 9987.0))
    st.execute("INSERT INTO log VALUES (?,?,?)", (ts // 1000, "warn", "test"))
    # tabelele de laborator și de știri se creează în constructorii lor (laborator.py, news.py): aceeași definiție aici
    st.execute("CREATE TABLE IF NOT EXISTS lab_strategii (id TEXT PRIMARY KEY, nume TEXT, params TEXT, adaugat INTEGER, "
               "activ INTEGER DEFAULT 1, sursa TEXT)")
    st.execute("CREATE TABLE IF NOT EXISTS lab_tranzactii (strategie TEXT, symbol TEXT, side INTEGER, t0 INTEGER, t1 INTEGER, "
               "ret REAL, pnl REAL, motiv TEXT)")
    st.execute("CREATE TABLE IF NOT EXISTS stiri_vazute (id TEXT, sursa TEXT, ts INTEGER, first_seen INTEGER, titlu TEXT, "
               "simboluri TEXT, legata INTEGER, rezumat TEXT, PRIMARY KEY (id, sursa))")
    st.execute("INSERT INTO lab_strategii VALUES ('s1', 'Top 2', '{}', ?, 1, 'exp')", (T0 // 1000,))
    st.executemany("INSERT INTO lab_tranzactii VALUES (?,?,?,?,?,?,?,?)",
                   [("s1", "A/USD:USD", -1, T0, T0 + 6 * H, 0.01, 3.0, "timp"),
                    ("s1", "B/USD:USD", 1, T0, T0 + 6 * H, -0.02, -6.0, "stop")])
    assert cs.verifica(st)["interogari_verificate"] == 16
    con = st.conn
    rez = {}
    for nume, _, sql, par in cs.INTEROGARI:
        rez[nume] = con.execute(sql, par).fetchall()   # toate rulează pe baza aplicației, nu doar se compilează
    assert rez["sold_registru"] == [("simulare", 9986.805, 5)], rez["sold_registru"]
    net = rez["net_pe_tranzactie"]
    assert len(net) == 1 and net[0][5] == -10.0 and abs(net[0][6] - (-13.195)) < 1e-9, net
    assert rez["net_pe_latura"] == [("long", 1, -13.2)], rez["net_pe_latura"]
    assert rez["finantare_pe_tranzactie"] == [(1, "ETH/USD:USD", 1, -0.2)], rez["finantare_pe_tranzactie"]
    assert rez["capital_48h"] == [(ts // 1000 * 1000, 9987.0)] and rez["avertismente_24h"][0][0] == ts // 1000 * 1000
    assert rez["laborator_pe_strategie"] == [("Top 2", "s1", 2, 1, 1, -3.0, -50.0, 0.5)], rez["laborator_pe_strategie"]
    zile = {(z, t) for z, t, _, _ in rez["registru_pe_zi_si_tip"]}
    assert ("2026-12-10", "pnl_realizat") in zile and ("2026-12-10", "capital_initial") in zile, zile
    ok("cele 16 interogări rulează; netul tranzacției = pnl -10,00 + comisioane -2,995 + funding -0,20 = -13,195 "
       "(trades.pnl ar fi arătat -10,00); timpul în secunde se convertește în ms")


def test_schema_date_md():
    from pariuai import contabilitate_schema as cs
    st = _store("md")
    md = cs.genereaza_md(cs.verifica(st))
    for t in cs.TABELE:
        assert f"\n### {t}\n" in md, t
    for nume, _, sql, _ in cs.INTEROGARI:
        assert f"### {nume}" in md and sql in md, nume
    assert "C11" in md and "SECUNDE" in md and "Ultima verificare pe baza reală:" in md and "Capcane" in md
    assert md.count("\n| `") == sum(len(d["coloane"]) for d in cs.TABELE.values())
    ok(f"SCHEMA_DATE.md: {len(cs.TABELE)} tabele, {md.count(chr(10) + '| `')} coloane cu unitate și sens, "
       f"{len(cs.INTEROGARI)} interogări standard, capcanele de unitate")


if __name__ == "__main__":
    print("[CONT] 09 — P0.6: schema datelor și controlul C11")
    try:
        test_documentatia_acopera_schema_aplicatiei()
        test_abaterile_sunt_prinse()
        test_c11_in_testarea_controalelor()
        test_interogarile_standard_pe_date_sintetice()
        test_schema_date_md()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"\nTOATE TESTELE [CONT] 09 AU TRECUT ({len(PASSED)})")
