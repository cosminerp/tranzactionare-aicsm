"""TAI-SCALP-02 sesiunea 3 — regulile noi din catalogul unificat: R45, R54 (în cod), R46, R49, R52 (în studiu).
Numai citire. Specificația: cercetare/scalp/preinregistrare_6.json. Perioadele vechi sunt deja deschise → rezultat DESCRIPTIV.
Rulare: python studiu_reguli2.py   (scalp_reguli.py și studiu_reguli.py în același dosar)"""
import json, math, os, sqlite3, sys, time
from collections import defaultdict
AICI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, AICI)
import scalp_reguli as R
import studiu_reguli as S
utc, ZI, COST = S.utc, 86400, 21.0
NOU = utc(2026, 12, 20); ACUM = int(time.time())
PM = S.PER_MIN + [("final", utc(2026, 12, 18), NOU), ("nou", NOU, ACUM + ZI)]
PO = S.PER_ORA + [("final", utc(2026, 12, 1), NOU), ("nou", NOU, ACUM + ZI)]
t00 = time.time(); out = {"pornit": t00, "note": [], "durate_s": {}}
def salveaza(): json.dump(out, open(os.path.join(AICI, "studiu_reguli2_rezultat.json"), "w", encoding="utf-8"), ensure_ascii=False)
def stat(v_zile, n, sb):
    z = list(v_zile.values()); t = None
    if len(z) >= 3:
        m = sum(z) / len(z); s2 = sum((a - m) ** 2 for a in z) / (len(z) - 1); t = round(m / math.sqrt(s2 / len(z)), 2) if s2 > 0 else None
    return {"n": n, "brut_pb": round(sb / n, 2) if n else None, "net_pb": round(sb / n - COST, 2) if n else None, "zile": len(z), "t_pe_zile": t, "net_total_pb": round(sb - n * COST, 1)}

