"""Modelul zilnic: paritate, regulă, bani la cent, nimic din viitor, o singură scriere pe zi. Fără rețea; ceas și date false."""
import json, math, random, shutil, sqlite3, sys, tempfile, threading, time
from pathlib import Path
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R))
from pariuai import model_zilnic as M  # noqa: E402
from pariuai.model_zilnic import calcul as C, evaluare as V, registru as G, trasaturi as T, univers as U  # noqa: E402

ZI, H = 86_400, 3_600; Z0 = 20_900; rnd = random.Random(4); tmp = Path(tempfile.mkdtemp()); aprox = lambda a, b, e=1e-9: abs(a - b) <= e
# 1. modelul: identic cu LightGBM pe rânduri reale
mod = T.incarca(); f = json.loads((R / "tests/date_model_zilnic.json").read_text(encoding="utf-8")); nan = float("nan")
assert max(abs(T.scor(mod, [nan if v is None else v for v in x]) - y) for x, y in zip(f["x"], f["lightgbm"])) < 1e-9 and len(f["x"]) == 100
# 2. trăsăturile: identice cu pandas din studiu, pe serii cu vârste diferite, volum zero și un gol
B = {}
for j in range(30):
    p, L = 10.0 * (j + 1), []
    for i in range(320 if j % 3 else 75 + j):
        o = p; p *= math.exp(rnd.gauss(0, .02 + .001 * j)); L.append((o, max(o, p) * 1.01, min(o, p) * .99, p, 0.0 if rnd.random() < .01 else 3e5 * (1 + j) * rnd.random() + 2e5))
    B[f"S{j}"] = [(Z0 - len(L) + i, *x) for i, x in enumerate(L)]
B["S5"] = [x for x in B["S5"] if x[0] != Z0 - 100]; B["S6"] = B["S6"][:-1]                     # gol la mijloc; ultima zi lipsă
t = T.calculeaza(B, Z0 - 1, 2.5e5); assert "S6" not in t and aprox(t["S5"]["varsta"], math.log1p(99))
try:
    import numpy as np, pandas as pd
    src = (R / "cercetare/orchestrator/antrenare/studiu_zilnic.py").read_text(encoding="utf-8").replace(", lightgbm as lgb", "").replace("volm >= 1e6", "volm >= 2.5e5"); g = {"__name__": "studiu"}; exec(compile(src, "studiu", "exec"), g)
    S = {k: T.segment(b, Z0 - 1) or b for k, b in B.items()}; W = {k: pd.DataFrame({s: pd.Series({x[0]: x[i] for x in b}) for s, b in S.items()}).sort_index() for i, k in enumerate(("o", "h", "l", "c", "vol_usd"), 1)}
    F, el, *_ = g["trasaturi"](W); assert set(el.columns[el.iloc[-1]]) == set(t) and len(t) > 20
    for k in mod["antet"]["trasaturi"]:
        for s in t:
            a, b = float(F[k].iloc[-1][s]), t[s][k]; assert (not math.isfinite(a) and not math.isfinite(b)) or aprox(a, b, 1e-7), (k, s, a, b)
except ImportError:
    print("pandas lipsește: paritatea trăsăturilor se sare")
v2 = {k: b + [(Z0, 1.0, 9e9, 1e-9, 5.0, 1e12)] for k, b in B.items()}; assert repr(T.calculeaza(v2, Z0 - 1, 2.5e5)) == repr(t), "ziua următoare nu schimbă nimic"
# 3. universul: ce nu e monedă rămâne afară, monedele cu nume asemănător rămân
for b in "AAPLX NVDAX SPYX SPCXX OPENAIX NBIS SNDK SAMSUNG SOXL MU PLTR EWY US100 XAU XAUT PAXG GLDX XCU USDT USDC EUR GBP CHF WTIOIL BRENTOIL NATGAS MONEDANOUA".split(): assert U.motiv(f"PF_{b}USD"), b
for b in "XBT ETH SOL DOGE SPX AVAX TRX STX IMX W OP NEAR HYPE KAS PEPE".split(): assert U.motiv(f"PF_{b}USD") is None, b
assert U.motiv("PI_XBTUSD") and U.motiv("FF_XBTUSD_261226") and U.motiv("PF_MONEDANOUAUSD") == "necunoscut" and U.moneda("PF_XBTUSD") == "BTC"
# 4. lumânările: bara neînchisă nu intră, volumul devine USD, pagina următoare se cere, pauza se respectă
cer, pau = [], []
def pagini(c):
    cer.append(c); x = lambda z: {"time": z * ZI * 1000, "open": "2", "high": "2", "low": "2", "close": "2", "volume": "7"}
    return {"candles": [x(Z0 - 3), x(Z0 - 2)], "more_candles": True} if len(cer) == 1 else {"candles": [x(Z0 - 1), x(Z0)], "more_candles": False}
