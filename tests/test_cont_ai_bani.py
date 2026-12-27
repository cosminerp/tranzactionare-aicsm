"""Contul AI, contabilitatea: registrul nu se poate schimba, banii se închid la cent, sursele însumate dau contul, compensarea nu costă, regulile de intrare țin. Fără rețea."""
import json, math, random, sqlite3, sys, tempfile
from pathlib import Path
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R))
from pariuai.cont_ai import plan, regula  # noqa: E402
from pariuai.cont_ai.cont import Cont  # noqa: E402
from pariuai.cont_ai.registru import Registru, canon  # noqa: E402

rnd, aprox, tmp = random.Random(11), lambda a, b, e=1e-6: abs(a - b) <= e, Path(tempfile.mkdtemp()); H = 3_600_000
SURSE = {"a": {"familie": "x", "parte": 1.0, "reducere": 1.0, "stare": "in_cont"}, "b": {"familie": "y", "parte": 1.0, "reducere": 1.0, "stare": "in_cont"}, "c": {"familie": "z", "parte": 1.0, "reducere": 1.0, "stare": "in_exercitiu"}}
START = ("start", {"capital": 10000.0, "amprenta": "t", "m": {"a": 0.0, "b": 0.0, "c": 0.0}, "surse": SURSE})
# 1. registrul: numai adăugări, lanț verificat, tranzacție întreagă
reg = Registru(tmp / "r.db"); reg.scrie(1, [("start", {"x": 1}), ("evaluare", {"ț": 0.1})]); reg.scrie(2, [("evaluare", {})]); assert [x[0] for x in reg.citeste()] == [1, 2, 3] and [x[0] for x in reg.citeste(2)] == [3] and reg.ultimul() == 3
for sql in ("UPDATE evenimente SET la = 9", "DELETE FROM evenimente WHERE nr = 3", "INSERT OR REPLACE INTO evenimente VALUES (2, 1, 'x', '{}', '', '')", "INSERT INTO evenimente VALUES (9, 1, 'x', '{}', '', '')"):
    c = sqlite3.connect(tmp / "r.db")
    try: c.execute(sql); assert False, sql
    except sqlite3.IntegrityError as ex: assert "registrul" in str(ex), ex
    finally: c.close()
try: reg.scrie(3, [("evaluare", {}), ("evaluare", {"x": float("nan")})]); assert False
except ValueError: assert reg.ultimul() == 3, "o grămadă cu o greșeală nu se scrie deloc"
c = sqlite3.connect(tmp / "r.db"); c.executescript("DROP TRIGGER fara_modificari; UPDATE evenimente SET date = '{\"ț\":0.2}' WHERE nr = 2;"); c.close()
try: reg.citeste(); assert False
except RuntimeError as ex: assert "rândul 2" in str(ex)
# 2. o mie de evenimente la întâmplare: banii ținuți separat, de mână, trebuie să dea același cont
S = ["PF_AUSD", "PF_BUSD", "PF_CUSD"]; pret = dict(zip(S, (100.0, 5.0, .02))); ev = [(1, 0, *START)]; k = Cont(ev); casa, tin, t, com_t, fin_t = 0.0, dict.fromkeys(S, 0.0), 0, 0.0, 0.0; aloc = {s: dict.fromkeys(S, 0.0) for s in "ab"}
def pune(tip, d):
    d = json.loads(canon(d)); k.aplica(k.nr + 1, t, tip, d); ev.append((k.nr, t, tip, d))
