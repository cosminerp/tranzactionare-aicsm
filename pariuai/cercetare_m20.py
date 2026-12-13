"""Mandatul 20 §5–§6 — cercetarea automată a avantajului propriu: piață comună vs reziduu, 6 h vs 24 h, voce cu voce.

Totul e cercetare: nimic de aici nu trimite ordine, nu schimbă setări și nu scrie în baza SQLite (rezultatele sunt fișiere în
`date/`, ca să nu țină lacătul bazei). Rulează zilnic, din firul de cercetare al motorului.

Studiul 1 — piața (prețurile publice Kraken Futures colectate de `colector_kraken`, mark 1 h + finanțare + trade 1 h):
- componenta comună = BTC (instrument tranzacționabil); beta fiecărui activ = cov/var pe 168 h ANTERIOARE deciziei;
- A prezice randamentul comun și ia același sens pe toate activele; B prezice reziduul r − β·r_BTC și îl tranzacționează acoperit
  (costurile ambelor picioare și finanțarea hedge-ului incluse); C combină: E[r] = β·E[m] + E[e];
- fiecare variantă în două forme: „mereu” (semnul) și „economic” (probabilitatea semnului + magnitudinile condiționate ale câștigului
  și pierderii pe latură, valoare netă anticipată conservatoare; abținere când nu depășește costurile);
- 6 h și 24 h separat (decizii la orele multiple de H: etichete nesuprapuse pe același activ), niciodată cumulate;
- martori pe aceleași decizii: numerar, LONG permanent, SHORT permanent, direcția comună trecută, semn aleator cu același amestec
  LONG/SHORT (200 de trageri);
- sursele adăugate pe rând (preț și volatilitate → finanțare → mark/trade și lichiditate) cu efectul incremental și versiunea fără
  fiecare sursă; traseele cu bare lipsă sunt respinse, nu completate.
- reluarea walk-forward de până la înghețare e EXPLORATORIE; la prima rulare modelele se îngheață (coeficienți + SHA) și de atunci
  se măsoară numai validarea viitoare, pe date apărute după înghețare.

Studiul 2 — vocile Wall TAI (fotografia deciziei `lab_scenarii_decizie` + ținta deja netă din `lab_scenarii`, fără cost scăzut a doua
oară): contribuția incrementală a fiecărei voci adăugate pe rând și versiunea fără fiecare voce; două voci aproape identice
(|ρ| > 0,95) primesc un singur vot; o valoare lipsă nu e zero (indicator de lipsă + mediana antrenării).

Selecția și eliminarea: o configurație e „eliminată” când intervalul 95% al netului la cost +50% e sub zero; „candidată” abia după
90 de zile și 620 de poziții de validare viitoare cu Holm 5% trecut; altfel „în probă”. Nicio promovare automată spre bani reali."""
from __future__ import annotations

import hashlib
import json
import math
import time
from pathlib import Path

import numpy as np
import pandas as pd

VERSIUNE = "cercetare-m20-1"
H = 3600
ORIZONTURI = (6, 24)
COST_PB = 16.0                    # comision 5 pb + alunecare 3 pb, pe fiecare latură (intrare + ieșire)
STRES = 1.5                       # cost +50%
COMUN = "PF_XBTUSD"
SURSE = ("pret_vol", "finantare", "mark_trade")
TEST_DE_LA = "2026-06-01"         # începutul reluării walk-forward (exploratorie)
ZILE_CANDIDAT, POZITII_CANDIDAT = 90, 620
VOCI_LAB = ["trend", "revenire", "relatii", "stiri", "retea", "rang", "ml", "maestri", "istoric", "ansamblu", "kronos"]


def sha_cod() -> str:
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:12]


# ---------------------------------------------------------------- date
def _csv(f: Path, col: str) -> pd.Series:
    d = pd.read_csv(f)
    t = d.columns[0]
    c = col if col in d.columns else [x for x in d.columns if x != t][0]
    s = pd.to_numeric(d[c], errors="coerce")
    s.index = pd.to_datetime(d[t].astype("int64") + H, unit="s", utc=True)    # ora de închidere a barei
    return s[~s.index.duplicated()].sort_index()


def incarca(folder: Path) -> dict:
    """Panoul orar pe grilă completă (fără completări: o oră lipsă rămâne NaN și respinge traseele care o traversează)."""
    folder = Path(folder)
    mark, trade, vol, fund = {}, {}, {}, {}
    for f in sorted(folder.glob("PF_*_mark_1h.csv")):
        c = f.name.replace("_mark_1h.csv", "")
        mark[c] = _csv(f, "close")
        ft = folder / f"{c}_trade_1h.csv"
        if ft.exists():
            trade[c] = _csv(ft, "close")
            vol[c] = _csv(ft, "volume")
        ff = folder / f"{c}_funding.csv"
        if ff.exists():
            d = pd.read_csv(ff)
            s = pd.to_numeric(d["relative_funding_rate"], errors="coerce")
            s.index = pd.to_datetime(d["epoch_s"].astype("int64"), unit="s", utc=True)
            fund[c] = s[~s.index.duplicated()].sort_index()
    if COMUN not in mark or len(mark) < 3:
        return {}
    P = pd.DataFrame(mark)
    grila = pd.date_range(P.index.min(), P.index.max(), freq="1h", tz="UTC")
    P = P.reindex(grila)
    P = P.where(P > 0)
    out = {"P": P, "simboluri": list(P.columns)}
    if trade:
        out["T"] = pd.DataFrame(trade).reindex(grila)
        out["V"] = pd.DataFrame(vol).reindex(grila)
    if fund:
        F = pd.DataFrame(fund).reindex(columns=P.columns)
        out["F"] = F.groupby(F.index.floor("1h")).last().reindex(grila)   # rata relativă orară, plătită de LONG când e pozitivă
    return out


def trasaturi(D: dict) -> pd.DataFrame:
    P = D["P"]
    z = np.log(P)
    r1 = z.diff()
    vol = r1.rolling(168, min_periods=120).std().clip(lower=1e-4)
    rb = r1[COMUN]
    beta = r1.rolling(168, min_periods=120).cov(rb).div(rb.rolling(168, min_periods=120).var(), axis=0)
    beta[COMUN] = 1.0
    x = {}
    for k in (1, 6, 24, 72, 168):
        r = z.diff(k)
        x[f"trend{k}"] = r / (math.sqrt(k) * vol)
        x[f"rel{k}"] = r.sub(r.mean(axis=1), axis=0) / (math.sqrt(k) * vol)
        x[f"btc{k}"] = pd.DataFrame({s: x[f"trend{k}"][COMUN] for s in P.columns})
    x["volz"] = np.log(vol).sub(np.log(vol).rolling(720, min_periods=240).mean())
    if "F" in D:
        # [M21] numai ratele publicate STRICT înainte de decizie (cea marcată la T poate apărea după T): aceeași definiție la
        # antrenare și la emiterea prospectivă
        F = D["F"].shift(1) * 1e4
        x["fund1"] = F.ffill(limit=2)
        x["fund24"] = F.rolling(24, min_periods=20).sum()
        x["fundz"] = (x["fund24"] - x["fund24"].rolling(720, min_periods=240).mean()) / x["fund24"].rolling(720, min_periods=240).std()
    if "T" in D:
        x["mark_trade"] = (P - D["T"]) / P * 1e4
        lv = np.log1p(D["V"].clip(lower=0))
        x["volumz"] = (lv - lv.rolling(168, min_periods=120).mean()) / lv.rolling(168, min_periods=120).std()
    x["beta"] = beta
    x["vol"] = vol
    fr = []
    for s in P.columns:
        f = pd.DataFrame({k: v[s] for k, v in x.items()})
        f["sym"] = s
        fr.append(f)
    X = pd.concat(fr).rename_axis("t").reset_index()
    return X


