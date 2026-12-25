"""Casierul contului curajos: cine primește bani și cât. Cazuri care se pot verifica cu creionul; fără rețea, fără ceas."""
import json, math, random, sys
from datetime import date, timedelta
from pathlib import Path
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R))
from pariuai.curajos import casier as K, convingere as C  # noqa: E402

V, Z0, aprox = 10_000.0, date(2026, 12, 25), lambda a, b, e=1e-6: abs(a - b) <= e
PLASA = dict(jucator="plasa", brut_usd=15_000, castig_zi_usd=15.9, abatere_zi_usd=60.9, pierdere_soc_usd=7_350, fel="plasa")
DIRECTIA = dict(jucator="directia", brut_usd=36_000, castig_zi_usd=11.2, abatere_zi_usd=315, pierdere_soc_usd=1_400, nesiguranta=.42)
BURSA2 = dict(PLASA, jucator="okx", brut_usd=12_000, castig_zi_usd=12.7, abatere_zi_usd=48.7, pierdere_soc_usd=5_880)
def zile(c, castiguri, prabusiri={}, umbra=True): return [K.ziua(str(Z0 + timedelta(i)), x, c, V, 1.0, prabusiri.get(i, 0.0), umbra) for i, x in enumerate(castiguri)]
def noroc(c, k, n, s=1): r = random.Random(s); return zile(c, [r.gauss(k * c["castig_zi_usd"], c["abatere_zi_usd"]) for _ in range(n)])

# 1. Părerea fără zile vii = studiul. O zi cântărește (câștig / abatere)²: la plasă 15 zile spun cât studiul, la direcție 12 ani.
gol = K.parere([]); assert gol == {"castig": 1.0, "abatere": 1.0, "prabusire": 1.0, "fals": gol["fals"], "zile": 0, "viu": 0.0} and aprox(gol["fals"], .30) and aprox(sum(w for _y, w in K.ADEVARURI), 1)
assert round(K.zile_cat_studiul(PLASA)) == 15 and 11.5 < K.zile_cat_studiul(DIRECTIA) / 365 < 12.5 and K.zile_cat_studiul(dict(PLASA, castig_zi_usd=0)) == math.inf
# cu creionul: o singură zi de +100 USD la plasă, față de cele patru adevăruri (−4,8; 0; 15,9; 31,8 USD pe zi, abatere 60,9), pornite cu 5, 25, 40 și 30 din 100
x, g = K.parere(zile(PLASA, [100])), [w * math.exp(-((100 - y * 15.9) / 60.9) ** 2 / 2) for w, y in ((.05, -.3), (.25, 0), (.4, 1), (.3, 2))]
assert aprox(x["castig"], (-.3 * g[0] + g[2] + 2 * g[3]) / sum(g), 1e-9) and aprox(x["fals"], (g[0] + g[1]) / sum(g), 1e-9) and aprox(x["abatere"], ((15 + (84.1 / 60.9) ** 2) / 16) ** .5, 1e-9), x
# aceleași zile bune mișcă plasa mult și direcția aproape deloc: cea din urmă nu se crede din câteva săptămâni. Nicio serie nu e crezută peste ce a arătat studiul întreg (de două ori câștigul cinstit).
b1, b2 = (K.parere(zile(c, [3 * c["castig_zi_usd"]] * 20)) for c in (PLASA, DIRECTIA)); assert b2 == K.parere(zile(DIRECTIA, [33.6] * 20), .42) != K.parere(zile(DIRECTIA, [33.6] * 20), 1); assert 1.7 < b1["castig"] < 2 and b1["fals"] < .02 and b2["castig"] < 1.03 and b2["fals"] == 0 and b1["viu"] > .5 > .01 > b2["viu"], (b1, b2)
assert K.parere(zile(PLASA, [500] * 300))["castig"] < 2 and -.3 < K.parere(zile(PLASA, [-200] * 300))["castig"] < 0
# o zi, oricât de bună, contează cel mult cât 4 abateri; ce e mai vechi se uită încet; o pauză de peste un an aduce părerea înapoi spre studiu
assert K.parere(zile(PLASA, [1e6]))["castig"] == K.parere(zile(PLASA, [1e9]))["castig"] < 1.7
L = zile(PLASA, [60] * 30); a = K.parere(L)["castig"]; tarziu = K.parere(L + [dict(L[-1], zi="2028-09-01", net=15.9)])["castig"]; assert a > 1.8 and 1 < tarziu < 1 + (a - 1) / 2, (a, tarziu)

