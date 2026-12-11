import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[LAB] 22 — intrarea de învățare (U1): brațul A „latura flexibilă”, brațul B „prelungire top-5” și controlul lor,
pornite odată (propunerea [AI] 10.12 16:57; CERCETARE.md, rularea 33).

  - înregistrarea: trei brațe U3 cu aceiași parametri înghețați, pe fluxul producției (U1), diferă doar regula;
  - A: primul loc E_net pe latura cerută e ocupat, iar primul loc pe cealaltă latură e liber → intră pe cealaltă latură;
    când diferența LONG − SHORT ar ieși din ±2, nu schimbă (și notează de ce); controlul ia locul 2 pe latura cerută;
  - B: la 6 h, intrarea de învățare rămâne încă 6 h cât piața e în top-5 E_net pe latura ei; iese la prima expirare
    în afara top-5 sau la ținerea maximă (24 h); controlul iese la 6 h;
  - raportul: pe braț, față de control (Δ pb, t, percentila), schimbările și prelungirile cu rezultatul lor; în
    `validare_raport()["invatare"]` și în clasament.
Pe codul vechi pică: modulul `experiment_invatare` și brațele nu există.
Rulează: python tests/test_lab_22.py"""
import json
import os
import sys
import tempfile

import numpy as np
import pandas as pd

TMP = tempfile.mkdtemp(prefix="pariuai_lab22_")
os.environ["PARIUAI_DATA"] = TMP
RAD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAD)

from pariuai import config  # noqa: E402
from pariuai import experiment_invatare as EI  # noqa: E402
from pariuai import laborator as labmod  # noqa: E402
from pariuai.laborator import Laborator  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
BTC = "BTC/USD:USD"
A = [f"A{i:02d}/USD:USD" for i in range(12)]
T = int(pd.Timestamp("2026-12-01 01:00", tz="UTC").timestamp() * 1000)
CTL, FLEX, PREL = EI.CONTROL, EI.FLEX, EI.PREL


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _magazin(path, bare):
    st = Store(path)
    rows = []
    rng = np.random.default_rng(22)
    for i, s in enumerate(A + [BTC]):
        px = 60000.0 if s == BTC else 10.0 + i
        for k in range(-400, bare + 1):
            t = T + k * H
            px *= float(np.exp(0.0005 * rng.standard_normal()))
            rows.append((s, t, px, px * 1.0005, px * 0.9995, px, 1000.0))
    st.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)", rows)
    return st


def _decizie(b, el_map=None, es_map=None):
    """E_net LONG: A11 > A10 > … > A00; SHORT: invers (A00 primul). Semnalul 0,05: nimic peste prag → U1."""
    rank = np.array([int(s[1:3]) if s != BTC else -50 for s in b["symbol"]], dtype=float)
    el = -30.0 + 2.0 * rank
    es = -60.0 - el / 4
    el = np.array([(el_map or {}).get(s, v) for s, v in zip(b["symbol"], el)], dtype=float)
    es = np.array([(es_map or {}).get(s, v) for s, v in zip(b["symbol"], es)], dtype=float)
    return pd.DataFrame({"symbol": b["symbol"].values, "ts": b["ts"].values, "c": b["c"].values, "vol24": 0.004,
                         "atr_pct": 0.02, "clasa": "crypto", "semnal": 0.05, "consens": 3,
                         "miscare_asteptata": 0.01, "semnal_rang": 0.0, "e_long_pb": el, "e_short_pb": es,
                         "e_net_pb": el})


def _pas(lab, st, k, s, el=None, es=None):
    ts = T + k * H
    b = st.df("SELECT symbol, ts, o, h, l, c FROM candles WHERE ts=?", (ts,))
    tk = {x: {"mid": float(c), "last": float(c), "spread": 0.001, "vol24": 5e6, "funding": 0.0, "index": float(c)}
          for x, c in zip(b["symbol"], b["c"])}
    lab.step(b, _decizie(b, el, es), s, {x: v["spread"] for x, v in tk.items()}, {x: 1.0 for x in b["symbol"]}, BTC,
             {}, None, tickers=tk)


def _lab(nume, bare):
    st = _magazin(os.path.join(TMP, f"{nume}.db"), bare)
    lab = Laborator(st)
    lab.file = lab.file.with_name(f"lab_{nume}.json")
    return lab, st


def _intrari(lab, sid):
    return [(int((x[0] - T) // H), int(x[1])) for x in lab.state[sid].get("u3_intrari") or []]


def test_inregistrarea():
    lab, st = _lab("r", 2)
    s = config.load()
    lab.ensure_experiments(s)
    rows = {r[0]: (r[1], json.loads(r[2])) for r in st.query("SELECT id, sursa, params FROM lab_strategii")}
    assert all(b in rows for b in EI.BRATE), sorted(rows)
    assert len(labmod.EXPERIMENTE) == 33
    p = {b: dict(rows[b][1]) for b in EI.BRATE}
    reg = {b: p[b].pop("inv_regula") for b in EI.BRATE}
    assert reg == {CTL: "control", FLEX: "flex", PREL: "prel"}, reg
    assert p[CTL] == p[FLEX] == p[PREL] and p[CTL]["tinere"] == int(s.get("tinere_max_bare", 24)), p
    assert all(rows[b][0] == "experiment U3" and labmod._cu_u1(rows[b][1]) for b in EI.BRATE)
    ok("3 brațe noi (control, A, B), pornite odată, în grupul U3: aceiași parametri înghețați ai producției, pe U1; "
       "diferă doar regula intrării de învățare")


def test_latura_flexibila():
    lab, st = _lab("f", 4)
    s = config.load()
    _pas(lab, st, 0, s)                                         # LONG A11 peste tot (cea mai bună E_net)
    _pas(lab, st, 1, s, el={A[9]: 40.0}, es={A[11]: 50.0})    # cerut SHORT: primul loc SHORT = A11 (ocupat)
    _pas(lab, st, 2, s, el={A[8]: 45.0}, es={A[11]: 50.0})    # A ar ajunge la 3 LONG / 0 SHORT → nu schimbă
    S = lab.state
    assert _intrari(lab, CTL) == [(0, 1), (1, -1), (2, 1)], _intrari(lab, CTL)
    assert _intrari(lab, PREL) == _intrari(lab, CTL)
    assert _intrari(lab, FLEX) == [(0, 1), (1, 1), (2, -1)], _intrari(lab, FLEX)
    side = {b: {x: p["side"] for x, p in S[b]["pos"].items()} for b in (CTL, FLEX)}
    assert side[CTL] == {A[11]: 1, A[0]: -1, A[8]: 1}, side[CTL]        # control: locul 2 pe latura cerută
    assert side[FLEX] == {A[11]: 1, A[9]: 1, A[0]: -1}, side[FLEX]      # A: primul loc pe cealaltă latură
    assert S[FLEX]["inv_flex_n"] == 1 and S[FLEX]["inv_flex"] == [[T + H, A[9], 1]], S[FLEX].get("inv_flex")
    assert S[FLEX]["inv_flex_nu"] == {"echilibrul LONG/SHORT ar ieși din ±2": 1}, S[FLEX]["inv_flex_nu"]
    assert not S[CTL].get("inv_flex_n") and all(p.get("inv") for p in S[FLEX]["pos"].values())
    # regula pură, pe cazurile ei
    L = pd.DataFrame({"e_long_pb": [10.0, 5.0, 1.0], "e_short_pb": [1.0, 9.0, 3.0]}, index=["x", "y", "z"])
    assert EI.latura_flex(L, {"x"}, 1, 0, 0) == (-1, True, "schimbat")                 # LONG x ocupat, SHORT y liber
    assert EI.latura_flex(L, {"x", "y"}, 1, 0, 0)[:2] == (1, False)                    # ocupate pe ambele laturi
    assert EI.latura_flex(L, {"y"}, 1, 0, 0)[:2] == (1, False)                         # primul loc cerut e liber
    assert EI.latura_flex(L, {"x"}, 1, 0, 2)[:2] == (1, False)                         # 0 L / 3 S → în afara ±2
    assert EI.latura_flex(L, {"x"}, 1, 1, 2) == (-1, True, "schimbat")                 # 1 L / 3 S → ±2
    ok("A: primul loc pe latura cerută (SHORT) e ocupat, primul loc LONG e liber → intră LONG pe el (controlul ia "
       "locul 2 SHORT); dacă echilibrul LONG/SHORT ar ieși din ±2, nu schimbă și notează motivul; B intră ca controlul")


def test_prelungirea():
    lab, st = _lab("p", 28)
    s = config.load()
    for k in range(0, 27):
        es = {A[0]: -500.0} if k == 13 else None               # la a doua expirare, A00 iese din top-5 SHORT
        _pas(lab, st, k, s, es=es)
    tr = st.df("SELECT strategie, symbol, side, t0, t1, motiv FROM lab_tranzactii WHERE strategie IN (?,?,?)",
               EI.BRATE)
    def durata(b, sym, t0):
        g = tr[(tr["strategie"] == b) & (tr["symbol"] == sym) & (tr["t0"] == t0)]
        assert len(g) == 1, (b, sym, g)
        return int((g["t1"].iloc[0] - t0) // H), str(g["motiv"].iloc[0])
    assert durata(CTL, A[11], T) == (6, "timp") and durata(CTL, A[0], T + H) == (6, "timp")
    assert durata(PREL, A[11], T) == (24, "timp"), durata(PREL, A[11], T)        # mereu primul: 6 → 12 → 18 → 24
    assert durata(PREL, A[0], T + H) == (12, "timp"), durata(PREL, A[0], T + H)  # o prelungire, apoi afară din top-5
    S = lab.state[PREL]
    ev = {(int(t0), sym): n for t0, sym, n in S["inv_prel"]}
    assert ev[(T, A[11])] == 3 and ev[(T + H, A[0])] == 1, S["inv_prel"]
    assert int(S["inv_prel_n"]) >= 4 and not lab.state[CTL].get("inv_prel_n")
    g = tr[tr["strategie"] == CTL]
    assert len(g) >= 15 and ((g["t1"] - g["t0"]) == 6 * H).all(), g
    assert int(lab.state[FLEX]["u1_n"]) == int(lab.state[CTL]["u1_n"]) == 27  # o intrare pe bară în ambele
    ok("B: A11 (mereu primul LONG) rămâne 6 → 12 → 18 → 24 h și iese la ținerea maximă; A00 rămâne o dată, apoi iese "
       "la 12 h când nu mai e în top-5 SHORT; controlul iese mereu la 6 h")

    R = EI.raport(st, lab.state)
    assert set(R["brate"]) == set(EI.BRATE) and R["control"] == CTL, R
    c, p, f = R["brate"][CTL], R["brate"][PREL], R["brate"][FLEX]
    assert c["n"] == len(g) and c["pb"] is not None and c["long"]["n"] + c["short"]["n"] == c["n"], c
    assert p["prelungiri"]["pozitii"] >= 2 and p["prelungiri"]["prelungite"]["n"] >= 2, p["prelungiri"]
    assert p["prelungiri"]["total"] == int(S["inv_prel_n"]) and p["durata_h"] > c["durata_h"], (p, c)
    fc = p["fata_de_control"]
    assert fc["verdict"] == "insuficient" and fc["dif_pb"] is not None and "percentila" in fc, fc
    assert "schimbari" in f and f["schimbari"]["total"] == int(lab.state[FLEX].get("inv_flex_n", 0) or 0), f
    V = lab.validare_raport()
    assert set((V.get("invatare") or {}).get("brate") or {}) == set(EI.BRATE), V.get("invatare")
    rk = {r["id"]: r for r in lab.ranking(s)}
    assert all(rk[b].get("invatare", {}).get("regula") == EI.REGULA[b] for b in EI.BRATE)
    ok(f"raportul: control {c['n']} tranzacții (6 h), B {p['n']} ({p['prelungiri']['pozitii']} prelungite, "
       f"durata medie {p['durata_h']} h), Δ față de control și percentila; în validare și în clasament")


if __name__ == "__main__":
    print("[LAB] 22 — intrarea de învățare: A latura flexibilă, B prelungirea top-5, control pornit odată")
    for fn in (test_inregistrarea, test_latura_flexibila, test_prelungirea):
        fn()
    print(f"OK: {len(PASSED)} verificări")
