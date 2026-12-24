"""python3 studiu.py zilnic|orar  -> ../lucru/rez_<nume>.json (după protocol.json)"""
import sys, json, hashlib, math, numpy as np, pandas as pd
import figuri as F, date_fig as D
Z = 86400000
PR = json.load(open("protocol.json"))
for f, a in PR["amprente"].items(): assert hashlib.sha256(open(f, "rb").read()).hexdigest() == a, f
CFG = {"zilnic": dict(f="zilnic.csv.gz", pas=Z, fer=30, ist=120, gol=Z, H=[(5, "zilnic_5z", 1), (10, "zilnic_10z", 2)], mut=(10, 60)),
       "orar": dict(f="orar.csv.gz", pas=Z // 24, fer=720, ist=720, gol=Z, H=[(24, "orar_24h", 1)], mut=(2, 30))}
nume = sys.argv[1]; C = CFG[nume]; REP = 1000
d, afara = D.incarca(C["f"], C["pas"], C["fer"], C["ist"], C["gol"])
det = D.detectari(d)
O, Cl, TS, SEG = d.o.values, d.c.values, d.ts.values, d.seg.values
EL, T5 = d.elig.values, d.top5.values
ult = d.groupby("seg").ts.transform("size").values - 1 - d.poz.values   # bare rămase în segment
capat = TS.max()
viu = pd.Series(TS).groupby(SEG).transform("max").values >= capat - Z    # segment încă activ la capătul datelor
SPT = (TS // Z + 3) // 7
an = pd.to_datetime(TS, unit="ms").year.values; PER = np.where(an <= 2020, 0, np.where(an <= 2023, 1, 2))

def tabel(H):
    """Randamentul LONG brut dacă decizia e la închiderea barei i; NaN unde nu se poate."""
    n = len(O); i = np.arange(n); ok = (ult >= 1) & EL & ~((ult < H) & viu)
    ex = np.minimum(i + H, i + ult); r = np.full(n, np.nan)
    r[ok] = Cl[ex[ok]] / O[i[ok] + 1] - 1
    dur = (ex - i) * C["pas"] / (365 * Z)
    return r, 2 * (8e-4 + np.where(T5, 2.5e-4, 10e-4)), dur

def tstat(x, w, lag):
    n, m = len(x), x.mean()
    u, inv = np.unique(w, return_inverse=True); s = np.zeros(w.max() - w.min() + 1)
    np.add.at(s, w - w.min(), x - m)
    v0 = (s ** 2).sum(); v = v0 + 2 * sum((1 - k / (lag + 1)) * (s[k:] * s[:-k]).sum() for k in range(1, lag + 1) if len(s) > k)
    g = len(u); se = math.sqrt(max(v0, v) * g / max(g - 1, 1)) / n
    return m / se if se > 0 else 0.0, g

def fara_suprapuneri(b, H):
    tine, us, ui = [], -1, -1
    for x in b:
        if SEG[x] != us or x >= ui + H: tine.append(x); us, ui = SEG[x], x
    return np.array(tine, int)

def evalueaza(b, sens, H, lag, rng, R=REP):
    s = 1 if sens == "LONG" else -1; r, cost, dur = TAB[H]
    b = np.sort(b[~np.isnan(r[b])]); b = fara_suprapuneri(b, H)
    brut = s * r; net = brut - cost - (0.10 * dur if s > 0 else 0)
    x, y, w = net[b], brut[b], SPT[b]; t, g = tstat(x, w, lag); tb, _ = tstat(y, w, lag)
    u, inv = np.unique(w, return_inverse=True); pz = Z // C["pas"]; mm, mh = np.empty(R), np.empty(R); tinut = 0
    for k in range(R):
        sh = rng.integers(C["mut"][0], C["mut"][1] + 1, len(u)) * rng.choice([-1, 1], len(u)) * pz
        q = b + sh[inv]; ok = (q >= 0) & (q < len(O)); q = q[ok]; q = q[(SEG[q] == SEG[b[ok]]) & ~np.isnan(net[q])]
        mm[k] = net[q].mean(); mh[k] = (brut[q] > 0).mean(); tinut += len(q)
    per = {}
    for j, nm in enumerate(PR["perioade"]):
        m = PER[b] == j
        if m.sum(): per[nm] = dict(cazuri=int(m.sum()), net_pct=100 * x[m].mean(), brut_pct=100 * y[m].mean(), nimerit_pct=100 * (y[m] > 0).mean(), t=tstat(x[m], w[m], lag)[0])
    return dict(sens=sens, cazuri=len(b), piete=int(len(np.unique(d.simbol.values[b]))), saptamani=int(g), nimerit_pct=100 * (y > 0).mean(), castig_net_pct=100 * (x > 0).mean(),
        brut_pct=100 * y.mean(), net_pct=100 * x.mean(), net_median_pct=100 * float(np.median(x)), t=t, t_brut=tb, p_t=0.5 * math.erfc(t / math.sqrt(2)),
        martor_net_pct=100 * mm.mean(), martor_nimerit_pct=100 * mh.mean(), peste_martor_pct=100 * (x.mean() - mm.mean()), martor_q95_net_pct=100 * float(np.quantile(mm, .95)),
        p_martor=(1 + int((mm >= x.mean()).sum())) / (R + 1), bate_martori_pct=100 * float((mm < x.mean()).mean()), p_nimerit=(1 + int((mh >= (y > 0).mean()).sum())) / (R + 1),
        martor_pastrat_pct=100 * tinut / R / len(b), perioade=per)

if __name__ == "__main__":
    TAB = {H: tabel(H) for H, _, _ in C["H"]}
    rez = {"date": dict(bare=len(d), piete=int(d.simbol.nunique()), segmente=int(d.seg.nunique()), excluse=len(afara), bare_eligibile=int(EL.sum()), de_la=str(pd.to_datetime(TS.min(), unit="ms")), pana_la=str(pd.to_datetime(capat, unit="ms"))), "variante": {}, "descriptiv": {}}
    for H, et, lag in C["H"]:
        for ti, (tip, (sens, _)) in enumerate(F.TIPURI.items()):
            rez["variante"][f"{et}|{tip}"] = evalueaza(det.bara.values[(det.tip == tip).values], sens, H, lag, np.random.default_rng([PR["samanta"], H, ti]))
    H, et, lag = C["H"][0]; r = TAB[H][0]
    for tip in ("W", "M"):                                        # privit în viitor: intrare la al doilea vârf, dar numai la figurile confirmate ulterior
        e = det[det.tip == tip]; q = e.p2.values[EL[e.bara.values]]; s = 1 if tip == "W" else -1; x = s * r[q]; x = x[~np.isnan(x)]
        rez["descriptiv"][f"{tip}_cu_ochiul_dupa_fapt"] = dict(cazuri=len(x), nimerit_pct=100 * (x > 0).mean(), brut_pct=100 * x.mean())
    rng = np.random.default_rng(7); bune = np.where(~np.isnan(r))[0]  # proba hamului
    p = [evalueaza(rng.choice(bune, 3000, False), "LONG", H, lag, rng, 200) for _ in range(20)]
    b = rng.choice(bune, 6000, False); avantaj = b[rng.random(6000) < np.where(r[b] > 0, .62, .38)]
    z = evalueaza(avantaj, "LONG", H, lag, rng, 200)
    rez["descriptiv"]["proba_ham"] = dict(la_intamplare_p_martor=[round(v["p_martor"], 3) for v in p], la_intamplare_t=[round(v["t"], 2) for v in p], plantat={k: z[k] for k in ("net_pct", "t", "p_martor", "nimerit_pct")})
    json.dump(rez, open(f"../lucru/rez_{nume}.json", "w"), ensure_ascii=False, indent=1)
    for k, v in rez["variante"].items():
        print(f"{k:42}{v['cazuri']:6} nim {v['nimerit_pct']:5.1f}/{v['martor_nimerit_pct']:5.1f} p{v['p_nimerit']:.3f} brut {v['brut_pct']:6.2f} net {v['net_pct']:6.2f} t {v['t']:5.2f} mart {v['martor_net_pct']:6.2f} p {v['p_martor']:.3f} tin {v['martor_pastrat_pct']:.0f} | " + " ".join(f"{q['net_pct']:.2f}" for q in v["perioade"].values()))
    print(json.dumps(rez["descriptiv"])); print(rez["date"])