GRUPE = {"pret_vol": [f"{a}{k}" for a in ("trend", "rel", "btc") for k in (1, 6, 24, 72, 168)] + ["volz"],
         "finantare": ["fund1", "fund24", "fundz"], "mark_trade": ["mark_trade", "volumz"]}


def etichete(D: dict, X: pd.DataFrame, h: int) -> pd.DataFrame:
    P = D["P"]
    z = np.log(P)
    r = (z.shift(-h) - z) * 1e4                                         # pb, log
    complet = P.notna().astype(int).rolling(h + 1).sum().shift(-h) == h + 1   # toate barele t..t+h prezente
    m = r[COMUN]
    L = pd.DataFrame({"t": np.repeat(P.index, P.shape[1]), "sym": np.tile(P.columns, len(P))})
    L["r"] = r.to_numpy().ravel()
    L["complet"] = complet.to_numpy().ravel()
    L["m"] = np.repeat(m.to_numpy(), P.shape[1])
    L["m_trecut"] = np.repeat((z[COMUN] - z[COMUN].shift(h)).to_numpy(), P.shape[1])
    if "F" in D:
        Fs = (D["F"] * 1e4).rolling(h, min_periods=h).sum().shift(-h)    # finanțarea plătită de LONG pe (t, t+h]
        L["fin"] = Fs.to_numpy().ravel()
        L["fin_btc"] = np.repeat(Fs[COMUN].to_numpy(), P.shape[1])
    else:                                                                # fără serie de finanțare: raportat ca „fără finanțare”
        L["fin"] = 0.0
        L["fin_btc"] = 0.0
    Y = X.merge(L, on=["t", "sym"], how="inner")
    Y = Y[(Y["t"].dt.hour % h == 0) & Y["complet"]].copy()
    Y["e"] = Y["r"] - Y["beta"] * Y["m"]
    return Y.reset_index(drop=True)


def etichete_context(D: dict, h: int, T_ms: int) -> pd.DataFrame:
    """Contextul cunoscut la decizie (fără viitor): direcția comună trecută m_trecut = log BTC(T) − log BTC(T − h)."""
    z = np.log(D["P"][COMUN])
    T = pd.Timestamp(T_ms, unit="ms", tz="UTC")
    try:
        m = float(z.loc[T] - z.loc[T - pd.Timedelta(hours=h)])
    except KeyError:
        m = float("nan")
    return pd.DataFrame({"sym": list(D["P"].columns), "m_trecut": m})


# ---------------------------------------------------------------- modele (numpy, deterministe)
def _std(A):
    mu = np.nanmean(A, axis=0)
    sd = np.nanstd(A, axis=0)
    sd[~np.isfinite(sd) | (sd < 1e-9)] = 1.0
    mu[~np.isfinite(mu)] = 0.0
    return mu, sd


def logit_fit(A, y, C=0.1, it=25):
    mu, sd = _std(A)
    Z = np.nan_to_num((A - mu) / sd)
    Z = np.c_[np.ones(len(Z)), Z]
    w = np.zeros(Z.shape[1])
    lam = np.full(Z.shape[1], 1.0 / C)
    lam[0] = 0.0
    for _ in range(it):
        p = 1 / (1 + np.exp(-np.clip(Z @ w, -30, 30)))
        g = Z.T @ (p - y) + lam * w
        Hm = (Z * (p * (1 - p))[:, None]).T @ Z + np.diag(lam + 1e-8)
        step = np.linalg.solve(Hm, g)
        w -= step
        if np.abs(step).max() < 1e-7:
            break
    return {"tip": "logit", "mu": mu.tolist(), "sd": sd.tolist(), "w": w.tolist()}


def ridge_fit(A, y, alpha=None):
    mu, sd = _std(A)
    Z = np.nan_to_num((A - mu) / sd)
    ym = float(np.mean(y))
    alpha = alpha if alpha is not None else 0.5 * len(Z)
    w = np.linalg.solve(Z.T @ Z + alpha * np.eye(Z.shape[1]), Z.T @ (y - ym))
    return {"tip": "ridge", "mu": mu.tolist(), "sd": sd.tolist(), "w": [ym] + w.tolist()}


def aplica(mod, A):
    Z = np.nan_to_num((A - np.array(mod["mu"])) / np.array(mod["sd"]))
    v = np.array(mod["w"][0]) + Z @ np.array(mod["w"][1:])
    return 1 / (1 + np.exp(-np.clip(v, -30, 30))) if mod["tip"] == "logit" else v


def _clip(y):
    lo, hi = np.nanpercentile(y, [1, 99])
    return np.clip(y, lo, hi)


def antreneaza(tr: pd.DataFrame, cols: list, h: int = 6) -> dict:
    """Modelele unei variante pe setul de trăsături `cols` (numai rândurile antrenării)."""
    tr = tr.dropna(subset=["r", "e", "m", "vol", "beta"])
    tb = tr[tr["sym"] == COMUN]
    to = tr[tr["sym"] != COMUN]
    M = {"cols": cols, "n_ore": int(tr["t"].nunique()), "h": int(h)}
    M["A_p"] = logit_fit(tb[cols].to_numpy(float), (tb["m"] > 0).to_numpy(float))
    M["A_mu"] = ridge_fit(tb[cols].to_numpy(float), _clip(tb["m"].to_numpy(float)))
    M["B_p"] = logit_fit(to[cols].to_numpy(float), (to["e"] > 0).to_numpy(float))
    M["B_mu"] = ridge_fit(to[cols].to_numpy(float), _clip(to["e"].to_numpy(float)))
    M["C_p"] = logit_fit(tr[cols].to_numpy(float), (tr["r"] > 0).to_numpy(float))
    # magnitudinile condiționate: câștigul mediu dacă sensul e corect și pierderea medie dacă nu, pe latură și pe terțila volatilității
    q = np.nanpercentile(tr["vol"], [33.3, 66.7]).tolist()
    M["vol_q"] = q
    mag = {}
    for tinta in ("r", "e", "m"):
        d = to if tinta == "e" else tr
        b = np.digitize(d["vol"].to_numpy(float), q)
        y = d[tinta].to_numpy(float)
        mag[tinta] = {}
        for k in range(3):
            yy = y[b == k]
            if len(yy) < 20:
                yy = y
            mag[tinta][str(k)] = {"G_long": float(np.mean(yy[yy > 0])) if (yy > 0).any() else 0.0,
                             "L_long": float(-np.mean(yy[yy < 0])) if (yy < 0).any() else 0.0}
    M["mag"] = mag
    M["calib"] = calibreaza_beta_reziduu(tr, cols, h)
    return M


def _mu_beta_reziduu(mA, mB, A, beta, is_b, t):
    """mu_i = beta_i × mu_BTC + mu_reziduu_i (BTC: numai mu_BTC); semnul beta e păstrat, inclusiv beta negativ."""
    ma_row = aplica(mA, A)
    ma = pd.Series(np.where(is_b, ma_row, np.nan)).groupby(np.asarray(t)).transform("max").to_numpy()
    me = np.where(is_b, 0.0, aplica(mB, A))
    return np.nan_to_num(beta) * ma + me


