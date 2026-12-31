"""Contul curajos, „Direcția”: companiile la jumătate de mărime lângă toate semnalele (regula contului), mărimea după valoarea contului și opțiunea cu puține poziții mari (`directia.json`: {"cate": 10}): alegerea,
histerezisul, limitele pe clasă și pe sens, lichiditatea, trecerea și întoarcerea. Fără rețea, fără ceasul calculatorului."""
import json, math, random, sys, tempfile, threading
from collections import Counter
from pathlib import Path
R = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(R), str(R / "tests")]
import numpy as np  # noqa: E402
from pariuai import directia_lenta as DL  # noqa: E402
from pariuai.cont_ai import date as DA  # noqa: E402
from pariuai.cont_ai.registru import Registru  # noqa: E402
from pariuai.curajos import companii as K, directie as D  # noqa: E402

D.minim.MINIM, D.PRAG_USD, D.RISC_POZITIE = 1.0, 25.0, 99.0      # aici se verifică semnalele, unul câte unul; pragul de 200 USD și plafonul de 3% risc pe poziție se verifică în test_curajos_directie.py

ZI, ORA, MIN = 86_400_000, 3_600_000, 60_000
Z0 = 20_832; T0 = Z0 * ZI + 30 * MIN                                    # o joi
aprox = lambda a, b, e=1e-6: abs(a - b) <= e

# ---------------------------------------------------------------- 1. alegerea
assert D.CATE == 0 and D.COMPANII == .5 and D.locuri(10) == (10, 15, 6, 7) and (D.MARE_MIN, D.MARE_MAX) == (1_500, 5_000) and [D.clasa(p) for p in ("PF_XBTUSD", "PF_PONSUSD", "PF_NVDAXUSD", "PF_SAMSUNGUSD", "PF_SPYXUSD", "PF_XAUUSD")] == ["monede"] * 2 + ["companii"] * 3 + ["metale și aur"]
def fise(*L): return {p: {"taria": t, "risc": 1.0, "sens": s, "clasa": c, "intra": i} for p, t, s, c, i in L}
def sir(pre, n, sus=.2, sens=lambda i: 1 if i % 2 else -1, cl="monede", intra=True): return [(f"{pre}{i:02d}", sus - i * .001, sens(i), cl, intra) for i in range(n)]
S = fise(*sir("m", 30), *sir("c", 10, .05, cl="companii")); L = D.alege(S, {}); assert L == [f"m{i:02d}" for i in range(6)] + [f"c{i:02d}" for i in range(4)], L      # cele mai tari 6 monede, apoi companiile, deși sunt mai slabe
S = fise(*sir("m", 30, sens=lambda i: -1 if i < 20 else 1), *sir("c", 10, .05, sens=lambda i: -1 if i < 8 else 1, cl="companii")); L = D.alege(S, {}); k = Counter(S[p]["sens"] for p in L); assert len(L) == 10 and k == {-1: 7, 1: 3} and Counter(S[p]["clasa"] for p in L) == {"monede": 6, "companii": 4}, L
S = fise(*sir("m", 8, sens=lambda i: -1 if i < 6 else 1), *sir("c", 5, .05, sens=lambda i: -1 if i < 4 else 1, cl="companii")); L = D.alege(S, {}); assert len(L) == 10 and not {"m04", "m05"} & set(L) and {"m06", "m07", "c04"} <= set(L), L      # al cincilea SHORT pe monede ar lăsa contul cu mai puține poziții: se sare
S = fise(*sir("m", 30, sens=lambda i: -1)); assert len(D.alege(S, {})) == 6 and D.alege({}, {}) == [] and len(D.alege(fise(*sir("m", 9, sens=lambda i: -1), *sir("c", 9, cl="companii", sens=lambda i: -1)), {})) == 7      # limitele nu se calcă, chiar dacă rămân locuri goale
rz = random.Random(8)
for _ in range(400):                                                    # pe liste întâmplătoare: limitele țin mereu, iar 10 se strâng oricând se poate
    n = rz.randint(1, 40); S = fise(*[(f"x{i}", rz.random(), rz.choice((1, -1)), rz.choice(("monede", "monede", "companii")), rz.random() < .8) for i in range(n)]); T_ = {p: x["sens"] * rz.choice((1, 1, -1)) for p, x in S.items() if rz.random() < .3}; L = D.alege(S, T_); k = Counter(x for p in L for x in (S[p]["clasa"], S[p]["sens"]))
    assert len(L) == len(set(L)) <= 10 and max([k[1], k[-1]]) <= 7 and max([k["monede"], k["companii"]]) <= 6 and all(S[p]["intra"] or T_.get(p) == S[p]["sens"] for p in L) and (T_ or len(L) == D._cel_mult([], [p for p in S if S[p]["intra"]], S, 10, 6, 7))
