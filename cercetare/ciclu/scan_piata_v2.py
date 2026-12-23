"""[v2, contraaudit 22.12 seara] Corecții față de v1: (1) universul se alege la fiecare reechilibrare NUMAI din trecut (piață cu ≥ 90% din
ultimele 720 de bare orare prezente), nu după numărul total de bare din tot instantaneul; (2) clasamentul nu mai cere existența prețului
viitor: toate pozițiile alese sunt urmărite — fără deschidere la bara următoare = „fără intrare” (numărate), fără închidere la orizont =
ieșire la ultima închidere disponibilă dinaintea orizontului (numărate); (3) nicio poziție nu trece granița perioadei: reechilibrările cu
i + h ≥ sfârșitul perioadei sunt excluse (în v1, la 72 h, 2864→2936 trecea de 2892 și 3972→4044 de 4014); (4) t se calculează pe ZILE DE
REECHILIBRARE și se raportează separat zilele calendaristice acoperite; (5) universul din trecut cere 720 de ore de istoric, deci evaluarea
începe la bara 720 (nu 200) și granițele celor trei perioade se mută: v1 și v2 NU sunt comparabile cifră cu cifră. Semnalele, orizonturile,
costul și pragul sunt cele din v1.
Căutare de tipare pe TOATĂ piața (nu pe tranzacțiile contului), 22.12 — cererea lui Cosmin. Instantaneu imuabil, numai citire.
Familii simple, fixate ÎNAINTE de a vedea rezultatul: pe fiecare oră de reechilibrare se ordonează piețele după un semnal cunoscut la
închiderea barei; LONG cele mai sus 20%, SHORT cele mai jos 20% (neutru pe piață); intrare la deschiderea barei următoare, ieșire
după h ore; cost 21 pb dus-întors pe fiecare poziție. Semnale: impuls pe 6 / 24 / 72 / 168 h, finanțarea ultimelor 24 h, volatilitatea
pe 72 h, distanța față de maximul pe 7 zile, volumul relativ × sensul ultimelor 6 h; fiecare și inversat; h = 6 / 24 / 72.
Perioade pe timp: dezvoltare 60% / evaluare 25% / final 15%. Se aleg cei mai buni 3 pe DEZVOLTARE și numai ei se citesc pe evaluare
și final. Corecție pentru numărul de încercări (Bonferroni pe t-ul zilnic). Nimic nu se activează din acest rezultat."""
import json, math, os, sqlite3, statistics
AICI = os.path.dirname(os.path.abspath(__file__)); H = 3600000; COST = 21.0
c = sqlite3.connect("file:" + os.path.join(AICI, "inst_final", "instantaneu.db").replace("\\", "/") + "?mode=ro&immutable=1", uri=True)
n = {s: k for s, k in c.execute("SELECT symbol, COUNT(*) FROM candles WHERE symbol LIKE '%/USD:USD' GROUP BY symbol")}
syms = sorted(s for s, k in n.items() if not s.startswith(("USDC", "USDT")))                 # fără filtru pe numărul total de bare (ar folosi viitorul)
syms = [s for s in syms if not s.split("/")[0].endswith("X") or s.split("/")[0] in ("AVAX", "TRX", "IMX", "SNX", "DYDX", "CFX", "STX", "CVX", "IOTX")]   # fără acțiunile-jeton (sesiuni)
T = sorted({r[0] for r in c.execute("SELECT ts FROM candles WHERE symbol = 'BTC/USD:USD'")}); ix = {t: i for i, t in enumerate(T)}; N = len(T)
O = {}; C = {}; Hh = {}; V = {}; F = {}
for s in syms:
    o = [None] * N; cl = [None] * N; hi = [None] * N; v = [None] * N
    for ts, a, h_, b, vol in c.execute("SELECT ts, o, h, c, v FROM candles WHERE symbol = ? ORDER BY ts", (s,)):
        i = ix.get(ts)
        if i is not None and a and b and a > 0 and b > 0: o[i], cl[i], hi[i], v[i] = a, b, h_ or b, vol or 0.0
    O[s], C[s], Hh[s], V[s] = o, cl, hi, v
    f = [None] * N
    for ts, r in c.execute("SELECT ts, rate FROM funding WHERE symbol = ? ORDER BY ts", (s,)):
        i = ix.get(ts)
        if i is not None: f[i] = r
    F[s] = f