def calibreaza_beta_reziduu(tr: pd.DataFrame, cols: list, h: int, k: int = 4, prior_zile: float = 20.0) -> dict:
    """Distribuția erorilor din predicții cronologice ÎN AFARA antrenării: trecutul se împarte în k blocuri; fiecare bloc (de la al
    doilea) e prezis de modelele antrenate numai pe blocurile anterioare (purjare h). Pe benzi de scor (cvintile mu) × regim
    (terțila volatilității): media zilnică a randamentului realizat, eroarea standard pe ZILE (nu pe rânduri), cu regularizare
    spre banda comună și apoi spre zero când lipsesc zilele."""
    t = np.sort(tr["t"].unique())
    if len(t) < 40:
        return {}
    taieturi = [t[int(len(t) * i / k)] for i in range(1, k)]
    oos = []
    for i, c0 in enumerate(taieturi):
        c1 = taieturi[i + 1] if i + 1 < len(taieturi) else t[-1] + np.timedelta64(1, "h")
        a = tr[tr["t"] + pd.Timedelta(hours=h) < c0]
        b = tr[(tr["t"] >= c0) & (tr["t"] < c1)]
        if a["t"].nunique() < 20 or b.empty:
            continue
        ab, ao = a[a["sym"] == COMUN], a[a["sym"] != COMUN]
        mA = ridge_fit(ab[cols].to_numpy(float), _clip(ab["m"].to_numpy(float)))
        mB = ridge_fit(ao[cols].to_numpy(float), _clip(ao["e"].to_numpy(float)))
        mu = _mu_beta_reziduu(mA, mB, b[cols].to_numpy(float), b["beta"].to_numpy(float), (b["sym"] == COMUN).to_numpy(), b["t"])
        oos.append(pd.DataFrame({"mu": mu, "r": b["r"].to_numpy(float), "vol": b["vol"].to_numpy(float), "zi": b["t"].dt.date.to_numpy()}))
    if not oos:
        return {}
    O = pd.concat(oos, ignore_index=True).dropna()
    if len(O) < 60:
        return {}
    benzi = np.nanpercentile(O["mu"], [20, 40, 60, 80]).tolist()
    vq = np.nanpercentile(O["vol"], [33.3, 66.7]).tolist()
    O["b"] = np.digitize(O["mu"], benzi)
    O["g"] = np.digitize(O["vol"], vq)

    def stat(d):
        z = d.groupby("zi")["r"].mean()
        n = len(z)
        m = float(z.mean()) if n else 0.0
        se = float(z.std(ddof=1) / math.sqrt(n)) if n > 1 else float("inf")
        return m, se, n
    celule = {}
    for b in range(5):
        mb, seb, nb = stat(O[O["b"] == b])
        wb = nb / (nb + prior_zile)
        mb_r = wb * mb                                                   # banda comună, regularizată spre zero
        seb_r = seb if math.isfinite(seb) else 1e4
        for g in range(3):
            mc, sec, nc = stat(O[(O["b"] == b) & (O["g"] == g)])
            w = nc / (nc + prior_zile)
            m = w * mc + (1 - w) * mb_r
            se = math.sqrt((w * (sec if math.isfinite(sec) else 1e4)) ** 2 + ((1 - w) * seb_r) ** 2)
            celule[f"{b}_{g}"] = {"medie_pb": round(m, 3), "se_pb": round(se, 3), "zile": int(nc)}
    return {"benzi": benzi, "vol_q": vq, "celule": celule, "n_oos": int(len(O)), "zile_oos": int(O["zi"].nunique())}


def _pnl(Y, sens, var, cost):
    """Netul în pb pe poziție, la cotația deciziei (mark), cu costul fix pe ambele laturi și finanțarea efectivă.
    Sensul poate fi fracționar (coșul cu aceeași expunere netă): costul e proporțional cu |pondere|."""
    s = np.asarray(sens, float)
    if var == "B":
        brut = s * Y["e"].to_numpy(float)
        c = cost * (1 + np.abs(Y["beta"].to_numpy(float)))
        fin = s * (Y["fin"].to_numpy(float) - Y["beta"].to_numpy(float) * Y["fin_btc"].to_numpy(float))
    else:
        brut = s * Y["r"].to_numpy(float)
        c = np.full(len(Y), cost)
        fin = s * Y["fin"].to_numpy(float)
    fin = np.where(np.isfinite(fin), fin, np.nan)
    return np.where(s == 0, 0.0, brut - np.abs(s) * c - fin)


STRATEGII = ("A_mereu", "B_mereu", "C_mereu", "T_mereu", "A_economic", "B_economic", "total_logit_economic", "C_beta_reziduu")
# [M21] „C_economic” din M20 era de fapt logitul pe randamentul total + magnitudini (nu descompunerea piață/reziduu)
ALIAS = {"C_economic": "total_logit_economic"}
VARIANTA_PNL = {k: ("B" if k.startswith("B_") else "C") for k in STRATEGII}


def decide(M, Y: pd.DataFrame, detalii: bool = False):
    """Sensurile pe strategii pentru rândurile Y (aceleași trăsături ca la antrenare). Cu detalii=True întoarce și probabilitatea,
    valorile anticipate pe ambele laturi și costul folosit (pentru registrul prospectiv)."""
    cols = M["cols"]
    A = Y[cols].to_numpy(float)
    beta = np.nan_to_num(Y["beta"].to_numpy(float))
    is_b = (Y["sym"] == COMUN).to_numpy()
    tt = Y["t"].to_numpy()
    # A: probabilitatea pieței din rândul BTC al aceleiași ore, aplicată tuturor activelor
    pa_row = aplica(M["A_p"], A)
    pa = pd.Series(np.where(is_b, pa_row, np.nan)).groupby(tt).transform("max").to_numpy()
    pb = aplica(M["B_p"], A)
    pc = aplica(M["C_p"], A)
    mu = _mu_beta_reziduu(M["A_mu"], M["B_mu"], A, beta, is_b, tt)
    out = {"A_mereu": np.where(np.isfinite(pa), np.where(pa >= .5, 1, -1), 0),
           "B_mereu": np.where(is_b, 0, np.where(pb >= .5, 1, -1)),
           "C_mereu": np.nan_to_num(np.sign(np.nan_to_num(mu))).astype(int),   # semnul β·mu_BTC + mu_reziduu
           "T_mereu": np.where(pc >= .5, 1, -1)}      # reperul auditului: logit pe semnul randamentului total, toate activele
    det = {}
    b = np.digitize(Y["vol"].to_numpy(float), M["vol_q"])
    n_eff = max(30, M["n_ore"])
    fl = np.nan_to_num(Y["fund24"].to_numpy(float)) if "fund24" in Y else np.zeros(len(Y))
    fb = np.nan_to_num(Y["fund24"].where(Y["sym"] == COMUN).groupby(Y["t"]).transform("max").to_numpy(float)) if "fund24" in Y else np.zeros(len(Y))
    h = int(Y.attrs.get("h", M.get("h", 6)))
    fin_ant = fl * h / 24.0                                            # finanțarea anticipată din ultimele 24 h (cunoscută la decizie)
    fin_ant_b = (fl - beta * fb) * h / 24.0
    for var, p, tinta, cost, fa in (("A", pa, "m", np.full(len(Y), COST_PB), fin_ant), ("B", pb, "e", COST_PB * (1 + np.abs(beta)), fin_ant_b),
                                    ("C", pc, "r", np.full(len(Y), COST_PB), fin_ant)):
        p = np.nan_to_num(p, nan=.5)
        se = np.sqrt(p * (1 - p) / n_eff)                                # aproximația M20, păstrată neschimbată pentru comparație
        pl, ps = p - se, (1 - p) - se
        G = np.array([M["mag"][tinta][str(int(k))]["G_long"] for k in b])
        L = np.array([M["mag"][tinta][str(int(k))]["L_long"] for k in b])
        if var == "A":
            G, L = np.abs(beta) * G, np.abs(beta) * L                   # mișcarea activului ≈ β × mișcarea pieței
        v_long = pl * G - (1 - pl) * L - cost - fa
        v_short = ps * L - (1 - ps) * G - cost + fa
        s = np.where((v_long > 0) & (v_long >= v_short), 1, np.where(v_short > 0, -1, 0))
        if var == "B":
            s = np.where(is_b, 0, s)
        nume = "total_logit_economic" if var == "C" else f"{var}_economic"
        out[nume] = s
        det[nume] = {"p": p, "v_long": v_long, "v_short": v_short, "cost": cost}
    # [M21] C_beta_reziduu: estimarea continuă + incertitudinea calibrată din predicții cronologice în afara antrenării
    cal = M.get("calib") or {}
    if cal.get("celule"):
        bb = np.digitize(mu, cal["benzi"])
        gg = np.digitize(Y["vol"].to_numpy(float), cal["vol_q"])
        m = np.array([cal["celule"][f"{x}_{y}"]["medie_pb"] for x, y in zip(bb, gg)])
        sd = np.array([cal["celule"][f"{x}_{y}"]["se_pb"] for x, y in zip(bb, gg)])
        z = 1.645
        v_long = (m - z * sd) - COST_PB - fin_ant                       # limita conservatoare a câștigului LONG după cost și finanțare
        v_short = (-m - z * sd) - COST_PB + fin_ant
        s = np.where((v_long > 0) & (v_long >= v_short), 1, np.where(v_short > 0, -1, 0))
        out["C_beta_reziduu"] = s
        det["C_beta_reziduu"] = {"p": None, "mu": mu, "medie_celula": m, "se_celula": sd, "v_long": v_long, "v_short": v_short,
                                 "cost": np.full(len(Y), COST_PB)}
    else:
        out["C_beta_reziduu"] = np.zeros(len(Y), int)                   # informație insuficientă → abținere
        det["C_beta_reziduu"] = {"p": None, "v_long": np.full(len(Y), np.nan), "v_short": np.full(len(Y), np.nan), "cost": np.full(len(Y), COST_PB)}
    return (out, det) if detalii else out


