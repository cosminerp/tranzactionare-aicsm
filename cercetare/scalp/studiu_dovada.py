"""TAI-SCALP-01 secț. 9 și 8 — dovada: ferestre care avansează, martori, blocuri, stres, mărimea în USD, puterea impulsului,
deschiderea O SINGURĂ DATĂ a perioadelor finale, reconcilierea cu registrul contabil.
Specificația e înghețată în cercetare/scalp/preinregistrare_5.json (urcată înainte de rulare). Numai citire; nicio comandă.
Rulare: python studiu_dovada.py   (studiu_reguli.py și scalp_reguli.py în același dosar)
"""
import json, math, os, random, sqlite3, sys, time, urllib.request
from collections import defaultdict
AICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AICI)
import scalp_reguli as R
import studiu_reguli as S

utc, ZI, COST = S.utc, 86400, 21.0
LUNI = [("iun_iul", utc(2026, 6, 6), utc(2026, 8, 1)), ("aug", utc(2026, 8, 1), utc(2026, 9, 1)), ("sep", utc(2026, 9, 1), utc(2026, 10, 1)),
        ("oct", utc(2026, 10, 1), utc(2026, 11, 1)), ("nov", utc(2026, 11, 1), utc(2026, 12, 1)), ("dec", utc(2026, 12, 1), utc(2026, 12, 20))]
FERESTRE = [("sep", ["iun_iul"], "aug", "sep"), ("oct", ["iun_iul", "aug"], "sep", "oct"), ("nov", ["iun_iul", "aug", "sep"], "oct", "nov"),
            ("FINAL_dec", ["iun_iul", "aug", "sep", "oct"], "nov", "dec")]
FAMILII = {"P+V": S.FAM["P"] + S.FAM["V"], "P+V+C": S.FAM["P"] + S.FAM["V"] + S.FAM["C"], "fara_P (V+C)": S.FAM["V"] + S.FAM["C"],
           "fara_V (P+C)": S.FAM["P"] + S.FAM["C"], "numai_P": S.FAM["P"]}
TREPTE_PCT = (50, 70, 80, 90, 95, 99)
t00 = time.time()
out = {"pornit": t00, "durate_s": {}, "note": [], "walk_forward": {}, "final": {}, "marime": {}, "putere_impuls": [], "reconciliere": {}}


def salveaza():
    tmp = os.path.join(AICI, "studiu_dovada_rezultat.tmp")
    with open(tmp, "w", encoding="utf-8") as f: json.dump(out, f, ensure_ascii=False)
    os.replace(tmp, os.path.join(AICI, "studiu_dovada_rezultat.json"))


def potriveste(tren, fam):
    st = {}
    for v in fam:
        xs = [r[1][v] for r in tren]; m = sum(xs) / len(xs); s = math.sqrt(sum((a - m) ** 2 for a in xs) / len(xs)) or 1.0
        st[v] = (m, s)
    def vec(r): return [max(-5.0, min(5.0, (r[1][v] - st[v][0]) / st[v][1])) for v in fam]
    w, b0 = S.logistica([vec(r) for r in tren], [1.0 if r[2] > 0 else 0.0 for r in tren])
    def pr(r):
        z = b0 + sum(a * c for a, c in zip(w, vec(r))); return 1 / (1 + math.exp(-max(-30.0, min(30.0, z))))
    return pr


def t_zile(v):
    n = len(v)
    if n < 3: return None
    m = sum(v) / n; s2 = sum((a - m) ** 2 for a in v) / (n - 1)
    return round(m / math.sqrt(s2 / n), 2) if s2 > 0 else None


def blocuri(v, lung, rep=2000, samanta=12345):
    """reeșantionare circulară pe blocuri de zile → intervalul de 95% al mediei pe zi"""
    n = len(v)
    if n < 5: return None
    rnd = random.Random(samanta); medii = []
    for _ in range(rep):
        s = 0.0; k = 0
        while k < n:
            a = rnd.randrange(n)
            for j in range(lung):
                if k >= n: break
                s += v[(a + j) % n]; k += 1
        medii.append(s / n)
    medii.sort()
    return [round(medii[int(0.025 * rep)], 2), round(medii[int(0.975 * rep)], 2)]


