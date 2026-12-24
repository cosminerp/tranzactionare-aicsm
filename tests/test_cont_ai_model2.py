"""Contul AI, modelul 2: zilele lipsă aduse o singură dată, panourile la fel ca în codul autorului, trăsăturile pe istoric scurt = pe tot istoricul, alegerea = funcția înghețată, antrenarea lunară în proces separat. Piață inventată, fără rețea."""
import json, math, sys, tempfile, time
from pathlib import Path
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from pariuai import cont_ai as M  # noqa: E402
from pariuai.cont_ai import calcul as C, date as D, m2  # noqa: E402
from pariuai.cont_ai.surse import model2 as A, model2_date as DZ, model2_semnal as S  # noqa: E402
from pariuai.model_zilnic import univers as U  # noqa: E402

ZI, Z0, N = 86_400, 20_811, 430; g = np.random.default_rng(3); tmp = Path(tempfile.mkdtemp()); MON = ["BTC", "ETH"] + [b for b in sorted(U.CRIPTO) if b not in ("BTC", "ETH", "XBT") and b.isalpha()][:44]; P = len(MON); zile = [m2.ziua(z) for z in range(Z0 - N, Z0 + 3)]; n = len(zile)
# 1. piața: factor comun + reziduuri + un semnal slab (finanțarea mică bate restul), ca modelul să aibă ce învăța
fin = np.cumsum(g.normal(0, 4e-5, (n, P)), 0) * .3 + g.normal(1e-4, 1e-4, (n, P)); piata = g.normal(.0005, .025, n); r = piata[:, None] * g.uniform(.6, 1.4, P) + g.normal(0, .03, (n, P)); r[1:] -= 8 * (fin[:-1] - fin[:-1].mean(1, keepdims=True))
c = 10.0 * np.arange(1, P + 1) * np.exp(np.cumsum(r, 0)); o = np.vstack([c[:1], c[:-1]]); h, l = np.maximum(o, c) * 1.01, np.minimum(o, c) * .99; vu = np.exp(g.normal(0, .3, (n, P))) * np.linspace(3e8, 4e6, P); cb = vu * (.5 + g.normal(0, .03, (n, P))); pr = g.normal(1e-4, 2e-4, (n, P))
f32 = lambda x, col: pd.DataFrame(x, zile, col).astype("float32"); SP, PE, KR = [f"{m}USDT" for m in MON], [("1000" if i == 7 else "") + f"{m}USDT" for i, m in enumerate(MON)], [f"PF_{'XBT' if m == 'BTC' else m}USD" for m in MON]; k7 = np.where(np.arange(P) == 7, 1000.0, 1.0)
tot = {"spot": dict(zip(DZ.CAMP["spot"], (f32(x, SP) for x in (o, h, l, c, vu)))), "perp": dict(zip(DZ.CAMP["perp"], [f32(x * k7, PE) for x in (o, h, l, c)] + [f32(vu * 2, PE), f32(cb * 2, PE)])), "kraken": dict(zip(DZ.CAMP["kraken"], [f32(x, KR) for x in (o, h, l, c)] + [f32(vu / 50 / c, KR)])),
       "prima": {q: f32(pr, PE) for q in DZ.CAMP["prima"]}, "fin_binance": f32(fin, PE), "spread": f32(np.full((n, P), 8.0), KR), "extra": {"fng": pd.Series(50 + 20 * np.sin(np.arange(n) / 20), zile).rolling(3, min_periods=1).mean(), "stab30": pd.Series(np.linspace(.01, .03, n), zile)}}
