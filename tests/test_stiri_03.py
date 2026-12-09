import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[ȘTIRI] 03 — legarea: Anthropic (ANTX), firma Strategy (MSTRX), Nasdaq-firmă/bursă, monedele crypto terminate în X
(8.12.2026).
Înainte, pe cele 1.539 de titluri din memorie: 16 titluri cu „Anthropic” în 72 h și doar 1 legat de ANTX (prin
„(ANT)”); „Strategy Buys the Dip”, „BlackRock, Coinbase and Strategy back …” nelegate de MSTRX; „( NVDA : NASDAQ )” și
„Nasdaq, Morgan Stanley Back Blockchain Plan” legate de indicele Nasdaq; AVAX/DYDX/IOTX tratate ca xStocks: tickerul
căutat era „AVA”, „DYD”, „IOT” (Avista, Samsara), iar Yahoo cerea știrile acestor acțiuni.
Acum: 44 de legături adăugate (34 ANTX, 10 MSTRX) și 8 scoase (QQQX/US100), toate 52 corecte la verificarea manuală.
Plus: `stiri_vazute` păstrează și rezumatul (20% din legăturile din 24 h vin numai din rezumat).
Rulează: python tests/test_stiri_03.py"""
import os
import sys
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_stiri03_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import config  # noqa: E402
from pariuai.news import NewsBrain, build_ticker_regex, tag_symbols  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
BAZE = ["BTC", "ETH", "ANTX", "MSTRX", "QQQX", "US100", "SPYX", "NVDAX", "AVAX", "DYDX", "IOTX", "AAPLX", "TSLAX",
        "SPCXX", "OPENAIX", "GOOGLX", "COINX"]
B2S = {b: f"{b}/USD:USD" for b in BAZE}
RX, KEYS = build_ticker_regex(B2S)


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def baze(text):
    return {s.split("/")[0] for s in tag_symbols(text, B2S, RX, KEYS)}


def test_anthropic():
    for t in ("Anthropic, OpenAI discover ‘serious’ weakness in elliptic-curve cryptography: NYT",
              "Premarket movers: Tesla drops; Nvidia, Anthropic slides",
              "Wall St futures slide on Anthropic slowdown call; Fed decision looms",
              "Anthropic PBC (ANT) Settled A Major Copyright Lawsuit"):
        assert "ANTX" in baze(t), (t, baze(t))
    assert baze("Premarket movers: Tesla drops; Nvidia, Anthropic slides") >= {"ANTX", "NVDAX", "TSLAX"}
    ok("Anthropic -> ANTX (înainte: 1 din 16 titluri în 72 h)")


def test_strategy():
    for t in ("Strategy Buys the Dip, Adds 500 Bitcoin (BTC) Worth $23 Million",
              "Strategy Buys $24M in Bitcoin, Says the 'Fear Is Louder Than the Threat'",
              "BlackRock, Coinbase and Strategy back Bitcoin developers’ quantum security push",
              "Peter Tchir: Strategy’s STRC Showing Stress After Quantum Selloff",
              "MSCI Is Moving to Drop Strategy From Its Indexes. Could That Hit Bitcoin?",
              "Strategy buys 500 Bitcoin despite $24B in unrealized losses"):
        assert "MSTRX" in baze(t), (t, baze(t))
    for t in ("Bitcoin treasury firms split on strategy amid market downturn",
              "A Bitcoin Trading Strategy for 2027",
              "The Best Bitcoin Strategy for a Bear Market",
              "Nvidia's AI Strategy Explained",  # fără context bitcoin
              "+68% since launch: AI’s health-care strategy keeps climbing as a Fed hike looms"):
        assert "MSTRX" not in baze(t), (t, baze(t))
    ok("firma Strategy -> MSTRX (verb cu majusculă, „Strategy” în titlu despre bitcoin); „trading strategy” nu")


def test_nasdaq_firma_bursa():
    for t in ("Nasdaq, Morgan Stanley Back Blockchain Plan to Cut Settlement Costs by 90%",
              "Hyperscalers, Nvidia reshape the long-duration bond supply ( NVDA : NASDAQ )",
              "How 23/5 stock trading is going as Nasdaq and NYSE Arca launch overnight hours",
              "Research Frontiers faces potential delisting from Nasdaq, plans OTCQB application"):
        assert not baze(t) & {"QQQX", "US100"}, (t, baze(t))
    for t in ("Nasdaq falls 1.5% as AI anxiety grips Wall Street ahead of Fed decision",
              "Where Will the Nasdaq Be in 2036? History Has Good and Bad News for Growth Investors.",
              "Nasdaq and S&P 500 retreated",
              "Stock Market Trips As Nasdaq Makes Key Test Before CPI Data; Apple Shines",
              "Nasdaq 100 bear market status: deep correction, not yet confirmed"):
        assert {"QQQX", "US100"} <= baze(t), (t, baze(t))
    ok("Nasdaq ca firmă/bursă nu se leagă de indice; indicele rămâne legat (4/4 și 5/5)")


def test_crypto_terminate_in_x():
    from pariuai import stiri_surse as ss
    assert "AVAX" in baze("AVAX jumps 8% as Avalanche treasury firm buys more")
    assert "AVAX" in baze("AVAX, SOL lead altcoin rebound")
    assert "AVAX" not in baze("Avista (AVA) raises quarterly dividend")
    assert "IOTX" not in baze("Samsara (IOT) shares jump after earnings beat")
    assert "DYDX" in baze("dYdX unveils new perps engine")
    assert "AAPLX" in baze("AAPL slides after China data") and "NVDAX" in baze("NVDA, TSLA in focus")
    t = ss.tickere_actiuni(["AAPLX", "AVAX", "DYDX", "IOTX", "NVDAX", "ANTX", "SPCXX"])
    assert t == ["AAPL", "ANT", "NVDA"], t  # fără Avista (AVA), DYD, Samsara (IOT); SpaceX nu e la bursă
    ok("AVAX/DYDX/IOTX sunt crypto: tickerul întreg, nu „AVA”/„IOT”; Yahoo nu mai cere Avista și Samsara")


def test_rezumat_in_vazute():
    st = Store(Path(TMP) / "m3.db")
    # tabel vechi (de dinainte de rularea 03), fără coloana rezumat
    st.execute("CREATE TABLE IF NOT EXISTS stiri_vazute (id TEXT, sursa TEXT, ts INTEGER, first_seen INTEGER, "
               "titlu TEXT, simboluri TEXT, legata INTEGER, PRIMARY KEY (id, sursa))")
    nb = NewsBrain(st, config.load)
    nb.set_markets([{"base": b, "symbol": f"{b}/USD:USD"} for b in ("BTC", "GOOGLX")])
    now = int(time.time() * 1000)
    nb.ingest([{"title": "The Most Powerful AI Models Are Now Free for Gen Z Jobseekers", "source": "Yahoo Finance",
                "url": "u", "ts": now - 60_000, "summary": "Google Gemini and others are free", "sentiment": None},
               {"title": "Bitcoin rebounds", "source": "CoinDesk", "url": "v", "ts": now - 60_000, "summary": "",
                "sentiment": None}], live=True, jurnal=True)
    v = dict(st.query("SELECT titlu, rezumat FROM stiri_vazute"))
    assert v["The Most Powerful AI Models Are Now Free for Gen Z Jobseekers"] == "Google Gemini and others are free", v
    assert v["Bitcoin rebounds"] == "", v
    s = dict(st.query("SELECT titlu, simboluri FROM stiri_vazute"))
    # din rularea 05 (8.12): piețele se leagă numai din titlu (legăturile numai din rezumat: 12/50 corecte)
    assert s["The Most Powerful AI Models Are Now Free for Gen Z Jobseekers"] == "", s
    ok("stiri_vazute păstrează rezumatul (coloană adăugată și pe tabelul vechi): legăturile din rezumat se pot verifica")


if __name__ == "__main__":
    t0 = time.time()
    for fn in [test_anthropic, test_strategy, test_nasdaq_firma_bursa, test_crypto_terminate_in_x,
               test_rezumat_in_vazute]:
        fn()
    print(f"\n{len(PASSED)} verificări trecute în {time.time() - t0:.1f} s")
