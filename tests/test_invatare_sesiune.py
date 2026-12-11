"""[11.12] Intrarea de învățare pe acțiuni tokenizate / indici numai cu tot orizontul în sesiunea bursei americane;
în afara sesiunii locul îl ia altă piață (numărul intrărilor nu scade). Motivul: 12 intrări pe acțiuni cu bursa închisă, −91 USD (−7,6 USD / intrare vs −3,7 pe crypto)."""
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pariuai import engine as E  # noqa: E402

n = 0


def ok(c, m):
    global n
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n += 1
    print("ok:", m)


syms = ["BTC/USD:USD", "SPX/USD:USD", "NVDAX/USD:USD", "EWY/USD:USD"]   # SPX pe Kraken = SPX6900 (crypto)
dec = pd.DataFrame({"symbol": syms, "ts": 1, "e_long_pb": 10.0, "e_short_pb": 5.0})
tk = {s: {"spread": 0.001, "vol24": 1e7} for s in syms}
fake = SimpleNamespace(broker=SimpleNamespace(positions={}, hedges={}), tickers=tk, bar_ms=3_600_000, s={"orizont_bare": 6})
# marți 15.12.2026: 15:00 UTC = 10:00 New York (sesiune, orizontul de 6 h cade în sesiune); 03:00 UTC = noaptea
zi = int(pd.Timestamp("2026-12-15 15:00", tz="UTC").timestamp() * 1000)
noapte = int(pd.Timestamp("2026-12-15 03:00", tz="UTC").timestamp() * 1000)
sambata = int(pd.Timestamp("2026-12-19 15:00", tz="UTC").timestamp() * 1000)
with mock.patch.object(E.features, "piete_inactive", return_value=set()):
    for t, asteptat, eticheta in ((noapte, {"BTC/USD:USD", "SPX/USD:USD"}, "noaptea: numai crypto"),
                                  (sambata, {"BTC/USD:USD", "SPX/USD:USD"}, "sâmbăta: numai crypto"),
                                  (zi, set(syms), "în sesiune, cu tot orizontul în ea: și acțiunile / indicii")):
        with mock.patch.object(E.time, "time", return_value=t / 1000):
            r = E.Engine._eligibile_invatare(fake, dec, pd.DataFrame())
        ok(set(r["symbol"]) == asteptat, f"{eticheta}: {sorted(r['symbol'])}")
    seara = int(pd.Timestamp("2026-12-15 18:30", tz="UTC").timestamp() * 1000)   # 13:30 NY: orizontul de 6 h depășește închiderea
    with mock.patch.object(E.time, "time", return_value=seara / 1000):
        r = E.Engine._eligibile_invatare(fake, dec, pd.DataFrame())
    ok(set(r["symbol"]) == {"BTC/USD:USD", "SPX/USD:USD"}, "orizontul trece de închiderea bursei: numai crypto")
print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