# 2. O zi de cădere nu strică părerea despre câștig; corectează numai cât pierde motorul într-o prăbușire. Studiul cântărește cât două zile ca 10.10.2025, o cădere cât pătratul mărimii ei.
bune = [15.9] * 20; p0, p1, p2 = (K.parere(zile(PLASA, bune + [z], {20: 1.0})) for z in (15.9, -.55 * 7_350, -2 * .55 * 7_350))      # la plasă se aștepta −4.042 USD la închidere
ref = K.parere(zile(PLASA, bune)); assert all(aprox(p["castig"], ref["castig"], .003) and aprox(p["abatere"], ref["abatere"], .02) for p in (p0, p1, p2)) and aprox(p0["prabusire"], 2 / 3) and aprox(p1["prabusire"], 1) and aprox(p2["prabusire"], 4 / 3)
mica = K.parere(zile(PLASA, bune + [0], {20: .3})); assert aprox(mica["prabusire"], 2 / 2.09) and aprox(K.parere(zile(PLASA, bune + [-.6 * .3 * .55 * 7_350], {20: .3}))["prabusire"], 1, 1e-4)      # o cădere mică fără pagubă spune puțin despre una mare
rau = [K.parere(zile(PLASA, bune + [z])) for z in (-100, -300, -1_000, -4_042)]; dau = [K.imparte(V, [PLASA, DIRECTIA], 3, {"plasa": x})["plasa"]["parte"] for x in rau]
assert dau == sorted(dau, reverse=True) and dau[-1] == 0 and rau[-1]["prabusire"] == 1 and rau[-1]["abatere"] > 1.6, (rau, dau)      # aceeași pierdere fără cădere în piață: motorul a sărit singur în aer; cu cât pierde mai mult, cu atât primește mai puțin
assert aprox(K.prabusire(-.41), 1) and K.prabusire(-.079) == 0 == K.prabusire(.4) and aprox(K.prabusire(-.131), .3195, 1e-4)
ore = {str(i): [100, None, 104, 90 + i / 100] for i in range(21)}; assert aprox(K.caderea_orei(ore), 90.1 / 104 - 1) and K.caderea_orei({**ore, "gol": [], "none": [None]}) == K.caderea_orei(ore) and K.caderea_orei({"a": [2, 1]}) == 0.0
# contul trebuie să treacă viu printr-o zi ca 10.10.2025 și după ce căderile mici n-au costat nimic: pierderea arătată e cea din fișă, nu mai mică
blanda = {"plasa": dict(gol, prabusire=.2, castig=3)}; y = K.imparte(V, [PLASA], 3, blanda)["plasa"]; assert aprox(y["pierdere_soc_usd"], y["parte"] * 7_350, 1e-6) and y["pierdere_soc_usd"] + .05 * y["brut_usd"] <= V * (1 + 1e-6)

# 3. Mărimea: un singur motor fără prăbușire stă la partea lui Kelly; cu prăbușire scade; ce nu aduce nici cât prima de prăbușire primește zero.
unu = dict(jucator="x", brut_usd=20_000, castig_zi_usd=20, abatere_zi_usd=1_000)
for i in (1, 2, 3, 4, 5): assert aprox(K.imparte(V, [unu], i)["x"]["parte"], min(1, K.PARTE_KELLY * C.KELLY[i] * .002 / .1 ** 2), 1e-6), i
assert 0 < K.imparte(V, [dict(unu, pierdere_soc_usd=3_000)])["x"]["parte"] < K.imparte(V, [unu])["x"]["parte"] and K.imparte(V, [dict(unu, pierdere_soc_usd=17_000)])["x"]["parte"] == 0      # prima: 0,55 × 17.000 / 320 = 29 USD pe zi, peste cei 20
assert K.imparte(V, [dict(unu, castig_zi_usd=0), dict(unu, jucator="y", castig_zi_usd=-5)])["y"]["parte"] == 0 and K.imparte(V, []) == {} and K.imparte(0, [unu])["x"]["brut_usd"] == 0
# două motoare la fel de bune: cele de același fel se mișcă împreună (0,5), deci fiecare ia mai puțin decât două fără legătură (0,15)
doua = lambda f1, f2: K.imparte(V, [dict(unu, fel=f1), dict(unu, jucator="y", fel=f2)])["x"]["parte"]; assert aprox(doua("a", "a"), K.PARTE_KELLY * .2 / 1.5, 1e-6) and aprox(doua("a", "b"), K.PARTE_KELLY * .2 / 1.15, 1e-6)
# nicio altă împărțire în trepte de 2% nu face creșterea contului mai mare (două plase și direcția, la treapta 3)
T = [PLASA, BURSA2, DIRECTIA]; o = K.imparte(V, T); f = K.PARTE_KELLY; m = [o[c["jucator"]]["parte"] for c in T]
def crestere(m):
    B = [x * c["abatere_zi_usd"] / V for x, c in zip(m, T)]; var = sum(x * x for x in B) + 2 * (.5 * B[0] * B[1] + .15 * (B[0] + B[1]) * B[2]); r = 1 - .55 * sum(x * c["pierdere_soc_usd"] for x, c in zip(m, T)) / V
    return sum(x * c["castig_zi_usd"] for x, c in zip(m, T)) / V - var / 2 / f + ((r ** (1 - 1 / f) - 1) / (1 - 1 / f) if f != 1 else math.log(r)) / 320
