import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[LAB] 13 — brațele mute pe intrările de învățare ale producției (U1).

Producția deschide o intrare de învățare când nicio candidată nu trece pragul (după consens și costuri): cel mult 24 în
24 h, cel mult una pe oră, pe latura cu mai puține intrări de învățare, piața lichidă cu E_net maxim, 25% din risc,
ieșire la stop sau după 6 h (`engine._intrare_invatare`). În laborator, brațul „producție”, variantele de parametri și
celulele D1 așteptau doar intrările peste prag (0,35 + consens), care n-au mai venit din 7.12: 10 din 32 de brațe aveau
0 tranzacții. Acum fac ce ar face producția cu setările lor:
  - D1 (acoperire × ieșire): control și „fără acoperire” ies după 6 h, celulele „ieșire fixă 24 h” țin intrarea 24 h,
    fără urmărire; „fără acoperire” nu are acoperire BTC;
  - variantele: „Stop x1,5” pune stopul de 1,5 ori mai departe; „Ținere 36 h” iese tot după 6 h (ca producția);
  - peste prag: intrarea normală, fără U1 în bara aceea;
  - brațele relative (D2–D5, D10, M8) și cele U3 cu regula lor proprie: neschimbate (aceleași poziții și bani).
Pe codul vechi pică: brațele de pe fluxul producției au 0 intrări la semnale slabe.
Rulează: python tests/test_lab_13.py"""
import json
import os
import re
import sys
import tempfile

import numpy as np
import pandas as pd

TMP = tempfile.mkdtemp(prefix="pariuai_lab13_")
os.environ["PARIUAI_DATA"] = TMP
RAD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAD)

from pariuai import config  # noqa: E402
from pariuai import laborator as labmod  # noqa: E402
from pariuai.laborator import IDEI, Laborator  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
BTC = "BTC/USD:USD"
A = [f"A{i:02d}/USD:USD" for i in range(14)]
T = int(pd.Timestamp("2026-12-01 01:00", tz="UTC").timestamp() * 1000)
ILICHID, MIC = A[12], A[13]
VARIANTE = ("Prag 0,30", "Ținere 36 h", "Fără acoperire BTC", "Stop mai larg (x1,5)")
D1 = ("exp_d1_control", "exp_d1_n_act", "exp_d1_h_24", "exp_d1_n_24")


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _magazin(path, bare):
    st = Store(path)
    rows = []
    rng = np.random.default_rng(13)
    for i, s in enumerate(A + [BTC]):
        px = 60000.0 if s == BTC else 10.0 + i
        for k in range(-400, bare + 1):
            t = T + k * H
            px *= float(np.exp(0.0005 * rng.standard_normal()))
            rows.append((s, t, px, px * 1.0005, px * 0.9995, px, 1000.0))
    st.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)", rows)
    return st


def _decizie(b, semnal=None):
    """E_net LONG: A11 > A10 > ... > A00; SHORT: invers. ILICHID (spread 2%) și MIC (volum 100k) au E_net mai mare,
    dar nu sunt lichide."""
    sem = np.array([(semnal or {}).get(s, 0.05) for s in b["symbol"]], dtype=float)
    rank = np.array([int(s[1:3]) if s != BTC else -50 for s in b["symbol"]], dtype=float)
    el = -30.0 + 2.0 * rank
    el = np.where(b["symbol"].isin([ILICHID]), 500.0, np.where(b["symbol"].isin([MIC]), 400.0, el))
    es = -60.0 - el / 4
    return pd.DataFrame({"symbol": b["symbol"].values, "ts": b["ts"].values, "c": b["c"].values, "vol24": 0.004,
                         "atr_pct": 0.02, "clasa": "crypto", "semnal": sem, "consens": 3,
                         "miscare_asteptata": 0.01, "semnal_rang": 0.0, "e_long_pb": el, "e_short_pb": es,
                         "e_net_pb": np.where(sem >= 0, el, es)})


def _cotatii(b):
    return {s: {"mid": float(c), "last": float(c), "spread": 0.02 if s == ILICHID else 0.001,
                "vol24": 1e5 if s == MIC else 5e6, "funding": 0.0, "index": float(c)}
            for s, c in zip(b["symbol"], b["c"])}


def _pas(lab, st, k, s, semnal=None):
    ts = T + k * H
    b = st.df("SELECT symbol, ts, o, h, l, c FROM candles WHERE ts=?", (ts,))
    tk = _cotatii(b)
    lab.step(b, _decizie(b, semnal), s, {x: v["spread"] for x, v in tk.items()}, {x: 1.0 for x in b["symbol"]}, BTC,
             {}, None, tickers=tk)


def _lab(nume, bare):
    st = _magazin(os.path.join(TMP, f"{nume}.db"), bare)
    lab = Laborator(st)
    lab.file = lab.file.with_name(f"lab_{nume}.json")
    for n, p in IDEI:  # variantele de parametri care stăteau mute pe calculator
        if n in VARIANTE:
            lab._insert("v_" + re.sub(r"\W+", "_", n.lower()), n, p, "idee")
    return lab, st


def _ids(st):
    return {r[1]: r[0] for r in st.query("SELECT id, nume FROM lab_strategii")}


def test_constantele_productiei():
    src = open(os.path.join(RAD, "pariuai", "engine.py"), encoding="utf-8").read()
    val = {k: float(re.search(rf"^{k}\s*=\s*([0-9_.]+)", src, re.M).group(1).replace("_", ""))
           for k in ("INVATARE_TINTA_ZI", "INVATARE_PAS_ORE", "INVATARE_RISC")}
    assert (labmod.U1_TINTA_ZI, labmod.U1_PAS_ORE, labmod.U1_RISC) == (
        val["INVATARE_TINTA_ZI"], val["INVATARE_PAS_ORE"], val["INVATARE_RISC"]), val
    assert labmod._cu_u1({}) and labmod._cu_u1({"prag": 0.3}) and labmod._cu_u1({"iesire_fixa": True})
    assert not labmod._cu_u1({"tip": "relativ"}) and not labmod._cu_u1({"intrare": "top"})
    assert not labmod._cu_u1({"intrare": "activ"}) and not labmod._cu_u1({"u1": False})
    ok(f"U1 în laborator = U1 din engine.py: {labmod.U1_TINTA_ZI}/24 h, la {labmod.U1_PAS_ORE} h, "
       f"{labmod.U1_RISC:.0%} din risc; doar brațele de pe fluxul producției")


def test_bratele_mute_tranzactioneaza():
    lab, st = _lab("a", 60)
    s = config.load()
    ids = _ids(st)
    var = {n: ids[n] for n in VARIANTE}
    hu = {}
    for k in range(0, 30):
        _pas(lab, st, k, s)
        if k == 0:  # prima intrare U1 (LONG A11): acoperirea BTC e o vânzare de BTC, acolo unde brațul se acoperă
            hu = {b: lab.state[b]["h_units"] for b in ("productie", *D1, var["Fără acoperire BTC"])}
    S = lab.state
    brate = ["productie", "exp_u3_prag018", *D1, *var.values()]
    nr = {b: len(S[b].get("u3_intrari") or []) for b in brate}
    t24 = ("exp_d1_h_24", "exp_d1_n_24")
    assert all(n == 24 for b, n in nr.items() if b not in t24), nr  # o intrare pe bară, cel mult 24 în 24 h
    for b in brate:
        ii = S[b]["u3_intrari"]
        assert all(int(x[2]) == 1 for x in ii), (b, ii)
        nl = sum(1 for x in ii if int(x[1]) > 0)
        assert nl * 2 == len(ii), (b, nl, len(ii))  # LONG și SHORT pe rând
        if b in t24:
            continue
        assert [int(x[0]) for x in ii] == list(range(T + 6 * H, T + 30 * H, H)), (b, [int((x[0] - T) // H) for x in ii])
        assert int(S[b]["u1_n"]) == 30, (b, S[b].get("u1_n"))
    for b in t24:  # ținute 24 h: cele 12 piețe lichide se ocupă, apoi intră câte una la fiecare ieșire
        assert len(S[b]["pos"]) == 12 and set(S[b]["pos"]) == set(A[:12]), (b, sorted(S[b]["pos"]))
        assert nr[b] == 12 and int(S[b]["u1_n"]) == 12 + 6, (b, nr[b], S[b].get("u1_n"))
    ok("10 brațe mute (producția, Prag 0,18, 4 celule D1, 4 variante) intră acum pe U1: 24 de intrări în ultimele 24 h, "
       "una pe bară, 12 LONG / 12 SHORT; D1 „24 h” ocupă toate cele 12 piețe lichide, apoi una la fiecare ieșire")

    tr = st.df("SELECT strategie, symbol, side, t0, t1, motiv FROM lab_tranzactii")
    for b in ("productie", "exp_d1_control", "exp_d1_n_act", var["Ținere 36 h"], var["Stop mai larg (x1,5)"]):
        g = tr[tr["strategie"] == b]
        assert len(g) >= 20 and ((g["t1"] - g["t0"]) <= 6 * H).all(), (b, g)
        assert ((g["t1"] - g["t0"]) == 6 * H).mean() > 0.9 and set(g["motiv"]) <= {"timp", "stop"}, (b, g["motiv"].value_counts())
    for b in ("exp_d1_h_24", "exp_d1_n_24"):
        g = tr[tr["strategie"] == b]
        assert len(g) >= 5 and ((g["t1"] - g["t0"]) == 24 * H).all(), (b, g)
        assert len(S[b]["pos"]) == 12, (b, len(S[b]["pos"]))
        assert all(p["stop"] == p["entry"] * (1 - p["side"] * p["sd"]) for p in S[b]["pos"].values())  # fără urmărire
    ok("ieșirea: producția, D1 control/fără acoperire, „Ținere 36 h”, „Stop x1,5” ies după 6 h (ca U1 în producție); "
       "D1 „ieșire fixă 24 h” ține intrarea 24 h, cu stopul inițial")

    assert all(hu[b] < 0 for b in ("productie", "exp_d1_control", "exp_d1_h_24")), hu
    assert all(hu[b] == 0 for b in ("exp_d1_n_act", "exp_d1_n_24", var["Fără acoperire BTC"])), hu
    assert all(S[b]["h_units"] == 0 for b in ("exp_d1_n_act", "exp_d1_n_24", var["Fără acoperire BTC"]))
    ok("acoperirea BTC: da la producție și D1 „acoperire da”; zero la D1 „fără acoperire” și la „Fără acoperire BTC”")

    ref = S["productie"]["pos"]
    larg = S[var["Stop mai larg (x1,5)"]]["pos"]
    comune = [x for x in ref if x in larg and ref[x]["t0"] == larg[x]["t0"]]
    assert comune and all(abs(larg[x]["sd"] / ref[x]["sd"] - 1.5) < 1e-9 for x in comune), comune
    p_prod = labmod.params_from_settings(s)
    for x in comune:
        eq0 = ref[x]["risk"] / (p_prod["risc"] * labmod.U1_RISC)
        assert 9000 < eq0 < 11000, (x, ref[x]["risk"])
    ok(f"mărimea: 25% din riscul laboratorului; „Stop x1,5” are stopul de 1,5 ori mai departe pe aceleași intrări "
       f"({len(comune)} comune)")

    rk = {r["id"]: r for r in lab.ranking(s)}
    for b in ("productie", "exp_d1_control", "exp_d1_h_24", var["Prag 0,30"]):
        u = rk[b]["u3"]
        assert u["intrari_u1"] == (18 if b == "exp_d1_h_24" else 30) and u["tranzactii"] >= 5 and u["pb_tranzactie"] is not None, (b, u)
    assert "u3" not in rk["exp_d2_b04_rez"] and "intrari_u1" not in rk["exp_u3_top2"]["u3"]
    ok("raportul: intrările U1, pb pe tranzacție și percentila față de aleator 2/bară pe brațele de pe fluxul producției")


def test_peste_prag_fara_u1():
    lab, st = _lab("b", 4)
    s = config.load()
    _pas(lab, st, 0, s, semnal={A[3]: 0.6})
    S = lab.state
    for b in ("productie", "exp_d1_control", "exp_d1_n_24"):
        assert list(S[b]["pos"]) == [A[3]] and not S[b]["pos"][A[3]].get("inv"), (b, S[b]["pos"])
        assert not S[b].get("u1_n"), b
    _pas(lab, st, 1, s)  # bara următoare: nimic peste prag → U1, pe altă piață (A03 e ocupată)
    for b in ("productie", "exp_d1_control"):
        inv = [x for x, p in S[b]["pos"].items() if p.get("inv")]
        assert inv == [A[11]], (b, S[b]["pos"])
    ok("peste prag (A03 0,6): intrarea normală, fără U1 în bara aceea; la bara următoare, U1 pe A11")


def test_celelalte_brate_neschimbate():
    def ruleaza(nume, u1):
        vechi = labmod._cu_u1
        if not u1:
            labmod._cu_u1 = lambda P: False  # comportamentul de dinainte: fără intrări U1
        try:
            lab, st = _lab(nume, 40)
            s = config.load()
            for k in range(0, 30):
                _pas(lab, st, k, s, semnal={A[5]: 0.7} if k % 7 == 3 else None)
            return lab.state
        finally:
            labmod._cu_u1 = vechi
    nou, vechi = ruleaza("c_nou", True), ruleaza("c_vechi", False)
    neatinse = [k for k in nou if k.startswith(("exp_d2", "exp_d3", "exp_d4", "exp_d5", "exp_d10", "exp_m8"))
                or k in ("exp_u3_top2", "exp_u3_aleator2", "exp_u3_activ5", "exp_u3_u1")]
    assert len(neatinse) >= 20, neatinse
    for k in neatinse:
        a, b = nou[k], vechi[k]
        assert abs(a["cash"] - b["cash"]) < 1e-9 and sorted(a["pos"]) == sorted(b["pos"]), k
        assert abs(a["h_units"] - b["h_units"]) < 1e-12, k
    sch = [k for k in ("productie", *D1) if len(nou[k].get("u3_intrari") or []) > len(vechi[k].get("u3_intrari") or [])]
    assert len(sch) == 5, sch
    ok(f"{len(neatinse)} brațe relative și U3 cu regula proprie: aceiași bani, aceleași poziții, aceeași acoperire; "
       "se schimbă doar brațele de pe fluxul producției")


if __name__ == "__main__":
    import time
    t0 = time.time()
    test_constantele_productiei()
    test_bratele_mute_tranzactioneaza()
    test_peste_prag_fara_u1()
    test_celelalte_brate_neschimbate()
    print(f"\nTOATE CELE {len(PASSED)} VERIFICĂRI [LAB] 13 AU TRECUT ({time.time() - t0:.0f}s)")
