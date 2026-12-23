import math, random, sys; from pathlib import Path; sys.path.insert(0, str(Path(__file__).resolve().parent)); import filtru30 as F
a = F.estimeaza("a", .70, 1.0, 3.0); b = F.estimeaza("b", .45, 2.0, 1.0); assert a["decizie"] == "REFUZĂ" and abs(a["E"] + .2) < 1e-12 and b["decizie"] == "ACCEPTĂ" and abs(b["E"] - .35) < 1e-12
assert F.estimeaza("c", .5, 1, 1)["decizie"] == "REFUZĂ" and F.estimeaza("d", float("nan"), 1, 1)["motiv"] == "estimare indisponibilă" and F.estimeaza("e", .9, None, 1)["decizie"] == "REFUZĂ"
r = random.Random(1); R = []
for _ in range(1500):
    x = [r.gauss(0, 1), r.gauss(0, 1), None if r.random() < .1 else r.gauss(5, 2)]; q = 1 / (1 + math.exp(-(1.2 * x[0] - .3))); R.append((x, 1.0 if r.random() < q else -1.0))
m = F.Model(R[:1000], R[1000:1200]); t = R[1200:]; br = lambda f: sum((f(x) - (y > 0)) ** 2 for x, y in t) / len(t); assert br(m.p) < br(lambda x: .45) - .03 and m.lip == [2] and m.G == 1.0 == m.L
assert abs(m.w[0] - 1.2) < .35 and abs(m.w[1]) < .25; m2 = F.Model(R[:1000], R[1000:1200]); assert m2.w == m.w; assert F.Model(R[:40], []).G is None or F.Model(R[:40], []).L is None
print("OK   70% câștigătoare cu net negativ → refuz; 45% cu net pozitiv → acceptă; egalitate și lipsă → refuz; efectul plantat recuperat; reproductibil")