assert crestere(m) >= max(crestere((a / 50, b / 50, c / 50)) for a in range(51) for b in range(51) for c in range(51)) - 1e-9, m
# două plase iau împreună mai mult decât una, dar fiecare mai puțin decât singură: cad în aceeași zi
s = K.imparte(V, [PLASA])["plasa"]["parte"]; d = K.imparte(V, [PLASA, BURSA2]); assert d["plasa"]["parte"] < s and d["plasa"]["brut_usd"] + d["okx"]["brut_usd"] > K.imparte(V, [PLASA])["plasa"]["brut_usd"]

# 4. Faptele mută banii: un motor care aduce primește mai mult, unul fals ajunge în rezervă și se poate întoarce din contul umbră.
start = K.imparte(V, [PLASA, DIRECTIA]); parte = lambda z, ieri=None: K.imparte(V, [PLASA, DIRECTIA], 3, {"plasa": K.parere(z)}, ieri)["plasa"]["parte"]
bun, fals = noroc(PLASA, 2, 40), noroc(PLASA, 0, 60); assert parte(bun) > start["plasa"]["parte"] > .1 and parte(fals) == 0 and K.imparte(V, [PLASA, DIRECTIA], 3, {"plasa": K.parere(fals)})["plasa"]["stare"] == "rezerva"
intors = fals + [dict(z, zi=str(Z0 + timedelta(60 + i))) for i, z in enumerate(noroc(PLASA, 2.5, 90, 3))]; assert parte(intors) > .2
oscileaza = K.parere(zile(DIRECTIA, [(-1) ** i * 630 for i in range(120)])); assert 1.8 < oscileaza["abatere"] < 2 and K.imparte(V, [PLASA, DIRECTIA], 3, {"directia": oscileaza})["directia"]["parte"] < .4 * start["directia"]["parte"]      # oscilează dublu: primește de aproape patru ori mai puțin

# 5. Urcușul: cel mult 1/URCUS din cerere pe zi, în jos pe loc; unul nou pornește de la o treaptă; fără „ieri” (prima pornire, viață nouă) se ia direct mărimea.
u = 1 / K.URCUS; n = K.imparte(V, [PLASA, DIRECTIA], 3, {"plasa": K.parere(bun)}, {"directia": .3}); assert n["plasa"]["stare"] == "urca" and aprox(n["plasa"]["parte"], u, 1e-9) and K.imparte(V, [PLASA], 3, None, {})["plasa"]["stare"] == "nou"
p, sir = {"plasa": 0.0}, []
for _ in range(2 * K.URCUS): y = K.imparte(V, [PLASA], 3, None, p); sir.append(y["plasa"]["parte"]); p = y
assert all(-1e-6 <= b - a <= u + 1e-6 for a, b in zip([0] + sir, sir)) and aprox(sir[-1], s, 1e-6) and K.imparte(V, [PLASA], 3, {"plasa": K.parere(fals)}, p)["plasa"]["parte"] == 0

