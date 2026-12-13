"""M23 §4.4 — poate AI-ul să refuze tranzacțiile neprofitabile? Experiment cu brațe separate, exclusiv simulare, date locale.

Datele: arhiva M23 (cote/ și mark/, 6 instrumente Kraken Futures, 1.09–12.12.2026), aceeași convenție ca impuls23.py:
semnalul la ora T folosește numai închideri mark ≤ T; intrare la ask/bid din T, ieșire la bid/ask din T+6 h, finanțarea
orelor (T, T+6], comision 0,08% pe latură; buget 1/6 din capital pe poziție.

Brațe (aceleași termene, aceleași intrări candidate):
  A  execută topul simplu al impulsului 6 h (1 LONG + 1 SHORT la fiecare termen);
  B  aceleași intrări, dar un model calibrat refuză o parte; ținta = banii neți incrementali ai intrării față de numerar;
     antrenat walk-forward NUMAI pe etichete maturizate înainte de decizie (ieșirea ≤ T); pragul e 0 (fixat dinainte, nu ales
     pe perioada finală); bugetul refuzat rămâne numerar;
  C  refuză la întâmplare același număr de intrări, pe aceeași latură și în aceeași zi (1000 de trageri);
  numerar = 0; martor de expunere egală = sens aleator pe aceleași instrumente și număr de poziții (1000 de trageri).
Verdictul: „dovedit” numai dacă B bate și C (percentila ≥ 97,5 din trageri) și numerarul (interval zilnic 95% peste zero);
altfel „nedovedit”. Fără LIVE, fără activare automată.
Rulare: python experiment_refuz23.py <dosarul_cu_cote_si_mark>  > rezultat.json
"""
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

LOTS = {"PF_XBTUSD": .0001, "PF_ETHUSD": .001, "PF_SOLUSD": .01, "PF_XRPUSD": 1., "PF_DOGEUSD": 1., "PF_ADAUSD": 1.}
H = pd.Timedelta(hours=1)
T = pd.date_range("2026-09-01", "2026-12-12", freq="6h", tz="UTC", inclusive="left")
C, FEE, MIN_ETICHETE = 10000., .0008, 60


def citeste(dosar: Path):
    def tab(f, col, delay):
        assert hashlib.sha256(f.read_bytes()).hexdigest() == json.loads(f.with_suffix(".json").read_text())["sha256"]
        a = pd.read_csv(f)
        a.index = pd.to_datetime(a[col], unit="s", utc=True) + H * delay
        return a
    q = {s: tab(dosar / "cote" / f"{s}.csv", "ts", 0) for s in LOTS}
    mark = pd.DataFrame({s: tab(dosar / "mark" / f"{s}_mark_1h.csv", "bar_open_epoch_s", 1).mark_close for s in LOTS})
    return mark, {k: pd.DataFrame({s: x[k] for s, x in q.items()}) for k in ("bid", "ask", "funding_abs")}


def candidati(mark, q):
    """O linie pe intrare candidată: termen, simbol, sens, trăsături cunoscute la T, rezultatul net (atașat după, pe chei fixe)."""
    b, a = q["bid"], q["ask"]
    mid = (b + a) / 2
    syms = list(LOTS)
    lot = np.array(list(LOTS.values()))
    rows = []
    for t in T:
        if t - 24 * H not in mark.index or t + 6 * H not in mid.index:
            continue
        mom = mark.loc[t] / mark.loc[t - 6 * H] - 1
        if not np.isfinite(mom).all():
            continue
        o = np.argsort(mom.values, kind="stable")
        if mom.values[o[-1]] <= mom.values[o[0]]:
            continue
        r24 = mark.loc[t] / mark.loc[t - 24 * H] - 1
        vol = mark.loc[t - 24 * H:t].pct_change().std()
        btc24 = float(r24["PF_XBTUSD"])
        for sens, j in ((1, o[-1]), (-1, o[0])):
            s = syms[j]
            m0 = float(mid.at[t, s])
            sp = float((a.at[t, s] - b.at[t, s]) / m0)
            units = sens * np.floor(C / 6 / m0 / lot[j] + 1e-9) * lot[j]
            rows.append(dict(t=t, simbol=s, sens=sens, units=units, m0=m0,
                             f_imp=abs(float(mom[s])) * 1e4, f_spread=sp * 1e4,
                             f_fund=sens * float(q["funding_abs"].at[t, s]) if np.isfinite(q["funding_abs"].at[t, s]) else 0.0,
                             f_vol=float(vol[s]) * 1e4, f_r24=sens * float(r24[s]) * 1e4, f_btc=sens * btc24 * 1e4))
    d = pd.DataFrame(rows)
    sel_sha = hashlib.sha256(d[["t", "simbol", "sens"]].astype(str).to_csv(index=False).encode()).hexdigest()[:16]
    # rezultatele se atașează DUPĂ înghețarea selecției, pe chei fixe (termen, simbol)
    net = []
    for r in d.itertuples(index=False):
        t1 = r.t + 6 * H
        x = a.at[r.t, r.simbol] if r.units > 0 else b.at[r.t, r.simbol]
        y = b.at[t1, r.simbol] if r.units > 0 else a.at[t1, r.simbol]
        m1 = float(mid.at[t1, r.simbol])
        f = sum(q["funding_abs"].at[r.t + k * H, r.simbol] for k in range(1, 7))
        cost = abs(r.units) * (abs(x - r.m0) + abs(y - m1) + FEE * (x + y))
        brut = r.units * (m1 - r.m0)
        net.append((brut, cost, r.units * f, brut - cost - r.units * f))
    d[["brut", "cost", "finantare", "net"]] = pd.DataFrame(net, index=d.index)
    # [M24] deciziile se îngheață pe TOȚI candidații eligibili la T; un rezultat lipsă se marchează după, nu elimină candidatul
    d["rezultat_lipsa"] = ~np.isfinite(d["net"])
    return d, sel_sha


