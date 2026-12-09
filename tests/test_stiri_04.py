import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[ȘTIRI] 04 — 7 fluxuri noi cu altcoins + prima citire a unei surse intră ca arhivă (8.12.2026).
Înainte, în 24 h, 136 din 178 de piețe nu aveau nicio știre (ADA, AVAX, BNB, SUI, XLM, SHIB, PEPE…). Pe titlurile citite
pe 8.12 din crypto.news, CoinGape, Coinpedia, ZyCrypto, CoinJournal, CryptoDaily și Crypto News Flash: piețe cu știre în
24 h 45 -> 55 (61 cu titlurile din partea rezumată a fluxurilor lungi).
Plus: o sursă care răspunde abia după termenul primului ciclu aducea știri vechi de zile cu ora de acum (și pornea calea
rapidă pentru știri importante); acum prima ei citire reușită intră ca arhivă (publicare + 15 min).
Rulează: python tests/test_stiri_04.py"""
import os
import sys
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_stiri04_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import config  # noqa: E402,F401
from pariuai import stiri_surse as ss  # noqa: E402
from pariuai.news import HIST_DELAY_MS, NewsBrain, build_ticker_regex, tag_symbols  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
BAZE = ["BTC", "ETH", "ADA", "AVAX", "AAVE", "BNB", "CAKE", "ENA", "MORPHO", "SHIB", "DOGE", "XLM", "ZEC", "XRP",
        "MNT", "KAS", "SUI", "PEPE", "ARB", "ATOM", "XMR", "NVDAX", "TSLAX", "SPCXX"]
B2S = {b: f"{b}/USD:USD" for b in BAZE}
RX, KEYS = build_ticker_regex(B2S)


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def baze(text):
    return {s.split("/")[0] for s in tag_symbols(text, B2S, RX, KEYS)}


def test_surse_noi():
    urls = {u for _, u, _, _ in ss.SURSE}
    noi = {"https://crypto.news/feed/", "https://coingape.com/feed/", "https://coinpedia.org/news/feed/",
           "https://zycrypto.com/feed/", "https://coinjournal.net/feed/", "https://cryptodaily.co.uk/feed",
           "https://www.crypto-news-flash.com/feed/"}
    assert noi <= urls, sorted(noi - urls)
    assert len(ss.SURSE) >= 23, len(ss.SURSE)
    # robots.txt (AMBCrypto) și semnalul de conținut (U.Today) sunt respectate
    assert not any("ambcrypto.com" in u or "u.today" in u for u in urls)
    nume = [n for n, _, _, _ in ss.SURSE]
    assert len(nume) == len(set(nume)), "fiecare sursă are nume propriu (cheia din surse_stiri)"
    iv = {n: i for n, _, i, _ in ss.SURSE}
    assert iv["CryptoDaily"] >= 600, "fluxul CryptoDaily are ~1,4 MB: nu la 2 minute"
    ok("7 surse noi cu altcoins (fără AMBCrypto/U.Today); CryptoDaily la 15 min")


def test_legare_titluri_reale():
    # titluri citite pe 8.12 din sursele noi -> piețe care nu aveau nicio știre în 24 h
    cazuri = {
        "Aave set aside 65 million GHO for Avalanche, who can swap it?": {"AAVE", "AVAX"},
        "Morpho to debate taking a cut of lending interest": {"MORPHO"},
        "MSTFinance exploit leaves PancakeSwap pool with just 4,176 stablecoins": {"CAKE"},
        "Ethena Pay expands into the US with cashback and balance rewards": {"ENA"},
        "Cardano rebounds above $0.13 as whales dump 190 million ADA": {"ADA"},
        "XLM's 13% Bounce Leaves It Below Every Key Average as DTCC's 2027 Stellar Plan Waits": {"XLM"},
        "MST Finance Exploit Drains $2.6M From PancakeSwap Pool on BNB Chain": {"BNB", "CAKE"},
        "MNT Price Sinks 64% While Mantle Puts 1,500 Stocks On-Chain": {"MNT"},
        "Zcash sets a 48-hour target for its post-quantum testnet": {"ZEC"},
    }
    for t, astept in cazuri.items():
        assert baze(t) == astept, (t, baze(t))
    assert baze("Dogecoin And Shiba Inu Must Crash to Zero Before Bitcoin Finds Bottom, Bloomberg Strategist Drops "
                "Bombshell Warning") == {"DOGE", "SHIB", "BTC"}
    assert baze("Half-Time/Full-Time at 10 Crypto Sportsbooks: The Nine Outcomes and How They Pay") == set()
    ok("titlurile reale din sursele noi se leagă de ADA, AVAX, AAVE, BNB, CAKE, ENA, MORPHO, XLM, MNT, ZEC")


def _rss(items):
    x = "".join(f"<item><title>{t}</title><link>https://ex.com/{i}</link><pubDate>{d}</pubDate></item>"
                for i, (t, d) in enumerate(items))
    return f"<?xml version='1.0'?><rss version='2.0'><channel><title>t</title>{x}</channel></rss>".encode()


def test_prima_citire_e_arhiva():
    """O sursă care răspunde după termenul primului ciclu (bootstrap): știrea veche de 3 zile nu primește ora de acum."""
    store = Store(Path(TMP) / "m04.db")
    nb = NewsBrain(store, lambda: {})
    nb.set_markets([{"base": b, "symbol": s} for b, s in B2S.items()])
    vechi = time.gmtime(time.time() - 3 * 86400)
    d_vechi = time.strftime("%a, %d %b %Y %H:%M:%S +0000", vechi)
    d_nou = time.strftime("%a, %d %b %Y %H:%M:%S +0000", time.gmtime(time.time() - 120))
    raspuns = {"n": 0}

    def fals(url, timeout=None):
        if url == "https://crypto.news/feed/":
            raspuns["n"] += 1
            if raspuns["n"] == 1:
                return 200, _rss([("Cardano hack drains 40 million ADA from bridge", d_vechi)]), "application/rss+xml"
            return 200, _rss([("Cardano hack drains 40 million ADA from bridge", d_vechi),
                              ("Avalanche exploit drains 9 million AVAX from lending pool", d_nou)]), "application/rss+xml"
        return 200, b"<rss version='2.0'><channel></channel></rss>", "application/rss+xml"

    real = ss.descarca
    ss.descarca = fals
    try:
        t0 = int(time.time() * 1000)
        nb.collect()  # ciclu obișnuit (live), dar e prima citire reușită a sursei după pornire
        r = store.query("SELECT ts, avail_ts, received_ts FROM news WHERE title LIKE 'Cardano hack%'")
        assert len(r) == 1, r
        ts, av, rc = r[0]
        assert av == ts + HIST_DELAY_MS and av < t0 - 86400_000, ("știrea veche a primit ora de acum", ts, av, rc)
        k = ss.Cititor.cheie("crypto.news", "https://crypto.news/feed/")
        nb.cititor.stare[k]["ultima_incercare"] = 0  # sursa e din nou la rând
        nb.collect()  # a doua citire: știrea nouă e live (ora = acum)
        r2 = store.query("SELECT ts, avail_ts, received_ts FROM news WHERE title LIKE 'Avalanche exploit%'")
        assert len(r2) == 1 and r2[0][1] == r2[0][2] >= t0, r2
        v = store.query("SELECT first_seen FROM stiri_vazute WHERE titlu LIKE 'Cardano hack%'")
        assert v and v[0][0] >= t0, "first_seen rămâne ora reală a primei observări"
    finally:
        ss.descarca = real
    ok("prima citire a unei surse = arhivă (publicare + 15 min); a doua citire = live; first_seen = acum")


if __name__ == "__main__":
    print("[ȘTIRI] 04 — surse noi cu altcoins, prima citire ca arhivă")
    test_surse_noi()
    test_legare_titluri_reale()
    test_prima_citire_e_arhiva()
    print(f"OK: {len(PASSED)} verificări")
