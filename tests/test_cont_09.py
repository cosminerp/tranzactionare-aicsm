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
[CONT] rularea 10 (10.12): verificările pe baza din 10.12 (instrucțiunile CREATE ale bazei reale, `SCHEMA_10_12`), iar
abaterile se măsoară față de starea de pornire. Un tabel sau o coloană pe care alt culoar le adaugă mâine în codul lui nu
mai pică acest test (doar C11 le arată, ca „documentație incompletă”); vezi `test_cont_11.py`.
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


# baza reală de pe calculatorul lui Cosmin, 10.12.2026 07:52 UTC (`memorie.db` + WAL): instrucțiunile CREATE TABLE ale ei,
# așa cum le-a scris aplicația (52 de tabele, 441 de coloane). Fixe: ce adaugă alte culoare după 10.12 nu schimbă testul.
SCHEMA_10_12 = """
CREATE TABLE acoperire (ts INTEGER, symbol TEXT, delta REAL, price REAL, pnl REAL, fee REAL, mode TEXT)
CREATE TABLE beculete (ts INTEGER, symbol TEXT, semnal REAL, verzi INTEGER, rosii INTEGER, lumini TEXT, pret REAL, spread REAL, PRIMARY KEY (ts, symbol))
CREATE TABLE candles ( symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts))
CREATE TABLE candles_1m (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts))
CREATE TABLE candles_studiu (symbol TEXT, ts INTEGER, c REAL, PRIMARY KEY (symbol, ts))
CREATE TABLE comp_cicluri (ts INTEGER PRIMARY KEY, brut_cio REAL, brut_cro REAL, verdict TEXT, motive TEXT, conflicte TEXT, motiv_cio TEXT, limite TEXT, n_eligibile INTEGER, scris_la INTEGER, net_companie_pb REAL, net_generatie_pb REAL, net_aleator_pb REAL, aleator_p REAL, evaluat_la INTEGER)
CREATE TABLE comp_instrumente (symbol TEXT PRIMARY KEY, desk TEXT, clasa TEXT, prima_data INTEGER)
CREATE TABLE comp_oportunitati (ts INTEGER, desk TEXT, symbol TEXT, sens INTEGER, h INTEGER, mu_pb REAL, q05_pb REAL, q95_pb REAL, p_net_pozitiv REAL, incertitudine_pb REAL, evidenta INTEGER, model TEXT, experiment INTEGER, spread REAL, realizat_pb REAL, schema INTEGER, PRIMARY KEY (ts, desk, symbol, sens))
CREATE TABLE comp_portofoliu (ts INTEGER, symbol TEXT, sens INTEGER, desk TEXT, mu_pb REAL, w_cio REAL, w_cro REAL, realizat_pb REAL, PRIMARY KEY (ts, symbol, sens))
CREATE TABLE comp_puls (ts INTEGER, desk TEXT, stare TEXT, n_instrumente INTEGER, n_eligibile INTEGER, n_idei INTEGER, n_experiment INTEGER, evidenta INTEGER, scris_la INTEGER, PRIMARY KEY (ts, desk))
CREATE TABLE controale_test ( zi TEXT, control TEXT, ts INTEGER, nume TEXT, populatie INTEGER, exceptii INTEGER, rezultat TEXT, detalii TEXT, PRIMARY KEY (zi, control))
CREATE TABLE daily (ticker TEXT, d TEXT, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (ticker, d))
CREATE TABLE equity (ts INTEGER, mode TEXT, equity REAL, PRIMARY KEY (ts, mode))
CREATE TABLE executii ( ts INTEGER, mod TEXT, simbol TEXT, trade_id INTEGER, faza TEXT, sens INTEGER, cantitate REAL, pret_ref REAL, mijloc REAL, sursa_mijloc TEXT, pret_executie REAL, spread REAL, cost_usd REAL, cost_model_usd REAL)
CREATE TABLE funding (symbol TEXT, ts INTEGER, rate REAL, PRIMARY KEY (symbol, ts))
CREATE TABLE inregistrari (ts INTEGER, symbol TEXT, last REAL, mark REAL, spread REAL, funding REAL, oi REAL, vol24 REAL, PRIMARY KEY (ts, symbol))
CREATE TABLE intentii (id TEXT PRIMARY KEY, ts INTEGER, symbol TEXT, side TEXT, amount REAL, type TEXT, price REAL, status TEXT, info TEXT)
CREATE TABLE jurnal_ai ( ts INTEGER, symbol TEXT, semnal REAL, consens REAL, vol24 REAL, atr_pct REAL, spread REAL, clasa_cod REAL, regim REAL, ora REAL, trend REAL, revenire REAL, relatii REAL, stiri REAL, maestri REAL, ml REAL, kronos REAL, istoric REAL, price REAL, horizon INTEGER, realized REAL, evaluated INTEGER DEFAULT 0, PRIMARY KEY (ts, symbol))
CREATE TABLE jurnal_ai_tranzactii (trade_id INTEGER PRIMARY KEY, ts INTEGER, symbol TEXT, side TEXT, invatare INTEGER, ore REAL, miscare_pb REAL, sursa TEXT, btc_pb REAL, beta REAL, factor_pb REAL, propriu_pb REAL, stiri_piata INTEGER, stiri_macro INTEGER, stire TEXT, voci_corecte TEXT, voci_gresite TEXT, latura_corecta INTEGER, pnl REAL, text TEXT)
CREATE TABLE jurnal_contabil ( id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER, mod TEXT, simbol TEXT, tip TEXT, suma_usd REAL, trade_id INTEGER, nota TEXT)
CREATE TABLE lab_baza (ts INTEGER, symbol TEXT, perp REAL, idx REAL, PRIMARY KEY (ts, symbol))
CREATE TABLE lab_capital (strategie TEXT, zi TEXT, equity REAL, PRIMARY KEY (strategie, zi))
CREATE TABLE lab_incercari (id TEXT PRIMARY KEY, ts INTEGER, culoar TEXT, experiment TEXT, nume TEXT, set_date TEXT, metrica TEXT, valoare REAL, n INTEGER, sharpe_zi REAL, zile INTEGER, verdict TEXT)
CREATE TABLE lab_mijloc (strategie TEXT, symbol TEXT, side INTEGER, t0 INTEGER, t1 INTEGER, notional REAL, pnl REAL, pnl_mijloc REAL, motiv TEXT)
CREATE TABLE lab_scenarii (ts INTEGER, symbol TEXT, h INTEGER, sp0 REAL, sp1 REAL, fund_pb REAL, brut_pb REAL, net_long_pb REAL, net_short_pb REAL, PRIMARY KEY (ts, symbol, h)) WITHOUT ROWID
CREATE TABLE lab_scenarii_decizie (ts INTEGER, symbol TEXT, mid0 REAL, ansamblu REAL, rang REAL, retea REAL, trend REAL, revenire REAL, relatii REAL, stiri REAL, maestri REAL, ml REAL, istoric REAL, exec_latura INTEGER, exec_invatare INTEGER, kronos REAL, kronos_stare TEXT, PRIMARY KEY (ts, symbol)) WITHOUT ROWID
CREATE TABLE lab_strategii (id TEXT PRIMARY KEY, nume TEXT, params TEXT, adaugat INTEGER, activ INTEGER DEFAULT 1, sursa TEXT)
CREATE TABLE lab_tranzactii (strategie TEXT, symbol TEXT, side INTEGER, t0 INTEGER, t1 INTEGER, ret REAL, pnl REAL, motiv TEXT)
CREATE TABLE lab_univers (ts INTEGER, univ TEXT, simboluri TEXT, PRIMARY KEY (ts, univ)) WITHOUT ROWID
CREATE TABLE levier_istoric (ts INTEGER PRIMARY KEY, neuroni INTEGER, incercari INTEGER, acceptat INTEGER, g_validare REAL, g_fix REAL, g_aleator REAL, mult_mediu REAL, intra_pct REAL, randuri INTEGER, randuri_val INTEGER, secunde REAL)
CREATE TABLE levier_umbra (ts INTEGER, symbol TEXT, latura INTEGER, mult REAL, mu_r REAL, risc_pb REAL, executat INTEGER, realizat_pb REAL, realizat_r REAL, PRIMARY KEY (ts, symbol, latura)) WITHOUT ROWID
CREATE TABLE log (ts INTEGER, level TEXT, msg TEXT)
CREATE TABLE macro (serie TEXT, d TEXT, val REAL, PRIMARY KEY (serie, d))
CREATE TABLE macro_sursa (serie TEXT PRIMARY KEY, sursa TEXT)
CREATE TABLE migrari (nume TEXT PRIMARY KEY, ts INTEGER)
CREATE TABLE models ( version INTEGER PRIMARY KEY, ts INTEGER, status TEXT, auc REAL, sharpe REAL, dsr REAL, trials INTEGER, n_rows INTEGER, note TEXT)
CREATE TABLE neuronal_istoric (ts INTEGER PRIMARY KEY, neuroni INTEGER, incercari INTEGER, acceptat INTEGER, ic_validare REAL, ic_live_24h REAL, n_live_24h INTEGER, directie_live_24h REAL, randuri INTEGER, secunde REAL)
CREATE TABLE neuronal_istoric_1m (ts INTEGER PRIMARY KEY, neuroni INTEGER, incercari INTEGER, acceptat INTEGER, ic_validare REAL, ic_live_24h REAL, n_live_24h INTEGER, directie_live_24h REAL, randuri INTEGER, secunde REAL)
CREATE TABLE neuronal_pred (ts INTEGER, symbol TEXT, pred REAL, realizat REAL, PRIMARY KEY (ts, symbol))
CREATE TABLE neuronal_pred_1m (ts INTEGER, symbol TEXT, pred REAL, realizat REAL, PRIMARY KEY (ts, symbol))
CREATE TABLE news ( id TEXT PRIMARY KEY, ts INTEGER, title TEXT, source TEXT, url TEXT, symbols TEXT, sentiment REAL, category TEXT, importance REAL, avail_ts INTEGER, received_ts INTEGER)
CREATE TABLE ponderi_decizie (ts INTEGER PRIMARY KEY, regim INTEGER, ponderi TEXT, jumatate INTEGER, versiune INTEGER)
CREATE TABLE predictions ( id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER, symbol TEXT, voice TEXT, horizon INTEGER, signal REAL, expected REAL, price REAL, realized REAL, evaluated INTEGER DEFAULT 0, regime INTEGER DEFAULT -1)
CREATE TABLE reactions ( news_id TEXT, symbol TEXT, category TEXT, sent_sign INTEGER, asset_class TEXT, r1 REAL, r24 REAL, r168 REAL, PRIMARY KEY (news_id, symbol))
CREATE TABLE reconciliere ( ts INTEGER, mod TEXT, sold_registru REAL, numerar REAL, abatere REAL, inregistrari INTEGER, ok INTEGER)
CREATE TABLE retea_invatare (ts INTEGER, latura INTEGER, sursa TEXT, symbol TEXT, scor REAL, spread REAL, eligibile INTEGER, PRIMARY KEY (ts, latura, sursa))
CREATE TABLE spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, PRIMARY KEY (symbol, ts))
CREATE TABLE stiri_vazute (id TEXT, sursa TEXT, ts INTEGER, first_seen INTEGER, titlu TEXT, simboluri TEXT, legata INTEGER, rezumat TEXT, PRIMARY KEY (id, sursa))
CREATE TABLE studiu_piete (symbol TEXT PRIMARY KEY, sursa TEXT, nume TEXT, adaugat INTEGER, ultima INTEGER, eroare TEXT)
CREATE TABLE studiu_pozitii (symbol TEXT, side INTEGER, t0 INTEGER, t1 INTEGER, ret REAL, motiv TEXT, semnal REAL, consens REAL, vol24 REAL, atr_pct REAL, spread REAL, clasa TEXT, regim REAL, ora REAL, miscare REAL, trend REAL, revenire REAL, relatii REAL, stiri REAL, maestri REAL, ml REAL, kronos REAL, istoric REAL)
CREATE TABLE surse_stiri (cheie TEXT PRIMARY KEY, sursa TEXT, url TEXT, cereri INTEGER, reusite INTEGER, ultima_incercare INTEGER, ultima_reusita INTEGER, http INTEGER, eroare TEXT, itemi INTEGER, cea_mai_noua_pub INTEGER, ms INTEGER)
CREATE TABLE trades ( id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT, side TEXT, size REAL, leverage REAL, entry_ts INTEGER, entry REAL, stop REAL, target REAL, exit_ts INTEGER, exit REAL, pnl REAL, reason TEXT, mode TEXT, why TEXT)
"""