# ---------------------------------------------------------------- statistici
def _bootstrap_ic(z: np.ndarray, seed=20, bloc=7, n=2000):
    z = np.asarray(z, float)
    if z.size < 3:
        return [None, None]
    rng = np.random.default_rng(seed)
    k = int(math.ceil(z.size / bloc))
    st = rng.integers(0, z.size, size=(n, k))
    idx = ((st[:, :, None] + np.arange(bloc)) % z.size).reshape(n, -1)[:, : z.size]
    m = z[idx].mean(axis=1)
    return [round(float(np.percentile(m, 2.5)), 2), round(float(np.percentile(m, 97.5)), 2)]


def _p_unilateral(z: np.ndarray, seed=21, bloc=7, n=2000) -> float:
    z = np.asarray(z, float)
    if z.size < 3:
        return 1.0
    obs = z.mean()
    z0 = z - obs
    rng = np.random.default_rng(seed)
    k = int(math.ceil(z.size / bloc))
    st = rng.integers(0, z.size, size=(n, k))
    idx = ((st[:, :, None] + np.arange(bloc)) % z.size).reshape(n, -1)[:, : z.size]
    return round(float((z0[idx].mean(axis=1) >= obs).mean()), 4)


def holm(p: dict, alfa=0.05) -> dict:
    k = sorted(p, key=lambda x: p[x])
    out, stop = {}, False
    for i, c in enumerate(k):
        ok = (not stop) and p[c] <= alfa / (len(k) - i)
        stop = stop or not ok
        out[c] = ok
    return out


def metrici(Y: pd.DataFrame, net: np.ndarray, net50: np.ndarray, sens: np.ndarray) -> dict:
    ok = np.isfinite(net)
    poz = ok & (sens != 0)
    d = pd.DataFrame({"zi": Y["t"].dt.date.to_numpy(), "net": np.where(ok, net, np.nan), "net50": np.where(ok, net50, np.nan),
                      "poz": poz, "sym": Y["sym"].to_numpy()})
    if poz.sum() == 0:
        return {"pozitii": 0, "abtineri": int((ok & (sens == 0)).sum()), "lipsa_date": int((~ok).sum())}
    # pe zi: media pe decizie (o abținere contează 0 — capital nefolosit), ca diferențele pereche să fie pe aceleași observații
    zi = d[ok].groupby("zi").agg(net=("net", "mean"), net50=("net50", "mean"))
    P = d[poz]
    tot = P.groupby("zi")["net"].sum()
    conc = float(tot.abs().nlargest(3).sum() / tot.abs().sum()) if tot.abs().sum() > 0 else None
    return {"pozitii": int(poz.sum()), "abtineri": int((ok & (sens == 0)).sum()), "lipsa_date": int((~ok).sum()), "zile": int(len(zi)),
            "zile_cu_pozitii": int(P["zi"].nunique()),
            "long_pct": round(float((sens[poz] > 0).mean() * 100), 1), "sens_corect_pct": round(float((P["net"] + COST_PB > 0).mean() * 100), 1),
            "net_mediu_pb": round(float(P["net"].mean()), 2), "net_median_pb": round(float(P["net"].median()), 2),
            "p5_pb": round(float(P["net"].quantile(.05)), 2), "net_mediu_cost50_pb": round(float(P["net50"].mean()), 2),
            "pe_decizie_zilnic_pb": round(float(zi["net"].mean()), 3), "ic95_pe_decizie_pb": _bootstrap_ic(zi["net"].to_numpy()),
            "ic95_cost50_pb": _bootstrap_ic(zi["net50"].to_numpy()), "p_cost50": _p_unilateral(zi["net50"].to_numpy()),
            "concentrare_top3_zile": round(conc, 3) if conc is not None else None,
            "pe_simbol_pb": {k: round(float(v), 2) for k, v in P.groupby("sym")["net"].mean().items()}, "_zi": zi["net"]}


def _permuta(sens: np.ndarray, grup: np.ndarray, rng) -> np.ndarray:
    """O permutare aleatoare a sensurilor ÎN INTERIORUL fiecărui grup (aceleași numere LONG/SHORT/abțineri pe grup)."""
    ordine = np.argsort(grup, kind="stable")
    perm = np.lexsort((rng.random(len(sens)), grup))
    out = np.empty_like(sens)
    out[perm] = sens[ordine]
    return out


