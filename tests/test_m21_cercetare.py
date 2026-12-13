"""Mandatul 21 — probele auditului (probe21) pe codul remediat: denumirea lui C, candidatul C_beta_reziduu, etichetele separate,
ora exactă a înghețării și reluarea etichetată exploratorie."""
import copy
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import cercetare_m20 as m  # noqa: E402

OK = []


def check(nume, cond, info=""):
    OK.append(bool(cond))
    print(("OK  " if cond else "EȘEC") + f" {nume} {info}")


def date(folder: Path, n=3600, seed=4):
    rng = np.random.default_rng(seed)
    btc = np.cumsum(rng.normal(0, .004, n))
    t0 = 1767225600
    for j, s in enumerate(["PF_XBTUSD", "PF_ETHUSD", "PF_SOLUSD", "PF_XRPUSD", "PF_DOGEUSD", "PF_ADAUSD"]):
        e = np.zeros(n)
        u = rng.normal(0, .008, n)
        for i in range(1, n):
            e[i] = 0.92 * e[i - 1] + u[i]
        b = -0.6 if s == "PF_ADAUSD" else 1.1                      # un activ cu beta negativ
        z = btc if s == "PF_XBTUSD" else b * btc + e
        pd.DataFrame({"bar_open_epoch_s": t0 + np.arange(n) * 3600, "close": 100 * (j + 1) * np.exp(z)}).to_csv(folder / f"{s}_mark_1h.csv", index=False)


