"""Proba izolată a monitorului cu un observator M26 REAL (nu demonstrația): motor sintetic (fast_test), CompanieM26 adevărată
într-un PARIUAI_DATA temporar, cu o piață simulată controlată (lider BTC + urmăritor ETH + 4 piețe), alimentată la secundă.

Înainte de pornire se rulează 3 ore de ceas virtual pe același dosar (prognoze emise, etichete mature, învățare), apoi
compania M26 repornește din disc: lotul vechi nu mai are parametrii de la emitere (cazul „Contribuții indisponibile”), iar
loturile emise după repornire au explicația completă. Datele sunt SIMULATE și etichetate ca atare.

Utilizare:  python instrumente/monitor/proba_monitor.py --port 8899
Nu atinge date/, setările sau conturile reale; nu are chei; nu trimite nimic în afara calculatorului.
"""
import argparse
import math
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

DATA = tempfile.mkdtemp(prefix="proba_monitor_")
os.environ["PARIUAI_DATA"] = DATA                      # izolat ÎNAINTEA importurilor pariuai
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

SYMS = ["BTC/USD:USD", "ETH/USD:USD", "SOL/USD:USD", "XRP/USD:USD", "ADA/USD:USD", "DOGE/USD:USD"]


class Piata:
    """Mers aleator cu salturi deterministe: BTC la fiecare 90 min, ETH îl urmează după 15 min."""

    def __init__(self, seed=26):
        self.rng = np.random.default_rng(seed)
        self.p = {s: 100.0 * (k + 1) for k, s in enumerate(SYMS)}
        self.lock = threading.Lock()

    def la(self, t):
        with self.lock:
            out = {}
            for k, s in enumerate(SYMS):
                r = float(self.rng.normal(0, 0.0005))
                if s.startswith("BTC") and t % 5400 == 0:
                    r += 0.012 * (1 if (t // 5400) % 2 else -1)
                if s.startswith("ETH") and (t - 900) % 5400 == 0:
                    r += 0.012 * (1 if ((t - 900) // 5400) % 2 else -1)
                if (t + k) % 2:
                    continue
                self.p[s] *= math.exp(r)
                m = self.p[s]
                out[s] = dict(bid=m * 0.9999, ask=m * 1.0001, last=m, mid=m, ts=t, ts_primit=t, ts_server=t - 0.1,
                              funding=1e-5, vol24=1e6, spread=2e-4)
            return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8899)
    ap.add_argument("--ore", type=float, default=3.0)
    a = ap.parse_args()
    from pariuai.exchange import SyntheticExchange
    from pariuai.engine import Engine
    from pariuai.web import create_app
    from pariuai.observator_m26 import Observator
    from pariuai import companie_m26
    import uvicorn

    piata = Piata()
    d26 = Path(DATA) / "m26"
    acum = int(time.time())
    o = Observator(d26)
    for t in range(acum - int(a.ore * 3600), acum):     # ceas virtual: 3 h de istoric real calculat de observator
        o.pas(piata.la(t), t)
    o.meta.close()
    print(f"istoric virtual gata: {o.stare()['actualizari_online']} exemple învățate, date în {DATA}", flush=True)

    ex = SyntheticExchange(n_crypto=12, n_stocks=2, bars=1700)
    ex.cursor = 1500
    eng = Engine(exchange=ex, fast_test=True)
    eng.news.fetch_rss = lambda: []
    eng.say("Mesaj de probă cu caractere HTML: <b>nu trebuie îngroșat</b> & <script>x</script>", "warn")

    class Companie(companie_m26.CompanieM26):
        def _sursa(self):
            return piata.la(int(time.time())), None, None

    eng._m26 = Companie(eng)
    eng._m26.porneste()

    def bucla():
        eng.bootstrap()
        eng.tick(); eng.on_bar()
        while True:
            time.sleep(3)
            ex.advance(1); eng.tick(); eng.on_bar()
    threading.Thread(target=bucla, daemon=True).start()
    print(f"PROBA_GATA http://127.0.0.1:{a.port}/ (date simulate)", flush=True)
    uvicorn.run(create_app(eng), host="127.0.0.1", port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
