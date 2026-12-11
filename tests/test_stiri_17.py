import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[ȘTIRI] 17 — Bing caută și pe O SINGURĂ monedă, pentru piețele cu volum fără nicio știre (10.12.2026, rularea 21).
Un flux Bing are doar ~12 articole (`count=50` dă 14), deci într-un grup de 6 nume monedele populare le acoperă pe
celelalte: pe calculator, 13 din 18 grupuri citite după repornirea de la 13:04 au dat 0 titluri, iar 45 din cele 89 de
piețe cu volum ≥ 100k USD n-aveau nicio știre în 24 h (ZEC 40 mil. USD, NEAR 12, TAO 6,7…). Căutarea pe un singur
nume (10.12, ~11:45 UTC) găsește articole din ultimele 12 h pentru TAO, NEAR și LTC (0 pentru ZEC). Acum, căutările
alternează: o monedă din lista piețelor fără știre (cea căutată cel mai demult), apoi un grup obișnuit; ritmul
total rămâne o cerere la ~2 minute. Plus: încă trei forme de pagini de cotație care treceau drept știri.
Rulează: python tests/test_stiri_17.py"""
import calendar
import os
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

TMP = tempfile.mkdtemp(prefix="pariuai_stiri17_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import config  # noqa: E402,F401
from pariuai import stiri_bing as sb  # noqa: E402
from pariuai.stiri_bing import grup_moneda  # noqa: E402  (pe codul vechi: ImportError)
from pariuai.news import NewsBrain  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000


def ok(nume):
    PASSED.append(nume)
    print("OK  ", nume)


def ms(s):
    return calendar.timegm(time.strptime(s, "%Y-%m-%d %H:%M")) * 1000


def rss(items):
    out = []
    for pub, t, dom in items:
        t = t.replace("&", "&amp;")
        u = "https://" + dom + "/articol/" + str(abs(hash(t)) % 10_000_000)
        link = "http://www.bing.com/news/apiclick.aspx?ref=FexRss&amp;url=" + quote(u, safe="") + "&amp;c=1"
        out.append(f"<item><title>{t}</title><link>{link}</link><pubDate>{pub}</pubDate></item>")
    return ('<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel><title>Bing</title>'
            + "".join(out) + "</channel></rss>").encode("utf-8")


# Fluxuri Bing reale pe o singură monedă, citite la 10.12.2026 ~11:45 UTC (pubDate = ora Pacificului, eticheta „GMT”)
LTC = [
    ("Thu, 10 Dec 2026 03:21:00 GMT", "Litecoin (LTC) retrocede 0,92% el 10 de diciembre de 2026 y mantiene señales bajistas", "www.diariobitcoin.com"),
    ("Thu, 10 Dec 2026 02:58:00 GMT", "Litecoin Price (LTC - USD)", "www.businessinsider.com"),
    ("Thu, 10 Dec 2026 01:40:00 GMT", "Litecoin Price (LTC) in US Dollars and Euros", "cryptoticker.io"),
    ("Wed, 09 Dec 2026 23:50:00 GMT", "Los principales traders de Binance mantienen la apuesta alcista sobre Litecoin", "www.estrategiasdeinversion.com"),
    ("Wed, 09 Dec 2026 15:32:00 GMT", "United States dollar - Litecoin (USD - LTC)", "www.businessinsider.com"),
    ("Wed, 09 Dec 2026 13:33:00 GMT", "Litecoin to USD price Chart", "crypto.news"),
    ("Wed, 09 Dec 2026 00:14:00 GMT", "Litecoin Price (LTC)", "www.bitcoin.com"),
    ("Mon, 07 Dec 2026 23:31:00 GMT", "Litecoin (LTC) Price Prediction: $35.67 tests $34.66 support as LiteFinance flags $49.96 for 2026", "blockchain.news"),
]
TAO = [
    ("Wed, 09 Dec 2026 23:42:00 GMT", "Bittensor (TAO) Price Prediction: $152.90 tests resistance as momentum stays below the key moving averages", "blockchain.news"),
    ("Wed, 09 Dec 2026 15:24:00 GMT", "Bittensor Price (TAO - USD)", "businessinsider.com"),
    ("Wed, 09 Dec 2026 12:18:00 GMT", "Bittensor (TAO) Hits 64% of Supply Staked, About 7.5M TAO Worth $1.13B", "cryptonews.net"),
    ("Tue, 08 Dec 2026 23:37:00 GMT", "Bittensor (TAO) Price Prediction: Oversold at $149.10, but Binance flows still lean defensive", "blockchain.news"),
]
NEAR = [
    ("Wed, 09 Dec 2026 23:23:00 GMT", "NEAR Protocol (NEAR) Price Prediction: $2.80 tests support as Binance futures buyers lean long", "blockchain.news"),
    ("Wed, 09 Dec 2026 22:16:00 GMT", "NEAR Protocol Price (NEAR - USD)", "businessinsider.com"),
    ("Wed, 09 Dec 2026 10:00:00 GMT", "United States dollar - NEAR Protocol (USD - NEAR)", "businessinsider.com"),
    ("Tue, 08 Dec 2026 23:19:00 GMT", "NEAR Protocol (NEAR) Price Prediction: $2.87 Holds Above 200-Day EMA as Binance Longs Lean Higher", "blockchain.news"),
]
ZEC = [
    ("Thu, 10 Dec 2026 01:30:00 GMT", "Zcash Price (ZEC - USD)", "www.businessinsider.com"),
    ("Wed, 09 Dec 2026 04:55:06 GMT", "Arthur Hayes favors Zcash over Bitcoin, plans to 'fire the bazooka' on Fed signal", "www.msn.com"),
    ("Tue, 08 Dec 2026 20:45:00 GMT", "Zcash Lines Up Bonsai Quantum-Resistant Signatures for NU8 as Testing Begins", "unchainedcrypto.com"),
]
BAZE = ["BTC", "ETH", "TAO", "NEAR", "LTC", "ZEC", "PEPE", "DOGE", "DOT", "ENA", "EGLD", "EIGEN", "ADA", "XMR"]


def q(url):
    return parse_qs(urlsplit(url).query).get("q", [""])[0]


def test_fluxuri_pe_o_moneda():
    now = ms("2026-12-10 11:45")
    rez = {}
    for b, flux in (("LTC", LTC), ("TAO", TAO), ("NEAR", NEAR), ("ZEC", ZEC)):
        g = grup_moneda(b)
        assert g is not None and g[0] == (b,), (b, g)
        rez[b] = [i["title"] for i in sb.parseaza_bing(rss(flux), g[2], now)]
    assert len(rez["LTC"]) == 2 and all("Litecoin" in t for t in rez["LTC"]), rez["LTC"]  # codul vechi: 3 (cotația „in US Dollars…”)
    assert [t[:30] for t in rez["TAO"]] == ["Bittensor (TAO) Price Predicti"], rez["TAO"]
    assert [t[:30] for t in rez["NEAR"]] == ["NEAR Protocol (NEAR) Price Pre"], rez["NEAR"]
    assert rez["ZEC"] == [], rez["ZEC"]  # doar o cotație în 12 h
    assert grup_moneda("PEPE") is None  # „pepe” e și cuvânt obișnuit: nu se caută după nume
    # filtrul unei monede nu lasă să intre altă monedă
    g = grup_moneda("TAO")
    assert g[2].search("Dogecoin rallies 8%") is None and g[2].search("Bittensor subnet launch") is not None
    ok("căutarea pe o singură monedă: TAO 1, NEAR 1, LTC 2, ZEC 0 titluri din 12 h; cotațiile se sar")


def test_cotatii_noi():
    for t in ("Litecoin Price (LTC) in US Dollars and Euros", "Bitcoin Price (BTC) in US Dollars and Euros",
              "Litecoin to USD price Chart", "Lido Staked Ether Price (stETH)"):
        assert sb.COTATIE2_RE.match(t), t
    for t in ("Why is Bittensor price up 11.5% today?", "Litecoin Price Prediction: LTC tests $35 support",
              "ENA at $0.1 Moves Opposite Bitcoin in the Daily Window in CMC Data",
              "Zcash (ZEC) Price Climbs 27% in a Week as Quantum-Resistant Signature Plans Advance"):
        assert not sb.COTATIE2_RE.match(t) and not sb.COTATIE_RE.match(t), t
    # (verificarea manuală a 30 de legături, 10.12) zăcământul Tesla al Eldorado Gold nu e acțiunea Tesla
    from pariuai.news import tag_symbols
    b2s = {"TSLAX": "TSLAX/USD:USD", "GLDX": "GLDX/USD:USD", "XAU": "XAU/USD:USD", "BTC": "BTC/USD:USD"}
    t = ("Eldorado Gold Releases Updated Mineral Reserve and Mineral Resource Statement; Highlights Growth at the "
         "Lamaque Complex and Announces Inaugural Inferred Mineral Resource at Tesla")
    assert "TSLAX/USD:USD" not in tag_symbols(t, b2s), tag_symbols(t, b2s)
    for t in ("Samsung to Buy Modexus, SpaceX-Tesla Merger Nixed", "Tesla shares jump after delivery beat",
              "Tesla project at Gigafactory Texas delayed"):
        assert "TSLAX/USD:USD" in tag_symbols(t, b2s), t
    ok("cotațiile „Price (LTC) in US Dollars and Euros”, „to USD price Chart”, „Price (stETH)” se sar; știrile, nu;"
       " zăcământul „Tesla” nu se leagă de TSLAX")


def test_rotatia_alterneaza():
    r = sb.Rotatie(pas_s=110)
    lipsa = ["ZEC", "BTC", "NEAR", "TAO"]  # BTC nu se caută după nume (din rularea 27, PEPE are căutarea calificată)
    t = 1_000_000.0
    seq = []
    for k in range(7):
        s = r.surse(BAZE, now=t + k * 110, lipsa=lipsa)
        assert len(s) == 1 and s[0][0] == "Bing", s
        seq.append(q(s[0][1]))
        assert r.surse(BAZE, now=t + k * 110 + 50, lipsa=lipsa) == []  # cel mult o cerere la 110 s
    assert seq[0] == "zcash" and seq[2] == '"near protocol" OR "near foundation"' and seq[4] == "bittensor", seq
    gr = [g[1] for g in sb.grupuri(frozenset(BAZE))]
    assert len(gr) == 3 and [seq[1], seq[3], seq[5]] == gr, (seq, gr)  # grupurile obișnuite, pe rând
    assert seq[6] == gr[0], seq  # toate monedele din listă căutate în ultima oră -> grup obișnuit
    assert q(r.surse(BAZE, now=t + 3_700, lipsa=lipsa)[0][1]) == gr[1]  # pas par: grup
    s = r.surse(BAZE, now=t + 3_810, lipsa=lipsa)  # pas impar, după o oră: cea căutată cel mai demult (ZEC)
    assert q(s[0][1]) == "zcash", s
    assert r.surse(BAZE, now=t + 9_999, lipsa=lipsa, ocupat=True) == []  # niciodată două cereri Bing deodată
    r2 = sb.Rotatie(pas_s=110)  # fără listă: ca înainte, numai grupuri
    assert [q(r2.surse(BAZE, now=t + k * 110)[0][1]) for k in range(4)] == gr + gr[:1]
    ok("rotația: monedă fără știre / grup / monedă…, cea căutată cel mai demult, fără repetare sub o oră")


def test_piete_fara_stiri():
    st = Store(Path(TMP) / "m17.db")
    nb = NewsBrain(st, lambda: {})
    nb.set_markets([{"base": b, "symbol": f"{b}/USD:USD"} for b in ("ZEC", "NEAR", "TAO", "LTC", "PEPE")])
    now = ms("2026-12-10 11:00")
    rows = []
    for b, v in (("ZEC", 40e6), ("NEAR", 12e6), ("TAO", 6e6), ("LTC", 50e3), ("PEPE", 3e6)):
        for h in range(30):
            rows.append((f"{b}/USD:USD", now - h * H, 1.0, 1.0, 1.0, 1.0, v / 24.0))
    st.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", rows)
    st.execute("INSERT INTO news (id, ts, title, source, symbols, avail_ts, received_ts) VALUES (?,?,?,?,?,?,?)",
               ("n1", now - 2 * H, "Near news", "X", "NEAR/USD:USD", now - 2 * H, now - 2 * H))
    st.execute("INSERT INTO news (id, ts, title, source, symbols, avail_ts, received_ts) VALUES (?,?,?,?,?,?,?)",
               ("n2", now - 30 * H, "Old TAO news", "X", "TAO/USD:USD", now - 30 * H, now - 30 * H))
    st.execute("INSERT INTO news (id, ts, title, source, symbols, avail_ts, received_ts) VALUES (?,?,?,?,?,?,?)",
               ("n3", now - H, "Future-available ZEC", "X", "ZEC/USD:USD", now + H, now + H))
    L = nb.piete_fara_stiri(now)
    assert L == ["ZEC", "TAO", "PEPE"], L  # NEAR are știre; LTC sub 100k; TAO: știrea e mai veche de 24 h; după volum
    # știrea ZEC disponibilă abia după `now` nu contează; lista e păstrată 10 minute
    st.execute("DELETE FROM candles WHERE symbol='ZEC/USD:USD'")
    assert nb.piete_fara_stiri(now + 60_000) == L
    assert nb.piete_fara_stiri(now + 11 * 60_000)[0] == "TAO"
    # fetch_rss trimite lista la Bing (fără rețea: cititorul e înlocuit)
    trimise = []
    nb.cititor.citeste = lambda surse: (trimise.extend(surse) or [], [])
    nb._lipsa_cache = (now, ["TAO", "PEPE"])
    nb.bing = sb.Rotatie(pas_s=110)
    orig = time.time
    try:
        time.time = lambda: now / 1000 + 60
        nb.fetch_rss()
    finally:
        time.time = orig
    bing = [s for s in trimise if s[0] == "Bing"]
    assert len(bing) == 1 and q(bing[0][1]) == "bittensor", bing
    ok("lista piețelor fără știre: volum ≥ 100k, fără știre în 24 h, după volum; fetch_rss o dă căutării Bing")


if __name__ == "__main__":
    t0 = time.time()
    fs = (test_fluxuri_pe_o_moneda, test_cotatii_noi, test_rotatia_alterneaza, test_piete_fara_stiri)
    for f in fs:
        f()
    print(f"\n{len(PASSED)}/{len(fs)} verificări trecute ({time.time() - t0:.1f} s)")
    if len(PASSED) != len(fs):
        sys.exit(1)
