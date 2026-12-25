"""Contul AI, sursele și calculul zilnic: date aduse pe rând, nimic din viitor, paritate cu regulile înghețate și cu studiul, proces separat real (și pe Windows). Fără rețea."""
import json, math, random, subprocess, sys, tempfile, time
from pathlib import Path
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R))
from pariuai import cont_ai as M, directia_lenta  # noqa: E402
from pariuai.cont_ai import calcul as C, cotatii as Q, date as D, ponderi, regula, siguranta, surse  # noqa: E402
from pariuai.cont_ai.surse import finantare as SF, finantare_f7 as F7  # noqa: E402
from pariuai.model_zilnic import calcul as MZ, registru as MR, trasaturi as MT, univers as U  # noqa: E402

ZI = 86_400; Z0 = 20_815 // 7 * 7; aprox = lambda a, b, e=1e-9: abs(a - b) <= e; nan = float("nan"); tmp = Path(tempfile.mkdtemp())
MON = ["XBT", "ETH"] + [b for b in sorted(U.CRIPTO) if b not in ("BTC", "ETH", "RUNE", "LUNA2", "CTSI", "CATI", "GPS", "YFI", "MOG")][:46]; SIM = [f"PF_{b}USD" for b in MON]; N = 420; cer = []


def bara(j, z):
    """Lumânare fixă pentru piața j în ziua z: aceeași la fiecare cerere"""
    p = PRET[j]; c, o = p[z - (Z0 - N)], p[z - (Z0 - N) - 1] if z > Z0 - N else p[0]
    return {"time": z * ZI * 1000, "open": str(o), "high": str(max(o, c) * 1.01), "low": str(min(o, c) * .99), "close": str(c), "volume": str((3e6 * (1 + j % 5) if j != 7 else 2e4) / c)}


PRET = []
for j in range(len(SIM)):
    r, p, x = random.Random(j), 10.0 * (j + 1), []
    for _ in range(N + 40): p *= math.exp(r.gauss(.0008 * (-1) ** j, .02 + .0008 * j)); x.append(p)
    PRET.append(x)


