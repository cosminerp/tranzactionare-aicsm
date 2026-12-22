"""Programul 7 (capacitatea, numai virtual) și 4 (R07: întârzieri), pe instantaneu, numai citire.
Capacitate (v2, H07): pentru intrările contului, ultima cotație L1 cu mărime (exec_cotatii) din [T − 60 s, T], cât din cantitate încape la nivelul 1 la
0,25× / 0,50× / 1× din riscul permis (cantitatea scalată liniar); fără adâncime dincolo de L1 → „capacitate necunoscută”.
Întârzieri R07: pe semnalele R07 din ultimele 7 zile (aceleași ca redarea), intrare teoretică (deschiderea barei următoare),
prima minută după închidere, +1 min, +5 min, +1 h, ieșire 1:1 / stop / 30 h pe 1 minut (trunchiat la capătul datelor)."""
import bisect, json, os, sqlite3, statistics, sys
AICI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(AICI, "cod"))
from pariuai_r07net import scalp_reguli as R, laborator_virtual as LV
c = sqlite3.connect("file:" + os.path.join(AICI, "instantaneu.db").replace("\\", "/") + "?mode=ro&immutable=1", uri=True)
H, M = 3600000, 60000
out = {}
# ---- capacitate (v2, TAI-10H H07): ultima cotație din [T − 60 s, T] prin capacitate_l1; v1 (prima din ±60 s) păstrată ca martor
from pariuai_r07net import capacitate_l1 as CAP
q = {}
for s, ts, bs, a_s in c.execute("SELECT symbol, ts, bid_size, ask_size FROM exec_cotatii WHERE bid_size IS NOT NULL AND ask_size IS NOT NULL"):
    q.setdefault(s, []).append((ts, bs, a_s))
for v in q.values(): v.sort()
KS = {s_: [x[0] for x in v] for s_, v in q.items()}
rez = {"0.25": [0, 0], "0.50": [0, 0], "1.00": [0, 0]}; rez1 = {"0.25": [0, 0], "0.50": [0, 0], "1.00": [0, 0]}; n_cu = n_cu1 = n_tot = 0; schimbari = 0
for tid, sym, sens, qty, ts in c.execute("SELECT trade_id, simbol, sens, cantitate, ts FROM executii WHERE mod='simulare' AND faza='intrare'"):
    n_tot += 1; v = q.get(sym) or []
    r2 = CAP.incape(v, ts, sens, qty, ks=KS[sym]) if v else None
    r1 = None                                                       # v1: prima cotație din ±60 s (martor)
    if v:
        i = bisect.bisect_left(KS[sym], ts - 60000)
        if i < len(v) and v[i][0] <= ts + 60000:
            l1 = v[i][2] if sens > 0 else v[i][1]
            if l1: r1 = {f: f * qty <= l1 for f in CAP.FACTORI}
    if r1 is not None:
        n_cu1 += 1
        for f in rez1: rez1[f][0] += 1; rez1[f][1] += r1[float(f)]
    if r2 is not None:
        n_cu += 1
        for f in rez: rez[f][0] += 1; rez[f][1] += r2[float(f)]
    if r1 != r2: schimbari += 1
pct = lambda R: {f: round(100 * b / a, 1) if a else None for f, (a, b) in R.items()}
out["capacitate"] = {"intrari_total": n_tot, "regula": "ultima cotație L1 din [T − 60 s, T] (T = intrarea)", "intrari_cu_L1": n_cu,
                     "acoperire_L1_pct": round(100 * n_cu / n_tot, 1) if n_tot else None, "incap_la_nivelul_1_pct": pct(rez),
                     "martor_v1_prima_din_plus_minus_60s": {"intrari_cu_L1": n_cu1, "acoperire_L1_pct": round(100 * n_cu1 / n_tot, 1) if n_tot else None, "incap_la_nivelul_1_pct": pct(rez1)},
                     "intrari_cu_clasificare_schimbata": schimbari,
                     "nota": "mărimea L1 e numai primul nivel; dincolo de el capacitatea e necunoscută (fără adâncime); scalare liniară a cantității"}
# ---- întârzieri R07 pe semnalele din redare
ult = c.execute("SELECT MAX(ts) FROM candles WHERE symbol = 'BTC/USD:USD'").fetchone()[0]
sem = []
for sym in LV.ORIGINAL + LV.SUPLIMENTAR:
    rr = c.execute("SELECT ts, o, h, l, c, v FROM candles WHERE symbol = ? AND ts > ? AND ts <= ? ORDER BY ts", (sym, ult - 300 * H, ult)).fetchall()
    if len(rr) < 110: continue
    b = R.Bare([x[0] // 1000 for x in rr], [x[1] for x in rr], [x[2] for x in rr], [x[3] for x in rr], [x[4] for x in rr], [float(x[5] or 0) for x in rr], 3600)
    I = R.Ind(b)
    for i in range(max(101, b.n - 168), b.n):
        s, d = R.r07(i, b, I)
        if s: sem.append((sym, b.ts[i] * 1000, s, d))
def pe_minut(sym, t0, t1):
    return c.execute("SELECT ts, o, h, l, c FROM candles_1m WHERE symbol = ? AND ts >= ? AND ts < ? ORDER BY ts", (sym, t0, t1)).fetchall()
def iesire(bars, p, s, d):
    st, ti = p - s * d, p + s * d
    for ts, o, h, l, cl in bars:
        if (s > 0 and o <= st) or (s < 0 and o >= st): return s * (o - p) / p * 1e4, "stop (gap)"
        if (s > 0 and l <= st) or (s < 0 and h >= st): return s * (st - p) / p * 1e4, "stop"
        if (s > 0 and h >= ti) or (s < 0 and l <= ti): return s * (ti - p) / p * 1e4, "tinta"
    return (s * (bars[-1][4] - p) / p * 1e4, "timp/capăt date") if bars else (None, "fără date")
lista = []
for sym, bara, s, d in sem:
    inch = bara + H
    m = pe_minut(sym, inch, inch + 30 * H)
    if not m: lista.append({"sym": sym, "bara": bara, "stare": "fără 1 minut"}); continue
    rr = {}
    for nume, dt in (("prima_minuta", 0), ("+1 min", M), ("+5 min", 5 * M), ("+1 h", H)):
        bb = [x for x in m if x[0] >= inch + dt]
        if not bb: rr[nume] = None; continue
        p = bb[0][1]; mv, mot = iesire(bb, p, s, d); rr[nume] = None if mv is None else round(mv - 21.0, 1)
    lista.append({"sym": sym, "bara": bara, "sens": s, "net_pb_dupa_21pb": rr})
ok = [x for x in lista if "net_pb_dupa_21pb" in x]
out["intarzieri_R07"] = {"semnale": len(sem), "cu_1_minut": len(ok),
    "medie_net_pb": {k: (round(statistics.mean([x["net_pb_dupa_21pb"][k] for x in ok if x["net_pb_dupa_21pb"].get(k) is not None]), 1) if any(x["net_pb_dupa_21pb"].get(k) is not None for x in ok) else None)
                    for k in ("prima_minuta", "+1 min", "+5 min", "+1 h")},
    "nota": "descriptiv, eșantion mic, perioadă deja inspectată; costul fix al studiului 21 pb; nu se alege retrospectiv câștigătorul", "detalii": lista}
c.close()
json.dump(out, open(os.path.join(AICI, "capacitate_v2_rezultat.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
