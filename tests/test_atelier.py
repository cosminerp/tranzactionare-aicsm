"""Atelierul: limbajul, panoul, seriile, calculul și dovada, pe o bursă inventată. Seriile și tranzacțiile sunt socotite a doua oară aici, altfel (bucle simple, din definițiile din `limbaj.SERII`). Fără rețea, fără ceas."""
import json, math, shutil, sys, tempfile
from pathlib import Path
import numpy as np
R = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(R), str(R / "tests")]
import _atelier_sintetic as SI  # noqa: E402
from pariuai.atelier import calcul as C, clase, dovada as V, limbaj as L, panou as PN  # noqa: E402

rng = np.random.default_rng(5)


def refuzat(d, bucata=""):
    try: L.verifica(d)
    except L.Refuz as e: assert bucata in str(e), (str(e), bucata); return True
    raise AssertionError(f"trebuia refuzată: {d}")


# 1. Limbajul: listă închisă, câmp cu câmp.
B = {"nume": "O regulă", "univers": {"clasa": "mici", "volum_min_usd": 500000, "cel_mult_piete": 60}, "cand": [{"serie": "finantare_24h", "fata_de": "valoare", "op": "<", "prag": -0.0005}, {"serie": "volum_24h_raport", "op": ">", "prag": 2}],
     "sens": "LONG", "tine_ore": 8, "stop_pct": 5, "tinta_pct": None, "acoperire": "nimic", "cel_mult_deodata": 10}
r = L.verifica(B); assert L.verifica(r) == r == L.verifica(json.loads(json.dumps(r)))                                  # forma curată, verificată din nou, rămâne aceeași
assert L.amprenta(r) == L.amprenta(L.verifica({**B, "nume": "Alt nume", "cand": B["cand"][::-1]})) and L.amprenta(r) != L.amprenta(L.verifica({**B, "tine_ore": 9}))
for k, v, t in (("tine_ore", 0, "Cât se ține"), ("tine_ore", 721, ""), ("tine_ore", 2.5, "întreg"), ("tine_ore", True, ""), ("tine_ore", "8", ""), ("stop_pct", .1, "Stopul"), ("stop_pct", 60, ""), ("tinta_pct", float("nan"), "Ținta"), ("sens", "BUY", "Sensul"), ("sens", None, ""), ("acoperire", "eth", ""),
                ("cel_mult_deodata", 31, ""), ("cand", [], "între 1 și 4"), ("cand", B["cand"] * 3, ""), ("cand", [B["cand"][0]] * 2, "de două ori"), ("cand", "import os", ""), ("nume", "x", ""), ("nume", 7, ""), ("univers", {"clasa": "forex"}, "Clasa"), ("univers", {"clasa": "mari", "piete": ["BTC"]}, "necunoscute"),
                ("univers", {"volum_min_usd": 10}, "Volumul"), ("univers", [1], "obiect")): refuzat({**B, k: v}, t)
refuzat({**B, "cod": "print(1)"}, "cod"); refuzat("DROP TABLE", "obiect"); refuzat(None); refuzat({**B, "sens": "contra"}, "mișcare de preț"); refuzat({**B, "cand": [{"serie": "finantare_24h"}]}, "lipsesc")
for c, t in (({"serie": "__import__('os')", "op": "<", "prag": 1}, "nu există"), ({"serie": "ora", "op": "=", "prag": 24}, ""), ({"serie": "ora", "fata_de": "z30", "op": ">", "prag": 1}, "numai cu valoarea"), ({"serie": "btc_schimbare_4h", "fata_de": "loc", "op": ">", "prag": .5}, "nu are loc"),
             ({"serie": "prima", "fata_de": "loc", "op": ">", "prag": 1.5}, "pragul"), ({"serie": "prima", "op": "=", "prag": 1}, "„op”"), ({"serie": "prima", "op": ">", "prag": float("inf")}, ""), ({"serie": "prima", "op": ">", "prag": 1, "si": 2}, "necunoscute"), ({"op": ">", "prag": 1}, "")): refuzat({**B, "cand": [c]}, t)
