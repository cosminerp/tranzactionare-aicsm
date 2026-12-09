import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[ȘTIRI] 06 — aceeași poveste din mai multe surse contribuie o singură dată pe piață în vocea știri (8.12.2026).
În 24 h, „Tesla și SpaceX renunță la fuziune” a venit în 25 de articole din 9 surse; vocea știri le aduna pe toate.
Deduplicarea veche (Jaccard ≥ 0,85 pe titlul întreg) prindea 2,4% din articole; pe povești, 24% repetă o poveste.
Rulează: python tests/test_stiri_06.py"""
import os
import sys
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_stiri06_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import config  # noqa: E402,F401
from pariuai.news import NewsBrain  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
T0 = 1_796_000_000_000 - (1_796_000_000_000 % H)
TSLA = "TSLAX/USD:USD"


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def test_povesti():
    from pariuai.stiri_poveste import povesti
    # titluri reale din 7.12.2026 (CNBC, Investing.com, MarketWatch, CoinGape, crypto.news, CryptoDaily)
    art = [
        ("a", 0, "SpaceX and Tesla terminate merger talks after valuation clash", TSLA),
        ("b", 20, "Tesla, SpaceX end merger talks over valuation deadlock", TSLA),
        ("c", 90, "Tesla’s stock slides as SpaceX merger talks are called off", TSLA),
        ("d", 100, "Could Tesla’s robotaxis become a multibillion-dollar cash machine?", TSLA),
        ("e", 0, "Monero Price Prediction: $394 and $180 Could Decide XMR's Next Big Move", "XMR/USD:USD"),
        ("f", 600, "Monero Price Prediction: XMR Likely to Offer Another Selling Chance Toward $180", "XMR/USD:USD"),
        ("g", 1600, "Tesla, SpaceX call off merger talks over valuation deadlock", TSLA),  # 26 h după „c”: poveste nouă
        ("h", 30, "SpaceX and Tesla terminate merger talks after valuation clash", "BTC/USD:USD"),  # altă piață
    ]
    art.sort(key=lambda x: x[1])
    p = dict(zip([a[0] for a in art], povesti([a[0] for a in art], [T0 + a[1] * 60_000 for a in art],
                                              [a[2] for a in art], [a[3] for a in art])))
    assert p["b"] == "a" and p["c"] == "a", p
    assert p["d"] == "d", "altă știre despre Tesla nu e aceeași poveste"
    assert p["f"] == "f", "două „Price Prediction” diferite nu sunt aceeași poveste (cuvinte de șablon)"
    assert p["g"] == "g", "după 24 h fără articol, povestea se încheie"
    assert p["h"] == "h", "aceeași frază pe altă piață nu e aceeași poveste pe piața asta"
    ok("„terminate / end / called off merger talks” = o poveste; robotaxi, Monero, > 24 h, altă piață = povești diferite")


def _scor(nb, sym, t_bara, t_ultima=None):
    t_ultima = t_ultima or t_bara
    n = int((t_ultima - (t_bara - 5 * H)) // H) + 1
    grid = pd.DataFrame({"symbol": [sym] * n, "ts": [t_bara - 5 * H + k * H for k in range(n)]})
    f = nb.features(grid, {sym: "actiuni"}, H).set_index("ts")
    return float(f.loc[t_bara, "news_score"]), float(f.loc[t_bara, "news_count"])


def test_vocea_stiri_o_contributie_pe_poveste():
    st = Store(Path(TMP) / "m06.db")
    nb = NewsBrain(st, lambda: {})
    rows = []
    titluri = ["SpaceX and Tesla terminate merger talks after valuation clash",
               "Tesla, SpaceX end merger talks over valuation deadlock",
               "Tesla, SpaceX call off merger talks after valuation deadlock",
               "Tesla’s stock slides as SpaceX merger talks are called off"]
    for k, t in enumerate(titluri):  # aceeași poveste, 4 surse, în 40 de minute
        av = T0 + 5 * 60_000 + k * 10 * 60_000
        rows.append((f"id{k}", av, t, f"src{k}", "", TSLA, -1.0, "altele", 0.5, av, av))
    st.executemany("INSERT INTO news VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
    s4, c4 = _scor(nb, TSLA, T0 + 3 * H)
    st.execute("DELETE FROM news WHERE id != 'id0'")
    s1, c1 = _scor(nb, TSLA, T0 + 3 * H)
    assert abs(s1) > 0.1, s1
    assert abs(s4 - s1) < 1e-12 and abs(c4 - c1) < 1e-12, (s4, s1, c4, c1)  # codul vechi: s4 = 4 × s1
    # o poveste NOUĂ pe aceeași piață contează în continuare
    av = T0 + 50 * 60_000
    st.execute("INSERT INTO news VALUES (?,?,?,?,?,?,?,?,?,?,?)",
               ("id9", av, "Tesla robotaxi fleet expands to Austin and Phoenix", "x", "", TSLA, 1.0, "altele", 0.5, av, av))
    s2, c2 = _scor(nb, TSLA, T0 + 3 * H)
    assert c2 == c1 + 1 and abs(s2 - s1) > 0.1, (s2, s1, c2, c1)
    ok("4 articole din aceeași poveste dau același scor ca unul singur; o poveste nouă se adaugă")


def test_fara_viitor_si_masura():
    from pariuai.stiri_masura import masura
    st = Store(Path(TMP) / "m06b.db")
    nb = NewsBrain(st, lambda: {})
    t1 = T0 + 30 * 60_000
    st.execute("INSERT INTO news VALUES (?,?,?,?,?,?,?,?,?,?,?)",
               ("p1", t1, "Tesla, SpaceX end merger talks over valuation deadlock", "a", "", TSLA, -1.0, "altele", 0.5, t1, t1))
    s_inainte, _ = _scor(nb, TSLA, T0 + H, T0 + 7 * H)
    # un articol DE MAI TÂRZIU din aceeași poveste nu schimbă barele de dinainte de el
    t2 = T0 + 5 * H
    st.execute("INSERT INTO news VALUES (?,?,?,?,?,?,?,?,?,?,?)",
               ("p2", t2, "SpaceX and Tesla terminate merger talks after valuation clash", "b", "", TSLA, -1.0, "altele",
                0.5, t2, t2))
    s_dupa, _ = _scor(nb, TSLA, T0 + H, T0 + 7 * H)
    assert s_inainte == s_dupa and abs(s_inainte) > 0.1, (s_inainte, s_dupa)
    m = masura(st, T0 + 6 * H)
    assert m["stiri"] == 2 and m["povesti"] == 1 and m["repetari_pct"] == 50.0, m
    ok("povestea se hotărăște numai din articolele anterioare; măsurătoarea dă povești și repetări")


if __name__ == "__main__":
    print("[ȘTIRI] 06 — o contribuție pe poveste în vocea știri")
    test_povesti()
    test_vocea_stiri_o_contributie_pe_poveste()
    test_fara_viitor_si_masura()
    print(f"OK: {len(PASSED)} verificări")
