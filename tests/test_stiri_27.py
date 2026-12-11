import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[ȘTIRI] 27 — Legarea: Nasdaq ca bursă / operator (nu indicele QQQ / US100), „$US100” ca sumă în dolari și foștii
angajați fără „former” („Palantir alums”, „Tesla … veterans”) (10.12.2026, rularea 31).
Pe toate cele 7.118 titluri distincte din memorie (8–10.12, 190 de piețe), regulile noi schimbă 15 titluri: 26 de
legături greșite scoase (US100 12, QQQX 11, PLTR 2, TSLAX 1), 0 corecte pierdute, 0 adăugate. Zona exclusă e numai
„Nasdaq” / numele firmei / suma, deci celelalte piețe din titlu (ANTX, SPCXX, petrolul) rămân legate.
Rulează: python tests/test_stiri_27.py"""
import os
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_stiri27_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import config  # noqa: E402,F401
from pariuai.news import build_ticker_regex, tag_symbols  # noqa: E402

BAZE = ["BTC", "ETH", "SOL", "QQQX", "US100", "SPYX", "ANTX", "SPCXX", "WTIOIL", "BRENTOIL", "PLTR", "TSLAX", "MU",
        "AMZNX", "NVDAX", "METAX"]
B2S = {b: f"{b}/USD:USD" for b in BAZE}
RX, KEYS = build_ticker_regex(B2S)


def leaga(t):
    return {s.split("/")[0] for s in tag_symbols(t, B2S, RX, KEYS)} - {"MACRO"}


# titluri reale din memorie (8–10.12), legate greșit până acum; în paranteză, ce trebuie să rămână
GRESITE = [
    ("Five States Urge Nasdaq and FTSE Russell to Delay Anthropic's Index Debut After SpaceX Swings", {"ANTX", "SPCXX"}),
    ("Five US states urge Nasdaq, FTSE Russell to delay Anthropic index addition", {"ANTX"}),
    ("NYSE picks Clear Street to handle tokenized stock trades in race with Nasdaq", set()),
    ("Nasdaq Leads Investment in Seturion For Blockchain-Based Securities Settlement", set()),
    ("Nasdaq Sets 2027 Date for Tokenized Stocks, Weekends Included", set()),
    ("Nasdaq Takes Stock of a Blockbuster Year for IPOs", set()),
    ("Nasdaq Tokenized Stocks Plan Puts Listed Companies in Control", set()),
    ("Nasdaq and Cboe unveil new plans to bring stocks and ETFs onto blockchains", set()),
    ("Nasdaq steps up tokenization push with plans for 2027 stock trading venue", set()),
    ("Nasdaq's tokenized stock market gets 2027 launch target with BNY, Kraken parent on board", set()),
    ("Nasdaq, Cboe accelerate Wall Street’s push into tokenized securities", set()),
    ("Palantir alums hit $1.35B valuation betting on what AI coding tools miss", set()),
    ("Palantir alums’ startup Conduct raises $100M at $1.35B valuation to modernize enterprise software with AI", set()),
    ("Tesla Supercharging veterans raise $20M to power EVs, robotaxis and AI data centers", set()),
    ("Wall St dips as oil hovers near $US100 on Iran tensions", {"WTIOIL", "BRENTOIL"}),
]

# titluri de control (reale și construite pentru marginile regulilor): legate ca înainte
CONTROL = [
    ("Nasdaq falls 1.5% as AI anxiety grips Wall Street ahead of Fed decision", {"QQQX", "US100"}),
    ("Nasdaq Futures Rise as AI Trade Steadies", {"QQQX", "US100"}),
    ("Nasdaq 100 and S&P 500 tokens lead tokenized ETF market cap growth", {"QQQX", "US100", "SPYX"}),
    ("Anthropic Joins the Nasdaq-100 on Dec. 21. Here’s What Happened When SpaceX Did the Same Thing.",
     {"QQQX", "US100", "ANTX", "SPCXX"}),
    ("Stock Market Today: Nasdaq Leads Charge As Fed Decision, Warsh Comments Loom; AI Stock Surges (Live Coverage)",
     {"QQQX", "US100"}),
    ("Wall Street falls as AI jitters deepen, Nasdaq leads losses ahead of Fed decision", {"QQQX", "US100"}),
    ("Dow Jumps 1 , 448 ; Nasdaq Surges 1 , 472 ; S & P 500 Rallies 327", {"QQQX", "US100"}),
    ("Meta Stock Jumped 4% on a Day the Nasdaq Sank. Here’s Why", {"METAX", "QQQX", "US100"}),
    ("Robert Kiyosaki Joins Bitcoin Veterans Selling Over AI Risk", {"BTC"}),
    ("MU Stock Alert: Veteran Bank Just Slashed Micron's Price Target by $500", {"MU"}),
    ("Veteran Bank Names Amazon Its Top Internet Stock Pick for 2027", {"AMZNX"}),
    ("Palantir hires former Google engineers to expand AI platform", {"PLTR"}),
    ("US100 hits record as tech rebounds", {"US100"}),
    ("$SOL rallies 8% as Solana ETF inflows jump", {"SOL"}),
    ("Oil tops $100 as Brent crude jumps on supply fears", {"BRENTOIL", "WTIOIL"}),
]


def test_gresite_scoase():
    rele = [(t, leaga(t), ok) for t, ok in GRESITE if leaga(t) != ok]
    assert not rele, "legate greșit: " + "; ".join(f"{t[:60]}… → {sorted(g)} (trebuia {sorted(ok)})" for t, g, ok in rele)


def test_control_neschimbat():
    rele = [(t, leaga(t), ok) for t, ok in CONTROL if leaga(t) != ok]
    assert not rele, "control schimbat: " + "; ".join(f"{t[:60]}… → {sorted(g)} (trebuia {sorted(ok)})" for t, g, ok in rele)


def test_zona_numai_numele():
    # zona exclusă e numai „Nasdaq” / suma, nu tot titlul: moneda din același titlu rămâne legată
    assert leaga("Nasdaq and Cboe unveil plans to list Bitcoin ETFs on blockchains") == {"BTC"}
    assert leaga("Nasdaq's tokenized stock market will list Ethereum treasury firms") == {"ETH"}
    assert leaga("Solana hits $US100 as $SOL rallies") == {"SOL"}
    assert leaga("Tesla veterans' startup raises $20M as Nvidia shares rally") == {"NVDAX"}


if __name__ == "__main__":
    n = 0
    for f in (test_gresite_scoase, test_control_neschimbat, test_zona_numai_numele):
        f()
        n += 1
        print("ok", f.__name__)
    print(f"{n}/3 verificări trecute")