# ---------------------------------------------------------------- 2. histerezisul
S = fise(*sir("m", 30), *sir("c", 10, .05, cl="companii")); tin = {p: S[p]["sens"] for p in D.alege(S, {})}
def cu_loc(p, loc):                                                     # același semnal, căzut pe locul dat între toate
    L = sorted((q for q in S if q != p), key=lambda q: -S[q]["taria"]); a, b = S[L[loc - 2]]["taria"], S[L[loc - 1]]["taria"]; return {**S, p: {**S[p], "taria": (a + b) / 2}}
assert set(D.alege(cu_loc("m00", 11), tin)) == set(tin) == set(D.alege(cu_loc("m00", 15), tin)) and "m00" not in D.alege(cu_loc("m00", 16), tin) and "m06" in D.alege(cu_loc("m00", 16), tin)      # locul 15 rămâne, locul 16 iese și intră următoarea
assert "m00" not in D.alege(cu_loc("m00", 11), {}) and "m00" not in D.alege({**cu_loc("m00", 11), "m00": {**cu_loc("m00", 11)["m00"], "sens": -S["m00"]["sens"]}}, tin)      # neținută, sau cu sensul schimbat, nu are niciun drept
S2 = {**S, "c03": {**S["c03"], "taria": S["c04"]["taria"] - .0004}}; assert "c03" in D.alege(S2, tin) and "c03" not in D.alege(S2, {})      # și companiile se țin, deși între toate semnalele sunt abia pe locul 30: lista de 15 are aceleași limite
S3 = {**S, "m01": {**S["m01"], "intra": False}}; assert "m01" in D.alege(S3, tin) and "m01" not in D.alege(S3, {})      # pe o piață pe care nu se mai intră se poate rămâne
# ---------------------------------------------------------------- 3. mărimile și lichiditatea
L = [f"m{i}" for i in range(10)]; p_ = {p: 1 + i % 4 for i, p in enumerate(L)}; mare = dict.fromkeys(L, 1e9); u = D.marimi(L, p_, mare, 30_000, 1_500, 5_000); assert aprox(sum(u.values()), 30_000, .01) and min(u.values()) >= 1_500 and max(u.values()) <= 5_000 and u["m3"] > u["m2"] > u["m1"] > u["m0"]
u = D.marimi(L, p_, {**mare, "m3": 1_700}, 30_000, 1_500, 5_000); assert aprox(u["m3"], 1_700, .01) and aprox(sum(u.values()), 30_000, .01); assert set(D.marimi(L, p_, mare, 90_000, 1_500, 5_000).values()) == {5_000} and D.marimi([], {}, {}, 1, 1, 1) == {}
u = D.marimi(L, p_, mare, 6_100, 1_500, 5_000); assert list(u) == L[:5] and aprox(sum(u.values()), 6_100, .01) and list(D.marimi(L, p_, mare, 14_000, 1_500, 5_000)) == L and D.marimi(L, p_, mare, 1_000, 1_500, 5_000) == {}      # cont mic: mai puține poziții, nu mai mici de minim
su, ta = {"A": {"trend_saptamanal": .1}, "B": {"trend_saptamanal": -.1}, "C": {"trend_saptamanal": .1, "model2": -.5}}, {"trend_saptamanal": {}, "model2": {"C": 1.0}}; vo = {"A": .05, "B": .025, "C": .05}; plin = dict.fromkeys("ABC", 2e6)
def F(v24, tin=None, obis=None, **k): return D.semnale(su, ta, vo, obis or plin, {**plin, **v24}, tin or {}, 1_500, **k)
S, parte, duce = F({}); assert set(S) == {"A", "B"} and S["B"]["sens"] == -1 and aprox(parte["B"], 2 * parte["A"]) and duce["A"] == 20_000      # C: sursele se contrazic, singură nu merită; la siguranță egală, piața de două ori mai liniștită primește dublu
assert "A" not in F({"A": 149_000})[0] and F({"A": 150_000})[0]["A"]["intra"] and F({"A": 150_000})[2]["A"] == 1_500 and "A" not in F({}, spread={"A": 61.0})[0] and "A" not in F({}, oprite=("A",))[0]      # sub 150.000 USD pe zi nu încap 1.500: se sare
S, _x, duce = F({"A": 40_000}, {"A": 3_000.0}); assert not S["A"]["intra"] and duce["A"] == 3_000; S, _x, duce = F({"A": 200_000}, {"A": 3_000.0}); assert S["A"]["intra"] and duce["A"] == 3_000      # ținută, într-un weekend liniștit: rămâne cât e, nu crește
assert "A" not in F({"A": 40_000}, {"A": 3_000.0}, {**plin, "A": 60_000})[0] and "A" not in F({"A": 40_000}, {"A": -3_000.0})[0]      # piața a murit de tot, ori ținem sensul invers: iese

