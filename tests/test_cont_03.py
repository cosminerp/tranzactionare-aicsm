import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[CONT] 03 — testarea controalelor (PLAN P0.4, metoda SOX: atribut, populație, excepții, concluzie).

Pe codul vechi pică: `pariuai.contabilitate_controale` nu există și nimic nu verifică, după fapt, dacă stopurile,
stopul zilnic, stopul total, levierul, bugetul de risc, poarta pentru bani reali și acoperirea chiar au funcționat.
Cazul real din 8.12: NATGAS [învățare], risc declarat 24,74 USD, dar la stop s-ar pierde ~35,7 USD (spread 0,59%,
alunecare, comisioane) = 1,44 × riscul declarat.
Rulează: python tests/test_cont_03.py"""
import json
import os
import shutil
import sys
import tempfile

TMP = tempfile.mkdtemp(prefix="pariuai_cont03_")
os.environ["PARIUAI_DATA"] = TMP
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pariuai import config  # noqa: E402
from pariuai.broker import PaperBroker  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
T0 = 1796731200000  # 8.12.2026 10:00 UTC


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _store(tag):
    return Store(os.path.join(TMP, f"{tag}.db"))


def _trade(st, tid, sym, side, size, ets, entry, stop, xts=None, xpx=None, pnl=None, reason=None, mode="simulare", lev=2):
    st.execute("INSERT INTO trades (id, symbol, side, size, leverage, entry_ts, entry, stop, exit_ts, exit, pnl, reason, mode) "
               "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (tid, sym, side, size, lev, ets, entry, stop, xts, xpx, pnl, reason, mode))


def _candles(st, sym, rows):
    st.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)", [(sym, ts, o, h, l, c, 1.0) for ts, o, h, l, c in rows])


def _equity(st, serie):
    st.executemany("INSERT OR REPLACE INTO equity VALUES (?,?,?)", [(ts, "simulare", eq) for ts, eq in serie])


SETARI = {"mod": "simulare", "capital_simulare": 10000.0, "levier_global": 3, "risc_pe_tranzactie_pct": 1.0,
          "stop_zilnic_pct": 3.0, "stop_total_pct": 10.0, "acoperire_btc": True}


def _c(rez, cid):
    return next(r for r in rez["controale"] if r["control"] == cid)


def test_toate_controalele_eficiente_pe_un_cont_curat():
    from pariuai.contabilitate_controale import TesterControale
    st = _store("curat")
    _equity(st, [(T0 // 1000 + 60 * i, 10000.0 - i) for i in range(60)])
    _trade(st, 1, "NVDAX/USD:USD", "short", 10.0, T0 + 60_000, 140.0, 144.0, T0 + 4 * H, 138.0, 19.0, "timp expirat")
    _candles(st, "NVDAX/USD:USD", [(T0 + k * H, 140, 142, 137, 139) for k in range(5)])
    t = TesterControale(st)
    rez = t.testeaza("simulare", SETARI, {"maxim_simulare": 10000.0}, {}, {}, acum_ms=T0 + 5 * H)
    stari = {r["control"]: r["rezultat"] for r in rez["controale"]}
    assert rez["deficiente"] == 0, rez["rezumat"]
    for cid in ("C1", "C2", "C4", "C5", "C6", "C7", "C8"):
        assert stari[cid] == "eficient", (cid, stari)
    assert len(rez["controale"]) == 12  # [CONT] R6 (9.12): + C10 continuitatea; P0.6 (10.12): + C11 schema datelor
    n = st.query("SELECT COUNT(*) FROM controale_test")[0][0]
    assert n == 12, n
    ok(f"cont curat: {rez['eficiente']} controale eficiente, 0 deficiențe; 12 rânduri în controale_test ({stari['C9']} la C9)")


def test_stop_depasit_fara_inchidere_e_deficienta():
    from pariuai.contabilitate_controale import TesterControale
    st = _store("stop")
    _equity(st, [(T0 // 1000, 10000.0)])
    # SHORT cu stop la 144: bara de la +2 h ajunge la 145 (peste stop), dar poziția iese abia la +4 h, „timp expirat”
    _trade(st, 1, "NVDAX/USD:USD", "short", 10.0, T0 + 60_000, 140.0, 144.0, T0 + 4 * H + 60_000, 141.0, -11.0, "timp expirat")
    _candles(st, "NVDAX/USD:USD", [(T0 + H, 140, 142, 139, 141), (T0 + 2 * H, 141, 145, 140, 142), (T0 + 3 * H, 142, 143, 140, 141)])
    rez = TesterControale(st).testeaza("simulare", SETARI, {}, {}, {}, acum_ms=T0 + 6 * H)
    c2 = _c(rez, "C2")
    assert c2["rezultat"] == "deficiență" and c2["exceptii"] == 1, c2
    assert "fără închidere" in c2["detalii"][0], c2
    ok(f"C2: stop depășit într-o bară întreagă fără închidere = deficiență ({c2['detalii'][0]})")


def test_pierderea_reala_la_stop_peste_riscul_declarat_cazul_natgas():
    from pariuai.contabilitate_controale import TesterControale
    st = _store("natgas")
    _equity(st, [(1796736885, 9893.54)])
    st.execute("INSERT INTO inregistrari (ts, symbol, last, mark, spread, funding, oi, vol24) VALUES (?,?,?,?,?,?,?,?)",
               (1796731200000, "NATGAS/USD:USD", 3.4248, 3.4277, 0.005927353422097701, -0.0011, 0, 291781.0))
    _trade(st, 6, "NATGAS/USD:USD", "long", 424.8191358577125, 1796736885438, 3.46753686, 3.3979735739468078, lev=3)
    poz = {"NATGAS/USD:USD": {"side": 1, "size": 424.8191358577125, "entry": 3.46753686, "stop": 3.3979735739468078,
                              "leverage": 3, "entry_ts": 1796736885438, "risk_usd": 24.7357, "trade_id": 6,
                              "why": "[învățare] LONG (crește)"}}
    rez = TesterControale(st).testeaza("simulare", SETARI, {}, poz, {}, acum_ms=1796737698000)
    c3 = _c(rez, "C3")
    d = c3["cifra"]["deschise"][0]
    assert c3["rezultat"] == "deficiență de proiectare", c3
    assert 1.40 < d["x"] < 1.50 and 35.0 < d["pierdere_usd"] < 36.5, d
    # același cont, cu un spread mic și același stop: pierderea reală rămâne aproape de riscul declarat
    poz2 = {"NATGAS/USD:USD": dict(poz["NATGAS/USD:USD"], risk_usd=33.0)}
    rez2 = TesterControale(st).testeaza("simulare", SETARI, {}, poz2, {}, acum_ms=1796737698000, salveaza=False)
    assert _c(rez2, "C3")["rezultat"] == "eficient", _c(rez2, "C3")
    ok(f"C3 (NATGAS, 8.12): la stop s-ar pierde {d['pierdere_usd']:.2f} USD față de riscul declarat "
       f"{d['risc_declarat_usd']:.2f} ({d['x']:.2f}×) = deficiență de proiectare; cu riscul corect, eficient")


def test_stop_zilnic_si_stop_total():
    from pariuai.contabilitate_controale import TesterControale
    st = _store("zilnic")
    zi0 = (T0 // 86_400_000) * 86_400  # începutul zilei UTC, în secunde
    _equity(st, [(zi0 + 60, 10000.0), (zi0 + 3600, 9800.0), (zi0 + 7200, 9690.0), (zi0 + 7260, 9700.0)])
    # o poziție deschisă după atingerea stopului zilnic (-3,1%) în aceeași zi
    _trade(st, 1, "BCH/USD:USD", "short", 1.0, (zi0 + 9000) * 1000, 180.0, 185.0)
    rez = TesterControale(st).testeaza("simulare", SETARI, {"maxim_simulare": 10000.0}, {}, {},
                                       acum_ms=(zi0 + 10000) * 1000)
    c4 = _c(rez, "C4")
    assert c4["rezultat"] == "deficiență" and "intrări după stopul zilnic" in c4["detalii"][0], c4
    # maximul ținut de aplicație sub maximul înregistrat: stopul total ar fi prea larg
    st2 = _store("total")
    _equity(st2, [(zi0 + 60, 10000.0), (zi0 + 120, 10300.0), (zi0 + 180, 10100.0)])
    rez2 = TesterControale(st2).testeaza("simulare", SETARI, {"maxim_simulare": 10150.0}, {}, {},
                                         acum_ms=(zi0 + 300) * 1000)
    c5 = _c(rez2, "C5")
    assert c5["rezultat"] == "deficiență" and "prea larg" in c5["detalii"][0], c5
    ok(f"C4 intrare după stopul zilnic = deficiență; C5 maxim ținut prea jos = deficiență ({c5['detalii'][0][:60]}…)")


def test_levier_buget_de_risc_si_poarta_reala():
    from pariuai.contabilitate_controale import TesterControale
    st = _store("levier")
    _equity(st, [(T0 // 1000, 10000.0)])
    # 3 poziții de câte 12.000 USD: 36.000 > 3 × 10.000 (și fiecare > 35% × 10.000 × 3); riscul 4 × 1.000 = 400 > 100
    for i, sym in enumerate(("A/USD:USD", "B/USD:USD", "C/USD:USD"), start=1):
        _trade(st, i, sym, "long", 1000.0, T0 + i * 1000, 12.0, 11.6, lev=3)
    _trade(st, 4, "D/USD:USD", "long", 1.0, T0 + 5000, 10.0, 9.0, mode="real")
    rez = TesterControale(st).testeaza("simulare", SETARI, {}, {}, {}, acum_ms=T0 + H)
    assert _c(rez, "C6")["rezultat"] == "deficiență", _c(rez, "C6")
    assert _c(rez, "C7")["rezultat"] == "deficiență" and _c(rez, "C7")["exceptii"] == 3, _c(rez, "C7")
    c8 = _c(rez, "C8")
    assert c8["rezultat"] == "deficiență" and c8["cifra"]["tranzactii_reale"] == 1, c8
    ok(f"C6 levier depășit, C7 risc 4× peste buget (3/3), C8 tranzacție pe bani reali = deficiențe")


def test_acoperire_lipsa_pe_pozitie_crypto():
    from pariuai.contabilitate_controale import TesterControale
    st = _store("acop")
    _equity(st, [(T0 // 1000, 10000.0)])
    _trade(st, 1, "SOL/USD:USD", "long", 10.0, T0 + 60_000, 150.0, 140.0)
    _candles(st, "SOL/USD:USD", [(T0 + k * H, 150, 151, 149, 150) for k in range(6)])
    _candles(st, "BTC/USD:USD", [(T0 + k * H, 90000, 90100, 89900, 90000) for k in range(6)])
    rez = TesterControale(st).testeaza("simulare", SETARI, {}, {}, {}, acum_ms=T0 + 5 * H)
    c9 = _c(rez, "C9")
    assert c9["rezultat"] == "deficiență" and c9["exceptii"] >= 3, c9
    # cu acoperire short BTC de ~1.500 USD (beta 1) controlul e eficient
    st.execute("CREATE TABLE IF NOT EXISTS acoperire (ts INTEGER, symbol TEXT, delta REAL, price REAL, pnl REAL, fee REAL, mode TEXT)")
    st.execute("INSERT INTO acoperire VALUES (?,?,?,?,?,?,?)", (T0 + 61_000, "BTC/USD:USD", -1500 / 90000, 90000, 0, 0.75, "simulare"))
    rez2 = TesterControale(st).testeaza("simulare", SETARI, {}, {}, {}, acum_ms=T0 + 5 * H, salveaza=False)
    assert _c(rez2, "C9")["rezultat"] == "eficient", _c(rez2, "C9")
    ok(f"C9: poziție crypto fără acoperire BTC = deficiență ({c9['exceptii']} bare); cu acoperire, eficient")


def test_brokerul_testeaza_la_fiecare_bara_fara_seif():
    from pariuai import contabilitate_controale as cc
    apelat = []
    vechi = config._keyring
    config._keyring = lambda: apelat.append(1) or None  # seiful Windows nu are voie să fie atins de controale
    try:
        st = _store("broker")
        b = PaperBroker(st, 10000.0)
        # riscul declarat ca în motor: unități × preț × distanța stopului (fără spread, alunecare și comisioane)
        b.open("NATGAS/USD:USD", 1, 424.82, 3.4248, 3.3979735739468078, 3, "[învățare] test",
               424.82 * (3.4248 - 3.3979735739468078), spread=0.0059)
        st.execute("INSERT INTO inregistrari (ts, symbol, spread) VALUES (?,?,?)", (T0, "NATGAS/USD:USD", 0.0059))
        rez = b.reconciliaza(ts=T0)
        assert rez["ok"] is True, rez
        sit = b.situatie_contabila()
        assert "controale" in sit and len(sit["controale"]["controale"]) == 12, sit.keys()  # + C11 (10.12)
        assert sit["controale"]["deficiente"] >= 1 and "C3" in sit["controale"]["rezumat"], sit["controale"]["rezumat"]
        loguri = [m for (m,) in st.query("SELECT msg FROM log WHERE level='warn'")]
        assert any("Testarea controalelor" in m for m in loguri), loguri
        # la bara următoare, aceeași deficiență nu se mai scrie a doua oară în log
        b.reconciliaza(ts=T0 + H)
        assert sum("Testarea controalelor" in m for (m,) in st.query("SELECT msg FROM log WHERE level='warn'")) == 1
        # după o repornire (broker nou pe aceeași bază), deficiența de azi nu se mai scrie din nou în log
        b3 = PaperBroker(st, 10000.0)
        b3.reconciliaza(ts=T0 + 2 * H)
        assert sum("Testarea controalelor" in m for (m,) in st.query("SELECT msg FROM log WHERE level='warn'")) == 1
        assert not apelat, "controalele au citit seiful"
        assert set(cc.setari_controale()) == set(cc.CHEI_SETARI)
        # reconcilierea de la pornire (salveaza=False) nu rulează testul
        b2 = PaperBroker(_store("broker2"), 10000.0)
        assert getattr(b2, "controale", None) is None
    finally:
        config._keyring = vechi
    ok(f"brokerul testează controalele după fiecare reconciliere ({sit['controale']['rezumat'][:70]}…); "
       "deficiența apare o dată în log; fără seiful Windows, fără chei")


if __name__ == "__main__":
    try:
        test_toate_controalele_eficiente_pe_un_cont_curat()
        test_stop_depasit_fara_inchidere_e_deficienta()
        test_pierderea_reala_la_stop_peste_riscul_declarat_cazul_natgas()
        test_stop_zilnic_si_stop_total()
        test_levier_buget_de_risc_si_poarta_reala()
        test_acoperire_lipsa_pe_pozitie_crypto()
        test_brokerul_testeaza_la_fiecare_bara_fara_seif()
        print(f"\nTOATE TESTELE [CONT] 03 AU TRECUT ({len(PASSED)})")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