taie = lambda d, u: {k: ({a: b[b.index <= u] for a, b in v.items()} if isinstance(v, dict) else v[v.index <= u]) for k, v in d.items()}; CAP = Z0 - 3; dos = tmp / "model2"; dos.mkdir(); baza = taie(tot, m2.ziua(CAP - 1)); DZ.salveaza(baza, str(dos / "istoric.npz")); import hashlib
try: m2.istoricul(dos); assert False
except ValueError as ex: assert "amprenta" in str(ex)
AMP, m2.P["istoric_model2_sha256"] = m2.P["istoric_model2_sha256"], hashlib.sha256((dos / "istoric.npz").read_bytes()).hexdigest(); assert m2.capat(dos / "istoric.npz") == CAP and m2.istoricul(dos).exists() and len(AMP) == 64
# 2. Binance fals: numai cererile lipsă, cu limită mică (greutate 1), bară în curs ignorată, o piață care cade se cere din nou a doua zi
cer, rele = [], set()
def http(url):
    cer.append(url); q = dict(x.split("=", 1) for x in url.split("?")[1].split("&")) if "?" in url else {}
    if any(x in url for x in rele): raise OSError("x")
    if "exchangeInfo" in url: return {"symbols": [{"symbol": s, "quoteAsset": "USDT", "status": "TRADING", "contractType": "PERPETUAL", "underlyingType": "COIN"} for s in (PE if "fapi" in url else SP)] + [{"symbol": "AAAEUR", "quoteAsset": "EUR", "status": "TRADING"}]}
    if "lines" in url:
        s, a, b = q["symbol"], int(q["startTime"]) // 1000 // ZI, int(q["endTime"]) // 1000 // ZI; assert int(q["limit"]) <= 99, "o cerere cu limită mare costă de 5 ori mai mult"; fel = "prima" if "premium" in url else "perp" if "fapi" in url else "spot"; i = (PE if fel != "spot" else SP).index(s); O = []
        for z in range(a, min(b, Z0 + 2) + 2):               # și o bară de după sfârșit, care trebuie ignorată
            if z - (Z0 - N) < n: v = [tot[fel][k].iat[z - (Z0 - N), i] for k in DZ.CAMP[fel]]; O.append([z * ZI * 1000] + [repr(float(x)) for x in v[:4]] + ["0", 0, repr(float(v[4])) if fel != "prima" else "0", 5, "0", repr(float(v[5])) if fel == "perp" else "0", "0"])
        return O
    if "fundingRate" in url:
        a, b = int(q["startTime"]), int(q["endTime"]); L = []
        for t in range(a // 3_600_000 * 3_600_000, b + 1, 3_600_000):
            if a <= t <= b and t // 3_600_000 % 8 == 0: z = (t - 1) // 1000 // ZI; L += [{"symbol": s, "fundingTime": t + 5, "fundingRate": repr(float(fin[z - (Z0 - N), i]) / 3)} for i, s in enumerate(PE) if z - (Z0 - N) < n]
        return L
    if "fng" in url: return {"data": [{"timestamp": str(z * ZI), "value": str(50 + 20 * math.sin((z - (Z0 - N)) / 20))} for z in range(Z0 - 10, Z0 + 1)]}
    if "stablecoin" in url: return [{"date": str(z * ZI), "totalCirculatingUSD": {"peggedUSD": 2e11 * 1.0005 ** (z - Z0)}} for z in range(Z0 - 300, Z0 + 1)]
    raise AssertionError(url)
db = tmp / "piete.db"; ceas = [0.0]; dorm = lambda s: ceas.__setitem__(0, ceas[0] + s / 6)
with D.deschide(db) as con, con: con.executemany("INSERT INTO bare VALUES (?,?,?,?,?,?,?)", [(s, z, *(float(x[z - (Z0 - N), i]) for x in (o, h, l, c)), float(vu[z - (Z0 - N), i] / 50)) for i, s in enumerate(KR) for z in range(CAP - 5, Z0 + 2)])
try: m2.adu(db, Z0, CAP, 5.0, http, dorm, lambda: ceas[0]); assert False
except D.PreaTarziu as ex: assert "au rămas" in str(ex)
n1 = len(cer); assert 60 <= n1 <= 130; assert m2.adu(db, Z0, CAP, 9e9, http, dorm, lambda: ceas[0]) is None; k = [u for u in cer if "lines" in u]; assert len(k) == len(set(k)) == 3 * P and not [u for u in k if "AAAEUR" in u]; cer.clear(); assert m2.adu(db, Z0, CAP, 9e9, http, dorm, lambda: ceas[0]) is None and not [u for u in cer if "lines" in u or "fundingRate" in u], "a doua oară nu se mai cere nimic din istoric"
# 3. panourile = istoricul autorului cu zilele lipite de funcția lui
m2.noteaza_spread(db, Z0 - 1, {s: 14.0 for s in KR}); X = m2.panouri(dos / "istoric.npz", db, Z0); e = taie(tot, m2.ziua(Z0 - 1)); B = dict(baza)
for z in range(CAP, Z0):
    J = {(f, s): http(u) for f, s, u in DZ.cereri(m2.ziua(z), [], [], []) if f == "finantare"}
    for f, col in (("spot", SP), ("perp", PE), ("prima", PE)): J.update({(f, s): http(f"https://{'fapi' if f != 'spot' else 'api'}.x/{'premiumIndexK' if f == 'prima' else 'k'}lines?symbol={s}&startTime={z * ZI * 1000}&endTime={(z + 1) * ZI * 1000 - 1}&limit=10") for s in col})
    J.update({("kraken", s): {"candles": [{"time": z * ZI * 1000, **{a: tot["kraken"][b].iat[z - (Z0 - N), i] for a, b in zip(("open", "high", "low", "close", "volume"), DZ.CAMP["kraken"])}}]} for i, s in enumerate(KR)}); B = DZ.lipeste(B, m2.ziua(z), J)
for f in ("spot", "perp", "prima", "kraken"):
    for q in DZ.CAMP[f]: x, y = X[f][q].align(B[f][q]); assert len(x) == len(e[f][q]) and np.allclose(x, y, rtol=2e-6, atol=1e-12, equal_nan=True) and np.allclose(x[e[f][q].columns], e[f][q], rtol=2e-6, atol=1e-12, equal_nan=True), (f, q)
x, y = X["fin_binance"].align(e["fin_binance"]); assert np.allclose(x, y, atol=1e-8) and np.allclose(X["fin_binance"].loc[B["fin_binance"].index, PE], B["fin_binance"][PE], atol=1e-8); assert X["spread"].shape[0] == 1 and abs(float(X["spread"]["PF_ETHUSD"].iloc[0]) - 8) < 1e-6 and [round(float(m2._spread(baza["spread"], [("PF_ETHUSD", z, 14.0) for z in range(k)] + [("PF_NOUUSD", 3, 20.0)])[x].iloc[0]), 6) for k, x in ((4, "PF_ETHUSD"), (5, "PF_ETHUSD"), (5, "PF_NOUUSD"))] == [8, 14, 20] and X["extra"]["fng"].index[-1] == m2.ziua(Z0 - 1) and X["extra"]["stab30"].index[-1] == m2.ziua(Z0 - 1) and abs(X["extra"]["fng"].iloc[-1] - e["extra"]["fng"].iloc[-1]) < 1e-6 and abs(X["extra"]["stab30"].iloc[-1] - 30 * math.log(1.0005)) < 1e-9
# 4. trăsăturile ultimei zile: istoricul scurt dă ce dă tot istoricul, cu vârstele adevărate; viitorul nu schimbă nimic
q = S.pregateste(X, m2.ziua(Z0 - 1)); ult = lambda q: (lambda r: pd.DataFrame(q["X"][r], q["P"]["nume"][q["rows"][r] % q["N"]], q["nume"]))(q["zi"] == len(q["P"]["T"]) - 1); a = ult(q); ZILE, m2.ZILE = m2.ZILE, 400; b = ult(m2.pregateste(X, Z0)); viitor = {k: v for k, v in tot.items()}; b2 = ult(m2.pregateste(viitor, Z0)); m2.ZILE = ZILE; assert len(a) == P and set(a.index) == set(b.index)
dif = (a - b.loc[a.index]).abs().max(); assert dif.max() < .06 and dif[["varsta", "pvarsta", "r30", "fn1", "fn7", "im7", "beta", "ivol", "vol60"]].max() < 1e-6 and (b == b2.loc[b.index]).all().all(), dif[dif > 1e-6]; scurt = taie(X, m2.ziua(Z0 - 1)); assert a["varsta"].nunique() == 1
# 5. modelul: antrenat pe loc, salvat, citit; alegerea sursei = funcția înghețată; suma aproape zero; a doua zi ce nu iese din bandă rămâne neschimbat
mod = S.antreneaza(q, "2026-12-01", fire=1); f = tmp / "livrat.json"; S.salveaza_model(mod, str(f)); PAR, m2.PARAMETRI = m2.PARAMETRI, f; m2.PIETE_MIN = 20; assert not m2.lipseste(dos, "2026-12") and m2.lipseste(dos, "2027-01"); d2 = m2.pentru_calcul(dos, db, Z0); assert d2["luna_model"] == "2026-12"
date = {"model2": d2, "cotate": set(KR), "eligibile": KR}; r1 = A.model2(date, Z0, {"gol": True, "ponderi": {}, "memorie": {}}); w = r1["ponderi"]; e, st = S.calculeaza({"spread": X["spread"]}, m2.ziua(Z0 - 1), {}, S.citeste_model(str(f)), q=S.pregateste(X, m2.ziua(Z0 - 1))); assert w == e and len(w) >= 20 and abs(sum(w.values())) < .12 and .5 < sum(map(abs, w.values())) < 1.1 and set(w) <= set(KR) and all(t.startswith("Locul") and t.endswith(".") for t in r1["motive"].values()), (len(w), sum(w.values()))
s = np.array([st["scor"][x] for x in KR]); f_ = fin[Z0 - 1 - (Z0 - N)]; assert np.corrcoef(s, -f_)[0, 1] > .25, "modelul a învățat semnalul pus în piață"
x0 = max(w, key=lambda x: abs(w[x])); i0 = KR.index(x0); rele |= {f"symbol={SP[i0]}&", f"symbol={PE[i0]}&"}; cer.clear(); assert m2.adu(db, Z0 + 1, CAP, 9e9, http, dorm, lambda: ceas[0]) is None; rele.clear(); d3 = m2.pentru_calcul(dos, db, Z0 + 1); r2 = A.model2({**date, "model2": d3}, Z0 + 1, {"gol": False, "ponderi": w, "memorie": {}}); same = [x for x in w if r2["ponderi"].get(x) == w[x]]; assert len(same) >= 5 and r2["pastrate"] == w and r2["note"]["mutat"] < 1
assert r2["ponderi"][x0] == w[x0] and "Lipsește bara" in r2["motive"][x0], "o bară lipsă nu închide poziția"; assert m2.adu(db, Z0 + 1, CAP, 9e9, http, dorm, lambda: ceas[0]) is None; assert np.isfinite(m2.panouri(dos / "istoric.npz", db, Z0 + 1)["perp"]["c"][PE[i0]].iloc[-1]), "bara lipsă se cere din nou"
with D.deschide(db) as con, con: tin = con.execute("SELECT * FROM m2 WHERE fel = 'perp' AND zi = ?", (Z0 - 1,)).fetchall(); con.execute("DELETE FROM m2 WHERE fel = 'perp' AND zi = ? AND sim != 'BTCUSDT' AND sim < 'E'", (Z0 - 1,))
try: m2.pentru_calcul(dos, db, Z0); assert False
except ValueError as ex: assert "incomplete" in str(ex)
with D.deschide(db) as con, con: con.executemany("INSERT OR REPLACE INTO m2 VALUES (?,?,?,?)", tin)
for q_, m_ in ((None, "lipsesc datele"), ({"eroare": "Binance nu răspunde"}, "Binance"), ({**d2, "piete_min": 60}, "piețe Kraken")):
    try: A.model2({**date, "model2": q_}, Z0, {"gol": True, "ponderi": {}, "memorie": {}}); assert False
    except ValueError as ex: assert m_ in str(ex)
rele.add("lines"); assert "nu răspunde" in m2.adu(tmp / "alta.db", Z0, CAP, 9e9, http, dorm, lambda: ceas[0]); rele.clear()
# 5b. calculul zilnic întreg: modelul 2 lângă celelalte surse; Binance căzut = se reia până la ora dată, apoi se alege fără el
def kraken(cale):
    if cale == "instruments": return {"instruments": [{"symbol": s, "tickSize": .01, "contractValueTradePrecision": 2, "tradeable": True} for s in KR]}
    s, q = cale.split("/1d?"); a, b = (int(x.split("=")[1]) // ZI for x in q.split("&")); i = KR.index(s); return {"candles": [{"time": z * ZI * 1000, **{x: repr(float(y[z - (Z0 - N), i])) for x, y in zip(("open", "high", "low", "close"), (o, h, l, c))}, "volume": repr(float(vu[z - (Z0 - N), i] / 50 / c[z - (Z0 - N), i]))} for z in range(max(a, Z0 - N), min(b, Z0 + 1) + 1)], "more_candles": False}
t2 = tmp / "calc"; (t2 / "model2").mkdir(parents=True); (t2 / "model2" / "istoric.npz").write_bytes((dos / "istoric.npz").read_bytes()); gol = {"gol": True, "ponderi": {}, "memorie": {}}; ids = ["trend_btc_eth", "model2"]; intr = {"zi": Z0, "db": str(t2 / "piete.db"), "pana_la": 9e9, "carti": {k: gol for k in ids}, "spreaduri": dict.fromkeys(KR, 8.0), "preturi": {}, "m": dict.fromkeys(ids, 0.0), "familii": {"trend_btc_eth": "trend", "model2": "model"}, "parti": dict.fromkeys(ids, 1.0), "direct": True, "reia": True, "joi": True, "tinta_vol": .15, "levier": 3.0, "exercitiu": {}, "expunere": {}}
rele.add("exchangeInfo")
try: C.calculeaza(intr, kraken, None, lambda s: None, http=http); assert False
except RuntimeError as ex: assert "Binance nu răspunde" in str(ex)
r3 = C.calculeaza({**intr, "reia": False}, kraken, None, lambda s: None, http=http); rele.clear(); assert r3["surse"]["model2"]["fel"] == "eroare" and "Binance" in r3["surse"]["model2"]["motiv"] and r3["surse"]["trend_btc_eth"]["fel"] == "tinta"
r4 = C.calculeaza(intr, kraken, None, lambda s: None, http=http); x = r4["surse"]["model2"]; assert x["fel"] == "tinta" and set(x["ponderi"]) == set(w) and all(abs(x["ponderi"][s] - w[s]) < 1e-3 for s in w) and r4["m"]["model2"] > .2 and r4["m"]["trend_btc_eth"] > .05 and json.loads(json.dumps(r4, allow_nan=False)) and set(x["ponderi"]) <= set(r4["piete"]) and x["note"]["model"] == "2026-12", (r4["m"], x.get("motiv"))
# 6. antrenarea lunară în proces separat adevărat: modelul nou se folosește de luna lui; unul care ordonează altfel e respins
def asteapta(p):
    t = time.time()
    while p.stare(time.time()) is None and time.time() - t < 900: time.sleep(.1)
    return p.stare(time.time())
intr = {"zi": Z0 + 1, "luna": "2027-01", "db": str(db), "dosar": str(dos), "pana_la": time.time() + 900}; fals = tmp / "fals.py"; fals.write_text("import sys\nsys.path.insert(0, sys.argv.pop(1))\nfrom pathlib import Path\nfrom pariuai.cont_ai import m2, antrenare\nm2.PARAMETRI = Path(sys.argv.pop(1))\nm2.P['istoric_model2_sha256'] = sys.argv.pop(1)\nsys.exit(antrenare.main(sys.argv[1], sys.argv[2]))\n", encoding="utf-8")
x = asteapta(M.Copil(tmp, intr, [str(fals), str(R), str(f), m2.P["istoric_model2_sha256"]], ce="antrenare")); assert x[0] == 0 and x[1]["bun"] and x[1]["luna"] == "2027-01" and x[1]["corelatie"] > .5 and x[1]["fata_de"] == "2026-12" and (dos / "model_2027-01.json").exists() and not m2.lipseste(dos, "2027-01"), x
assert m2.modelul(dos, "2027-01")[1] == "2027-01" and m2.modelul(dos, "2026-12")[1] == "2026-12" and m2.modelul(dos, "2027-02")[1] == "2027-01" and str(m2.modelul(dos, "2027-02")[0]["luna"].date()) == "2027-02-01"; inv = json.loads(f.read_text(encoding="utf-8")); (dos / "model_2027-01.json").unlink(); at = S.antreneaza
def stricat(*a, **k_): x = at(*a, **k_); return {**x, "lin": -x["lin"] * 50, "arb": [type("G", (), {"predict": lambda s, M_, **k2: -g_.predict(M_), "model_to_string": lambda s: g_.model_to_string()})() for g_ in x["arb"]]}
S.antreneaza = stricat; x = m2.antreneaza(dos, db, Z0 + 1, "2027-01", fire=1); S.antreneaza = at; assert not x["bun"] and x["corelatie"] < 0 and (dos / "respins_2027-01.json").exists() and not (dos / "model_2027-01.json").exists() and m2.modelul(dos, "2027-01")[1] == "2026-12"; m2.PARAMETRI = PAR
print("OK contul AI: modelul 2")