# Costul căderilor pe zi, când fișa motorului îl spune: 12,6 USD pe zi înseamnă o cădere de 4.032 USD la 320 de zile, aproape cât 0,55 × 7.350. Mai ieftin, plasa primește mai mult; limita de supraviețuire tot pe fișă stă.
cu_cost = lambda usd, **alte: K.imparte(V, [dict(PLASA, caderi_zi_usd=usd, **alte), DIRECTIA])["plasa"]; assert aprox(cu_cost(.55 * 7_350 / 320)["parte"], start["plasa"]["parte"], 1e-9) and [round(cu_cost(x)["parte"], 3) for x in (12.6, 6, 1, 0)] == sorted(round(cu_cost(x)["parte"], 3) for x in (12.6, 6, 1, 0))
assert cu_cost(1)["parte"] > 2 * start["plasa"]["parte"] and cu_cost(16)["parte"] == 0 and cu_cost(0, pierdere_soc_usd=40_000)["pierdere_soc_usd"] <= .9 * V and aprox(K.ziua("2026-12-25", 3, dict(PLASA, caderi_zi_usd=1), V)["soc"], 320 / .55, 1e-2)
# treapta casierului și plafoanele contului sunt două lucruri: la 5 cu plafoanele treptei 3 cere mai mult, dar nu trece de ele; aceeași treaptă la amândouă = fără al doilea număr
t3, t3b, t5 = (K.imparte(V, [PLASA, DIRECTIA], i, None, None, q) for i, q in ((3, 3), (3, None), (5, 3))); assert t3 == t3b and t5["directia"]["parte"] >= t3["directia"]["parte"] and sum(x["brut_usd"] for x in t5.values()) <= C.PLAFON_BRUT[3] * V * (1 + 1e-9)
# o socoteală care nu se așază se oprește singură; cele adevărate au nevoie de mult mai puține treceri
trec, pretul = [], K._la_pretul
def numara(*a): x = pretul(*a); trec.append(a[-1][0]); return x
K._la_pretul = numara; r = random.Random(9)
for _ in range(300): K.imparte(r.uniform(900, 40_000), [dict(PLASA, castig_zi_usd=r.uniform(0, 60), caderi_zi_usd=r.uniform(0, 30)), dict(DIRECTIA, castig_zi_usd=r.uniform(0, 80)), BURSA2], r.randint(1, 5))
K._la_pretul = pretul; assert max(trec) < K.PASI_MAX / 4, max(trec)
K.PASI_MAX, limita = 3, K.PASI_MAX
try: K.imparte(V, [PLASA, DIRECTIA]); raise SystemExit("fără limită de treceri")
except ArithmeticError as e: assert "nu s-a așezat" in str(e)
K.PASI_MAX = limita

# 6. Plafoanele treptei nu se trec niciodată, oricâte motoare ar fi și orice ar cere; aceeași formă de răspuns ca la convingere.imparte.
r = random.Random(4)
for _ in range(400):
    i = r.randint(1, 5); L = [dict(jucator=str(j), brut_usd=r.uniform(0, 90_000), castig_zi_usd=r.uniform(-5, 200), marja_usd=r.choice([None, r.uniform(0, 9_000)]), pierdere_soc_usd=r.uniform(-900, 9_000), abatere_zi_usd=r.choice([None, r.uniform(5, 2_000)]), fel=r.choice("ab")) for j in range(r.randint(1, 7))]
    v = r.uniform(900, 40_000); P = {str(j): {"castig": r.uniform(-1, 4), "abatere": r.uniform(.5, 3), "prabusire": r.uniform(.4, 2), "zile": 9, "viu": .5} for j in range(5)}; q = K.imparte(v, L, i, P, r.choice([None, {str(j): r.random() for j in range(7)}]))
    assert set(q) == {c["jucator"] for c in L} and all(0 <= x["parte"] <= 1 and aprox(x["brut_usd"], x["parte"] * c["brut_usd"], 1e-6 * (1 + c["brut_usd"])) and all(math.isfinite(x[k]) for k in ("capital_usd", "risc_zi_usd", "pierdere_soc_usd", "castig_zi_usd")) for c, x in zip(L, q.values())), q
    assert sum(x["brut_usd"] for x in q.values()) <= C.PLAFON_BRUT[i] * v * (1 + 1e-6) and sum(x["marja_usd"] for x in q.values()) <= .9 * v * (1 + 1e-6) and (i > 3 or sum(x["pierdere_soc_usd"] + .05 * x["brut_usd"] for x in q.values()) <= v * (1 + 1e-6))
assert set(C.imparte(V, [PLASA])["plasa"]) <= set(start["plasa"]) and json.loads(json.dumps(start)) == start

