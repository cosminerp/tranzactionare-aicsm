"""v2 (TAI-10H H08): setul de antrenare reconstruit la momentul T al tăieturii (ultima revizie disponibilă până la T, apoi calitatea);
testul rămâne pe datele de acum; raportează câte cazuri de antrenare diferă față de v1 (ID-uri, etichete).
Tipare S5 / rev. 2 programul 8: contribuția fiecărei voci Wall TAI prin eliminare, în elevul E11 (aceeași procedură ca clasa:
antrenare pe ~70% din cohortele orare cu etichete mature, test pe restul), plus acoperirea și dispersia vocilor și informația
incrementală a vocilor peste trăsăturile M26 (E01 cu / fără voci). Numai citire (bazele deschise read-only), copie izolată a modulelor;
agregate, fără ID-uri. Incertitudinea: abaterea zilnică a diferenței (eroarea standard a sumei pe zile) + Holm pe 8 voci."""
import json, math, os, sys, time
AICI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(AICI, "cod_astra"))
import numpy as np
from pariuai import astra_elevi as AE
from pariuai.astra_cititor import VOCI
t0 = time.time(); acum = time.time()
d = AE.date_m26("D:/AITrading/date/m26", acum, max_zile=10, memorie_db="D:/AITrading/date/memorie.db")
rap = {"cazuri": int(d["n"]), "citire_s": round(time.time() - t0, 1)}
if d["n"] == 0:
    rap["stare"] = "fără cazuri mature"
else:
    ore = np.unique(d["E"]); tai = float(ore[int(len(ore) * 0.7)]); m = d["E"] > tai
    rap.update(ore=int(len(ore)), taietura=tai, test_cazuri=int(m.sum()), zile_test=int(len(np.unique(d["E"][m] // 86400))))
    iv = [d["nume"].index("voce_" + v) for v in VOCI]
    rap["voci_acoperire_dispersie"] = {v: {"acoperire_pct": round(100 * float(np.isfinite(d["X"][:, j]).mean()), 1),
                                           "acoperire_test_pct": round(100 * float(np.isfinite(d["X"][m, j]).mean()), 1),
                                           "abatere": round(float(np.nanstd(d["X"][:, j])), 4) if np.isfinite(d["X"][:, j]).any() else None} for v, j in zip(VOCI, iv)}
    dA = AE.date_m26("D:/AITrading/date/m26", tai, max_zile=10, memorie_db="D:/AITrading/date/memorie.db")
    ch = lambda D, msk: {(int(e), s): (round(float(a), 6), round(float(b), 6)) for e, s, a, b, ok in zip(D["E"], D["sim"], D["yL"], D["yS"], msk) if ok}
    v1 = ch(d, d["disp"] <= tai); v2 = ch(dA, dA["disp"] <= tai)
    rap["antrenare_la_T"] = {"v1_cazuri": len(v1), "v2_cazuri": len(v2), "comune": len(set(v1) & set(v2)), "numai_v2": len(set(v2) - set(v1)),
                             "numai_v1": len(set(v1) - set(v2)), "etichete_diferite": sum(1 for k in set(v1) & set(v2) if v1[k] != v2[k])}
    def ruleaza(elev):
        ck = AE.antreneaza(dA, elev, tai); r = AE.evalueaza(d, ck, tai); dec = r.pop("_decizii", None)
        net = np.zeros(int(m.sum())) if dec is None else np.where(dec > 0, d["yL"][m], np.where(dec < 0, d["yS"][m], 0.0)) * AE.NOMINAL_USD / 1e4
        return r, dec, net
    zi = d["E"][m] // 86400; zile = np.unique(zi)
    def dif(a, b):
        x = a - b; z = np.array([x[zi == k].sum() for k in zile])
        se = float(z.std(ddof=1) * math.sqrt(len(z))) if len(z) > 1 else None
        return {"usd": round(float(x.sum()), 2), "eroare_standard_usd": round(se, 2) if se else None, "t": round(float(x.sum()) / se, 2) if se else None}
    E11 = [e for e in AE.ELEVI if e[0] == "E11_voci"][0]
    r_full, dec_full, n_full = ruleaza(E11)
    rap["E11_toate_vocile"] = r_full
    contrib = {}
    for v in VOCI:
        el = (E11[0] + "_fara_" + v, E11[1], tuple(t for t in E11[2] if t != "voce_" + v)) + E11[3:]
        r, dec, n = ruleaza(el)
        contrib[v] = {"net_fara_usd": r.get("net_usd_total"), "pozitii_fara": r.get("pozitii"), "decizii_schimbate": int((dec != dec_full).sum()) if dec is not None and dec_full is not None else None,
                      **{"contributie_" + k: x for k, x in dif(n_full, n).items()}}
    ps = sorted(((2 * (1 - 0.5 * (1 + math.erf(abs(c["contributie_t"]) / math.sqrt(2)))) if c["contributie_t"] is not None else 1.0), v) for v, c in contrib.items())
    for k, (p, v) in enumerate(ps): contrib[v]["p"] = round(p, 4); contrib[v]["holm_semnificativ"] = p <= 0.05 / (len(ps) - k) and all(pp <= 0.05 / (len(ps) - kk) for kk, (pp, _) in enumerate(ps[:k]))
    rap["contributie_prin_eliminare"] = contrib
    E01 = [e for e in AE.ELEVI if e[0] == "E01_martor"][0]
    r1, _, n1 = ruleaza(E01)
    toate = tuple(d["nume"])
    r1v, _, n1v = ruleaza(("E01_cu_voci", "Martor + voci", toate) + E01[3:])
    rap["informatie_incrementala_voci"] = {"E01_fara_voci": r1, "E01_cu_voci": r1v, "diferenta": dif(n1v, n1)}
    rap["numerar_usd"] = 0.0
rap["durata_s"] = round(time.time() - t0, 1)
json.dump(rap, open(os.path.join(AICI, "e11_voci_v2_rezultat.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
