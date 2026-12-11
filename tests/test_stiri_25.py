import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[ȘTIRI] 25 — Legarea: bursa ca loc (transfer, creditor, indicatorul „Coinbase Discount”), fostul angajat al unei
firme și rapoartele de piață cu lista firmelor (10.12.2026, rularea 29).
Am citit toate cele 90 de titluri legate de COINX (memoria 8–10.12): 11 greșite (Coinbase ca loc al unui transfer ×5,
ca creditor ×4, „Coinbase Discount” ×2). Plus: „ex-Google, Meta executive”, „Former Tesla … Executive”, „Former Apple
Executive …” (știri despre altă firmă), rapoartele „… Profiles / Featuring Profiles of … & N Other Key Players” și REIT-ul
Apple Hospitality. Pe toate cele 6.923 de titluri distincte din memorie, regula nouă schimbă 19 titluri: 21 de legături
greșite scoase (COINX 11, GOOGLX 5, AAPLX 2, METAX 1, TSLAX 1, NVDAX 1), 0 corecte pierdute, 0 adăugate. Moneda mutată
(BTC) rămâne legată: zona exclusă e numai numele bursei.
Rulează: python tests/test_stiri_25.py"""
import os
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_stiri25_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import config  # noqa: E402,F401
from pariuai.news import build_ticker_regex, tag_symbols  # noqa: E402

BAZE = ["BTC", "ETH", "XRP", "USDC", "UNI", "POL", "COINX", "HOODX", "GOOGLX", "METAX", "TSLAX", "AAPLX", "NVDAX",
        "MSFTX", "AMZNX", "MSTRX", "OPENAIX"]
B2S = {b: f"{b}/USD:USD" for b in BAZE}
RX, KEYS = build_ticker_regex(B2S)

# titluri reale din memorie (8–10.12), legate greșit până acum; în paranteză, ce trebuie să rămână
GRESITE = [
    # Coinbase ca loc al transferului
    ("3,639 Bitcoin worth $170M moved to Coinbase Institutional", {"BTC"}),
    ("4,836 Bitcoin worth $230M moves from Coinbase to unknown wallet", {"BTC"}),
    ("Ireland reportedly moves 500 Bitcoin from seized drug stash to Coinbase Prime", {"BTC"}),
    ("Another $24M of Irish Drug Dealer's 'Lost' Bitcoin Moves to Coinbase", {"BTC"}),
    ("Another $24 million of Irish drug dealer Clifton Collins’ lost Bitcoin moves to Coinbase", {"BTC"}),
    # Coinbase ca creditor
    ("Bitcoin Treasury Firm Sells 28% of Its BTC to Escape Coinbase Debt", {"BTC"}),
    ("Smarter Web sells 805 BTC, cutting bitcoin treasury by 28% to clear Coinbase debt", {"BTC"}),
    ("UK's Smarter Web Company Sells Over a Quarter of Its Bitcoin to Repay Coinbase Loan", {"BTC"}),
    ("The Smarter Web Company Sells 805 BTC to Repay Coinbase Loan", {"BTC"}),
    # indicatorul de preț al bitcoinului
    ("U.S. Bitcoin Selling Extends Record 77-day Coinbase Discount", {"BTC"}),
    ("CFTC Data Show Split Bitcoin ( BTC ) Futures Positions and Coinbase Discount", {"BTC"}),
    # fostul angajat
    ("Intellicheck adds ex-Google, Meta executive to its board", set()),
    ("Intellicheck Appoints Former Google Privacy and Data Protection Executive Rob Leathern to Board of Directors", set()),
    ("INVENTIS Appoints Former Tesla Korea Sales Executive as Co-CEO, Expands into AI-Powered Automotive Commerce Across "
     "North America", set()),
    ("Former Apple Executive Dr. Samrat Ganguly Elected to Cineverse Board of Directors", set()),
    # rapoartele de piață
    ("NSA, ONCD and CISA Urge Faster Post-Quantum Migration as Deadlines Take Hold - Global Post-Quantum Cryptography "
     "Market Report 2027-2037 Profiles Cloudflare, Google, IBM & 59 Other Key Players", set()),
    ("Generative AI in Education Curriculum Design and Adaptive Learning Systems Market 2026-2031 Featuring Profiles of "
     "Microsoft, Google, Pearson, Anthropic, Coursera & 14 Other Key Players", set()),
    ("Trends & Strategies Shaping the $5.68 Billion AI Image Recognition Market 2026-2031 Featuring Google, Clarifai, "
     "IBM, Intel, Micron Technology, Microsoft, NVIDIA & Other Key Players", set()),
    # REIT-ul Apple Hospitality
    ("BofA lifts Pebblebrook, Apple Hospitality ratings in lodging re-stack", set()),
]

# titluri care trebuie să rămână legate la fel: reale (8–10.12) și construite pentru marginile regulilor
CORECTE = [
    ("Coinbase moves 100 million USDC from institutional wallet to main exchange", {"COINX", "USDC"}),
    ("From Coinbase to Bitcoin Devs, Crypto Gears Up for Quantum Threat", {"COINX", "BTC"}),
    ("Coinbase raises crypto-backed borrowing limits to $15 million against Bitcoin", {"COINX", "BTC"}),
    ("Coinbase Holds 165 Million XRP. What Is It Being Used For?", {"COINX", "XRP"}),
    ("Coinbase to move European cash accounts to Luxembourg, uniting fiat and crypto arms", {"COINX"}),
    ("Coinbase Global ( NASDAQ : COIN ) Price Target Raised to $205 . 00", {"COINX"}),
    ("Polygon Brings Its Cross-Border Payments Stack to Coinbase’s Base", {"COINX", "POL"}),
    ("Cathie Wood's Ark Keeps Buying Crypto Stocks — Adds Coinbase, Robinhood, Circle Again", {"COINX", "HOODX"}),
    ("Tempo forms post-quantum alliance with Stripe, Coinbase, Uniswap", {"COINX", "UNI"}),
    ("Coinbase Sinks 8% as Bitcoin Slides Again: Gundlach Says It “Would Go to Zero”", {"COINX", "BTC"}),
    ("Nvidia delays 10-Q report, investigates ex-sales chief for relationship with customer", {"NVDAX"}),
    ("Amazon tipped to build UK’s largest data center at former Redcar steelworks", {"AMZNX"}),
    ("Data Center Networking Market Forecast to Grow from $55.64 Billion (2026) to $136.50 Billion by 2032, Profiling "
     "Arista Networks, Cisco Systems, NVIDIA & 21 Other Key Players", set()),
    # construite: Coinbase e subiectul sau destinatarul unei acțiuni oficiale, nu locul unui transfer
    ("SEC sends Wells notice to Coinbase", {"COINX"}),
    ("SEC withdraws from Coinbase case after two years", {"COINX"}),
    ("Luxembourg grants EMI license to Coinbase", {"COINX"}),
    ("Coinbase launches bitcoin-backed loans in Europe", {"COINX", "BTC"}),
    ("Former Google CEO Eric Schmidt warns on AI as Microsoft stock climbs", {"MSFTX"}),
    ("Apple unveils new iPhone lineup", {"AAPLX"}),
    ("Robinhood shares jump after record month; 2,000 BTC moved to Robinhood wallets", {"HOODX", "BTC"}),
]


def _baze(t):
    return {s.split("/")[0] for s in tag_symbols(t, B2S, RX, KEYS) if s != "MACRO"}


def test_scoase():
    rele = [(t, _baze(t), e) for t, e in GRESITE if _baze(t) != e]
    assert not rele, "\n".join(f"{t[:90]} -> {sorted(b)} (aștept {sorted(e)})" for t, b, e in rele)
    print(f"OK   {len(GRESITE)} titluri reale legate greșit înainte (COINX 11, GOOGLX 5, AAPLX 2, METAX 1, TSLAX 1, "
          f"NVDAX 1): acum fără piața greșită, cu BTC păstrat")


def test_raman():
    rele = [(t, _baze(t), e) for t, e in CORECTE if _baze(t) != e]
    assert not rele, "\n".join(f"{t[:90]} -> {sorted(b)} (aștept {sorted(e)})" for t, b, e in rele)
    print(f"OK   {len(CORECTE)} titluri de control (Coinbase subiect, firme ca subiect, „Profiling …”) rămân legate la fel")


def test_zona_doar_bursa():
    from pariuai.stiri_alias import zone_excluse
    for t, nume in (("Ireland reportedly moves 500 Bitcoin from seized drug stash to Coinbase Prime", "coinbase prime"),
                    ("Another $24M of Irish Drug Dealer's 'Lost' Bitcoin Moves to Coinbase", "coinbase"),
                    ("Smarter Web sells 805 BTC, cutting bitcoin treasury by 28% to clear Coinbase debt", "coinbase"),
                    ("Intellicheck adds ex-Google, Meta executive to its board", "google, meta")):
        z = [t[a:b].lower() for a, b in zone_excluse(t)]
        assert z == [nume], (t, z)
        assert all("bitcoin" not in x and "btc" not in x for x in z), z
    print("OK   zona exclusă e numai numele bursei / firmei, nu și moneda mutată")


if __name__ == "__main__":
    test_scoase()
    test_raman()
    test_zona_doar_bursa()
    print("\n3/3 verificări trecute")
