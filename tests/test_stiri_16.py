import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[ȘTIRI] 16 — B15: reacția anormală după știre, față de controale fără știre (10.12.2026, rularea 20).
Pe copia de la 10:18 UTC, 14 zile: 1.720 de evenimente (1.361 de povești, 57 de piețe cu volum), 6.160 de controale
(aceeași piață, aceeași oră, ±1–7 zile, fără știre). În bara în care sosește știrea |z| > 2 la 11,0% (controale 7,3%),
în prima oră folosibilă 10,2% (6,5%), în orele 1–7 5,0% (5,8%). Tonul titlului nimerește sensul în 48,5–50,7%.
Înainte: aplicația nu măsura reacția după știre față de ore comparabile fără știre (reactions: r1/r24/r168 față de
lider, fără β, fără controale, fără 6 h).
Rulează: python tests/test_stiri_16.py"""
import os
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_stiri16_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import numpy as np  # noqa: E402

from pariuai import config  # noqa: E402,F401
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
T_END = 1_796_700_000_000 // H * H          # ultima bară (ora de deschidere)
N = 50 * 24                                 # 50 de zile de bare orare
TS = [T_END - (N - 1 - i) * H for i in range(N)]
PIETE = ["BTC/USD:USD", "AAA/USD:USD", "BBB/USD:USD", "SPYX/USD:USD", "TSLAX/USD:USD"]
NOW = T_END + H                             # ultima bară s-a închis
_NR = [0]


def ok(msg):
    PASSED.append(msg)
    print("  ✓", msg)


def _store(salt_aaa=0.05, k_ev=N - 120, alte=None):
    """AAA = 0,9·BTC + zgomot. La bara k_ev (știrea sosește în mijlocul barei k_ev − 1, deci b0 = TS[k_ev]),
    AAA sare cu `salt_aaa` în prima oră de după b0, iar BTC nu se mișcă."""
    rng = np.random.default_rng(11)
    _NR[0] += 1
    st = Store(Path(TMP) / f"m{_NR[0]}.db")
    r = {s: rng.normal(0, 0.004, N) for s in PIETE}
    r["AAA/USD:USD"] = 0.9 * r["BTC/USD:USD"] + rng.normal(0, 0.003, N)
    r["TSLAX/USD:USD"] = 1.2 * r["SPYX/USD:USD"] + rng.normal(0, 0.004, N)
    # randamentul de pe poziția i = log(c[i] / c[i-1]) = bara care se deschide la TS[i]: (TS[i], TS[i] + 1 h]
    r["BTC/USD:USD"][k_ev] = 0.0
    r["AAA/USD:USD"][k_ev] = salt_aaa
    rows = []
    for s in PIETE:
        c = 100 * np.exp(np.cumsum(r[s]))
        rows += [(s, TS[i], c[i], c[i], c[i], c[i], 1.0) for i in range(N)]
    st.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", rows)
    k = [0]

    def stire(ts, titlu, simboluri, cat="listare"):
        k[0] += 1
        st.execute("INSERT INTO news VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                   (f"n{k[0]}", ts, titlu, "Test", "", simboluri, 0.0, cat, 0.3, ts, ts))
    # știrea sosește la jumătatea barei care se deschide la TS[k_ev − 1]: b0 = TS[k_ev]
    stire(TS[k_ev] - H // 2, "AAA token surges after Binance listing approval", "AAA/USD:USD")
    # aceeași poveste, altă sursă, 20 de minute mai târziu: nu e un eveniment nou
    stire(TS[k_ev] - H // 2 + 20 * 60_000, "AAA surges after Binance listing approval, traders cheer", "AAA/USD:USD")
    for ts, t, s in (alte or []):
        stire(ts, t, s, "altele")
    return st, k_ev


def test_ferestre_si_fara_viitor():
    from pariuai import stiri_eveniment as se
    st, k = _store()
    m = se.masura(st, NOW, zile=10, vol_min=0)
    E, C = m["E"], m["C"]
    e = E[E["simbol"] == "AAA/USD:USD"]
    assert len(e) == 1, len(e)                       # povestea cu 2 articole = un eveniment
    e = e.iloc[0]
    assert e["b0"] == TS[k], (e["b0"], TS[k])        # prima limită de bară după sosire
    assert abs(e["h1"] - 0.05) < 1e-9, e["h1"]       # BTC plat în ora aceea: CAR = saltul AAA
    assert e["z_h1"] > 5 and abs(e["z_inainte"]) < 4 and abs(e["z_sosire"]) < 4, (e["z_h1"], e["z_inainte"])
    assert 0.7 < e["beta"] < 1.1, e["beta"]
    # h0_6 include ora 1, h1_7 nu
    assert abs(e["h0_6"] - e["h1"] - (e["h1_7"] - _ora(st, k + 6))) < 1e-9
    # fără informații din viitor: β și σ nu se schimbă dacă știrea și orele de după ea arată altfel
    st2, _ = _store(salt_aaa=0.30)
    e2 = se.masura(st2, NOW, zile=10, vol_min=0)["E"]
    e2 = e2[e2["simbol"] == "AAA/USD:USD"].iloc[0]
    assert abs(e2["beta"] - e["beta"]) < 1e-12 and abs(e2["sd"] - e["sd"]) < 1e-12
    assert abs(e2["h1"] - 0.30) < 1e-9
    # controale: aceeași piață, aceeași oră, 1–7 zile înainte și după (numai cele încheiate), fără știre în
    # (b − 12 h, b + 7 h]; știrea e la 5 zile de sfârșit: 7 controale înainte, 4 după
    c = C[C["id"] == e["id"]]
    assert len(c) == 11 and all((e["b0"] - c["b0"]) % (24 * H) == 0), len(c)
    assert (c["b0"] < e["b0"]).sum() == 7 and (c["b0"] > e["b0"]).sum() == 4
    assert (c["b0"] + 7 * H <= NOW).all()
    assert c["z_h1"].abs().max() < 5
    ok(f"ferestrele CAR pe b0 (prima bară după sosire), β {e['beta']:.2f} și σ numai din trecut; z_h1 {e['z_h1']:.1f}; "
       f"{len(c)} controale")


def _ora(st, i):
    """Partea anormală a orei TS[i] → TS[i] + 1 h pentru AAA, cu β-ul evenimentului (ajutor de test)."""
    from pariuai import stiri_eveniment as se
    m = se.masura(st, NOW, zile=10, vol_min=0)
    e = m["E"][m["E"]["simbol"] == "AAA/USD:USD"].iloc[0]
    cd = st.df("SELECT symbol, ts, c FROM candles")
    P = cd.pivot_table(index="ts", columns="symbol", values="c")
    ra = np.log(P["AAA/USD:USD"]).diff()   # pe ora de deschidere TS[i]: ora (TS[i], TS[i] + 1 h]
    rb = np.log(P["BTC/USD:USD"]).diff()
    return float(ra.loc[TS[i]] - e["beta"] * rb.loc[TS[i]])


def test_controale_cu_stire_excluse_si_nematurizate():
    from pariuai import stiri_eveniment as se
    k = N - 120
    # o știre AAA cu 3 zile înainte, la aceeași oră: controlul de acum 3 zile iese (și cele cu știre în −12 h)
    alte = [(TS[k] - 3 * 24 * H - H // 2, "AAA developer update", "AAA/USD:USD"),
            # o știre de acum 3 ore: reacția de 7 h nu e încă cunoscută → nu intră
            (NOW - 3 * H, "BBB mainnet launch goes live", "BBB/USD:USD"),
            (TS[k] - H // 2, "Fed holds rates", "MACRO")]
    st, _ = _store(alte=alte)
    m = se.masura(st, NOW, zile=10, vol_min=0)
    E, C = m["E"], m["C"]
    assert "BBB/USD:USD" not in set(E["simbol"]), "evenimentul nematurizat a intrat"
    assert "MACRO" not in set(E["simbol"])
    ev = E[(E["simbol"] == "AAA/USD:USD") & (E["b0"] == TS[k])].iloc[0]
    c = C[C["id"] == ev["id"]]
    assert (TS[k] - 3 * 24 * H) not in set(c["b0"]), "control cu știre"
    assert (TS[k] - 2 * 24 * H) in set(c["b0"]) and (TS[k] - 4 * 24 * H) in set(c["b0"])
    ok(f"controalele cu știre a pieței în (b − 12 h, b + 7 h] sunt excluse ({len(c)} rămase); MACRO și "
       f"evenimentele cu reacția încă necunoscută nu intră")


def test_rezumat_si_ton():
    from pariuai import stiri_eveniment as se
    st, k = _store()
    R = se.raport(st, NOW, zile=10, vol_min=0, cache=False)
    rz = R["rezumat"]
    assert rz["evenimente"] >= 1 and rz["controale"] >= 10
    assert rz["peste2_ev_ctl_pct"]["live"]["n"] == 1 and rz["peste2_ev_ctl_pct"]["live"]["h1"][0] == 100.0
    assert rz["dupa_liniste"]["n"] == 1 and rz["dupa_liniste"]["h1"][0] == 100.0
    f = rz["ferestre"]["h1"]
    assert f["z_abs_ev"] > f["z_abs_ctl"] and f["peste2_ev_pct"] == 100.0
    assert f["ton_n"] == 1 and f["ton_acord_pct"] == 100.0             # „surges” = ton pozitiv, piața a urcat
    assert f["pe_sensul_tonului_pb"]["medie"] > 400
    assert R["ultimele"][0]["simbol"] == "AAA/USD:USD" and R["ultimele"][0]["h1_pb"] == 500.0
    cat = rz["pe_categorie"][0]
    assert cat["categorie"] == "listare" and cat["descriptiv"] is True
    # memoria fără lumânări sau fără știri nu ridică excepții
    gol = Store(Path(TMP) / "gol.db")
    assert se.raport(gol, NOW, cache=False)["rezumat"] == {"evenimente": 0}
    ok("rezumatul: |z| eveniment > control, tonul pe sensul reacției, categoria descriptivă sub 30 de cazuri; "
       "memoria goală nu ridică excepții")


def test_api():
    from pariuai import web
    st, _ = _store()

    class E:
        store = st

        @staticmethod
        def classes():
            return {}
    app = web.create_app(E())
    assert "/api/evenimente" in [getattr(r, "path", "") for r in app.routes]
    ok("/api/evenimente (numai citire, cache 10 min)")


if __name__ == "__main__":
    print("[ȘTIRI] 16 — B15: reacția anormală după știre, față de controale")
    for fn in (test_ferestre_si_fara_viitor, test_controale_cu_stire_excluse_si_nematurizate, test_rezumat_si_ton,
               test_api):
        fn()
    print(f"OK: {len(PASSED)} verificări")