b = C.lumanari("PF_XBTUSD", Z0 * ZI, pagini, pau.append); assert [x[0] for x in b] == [Z0 - 3, Z0 - 2, Z0 - 1] and b[0][5] == 14 and len(cer) == 2 and pau == [1.5]
cer.clear(); assert C.lumanari("PF_XBTUSD", (Z0 + 200) * ZI, lambda c: (cer.append(c), {"candles": []})[1], pau.append) == [] and len(cer) == 2
assert all(int(x.split("to=")[1]) - int(x.split("from=")[1].split("&")[0]) <= 1900 * ZI for x in cer) and cer[-1].endswith(f"to={(Z0 + 200) * ZI}")
try: C.calculeaza(Z0, ["PF_XBTUSD"], lambda c: {"candles": []}, pau.append); assert False, "fără bara de ieri nu se decide"
except RuntimeError: pass
def mort(c): raise OSError("x")
try: C.calculeaza(Z0, ["PF_XBTUSD"], mort, pau.append); assert False
except RuntimeError: pass
# 5. finanțarea: +1 USD pe unitate și oră, 15 minute: LONG plătește, SHORT încasează; ora lipsă se numără
assert G.finantare(2, {0: 1.0}, 900, 1800) == (-.5, 0) and G.finantare(-2, {0: 1.0}, 900, 1800) == (.5, 0) and G.finantare(1, {0: 1.0, 7200: -1.0}, 1800, 9000) == (-.5 + .5, 1)
# 6. alegerea: 8 LONG, 6 SHORT numai din primele 30, brut 1, minimum 15 piețe
P = {f"PF_{b}USD": {"scor": i if i < 30 else -100 - i, "vol60": .02 + i / 1000, "volum": 1e9 - i} for i, b in enumerate(sorted(U.CRIPTO)[:45])}; k = list(P); w = G.alege(P, "model")
assert {s for s in w if w[s] > 0} == set(k[22:30]) and {s for s in w if w[s] < 0} == set(k[:6]) and aprox(sum(map(abs, w.values())), 1) and aprox(sum(w.values()), 0) and aprox(w[k[0]] / w[k[1]], .021 / .02)
m = G.alege(P, "martor"); assert {s for s in m if m[s] > 0} == set(k[:8]) and {s for s in m if m[s] < 0} == set(k[24:30]) and not G.alege({s: P[s] for s in k[:14]}, "model") and G.alege({s: P[s] for s in k[:15]}, "model")
# 7. cotațiile: suspendatele, cele fără ask și cele inversate nu contează
x = {"bid": 1, "ask": 1.1, "fundingRate": .5}; q = G.cotatii([{"symbol": "PF_AUSD", **x}, {"symbol": "PF_BUSD", **x, "suspended": True}, {"symbol": "PF_CUSD", "bid": 1}, {"symbol": "PF_DUSD", "bid": 2, "ask": 1}, {"symbol": "PI_AUSD", **x}]); assert q == {"PF_AUSD": (1.0, 1.1, .5)}
# 8. registrul, pe un ceas fals
db = tmp / "m.db"; pret = {s: 100.0 for s in P}; N = {"calc": 0}; ceas = [0]
def cot(): return {s: (p * .999, p * 1.001, .001) for s, p in pret.items()}, ceas[0]
def calc(zi, sim): N["calc"] += 1; assert set(sim) <= set(P); return {"zi": zi, "piete": P}
def la(zi, s, **a): ceas[0] = zi * ZI + s; return M.pas(db, "semn", cot, a.get("calcul", calc))
r = la(Z0, 600); assert r["stare"].startswith("așteaptă") and not N["calc"] and r["urmatoarea"] == Z0 * ZI + 1200, "înainte de 00:20 nu se alege"
r = la(Z0, 7 * H); assert not N["calc"] and not r["zile"], "nimic retroactiv"; Z1 = Z0 + 1
def cade(zi, sim): raise RuntimeError("întrerupt")
try: la(Z1, 1200, calcul=cade); assert False
except RuntimeError: pass
c = sqlite3.connect(db); una = lambda s, *a: c.execute(s, a).fetchone()[0]; assert una("SELECT COUNT(*) FROM pozitii") == 0 and una("SELECT COUNT(*) FROM zile") == 0, "calcul întrerupt: nimic scris"
r = la(Z1, 1800); assert r["stare"] == "lucrează" and r["model"]["deschise"] == r["martor"]["deschise"] == 14 and N["calc"] == 1
r = la(Z1, 2100); assert N["calc"] == 1 and una("SELECT COUNT(*) FROM pozitii") == 28 and una("SELECT COUNT(*) FROM scoruri") == 40; assert G.scrie_zi(db, {"zi": Z1, "piete": P}, cot()[0], ceas[0], "semn") is False, "repornirea nu dublează"
felie = 10000 / 7; lu, si = c.execute("SELECT pret_in, SUM(ABS(unitati) * pret_in) FROM pozitii WHERE carte = 'model' AND unitati > 0").fetchone(), c.execute("SELECT pret_in, SUM(ABS(unitati) * pret_in) FROM pozitii WHERE carte = 'model' AND unitati < 0").fetchone()
assert aprox(lu[0], 100.1) and aprox(si[0], 99.9) and aprox(lu[1], felie / 2, 1e-6) and aprox(si[1], felie / 2, 1e-6), "LONG intră la ask, SHORT la bid, câte jumătate de felie"
fh = lambda u_l, u_s, h: (-u_l + u_s) * .001 * h; ul, us = felie / 2 / 100.1, felie / 2 / 99.9                       # rata 0,001 USD pe unitate și oră
cost = felie * 8e-4 + (ul * 99.9 + us * 100.1) * 8e-4; ast = -(ul + us) * .2 - cost + fh(ul, us, 300 / 3600); assert aprox(r["model"]["deschise_net_usd"], ast, .006), (r["model"]["deschise_net_usd"], ast)
for zi in range(Z1, Z1 + 7):                                                                        # zilele 2–7: aplicația merge, dar calculul e oprit; ora 5 a primei zile lipsește
    for h in range(24):
        if (zi, h) in ((Z1, 0), (Z1, 5)) or (zi > Z1 and h < 7): continue
        la(zi, h * H + 1800)
