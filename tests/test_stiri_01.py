import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[ȘTIRI] 01 — legarea știrilor de piețe prin alias-uri (8.12.2026).
Înainte: doar ~35 de nume scrise de mână + tickere în majuscule. Pe 24 h, 18 din 178 de piețe aveau vreo știre;
„Bittensor”, „Ondo”, „Worldcoin”, „Uniswap”, „SpaceX” nu se legau de nimic; „delisting from Nasdaq”, „(NASDAQ: OPHI)”,
„S&P/ASX 200”, „CHF 500 million”, „TRX Gold … gold project” se legau greșit (4 din 30 de legături verificate manual).
Acum: alias-uri pentru fiecare piață, cuvinte întregi, cea mai lungă formă câștigă, omonimele excluse.
Rulează: python tests/test_stiri_01.py"""
import os
import sys
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_stiri01_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import config  # noqa: E402
from pariuai.news import NewsBrain, build_ticker_regex, tag_symbols  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
BAZE = ("BTC ETH SOL XRP DOGE ADA TAO ONDO WLD UNI ARB HYPE NEAR PEPE TRX USDT USDC BCH LINK AVAX SUI POL ZEC XMR "
        "WLFI SHIB ENA AAVE CAKE TSLAX SPCXX NVDAX OPENAIX COINX MSTRX METAX GOOGLX AMZNX AAPLX QQQX US100 SPYX "
        "GLDX XAU XAUT PAXG XAG XCU BRENTOIL WTIOIL NATGAS EUR GBP CHF SPX").split()
B2S = {b: f"{b}/USD:USD" for b in BAZE}
RX, KEYS = build_ticker_regex(B2S)


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def tag(t):
    return sorted(s.split("/")[0] for s in tag_symbols(t, B2S, RX, KEYS) if s != "MACRO")


def test_alias_pentru_fiecare_piata():
    cazuri = {
        "Bittensor Raises Subnet Limit From 128 to 160, Moves Emission Gate to Rank 48": ["TAO"],
        "Ondo Finance Launches Ondo Prime, Giving Qualified Investors Primary Market Access to Tokenized Stocks": ["ONDO"],
        "Worldcoin trades at $0.30, 2030 forecasts span $0.04 to $3.07": ["WLD"],
        "Tempo forms post-quantum security group with Coinbase, Uniswap and Stripe": ["COINX", "UNI"],
        "Arbitrum Hack Leaves $2.31 Million in USDC Sitting Untouched in Attacker’s Wallet": ["ARB", "USDC"],
        "Tesla, SpaceX call off merger talks after valuation deadlock": ["SPCXX", "TSLAX"],
        "Nvidia, OpenAI, Microsoft to form consortium to make AI agents interoperable": ["NVDAX", "OPENAIX"],
        "Gold prices retreat as investors weigh Fed tightening outlook": ["GLDX", "PAXG", "XAU", "XAUT"],
        "U.S. blockade could wipe out Iran’s oil revenue by year-end, CIA chief says": ["BRENTOIL", "WTIOIL"],
        "Sterling today: Pound edges up as dollar eases before Fed": ["GBP"],
        "ECB likely to raise rates again, Moulin says": ["EUR"],
        "Michael Saylor’s Strategy buys another 500 BTC despite $24 billion in unrealized bitcoin losses": ["BTC", "MSTRX"],
        "Whale deposits 958,968 $SOL ($58M) across major exchanges in 12 hours": ["SOL"],
        "Near Protocol trades at $2.7, Hyperliquid faces resistance, XRP targets rebound": ["HYPE", "NEAR", "XRP"],
        "Nasdaq falls 1.5% as AI anxiety grips Wall Street ahead of Fed decision": ["QQQX", "US100"],
    }
    for t, exp in cazuri.items():
        assert tag(t) == exp, (t, tag(t), exp)
    ok(f"{len(cazuri)} titluri (altcoins, acțiuni, aur, petrol, valute) se leagă de piețele lor")


def test_omonime_excluse():
    fara = [
        "Research Frontiers faces potential delisting from Nasdaq, plans OTCQB application",
        "Namib Minerals gets 180-day Nasdaq compliance period for bid price",
        "Big Tech Is Redefining Computing. OptiPhi Is Racing to Commercialize the First Piece (NASDAQ: OPHI)",
        "Australia stocks lower at close of trade; S&P/ASX 200 down 0.07%",
        "Lonza launches CHF 500 million share buyback program",
        "TRX Gold reports new drilling results at Tanzania gold project",
        "Australia’s Northern Star rebuffs Gold Fields’ sweetened $25.9 billion takeover bid",
        "Huge car bomb was used in Pakistan gold mine attack, regional minister says",
        "Banyan Gold Announces Preliminary Economic Assessment for Its AurMac Project, Yukon",
        "S&P downgrades Ford to junk on tariff costs",
        "Cheesecake Factory (CAKE) beats quarterly estimates",
        "UK to extend digital securities sandbox to 2032 under Project Athena",
    ]
    for t in fara:
        assert tag(t) == [], (t, tag(t))
    assert "XAG" not in tag("Tesla’s stock slides as SpaceX merger talks are called off, but one analyst sees a ‘silver lining’")
    assert tag("PancakeSwap CAKE token burns supply") == ["CAKE"]
    ok(f"{len(fara)} omonime nu se mai leagă (bursa Nasdaq, S&P/ASX, sume în CHF, firme miniere, rating S&P, CAKE acțiune)")


def test_forma_cea_mai_lunga_si_compatibilitate():
    assert tag("CME is launching Uniswap and Bitcoin Cash futures") == ["BCH", "UNI"]
    assert tag("Tether Gold supply hits record") == ["XAUT"]
    assert tag("TRON passes 418 million accounts as USDT keeps the network busy") == ["TRX", "USDT"]
    b = {"SPX": "SPX/USD:USD", "BTC": "BTC/USD:USD"}
    rx, k = build_ticker_regex(b)
    assert tag_symbols("SPX closes at a record as the S&P 500 rallies", b, rx, k) == []
    assert tag_symbols("SPX6900 memecoin jumps", b, rx, k) == ["SPX/USD:USD"]
    assert "MACRO" in tag_symbols("New tariffs announced", {})
    ok("„Bitcoin Cash” -> BCH (nu și BTC), „Tether Gold” -> XAUT; regulile vechi (SPX, MACRO) rămân")


def test_ingest_si_viteza():
    nb = NewsBrain(Store(os.path.join(TMP, "s.db")), config.load)
    nb.set_markets([{"base": b, "symbol": s} for b, s in B2S.items()])
    now = int(time.time() * 1000)
    n = nb.ingest([{"title": "Bittensor teams launch three AI agents after 1,000 TAO challenge", "source": "t", "url": "",
                    "ts": now - 60_000, "summary": "", "sentiment": None}], live=True)
    row = nb.store.query("SELECT symbols, avail_ts, ts FROM news")
    assert n == 1 and row[0][0] == "TAO/USD:USD" and row[0][1] >= row[0][2], row
    titluri = ["Pepe (PEPE) Plunges 7% Daily After a Dormant Whale Awakens", "Gold, silver prices fall in Pakistan",
               "Wall Street falls as AI jitters deepen, Nasdaq leads losses ahead of Fed decision"] * 700
    t0 = time.perf_counter()
    for t in titluri:
        tag_symbols(t, nb.base_to_symbol, nb._tick_rx, nb._tick_keys)
    dt = time.perf_counter() - t0
    assert dt < 3.0, dt
    ok(f"știrea nouă intră în memorie legată de TAO; {len(titluri)} titluri legate în {dt:.2f} s")


def test_masura():
    from pariuai.stiri_masura import masura
    st = Store(os.path.join(TMP, "m.db"))
    now = 1_796_712_000_000
    H = 3_600_000
    rows = [("a", now - 5 * H, "Bitcoin rebounds", "X", "", "BTC/USD:USD", 0.5, "altele", 0.3, now - 5 * H + 6 * 60_000, now - 5 * H + 6 * 60_000),
            ("b", now - 4 * H, "Bitcoin rebounds!", "Y", "", "BTC/USD:USD", 0.5, "altele", 0.3, now - 4 * H + 2 * 60_000, now - 4 * H + 2 * 60_000),
            ("c", now - 3 * H, "Fed hikes rates", "X", "", "MACRO", -0.5, "macro", 0.9, now - 3 * H + 10 * 60_000, now - 3 * H + 10 * 60_000),
            ("d", now - 30 * H, "Old archive item", "G", "", "ETH/USD:USD", 0.0, "altele", 0.3, now - 30 * H, now - 50 * H)]
    st.executemany("INSERT INTO news VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
    m = masura(st, now)
    assert m["stiri"] == 3 and m["stiri_live"] == 3 and m["piete_cu_stire"] == 1 and m["macro"] == 1, m
    assert m["intarziere_min"]["mediana"] == 6.0 and abs(m["duplicate_pct"] - 33.3) < 0.1, m
    assert m["pe_sursa"]["X"]["stiri"] == 2, m
    ok("măsurătoarea de bază: știri/oră, piețe cu știre, întârziere, duplicate (Jaccard ≥ 0,85 în 24 h)")


if __name__ == "__main__":
    test_alias_pentru_fiecare_piata()
    test_omonime_excluse()
    test_forma_cea_mai_lunga_si_compatibilitate()
    test_ingest_si_viteza()
    test_masura()
    print(f"TOATE CELE {len(PASSED)} VERIFICĂRI AU TRECUT")
