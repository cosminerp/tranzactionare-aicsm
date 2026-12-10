import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[LAB] 14 — prima măsurătoare a protocolului: oportunitățile pereche (PROTOCOL D, „Citirea rezultatului”).

Fiecare intrare a unui braț (piață, latură, bara deciziei) primește geamănul ei din scenariile M3 (`lab_scenarii`: pe
mijloc, după costuri, la orizontul brațului) și se compară cu aleatorul de pe ACEEAȘI bară, din universul brațului
(`lab_univers`, scris de laborator la fiecare bară). Verifică:
  - orizontul și universul fiecărui braț (1 h / 6 h / 24 h; lichid / d2 / 1m);
  - selecția și „față de aleator” calculate exact, eroarea standard grupată pe bară, percentila;
  - o intrare fără scenariu maturat (viitorul) e „în așteptare”, nu intră în cifre;
  - universul înregistrat schimbă baza; fără el, universul aproximat (spread < 1%) e marcat;
  - în laborator: universurile se scriu la fiecare bară, iar raportul ajunge în clasament și în validare.
Pe codul vechi pică: modulul `validare_oportunitati` și tabelul `lab_univers` nu există.
Rulează: python tests/test_lab_14.py"""
import json
import math
import os
import sys
import tempfile

import numpy as np
import pandas as pd

TMP = tempfile.mkdtemp(prefix="pariuai_lab14_")
os.environ["PARIUAI_DATA"] = TMP
RAD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAD)

from pariuai import laborator as labmod  # noqa: E402
from pariuai import validare_oportunitati as vo  # noqa: E402
from pariuai.laborator import EXPERIMENTE, Laborator  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
BTC = "BTC/USD:USD"
A = [f"A{i:02d}/USD:USD" for i in range(14)]
T = int(pd.Timestamp("2026-12-01 01:00", tz="UTC").timestamp() * 1000)
M = [f"M{i}" for i in range(10)]


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _scen(bare=5, h=6, sp=None):
    """10 piețe × `bare` bare: LONG net = 10·i − 60 + 5·bara (pb), SHORT = −LONG − 40 (costul dus-întors)."""
    rows = []
    for b in range(bare):
        for i, s in enumerate(M):
            nl = 10.0 * i - 60.0 + 5.0 * b
            rows.append((T + b * H, s, h, (sp or {}).get(s, 0.001), nl, -nl - 40.0))
    return pd.DataFrame(rows, columns=["ts", "symbol", "h", "sp0", "net_long_pb", "net_short_pb"])


def test_orizont_si_univers():
    P = {sid: p for sid, _, p in EXPERIMENTE}
    asteptat = {"exp_m8_retea_minut": (1, "1m"), "exp_m8_aleator_1h": (1, "1m"), "exp_m8_b04_1h": (1, "1m"),
                "exp_m8_retea_ora": (6, "d2"), "exp_d2_b04_rez": (6, "d2"), "exp_d5_b07": (6, "d2"),
                "exp_d1_h_24": (24, "lichid"), "exp_d1_n_24": (24, "lichid"), "exp_d1_control": (6, "lichid"),
                "exp_u3_top2": (6, "lichid"), "exp_u3_aleator2": (6, "lichid")}
    for sid, (h, u) in asteptat.items():
        assert (vo.orizont_brat(P[sid]), vo.univers_brat(P[sid])) == (h, u), (sid, vo.orizont_brat(P[sid]))
    assert (vo.orizont_brat({}), vo.univers_brat({})) == (6, "lichid")  # producția și variantele de parametri
    ok("orizontul și universul: M8 la 1 h pe „1m”, coșurile relative 6 h pe „d2”, D1 24 h, restul 6 h pe „lichid”")


def test_masoara_exact():
    sc = _scen()
    # „bun”: cel mai bun LONG la fiecare bară (M9); „rau”: cel mai slab SHORT ales greșit (M9 SHORT); plus o intrare
    # la o bară fără scenariu (viitorul: cotația de la ts + h n-a sosit) → în așteptare
    intr = pd.DataFrame([("bun", "M9", 1, T + b * H) for b in range(5)] + [("bun", "M9", 1, T + 9 * H)]
                        + [("rau", "M9", -1, T + b * H) for b in range(5)]
                        + [("amestec", M[(3 * b) % 10], 1 if b % 2 else -1, T + b * H) for b in range(5)],
                        columns=["strategie", "symbol", "side", "t0"])
    ore = {"bun": 6, "rau": 6, "amestec": 6}
    r = vo.masoara(intr, sc, {}, ore, {k: "lichid" for k in ore}, replici=500)
    b = r["bun"]
    assert b["intrari"] == 6 and b["maturate"] == 5 and b["in_asteptare"] == 1, b
    # LONG M9 = 30 + 5b; media LONG a universului = −15 + 5b → selecția = +45 pe fiecare bară; SE 0 (constantă)
    assert abs(b["selectie_pb"] - 45.0) < 1e-6 and b["selectie_se"] == 0.0, b
    # media ambelor laturi = (nl + ns)/2 = −20 → față de aleator = 30 + 5b + 20 → medie 60
    assert abs(b["fata_aleator_pb"] - 60.0) < 1e-6, b
    assert b["percentila_aleator"] == 100.0 and b["long"]["n"] == 5 and "short" not in b, b
    w = r["rau"]  # SHORT pe cea mai bună piață LONG: SHORT M9 = −70 − 5b; media SHORT = −25 − 5b → selecția −45
    assert abs(w["selectie_pb"] + 45.0) < 1e-6 and w["percentila_aleator"] == 0.0 and w["short"]["n"] == 5, w
    # eroarea standard grupată pe bară, refăcută de mână pe brațul „amestec”
    a = r["amestec"]
    x = []
    for bb in range(5):
        s, side = M[(3 * bb) % 10], (1 if bb % 2 else -1)
        nl = 10.0 * M.index(s) - 60.0 + 5.0 * bb
        g = nl if side > 0 else -nl - 40.0
        x.append(g - (-15.0 + 5.0 * bb if side > 0 else -25.0 - 5.0 * bb))
    x = np.array(x)
    se = math.sqrt(((x - x.mean()) ** 2).sum() * 5 / 4) / 5
    assert abs(a["selectie_pb"] - round(x.mean(), 1)) < 0.051 and abs(a["selectie_se"] - round(se, 1)) < 0.051, (a, se)
    assert vo.se_grupat([1.0, 3.0, 5.0, 7.0], [0, 0, 1, 1]) == vo.se_grupat([1.0, 3.0, 5.0, 7.0], [5, 5, 9, 9])
    assert a["intrari_pt_verdict"] >= 1 and a["zile_pt_verdict"] is not None, a
    ok(f"selecția exactă (+45 / −45 pb), față de aleator +60, percentila 100 / 0, SE grupată pe bară "
       f"{a['selectie_se']} = de mână, 1 intrare din viitor „în așteptare”")


def test_universul_inregistrat():
    sc = _scen(bare=2, sp={"M0": 0.02})  # M0: spread 2% → nu e în universul aproximat
    intr = pd.DataFrame([("x", "M5", 1, T), ("x", "M5", 1, T + H)], columns=["strategie", "symbol", "side", "t0"])
    aprox = vo.masoara(intr, sc, {}, {"x": 6}, {"x": "lichid"})["x"]
    # fără M0: media LONG a celor 9 = (10·45/9·... ) → calculată direct
    base0 = np.mean([10.0 * i - 60.0 for i in range(1, 10)])
    assert aprox["univers_aproximat"] == 2 and abs(aprox["selectie_pb"] - round(-10.0 - base0, 1)) < 0.051, aprox
    # universul înregistrat al barei T: doar M5..M9 (bara T + H rămâne aproximată)
    univ = {(T, "lichid"): {"M5", "M6", "M7", "M8", "M9"}}
    rec = vo.masoara(intr, sc, univ, {"x": 6}, {"x": "lichid"})["x"]
    sel_t = -10.0 - np.mean([10.0 * i - 60.0 for i in range(5, 10)])
    sel_t1 = (-10.0 + 5.0) - (base0 + 5.0)
    assert rec["univers_aproximat"] == 1 and abs(rec["selectie_pb"] - round((sel_t + sel_t1) / 2, 1)) < 0.051, rec
    ok(f"universul înregistrat schimbă baza (selecția {aprox['selectie_pb']} → {rec['selectie_pb']} pb); "
       f"fără el, universul aproximat e marcat ({aprox['univers_aproximat']} intrări)")


def _magazin(path, bare):
    st = Store(path)
    rows = []
    rng = np.random.default_rng(14)
    for i, s in enumerate(A + [BTC]):
        px = 60000.0 if s == BTC else 10.0 + i
        for k in range(-400, bare + 1):
            t = T + k * H
            px *= float(np.exp(0.0005 * rng.standard_normal()))
            rows.append((s, t, px, px * 1.0005, px * 0.9995, px, 1000.0))
    st.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)", rows)
    return st


def _decizie(b):
    rank = np.array([int(s[1:3]) if s != BTC else -50 for s in b["symbol"]], dtype=float)
    el = -30.0 + 2.0 * rank
    es = -60.0 - el / 4
    return pd.DataFrame({"symbol": b["symbol"].values, "ts": b["ts"].values, "c": b["c"].values, "vol24": 0.004,
                         "atr_pct": 0.02, "clasa": "crypto", "semnal": 0.05, "consens": 3,
                         "miscare_asteptata": 0.01, "semnal_rang": rank / 10.0, "e_long_pb": el, "e_short_pb": es,
                         "e_net_pb": el})


def test_in_laborator():
    st = _magazin(os.path.join(TMP, "lab.db"), 8)
    lab = Laborator(st)
    lab.file = lab.file.with_name("lab_14.json")
    s = {"prag_semnal": 0.35, "consens_min": 2, "cost_x": 2.0, "tinere_max_bare": 24, "stop_mult": 1.0,
         "urmarire_k": 1.5, "acoperire_btc": True, "risc_pe_tranzactie_pct": 1.0, "stop_zilnic_pct": 100.0,
         "stop_total_pct": 100.0, "levier_global": 3, "max_pozitii": 29}
    for k in range(0, 7):
        ts = T + k * H
        b = st.df("SELECT symbol, ts, o, h, l, c FROM candles WHERE ts=?", (ts,))
        tk = {x: {"mid": float(c), "last": float(c), "spread": 0.001, "vol24": 5e6, "funding": 0.0, "index": float(c)}
              for x, c in zip(b["symbol"], b["c"])}
        lab.step(b, _decizie(b), s, {x: 0.001 for x in tk}, {x: 1.0 for x in tk}, BTC, {}, None, tickers=tk)
    u = st.df("SELECT ts, univ, simboluri FROM lab_univers")
    lich = u[u["univ"] == "lichid"]
    assert len(lich) == 7 and set(json.loads(lich["simboluri"].iloc[0])) == set(A), u.head()
    assert BTC not in json.loads(lich["simboluri"].iloc[0])
    d2 = u[u["univ"] == "d2"]
    assert len(d2) >= 1 and set(json.loads(d2["simboluri"].iloc[0])) <= set(A), d2
    # scenariile maturate pentru intrările brațelor (ca M3, după ce cotația de la ts + 6 h a sosit)
    intr = vo.intrari(st, lab.state, 0)
    assert len(intr) > 0, "brațele trebuie să fi intrat"
    rows = [(T + kk * H, x, hh, 0.001, 10.0 * A.index(x) - 60.0, -(10.0 * A.index(x) - 60.0) - 40.0)
            for kk in range(0, 7) for x in A for hh in (1, 6, 24)]
    st.executemany("INSERT OR IGNORE INTO lab_scenarii (ts, symbol, h, sp0, net_long_pb, net_short_pb) "
                   "VALUES (?,?,?,?,?,?)", rows)
    ts = T + 7 * H
    b = st.df("SELECT symbol, ts, o, h, l, c FROM candles WHERE ts=?", (ts,))
    tk = {x: {"mid": float(c), "last": float(c), "spread": 0.001, "vol24": 5e6, "funding": 0.0, "index": float(c)}
          for x, c in zip(b["symbol"], b["c"])}
    lab.step(b, _decizie(b), s, {x: 0.001 for x in tk}, {x: 1.0 for x in tk}, BTC, {}, None, tickers=tk)
    opp = lab.validare_raport()["oportunitati"]
    assert opp["maturate"] > 0 and opp["brate_cu_date"] >= 1, {k: v for k, v in opp.items() if k != "brate"}
    rk = {x["id"]: x for x in lab.ranking(s)}
    cu = [x for x in rk.values() if (x.get("oportunitati") or {}).get("maturate")]
    assert cu, "clasamentul trebuie să poarte raportul oportunităților"
    x = cu[0]["oportunitati"]
    for k in ("pb_geaman", "selectie_pb", "selectie_se", "fata_aleator_pb", "univers", "h", "in_asteptare"):
        assert k in x, (k, x)
    # niciun braț nu și-a schimbat banii din cauza raportului (doar citire): numerarul e același la o nouă calculare
    cash = {k: (v or {}).get("cash") for k, v in lab.state.items() if isinstance(v, dict)}
    lab._opp = vo.raport(st, lab.state, {z["id"]: z["p"] for z in lab.strategies(s)}, ts + H)
    assert cash == {k: (v or {}).get("cash") for k, v in lab.state.items() if isinstance(v, dict)}
    ok(f"în laborator: universurile pe 8 bare (lichid {len(lich) + 1}, d2 {len(d2) + 1}), "
       f"{opp['maturate']} intrări maturate în {opp['brate_cu_date']} brațe, raportul în clasament și în validare")


if __name__ == "__main__":
    print("test_lab_14 — oportunitățile pereche (prima măsurătoare a protocolului)")
    for f in (test_orizont_si_univers, test_masoara_exact, test_universul_inregistrat, test_in_laborator):
        f()
    print(f"OK: {len(PASSED)}/4")
