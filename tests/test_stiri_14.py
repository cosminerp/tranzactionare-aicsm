import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[ȘTIRI] 14 — căutarea Bing News (RSS) după numele monedelor fără acoperire în fluxuri (10.12.2026, rularea 17;
rularea 18: numele cu omonime în presa generală — Aptos, Celestia, Shiba Inu… — cer context crypto în titlu).
GDELT DOC 2.0 a răspuns HTTP 429 la toate cererile de pe calculator (08:55–09:23), ca la toți utilizatorii din
octombrie–noiembrie 2026. Pe memoria de la 09:23: 27 din 85 de piețe cu volum ≥ 100k USD fără nicio știre în 24 h.
Rulează: python tests/test_stiri_14.py"""
import os
import sys
import tempfile
import time
from email.utils import formatdate
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

TMP = tempfile.mkdtemp(prefix="pariuai_stiri14_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import config  # noqa: E402,F401
from pariuai import stiri_surse as ss  # noqa: E402
from pariuai import stiri_bing as sb  # noqa: E402  (pe codul vechi: ImportError)
from pariuai.news import NewsBrain  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
BAZE = ["BTC", "ETH", "SOL", "XRP", "USDT", "TAO", "BCH", "LTC", "QNT", "INJ", "DOT", "ALGO", "FET", "TIA", "TRUMP",
        "ZRO", "FIL", "NVDAX", "AAPLX", "NATGAS", "XAU", "EUR", "AMD"]


def ok(nume):
    PASSED.append(nume)
    print("OK  ", nume)


def _pub(ms):
    """(rularea 19) Bing scrie în pubDate ora Pacificului (SUA) cu eticheta „GMT”: o reproducem aici."""
    dec = getattr(sb, "decalaj_pacific_h", None)
    t = ms / 1000
    if dec is not None:
        t = ms / 1000 - 8 * 3600
        if dec(time.gmtime(t)) != 8:
            t = ms / 1000 - 7 * 3600
    return formatdate(t, usegmt=True)


def _item(titlu, real, ms, sursa="Exemplu"):
    from urllib.parse import quote
    link = ("http://www.bing.com/news/apiclick.aspx?ref=FexRss&amp;aid=&amp;tid=abc&amp;url="
            + quote(real, safe="").lower().replace("%2f", "%2f") + "&amp;c=123&amp;mkt=en-us")
    return (f"<item><title>{titlu}</title><link>{link}</link><description>...</description>"
            f"<pubDate>{_pub(ms)}</pubDate><News:Source>{sursa}</News:Source></item>")


def rss(now_ms):
    h = 3_600_000
    itemi = [
        _item("Bittensor Price (TAO - USD)", "https://markets.businessinsider.com/currencies/tao-usd", now_ms - h),
        _item("Litecoin Price (LTC)", "https://www.bitcoin.com/prices/ltc", now_ms - h),
        _item("DOT Price", "https://www.bitcoin.com/prices/dot", now_ms - h),
        _item("United States dollar - Injective (USD - INJ)", "https://markets.businessinsider.com/x", now_ms - h),
        _item("ALGO slides around 13.5% as oversold signals and fragile sentiment weigh",
              "https://tradersunion.com/news/algo-slides", now_ms - 2 * h),
        _item("FET Daily News: FET falls 28% in 7 days: ASI Alliance tests 2027 mainnet plan",
              "https://www.ainvest.com/news/fet-daily", now_ms - 3 * h),
        _item("Visa重磅收录Injective！稳定币规模30天暴涨355%", "https://www.blockweeks.com/a/1", now_ms - 4 * h),
        _item("Trump promotes Stephen Miller to chief of staff", "https://www.news8000.com/x", now_ms - h),
        _item("Deutsche Bank Research belässt Lanxess auf 'Hold' - Ziel 12 Euro", "https://www.t-online.de/x",
              now_ms - h),
        _item("Bitcoin Developers Reveal New Plan to Protect BTC From Quantum Attacks; Litecoin follows",
              "https://bitcoinist.com/bitcoin-quantum", now_ms - h),  # publicație citită direct
        _item("Celestia (TIA) Price Prediction: Bearish structure holds", "https://blockchain.news/tia",
              now_ms - 30 * h),  # prea veche: Bing o arată abia acum
        _item("$1,000 in the TRUMP Meme Coin at Its Peak Is Worth About $10 Today",
              "https://247wallst.com/investing/trump-coin", now_ms + 10 * 60_000),  # ora din viitor -> acum
    ]
    return ('<?xml version="1.0" encoding="utf-8" ?><rss version="2.0" '
            'xmlns:News="https://www.bing.com:443/news/search?q=x&amp;format=rss"><channel><title>Bing</title>'
            '<link>https://www.bing.com/news/search?q=x</link><description>Search results</description>'
            + "".join(itemi) + "</channel></rss>").encode("utf-8")


def test_grupuri():
    gr = sb.grupuri(BAZE)
    vazute = [b for g, _, _ in gr for b in g]
    for b in ("BTC", "ETH", "SOL", "XRP", "USDT", "NVDAX", "AAPLX", "NATGAS", "XAU", "EUR", "AMD"):
        assert b not in vazute, b
    for b in ("TAO", "BCH", "LTC", "QNT", "INJ", "DOT", "ALGO", "TIA", "TRUMP", "ZRO", "FIL"):
        assert b in vazute, b
    assert len(vazute) == len(set(vazute))
    for g, q, f in gr:
        assert q.count(" OR ") + 1 <= sb.TERMENI_PE_GRUP, q
        assert "(" not in q and "sourcelang" not in q, q
    q_tao = [q for g, q, f in gr if "TAO" in g][0]
    assert "bittensor" in q_tao, q_tao
    assert any('"bitcoin cash"' in q for _, q, _ in gr)
    u = sb.url_grup(q_tao)
    p = parse_qs(urlsplit(u).query)
    assert u.startswith("https://www.bing.com/news/search?") and p["format"] == ["rss"], u
    assert p["qft"] == ['sortbydate="1"'] and p["q"] == [q_tao], p
    assert sb.cheie(u) == f"Bing ({q_tao})"
    assert ss.Cititor.cheie("Bing", u) == sb.cheie(u) and ss.Cititor.cheie("Bing", sb.url_grup("x OR y")) != sb.cheie(u)
    # filtrul grupului: numele în orice scriere, tickerul doar cu majuscule
    f = sb.filtru_grup(["TAO", "BCH", "ALGO"], ["bittensor", "bitcoin cash", "algorand"])
    assert f.search("Bittensor rises 3%") and f.search("BITCOIN  CASH miners") and f.search("ALGO slides 13%")
    assert f.search("Price of $TAO jumps") and f.search("录Bittensor！")
    assert not f.search("Tao of investing") and not f.search("algorithmic trading") and not f.search("Bitcoin rises")
    ok("grupurile Bing: fără BTC/ETH/acțiuni/mărfuri, cel mult 6 nume, cheie pe grup, filtrul numelor din grup")


def test_rotatie():
    r = sb.Rotatie()
    t = 1_000_000.0
    a = r.surse(BAZE, now=t)
    assert len(a) == 1 and a[0][0] == "Bing" and a[0][2] == 0 and a[0][3] is not None, a
    assert r.surse(BAZE, now=t + 30) == []  # pauza între cereri
    assert r.surse(BAZE, ocupat=True, now=t + 200) == []  # cererea de dinainte încă așteaptă
    b = r.surse(BAZE, now=t + 200)
    assert len(b) == 1 and b[0][1] != a[0][1]
    n = len(r.grupuri)
    vazute = {a[0][1], b[0][1]}
    for i in range(n * 2):
        x = r.surse(BAZE, now=t + 400 + 200 * i)
        vazute.add(x[0][1])
    assert len(vazute) == n  # toate grupurile, pe rând
    ok(f"rotația Bing: un grup la ~2 minute, niciodată două cereri deodată, toate cele {n} grupuri pe rând")


def test_parseaza():
    now = int(time.time() * 1000)
    gr = sb.grupuri(BAZE)
    f = sb.filtru_grup([b for g, _, _ in gr for b in g], [a for g, q, _ in gr for a in q.replace('"', "").split(" OR ")])
    it = sb.parseaza_bing(rss(now), f, now)
    titluri = [i["title"] for i in it]
    assert titluri == ["ALGO slides around 13.5% as oversold signals and fragile sentiment weigh",
                       "FET Daily News: FET falls 28% in 7 days: ASI Alliance tests 2027 mainnet plan",
                       "Visa重磅收录Injective！稳定币规模30天暴涨355%",
                       "$1,000 in the TRUMP Meme Coin at Its Peak Is Worth About $10 Today"], titluri
    a = it[0]
    assert a["source"] == "Bing tradersunion.com" and a["url"] == "https://tradersunion.com/news/algo-slides", a
    assert abs(a["ts"] - (now - 2 * 3_600_000)) < 1000, a
    assert it[3]["ts"] == now and it[3]["source"] == "Bing 247wallst.com"  # ora din viitor -> acum
    # fără filtru: politica și germana intră (deci filtrul grupului e cel care le scoate); cotațiile și bitcoinist nu
    toate = [i["title"] for i in sb.parseaza_bing(rss(now), None, now)]
    assert any(t.startswith("Trump promotes") for t in toate) and not any("Price (" in t for t in toate)
    assert not any("bitcoinist" in i["source"] for i in sb.parseaza_bing(rss(now), None, now))
    # prin stiri_surse.parseaza (drumul Cititorului)
    assert [i["title"] for i in ss.parseaza(rss(now), "application/rss+xml", "Bing", f, now)] == titluri
    try:
        sb.parseaza_bing(b"<html><body>Verify you are human</body></html>", f, now)
        raise AssertionError("pagina HTML trebuia respinsă")
    except ValueError as e:
        assert "nu e RSS" in str(e) and "Verify" in str(e)
    assert sb.parseaza_bing(b"", f, now) == []
    ok("răspunsul Bing: fără cotații, fără titluri din afara grupului, fără publicațiile citite direct, fără >12 h")


def test_cititor_si_newsbrain():
    vechi = ss.descarca
    raspunsuri = {}

    def fals(url, timeout=ss.TIMEOUT):
        if "bing.com/news" in url:
            return raspunsuri.get("bing", (200, rss(int(time.time() * 1000)), "application/rss+xml"))
        if "gdeltproject" in url:
            return 429, b"Please limit requests to one every 5 seconds", "text/plain"
        return 200, b"<rss><channel></channel></rss>", "application/rss+xml"

    ss.descarca = fals
    try:
        st = Store(Path(TMP) / "m14.db")
        nb = NewsBrain(st, lambda: {})
        nb.set_markets([{"base": b, "symbol": f"{b}/USD:USD"} for b in BAZE])
        cerute = []
        orig = nb.cititor.citeste

        def spion(surse, *a, **k):
            cerute.extend(surse)
            return orig(surse, *a, **k)

        nb.cititor.citeste = spion
        # grupul care conține ALGO, FET, INJ, TRUMP: rotația pornește de la el
        nb.bing.surse(BAZE, now=0)  # calculează grupurile (fără cerere: pauza)
        idx = [i for i, g in enumerate(nb.bing.grupuri) if "ALGO" in g[0]][0]
        nb.bing.i, nb.bing.ultima = idx, 0.0
        nb.collect()
        b = [s for s in cerute if s[0] == "Bing"]
        assert len(b) == 1, b  # o singură cerere Bing pe ciclu
        assert all(s[0] != "Bing" for s in ss.SURSE)
        rows = st.query("SELECT symbols, source, ts, avail_ts, received_ts FROM news WHERE source LIKE 'Bing %'")
        sim = sorted(r[0] for r in rows)
        assert "ALGO/USD:USD" in sim, rows
        # prima citire a grupului = arhivă (publicare + 15 min), ca la toate sursele
        for r in rows:
            assert r[3] == r[2] + 15 * 60_000 and r[4] >= r[2], r
        v = st.query("SELECT sursa, legata FROM stiri_vazute WHERE sursa LIKE 'Bing %'")
        assert v and all(x[0].startswith("Bing ") for x in v), v
        assert not st.query("SELECT 1 FROM stiri_vazute WHERE titlu LIKE 'Trump promotes%' OR titlu LIKE '%Price (%'")
        k = sb.cheie(b[0][1])
        stare = st.query("SELECT reusite, eroare FROM surse_stiri WHERE cheie=?", (k,))
        assert stare == [(1, "")], stare
        # imediat după: nicio a doua cerere Bing (pauza de 110 s)
        cerute.clear()
        nb.collect()
        assert not [s for s in cerute if s[0] == "Bing"]
        # pagină de verificare în loc de RSS: eroarea apare în surse_stiri, restul surselor merg mai departe
        raspunsuri["bing"] = (200, b"<html><title>Verify</title>Please solve the challenge</html>", "text/html")
        nb.bing.ultima = 0.0
        cerute.clear()
        nb.collect()
        k2 = sb.cheie([s for s in cerute if s[0] == "Bing"][0][1])
        e = st.query("SELECT eroare FROM surse_stiri WHERE cheie=?", (k2,))
        assert e and "nu e RSS" in e[0][0], e
        # a doua citire a primului grup = știri proaspete: disponibile la citire, nu la publicare + 15 min
        raspunsuri.pop("bing")
        nb.bing.i, nb.bing.ultima = idx, 0.0
        nb._ton_cache = {}
        st.execute("DELETE FROM news WHERE source LIKE 'Bing %'")
        st.execute("DELETE FROM stiri_vazute WHERE sursa LIKE 'Bing %'")
        nb.collect()
        r2 = st.query("SELECT ts, avail_ts, received_ts FROM news WHERE source = 'Bing tradersunion.com'")
        assert r2 and r2[0][1] == r2[0][2] and r2[0][1] > r2[0][0], r2
    finally:
        ss.descarca = vechi
    ok("NewsBrain: un grup Bing pe ciclu, ALGO legat, cotațiile și politica nu intră, starea în surse_stiri")


def test_omonime():
    """(rularea 18) Titluri Bing reale din 10.12: orașul Aptos, „Celestia 2026” University Week nu intră; aceleași
    nume cu context crypto sau cu tickerul intră; numele fără omonime intră și fără context."""
    gr = sb.grupuri(["ADA", "ALGO", "APT", "TAO", "TIA", "SHIB", "DOGE", "HBAR", "LINK", "RUNE"])
    nume = [a for _, q, _ in gr for a in q.replace('"', "").split(" OR ")]
    f = sb.filtru_grup([b for g, _, _ in gr for b in g], nume)
    nu = ["Car crashes into Aptos music store, damages instruments and displays",
          "Video: Car crashes into Aptos music store, damages instruments and displays",
          "CWSSU-o skanggipa 'Celestia 2026' University Week-ko a·bachenga",
          "Shiba Inu puppy rescued from storm drain", "Man climbs chainlink fence at airport",
          "Hedera helix: how to keep ivy indoors"]
    da = ["Has Shiba Inu Ever Outperformed Dogecoin During a Crypto Bull Market?",
          "Could Pepe Coin or Shiba Inu Ever Reach 1 Cent?",
          "Chainlink Expands S&P Partnership With Stablecoin Scores on Canton Network",
          "Aptos price slides 5% as whales sell", "TIA bajo presión: señales técnicas mantienen el riesgo",
          "Cardano faces an infrastructure shakeup as Blockfrost prepares to shut down its API",
          "THORChain Targets Dec. 11 for Swap and Bonding Fixes", "How Long Did Dogecoin Take to Recover?",
          "Visa重磅收录Injective！稳定币规模30天暴涨355%"]
    for t in nu:
        assert not f.search(t), t
    for t in da[:-1]:
        assert f.search(t), t
    # drumul complet: din RSS, titlurile cu orașul Aptos nu ajung în listă
    now = int(time.time() * 1000)
    x = ('<?xml version="1.0"?><rss version="2.0"><channel><title>Bing</title>'
         + _item(nu[0], "https://www.ksbw.com/article/aptos", now - 3_600_000)
         + _item("Aptos Labs token unlock sends APT lower", "https://www.example.org/apt", now - 3_600_000)
         + "</channel></rss>").encode("utf-8")
    assert [i["title"] for i in sb.parseaza_bing(x, f, now)] == ["Aptos Labs token unlock sends APT lower"]
    ok("Bing: numele cu omonime (Aptos, Celestia, Shiba Inu, chainlink, Hedera) intră numai cu context crypto")


if __name__ == "__main__":
    t0 = time.time()
    for f in (test_grupuri, test_rotatie, test_parseaza, test_cititor_si_newsbrain, test_omonime):
        f()
    print(f"\n{len(PASSED)}/5 verificări trecute ({time.time() - t0:.1f} s)")