def _baza_10_12(tag):
    """Baza din 10.12 (nu din documentație, ca verificarea să nu fie circulară), deschisă prin `Store` și `Registru`, ca
    în aplicație: un tabel nou din `store.py` (alt culoar, după 10.12) apare în plus și se măsoară ca stare de pornire."""
    import sqlite3
    cale = os.path.join(TMP, f"{tag}.db")
    con = sqlite3.connect(cale)
    for instr in SCHEMA_10_12.strip().splitlines():
        con.execute(instr)
    con.commit()
    con.close()
    st = Store(cale)
    Registru(st)
    return st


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
    st = _baza_10_12("curat")
    r = cs.verifica(st)
    noi = set(r["tabele_nedocumentate"])                 # tabele din store.py apărute după 10.12 (alt culoar)
    assert r["tabele"] - len(noi) == 52 and r["tabele_documentate"] == 52, r
    assert r["coloane_documentate"] == 443 and not r["coloane_disparute"] and not r["coloane_nedocumentate"], r  # +2: lab_scenarii_decizie.kronos, kronos_stare (M15)
    assert [e for e in r["exceptii"] if not e.startswith("tabel nedocumentat:")] == [], r["exceptii"]
    assert r["interogari_verificate"] == r["interogari_ok"] == len(cs.INTEROGARI), r
    # pe instrucțiunile CREATE din codul de acum: ce e nou față de 10.12 e doar raportat (C11), nu pică testul
    v = cs.verifica(_store("cod_acum"))
    print(f"    cod de acum: {v['tabele_documentate']}/{v['tabele']} tabele, {v['coloane_documentate']}/{v['coloane']} "
          f"coloane documentate; de documentat: {v['tabele_nedocumentate'] + v['coloane_nedocumentate']}")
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
    ok(f"baza din 10.12: 52/52 tabele și 441/441 coloane documentate, {r['interogari_ok']} interogări compilate; "
       f"timpul în secunde doar în cele 6 coloane știute")


