import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""Culoarul Știri, rularea 30 (10.12.2026): Yahoo la 240 s și pauză după HTTP 429 pentru orice sursă.

1. Yahoo e cerut la fiecare al doilea ciclu de colectare (120 s), nu la al cincilea: în 20 de minute, 6 cereri pe grup
   (înainte 2). Celelalte surse își păstrează intervalul.
2. O sursă care răspunde 429 nu mai e cerută PAUZA_429_S secunde (celelalte merg mai departe), apoi e reîncercată;
   o citire reușită șterge pauza. Starea arată „HTTP 429”.
3. Fără 429, nimic nu se schimbă: o eroare 404/500 sau o excepție nu pune pauză (sursa e reîncercată la intervalul ei).
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pariuai import stiri_surse as ss  # noqa: E402

RSS = (b'<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>'
       b'<item><title>Bitcoin rises as ETF inflows return</title><link>https://x.test/a</link>'
       b'<pubDate>Thu, 10 Dec 2026 20:00:00 GMT</pubDate></item></channel></rss>')


class Retea:
    """Înlocuiește descarca: răspunsul fiecărui url vine din `coduri` (implicit 200 cu un flux RSS)."""

    def __init__(self):
        self.cereri = []
        self.coduri = {}

    def __call__(self, url, timeout=None):
        self.cereri.append(url)
        cod = self.coduri.get(url, 200)
        if isinstance(cod, Exception):
            raise cod
        return cod, (RSS if cod == 200 else b"Too Many Requests"), "application/rss+xml"


class Ceas:
    """Ceasul modulului stiri_surse (time.time), mutat de test; restul modulului time rămâne cel real."""

    def __init__(self, t):
        self.t = float(t)

    def time(self):
        return self.t

    def __getattr__(self, nume):
        return getattr(time, nume)


def _cicluri(cit, surse, t0, n, pas=120.0):
    """n cicluri de colectare la `pas` secunde, cu ceasul modulului pe ora ciclului."""
    ceas = Ceas(t0)
    vechi = ss.time
    ss.time = ceas
    try:
        for i in range(n):
            ceas.t = t0 + i * pas
            cit.citeste(surse, termen_s=5.0, now=ceas.t)
    finally:
        ss.time = vechi


def test_yahoo_la_fiecare_al_doilea_ciclu():
    assert ss.YAHOO_INTERVAL <= 240, ss.YAHOO_INTERVAL
    assert ss.YAHOO_INTERVAL > 120, "nu la fiecare ciclu: ar dubla cererile fără câștig"
    y = ss.surse_yahoo(["AAPLX", "NVDAX", "TSLAX", "BTC", "ETH"])
    assert y and all(i == ss.YAHOO_INTERVAL for _, _, i, _ in y)
    vechi = ss.descarca
    r = Retea()
    ss.descarca = r
    try:
        cit = ss.Cititor()
        surse = y + [("Cointelegraph", "https://cointelegraph.test/rss", 120, None),
                     ("Kraken Blog", "https://kraken.test/feed", 600, None)]
        _cicluri(cit, surse, time.time(), 10)  # 10 cicluri de 120 s = 20 min
    finally:
        ss.descarca = vechi
    n_yahoo = sum(1 for u in r.cereri if "yahoo" in u)
    assert n_yahoo == 5 * len(y), (n_yahoo, len(y))  # ciclurile 0, 2, 4, 6, 8 (înainte: 0 și 5)
    assert sum(1 for u in r.cereri if "cointelegraph" in u) == 10
    assert sum(1 for u in r.cereri if "kraken" in u) == 2


def test_pauza_dupa_429():
    vechi = ss.descarca
    r = Retea()
    refuz = "https://www.coindesk.test/arc/outboundfeeds/rss/"
    bun = "https://cointelegraph.test/rss"
    r.coduri[refuz] = 429
    ss.descarca = r
    try:
        cit = ss.Cititor()
        surse = [("CoinDesk (oficial)", refuz, 120, None), ("Cointelegraph", bun, 120, None)]
        t0 = time.time()
        _cicluri(cit, surse, t0, 7)  # 0–12 min: sub pauza de 15 min
        st = cit.stare["CoinDesk (oficial)"]
        assert st["eroare"] == "HTTP 429" and st["http"] == 429, st
        assert r.cereri.count(refuz) == 1, r.cereri.count(refuz)  # înainte: 7 cereri, toate 429
        assert r.cereri.count(bun) == 7
        assert st["pauza_pana"] >= int((t0 + ss.PAUZA_429_S - 5) * 1000)
        # după pauză se reîncearcă; acum răspunde 200, deci pauza se șterge și sursa revine la 2 min
        r.coduri[refuz] = 200
        t1 = t0 + ss.PAUZA_429_S + 10
        _cicluri(cit, surse, t1, 3)
        assert r.cereri.count(refuz) == 4, r.cereri.count(refuz)
        st = cit.stare["CoinDesk (oficial)"]
        assert st["eroare"] == "" and not st.get("pauza_pana") and st["reusite"] == 3 and st["cereri"] == 4, st
    finally:
        ss.descarca = vechi


def test_alte_erori_fara_pauza():
    """(rularea 33, mandatul 10 §2.1: „reia incremental cu așteptare progresivă”) O eroare izolată (nu 429) se
    reîncearcă la intervalul obișnuit, fără pauză; de la a doua eroare consecutivă pauza crește (asteptare_s):
    în 4 cicluri de 120 s, cererile 0, 1 și 3 (ciclul 2 e în pauză). Înainte de rularea 33: 4 cereri, fără pauză."""
    vechi = ss.descarca
    r = Retea()
    u404, u500, uexc = "https://a.test/404", "https://b.test/500", "https://c.test/exc"
    r.coduri.update({u404: 404, u500: 500, uexc: ConnectionError("reset")})
    ss.descarca = r
    try:
        cit = ss.Cititor()
        surse = [("A", u404, 120, None), ("B", u500, 120, None), ("C", uexc, 120, None)]
        t0 = time.time()
        _cicluri(cit, surse, t0, 1)
        for k in ("A", "B", "C"):  # o singură eroare: nicio pauză
            assert not cit.stare[k].get("pauza_pana") and cit.stare[k]["erori_consecutive"] == 1, cit.stare[k]
        _cicluri(cit, surse, t0 + 120, 3)
    finally:
        ss.descarca = vechi
    for u in (u404, u500, uexc):
        assert r.cereri.count(u) == 3, (u, r.cereri.count(u))
    assert cit.stare["A"]["eroare"] == "HTTP 404" and cit.stare["A"]["erori_consecutive"] == 3
    assert cit.stare["C"]["eroare"].startswith("ConnectionError")
    assert ss.asteptare_s(120, 1) == 0 and ss.asteptare_s(120, 2) == 240 and ss.asteptare_s(120, 9) == ss.PAUZA_MAX_S


if __name__ == "__main__":
    for f in (test_yahoo_la_fiecare_al_doilea_ciclu, test_pauza_dupa_429, test_alte_erori_fara_pauza):
        f()
        print("ok", f.__name__)
    print("test_stiri_26: toate verificările au trecut")
