"""Contraaudit 22.12, punctul H3: unde sunt cele 582 de detecții neincluse din versiunea 1 (18.113 detecții, 17.531 poziții pe variantă)?
Reproduce EXACT detecția versiunii 1 (cu volumul lipsă tratat ca 0) și clasifică fiecare detecție pe motiv, pentru h = 1 și h = 6. Numai citire."""
import json, os, sqlite3
AICI = os.path.dirname(os.path.abspath(__file__))
c = sqlite3.connect("file:" + os.path.join(AICI, "inst_final", "instantaneu.db").replace("\\", "/") + "?mode=ro&immutable=1", uri=True)
n = {s: k for s, k in c.execute("SELECT symbol, COUNT(*) FROM candles WHERE symbol LIKE '%/USD:USD' GROUP BY symbol")}
mx = max(n.values()); syms = sorted(s for s, k in n.items() if k >= 0.9 * mx and not s.startswith(("USDC", "USDT")))
syms = [s for s in syms if not s.split("/")[0].endswith("X") or s.split("/")[0] in ("AVAX", "TRX", "IMX", "SNX", "DYDX", "CFX", "STX", "CVX", "IOTX")]
T = sorted({r[0] for r in c.execute("SELECT ts FROM candles WHERE symbol = 'BTC/USD:USD'")}); ix = {t: i for i, t in enumerate(T)}; N = len(T)
i0, i1 = 200, N - 8
m = {h: {"inainte_de_inceputul_evaluarii": 0, "fara_pret_de_iesire": 0, "incluse": 0} for h in (1, 6)}; tot = 0; cu_volum_lipsa_in_fereastra = 0; volum_curent_lipsa = 0
for s in syms:
    o = [None] * N; cl = [None] * N; rg = [None] * N; v = [None] * N; vn = [False] * N
    for ts, a, hi, lo, b, vol in c.execute("SELECT ts, o, h, l, c, v FROM candles WHERE symbol = ? ORDER BY ts", (s,)):
        i = ix.get(ts)
        if i is not None and a and b and hi and lo and a > 0 and b > 0: o[i], cl[i], rg[i], v[i], vn[i] = a, b, (hi - lo) / a, vol or 0.0, vol is None
    for i in range(30, N - 8):
        if rg[i] is None or cl[i] == o[i]: continue
        pr = [x for x in rg[i - 24:i] if x is not None]; pv = [x for x in v[i - 20:i] if x is not None]
        if len(pr) < 20 or len(pv) < 20: continue
        mr, mv = sum(pr) / len(pr), sum(pv) / len(pv)
        if mr > 0 and mv > 0 and rg[i] >= 3 * mr and v[i] >= 3 * mv and o[i + 1]:
            tot += 1; cu_volum_lipsa_in_fereastra += any(vn[i - 20:i]) or len(pv) < 20; volum_curent_lipsa += vn[i]
            for h in (1, 6):
                if i < i0: m[h]["inainte_de_inceputul_evaluarii"] += 1
                elif not cl[i + h]: m[h]["fara_pret_de_iesire"] += 1
                else: m[h]["incluse"] += 1
c.close()
json.dump({"detectii_v1": tot, "pe_motive": {f"h{h}": x for h, x in m.items()}, "detectii_cu_volum_NULL_in_fereastra_tratat_ca_0": cu_volum_lipsa_in_fereastra,
           "detectii_cu_volumul_barei_NULL": volum_curent_lipsa}, open(os.path.join(AICI, "ciclu_h3_v1_contabil_rezultat.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
