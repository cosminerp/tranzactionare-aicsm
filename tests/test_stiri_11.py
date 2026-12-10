import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[ȘTIRI] 11 — căutarea GDELT DOC 2.0 după numele monedelor pe care fluxurile nu le acoperă (10.12.2026, rularea 15).
Pe memoria de la 10.12, 07:23: din 4.331 de titluri văzute din 8.12, 0 cu „Bittensor” (TAO, 959 mil. USD volum în 24 h),
„Bitcoin Cash”, „IoTeX”, „Moonriver”, „Celestia”, „Filecoin”; 27 din 97 de piețe cu volum ≥ 100k USD fără nicio știre
în 24 h. Acum: 116 monede în 20 de grupuri, câte o cerere GDELT la ~2 minute.
Rulează: python tests/test_stiri_11.py"""
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_stiri11_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import config  # noqa: E402,F401
from pariuai import stiri_surse as ss  # noqa: E402
from pariuai import stiri_gdelt as sg  # noqa: E402  (pe codul vechi: ImportError)
from pariuai.news import NewsBrain  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
BAZE = ["BTC", "ETH", "SOL", "XRP", "USDT", "TAO", "BCH", "IOTX", "MOVR", "KAS", "APE", "AVAX", "W", "YFI", "QNT",
        "NVDAX", "AAPLX", "NATGAS", "XAU", "AMD", "FIL", "TIA", "ZRO", "INJ", "DOT", "MON", "CRO", "TRX", "FET"]
NOW = 1796880000000  # 10.12.2026, 07:20 ora României


def ok(nume):
    PASSED.append(nume)
    print("OK  ", nume)


def test_grupuri():
    t = sg.termeni(BAZE)
    for b in ("BTC", "ETH", "SOL", "XRP", "USDT", "NVDAX", "AAPLX", "NATGAS", "XAU", "AMD"):
        assert b not in t, b
    assert t["TAO"] == ["bittensor"] and t["IOTX"] == ["iotex"] and t["MOVR"] == ["moonriver"], t
    assert "bitcoin cash" in t["BCH"] and "kaspa" in t["KAS"] and "apecoin" in t["APE"]
    toate = {a for v in t.values() for a in v}
    for a in ("avalanche", "wormhole", "yearn", "crypto.com", "fetch.ai", "tron", "aave"):
        assert a not in toate, a  # cuvinte obișnuite, cu punct sau de 4 litere: nu se trimit
    assert "ava labs" in t["AVAX"] and "yearn finance" in t["YFI"] and "justin sun" in t["TRX"]
    gr = sg.grupuri(BAZE)
    vazute = [b for g, _ in gr for b in g]
    assert sorted(vazute) == sorted(t) and len(vazute) == len(set(vazute))  # fiecare monedă într-un singur grup
    for g, q in gr:
        assert q.endswith(" sourcelang:english"), q
        n = q.count(" OR ") + 1
        assert n <= sg.TERMENI_PE_GRUP, q
        if n > 1:
            assert q.startswith("(") and ") sourcelang" in q, q
        assert q.count('"') % 2 == 0 and all(" " in f for f in re.findall(r'"([^"]+)"', q)), q  # frazele în ghilimele
    q = next(q for g, q in gr if "TAO" in g)
    assert "bittensor" in q
    u = sg.url_grup(q)
    for p in ("mode=ArtList", "format=json", "timespan=2h", "sort=DateDesc", "maxrecords=75",
              "api.gdeltproject.org/api/v2/doc/doc"):
        assert p in u, (p, u)
    assert sg.cheie(u).startswith("GDELT (") and "bittensor" in sg.cheie(u)
    assert ss.Cititor.cheie("GDELT", u) == sg.cheie(u)
    assert ss.Cititor.cheie("CoinDesk", "https://x") == "CoinDesk"  # celelalte surse: neschimbat
    ok("grupurile GDELT: numai monede, fără nume ambigue, câte o monedă într-un singur grup")


def test_rotatie():
    r = sg.Rotatie(pas_s=110)
    n = len(sg.grupuri(BAZE))
    assert n >= 2
    s1 = r.surse(BAZE, now=1000.0)
    assert len(s1) == 1 and s1[0][0] == "GDELT" and s1[0][2] == 0
    assert r.surse(BAZE, now=1050.0) == []  # prea devreme: cel mult o cerere la PAS_S
    assert r.surse(BAZE, ocupat=True, now=1200.0) == []  # cererea anterioară încă așteaptă
    chei = {sg.cheie(s1[0][1])}
    t = 1200.0
    for _ in range(n - 1):
        s = r.surse(BAZE, now=t)
        assert len(s) == 1
        chei.add(sg.cheie(s[0][1]))
        t += 120
    assert len(chei) == n  # toate grupurile, pe rând
    s = r.surse(BAZE, now=t)
    assert sg.cheie(s[0][1]) == sg.cheie(s1[0][1])  # o tură completă: înapoi la primul
    ok(f"rotația: o cerere GDELT la cel mult 110 s, niciodată două deodată, {n} grupuri pe rând")


RASPUNS = {"articles": [
    {"url": "https://finbold.com/bittensor-tao-halving", "title": "Bittensor ( TAO ) jumps 12 % as halving nears",
     "seendate": "20261210T050000Z", "domain": "finbold.com", "language": "English", "sourcecountry": "United States"},
    {"url": "https://www.coindesk.com/markets/x", "title": "Bittensor rallies", "seendate": "20261210T044500Z",
     "domain": "coindesk.com", "language": "English"},  # citit deja direct: se sare
    {"url": "https://news.example.com/iotex", "title": "IoTeX ' s DePIN push : U . S . partners sign $1 . 5M deal",
     "seendate": "20261210T061500Z", "domain": "www.news.example.com", "language": "English"},  # în viitor: tăiat
    {"url": "https://a.b/c", "title": "   ", "seendate": "20261210T040000Z", "domain": "a.b"},
]}


def test_parseaza():
    it = ss.parseaza(json.dumps(RASPUNS).encode(), "application/json", "GDELT", None, now_ms=NOW)
    assert len(it) == 2, it
    a, b = it
    assert a["title"] == "Bittensor (TAO) jumps 12% as halving nears", a["title"]
    assert a["source"] == "GDELT finbold.com" and a["ts"] == 1796878800000 and a["summary"] == ""
    assert a["sentiment"] is None and a["url"].startswith("https://finbold.com")
    assert b["title"] == "IoTeX's DePIN push: U.S. partners sign $1.5M deal", b["title"]
    assert b["ts"] == NOW and b["source"] == "GDELT news.example.com"  # fără informații din viitor
    assert sg.parseaza_gdelt(b"{}", NOW) == [] and sg.parseaza_gdelt(b"", NOW) == []
    try:
        sg.parseaza_gdelt(b"Please limit requests to one every 5 seconds.", NOW)
        raise AssertionError("trebuia ValueError")
    except ValueError as e:
        assert "limit requests" in str(e)
    ok("răspunsul GDELT: titluri curățate, ora = seendate (niciodată în viitor), publicațiile citite direct se sar")


def test_cititor_si_newsbrain():
    vechi = ss.descarca
    raspunsuri = {}

    def fals(url, timeout=ss.TIMEOUT):
        if "gdeltproject" in url:
            r = raspunsuri.get("gdelt", (200, json.dumps(RASPUNS).encode(), "application/json"))
            return r
        return 200, b"<rss><channel></channel></rss>", "application/rss+xml"

    ss.descarca = fals
    try:
        st = Store(Path(TMP) / "m11.db")
        nb = NewsBrain(st, lambda: {})
        nb.set_markets([{"base": b, "symbol": f"{b}/USD:USD"} for b in BAZE])
        cerute = []
        orig = nb.cititor.citeste

        def spion(surse, *a, **k):
            cerute.extend(surse)
            return orig(surse, *a, **k)

        nb.cititor.citeste = spion
        n1 = nb.collect()
        g = [s for s in cerute if s[0] == "GDELT"]
        assert len(g) == 1, g  # o singură cerere GDELT pe ciclu
        assert all(s[0] != "GDELT" for s in ss.SURSE)
        # prima citire a grupului = arhivă (publicare + 15 min), ca la toate sursele
        row = st.query("SELECT symbols, source, ts, avail_ts, received_ts FROM news WHERE title LIKE 'Bittensor%'")
        assert row and row[0][0] == "TAO/USD:USD" and row[0][1] == "GDELT finbold.com", row
        assert row[0][3] == row[0][2] + 15 * 60_000 and row[0][4] >= row[0][2]
        assert n1 >= 1
        v = st.query("SELECT sursa, ts, first_seen, legata FROM stiri_vazute WHERE titlu LIKE 'IoTeX%'")
        assert v and v[0][0] == "GDELT news.example.com" and v[0][1] <= v[0][2] and v[0][3] == 1, v
        stare = st.query("SELECT cheie, reusite, eroare FROM surse_stiri WHERE cheie LIKE 'GDELT (%'")
        assert len(stare) == 1 and stare[0][1] == 1 and stare[0][2] == "", stare
        # imediat după: nicio a doua cerere GDELT (pauza de 110 s)
        cerute.clear()
        nb.collect()
        assert not [s for s in cerute if s[0] == "GDELT"]
        # mesajul de pauză al GDELT: eroarea apare în surse_stiri, restul surselor merg mai departe
        raspunsuri["gdelt"] = (200, b"Please limit requests to one every 5 seconds.", "text/html")
        nb.gdelt.ultima = 0.0
        cerute.clear()
        nb.collect()
        k = sg.cheie([s for s in cerute if s[0] == "GDELT"][0][1])
        e = st.query("SELECT eroare FROM surse_stiri WHERE cheie=?", (k,))
        assert e and "limit requests" in e[0][0], e
        assert len(st.query("SELECT cheie FROM surse_stiri WHERE cheie LIKE 'GDELT (%'")) == 2
    finally:
        ss.descarca = vechi
    ok("NewsBrain: un grup GDELT pe ciclu, știrea Bittensor legată de TAO, starea fiecărui grup în surse_stiri")


def test_curata_titlu():
    c = sg.curata_titlu
    assert c("CommVault Systems ( NASDAQ : CVLT ) versus Aurora Mobile ( NASDAQ : JG )") == \
        "CommVault Systems (NASDAQ: CVLT) versus Aurora Mobile (NASDAQ: JG)"
    assert c("XRP Holds at $1 . 44 as Senate Vote Nears : Can It Break $1 . 50 ?") == \
        "XRP Holds at $1.44 as Senate Vote Nears: Can It Break $1.50?"
    assert c("U . S . Spot Solana ETFs Extend Outflow Streak") == "U.S. Spot Solana ETFs Extend Outflow Streak"
    assert c("Apple SVP Sells 2 , 399 Shares") == "Apple SVP Sells 2,399 Shares"
    assert c("Nvidia Returned $26 Billion Last Quarter Alone . Here What That Buys You . ") == \
        "Nvidia Returned $26 Billion Last Quarter Alone. Here What That Buys You."
    assert c("Visa Direct Moves USDC Prefunding Into Production") == "Visa Direct Moves USDC Prefunding Into Production"
    ok("titlurile GDELT fără spațiile din jurul semnelor")


if __name__ == "__main__":
    t0 = time.time()
    for f in (test_grupuri, test_rotatie, test_parseaza, test_cititor_si_newsbrain, test_curata_titlu):
        f()
    print(f"\n{len(PASSED)}/5 verificări trecute ({time.time() - t0:.1f} s)")