def test_abaterile_sunt_prinse():
    from pariuai import contabilitate_schema as cs
    st = _baza_10_12("abateri")
    st.execute("INSERT INTO equity VALUES (?,?,?)", (T0 // 1000, "simulare", 10000.0))  # corect: secunde
    st.execute("INSERT INTO reconciliere VALUES (?,?,?,?,?,?,?)", (T0, "simulare", 1.0, 1.0, 0.0, 1, 1))
    b = cs.verifica(st)   # starea de pornire: doar tabele noi din store.py, dacă alt culoar a adăugat după 10.12
    assert all(x.startswith("tabel nedocumentat:") for x in b["exceptii"]), b["exceptii"]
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
    e = [x for x in r["exceptii"] if x not in b["exceptii"]]
    assert "tabel nedocumentat: tabel_nou" in e, e
    assert "coloană nedocumentată: trades.eticheta" in e and "coloană nedocumentată: executii.cost_model" in e, e
    assert "coloană dispărută: executii.cost_model_usd" in e, e
    assert any(x.startswith("unitate: reconciliere.ts: 1796878800 nu e în ms") for x in e), e
    assert any(x.startswith("unitate: equity.ts: 1796878800000 nu e în s") for x in e), e
    assert any(x.startswith("unitate: controale_test.zi: 10.12.2026") for x in e), e
    assert any(x.startswith("interogarea cost_executie:") for x in e), e
    assert r["interogari_ok"] == r["interogari_verificate"] - 1, r
    assert r["tabele"] - r["tabele_documentate"] == b["tabele"] - b["tabele_documentate"] + 1, r
    assert r["interogari_rele"] == ["interogarea cost_executie: no such column: cost_model_usd"], r
    assert len(e) == 8, e
    ok("prinse: tabel și coloană nedocumentate, coloană redenumită (+ interogarea ei), secunde ↔ ms, zi greșită (8 excepții)")


def test_c11_in_testarea_controalelor():
    from pariuai import contabilitate_controale as cc, contabilitate_schema as cs
    st = _baza_10_12("c11")
    st.executemany("INSERT INTO reconciliere VALUES (?,?,?,?,?,?,?)", [(T0, "simulare", 1.0, 1.0, 0.0, 1, 1),
                                                                     (T0 + H, "simulare", 1.0, 1.0, 0.0, 1, 1)])
    b = cs.verifica(st)["exceptii"]   # [] pe baza din 10.12; tabele noi din store.py dacă alt culoar le-a adăugat
    t = cc.TesterControale(st)
    rez = t.testeaza("simulare", SETARI, {}, {}, {}, acum_ms=T0 + H + 600_000)
    c11 = [r for r in rez["controale"] if r["control"] == "C11"][0]
    v = cs.verifica(st)
    assert [r["control"] for r in rez["controale"]][-1] == "C11" and len(rez["controale"]) == 12
    assert c11["rezultat"] == ("eficient" if not b else cc.DOC_INCOMPLETA) and c11["exceptii"] == len(b), c11
    k = c11["cifra"]   # populația: tabelele + coloanele de timp cu date + interogările ale căror tabele există
    assert c11["populatie"] == k["tabele"] + k["coloane_timp_verificate"] + k["interogari_verificate"], c11
    assert k["tabele"] == v["tabele"] and k["coloane_timp_verificate"] >= 1, (k, v)
    assert c11["cifra"]["interogari_ok"] == v["interogari_verificate"] == 16, c11
    # un tabel nou nedocumentat (alt culoar): „documentație incompletă”, o singură dată în log, nu e deficiență
    st.execute("CREATE TABLE experiment_x (ts INTEGER)")
    rez2 = t.testeaza("simulare", SETARI, {}, {}, {}, acum_ms=T0 + H + 700_000)
    t.testeaza("simulare", SETARI, {}, {}, {}, acum_ms=T0 + H + 800_000)
    c11b = [r for r in rez2["controale"] if r["control"] == "C11"][0]
    assert c11b["rezultat"] == cc.DOC_INCOMPLETA and "tabel nedocumentat: experiment_x" in c11b["detalii"], c11b
    assert c11b["exceptii"] == len(b) + 1 and rez2["deficiente"] == rez["deficiente"], (c11b, rez2["rezumat"])
    assert "C11" not in rez2["rezumat"], rez2["rezumat"]
    loguri = [m for (m,) in st.query("SELECT msg FROM log WHERE level='warn'") if "C11" in m and "experiment_x" in m]
    assert len(loguri) == 1 and cc.DOC_INCOMPLETA in loguri[0], loguri
    row = st.query("SELECT rezultat, exceptii FROM controale_test WHERE control='C11'")
    assert row == [(cc.DOC_INCOMPLETA, len(b) + 1)], row
    # o coloană de timp scrisă în altă unitate strică orice interogare pe ea: deficiență
    st.execute("INSERT INTO equity VALUES (?,?,?)", (T0 + H, "simulare", 10000.0))   # ms într-o coloană de secunde
    rez3 = t.testeaza("simulare", SETARI, {}, {}, {}, acum_ms=T0 + H + 900_000)
    c11c = [r for r in rez3["controale"] if r["control"] == "C11"][0]
    assert c11c["rezultat"] == "deficiență" and c11c["detalii"][0].startswith("unitate: equity.ts"), c11c
    assert rez3["deficiente"] == rez["deficiente"] + 1 and "C11" in rez3["rezumat"], rez3["rezumat"]
    ok(f"C11 în testarea controalelor: eficient pe baza din 10.12 (populație {c11['populatie']}); un tabel nou "
       f"nedocumentat = „{cc.DOC_INCOMPLETA}” (o dată în log, nu e deficiență); equity.ts în ms = deficiență")


def test_interogarile_standard_pe_date_sintetice():
    from pariuai import contabilitate_schema as cs
    st = _baza_10_12("interogari")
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