assert [x[0] for x in c.execute("SELECT stare FROM zile ORDER BY zi")] == ["scrisă"] + ["ratată"] * 6 and N["calc"] == 1, "zilele ratate rămân ratate"
for i, s in enumerate(P): pret[s] = 110.0 if i >= 22 else 90.0
def fara(zi, sim): N["calc"] += 1; return {"zi": zi, "piete": {s: P[s] for s in k[:10]}}
D = Z1 + 7; r = la(D, 1500, calcul=fara); assert r["model"]["deschise"] == 0 and r["model"]["inchise"]["n"] == 14 and r["zile"][0]["stare"] == "fără poziții", "ieșire după 7 zile; sub 15 piețe rămâne numerar"
lipsa = una("SELECT MAX(ore_lipsa) FROM pozitii WHERE carte = 'model'"); assert lipsa == 1 + 6 * 7, lipsa
ore = 7 * 24 - 300 / 3600 - lipsa; ast = ul * (110 * .999 - 100.1) + us * (99.9 - 90 * 1.001) - felie * 8e-4 - (ul * 110 * .999 + us * 90 * 1.001) * 8e-4 + fh(ul, us, ore)
assert aprox(una("SELECT SUM(net) FROM pozitii WHERE carte = 'model'"), ast, 1e-6) and aprox(r["model"]["capital"], 10000 + ast, .006), "banii se închid la cent; finanțarea și cotațiile corecte"
assert r["model"]["inchise"]["plus"] == 14 and una("SELECT COUNT(*) FROM scoruri WHERE inchis_la IS NULL") == 0 and M.verifica(tmp / "alt.db")
e = V.evalueaza(db, ceas[0]); mm = V.masuri(db, ceas[0]); assert e["zile_masurate"] == 1 and e["zile_ratate"] == 6 and -1 <= mm["M1"]["corelatie"] <= 1 and e["la_26"] is None
# ieșire fără cotație: așteaptă o zi, apoi ultima cotație știută
la(D + 1, 1300); s0 = una("SELECT simbol FROM pozitii WHERE inchis_la IS NULL AND carte = 'model' ORDER BY simbol LIMIT 1"); ult = pret.pop(s0); la(D + 8, 1300, calcul=fara); assert una("SELECT COUNT(*) FROM pozitii WHERE simbol = ? AND inchis_la IS NULL", s0) >= 1
la(D + 9, 1300, calcul=fara); assert una("SELECT COUNT(*) FROM pozitii WHERE simbol = ? AND inchis_la IS NULL", s0) == 0 and una("SELECT motiv FROM pozitii WHERE simbol = ? AND zi = ?", s0, D + 1) == "ultima cotație cunoscută"
# calcul terminat după fereastră: nu se scrie
assert G.scrie_zi(db, {"zi": D + 10, "piete": P}, cot()[0], (D + 10) * ZI + 7 * H, "semn") is False
# 9. evaluarea: t și alfa ca în studiu; verdictul la 26 și 52 de săptămâni numai pe datele de atunci
y, z = [rnd.gauss(.1, 1) for _ in range(60)], [rnd.gauss(0, 1) for _ in range(60)]
try:
    import numpy as np
    n, X = 60, np.column_stack([np.ones(60), z]); b = np.linalg.solve(X.T @ X, X.T @ np.array(y)); u = (np.array(y) - X @ b)[:, None] * X; S = u.T @ u
    for i in range(1, 5): Q = u[i:].T @ u[:-i]; S += (1 - i / 5) * (Q + Q.T)
    Vr = np.linalg.inv(X.T @ X) @ S @ np.linalg.inv(X.T @ X); a, ta = V.alfa(y, z); assert aprox(a, b[0], 1e-9) and aprox(ta, b[0] / Vr[0, 0] ** .5, 1e-9)
    if "g" in globals(): assert aprox(V.nw_t(y), g["nw_t"](y), 1e-9)
