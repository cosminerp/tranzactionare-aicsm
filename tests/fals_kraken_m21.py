"""Un Kraken Futures fals, determinist, pentru testele M21: grafice mark 1 h, rate de finanțare, tickers — toate limitate la ceasul
injectat (nimic din viitor). Ceasul avansează la fiecare cerere, ca în realitate."""
import re
from datetime import datetime, timezone

import numpy as np

CONTRACTE = ("PF_XBTUSD", "PF_ETHUSD", "PF_SOLUSD", "PF_XRPUSD", "PF_DOGEUSD", "PF_ADAUSD")
H = 3_600_000
T0 = 1767225600000          # 2026-01-01 00:00 UTC


class Fals:
    def __init__(self, ore=4000, seed=11, acum=None):
        rng = np.random.default_rng(seed)
        n = ore
        btc = np.cumsum(rng.normal(0, .004, n))
        self.px = {}
        for j, s in enumerate(CONTRACTE):
            if s == "PF_XBTUSD":
                z = btc
            else:
                e = np.zeros(n)
                u = rng.normal(0, .008, n)
                for i in range(1, n):
                    e[i] = 0.9 * e[i - 1] + u[i]
                z = 1.2 * btc + e
            self.px[s] = 100 * (j + 1) * np.exp(z)          # px[s][i] = închiderea barei care se deschide la T0 + i h
        self.fund = {s: rng.normal(1e-5, 5e-6, n) for s in CONTRACTE}
        self.acum = acum or T0
        self.pas_ms = {"tickers": 15_000, "charts": 500, "funding": 200}
        self.fara_bara_noua = False
        self.fara_tickers = False
        self.cereri = 0

    def __call__(self):
        return self.acum

    def _iso(self, ms):
        return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    def pret(self, s, ms):
        i = int((ms - T0) // H)
        return float(self.px[s][min(i, len(self.px[s]) - 1)])

    def get(self, url, timeout=None):
        self.cereri += 1
        m = re.search(r"/charts/v1/mark/(\w+)/1h\?from=(\d+)&to=(\d+)", url)
        if m:
            self.acum += self.pas_ms["charts"]
            s, a, b = m.group(1), int(m.group(2)), int(m.group(3))
            ultima_inchisa = (self.acum // H) * H - H          # deschiderea ultimei bare închise
            if self.fara_bara_noua:
                ultima_inchisa -= H
            out = []
            for ts in range(a * 1000, min(b * 1000, ultima_inchisa + 1), H):
                i = (ts - T0) // H
                if 0 <= i < len(self.px[s]):
                    out.append({"time": ts, "close": self.px[s][i]})
                if len(out) >= 2000:
                    break
            return {"candles": out, "more_candles": len(out) >= 2000}
        m = re.search(r"historicalfundingrates\?symbol=(\w+)", url)
        if m:
            self.acum += self.pas_ms["funding"]
            s = m.group(1)
            n = int((self.acum - T0) // H)
            return {"rates": [{"timestamp": self._iso(T0 + (i + 1) * H), "fundingRate": 0.0, "relativeFundingRate": float(self.fund[s][i])}
                              for i in range(max(0, n - 6000), n)]}
        if "tickers" in url:
            self.acum += self.pas_ms["tickers"]
            if self.fara_tickers:
                raise OSError("rețea indisponibilă")
            t = []
            for s in CONTRACTE:
                p = self.pret(s, self.acum - H)                  # ultimul preț cunoscut
                t.append({"symbol": s, "bid": p * (1 - 1e-4), "ask": p * (1 + 1e-4), "bidSize": 10, "askSize": 10, "markPrice": p,
                          "fundingRate": 0.0})
            return {"tickers": t, "serverTime": self._iso(self.acum)}
        raise ValueError(url)


class CeasFals:
    def __init__(self, f):
        self.f = f
        self.dec = []

    def masoara(self, *a):
        pass

    def __call__(self):
        return self.f.acum

    @property
    def decalaj_ms(self):
        return 0
