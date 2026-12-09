import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[ȘTIRI] 08 — legarea, runda 4: omonimele care trecuseră de reguli (8.12.2026).
Pe 30 de legături noi verificate manual (după instalarea rulării 07): 23/30 corecte. Greșite: „Gold Runner launches $1M
private placement” → aur ×4, „Micron Looks ‘Eerily’ Like Apple” → AAPLX, „to the Apple App Store” → AAPLX, „euro
stablecoin” → EUR. Pe toate cele 979 de titluri de azi (08:00–13:21 UTC): 21 de legături scoase de regulile noi, toate
greșite (12 × „Nasdaq London investor conference” → QQQX/US100, 4 × Gold Runner, 3 × stablecoin în euro, 2 × Apple),
0 corecte pierdute. Pe 1.290 de titluri mai vechi: 22 de legături scoase, toate greșite sau slabe.
Rulează: python tests/test_stiri_08.py"""
import os
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_stiri08_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import config  # noqa: E402,F401
from pariuai.news import build_ticker_regex, tag_symbols  # noqa: E402

PASSED = []
BAZE = ["BTC", "ETH", "XRP", "SOL", "USDT", "CAKE", "BNB", "AAPLX", "NVDAX", "AMD", "COINX", "QQQX", "US100", "ANTX",
        "GLDX", "XAU", "XAUT", "PAXG", "XCU", "XAG", "BRENTOIL", "WTIOIL", "EUR", "GOOGLX", "MSTRX"]
B2S = {b: f"{b}/USD:USD" for b in BAZE}
RX, KEYS = build_ticker_regex(B2S)
AUR = {"GLDX", "XAU", "XAUT", "PAXG"}

# titluri reale (Investing.com, Yahoo Finance, Cointelegraph, Crypto Briefing, GDELT), 7–8.12.2026: legate greșit
GRESITE = [
    ("Cadence Design Systems at 55th annual Nasdaq London investor conference: AI bets deepen", set()),
    ("Booking Holdings at Nasdaq London conference: growth plan stays intact", set()),
    ("Intuit at 55th Annual Nasdaq London Investor Conference: growth shifts", set()),
    ("Gold Runner launches $1M private placement at $0.35 per unit", set()),
    ("Western Gold ups private placement to CAD$2.43M for drilling", set()),
    ("Micron Looks ‘Eerily’ Like Apple Before Its Stock Buybacks", set()),
    ("RoyaLand (RLNDF) Takes Viva Verdi: Card Battle to the Apple App Store, Its First Mobile Game on iOS and Android",
     set()),
    ("Qivalis begins euro stablecoin rollout on Ethereum with select partners", {"ETH"}),
    ("European bank-backed Qivalis begins phased rollout of euro stablecoin on Ethereum", {"ETH"}),
    ("TriStar Gold ( CVE : TSG ) Stock Price Down 2 . 1 % – Should You Sell ?", set()),
    ("Tourmaline Oil ( OTCMKTS : TRMLF ) and Torm ( NASDAQ : TRMD ) Financial Analysis", set()),
    ("Greatland Resources delivers 70 , 131 ounces of gold in strong September quarter", set()),
    ("Royal Gold Acquires Royalties on the Large - Scale , Long - Life MARA and La Arena II Copper - Gold Development "
     "Projects Operated by Glencore", set()),
    ("Midday Need to Know : PPI rises , copper stocks tumble & more", set()),
    ("Is Micron Stock the Next Nvidia ? The Answer May Shock Investors .", set()),
    ("Bitcoin is starting to behave more like gold as investors seek alternative hedges – Block Scholes", {"BTC"}),
    ("The bakery chain beat estimates as CAKE shares rose", set()),  # „chain” aici nu e context crypto
]

# titluri care trebuie să rămână legate ca înainte
CORECTE = [
    ("Apple's App Store faces EU antitrust fine", {"AAPLX"}),
    ("Gold prices rise as dollar slips", AUR),
    ("Spot Gold Hits Record High", AUR),
    ("Gold, silver prices fall! US jobs data to decide bullion next big move", AUR | {"XAG"}),
    ("Euro slides as ECB signals pause", {"EUR"}),
    ("Nasdaq falls 1.5% as AI anxiety grips Wall Street ahead of Fed decision", {"QQQX", "US100"}),
    ("Anthropic Joins the Nasdaq-100 on Dec. 21", {"ANTX", "QQQX", "US100"}),
    ("Coinbase at Goldman Sachs conference: push to become an everything exchange", {"COINX"}),
    ("Stocks like Nvidia and AMD fell", {"NVDAX", "AMD"}),
    ("Oil jumps 3% as OPEC+ extends cuts; Exxon earnings per share beat", {"BRENTOIL", "WTIOIL"}),
    ("PancakeSwap CAKE rallies on BNB Chain", {"CAKE", "BNB"}),
    ("DBS becomes first Singapore bank to offer tokenized physical gold", AUR),
    ("Bitcoin , copper , stocks , yields all fall ; gold rises", {"BTC", "XCU"} | AUR),
    ("Michael Saylor’s Strategy buys another 500 BTC despite $24 billion in unrealized bitcoin losses", {"MSTRX", "BTC"}),
]


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def baze(titlu):
    return {s.split("/")[0] for s in tag_symbols(titlu, B2S, RX, KEYS, context=titlu)} - {"MACRO"}


def test_omonime_scoase():
    for t, asteptat in GRESITE:
        got = baze(t)
        assert got == asteptat, (t, got, asteptat)
    ok(f"{len(GRESITE)} titluri legate greșit înainte: conferința Nasdaq, finanțări miniere, App Store, comparații, "
       "stablecoin în euro, „bakery chain”")


def test_legaturi_corecte_raman():
    for t, asteptat in CORECTE:
        got = baze(t)
        assert got == asteptat, (t, got, asteptat)
    ok(f"{len(CORECTE)} titluri corecte rămân legate (App Store al Apple, prețul aurului, ECB, Nasdaq-100, conferința "
       "Goldman, „stocks like Nvidia”, BNB Chain)")


def test_finantarea_nu_atinge_alte_piete():
    # vocabularul de finanțare oprește doar mărfurile, nu și celelalte piețe numite în titlu
    got = baze("Bitcoin miner Hut 8 closes $50M private placement as BTC rallies")
    assert got == {"BTC"}, got
    got = baze("Silver Bull launches non-brokered private placement of flow-through units")
    assert got == set(), got
    ok("finanțarea oprește numai legătura mărfii (BTC rămâne legat într-un comunicat al unui miner)")


if __name__ == "__main__":
    print("[ȘTIRI] 08 — legarea, runda 4")
    for f in (test_omonime_scoase, test_legaturi_corecte_raman, test_finantarea_nu_atinge_alte_piete):
        f()
    print(f"OK: {len(PASSED)} verificări")
