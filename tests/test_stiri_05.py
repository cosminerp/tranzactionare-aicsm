import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[ȘTIRI] 05 — piețele se leagă numai din titlu; rezumatul doar confirmă contextul (8.12.2026).
Pe 202 titluri cu rezumat salvat, 50 de legături veneau numai din rezumat și doar 12 erau corecte (24%): prețurile
BTC/ETH/XRP din recapitulările altcoin, perechea „BTC/USDT” din grafice, „răscumpărare în Bitcoin sau Monero”. În 30 de
legături aleatoare din 24 h: 22/30 corecte (toate cele 8 greșite numai din rezumat); cu regula nouă: 28/30.
Rulează: python tests/test_stiri_05.py"""
import os
import sys
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_stiri05_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import config  # noqa: E402,F401
from pariuai.news import NewsBrain, build_ticker_regex, tag_symbols  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
BAZE = ["BTC", "ETH", "XRP", "SOL", "USDT", "XMR", "CAKE", "BNB", "MSTRX", "CRCLX", "DOGE", "GLDX", "XAU", "ZEC"]
B2S = {b: f"{b}/USD:USD" for b in BAZE}
RX, KEYS = build_ticker_regex(B2S)

# titluri și rezumate reale, citite pe 7–8.12.2026 (CoinGape, crypto.news, CryptoDaily, Crypto Briefing)
CAZURI = [
    ("Ripple Price Prediction: Can XRP Reclaim $1 as Whale Inflows Hit Yearly Lows?",
     "Ripple Price action steadied on Monday, December 7, with XRP trading at $0.7908 after a weekend dip below $0.70. "
     "Bitcoin price traded near $47,200, and Ether hovered at around $1,457.", {"XRP"}),
    ("Can Solana reclaim $65 after bouncing from $52?",
     "Solana rebounded to around $61 on Dec. 7. Binance’s SOL/USDT daily chart on TradingView showed the token "
     "reaching $62.97 on Monday", {"SOL"}),
    ("Nestlé investigates after $80M crypto ransom claim",
     "Nestlé has opened a cybersecurity investigation after a group calling itself Emperador claimed it had stolen "
     "company data and demanded $80 million in Bitcoin or Monero.", set()),
    ("DOGE Rises to $0.05 as Dip Buyers Return After Bitcoin's Drop Below $42,000",
     "Dogecoin led the weekend crypto rebound to five cents as short sellers were squeezed. Resistance at $0.055 now "
     "decides whether the bounce can last past the Fed.", {"DOGE", "BTC"}),  # fără MACRO din „the Fed” din rezumat
    ("White Circle confirms $11M seed round; $60M Series A claims unverified",
     "White Circle's unverified Series A highlights the growing investor interest and potential valuation inflation "
     "in the AI governance sector.", set()),  # firma White Circle nu e Circle (CRCLX)
]


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def baze(titlu, rezumat):
    return {s.split("/")[0] for s in tag_symbols(titlu, B2S, RX, KEYS, context=f"{titlu} {rezumat}")}


def test_numai_din_titlu():
    for t, r, astept in CAZURI:
        got = baze(t, r)
        assert got == astept, (t, got)
    ok("BTC/ETH din recapitulări, „SOL/USDT”, „Bitcoin sau Monero”, „the Fed”, „White Circle” nu mai leagă piețe")


def test_rezumatul_confirma_contextul():
    # firma Strategy: „Strategy” cu majusculă + context bitcoin din rezumat (titlul nu spune „bitcoin”)
    t = "Strategy and BitMine buy as crypto paper losses near $36B"
    r = ("Strategy and BitMine have racked up nearly $36 billion in estimated unrealized crypto losses, even as a "
         "smaller Bitcoin treasury sold coins to repay a loan.")
    assert baze(t, r) == {"MSTRX"}, baze(t, r)
    assert "MSTRX" not in baze(t, "Two companies added to their holdings."), "fără context bitcoin nu e firma"
    # tickerul ambiguu CAKE cere context crypto; contextul poate veni din rezumat
    assert baze("CAKE jumps 20% after buyback", "The PancakeSwap token rose after the team announced a burn.") == {"CAKE"}
    assert baze("CAKE jumps 20% after buyback", "The bakery company beat analyst estimates.") == set()
    ok("rezumatul confirmă contextul (Strategy + bitcoin, CAKE + token), fără să adauge piețe")


def test_ingest_si_jurnal():
    st = Store(Path(TMP) / "m05.db")
    nb = NewsBrain(st, lambda: {})
    nb.set_markets([{"base": b, "symbol": s} for b, s in B2S.items()])
    now = int(time.time() * 1000)
    items = [{"title": t, "summary": r, "source": "CoinGape", "url": f"u{i}", "ts": now - 60_000, "sentiment": None}
             for i, (t, r, _) in enumerate(CAZURI)]
    nb.ingest(items, live=True, jurnal=True)
    s = dict(st.query("SELECT title, symbols FROM news"))
    t0 = CAZURI[0][0]
    assert s[t0] == "XRP/USD:USD", s[t0]
    assert CAZURI[2][0] not in s, "știrea fără piață în titlu nu intră în `news`"
    v = {t: (sy, lg, rz) for t, sy, lg, rz in st.query("SELECT titlu, simboluri, legata, rezumat FROM stiri_vazute")}
    assert v[CAZURI[2][0]][:2] == ("", 0) and "Monero" in v[CAZURI[2][0]][2], v[CAZURI[2][0]]
    assert v[t0][0] == "XRP/USD:USD" and v[t0][1] == 1, v[t0]
    ok("în `news` și `stiri_vazute` intră numai piețele din titlu; rezumatul se păstrează pentru verificare")


if __name__ == "__main__":
    print("[ȘTIRI] 05 — legarea numai din titlu, rezumatul ca context")
    test_numai_din_titlu()
    test_rezumatul_confirma_contextul()
    test_ingest_si_jurnal()
    print(f"OK: {len(PASSED)} verificări")
