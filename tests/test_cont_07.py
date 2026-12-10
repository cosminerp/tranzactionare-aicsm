import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[CONT] 07 — M10 (validare): laboratorul pe aceeași bază ca producția.

Găsit în cod pe 9.12 (mandatul „generația următoare”, punctul 10):
1. `laborator._close` scrie în `lab_tranzactii` pnl fără comisionul de intrare (scăzut doar din numerar la deschidere):
   fiecare tranzacție a laboratorului apare cu exact 5 pb mai bună.
2. Brațele se compară cu aleatorul pe netul în care intră direcția pieței: un braț numai SHORT într-o piață care urcă
   pierde din factor (β × BTC), nu din alegere. Pe datele reale: U3 Top 2 (36 SHORT) la percentila 23 pe net, dar 86
   pe selecție.
Testul: o piață în care BTC urcă; brațul „Top 2” intră SHORT pe piața care rămâne în urmă (selecție bună, factor
negativ), aleatorul intră pe ambele laturi pe două piețe (selecție și factor ≈ 0). Tranzacțiile sunt scrise cu formulele
laboratorului (umplere = închidere ± (alunecare + spread/2), comision la intrare și la ieșire, funding pe bare).
Pe codul vechi pică: modulul `contabilitate_lab` lipsește. Rulează: python tests/test_cont_07.py"""
import math
import os
import sys
import tempfile

import numpy as np

TMP = tempfile.mkdtemp(prefix="pariuai_cont07_")
os.environ["PARIUAI_DATA"] = TMP
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pariuai.store import Store  # noqa: E402
from pariuai import contabilitate_lab as CL  # noqa: E402
from pariuai.broker import PaperBroker  # noqa: E402

H = 3_600_000
FEE, SLIP, SP = 0.0005, 0.0003, 0.001
T0 = (1_796_000_000_000 // H) * H
N = 420
PASSED = []


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _baza():
    st = Store()
    st.execute("CREATE TABLE IF NOT EXISTS spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL)")
    st.execute("CREATE TABLE IF NOT EXISTS lab_tranzactii (strategie TEXT, symbol TEXT, side INTEGER, t0 INTEGER, "
               "t1 INTEGER, ret REAL, pnl REAL, motiv TEXT)")
    st.execute("CREATE TABLE IF NOT EXISTS lab_strategii (id TEXT PRIMARY KEY, nume TEXT, params TEXT, adaugat INTEGER, "
               "activ INTEGER, sursa TEXT)")
    rng = np.random.default_rng(7)
    rb = 0.002 + rng.normal(0, 0.005, N)                     # BTC urcă ~0,2%/h
    ser = {"BTC/USD:USD": rb,
           "AAA/USD:USD": rb - 0.001 + rng.normal(0, 0.002, N),   # β ≈ 1, rămâne în urmă 0,1%/h
           "BBB/USD:USD": rb + 0.001 + rng.normal(0, 0.002, N)}   # β ≈ 1, o ia înainte 0,1%/h
    C = {}
    for s, r in ser.items():
        px = 100.0 * np.exp(np.cumsum(r))
        C[s] = {T0 + i * H: float(px[i]) for i in range(N)}
        st.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)",
                       [(s, ts, c, c * 1.002, c * 0.998, c, 1e6) for ts, c in C[s].items()])
        st.executemany("INSERT INTO spread_istoric VALUES (?,?,?,?,?)",
                       [(s, ts + H, c * (1 - SP / 2), c * (1 + SP / 2), SP) for ts, c in C[s].items()])
        st.executemany("INSERT INTO funding VALUES (?,?,?)", [(s, ts + H, 0.0001) for ts in C[s]])
    st.executemany("INSERT INTO lab_strategii VALUES (?,?,?,?,?,?)", [
        ("exp_u3_top2", "U3: Top 2/bară după E_net (spread < 1%)", '{"intrare": "top"}', 0, 1, "test"),
        ("exp_u3_aleator2", "U3 control aleator: 2/bară", '{"intrare": "aleator"}', 0, 1, "test")])
    return st, C


def _lab(st, C, sid, sym, d, t0, t1, motiv="timp", notional=1000.0, stop=None):
    """O tranzacție scrisă exact cum o scrie laborator._close (pnl fără comisionul de intrare)."""
    c0 = C[sym][t0]
    e = c0 * (1 + d * (SLIP + SP / 2))
    q = notional / e
    fund = sum(d * 0.0001 * q * C[sym][b] for b in range(t0 + H, t1 + H, H))
    px = C[sym][t1] if motiv != "stop" else stop
    fo = px * (1 - d * (SLIP + SP / 2))
    pnl = d * q * (fo - e) - fo * q * FEE - fund
    st.execute("INSERT INTO lab_tranzactii VALUES (?,?,?,?,?,?,?,?)", (sid, sym, d, t0, t1, pnl / (q * e), pnl, motiv))
    return {"pnl": pnl, "fund": fund, "q": q, "e": e, "fo": fo}


def main():
    st, C = _baza()
    acum = T0 + N * H
    start = T0 + 350 * H
    ref = {}
    for k in range(10):  # brațul: SHORT pe piața care rămâne în urmă, ținut 6 h
        t0 = start + k * H
        motiv, stop = ("stop", C["AAA/USD:USD"][t0 + 3 * H] * 1.004) if k == 0 else ("timp", None)
        ref[k] = _lab(st, C, "exp_u3_top2", "AAA/USD:USD", -1, t0, t0 + (3 if k == 0 else 6) * H, motiv, stop=stop)
    for k in range(12):  # aleatorul: ambele laturi, pe ambele piețe
        t0 = start + k * H
        _lab(st, C, "exp_u3_aleator2", ("AAA/USD:USD", "BBB/USD:USD")[k % 2], (1, -1)[(k // 2) % 2], t0, t0 + 6 * H)

    # o tranzacție a producției prin broker (registrul contabil): intră în tabel ca „Producția: învățare”
    b = PaperBroker(st, 10000.0)
    b.open("AAA/USD:USD", 1, 5.0, C["AAA/USD:USD"][start], C["AAA/USD:USD"][start] * 0.97, 3,
           "[învățare] LONG test", 5.0, spread=SP)
    b.close("AAA/USD:USD", C["AAA/USD:USD"][start] * 1.01, "timp expirat", spread=SP)
    st.execute("UPDATE trades SET entry_ts=?, exit_ts=? WHERE id=1", (start + H, start + 7 * H))

    L, cal = CL.LaboratorPeAceeasiBaza(st).tranzactii(acum)
    assert len(L) == 22 and cal["fara_date"] == 0, (len(L), cal)
    # 1) identitatea și netul corect: brut + execuție + comisioane + funding = net = pnl − comisionul de intrare
    assert cal["identitate_max_usd"] < 1e-9, cal
    assert cal["net_fata_de_pnl_max_usd"] < 1e-9, cal
    for x in L:
        assert abs(x["net"] - (x["net_raportat"] - FEE * x["notional"])) < 1e-9
        assert abs((x["net_raportat"] - x["net"]) / x["notional"] * 1e4 - 5.0) < 1e-9
    ok("net corect = pnl laborator − comisionul de intrare (exact 5 pb); identitatea închisă la 1e-9 USD")

    # 2) refacerea: ieșirea pe stop regăsește nivelul stopului; fundingul e cel al laboratorului
    x0 = next(x for x in L if x["strategie"] == "exp_u3_top2" and x["motiv"] == "stop")
    stop = C["AAA/USD:USD"][start + 3 * H] * 1.004
    assert x0["estimat"] and abs(x0["referinta_iesire"] / stop - 1) < 1e-9, (x0["referinta_iesire"], stop)
    assert abs(x0["finantare"] + ref[0]["fund"]) < 1e-9 and abs(x0["unitati"] - ref[0]["q"]) < 1e-9
    assert cal["abatere_umplere_iesire_pb_mediana"] < 1e-6 and cal["iesiri_estimate"] == 1, cal
    ok("ieșirea pe stop refăcută la nivelul stopului; funding și unități ca în laborator; ieșirile la închidere exacte")

    # 3) comparația pe aceeași bază: pe net, brațul pare mai slab decât aleatorul; pe selecție e mai bun
    v = CL.LaboratorPeAceeasiBaza(st).situatie(acum)
    B = {r["id"]: r for r in v["brate"]}
    top, ctl = B["exp_u3_top2"], B["exp_u3_aleator2"]
    assert top["short"] == 10 and top["long"] == 0 and ctl["control_aleator"] and ctl["fata_de_aleator"] is None
    assert top["factor_pb"] < -50, top                        # BTC a urcat: shortul pierde din factor
    assert top["net_pb"] < ctl["net_pb"], (top["net_pb"], ctl["net_pb"])
    assert top["selectie_pb"] > ctl["selectie_pb"] + 20, (top["selectie_pb"], ctl["selectie_pb"])
    f = top["fata_de_aleator"]
    assert f["control"] == "exp_u3_aleator2" and f["percentila_net"] < 10 and f["percentila_selectie"] > 90, f
    assert abs(top["net_raportat_pb"] - top["net_pb"] - 5.0) < 0.06, top
    assert "percentila" in v["concluzie"] and v["calitate"]["corectie_comision_intrare_pb"] == 5.0
    ok(f"braț SHORT în piață care urcă: net {top['net_pb']} vs {ctl['net_pb']} pb (percentila {f['percentila_net']:.0f}),"
       f" selecție {top['selectie_pb']} vs {ctl['selectie_pb']} pb (percentila {f['percentila_selectie']:.0f})")

    # 4) producția, din registrul contabil, pe aceeași bază; comparată cu aleatorul U3
    p = B.get("productie_invatare")
    assert p and p["n"] == 1 and p["long"] == 1, v["brate"]
    reg = st.query("SELECT SUM(suma_usd) FROM jurnal_contabil WHERE trade_id=1")[0][0]
    tr = st.query("SELECT size, entry FROM trades WHERE id=1")[0]
    assert abs(p["net_pb"] - round(reg / (tr[0] * tr[1]) * 1e4, 1)) < 0.06, (p["net_pb"], reg)
    assert v["brate"][0]["productie"]
    ok(f"producția intră în același tabel din registru: net {p['net_pb']} pb pe noționalul de intrare")

    # 5) percentila e deterministă și cache-ul funcționează
    a = CL.percentila(1.0, [0.0, 2.0, 1.0, -1.0, 3.0, 0.5], 4)
    assert a == CL.percentila(1.0, [0.0, 2.0, 1.0, -1.0, 3.0, 0.5], 4) and 0 < a < 100
    assert CL.percentila(1.0, [1.0, 2.0], 3) is None  # control prea mic
    v1 = CL.situatie_lab(st)
    assert CL.situatie_lab(st) is v1
    ok("percentila cu sămânță fixă; control sub 5 tranzacții = fără comparație; cache 5 minute")

    # 6) fără tabelele laboratorului: răspuns gol, fără excepție
    st.execute("DROP TABLE lab_tranzactii")
    v2 = CL.LaboratorPeAceeasiBaza(st).situatie(acum)
    assert v2["n_lab"] == 0 and isinstance(v2["brate"], list)
    ok("fără tranzacții de laborator: răspuns gol, fără excepție")
    print(f"test_cont_07: {len(PASSED)} verificări trecute")


if __name__ == "__main__":
    main()