except ImportError: pass
d2 = tmp / "e.db"
with G.deschide(d2) as c2, c2:
    for i in range(380):
        zi = Z0 + i; c2.execute("INSERT INTO zile VALUES (?,'scrisă',?,40,NULL,'','s')", (zi, zi * ZI + 1800)); bun = i < 175                       # modelul ordonează bine numai în primele 25 de săptămâni
        for j in range(20): c2.execute("INSERT INTO scoruri VALUES (?,?,?,?,1,100,?,0,?)", (zi, str(j), j, .02 + rnd.random() / 50, 100 * math.exp((j if bun else -j) / 100 + rnd.gauss(0, .1)), (zi + 7) * ZI + 1300))
        for kk in G.CARTI: c2.execute("INSERT INTO capital VALUES (?,?,?,?)", (zi, kk, 10000 * (1 + .001 * i + rnd.gauss(0, .003)), zi * ZI + 1300))
e = V.evalueaza(d2, (Z0 + 380) * ZI); assert e["la_26"]["verdict"].startswith("merge") and e["la_26"]["M1"]["t"] > 3 and e["la_52"]["verdict"] == "NU CONTINUĂ" and e["la_26"]["zile_masurate"] <= 175
# 10. amprenta: orice schimbare oprește; sfârșitul de linie Windows nu
vechi = M.DOSAR; cop = tmp / "pachet"; shutil.copytree(vechi, cop); M.DOSAR = cop
(cop / "registru.py").write_bytes((cop / "registru.py").read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")); M.verifica(tmp / "alt.db"); (cop / "registru.py").write_bytes(b"x")
try: M.verifica(tmp / "alt.db"); assert False
except RuntimeError: pass
M.DOSAR = vechi
try: M.verifica(db); assert False, "bază începută cu altă regulă"
except RuntimeError: pass
# 11. motorul: fără steag nu pornește nimic; cu steag pornește firul; eroarea merge numai în jurnal; rezumatul e atomic
from pariuai import engine as E  # noqa: E402
class Fals:
    def __init__(s): s.store, s.j = s, []
    def log(s, m, n): s.j.append((m, n))
radacina, rul, bat = E.config.ROOT, M.ruleaza, []; E.config.ROOT = tmp / "radacina"; E.config.ROOT.mkdir(); M.ruleaza = lambda *a: bat.append(threading.current_thread().name)
E.Engine._porneste_studii_separate(Fals()); time.sleep(.2); assert not bat; (E.config.ROOT / "MODEL_ZILNIC").write_text("0"); E.Engine._porneste_studii_separate(Fals()); time.sleep(.2); assert not bat, "steagul 0 = oprit"
(E.config.ROOT / "MODEL_ZILNIC").write_text("1\n"); E.Engine._porneste_studii_separate(Fals()); time.sleep(.3); assert bat == ["model-zilnic"]; E.config.ROOT, M.ruleaza = radacina, rul
fa, stop, pv = Fals(), threading.Event(), M.pas; M.pas = lambda *a, **b: (stop.set(), 1 / 0)[1]; M.ruleaza(fa, tmp, .01, stop); assert len(fa.j) == 1 and "ZeroDivisionError" in fa.j[0][0] and M.raspuns(tmp)["stare"].startswith("oprit")
stop.clear(); M.pas = lambda *a, **b: (stop.set(), {"stare": "lucrează"})[1]; M.ruleaza(fa, tmp, .01, stop); M.pas = pv; assert M.raspuns(tmp)["stare"] == "lucrează" and not (tmp / "model_zilnic.tmp").exists()
s = "".join(p.read_text(encoding="utf-8") for p in vechi.glob("*.py")); assert not any(x in s for x in ("AddOrder", "sendorder", "private", "api_key", "ghic"))
print("OK modelul zilnic")
