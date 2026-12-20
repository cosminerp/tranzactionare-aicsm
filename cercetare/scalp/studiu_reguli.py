"""TAI-SCALP-01 secț. 7 — măsurarea regulilor din bibliotecă, a ipotezelor H1–H3 și a modelelor simple.
Numai citire (memorie.db deschisă mode=ro). Nu trimite ordine, nu atinge setări. Tot ce e aici a fost fixat în
cercetare/scalp/preinregistrare.json ÎNAINTE de rulare. Perioada finală (minut: de la 18.12; oră: de la 1.12) NU se citește.
Rulare: python studiu_reguli.py [--fara-nq]   (scalp_reguli.py trebuie să fie în același dosar)
"""
import calendar, json, math, os, sqlite3, sys, time, urllib.request
from collections import defaultdict
AICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AICI)
import scalp_reguli as R

BAZA = os.environ.get("SCALP_BAZA", "D:/AITrading/date/memorie.db")
ZI = 86400
def utc(a, l, z): return calendar.timegm((a, l, z, 0, 0, 0))
PER_MIN = [("dezvoltare", 0, utc(2026, 12, 14)), ("calibrare", utc(2026, 12, 14), utc(2026, 12, 16)), ("evaluare", utc(2026, 12, 16), utc(2026, 12, 18))]
PER_ORA = [("dezvoltare", 0, utc(2026, 10, 1)), ("calibrare", utc(2026, 10, 1), utc(2026, 11, 1)), ("evaluare", utc(2026, 11, 1), utc(2026, 12, 1))]
COST, COST_PASIV, COST_NQ = 21.0, 12.5, 1.0
N_PIETE = 40
t00 = time.time()
out = {"versiune_reguli": R.VERSIUNE, "pornit": t00, "durate_s": {}, "note": [], "scari": {}, "modele": {}, "miscare_obisnuita": {}}


def perioada(ts, per):
    for nume, a, b in per:
        if a <= ts < b: return nume, b
    return None, None


