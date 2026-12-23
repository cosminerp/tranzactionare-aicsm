"""Rezultatele registrului pe versiunile de reguli (din bază, numai citire): imediat și limită, pe grupe de estimare; perechi pe aceleași oportunități.
Versiunea 1 umplea limita și la atingere → variantele ei limită NU se folosesc; intrarea imediată e aceeași regulă în toate versiunile."""
import json, os, sqlite3, statistics as S, time
A = os.path.dirname(os.path.abspath(__file__)); D = "D:/AITrading/date/"
c = sqlite3.connect(f"file:{D}registru_oportunitati.db?mode=ro", uri=True, timeout=30); g = lambda k: json.loads((c.execute("SELECT valoare FROM ro_meta WHERE cheie = ?", (k,)).fetchone() or ["null"])[0])
v = [(x["versiune"], x["T0_ms"], x["pana_la_ms"]) for x in g("versiuni_anterioare") or []] + [(g("protocol")["versiune"], g("T0_ms"), 1 << 60)]
m = lambda x: round(S.mean(x), 2) if x else None; out = {"la_ms": int(time.time() * 1000), "versiuni": {}}
for nume, a, b in v + [("toate (numai imediat)", 0, 1 << 60)]:
    r = c.execute("SELECT o.est_pb, o.levier_auto, i.stare, i.net_pb, i.brut_pb, l.stare, l.net_pb, o.bara_ts FROM ro_oportunitati o JOIN ro_variante i ON i.cheie = o.cheie AND i.varianta = 'imediat' "
                  "JOIN ro_variante l ON l.cheie = o.cheie AND l.varianta = 'limita' WHERE o.ts_decizie >= ? AND o.ts_decizie < ?", (a, b)).fetchall(); z = {}
    for k, f in (("pozitiva", lambda e: e > 0), ("negativa_sau_zero", lambda e: e <= 0), ("toate", lambda e: True)):
        q = [x for x in r if f(x[0])]; i = [x for x in q if x[2] == "inchisa"]; p = [x for x in i if x[5] in ("inchisa", "neumpluta")]
        z[k] = {"oportunitati": len(q), "mature": len(i), "bare": len({x[7] for x in i}), "brut_pb": m([x[4] for x in i]), "net_imediat_pb": m([x[3] for x in i]), "pe_plus_pct": round(100 * sum(x[3] > 0 for x in i) / len(i), 1) if i else None,
                "usd_1x": round(sum(x[3] for x in i) / 10, 2), "usd_levier_automat": round(sum(x[3] * x[1] for x in i) / 10, 2), "perechi": len(p), "net_imediat_pe_perechi": m([x[3] for x in p]), "net_limita_pe_perechi": m([x[6] if x[5] == "inchisa" else 0.0 for x in p]),
                "neumplute": sum(x[5] == "neumpluta" for x in p)}
    out["versiuni"][nume] = z
c.close()
try: out["finantare"] = json.load(open(D + "finantare_v2.json", encoding="utf-8")).get("rezumat") or sorted(json.load(open(D + "finantare_v2.json", encoding="utf-8")))
except Exception as ex: out["finantare"] = f"{type(ex).__name__}"
json.dump(out, open(os.path.join(A, "citeste_registru_rezultat.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
