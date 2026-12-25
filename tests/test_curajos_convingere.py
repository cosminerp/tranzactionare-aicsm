"""Contul curajos: cât punem într-o tranzacție. Cazuri pe care le poate verifica oricine cu creionul; fără rețea, fără ceas."""
import json, math, random, sys
from pathlib import Path
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R))
from pariuai.curajos import convingere as C  # noqa: E402

aprox = lambda a, b, e=1e-6: abs(a - b) <= e


class Cont:
    """10.000 USD liberi, cu levierul dat de bursă (10 în Europa)"""
    def __init__(s, valoare=10_000.0, libera=None, levier=10.0): s.valoare, s.marja_libera, s.levier = valoare, valoare if libera is None else libera, levier
    def levier_max(s, piata): return s.levier


def op(mu, sd, stop, tinta=None, orizont=60.0, n=10**9, t=1e6, **k): return C.Oportunitate("proba", "PF_XBTUSD", 1, 0, mu, sd, orizont, stop, tinta, n_dovezi=n, t_sursa=t, **k)


# 1. La „dublezi sau pierzi tot”, treapta 3: 55% → 10% din cont, 60% → 20%, 80% → 60%, 100% → tot. Sub 50% sau la 50% fix nu se pune nimic.
for p, parte in ((.55, .10), (.60, .20), (.80, .60), (1.0, 1.0), (.50, 0.0), (.40, 0.0)):
    mu, sd = C.din_siguranta(p, 10_000, 10_000); h = C.hotaraste(op(mu, max(sd, 1e-6), 10_000, 10_000), Cont(), 3)
    assert aprox(h["usd"], 10_000 * parte, 1) and aprox(h["risc_pct"], 100 * parte, .02), (p, h)
    if parte: assert aprox(h["siguranta_pct"], 100 * p, .11), (p, h)
# treptele: un sfert, jumătate, întreg, o dată și jumătate, de două ori
mu, sd = C.din_siguranta(.55, 10_000, 10_000); assert [round(C.hotaraste(op(mu, sd, 10_000, 10_000), Cont(), i)["risc_pct"], 1) for i in (1, 2, 3, 4, 5)] == [2.5, 5.0, 10.0, 15.0, 20.0]

# 2. Semnal zero → zero. Câștig sub costuri → zero. Sursă fără dovezi → zero, oricât de tare ar fi semnalul.
for o in (op(0, 50, 40), op(-3, 50, 40), op(30, 50, 40, n=0), op(30, 50, 40, t=1.0), op(30, 50, 40, t=.5)):
    h = C.hotaraste(o, Cont(), 5); assert h["usd"] == 0 and h["motiv"], h
assert C.dovada(0) == 0 and aprox(C.dovada(30, 1e6), .5, 1e-9) and aprox(C.dovada(10**9, 2), .75, 1e-6) and C.dovada(10**9) == .5 * 10**9 / (10**9 + 30) and C.dovada(100, 3) < C.dovada(1000, 3) < 1

# 3. Levierul vine singur din stop și orizont: stop de 0,4% și un minut → 10×, cât dă bursa în Europa; o poziție de 5 zile pe o monedă agitată → sub 3×, pe Bitcoin sub 6×.
h = C.hotaraste(op(20, 40, 40), Cont(), 3); assert h["levier"] == 10 and h["taiat_de"] == "levier" and aprox(h["usd"], 50_000, 1) and aprox(h["marja_usd"], 5_000, 1) and aprox(h["risc_pct"], 2.0, .01), h      # de 5 ori contul, cu jumătate din el drept marjă; la stop pierde numai 2%
moneda, btc = C.levier_sigur(800, 1200, .05, 10), C.levier_sigur(500, 450, .05, 10); assert 1 <= moneda < 3 < btc < 6, (moneda, btc)
assert C.levier_sigur(40, 40, .005, 100) > 40 and C.levier_sigur(None, 5000, .05, 10) == 1.0 and C.levier_sigur(40, 40, .05, 5) == 5      # tabelul general lasă mai mult; plafonul bursei nu se trece
for stop, ab in ((40, 40), (300, 200), (900, 1500), (900, 100)):                    # lichidarea vine mereu după stop și după 3 abateri
    l = C.levier_sigur(stop, ab, .05, 10); assert 1 / l - .05 >= max(1.5 * stop, 3 * ab) / 1e4 - 1e-9

# 4. Peste 2 × Kelly nu se trece niciodată: nici la treapta 5, nici cu o treaptă greșită, nici dacă până acum a ieșit mai bine decât am zis.
class Norocos:
    def corectie(s, j): return 1.25
    def siguranta(s, j, p): return p