try: L.verifica({**B, "cand": [{"serie": "prima", "op": ">", "prag": 0}]}, ["ora"]); raise AssertionError
except L.Refuz as e: assert "nu are încă istoric" in str(e)
c = L.verifica({**B, "sens": "contra", "cand": [{"serie": "pret_schimbare_4h"}, {"serie": "pret_abateri_4h", "op": ">", "prag": 2}]}); assert c["directie"] == "pret_schimbare_4h" and len(c["cand"]) == 1 and L.verifica(c) == c and L.amprenta(L.verifica(c)) == L.amprenta(c)
refuzat({**B, "sens": "contra", "directie": "prima"}, "directie"); refuzat({**B, "sens": "cu", "directie": ["pret_schimbare_4h"]}, "directie"); assert L.verifica({**B, "directie": "pret_schimbare_4h"})["directie"] is None and L.verifica({**B, "sens": "cu", "directie": "pret_schimbare_4h"})["directie"] == "pret_schimbare_4h"
assert L.verifica({**B, "nume": "<b>Tare</b>\n x"})["nume"] == "b Tare /b x"; assert "−0,05%" in L.in_cuvinte(r) and "în sens opus față de mișcarea prețului în ultimele 4 ore" in L.in_cuvinte(c) and all(s in L.descriere() for s in L.SERII) and "prima" not in L.descriere(["ora"]) and "garantat" not in L.descriere()
assert [L.nr(x) for x in (1234567, -0.05, 12.5, 100)] == ["1.234.567", "−0,05", "12,5", "100"], [L.nr(x) for x in (1234567, -0.05, 12.5, 100)]
assert clase.clasa("PF_XBTUSD") == "monede" and clase.clasa("PF_NVDAXUSD", "xStocks") == "actiuni" and clase.clasa("PF_USDTUSD", "Stablecoin") is None and clase.clasa("PF_XAUUSD") == "metale" and clase.clasa("PF_QQQXUSD") == "indici" and clase.clasa("PF_SOXLUSD", "Equities") is None

# 2. Panoul: ce s-a scris se citește la fel; originea timpului; amestecul de octeți e exact.
tmp = Path(tempfile.mkdtemp(prefix="atelier_")); S, D, Z = SI.bursa(1); P = PN.Panou(SI.scrie(tmp / "p", S, D, Z))
assert SI.ora(0) == 0 and SI.ora(100, 5) == 2405 and V.zi_text(0) == "2022-03-22" and P.ora_max == SI.ORE and PN.FIN_REALA_DIN == (np.datetime64("2025-12-17T09") - np.datetime64("2022-03-22T00")).astype(int)
x = np.r_[np.float32([1.5, -3e-9, 7e8, np.pi]), rng.normal(size=99).astype("f4")]; assert (PN._drept(PN._stramb(x), "<f4") == x).all()
for s in S:
    m, d = P.nr[s], D[s]; assert P.t0[m] == d["t0"] and len(P.c[m]) == len(d["c"]) and np.allclose(P.c[m], d["c"], rtol=1e-6) and np.allclose(P.h[m], d["h"], rtol=4e-5) and np.allclose(P.l[m], d["l"], rtol=4e-5) and np.allclose(P.v[m], d["vol"] * d["c"], rtol=6e-4) and ((P.v[m] == 0) == d["gol"]).all()
    ok = np.isfinite(d["fin"]); assert (np.isfinite(P.fin[m]) == ok).all() and np.allclose(P.fin[m][ok], d["fin"][ok], atol=1e-9)

# 3. Fiecare serie, socotită a doua oară din definiție, la ore luate la întâmplare.
usd = {s: P.v[P.nr[s]].astype(float) for s in S}


def zile_usd(s, zi): t0, v = D[s]["t0"], usd[s]; a, b = max(zi * 24 - t0, 0), (zi + 1) * 24 - t0; return float(v[a:b].sum()) if b > 0 and a < len(v) else None


