"""Adună rezultatele DEV în livrare/rezultat.json."""
import time
import json, pickle, glob, numpy as np, pandas as pd
from collections import defaultdict
from lovitura import *
import tabel_f, viata, viata_registru as VR
LIV = '<lucru>/s_vanator/livrare/'; D = '<lucru>/s_vanator/lucru/'
def tab(O):
    G = defaultdict(list)
    for o in O: G[(o["v"], o["ies"], o["R"])].append(o)
    r = {}
    for (v, i, R), L in sorted(G.items(), key=lambda k: (k[0][0], k[0][1], int(k[0][2]))): m, t, g = tabel_f.t_grup(L); U = [o["net"] for o in L if o["umplut"]]; r.setdefault(v, {}).setdefault(i, {})[R + " ms"] = dict(ocazii=len(L), umplute=len(U), net_pb_pe_ocazie=round(float(m), 2), net_pb_pe_umplere=round(float(np.mean(U)), 2) if U else None, t=round(float(t), 1), grupuri=g)
    return r
# curba vieții pe registru (ore de bursă)
RR = [0, 50, 75, 100, 150, 250, 500, 1000, 2000, 5000, 30000, 60000]; VR.R_ = RR; C = {}
for J0 in (10, 20):
    A = []
    for f in sorted(glob.glob("<lucru>/s_formator/lucru/ordine/PF_*.npz")):
        n, r, pas = VR.incarca(f); t, bb, ba = r["rt"], r["bb"] * pas, r["ba"] * pas; ok = (r["bb"] > 0) & (r["ba"] > r["bb"]); nt, pr = r["nt"], r["np"]; T0, T1 = max(t[0], nt[0]), min(t[-1], nt[-1]); g = np.arange(T0 // 1000 + 1, T1 // 1000) * 1000; mid = (la(t, bb, g) + la(t, ba, g)) / 2; y = 1e4 * np.log(mid / la(nt, pr, g)); y[la(t, ok.astype(float), g) != 1] = np.nan; b = np.r_[np.nan, np.nan, ema(y, 120)[:-2]]
        J = 1e4 * np.log(pr / la(nt, pr, nt - 1000)); c = np.flatnonzero((np.abs(J) >= J0) & (nt > T0 + 600000) & (nt < T1 - 70000)); o = []; u = -10**15
        for i in c:
            if nt[i] - u >= 5000: o.append(i); u = nt[i]
        o = np.array(o); te, s = nt[o], np.sign(J[o]); Fc = pr[o] * np.exp(b[(te - g[0]) // 1000] / 1e4); A.append(np.array([s * 1e4 * np.log(Fc / np.where(s > 0, la(t, ba, te + d), la(t, bb, te + d))) for d in RR]).T)
    A = np.concatenate(A); A = A[np.isfinite(A).all(1)]; C["saritura >= %d pb" % J0] = dict(ocazii=len(A), reactie_ms=RR, diferenta_medie_pb=np.round(A.mean(0), 1).tolist(), cu_diferenta_peste_12_pb_pct=np.round(100 * (A >= 12).mean(0), 2).tolist())
# pe ore și clase, flux
F = Flux(AICI / "flux_dev.npz"); viata.F = F; H = defaultdict(lambda: [0, 0, 0])
for n in F.nume:
    if n in FARA_B: continue
    t, s, J = viata.evenimente(n, 10)
    if not len(t): continue
    p = Piata(F, n); i = np.minimum(t // 1000, len(p.b) - 1); Fc = la(p.tr, p.r, t) * np.exp(p.b[i] / 1e4); P = np.where(s > 0, la(p.tq, p.ask, t + 288), la(p.tq, p.bid, t + 288)); e = s * 1e4 * np.log(Fc / P) - 12 - p.S[i] / 2; e = np.where(np.isfinite(e), e, -99); h = (F.t0 + t) // 3600000 % 24 + 2
    for x, y in zip(h, e):
        for k in ("%02d:00" % x, "actiuni si marfuri" if n in ACTIUNI else "monede"): H[k][0] += 1; H[k][1] += y >= 0; H[k][2] += y >= -12
S = {k: dict(sarituri=v[0], cu_castig_dupa_costuri_la_noi=int(v[1])) for k, v in sorted(H.items())}
R = {"tema": "vanator", "scris": time.strftime("%d.%m.%Y %H:%M") if "time" in globals() else None, "verdict_DEV": "NU: nicio familie nu trece la reacția noastră; nici la 50 ms cu comisionul nostru",
 "ceasuri": {"kraken_se_muta_dupa_binance_ms": "60-80 (registru întreg, 4 din 5 zile-piață)", "vedem_binance_dupa_ms": "~265 (din flux; măsurat separat 240-290)", "ordinul_nostru_ajunge_dupa_ms": "~490-515", "cat_din_mutarea_kraken_e_facuta_cand_vedem_saritura_pct": 87},
 "curba_vietii_registru": C, "pe_ore_si_clase_flux_DEV (sarituri >= 10 pb)": S,
 "variante_flux_DEV": tab(pickle.load(open(D + "ocazii_dev.pkl", "rb"))), "variante_registru_5_zile_piata": tab(pickle.load(open(D + "ocazii_reg.pkl", "rb")))}
import istoria_DE as DE
X = pickle.load(open(D + "DE_dev.pkl", "rb")); r = {}
for v in ("D1", "D2", "D3", "E1", "E2"):
    for Rr in (278, 500, 1000):
        U = [(o["t"], o["net"], o["usd"]) for (n, a, b), O in X.items() if a == v and b == Rr for o in O if o["umplut"]]; tt, y, u = [np.array(z, float) for z in zip(*U)]; d = ((tt // 1000 - DE.T0) // 86400).astype(int); Z = np.bincount(d, y * u / 1e4, 53)[:53]; r.setdefault(v, {})["%d ms" % Rr] = dict(umplute_pe_zi=round(len(y) / 53, 1), net_pb=round(float(y.mean()), 1), usd_pe_zi=round(float(Z.mean()), 2), t_zile=round(float(Z.mean() / (Z.std(ddof=1) / np.sqrt(53))), 1))
R["D_E_istorie_DEV_53_zile_64_piete"] = r; R["cine_loveste_si_cand (USD net pe zi, 16 piete, daca am lua tot; [net, t, USD lovit])"] = json.load(open(D + "placinta2.json"))
R["B_istorie_DEV"] = {"B1 la 278 ms": "1,6 ocazii pe zi pe 21 de piețe, net -8,2 pb la 10 s (t -1,1); limita optimistă în așteptare +5,9 (t 1,6)", "B2 la 278 ms": "0,6 pe zi, net -26,6 pb (t -1,4)"}
R["explorari_DEV"] = {"lovituri tarzii (0,35-5 s dupa saritura >= 20 pb, 16 piete x 19 zile)": "28 pe zi, net +1,7 pb față de F (t 0,3), +8,8 la 60 s pe tranzacții adevărate (t 1,0), mediana -2,5, fără cele mai bune 5%: -6,8; pe registru, numai 3 din 14 aveau într-adevăr preț bun", "model general pe istorie (1,06 milioane de lovituri, 27 de intrari)": "ales pe 1-31.10; pe 12-22.11, cand calculeaza net >= 5 pb la 10/60/300 s ies -30,2 / -8,7 / -2,0 pb", "model pe flux (1,33 milioane de clipe)": "0 clipe din 443.395 cu net calculat >= 2 pb", "intrare in asteptare la cel mai bun pret, aleasa de model": "-11 pana la -13 pb pe umplere, si cele mai bune 5% ies -9 pana la -11", "contra valului / cu valul, 10 s - 4 h": "toate pe minus dupa costuri; exceptie 42 de lichidari in 53 de zile cu diferenta >= 40 pb (+81 pb la 5 min, sub 1 pe zi)", "miscari mari pe minut, 1-240 min": "nimic peste t 1,6", "A4/A5 (prag potrivit pentru iesirea in asteptare)": "-28 / -39 pb pe ocazie la 500 ms"}
json.dump(R, open(LIV + "rezultat.json", "w"), ensure_ascii=False, indent=1); print(json.dumps(R["curba_vietii_registru"], ensure_ascii=False)); print(json.dumps(S, ensure_ascii=False)); print(json.dumps(r, ensure_ascii=False))
