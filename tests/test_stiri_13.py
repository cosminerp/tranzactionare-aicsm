import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[ȘTIRI] 13 — legarea, runda 5 (10.12.2026, rularea 16).
Pe cele 5.442 de titluri din memorie (news + stiri_vazute), copia de la 08:24: 21 de legături scoase, toate greșite,
0 adăugate, 0 corecte pierdute. Greșelile: cuprul din cablurile centrelor de date („Extend Copper Reach for AI
Infrastructure”, „broadening beyond copper”) → XCU; firme miniere („Boreal Gold to acquire …”, „Southern Cross Gold Hits
196 g/t”) și „Gold tier partner” → aur; comunicatele care folosesc tehnologia NVIDIA („using NVIDIA technology”,
„Adopts NVIDIA Alpamayo”, „deploys NVIDIA Nemotron”) → NVDAX; „Octave at Nasdaq London” → indicele Nasdaq.
În eșantionul de 30 de legături din 24 h: 2 din cele 3 greșite dispar (Boreal Gold → PAXG, Credo „beyond copper” → XCU).
Rulează: python tests/test_stiri_13.py"""
import os
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_stiri13_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import config  # noqa: E402,F401
from pariuai.news import build_ticker_regex, tag_symbols  # noqa: E402

BAZE = ["BTC", "ETH", "ADA", "NVDAX", "MRVL", "XCU", "PAXG", "XAUT", "XAU", "GLDX", "XAG", "QQQX", "US100", "GOOGLX",
        "AMD", "MU", "WTIOIL"]
B2S = {b: f"{b}/USD:USD" for b in BAZE}
RX, KEYS = build_ticker_regex(B2S)
AUR = {"PAXG", "XAUT", "XAU", "GLDX"}

# titluri reale din memorie, legate greșit până acum
GRESITE = [
    ("Credo at Barclays tech conference: broadening beyond copper", set()),
    ("Marvell Introduces Industry-leading Active Electrical Cable Product Line to Extend Copper Reach for AI "
     "Infrastructure", {"MRVL"}),
    ("Marvell launches active electrical cable line to stretch copper in AI data centers", {"MRVL"}),
    ("Credo Sinks 22% in a Week as AI Chips Slide and Marvell Claims “Industry’s Longest Copper Reach.” Time to Buy?",
     {"MRVL"}),
    ("Boreal Gold to acquire Cameco’s NPI on Manitoba gold claim", set()),
    ("Southern Cross Gold Consolidated Ltd .: Southern Cross Gold Hits 196 g / t Gold with Visible Gold at Leviathan , "
     "3 . 5 km Along Trend from Sunday Creek", set()),
    ("WalletConnect launches Network Membership Program with Fireblocks as Gold tier partner", set()),
    ("Nokia and SK Telecom collaborate on RAN Digital Twin using NVIDIA technology to advance AI-native networks",
     set()),
    ("Einride Deepens Collaboration with NVIDIA : Adopts NVIDIA Alpamayo for Autonomous Trucks", set()),
    ("Cassava Technologies : Cassava Artificial Intelligence ( AI ) deploys NVIDIA Nemotron to accelerate agentic AI "
     "adoption across its markets", set()),
    ("Octave at Nasdaq London: spinout aims to speed growth", set()),
]

# titluri reale care trebuie să rămână legate (aceleași cuvinte, sens de piață)
CORECTE = [
    ("US in talks with Glencore, First Quantum to build copper smelter, FT reports", {"XCU"}),
    ("Bitcoin , copper , stocks , yields all fall ; gold rises", {"BTC", "XCU"} | AUR),
    ("ADA news : Cardano holders are being asked to bet $5 million on copper hitting a new record", {"ADA", "XCU"}),
    ("The U.S. government has aggressively sought rare earths for AI and defense. It’s reportedly now seeking copper.",
     {"XCU"}),
    ("Gold prices mixed as Fed signals further rate hikes, investors await CPI data", AUR),
    ("Gold Loses Its Shine For The Week , Prices Fall 2 % As Fed Rate Hike Fears Grow", AUR),
    ("Gold , silver prices fall ! US jobs data to decide bullion next big move", AUR | {"XAG"}),
    ("Nvidia says it is not seeking Chinese export licenses for H200 successor", {"NVDAX"}),
    ("Jensen Huang Is Back at Nvidia. These Stocks Could Be Surprise Winners.", {"NVDAX"}),
    ("NDI , NVIDIA Collaborate On Real - Time AI Multilingual Content", {"NVDAX"}),
    ("Nasdaq falls 1.5% as AI anxiety grips Wall Street ahead of Fed decision", {"QQQX", "US100"}),
    ("Dow Jumps 1 , 104 ; Nasdaq Climbs 674 ; S & P 500 Adds 173", {"QQQX", "US100"}),
    ("Oil falls on larger-than-expected build in US crude stockpiles", {"WTIOIL"}),
]


def _baze(t):
    return {s.split("/")[0] for s in tag_symbols(t, B2S, RX, KEYS) if s != "MACRO"}


def test_scoase():
    rele = [(t, _baze(t), e) for t, e in GRESITE if _baze(t) != e]
    assert not rele, "\n".join(f"{t[:90]} -> {sorted(b)} (aștept {sorted(e)})" for t, b, e in rele)
    print(f"OK   {len(GRESITE)} titluri legate greșit înainte: acum fără piața greșită")


def test_raman():
    rele = [(t, _baze(t), e) for t, e in CORECTE if _baze(t) != e]
    assert not rele, "\n".join(f"{t[:90]} -> {sorted(b)} (aștept {sorted(e)})" for t, b, e in rele)
    print(f"OK   {len(CORECTE)} titluri corecte rămân legate la fel")


if __name__ == "__main__":
    test_scoase()
    test_raman()
    print("\n2/2 verificări trecute")
