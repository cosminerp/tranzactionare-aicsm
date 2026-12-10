import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass

"""[CONT] M10/V6 — după mutarea stopului, `risk_usd` rămâne pierderea reală la stop (cu costul execuției).

`PaperBroker.update_stop` recalcula riscul ca `side × (intrare − stop) × unități`, fără comisioane, alunecare și
jumătatea de spread de la ieșire. La deschidere (C3, 8.12) riscul e pierderea reală la stop; după prima mutare a
stopului scădea brusc, iar la zero pierdere devenea 0, deși la stop se pierd costurile. Controlul C3 sărea poziția
(riscul 0). Pe cele 6 poziții reale din 10.12 06:44: Σ riscul după `update_stop` pe același stop 135,77 USD față de
145,66 USD pierderea reală (AAPLX 19,56 față de 22,71); la zero pierdere 0,00 față de 10,04 USD, C3: 0 → 6 poziții.
Pică pe codul vechi. Rulează: python tests/test_cont_10.py"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
TMP = tempfile.mkdtemp(prefix="pariuai_cont10_")
os.environ["PARIUAI_DATA"] = TMP

from pariuai.broker import PaperBroker, FEE_RATE, SLIPPAGE  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
FEE, SLIP = float(FEE_RATE), float(SLIPPAGE)
SETARI = {"mod": "simulare", "capital_simulare": 10000.0, "levier_global": 3, "risc_pe_tranzactie_pct": 1.0,
          "stop_zilnic_pct": 3.0, "stop_total_pct": 10.0, "acoperire_btc": True}


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def broker_nou(sym, spread):
    d = tempfile.mkdtemp(dir=TMP)
    st = Store(os.path.join(d, "memorie.db"))
    st.execute("INSERT INTO inregistrari (ts, symbol, last, mark, spread, funding, oi, vol24) VALUES (?,?,?,?,?,?,?,?)",
               (1796882400000, sym, 100.0, 100.0, spread, 0.0, 0.0, 1e7))
    b = PaperBroker(st, 10000.0)
    b.file = type(b.file)(os.path.join(d, "simulare.json"))
    return st, b


def deschide_ca_motorul(b, sym, side, px, sd, spread, units=10.0):
    """Ca `engine.trade`: stop = px × (1 − side × sd), risk_usd = unități × preț × (sd + costul dus-întors)."""
    cf = 2 * (FEE + SLIP) + spread
    stop = px * (1 - side * sd)
    risk = units * px * (sd + cf)
    b.open(sym, side, units, px, stop, 3, "test", risk, spread=spread)
    return stop, risk


def pierdere_reala_la_stop(b, sym, spread, cash0):
    """Închide efectiv la stop (fără mijloc: execuția la stop − alunecare − jumătate de spread) și măsoară numerarul."""
    p = b.positions[sym]
    b.close(sym, p["stop"], "stop-loss", spread=spread)
    return cash0 - float(b.cash)


def test_acelasi_stop_pastreaza_riscul_de_la_deschidere():
    for side in (1, -1):
        for spread in (0.0002, 0.005, 0.0122):
            sym = "ETH/USD:USD"
            st, b = broker_nou(sym, spread)
            cash0 = float(b.cash)
            stop, risk0 = deschide_ca_motorul(b, sym, side, 100.0, 0.02, spread)
            b.update_stop(sym, stop)  # motorul cheamă update_stop la fiecare mutare; aici stopul rămâne același
            r = b.positions[sym]["risk_usd"]
            assert abs(r / risk0 - 1) < 0.005, (side, spread, r, risk0)            # vechi: 0,93 × riscul (fără cost)
            real = pierdere_reala_la_stop(b, sym, spread, cash0)
            assert abs(r - real) < 1e-9, (side, spread, r, real)                    # exact pierderea la stop
    ok("update_stop pe același stop: riscul rămâne cel de la deschidere (abatere < 0,5%) = exact pierderea la stop")


def test_zero_pierdere_ramane_costul_iesirii():
    for side in (1, -1):
        sym = "XRP/USD:USD"
        spread = 0.0025
        st, b = broker_nou(sym, spread)
        cash0 = float(b.cash)
        deschide_ca_motorul(b, sym, side, 100.0, 0.03, spread)
        entry = b.positions[sym]["entry"]
        b.update_stop(sym, entry)  # `_trail`: după un câștig egal cu riscul, stopul trece pe zero pierdere
        r = b.positions[sym]["risk_usd"]
        notional = entry * 10.0
        assert r > 0, r                                                              # vechi: 0,00
        assert r < notional * (2 * FEE + SLIP + spread / 2) * 1.01, r                # doar costurile, nu distanța
        real = pierdere_reala_la_stop(b, sym, spread, cash0)
        assert abs(r - real) < 1e-9 and real > 0, (r, real)
    ok(f"stop pe zero pierdere: riscul = costurile care se pierd la stop ({r:.4f} USD = numerarul pierdut), nu 0")


def test_stop_pe_castig_dupa_costuri_elibereaza_bugetul():
    sym = "SOL/USD:USD"
    st, b = broker_nou(sym, 0.001)
    deschide_ca_motorul(b, sym, 1, 100.0, 0.02, 0.001)
    entry = b.positions[sym]["entry"]
    b.update_stop(sym, entry * 1.01)  # stopul păstrează +1%, peste costuri
    assert b.positions[sym]["risk_usd"] == 0.0, b.positions[sym]["risk_usd"]
    b.update_stop(sym, entry * 1.0005)  # +5 pb: sub costuri (~13 pb) → riscul nu e 0
    assert b.positions[sym]["risk_usd"] > 0, b.positions[sym]["risk_usd"]
    ok("stop care păstrează câștigul și după costuri: riscul 0 (bugetul zilei eliberat); sub costuri: > 0")


def test_c3_vede_pozitia_mutata_pe_zero_pierdere():
    from pariuai.contabilitate_controale import TesterControale
    sym = "XAU/USD:USD"
    spread = 0.00033
    st, b = broker_nou(sym, spread)
    deschide_ca_motorul(b, sym, -1, 3786.0, 0.018, spread, units=0.33)
    b.update_stop(sym, b.positions[sym]["entry"])
    rez = TesterControale(st).testeaza("simulare", SETARI, {}, b.positions, {}, salveaza=False)
    c3 = next(r for r in rez["controale"] if r["control"] == "C3")
    d = [x for x in c3["cifra"]["deschise"] if x["simbol"] == sym]
    assert d and abs(d[0]["x"] - 1.0) < 1e-3, c3                                    # vechi: poziția lipsește (riscul 0)
    assert c3["rezultat"] == "eficient", c3
    ok(f"C3 vede poziția pe zero pierdere: pierderea la stop {d[0]['pierdere_usd']:.2f} USD = riscul declarat (x = 1,000)")


def test_adaugarea_nu_lasa_riscul_sub_pierderea_reala():
    sym = "BTC/USD:USD"
    spread = 0.0004
    st, b = broker_nou(sym, spread)
    cash0 = float(b.cash)
    deschide_ca_motorul(b, sym, 1, 100.0, 0.02, spread)
    b.update_stop(sym, b.positions[sym]["entry"])
    px = 103.0
    b.add(sym, 5.0, px, 5.0 * abs(px - b.positions[sym]["stop"]), spread=spread)  # ca motorul: unități × distanță
    r = b.positions[sym]["risk_usd"]
    real = pierdere_reala_la_stop(b, sym, spread, cash0)
    assert r >= real - 1e-9 and real > 0, (r, real)                                  # vechi: 14,75 < 17,27 pierdut
    ok(f"piramidare: riscul după adăugare ({r:.2f} USD) acoperă pierderea reală la stop ({real:.2f} USD)")


def test_cazul_real_aaplx_41():
    # poziția reală #41 (10.12 06:44 UTC, simulare.json), spreadul ultimei bare 2,3 pb
    sym = "AAPLX/USD:USD"
    spread = 0.00023
    st, b = broker_nou(sym, spread)
    b.positions[sym] = {"side": 1, "size": 6.442950332481708, "entry": 347.9843088026323, "stop": 344.9486934040487,
                        "leverage": 3, "notional": 2242.0456180983374, "risk_usd": 24.32175, "trade_id": 41}
    b.update_stop(sym, 344.9486934040487)
    r = b.positions[sym]["risk_usd"]
    assert abs(r - 22.71) < 0.01, r                                                  # vechi: 19,56 (−14%)
    b.update_stop(sym, 347.9843088026323)
    assert abs(b.positions[sym]["risk_usd"] - 3.17) < 0.01, b.positions[sym]["risk_usd"]  # vechi: 0,00
    ok(f"AAPLX #41 real: riscul după update_stop 22,71 USD (vechi 19,56), pe zero pierdere 3,17 USD (vechi 0,00)")


if __name__ == "__main__":
    for fn in (test_acelasi_stop_pastreaza_riscul_de_la_deschidere, test_zero_pierdere_ramane_costul_iesirii,
               test_stop_pe_castig_dupa_costuri_elibereaza_bugetul, test_c3_vede_pozitia_mutata_pe_zero_pierdere,
               test_adaugarea_nu_lasa_riscul_sub_pierderea_reala, test_cazul_real_aaplx_41):
        fn()
    print(f"\nToate cele {len(PASSED)} verificări [CONT] 10 au trecut.")