k = C.kelly(mu, sd)
for i, cal in ((5, None), (99, None), (5, Norocos()), (4, Norocos())): assert C.hotaraste(op(mu, sd, 10_000, 10_000), Cont(), i, cal)["usd"] <= 2 * k * 10_000 + 1e-6
assert max(C.KELLY.values()) == C.KELLY_MAX == 2 and aprox(C.crestere_zi_pct(1.9, 2), 0, 1e-9) and C.crestere_zi_pct(1.9, 1) > C.crestere_zi_pct(1.9, 1.5) > 0 > C.crestere_zi_pct(1.9, 2.5) and aprox(C.crestere_zi_pct(1.9, 1), .496, .002)

# 5. Ce taie: registrul subțire, marja ocupată, partea jucătorului; și se scrie de cine. Fără loc deloc → zero.
b = op(mu, sd, 10_000, 10_000)
for k_, o, ct, extra in (("lichiditate", op(mu, sd, 10_000, 10_000, usd_max=300), Cont(), {}), ("marja", b, Cont(libera=400), {}), ("levier", b, Cont(), {"loc_usd": 250})):
    h = C.hotaraste(o, ct, 3, **extra); assert h["taiat_de"] == k_ and 200 < h["usd"] <= 400, (k_, h)
assert C.hotaraste(b, Cont(libera=0), 3)["usd"] == 0 and C.hotaraste(b, Cont(), 3, loc_usd=0)["usd"] == 0 and C.hotaraste(b, Cont(valoare=0), 3)["usd"] == 0
assert C.hotaraste(b, Cont(), 3, impreuna=5)["usd"] < .5 * C.hotaraste(b, Cont(), 3)["usd"]      # cinci la fel, deja deschise în același sens: câștigă și pierd împreună

# 6. Marja bursei: în Europa cel mult 10×, oricât lasă tabelul general; treapta 5 folosește tabelul general; pozițiile mari cer mai multă marjă.
tr = lambda *x: [{"numNonContractUnits": a, "initialMargin": i, "maintenanceMargin": i / 2} for a, i in x]
F = {"marginLevels": tr((0, .01), (50_000, .02), (1_000_000, .2)), "marginSchedules": {"europa": {"retail": tr((0, .1), (30_000, .2)), "professional": tr((0, .05))}}}
assert C.trepte_marja(F, 3)[0] == (0, .1, .05) and C.trepte_marja(F, 5)[0] == (0, .01, .005) and C.marja(C.trepte_marja(F, 4), 40_000) == (.2, .1) and C.marja(C.trepte_marja(F, 4), 29_999) == (.1, .05) and C.trepte_marja(None, 3) == C.trepte_marja({}, 5) == C.FARA_TABEL
class Piata:
    def marja(s, usd, general=False): return C.marja(C.trepte_marja(F, 5 if general else 3), usd)
def cont_bursa(general): x = Cont(); x.piete, x.general = {"PF_XBTUSD": Piata()}, general; return x
a, g = C.hotaraste(op(20, 40, 40), cont_bursa(True), 4), C.hotaraste(op(20, 40, 40), cont_bursa(True), 5)
assert C.hotaraste(op(20, 40, 40), Cont(levier=100), 4)["levier"] == 10 and a["levier"] <= 10 and a["usd"] * .1 <= 10_000 + 1e-6 and g["levier"] > 20 and g["usd"] >= 1.99 * a["usd"], (a, g)      # la treapta 4 rămâne limita europeană chiar dacă tabelul contului e cel general
assert all(x["usd"] * F_[0] <= 10_000 * (1 + 1e-6) for x, F_ in ((a, C.marja(C.trepte_marja(F, 3), a["usd"])), (g, C.marja(C.trepte_marja(F, 5), g["usd"]))))      # marja cerută de bursă la mărimea aleasă încape în cont

# 7. Siguranța: cu stop și țintă, câte din două; fără ele, din câștig și abatere. Micșorată după dovezi.
assert aprox(C.siguranta(0, 100), .5) and aprox(C.siguranta(100, 100), .8413, 1e-4) and aprox(C.siguranta(*C.din_siguranta(.7, 30, 60), 1.0, 60, 30), .7, 1e-9) and C.siguranta(100, 100, .5) < C.siguranta(100, 100) and C.siguranta(100, 100, (0, None)) == .5

# 8. Calibrarea pornește neutru. Dacă zicem 60% și ies 50%, siguranța arătată coboară, iar mărimea se micșorează; dacă se adeverește, nu se schimbă; o serie norocoasă nu umflă peste 1,25.
def joaca(p_adevarat, n, seed=1):
    r, c, (m, s) = random.Random(seed), C.Calibrare(), C.din_siguranta(.6, 50, 50)
    for _ in range(n): h = C.hotaraste(op(m, s, 50, 50), Cont(), 3, c); c.noteaza("proba", h, 50 if r.random() < p_adevarat else -50)
    return c, C.hotaraste(op(m, s, 50, 50), Cont(), 3, c)
