"""TAI-SCALP-01 secț. 3 — diagnosticul în dolari al tranzacțiilor închise. Numai citire (memorie.db deschisă read-only).
Perioadă fixată înaintea analizei: 2026-12-05 00:00 UTC → 2026-12-19 18:00 UTC, toate instrumentele, toate modurile (raportate separat)."""
import json, math, os, sqlite3, statistics as st, time
from collections import defaultdict
AICI = os.path.dirname(os.path.abspath(__file__))
T0, T1 = 1796428800000, 1797703200000
con = sqlite3.connect("file:D:/AITrading/date/memorie.db?mode=ro", uri=True, timeout=120)
con.execute("PRAGMA query_only=ON")
cols = [r[1] for r in con.execute("PRAGMA table_info(trades)")]
rows = con.execute("SELECT id, symbol, side, size, leverage, entry_ts, entry, stop, target, exit_ts, exit, pnl, reason, mode, why FROM trades "
                   "WHERE exit_ts IS NOT NULL AND exit_ts >= ? AND exit_ts < ? AND entry > 0 AND exit > 0", (T0, T1)).fetchall()
deschise = con.execute("SELECT COUNT(*) FROM trades WHERE exit_ts IS NULL").fetchone()[0]
toate = con.execute("SELECT COUNT(*), MIN(entry_ts), MAX(COALESCE(exit_ts, entry_ts)) FROM trades").fetchone()
con.close()

def med(v): return round(st.median(v), 4) if v else None
def rezuma(tr):
    n = len(tr)
    if not n: return {"n": 0}
    brut = [t["brut"] for t in tr]; net = [t["net"] for t in tr]; cost = [t["cost"] for t in tr]
    zile = defaultdict(float)
    for t in tr: zile[t["exit_ts"] // 86_400_000] += t["net"]
    return {"n": n, "zile": len(zile), "brut_usd": round(sum(brut), 2), "cost_usd": round(sum(cost), 2), "net_usd": round(sum(net), 2),
            "sens_corect": sum(b > 0 for b in brut), "net_pozitiv": sum(x > 0 for x in net),
            "brut_pozitiv_dar_net_negativ": sum(1 for b, x in zip(brut, net) if b > 0 and x <= 0),
            "notional_median_usd": med([t["N"] for t in tr]), "miscare_mediana_pb": med([abs(t["miscare_pb"]) for t in tr]),
            "brut_median_usd": med(brut), "net_median_usd": med(net), "net_mediu_usd": round(sum(net) / n, 4),
            "cost_median_pb": med([t["cost_pb"] for t in tr]), "net_mediu_pb": round(sum(t["net_pb"] for t in tr) / n, 2),
            "net_min_usd": round(min(net), 2), "net_max_usd": round(max(net), 2),
            "durata_mediana_min": med([t["durata_min"] for t in tr]), "zile_pe_plus": sum(v > 0 for v in zile.values())}

tr = []; excluse = defaultdict(int)
for (i, sym, side, size, lev, ets, e, stop, tgt, xts, x, pnl, reason, mode, why) in rows:
    s = 1 if str(side).lower() in ("long", "buy") else (-1 if str(side).lower() in ("short", "sell") else 0)
    if not s or not size or pnl is None: excluse["fără sens/mărime/pnl"] += 1; continue
    N = abs(size) * e
    brut = s * abs(size) * (x - e)
    tr.append({"id": i, "sym": sym, "s": s, "N": N, "brut": brut, "net": pnl, "cost": brut - pnl, "miscare_pb": 1e4 * s * (x / e - 1),
               "cost_pb": 1e4 * (brut - pnl) / N if N else 0.0, "net_pb": 1e4 * pnl / N if N else 0.0, "exit_ts": xts,
               "durata_min": (xts - ets) / 60000, "reason": (reason or "")[:40], "mode": mode or "", "lev": lev,
               "ora": (xts // 3_600_000) % 24, "invatare": "învățare" in (why or "") or "exercițiu" in (why or "")})
out = {"perioada_utc": ["2026-12-05 00:00", "2026-12-19 18:00"], "coloane_trades": cols, "in_registru": {"toate": toate[0], "deschise": deschise},
       "inchise_in_perioada": len(rows), "excluse": dict(excluse), "total": rezuma(tr)}
for nume, cheie in (("pe_mod", lambda t: t["mode"]), ("pe_directie", lambda t: "LONG" if t["s"] > 0 else "SHORT"),
                    ("pe_motiv_iesire", lambda t: t["reason"]), ("pe_interval_orar_utc", lambda t: f'{t["ora"] // 6 * 6:02d}-{t["ora"] // 6 * 6 + 6:02d}'),
                    ("pe_fel", lambda t: "exerciții de învățare" if t["invatare"] else "restul"),
                    ("pe_marime", lambda t: "sub 100 USD" if t["N"] < 100 else ("100–500 USD" if t["N"] < 500 else ("500–1.500 USD" if t["N"] < 1500 else "peste 1.500 USD")))):
    g = defaultdict(list)
    for t in tr: g[cheie(t)].append(t)
    out[nume] = {k: rezuma(v) for k, v in sorted(g.items(), key=lambda kv: -len(kv[1]))[:12]}
g = defaultdict(list)
for t in tr: g[t["sym"]].append(t)
ps = sorted(((sum(x["net"] for x in v), k, len(v)) for k, v in g.items()))
out["instrumente"] = {"cate": len(g), "cele_mai_slabe": [(k, round(a, 2), n) for a, k, n in ps[:5]], "cele_mai_bune": [(k, round(a, 2), n) for a, k, n in ps[-5:][::-1]]}
# de ce cenți: ce mișcare ar fi trebuit pentru 1 USD net la mărimea mediană și la costul median
if tr:
    Nm = st.median([t["N"] for t in tr]); cm = st.median([t["cost_pb"] for t in tr])
    out["de_ce_centi"] = {"notional_median_usd": round(Nm, 2), "cost_median_pb": round(cm, 2), "miscare_mediana_pb": round(st.median([abs(t["miscare_pb"]) for t in tr]), 2),
                          "miscare_necesara_pt_1usd_net_pb": round(cm + 1e4 * 1 / Nm, 1) if Nm else None,
                          "cate_au_atins_miscarea_asta": sum(1 for t in tr if t["miscare_pb"] >= cm + 1e4 / Nm) if Nm else None,
                          "verificare_unitati": {"raport_median_pnl_pe_brut": med([t["net"] / t["brut"] for t in tr if abs(t["brut"]) > 1e-9]),
                                                 "levier_median": med([t["lev"] for t in tr if t["lev"]])}}
out["generat"] = time.time()
json.dump(out, open(os.path.join(AICI, "diagnostic_usd_rezultat.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
