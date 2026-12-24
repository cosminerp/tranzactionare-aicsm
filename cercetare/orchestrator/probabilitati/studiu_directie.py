"""Directia 1 zi / 7 zile: logistica si arbori, mers inainte purjat, fata de frecventa de baza. Protocol: protocol.json"""
import os, json, numpy as np, pandas as pd
from scipy.stats import norm
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from baza import LUCRU
from studiu_niveluri import nw, sapt
LIV = "/home/claude/orch/probabilitati/livrare/"
X = ["r1", "r3", "r7", "r30", "r90", "lnvol", "volrel", "vm1", "vm7", "can20", "can55", "btc1", "btc7", "btc30", "btcvol", "pia1", "pia7", "latime"]
def per(an): return np.where(an <= 2020, "pana in 2020", np.where(an <= 2023, "2021-2023", "din 2024"))

def modele():
    D = pd.read_pickle(LUCRU + "D.pkl")[X + ["rf1", "rf7", "zi", "an", "seg", "n", "principal", "rang_vol"]]
    D = D[D.principal & (D.n >= 120) & D.rf7.notna()].replace([np.inf, -np.inf], np.nan).dropna().reset_index(drop=True)
    out = []
    for Y in range(2020, 2027):
        fis = LUCRU + f"dir_{Y}.pkl"
        if os.path.exists(fis): out.append(pd.read_pickle(fis)); continue      # reluare dupa oprire
        A = D[D.zi <= pd.Timestamp(Y - 1, 12, 22)]; T = D[D.an == Y]; w = 1 / A.groupby("zi").n.transform("size").values; w = w / w.mean()
        a = A[X].values.astype("f8"); mu, sd = np.average(a, axis=0, weights=w), a.std(0)
        za, zt = np.clip((a - mu) / sd, -5, 5), np.clip((T[X].values - mu) / sd, -5, 5)
        o = T[["zi", "an", "seg", "rang_vol", "rf1", "rf7"]].copy()
        for h in (1, 7):
            y = (A[f"rf{h}"] > 0).astype(int).values
            m = LogisticRegression(C=.01, max_iter=500).fit(za, y, sample_weight=w); o[f"logistica{h}"] = m.predict_proba(zt)[:, 1]
            g = HistGradientBoostingClassifier(max_iter=200, learning_rate=.03, max_depth=3, min_samples_leaf=2000, l2_regularization=10, early_stopping=False, random_state=1).fit(za, y, sample_weight=w)
            o[f"arbori{h}"] = g.predict_proba(zt)[:, 1]; o[f"baza{h}"] = np.average(y, weights=w)
        o.to_pickle(fis); out.append(o); print(Y, len(A), len(T), flush=True)
    pd.concat(out, ignore_index=True).to_pickle(LUCRU + "dir.pkl")

def pierderi(p, y): p = np.clip(p, .001, .999); return (p - y)**2, -np.where(y > 0, np.log(p), np.log(1 - p))

def economic(O, p, h, rng, B=500):
    sens = np.where(p >= .55, 1, np.where(p <= .45, -1, 0)); lat = 8e-4 + np.where(O.rang_vol <= 5, 5e-4, 20e-4) / 2
    def net(s): return s * np.expm1(O[f"rf{h}"].values) - 2 * lat - (s > 0) * .10 * h / 365
    k = np.nonzero(sens)[0]
    if len(k) < 100: return dict(tranzactii=int(len(k)))
    r = net(sens); t = pd.DataFrame({"zi": O.zi.values[k], "an": O.an.values[k], "r": r[k]}); z = t.groupby("zi").r.mean(); s = sapt(z)
    # martor: zi aleatorie, aceeasi piata x perioada, acelasi sens; media pe tranzactii
    cod = pd.factorize(O.seg.astype(str) + per(O.an.values))[0]; ordine = np.argsort(cod, kind="stable"); st = np.r_[0, np.cumsum(np.bincount(cod))]; cnt = np.bincount(cod)
    nl, ns = net(np.ones(len(O))), net(-np.ones(len(O))); ck, sk = cod[k], sens[k] > 0; m = []
    for _ in range(B):
        j = ordine[st[ck] + (rng.random(len(k)) * cnt[ck]).astype(int)]; m.append(np.where(sk, nl[j], ns[j]).mean())
    return dict(tranzactii=int(len(k)), long=int((sens > 0).sum()), net_pe_tranzactie=float(r[k].mean()), net_mediu_zilnic=float(z.mean()), t_saptamanal=float(nw(s)[1]),
                perioade={a: float(g.r.mean()) for a, g in t.groupby(per(t.an.values))}, martor_mediu=float(np.mean(m)), bate_martori=float(np.mean(r[k].mean() > np.array(m))))