gol = C.Calibrare(); assert gol.corectie("x") == 1.0 and gol.siguranta("x", .57) == .57 and gol.tabel() == []
c, h = joaca(.5, 1500); assert .1 <= c.corectie("proba") < .3 and 47 < h["siguranta_pct"] < 53 and aprox(h["siguranta_bruta_pct"], 60, .01), (c.corectie("proba"), h)
c2, h2 = joaca(.6, 1500); assert .8 < c2.corectie("proba") < 1.2 and 57 < h2["siguranta_pct"] < 63, (c2.corectie("proba"), h2)
c3, h3 = joaca(.9, 600); assert c3.corectie("proba") == 1.25 and h3["siguranta_pct"] > 80 and c.corectie("altul") == 1.0
c4, _ = joaca(.5, 5); assert .75 < c4.corectie("proba") < 1.25                                       # cinci rezultate nu schimbă mare lucru
r = random.Random(8); c5 = C.Calibrare()                                                              # greșit numai pe o treaptă: se corectează treapta aceea, nu tot jucătorul
for k5 in range(4000): p5, ad = ((.56, .70), (.76, .62))[k5 % 2]; m5, s5 = C.din_siguranta(p5, 50, 50); c5.noteaza("doi", {"mu_pb": m5, "sd_pb": s5, "siguranta_pct": 100 * p5}, 50 if r.random() < ad else -50)
assert c5.siguranta("doi", .56) > .64 and c5.siguranta("doi", .76) < .69, (c5.siguranta("doi", .56), c5.siguranta("doi", .76))
t = c.tabel("proba"); assert sum(x["n"] for x in t) == 1500 and all(set(x) == {"de_la", "pana_la", "zis_pct", "iesit_pct", "n"} and x["de_la"] <= x["zis_pct"] <= x["pana_la"] for x in t) and c.tabel("altul") == []
d = C.Calibrare(); d.reia(json.loads(json.dumps(c.stare()))); assert d.tabel() == t and d.corectie("proba") == c.corectie("proba"); d.reia(None); d.reia({"versiune": 9}); assert d.tabel() == t
c.noteaza("proba", {"mu_pb": 1, "sd_pb": 0, "siguranta_pct": 50}, 3); c.noteaza("proba", {"mu_pb": 1, "sd_pb": 1, "siguranta_pct": 50}, math.nan); assert c.tabel("proba") == t

# 9. Puterea unui portofoliu: puține zile spun puțin; ce știam dinainte cântărește; fără avantaj, zero.
zi = .66 / 365 ** .5
assert C.putere_an(0, 0, 0, .66, .28) == .66 and .66 < C.putere_an(3 * zi, 1, 100, .66, .28) < .75 and C.putere_an(3 * zi, 1, 365 * 50, .66, .28) > 1.6      # 100 de zile foarte bune o mută cu câteva sutimi
assert aprox(C.putere_an(1.0 / 365 ** .5, 1, 365 * 4), .5, 1e-9) and 7 < C.putere_an(12.9 / 365 ** .5, 1, 31, 0, C.FEL_PUTERE["minute"]) < 10 and C.putere_an(12.9 / 365 ** .5, 1, 31) < .4
m = C.putere_portofoliu(.001, .02, 10**9); assert aprox(m, .001 / .02 ** 2, 1e-3) and C.putere_portofoliu(-.001, .02, 500) == 0 == C.putere_portofoliu(.001, .02, 3) == C.putere_portofoliu(.001, 0, 500) and aprox(C.oscilatie_zi(.66, 3), .0345, 1e-4)
x = C.putere_masurata([.001] * 5); assert x["masurata"] is None and "20 de zile" in x["text"]; r = random.Random(3); y = C.putere_masurata([r.gauss(.002, .03) for _ in range(400)] + [None]); assert y["masurata"] is not None and y["zile"] == 400 and aprox(y["nesiguranta"], .96, .01)