# 7. Motoarele rare și mari: aceeași socoteală, din tranzacții. Ziua la o parte mică sau stricată nu se păstrează.
e = K.cerere_din_tranzactii("oracol", 20_000, 40, 450, .4, 1_000, deodata=2, nume="Oracolul"); assert e["brut_usd"] == 40_000 and aprox(e["castig_zi_usd"], 32) and aprox(e["abatere_zi_usd"], math.sqrt(.4 * (450 ** 2 + 40 ** 2)) * 2) and aprox(e["pierdere_soc_usd"], 4_000) and e["nume"] == "Oracolul"
assert K.ziua("2026-12-25", 3, PLASA, V, .04) is None and K.ziua("2026-12-25", math.nan, PLASA, V) is None and aprox(K.ziua("2026-12-25", 3, PLASA, V, .5)["asteptat"], 7.95) and json.loads(json.dumps(bun)) == bun
assert aprox(K.ziua("2026-12-25", 3, {k: v for k, v in DIRECTIA.items() if k != "abatere_zi_usd"}, V)["abatere"], math.sqrt(11.2 * V), 1e-3)      # fără abatere în cerere: cât ar avea la mărimea lui Kelly

# o zi pe jumătate: jumătate din câștigul așteptat, abaterea după radicalul timpului; o oră nu spune nimic
j5 = K.ziua("2026-12-25", 3, PLASA, V, acoperire=.5); assert aprox(j5["asteptat"], 7.95) and aprox(j5["abatere"], 60.9 / 2 ** .5, 1e-5) and K.ziua("2026-12-25", 3, PLASA, V, acoperire=.05) is None and K.ziua("2026-12-25", 3, PLASA, V, acoperire=1.2)["asteptat"] == 15.9

# 8. Propozițiile: scurte, în română, cu fapte; „20 de zile”, „o zi”; niciun cuvânt nepotrivit.
nou = zile(PLASA, [40] * 9); acum = K.imparte(V, [PLASA, DIRECTIA], 3, {"plasa": K.parere(nou)}); t = K.propozitie("Plasa mare", acum["plasa"], start["plasa"], nou, K.parere(nou), PLASA)
assert t.startswith("Plasa mare a primit mai mult (") and "+0,40% pe zi în ultimele 9 zile" in t and "față de +0,16%" in t, t
jos = K.imparte(V, [PLASA, DIRECTIA], 3, {"plasa": K.parere(fals)}); t2 = K.propozitie("Plasa mare", jos["plasa"], start["plasa"], fals); assert "a trecut în rezervă" in t2 and "umbră" in t2 and "14 zile" in t2, t2
t3 = K.propozitie("Plasa mare", jos["plasa"], jos["plasa"], fals); t4 = K.propozitie("Plasa mare", start["plasa"], jos["plasa"], bun); t5 = K.propozitie("A doua bursă", K.imparte(V, [BURSA2], 3, None, {})["okx"], None, []); assert "stă în rezervă" in t3 and "s-a întors din rezervă" in t4 and "motor nou" in t5, (t3, t4, t5)
d9 = zile(DIRECTIA, [50] * 9, umbra=False); t6 = K.propozitie("Direcția", start["directia"], start["directia"], d9, K.parere(d9, .42), DIRECTIA); assert "rămâne la fel" in t6 and "studiul cântărește cât 12 ani" in t6, t6
t7 = K.propozitie("Plasa mare", {**start["plasa"], "parte": .1, "taiat": True}, start["plasa"], nou); assert "ca să încapă toți" in t7, t7
tare = {**start["directia"], "parte": .3, "abatere": 1.3}; t7b = K.propozitie("Direcția", tare, start["directia"], zile(DIRECTIA, [900], umbra=False)); assert "se mișcă mai tare decât știam: +9,0% în ultima zi, față de" in t7b and "eliberat loc" in K.propozitie("Direcția", {**start["directia"], "parte": .7}, start["directia"], d9), t7b
t8 = K.propozitie("Plasa mare", start["plasa"], start["plasa"], zile(PLASA, [10, -4_042], {1: 1.0})); assert "% în ultima zi" in t8 and "în cădere −40,4%" in t8, t8
t9 = K.rezumat(start, V); assert "10.000" in t9 and "2 motoare" in t9 and "10.10.2025" in t9 and "așteaptă" in K.rezumat({}, V); assert not any(w in " ".join((t, t2, t3, t4, t5, t6, t7, t8, t9)).lower() for w in ("ghic", "garantat", "nan", "none", "kelly")), t9
assert K._zile(1) == "o zi" and K._zile(9) == "9 zile" and K._zile(20) == "20 de zile" and K._zile(119) == "119 zile" and K._zile(100) == "100 de zile"
print("OK contul curajos: casierul")