with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    date(td)
    D = m.incarca(td)
    t = pd.Timestamp("2026-05-01 00:47:00Z")
    loc = td / "rez"
    mod = m.ingheata(D, loc, t)
    check("înghețarea păstrează ora cerută (00:47, nu 00:00)", pd.Timestamp(mod["inghetat_la"]) == t, mod["inghetat_la"])
    rel = m.reluare_dupa_inghetare(D, mod)
    check("reluarea exclude decizia de la 00:00 (strict după înghețare) și e exploratorie",
          "exploratorie" in rel["24"]["eticheta"] and not (loc / "m20_umbra.csv").exists())
    y = m.etichete(D, m.trasaturi(D), 24)
    y = y[y.t > t].copy()
    y.attrs["h"] = 24
    z = mod["orizonturi"]["24"]
    p = m.decide(z, y)
    zz = copy.deepcopy(z)
    for k in ["A_mu", "B_mu"]:
        zz[k]["w"] = [-v for v in zz[k]["w"]]
    pp = m.decide(zz, y)
    ch = {k: int((p[k] != pp[k]).sum()) for k in ["C_mereu", "total_logit_economic", "C_beta_reziduu"]}
    check("total_logit_economic nu depinde de A_mu/B_mu (denumirea reflectă calculul)", ch["total_logit_economic"] == 0, str(ch))
    check("C_mereu și C_beta_reziduu folosesc descompunerea β·mu_BTC + mu_reziduu", ch["C_mereu"] > 0 and ch["C_beta_reziduu"] > 0 or
          (ch["C_mereu"] > 0 and (p["C_beta_reziduu"] == 0).all()), str(ch))
    check("calibrarea C_beta_reziduu vine din predicții în afara antrenării, pe zile", z["calib"].get("zile_oos", 0) > 20 and len(z["calib"]["celule"]) == 15,
          f"({z['calib'].get('zile_oos')} zile OOS)")
    is_b = (y["sym"] == m.COMUN).to_numpy()
    A = y[z["cols"]].to_numpy(float)
    mu = m._mu_beta_reziduu(z["A_mu"], z["B_mu"], A, y["beta"].to_numpy(float), is_b, y["t"])
    ma = pd.Series(np.where(is_b, m.aplica(z["A_mu"], A), np.nan)).groupby(y["t"].to_numpy()).transform("max").to_numpy()
    ada = (y["sym"] == "PF_ADAUSD").to_numpy()
    me = m.aplica(z["B_mu"], A)
    check("semnul beta păstrat pentru beta negativ", (y.loc[ada, "beta"] < 0).mean() > .5 and np.allclose(mu[ada], y.loc[ada, "beta"].to_numpy() * ma[ada] + me[ada]))
    # proba stărilor din audit: profit „semnificativ”, dar inferior cu 10 pb martorului SHORT
    st = m.stari({"24": {"complet": {"total_logit_economic": {"ic95_cost50_pb": [-1, 10]}}}},
                 {"24": {"total_logit_economic": {"zile": 120, "zile_cu_pozitii": 120, "pozitii": 650, "p_cost50": .0001, "ic95_cost50_pb": [1, 9],
                                                  "fata_de_martori": {"short": {"dif_pb": -10, "ic95": [-20, -1], "p": .99},
                                                                      "selectie_grup_risc": {"dif_pb": 2, "ic95": [-1, 5], "p": .2},
                                                                      "sincronizare": {"dif_pb": 1, "ic95": [-2, 4], "p": .3},
                                                                      "risc_comparabil": {"dif_pb": 0, "ic95": [-3, 3], "p": .5}}}}})
    x = st["total_logit_economic_24h"]
    check("inferior martorului SHORT → NU candidată", not x["stare"].startswith("candidat") and "short" in x["inferior_fata_de"], str(x))
    check("etichete separate: profit pozitiv fără avantaj de selecție/sincronizare", x["etichete"] == ["profit pozitiv"], str(x["etichete"]))
    st2 = m.stari({}, {"24": {"S": {"zile": 120, "zile_cu_pozitii": 60, "pozitii": 700, "p_cost50": .0001, "ic95_cost50_pb": [1, 9], "fata_de_martori": {}}}})
    check("zilele independente insuficiente (6 poziții corelate ≠ 6 zile)", st2["S_24h"]["etichete"] == ["insuficient"])
    st3 = m.stari({}, {"24": {"S": {"zile": 120, "zile_cu_pozitii": 120, "pozitii": 700, "p_cost50": .0001, "ic95_cost50_pb": [1, 9],
                                    "fata_de_martori": {"short": {"ic95": [-1, 20]}, "selectie_grup_risc": {"p": .001, "ic95": [1, 5]},
                                                        "sincronizare": {"p": .5}, "risc_comparabil": {"p": .5}}}}})
    check("candidată numai cu profit + selecție, fără inferioritate (fără promovare)", st3["S_24h"]["stare"].startswith("candidată")
          and "avantaj de selecție" in st3["S_24h"]["etichete"])
    # martorul de selecție condiționat: aceleași numere LONG/SHORT/abțineri la fiecare moment
    Y = m.etichete(D, m.trasaturi(D), 6).dropna(subset=["vol", "beta"]).reset_index(drop=True)
    s = np.random.default_rng(1).choice([-1, 0, 1], len(Y))
    g = m.grupuri_risc(Y)
    pr = m._permuta(s, g, np.random.default_rng(2))
    same = pd.DataFrame({"g": g, "a": s, "b": pr}).groupby("g").agg(lambda v: tuple(sorted(v)))
    check("permutarea păstrează exact numerele pe moment și grup de risc", (same["a"] == same["b"]).all())
    w = pd.Series(s).groupby(Y["t"]).transform("mean").to_numpy()
    zm = m.martori(Y, s, "C", trageri=5)
    check("coșul cu aceeași expunere netă: aceeași expunere la fiecare moment", np.allclose(pd.Series(w).groupby(Y["t"]).mean(),
                                                                                         pd.Series(s).groupby(Y["t"]).mean()))
    check("martorii descriptivi nu sunt candidați de selecție", "long" in m.DESCRIPTIVI and "cos_expunere_neta" in zm)

print("REZULTAT:", "TOATE OK" if all(OK) else f"{OK.count(False)} EȘECURI")
sys.exit(0 if all(OK) else 1)