def pe_zile(tranz, zile, cost=COST, f=lambda t: t[1] * t[0][2]):
    """tranz: [(rând, direcție)] → USD net pe fiecare zi la 1.000 USD pe tranzacție (zilele fără tranzacții = 0)"""
    d = defaultdict(float)
    for t in tranz: d[t[0][0] // ZI] += (f(t) - cost) / 10
    return [d.get(z, 0.0) for z in zile]


def rezumat(tranz, zile, cost=COST, f=lambda t: t[1] * t[0][2]):
    n = len(tranz)
    if not n: return {"n": 0}
    g = [f(t) for t in tranz]; v = pe_zile(tranz, zile, cost, f)
    return {"n": n, "brut_pb": round(sum(g) / n, 2), "net_pb": round(sum(g) / n - cost, 2), "corecte_pct": round(100 * sum(a > 0 for a in g) / n, 1),
            "net_usd_total_la_1000": round(sum(v), 1), "net_usd_pe_zi": round(sum(v) / len(v), 2), "zile": len(v), "t_pe_zile": t_zile(v)}


def fereastra(nume, rows, tren_l, cal_l, ev_l, impuls):
    tren = sorted((r for l in tren_l for r in rows[l]), key=lambda r: r[0]); cal, ev = rows[cal_l], rows[ev_l]
    zile = sorted({r[0] // ZI for r in ev}); res = {"randuri": [len(tren), len(cal), len(ev)], "zile_evaluare": len(zile), "politici": {}}
    res["reper"] = {"mereu_long_net_pb": round(sum(r[2] for r in ev) / len(ev) - COST, 2), "mereu_short_net_pb": round(-sum(r[2] for r in ev) / len(ev) - COST, 2)}
    for fn, fam in FAMILII.items():
        pr = potriveste(tren, fam)
        pc = sorted(abs(pr(r) - 0.5) for r in cal); prag = pc[int(0.9 * len(pc))]
        pe = [(r, pr(r)) for r in ev]
        sel = [(r, 1 if p > 0.5 else -1) for r, p in pe if abs(p - 0.5) >= prag]
        L = [t for t in sel if t[1] > 0]; Sh = [t for t in sel if t[1] < 0]
        br = sum((p - (r[2] > 0)) ** 2 for r, p in pe) / len(pe); baza = sum(r[2] > 0 for r in tren) / len(tren)
        x = {"prag": round(prag, 4), "brier": round(br, 5), "brier_reper": round(sum((baza - (r[2] > 0)) ** 2 for r in ev) / len(ev), 5),
             "total": rezumat(sel, zile), "LONG": rezumat(L, zile), "SHORT": rezumat(Sh, zile)}
        if fn == "P+V":                                           # candidatul C1: martori, stres, incertitudine
            v = pe_zile(sel, zile)
            x["interval_95_usd_pe_zi"] = {f"bloc_{k}": blocuri(v, k) for k in (1, 3, 5)}
            m = {"zero_tranzactii": {"net_usd_pe_zi": 0.0},
                 "pe_dos": rezumat(sel, zile, f=lambda t: -t[1] * t[0][2]),
                 "directie_la_intamplare": {"n": len(sel), "brut_pb": 0.0, "net_pb": -COST, "nota": "valoarea așteptată a mediei celor două direcții"},
                 "tendinta_simpla": rezumat(sel, zile, f=lambda t: (1 if t[0][1]["r60"] > 0 else -1) * t[0][2]),
                 "revenire_simpla": rezumat(sel, zile, f=lambda t: (-1 if t[0][1]["r60"] > 0 else 1) * t[0][2])}
            for k in ("pe_dos", "tendinta_simpla", "revenire_simpla"):
                fk = {"pe_dos": lambda t: -t[1] * t[0][2], "tendinta_simpla": lambda t: (1 if t[0][1]["r60"] > 0 else -1) * t[0][2],
                      "revenire_simpla": lambda t: (-1 if t[0][1]["r60"] > 0 else 1) * t[0][2]}[k]
                dif = [a - b for a, b in zip(v, pe_zile(sel, zile, f=fk))]
                m[k]["diferenta_usd_pe_zi"] = round(sum(dif) / len(dif), 2); m[k]["t_diferenta"] = t_zile(dif); m[k]["interval_95_diferenta"] = blocuri(dif, 3)
            med = []
            for sam in range(1, 51):                              # selecție la întâmplare, același număr, direcția modelului
                rnd = random.Random(sam); al = rnd.sample(pe, min(len(sel), len(pe)))
                g = [(1 if p > 0.5 else -1) * r[2] for r, p in al]; med.append(sum(g) / len(g) - COST if g else 0.0)
            med.sort()
            m["selectie_la_intamplare"] = {"seminte": 50, "net_pb_mediu": round(sum(med) / 50, 2), "p5": round(med[2], 2), "p95": round(med[47], 2),
                                           "seminte_peste_model": sum(a >= x["total"].get("net_pb", -1e9) for a in med)}
            x["martori"] = m
            zs = sorted(v, reverse=True); ps = defaultdict(float)
            for t in sel: ps[t[0][5]] += t[1] * t[0][2] - COST
            best = max(ps, key=ps.get) if ps else None
            x["stres"] = {"cost_26_25_pb": rezumat(sel, zile, cost=26.25), "cost_31_5_pb": rezumat(sel, zile, cost=31.5),
                          "latenta_o_bara": rezumat(sel, zile, f=lambda t: t[1] * (t[0][2] - t[0][3])),
                          "fara_cele_mai_bune_3_zile_usd_total": round(sum(zs[3:]), 1),
                          "fara_cel_mai_bun_instrument": dict(rezumat([t for t in sel if t[0][5] != best], zile), instrument=best),
                          "neevaluabil": "adâncime înjumătățită, prioritate pasivă nefavorabilă, latență p50/p95/p99 măsurată — nu există carte de ordine sau execuții reale"}
            x["instrumente"] = len(ps); x["zile_pe_plus"] = sum(a > 0 for a in v)
            if impuls is not None:
                pr_c = [pc[min(len(pc) - 1, int(q / 100 * len(pc)))] for q in TREPTE_PCT]
                for r, p in pe:
                    k = sum(abs(p - 0.5) >= a for a in pr_c); d = 1 if p > 0.5 else -1
                    a = impuls[k]; a[0] += 1; a[1] += d * r[2]; a[2] += d * r[2] > 0; a[3 if d > 0 else 4] += 1
        res["politici"][fn] = x
    return res


def marime(nume, piete, sf_ts):
    t0 = time.time(); celule = [(n, t) for n in (100, 500, 1000, 2500) for t in (1, 3, 5)]
    ac = {c: [0, 0, 0, 0, 0.0] for c in celule}; stopuri = []
    for b in piete.values():
        if b.n < 400: continue
        I = R.Ind(b)
        for i in range(120, b.n - 33, 30):
            if b.ts[i] + 33 * b.pas >= sf_ts: break
            a = I.atr[i]; p = b.o[i + 1]
            if not a or p <= 0: continue
            st = 2 * a; stopuri.append(st / p * 1e4)
            for c in celule:
                m = COST + 1e4 * c[1] / c[0]
                for d in (1, -1):
                    g, motiv, _ = R.iesire(b, i + 1, p, d, st, (m * p / 1e4) / st)
                    x = ac[c]; x[0] += 1; x[1] += motiv == "tinta"; x[2] += motiv == "stop"; x[3] += motiv == "timp"; x[4] += (g - COST) * c[0] / 1e4
    stopuri.sort()
    out["marime"][nume] = {"stop_median_pb": round(stopuri[len(stopuri) // 2], 1) if stopuri else None, "incercari_pe_celula": ac[celule[0]][0],
                           "celule": [{"marime_usd": c[0], "tinta_usd": c[1], "miscare_necesara_pb": round(COST + 1e4 * c[1] / c[0], 1),
                                       "atinge_tinta_pct": round(100 * x[1] / x[0], 1), "stop_pct": round(100 * x[2] / x[0], 1), "expira_pct": round(100 * x[3] / x[0], 1),
                                       "net_mediu_usd": round(x[4] / x[0], 2)} for c, x in ((c, ac[c]) for c in celule) if x[0]]}
    out["durate_s"][f"marime_{nume}"] = round(time.time() - t0, 1)


def nasdaq(interval, raza, pas):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/NQ=F?interval={interval}&range={raza}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        j = json.loads(urllib.request.urlopen(req, timeout=40).read().decode())["chart"]["result"][0]
        q = j["indicators"]["quote"][0]
        rr = [(t, o, h, l, c, v or 0) for t, o, h, l, c, v in zip(j["timestamp"], q["open"], q["high"], q["low"], q["close"], q["volume"]) if None not in (o, h, l, c) and c > 0 and h >= l]
    except Exception as e:
        out["note"].append(f"Micro Nasdaq {interval}: descărcarea nu a reușit ({repr(e)[:120]})"); return
    t0, t1 = rr[0][0], rr[-1][0]; a = t0 + 0.60 * (t1 - t0); b_ = t0 + 0.85 * (t1 - t0)
    b = R.Bare([int(r[0]) for r in rr], [float(r[1]) for r in rr], [float(r[2]) for r in rr], [float(r[3]) for r in rr], [float(r[4]) for r in rr], [float(r[5]) for r in rr], pas)
    S.masoara_scara(f"nasdaq_{interval}", {"NQ=F": b}, [("dezvoltare", 0, a), ("evaluare", a, b_), ("final", b_, t1 + 1)], S.COST_NQ, S.COST_NQ)
    S.out["scari"][f"nasdaq_{interval}"]["perioada"] = [t0, a, b_, t1]


def reconciliere():
    r = out["reconciliere"]; T0, T1 = utc(2026, 12, 5) * 1000, utc(2026, 12, 20) * 1000
    try:
        c = sqlite3.connect(f"file:{S.BAZA}?mode=ro", uri=True, timeout=10); c.execute("PRAGMA query_only=ON")
        def q(nume, sql, par=()):
            try: r[nume] = [list(x) for x in c.execute(sql, par).fetchall()]
            except Exception as e: r[nume] = "eroare: " + repr(e)[:150]
        q("jurnal_pe_tip_tot", "SELECT mod, tip, COUNT(*), ROUND(SUM(suma_usd), 2) FROM jurnal_contabil GROUP BY mod, tip ORDER BY mod, tip")
        q("jurnal_pe_tip_5_19_dec", "SELECT mod, tip, COUNT(*), ROUND(SUM(suma_usd), 2) FROM jurnal_contabil WHERE ts >= ? AND ts < ? GROUP BY mod, tip ORDER BY mod, tip", (T0, T1))
        q("ultimele_reconcilieri", "SELECT ts, mod, ROUND(sold_registru, 2), ROUND(numerar, 2), ROUND(abatere, 4), inregistrari, ok FROM reconciliere ORDER BY ts DESC LIMIT 3")
        q("reconcilieri_5_19_dec", "SELECT mod, COUNT(*), SUM(ok = 0), ROUND(MAX(ABS(abatere)), 4) FROM reconciliere WHERE ts >= ? AND ts < ? GROUP BY mod", (T0, T1))
        q("executii_5_19_dec", "SELECT mod, faza, COUNT(*), ROUND(SUM(cost_usd), 2), ROUND(SUM(cost_model_usd), 2), ROUND(SUM(ABS(cantitate) * pret_executie), 0) FROM executii WHERE ts >= ? AND ts < ? GROUP BY mod, faza", (T0, T1))
        q("trades_inchise_5_19_dec", "SELECT mode, COUNT(*), ROUND(SUM(pnl), 2), ROUND(SUM(ABS(size) * entry), 0) FROM trades WHERE exit_ts >= ? AND exit_ts < ? AND entry > 0 AND exit > 0 GROUP BY mode", (T0, T1))
        q("motorul_pe_zile", "SELECT exit_ts / 86400000, COUNT(*), ROUND(SUM(pnl), 2), ROUND(SUM(ABS(size) * entry), 0) FROM trades WHERE exit_ts >= ? AND exit_ts < ? AND entry > 0 AND exit > 0 GROUP BY 1 ORDER BY 1", (T0, T1))
        q("jurnal_pentru_tranzactiile_inchise", "SELECT j.tip, COUNT(*), ROUND(SUM(j.suma_usd), 2) FROM jurnal_contabil j JOIN trades t ON t.id = j.trade_id WHERE t.exit_ts >= ? AND t.exit_ts < ? GROUP BY j.tip", (T0, T1))
        c.close()
    except Exception as e:
        r["eroare"] = repr(e)[:200]


def main():
    # 1) ora: ferestre care avansează, apoi perioada finală (decembrie) — o singură dată
    po = S.incarca("candles", 3600, LUNI[-1][2], LUNI[0][1])
    out["note"].append(f"oră: {len(po)} piețe, {sum(b.n for b in po.values())} bare, până la {max(b.ts[-1] for b in po.values())}")
    rows = S.randuri(po, LUNI); out["randuri_pe_luni"] = {k: len(v) for k, v in rows.items()}
    impuls = [[0, 0.0, 0, 0, 0] for _ in range(len(TREPTE_PCT) + 1)]
    for nume, tren, cal, ev in FERESTRE:
        t0 = time.time()
        res = fereastra(nume, rows, tren, cal, ev, None if nume.startswith("FINAL") else impuls)
        (out["final"] if nume.startswith("FINAL") else out["walk_forward"])[nume] = res
        out["durate_s"][f"fereastra_{nume}"] = round(time.time() - t0, 1); salveaza()
    et = ["sub 50%", "50–70%", "70–80%", "80–90%", "90–95%", "95–99%", "peste 99%"]
    for k, a in enumerate(impuls):
        if a[0]:
            g = a[1] / a[0]; rap = g / COST
            lev = 1 if rap < 0.25 else 2 if rap < 1 else 3 if rap < 1.5 else 5 if rap < 2 else 7 if rap < 3 else 10
            out["putere_impuls"].append({"treapta": et[k], "prognoze": a[0], "LONG": a[3], "SHORT": a[4], "corecte_pct": round(100 * a[2] / a[0], 1), "brut_pb": round(g, 2),
                                         "net_pb": round(g - COST, 2), "avantaj_pe_cost": round(rap, 2), "levier_pe_care_l_ar_primi": lev})
    marime("1_ora", po, LUNI[-1][1]); salveaza()
    # 2) regulile pe toate scările, cu perioada finală
    PO = S.PER_ORA + [("final", LUNI[-1][1], LUNI[-1][2])]
    S.masoara_scara("1_ora", po, PO, S.COST, S.COST_PASIV); del po
    FM = (utc(2026, 12, 18), utc(2026, 12, 20)); PM = S.PER_MIN + [("final",) + FM]
    pm = S.incarca("candles_1m", 60, FM[1])
    out["note"].append(f"minut: {len(pm)} piețe, {sum(b.n for b in pm.values())} bare, până la {max(b.ts[-1] for b in pm.values())}")
    S.masoara_scara("1_minut", pm, PM, S.COST, S.COST_PASIV)
    S.masoara_scara("5_minute", {s: R.agrega(b, 5) for s, b in pm.items()}, PM, S.COST, S.COST_PASIV)
    marime("1_minut", pm, FM[0])
    S.modele("1_minut_final", pm, [S.PER_MIN[0], S.PER_MIN[1], ("evaluare",) + FM], S.COST); del pm
    nasdaq("5m", "60d", 300); nasdaq("1h", "730d", 3600)
    out["reguli_cu_final"] = S.out["scari"]; out["model_minut_final"] = S.out["modele"].get("1_minut_final"); out["note"] += S.out["note"]
    reconciliere()
    out["durate_s"]["total"] = round(time.time() - t00, 1); out["cpu_s"] = round(time.process_time(), 1); out["gata"] = True
    salveaza()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        out["eroare"] = traceback.format_exc()[-1500:]; salveaza(); raise