FEATS = ["f_imp", "f_spread", "f_fund", "f_vol", "f_r24", "f_btc"]


def model_b(d: pd.DataFrame, lam: float = 10.0, intoarce_incalzire: bool = False):
    """Refuz walk-forward: regresie ridge pe netul în USD; la termenul T se folosesc numai intrările cu ieșirea ≤ T și cu
    rezultat cunoscut (un rezultat necunoscut schimbă numai antrenările ulterioare, niciodată deciziile deja emise).
    Prag 0 fixat dinainte. Fără etichete suficiente = ÎNCĂLZIRE (raportată separat, nu „acceptare” a modelului)."""
    refuz = np.zeros(len(d), bool)
    incalzire = np.zeros(len(d), bool)
    X = d[FEATS].to_numpy(float)
    y = d["net"].to_numpy(float)
    cunoscut = np.isfinite(y)
    iesire = (d["t"] + 6 * H).to_numpy()
    for t in d["t"].unique():
        idx = np.where(d["t"].to_numpy() == t)[0]
        tr = (iesire <= t) & cunoscut
        if tr.sum() < MIN_ETICHETE:
            incalzire[idx] = True
            continue
        mu, sd = X[tr].mean(0), X[tr].std(0) + 1e-9
        Z = (X[tr] - mu) / sd
        Z1 = np.c_[np.ones(len(Z)), Z]
        w = np.linalg.solve(Z1.T @ Z1 + lam * np.eye(Z1.shape[1]) * np.r_[0, np.ones(Z.shape[1])], Z1.T @ y[tr])
        p = np.c_[np.ones(len(idx)), (X[idx] - mu) / sd] @ w
        refuz[idx] = p < 0
    return (refuz, incalzire) if intoarce_incalzire else refuz


