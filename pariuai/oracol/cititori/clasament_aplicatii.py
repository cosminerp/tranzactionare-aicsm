"""Pe ce loc sunt aplicațiile de crypto printre aplicațiile gratuite din App Store (SUA): când Coinbase urcă spre primele zece, au venit cumpărătorii mici. Lista publică a Apple (RSS), două cereri la jumătate de oră.
Istoria nu e publică: se strânge de azi înainte. Adrese: itunes.apple.com/us/rss/topfreeapplications/limit=100/json și .../genre=6015 (Finanțe)."""
from __future__ import annotations

from . import Citit, ev

ADRESA = "https://itunes.apple.com/us/rss/topfreeapplications/limit=100/{}json"
APLICATII = {"coinbase": "Coinbase", "binance": "Binance", "kraken": "Kraken", "crypto.com": "Crypto.com", "robinhood": "Robinhood", "phantom": "Phantom", "metamask": "MetaMask", "trust": "Trust Wallet", "kalshi": "Kalshi",
             "polymarket": "Polymarket", "okx": "OKX", "bybit": "Bybit", "gemini": "Gemini", "moonshot": "Moonshot", "pump.fun": "Pump.fun", "hyperliquid": "Hyperliquid", "uphold": "Uphold", "base app": "Base", "fomo": "Fomo"}
NU = ("google gemini", "robinhood credit", "trust &", "truist")
TREPTE = (50, 25, 10, 5, 1)
AFARA = 101                                                  # nu e în primele 100


def locuri(d) -> dict:
    """{aplicația: locul}, prima potrivire"""
    o = {}
    for i, x in enumerate((d.get("feed") or {}).get("entry") or [], 1):
        t = f"{(x.get('im:name') or {}).get('label', '')} {(x.get('im:artist') or {}).get('label', '')}".lower()
        for c, n in APLICATII.items():
            if n not in o and (t.startswith(c) or f" {c}" in t) and not any(z in t for z in NU):
                o[n] = i
    return o


class Cititor(Citit):
    id, nume, fel = "clasament_aplicatii", "Aplicațiile de crypto în App Store", "atenție"
    ritm_s, usor = 1800, True
    gazde = {"itunes.apple.com": 1.0}
    serii = {"loc_aplicatii": 1800, "loc_finante": 1800}     # 1 = primul loc; 101 = nu e în primele 100

    def citeste(self, net, acum):
        T, F = locuri(net.json(ADRESA.format(""))), locuri(net.json(ADRESA.format("genre=6015/")))
        if not F:
            raise ValueError("listă fără nicio aplicație cunoscută")
        stiu, E = self.tine.setdefault("vazute", []), []
        for n in sorted(set(T) | set(F)):
            if n not in stiu:
                stiu.append(n)
        C = [("loc_aplicatii", n, None, T.get(n, AFARA)) for n in stiu] + [("loc_finante", n, None, F.get(n, AFARA)) for n in stiu]
        for n in ("Coinbase", "Robinhood", "Crypto.com", "Phantom", "Moonshot"):
            a, l = self.tine.get("loc_" + n), T.get(n, AFARA)
            sus = [t for t in TREPTE if l <= t and a is not None and a > t]
            jos = [t for t in TREPTE if a is not None and a <= t < l and l > 1.5 * t]
            if sus:
                E.append(ev("sentiment", f"Aplicația {n} a urcat pe locul {l} din toate aplicațiile gratuite din SUA (era pe {a if a < AFARA else 'peste 100'})", ["BTC"] if n in ("Coinbase", "Robinhood") else [], None, 2 + TREPTE.index(min(sus)) * .75,
                            acum, f"{n}|{min(sus)}|{int(acum) // 86400}", pe_scurt="aplicație urcată în clasament", loc=l, era=a))
            if a is None or sus or jos or l < a:
                self.tine["loc_" + n] = l
        self.text = "în toate aplicațiile: " + (", ".join(f"{n} pe {l}" for n, l in sorted(T.items(), key=lambda x: x[1])[:4]) or "niciuna în primele 100") + "; la Finanțe: Coinbase pe " + str(F.get("Coinbase", "peste 100"))
        return E, C
