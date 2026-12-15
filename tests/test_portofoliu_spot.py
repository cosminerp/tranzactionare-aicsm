"""[M27] Portofoliul spot simulat: numai LONG, costurile spot (0,80 %/latură implicit) filtrează, locurile = 100 − M15, fără levier,
intrare la ASK după decizie + 2 s, stop la BID, ieșire după 60 min, anulare fără cotație, persistență la repornire."""
import sys, tempfile
from pathlib import Path
from types import SimpleNamespace as NS
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
from pariuai import model_m26 as MM
from pariuai.portofoliu_spot import PortofoliuSpot, TAXA_PB

ok = True
def v(c, m):
    global ok
    print(("OK " if c else "EȘUAT ") + m); ok &= bool(c)

d = Path(tempfile.mkdtemp())
sym = ["SPOT:A/USD", "SPOT:B/USD", "SPOT:C/USD", "SPOT:D/USD"]
out = np.zeros((4, len(MM.IESIRI)))
q50 = [400.0, 120.0, -300.0, 250.0]                 # A acoperă costul, B nu (160+ pb), C e scădere, D acoperă
q10 = [-60.0, -40.0, -500.0, -80.0]
out[:, MM.IE["q50"]] = q50
out[:, MM.IE["q10"]] = q10
P = {"out": out, "calitate": np.array([1, 1, 1, 0])}  # D: calitate slabă
tk = {s: dict(bid=99.9, ask=100.1, vol24=1e7) for s in sym}
eng = NS(s={"mod": "simulare", "m15_buget_pct": 1.2}, broker=NS(equity=lambda p: 10_000.0, positions={i: {} for i in range(60)}), prices={})
p = PortofoliuSpot(d, eng)
E = 1796083200
r = p.decide(E, P, sym, tk)
v(r["alese"] == 1 and r["locuri_libere"] == 40, f"o singură alegere (A), 40 de locuri libere (100 − 60 M15): {r}")
v(r["refuzuri"].get("creșterea prognozată nu acoperă costurile spot") == 1, "B refuzat: costurile spot (2 × 83 pb + spread)")
v(r["refuzuri"].get("prognoza nu e de creștere (pe spot nu există vânzare în lipsă)") == 1, "C refuzat: fără vânzare în lipsă")
v(p.decide(E, P, sym, tk)["stare"] == "deja decis", "o singură decizie pe oră")
p.pas(E + 1, tk)
v(p.deschise() == 1 and p.db.execute("select stare from pozitii").fetchone()[0] == "decis", "înainte de +2 s: neintrat")
p.pas(E + 3, {**tk, "SPOT:A/USD": dict(bid=100.0, ask=100.2)})
pi, cant, stop = p.db.execute("select pret_intrare, cantitate, stop from pozitii").fetchone()
v(pi == 100.2 and stop < pi, f"intrare la ASK-ul primei cotații după +2 s ({pi}), stop sub intrare ({stop:.3f})")
v(cant * pi <= 10_000 * 0.5, "fără levier: noționalul acoperit de numerar")
# repornire
p2 = PortofoliuSpot(d, eng)
v(p2.deschise() == 1 and p2.ult_decizie == E, "după repornire: poziția și ultima decizie păstrate")
p2.pas(E + 1800, {"SPOT:A/USD": dict(bid=101.0, ask=101.2)})
v(p2.deschise() == 1, "în orizont, peste stop: rămâne deschisă")
p2.pas(E + 3 + 3600, {"SPOT:A/USD": dict(bid=102.0, ask=102.2)})
net, taxe, mot = p2.db.execute("select net_usd, taxe_usd, motiv_iesire from pozitii where simbol='SPOT:A/USD'").fetchone()
v(mot == "orizont 60 min" and abs(taxe - cant * (100.2 + 102.0) * (TAXA_PB + 3) / 1e4) < 1e-6, f"ieșire la BID după 60 min, taxe pe ambele laturi ({net:.2f} USD net)")
# stop
E2 = E + 7200
P2 = {"out": out[:1], "calitate": np.array([1])}
p2.decide(E2, P2, ["SPOT:A/USD"], tk)
p2.pas(E2 + 3, tk)
p2.pas(E2 + 60, {"SPOT:A/USD": dict(bid=95.0, ask=95.2)})
v(p2.db.execute("select motiv_iesire from pozitii where decizie_ts=?", (E2,)).fetchone()[0] == "stop", "stop atins → ieșire la BID")
# fără cotație → anulat
E3 = E + 3 * 3600
p2.decide(E3, P2, ["SPOT:A/USD"], tk)
p2.pas(E3 + 40, {})
v(p2.db.execute("select stare from pozitii where decizie_ts=?", (E3,)).fetchone()[0] == "anulat", "fără cotație în 30 s → anulat, fără preț inventat")
# locuri pline
eng.broker.positions = {i: {} for i in range(100)}
v(p2.decide(E + 4 * 3600, P2, ["SPOT:A/USD"], tk)["alese"] == 0, "100 de poziții M15 → niciun loc spot")
r = p2.raport()
v(r["inchise"] == 2 and r["anulate"] == 1, f"raport: {r['inchise']} închise, {r['anulate']} anulate")
src = (Path(__file__).resolve().parents[1] / "pariuai" / "portofoliu_spot.py").read_text(encoding="utf-8")
v(not any(x in src for x in ("create_order", "place_order", ".open(", ".close(")), "nicio cale spre ordine reale")
print("REZULTAT: TOATE OK" if ok else "REZULTAT: EȘUAT"); sys.exit(0 if ok else 1)