for i in range(1000):
    t += rnd.randrange(1, H); s = rnd.choice(S); z = rnd.random(); pret = {x: p * math.exp(rnd.gauss(0, .01)) for x, p in pret.items()}
    if z < .3:
        rate = {x: p * rnd.gauss(0, 1e-5) for x, p in pret.items()}; ore = (t - k.fin_la) / H; x = sum(-tin[q] * rate[q] * ore for q in S); casa += x; fin_t += x; pune("finantare", {"pana_la": t, "rate": rate})
    elif z < .45: pune("evaluare", {"pret": pret, "btc": 1.0})
    elif z < .55:
        u = rnd.uniform(-5, 5) / pret[s]; pune("incrucisare", {"sim": s, "pret": pret[s], "imp": {"a": u, "b": -u}}); aloc["a"][s] += u; aloc["b"][s] -= u
    else:
        d = {x: rnd.choice((0.0, -aloc[x][s], rnd.uniform(-300, 300) / pret[s])) for x in "ab"}; du = sum(d.values()); p = pret[s] * (1 + rnd.uniform(-5e-4, 5e-4)); com = abs(du) * p * 2e-4
        if abs(du) * p < 1e-6: continue
        pune("ordin", {"ordine": [{"id": k.urm_ordin, "sim": s, "du": du, "imp": d, "mij": pret[s], "fel": "asteapta", "imediat_pb": 8.0}]}); pune("umplere", {"id": k.urm_ordin - 1, "pret": p, "comision": com, "cost_pb": 3.0, "imediat_pb": 8.0, "secunde": 20, "fel": "umplut"})
        casa -= du * p + com; com_t += com; tin[s] += du
        for x in "ab": aloc[x][s] += d[x]
    assert aprox(k.valoare(pret), 10000 + casa + sum(tin[q] * pret[q] for q in S), 1e-5), i
    k.verifica(1e-5); assert all(aprox(k.poz.get(q, {}).get("u", 0.0) * pret[q], tin[q] * pret[q], 1e-5) for q in S)
    des = sum(z["castig"] + z["fin"] - z["com"] + z["u"] * (pret[q] - z["mediu"]) for q, z in k.poz.items()); assert aprox(10000 + sum(x["castig"] for x in k.inchise) + des + (k.exec["finantare"] - sum(x["fin"] for x in k.inchise) - sum(z["fin"] for z in k.poz.values())), k.valoare(pret), 1e-5), "pozițiile închise plus cele deschise dau contul"
