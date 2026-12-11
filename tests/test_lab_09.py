import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[LAB] 09 — U3 (P-URGENT, Cosmin 8.12): variantele live ale regulii de intrare, cu control de aceeași frecvență.

Brațe noi, fiecare cu cont propriu de 10.000 USD, pe fluxul producției (parametrii de azi înghețați, acoperire BTC,
același model de execuție, umbra la mijloc):
  - „Activitate minimă 5/zi”: regula producției; când nimic nu trece, cea mai bună E_net, LONG/SHORT alternat, pas 4 h;
  - „ca producția de acum” (U1): 8/zi, pas 3 h, 25% din risc;
  - „Prag 0,18 + ordine E_net”;
  - „Top 2/bară după E_net” (spread < 1%, volum ≥ 250k USD) și controlul aleator de aceeași frecvență (2/bară).
Intrările fără prag ies la stop sau după 6 h, nu la inversarea semnalului. Raportul „u3”: pb pe tranzacție, intrări/zi,
LONG/SHORT, percentila față de controlul aleator (independent de mărime).
Pe codul vechi pică: brațele U3 nu există (laboratorul doar așteaptă pragul 0,35, care nu mai e atins din 7.12).
Rulează: python tests/test_lab_09.py"""
import os
import sys
import tempfile

import numpy as np
import pandas as pd

TMP = tempfile.mkdtemp(prefix="pariuai_lab09_")
os.environ["PARIUAI_DATA"] = TMP
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pariuai import config  # noqa: E402
from pariuai import laborator as labmod  # noqa: E402
from pariuai.laborator import Laborator  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
BTC = "BTC/USD:USD"
A = [f"A{i:02d}/USD:USD" for i in range(14)]
T = int(pd.Timestamp("2026-12-01 01:00", tz="UTC").timestamp() * 1000)
ILICHID, MIC = A[12], A[13]  # cea mai bună E_net, dar spread 2%; a doua, dar volum 100k USD


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _magazin(path, bare):
    st = Store(path)
    rows = []
    rng = np.random.default_rng(9)
    for i, s in enumerate(A + [BTC]):
        px = 60000.0 if s == BTC else 10.0 + i
        for k in range(-30, bare + 1):
            t = T + k * H
            px *= float(np.exp(0.0005 * rng.standard_normal()))
            rows.append((s, t, px, px * 1.0005, px * 0.9995, px, 1000.0))
    st.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)", rows)
    return st


def _decizie(b, semnal=None):
    """E_net: A11 > A10 > ... > A00 (LONG); ILICHID și MIC au cea mai mare E_net, dar nu sunt lichide."""
    n = len(b)
    sem = np.full(n, 0.05) if semnal is None else np.array([semnal.get(s, 0.05) for s in b["symbol"]])
    rank = np.array([int(s[1:3]) if s != BTC else -50 for s in b["symbol"]], dtype=float)
    el = -30.0 + 2.0 * rank
    el = np.where(b["symbol"].isin([ILICHID]), 500.0, np.where(b["symbol"].isin([MIC]), 400.0, el))
    es = -60.0 - el / 4
    return pd.DataFrame({"symbol": b["symbol"].values, "ts": b["ts"].values, "c": b["c"].values, "vol24": 0.004,
                         "atr_pct": 0.02, "clasa": "crypto", "semnal": sem, "consens": 3,
                         "miscare_asteptata": 0.01, "semnal_rang": 0.0, "e_long_pb": el, "e_short_pb": es,
                         "e_net_pb": np.where(sem >= 0, el, es)})


def _cotatii(b):
    out = {}
    for s, c in zip(b["symbol"], b["c"]):
        out[s] = {"mid": float(c), "last": float(c), "spread": 0.02 if s == ILICHID else 0.001,
                  "vol24": 1e5 if s == MIC else 5e6, "funding": 0.0, "index": float(c)}
    return out


def _pas(lab, st, k, s, semnal=None):
    ts = T + k * H
    b = st.df("SELECT symbol, ts, o, h, l, c FROM candles WHERE ts=?", (ts,))
    tk = _cotatii(b)
    lab.step(b, _decizie(b, semnal), s, {x: v["spread"] for x, v in tk.items()}, {x: 1.0 for x in b["symbol"]}, BTC,
             {}, None, tickers=tk)
    return b


def _lab(nume, bare):
    st = _magazin(os.path.join(TMP, f"{nume}.db"), bare)
    lab = Laborator(st)
    lab.file = lab.file.with_name(f"lab_{nume}.json")
    return lab, st


def test_bratele_u3():
    lab, st = _lab("a", 40)
    s = config.load()
    _pas(lab, st, 0, s)
    # [LAB] rularea 24: brațele intrării de învățare (exp_u3_inv_*) au testul lor (test_lab_22)
    ex = {r[0]: (r[1], r[2]) for r in st.query("SELECT id, sursa, params FROM lab_strategii WHERE id LIKE 'exp_u3%' "
                                               "AND id NOT LIKE 'exp_u3_inv%'")}
    assert set(ex) == {"exp_u3_activ5", "exp_u3_u1", "exp_u3_prag018", "exp_u3_top2", "exp_u3_aleator2"}, ex
    assert all(v[0] == "experiment U3" for v in ex.values()), ex
    p = {k: __import__("json").loads(v[1]) for k, v in ex.items()}
    assert p["exp_u3_activ5"]["prag"] == 0.35 and p["exp_u3_prag018"]["prag"] == 0.18, p
    assert p["exp_u3_prag018"]["ordine"] == "e_net" and p["exp_u3_top2"]["tinere"] == 6, p
    assert all(p[k]["acoperire"] is True for k in p), p
    ok("5 brațe U3 pornite odată, cu parametrii producției înghețați (prag 0,35; prag 0,18 doar unde e varianta), acoperite")

    S = lab.state
    # [LAB] rularea 15: producția, controlul D1 și „Prag 0,18” fac acum intrarea de învățare a producției (U1): nimic peste
    # prag → LONG pe A11 (E_net maximă), fără prag, cu 25% din risc (test_lab_13 verifică U1 pe larg)
    for k in ("productie", "exp_d1_control", "exp_u3_prag018"):
        assert list(S[k]["pos"]) == [A[11]] and S[k]["pos"][A[11]]["inv"] and S[k]["pos"][A[11]]["side"] == 1, (k, S[k])
    top = list(S["exp_u3_top2"]["pos"])
    assert top == [A[11], A[10]], top
    assert all(S["exp_u3_top2"]["pos"][x]["side"] == 1 for x in top)
    al = list(S["exp_u3_aleator2"]["pos"])
    assert len(al) == 2 and not ({ILICHID, MIC, BTC} & set(al)), al
    ok(f"semnale slabe (0,05): producția și controlul D1 fac intrarea U1 (A11 LONG); Top 2 intră pe {[x[:3] for x in top]} "
       "(nu pe piața cu spread 2% și nici pe cea cu volum 100k); aleatorul intră pe 2 din aceleași piețe")

    a5 = S["exp_u3_activ5"]["pos"]
    u1 = S["exp_u3_u1"]["pos"]
    assert list(a5) == [A[11]] and a5[A[11]]["side"] == 1 and a5[A[11]]["inv"], a5
    r5, r1 = a5[A[11]]["risk"], u1[A[11]]["risk"]
    assert abs(r1 / r5 - 0.25) < 1e-9, (r5, r1)
    assert abs(top and S["exp_u3_top2"]["pos"][A[11]]["risk"] / r5 - 0.25) < 1e-9
    assert all("mij0" in x and x["mij0"] for x in list(a5.values()) + list(S["exp_u3_top2"]["pos"].values()))
    ok("activitatea minimă: o intrare pe E_net maximă (LONG A11); U1 cu 25% din risc, ca producția; toate în umbra la mijloc")

    # 24 de bare cu semnale slabe: cadența pe 24 h și latura alternată
    for k in range(1, 24):
        _pas(lab, st, k, s, semnal={A[11]: -0.9} if k == 2 else None)  # la +2 h semnalul se întoarce puternic
    i5 = S["exp_u3_activ5"]["u3_intrari"]
    i1 = S["exp_u3_u1"]["u3_intrari"]
    assert [int((x[0] - T) // H) for x in i5] == [0, 4, 8, 12, 16], i5
    assert [int((x[0] - T) // H) for x in i1] == [0, 3, 6, 9, 12, 15, 18, 21], i1
    assert [x[1] for x in i5] == [1, -1, 1, -1, 1] and sum(x[1] > 0 for x in i1) == 4, (i5, i1)
    ok("cadența: 5 intrări în 24 h la 4 h (activitate minimă), 8 la 3 h (U1); LONG/SHORT alternat (3/2 și 4/4)")

    tr = st.df("SELECT strategie, symbol, side, t0, t1, motiv FROM lab_tranzactii WHERE strategie LIKE 'exp_u3%'")
    prima = tr[(tr["strategie"] == "exp_u3_activ5") & (tr["t0"] == T)]
    assert len(prima) == 1 and prima["motiv"].iloc[0] == "timp" and int(prima["t1"].iloc[0]) == T + 6 * H, prima
    t2 = tr[tr["strategie"] == "exp_u3_top2"]
    assert len(t2) and set(t2["motiv"]) <= {"timp", "stop"} and ((t2["t1"] - t2["t0"]) <= 6 * H).all(), t2
    ok("intrările fără prag nu ies la inversarea semnalului (-0,9 la +2 h): ies la stop sau după 6 h")

    n2, na = len(t2), int((tr["strategie"] == "exp_u3_aleator2").sum())
    assert n2 >= 24 and abs(n2 - na) <= 4, (n2, na)
    rk = {r["id"]: r for r in lab.ranking(s)}
    u = rk["exp_u3_top2"]["u3"]
    assert u["tranzactii"] == n2 and u["pb_tranzactie"] is not None and u["percentila_aleator_pb"] is not None, u
    assert u["long_n"] + u["short_n"] == n2 and u["pe_zi"] > 0, u
    assert rk["exp_u3_aleator2"]["u3"]["percentila_aleator_pb"] is None
    assert rk["exp_u3_top2"]["mijloc"]["tranzactii"] == n2, rk["exp_u3_top2"]["mijloc"]
    assert "u3" in rk["productie"] and "u3" not in rk["exp_d2_b04_rez"]
    ok(f"raportul U3: Top 2 {n2} tranzacții, aleator {na} (aceeași frecvență); pb/tranzacție {u['pb_tranzactie']}, "
       f"percentila față de aleator {u['percentila_aleator_pb']}; umbra la mijloc pe toate")


def test_prag018_ordine_e_net():
    lab, st = _lab("b", 3)
    s = config.load()
    # A03 are semnalul cel mai tare, dar E_net mai mic decât A09 și A07; A01 e sub 0,18
    sem = {A[3]: 0.6, A[9]: 0.25, A[7]: 0.2, A[1]: 0.1}
    _pas(lab, st, 0, s, semnal=sem)
    S = lab.state
    assert list(S["exp_u3_prag018"]["pos"]) == [A[9], A[7], A[3]], list(S["exp_u3_prag018"]["pos"])
    assert list(S["exp_d1_control"]["pos"]) == [A[3]], list(S["exp_d1_control"]["pos"])
    assert not S["exp_u3_activ5"]["pos"].get(A[11]) and list(S["exp_u3_activ5"]["pos"]) == [A[3]]
    assert not any(p.get("inv") for p in S["exp_u3_activ5"]["pos"].values())
    ok("prag 0,18: intră A09, A07, A03 în ordinea E_net (producția: doar A03); când ceva trece pragul, "
       "activitatea minimă nu mai adaugă intrarea fără prag")


if __name__ == "__main__":
    import time
    t0 = time.time()
    test_bratele_u3()
    test_prag018_ordine_e_net()
    print(f"\nTOATE CELE {len(PASSED)} VERIFICĂRI [LAB] 09 AU TRECUT ({time.time() - t0:.0f}s)")
