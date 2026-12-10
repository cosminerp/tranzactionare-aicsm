import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[CONT] 05 — R6: controalele după pauză (aplicația oprită 9.12 08:00–15:00 UTC, limitele scoase de Cosmin, C9).

Pe codul vechi pică: nu există C10 (o fereastră fără bare nu e marcată nicăieri, iar stopul CRCLX depășit cât aplicația
era oprită apare ca deficiență a lui C2 și C3); C4/C5 spun „eficient” la o limită de 100%; C9 compară acoperirea cu
noționalul brut și ignoră pozițiile în prima oră (raportul 0,06 din 8.12 20:00 era o alarmă falsă) și nu vede că o
piață fără legătură cu BTC (WTIOIL, beta 0,06) e acoperită cu plafonul de 0,3.
Rulează: python tests/test_cont_05.py"""
import math
import os
import random
import shutil
import sys
import tempfile

TMP = tempfile.mkdtemp(prefix="pariuai_cont05_")
os.environ["PARIUAI_DATA"] = TMP
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pariuai.contabilitate import Registru  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
T0 = 1796785200000  # 9.12.2026 03:00 UTC
SETARI = {"mod": "simulare", "capital_simulare": 10000.0, "levier_global": 3, "risc_pe_tranzactie_pct": 1.0,
          "stop_zilnic_pct": 3.0, "stop_total_pct": 10.0, "acoperire_btc": True}


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _store(tag):
    st = Store(os.path.join(TMP, f"{tag}.db"))
    Registru(st)  # tabelele contabile (jurnal_contabil, reconciliere, executii), ca în aplicație
    st.execute("CREATE TABLE IF NOT EXISTS acoperire (ts INTEGER, symbol TEXT, delta REAL, price REAL, pnl REAL, fee REAL, mode TEXT)")
    return st


def _trade(st, tid, sym, side, size, ets, entry, stop, xts=None, xpx=None, pnl=None, reason=None, why=None):
    st.execute("INSERT INTO trades (id, symbol, side, size, leverage, entry_ts, entry, stop, exit_ts, exit, pnl, reason, mode, why) "
               "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (tid, sym, side, size, 3, ets, entry, stop, xts, xpx, pnl, reason,
                                                        "simulare", why or "[învățare] test"))


def _candles(st, sym, rows):
    st.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)", [(sym, ts, o, h, l, c, 1.0) for ts, o, h, l, c in rows])


def _rec(st, etichete):
    st.executemany("INSERT INTO reconciliere VALUES (?,?,?,?,?,?,?)", [(ts, "simulare", 1.0, 1.0, 0.0, 1, 1) for ts in etichete])


def _c(rez, cid):
    return next(r for r in rez["controale"] if r["control"] == cid)


def test_fereastra_fara_aplicatie_c10_cazul_crclx():
    """9.12: ultima bară procesată 07:00, următoarea 15:00 (7 bare lipsă). CRCLX SHORT, stop 47,26, depășit la 09:00,
    închis abia la repornire (16:11) la 50,17: -78,49 USD față de riscul de 23,03 USD (3,41×)."""
    from pariuai.contabilitate_controale import TesterControale
    st = _store("c10")
    _rec(st, [T0 + k * H for k in range(0, 5)] + [T0 + k * H for k in range(12, 14)])  # 03:00–07:00, apoi 15:00–16:00
    ets, xts = T0 + 113 * 60_000, T0 + 13 * H + 11 * 60_000      # 04:53 → 16:11
    _trade(st, 20, "CRCLX/USD:USD", "short", 18.80485, ets, 46.036182, 47.261032, xts, 50.165036, -78.11, "stop-loss")
    st.executemany("INSERT INTO jurnal_contabil (ts, mod, simbol, tip, suma_usd, trade_id) VALUES (?,?,?,?,?,?)",
                   [(ets, "simulare", "CRCLX/USD:USD", "comision_intrare", -0.43, 20),
                    (xts, "simulare", "CRCLX/USD:USD", "pnl_realizat", -77.64, 20),
                    (xts, "simulare", "CRCLX/USD:USD", "comision_iesire", -0.47, 20),
                    (xts, "simulare", "CRCLX/USD:USD", "finantare", 0.05, 20)])
    _candles(st, "CRCLX/USD:USD", [(T0 + k * H, 46.0, 47.6 if k >= 6 else 46.5, 45.8, 47.5 if k >= 6 else 46.2) for k in range(0, 14)])
    # o poziție închisă normal înainte de fereastră: nu e afectată
    _trade(st, 17, "WTIOIL/USD:USD", "long", 22.79, T0 - 2 * H, 81.96, 81.01, T0 + 5 * H, 82.17, 3.79, "timp expirat")
    rez = TesterControale(st).testeaza("simulare", SETARI, {}, {}, {}, acum_ms=T0 + 13 * H + 20 * 60_000)
    c10 = _c(rez, "C10")
    f = c10["cifra"]["ferestre"][0]
    assert c10["rezultat"] == "deficiență" and c10["exceptii"] == 1, c10
    assert (f["de_la"], f["pana_la"], f["bare"]) == ("09.12 08:00", "09.12 15:00", 7), f
    assert c10["cifra"]["tranzactii_afectate"] == [20] and f["stopuri_depasite"] == ["CRCLX"], c10["cifra"]
    assert 55.0 < f["pierdere_peste_risc_usd"] < 56.0 and 5.0 < f["intarziere_max_ore"] < 5.5, f
    assert c10["cifra"]["bare_asteptate"] == 14 and c10["cifra"]["bare_lipsa"] == 7, c10["cifra"]
    # stopul depășit și pierderea de 3,4× se atribuie ferestrei (C10), nu lui C2 / C3
    c2, c3 = _c(rez, "C2"), _c(rez, "C3")
    assert c2["exceptii"] == 0 and c2["cifra"]["depasiri_in_fereastra_lipsa_C10"] == [20], c2
    assert c3["exceptii"] == 0 and c3["cifra"]["atribuite_C10"] == [20], c3
    # fără fereastră lipsă (toate barele reconciliate), același stop depășit e deficiență C2 și C3, ca înainte
    st2 = _store("c10b")
    _rec(st2, [T0 + k * H for k in range(0, 14)])
    _trade(st2, 20, "CRCLX/USD:USD", "short", 18.80485, ets, 46.036182, 47.261032, xts, 50.165036, -78.11, "stop-loss")
    _candles(st2, "CRCLX/USD:USD", [(T0 + k * H, 46.0, 47.6 if k >= 6 else 46.5, 45.8, 47.5 if k >= 6 else 46.2) for k in range(0, 14)])
    rez2 = TesterControale(st2).testeaza("simulare", SETARI, {}, {}, {}, acum_ms=T0 + 13 * H + 20 * 60_000, salveaza=False)
    assert _c(rez2, "C10")["rezultat"] == "eficient" and _c(rez2, "C2")["exceptii"] == 1 and _c(rez2, "C3")["exceptii"] == 1
    ok(f"C10: {f['de_la']}–{f['pana_la']} UTC, {f['bare']} bare fără aplicație, CRCLX afectată (peste risc "
       f"{f['pierdere_peste_risc_usd']:.2f} USD, ieșire întârziată {f['intarziere_max_ore']:.1f} h); C2/C3 nu o mai numără; "
       "fără fereastră, C2 și C3 o prind ca înainte")


def test_limite_dezactivate_de_cosmin():
    from pariuai.contabilitate_controale import TesterControale, DEZACTIVAT
    st = _store("dez")
    zi0 = (T0 // 86_400_000) * 86_400
    st.executemany("INSERT OR REPLACE INTO equity VALUES (?,?,?)",
                   [(zi0 + 60, "simulare", 10000.0), (zi0 + 3600, "simulare", 9800.0), (zi0 + 7200, "simulare", 9650.0)])
    s100 = dict(SETARI, stop_zilnic_pct=100.0, stop_total_pct=100.0)
    rez = TesterControale(st).testeaza("simulare", s100, {"maxim_simulare": 10000.0}, {}, {}, acum_ms=(zi0 + 7300) * 1000)
    c4, c5 = _c(rez, "C4"), _c(rez, "C5")
    assert c4["rezultat"] == DEZACTIVAT and c5["rezultat"] == DEZACTIVAT and c4["exceptii"] == c5["exceptii"] == 0, (c4, c5)
    assert c4["cifra"]["zile_atinse"] == 1 and c4["cifra"]["prag_poarta_pct"] == -3.0, c4  # -3,5% ar fi atins 3%
    assert c5["cifra"]["atins_la"] is None and c5["cifra"]["prag_poarta_pct"] == -10.0, c5
    assert rez["deficiente"] == 0 and rez["eficiente"] < 11, rez["rezumat"]
    # cu limitele lui Cosmin de dinainte (3% / 10%), aceleași date: C4 rămâne un control activ
    rez3 = TesterControale(st).testeaza("simulare", SETARI, {"maxim_simulare": 10000.0}, {}, {},
                                        acum_ms=(zi0 + 7300) * 1000, salveaza=False)
    assert _c(rez3, "C4")["rezultat"] != DEZACTIVAT and _c(rez3, "C5")["rezultat"] == "eficient"
    ok(f"C4/C5 la 100%: „{DEZACTIVAT}”, nu „eficient”; cu 3% (poarta) ziua de -3,5% ar fi oprit tranzacțiile "
       f"({c4['cifra']['zile_atinse']} zi); la 3% / 10% controlul e activ, ca înainte")


def _serii(n=700, seed=7):
    rnd = random.Random(seed)
    btc, sol, ena, wti = [90000.0], [150.0], [0.106], [81.0]
    for _ in range(n - 1):
        r = rnd.gauss(0, 0.006)
        btc.append(btc[-1] * math.exp(r))
        sol.append(sol[-1] * math.exp(1.0 * r + rnd.gauss(0, 0.002)))
        ena.append(ena[-1] * math.exp(1.14 * r + rnd.gauss(0, 0.002)))
        wti.append(wti[-1] * math.exp(0.0 * r + rnd.gauss(0, 0.004)))
    return btc, sol, ena, wti


def test_acoperire_fata_de_tinta_motorului_si_beta_mica():
    """8.12 20:00: WTIOIL LONG 1.711 USD (clasată „crypto”, beta 0,06 → plafon 0,3) și ENA SHORT 351 USD deschisă la
    19:32. Motorul acoperă -(1.711 × 0,3) + 351 × 1,14 ≈ -113 USD: controlul vechi compara -106 cu +1.717 (0,06)."""
    from pariuai.contabilitate_controale import TesterControale, beta_btc
    st = _store("c9")
    n = 700
    t_start = T0 - (n - 6) * H
    btc, sol, ena, wti = _serii(n)
    for sym, ser in (("BTC/USD:USD", btc), ("ENA/USD:USD", ena), ("WTIOIL/USD:USD", wti)):
        _candles(st, sym, [(t_start + k * H, c, c * 1.001, c * 0.999, c) for k, c in enumerate(ser)])
    k_in = n - 8                                   # intrările: în bara k_in (WTIOIL) și o oră mai târziu (ENA)
    e_w, e_e = t_start + k_in * H + 30 * 60_000, t_start + (k_in + 1) * H + 32 * 60_000
    q_w, q_e = 1711.0 / wti[k_in], 351.0 / ena[k_in + 1]
    _trade(st, 8, "WTIOIL/USD:USD", "long", q_w, e_w, wti[k_in], wti[k_in] * 0.987)
    _trade(st, 10, "ENA/USD:USD", "short", q_e, e_e, ena[k_in + 1], ena[k_in + 1] * 1.07)

    def ser(v, t):
        return {t_start + k * H: c for k, c in enumerate(v) if t_start + k * H + H <= t}
    bw, bw_brut = beta_btc(ser(wti, e_w), ser(btc, e_w))
    be, _ = beta_btc(ser(ena, e_e), ser(btc, e_e))
    assert bw == 0.3 and abs(bw_brut) < 0.15 and 0.9 < be < 1.4, (bw, bw_brut, be)
    # acoperirea, exact ca motorul: la fiecare intrare, ținta = -Σ latură × noțional × beta (în unități BTC)
    h1 = -(q_w * wti[k_in] * bw) / btc[k_in]
    h2 = -(q_w * wti[k_in] * bw - q_e * ena[k_in + 1] * be) / btc[k_in + 1]
    st.executemany("INSERT INTO acoperire VALUES (?,?,?,?,?,?,?)",
                   [(e_w + 1, "BTC/USD:USD", h1, btc[k_in], 0.0, 0.1, "simulare"),
                    (e_e + 1, "BTC/USD:USD", h2 - h1, btc[k_in + 1], 0.0, 0.1, "simulare")])
    acum = t_start + (n - 1) * H + 5 * 60_000
    rez = TesterControale(st).testeaza("simulare", SETARI, {}, {}, {}, acum_ms=acum)
    c9 = _c(rez, "C9")
    assert c9["cifra"]["abateri_de_la_tinta"] == 0 and c9["cifra"]["momente"] >= 4, c9
    assert c9["rezultat"] == "deficiență de proiectare" and len(c9["cifra"]["beta_mica"]) == 1, c9
    bm = c9["cifra"]["beta_mica"][0]
    assert bm["simbol"] == "WTIOIL/USD:USD" and bm["beta_folosita"] == 0.3 and abs(bm["acoperire_usd"] + 513.3) < 1, bm
    # acoperirea pe jumătate din țintă: abatere de funcționare (deficiență), nu de proiectare
    st.execute("INSERT INTO acoperire VALUES (?,?,?,?,?,?,?)", (e_e + 2, "BTC/USD:USD", -h2 / 2, btc[k_in + 1], 0, 0, "simulare"))
    rez2 = TesterControale(st).testeaza("simulare", SETARI, {}, {}, {}, acum_ms=acum, salveaza=False)
    c9b = _c(rez2, "C9")
    assert c9b["rezultat"] == "deficiență" and c9b["cifra"]["abateri_de_la_tinta"] >= 4, c9b
    ok(f"C9: acoperirea = ținta motorului (0 abateri din {c9['cifra']['momente']} momente, ENA din prima bară); "
       f"WTIOIL beta {bm['beta_masurata']:+.2f} acoperită cu 0,3 = deficiență de proiectare ({abs(bm['acoperire_usd']):.0f} USD BTC "
       f"în plus); acoperirea pe jumătate = deficiență ({c9b['cifra']['abateri_de_la_tinta']} momente)")


def test_brokerul_si_tabelul_au_11_controale():
    from pariuai import contabilitate_controale as cc
    st = _store("tab")
    _rec(st, [T0, T0 + H])
    rez = cc.TesterControale(st).testeaza("simulare", SETARI, {}, {}, {}, acum_ms=T0 + H + 10_000)
    # [CONT] P0.6 (10.12): C11 (schema datelor) vine după C10
    assert [r["control"] for r in rez["controale"]][-2:] == ["C10", "C11"] and len(rez["controale"]) == 12
    assert st.query("SELECT COUNT(*) FROM controale_test")[0][0] == 12
    assert "C10" in cc.NUME and "C10" in cc.tabel_text(rez)
    ok("12 controale (C0–C11) în `controale_test` și în rezumatul pentru log")


if __name__ == "__main__":
    print("[CONT] 05 — controalele după pauză (R6): C10 continuitatea, C4/C5 dezactivate de Cosmin, C9 față de ținta motorului")
    try:
        for fn in (test_fereastra_fara_aplicatie_c10_cazul_crclx, test_limite_dezactivate_de_cosmin,
                   test_acoperire_fata_de_tinta_motorului_si_beta_mica, test_brokerul_si_tabelul_au_11_controale):
            fn()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"TOATE TESTELE [CONT] 05 AU TRECUT ({len(PASSED)})")
