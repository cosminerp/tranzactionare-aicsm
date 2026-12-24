import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[ȘTIRI] 38 — tonul titlului (umbra): inflație, fluxuri ETF, praguri, negații, tema cuantică
(24.12.2026, din 280 de titluri etichetate orb de un model Claude). Rulează: python tests/test_stiri_38.py"""
import os
import sys
import tempfile
from pathlib import Path

os.environ["PARIUAI_DATA"] = tempfile.mkdtemp(prefix="pariuai_stiri38_")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pariuai.news import TON_DIN_TITLU, lexicon_sentiment  # noqa: E402
from pariuai.stiri_ton import ton  # noqa: E402

TITLURI = [  # propoziții scrise pentru test, nu titlurile din lotul B
    (-1, "Euro zone inflation accelerates to 3.1%"), (+1, "US inflation cools to 2.2% in November"),
    (-1, "Bond yields climb as traders wait for auction"), (-1, "Stronger dollar weighs on bitcoin"),
    (-1, "Bitcoin ETF inflows fade in December"), (+1, "Bitcoin ETF outflows slow"),
    (0, "What changed three months after record high"), (-1, "Solana hits one-year low"),
    (+1, "Regulator lifts ban on crypto funds"), (-1, "Retailer scraps bitcoin plan"),
    (0, "A guide to the quantum threat for wallets"), (+1, "Network sets quantum-resistant upgrade for 2027"),
    (-1, "Senate backs chip export controls"), (+1, "Broker reiterates Buy rating on chipmaker"),
    (+1, "Rate hike pause expected in January"), (-1, "Exchange hack drains $20M"), (+1, "Bitcoin rallies to record high"),
]


def test_ton():
    for s, t in TITLURI:
        v = ton(t)
        assert (v > 0) - (v < 0) == s, (s, v, t)
    print(f"  ✔ {len(TITLURI)} fraze: inflație, fluxuri, praguri, negații, tema cuantică")


def test_vocea_neschimbata():
    assert TON_DIN_TITLU is False
    assert lexicon_sentiment("Euro zone inflation accelerates to 3.1%") == 0.0
    assert lexicon_sentiment("Bitcoin ETF outflows slow") == -1.0
    print("  ✔ vocea știri rămâne pe tonul vechi (lexicon_sentiment neschimbat)")


if __name__ == "__main__":
    F = [test_ton, test_vocea_neschimbata]
    for f in F:
        f()
    print(f"OK: {len(F)} verificări")
