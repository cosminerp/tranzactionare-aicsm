import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[ȘTIRI] 09 — acțiunile listate pe Kraken fără „X” primesc știri; comunicatele partenerilor nu se mai leagă (8.12.2026).
Pe 8.12: SNDK (3,0 mil. USD volum în 24 h), SKHY, SAMSUNG, MRVL, NBIS, INTC, MU, PLTR, EWY nu aveau alias-uri și nici
flux Yahoo, deci 0 știri legate. Pe cele 2.984 de titluri din memorie (news + stiri_vazute): +45 de legături noi, 43
corecte; 28 de legături scoase (comunicate „Collaborates with NVIDIA”, „Forget NVIDIA.”, „Not Nvidia. Not Micron.”,
„wet AMD drug”, raport de piață „Profiling … NVIDIA”, „support for Google's Find Hub”), 27 greșite. Piețe cu știre
în 24 h pe aceleași titluri: 64 → 68.
Rulează: python tests/test_stiri_09.py"""
import os
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_stiri09_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import config  # noqa: E402,F401
from pariuai import stiri_surse as ss  # noqa: E402
from pariuai.news import build_ticker_regex, tag_symbols  # noqa: E402

PASSED = []
BAZE = ["BTC", "ETH", "NVDAX", "AMD", "GOOGLX", "AAPLX", "TSLAX", "OPENAIX", "QQQX", "US100", "SNDK", "SKHY", "SAMSUNG",
        "MRVL", "INTC", "MU", "PLTR", "NBIS", "EWY", "EWZ", "SOXL", "SOXS", "METAX"]
B2S = {b: f"{b}/USD:USD" for b in BAZE}
RX, KEYS = build_ticker_regex(B2S)

# titluri reale (Yahoo Finance, GDELT, Investing.com, 23.11–8.12.2026) care trebuie legate de acțiunea numită
NOI = [
    ("Stifel cuts Micron price target by a third to $1,000 on lower tech multiples", {"MU"}),
    ("Marvell bets $115 billion on Lumentum to become an optical networking giant", {"MRVL"}),
    ("D.A. Davidson’s Gil Luria Cut His Nebius Target in Half. Down 33% in a Month, Can Nebius Get Back to $150?",
     {"NBIS"}),
    ("Intel Sinks 6 % as Profit Taking Hits a Parabolic Run ; NVIDIA and AMD Retreat 3 %", {"INTC", "NVDAX", "AMD"}),
    ("SK hynix US - traded shares surge 20 % after Huang reinstatement as Nvidia CEO", {"SKHY", "NVDAX"}),
    ("Samsung Outsources Nvidia AI Memory Base Dies to TSMC as Foundry Yields Fall Short", {"SAMSUNG", "NVDAX"}),
    ("Palantir Taps Nvidia for High - Stakes AI Push", {"PLTR", "NVDAX"}),
    ("KOSPI Jumps 7 . 5 %, Nikkei Gains 5 % As Jensen Huang Reinstatement At Nvidia Fuels AI Stock Rally",
     {"EWY", "NVDAX"}),
    ("Sandisk shares jump after record NAND pricing", {"SNDK"}),
    ("Brazil's Bovespa falls as real weakens", {"EWZ"}),
]

# titluri reale legate greșit înainte (sau omonime)
GRESITE = [
    ("Ocular Therapeutix stock rises after FDA grants fast track to wet AMD drug", set()),
    ("Forget NVIDIA. 3 Reasons This Storage Giant Could Surprise Wall Street", set()),
    ("Not Nvidia . Not Micron . This Artificial Intelligence ( AI ) Chip Stock Has the Most Upside Through 2030 .",
     set()),
    ("Not Bitcoin . Not Ethereum . These 4 Cryptocurrencies Could Be Worth Holding for the Next 5 Years .", set()),
    ("Vaisala Xweather Collaborates with NVIDIA to Deliver AI - Powered Early Warning for High - Impact Weather", set()),
    ("Reco Builds Agent Runtime Security Integration for NVIDIA OpenShell", set()),
    ("QuEra Computing Publishes Open-Source Quantum Digital-Twin Framework, an Early Result of Multi-Year Research "
     "Collaboration with NVIDIA", set()),
    ("Starburst Introduces Starburst Torin , a GPU - Native Analytics Engine Built on NVIDIA cuDF", set()),
    ("YYForce Unveils Workforce OS Robotics Architecture Powered by NVIDIA Physical AI", set()),
    ("GoMining launches AI miners offering access to NVIDIA B200 GPU computing", set()),
    ("Polarise Launches Sovereign AI Cloud at NVIDIA GTC Berlin , Delivering Enterprise AI From Data Center", set()),
    ("Data Center Networking Market Forecast to Grow from $55.64 Billion (2026) to $136.50 Billion by 2032, Profiling "
     "Arista Networks, Cisco Systems, NVIDIA", set()),
    ("Silicon Labs launches Find Ecosystem solutions with certification for Apple Find My and planned support for "
     "Google's Find Hub", {"AAPLX"}),
    ("Samsung Electro - Mechanics gets $2 . 8 billion chip investment from Tesla , Nvidia , report says",
     {"TSLAX", "NVDAX"}),
    ("Semiconductor stocks rally as chip demand surges", set()),  # SOXL/SOXS: fără legare pe sector (SOXS e invers)
]

# trebuie să rămână legate ca înainte
CORECTE = [
    ("Nvidia partners with Nokia on AI-RAN", {"NVDAX"}),
    ("Nvidia May Pass On 2 Million China Chip Orders Despite 150% Price Jump: FT", {"NVDAX"}),
    ("Shots Fired: Jim Cramer Says Sell Nvidia, Calls AMD “Such a Buy Here.”", {"NVDAX", "AMD"}),
    ("AMD Is Betting on Robots and Self-Driving Cars With Robotec.ai", {"AMD"}),
    ("Stocks like Nvidia and AMD fell", {"NVDAX", "AMD"}),
    ("Is Micron Stock the Next Nvidia ? The Answer May Shock Investors .", {"MU"}),
    ("Why Anthropic's IPO Hasn't Lifted Amazon Stock", set()),  # AMZNX/ANTX nu sunt în BAZE aici
    ("OpenAI embeds engineers inside Millennium Management teams", {"OPENAIX"}),
    ("Nasdaq Futures Rise as AI Trade Steadies", {"QQQX", "US100"}),
]


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def baze(titlu):
    return {s.split("/")[0] for s in tag_symbols(titlu, B2S, RX, KEYS, context=titlu)} - {"MACRO"}


def test_actiuni_fara_x_legate():
    for t, asteptat in NOI:
        got = baze(t)
        assert got == asteptat, (t, got, asteptat)
    ok(f"{len(NOI)} titluri despre SNDK, SKHY, SAMSUNG, MRVL, INTC, MU, PLTR, NBIS, EWY, EWZ se leagă de piața lor")


def test_comunicate_si_omonime_scoase():
    for t, asteptat in GRESITE:
        got = baze(t)
        assert got == asteptat, (t, got, asteptat)
    ok(f"{len(GRESITE)} titluri: „wet AMD”, „Forget/Not X.”, comunicatele partenerilor NVIDIA, raportul de piață, "
       "Samsung Electro-Mechanics, sectorul de cipuri fără SOXL/SOXS")


def test_legaturi_corecte_raman():
    for t, asteptat in CORECTE:
        got = baze(t)
        assert got == asteptat, (t, got, asteptat)
    ok(f"{len(CORECTE)} titluri corecte rămân legate („Nvidia partners with …”, AMD cu majuscule)")


def test_fluxuri_yahoo_pentru_actiuni_fara_x():
    vechi = ss.surse_yahoo(["AAPLX", "NVDAX", "QQQX", "TSLAX", "METAX", "AMZNX", "COINX"])
    y = ss.surse_yahoo(["AAPLX", "NVDAX", "QQQX", "TSLAX", "METAX", "AMZNX", "COINX", "SNDK", "MU", "INTC", "AMD",
                        "SKHY", "SAMSUNG", "SOXL", "SOXS", "BTC", "PONS"])
    # grupurile xStocks rămân primele și neschimbate
    assert y[:len(vechi)] == vechi, (y, vechi)
    noi = [u for _, u, _, _ in y[len(vechi):]]
    simb = ",".join(u.split("s=")[1].split("&")[0] for u in noi)
    assert simb == "AMD,INTC,MU,SNDK,005930.KS,000660.KS", simb
    assert noi[-1].split("s=")[1].split("&")[0] == "005930.KS,000660.KS", noi  # Seulul într-o cerere separată
    assert all(i == ss.YAHOO_INTERVAL for _, _, i, _ in y)
    keys = {ss.Cititor.cheie(n, u) for n, u, _, _ in y}
    assert len(keys) == len(y), keys
    ok(f"Yahoo: {len(noi)} cereri noi pentru acțiunile fără „X” (fără SOXL/SOXS); cele {len(vechi)} vechi neschimbate")


if __name__ == "__main__":
    print("[ȘTIRI] 09 — acțiunile fără „X” și comunicatele partenerilor")
    for f in (test_actiuni_fara_x_legate, test_comunicate_si_omonime_scoase, test_legaturi_corecte_raman,
              test_fluxuri_yahoo_pentru_actiuni_fara_x):
        f()
    print(f"OK: {len(PASSED)} verificări")
