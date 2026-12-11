import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[ȘTIRI] 23 — Căutarea Bing pe o singură monedă și pentru monedele cu nume obișnuite (10.12.2026, rularea 27).

Pe memoria de la 10.12, 19:24 (ora României): 27 din cele 92 de piețe cu volum ≥ 100k USD în 24 h n-aveau nicio știre
în 24 h. 9 dintre ele nu puteau fi căutate deloc (`stiri_bing.grup_moneda` = None, numele lor sunt cuvinte obișnuite):
PEPE 3,4 mil. USD (cea mai mare piață fără știre), RIVER 2,0, PORTAL, POL, DASH, MUBARAK, LDO, JTO, JUP — 7,9 din cele
17,2 mil. USD fără știre (46%). În toată memoria (6.625 de titluri distincte) aveau împreună 6 titluri legate.
Acum căutarea pe o singură monedă le caută cu numele calificat („pepe coin”, „POL token”, „Lido DAO”), iar filtrul lasă
să intre numai titlurile pe care `news.tag_symbols` le leagă de moneda căutată, cu context crypto, fără omonime
(DoorDash = DASH la bursă). Același ritm: o cerere Bing la ~2 minute, alternând cu grupurile.
Rulează: python tests/test_stiri_23.py"""
import os
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

TMP = tempfile.mkdtemp(prefix="pariuai_stiri23_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import config  # noqa: E402,F401
from pariuai import stiri_bing as sb  # noqa: E402
from pariuai.news import NewsBrain, build_ticker_regex, tag_symbols  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []

# Piețele urmărite pe 10.12.2026 (ca în test_stiri_21).
BAZE = ("AAPLX AAVE ADA ALGO ALICE AMZNX APE APT ARB ARC ASTER ATOM AVAX AXS BAT BCH BICO BIO BNB BOME BONK BRENTOIL "
        "BRETT BTC C98 CAKE CATI CFG CFX CHF CHILLGUY CHZ COINX COMP COOKIE CRCLX CRO CRV CSPR CTSI CVX DASH DEXE DOGE "
        "DOT DYDX EGLD EIGEN ENA ENS ETC ETH ETHFI EUR FARTCOIN FET FIL FLOKI FLOW GALA GBP GLDX GOAT GOOGLX GPS GRASS "
        "GRT HBAR HOODX HYPE ICP IMX INJ IOTX JASMY JTO JUP KAIA KAITO KAS LDO LINK LPT LTC LUNA2 MANA MELANIA METAX MEW "
        "MNT MOG MON MOODENG MORPHO MOVR MSTRX MUBARAK NATGAS NEAR NEIRO NIGHT NOT NVDAX ONDO OP OPEN OPENAIX OPN ORDI "
        "PAXG PENDLE PENGU PEPE POL POPCAT PORTAL PUMP PYTH QNT QQQX QTUM RAY RENDER RIVER ROSE RSR RUNE SAGA SAND SEI "
        "SHIB SNX SOL SOON SPCXX SPK SPX SPYX STRK STX SUI SUPER SUSHI SYN SYRUP TAO TIA TLM TRB TRUMP TRX TSLAX TURBO "
        "UNI US100 USDC USDT VIRTUAL W WIF WLD WLFI WTIOIL XAG XAU XAUT XCU XLM XMR XPL XRP XTZ YFI ZEC ZEN ZIG ZK "
        "ZRO").split()
B2S = {b: f"{b}/USD:USD" for b in BAZE}
RX, KEYS = build_ticker_regex(B2S)

# Piețele cu volum ≥ 100k USD și fără nicio știre în 24 h, la 10.12.2026, 19:24 (după volum, mil. USD, din lumânări)
LIPSA = [("PEPE", 3.41), ("RIVER", 2.03), ("INJ", 1.69), ("TRUMP", 1.65), ("CRV", 0.92), ("PORTAL", 0.67),
         ("FARTCOIN", 0.60), ("POL", 0.59), ("RENDER", 0.58), ("BCH", 0.53), ("SEI", 0.52), ("VIRTUAL", 0.49),
         ("DASH", 0.45), ("TRX", 0.34), ("ZRO", 0.32), ("RAY", 0.31), ("MUBARAK", 0.30), ("LDO", 0.23),
         ("PENGU", 0.22), ("WLFI", 0.22), ("NIGHT", 0.22), ("ETC", 0.21), ("SYN", 0.17), ("XTZ", 0.13), ("JTO", 0.13),
         ("RUNE", 0.12), ("JUP", 0.11)]
NUME_OBISNUITE = ["PEPE", "RIVER", "PORTAL", "POL", "DASH", "MUBARAK", "LDO", "JTO", "JUP"]

# Titluri: (baza căutată, titlu, intră?). Reale (memoria aplicației 8–10.12 și căutări pe web, 10.12), plus câteva
# construite pentru omonime (marcate „construit”).
TITLURI = [
    ("PEPE", "PEPE Falls 7% as Trading Volumes Surge and Memecoin Market Faces Broader Pullback", True),
    ("PEPE", "Pepe Price Prediction: PEPE Must Clear $0.0000041 to Extend Its 15% Rebound", True),
    ("PEPE", "PEPE Could Surge Toward $0.0000055 While It Holds Weekly Support, Crypto Strategist Says", True),
    ("PEPE", "Pepe memecoin jumps 34% as crypto influencer calls for record 2026 rally", True),
    ("PEPE", "Pepe Coin Price Prediction for December Retreats, but for DeepSnitch AI All Seems To Be Upside", True),
    ("PEPE", "Pepe recovers 5% but remains 87% below all-time high ahead of Fed decision", False),  # fără context
    ("PEPE", "Pepe's Pizzeria opens third location downtown", False),  # construit
    ("PEPE", "Pepecoin price jumps after exchange listing", False),  # construit: altă monedă
    ("POL", "POL Falls to $0.062 as a 32% Monthly Slide Pushes Polygon Toward Record Lows", True),
    ("POL", "Polygon Labs unveils Agglayer upgrade for payments", True),  # construit: nume fără echivoc
    ("POL", "Polygon postpones Salvador hard fork to December 14", False),  # real, fără context: intră doar din fluxuri
    ("POL", "How to calculate the area of an irregular polygon", False),  # construit
    ("DASH", "Dash (DASH) Price Jumps 12% as Privacy Coins Rally", True),  # construit
    ("DASH", "What Is DoorDash (DASH) Planning With Drone Delivery In 50 U.S. Communities?", False),  # real
    ("DASH", "DoorDash (DASH) price target raised to $260 at Citi", False),  # construit: acțiunea DoorDash
    ("DASH", "Dash cam footage shows crash on I-95", False),  # construit
    ("RIVER", "RIVER Token Surges 40% After Binance Futures Listing", True),  # construit
    ("RIVER", "Amazon River levels drop to record low", False),  # construit
    ("PORTAL", "PORTAL price slides as gaming tokens lose steam", True),  # construit
    ("PORTAL", "Cardano’s Intersect Discloses Member Portal Breach", False),  # real (Bing, 10.12): alt „portal”
    ("MUBARAK", "MUBARAK Leads BNB Chain Memecoins With 25% Gain", True),  # construit
    ("MUBARAK", "Egypt's Mubarak-era officials face new trial", False),  # construit
    ("LDO", "Lido DAO votes on dual governance upgrade", True),  # construit: nume fără echivoc
    ("LDO", "LDO Price Rebounds as Lido Staking Inflows Return", True),  # construit
    ("LDO", "Lido beach reopens after storm cleanup", False),  # construit
    ("JTO", "Jito Labs launches new block engine for Solana validators", True),  # construit
    ("JUP", "Jupiter Vaults adds Re7-curated USDC strategy backed by card receivables", True),  # real (memoria)
    ("JUP", "Jupiter Exchange unveils perps upgrade", True),  # construit
    ("JUP", "NASA probe captures new images of Jupiter's moons", False),  # construit
]


def ok(nume):
    PASSED.append(nume)
    print("OK  ", nume)


def q(url):
    return parse_qs(urlsplit(url).query).get("q", [""])[0]


def grup(b):
    return sb.grup_moneda(b) or sb.grup_calificat(b)  # pe codul vechi: AttributeError (grup_calificat nu există)


def test_toate_cautabile():
    vechi = [b for b, _ in LIPSA if sb.grup_moneda(b) is not None]
    assert len(vechi) == 18 and not set(vechi) & set(NUME_OBISNUITE), vechi  # ce putea căuta codul vechi
    for b, _ in LIPSA:
        g = grup(b)
        assert g is not None and g[0] == (b,), b
    for b in NUME_OBISNUITE:
        g = sb.grup_calificat(b)
        assert g is not None and " OR " in g[1], b
    # grupurile obișnuite și GDELT nu se schimbă: monedele cu nume obișnuite tot nu intră în grupuri
    toate = {x for g in sb.grupuri(frozenset(BAZE)) for x in g[0]}
    assert not toate & set(NUME_OBISNUITE), toate & set(NUME_OBISNUITE)
    vol = dict(LIPSA)
    v_vechi = sum(vol[b] for b in vechi)
    v_nou = sum(vol[b] for b, _ in LIPSA if grup(b) is not None)
    assert abs(v_vechi - 9.2) < 0.1 and abs(v_nou - 17.2) < 0.1, (v_vechi, v_nou)
    ok("piețele cu volum fără știre care pot fi căutate: 18 → 27 din 27 (9,2 → 17,2 mil. USD); grupurile neschimbate")


def test_filtru_si_legarea():
    bune = rele = 0
    for b, t, intra in TITLURI:
        f = sb.grup_calificat(b)[2]
        rez = f.search(t) is not None
        assert rez == intra, (b, t, rez)
        legate = {s.split("/")[0] for s in tag_symbols(t, B2S, RX, KEYS)}
        if intra:  # ce lasă filtrul să intre, legarea îl leagă de moneda căutată
            assert b in legate, (b, t, legate)
            bune += 1
        else:
            rele += 1
    assert bune == 16 and rele == 13, (bune, rele)
    ok(f"filtrul: {bune} titluri intră și toate se leagă de moneda căutată; {rele} omonime / fără context nu intră")


def test_rotatia_reala():
    lipsa = [b for b, _ in LIPSA]
    harta = {sb.cheie(sb.url_grup(grup(b)[1])): b for b in lipsa}
    r = sb.Rotatie(pas_s=110)
    t0 = 1_796_923_476.0  # 10.12.2026, 17:24:36 UTC
    cautate, ordine, cereri, grupuri = {}, [], 0, 0
    for k in range(90):  # 3 h, o cerere la 120 s
        s = r.surse(BAZE, now=t0 + 120 * k, lipsa=lipsa)
        assert len(s) == 1 and s[0][0] == "Bing", s
        cereri += 1
        b = harta.get(sb.cheie(s[0][1]))
        if b is not None and b not in cautate:
            cautate[b] = k
            ordine.append(b)
        elif b is None:
            grupuri += 1
        assert r.surse(BAZE, now=t0 + 120 * k + 60, lipsa=lipsa) == []  # cel mult o cerere la 110 s
    assert set(cautate) == set(lipsa), sorted(set(lipsa) - set(cautate))  # codul vechi: 18, fără cele 9
    assert ordine[:2] == ["PEPE", "RIVER"], ordine[:4]  # cele mai mari piețe fără știre, primele
    assert cereri == 90 and grupuri >= 40, (cereri, grupuri)  # același ritm; grupurile alternează în continuare
    ok(f"rotația pe lista reală, 3 h: {len(cautate)}/27 de monede căutate (PEPE la 0 min, RIVER la 4 min), "
       f"{grupuri} cereri de grup din {cereri}")


def rss(items):
    out = []
    for pub, t, dom in items:
        t = t.replace("&", "&amp;")
        u = "https://" + dom + "/articol/" + str(abs(hash(t)) % 10_000_000)
        link = "http://www.bing.com/news/apiclick.aspx?ref=FexRss&amp;url=" + quote(u, safe="") + "&amp;c=1"
        out.append(f"<item><title>{t}</title><link>{link}</link><pubDate>{pub}</pubDate></item>")
    return ('<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel><title>Bing</title>'
            + "".join(out) + "</channel></rss>").encode("utf-8")


def test_fluxul_pepe_ajunge_in_memorie():
    # 10.12.2026, 17:30 UTC; pubDate Bing = ora Pacificului (eticheta „GMT”), deci 09:00 „GMT” = 17:00 UTC
    now = 1_796_923_800_000
    flux = rss([
        ("Thu, 10 Dec 2026 09:00:00 GMT", "PEPE Falls 7% as Trading Volumes Surge and Memecoin Market Faces Broader "
                                          "Pullback", "www.coindeskbridge.example"),
        ("Thu, 10 Dec 2026 08:10:00 GMT", "Pepe Price (PEPE)", "www.bitcoin.com"),  # pagină de cotație
        ("Thu, 10 Dec 2026 07:00:00 GMT", "Pepe recovers 5% but remains 87% below all-time high ahead of Fed decision",
         "en.coin-turk.com"),  # fără context
        ("Thu, 10 Dec 2026 06:30:00 GMT", "Pepe memecoin jumps 34% as crypto influencer calls for record 2026 rally",
         "crypto.news"),  # publicație citită direct: vine pe drumul ei
        ("Mon, 07 Dec 2026 06:30:00 GMT", "Pepe Price Prediction: PEPE Must Clear $0.0000041 to Extend Its 15% Rebound",
         "fxstreet.com"),  # mai veche de 12 h
    ])
    g = sb.grup_calificat("PEPE")
    items = sb.parseaza_bing(flux, g[2], now)
    assert [i["title"][:20] for i in items] == ["PEPE Falls 7% as Tra"], items
    assert items[0]["ts"] == now - 30 * 60_000 and items[0]["source"] == "Bing coindeskbridge.example", items[0]
    st = Store(Path(TMP) / "m23.db")
    nb = NewsBrain(st, lambda: {})
    nb.set_markets([{"base": b, "symbol": s} for b, s in B2S.items()])
    orig = time.time
    try:
        time.time = lambda: now / 1000
        n = nb.ingest(items, live=True, jurnal=True)
    finally:
        time.time = orig
    assert n == 1, n
    row = st.query("SELECT symbols, avail_ts, received_ts FROM news")[0]
    assert row[0] == "PEPE/USD:USD" and row[1] == row[2] == now, row
    ok("fluxul Bing „pepe coin”: o știre nouă din 5 titluri (cotația, cel fără context, cel citit direct și cel vechi "
       "se sar), legată de PEPE, disponibilă la citire")


if __name__ == "__main__":
    t0 = time.time()
    fs = (test_toate_cautabile, test_filtru_si_legarea, test_rotatia_reala, test_fluxul_pepe_ajunge_in_memorie)
    for f in fs:
        f()
    print(f"\n{len(PASSED)}/{len(fs)} verificări trecute ({time.time() - t0:.1f} s)")
    if len(PASSED) != len(fs):
        sys.exit(1)