def r46(po):
    """revenire între piețe pe oră"""
    idx = {s: {t: i for i, t in enumerate(b.ts)} for s, b in po.items()}
    ac = defaultdict(lambda: [0, 0.0, defaultdict(float)])
    t0 = min(b.ts[0] for b in po.values()) // ZI * ZI
    for t in range(int(t0), ACUM, ZI):
        r = []
        for s, b in po.items():
            i = idx[s].get(t)
            if i is None or i < 24 or i + 25 >= b.n or b.ts[i - 24] != t - 24 * 3600: continue
            r.append((b.c[i] / b.c[i - 24] - 1, s, i))
        if len(r) < 15: continue
        r.sort(); k = max(1, len(r) // 5); per, sf = S.perioada(t + 3600, PO)
        if not per or t + 26 * 3600 > sf: continue
        for grup, d in ((r[:k], 1), (r[-k:], -1)):
            for _, s, i in grup:
                b = po[s]; g = d * (b.c[i + 24] - b.o[i + 1]) / b.o[i + 1] * 1e4
                for dr in ("T", "L" if d > 0 else "S"):
                    a = ac[(per, dr)]; a[0] += 1; a[1] += g; a[2][t // ZI] += g - COST
    return {f"{p}/{d}": stat(a[2], a[0], a[1]) for (p, d), a in sorted(ac.items())}

def r49(po):
    """TREND pe oră, împărțit după semnul finanțării la decizie"""
    c = sqlite3.connect(f"file:{S.BAZA}?mode=ro", uri=True, timeout=10)
    ac = defaultdict(lambda: [0, 0.0, defaultdict(float)]); fara = 0
    for s, b in po.items():
        fr = c.execute("SELECT ts, rate FROM funding WHERE symbol = ? ORDER BY ts", (s,)).fetchall()
        if not fr: fara += 1; continue
        ms = fr[-1][0] > 1e11; fts = [int(x[0] // 1000) if ms else int(x[0]) for x in fr]; fra = [x[1] for x in fr]
        I = R.Ind(b); j = 0
        for x in R.masoara(b, R.semnale(b, I, "TREND"), 1.5):
            per, sf = S.perioada(x["ts"], PO)
            if not per or x["ts"] + 34 * 3600 > sf: continue
            while j + 1 < len(fts) and fts[j + 1] <= x["ts"] - 3600: j += 1
            if fts[j] > x["ts"] - 3600 or x["ts"] - fts[j] > 12 * 3600 or not fra[j]: continue
            fel = "impotriva" if x["d"] * fra[j] > 0 else "in_favoare"
            for dr in ("T", "L" if x["d"] > 0 else "S"):
                a = ac[(per, fel, dr)]; a[0] += 1; a[1] += x["im"]; a[2][x["ts"] // ZI] += x["im"] - COST
    c.close(); out["note"].append(f"R49: {fara} piețe fără finanțare în bază")
    return {f"{p}/{f}/{d}": stat(a[2], a[0], a[1]) for (p, f, d), a in sorted(ac.items())}

def r52(po):
    """model P+V: fiecare semnal peste prag față de „ține până la semnalul opus”"""
    LUNI = [("antrenare", 0, utc(2026, 10, 1)), ("calibrare", utc(2026, 10, 1), utc(2026, 11, 1)), ("nov", utc(2026, 11, 1), utc(2026, 12, 1)), ("dec", utc(2026, 12, 1), NOU)]
    rows = S.randuri(po, LUNI); fam = S.FAM["P"] + S.FAM["V"]; tren = sorted(rows["antrenare"], key=lambda r: r[0])
    st = {}
    for v in fam:
        xs = [r[1][v] for r in tren]; m = sum(xs) / len(xs); st[v] = (m, math.sqrt(sum((a - m) ** 2 for a in xs) / len(xs)) or 1.0)
    vec = lambda r: [max(-5.0, min(5.0, (r[1][v] - st[v][0]) / st[v][1])) for v in fam]
    w, b0 = S.logistica([vec(r) for r in tren], [1.0 if r[2] > 0 else 0.0 for r in tren])
    pr = lambda r: 1 / (1 + math.exp(-max(-30.0, min(30.0, b0 + sum(a * c for a, c in zip(w, vec(r)))))))
    pc = sorted(abs(pr(r) - 0.5) for r in rows["calibrare"]); prag = pc[int(0.9 * len(pc))]
    res = {"prag": round(prag, 4)}
    for luna in ("nov", "dec"):
        pe = defaultdict(list)
        for r in rows[luna]: pe[r[5]].append(r)
        fiecare = [0, 0.0]; tine = [0, 0.0, 0]
        for s, rr in pe.items():
            rr.sort(key=lambda r: r[0]); poz = 0
            for r in rr:
                p = pr(r); d = (1 if p > 0.5 else -1) if abs(p - 0.5) >= prag else 0
                if d: fiecare[0] += 1; fiecare[1] += d * r[2]
                if d and d != poz: poz = d; tine[0] += 1
                if poz: tine[1] += poz * r[2]; tine[2] += 1
        res[luna] = {"fiecare_semnal": {"tranzactii": fiecare[0], "net_total_pb": round(fiecare[1] - COST * fiecare[0], 1), "net_pb_pe_tranzactie": round(fiecare[1] / fiecare[0] - COST, 2) if fiecare[0] else None},
                     "tine_pana_la_opus": {"pozitii": tine[0], "pasi_tinuti": tine[2], "net_total_pb": round(tine[1] - COST * tine[0], 1), "net_pb_pe_pozitie": round(tine[1] / tine[0] - COST, 2) if tine[0] else None}}
    return res

def main():
    po = S.incarca("candles", 3600, ACUM + ZI, utc(2026, 6, 6))
    out["note"].append(f"oră: {len(po)} piețe, până la {max(b.ts[-1] for b in po.values())}")
    S.masoara_scara("1_ora", po, PO, S.COST, S.COST_PASIV)
    S.masoara_scara("4_ore", {s: R.agrega(b, 4) for s, b in po.items()}, PO, S.COST, S.COST_PASIV); salveaza()
    for nume, f in (("R46", r46), ("R49", r49), ("R52", r52)):
        t0 = time.time()
        try: out[nume] = f(po)
        except Exception as e:
            import traceback; out[nume] = {"eroare": traceback.format_exc()[-600:]}
        out["durate_s"][nume] = round(time.time() - t0, 1); salveaza()
    del po
    pm = S.incarca("candles_1m", 60, ACUM + ZI)
    out["note"].append(f"minut: {len(pm)} piețe, până la {max(b.ts[-1] for b in pm.values())}")
    S.masoara_scara("1_minut", pm, PM, S.COST, S.COST_PASIV)
    S.masoara_scara("5_minute", {s: R.agrega(b, 5) for s, b in pm.items()}, PM, S.COST, S.COST_PASIV)
    sc = S.out["scari"]
    out["scari"] = {k: {"zile": v["zile"], "semnale": v["semnale"], "reguli": {r: v["reguli"].get(r) for r in ("R45", "R54", "TREND", "H1V")}} for k, v in sc.items()}
    out["toate_regulile_perioada_nou"] = {k: {r: rv.get("nou") for r, rv in v["reguli"].items() if rv.get("nou")} for k, v in sc.items()}
    out["durate_s"]["total"] = round(time.time() - t00, 1); out["gata"] = True; salveaza()

if __name__ == "__main__":
    try: main()
    except Exception:
        import traceback; out["eroare"] = traceback.format_exc()[-1500:]; salveaza(); raise