class Adun:
    """sume pe (regulă, perioadă, direcție, fel) + sume pe zile, ca t să se calculeze pe zile, nu pe tranzacții."""
    def __init__(self):
        self.x = defaultdict(lambda: [0, 0.0, 0, defaultdict(float)])   # n, suma brută, câștigătoare, zi → net

    def pune(self, cheie, ts, brut, cost):
        a = self.x[cheie]; a[0] += 1; a[1] += brut; a[2] += brut > 0; a[3][ts // ZI] += brut - cost

    def scoate(self, zile_per, costuri):
        res = {}
        for (reg, per, d, fel), (n, sb, w, pz) in self.x.items():
            cost = costuri[fel]
            zile = zile_per.get(per, 0); t = None
            if zile >= 3:
                v = [pz.get(z, 0.0) for z in zile_per["_lista"][per]]
                m = sum(v) / len(v); s2 = sum((a - m) ** 2 for a in v) / (len(v) - 1)
                t = round(m / math.sqrt(s2 / len(v)), 2) if s2 > 0 else None
            res.setdefault(reg, {}).setdefault(per, {}).setdefault(d, {})[fel] = [n, round(sb / n, 2), round(sb / n - cost, 2), round(100 * w / n, 1), t, round(sb - n * cost, 1)]
        return res


def masoara_scara(nume, piete, per, cost, cost_pasiv):
    """piete: {simbol: Bare}. Regulile → sume. Semnalele la mai puțin de MAX_BARE+2 bare de granița perioadei se lasă deoparte."""
    t0 = time.time(); ad = Adun(); zile = defaultdict(set); n_sem = 0
    for s, b in piete.items():
        if b.n < 400: continue
        I = R.Ind(b)
        for i in range(b.n):
            p, _ = perioada(b.ts[i], per)
            if p: zile[p].add(b.ts[i] // ZI)
        for reg, (f, raport, _) in R.REGULI.items():
            for r in R.masoara(b, R.semnale(b, I, reg), raport):
                p, sf = perioada(r["ts"], per)
                if not p or r["ts"] + (R.MAX_BARE + 4) * b.pas > sf: continue
                n_sem += 1
                for d in ("T", "L" if r["d"] > 0 else "S"):
                    k = (reg, p, d); ts = r["ts"]
                    ad.pune(k + ("imediat",), ts, r["im"], cost)
                    ad.pune(k + ("pe_dos",), ts, r["im_dos"], cost)
                    ad.pune(k + ("stop_mutat",), ts, r["mu"], cost)
                    if r["pa"] is not None: ad.pune(k + ("pasiv",), ts, r["pa"], cost_pasiv)
                    if r["pa_dos"] is not None: ad.pune(k + ("pasiv_pe_dos",), ts, r["pa_dos"], cost_pasiv)
                    if r["am"] is not None: ad.pune(k + ("amanat",), ts, r["am"], cost)
                    if r["tinta_pb"] >= 2 * cost: ad.pune(k + ("refuz_sub_2x_cost",), ts, r["im"], cost)
                    for h in (1, 2, 5): ad.pune(k + (f"orizont_{h}",), ts, r[f"o{h}"], cost)
    zp = {p: len(z) for p, z in zile.items()}; zp["_lista"] = {p: sorted(z) for p, z in zile.items()}
    costuri = defaultdict(lambda: cost); costuri["pasiv"] = cost_pasiv; costuri["pasiv_pe_dos"] = cost_pasiv
    out["scari"][nume] = {"piete": len(piete), "zile": {p: len(z) for p, z in zile.items()}, "semnale": n_sem, "cost_pb": cost, "cost_pasiv_pb": cost_pasiv,
                          "legenda": "fel → [număr, brut mediu pb, net mediu pb, % cu brut pozitiv, t pe zile, net total pb]", "reguli": ad.scoate(zp, costuri)}
    out["durate_s"][f"reguli_{nume}"] = round(time.time() - t0, 1)


def incarca(tabel, pas, limita_ts, de_la_ts=0):
    c = sqlite3.connect(f"file:{BAZA}?mode=ro", uri=True, timeout=10); c.execute("PRAGMA query_only=ON")
    dezv_sf = (PER_MIN if pas == 60 else PER_ORA)[0][2]
    top = c.execute(f"SELECT symbol, SUM(v > 0) FROM {tabel} WHERE ts >= ? AND ts < ? AND symbol NOT LIKE '%-2%' GROUP BY symbol ORDER BY 2 DESC LIMIT ?",
                    (de_la_ts * 1000, dezv_sf * 1000, N_PIETE)).fetchall()
    sim = [s for s, _ in top]
    for s in ("BTC/USD:USD", "ETH/USD:USD"):
        if s not in sim: sim.append(s)
    piete = {}
    for s in sim:
        rr = c.execute(f"SELECT ts, o, h, l, c, v FROM {tabel} WHERE symbol = ? AND ts >= ? AND ts < ? ORDER BY ts", (s, de_la_ts * 1000, limita_ts * 1000)).fetchall()
        rr = [r for r in rr if r[1] and r[2] and r[3] and r[4] and r[4] > 0 and r[2] >= r[3]]
        if len(rr) < 400: continue
        piete[s] = R.Bare([int(r[0] // 1000) for r in rr], [float(r[1]) for r in rr], [float(r[2]) for r in rr], [float(r[3]) for r in rr],
                          [float(r[4]) for r in rr], [float(r[5] or 0) for r in rr], pas)
    c.close()
    return piete


# ---------------------------------------------------------------- modele simple (Python curat)
FAM = {"P": ["r1", "r5", "r15", "r60", "poz60", "agit", "dvwap", "compr"], "V": ["vrel", "sv5", "sv20"], "C": ["b1", "b5", "b15", "e1", "e5", "e15", "rel5"]}


def randuri(piete, per):
    """rânduri din 5 în 5 bare: variabile cunoscute la închiderea barei i; ținta = mișcarea de la deschiderea i+1 la închiderea i+5."""
    ctx = {}
    for s in ("BTC/USD:USD", "ETH/USD:USD"):
        b = piete.get(s); d = {}
        if b:
            for i in range(15, b.n): d[b.ts[i]] = (math.log(b.c[i] / b.c[i - 1]), math.log(b.c[i] / b.c[i - 5]), math.log(b.c[i] / b.c[i - 15]))
        ctx[s] = d
    rows = {p: [] for p, _, _ in per}
    for s, b in piete.items():
        n = b.n
        if n < 400: continue
        I = R.Ind(b); lr = [0.0] + [math.log(b.c[i] / b.c[i - 1]) for i in range(1, n)]
        sd20, sd240, v240 = R._abatere(lr, 20), R._abatere(lr, 240), R._medie(b.v, 240)
        sv = [(1 if b.c[i] > b.o[i] else -1 if b.c[i] < b.o[i] else 0) * b.v[i] for i in range(n)]
        sv20, v20 = R._medie(sv, 20), R._medie(b.v, 20)
        for i in range(240, n - 6):
            if (b.ts[i] // b.pas) % 5 != 4: continue
            p, sf = perioada(b.ts[i], per)
            if not p or b.ts[i] + 8 * b.pas > sf or b.ts[i + 5] - b.ts[i] > 6 * b.pas: continue
            a = sd240[i]
            if not a or not sd20[i]: continue
            x = {"r1": lr[i] / a, "r5": math.log(b.c[i] / b.c[i - 5]) / a, "r15": math.log(b.c[i] / b.c[i - 15]) / a, "r60": math.log(b.c[i] / b.c[i - 60]) / a}
            am = I.max60[i] - I.min60[i]
            x["poz60"] = (b.c[i] - I.min60[i]) / am - 0.5 if am > 0 else 0.0
            x["agit"] = sd20[i] / a
            x["dvwap"] = (b.c[i] - I.vwap[i]) / b.c[i] / a if I.vwap[i] else 0.0
            x["compr"] = (I.max20[i] - I.min20[i]) / am if am > 0 else 0.0
            x["vrel"] = b.v[i] / v240[i] if v240[i] else 0.0
            x["sv5"] = I.sv5[i] / I.v5[i] if I.v5[i] else 0.0
            x["sv20"] = sv20[i] / v20[i] if v20[i] else 0.0
            bt, et = ctx["BTC/USD:USD"].get(b.ts[i]), ctx["ETH/USD:USD"].get(b.ts[i])
            x["b1"], x["b5"], x["b15"] = [q / a for q in bt] if bt else (0.0, 0.0, 0.0)
            x["e1"], x["e5"], x["e15"] = [q / a for q in et] if et else (0.0, 0.0, 0.0)
            x["rel5"] = x["r5"] - x["b5"]
            ret5 = (b.c[i + 5] - b.o[i + 1]) / b.o[i + 1] * 1e4
            ret1 = (b.c[i + 1] - b.o[i + 1]) / b.o[i + 1] * 1e4
            rows[p].append((b.ts[i], x, ret5, ret1, sd20[i] * 1e4, s))
    return rows


def logistica(X, y, lam=0.001, treceri=3, pas=0.05):
    k = len(X[0]); w = [0.0] * k; b0 = 0.0
    for _ in range(treceri):
        for x, t in zip(X, y):
            z = b0 + sum(a * c for a, c in zip(w, x)); z = max(-30.0, min(30.0, z))
            g = 1 / (1 + math.exp(-z)) - t
            b0 -= pas * g
            w = [a - pas * (g * c + lam * a) for a, c in zip(w, x)]
    return w, b0


def modele(nume, piete, per, cost):
    t0 = time.time(); rows = randuri(piete, per); res = {"randuri": {p: len(r) for p, r in rows.items()}, "tinte": {}}
    dz, ca, ev = rows["dezvoltare"], rows["calibrare"], rows["evaluare"]
    if len(dz) < 2000 or len(ev) < 500:
        res["nota"] = "prea puține rânduri"; out["modele"][nume] = res; return
    dz.sort(key=lambda r: r[0])
    for tinta, idx in (("5_bare", 2), ("1_bara", 3)):
        rt = {}; baza = sum(r[idx] > 0 for r in dz) / len(dz)
        brier0 = sum((baza - (r[idx] > 0)) ** 2 for r in ev) / len(ev)
        rt["reper"] = {"frecventa_sus_dezvoltare": round(baza, 4), "brier_evaluare": round(brier0, 5),
                       "mereu_long_net_pb": round(sum(r[idx] for r in ev) / len(ev) - cost, 2), "mereu_short_net_pb": round(-sum(r[idx] for r in ev) / len(ev) - cost, 2)}
        fam = []
        for f in ("P", "V", "C"):
            fam += FAM[f]
            st = {}
            for v in fam:
                xs = [r[1][v] for r in dz]; m = sum(xs) / len(xs); s = math.sqrt(sum((a - m) ** 2 for a in xs) / len(xs)) or 1.0
                st[v] = (m, s)
            def vec(r): return [max(-5.0, min(5.0, (r[1][v] - st[v][0]) / st[v][1])) for v in fam]
            w, b0 = logistica([vec(r) for r in dz], [1.0 if r[idx] > 0 else 0.0 for r in dz])
            def pr(r):
                z = b0 + sum(a * c for a, c in zip(w, vec(r))); return 1 / (1 + math.exp(-max(-30.0, min(30.0, z))))
            pc = sorted(abs(pr(r) - 0.5) for r in ca)
            prag = pc[int(0.9 * len(pc))] if pc else 1.0
            br = ok = 0.0; sel = {"L": [], "S": []}; zile = defaultdict(float); cal = defaultdict(lambda: [0, 0.0, 0])
            for r in ev:
                p = pr(r); y = r[idx] > 0; br += (p - y) ** 2; ok += (p > 0.5) == y
                q = min(9, int(p * 10)); cal[q][0] += 1; cal[q][1] += p; cal[q][2] += y
                if abs(p - 0.5) >= prag:
                    d = 1 if p > 0.5 else -1; sel["L" if d > 0 else "S"].append(d * r[idx]); zile[r[0] // ZI] += d * r[idx] - cost
            def rez(v): return {"n": len(v), "brut_pb": round(sum(v) / len(v), 2), "net_pb": round(sum(v) / len(v) - cost, 2), "corecte_pct": round(100 * sum(a > 0 for a in v) / len(v), 1),
                                "net_usd_la_1000": round((sum(v) - cost * len(v)) / 10, 2)} if v else {"n": 0}
            rt["P" if f == "P" else "P+V" if f == "V" else "P+V+C"] = {
                "brier_evaluare": round(br / len(ev), 5), "castig_brier_fata_de_reper": round(brier0 - br / len(ev), 6), "corecte_pct": round(100 * ok / len(ev), 2),
                "prag_calibrare": round(prag, 4), "selectie_LONG": rez(sel["L"]), "selectie_SHORT": rez(sel["S"]), "selectie_total": rez(sel["L"] + sel["S"]),
                "net_pe_zile_pb": {str(z): round(v, 1) for z, v in sorted(zile.items())},
                "calibrare_evaluare": [[q, c[0], round(c[1] / c[0], 3), round(c[2] / c[0], 3)] for q, c in sorted(cal.items())],
                "greutati": {v: round(a, 4) for v, a in zip(fam, w)}}
        res["tinte"][tinta] = rt
    # cuantile 10/50/90 ale mărimii mișcării pe 5 bare, pe 5 trepte de agitație
    ag = sorted(r[4] for r in dz); margini = [ag[int(len(ag) * k / 5)] for k in range(1, 5)]
    def treapta(a): return sum(a >= m for m in margini)
    pe = defaultdict(list)
    for r in dz: pe[treapta(r[4])].append(abs(r[2]))
    cu = {}
    for k, v in pe.items():
        v.sort(); cu[k] = [v[int(0.1 * len(v))], v[int(0.5 * len(v))], v[int(0.9 * len(v))]]
    ac = defaultdict(lambda: [0, 0, 0, 0])
    for r in ev:
        k = treapta(r[4]); a = abs(r[2]); c = ac[k]; c[0] += 1
        for j in range(3): c[j + 1] += a <= cu[k][j]
    res["cuantile_marime_5_bare_pb"] = {str(k): {"q10_q50_q90_dezvoltare": [round(a, 1) for a in cu[k]], "n_evaluare": ac[k][0],
                                                   "sub_q10_q50_q90_pe_evaluare_pct": [round(100 * ac[k][j] / ac[k][0], 1) for j in (1, 2, 3)] if ac[k][0] else None} for k in sorted(cu)}
    out["modele"][nume] = res; out["durate_s"][f"modele_{nume}"] = round(time.time() - t0, 1)


def miscare_obisnuita(nume, piete, per):
    """Cât se mișcă prețul de obicei în 30 de bare (dezvoltare) — față de ce cere costul (R10, R23, R30)."""
    v = []
    for b in piete.values():
        for i in range(0, b.n - 31, 30):
            p, _ = perioada(b.ts[i], per)
            if p == "dezvoltare" and b.c[i] > 0: v.append(abs(b.c[i + 30] - b.c[i]) / b.c[i] * 1e4)
    if not v: return
    v.sort(); n = len(v)
    out["miscare_obisnuita"][nume] = {"ferestre_de_30_bare": n, "mediana_pb": round(v[n // 2], 1), "p75": round(v[int(.75 * n)], 1), "p90": round(v[int(.9 * n)], 1), "p95": round(v[int(.95 * n)], 1),
                                      "peste_21_pb_pct": round(100 * sum(a >= 21 for a in v) / n, 1), "peste_31_pb_pct": round(100 * sum(a >= 31 for a in v) / n, 1),
                                      "peste_42_pb_pct": round(100 * sum(a >= 42 for a in v) / n, 1), "peste_121_pb_pct": round(100 * sum(a >= 121 for a in v) / n, 1)}


def nq(interval, raza, pas):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/NQ=F?interval={interval}&range={raza}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        j = json.loads(urllib.request.urlopen(req, timeout=40).read().decode())["chart"]["result"][0]
        q = j["indicators"]["quote"][0]
        rr = [(t, o, h, l, c, v or 0) for t, o, h, l, c, v in zip(j["timestamp"], q["open"], q["high"], q["low"], q["close"], q["volume"]) if None not in (o, h, l, c) and c > 0 and h >= l]
    except Exception as e:
        out["note"].append(f"Micro Nasdaq {interval}: descărcarea nu a reușit ({repr(e)[:120]})"); return
    if len(rr) < 800:
        out["note"].append(f"Micro Nasdaq {interval}: numai {len(rr)} bare"); return
    t0, t1 = rr[0][0], rr[-1][0]; a = t0 + 0.60 * (t1 - t0); b_ = t0 + 0.85 * (t1 - t0)
    rr = [r for r in rr if r[0] < b_]                                   # ultimele 15% rămân necitite
    b = R.Bare([int(r[0]) for r in rr], [float(r[1]) for r in rr], [float(r[2]) for r in rr], [float(r[3]) for r in rr], [float(r[4]) for r in rr], [float(r[5]) for r in rr], pas)
    per = [("dezvoltare", 0, a), ("evaluare", a, b_)]
    masoara_scara(f"nasdaq_{interval}", {"NQ=F": b}, per, COST_NQ, COST_NQ)
    out["scari"][f"nasdaq_{interval}"]["perioada"] = [t0, a, b_, t1]
    miscare_obisnuita(f"nasdaq_{interval}", {"NQ=F": b}, per)


def main():
    pm = incarca("candles_1m", 60, PER_MIN[-1][2]); out["durate_s"]["incarcare_minut"] = round(time.time() - t00, 1)
    out["note"].append(f"minut: {len(pm)} piețe, {sum(b.n for b in pm.values())} bare, ultima bară citită {max(b.ts[-1] for b in pm.values())} (trebuie sub {PER_MIN[-1][2]})")
    masoara_scara("1_minut", pm, PER_MIN, COST, COST_PASIV); miscare_obisnuita("1_minut", pm, PER_MIN)
    salveaza()
    p5 = {s: R.agrega(b, 5) for s, b in pm.items()}
    masoara_scara("5_minute", p5, PER_MIN, COST, COST_PASIV); miscare_obisnuita("5_minute", p5, PER_MIN)
    salveaza()
    modele("1_minut", pm, PER_MIN, COST); salveaza()
    del p5, pm
    t0 = time.time(); po = incarca("candles", 3600, PER_ORA[-1][2], utc(2026, 6, 6)); out["durate_s"]["incarcare_ora"] = round(time.time() - t0, 1)
    out["note"].append(f"oră: {len(po)} piețe, {sum(b.n for b in po.values())} bare, ultima bară citită {max(b.ts[-1] for b in po.values())} (trebuie sub {PER_ORA[-1][2]})")
    masoara_scara("1_ora", po, PER_ORA, COST, COST_PASIV); miscare_obisnuita("1_ora", po, PER_ORA)
    modele("1_ora", po, PER_ORA, COST); salveaza()
    if "--fara-nq" not in sys.argv:
        nq("5m", "60d", 300); nq("1h", "730d", 3600)
    out["durate_s"]["total"] = round(time.time() - t00, 1); out["cpu_s"] = round(time.process_time(), 1); out["gata"] = True
    salveaza()


def salveaza():
    tmp = os.path.join(AICI, "studiu_reguli_rezultat.tmp")
    with open(tmp, "w", encoding="utf-8") as f: json.dump(out, f, ensure_ascii=False)
    os.replace(tmp, os.path.join(AICI, "studiu_reguli_rezultat.json"))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        import traceback
        out["eroare"] = traceback.format_exc()[-1500:]; salveaza(); raise