def med30(s, zi):
    x = [zile_usd(s, z) for z in range(max(zi - 30, 0), zi)]; x = [y for y in x if y is not None]; return float(np.median(x)) if len(x) >= 10 else 0.0


def naiv(serie, s, g):
    d = D[s]; m = P.nr[s]; c, h, l, v = (q[m].astype(float) for q in (P.c, P.h, P.l, P.v)); i = g - d["t0"]; j = S.index(s); nan = float("nan"); k = math.floor((g + 1 - 2) / 24) - 1
    ret = lambda a: math.log(c[a] / c[a - 1]) if a > 0 else 0.0  # noqa: E731
    ab = lambda e, w, mn: float(np.std([ret(a) for a in range(max(e - w + 1, 0), e + 1)])) if min(w, e + 1) >= mn else nan  # noqa: E731
    zi = lambda t, q: float(t[q, j]) if 0 <= q < len(t) else nan  # noqa: E731
    p = serie.split("_")
    if serie.startswith("pret_schimbare"): w = int(p[2][:-1]) * (24 if p[2][-1] == "z" else 1); return c[i] / c[i - w] - 1 if i >= w else nan
    if serie.startswith("pret_abateri"): w = int(p[2][:-1]); return abs(math.log(c[i] / c[i - w])) / (ab(i - w, 720, 240) * math.sqrt(w)) if i >= w else nan
    if serie.startswith("volum"):
        w = int(p[1][:-1]); b = v[max(i - w + 1 - 720, 0):max(i - w + 1, 0)]; return v[max(i - w + 1, 0):i + 1].sum() / w / b.mean() if len(b) >= 240 else nan
    if serie == "volatilitate_24h": return ab(i, 24, 24) * math.sqrt(24)
    if serie == "volatilitate_raport": return ab(i, 24, 24) / ab(i - 24, 720, 240) if i >= 24 else nan
    if serie.startswith("distanta"): w = int(p[2][:-1]) * 24; return nan if i + 1 < w else c[i] / (h[i - w + 1:i + 1].max() if p[1] == "max" else l[i - w + 1:i + 1].min()) - 1
    if serie.startswith("finantare"):
        w = {"acum": 1, "24h": 24, "7z": 168}[p[1]]; f = d["fin"][max(i - w + 1, 0):i + 1]
        if np.isfinite(f).sum() >= .9 * w: return float(np.nanmean(f)) * w
        e = (g + 1) // 24 - 1; e = [zi(Z["fin_zi"], q) for q in range(e - (6 if w == 168 else 0), e + 1)]; return sum(e) / (24 if w == 1 else 1)
    if serie in ("prima", "raport_long"): return zi(Z[serie], k)
    if serie.startswith("pozitii"): w = 1 if serie.endswith("24h") else 7; return zi(Z["oi"], k) / zi(Z["oi"], k - w) - 1 if k >= w else nan
    if serie == "lichidari_raport": x = [zi(Z["lichidari"], q) for q in range(max(k - 30, 0), k)]; x = [y for y in x if y == y]; return zi(Z["lichidari"], k) / np.mean(x) if len(x) >= 20 else nan
    if serie == "agresori_net": a, b = max(k * 24 - d["t0"], 0), (k + 1) * 24 - d["t0"]; u = (v[a:b] / c[a:b]).sum() if b > 0 else 0; return min(max(zi(Z["agresor"], k) / u, -1), 1) if u > 0 else nan
    if serie.startswith("btc"): return naiv("pret" + serie[3:], "PF_XBTUSD", g)
    if serie == "piete_care_urca_24h":
        x = [naiv("pret_schimbare_24h", q, g) for q in SI.MONEDE if d2(q, g) and med30(q, (g + 1) // 24) >= 25000]; x = [y for y in x if y == y]; return float(np.mean([y > 0 for y in x])) if len(x) >= 10 else nan
    if serie == "varsta_zile": return i / 24 + (1000 if d["t0"] < 72 else 0)
    import datetime as dt; t = dt.datetime(2022, 3, 22) + dt.timedelta(hours=int(g) + 1); return t.hour if serie == "ora" else t.weekday()


def d2(s, g): return 0 <= g - D[s]["t0"] < len(D[s]["c"])


puncte = [(S[int(j)], int(g)) for j, g in zip(rng.integers(0, len(S), 60), rng.integers(300, SI.ORE, 60)) if d2(S[int(j)], int(g))] + [("PF_M07USD", 1000), ("PF_M07USD", 1300), ("PF_M05USD", 3499), ("PF_M10USD", 2063), ("PF_XBTUSD", SI.ORE - 1), ("PF_M03USD", SI.ORE - 80 * 24 + 3), ("PF_M03USD", SI.ORE - 80 * 24 - 1)]
for serie in L.SERII:
    for s, g in puncte:
        a, b = float(P.serie(serie, P.nr[s])[g - D[s]["t0"]]), naiv(serie, s, g); assert (a != a and b != b) or abs(a - b) <= 2e-4 * max(abs(b), 1e-3), (serie, s, g, a, b)
for s, g in puncte[:25]:                                                                    # z30, procent90
    m, i = P.nr[s], g - D[s]["t0"]; x = P.serie("volatilitate_24h", m).astype(float); w = x[max(i - 719, 0):i + 1]; w = w[np.isfinite(w)]; a = P.fata_de("volatilitate_24h", m, "z30", np.array([i]))[0]
    assert (a != a and len(w) < 240) or abs(a - (x[i] - w.mean()) / w.std()) < 2e-3, (s, g, a)
    q = [x[i - 8 * k] for k in range(1, 271) if i - 8 * k >= 0]; q = [y for y in q if y == y]; a = P.fata_de("volatilitate_24h", m, "procent90", np.array([i]))[0]; assert (a != a and len(q) < 90) or abs(a - np.mean([(y < x[i]) + .5 * (y == x[i]) for y in q])) < 1e-9
for vmin, cate in ((1e5, 12), (4e5, 100), (4e5, 3)):
    U = P.in_univers({"clasa": "toate", "volum_min_usd": vmin, "cel_mult_piete": cate})
    for zi in rng.integers(12, SI.ZILE, 8):
        x = [(q, s) for q, s in sorted(((med30(s, zi), s) for s in S), reverse=True) if q >= vmin]; assert {s for s, u in zip(P.S, U[zi]) if u} == {s for q, s in x[:cate]} and (cate < 100 or 0 < len(x) < 20), (zi, len(x))
mici, mari = (P.in_univers({"clasa": k, "volum_min_usd": 5e4, "cel_mult_piete": 100})[100] for k in ("mici", "mari")); assert mari.sum() == 20 and not (mici & mari).any() and 0 < mici.sum() <= 6 and all(P.clase[m] == "monede" for m in np.flatnonzero(mici | mari))


# 4. Calculul, a doua oară, cu bucle simple: aceleași tranzacții, aceleași prețuri, aceeași ordine.
def regula(**k): return L.verifica({**{"nume": "probă", "univers": {"clasa": "toate", "volum_min_usd": 50000, "cel_mult_piete": 100}, "sens": "LONG", "tine_ore": 24, "cel_mult_deodata": 5}, **k})


def semnale_naive(r, g0, g1):
    o = []; u = P.in_univers(r["univers"]); f = {}
    for g in range(g0, g1):
        viu = [s for s in P.S if d2(s, g) and u[(g + 1) // 24, P.nr[s]]]; loc = {}
        for q in r["cand"]:
            if q["fata_de"] == "loc":
                x = {s: float(P.serie(q["serie"], P.nr[s])[g - D[s]["t0"]]) for s in viu}; x = {s: y for s, y in x.items() if y == y}; loc[id(q)] = {s: (sum(z < y for z in x.values()) + (sum(z == y for z in x.values()) - 1) / 2) / (len(x) - 1) for s, y in x.items()} if len(x) >= 10 else {}
        for s in sorted(viu, key=lambda s: (-P.med[(g + 1) // 24, P.nr[s]], P.nr[s])):
            m, i = P.nr[s], g - D[s]["t0"]
            for q in r["cand"]:
                y = loc[id(q)].get(s, float("nan")) if q["fata_de"] == "loc" else float(P.fata_de(q["serie"], m, q["fata_de"], np.array([i]))[0])
                if not (y < q["prag"] if q["op"] == "<" else y > q["prag"] if q["op"] == ">" else y == q["prag"]): break
            else:
                d = float(P.serie(r["directie"], m)[i]) if r["directie"] else 0; se = {"LONG": 1, "SHORT": -1, "contra": -int(np.sign(d)) if d == d else 0, "cu": int(np.sign(d)) if d == d else 0}[r["sens"]]
                if se: o.append((g, m, se))
    return o


def tranzactii_naive(r, sem, pana):
    T, tin = [], {}
    def cost(g, m): x = Z["spread"][:(g + 1) // 24 + 1, S.index(P.S[m])]; return (6 + float(x[np.isfinite(x)][-1]) / 2) / 1e4                                    # ultimul spread știut
    def fin(m, s, a, b):                                                                    # orele a+1…b
        x, t0 = 0.0, int(P.t0[m]); real, e = P.fin[m], Z["fin_zi"][:, S.index(P.S[m])]
        for i in range(a - t0 + 1, b - t0 + 1): f = float(real[i]); f = f if f == f else float(e[(i + t0) // 24]) / 24; x += (f if f == f else 1.25e-5 if s > 0 else 0)
        return -s * x
    for g, m, s in sem:
        for k in [k for k, x in tin.items() if x <= g]: del tin[k]
        if m in tin or len(tin) >= r["cel_mult_deodata"]: continue
        t0 = int(P.t0[m]); c, h, l, v = (q[m] for q in (P.c, P.h, P.l, P.v)); n = len(c); i = g - t0; H = r["tine_ore"]
        if i + 1 >= n:
            if P.vii[m]: T.append((g, m, s, 4)); tin[m] = g + 1
            continue
        e = next((a for a in range(i + 1, min(i + 7, n)) if v[a] > 0), None)
        if e is None: continue
        plan = e + H; mot, dbl = 0, 1
        if plan >= n: x, mot, dbl = (n - 1, 4, 1) if P.vii[m] else (n - 1, 3, 2)
        else:
            x = next((a for a in range(plan, min(plan + 25, n)) if v[a] > 0), None)
            if x is None: x, mot, dbl = plan, 3, 2
        pe, px = float(c[e]), float(c[x])
        for a in range(e + 1, x + 1):
            if r["stop_pct"]:
                ps = pe * (1 - s * r["stop_pct"] / 100); rau = float(l[a] if s > 0 else h[a])
                if s * (rau - ps) <= 0: px, x, mot, dbl = ps + .1 * (rau - ps), a, 1, 1; break
            if r["tinta_pct"]:
                pt = pe * (1 + s * r["tinta_pct"] / 100)
                if s * (float(h[a] if s > 0 else l[a]) - pt) > 0: px, x, mot, dbl = pt, a, 2, 1; break
        a, b = t0 + e, t0 + x; co = cost(a, m) + dbl * cost(b, m); ac = 0.0; H_ = [] if r["acoperire"] == "nimic" else [("PF_XBTUSD", 1.0)] if r["acoperire"] == "btc" else [("PF_XBTUSD", .5), ("PF_ETHUSD", .5)] if P.clase[m] == "monede" else [("PF_QQQXUSD", 1.0)]
        if r["acoperire"] == "btc" and P.S[m] == "PF_XBTUSD": H_ = []
        for y, w in H_: k = P.nr[y]; q = P.c[k]; ac += w * (-s * (float(q[b]) / float(q[a]) - 1) + fin(k, -s, a, b)); co += w * (cost(a, k) + cost(b, k))
        br, fi = s * (px / pe - 1), fin(m, s, a, b); T.append((g, m, s, mot, a, b, br, co, fi, ac, br + fi + ac - co)); tin[m] = g + (b - (t0 + plan)) + H if mot == 0 else b
    return T


REG = [dict(cand=[{"serie": "finantare_24h", "op": "<", "prag": -.0001}, {"serie": "volum_24h_raport", "op": ">", "prag": .8}], tine_ore=13, stop_pct=2, tinta_pct=3, cel_mult_deodata=3),
       dict(cand=[{"serie": "pret_schimbare_4h"}, {"serie": "pret_abateri_4h", "op": ">", "prag": 1.5}], sens="contra", tine_ore=7, acoperire="btc", cel_mult_deodata=30),
       dict(cand=[{"serie": "finantare_7z", "fata_de": "loc", "op": "<", "prag": .15}, {"serie": "ora", "op": "=", "prag": 0}], tine_ore=168, acoperire="piata", cel_mult_deodata=30),
       dict(cand=[{"serie": "volatilitate_24h", "fata_de": "procent90", "op": ">", "prag": .8}, {"serie": "prima", "fata_de": "z30", "op": ">", "prag": .5}], sens="SHORT", tine_ore=50, stop_pct=4, cel_mult_deodata=4),
       dict(cand=[{"serie": "varsta_zile", "op": ">", "prag": 1}], univers={"clasa": "actiuni", "volum_min_usd": 50000, "cel_mult_piete": 5}, sens="cu", tine_ore=24, acoperire="piata"), dict(cand=[{"serie": "varsta_zile", "op": ">", "prag": 0}], tine_ore=1, cel_mult_deodata=8)]
REG[4]["cand"] = [{"serie": "pret_schimbare_12h", "op": ">", "prag": -.5}]; motive = set()
REG += [dict(cand=[{"serie": "varsta_zile", "op": ">", "prag": 0}], tine_ore=5, cel_mult_deodata=30), dict(cand=[{"serie": "volum_1h_raport", "fata_de": "loc", "op": "<", "prag": .01}], sens="SHORT", tine_ore=3, cel_mult_deodata=30)]      # toate piețele, și în pauzele lor; ore fără volum pe mai multe piețe deodată: locuri egale
for k, q in enumerate(REG):
    r = regula(**q); g, m, s = C.semnale(P, r); a0, a1 = (3000, 4000) if k in (3, 5) else (240, SI.ORE) if k == 2 else (2000, 2100) if k == 6 else (3200, 3900); sn = semnale_naive(r, a0, a1); z = (g >= a0) & (g < a1)
    assert sn and sn == list(zip(g[z].tolist(), m[z].tolist(), s[z].tolist())), (k, len(sn), int(z.sum()))
    T = C.tranzactii(P, r, (g, m, s)); N = tranzactii_naive(r, list(zip(g.tolist(), m.tolist(), s.tolist())), SI.ORE); assert len(N) == len(T["g"]) > 20, (k, len(N), len(T["g"])); motive |= set(T["motiv"].tolist())
    for i, x in enumerate(N):
        assert x[:4] == (T["g"][i], T["m"][i], T["sens"][i], T["motiv"][i]), (k, i, x, {c: T[c][i] for c in C.CAMPURI})
        if x[3] != 4: assert x[4:6] == (T["intrare"][i], T["iesire"][i]) and all(abs(a - T[c][i]) < 2e-6 for a, c in zip(x[6:], ("brut", "cost", "fin", "acop", "net"))), (k, i, x, {c: T[c][i] for c in C.CAMPURI})
    o = np.argsort(T["g"], kind="stable"); assert (T["intrare"] > T["g"]).all() and (T["iesire"] >= T["intrare"]).all()
assert motive == {0, 1, 2, 3, 4}, motive
r = regula(cand=REG[0]["cand"], tine_ore=5, stop_pct=2, tinta_pct=3); m = P.nr["PF_M02USD"]; h, l = P.h[m].copy(), P.l[m].copy(); e = next(i for i in range(3001, 4000) if (P.v[m][i:i + 8] > 0).all() and (h[i + 1:i + 6] < 1.019 * P.c[m][i]).all() and (l[i + 1:i + 6] > .981 * P.c[m][i]).all())
P.h[m][e + 2], P.l[m][e + 2] = 1.05 * P.c[m][e], .95 * P.c[m][e]                                # aceeași bară atinge și stopul, și ținta: se socotește stopul, umplut mai rău cu o zecime din cât a fost depășit
for s, pret in ((1, .98 - .1 * .03), (-1, 1.02 + .1 * .03)): x = C.Executie(P, r).tranzactie(m, e - 1, s); assert x[10] == C.STOP and x[3] == e + 2 and abs(x[5] - s * (pret - 1)) < 1e-6, x
P.h[m], P.l[m] = h, l

# 5. Viitorul nu schimbă trecutul: cu datele tăiate la o oră oarecare, semnalele de până atunci sunt aceleași.
for pana in (2600, 3501, SI.ORE - 80 * 24 + 30):
    pana = pana // 24 * 24 + 24; Q = PN.Panou(SI.scrie(tmp / f"t{pana}", S, D, Z, pana))
    for q in REG[:5]:
        a, b = C.semnale(P, regula(**q)), C.semnale(Q, regula(**q)); z = a[0] < pana; assert [(int(g), P.S[m], int(s)) for g, m, s in zip(*(x[z] for x in a))] == [(int(g), Q.S[m], int(s)) for g, m, s in zip(*b)], (pana, q)
        assert [x for x in zip(*C.semnale(P, regula(**q), de_la=pana - 1)) if x[0] == pana - 1] == [x for x in zip(*a) if x[0] == pana - 1]                            # pe viu se cere numai ora de acum

# 6. Dovada.
assert V.prag(1) == V.prag(5) == 2 and abs(V.prag(60) - 2.8615) < 1e-3 and abs(V.prag(200) - 3.2552) < 1e-3
x = rng.normal(.1, 1, 400); zi = np.repeat(np.arange(100), 4); e = np.array([(x[zi == d] - x.mean()).sum() for d in range(100)]); vr = (e @ e + 2 * .5 * (e[1:] @ e[:-1])) * 100 / 99; assert abs(V.t_pe_zile(x, zi, 5) - x.sum() / math.sqrt(vr)) < 1e-9
ts = [V.t_pe_zile(np.repeat(rng.normal(0, 1, 60), 10) + rng.normal(0, .1, 600), np.repeat(np.arange(60), 10), 5) for _ in range(300)]; assert .8 < np.std(ts) < 1.35                                       # zece piețe care merg la fel într-o zi sunt o dovadă, nu zece
r = regula(cand=[{"serie": "varsta_zile", "op": ">", "prag": 0}], tine_ore=6)


def facute(med_vazut, med_ascuns, n_asc=40, n=300, cost=.001, jum=None, ab=.004):
    g = np.r_[np.sort(rng.integers(300, SI.ORE - 2300, n)), np.sort(rng.integers(SI.ORE - 2150, SI.ORE - 60, n_asc))]; k = len(g); z = rng.normal(0, ab, k); z[:n // 2] += med_vazut - z[:n // 2].mean(); z[n // 2:n] += med_vazut - z[n // 2:n].mean(); z[n:] += med_ascuns - (z[n:].mean() if n_asc else 0)
    if jum: z[:n // 2] += jum; z[n // 2:n] -= jum
    return {"m": rng.integers(0, 9, k), "g": g, "intrare": g + 1, "iesire": g + 7, "sens": np.ones(k, int), "brut": z + cost, "cost": np.full(k, cost), "fin": np.zeros(k), "acop": np.zeros(k), "net": z, "motiv": np.zeros(k, int)}


for T, nr, trece, asc, text in ((facute(.003, .002), 1, True, "trece", None), (facute(.0011, .002, ab=.0065), 1000, False, "trece", "pragul după 1000"), (facute(.003, -.002), 1, False, "nu trece", "nu iese pe plus"), (facute(.003, .002, 19), 1, False, "prea puține", "prea puține tranzacții"),
                                (facute(.003, .002, cost=.02), 1, False, "trece", "cost cu jumătate"), (facute(.003, .002, jum=.0034), 1, False, "trece", "una din cele două jumătăți"), (facute(.003, .002, n=25), 1, False, "trece", "prea puține tranzacții pe istoricul văzut")):
    z, a = V.judeca(P, T, r, nr); assert z["trece"] is trece and z["ascuns"] == asc and (trece or any(text in q for q in z["de_ce_nu"])), (z, text); t = json.dumps(z); assert a["ascuns"]["n"] and str(a["ascuns"].get("net_pb")) not in t.replace(str(z["net_pb"]), "")        # cifrele ascunse nu ies
z, _ = V.judeca(P, facute(.003, .002), r, 1); v = z["vazut"]; assert v["n"] == 300 and abs(v["net_pb"] - 30) < .1 and abs(sum(q["n"] for q in v["pe_ani"].values()) - 300) == 0 and set(v["pe_ani"]) <= {"2022"} and v["cost_pb"] == 10 and v["net_cost_15_pb"] == 25 and z["vazut_pana"] < z["date_pana"] == "2022-10-18"
z, _ = V.judeca(P, {k: np.zeros(0, int if k in ("m", "g", "intrare", "iesire", "sens", "motiv") else float) for k in C.CAMPURI}, r, 1); assert not z["trece"] and z["n"] == 0

# 7. Un semnal adevărat, sădit în prețuri, se vede; pe prețuri fără el, aceeași regulă nu trece.
q = dict(cand=[{"serie": "prima", "op": "<", "prag": -.001}, {"serie": "ora", "op": "=", "prag": 2}], tine_ore=24, cel_mult_deodata=20, acoperire="btc")
for semnal, trece in ((.03, True), (0.0, False)):
    Q = PN.Panou(SI.scrie(tmp / f"s{semnal}", *SI.bursa(3, semnal))); T = C.tranzactii(Q, regula(**q)); z, _ = V.judeca(Q, T, regula(**q), 60); assert z["trece"] is trece and z["vazut"]["net_pb"] - z["vazut"]["la_intamplare_pb"] > 200 * trece - 60, (semnal, z)      # la ore întâmplătoare, aceleași piețe aduc mult mai puțin

# 8. Împărțirea unei acțiuni: prețul se rupe de 8 ori, seriile nu.
assert PN.impartire(8.7) == 8 and PN.impartire(1 / 10.2) == 1 / 10 and PN.impartire(1.3) is None and PN.impartire(.93) is None and PN.impartire(2.03) == 2
m = P.nr["PF_SNDKUSD"]; c0 = float(P.c[m][-1]); v0 = P.serie("pret_schimbare_24h", m)[-1]; k = P.adauga(m, SI.ORE, [c0 / 8.05], [c0 / 8], [c0 / 8.1], [1e5]); assert k == 8 and abs(P.c[m][-2] - c0 / 8) < 1e-3; P.aseaza(); assert abs(P.serie("pret_schimbare_24h", m)[-2] - v0) < 1e-6 and abs(P.serie("pret_schimbare_1h", m)[-1] - (8 / 8.05 - 1)) < 1e-6
inainte = P.c[m].copy(); x = D["PF_SNDKUSD"]; brut = [np.r_[x[k][-6:], c0 / 8.05] for k in ("c", "h", "l")]; assert P.adauga(m, SI.ORE - 6, *brut, np.ones(7)) is None and np.allclose(P.c[m], inainte, rtol=1e-6) and P.impartiri["PF_SNDKUSD"] == [[SI.ORE, 8]]      # ziua luată din nou, în unitățile vechi
P.scrie_coada(); Q = PN.Panou(P.dosar); assert np.allclose(Q.c[m], P.c[m], rtol=1e-6) and np.allclose(Q.l[m], P.l[m], rtol=6e-5) and Q.ora_max == SI.ORE + 1 and all(np.allclose(a, b, rtol=1e-6) for a, b in zip(Q.c, P.c))
shutil.rmtree(tmp, ignore_errors=True)
print("ATELIER_CALCUL_OK")
