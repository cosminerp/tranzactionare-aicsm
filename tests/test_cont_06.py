import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[CONT] 06 — reparația P0.2: execuțiile se înregistrează cu mijlocul real al cotației.

Găsit pe 9.12 (bilanțul pauzei): toate cele 61 de execuții din 8–9.12 au `executii.sursa_mijloc` = „ref”, adică mijlocul
a fost înlocuit cu prețul de referință și spreadul plătit față de mijloc nu s-a măsurat niciodată (cost = model, 4,61 pb).
Cauza: motorul ia mijlocul din `tickers[s]["mid"]`, dar fluxul WebSocket (`wsfeed.TickerFeed`) nu punea `mid` (doar
REST-ul îl pune), iar `{**rest, **ws}` acoperă tickerul REST cu cel din flux.
Pe codul vechi pică: tickerul din flux n-are `mid`, execuția iese „ref”. Pe cel nou: `mid` = (bid + ask) / 2, execuția
„cotatie” cu costul față de mijloc; fără bid/ask nu se inventează mijlocul (rămâne „ref”). Rulează: python tests/test_cont_06.py"""
import json
import os
import sys
import tempfile

TMP = tempfile.mkdtemp(prefix="pariuai_cont06_")
os.environ["PARIUAI_DATA"] = TMP
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pariuai.broker import PaperBroker  # noqa: E402
from pariuai.store import Store  # noqa: E402
from pariuai.wsfeed import TickerFeed  # noqa: E402

PASSED = []


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _flux():
    f = TickerFeed("ws://127.0.0.1:1")
    f.set_markets([{"id": "PF_XRPUSD", "symbol": "XRP/USD:USD"}, {"id": "PF_FARAUSD", "symbol": "FARA/USD:USD"}])
    f._on_message(json.dumps({"feed": "ticker", "product_id": "PF_XRPUSD", "last": 2.0, "markPrice": 2.0005,
                              "bid": 1.998, "ask": 2.004, "funding_rate": 0.0}))
    f._on_message(json.dumps({"feed": "ticker", "product_id": "PF_FARAUSD", "last": 1.0, "markPrice": 1.0}))
    return f


def test_fluxul_da_mijlocul():
    snap = _flux().snapshot()
    x = snap["XRP/USD:USD"]
    assert abs(x["mid"] - 2.001) < 1e-12, x
    assert abs(x["spread"] - 0.003) < 1e-12 and x["last"] == 2.0, x   # restul tickerului neschimbat
    assert snap["FARA/USD:USD"].get("mid") is None, snap["FARA/USD:USD"]
    ok("fluxul WebSocket: mid = (bid + ask) / 2 = 2,001; fără bid/ask, mid lipsește (nu se inventează)")


def test_executia_se_inregistreaza_cu_mijlocul_real():
    snap = _flux().snapshot()
    rest = {"XRP/USD:USD": {"last": 2.0, "mid": 1.9, "spread": 0.003}}   # REST mai vechi, acoperit de flux (ca în motor)
    tickers = {**rest, **snap}
    st = Store(os.path.join(TMP, "memorie.db"))
    b = PaperBroker(st, 10000.0)
    b.file = type(b.file)(os.path.join(TMP, "simulare.json"))
    b.mijloc_fn = lambda s: (tickers.get(s) or {}).get("mid")   # exact ca engine.py (`paper.mijloc_fn`)
    b.open("XRP/USD:USD", 1, 100.0, 2.0, 1.94, 3, "[învățare] test", 6.0, spread=0.003)
    b.open("FARA/USD:USD", -1, 100.0, 1.0, 1.03, 3, "[învățare] test", 3.0, spread=0.0005)
    rows = {s: (m, src, c, cm) for s, m, src, c, cm in
            st.query("SELECT simbol, mijloc, sursa_mijloc, cost_usd, cost_model_usd FROM executii")}
    m, src, cost, cost_model = rows["XRP/USD:USD"]
    assert src == "cotatie" and abs(m - 2.001) < 1e-12, rows
    # [CONT] M10/V4: cumpărare la ask + alunecare, de la mijloc: 2,001 × (1 + 3 pb + spread/2) = 2,0046018;
    # față de mijloc: 0,0036018 × 100 = 0,36 USD (exact modelul); față de ultimul preț 2,0: 0,46 USD
    assert abs(cost - 0.36018) < 1e-6 and abs(cost_model - 0.46018) < 1e-6, (cost, cost_model)
    assert rows["FARA/USD:USD"][1] == "ref", rows
    ok(f"execuția XRP: mijlocul 2,001 din cotație („cotatie”), cost față de mijloc {cost:.2f} USD "
       f"(model față de ultimul preț {cost_model:.2f}); fără bid/ask rămâne „ref”")


if __name__ == "__main__":
    try:
        test_fluxul_da_mijlocul()
        test_executia_se_inregistreaza_cu_mijlocul_real()
        print(f"\nTOATE TESTELE [CONT] 06 AU TRECUT ({len(PASSED)})")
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
