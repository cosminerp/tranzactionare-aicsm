import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

"""[CONT] M10/V4 — execuția simulării pornește de la mijlocul cotației (ask/bid + alunecare), nu de la ultima tranzacție.

Cazurile de regresie ale simulatorului din protocol (secțiunea D):
- piață perfect plată cu spread constant: pierderea este costul complet (21 / 36 / 56 pb la 5 / 20 / 40 pb de spread),
  oricum ar sări ultima tranzacție între bid și ask (bid/ask bounce = avantaj artificial, mandatul, punctul 1);
- inversare LONG/SHORT pe traseu fără cost: profiturile opuse coincid și sunt exact mișcarea mijlocului;
- gap de −8% peste un stop la −2%: execuția la primul bid executabil (minus alunecarea);
- execuții reale din 9–10.12 (IOTX #27, WTIOIL #28): ultimul preț vechi dădea un cost negativ (mai bun decât mijlocul).
Plus: pe bani reali nu se schimbă nimic; fără mijloc valid rămâne formula veche; mijlocul înregistrat = cel folosit;
registrul se reconciliază. Pică pe codul vechi (execuția pe ultimul preț)."""
import os
import sys
import tempfile
from decimal import Decimal

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
TMP = tempfile.mkdtemp(prefix="pariuai_cont08_")
os.environ["PARIUAI_DATA"] = TMP

from pariuai import broker as BR  # noqa: E402
from pariuai.broker import PaperBroker, FEE_RATE, SLIPPAGE  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
FEE, SLIP = float(FEE_RATE), float(SLIPPAGE)


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def broker_nou(cot, cls=PaperBroker):
    d = tempfile.mkdtemp(dir=TMP)
    st = Store(os.path.join(d, "memorie.db"))
    b = cls(st, 10000.0)
    b.file = type(b.file)(os.path.join(d, "simulare.json"))
    b.mijloc_fn = lambda s: cot.get(s)
    return st, b


def test_piata_plata_cost_complet_oricum_sare_ultimul_pret():
    # protocolul: c = f_in + f_out + u_in + u_out + (S_in + S_out)/2 = 5 + 5 + 3 + 3 + S → 21 / 36 / 56 pb
    for spread_pb, c_pb in ((5, 21), (20, 36), (40, 56)):
        sp = spread_pb / 1e4
        bid, ask = 100.0 * (1 - sp / 2), 100.0 * (1 + sp / 2)
        for side in (1, -1):
            for (last_in, last_out) in ((bid, ask), (ask, bid), (100.0, 100.0)):
                st, b = broker_nou({"ETH/USD:USD": 100.0})
                b.open("ETH/USD:USD", side, 10, last_in, 90 if side > 0 else 110, 2, "test", 50, spread=sp)
                b.close("ETH/USD:USD", last_out, "timp expirat", spread=sp)
                net = float(b.cash) - 10000.0
                assert abs(net + c_pb / 1e4 * 1000.0) < 1e-6, (spread_pb, side, last_in, last_out, net)
                costuri = [r[0] for r in st.query("SELECT cost_usd FROM executii")]
                assert all(c > 0 for c in costuri), costuri          # niciodată mai bine decât mijlocul
    ok("piață plată: pierderea = costul complet 21 / 36 / 56 pb (protocolul), LONG și SHORT, oricum sare ultimul preț")


def test_simetrie_fara_cost_pe_mijloc():
    fee0, slip0 = BR.FEE_RATE, BR.SLIPPAGE
    BR.FEE_RATE, BR.SLIPPAGE = Decimal("0"), Decimal("0")
    try:
        nets = {}
        for side in (1, -1):
            cot = {"SOL/USD:USD": 100.0}
            st, b = broker_nou(cot)
            b.open("SOL/USD:USD", side, 10, 100.3, 90 if side > 0 else 110, 2, "test", 50, spread=0.0)  # ultimul: vechi
            cot["SOL/USD:USD"] = 107.0
            b.close("SOL/USD:USD", 106.8, "timp expirat", spread=0.0)
            nets[side] = float(b.cash) - 10000.0
        assert abs(nets[1] + nets[-1]) < 1e-9, nets
        assert abs(nets[1] - 70.0) < 1e-9, nets          # exact mișcarea mijlocului: 10 × (107 − 100)
    finally:
        BR.FEE_RATE, BR.SLIPPAGE = fee0, slip0
    ok(f"fără cost: LONG {nets[1]:+.2f} = −SHORT, exact mișcarea mijlocului (nu a ultimei tranzacții)")


def test_gap_peste_stop_primul_bid():
    cot = {"ADA/USD:USD": 100.0}
    st, b = broker_nou(cot)
    sp = 0.001
    b.open("ADA/USD:USD", 1, 10, 100.0, 98.0, 2, "test", 20, spread=sp)
    cot["ADA/USD:USD"] = 92.0                                # gap −8% peste stopul de la −2%
    b.close("ADA/USD:USD", 92.1, "stop-loss", spread=sp)      # motorul dă ultimul preț (92,1)
    px = st.query("SELECT exit FROM trades")[0][0]
    bid = 92.0 * (1 - sp / 2)
    assert abs(px - (bid - 92.0 * SLIP)) < 1e-9, (px, bid)
    pierdere = 10000.0 - float(b.cash)
    assert pierdere > 20 * 3, pierdere                         # gapul trece mult peste riscul declarat (20 USD)
    ok(f"gap −8% peste stop −2%: ieșire la primul bid {bid:.3f} − alunecare = {px:.4f}, pierdere {pierdere:.2f} USD")