# 10. Împărțirea contului: cât încap, toți iau tot; când nu încap, cine aduce mai mult pe locul ocupat e tăiat mai puțin; un jucător nou și bun își face loc singur; limita nu se trece niciodată.
D, P, V = dict(jucator="directia", brut_usd=34_000, castig_zi_usd=12), dict(jucator="plasa", brut_usd=15_000, castig_zi_usd=30), dict(jucator="vanator", brut_usd=20_000, castig_zi_usd=60)
q = C.imparte(10_000, [D, P], 3); assert q["directia"]["parte"] == q["plasa"]["parte"] == 1.0
q = C.imparte(10_000, [D, P, V], 3); assert q["vanator"]["parte"] > q["plasa"]["parte"] > q["directia"]["parte"] > 0 and aprox(sum(x["brut_usd"] for x in q.values()), 50_000, 1), q
q5 = C.imparte(10_000, [D, P, V], 5); assert all(x["parte"] == 1 for x in q5.values()) and C.imparte(10_000, [D], 1)["directia"]["brut_usd"] == 34_000
z = C.imparte(10_000, [D, dict(jucator="slab", brut_usd=5_000, castig_zi_usd=-1), dict(jucator="gol", brut_usd=0, castig_zi_usd=0)], 3); assert z["slab"]["parte"] == 0 and z["directia"]["parte"] == 1 and C.imparte(0, [D], 3)["directia"]["brut_usd"] == 0 and C.imparte(10_000, [], 3) == {}
w = C.imparte(10_000, [dict(jucator="a", brut_usd=20_000, marja_usd=8_000, castig_zi_usd=5), dict(jucator="b", brut_usd=20_000, marja_usd=8_000, castig_zi_usd=5)], 3); assert aprox(w["a"]["marja_usd"] + w["b"]["marja_usd"], 9_000, 1) and aprox(w["a"]["parte"], w["b"]["parte"])      # aici strânge marja, nu expunerea
# plasa mare la treapta 3 pierde 7.350 USD la clipa cea mai rea a unei zile ca 10.10.2025, direcția 3.000: împreună ar lichida contul, deci amândoi se strâng până trece viu prin ea; la treapta 4 nu se mai promite asta
G = [dict(jucator="plasa", brut_usd=15_000, castig_zi_usd=16, pierdere_soc_usd=7_350), dict(jucator="directia", brut_usd=34_000, castig_zi_usd=12, pierdere_soc_usd=3_000)]; q = C.imparte(10_000, G, 3); ramas = 10_000 - sum(x["pierdere_soc_usd"] * q[x["jucator"]]["parte"] for x in G)
assert aprox(ramas, .05 * sum(x["brut_usd"] for x in q.values()), 1) and .6 < q["plasa"]["parte"] < q["directia"]["parte"] < .9 and all(x["parte"] == 1 for x in C.imparte(10_000, G, 4).values()), q
val = lambda a: sum(x["castig_zi_usd"] * (y - y * y / 2) for x, y in zip(G, a)); incape = lambda a: sum(y * x["brut_usd"] for x, y in zip(G, a)) <= 50_000 and sum(y * (x["pierdere_soc_usd"] + .05 * x["brut_usd"]) for x, y in zip(G, a)) <= 10_000
assert val([q["plasa"]["parte"], q["directia"]["parte"]]) >= max(val((a / 100, b / 100)) for a in range(101) for b in range(101) if incape((a / 100, b / 100))) - 1e-6      # nicio altă împărțire în trepte de 1% nu crește contul mai repede
r = random.Random(5)
for _ in range(300):
    i, L = r.randint(1, 5), [dict(jucator=str(j), brut_usd=r.uniform(0, 90_000), castig_zi_usd=r.uniform(-5, 80), marja_usd=r.choice([None, r.uniform(0, 9_000)]), pierdere_soc_usd=r.uniform(-900, 9_000)) for j in range(r.randint(1, 6))]; s = C.imparte(10_000, L, i)
    assert i > 3 or sum(max(x["pierdere_soc_usd"], 0) * s[x["jucator"]]["parte"] for x in L) + .05 * sum(x["brut_usd"] for x in s.values()) <= 10_000 * (1 + 1e-6)
    assert sum(x["brut_usd"] for x in s.values()) <= C.PLAFON_BRUT[i] * 10_000 * (1 + 1e-6) and sum(x["marja_usd"] for x in s.values()) <= 9_000 * (1 + 1e-6) and all(0 <= x["parte"] <= 1 for x in s.values())

# 11. Textul treptelor: în bani, cinstit, fără promisiuni
T = [C.text_treapta(i, 10_000) for i in range(1, 6)]; assert "310 USD" in T[2] and "14%" in T[2] and "1.400 USD" in T[2] and "lichidat" in T[4] and "lichidat" not in T[2] and "2.900 USD" in C.text_treapta(3, 10_000, 1_500) and not any(x in " ".join(T).lower() for x in ("ghic", "garantat", "sigur "))
assert [C.TREPTE[i]["mijloc"] for i in (3, 4, 5)] == sorted((C.TREPTE[i]["mijloc"] for i in (3, 4, 5)), reverse=True) and list(C.PLAFON_BRUT.values()) == [5, 5, 5, 7.5, 10]
print("OK contul curajos: convingerea")
