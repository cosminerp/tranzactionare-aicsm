import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[ȘTIRI] 15 — ora știrilor Bing (10.12.2026, rularea 19).
Bing scrie în pubDate ora Pacificului (SUA) cu eticheta „GMT”: pe 10 perechi în care adresa articolului dă ora
reală în UTC (Yahoo „…-173000987.html”, FXStreet „…-202612100749”, The Defiant văzut de un agregator la 06:38:19),
toate sunt cu 8 h în urmă în decembrie și cu 7 h în septembrie. Codul vechi o citea ca UTC: prima citire a unui grup
(arhivă, ora + 15 min) făcea știrea disponibilă cu ~7 h 45 min înainte de publicare (informație din viitor), iar
filtrul de 12 h tăia tot ce era mai vechi de ~4 h (pe 5 fluxuri reale, 59 de titluri: 0 intrau; acum 4).
Rulează: python tests/test_stiri_15.py"""
import calendar
import os
import sys
import tempfile
import time
from email.utils import parsedate_tz
from pathlib import Path
from urllib.parse import quote

TMP = tempfile.mkdtemp(prefix="pariuai_stiri15_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import config  # noqa: E402,F401
from pariuai import stiri_bing as sb  # noqa: E402
from pariuai.stiri_bing import decalaj_pacific_h, ora_bing_ms  # noqa: E402  (pe codul vechi: ImportError)
from pariuai.news import NewsBrain, _id  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000


def ok(nume):
    PASSED.append(nume)
    print("OK  ", nume)


def ms(s):
    return calendar.timegm(time.strptime(s, "%Y-%m-%d %H:%M")) * 1000


def st_pub(pub):
    p = parsedate_tz(pub)
    return time.gmtime(calendar.timegm(p[:9]) - (p[9] or 0))


def rss(items):
    out = []
    for pub, t, u in items:
        t = t.replace("&", "&amp;")
        link = "http://www.bing.com/news/apiclick.aspx?ref=FexRss&amp;url=" + quote(u, safe="") + "&amp;c=1"
        out.append(f"<item><title>{t}</title><link>{link}</link><pubDate>{pub}</pubDate></item>")
    return ('<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel><title>Bing</title>'
            + "".join(out) + "</channel></rss>").encode("utf-8")


# Fluxul real al grupului DOGE/DOT/EGLD/EIGEN/ENA, citit la 10.12.2026 ~09:27 UTC
DOGE = [
    ("Wed, 09 Dec 2026 22:15:00 GMT", "Lido Staked Ether Price (stETH)", "https://www.bitcoin.com/price/lido-staked-eth/"),
    ("Wed, 09 Dec 2026 22:00:00 GMT", "DOT Price", "https://www.bitcoin.com/price/polkadot/"),
    ("Wed, 09 Dec 2026 17:45:00 GMT", "Bitcoin, Ethereum, XRP, Dogecoin rally as new findings calm security worries: "
     "Analyst says this major crypto is about to bounce hard", "https://www.msn.com/en-us/money/general/x/ar-AA2jeoE9"),
    ("Wed, 09 Dec 2026 17:33:00 GMT", "ENA at $0.1 Moves Opposite Bitcoin in the Daily Window in CMC Data",
     "https://coinmarketcap.com/top-stories/6b1a014cf7a119555a2c30c7/"),
    ("Wed, 09 Dec 2026 16:30:00 GMT", "Top 10 Blockchain Networks Competing to Make Cross-Chain Transfers Easier",
     "https://www.analyticsinsight.net/top-list/top-10-blockchain-networks"),
    ("Wed, 09 Dec 2026 14:12:00 GMT", "Has Shiba Inu Ever Outperformed Dogecoin During a Crypto Bull Market?",
     "https://247wallst.com/investing/cryptocurrency/2026/12/09/has-shiba-inu-ever-outperformed-dogecoin/"),
    ("Wed, 09 Dec 2026 12:43:00 GMT", "How Long Did Dogecoin Take to Recover From Its Previous Bear Markets?",
     "https://247wallst.com/investing/cryptocurrency/2026/12/09/how-long-did-dogecoin-take-to-recover/"),
    ("Wed, 09 Dec 2026 11:11:00 GMT", "Ethena Pay Opens Its Earn+ Vault to U.S. Users",
     "https://finance.yahoo.com/markets/crypto/articles/ethena-pay-opens-earn-vault-191121285.html"),
    ("Wed, 09 Dec 2026 09:30:00 GMT", "Musk's favorite coin must crash for Bitcoin's bottom, analyst warns",
     "https://finance.yahoo.com/markets/crypto/articles/musk-favorite-coin-must-crash-173000987.html"),
    ("Wed, 09 Dec 2026 06:26:00 GMT", "Bitcoin price prediction: Bitcoin price bottom has most likely already happened",
     "https://tradersunion.com/news/market-voices/show/4630989-bitcoin-price-bottom-forecast/"),
]

# (pubDate Bing, ora reală UTC din adresa articolului sau din agregator)
PERECHI = [
    ("Wed, 09 Dec 2026 09:30:00 GMT", "2026-12-09 17:30"),  # Yahoo …-173000987
    ("Wed, 09 Dec 2026 11:11:00 GMT", "2026-12-09 19:11"),  # Yahoo …-191121285
    ("Wed, 09 Dec 2026 23:49:00 GMT", "2026-12-10 07:49"),  # FXStreet …-202612100749
    ("Wed, 09 Dec 2026 22:13:00 GMT", "2026-12-10 06:13"),  # FXStreet …-202612100613
    ("Wed, 09 Dec 2026 05:23:00 GMT", "2026-12-09 13:23"),  # Yahoo …-132341007
    ("Tue, 08 Dec 2026 19:45:00 GMT", "2026-12-09 03:45"),  # Yahoo …-034539195
    ("Wed, 09 Dec 2026 15:00:00 GMT", "2026-12-09 23:00"),  # Yahoo …-230000899
    ("Wed, 09 Dec 2026 22:37:00 GMT", "2026-12-10 06:38"),  # The Defiant (calculatorul lui Cosmin), agregator 06:38:19
    ("Wed, 23 Sep 2026 04:48:00 GMT", "2026-09-23 11:49"),  # Yahoo …-114945225 (ora de vară)
    ("Wed, 23 Sep 2026 05:21:00 GMT", "2026-09-23 12:22"),  # AOL …-122234000 (ora de vară)
]


def test_decalaj():
    assert decalaj_pacific_h((2026, 12, 9, 22, 37, 0)) == 8
    assert decalaj_pacific_h((2026, 9, 23, 4, 48, 0)) == 7
    assert decalaj_pacific_h((2026, 3, 8, 1, 59, 0)) == 8 and decalaj_pacific_h((2026, 3, 8, 2, 0, 0)) == 7
    assert decalaj_pacific_h((2026, 11, 1, 1, 59, 0)) == 7 and decalaj_pacific_h((2026, 11, 1, 2, 0, 0)) == 8
    assert decalaj_pacific_h((2027, 3, 14, 3, 0, 0)) == 7 and decalaj_pacific_h((2027, 3, 13, 12, 0, 0)) == 8
    for pub, real in PERECHI:
        d = abs(ora_bing_ms(st_pub(pub)) - ms(real))
        assert d <= 2 * 60_000, (pub, real, d / 60_000)
    ok("ora Bing = ora Pacificului (PST 8 h / PDT 7 h): 10 din 10 perechi reale exacte la ±2 min")


def test_flux_real():
    filtru = sb.filtru_grup(["DOGE", "DOT", "EGLD", "EIGEN", "ENA"],
                            ["dogecoin", "polkadot", "multiversx", "eigenlayer", "eigencloud", "ethena"])
    now = ms("2026-12-10 09:27")
    items = sb.parseaza_bing(rss(DOGE), filtru, now)
    titluri = [i["title"][:24] for i in items]
    assert len(items) == 3, titluri  # codul vechi: 0 (toate păreau mai vechi de 12 h)
    asteptat = {"Bitcoin, Ethereum, XRP, ": ms("2026-12-10 01:45"), "ENA at $0.1 Moves Opposi": ms("2026-12-10 01:33"),
                "Has Shiba Inu Ever Outpe": ms("2026-12-09 22:12")}
    for it in items:
        assert it["ts"] == asteptat[it["title"][:24]], (it["title"], it["ts"])
        assert now - it["ts"] <= 12 * H
    # „How Long Did Dogecoin…”: 20:43 UTC, 12,9 h -> nu intră; Yahoo e citit direct; cotațiile nu sunt știri
    assert not any("How Long" in t or "Price" in t for t in titluri)
    # ora din viitor (ex. ceasul calculatorului în urmă) rămâne „acum”
    viitor = sb.parseaza_bing(rss([("Thu, 10 Dec 2026 09:00:00 GMT", "Dogecoin jumps 5%", "https://example.com/a")]),
                              filtru, now)
    assert len(viitor) == 1 and viitor[0]["ts"] == now, viitor
    ok("fluxul real DOGE (10.12, ~09:27 UTC): intră 3 din 10 (vechi: 0), cu ora reală; nimic în viitor")


def test_fara_informatii_din_viitor():
    st = Store(Path(TMP) / "m15a.db")
    nb = NewsBrain(st, lambda: {})
    nb.set_markets([{"base": "ADA", "symbol": "ADA/USD:USD"}])
    filtru = sb.filtru_grup(["ADA"], ["cardano"])
    fl = rss([("Wed, 09 Dec 2026 22:37:00 GMT", "Cardano’s Intersect Discloses Member Portal Breach",
               "https://thedefiant.io/news/security/cardano-s-intersect-discloses-member-portal-breach")])
    citit = ms("2026-12-10 09:18")
    items = sb.parseaza_bing(fl, filtru, citit)
    assert len(items) == 1
    for it in items:
        it["prima_citire"] = True  # prima citire a grupului după pornire = arhivă (ora + 15 min)
    nb.ingest(items, live=True, jurnal=True)
    ts, av = st.query("SELECT ts, avail_ts FROM news WHERE source LIKE 'Bing %'")[0]
    publicat = ms("2026-12-10 06:37")
    assert ts == publicat, (ts, publicat)
    assert av >= publicat, "știrea nu poate fi disponibilă înainte de publicare"
    assert av == publicat + 15 * 60_000
    ok("Cardano/The Defiant: ora 06:37 UTC, disponibilă la 06:52 (vechi: 22:52 din ziua dinainte, 7 h 45 min ÎNAINTE)")


def test_reparatia_o_singura_data():
    st = Store(Path(TMP) / "m15b.db")
    NewsBrain(st, lambda: {})  # creează tabelele (și marchează reparația pe o memorie goală)
    st.execute("DELETE FROM migrari WHERE nume='bing_pacific'")
    pub_vechi = ms("2026-12-09 22:37")  # cum a salvat codul vechi (ora Pacificului ca UTC)
    citit = ms("2026-12-10 09:18")
    t1 = "Cardano’s Intersect Discloses Member Portal Breach"
    id1 = _id(t1, pub_vechi)
    rows = [  # arhivă (prima citire): avail = ora + 15 min; live: avail = ora citirii
        (id1, pub_vechi, t1, "Bing thedefiant.io", "u", "ADA/USD:USD", 0.0, "hack", 0.5, pub_vechi + 15 * 60_000, citit),
        ("b2", ms("2026-12-10 00:29"), "CHILLGUY movers news: Surges 11%", "Bing ainvest.com", "u", "CHILLGUY/USD:USD",
         0.0, "altele", 0.3, ms("2026-12-10 09:05"), ms("2026-12-10 09:05")),
        ("c3", ms("2026-12-09 22:00"), "Bitcoin falls", "CoinDesk", "u", "BTC/USD:USD", 0.0, "altele", 0.3,
         ms("2026-12-09 22:05"), ms("2026-12-09 22:05")),
    ]
    st.executemany("INSERT INTO news VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
    st.execute("INSERT INTO reactions VALUES (?,?,?,?,?,?,?,?)", (id1, "ADA/USD:USD", "hack", 0, "crypto", 0.005, None, None))
    st.execute("INSERT INTO stiri_vazute (id, sursa, ts, first_seen, titlu, simboluri, legata) VALUES (?,?,?,?,?,?,?)",
               (id1, "Bing thedefiant.io", pub_vechi, citit, t1, "ADA/USD:USD", 1))
    NewsBrain(st, lambda: {})
    d = {r[2][:8]: r for r in st.query("SELECT id, ts, title, avail_ts, received_ts FROM news")}
    a = d["Cardano’"]
    assert a[1] == ms("2026-12-10 06:37") and a[3] == ms("2026-12-10 06:52"), a
    assert a[0] == _id(t1, ms("2026-12-10 06:37")) and a[0] != id1  # altă zi UTC -> id-ul zilei corecte
    assert st.query("SELECT news_id FROM reactions")[0][0] == a[0]  # reacția urmează știrea; se recalculează
    b = d["CHILLGUY"]
    assert b[1] == ms("2026-12-10 08:29") and b[3] == b[4], b  # live: disponibilă la citire, neschimbat
    c = d["Bitcoin "]
    assert c[1] == ms("2026-12-09 22:00") and c[3] == ms("2026-12-09 22:05"), c  # alte surse: neatinse
    v = st.query("SELECT id, ts FROM stiri_vazute WHERE sursa LIKE 'Bing %'")[0]
    assert v == (a[0], ms("2026-12-10 06:37")), v
    NewsBrain(st, lambda: {})  # a doua pornire: nu mai mută nimic
    assert st.query("SELECT ts FROM news WHERE title=?", (t1,))[0][0] == ms("2026-12-10 06:37")
    ok("reparația știrilor Bing vechi: o singură dată, ora și disponibilitatea corectate, alte surse neatinse")


if __name__ == "__main__":
    t0 = time.time()
    for f in (test_decalaj, test_flux_real, test_fara_informatii_din_viitor, test_reparatia_o_singura_data):
        f()
    print(f"\n{len(PASSED)}/4 verificări trecute ({time.time() - t0:.1f} s)")
    if len(PASSED) != 4:
        sys.exit(1)
