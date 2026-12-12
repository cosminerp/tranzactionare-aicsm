"""[M16 §9] Alocarea diferențiată și reevaluarea continuă: probele obligatorii, deterministe (estimări și costuri injectate),
plus fluxul motorului (eticheta nu scoate poziția din reevaluare; plafonul brut DUPĂ execuție; reducere parțială contabilizată;
100 → 100 → 99 → 100; intenție duplicată, fotografie depășită, mod real)."""
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

from pariuai import reevaluare_m16 as rm  # noqa: E402

n = 0


def ok(c, m):
    global n
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n += 1
    print("ok:", m)


# 1) alocarea 3 / 2 / 1 pe 12 USD
v = rm.aloca_risc(12.0, [3, 2, 1], [0.024, 0.032, 0.04])
ok([round(x, 6) for x in v] == [250.0, 125.0, 50.0], f"250 / 125 / 50 USD înainte de rotunjire: {v}")
w = [rm.pondere_din_date(30, 0.2, 40), rm.pondere_din_date(12, 0.5, 40), rm.pondere_din_date(-5, 0.1, 40)]
ok(w[0] > w[1] > w[2] == 0, f"ponderi diferite din date pentru oportunități diferite: {w}")
ok(rm.aloca_risc(12.0, [1, 1], [0.02, 0.02]) == [300.0, 300.0], "estimări și restricții identice: sume egale")

rng = np.random.default_rng(7)
baza = rng.normal(0, 0.01, 2000)          # randamentele pieței pe orizont (fracții)
CL = 0.0005 + 0.0003 + 0.0001


def ev(sens, deriva, q=10.0, px=100.0, vol=0.01):
    return rm.evalueaza(sens, q, px, rm.scenarii(baza, vol, deriva), CL)


# 2) LONG în scădere temporară, avantajul rămâne -> păstrează, fără suplimentare de recuperare; SHORT simetric
for sens in (1, -1):
    e = ev(sens, sens * 0.004)
    a, m = rm.decide(e, protejata_net=False, pe_pierdere=True, dovada_noua=True, date_valide=True)
    ok(a == "pastreaza", f"{'LONG' if sens > 0 else 'SHORT'} pe minus, avantaj păstrat: {a} ({m[:60]})")
# 3) știre favorabilă, mișcarea deja consumată -> nicio adăugare
e = ev(1, 0.0012)
a, _ = rm.decide(e, protejata_net=True, pe_pierdere=False, dovada_noua=True, date_valide=True)
ok(a == "pastreaza", f"potențial rămas mic după costuri: {a} (ΔU lot {e['mareste']['delta_u']:+.2f})")
# 4) potențial rămas crescut, protecție validă -> mărește; a doua creștere cere dovadă nouă
e = ev(1, 0.03)
a, _ = rm.decide(e, protejata_net=True, pe_pierdere=False, dovada_noua=True, date_valide=True)
ok(a == "mareste", f"potențial crescut: {a} (ΔU lot {e['mareste']['delta_u']:+.2f} USD)")
a2, m2 = rm.decide(e, protejata_net=True, pe_pierdere=False, dovada_noua=False, date_valide=True)
ok(a2 == "pastreaza" and "dovadă" in m2, "aceeași dovadă nu justifică a doua mărire")
a3, _ = rm.decide(e, protejata_net=True, pe_pierdere=False, dovada_noua=True, date_valide=True)
ok(a3 == "mareste", "o informație distinctă permite a doua creștere")
ok(rm.decide(e, protejata_net=True, pe_pierdere=False, dovada_noua=True, date_valide=True, plafon_ok=False)[0] == "pastreaza",
   "plafonul după execuție blochează mărirea")
