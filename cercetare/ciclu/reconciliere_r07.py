"""Mandat 22.12 seara, punctul C: de ce studiul inițial are 111 semnale R07 pe dezvoltare (net −2,76 pb) și H-V1 are 112 (−7,21 pb).
Pe ACELAȘI instantaneu și ACELAȘI univers (LV.ORIGINAL), semnalele R07 se generează o singură dată, apoi se aplică cele două reguli de graniță:
 studiu (studiu_reguli.masoara_scara): ora INTRĂRII (bara i+1) + (MAX_BARE+4) h ≤ sfârșitul dezvoltării; cere i+6 < n;
 H-V1  (ipoteza_v1_v2):               ora SEMNALULUI (bara i) < sfârșit − (MAX_BARE+2) h; cere i+2 < n.
ID = piață | ora semnalului (date publice de piață). Aceeași ieșire (R.iesire, raport 1,0), același cost 21 pb. Numai citire.
Protocolul H-V1 înregistrat NU se modifică; aceasta e doar reconcilierea celor două eșantioane istorice."""
import calendar, json, math, os, sqlite3, statistics, sys
AICI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(AICI, "cod"))
from pariuai_r07net import scalp_reguli as R, laborator_virtual as LV
def utc(a, l, z): return calendar.timegm((a, l, z, 0, 0, 0))
DE, SF, COST, H = utc(2026, 6, 6), utc(2026, 10, 1), 21.0, 3600
c = sqlite3.connect("file:" + os.path.join(AICI, "instantaneu.db").replace("\\", "/") + "?mode=ro&immutable=1", uri=True)
def bare(sym, pana):
    rr = c.execute("SELECT ts, o, h, l, c, v FROM candles WHERE symbol = ? AND ts >= ? AND ts < ? ORDER BY ts", (sym, DE * 1000, pana * 1000)).fetchall()
    rr = [r for r in rr if r[1] and r[2] and r[3] and r[4] and r[4] > 0 and r[2] >= r[3]]
    return R.Bare([r[0] // 1000 for r in rr], [r[1] for r in rr], [r[2] for r in rr], [r[3] for r in rr], [r[4] for r in rr], [float(r[5]) if r[5] is not None else math.nan for r in rr], 3600)
def semnale(pana, univers):
    S = {}
    for sym in univers:
        b = bare(sym, pana)
        if b.n < 400: continue
        I = R.Ind(b)
        for i, d, s in R.semnale(b, I, "R07"):
            if i + 2 >= b.n or b.o[i + 1] <= 0: continue
            brut, motiv, nb = R.iesire(b, i + 1, b.o[i + 1], d, s, 1.0)
            S[f"{sym}|{b.ts[i]}"] = {"ts_semnal": b.ts[i], "ts_intrare": b.ts[i + 1], "i6": i + 6 < b.n, "net": brut - COST, "bare": nb}
    return S
def aplica(S):
    hv1 = {k for k, x in S.items() if x["ts_semnal"] < SF - (R.MAX_BARE + 2) * H}
    st = {k for k, x in S.items() if x["ts_intrare"] < SF and x["ts_intrare"] + (R.MAX_BARE + 4) * H <= SF and x["i6"]}
    return hv1, st
def med(S, ids): return {"n": len(ids), "net_mediu_pb": round(statistics.mean(S[k]["net"] for k in ids), 2) if ids else None}
toate = sorted(r[0] for r in c.execute("SELECT symbol FROM candles WHERE symbol LIKE '%/USD:USD' GROUP BY symbol HAVING COUNT(*) >= 400"))
out = {"MAX_BARE": R.MAX_BARE, "cost_pb": COST, "publicat": {"studiu": {"n": 111, "net_mediu_pb": -2.76, "piete": 40}, "H-V1": {"n": 112, "net_mediu_pb": -7.21}}, "variante": {}}
for nume, pana, univers in (("date_ca_HV1_(pana_la_SF+40h)_univers_ORIGINAL", SF + 40 * H, LV.ORIGINAL), ("date_ca_studiul_(pana_la_1_dec)_univers_ORIGINAL", utc(2026, 12, 1), LV.ORIGINAL)):
    S = semnale(pana, univers); hv1, st = aplica(S)
    doar_hv1, doar_st = sorted(hv1 - st), sorted(st - hv1)
    out["variante"][nume] = {"piete_in_univers": len(univers), "semnale_generate_pana_la_SF": sum(1 for x in S.values() if x["ts_semnal"] < SF),
        "regula_HV1": med(S, hv1), "regula_studiu": med(S, st), "comune": len(hv1 & st),
        "doar_HV1": [{"id": k, "ore_semnal_pana_la_granita": (SF - S[k]["ts_semnal"]) // H, "ore_intrare_pana_la_granita": (SF - S[k]["ts_intrare"]) // H, "net_pb": round(S[k]["net"], 2), "bare_tinute": S[k]["bare"]} for k in doar_hv1],
        "doar_studiu": [{"id": k, "ore_semnal_pana_la_granita": (SF - S[k]["ts_semnal"]) // H, "net_pb": round(S[k]["net"], 2)} for k in doar_st]}
out["univers_ORIGINAL"] = len(LV.ORIGINAL); out["piete_cu_400_bare_in_instantaneu"] = len(toate)
v = out["variante"]["date_ca_HV1_(pana_la_SF+40h)_univers_ORIGINAL"]
out["concluzie"] = ("reconciliat prin fereastra de la graniță" if v["regula_HV1"]["n"] == 112 and v["regula_studiu"]["n"] == 111 else
                    "nereconciliat complet: vezi numerele; diferența rămasă vine din datele/universul rulării inițiale a studiului")
c.close()
json.dump(out, open(os.path.join(AICI, "reconciliere_r07_rezultat.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