def judeca():
    O = pd.read_pickle(LUCRU + "dir.pkl"); rng = np.random.default_rng(7); w = 1 / O.groupby("zi").an.transform("size").values; R = {}
    for h in (1, 7):
        y = (O[f"rf{h}"] > 0).astype(float).values; bb, lb = pierderi(O[f"baza{h}"].values, y)
        for mod in ("logistica", "arbori"):
            p = O[f"{mod}{h}"].values; b, l = pierderi(p, y); e = pd.DataFrame({"zi": O.zi, "an": O.an, "db": bb - b, "dl": lb - l, "d5": .25 - b, "b": b, "bb": bb, "l": l, "lb": lb}).groupby("zi").mean()
            q = {"brier": e.b.mean(), "brier_baza": e.bb.mean(), "logloss": e.l.mean(), "logloss_baza": e.lb.mean(), "castig_brier_pct": 100 * e.db.mean() / e.bb.mean(), "t_brier": nw(sapt(e.db))[1],
                 "castig_logloss_pct": 100 * e.dl.mean() / e.lb.mean(), "t_logloss": nw(sapt(e.dl))[1], "castig_fata_de_50_pct": 100 * e.d5.mean() / .25, "t_fata_de_50": nw(sapt(e.d5))[1]}
            q["perioade"] = {a: dict(castig_brier_pct=100 * g.db.mean() / g.bb.mean(), t=nw(sapt(g.db))[1]) for a, g in e.groupby(per(e.an.values))}
            q["ani"] = {int(a): round(100 * g.db.mean() / g.bb.mean(), 3) for a, g in e.groupby("an")}
            lp = np.log(p / (1 - p)); m = LogisticRegression(C=1e6).fit(lp[:, None], y, sample_weight=w / w.mean()); q["panta_calibrare"] = float(m.coef_[0, 0])
            dc = np.floor(p * 20) / 20; q["calibrare"] = [dict(p_de_la=round(float(d), 2), n=int((dc == d).sum()), spus=round(float(np.average(p[dc == d], weights=w[dc == d])), 3), iesit=round(float(np.average(y[dc == d], weights=w[dc == d])), 3)) for d in np.unique(dc)]
            q["control_economic"] = economic(O, p, h, rng); q["p_uni"] = float(1 - norm.cdf(q["t_brier"])); R[f"{mod}_{h}z"] = {k: (float(v) if isinstance(v, np.floating) else v) for k, v in q.items()}
    ord_ = sorted(R, key=lambda k: R[k]["p_uni"]); c = 0
    for i, k in enumerate(ord_): c = max(c, min(1, R[k]["p_uni"] * (4 - i))); R[k]["p_holm"] = c
    for k, q in R.items():
        pp = [v["castig_brier_pct"] > 0 for v in q["perioade"].values()]
        q["TRECE_probabilitate"] = bool((q["t_brier"] >= 3 or q["p_holm"] < .05) and q["castig_brier_pct"] > 0 and q["castig_logloss_pct"] > 0 and sum(pp) >= 2 and q["perioade"]["din 2024"]["castig_brier_pct"] > 0 and .5 <= q["panta_calibrare"] <= 1.5)
        e = q["control_economic"]; pe = e.get("perioade", {})
        q["TRECE_economic"] = bool(e["tranzactii"] >= 100 and e["net_mediu_zilnic"] > 0 and e["t_saptamanal"] >= 3 and e["bate_martori"] >= .95 and sum(v > 0 for v in pe.values()) >= 2 and pe.get("din 2024", -1) > 0)
    json.dump(R, open(LIV + "rezultat_directie.json", "w"), indent=1, ensure_ascii=False); return R
if __name__ == "__main__":
    modele(); print(json.dumps(judeca(), indent=1))
