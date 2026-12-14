"""M26 §1: cotația aleasă pe pereche (WS vs REST), respingeri, extremele pe consumator, tranzacții și cartea de ordine.

Test obligatoriu din mandat: 99 de perechi sănătoase și una blocată în flux — perechea blocată nu mai acoperă cotația REST
mai nouă; celelalte 99 rămân din flux.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("PARIUAI_DATA", tempfile.mkdtemp(prefix="pariuai_m26c_"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pariuai.cotatii_m26 import alege  # noqa: E402
from pariuai.wsfeed import TickerFeed  # noqa: E402

OK = []


def ok(n):
    OK.append(n)
    print("  ✔", n)


def _tk(px, t, src, server=True):
    return {"last": px, "bid": px - 0.01, "ask": px + 0.01, "ts": t, "ts_primit": t, "ts_server": t - 0.2 if server else None,
            "sursa_cotatie": src}


def test_99_sanatoase_una_blocata():
    acum = 1_000_000.0
    ws = {f"S{i}": _tk(100 + i, acum - 1, "ws") for i in range(100)}
    ws["S42"] = _tk(142, acum - 200, "ws")                       # blocată de 200 s în flux
    rest = {f"S{i}": _tk(100 + i + 0.5, acum - 20, "rest") for i in range(100)}
    out, cnt = alege(rest, ws, acum, 0.5)
    assert out["S42"]["sursa_cotatie"] == "rest" and out["S42"]["last"] == 142.5, out["S42"]
    assert sum(1 for k, v in out.items() if v["sursa_cotatie"] == "ws") == 99 and cnt["ws"] == 99 and cnt["rest"] == 1
    assert abs(out["S42"]["varsta_cotatie_s"] - 20.2) < 1e-6 and out["S1"]["varsta_flux_s"] == 0.5
    # versiunea veche ({**rest, **ws}) ar fi ales fluxul blocat:
    assert {**rest, **ws}["S42"]["last"] == 142
    ok("99 perechi din flux, perechea blocată (200 s) ia cotația REST mai nouă (20 s); vârstele sunt separate")


def test_respingeri_si_egalitate():
    acum = 5000.0
    ws = {"A": {"last": 10, "bid": 10.2, "ask": 10.1, "ts": acum, "ts_server": acum},       # încrucișat
          "B": {"last": 10, "bid": 9.9, "ask": 10.1, "ts": acum + 60, "ts_server": acum + 60},  # ceas imposibil
          "C": _tk(10, acum - 1, "ws"), "D": {"last": 0, "ts": acum}, "E": _tk(7, acum - 3, "ws")}
    rest = {"A": _tk(11, acum - 5, "rest"), "B": _tk(12, acum - 5, "rest"), "C": _tk(13, acum - 1, "rest"),
            "E": {"last": 7.5, "ts": acum - 1, "ts_primit": acum - 1, "ts_server": acum - 1.2}}  # mai nou, dar fără bid/ask
    out, cnt = alege(rest, ws, acum)
    assert out["A"]["sursa_cotatie"] == "rest" and out["B"]["sursa_cotatie"] == "rest"
    assert out["C"]["sursa_cotatie"] == "ws"                    # egalitate exactă: regula deterministă ws înaintea rest
    assert "D" not in out
    assert out["E"]["sursa_cotatie"] == "ws"                    # bilaterala bate cotația fără bid/ask, chiar mai nouă
    assert cnt["respinse"] == {"incrucisat": 1, "ceas_imposibil": 1, "lipsa_pret": 1}, cnt
    out2, _ = alege(rest, ws, acum)
    assert json.dumps(out, sort_keys=True) == json.dumps(out2, sort_keys=True)
    # timpi necomparabili: unul fără ora serverului -> ambele pe ora recepției
    o3, _ = alege({"X": _tk(1, acum - 2, "rest")}, {"X": _tk(2, acum - 1, "ws", server=False)}, acum)
    assert o3["X"]["sursa_cotatie"] == "ws" and o3["X"]["baza_comparatie"] == "receptie"
    ok("se resping bid > ask, ceasul imposibil, prețul lipsă; egalitate → ws (determinist); bilaterală înaintea celei fără bid/ask")


def _flux():
    f = TickerFeed("ws://127.0.0.1:1")
    f.set_markets([{"id": "PF_A", "symbol": "A"}, {"id": "PF_B", "symbol": "B"}])
    return f


def test_mesaje_regresive_si_extreme_pe_consumator():
    f = _flux()
    t = 1_800_000_000_000
    m = lambda b, a, tm: json.dumps({"feed": "ticker", "product_id": "PF_A", "last": (a + b) / 2, "bid": b, "ask": a, "time": tm})
    f.snapshot("motor"); f.snapshot("observator")                # ambii consumatori înregistrați
    f._on_message(m(100, 101, t), primit=t / 1000)
    f._on_message(m(103, 104, t + 1000), primit=t / 1000 + 1)
    f._on_message(m(99, 100, t + 500), primit=t / 1000 + 1.2)   # regresiv: ora serverului mai mică
    f._on_message(m(102, 101, t + 2000), primit=t / 1000 + 2)   # încrucișat
    assert f.respinse["regresiv"] == 1 and f.respinse["incrucisat"] == 1
    a = f.snapshot("motor")["A"]
    assert a["bid"] == 103 and a["bid_max"] == 103 and a["ask_min"] == 101, a
    o = f.snapshot("observator")["A"]                           # extremele observatorului nu au fost resetate de motor
    assert o["bid_max"] == 103 and o["ask_min"] == 101, o
    f._on_message(m(102, 103, t + 3000), primit=t / 1000 + 3)
    a2 = f.snapshot("motor")["A"]
    assert a2["bid_max"] == 102 and a2["ask_min"] == 103, a2    # numai extremele motorului au pornit din nou
    v = f.vedere()
    try:
        v["A"]["bid"] = 0
        raise AssertionError("vederea nu e imuabilă")
    except TypeError:
        pass
    assert a["ts_server"] == t / 1000 + 1 and a["ts_primit"] == t / 1000 + 1
    ok("mesajele regresive și încrucișate se resping; extremele sunt per consumator; vederea e imuabilă")


def test_tranzactii_si_carte():
    f = _flux()
    t = 1_800_000_000_000
    tr = lambda uid, tm, px: {"uid": uid, "time": tm, "price": px, "qty": 2, "side": "buy", "seq": tm}
    f._on_message(json.dumps({"feed": "trade_snapshot", "product_id": "PF_A", "trades": [tr("u1", t, 10), tr("u2", t + 5, 11)]}), primit=t / 1000 + 1)
    f._on_message(json.dumps({"feed": "trade", "product_id": "PF_A", **tr("u2", t + 5, 11)}), primit=t / 1000 + 1)  # dublură
    f._on_message(json.dumps({"feed": "trade", "product_id": "PF_A", **tr("u3", t + 9, 12)}), primit=t / 1000 + 1)
    # reconectare: instantaneul repetă u3 și aduce u4
    f._on_message(json.dumps({"feed": "trade_snapshot", "product_id": "PF_A", "trades": [tr("u3", t + 9, 12), tr("u4", t + 20, 13)]}), primit=t / 1000 + 2)
    L = f.ia_tranzactii()["A"]
    assert [x[2] for x in L] == [10, 11, 12, 13], L
    assert f.ia_tranzactii() == {}
    f.set_carte(["PF_B"])
    f._on_message(json.dumps({"feed": "book_snapshot", "product_id": "PF_B", "seq": 10, "timestamp": t,
                              "bids": [{"price": 9.9, "qty": 3}, {"price": 9.8, "qty": 1}], "asks": [{"price": 10.1, "qty": 1}]}), primit=1)
    f._on_message(json.dumps({"feed": "book", "product_id": "PF_B", "seq": 11, "side": "sell", "price": 10.2, "qty": 2, "timestamp": t + 1}), primit=1)
    d = f.dezechilibru_carte()["B"]["dezechilibru"]
    assert abs(d - (4 - 3) / 7) < 1e-12, d
    f._on_message(json.dumps({"feed": "book", "product_id": "PF_B", "seq": 13, "side": "buy", "price": 9.9, "qty": 0, "timestamp": t + 2}), primit=1)
    assert f.goluri_carte == 1 and "B" not in f.dezechilibru_carte()      # gol de secvență: cartea se aruncă și se reface
    ok("tranzacțiile reale se deduplică după uid (și după reconectare); cartea cu gol de secvență se aruncă")


if __name__ == "__main__":
    test_99_sanatoase_una_blocata()
    test_respingeri_si_egalitate()
    test_mesaje_regresive_si_extreme_pe_consumator()
    test_tranzactii_si_carte()
    print(f"\nTOATE TESTELE M26 COTAȚII AU TRECUT ({len(OK)})")