assert aprox(k.exec["comisioane"], com_t) and aprox(k.exec["finantare"], fin_t) and len(k.inchise) > 50 and k.exec["tranzactii"] > 300 and aprox(k.exec["economisit"], k.exec["valoare"] * 5e-4)
k2 = Cont(ev); assert {a: b for a, b in vars(k).items()} == {a: b for a, b in vars(k2).items()}, "aceleași rânduri dau aceeași stare"
try: k.aplica(k.nr + 2, 0, "evaluare", {}); assert False
except RuntimeError: pass
# 3. decizia: cartea-umbră plătește mutarea; rezultatul zilei se măsoară înainte de mutare
q = lambda p, sp=4.0, **a: {"bid": p * (1 - sp / 2e4), "ask": p * (1 + sp / 2e4), "bid_n": 1e9, "ask_n": 1e9, "ultim": p, "ts_tranzactie": 0, "ts": 0, "rata": 0.0, "zi_pct": 1.0, "volum24": 1e8, "oprita": False, **a}
b0 = {"u": {}, "transe": [], "lipsa": 0}; cot = {"PF_AUSD": q(100.0), "PF_BUSD": q(5.0)}; n = plan.umbra_noua(b0, {"fel": "tinta", "ponderi": {"PF_AUSD": .3, "PF_BUSD": -.2, "PF_CUSD": .1}}, cot, 700); assert aprox(n["u"]["PF_AUSD"], 30) and aprox(n["u"]["PF_BUSD"], -400) and len(n["u"]) == 2, "fără cotație nu se intră"
n2 = plan.umbra_noua({**n, "lipsa": 0}, {"fel": "tinta", "ponderi": {"PF_AUSD": .33, "PF_BUSD": -.1}, "pastrate": {"PF_AUSD": .33, "PF_BUSD": -.2}}, {"PF_AUSD": q(111.0), "PF_BUSD": q(5.0)}, 701); assert n2["u"]["PF_AUSD"] == n["u"]["PF_AUSD"] and aprox(n2["u"]["PF_BUSD"], -200), "ponderea neschimbată păstrează unitățile"
f1 = plan.umbra_noua(b0, {"fel": "transa", "ponderi": {"PF_AUSD": .1}, "tine": 2}, cot, 700); f2 = plan.umbra_noua(f1, {"fel": "transa", "ponderi": {"PF_AUSD": .1}, "tine": 2}, cot, 701); f3 = plan.umbra_noua(f2, {"fel": "eroare"}, cot, 702); f4 = plan.umbra_noua(f3, {"fel": "eroare"}, cot, 703); assert [round(x["u"].get("PF_AUSD", 0), 6) for x in (f1, f2, f3, f4)] == [10, 20, 10, 0], "feliile expiră la termen și când sursa nu răspunde"
x = n
for i in range(4): x = plan.umbra_noua(x, {"fel": "eroare"}, cot, 710 + i); assert bool(x["u"]) == (i < 3), "după trei zile fără date sursa iese"
kd = Cont([(1, 0, *START)]); D0 = lambda zi, U, m, **a: {"zi": zi, "pret": {"PF_AUSD": 100.0, "PF_BUSD": 5.0}, "umbra": {s: {"u": U.get(s, {}), "transe": [], "lipsa": 0, "cost": {next(iter(U[s])): 1.0} if U.get(s) else {}} for s in "abc"}, "m": m, "scala": {s: m.get(s, 0.0) for s in "abc"}, "cap_ref": 10000.0, "piete": {s: {"vol": .04, "volum": 1e6} for s in S}, "motive": {}, "regim": {}, **a}
kd.aplica(2, 10, "decizie", D0(700, {"a": {"PF_AUSD": 30.0}, "b": {"PF_AUSD": -30.0}, "c": {"PF_BUSD": 100.0}}, {"a": 1.0, "b": 1.0, "c": 0.0})); kd.aplica(3, 20, "decizie", D0(701, {}, {}, pret={"PF_AUSD": 110.0, "PF_BUSD": 5.0})); assert kd.randamente("a") == [[700, .0299]] or aprox(kd.randamente("a")[0][1], (300 - 1) / 10000) and aprox(kd.randamente("b")[0][1], (-300 - 1) / 10000), kd.randamente("a")
# 4. compensarea: LONG 3.000 și SHORT 3.000 pe aceeași piață = nicio tranzacție; diferența de 1.000 = un singur ordin
CT = {s: {"tickSize": .01, "contractValueTradePrecision": 2, "tradeable": True} for s in S}; lim = regula.limite({"levier_global": 3, "risc_pe_tranzactie_pct": 1.0, "stop_zilnic_pct": 100, "stop_total_pct": 100})
def cont_cu(U, m): c = Cont([(1, 0, *START)]); c.aplica(2, 10, "decizie", D0(700, U, m)); return c
def aplica(c, O, X):
    for x in X: c.aplica(c.nr + 1, 20, "incrucisare", x)
    if O: c.aplica(c.nr + 1, 20, "ordin", {"ordine": O})
    for o in O: c.aplica(c.nr + 1, 30, "umplere", {"id": o["id"], "pret": o["mij"], "comision": 0.0, "cost_pb": 0.0, "imediat_pb": 0.0, "secunde": 1, "fel": "umplut"})
    c.verifica()