c.close()
PRE = {}
for s in syms:                                          # numărul de bare prezente până la i (prefix), pentru universul din trecut
    p = [0] * (N + 1)
    for i in range(N): p[i + 1] = p[i] + (1 if C[s][i] else 0)
    PRE[s] = p
def in_univers(s, i): return i >= 720 and PRE[s][i + 1] - PRE[s][i - 719] >= 648 and bool(C[s][i])
def ret(s, i, k):
    a, b = C[s][i - k] if i - k >= 0 else None, C[s][i]
    return None if not a or not b else b / a - 1
def sem_impuls(k): return lambda s, i: ret(s, i, k)
def sem_fin(s, i):
    v = [x for x in F[s][max(0, i - 23):i + 1] if x is not None]
    return sum(v) if len(v) >= 12 else None
def sem_vol(s, i):
    r = [ret(s, j, 1) for j in range(i - 71, i + 1)] if i >= 72 else []
    r = [x for x in r if x is not None]
    return statistics.pstdev(r) if len(r) >= 48 else None
def sem_dist(s, i):
    h = [x for x in Hh[s][max(0, i - 167):i + 1] if x]
    return None if len(h) < 100 or not C[s][i] else C[s][i] / max(h) - 1
def sem_volrel(s, i):
    if i < 174: return None
    a = [x for x in V[s][i - 5:i + 1] if x is not None]; b = [x for x in V[s][i - 173:i - 5] if x is not None]
    r6 = ret(s, i, 6)
    if len(a) < 6 or len(b) < 100 or not sum(b) or r6 is None: return None
    return (sum(a) / 6) / (sum(b) / len(b)) * (1 if r6 > 0 else -1)
SEM = {"impuls_6h": sem_impuls(6), "impuls_24h": sem_impuls(24), "impuls_72h": sem_impuls(72), "impuls_168h": sem_impuls(168),
       "finantare_24h": sem_fin, "volatilitate_72h": sem_vol, "distanta_maxim_7z": sem_dist, "volum_relativ_x_sens": sem_volrel}