def test_executii_reale_iotx_wtioil():
    # rândurile reale din `executii` (9–10.12): ultimul preț era în afara cotației (vechi)
    rows = [  # (simbol, sens, cantitate, ultimul preț, mijloc, spread, cost vechi față de mijloc)
        ("IOTX/USD:USD", 1, 66822.07510412675, 0.004139, 0.004112, 0.008697753080454113, 3.089966350342473),
        ("IOTX/USD:USD", -1, 66822.07510412675, 0.004268, 0.0041884999999999995, 0.008669165885660662,
         -3.9905875963884623),
        ("WTIOIL/USD:USD", 1, 20.75947140055587, 81.65, 81.717, 0.00039191671769762016, -0.550229789471738),
        ("WTIOIL/USD:USD", -1, 20.75947140055587, 81.661, 81.599, 0.00014694897196948915, -0.6539586402187381),
    ]
    vechi = nou = 0.0
    for sym, sens, q, last, mid, sp, cost_vechi in rows:
        cot = {sym: mid}
        st, b = broker_nou(cot)
        if sens > 0:
            b.open(sym, 1, q, last, last * 0.9, 2, "test", 10, spread=sp)
            faza = "intrare"
        else:   # poziția LONG există deja; ieșirea vinde
            b.positions[sym] = {"side": 1, "size": q, "entry": mid, "stop": mid * 0.9, "trade_id": None}
            b.close(sym, last, "timp expirat", spread=sp)
            faza = "iesire"
        c, m, srs = st.query("SELECT cost_usd, mijloc, sursa_mijloc FROM executii WHERE faza=?", (faza,))[0]
        model = q * mid * (SLIP + sp / 2)
        assert srs == "cotatie" and abs(m - mid) < 1e-15, (sym, m, srs)
        assert c > 0 and abs(c - model) < 1e-9, (sym, faza, c, model)
        vechi += cost_vechi
        nou += c
    assert vechi < 0 < nou, (vechi, nou)
    ok(f"IOTX #27 + WTIOIL #28 (reale): costul față de mijloc {vechi:+.2f} USD (mai bun decât mijlocul) → {nou:+.2f} USD")


def test_bani_reali_si_fara_mijloc_neschimbate():
    class _Real(PaperBroker):
        mode = "real"
    st, b = broker_nou({"XRP/USD:USD": 1.9}, cls=_Real)
    b.open("XRP/USD:USD", 1, 100, 2.0, 1.8, 2, "test", 20, spread=0.002)
    assert abs(b.positions["XRP/USD:USD"]["entry"] - 2.0 * (1 + SLIP + 0.001)) < 1e-12, b.positions
    for cot in ({}, {"XRP/USD:USD": None}, {"XRP/USD:USD": 2.5}, {"XRP/USD:USD": 0.0}):   # lipsă / absurd (> 5%)
        st, b = broker_nou(cot)
        b.open("XRP/USD:USD", -1, 100, 2.0, 2.2, 2, "test", 20, spread=0.002)
        assert abs(b.positions["XRP/USD:USD"]["entry"] - 2.0 * (1 - SLIP - 0.001)) < 1e-12, (cot, b.positions)
        assert st.query("SELECT sursa_mijloc FROM executii")[0][0] == "ref"
    ok("bani reali: formula de până acum; fără mijloc valid (lipsă, 0, > 5%): ultimul preț, ca înainte")


def test_mijlocul_inregistrat_e_cel_folosit_si_reconcilierea():
    seq = iter([50000.0, 50400.0, 50400.0, 50400.0, 2.0, 2.05, 2.05])

    class _Cot(dict):
        def get(self, s, d=None):
            return next(seq)
    st, b = broker_nou(_Cot())
    b.set_hedge("BTC/USD:USD", -0.02, 50010.0, 0.0002)   # citește mijlocul o singură dată (50.000), nu și 50.400
    c, m = st.query("SELECT cost_usd, mijloc FROM executii")[0]
    assert m == 50000.0 and abs(c - 0.02 * 50000.0 * (SLIP + 0.0001)) < 1e-9, (c, m)
    b.mijloc_fn = lambda s: {"BTC/USD:USD": 50000.0, "DOT/USD:USD": 2.0}.get(s)
    b.open("DOT/USD:USD", 1, 500, 2.01, 1.9, 2, "test", 50, spread=0.003)
    b.apply_funding("DOT/USD:USD", 0.0001, 2.0)
    b.close("DOT/USD:USD", 1.99, "timp expirat", spread=0.003)
    b.set_hedge("BTC/USD:USD", 0.0, 49990.0, 0.0002)
    rez = b.reconciliaza(salveaza=False)
    assert rez.get("ok") is True, rez
    toate = st.query("SELECT cost_usd, cost_model_usd, sursa_mijloc FROM executii")
    assert len(toate) == 4 and all(r[2] == "cotatie" and r[0] > 0 for r in toate), toate
    ok("mijlocul înregistrat = cel cu care s-a executat (o singură citire); Σ registru = numerar")


if __name__ == "__main__":
    try:
        test_piata_plata_cost_complet_oricum_sare_ultimul_pret()
        test_simetrie_fara_cost_pe_mijloc()
        test_gap_peste_stop_primul_bid()
        test_executii_reale_iotx_wtioil()
        test_bani_reali_si_fara_mijloc_neschimbate()
        test_mijlocul_inregistrat_e_cel_folosit_si_reconcilierea()
        print(f"\nTOATE TESTELE [CONT] 08 AU TRECUT ({len(PASSED)})")
    except AssertionError as e:
        import traceback
        traceback.print_exc()
        print("TEST EȘUAT:", e)
        sys.exit(1)
    except Exception as e:
        import traceback
        traceback.print_exc()
        print("EROARE:", e)
        sys.exit(1)