# 5) știre negativă ambiguă -> păstrează sau reduce; confirmare puternică -> închide
a, _ = rm.decide(ev(1, -0.0015), protejata_net=True, pe_pierdere=False, dovada_noua=True, date_valide=True)
ok(a in ("pastreaza", "reduce"), f"negativ ambiguu: {a}")
a, m = rm.decide(ev(1, -0.03), protejata_net=True, pe_pierdere=False, dovada_noua=True, date_valide=True)
ok(a == "inchide", f"invalidare confirmată, continuarea inferioară: {a} ({m[:50]})")
# 6) oscilații mici fără avantaj după costuri -> zona de inacțiune
a, _ = rm.decide(ev(1, 0.0), protejata_net=True, pe_pierdere=False, dovada_noua=True, date_valide=True)
ok(a == "pastreaza", "oscilații mici: păstrează, zero ordine")
# 7) date absente -> nicio mărire
ok(rm.decide(ev(1, 0.03), protejata_net=True, pe_pierdere=False, dovada_noua=True, date_valide=False)[0] == "pastreaza", "date nevalide: zero măriri")
ok(not rm.evalueaza(1, 10, 100, np.array([]), CL)["valid"], "fără scenarii: evaluare nevalidă")
# 5b) zgomot și histerezis la reducere (stația 12.12: NVDAX înjumătățit la fiecare bară pe −5,5 / −6,6 pb)
zg = {"valid": True, "continuare_vs_lichidare": {"medie_pb": -6.6, "limita_sup_pb": 4.0}, "mareste": {"limita_inf": -1, "delta_u": -1}}
ok(rm.decide(zg, protejata_net=True, pe_pierdere=False, dovada_noua=True, date_valide=True)[0] == "pastreaza",
   "deteriorare în limita zgomotului (limita superioară ≥ 0): nicio reducere")
cl = {"valid": True, "continuare_vs_lichidare": {"medie_pb": -8.0, "limita_sup_pb": -1.0}, "mareste": {"limita_inf": -1, "delta_u": -1}}
ok(rm.decide(cl, protejata_net=True, pe_pierdere=False, dovada_noua=True, date_valide=True)[0] == "reduce", "deteriorare clară: reducere")
ok(rm.decide(cl, protejata_net=True, pe_pierdere=False, dovada_noua=True, date_valide=True, ultima_reducere_pb=-6.6)[0] == "pastreaza",
   "a doua reducere fără deteriorare nouă peste prag: păstrează")
cl2 = {"valid": True, "continuare_vs_lichidare": {"medie_pb": -12.5, "limita_sup_pb": -3.0}, "mareste": {"limita_inf": -1, "delta_u": -1}}
ok(rm.decide(cl2, protejata_net=True, pe_pierdere=False, dovada_noua=True, date_valide=True, ultima_reducere_pb=-6.6)[0] == "reduce",
   "deteriorare nouă peste prag: a doua reducere permisă")

# 8) atribuirea separată a intervenției: −8 (poziție pe plus, reducere păguboasă) și +7 (poziție pe minus, reducere utilă)
ok(rm.efect_ajustare(1, -4, 102, 104, CL) == -8, "poziție profitabilă: reducerea a costat 8 USD")
ok(rm.efect_ajustare(1, -7, 99, 98, CL) == 7, "poziție pe minus: reducerea a salvat 7 USD (tranzacția rămâne pe minus)")

# 9) fluxul motorului
from test_ai_17 import TMP, _engine  # noqa: E402
from pariuai import config  # noqa: E402
from pariuai.broker import LiveBroker  # noqa: E402

