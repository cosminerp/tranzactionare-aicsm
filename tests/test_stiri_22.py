import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[ȘTIRI] 22 — Legarea: „S&P” ca firmă, „S&P 500” ca descriere sau comparație și ChatGPT ca autor de prognoze
(10.12.2026, rularea 26).
La verificarea manuală a câte 30 de legături din 24 h (rulările 24 și 25), legăturile greșite sau discutabile
erau „Broadridge tokenizes its own shares, claiming S&P 500 first” → SPYX, „$1,000 in Amazon … $1,000 in the
S&P 500?” → SPYX și „ChatGPT Sees XRP at $1.05 by June 2027…” → OPENAIX. Pe toate cele 6.484 de titluri distincte
din memorie (stiri_vazute + news, 10.12), regula nouă schimbă 17 titluri, toate legături greșite scoase (SPYX 14,
OPENAIX 3); 0 legături corecte pierdute. Moneda prognozată rămâne legată (XRP, ETH…).
Rulează: python tests/test_stiri_22.py"""
import os
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_stiri22_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import config  # noqa: E402,F401
from pariuai.news import build_ticker_regex, tag_symbols  # noqa: E402

BAZE = ["SPYX", "OPENAIX", "XRP", "ETH", "ADA", "LINK", "SUI", "BTC", "NVDAX", "QQQX", "US100", "TSLAX", "MU", "SNDK",
        "AMZNX", "GOOGLX", "ANTX", "BRENTOIL", "WTIOIL"]
B2S = {b: f"{b}/USD:USD" for b in BAZE}
RX, KEYS = build_ticker_regex(B2S)

# titluri reale din memorie (8–10.12), legate greșit până acum; în paranteză, ce trebuie să rămână
GRESITE = [
    ("Kalshi and S&P Dow Jones Indices launch indexes tracking all 30 NBA teams", set()),
    ("S&P DJI and Kalshi launch basketball indices from prediction market data", set()),
    ("South Korean won remains undervalued despite rally to a two-year high, S&P economist says", set()),
    ("Chainlink Price Prediction: LINK Sellers Eye $5.83 as Bears Return After S&P Deal on Canton", {"LINK"}),
    ("Broadridge tokenizes its own shares, claiming S&P 500 first", set()),
    ("Broadridge claims S&P 500 first with launch of tokenized shares", set()),
    ("Charter’s stock is leading S&P 500 gainers, and Comcast’s isn’t far behind. Here’s why.", set()),
    ("Micron’s stock leads S&P 500 gainers as it rebounds from a bruising selloff", {"MU"}),
    ("Sandisk Is the Second-Best Performing S&P 500 Stock This Year. It Could Be the Best in 2027.", {"SNDK"}),
    ("Interesting fact: Nvidia took Enron’s place on the S&P 500", {"NVDAX"}),
    ("$1,000 in Amazon 10 Years Ago Is Worth $6,984 Today. $1,000 in the S&P 500? Just $3,324", {"AMZNX"}),
    ("$1,000 in Taiwan Semiconductor 10 Years Ago Is Worth $12,444 Today. $1,000 in the S&P 500? Just $3,324", set()),
    ("Broadcom Turned $1,000 Into $18,893 in 10 Years, 5.7x What the S&P 500 Did", set()),
    ("DoorDash Went Public 6 Years Ago Today. $10,000 in the Stock Is Now Worth $9,184, While the S&P 500 Turned It "
     "Into About $21,500", set()),
    ("ChatGPT Sees XRP at $1.05 by June 2027, but Its Bear Case Points to $0.45", {"XRP"}),
    ("We Asked ChatGPT if Ethereum Can Reach $3 , 000 by March 2027", {"ETH"}),
    ("AI Price Prediction : We Asked ChatGPT AI Which Could Double First : Ethereum , Cardano , Sui or Chainlink",
     {"ETH", "ADA", "SUI", "LINK"}),
]

# titluri reale care trebuie să rămână legate la fel (indicele, OpenAI ca firmă)
CORECTE = [
    ("S&P 500 futures hold flat after two straight losses as Nvidia slides", {"SPYX", "NVDAX"}),
    ("Dow, S&P 500, Nasdaq Futures Slip Ahead Of Fed Rate Decision — Trump Demands ‘Lowest Interest Rate Of Any "
     "Country’", {"SPYX", "QQQX", "US100"}),
    ("US Stock Futures Rise as Investors Monitor Nvidia Filing Uncertainty, Federal Reserve Decision and Falling Oil "
     "Prices: Dow Jones, S&P, Nasda", {"SPYX", "NVDAX", "BRENTOIL", "WTIOIL"}),
    ("Wall Street sees S&P 500 hitting 9,000 in 2027 as Standard Chartered cuts bitcoin to $100K", {"SPYX", "BTC"}),
    ("59% of Stocks Now Beat the S&P 500. Is Mag7 Dominance Over?", {"SPYX"}),
    ("Strip out Nvidia and struggling tech stocks, and the S&P 500 actually looks fine this quarter", {"SPYX", "NVDAX"}),
    ("Hawkish Fed Signals Two More Rate Hikes In 2027; S&P 500 Falls (Live Coverage)", {"SPYX"}),
    ("Nasdaq 100 and S&P 500 tokens lead tokenized ETF market cap growth", {"SPYX", "QQQX", "US100"}),
    ("ChatGPT ad business hits $1B run rate in 7 months, $3B on Cyber Monday", {"OPENAIX"}),
    ("OpenAI says ChatGPT error rates have returned to normal", {"OPENAIX"}),
    ("ChatGPT dots get their own email addresses", {"OPENAIX"}),
    ("OpenAI says median ChatGPT query uses 0.33 watt-hours of energy", {"OPENAIX"}),
    ("Court filing alleges ChatGPT generated graphic, violent scenarios for Tumbler Ridge shooter", {"OPENAIX"}),
]


def _baze(t):
    return {s.split("/")[0] for s in tag_symbols(t, B2S, RX, KEYS) if s != "MACRO"}


def test_scoase():
    rele = [(t, _baze(t), e) for t, e in GRESITE if _baze(t) != e]
    assert not rele, "\n".join(f"{t[:90]} -> {sorted(b)} (aștept {sorted(e)})" for t, b, e in rele)
    print(f"OK   {len(GRESITE)} titluri legate greșit înainte (SPYX 14, OPENAIX 3): acum fără piața greșită, "
          f"cu moneda prognozată păstrată")


def test_raman():
    rele = [(t, _baze(t), e) for t, e in CORECTE if _baze(t) != e]
    assert not rele, "\n".join(f"{t[:90]} -> {sorted(b)} (aștept {sorted(e)})" for t, b, e in rele)
    print(f"OK   {len(CORECTE)} titluri corecte (indicele S&P 500, OpenAI/ChatGPT ca firmă) rămân legate la fel")


def test_zona_doar_chatgpt():
    from pariuai.stiri_alias import zone_excluse
    t = "ChatGPT Sees XRP at $1.05 by June 2027, but Its Bear Case Points to $0.45"
    z = zone_excluse(t)
    assert z and all(t[a:b].lower().startswith("chatgpt") and "xrp" not in t[a:b].lower() for a, b in z), \
        [t[a:b] for a, b in z]
    print("OK   zona exclusă e numai „ChatGPT”, nu și moneda din prognoză")


if __name__ == "__main__":
    test_scoase()
    test_raman()
    test_zona_doar_chatgpt()
    print("\n3/3 verificări trecute")