def interval_zilnic(net: pd.Series, seed=23):
    z = net.groupby(net.index.floor("D")).sum()
    rng = np.random.default_rng(seed)
    n = len(z)
    i = (rng.integers(n, size=(4000, (n + 6) // 7, 1)) + np.arange(7)) % n
    m = z.values[i.reshape(4000, -1)[:, :n]].mean(1)
    return [round(float(x), 2) for x in np.percentile(m, [2.5, 97.5])]


def ruleaza(dosar: Path) -> dict:
    mark, q = citeste(dosar)
    d_tot, sha = candidati(mark, q)
    rb_tot, inc_tot = model_b(d_tot, intoarce_incalzire=True)
    # evaluarea: numai rezultatele cunoscute; deciziile au fost luate înainte, pe toți candidații
    ok = ~d_tot["rezultat_lipsa"].to_numpy()
    d = d_tot[ok].reset_index(drop=True)
    rb, inc = rb_tot[ok], inc_tot[ok]
    A = d.set_index("t")["net"]
    B = d.assign(net=np.where(rb, 0.0, d["net"])).set_index("t")["net"]
    zi = d["t"].dt.floor("D")
    rng = np.random.default_rng(2323)
    cnt = pd.DataFrame({"zi": zi, "sens": d["sens"], "r": rb}).groupby(["zi", "sens"])["r"].sum()
    grupe = {k: np.where((zi == k[0]) & (d["sens"] == k[1]))[0] for k in cnt.index}
    Cs, W = [], []
    for _ in range(1000):
        m = np.zeros(len(d), bool)
        for k, n in cnt.items():
            if n:
                m[rng.choice(grupe[k], int(n), replace=False)] = True
        Cs.append(float(np.where(m, 0.0, d["net"]).sum()))
        sgn = rng.choice([-1, 1], len(d))
        W.append(float((sgn * d["sens"] * (d["brut"]) - d["cost"] - sgn * d["sens"] * d["finantare"]).sum()))
    Cs, W = np.array(Cs), np.array(W)
    bn = float(B.sum())
    rez = {
        "sha_selectie_inainte_de_rezultate": sha,
        "intrari_candidate": int(len(d)), "termene": int(d["t"].nunique()),
        "A_executa_tot": {"net_usd": round(float(A.sum()), 2), "brut": round(float(d["brut"].sum()), 2),
                          "cost": round(float(d["cost"].sum()), 2), "finantare_platita": round(float(d["finantare"].sum()), 2),
                          "interval_zilnic_95": interval_zilnic(A)},
        "B_refuz_calibrat": {"net_usd": round(bn, 2), "refuzate": int(rb.sum()), "executate": int((~rb).sum()),
                             "net_refuzate_daca_executate": round(float(d.loc[rb, "net"].sum()), 2),
                             "interval_zilnic_95": interval_zilnic(B)},
        "C_refuz_aleator_acelasi_numar": {"net_mediu_usd": round(float(Cs.mean()), 2), "p2_5": round(float(np.percentile(Cs, 2.5)), 2),
                                          "p97_5": round(float(np.percentile(Cs, 97.5)), 2),
                                          "percentila_B": round(float((Cs < bn).mean() * 100), 1)},
        "numerar": 0.0,
        "martor_expunere_egala_sens_aleator": {"net_mediu_usd": round(float(W.mean()), 2)},
    }
    # [M24] încălzirea separată în raport, în antrenare și în numărătoarea de validare
    tr_ = ~inc
    rez["B_incalzire"] = {"executate": int((inc & ~rb).sum()), "net_usd": round(float(d.loc[inc, "net"].sum()), 2),
                          "nota": "înainte de primele etichete: nicio decizie a modelului (nu e merit și nu e vină a selecției)"}
    rez["B_dupa_antrenare"] = {"executate": int((tr_ & ~rb).sum()), "refuzate": int((tr_ & rb).sum()),
                               "net_usd": round(float(d.loc[tr_ & ~rb, "net"].sum()), 2),
                               "net_refuzate_daca_executate": round(float(d.loc[tr_ & rb, "net"].sum()), 2)}
    x = d[tr_].assign(b=~rb[tr_], zi=d.loc[tr_, "t"].dt.floor("D"))
    g = x.groupby(["zi", "sens"])["b"]
    x["p"] = g.transform("sum") / g.transform("size")
    martor = float((x["p"] * x["net"]).sum())
    dif_z = (x["b"] * x["net"] - x["p"] * x["net"]).groupby(x["zi"]).sum()
    rez["martor_exact_k_pe_n_dupa_antrenare"] = {"net_usd": round(martor, 2), "B_minus_martor": round(float(d.loc[tr_ & ~rb, "net"].sum()) - martor, 2),
                                                "zile_cu_alegere": int(x.loc[(x.p > 0) & (x.p < 1), "zi"].nunique()),
                                                "interval_zilnic_95": interval_zilnic(dif_z.set_axis(pd.to_datetime(dif_z.index)))}
    rez["rezultate_lipsa_marcate"] = int((~ok).sum())
    ci = rez["B_refuz_calibrat"]["interval_zilnic_95"]
    dov = rez["C_refuz_aleator_acelasi_numar"]["percentila_B"] >= 97.5 and ci[0] > 0
    rez["verdict"] = "dovedit" if dov else "nedovedit"
    rez["nota"] = ("Refuzul calibrat reduce pierderea numai dacă bate refuzul aleator cu același număr de intrări; câștigul față de A "
                   "care vine doar din a tranzacționa mai puțin (costuri evitate) nu e o abilitate de selecție. Pragul 90 de zile / 620 "
                   "de poziții mature rămâne cerința pentru orice activare; niciun braț nu trece în LIVE.")
    return rez


if __name__ == "__main__":
    print(json.dumps(ruleaza(Path(sys.argv[1])), indent=2, ensure_ascii=False))