def kraken(cale, pana=Z0 + 30):
    """Kraken fals: fișele contractelor și lumânările; o bară de azi, neînchisă, vine mereu în plus."""
    cer.append(cale)
    if cale == "instruments": return {"instruments": [{"symbol": s, "tickSize": .01, "contractValueTradePrecision": 2, "tradeable": True, "x": 1} for s in SIM] + [{"symbol": "PF_RUNEUSD", "tradeable": True}, {"symbol": "PF_AAPLXUSD", "tradeable": True}, {"symbol": "FF_XBTUSD_270326"}]}
    s, q = cale.split("/1d?"); a, b = (int(x.split("=")[1]) // ZI for x in q.split("&"))
    if s not in SIM: return {"candles": []}
    j = SIM.index(s); return {"candles": [bara(j, z) for z in range(max(a, Z0 - N), min(b, pana) + 1)], "more_candles": False}


RATE = {s: random.Random(i).gauss(.0001, .0003) for i, s in enumerate(SIM)}; PER = {("1000" if i % 9 == 5 else "") + U.moneda(s) + "USDT": s for i, s in enumerate(SIM)}
def binance(cale):
    cer.append(cale)
    if cale == "ticker/24hr": return [{"symbol": x, "lastPrice": str(PRET[SIM.index(s)][N] * (1 if x == U.moneda(s) + "USDT" else 1000) * 1.02), "quoteVolume": "5.5"} for x, s in PER.items()]
    b, st = (x.split("=")[1] for x in cale.split("?")[1].split("&")[:2]); s = PER[b]; t = -(-int(st) // 28_800_000) * 28_800_000; L = []
    while t <= (Z0 + 30) * ZI * 1000: L.append({"fundingTime": t + 3, "fundingRate": str(RATE[s])}); t += 28_800_000
    return L


SP = {s: 4.0 for s in SIM}; SP["PF_ETHUSD"] = 1.0; SP[SIM[9]] = 75.0; gol = lambda **a: {"gol": True, "ponderi": {}, "memorie": {}, **a}
def intrare(zi, db, carti, **a): ids = list(surse.descriere()); return {"zi": zi, "db": str(db), "pana_la": 9e9, "carti": carti, "spreaduri": SP, "preturi": {s: PRET[j][N] for j, s in enumerate(SIM)}, "m": dict.fromkeys(ids, 0.0), "familii": {k: x["familie"] for k, x in surse.descriere().items()}, "parti": {k: x["parte"] if x["stare"] == "in_cont" else 0.0 for k, x in surse.descriere().items()}, "direct": True, "reia": False, "joi": zi % 7 == 0, "tinta_vol": .15, "levier": 3.0, "exercitiu": {}, "expunere": {}, **a}
TOT = {k: gol() for k in surse.MODULE}
# 1. datele: se cere numai ce lipsește, bara neînchisă nu intră, o întrerupere continuă de unde a rămas, prea multe goluri = nu se decide
ceas = [0.0]
try: D.lumanari(tmp / "a.db", Z0, SIM, 10.0, kraken, lambda s: ceas.__setitem__(0, ceas[0] + s), lambda: ceas[0]); assert False
except D.PreaTarziu: n1 = len(cer); assert 5 <= n1 <= 10
D.lumanari(tmp / "a.db", Z0, SIM, 9e9, kraken, lambda s: None); assert len(cer) == len(SIM) and len(set(cer)) == len(SIM); cer.clear(); D.lumanari(tmp / "a.db", Z0, SIM, 9e9, kraken, lambda s: None); assert not cer; D.lumanari(tmp / "a.db", Z0 + 2, SIM, 9e9, kraken, lambda s: None); assert len(cer) == len(SIM) and cer[0].endswith(f"from={Z0 * ZI}&to={(Z0 + 2) * ZI}")
with D.deschide(tmp / "a.db") as c: assert c.execute("SELECT MIN(zi), MAX(zi), COUNT(*) FROM bare WHERE sim = 'PF_XBTUSD'").fetchone() == (Z0 - N, Z0 + 1, N + 2)
def mort(cale): raise OSError("x")
try: D.lumanari(tmp / "b.db", Z0, SIM, 9e9, mort, lambda s: None); assert False
except RuntimeError as ex: assert "fără istoric" in str(ex)
HARTA = {s: x for x, s in PER.items()}; assert "Binance nu răspunde" in D.finantare(tmp / "b.db", Z0, SIM, HARTA, 9e9, mort, lambda s: None)
# 2. calculul întreg, joi: toate cele 4 surse răspund, regulile de intrare țin, iar barele de după zi nu schimbă nimic
r = C.calculeaza(intrare(Z0, tmp / "c.db", TOT), kraken, binance, lambda s: None); S = r["surse"]; assert {k: v["fel"] for k, v in S.items()} == {"trend_btc_eth": "tinta", "trend_saptamanal": "tinta", "finantare": "tinta", "model": "transa", "model2": "eroare"} and "lipsește istoricul" in S["model2"]["motiv"], {k: v.get("motiv") for k, v in S.items()}; S = {k: v for k, v in S.items() if k != "model2"}; r["surse"].pop("model2")
assert set(r["contracte"]) == set(SIM) | {"PF_RUNEUSD", "PF_AAPLXUSD"} and r["eligibile"] == len(SIM) - 2 and SIM[7] not in S["trend_saptamanal"]["ponderi"] and SIM[9] not in S["trend_saptamanal"]["ponderi"] and SIM[9] not in S["finantare"]["ponderi"] and r["regim"]["acum"] in ("urcare", "coborare", "lateral") and json.loads(json.dumps(r, allow_nan=False))
D.lumanari(tmp / "c.db", Z0 + 20, SIM, 9e9, kraken, lambda s: None); D.finantare(tmp / "c.db", Z0 + 20, SIM, HARTA, 9e9, binance, lambda s: None, zile=40); r2 = C.calculeaza(intrare(Z0, tmp / "c.db", TOT), kraken, binance, lambda s: None); r2["surse"].pop("model2"); assert r2["surse"] == S and r2["m"] == r["m"], "viitorul din bază nu schimbă nicio alegere"
for k, v in S.items():
    assert set(v["ponderi"]) <= set(v["motive"]) and all(len(t) > 20 and t.endswith((".", ")")) for t in v["motive"].values()), k
assert "săptămâni" in S["trend_saptamanal"]["motive"][next(iter(S["trend_saptamanal"]["ponderi"]))] and "locul" in next(t for t in S["finantare"]["motive"].values()) and "Locul 1 din 40" in " ".join(S["model"]["motive"].values())
# 3. trendul săptămânal = funcția înghețată pe săptămâni făcute separat; trendul BTC/ETH = formula scrisă de mână; între joi nu se mișcă
d = D.pregateste(tmp / "c.db", Z0, SP, {s: {} for s in SIM}, SP); sapt = {}
for s in d["eligibile"]:
    j = SIM.index(s); sapt[s] = {q * 7 * ZI: (float(bara(j, q * 7 + 6)["close"]), sum(float(x["volume"]) * float(x["close"]) for x in (bara(j, q * 7 + i) for i in range(7)))) for q in range((Z0 - N) // 7, Z0 // 7)}
T = directia_lenta.tinte(sapt, Z0 * ZI - 604_800); w = S["trend_saptamanal"]["ponderi"]; assert len(w) > 20 and set(w) == {s for s, x in T.items() if x["pondere"]} and all(aprox(w[s], T[s]["pondere"]) for s in w)
c = [PRET[0][N - 1 - 7 * k] for k in range(26)]; x = [c[k] / c[k + 1] - 1 for k in range(12)]; m = sum(x) / 12; sd = (sum((y - m) ** 2 for y in x) / 12) ** .5; assert aprox(S["trend_btc_eth"]["ponderi"].get("PF_XBTUSD", 0.0), sum(math.copysign(1, c[0] - c[k]) for k in (2, 4, 8, 16)) / 4 * min(1, .1 / sd) / 2)
plin = lambda k: {"gol": False, "ponderi": S[k]["ponderi"], "memorie": S[k].get("memorie", {})}; r3 = C.calculeaza(intrare(Z0 + 1, tmp / "c.db", {k: plin(k) for k in S}), kraken, binance, lambda s: None)["surse"]; assert r3["trend_saptamanal"]["fel"] == r3["trend_btc_eth"]["fel"] == "pastreaza" and r3["model"]["fel"] == "transa"
# 4. finanțarea: exact funcția agentului, pe tabele făcute separat; a doua zi, ponderile neschimbate vin înapoi identic; expunere 1, fără risc de piață
import pandas as pd  # noqa: E402
z_ = lambda z: pd.Timestamp("1970-01-01") + pd.Timedelta(days=z); K = [s for s in d["monede"] if s in d["eligibile"]]; I = [z_(z) for z in range(Z0 - 200, Z0)]; tab = lambda f: pd.DataFrame({s: [f(SIM.index(s), z) for z in range(Z0 - 200, Z0)] for s in K}, index=I, dtype="float64"); b = {q: tab(lambda j, z, q=q: float(bara(j, z)[q])) for q in ("open", "close", "volume")}
fb = pd.DataFrame({s: [nan if z < Z0 - 9 else 3 * RATE[s] for z in range(Z0 - 200, Z0)] for s in K}, index=I); e = F7.tinte({"deschidere": b["open"], "inchidere": b["close"], "volum": b["volume"], "finantare": fb, "pozitii": {}, "acoperire": 0.0}, z_(Z0)); w = S["finantare"]["ponderi"]; assert set(e) == set(w) and len(w) > 20 and all(aprox(e[s], w[s], 1e-9) for s in w) and .7 < sum(map(abs, w.values())) < 1.3
mici = [s for s in w if w[s] < 0 and s != F7.BTC]; mari = [s for s in w if w[s] > 0 and s != F7.BTC]; assert min(RATE[s] for s in mici) > max(RATE[s] for s in mari), "SHORT unde LONG plătește mult"; w1 = r3["finantare"]; assert sum(aprox(w1["ponderi"].get(s, 9), w[s], 0) for s in w) >= len(w) // 2 and w1["pastrate"] == w and "acoperire" in w1["memorie"]
r4 = C.calculeaza(intrare(Z0 + 1, tmp / "d.db", {"finantare": gol(), "trend_btc_eth": gol()}), kraken, mort, lambda s: None)["surse"]; assert r4["finantare"]["fel"] == "eroare" and "Binance" in r4["finantare"]["motiv"] and r4["trend_btc_eth"]["fel"] == "tinta", "o sursă fără date nu le oprește pe celelalte"
def scoase(cale):
    """două contracte Binance scoase: unul fără volum, altul rămas la un preț vechi; amândouă publică mai departe finanțare"""
    o = binance(cale)
    if cale == "ticker/24hr":
        for x in o: x.update({"quoteVolume": "0"} if PER[x["symbol"]] == SIM[11] else {"lastPrice": str(1.2 * float(x["lastPrice"]))} if PER[x["symbol"]] == SIM[12] else {})
    return o
assert D.contracte_binance({s: PRET[j][N] for j, s in enumerate(SIM)}, binance) == HARTA and set(HARTA) - set(D.contracte_binance({s: PRET[j][N] for j, s in enumerate(SIM)}, scoase)) == {SIM[11], SIM[12]}
r5 = C.calculeaza(intrare(Z0, tmp / "e.db", {"finantare": gol()}), kraken, scoase, lambda s: None)["surse"]["finantare"]; assert r5["fel"] == "tinta" and not {SIM[11], SIM[12]} & set(r5["ponderi"]) and {SIM[11], SIM[12]} <= set(S["finantare"]["ponderi"]), "un contract scos nu dă semnal"
# 5. modelul: aceleași scoruri și aceeași alegere ca pariuai/model_zilnic
B = {s: MZ.lumanari(s, Z0 * ZI, kraken, lambda s: None) for s in SIM}; T = MT.calculeaza(B, Z0 - 1, MZ.VOLUM_MIN); sc = MT.scoruri(MT.incarca(), T); e = MR.alege({s: {"scor": sc[s], "vol60": t["vol60"], "volum": t["volum"]} for s, t in T.items()}, "model"); w = S["model"]["ponderi"]; assert set(w) == set(e) and len(w) == 14 and all(aprox(w[s], e[s] / 7, 1e-12) for s in w) and S["model"]["tine"] == 7
# 6. ponderile: identice cu studiul contului comun (combina.py, P6), pe trei surse reale și o a patra care pornește mai târziu
f = json.loads((R / "tests/date_cont_ai.json").read_text(encoding="utf-8")); X = [[nan if x is None else x for x in q] for q in f["R"]]
for la, m in zip(f["la"], f["M"]): assert max(abs(a - b) for a, b in zip(ponderi.de_la_istoric(f["zile"][:la], X[:la], f["E"][:la], f["familii"], f["parti"], .15, 3.0), m)) < 1e-12, la
m = r["m"]; assert m["finantare"] == m["model"] == m["formator"] == 0 and .05 < m["trend_btc_eth"] < .6 and .05 < m["trend_saptamanal"] < .8 and .2 < m["model2"] < 1.2; a = intrare(Z0 + 7, tmp / "c.db", {}, direct=False, m=m); assert C.multiplicatori({**a, "joi": False}) == m; m2 = C.multiplicatori(a); assert all(abs(m2[k] - m[k]) <= .5 * abs(m[k]) + 1e-9 for k in m)
a["exercitiu"] = {"trend_btc_eth": [[Z0 + i, .1 * (-1) ** i] for i in range(7)]}; assert C.multiplicatori(a)["trend_btc_eth"] < m2["trend_btc_eth"], "o sursă care devine agitată primește mai puțin"; ist = json.loads((M.DOSAR / "istoric_surse.json").read_text(encoding="utf-8")); assert all(len(x["net"]) == len(x["expunere"]) == 20_811 - x["de_la"] for x in ist.values()), "istoricul înghețat se termină la 23.12.2026"
x = intrare(Z0 + 7, tmp / "c.db", {}); x["parti"]["finantare"] = .5; m1 = C.multiplicatori(x); v_, C.P["vol_marime"] = C.P["vol_marime"], {}; m0 = C.multiplicatori(x); C.P["vol_marime"] = v_; assert v_ == {"finantare": .13} and .5 * m0["finantare"] < m1["finantare"] < .95 * m0["finantare"] and m1["trend_btc_eth"] >= m0["trend_btc_eth"] - 1e-12, "finanțarea primește mărimea unei surse cu volatilitate de 13%"
# 7. siguranța: sceptică la pornire, mișcată numai de exercițiu
assert siguranta.probabilitate(1.0, 4.0, []) == 84.1 and siguranta.probabilitate(0.0, 4.0, []) == 50.0 and siguranta.probabilitate(None, None, [1]) is None; bun = [.001 + .01 * math.sin(i) for i in range(365)]; assert siguranta.probabilitate(1.0, 4.0, bun) > 95 > 60 > siguranta.probabilitate(1.0, 4.0, [-x for x in bun]); V = siguranta.verdicte(Z0 * ZI * 1000, (Z0 + 30) * ZI * 1000, [(Z0 + i, -.01 + .001 * (i % 2)) for i in range(30)], 1.0, 4.0); assert [v["saptamani"] for v in V] == [4, 13, 26, 52] and V[0]["rezultat"]["propunere"] == "se oprește" and V[1]["rezultat"] is None and V[0]["data"] == "2027-01-21", V
ob = lambda *v: siguranta.oprire_sursa("finantare", [(Z0 + 7 * i, x) for i, x in enumerate(v)]); assert ob() is None and ob(0, 500, -499) is None and "10,0% din vârf" in ob(0, 500, -500) and "10,0% din vârf" in ob(0, 500, -500, 900) and siguranta.oprire_sursa("trend_btc_eth", [(Z0, 0), (Z0 + 1, -5000)]) is None, "oprirea rămâne și după ce sursa își revine"
assert siguranta.oprire_sursa("model2", [(Z0, 0), (Z0 + 1, -1199)]) is None and "12,0% din vârf" in siguranta.oprire_sursa("model2", [(Z0, 100), (Z0 + 1, -1100)]); assert ob(*[-299] * 27) is None and "după 26 de săptămâni" in ob(*[-301] * 27) and ob(*[-301] * 26) is None and "după 52 de săptămâni" in ob(*[-1] * 53, 50) and ob(*[1] * 53, -50) is None
# 8. cotațiile: ora tranzacției, cotații greșite, fluxul motorului are întâietate numai când e mai nou
t = {"symbol": "pf_xbtusd", "bid": 100, "ask": 101, "last": 100.5, "lastTime": "2026-12-25T00:40:00.250Z", "fundingRate": "0.5", "bidSize": 2, "askSize": 3, "change24h": 1.5, "volumeQuote": 9}; q = Q.din_kraken([t, {**t, "symbol": "PF_AUSD", "ask": 99}, {**t, "symbol": "PI_XBTUSD"}, {**t, "symbol": "PF_BUSD", "suspended": True}, {**t, "symbol": "PF_CUSD", "bid": None}], 1000.0); assert set(q) == {"PF_XBTUSD", "PF_BUSD"} and q["PF_BUSD"]["oprita"] and aprox(q["PF_XBTUSD"]["ts_tranzactie"], 1_798_159_200.25) and q["PF_XBTUSD"]["rata"] == .5
g = {"BTC/USD:USD": {"bid": 100.2, "ask": 100.4, "ts_server": 1003.0, "last": 100.3, "bid_size": 1}, "A/USD:USD": {"bid": 1, "ask": 2, "ts_server": 900.0}, "ETH/USD:USD": {"bid": 5, "ask": 4, "ts": 1003.0}}; u = Q.uneste(q, Q.din_motor(g, 1004.0)); assert u["PF_XBTUSD"]["bid"] == 100.2 and u["PF_XBTUSD"]["rata"] == .5 and u["PF_BUSD"]["bid"] == 100 and Q.uneste(q, Q.din_motor(g, 1100.0)) == q
# 8b. golul de la pornirea adevărată: istoricul înghețat se termină miercuri 23.12.2026, contul pornește vineri 25.12, iar joi 24.12 nu are date. Ziua lipsă nu schimbă multiplicatorii; înainte îi punea la zero și contul lua numai jumătate
FI = {k: x for k, x in surse.descriere().items() if not x.get("alaturi")}; I_ = json.loads((M.DOSAR / "istoric_surse.json").read_text(encoding="utf-8")); assert {x["de_la"] + len(x["net"]) - 1 for x in I_.values()} == {20_810} and 20_811 % 7 == 0
def prima(zi): return {k: v for k, v in C.multiplicatori({"zi": zi, "m": {k: 0.0 for k in FI}, "familii": {k: x["familie"] for k, x in FI.items()}, "parti": {k: x["parte"] if x["stare"] == "in_cont" else 0.0 for k, x in FI.items()}, "exercitiu": {}, "expunere": {}, "direct": True, "joi": False, "tinta_vol": regula.P["tinta_vol"], "levier": 3.0}).items() if v}
fara_gol, cu_gol = prima(20_811), prima(20_812); assert set(fara_gol) == {"trend_btc_eth", "trend_saptamanal", "model2"} and all(aprox(fara_gol[k], v, 1e-12) for k, v in cu_gol.items()) and aprox(cu_gol["model2"], .9855, 1e-3) and aprox(cu_gol["trend_btc_eth"], .0963, 1e-3), cu_gol
assert all(math.isfinite(v) and v > 0 for v in prima(20_900).values()) and len(prima(20_900)) == 3, "nici după trei luni fără date nu ies numere goale"
# 9. procesul separat adevărat: pornit, terminat, citit; coada orei = cod 3; eroarea ajunge ca text; oprirea nu lasă procese
fals = tmp / "fals.py"; fals.write_text("import sys, json\nsys.path.insert(0, sys.argv.pop(1))\nfrom pathlib import Path\nfrom pariuai.cont_ai import calcul as C\nmod = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))['mod']\ndef k(cale):\n    if mod == 'cade': raise SystemExit('ceva s-a rupt: ș')\n    if mod == 'tarziu': raise C.D.PreaTarziu('gata ora')\n    if mod == 'lung': import time; time.sleep(60)\n    if cale == 'instruments': return {'instruments': [{'symbol': 'PF_XBTUSD', 'tradeable': True}]}\n    a = int(cale.split('from=')[1].split('&')[0]) // 86400; b = int(cale.split('to=')[1]) // 86400\n    return {'candles': [{'time': z * 86400000, 'open': 1 + z % 9, 'high': 14, 'low': 1, 'close': 1 + z * z % 13, 'volume': 1e6} for z in range(max(a, b - 400), b)]}\nsys.exit(C.main(sys.argv[1], sys.argv[2], kraken=k, binance=k, dormi=lambda s: None))\n", encoding="utf-8")
def ruleaza(mod, **a): x = intrare(Z0, tmp / f"{mod}.db", {"trend_btc_eth": gol()}, mod=mod, **a); x["pana_la"] = time.time() + 600; return M.Copil(tmp, x, [str(fals), str(R)])
def asteapta(p):
    t = time.time()
    while p.stare(time.time()) is None and time.time() - t < 600: time.sleep(.1)
    return p
c = asteapta(ruleaza("bun")).stare(time.time()); assert c[0] == 0 and c[1]["zi"] == Z0 and c[1]["surse"]["trend_btc_eth"]["fel"] == "eroare" and "PF_ETHUSD" in c[1]["surse"]["trend_btc_eth"]["motiv"], c
assert asteapta(ruleaza("tarziu")).stare(time.time()) == (3, "gata ora"); c = asteapta(ruleaza("cade")).stare(time.time()); assert c[0] == 1 and "s-a rupt: ș" in c[1]; c = asteapta(ruleaza("altul", amprenta="alta")).stare(time.time()); assert c[0] == 3 and "altă regulă" in c[1] and asteapta(ruleaza("la_fel", amprenta=M.amprenta())).stare(time.time())[0] == 0, "în timpul unei actualizări, calculul nu amestecă două reguli"
p = ruleaza("lung"); assert p.stare(time.time()) is None and p.stare(time.time() + 999)[0] == 3 and p.p.poll() is not None
c = subprocess.run([sys.executable, "-X", "utf8", "-c", "import sys; sys.path.insert(0, sys.argv[1]); from pariuai.cont_ai import calcul; print('gata')", str(R)], capture_output=True, text=True, timeout=600, encoding="utf-8"); assert c.stdout.strip() == "gata", c.stderr
print("OK contul AI: sursele")