i0, i1 = 720, N - 80
a_dev, a_ev = i0 + int(0.60 * (i1 - i0)), i0 + int(0.85 * (i1 - i0))
PER = {"dezvoltare": (i0, a_dev), "evaluare": (a_dev, a_ev), "final": (a_ev, i1)}
CONTROL = {}
def ruleaza(nume, h, inv, lo, hi_):
    zile = {}; poz = 0; fara_intrare = 0; fara_iesire = 0; ultim = None; cal = set(); excluse_granita = 0
    for i in range(lo, hi_, h):
        if i + h >= hi_: excluse_granita += 1; continue             # poziția ar trece în perioada următoare
        x = [(SEM[nume](s, i), s) for s in syms if in_univers(s, i)]
        x = [(v, s) for v, s in x if v is not None]                 # numai informație de la închiderea barei i sau dinainte
        if len(x) < 20: continue
        x.sort(); k = max(2, len(x) // 5)
        jos, sus = x[:k], x[-k:]
        if inv: jos, sus = sus, jos
        def r1(s):
            nonlocal fara_intrare, fara_iesire
            if not O[s][i + 1]: fara_intrare += 1; return None      # nu s-a putut intra: numărat, fără rezultat
            j = i + h
            if not C[s][j]:
                fara_iesire += 1
                while j > i and not C[s][j]: j -= 1                 # ieșire la ultima închidere disponibilă
                if j <= i: return 0.0
            return C[s][j] / O[s][i + 1] - 1
        L = [v for v in (r1(s) for _, s in sus) if v is not None]; S = [v for v in (r1(s) for _, s in jos) if v is not None]
        if not L or not S: continue
        rl = statistics.mean(L) * 1e4 - COST; rs = -statistics.mean(S) * 1e4 - COST
        zile.setdefault(T[i] // 86400000, []).append((rl + rs) / 2); poz += len(L) + len(S); ultim = i
        for j in range(i + 1, i + h + 1): cal.add(T[j] // 86400000)
    CONTROL[(nume, h, inv, lo)] = {"ultima_bara_semnal": ultim, "iesire": None if ultim is None else ultim + h, "sfarsit_perioada": hi_, "reechilibrari_excluse_la_granita": excluse_granita}
    if len(zile) < 10: return {"zile_reechilibrare": len(zile), "nota": "sub 10 zile de reechilibrare"}
    d = [sum(v) for v in zile.values()]
    sd = statistics.stdev(d)
    return {"zile_reechilibrare": len(d), "zile_calendaristice_acoperite": len(cal), "pozitii": poz, "fara_intrare": fara_intrare, "iesire_la_ultima_inchidere": fara_iesire,
            "net_pb_pe_zi": round(statistics.mean(d), 2), "t_zile": round(statistics.mean(d) / (sd / math.sqrt(len(d))), 2) if sd > 0 else None,
            "zile_pozitive_pct": round(100 * sum(x > 0 for x in d) / len(d), 1)}
dev = {}
for nume in SEM:
    for h in (6, 24, 72):
        for inv in (False, True):
            r = ruleaza(nume, h, inv, *PER["dezvoltare"])
            if r and "nota" not in r: dev[f"{nume}|h{h}|{'inversat' if inv else 'direct'}"] = r
incercari = len(dev)
top = sorted(dev, key=lambda k: -(dev[k]["t_zile"] or -99))[:3]
prag_t = 3.1 if incercari >= 40 else 2.9                      # ≈ Bonferroni unilateral 5% pe ~48 de încercări
out = {"piete": len(syms), "ore": N, "perioade_ore": {k: [T[a], T[b]] for k, (a, b) in PER.items()}, "cost_pb": COST, "incercari": incercari, "prag_t_Bonferroni": prag_t,
       "dezvoltare_toate": dict(sorted(dev.items(), key=lambda kv: -(kv[1]["t_zile"] or -99))),
       "cei_mai_buni_3_pe_dezvoltare": {}}
for k in top:
    nume, hs, sens = k.split("|"); h = int(hs[1:]); inv = sens == "inversat"
    out["cei_mai_buni_3_pe_dezvoltare"][k] = {"dezvoltare": dev[k], "evaluare": ruleaza(nume, h, inv, *PER["evaluare"]), "final": ruleaza(nume, h, inv, *PER["final"])}
def verdict(x):
    d, e, f = x["dezvoltare"], x["evaluare"], x["final"]
    if not e or not f or "nota" in e or "nota" in f: return "insuficient"
    if (d["t_zile"] or 0) >= prag_t and e["net_pb_pe_zi"] > 0 and f["net_pb_pe_zi"] > 0 and (e["t_zile"] or 0) >= 2: return "merită confirmare prospectivă"
    if e["net_pb_pe_zi"] <= 0 or f["net_pb_pe_zi"] <= 0: return "respins (nu se păstrează în afara dezvoltării)"
    return "insuficient"
for k, x in out["cei_mai_buni_3_pe_dezvoltare"].items(): x["verdict"] = verdict(x)
out["versiune"] = 2
out["toate_pe_cele_trei_perioade"] = {}
for k in dev:
    nume, hs, sens = k.split("|"); h = int(hs[1:]); inv = sens == "inversat"
    e, f = ruleaza(nume, h, inv, *PER["evaluare"]), ruleaza(nume, h, inv, *PER["final"])
    out["toate_pe_cele_trei_perioade"][k] = [dev[k]["net_pb_pe_zi"], e.get("net_pb_pe_zi"), f.get("net_pb_pe_zi")]
out["pozitive_net_in_toate_cele_trei_perioade"] = sorted(k for k, v in out["toate_pe_cele_trei_perioade"].items() if all(x is not None and x > 0 for x in v))
out["neevaluabile_in_cel_putin_o_perioada"] = sorted(k for k, v in out["toate_pe_cele_trei_perioade"].items() if any(x is None for x in v))
out["pozitive_pe_dezvoltare_si_evaluare_cu_final_neevaluabil"] = sorted(k for k, v in out["toate_pe_cele_trei_perioade"].items() if v[0] > 0 and v[1] is not None and v[1] > 0 and v[2] is None)
out["control_granita_72h"] = {f"{nume}|{p}": CONTROL.get((nume, 72, False, PER[p][0])) for nume in ("impuls_24h",) for p in PER}
out["pozitive_pe_dezvoltare"] = sum(1 for v in dev.values() if v["net_pb_pe_zi"] > 0)
json.dump(out, open(os.path.join(AICI, "scan_piata_v2_rezultat.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