# ---------------------------------------------------------------- 4. companiile: aceeași regulă înghețată ca la monede
COMP = {"PF_NVDAXUSD": (.004, 300), "PF_MSTRXUSD": (-.006, 300), "PF_TSLAXUSD": (.003, 300), "PF_AAPLXUSD": (-.002, 300), "PF_SPYXUSD": (.002, 300), "PF_QQQXUSD": (.002, 300), "PF_COINXUSD": (.005, 150)}
def bare(p, zi):
    m, n = COMP[p]; r = random.Random(p); y, o = 100.0, []
    for z in range(Z0 - 300, zi): y *= math.exp(m + r.gauss(0, .008)); o.append((z, y, y, y, y, 1e6))
    return [x for x in o if x[0] >= Z0 - n]
Q = K.socoteala({p: bare(p, Z0) for p in COMP}, Z0); assert set(Q["piete"]) == set(COMP) - {"PF_COINXUSD"} and "22 din cele 26" in Q["afara"]["PF_COINXUSD"], (set(Q["piete"]), Q["afara"])
t = (Z0 // 7 - 1) * DL.W; sapt = lambda b: {z // 7 * DL.W: (c, 7e6) for z, _o, _h, _l, c, _v in b if z // 7 < Z0 // 7}; W_ = DL.tinte({p: sapt(bare(p, Z0)) for p in COMP}, t); assert set(W_) == set(Q["piete"]) and all(aprox(Q["piete"][p]["pondere"], x["pondere"] * 6 / 40) for p, x in W_.items()) and Q["piete"]["PF_NVDAXUSD"]["pondere"] > 0 > Q["piete"]["PF_MSTRXUSD"]["pondere"]
assert "ferestre spun LONG" in Q["piete"]["PF_NVDAXUSD"]["motiv"] and len(Q["piete"]["PF_SPYXUSD"]["r"]) == 60 and .005 < Q["piete"]["PF_SPYXUSD"]["vol"] < .012 and K.socoteala({p: bare(p, Z0 + 5) for p in COMP}, Z0 + 5)["piete"]["PF_NVDAXUSD"]["pondere"] == Q["piete"]["PF_NVDAXUSD"]["pondere"]      # între joi părerea nu se schimbă
cereri, mut, poarta = [], [], threading.Event()                   # poarta: în lumea falsă firul companiilor citește abia după ce minutul s-a hotărât, oricât de iute ar fi calculatorul
poarta.set()
def get(url):
    assert poarta.wait(20)
    p, q = url.split("/trade/")[1].split("/"); cereri.append(p); assert url.startswith("https://futures.kraken.com/api/charts/v1/trade/") and q.startswith("1d?from=")
    if mut: raise OSError("bursa tace")
    a, b = (int(x.split("=")[1]) // 86400 for x in q.split("?")[1].split("&")); return {"candles": [{"time": z * ZI, "open": o, "high": h, "low": l, "close": c, "volume": v / c} for z, o, h, l, c, v in bare(p, b) if z >= a]}
d = Path(tempfile.mkdtemp()); piete_ = [*COMP, "PF_XBTUSD", "PF_XAUUSD"]
def gata(k): k.fir.join(20); assert not k.fir.is_alive(); return k
k = K.Companii(d, get, dormi=lambda s: None); assert not k.gata(T0, piete_) and k.gata(T0, ["PF_XBTUSD"]); k.minut(T0, piete_); assert set(gata(k).semnale(Z0)) == set(Q["piete"]) and k.gata(T0, piete_) and sorted(cereri) == sorted(COMP) and k.eroare is None and not (d / "companii.json.tmp").exists()
k.minut(T0 + 2 * ORA, piete_); assert len(cereri) == 7; mut.append(1); k.minut(T0 + ZI - 28 * MIN, piete_); assert len(cereri) == 7; k.minut(T0 + ZI, piete_); assert set(gata(k).semnale(Z0 + 1)) == set(Q["piete"]) and "nu a venit la 7 din 7" in k.eroare      # o citire pe zi, la 5 minute după miezul nopții; bursa tace: rămâne părerea de ieri
n = len(cereri); k.minut(T0 + ZI + 10 * MIN, piete_); assert len(cereri) == n; k.minut(T0 + ZI + 30 * MIN, piete_); gata(k); assert len(cereri) == 2 * n - 7; x = K.Companii(d, get); assert x.semnale(Z0 + 8) and not x.semnale(Z0 + 9) and list(x.zile(Z0 + 2)["PF_SPYXUSD"][-2:]) == [0, 0] and len(x.zile(Z0 + 2)["PF_SPYXUSD"]) == 60
(d / "companii.json").write_text('{"versiune": 1, "pie', encoding="utf-8"); x = K.Companii(d, get); assert x.P == {}; x.minut(T0, piete_); gata(x); assert not x.gata(T0 + 9 * MIN, piete_) and x.gata(T0 + 10 * MIN, piete_); mut.clear()      # fără nicio părere, alegerea nu așteaptă la nesfârșit

# ---------------------------------------------------------------- 5. lumea falsă: registrul Contului AI cu 24 de monede, companiile de la bursă
SURSE = {"trend_btc_eth": "trend", "trend_saptamanal": "trend", "model2": "model", "model": "model"}; MON = ["PF_XBTUSD", "PF_ETHUSD"] + [f"PF_M{i}USD" for i in range(22)]


class Poz:
    def __init__(s, cant, mediu): s.cant, s.mediu = cant, mediu


class Piata:
    def __init__(s, pret): s.marcaj, s.spread_pb, s.vol24 = pret, 5.0, 1e7
    mijloc = property(lambda s: s.marcaj)
    def marja(s, usd, general=False): return .1, .05


class Cont:
    def __init__(s, piete): s.piete, s.poz, s.valoare = piete, {}, 10_000.0
    vechi = {}
    def net_total(s, j): return 0.0


class Lume:
    def __init__(s, cate=None, comp=COMP):
        s.d = Path(tempfile.mkdtemp()); (s.d / "cont_ai").mkdir(); (s.d / "curajos").mkdir(); s.f = s.d / "curajos" / "directia.json"; s.piete = {p: Piata(100.0 * (i + 1)) for i, p in enumerate([*MON, *comp])}; s.reg = Registru(s.d / "cont_ai" / "cont_ai.db"); r = random.Random(2)
        with DA.deschide(s.d / "cont_ai" / "piete.db") as c, c:
            for p in MON:
                y = 100.0
                for q in range(Z0 - 90, Z0 + 3): y *= math.exp(r.gauss(0, .04)); c.execute("INSERT INTO bare VALUES (?,?,?,?,?,?,?)", (p, q, y, y, y, y, 1e8))
        s.reg.scrie(T0 - ORA, [("start", {"capital": 10_000.0, "amprenta": "x", "m": {k: 0.0 for k in SURSE}, "surse": {k: {"familie": f, "parte": 1.0, "reducere": 1.0, "stare": "in_cont", "reguli": ""} for k, f in SURSE.items()}})])
        s.g = type("Gazda", (), {"indrazneala": 3, "loc": {}, "piete_oprite": frozenset()})(); s.g.cont = Cont(s.piete); s.j = s.jucator(); s.pe_drum, s.mutate, s.log = {}, Counter(), []
        if cate is not None: s.pune(cate)

    def pune(s, cate): s.f.write_text(json.dumps({"cate": cate}), encoding="utf-8")
    def jucator(s): j = D.Directia(s.piete, s.d / "curajos", {"date": s.d, "get": get}); j.gazda = s.g; j.companii.dormi = lambda x: None; return j
    def tinut(s): return {p: x.cant * s.piete[p].marcaj for (_j, p), x in s.g.cont.poz.items() if x.cant}
    def brut(s): return sum(map(abs, s.tinut().values()))

    def alege(s, zi, la, tare=(), volum=None):
        """Trendul: monedele pare LONG, cele impare SHORT; modelul 2 întărește monedele după număr: M0 cel mai mult, M21 cel mai puțin. `tare`: {moneda: de câte ori mai tare}"""
        pret = {p: s.piete[p].marcaj for p in MON}; sem = {p: (-1) ** i for i, p in enumerate(MON)}; W = {"trend_btc_eth": {"PF_XBTUSD": .4, "PF_ETHUSD": -.3}, "trend_saptamanal": {p: sem[p] * .02 for p in MON}, "model2": {p: sem[p] * .06 * (.93 ** i) * dict(tare).get(p, 1) for i, p in enumerate(MON[2:])}, "model": {}}
        s.reg.scrie(la, [("decizie", {"zi": zi, "pret": pret, "m": {k: .1 for k in SURSE}, "scala": {k: 0.0 for k in SURSE}, "cap_ref": 10_000.0, "piete": {p: {"vol": .04, "volum": (volum or {}).get(p, 1e8)} for p in MON}, "eligibile": 24, "erori": {}, "lipsa": [], "regim": {}, "motive": {k: {} for k in SURSE},
                                      "umbra": {k: {"u": {p: v * 10_000 / pret[p] for p, v in w.items()}, "cost": {}, "transe": [], "lipsa": 0, "memorie": {}} for k, w in W.items()}})])

    def minut(s, t, umple=6):
        """Un minut al gazdei: ce s-a cerut acum `umple` minute s-a umplut cu ordine care așteaptă"""
        poarta.clear()
        try: L = s.j.la_minut(t)
        finally: poarta.set()
        k = s.j.companii.fir
        if k is not None and k.is_alive(): k.join(20)
        for c in L:
            if c.prag_usd <= 10: s.pe_drum[c.piata] = (t, c); s.log.append(c)
        for p, (t1, c) in list(s.pe_drum.items()):
            if t - t1 >= umple * MIN: x = s.g.cont.poz.setdefault(("directia", p), Poz(0.0, 1.0)); s.mutate[p] += 1; x.cant, x.mediu = c.usd / s.piete[p].marcaj, s.piete[p].marcaj; del s.pe_drum[p]
        return [c for c in L if c.prag_usd <= 10]


# 6. contul gol: alegerea așteaptă un minut istoricul companiilor, apoi cere cele 10 poziții mari deodată, cu ordine care așteaptă
L = Lume(10); L.alege(Z0, T0 - MIN); assert L.minut(T0) == [] and L.minut(T0 + MIN, 0) and L.j.cate == 10; h = L.tinut(); U = L.j.detalii["usd"]; k = Counter(map(D.clasa, h)); assert len(h) == 10 and k["monede"] <= 6 and k["companii"] == 4 and Counter(u > 0 for u in h.values()).most_common(1)[0][1] <= 7, h
assert all(1_500 - 1 <= abs(u) <= 5_001 for u in h.values()) and all(c.intrare == "asteptare" and c.valabil_ms == 900_000 and c.insista and 50 < c.siguranta_pct < 60 and c.de_ce for c in L.log) and "ferestre spun" in next(c for c in L.log if c.piata in COMP).de_ce and {"PF_XBTUSD", "PF_ETHUSD"} < set(h)
V = Lume(); V.alege(Z0, T0 - MIN); V.minut(T0, 0); vechi = V.tinut(); assert V.j.cate == 0 and set(vechi) == set(MON) and aprox(V.brut(), L.brut(), 60), (V.brut(), L.brut())      # fără `directia.json`: toate semnalele; opțiunea cu 10 are aceeași expunere întreagă
e = L.j.ecran(); assert "10 poziții mari, cele mai sigure din 30 de semnale: 6 monede, 4 companii" in e["text"] and e["cate"] == 10 and "22 din cele 26" in e["companii"]["fara"]["PF_COINXUSD"] and json.dumps(e) and V.j.ecran()["cate"] == 0 and "24 de poziții pe zile, după trend și după cele două modele. Nu mai deschide nimic sub 1 USD. Expunere" in V.j.ecran()["text"]
c, x = L.j.cerere(), V.j.cerere(); assert aprox(c["brut_usd"], x["brut_usd"], 60) and aprox(c["abatere_zi_usd"], L.j.detalii["risc_dorit"] * 10_000, .01) and aprox(c["castig_zi_usd"], x["castig_zi_usd"], .1), (c, x, L.tinut())      # riscul e al celor 10; câștigul socotit nu trece de cel al tuturor semnalelor la aceeași expunere
# 6 bis. companiile intră la verificarea următoare, lângă toate semnalele, la jumătate din mărimea unei monede la fel de liniștite; monedele nu se mișcă
q = {c.piata: c for c in V.minut(T0 + ORA, 0)}; assert set(q) == set(Q["piete"]) and all(c.usd * Q["piete"][p]["pondere"] > 0 and "Trend săptămânal: " in c.de_ce and "ferestre spun" in c.de_ce and c.siguranta_pct > 50 for p, c in q.items()), {p: c.usd for p, c in q.items()}
su, tr_ = V.j.detalii["surse"], D.tarii("trend_saptamanal", {p: x["motiv"] for p, x in Q["piete"].items()}, Q["piete"], {}); assert all(aprox(su[p]["trend_saptamanal"], V.j.m["trend_saptamanal"] * .5 * .75 * x["pondere"] / tr_[p], 1e-12) for p, x in Q["piete"].items()) and aprox(q["PF_SPYXUSD"].usd / V.tinut()["PF_M0USD"], su["PF_SPYXUSD"]["trend_saptamanal"] / sum(su["PF_M0USD"].values()), .02)
assert "30 de poziții pe zile, după trend și după cele două modele, din care 6 companii. Nu mai deschide nimic sub 1 USD." in V.j.ecran()["text"]; st = json.loads(json.dumps(V.j.stare())); V.j = V.jucator(); (V.d / "curajos" / "companii.json").unlink(); V.j.companii.P = {}; V.j.reia(st); assert [V.minut(T0 + ORA + m * MIN) for m in (1, 2)] == [[], []]      # repornire fără istoricul lor: cele ținute așteaptă, nu se închid
su = V.j.companii.P; V.j.companii.P = {**su, "piete": {p: x for p, x in su["piete"].items() if p != "PF_SPYXUSD"}, "afara": {**su["afara"], "PF_SPYXUSD": "nu are o direcție clară"}}; q = V.minut(T0 + 2 * ORA, 0); assert [(c.piata, c.usd) for c in q] == [("PF_SPYXUSD", 0)] and q[0].de_ce == "Trendul săptămânal nu o mai ține: nu are o direcție clară."; V.j.companii.P = su; V.minut(T0 + 3 * ORA, 0); toate = V.tinut(); assert len(toate) == 30
# 6 ter. mărimea urmează valoarea contului, nu 10.000 fix: la 50.000 fiecare poziție e de cinci ori mai mare; limita de volum rămâne în USD, iar ce taie ea nu se mută pe alte piețe
def la(valoare, volum=None):
    X = Lume(); X.g.cont.valoare = valoare; X.alege(Z0, T0 - MIN, volum=volum); X.minut(T0); X.pe_drum.clear(); X.j.de_facut = True; X.minut(T0 + MIN, 0); return X
a, b, c = la(10_000.0), la(50_000.0), la(50_000.0, {"PF_M0USD": 2e5, "PF_M1USD": 1e5}); ha, hb, hc = a.tinut(), b.tinut(), c.tinut(); assert len(ha) == 30 and set(ha) == set(hb) and all(aprox(hb[p], 5 * ha[p], .01) for p in ha) and aprox(b.j.detalii["levier"], a.j.detalii["levier"], 1e-9) and aprox(b.j.cerere()["brut_usd"], 5 * a.j.cerere()["brut_usd"], .1)
assert abs(hb["PF_M0USD"]) > 2_000 and aprox(hc["PF_M0USD"], 2_000, .01) and aprox(hc["PF_M1USD"], -1_000, .01) and c.j.detalii["lichiditate"] == ["PF_M0USD", "PF_M1USD"] and all(aprox(hc[p], hb[p], .01) for p in hb if p not in ("PF_M0USD", "PF_M1USD"))
# 7. în aceeași zi, ora de verificare nu mută nimic; o moneda ajunsă pe locul 12 rămâne, iar una care și-a pierdut semnalul face loc altei singure poziții
for m in range(2, 60 * 5): assert L.minut(T0 + m * MIN) == [], m
al = [p for p in U if p.startswith("PF_M")]; ies = al[-1]; L.alege(Z0, T0 + 5 * ORA, {ies: .72}); q = L.minut(T0 + 5 * ORA + MIN); assert ies in L.j.detalii["usd"] and {c.piata for c in q} <= set(U), (ies, [(c.piata, c.usd) for c in q])
L.alege(Z0, T0 + 6 * ORA, {ies: -.5}); q = {c.piata: c.usd for c in (x for m in range(1, 20) for x in L.minut(T0 + 6 * ORA + m * MIN))}; nou = set(L.tinut()) - set(U); assert q[ies] == 0 and len(nou) == 1 and len(L.tinut()) == 10 and set(U) - set(L.tinut()) == {ies}, (q, nou)
# 8. repornire la mijloc: starea trece prin JSON și nu se repetă niciun ordin
st = json.loads(json.dumps(L.j.stare())); L.j = L.jucator(); L.j.reia(st); assert L.j.alese and L.minut(T0 + 7 * ORA) == []

vechi = toate
# ---------------------------------------------------------------- 9. trecerea de la toate semnalele la 10: o singură mutare pe piață, sub o oră, fără expunere dublă; la fel și întoarcerea
def trece(V, cate, t, umple):
    V.log.clear(); V.mutate.clear(); V.pune(cate); vf, gata_la = V.brut(), None; inainte = V.brut(); prima = None
    for m in range(1, 90):
        q = V.minut(t + m * MIN, umple); prima = prima or q; vf = max(vf, V.brut())
        if V.log and not V.pe_drum and not V.j.la_rand and gata_la is None: gata_la = m
    assert gata_la is not None and gata_la <= 60 and max(V.mutate.values()) == 1 and vf <= 1.26 * max(inainte, V.j.detalii["brut"]), (gata_la, V.mutate.most_common(3), vf, inainte); return prima
q = trece(V, 10, T0 + 4 * ORA, 15); h = V.tinut(); assert len(h) == 10 and set(h) & set(COMP) and all(1_490 <= abs(u) <= 5_001 for u in h.values()), h
assert sum(c.usd == 0 for c in V.log) == 30 - len(set(h) & set(vechi)) and all(c.usd == 0 for c in V.log if c.piata not in h) and all("cele mai sigure 10" in c.de_ce for c in V.log if c.usd == 0) and all(abs(h[p]) >= .7 * abs(vechi[p]) and h[p] * vechi[p] > 0 for p in set(h) & set(vechi))      # ce rămâne nu se închide ca să se deschidă din nou
trece(V, 0, T0 + 6 * ORA, 15); h = V.tinut(); assert set(h) == set(vechi) and all(abs(h[p] / vechi[p] - 1) < .31 for p in h)      # {"cate": 0}: înapoi la toate semnalele
# 10. fișierul se citește pe viu: greșit sau scris pe jumătate nu schimbă nimic; lipsă sau fără cheie = toate semnalele; alt număr merge cu aceleași proporții
V.pune(10); V.minut(T0 + 8 * ORA); assert V.j.cate == 10
for rau in ('{"cate": 1', "[]", '{"cate": "zece"}', '{"cate": -3}', '{"cate": 500}', '{"cate": true}', ""):
    V.f.write_text(rau, encoding="utf-8"); V.minut(T0 + 8 * ORA); assert V.j.cate == 10, rau
V.f.write_text('\ufeff{"cate": 5}', encoding="utf-8"); V.minut(T0 + 8 * ORA + MIN); assert V.j.cate == 5 and D.locuri(5) == (5, 8, 3, 4) and len(V.j.detalii["usd"]) == 5; V.f.write_text("{}", encoding="utf-8"); V.minut(T0 + 8 * ORA + 2 * MIN); assert V.j.cate == 0; V.pune(10); V.minut(T0 + 8 * ORA + 3 * MIN); V.f.unlink(); V.minut(T0 + 8 * ORA + 4 * MIN); assert V.j.cate == 0
# 11. starea lăsată de versiunea dinainte (fără „cate”): la pornire nu se mută nimic din monede; cu {"cate": 10} se trece la 10, pe pozițiile adevărate din cont
Z = Lume(); Z.alege(Z0, T0 - MIN); Z.minut(T0, 0); st = {k: v for k, v in json.loads(json.dumps(Z.j.stare())).items() if k not in ("cate", "alese")}; Z.j = Z.jucator(); Z.j.reia(st); q = Z.minut(T0 + MIN); assert {c.piata for c in q} <= set(COMP), q; Z.pe_drum.clear()
Z = Lume(); Z.alege(Z0, T0 - MIN); Z.minut(T0, 0); Z.pune(10); Z.j = Z.jucator(); Z.j.companii.P = {}; Z.j.reia(st); Z.mutate.clear(); assert Z.minut(T0 + MIN) == []
for m in range(2, 60): Z.minut(T0 + m * MIN)
assert len(Z.tinut()) == 10 and max(Z.mutate.values()) == 1
# 12. viața nouă o ia de la capăt cu 10; un ordin neumplut al unei piețe care nu mai e aleasă se retrage; piață oprită din comenzi sau subțire: nu intră; loc mai puțin de la gazdă: încape în el
Z.g.cont.poz.clear(); Z.j.viata_noua(T0 + ORA); assert len(Z.minut(T0 + ORA, 99)) == 10; p = next(p for p in reversed(Z.j.detalii["usd"]) if p in COMP); Z.g.piete_oprite = frozenset([p]); Z.j.de_facut = True; q = {c.piata: c.usd for c in Z.minut(T0 + ORA + MIN, 99)}; assert q[p] == 0 and p not in Z.j.detalii["usd"], (p, q)
Y = Lume(10); Y.piete["PF_XBTUSD"].vol24 = 100_000; Y.piete["PF_NVDAXUSD"].vol24 = 200_000; Y.alege(Z0, T0 - MIN); Y.minut(T0); Y.minut(T0 + MIN, 0); h = Y.tinut(); assert "PF_XBTUSD" not in h and len(h) == 10 and abs(h.get("PF_NVDAXUSD", 0)) <= 2_000.01, h
Y.g.loc = {"directia": 9_000.0}; Y.j.de_facut = True; Y.minut(T0 + 2 * MIN, 0); assert aprox(Y.brut(), 9_000, 5) and len(Y.tinut()) == 7 and all(abs(u) >= 1_200 for u in Y.tinut().values()) and Y.j.detalii["taiat_de"] == "levier" and Y.j.cerere()["brut_usd"] > 20_000, Y.tinut()
# 13. contul mare: și pozițiile cresc odată cu el
Y.g.loc, Y.g.cont.valoare = {}, 20_000.0; Y.g.cont.poz.clear(); Y.j.viata_noua(T0); Y.minut(T0 + 3 * MIN, 0); assert 1.8 < Y.brut() / L.brut() < 2.2 and all(2_990 <= abs(u) <= 10_001 for u in Y.tinut().values())
# viață nouă cu de cinci ori mai mulți bani: cererea de la contul vechi se uită, deci prima socoteală e deja la mărimea nouă
N = Lume(); N.alege(Z0, T0 - MIN); N.minut(T0, 0); b = N.brut(); assert N.j.cerere()["brut_usd"] > 0; N.g.cont.valoare = 50_000.0; N.g.cont.poz.clear(); N.j.viata_noua(T0); assert N.j.cerere() is None and json.dumps(N.j.ecran()); N.minut(T0 + 3 * MIN, 0); assert 3.5 < N.brut() / b < 5.6, N.brut() / b
# 7 bis. la un cont mare volumele taie multe poziții: cererea și locul primit sunt deja tăiate, deci o cerere cât cea de acum o oră nu e o tăiere (altfel toate pozițiile coborau și urcau cu o șesime, din oră în oră)
W = Lume(); W.g.cont.valoare = 50_000.0; mic = {p: 4e5 for p in MON[2:14]}; W.alege(Z0, T0 - MIN, volum=mic); W.minut(T0, 0); b = W.brut(); tine = W.tinut()
assert len(W.j.detalii["lichiditate"]) >= 8, W.j.detalii["lichiditate"]
for ora in range(1, 5):
    W.g.loc = {"directia": W.j.cerere()["brut_usd"]}; W.alege(Z0, T0 + ora * ORA - 5 * MIN, volum={p: x * (1 + .01 * ora) for p, x in mic.items()}); W.minut(T0 + ora * ORA, 0)
    if ora > 1: assert aprox(W.brut(), b, .03 * b) and W.j.detalii["taiat_de"] is None, (ora, W.brut(), b)      # ora 1: intră și companiile
    b = W.brut()
W.g.loc = {"directia": .5 * W.j.cerere()["brut_usd"]}; W.minut(T0 + 5 * ORA, 0); assert aprox(W.brut(), .5 * b, .03 * b) and W.j.detalii["taiat_de"] == "levier"      # o tăiere adevărată: toate la fel

# ---------------------------------------------------------------- 14. prin gazda întreagă, pe registrul înregistrat (FET și MON, 04.11.2026)
try:
    from flux_curajos import LIM, CeasFals, Flux, piete, reia
    from pariuai.curajos import ecran as E, convingere as C
    from pariuai.curajos.proces import Proces
except ImportError as e:
    print("sărit: lipsește gazda contului curajos", e); sys.exit(0)
FL = Flux(); d = Path(tempfile.mkdtemp()) / "date"; (d / "cont_ai").mkdir(parents=True); (d / "curajos").mkdir(); (d / "curajos" / "directia.json").write_text('{"cate": 10}', encoding="utf-8"); zi = FL.t0 // ZI; FET, MONU = "PF_FETUSD", "PF_MONUSD"; pret = {p: next(x[5] for x in FL.L if x[1] == 2 and x[2] == i) for i, p in enumerate(FL.simboluri)}; r = random.Random(3)
with DA.deschide(d / "cont_ai" / "piete.db") as c, c:
    for p in FL.simboluri:
        y = pret[p]
        for q in range(zi - 90, zi): y *= math.exp(r.gauss(0, .05)); c.execute("INSERT INTO bare VALUES (?,?,?,?,?,?,?)", (p, q, y, y, y, y, 1e8))
reg = Registru(d / "cont_ai" / "cont_ai.db"); reg.scrie(FL.t0 - ZI, [("start", {"capital": 1e4, "amprenta": "x", "m": {k: 0.0 for k in SURSE}, "surse": {k: {"familie": f, "parte": 1.0, "reducere": 1.0, "stare": "in_cont", "reguli": ""} for k, f in SURSE.items()}})])
reg.scrie(FL.t0 - 600_000, [("decizie", {"zi": zi, "pret": pret, "m": {k: .1 for k in SURSE}, "scala": {k: 0.0 for k in SURSE}, "cap_ref": 1e4, "piete": {p: {"vol": .05, "volum": 1e8} for p in pret}, "eligibile": 2, "erori": {}, "lipsa": [], "regim": {}, "motive": {k: {} for k in SURSE},
    "umbra": {k: {"u": ({FET: .06 * 1e4 / pret[FET], MONU: -.06 * 1e4 / pret[MONU]} if k in ("trend_saptamanal", "model2") else {}), "cost": {}, "transe": [], "lipsa": 0, "memorie": {}} for k in SURSE}})])
Zp = piete(FL)
for p in Zp.values(): p.vol24 = 4e5
ceas = CeasFals(FL.t0); P = Proces(d / "curajos", date=d, piete=Zp, ceas=ceas, lim=LIM, jucatori=("directie",), brate=False, prudent=False); reia(P, FL, ceas, pana_la=FL.t0 + 25 * MIN); j = P.casa.jucatori["directia"]
h = {p: x.cant * (P.piete[p].marcaj or x.mediu) for (q, p), x in P.casa.cont.poz.items() if q == "directia" and x.cant}; assert j.cate == 10 and set(h) == {FET, MONU} and h[FET] > 0 > h[MONU] and all(1_400 < abs(u) < 5_100 for u in h.values()) and not P.casa.opriti and not [e for e in P.erori if "irec" in e], (h, list(P.erori))
T_ = E.treptele(P)[2]["text"]; assert "cu puține poziții mari" in T_ and "74% șanse" in T_ and C.treapta_directiei(3)["jumatate"] == 14; j.cate = 0; assert "14% șanse" in E.treptele(P)[2]["text"]
# 15. gazda întreagă, contul de azi: cu 10.000 și cu 50.000 USD, aceeași expunere, poziții de cinci ori mai mari
o = {}
for capital in (10_000.0, 50_000.0):
    x = d / f"curajos_{capital:.0f}"; x.mkdir(); ceas = CeasFals(FL.t0); P = Proces(x, date=d, piete=piete(FL), ceas=ceas, lim=LIM, capital=capital, jucatori=("directie",), brate=False, prudent=False); reia(P, FL, ceas, pana_la=FL.t0 + 3 * MIN); j = P.casa.jucatori["directia"]; assert j.cate == 0 and aprox(P.casa.cont.valoare / capital, 1, .01) and not P.casa.opriti; o[capital] = j.detalii
assert all(aprox(o[5e4]["usd"][p] / o[1e4]["usd"][p], 5, .1) for p in (FET, MONU)) and aprox(o[5e4]["levier"], o[1e4]["levier"], .03), {k: (x["usd"], x["levier"]) for k, x in o.items()}
print("OK contul curajos: direcția, companiile și opțiunea cu puține poziții mari")