def grupuri_risc(Y: pd.DataFrame) -> np.ndarray:
    """La fiecare moment, activele împărțite în 3 grupuri apropiate după volatilitate și beta (ranguri în secțiune)."""
    t = Y["t"].to_numpy()
    rv = Y.groupby("t")["vol"].rank(method="first").to_numpy()
    rb = Y.groupby("t")["beta"].rank(method="first").to_numpy()
    sc = pd.Series(rv + rb).groupby(t).rank(method="first").to_numpy()
    n = Y.groupby("t")["sym"].transform("size").to_numpy()
    g = np.minimum(2, ((sc - 1) * 3 // np.maximum(n, 1)).astype(int))
    codes = pd.factorize(t)[0]
    return codes * 3 + g


def martori(Y: pd.DataFrame, sens: np.ndarray, var: str = "C", seed=7, trageri: int = 200) -> dict:
    """Martorii pe aceleași decizii, cu același cost și aceeași finanțare.
    - descriptivi (nu strategii de adoptat): numerar, LONG permanent, SHORT permanent, direcția comună trecută;
    - coș cu aceeași expunere netă la fiecare moment (aceeași sincronizare, fără selecție de active);
    - expunere constantă (media expunerii nete, la fiecare moment): reperul sincronizării;
    - selecție condiționată: aceleași numere exacte LONG/SHORT/abțineri la fiecare moment, permutate între active, și varianta
      permutată numai în grupuri apropiate de volatilitate și beta."""
    s = np.asarray(sens, float)
    t = Y["t"].to_numpy()
    o = {"numerar": np.zeros(len(Y))}
    one = np.ones(len(Y))
    o["long"] = _pnl(Y, one, var, COST_PB)
    o["short"] = _pnl(Y, -one, var, COST_PB)
    o["directie_comuna"] = _pnl(Y, np.where(Y["m_trecut"].to_numpy(float) >= 0, 1, -1), var, COST_PB)
    w = pd.Series(s).groupby(t).transform("mean").to_numpy()
    o["cos_expunere_neta"] = _pnl(Y, w, var, COST_PB)
    o["expunere_constanta"] = _pnl(Y, np.full(len(Y), float(np.mean(s)) if len(s) else 0.0), var, COST_PB)
    rng = np.random.default_rng(seed)
    gm = pd.factorize(t)[0]
    gr = grupuri_risc(Y)
    tm = [_pnl(Y, _permuta(s, gm, rng), var, COST_PB) for _ in range(trageri)]
    tg = [_pnl(Y, _permuta(s, gr, rng), var, COST_PB) for _ in range(trageri)]
    o["selectie_moment"] = np.mean(tm, axis=0)
    o["selectie_grup_risc"] = np.mean(tg, axis=0)
    o["_trageri_selectie"] = tg
    return o


DESCRIPTIVI = ("long", "short", "directie_comuna")


def _zilnic(Y, v):
    d = pd.DataFrame({"zi": Y["t"].dt.date.to_numpy(), "v": v})
    return d.dropna().groupby("zi")["v"].mean()


def compara(Y, net, zm: dict) -> dict:
    """Diferențe zilnice PERECHE strategie − martor pe aceeași populație (zilele cu ambele valori), media, intervalul 95% și p."""
    a = _zilnic(Y, np.where(np.isfinite(net), net, np.nan))
    out = {}
    for k, v in zm.items():
        if k.startswith("_"):
            continue
        b = _zilnic(Y, v)
        j = a.index.intersection(b.index)
        dd = (a[j] - b[j]).to_numpy()
        out[k] = {"dif_pb": round(float(dd.mean()), 3) if len(dd) else None, "ic95": _bootstrap_ic(dd), "zile": int(len(dd)),
                  "p": _p_unilateral(dd), "descriptiv": k in DESCRIPTIVI}
    tg = zm.get("_trageri_selectie")
    if tg is not None:
        ma = float(np.nanmean(np.where(np.isfinite(net), net, np.nan)))
        out["selectie_grup_risc"]["procent_trageri_batute"] = round(float(np.mean([ma > np.nanmean(x) for x in tg]) * 100), 1)
    # sincronizarea: coșul cu aceeași expunere netă față de expunerea constantă (fără selecție de active)
    c1, c0 = _zilnic(Y, zm["cos_expunere_neta"]), _zilnic(Y, zm["expunere_constanta"])
    j = c1.index.intersection(c0.index)
    dd = (c1[j] - c0[j]).to_numpy()
    out["sincronizare"] = {"dif_pb": round(float(dd.mean()), 3) if len(dd) else None, "ic95": _bootstrap_ic(dd), "zile": int(len(dd)),
                            "p": _p_unilateral(dd)}
    # risc comparabil: aceeași scalare cunoscută la decizie (1 / volatilitatea de 168 h), strategia față de coșul cu aceeași expunere
    sc = (np.nanmedian(Y["vol"]) / Y["vol"]).to_numpy(float)
    r1, r0 = _zilnic(Y, np.where(np.isfinite(net), net * sc, np.nan)), _zilnic(Y, zm["cos_expunere_neta"] * sc)
    j = r1.index.intersection(r0.index)
    dd = (r1[j] - r0[j]).to_numpy()
    out["risc_comparabil"] = {"dif_pb": round(float(dd.mean()), 3) if len(dd) else None, "ic95": _bootstrap_ic(dd), "zile": int(len(dd)),
                               "p": _p_unilateral(dd)}
    return out


# ---------------------------------------------------------------- studiul 1
def _walk_forward(Y: pd.DataFrame, cols: list, h: int, start: pd.Timestamp, pas_zile=7) -> dict:
    """Reantrenare săptămânală pe tot trecutul matur (eticheta t + h < începutul blocului), predicții pe blocul următor."""
    rez = {k: np.zeros(len(Y), int) for k in STRATEGII}
    test = np.zeros(len(Y), bool)
    t = start
    tmax = Y["t"].max()
    while t <= tmax:
        t1 = t + pd.Timedelta(days=pas_zile)
        tr = Y[Y["t"] + pd.Timedelta(hours=h) < t].dropna(subset=["r", "e", "m"])
        ix = np.where((Y["t"] >= t) & (Y["t"] < t1))[0]
        if len(tr) > 200 and len(ix):
            M = antreneaza(tr, cols, h)
            Yb = Y.iloc[ix]
            Yb.attrs["h"] = h
            d = decide(M, Yb)
            for k in rez:
                rez[k][ix] = d[k]
            test[ix] = True
        t = t1
    return {"sens": rez, "test": test}


def evalueaza(Y: pd.DataFrame, sens: dict, masca: np.ndarray, trageri: int = 200, martori_activi: bool = True) -> dict:
    out = {}
    for k, s in sens.items():
        var = VARIANTA_PNL.get(k, "C")
        mk = masca & ((Y["sym"] != COMUN).to_numpy() if var == "B" else True)   # B nu are reziduu pe BTC: rândurile lui nu contează
        Yt = Y[mk].reset_index(drop=True)
        s = np.asarray(s)[mk]
        net = _pnl(Yt, s, var, COST_PB)
        net50 = _pnl(Yt, s, var, COST_PB * STRES)
        m = metrici(Yt, net, net50, s)
        m.pop("_zi", None)
        if m.get("pozitii") and martori_activi:
            zm = martori(Yt, s, var, trageri=trageri)
            m["fata_de_martori"] = compara(Yt, net, zm)
        out[k] = m
    Yt = Y[masca].reset_index(drop=True)
    one = np.ones(len(Yt))
    out["martori_descriptivi"] = out["_martori"] = {"numerar": {"net_mediu_pb": 0.0}, "long": {"net_mediu_pb": round(float(np.nanmean(_pnl(Yt, one, "C", COST_PB))), 2)},
                       "short": {"net_mediu_pb": round(float(np.nanmean(_pnl(Yt, -one, "C", COST_PB))), 2)},
                       "directie_comuna": {"net_mediu_pb": round(float(np.nanmean(_pnl(Yt, np.where(Yt["m_trecut"].to_numpy(float) >= 0, 1, -1), "C", COST_PB))), 2)}}
    return out


def studiu_piata(D: dict, h: int, test_de_la: str = TEST_DE_LA) -> dict:
    X = trasaturi(D)
    Y = etichete(D, X, h)
    if Y.empty:
        return {"stare": "date insuficiente"}
    disp = [g for g in SURSE if all(c in Y.columns for c in GRUPE[g])]
    start = pd.Timestamp(test_de_la, tz="UTC")
    if Y["t"].max() - start < pd.Timedelta(days=30):                    # istoric scurt: a doua jumătate devine test
        start = (Y["t"].min() + (Y["t"].max() - Y["t"].min()) / 2).floor("D")
    o = {"finantare_inclusa": "F" in D, "orizont_h": h, "decizii": int(Y["t"].nunique()), "randuri": int(len(Y)), "surse_disponibile": disp,
         "perioada": [str(Y["t"].min())[:16], str(Y["t"].max())[:16]], "eticheta": "exploratoriu (reluare walk-forward)"}
    # sursele adăugate pe rând
    pas, cols, prev = [], [], None
    for g in disp:
        cols = cols + GRUPE[g]
        wf = _walk_forward(Y, cols, h, start)
        ev = evalueaza(Y, wf["sens"], wf["test"], martori_activi=(g == disp[-1]))
        rez = {k: {kk: v[kk] for kk in ("pozitii", "net_mediu_pb", "pe_decizie_zilnic_pb", "ic95_pe_decizie_pb", "net_mediu_cost50_pb")
                   if kk in v} for k, v in ev.items() if not k.startswith("_") and k != "martori_descriptivi"}
        inc = None
        if prev is not None:
            inc = {k: round(ev[k].get("pe_decizie_zilnic_pb", 0) - prev[k].get("pe_decizie_zilnic_pb", 0), 3) for k in rez}
        pas.append({"adaugat": g, "variante": rez, "increment_pe_decizie_pb": inc})
        prev = ev
        if g == disp[-1]:
            o["complet"] = ev
            msk = wf["test"]
            o["episoade"] = _episoade(Y[msk].reset_index(drop=True), {k: np.asarray(v)[msk] for k, v in wf["sens"].items()}, h)
    o["surse_pe_rand"] = pas
    # versiunea fără fiecare sursă (din setul complet)
    fara = {}
    if len(disp) > 1:
        for g in disp:
            c2 = [c for g2 in disp if g2 != g for c in GRUPE[g2]]
            wf = _walk_forward(Y, c2, h, start)
            ev = evalueaza(Y, wf["sens"], wf["test"], martori_activi=False)
            fara[g] = {k: round(o["complet"][k].get("pe_decizie_zilnic_pb", 0) - ev[k].get("pe_decizie_zilnic_pb", 0), 3)
                       for k in ev if not k.startswith("_") and k != "martori_descriptivi"}
    o["contributia_fiecarei_surse_pb"] = fara
    return o


def _episoade(Y: pd.DataFrame, sens: dict, h: int, n: int = 200) -> list:
    """Episoadele pentru panou: cât a venit din piață (β·m), cât din activ (reziduu), cât a adăugat AI-ul față de direcția comună."""
    if Y.empty:
        return []
    sc = np.asarray(sens["total_logit_economic"])
    sm = np.asarray(sens["C_mereu"])
    sd = np.where(Y["m_trecut"].to_numpy(float) >= 0, 1, -1)
    E = pd.DataFrame({"t": Y["t"].astype(str).str[:16], "simbol": Y["sym"].str.replace("PF_", "").str.replace("USD", ""), "h": h,
                      "beta": Y["beta"].round(2), "total_pb": Y["r"].round(1), "piata_pb": (Y["beta"] * Y["m"]).round(1),
                      "activ_pb": Y["e"].round(1), "sens_ai": sm, "net_ai_pb": np.round(_pnl(Y, sm, "C", COST_PB), 1),
                      "sens_economic": sc, "net_economic_pb": np.round(_pnl(Y, sc, "C", COST_PB), 1),
                      "net_directie_comuna_pb": np.round(_pnl(Y, sd, "C", COST_PB), 1)})
    E["ai_adaugat_pb"] = (E["net_ai_pb"] - E["net_directie_comuna_pb"]).round(1)
    E = E.tail(n).iloc[::-1]
    return E.astype(object).where(E.notna(), None).to_dict("records")


# ---------------------------------------------------------------- studiul 2 — vocile Wall TAI
def studiu_voci(con, h: int = 6, test_de_la: str = TEST_DE_LA) -> dict:
    def _t(n):
        return con.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (n,)).fetchone() is not None
    if not (_t("lab_scenarii") and _t("lab_scenarii_decizie")):
        return {"stare": "fotografia deciziilor lipsește"}
    S = pd.read_sql("SELECT ts, symbol, net_long_pb, net_short_pb FROM lab_scenarii WHERE h = ? AND net_long_pb IS NOT NULL "
                    "AND net_short_pb IS NOT NULL", con, params=(int(h),))
    if S.empty:
        return {"stare": f"nicio țintă la {h} h"}
    cols_d = [c for c in VOCI_LAB if c != "kronos"]
    Dd = pd.read_sql("SELECT ts, symbol, " + ", ".join(cols_d) + " FROM lab_scenarii_decizie", con)
    X = S.merge(Dd, on=["ts", "symbol"], how="inner")
    if _t("lab_scenarii_kronos"):
        K = pd.read_sql("SELECT ts, symbol, kronos FROM lab_scenarii_kronos", con)
        X = X.merge(K, on=["ts", "symbol"], how="left")
    else:
        X["kronos"] = np.nan
    X["inchidere"] = X["ts"] + 3_600_000
    X = X[X["inchidere"] + h * 3_600_000 <= int(time.time() * 1000)]
    X["t"] = pd.to_datetime(X["inchidere"], unit="ms", utc=True)
    X = X.sort_values(["t", "symbol"]).reset_index(drop=True)
    if len(X) < 500:
        return {"stare": f"prea puține decizii mature ({len(X)})"}
    # voci aproape identice: un singur vot
    voci, dup = [], {}
    for v in VOCI_LAB:
        if X[v].notna().sum() < 100 or X[v].nunique() < 3:
            dup[v] = "lipsă sau constantă"
            continue
        gem = next((u for u in voci if abs(X[[v, u]].corr().iloc[0, 1]) > .95), None)
        if gem:
            dup[v] = f"aproape identică cu {gem} (un singur vot)"
            continue
        voci.append(v)
    start = pd.Timestamp(test_de_la, tz="UTC")
    if X["t"].max() - start < pd.Timedelta(days=14):
        start = X["t"].min() + (X["t"].max() - X["t"].min()) / 2
    zile = X["t"].dt.date

    def wf(vs):
        sens = np.zeros(len(X), int)
        test = np.zeros(len(X), bool)
        t = start
        while t <= X["t"].max():
            t1 = t + pd.Timedelta(days=7)
            tr = X[(X["t"] + pd.Timedelta(hours=h) < t) & (X["t"] >= t - pd.Timedelta(days=90))]   # fereastră de 90 de zile
            if len(tr) > 150_000:
                tr = tr.sample(150_000, random_state=20)
            ix = np.where((X["t"] >= t) & (X["t"] < t1))[0]
            if len(tr) > 200 and len(ix):
                y = (tr["net_long_pb"] > tr["net_short_pb"]).to_numpy(float)
                if vs:
                    med = tr[vs].median()
                    def A(d):
                        return np.c_[d[vs].fillna(med).to_numpy(float), d[vs].isna().to_numpy(float)]
                    m = logit_fit(A(tr), y)
                    p = aplica(m, A(X.iloc[ix]))
                else:
                    p = np.full(len(ix), y.mean())
                Gl = tr["net_long_pb"]
                Gs = tr["net_short_pb"]
                # ținta e deja netă: valoarea anticipată a fiecărei laturi, fără a scădea costul a doua oară
                gl_w, gl_l = Gl[Gl > 0].mean(), Gl[Gl <= 0].mean()
                gs_w, gs_l = Gs[Gs > 0].mean(), Gs[Gs <= 0].mean()
                vl = p * gl_w + (1 - p) * gl_l
                vs_ = (1 - p) * gs_w + p * gs_l
                sens[ix] = np.where(p >= .5, 1, -1)
                test[ix] = True
                X.loc[X.index[ix], "_vl"] = vl
                X.loc[X.index[ix], "_vs"] = vs_
            t = t1
        net = np.where(sens > 0, X["net_long_pb"], X["net_short_pb"])
        zi = pd.Series(net[test]).groupby(zile[test].to_numpy()).mean()
        return {"net": net, "test": test, "zi": zi}

    baza = wf([])
    pas, cur, prev = [], [], baza
    for v in voci:
        cur = cur + [v]
        r = wf(cur)
        j = r["zi"].index.intersection(prev["zi"].index)
        dd = (r["zi"][j] - prev["zi"][j]).to_numpy()
        pas.append({"voce": v, "net_mediu_pb": round(float(r["net"][r["test"]].mean()), 2), "increment_pb": round(float(dd.mean()), 3) if len(dd) else None,
                    "ic95": _bootstrap_ic(dd), "p": _p_unilateral(dd)})
        prev = r
    full = prev
    fara = []
    for v in voci:
        r = wf([u for u in voci if u != v])
        j = full["zi"].index.intersection(r["zi"].index)
        dd = (full["zi"][j] - r["zi"][j]).to_numpy()
        fara.append({"voce": v, "contributie_pb": round(float(dd.mean()), 3) if len(dd) else None, "ic95": _bootstrap_ic(dd), "p": _p_unilateral(dd)})
    ok = holm({x["voce"]: x["p"] for x in fara}) if fara else {}
    for x in fara:
        x["trece_holm"] = bool(ok.get(x["voce"]))
        x["stare"] = "păstrată" if x["trece_holm"] else ("eliminată" if x["ic95"][1] is not None and x["ic95"][1] < 0 else "în probă")
    return {"orizont_h": h, "decizii": int(len(X)), "zile_test": int(len(full["zi"])), "eticheta": "exploratoriu (reluare walk-forward)",
            "fara_voci_pb": round(float(baza["net"][baza["test"]].mean()), 2), "toate_vocile_pb": round(float(full["net"][full["test"]].mean()), 2),
            "voci_adaugate_pe_rand": pas, "fara_fiecare_voce": fara, "voci_excluse": dup}


# ---------------------------------------------------------------- înghețare, validare viitoare, selecție
def antreneaza_inghetat(D: dict, acum: pd.Timestamp) -> dict:
    """Modelele antrenate numai pe etichete maturizate STRICT înainte de momentul exact `acum` (fără rotunjire la oră)."""
    X = trasaturi(D)
    mod = {"versiune": VERSIUNE, "sha_cod": sha_cod(), "inghetat_la": acum.isoformat(), "inghetat_la_ms": int(acum.value // 1_000_000),
           "orizonturi": {}}
    for h in ORIZONTURI:
        Y = etichete(D, X, h)
        disp = [g for g in SURSE if all(c in Y.columns for c in GRUPE[g])]
        cols = [c for g in disp for c in GRUPE[g]]
        tr = Y[Y["t"] + pd.Timedelta(hours=h) < acum]
        mod["orizonturi"][str(h)] = antreneaza(tr, cols, h)
    raw = json.dumps(mod["orizonturi"], sort_keys=True).encode()
    mod["sha_model"] = hashlib.sha256(raw).hexdigest()[:12]
    return mod


def ingheata(D: dict, folder_rez: Path, acum: pd.Timestamp) -> dict:
    """[M20, păstrat ca reper exploratoriu] Înghețarea studiului zilnic. [M21] ora exactă e păstrată (nu se mai rotunjește la oră)."""
    f = Path(folder_rez) / "m20_model_inghetat.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    mod = antreneaza_inghetat(D, pd.Timestamp(acum))
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(mod), encoding="utf-8")
    return mod


def reluare_dupa_inghetare(D: dict, mod: dict) -> dict:
    """[M21] RELUARE recalculată cu modelul înghețat pe deciziile de după înghețare — EXPLORATORIE. Nu dovedește ce semnal a fost
    emis la ora respectivă (datele și codul se pot schimba retroactiv); validarea prospectivă vine numai din registrul M21.
    `m20_umbra.csv` rămâne ca arhivă exploratorie și nu mai e completat."""
    X = trasaturi(D)
    t0 = pd.Timestamp(mod["inghetat_la"])
    out = {}
    for h in ORIZONTURI:
        M = mod["orizonturi"][str(h)]
        Y = etichete(D, X, h)
        Y = Y[Y["t"] > t0].reset_index(drop=True)                       # strict după înghețare
        if Y.empty:
            out[str(h)] = {"stare": "nicio decizie maturizată după înghețare", "eticheta": "reluare recalculată (exploratorie)"}
            continue
        Y.attrs["h"] = h
        d = decide(M, Y)
        ev = evalueaza(Y, d, np.ones(len(Y), bool))
        out[str(h)] = {"zile": int(Y["t"].dt.date.nunique()), "eticheta": "reluare recalculată (exploratorie, NU validare prospectivă)", **ev,
                       "episoade": _episoade(Y, d, h)}
    return out


ETICHETE = ("profit pozitiv", "avantaj de sincronizare", "avantaj de selecție", "superior la risc comparabil")


def zile_independente(m: dict) -> int:
    """Zile cu cel puțin o poziție: un orizont de 24 h cu șase poziții corelate valorează o singură zi de dovezi."""
    return int(m.get("zile_cu_pozitii", m.get("zile", 0)) or 0)


def stari(expl: dict, prosp: dict) -> dict:
    """[M21] Etichete separate pe configurație (strategie × orizont), nu o singură „candidată”:
    - profit pozitiv: netul zilnic la cost +50% > 0 (Holm pe familie);
    - avantaj de sincronizare: coșul cu aceeași expunere netă bate expunerea constantă (Holm);
    - avantaj de selecție: strategia bate martorul cu aceleași numere LONG/SHORT/abțineri permutate în grupuri de risc (Holm);
    - superior la risc comparabil: cu scalare cunoscută la decizie (1/vol 168 h), strategia bate coșul cu aceeași expunere (Holm);
    - insuficient: sub 90 de zile independente sau 620 de poziții prospective.
    Un martor (inclusiv LONG/SHORT descriptivi) cu diferența pereche sigur negativă blochează orice candidatură.
    Candidată = prospectiv suficient + profit + (selecție sau sincronizare) + nicio inferioritate. Fără promovare automată."""
    st = {}
    fam = {e: {} for e in ETICHETE}
    for h in ORIZONTURI:
        e = (expl.get(str(h)) or {}).get("complet") or {}
        v = (prosp or {}).get(str(h)) or {}
        for k in sorted(set(e) | set(v)):
            if k.startswith("_") or k == "martori_descriptivi" or not isinstance(e.get(k, v.get(k)), dict):
                continue
            cfg = f"{k}_{h}h"
            me, mv = e.get(k) or {}, v.get(k) or {}
            ic = me.get("ic95_cost50_pb") or [None, None]
            icv = mv.get("ic95_cost50_pb") or [None, None]
            suf = (mv.get("zile", 0) >= ZILE_CANDIDAT and mv.get("pozitii", 0) >= POZITII_CANDIDAT
                   and zile_independente(mv) >= ZILE_CANDIDAT)
            fd = mv.get("fata_de_martori") or {}
            inferior = sorted(n for n, x in fd.items() if n not in ("numerar", "sincronizare", "risc_comparabil", "expunere_constanta")
                              and (x.get("ic95") or [None, None])[1] is not None and x["ic95"][1] < 0)
            st[cfg] = {"baza": "prospectiv" if mv else "exploratoriu", "suficient": bool(suf), "inferior_fata_de": inferior, "etichete": []}
            if (icv[1] is not None and icv[1] < 0) or (ic[1] is not None and ic[1] < 0):
                st[cfg]["stare"] = "eliminată (intervalul la cost +50% sub zero)"
                continue
            if suf:
                fam["profit pozitiv"][cfg] = mv.get("p_cost50", 1.0)
                fam["avantaj de sincronizare"][cfg] = (fd.get("sincronizare") or {}).get("p", 1.0)
                fam["avantaj de selecție"][cfg] = (fd.get("selectie_grup_risc") or {}).get("p", 1.0)
                fam["superior la risc comparabil"][cfg] = (fd.get("risc_comparabil") or {}).get("p", 1.0)
            st[cfg]["stare"] = "în probă"
    trec = {e: holm(p) if p else {} for e, p in fam.items()}
    for cfg, x in st.items():
        if x["stare"].startswith("eliminat"):
            continue
        if not x["suficient"]:
            x["etichete"] = ["insuficient"]
            continue
        x["etichete"] = [e for e in ETICHETE if trec[e].get(cfg)] or ["insuficient"]
        if ("profit pozitiv" in x["etichete"] and ({"avantaj de selecție", "avantaj de sincronizare"} & set(x["etichete"]))
                and not x["inferior_fata_de"]):
            x["stare"] = "candidată (fără promovare automată)"
    return st


def _curat(o):
    if isinstance(o, dict):
        return {str(k): _curat(v) for k, v in o.items() if not str(k).startswith("_")}
    if isinstance(o, (list, tuple)):
        return [_curat(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, float) and not math.isfinite(o):
        return None
    return o


def ruleaza(folder_kraken: Path, folder_rez: Path, cale_db=None, acum=None) -> dict:
    t_start = time.time()
    acum = pd.Timestamp(acum, tz="UTC") if acum is not None else pd.Timestamp.now(tz="UTC")
    folder_rez = Path(folder_rez)
    D = incarca(folder_kraken)
    o = {"versiune": VERSIUNE, "sha_cod": sha_cod(), "rulat": str(acum)[:16]}
    if not D:
        o["stare"] = "datele Kraken lipsesc (colectorul nu a rulat)"
    else:
        o["ultima_ora_completa"] = str(D["P"].dropna(how="any").index.max())[:16]
        o["piata"] = {str(h): studiu_piata(D, h) for h in ORIZONTURI}
        mod = ingheata(D, folder_rez, acum)
        o["model_inghetat"] = {"sha_model": mod["sha_model"], "inghetat_la": mod["inghetat_la"], "sha_cod_la_inghetare": mod["sha_cod"]}
        o["reluare_dupa_inghetare"] = reluare_dupa_inghetare(D, mod)
        o["alias"] = {k: v + " (denumirea veche din M20)" for k, v in ALIAS.items()}
        try:
            o["stari"] = stari(o["piata"], prospectiv_m21(folder_rez))
        except Exception as ex:  # noqa: BLE001 — registru corupt sau ilizibil: verdictul e blocat, nu „registru gol”
            o["stari"] = {}
            o["verdict_blocat"] = f"registrul M21 nu poate fi citit sigur: {ex}"
        o["explicat_de_piata"] = explicat_piata(o["piata"])
    if cale_db is not None:
        import sqlite3
        try:
            con = sqlite3.connect(f"file:{cale_db}?mode=ro", uri=True, timeout=5)
            try:
                o["voci"] = {str(h): studiu_voci(con, h) for h in ORIZONTURI}
            finally:
                con.close()
        except Exception as ex:  # noqa: BLE001
            o["voci"] = {"stare": f"indisponibil: {ex}"}
    o["durata_s"] = round(time.time() - t_start, 1)
    o = _curat(o)
    folder_rez.mkdir(parents=True, exist_ok=True)
    reg = folder_rez / "m20_registru.jsonl"
    prev = None
    if reg.exists():
        try:
            prev = json.loads(reg.read_text(encoding="utf-8").strip().splitlines()[-1])
        except Exception:  # noqa: BLE001
            prev = None
    o["voce_ultima_versiune"] = voce_ultima_versiune(o, prev)
    rand = {"rulat": o["rulat"], "sha_cod": o["sha_cod"], "stari": o.get("stari"),
            "voci": {h: {x["voce"]: x["contributie_pb"] for x in (v.get("fara_fiecare_voce") or [])} for h, v in (o.get("voci") or {}).items()
                     if isinstance(v, dict)},
            "variante": {h: {k: m.get("pe_decizie_zilnic_pb") for k, m in ((p.get("complet") or {}).items())} for h, p in (o.get("piata") or {}).items()
                         if isinstance(p, dict)}}
    with reg.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rand, ensure_ascii=False) + "\n")
    (folder_rez / "cercetare_m20.json").write_text(json.dumps(o, ensure_ascii=False, indent=1), encoding="utf-8")
    return o