c = cont_cu({"a": {"PF_AUSD": 8.0}, "b": {"PF_AUSD": -8.0}}, {"a": 1.0, "b": 1.0}); O, X, _ = plan.ordine(c, cot, CT, lim, 700); assert not O and len(X) == 1 and aprox(sum(X[0]["imp"].values()), 0) and aprox(X[0]["imp"]["a"], 8); aplica(c, O, X); assert not c.poz and aprox(c.valoare(), 10000) and c.aloc["a"]["PF_AUSD"] == 8 and plan.ordine(c, cot, CT, lim, 700)[:2] == ([], []), "a doua chemare nu mai face nimic"
c = cont_cu({"a": {"PF_AUSD": 9.0}, "b": {"PF_AUSD": -4.004}}, {"a": 1.0, "b": 1.0}); O, X, _ = plan.ordine(c, cot, CT, lim, 700); assert len(O) == 1 and not X and O[0]["du"] == 4.99 and aprox(sum(O[0]["imp"].values()), 4.99, 1e-12) and O[0]["fel"] == "asteapta"; aplica(c, O, X); assert aprox(c.poz["PF_AUSD"]["u"], 4.99, 1e-12) and not plan.ordine(c, cot, CT, lim, 700)[0], "rotunjirea la pasul contractului nu lasă resturi de tranzacționat"
# 5. limitele: 1% din cont la 2 abateri pe piață; expunere cel mult 3x; frâna; valoarea mai strictă câștigă
c = cont_cu({"a": {"PF_AUSD": 300.0}}, {"a": 1.0}); O, *_ = plan.ordine(c, cot, CT, lim, 700); assert aprox(O[0]["du"], 10000 * .01 / .08 / 100, .011), O[0]["du"]
c = cont_cu({"a": {"PF_AUSD": 200.0, "PF_BUSD": -5000.0}}, {"a": 1.0}); c.piete = {s: {"vol": .04, "volum": 1e8} for s in S}; O, *_ = plan.ordine(c, cot, CT, {**lim, "risc_piata": 9.0}, 700); assert aprox(sum(abs(o["du"]) * o["mij"] for o in O), 30000, 2)
assert [regula.frana(x, lim) for x in (0, .0799, .08, .1299, .13, .1999, .2, .5)] == [1, 1, .75, .75, .5, .5, 0, 0] and lim["stop_zilnic"] is None and lim["levier"] == 3
s2 = regula.limite({"levier_global": 1, "risc_pe_tranzactie_pct": .5, "stop_total_pct": 10, "stop_zilnic_pct": 3}); assert s2["levier"] == 1 and s2["risc_piata"] == .005 and s2["oprire"] == .1 and s2["stop_zilnic"] == .03 and [regula.frana(x, s2) for x in (.03, .04, .065, .1)] == [1, .75, .5, 0]; s3 = regula.limite({"levier_global": 10, "stop_total_pct": float("nan"), "risc_pe_tranzactie_pct": -4}); assert s3["levier"] == 3 and s3["oprire"] == .2 and s3["risc_piata"] == .01
# 6. unde nu se intră: scoatere anunțată, spread, volum, suspendare, contract necunoscut; ce e deja deschis se poate numai micșora
Z30 = plan._zi("2026-12-25"); c = cont_cu({"a": {"PF_AUSD": 5.0}}, {"a": 1.0}); O, X, _ = plan.ordine(c, cot, CT, lim, 700); aplica(c, O, X)
def tinta(u, cot_=cot, CT_=CT, **p): c.umbra["a"]["u"] = {"PF_AUSD": u}; c.piete["PF_AUSD"] = {"vol": .04, "volum": 1e6, **p}; O, _, r = plan.ordine(c, cot_, CT_, lim, Z30); return (O[0]["du"] if O else 0), r.get("PF_AUSD")
lat = {"PF_AUSD": q(100.0, 80.0)}; assert tinta(7.0) == (2.0, None) and tinta(7.0, lat) == (0, "spread prea mare") and tinta(3.0, lat)[0] == -2 and tinta(-3.0, lat) == (-5.0, "spread prea mare") and tinta(7.0, volum=4e4) == (0, "volum prea mic") and tinta(7.0, CT_={}) == (0, "contract necunoscut") and tinta(7.0, {"PF_AUSD": q(100.0, oprita=True)}) == (0, "piață suspendată")
assert tinta(7.0, CT_={"PF_AUSD": {**CT["PF_AUSD"], "lastTradingTime": "2026-12-30T08:00:00Z"}}) == (-5.0, "piață anunțată pentru scoatere") and plan.e_scoasa("PF_RUNEUSD", {}, Z30) and not plan.e_scoasa("PF_XBTUSD", {"lastTradingTime": "2027-06-30T08:00:00Z"}, Z30) and plan.e_scoasa("PF_XUSD", {"tradeable": False}, Z30)
assert tinta(7.0, {}) == (0, "fără cotație") and plan.ordine(c, cot, CT, lim, Z30, inchide_tot=True)[0][0]["du"] == -5.0 and plan.ordine(c, cot, CT, lim, Z30, inchide_tot=True)[0][0]["fel"] == "imediat"
# 7. versiunea 3 (hotărârea proprietarului, 27.12.2026): nicio poziție sub 200 USD; suma părții rămâne, în mai puține poziții; una mică de dinainte stă până nu o mai vrea sursa ei
P3 = regula.P; assert P3["pozitie_min_usd"] == 200 and P3["marire"] == 1.7 and plan.scara(cont_cu({}, {}), {"a": 1.0}, lim, 10000.0, True)[0]["a"] == 1.7
N3 = [f"PF_M{i}USD" for i in range(30)]; C3 = {s: q(100.0) for s in N3}; K3 = {s: CT["PF_AUSD"] for s in N3}; D3 = lambda U, **a: D0(700, {"a": U}, {"a": 1.0}, pret={s: 100.0 for s in N3}, piete={s: {"vol": .04, "volum": 1e6} for s in N3}, **a)
def cont3(U): c = Cont([(1, 0, *START)]); c.aplica(2, 10, "decizie", D3(U)); return c
c = cont3({s: .8 + i / 1000 for i, s in enumerate(N3)}); O, X, r = plan.ordine(c, C3, K3, lim, 700); u = {o["sim"]: o["du"] * o["mij"] for o in O}       # 30 de semnale de câte 80 USD, 2.444 USD cu totul
assert len(u) == 12 and set(u) == set(N3[-12:]) and all(200 <= x <= 210 for x in u.values()) and abs(sum(u.values()) - 2443.5) < 15 and r[N3[0]] == "partea ei ar fi sub 200 USD" and not X, u
aplica(c, O, X); assert plan.ordine(c, C3, K3, lim, 700)[:2] == ([], []), "a doua chemare nu mai face nimic"
c = cont3({N3[0]: 4.0, N3[1]: .1, N3[2]: -.1}); c.poz.update({s: {**{k: 0.0 for k in ("castig", "fin", "com")}, "u": x, "mediu": 100.0, "de_la": 0} for s, x in ((N3[1], .1), (N3[2], -.1), (N3[3], .1))}); c.aloc["a"].update({N3[1]: .1, N3[2]: -.1, N3[3]: .1})
O, X, _ = plan.ordine(c, C3, K3, lim, 700); assert {o["sim"]: round(o["du"], 2) for o in O} == {N3[0]: 4.1, N3[3]: -.1}, O                # cele de 10 USD rămân, cea pe care n-o mai vrea nimeni se închide
c.umbra["a"]["u"][N3[1]] = 5.0; O, *_ = plan.ordine(c, C3, K3, lim, 700); assert {o["sim"]: round(o["du"], 1) for o in O}[N3[1]] == 4.9, "o poziție mică al cărei semnal crește ajunge la mărimea ei"
c = cont3({N3[0]: 3.0}); O, X, _ = plan.ordine(c, C3, K3, lim, 700); aplica(c, O, X); c.umbra["a"]["u"][N3[0]] = 3.9; assert not plan.ordine(c, C3, K3, lim, 700)[0]; c.umbra["a"]["u"][N3[0]] = 4.0; assert plan.ordine(c, C3, K3, lim, 700)[0][0]["du"] == 1.0, "ajustări numai cu sume care contează"
assert not plan.ordine(cont3({N3[0]: 1.5}), C3, K3, lim, 700)[0] and plan.ordine(cont3({N3[0]: 4.0}), C3, K3, {**lim, "levier": .03}, 700)[0][0]["du"] == 3.0
print("OK contul AI: banii")
