import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[ȘTIRI] 10 — U6 (P-URGENT): ce a mișcat piața (8.12.2026).
Pentru fiecare mișcare mare (|randament pe 6 h| > 2σ, σ din cele 30 de zile dinainte), ce o explică: piața comună
(liderul × β), o știre-eveniment înainte sau în timpul mișcării, doar comentarii, sau nimic (sursă lipsă).
Pe copia din 8.12 15:21 UTC, ultimele 72 h: 175 de mișcări (piețe cu volum ≥ 100k USD): 48% piața comună, 37% fără
nicio știre, 11% știre, 4% doar comentarii; înainte, aplicația nu explica nicio mișcare.
Rulează: python tests/test_stiri_10.py"""
import os
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_stiri10_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import numpy as np  # noqa: E402

from pariuai import config  # noqa: E402,F401
from pariuai import stiri_miscari as sm  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
T_END = 1_796_700_000_000 // H * H          # ultima bară (ora de deschidere)
N = 40 * 24                                 # 40 de zile de bare orare
TS = [T_END - (N - 1 - i) * H for i in range(N)]
PIETE = ["BTC/USD:USD", "AAA/USD:USD", "BBB/USD:USD", "CCC/USD:USD", "SPYX/USD:USD", "TSLAX/USD:USD"]


def ok(msg):
    PASSED.append(msg)
    print("  ✓", msg)


def _store():
    rng = np.random.default_rng(7)
    st = Store(Path(TMP) / f"m{len(PASSED)}.db")
    r = {s: rng.normal(0, 0.004, N) for s in PIETE}
    r["AAA/USD:USD"] = 0.9 * r["BTC/USD:USD"] + rng.normal(0, 0.003, N)
    r["BBB/USD:USD"] = 1.0 * r["BTC/USD:USD"] + rng.normal(0, 0.002, N)
    r["TSLAX/USD:USD"] = 1.2 * r["SPYX/USD:USD"] + rng.normal(0, 0.004, N)
    k1, k2, k3, k4 = N - 60, N - 40, N - 25, N - 12
    r["AAA/USD:USD"][k1:k1 + 3] += 0.05                  # 1) AAA urcă ~16% singură (știre-eveniment înainte)
    r["BTC/USD:USD"][k2:k2 + 3] -= 0.03                  # 2) BTC scade ~9%; BBB îl urmează (β ≈ 1)
    r["BBB/USD:USD"][k2:k2 + 3] -= 0.03
    r["TSLAX/USD:USD"][k3:k3 + 3] -= 0.04                # 3) TSLAX scade ~11%, numai comentarii înainte
    r["CCC/USD:USD"][k4:k4 + 3] += 0.04                  # 4) CCC urcă ~13%, nicio știre
    rows = []
    for s in PIETE:
        c = 100 * np.exp(np.cumsum(r[s]))
        rows += [(s, TS[i], c[i], c[i], c[i], c[i], 1.0) for i in range(N)]
    st.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", rows)

    def stire(i, ts, titlu, simboluri):
        st.execute("INSERT INTO news VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                   (f"n{i}", ts, titlu, "Test", "", simboluri, 0.0, "altele", 0.3, ts, ts))
    stire(1, TS[k1] - 2 * H, "AAA token listed on Binance with zero-fee trading pairs", "AAA/USD:USD")
    stire(2, TS[k3] - H, "3 Stocks to Watch This Week: Is Tesla a Buy?", "TSLAX/USD:USD")
    stire(3, TS[k3 + 2] + 30 * H, "Tesla ends merger talks", "TSLAX/USD:USD")  # mult după: nu explică mișcarea
    stire(4, TS[k2] + H, "Bitcoin slides as ETF outflows hit a record", "BTC/USD:USD")
    return st, dict(k1=k1, k2=k2, k3=k3, k4=k4)


def _raport(st, ore=72):
    return sm.raport(st, now_ms=T_END + H, ore=ore, cache=False)


def test_miscari_si_explicatii():
    st, k = _store()
    R = _raport(st)
    M = {}
    for m in R["miscari"]:
        M.setdefault(m["simbol"], []).append(m)
    for s in ("AAA/USD:USD", "BBB/USD:USD", "BTC/USD:USD", "TSLAX/USD:USD", "CCC/USD:USD"):
        assert s in M, (s, sorted(M))
    a = max(M["AAA/USD:USD"], key=lambda m: m["z"])
    assert a["sus"] and a["z"] > 2 and a["explicatie"] == "știre", a
    assert a["stiri"][0]["cand"] == "înainte" and a["stiri"][0]["tip"] == "eveniment", a["stiri"]
    assert a["proprie_pct"] > 10, a
    b = min(M["BBB/USD:USD"], key=lambda m: m["z"])
    assert not b["sus"] and b["explicatie"] == "piața comună", b
    assert b["lider"] == "BTC/USD:USD" and 0.7 < b["beta"] < 1.3 and b["comuna_pct"] < -5, b
    assert b["stiri_lider_n"] == 1 and b["stiri_lider"][0]["titlu"].startswith("Bitcoin slides"), b
    btc = min(M["BTC/USD:USD"], key=lambda m: m["z"])
    assert btc["explicatie"] == "știre" and btc["stiri"][0]["cand"] == "în timpul", btc
    t = min(M["TSLAX/USD:USD"], key=lambda m: m["z"])
    assert t["explicatie"] == "doar comentarii", t
    assert t["stiri"][0]["tip"] == "comentariu" and t["dupa_n"] == 0, t   # știrea de peste 30 h nu intră
    c = max(M["CCC/USD:USD"], key=lambda m: m["z"])
    assert c["explicatie"] == "fără știre" and c["stiri_n"] == 0, c
    Z = R["rezumat"]
    assert Z["miscari"] == len(R["miscari"]) and Z["sus"] + Z["jos"] == Z["miscari"], Z
    assert abs(sum(v["pct"] for v in Z["pe_explicatie"].values()) - 100) < 0.6, Z
    assert any(x["simbol"] == "CCC/USD:USD" for x in Z["fara_stire_pe_piata"]), Z
    assert Z["control"]["cu_stire_pct"] is not None, Z
    for m in R["miscari"]:   # aceeași unitate (% simplu): (1 + mișcare) = (1 + comună) × (1 + proprie)
        if m["lider"] != m["simbol"]:
            assert abs((1 + m["comuna_pct"] / 100) * (1 + m["proprie_pct"] / 100) - (1 + m["miscare_pct"] / 100)) < 1e-3, m
    ok(f"{Z['miscari']} mișcări: AAA = știre-eveniment înainte; BBB = piața comună (BTC × {b['beta']}); "
       "BTC = știre în timpul; TSLAX = doar comentarii; CCC = fără știre")


def test_suprapunerile_sunt_o_singura_miscare():
    st, k = _store()
    R = _raport(st)
    a = [m for m in R["miscari"] if m["simbol"] == "AAA/USD:USD" and m["sus"]]
    assert len(a) == 1, a  # ferestrele de 6 h care acoperă saltul AAA = o singură mișcare (vârful |z|)
    ok("ferestrele de 6 h suprapuse, pe aceeași piață și în același sens, dau o singură mișcare")


def test_fara_informatii_din_viitor():
    st, k = _store()
    # aceeași istorie, dar raportul cerut înainte de mișcarea CCC: nu o vede, iar σ-ul celorlalte nu se schimbă
    R1 = _raport(st)
    R0 = sm.raport(st, now_ms=TS[k["k4"]], ore=72, cache=False)
    assert not any(m["simbol"] == "CCC/USD:USD" and m["sus"] and m["sfarsit"] > TS[k["k4"]] for m in R0["miscari"])
    a1 = {(m["simbol"], m["sfarsit"]): m["sigma_pct"] for m in R1["miscari"]}
    a0 = {(m["simbol"], m["sfarsit"]): m["sigma_pct"] for m in R0["miscari"]}
    comune = set(a1) & set(a0)
    assert comune and all(a1[x] == a0[x] for x in comune), (a1, a0)
    # o știre disponibilă după sfârșitul ferestrei nu e „înainte/în timpul”
    for m in R1["miscari"]:
        for x in m["stiri"]:
            assert x["ts"] <= m["sfarsit"], (m["simbol"], x)
        for x in m["dupa"]:
            assert x["ts"] > m["sfarsit"], (m["simbol"], x)
    ok(f"σ și β numai din trecut ({len(comune)} mișcări identice cu raportul cerut mai devreme); știrile după ora lor")


def test_comentariu_sau_eveniment():
    com = ["3 Altcoins to Watch Following the Recent Market Turbulence: Analyst",
           "Could an AI Take Satoshi’s Bitcoin? Starknet Founder Says Yes, but There’s a Catch",
           "Pepe Price Prediction: PEPE Must Clear $0.0000041 to Extend Its 15% Rally",
           "Here's Why Tesla Stock Crashed Today",
           "Stock Market Today: Tech Futures Rebound Ahead Of Fed Meet; Tesla Extends Losses (Live Coverage)",
           "CZ Says Bitcoin Bottom Is “Close,” Citing Milder Bear Market",
           "Meta and 3 More Internet Stocks Set to Win the NextWave of AI"]
    ev = ["Tesla ends SpaceX merger talks after failing to agree on valuation",
          "Meta Platforms stock rating reiterated by Morgan Stanley on ad growth, Muse opportunity",
          "Aave reopens Ethereum borrowing with just 38,400 WETH standing between borrowers and sharply higher rates",
          "MST Finance Exploit Drains $2.6M From PancakeSwap Pool on BNB Chain",
          "Taiwan stocks slide as Nvidia reviews shipments, AI outlook weakens",
          "Bitcoin and Ethereum ETFs shed $845M as BlackRock leads withdrawals"]
    bad = [t for t in com if not sm.e_comentariu(t)] + [t for t in ev if sm.e_comentariu(t)]
    assert not bad, bad
    ok(f"{len(com)} comentarii (analize, liste, întrebări, rezumatul zilei, opinii) și {len(ev)} evenimente")


def test_api_si_panou():
    from pariuai import web
    st, _ = _store()

    class E:
        store = st

        @staticmethod
        def classes():
            return {}
    app = web.create_app(E())
    assert "/api/miscari" in [getattr(r, "path", "") for r in app.routes]
    h = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    assert "/api/miscari" in h and 'id="tMv"' in h and "loadMv()" in h
    ok("/api/miscari + secțiunea „Ce a mișcat piața” în panou")


if __name__ == "__main__":
    print("[ȘTIRI] 10 — U6: ce a mișcat piața")
    for f in (test_miscari_si_explicatii, test_suprapunerile_sunt_o_singura_miscare, test_fara_informatii_din_viitor,
              test_comentariu_sau_eveniment, test_api_si_panou):
        f()
    print(f"OK: {len(PASSED)} verificări")