def prospectiv_m21(folder_rez: Path) -> dict:
    """Metricile prospective din registrul M21 (predicții emise la timp, punctate numai pe verdictul original). Registru corupt →
    excepție (verdictul e blocat, nu se tratează ca registru gol)."""
    f = Path(folder_rez).parent / "m21" / "registru.db"
    if not f.exists():
        return {}
    from . import registru_m21
    return registru_m21.metrici_prospective(f)


def explicat_piata(piata: dict) -> dict:
    """„Cât a explicat piața?”: netul variantei A (numai direcția comună) față de C (piață + activ) și B (numai activul)."""
    out = {}
    for h, p in piata.items():
        c = (p or {}).get("complet") or {}
        if not c:
            continue
        out[h] = {k: (c.get(k) or {}).get("pe_decizie_zilnic_pb") for k in STRATEGII}
        out[h]["martori"] = c.get("martori_descriptivi")
    return out


def voce_ultima_versiune(o: dict, prev: dict | None) -> dict:
    """„Ce voce a îmbunătățit ultima versiune?”: contribuția fiecărei voci (fără ea → cu ea) acum și la rularea anterioară."""
    out = {}
    for h, v in (o.get("voci") or {}).items():
        if not isinstance(v, dict) or not v.get("fara_fiecare_voce"):
            continue
        acum = {x["voce"]: x["contributie_pb"] for x in v["fara_fiecare_voce"] if x.get("contributie_pb") is not None}
        if not acum:
            continue
        cea = max(acum, key=acum.get)
        ant = ((prev or {}).get("voci") or {}).get(h) or {}
        out[h] = {"cea_mai_utila": cea, "contributie_pb": acum[cea],
                  "schimbari_fata_de_rularea_anterioara": {k: round(acum[k] - ant[k], 3) for k in acum if ant.get(k) is not None},
                  "sha_anterior": (prev or {}).get("sha_cod")}
    return out
