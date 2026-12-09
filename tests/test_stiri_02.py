import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[ȘTIRI] 02 — surse noi, citite în paralel cu limită de timp; jurnalul titlurilor văzute (8.12.2026).
Înainte: 8 fluxuri citite unul după altul cu feedparser.parse(url), fără limită de timp, în bucla principală;
CoinDesk (/arc/outboundfeeds/rss/) dădea eroare și Yahoo (news/rssindex) 404 — 0 știri în 36 h de la ambele;
23 din 178 de piețe cu vreo știre în 24 h; titlurile nelegate se aruncau (procentul legat nu se putea măsura);
o mentenanță programată (dată din viitor) ar fi intrat cu ora publicării în viitor.
Acum: 16 surse + Yahoo pe simbolurile xStocks, câte un fir pe sursă, termen pentru bucla principală, preluarea
rezultatelor întârziate la ciclul următor, starea surselor în `surse_stiri`, fiecare titlu în `stiri_vazute`.
Rulează: python tests/test_stiri_02.py"""
import os
import sys
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_stiri02_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import config  # noqa: E402
from pariuai.news import NewsBrain  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def rss(*items):
    """items: (titlu, pubDate RFC 822)"""
    body = "".join(f"<item><title>{t}</title><link>https://x/{i}</link><pubDate>{d}</pubDate></item>"
                   for i, (t, d) in enumerate(items))
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>{body}</channel></rss>'.encode()


def rfc(ts):
    return time.strftime("%a, %d %b %Y %H:%M:%S +0000", time.gmtime(ts))


def test_surse_verificate():
    from pariuai import stiri_surse as ss
    urls = [u for _, u, _, _ in ss.SURSE]
    assert len(ss.SURSE) >= 15, len(ss.SURSE)
    assert not any("arc/outboundfeeds" in u or "rssindex" in u for u in urls), urls  # moarte: eroare / 404
    assert all(u.startswith("https://") for u in urls)
    nume = {n for n, _, _, _ in ss.SURSE}
    for n in ("CoinDesk", "CryptoSlate", "CryptoPotato", "Crypto Briefing", "Kraken Status", "Kraken Blog"):
        assert n in nume, n
    t = ss.tickere_actiuni(["AAPLX", "NVDAX", "SPCXX", "OPENAIX", "BTC", "QQQX", "XAUT", "ETHFI"])
    assert t == ["AAPL", "NVDA", "QQQ"], t  # SpaceX/OpenAI nu sunt la bursă; BTC/XAUT/ETHFI nu sunt xStocks
    y = ss.surse_yahoo(["AAPLX", "NVDAX", "QQQX", "TSLAX", "METAX", "AMZNX", "COINX"])
    assert len(y) == 2 and "s=AAPL,AMZN,COIN,META,NVDA&" in y[0][1], y
    ok("sursele moarte înlocuite (CoinDesk prin FeedBurner, Yahoo pe simbol); 16 surse + Yahoo pe xStocks")


def test_paralel_cu_termen_si_preluare_tarzie():
    from pariuai import stiri_surse as ss
    real = ss.descarca
    now = time.time()

    def fals(url, timeout=None):
        if "lent" in url:
            time.sleep(2.5)
            return 200, rss(("Solana late story", rfc(now - 60))), "application/rss+xml"
        if "agatat" in url:
            time.sleep(60)  # nu răspunde niciodată în timpul testului
        return 200, rss((f"Bitcoin story {url[-1]}", rfc(now - 120))), "application/rss+xml"

    ss.descarca = fals
    try:
        c = ss.Cititor()
        surse = [("A", "https://a/1", 120, None), ("B", "https://b/2", 120, None),
                 ("Lent", "https://lent/3", 120, None), ("Agatat", "https://agatat/4", 120, None)]
        t0 = time.time()
        items, chei = c.citeste(surse, termen_s=1.0)
        dt = time.time() - t0
        assert dt < 2.0, dt  # bucla principală nu mai așteaptă sursa care nu răspunde
        assert sorted(i["title"] for i in items) == ["Bitcoin story 1", "Bitcoin story 2"], items
        assert set(chei) == {"A", "B"}
        time.sleep(2.0)
        items2, chei2 = c.citeste(surse, termen_s=0.5)  # A, B: încă în interval; Agățat: încă în curs
        assert [i["title"] for i in items2] == ["Solana late story"] and chei2 == ["Lent"], (items2, chei2)
        assert c.stare["Lent"]["reusite"] == 1 and c.stare["Lent"]["ms"] >= 2000
        assert "Agatat" in c._in_curs and c.stare["Agatat"]["cereri"] == 0  # a doua cerere nu pornește peste prima
    finally:
        ss.descarca = real
    ok("sursele se citesc în paralel: 1,0 s în loc să aștepte sursa blocată; rezultatul întârziat vine la ciclul următor")


def test_erori_izolate():
    from pariuai import stiri_surse as ss
    real = ss.descarca
    now = time.time()

    def fals(url, timeout=None):
        if "404" in url:
            return 404, b"not found", "text/html"
        if "rupt" in url:
            raise ConnectionError("conexiune refuzată")
        return 200, rss(("Ethereum ok", rfc(now - 30))), "application/rss+xml"

    ss.descarca = fals
    try:
        c = ss.Cititor()
        items, _ = c.citeste([("X", "https://x/404", 120, None), ("Y", "https://y/rupt", 120, None),
                              ("Z", "https://z/ok", 120, None)], termen_s=3.0)
        assert [i["title"] for i in items] == ["Ethereum ok"]
        assert c.stare["X"]["eroare"] == "HTTP 404" and c.stare["X"]["reusite"] == 0
        assert c.stare["Y"]["eroare"].startswith("ConnectionError") and c.stare["Z"]["eroare"] == ""
        assert c.stare["Z"]["cea_mai_noua_pub"] == int(now - 30) * 1000
    finally:
        ss.descarca = real
    ok("o sursă cu 404 sau fără conexiune se notează cu eroarea ei și nu le oprește pe celelalte")


def test_viitor_si_filtru_kraken():
    from pariuai import stiri_surse as ss
    now = time.time()
    x = rss(("Order Entry System Maintenance", rfc(now + 2 * 86400)), ("Cosmos (ATOM) – Emergency Chain Halt", rfc(now - 600)))
    items = ss.parseaza(x, "application/rss+xml", "Kraken Status", None, now_ms=int(now * 1000))
    assert all(i["ts"] <= int(now * 1000) for i in items), items  # mentenanța programată nu e „publicată în viitor”
    blog = rss(("Win €500,000 this holiday season: every euro you deposit is an entry", rfc(now - 60)),
               ("Get up to $100 in BTC with our Black Friday Deposit & Trade Bonus", rfc(now - 60)),
               ("XTEN is available for trading!", rfc(now - 60)),
               ("Stock perps are live on Kraken Pro: trade with leverage, even after 4pm", rfc(now - 60)))
    t = [i["title"] for i in ss.parseaza(blog, "", "Kraken Blog", ss.LISTARI_RE)]
    assert t == ["XTEN is available for trading!", "Stock perps are live on Kraken Pro: trade with leverage, even after 4pm"], t
    st = Store(os.path.join(TMP, "viitor.db"))
    nb = NewsBrain(st, config.load)
    nb.set_markets([{"base": "ATOM", "symbol": "ATOM/USD:USD"}, {"base": "BTC", "symbol": "BTC/USD:USD"}])
    viitor = [{"title": "Cosmos (ATOM) – Emergency Chain Halt and Upgrade", "source": "Kraken Status", "url": "",
               "ts": int((now + 3 * 86400) * 1000), "summary": "", "sentiment": None}]
    for live in (True, False):
        nb.ingest([dict(viitor[0], title=viitor[0]["title"] + (" L" if live else " A"))], live=live)
    r = st.query("SELECT ts, avail_ts FROM news")
    assert len(r) == 2 and all(ts <= time.time() * 1000 and av <= time.time() * 1000 + 16 * 60_000 for ts, av in r), r
    ok("o dată din viitor nu devine ora publicării; Kraken Blog: listările rămân, promoțiile (€, BTC bonus) nu")


def test_jurnal_vazute_si_masura():
    from pariuai import stiri_surse as ss
    from pariuai.stiri_masura import masura
    real = ss.descarca
    now = time.time()
    feed = rss(("Ripple (XRP) jumps after ETF filing", rfc(now - 300)), ("Hyperliquid books record weekly revenue", rfc(now - 400)),
               ("Kraken clears a federal hurdle to offer custody", rfc(now - 500)), ("Bitcoin slips below $48,000", rfc(now - 600)))
    ss.descarca = lambda url, timeout=None: ((200, feed, "application/rss+xml") if "cryptopotato" in url
                                             else (404, b"", "text/html") if "coindesk" in url.lower()
                                             else (200, rss(), "application/rss+xml"))
    try:
        st = Store(os.path.join(TMP, "vazute.db"))
        nb = NewsBrain(st, config.load)
        nb.set_markets([{"base": b, "symbol": f"{b}/USD:USD"} for b in ("BTC", "XRP", "HYPE", "NVDAX")])
        n = nb.collect()
        assert n == 3, n  # 3 legate intră în `news`; titlul fără piață rămâne doar în jurnal
        v = st.query("SELECT titlu, legata, first_seen, ts FROM stiri_vazute ORDER BY titlu")
        assert len(v) == 4 and sum(x[1] for x in v) == 3, v
        assert all(x[3] < x[2] for x in v)  # publicarea și prima observare sunt separate
        fs = {x[0]: x[2] for x in v}
        nb.cititor.stare = {k: dict(s, ultima_incercare=0) for k, s in nb.cititor.stare.items()}  # forțez recitirea
        time.sleep(0.01)
        nb.collect()
        v2 = st.query("SELECT titlu, first_seen FROM stiri_vazute")
        assert len(v2) == 4 and all(fs[t] == f for t, f in v2), v2  # first_seen rămâne prima observare
        m = masura(st, now_ms=int(time.time() * 1000) + 1, ore=24)
        assert m["titluri_vazute"] == 4 and m["legate_pct"] == 75.0, m
        assert m["vazute_pe_sursa"]["CryptoPotato"] == {"titluri": 4, "legate": 3}, m["vazute_pe_sursa"]
        assert m["surse"]["CoinDesk"]["eroare"] == "HTTP 404" and m["surse"]["CoinDesk"]["cereri"] == 2, m["surse"]["CoinDesk"]
        assert m["surse"]["CryptoPotato"]["reusite"] == 2 and m["surse"]["CryptoPotato"]["ultima_publicare_h"] < 0.2
        assert any(k.startswith("Yahoo Finance (NVDA") for k in m["surse"]), list(m["surse"])
    finally:
        ss.descarca = real
    ok("fiecare titlu citit intră în stiri_vazute (first_seen ≠ publicare); măsurătoarea dă % legate și starea surselor")


if __name__ == "__main__":
    t0 = time.time()
    for fn in [test_surse_verificate, test_paralel_cu_termen_si_preluare_tarzie, test_erori_izolate,
               test_viitor_si_filtru_kraken, test_jurnal_vazute_si_masura]:
        fn()
    print(f"\n{len(PASSED)} verificări trecute în {time.time() - t0:.1f} s")