try:
    eng, ex = _engine()
    config.save({"profil_m15": True})
    eng.s = dict(eng.s, profil_m15=True)
    eng.tick()
    for _ in range(2):
        ex.advance(1); eng.tick(); eng.on_bar()
    b = eng.broker
    for s_ in list(b.positions):
        b.close(s_, b.positions[s_]["entry"], "pregătire", spread=0.0002)
    syms = [m["symbol"] for m in eng.markets][:3]
    # A) același semnal opus pentru o poziție normală și una de învățare -> ambele închise
    b.open(syms[0], 1, 1.0, eng.prices[syms[0]], eng.prices[syms[0]] * 0.9, 1, "normală", 1.0, spread=0.0002)
    b.open(syms[1], 1, 1.0, eng.prices[syms[1]], eng.prices[syms[1]] * 0.9, 1, "[învățare] test", 1.0, spread=0.0002)
    dec = eng.decisions.copy()
    dec.loc[dec.symbol.isin(syms[:2]), "semnal"] = -0.95
    dec.loc[dec.symbol.isin(syms[:2]), "consens"] = 5
    eng._trade_impl.__func__  # noqa: B018
    eng.trade(dec, eng._cache["candles"])
    ok(syms[0] not in b.positions or b.positions[syms[0]]["why"] != "normală", "poziția normală închisă la semnalul opus")
    ok(not any(p.get("why") == "[învățare] test" for p in b.positions.values()), "poziția de învățare trece prin aceeași reevaluare (închisă)")
    # B) plafonul DUPĂ execuție: 11 poziții, levier 2
    for s_ in list(b.positions):
        b.close(s_, b.positions[s_]["entry"], "pregătire", spread=0.0002)
    eng.s = dict(eng.s, levier_global=2)
    s0 = syms[0]
    eng.prices = {k: 100.0 for k in eng.prices}
    b.open(s0, 1, 10, 100.0, 90.0, 1, "prima", 1.0, spread=0.0)
    others = [m["symbol"] for m in eng.markets if m["symbol"] != s0][:10]
    for s_ in others:
        b.open(s_, 1, 18.5, 100.0, 90.0, 1, "alta", 1.0, spread=0.0)
    eng.prices[s0] = 101.0
    b.update_stop(s0, 100.30)
    qmax = eng._max_adaugare(s0, 101.0)
    eqp = float(b.equity(eng.prices))
    ok(eng._expunere_bruta() + qmax * 101.0 <= 2 * (eqp - qmax * 101.0 * (0.0005 + 0.0003)) + 1e-6,
       f"cantitatea maximă la mărire respectă plafonul după costuri: {qmax:.3f} u")
    r = eng.planifica_pozitie(s0, 20.0, int(b.positions[s0].get("ver", 0)), "test-plafon")
    eq2 = float(b.equity(eng.prices))
    ok(eng._expunere_bruta() <= 2 * eq2 + 1e-6, f"după execuție: brut {eng._expunere_bruta():.2f} ≤ plafon {2 * eq2:.2f} ({r})")
    ok(b.positions[s0]["size"] < 20, "adăugarea a fost micșorată, nu executată integral (vechiul cod ajungea la 20 de unități)")
    # reducere parțială: identitatea rămâne, registrul = numerarul, locul nu se eliberează
    k0 = len(b.positions)
    v0 = int(b.positions[s0].get("ver", 0))
    r = eng.planifica_pozitie(s0, b.positions[s0]["size"] / 2, v0, "reduce-test")
    ok(r.get("executat") == "redus" and len(b.positions) == k0, f"reducerea parțială: {r}, pozițiile rămân {len(b.positions)}")
    rec = b.reconciliaza(salveaza=False)
    ok(rec.get("ok") is not False, f"registrul se reconciliază cu numerarul după reducere: {rec}")
    ok(eng.planifica_pozitie(s0, 1.0, v0, "reduce-test").get("refuz"), "fotografie depășită: refuzată")
    v1 = int(b.positions[s0].get("ver", 0))
    eng.planifica_pozitie(s0, b.positions[s0]["size"] * 0.8, v1, "dublu")
    ok(eng.planifica_pozitie(s0, b.positions[s0]["size"] * 0.8, v1, "dublu").get("refuz"), "aceeași intenție nu se execută de două ori")
    q = b.positions[s0]["size"]
    eng.planifica_pozitie(s0, -5.0, int(b.positions[s0].get("ver", 0)), "fara-zero")
    ok(s0 not in b.positions, "o țintă negativă înseamnă închidere, nu inversare prin zero")
    # aceeași veste reluată de 20 de ori: o singură mărire; corecția (altă revizie / bară) redeschide evaluarea
    for s_ in list(b.positions):
        b.close(s_, b.positions[s_]["entry"], "pregătire", spread=0.0002)
    eng.s = dict(eng.s, levier_global=3)
    s1 = others[1]
    eng.prices[s1] = 100.0
    b.open(s1, 1, 2.0, 100.0, 90.0, 1, "pentru știre", 1.0, spread=0.0)
    eng.prices[s1] = 103.0
    b.update_stop(s1, 101.5)
    eng.tickers[s1] = {**(eng.tickers.get(s1) or {}), "bid": 102.99, "ask": 103.01}
    d2 = eng.decisions.copy()
    d2.loc[d2.symbol == s1, ["e_long_pb", "semnal", "consens", "ts"]] = [400.0, 0.9, 5, 1_797_000_000_000]
    for _ in range(20):
        eng._reevalueaza(d2, eng._cache["candles"], "stire")
    with eng.store._lock:
        mar = eng.store.conn.execute("SELECT COUNT(*) FROM m16_intentii WHERE motiv LIKE 'mareste:%' AND stare = 'marit'").fetchone()[0]
        epi = eng.store.conn.execute("SELECT COUNT(*) FROM m16_episoade WHERE simbol = ?", (s1,)).fetchone()[0]
    ok(mar == 1 and epi >= 20, f"20 de reluări ale aceleiași vești: o singură mărire ({mar}), {epi} episoade înregistrate (și la PĂSTREAZĂ)")
    d2.loc[d2.symbol == s1, "ts"] = 1_797_003_600_000
    eng._reevalueaza(d2, eng._cache["candles"], "stire")
    with eng.store._lock:
        ult = eng.store.conn.execute("SELECT dovada FROM m16_episoade WHERE simbol = ? ORDER BY id DESC LIMIT 1", (s1,)).fetchone()[0]
    ok(ult.endswith("1797003600000"), "corecția / informația nouă e o dovadă distinctă: reevaluată")
    # mod real: zero ordine din mecanism
    lb = LiveBroker.__new__(LiveBroker)
    try:
        lb.reduce("X", 1, 1, "t")
        ok(False, "LiveBroker.reduce ar fi trebuit refuzat")
    except NotImplementedError:
        ok(True, "LiveBroker nu are reducerea parțială (adaptorul de simulare izolat)")
    eng.s = dict(eng.s, mod="real")
    ok(eng.planifica_pozitie(others[0], 1.0, 0, "real").get("refuz"), "în modul real planifica_pozitie nu face nimic")
finally:
    shutil.rmtree(TMP, ignore_errors=True)
# 10) C11: santinela documentată „0 = fără pauză” nu e o unitate greșită (stația 12.12: surse_sanatate.pauza_pana = 0)
import sqlite3 as _sq  # noqa: E402
from pariuai import contabilitate_schema as _cs  # noqa: E402
from pariuai.stiri_sanatate import SCHEMA as _SS  # noqa: E402
_db = _sq.connect(":memory:")
_db.execute(_SS)
_db.execute("INSERT INTO surse_sanatate (cheie, pauza_pana) VALUES ('x', 0)")
_db.execute("INSERT INTO surse_sanatate (cheie, pauza_pana) VALUES ('y', 1797080000000)")
_u = [x for x in _cs.verifica(_db)["unitati_gresite"] if "pauza_pana" in x]
ok(_u == [], f"pauza_pana = 0 acceptată ca „fără pauză”: {_u}")
_db.execute("INSERT INTO surse_sanatate (cheie, pauza_pana) VALUES ('z', 1797080000)")
_u = [x for x in _cs.verifica(_db)["unitati_gresite"] if "pauza_pana" in x]
ok(len(_u) == 1, f"o valoare în secunde rămâne semnalată: {_u}")
print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
