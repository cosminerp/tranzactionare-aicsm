"""Ciclul orar, ipoteza 1 (22.12): estimarea proprie a motorului (m19_decizii, scrisă la ora deciziei) prezice mișcarea realizată?
Pentru fiecare oportunitate (prima linie pe bară × piață): sensul = cel cu estimarea mai mare; intrare la deschiderea primei bare orare
care începe la sau după ora deciziei; ieșire la închiderea celei de-a 6-a bare; net = brut − 21 pb (fără finanțare). Numai citire, agregate.
Fixat înainte de rezultat: grupe de estimare (<-15, -15..0, 0..10, 10..25, >=25 pb), panta brut~estimare, corelația de ranguri, t pe zile."""
import json, math, os, sqlite3, statistics
AICI = os.path.dirname(os.path.abspath(__file__)); H = 3600000; COST = 21.0; ORE = 6
def deschide(p): return sqlite3.connect("file:" + p.replace("\\", "/") + "?mode=ro&immutable=1", uri=True)
cand = [os.path.join(AICI, "inst_final", "instantaneu.db"), os.path.join(AICI, "instantaneu.db")]
ales = None
for p in cand:
    if not os.path.exists(p): continue
    try:
        c = deschide(p); n = c.execute("SELECT COUNT(*) FROM m19_decizii").fetchone()[0]
        if ales is None or n > ales[1]: ales = (p, n)
        c.close()
    except Exception as e: pass
out = {"ipoteza": "calibrarea estimarii proprii", "cost_pb": COST, "orizont_ore": ORE}
if not ales or not ales[1]:
    out["verdict"] = "neevaluabil: m19_decizii lipseste din instantaneu"
else:
    c = deschide(ales[0]); out["instantaneu"] = os.path.basename(os.path.dirname(ales[0])) or "radacina"
    rows = c.execute("SELECT bara_ts, simbol, MIN(ts), e_long_pb, e_short_pb FROM m19_decizii WHERE e_long_pb IS NOT NULL AND e_short_pb IS NOT NULL GROUP BY bara_ts, simbol").fetchall()
    K = {}
    obs = []
    for bara, s, ts, el, es in rows:
        if s not in K:
            K[s] = {t: (o, cl) for t, o, cl in c.execute("SELECT ts, o, c FROM candles WHERE symbol = ?", (s,)) if o and cl and o > 0 and cl > 0}
        t0 = ((ts + H - 1) // H) * H
        a, b = K[s].get(t0), K[s].get(t0 + (ORE - 1) * H)
        if not a or not b: continue
        sens = 1 if el >= es else -1; est = max(el, es)
        brut = sens * (b[1] / a[0] - 1) * 1e4
        obs.append((ts, est, brut, brut - COST, ts // 86400000))
    c.close()
    out["decizii"] = len(rows); out["evaluabile"] = len(obs)
    if len(obs) < 200: out["verdict"] = "insuficient: sub 200 de observatii evaluabile"
    else:
        obs.sort()
        out["interval_ms"] = [obs[0][0], obs[-1][0]]; out["zile"] = len({o[4] for o in obs})
        G = [("sub -15", -1e9, -15), ("-15..0", -15, 0), ("0..10", 0, 10), ("10..25", 10, 25), ("peste 25", 25, 1e9)]
        def grup(sub):
            if not sub: return {"n": 0}
            zile = {}
            for o in sub: zile.setdefault(o[4], []).append(o[3])
            d = [statistics.mean(v) for v in zile.values()]
            t = statistics.mean(d) / (statistics.stdev(d) / math.sqrt(len(d))) if len(d) >= 3 and statistics.stdev(d) > 0 else None
            return {"n": len(sub), "zile": len(d), "estimare_medie_pb": round(statistics.mean(o[1] for o in sub), 2), "brut_mediu_pb": round(statistics.mean(o[2] for o in sub), 2),
                    "net_mediu_pb": round(statistics.mean(o[3] for o in sub), 2), "pe_plus_pct": round(100 * sum(o[3] > 0 for o in sub) / len(sub), 1),
                    "t_zile_net": None if t is None else round(t, 2)}
        out["grupe"] = {nume: grup([o for o in obs if lo <= o[1] < hi]) for nume, lo, hi in G}
        out["estimare_pozitiva"] = grup([o for o in obs if o[1] >= 0]); out["estimare_negativa"] = grup([o for o in obs if o[1] < 0]); out["toate"] = grup(obs)
        x = [o[1] for o in obs]; y = [o[2] for o in obs]; mx, my = statistics.mean(x), statistics.mean(y)
        sxx = sum((a - mx) ** 2 for a in x); out["panta_brut_pe_estimare"] = round(sum((a - mx) * (b - my) for a, b in zip(x, y)) / sxx, 3) if sxx else None
        def rang(v):
            o = sorted(range(len(v)), key=lambda i: v[i]); r = [0.0] * len(v); i = 0
            while i < len(o):
                j = i
                while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]: j += 1
                for k in range(i, j + 1): r[o[k]] = (i + j) / 2
                i = j + 1
            return r
        def cor(a, b):
            ma, mb = statistics.mean(a), statistics.mean(b); sa = math.sqrt(sum((p - ma) ** 2 for p in a)); sb = math.sqrt(sum((q - mb) ** 2 for q in b))
            return sum((p - ma) * (q - mb) for p, q in zip(a, b)) / (sa * sb) if sa and sb else None
        out["corelatie_ranguri"] = round(cor(rang(x), rang(y)), 4)
        zc = {}
        for o in obs: zc.setdefault(o[4], []).append(o)
        cz = [cor(rang([o[1] for o in v]), rang([o[2] for o in v])) for v in zc.values() if len(v) >= 30]
        cz = [q for q in cz if q is not None]
        out["corelatie_pe_zile"] = {"zile": len(cz), "medie": round(statistics.mean(cz), 4) if cz else None, "zile_pozitive": sum(q > 0 for q in cz),
                                    "t": round(statistics.mean(cz) / (statistics.stdev(cz) / math.sqrt(len(cz))), 2) if len(cz) >= 3 and statistics.stdev(cz) > 0 else None}
        # pe ore de decizie (barele), nu pe observații: corelația pe fiecare bară
        bc = {}
        for o in obs: bc.setdefault(o[0] // H, []).append(o)
        cb = [cor(rang([o[1] for o in v]), rang([o[2] for o in v])) for v in bc.values() if len(v) >= 20]
        cb = [q for q in cb if q is not None]
        out["corelatie_pe_bare"] = {"bare": len(cb), "medie": round(statistics.mean(cb), 4) if cb else None, "bare_pozitive_pct": round(100 * sum(q > 0 for q in cb) / len(cb), 1) if cb else None}
        p = out["estimare_pozitiva"]; z = out["corelatie_pe_zile"]
        if out["zile"] < 10: out["verdict"] = "insuficient: sub 10 zile de decizii inregistrate (rezultatul e descriptiv)"
        elif (z["t"] or 0) >= 3.1 and p.get("net_mediu_pb", -1) > 0: out["verdict"] = "merita confirmare prospectiva"
        elif (z["medie"] or 0) <= 0: out["verdict"] = "respins: estimarea nu ordoneaza rezultatele"
        else: out["verdict"] = "insuficient"
json.dump(out, open(os.path.join(AICI, "ciclu_h1_rezultat.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
