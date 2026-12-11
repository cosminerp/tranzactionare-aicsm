"""[LAB] N3 (mandatul 03 §2.1, extins de mandatul 04 §1): experimentul preînregistrat E07 / E01 / E03 — efectul
sesiunii bursei americane și costul execuției, măsurate SEPARAT. Versiunea `n3-1`.

Întrebarea: pierderea regulii instalate (`coord-ctl-1`) pe acțiunile tokenizate vine din costul ieșirii într-o sesiune
cu cotații slabe (spread larg în afara bursei americane) sau din direcție (mișcarea la mijloc)?

Ce se îngheață înainte de interval (`REGULI`, cu amprenta lor, scrise o singură dată în `acad_experimente`, rândul `ID`,
cu `creat_la` = momentul preînregistrării; intervalul principal de evaluare începe DUPĂ acest moment):
  * pozițiile: deciziile maturizate ale martorului `coord-ctl-1` (h = 6, pondere CRO > 0) pe birourile E07, E01, E03;
  * bid / ask la intrare și la ieșirea după 6 h: din `lab_scenarii` (h = 6: spreadul la T = sp0 și la T + 6 h = sp1,
    mișcarea la mijloc, fundingul), adică aceleași cotații Kraken ca eticheta;
  * descompunerea EXACTĂ a netului (suma componentelor = netul etichetei, restul se raportează):
        mișcare   pe mijloc, în sensul poziției;
        intrare   diferența până la prețul executabil la intrare (jumătate de spread + alunecarea 3 pb);
        ieșire    diferența până la prețul executabil la ieșire (jumătate de spread + alunecarea 3 pb);
        comision  5 pb pe fiecare umplere;
        funding   plătit / primit pe orizont;
  * clasa de sesiune a intrării (T) și a ieșirii (T + 6 h): `sesiune` (L–V 14:30–21:00 UTC), `afara` (L–V în rest),
    `weekend` (S–D); efectul sesiunii (mișcarea) și costul execuției (intrare, ieșire) se arată pe fiecare celulă 3 × 3;
  * varianta `coord-ctl-2`: aceleași decizii, dar refuză intrarea când costul estimat cu ieșirea DIN DATE ANTERIOARE
    consumă avantajul estimat:
        cost estimat     = 10 pb comision + 6 pb alunecare + sp0 / 2 + ŝp1 / 2, unde ŝp1 = mediana spreadului simbolului
                           în clasa de sesiune a IEȘIRII, din cotațiile `spread_istoric` cu ts în (T − 14 zile, T]
                           (minimum 5); altfel eticheta explicită `cotatie_lipsa` și decizia martorului rămâne;
        avantaj estimat  = costul pe care biroul îl acoperă la decizie: estimarea analistului de cost R04 la T
                           (`acad_coord_x.cost`); regula intră când specialistul de sens dă p(net > 0) ≥ 50% la acest
                           cost, deci un cost așteptat mai mare decât bugetul îi consumă avantajul presupus. Fără R04 →
                           `fara_avantaj`, decizia martorului rămâne;
        refuz            cost estimat > avantaj estimat;
  * martorul refuzului: 1.000 de refuzuri aleatoare ale ACELUIAȘI număr de poziții (sămânță fixă); percentila netului
    refuzat de ctl-2 în distribuția lor (mică = ctl-2 refuză pozițiile mai proaste decât întâmplarea);
  * pierderile evitate (refuzate cu net < 0) și câștigurile ratate (refuzate cu net > 0), număr și USD;
  * metrica principală: diferența de P&L net ZILNIC ctl-2 − ctl-1 în USD (capital 10.000, mărimea = ponderea CRO), ziua =
    ieșirea, interval 95% din bootstrap staționar pe blocuri de 5 zile; sub 14 zile „insuficient”;
  * eroarea estimării costului de ieșire (ŝp1 − sp1, mediana absolută și abaterea), pe clasa de sesiune a ieșirii;
  * criteriul (fixat acum): ctl-2 adaugă valoare numai dacă, pe setul preînregistrat, are ≥ 14 zile, LCB 95% al
    diferenței zilnice > 0 ȘI percentila față de refuzul aleator ≤ 5; altfel „neconcludent” (sau „insuficient”).

Seturile: `preinregistrat` (decizii prospective cu T ≥ momentul preînregistrării: verdictul), `prospectiv` (toate
deciziile din afara reluării din 10.12), `toate` (inclusiv reluarea, exploratoriu) și `toate_birourile` (aceeași regulă
pe toate birourile, exploratoriu). Numai citire din `acad_decizii`, `acad_coord_x`, `lab_scenarii`, `spread_istoric`;
scrie doar rândul `ID` din `acad_experimente` (preînregistrarea o dată, rezultatul când se schimbă datele). Nu schimbă
nicio decizie, poziție, mărime, limită sau cont. Fără viitor: intră doar deciziile cu T + 7 h ≤ acum și etichetele cu
T + 6 h ≤ acum; estimarea ieșirii folosește numai cotații cu ts ≤ T."""
from __future__ import annotations

import hashlib
import json

import numpy as np
import pandas as pd

from . import validare

VERSIUNE = "n3-1"
ID = "N3-E07-E01-E03-sesiune-cost-n3-1"
H = 3_600_000
ZI = 24 * H
HC = 6
CAPITAL = 10_000.0
MARTOR = "coord-ctl-1"
BIROURI = ("E07", "E01", "E03")
FEE, SLIP = 0.0005, 0.0003                 # ca în experiment_scenarii (eticheta)
COMISION_SLIP_PB = 2 * FEE * 1e4 + 2 * SLIP * 1e4   # 10 + 6 pb
FEREASTRA_ZILE = 14
MIN_COTATII = 5
SP_MAX = 0.05
SESIUNE_UTC = (14.5, 21.0)
CLASE = ("sesiune", "afara", "weekend")
SEMINTE = 1000
SAMANTA = 20261210
BLOC_ZILE = 5
ZILE_MIN = 14
REPLICI = 4000
PERCENTILA_MAX = 5.0
REGULI = {"versiune": VERSIUNE, "id": ID, "h": HC, "martor": MARTOR, "birouri": list(BIROURI), "capital": CAPITAL,
          "eticheta": "lab_scenarii h=6 (sp0, sp1, mijloc, funding), cost laborator", "fee": FEE, "slip": SLIP,
          "clase_sesiune": {"sesiune": "L–V 14:30–21:00 UTC", "afara": "L–V în rest", "weekend": "S–D UTC"},
          "estimare_iesire": f"mediana spread simbol în clasa ieșirii, ts în (T − {FEREASTRA_ZILE} zile, T], minimum {MIN_COTATII}",
          "cost_estimat": "10 + 6 + sp0/2 + ŝp1/2 (pb)", "avantaj_estimat": "R04 la T (acad_coord_x.cost)",
          "refuz": "cost estimat > avantaj estimat", "lipsa": "cotatie_lipsa / fara_avantaj → decizia martorului",
          "control_refuz": f"{SEMINTE} refuzuri aleatoare de același număr, sămânța {SAMANTA}",
          "metrica": "P&L net zilnic ctl-2 − ctl-1 (USD), ziua = ieșirea, bootstrap staționar bloc 5 zile",
          "criteriu": f"≥ {ZILE_MIN} zile pe setul preînregistrat, LCB 95% > 0 și percentila ≤ {PERCENTILA_MAX:g}"}
AMPRENTA_REGULI = hashlib.sha256(json.dumps(REGULI, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]
IPOTEZA = ("Pierderea regulii simple (coord-ctl-1) pe E07/E01/E03 vine din costul ieșirii într-o sesiune cu cotații slabe; "
           "o variantă coord-ctl-2 care refuză intrarea când costul estimat din date anterioare pentru sesiunea ieșirii "
           "consumă avantajul estimat evită pierderi fără să rateze câștiguri comparabile")
DDL = ("CREATE TABLE IF NOT EXISTS acad_experimente (id TEXT PRIMARY KEY, ipoteza TEXT, factor TEXT, comparatie TEXT, "
       "criteriu_abandon TEXT, creat_la INTEGER, stare TEXT, rezultat TEXT)")


def clasa(t_ms: int) -> str:
    """Clasa de sesiune a unui moment (UTC): `sesiune` (L–V 14:30–21:00), `afara` (L–V în rest), `weekend` (S–D)."""
    t = int(t_ms)
    z = t // ZI
    if (z + 3) % 7 >= 5:                       # 1.1.1970 a fost joi: (z + 3) % 7 → 0 luni … 6 duminică
        return "weekend"
    o = (t - z * ZI) / H
    return "sesiune" if SESIUNE_UTC[0] <= o < SESIUNE_UTC[1] else "afara"


def descompune(s: int, brut_pb: float, sp0: float, sp1: float, fund_pb: float) -> dict:
    """Netul unei poziții în componente EXACTE (pb pe valoarea intrării), cu aceeași formulă ca eticheta
    (`experiment_scenarii.net_pb`): mișcare + intrare + ieșire + comision + funding = netul."""
    r = float(brut_pb) / 1e4
    a0, a1 = SLIP + float(sp0) / 2, SLIP + float(sp1) / 2
    if s > 0:
        intrare = (1 + r) * (1 / (1 + a0) - 1)
        iesire = -(1 + r) * a1 / (1 + a0)
        fe = (1 + r) * (1 - a1) / (1 + a0)
        mis = r
    else:
        intrare = -(1 + r) * (1 / (1 - a0) - 1)
        iesire = -(1 + r) * a1 / (1 - a0)
        fe = (1 + r) * (1 + a1) / (1 - a0)
        mis = -r
    com = -FEE - FEE * fe
    fun = -s * float(fund_pb) / 1e4
    out = {"mis": mis * 1e4, "intrare": intrare * 1e4, "iesire": iesire * 1e4, "comision": com * 1e4, "funding": fun * 1e4}
    out["net"] = sum(out.values())
    return out


def _date(con, acum: int, birouri):
    q = ("SELECT ts, desk, pozitii, provenienta FROM acad_decizii WHERE stare = 'complete' AND h = ? AND model = ? "
         "AND desk != '-' AND ts + ? <= ?")
    D = pd.read_sql(q, con, params=(HC, MARTOR, (HC + 1) * H, int(acum)))
    if birouri is not None:
        D = D[D["desk"].isin(list(birouri))]
    P = []
    for ts, desk, pj, prov in D.itertuples(index=False):
        try:
            poz = json.loads(pj or "[]")
        except Exception:                            # noqa: BLE001
            poz = []
        for p in poz:
            w = float(p.get("w_cro", 0) or 0)
            if w > 0 and p.get("symbol"):
                P.append({"ts": int(ts), "desk": desk, "symbol": p["symbol"], "sens": 1 if int(p.get("sens", 1)) > 0 else -1,
                          "w": w, "prov": prov or ""})
    P = pd.DataFrame(P, columns=["ts", "desk", "symbol", "sens", "w", "prov"])
    if P.empty:
        return P
    t0, t1 = int(P["ts"].min()), int(P["ts"].max())
    L = pd.read_sql("SELECT ts, symbol, sp0, sp1, fund_pb, brut_pb, net_long_pb, net_short_pb FROM lab_scenarii WHERE h = ? "
                    "AND ts >= ? AND ts <= ? AND ts + ? <= ?", con, params=(HC, t0, t1, HC * H, int(acum)))
    P = P.merge(L, on=["ts", "symbol"], how="inner")
    P = P[np.isfinite(P[["sp0", "sp1", "brut_pb"]].astype(float)).all(axis=1)].reset_index(drop=True)
    if P.empty:
        return P
    X = pd.read_sql("SELECT ts, desk, symbol, cost FROM acad_coord_x WHERE ts >= ? AND ts <= ?", con, params=(t0, t1))
    P = P.merge(X.rename(columns={"cost": "r04"}), on=["ts", "desk", "symbol"], how="left")
    P["fund_pb"] = pd.to_numeric(P["fund_pb"], errors="coerce").fillna(0.0)
    return P


def _estimari(con, P: pd.DataFrame) -> pd.DataFrame:
    """ŝp1: mediana spreadului simbolului în clasa de sesiune a ieșirii, numai din cotațiile cu ts în (T − 14 z, T]."""
    P = P.copy()
    P["c_in"] = [clasa(t) for t in P["ts"]]
    P["c_out"] = [clasa(t + HC * H) for t in P["ts"]]
    P["sp1_est"], P["n_cot"] = np.nan, 0
    sy = sorted(P["symbol"].unique())
    t0, t1 = int(P["ts"].min()) - FEREASTRA_ZILE * ZI, int(P["ts"].max())
    q = pd.read_sql("SELECT symbol, ts, bid, ask FROM spread_istoric WHERE ts > ? AND ts <= ? AND symbol IN (%s)"
                    % ",".join("?" * len(sy)), con, params=(t0, t1, *sy))
    if q.empty:
        return P
    b, a = q["bid"].astype(float), q["ask"].astype(float)
    mid = (a + b) / 2
    with np.errstate(divide="ignore", invalid="ignore"):
        q = q.assign(sp=(a - b) / mid)
    q = q[(b > 0) & (a >= b) & np.isfinite(q["sp"]) & (q["sp"] <= SP_MAX)]
    q = q.assign(c=[clasa(t) for t in q["ts"]])
    G = {(s, c): (g["ts"].to_numpy("int64"), g["sp"].to_numpy(float)) for (s, c), g in q.groupby(["symbol", "c"])}
    est, n = [], []
    for ts, s, c in zip(P["ts"], P["symbol"], P["c_out"]):
        g = G.get((s, c))
        if g is None:
            est.append(np.nan); n.append(0)
            continue
        m = (g[0] > int(ts) - FEREASTRA_ZILE * ZI) & (g[0] <= int(ts))
        k = int(m.sum())
        n.append(k)
        est.append(float(np.median(g[1][m])) if k >= MIN_COTATII else np.nan)
    P["sp1_est"], P["n_cot"] = est, n
    return P


def _pozitii(con, acum: int, birouri) -> pd.DataFrame:
    P = _date(con, acum, birouri)
    if P.empty:
        return P
    P = _estimari(con, P)
    C = [descompune(s, b, a0, a1, f) for s, b, a0, a1, f in zip(P["sens"], P["brut_pb"], P["sp0"], P["sp1"], P["fund_pb"])]
    C = pd.DataFrame(C)
    P = pd.concat([P.reset_index(drop=True), C], axis=1)
    P["net_eticheta"] = np.where(P["sens"] > 0, P["net_long_pb"], P["net_short_pb"])
    P["cost_est"] = COMISION_SLIP_PB + 1e4 * (P["sp0"] / 2 + P["sp1_est"] / 2)
    r04 = pd.to_numeric(P["r04"], errors="coerce")
    P["eticheta_n3"] = np.where(P["sp1_est"].isna(), "cotatie_lipsa", np.where(r04.isna(), "fara_avantaj", "estimat"))
    P["refuz"] = (P["eticheta_n3"] == "estimat") & (P["cost_est"] > r04)
    P["usd"] = CAPITAL * P["w"] * P["net"] / 1e4
    P["zi"] = (P["ts"] + HC * H) // ZI
    return P


def _r(x, nd=2):
    return None if x is None or not np.isfinite(x) else round(float(x), nd)


def _interval(d: np.ndarray, seed: int) -> dict:
    d = np.asarray(d, float)
    T = len(d)
    if T < 2:
        return {"medie_zi_usd": _r(d.mean()) if T else None, "jos": None, "sus": None, "lcb95": None, "zile": T,
                "stare": "insuficient"}
    mb = validare.medii_bootstrap(d, REPLICI, BLOC_ZILE, seed)[:, 0]
    return {"medie_zi_usd": _r(d.mean()), "jos": _r(np.percentile(mb, 2.5)), "sus": _r(np.percentile(mb, 97.5)),
            "lcb95": _r(np.percentile(mb, 5)), "total_usd": _r(d.sum()), "zile": T,
            "stare": "insuficient" if T < ZILE_MIN else "evaluabil"}


def _comp(g: pd.DataFrame) -> dict:
    if g.empty:
        return {"n": 0}
    return {"n": int(len(g)), "net_pb": _r(g["net"].mean(), 1), "miscare_pb": _r(g["mis"].mean(), 1),
            "intrare_pb": _r(g["intrare"].mean(), 1), "iesire_pb": _r(g["iesire"].mean(), 1),
            "comision_pb": _r(g["comision"].mean(), 1), "funding_pb": _r(g["funding"].mean(), 1),
            "executie_pb": _r((g["intrare"] + g["iesire"] + g["comision"]).mean(), 1),
            "sp0_pb": _r(g["sp0"].mean() * 1e4, 1), "sp1_pb": _r(g["sp1"].mean() * 1e4, 1), "usd": _r(g["usd"].sum()),
            "pe_plus": int((g["net"] > 0).sum()), "refuzate_ctl2": int(g["refuz"].sum())}


def _set(P: pd.DataFrame, seed: int = SAMANTA) -> dict:
    if P.empty:
        return {"stare": "fara_date"}
    out = {"pozitii": int(len(P)), "decizii": int(P[["ts", "desk"]].drop_duplicates().shape[0]),
           "long": int((P["sens"] > 0).sum()), "short": int((P["sens"] < 0).sum()),
           "rest_descompunere_max_pb": _r((P["net"] - P["net_eticheta"]).abs().max(), 6)}
    # 1) descompunerea netului: direcția (mișcarea la mijloc) separat de execuție (intrare, ieșire, comision) și funding
    tot = {k: _r((CAPITAL * P["w"] * P[k] / 1e4).sum()) for k in ("mis", "intrare", "iesire", "comision", "funding", "net")}
    out["descompunere_usd"] = {"miscare": tot["mis"], "intrare": tot["intrare"], "iesire": tot["iesire"],
                               "comision": tot["comision"], "funding": tot["funding"], "net": tot["net"]}
    out["descompunere_pb"] = _comp(P)
    out["long_short"] = {"long": _comp(P[P["sens"] > 0]), "short": _comp(P[P["sens"] < 0])}
    # 2) sesiunea: celulele intrare × ieșire; efectul sesiunii pe mișcare și costul pe execuție, separat
    out["celule"] = {f"{a}->{b}": _comp(g) for (a, b), g in P.groupby(["c_in", "c_out"])}
    out["intrare_in"] = {c: _comp(P[P["c_in"] == c]) for c in CLASE}
    out["iesire_in"] = {c: _comp(P[P["c_out"] == c]) for c in CLASE}
    # 3) estimarea costului de ieșire din date anterioare, față de cel obținut
    e = P[P["eticheta_n3"] != "cotatie_lipsa"]
    err = (e["sp1_est"] - e["sp1"]) * 1e4 / 2               # pe jumătate de spread = componenta de ieșire
    out["estimare_iesire"] = {"cotatie_lipsa": int((P["eticheta_n3"] == "cotatie_lipsa").sum()),
                              "fara_avantaj": int((P["eticheta_n3"] == "fara_avantaj").sum()),
                              "eroare_abs_mediana_pb": _r(err.abs().median(), 2), "abatere_mediana_pb": _r(err.median(), 2),
                              "pe_clasa": {c: {"n": int((e["c_out"] == c).sum()),
                                               "eroare_abs_mediana_pb": _r(err[e["c_out"] == c].abs().median(), 2),
                                               "estimat_pb": _r(e.loc[e["c_out"] == c, "sp1_est"].median() * 1e4 / 2, 2),
                                               "obtinut_pb": _r(e.loc[e["c_out"] == c, "sp1"].median() * 1e4 / 2, 2)}
                                           for c in CLASE},
                              "cost_estimat_pb": _r(e["cost_est"].mean(), 1),
                              "avantaj_estimat_pb": _r(pd.to_numeric(e["r04"], errors="coerce").mean(), 1),
                              "cost_obtinut_pb": _r(-(e["intrare"] + e["iesire"] + e["comision"]).mean(), 1)}
    # 4) ctl-2 față de ctl-1 pe aceleași decizii; refuzul aleator de același număr ca martor
    R = P[P["refuz"]]
    k = int(len(R))
    usd = P["usd"].to_numpy(float)
    ref_usd = float(R["usd"].sum())
    ctl2 = {"refuzate": k, "evitate_pierderi": int((R["net"] < 0).sum()), "evitate_usd": _r(-R.loc[R["net"] < 0, "usd"].sum()),
            "ratate_castiguri": int((R["net"] > 0).sum()), "ratate_usd": _r(R.loc[R["net"] > 0, "usd"].sum()),
            "net_refuzate_usd": _r(ref_usd), "ctl1_usd": _r(usd.sum()), "ctl2_usd": _r(usd.sum() - ref_usd),
            "ctl1_pb_pozitie": _r(P["net"].mean(), 1),
            "ctl2_pb_pozitie": _r(P.loc[~P["refuz"], "net"].mean(), 1) if k < len(P) else None,
            "pozitii_ctl2": int(len(P) - k),
            # de unde vine ce a evitat ctl-2: direcția (mișcarea la mijloc) sau execuția (intrare, ieșire, comision)
            "evitat_din_miscare_usd": _r(-(CAPITAL * R["w"] * R["mis"] / 1e4).sum()),
            "evitat_din_executie_usd": _r(-(CAPITAL * R["w"] * (R["intrare"] + R["iesire"] + R["comision"]) / 1e4).sum()),
            "marja_refuz_mediana_pb": _r((R["cost_est"] - pd.to_numeric(R["r04"], errors="coerce")).median(), 2) if k else None}
    if 0 < k < len(P):
        rng = np.random.default_rng(seed)
        idx = np.argsort(rng.random((SEMINTE, len(P))), axis=1)[:, :k]
        aleator = usd[idx].sum(axis=1)
        ctl2["aleator_refuzat_usd_medie"] = _r(aleator.mean())
        ctl2["percentila_fata_de_aleator"] = _r(float((aleator <= ref_usd).mean() * 100), 1)
    else:
        ctl2["percentila_fata_de_aleator"] = None
    zile = np.sort(P["zi"].unique())
    zi_idx = np.searchsorted(zile, P["zi"].to_numpy())
    dif = -np.bincount(zi_idx, weights=np.where(P["refuz"], usd, 0.0), minlength=len(zile))
    ctl2["diferenta_zilnica"] = _interval(dif, seed)
    out["ctl2_minus_ctl1"] = ctl2
    out["zile"] = int(len(zile))
    di = ctl2["diferenta_zilnica"]
    pc = ctl2.get("percentila_fata_de_aleator")
    if di["stare"] == "insuficient":
        out["verdict"] = f"insuficient ({len(zile)} din {ZILE_MIN} zile)"
    elif di["lcb95"] is not None and di["lcb95"] > 0 and pc is not None and pc <= PERCENTILA_MAX:
        out["verdict"] = "ctl2_adauga_valoare"
    else:
        out["verdict"] = "neconcludent"
    m = abs(tot["mis"] or 0.0)
    c = abs((tot["intrare"] or 0) + (tot["iesire"] or 0) + (tot["comision"] or 0))
    out["pondere_executie_in_pierdere_pct"] = _r(c / (m + c) * 100, 1) if (m + c) > 0 else None
    return out


def calculeaza(con, acum: int, creat_la: int = None) -> dict:
    """Calculul complet (funcție pură pe registru; nu scrie nimic)."""
    rez = {"versiune": VERSIUNE, "id": ID, "reguli": AMPRENTA_REGULI, "acum": int(acum), "creat_la": creat_la,
           "capital_usd": CAPITAL, "birouri": list(BIROURI)}
    for t in ("acad_decizii", "acad_coord_x", "lab_scenarii", "spread_istoric"):
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone():
            rez["stare"] = "fara_tabele"
            rez["lipsa"] = t
            return rez
    P = _pozitii(con, acum, BIROURI)
    rez["n_pozitii"] = int(len(P))
    rez["date_sha"] = hashlib.sha256(json.dumps([int(len(P)), _r(P["net"].sum(), 4) if len(P) else 0,
                                                 int(P["ts"].max()) if len(P) else 0, creat_la]).encode()).hexdigest()[:12]
    if P.empty:
        rez["toate"] = rez["prospectiv"] = rez["preinregistrat"] = {"stare": "fara_date"}
    else:
        rez["toate"] = _set(P)
        pr = P[P["prov"] != "replay"].reset_index(drop=True)
        rez["prospectiv"] = _set(pr) if len(pr) else {"stare": "fara_date", "nota": "toate pozițiile maturizate sunt din reluarea din 10.12"}
        pi = pr[pr["ts"] >= int(creat_la)] if creat_la is not None and len(pr) else pr.iloc[0:0]
        rez["preinregistrat"] = _set(pi.reset_index(drop=True)) if len(pi) else {
            "stare": "fara_date", "nota": "încă nicio decizie maturizată luată după preînregistrare"}
    A = _pozitii(con, acum, None)
    rez["toate_birourile"] = _set(A) if len(A) else {"stare": "fara_date"}
    rez["n_pozitii_toate_birourile"] = int(len(A))
    v = rez.get("preinregistrat", {}).get("verdict") if isinstance(rez.get("preinregistrat"), dict) else None
    rez["verdict"] = v or "fara_date"
    return rez


def _db(store):
    return getattr(store, "conn", store)


def preinregistreaza(con, acum: int) -> int:
    """Rândul `ID` din `acad_experimente`, scris O SINGURĂ DATĂ (INSERT OR IGNORE): ipoteza, regulile înghețate cu
    amprenta lor și criteriul. Întoarce `creat_la` (momentul preînregistrării)."""
    con.execute(DDL)
    con.execute("INSERT OR IGNORE INTO acad_experimente VALUES (?,?,?,?,?,?,?,NULL)",
                (ID, IPOTEZA, "costul execuției la ieșire, pe sesiunea ieșirii (estimat din cotațiile anterioare), "
                 "separat de efectul sesiunii pe direcție",
                 f"coord-ctl-1 față de coord-ctl-2 pe aceleași decizii E07/E01/E03; refuz aleator de același număr ({SEMINTE}); "
                 f"reguli {VERSIUNE} amprenta {AMPRENTA_REGULI}",
                 REGULI["criteriu"] + "; altfel neconcludent: ctl-2 rămâne în umbră, se trece la ipoteza următoare",
                 int(acum), "in_desfasurare"))
    r = con.execute("SELECT creat_la FROM acad_experimente WHERE id = ?", (ID,)).fetchone()
    return int(r[0]) if r and r[0] is not None else int(acum)


_CACHE: dict = {}


def pas(store, acum: int) -> dict:
    """O dată pe bară, din laborator: preînregistrarea (o dată), apoi recalculează numai când s-au maturizat decizii
    sau etichete noi; scrie rezultatul în rândul `ID` din `acad_experimente` doar când datele s-au schimbat."""
    lacat = getattr(store, "_lock", None)
    if lacat is None:
        return _pas(_db(store), acum)
    with lacat:
        return _pas(_db(store), acum)


def _pas(con, acum: int) -> dict:
    for t in ("acad_decizii", "acad_coord_x", "lab_scenarii", "spread_istoric"):
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone():
            return {"stare": "fara_tabele", "lipsa": t}
    creat = preinregistreaza(con, acum)
    cheie = con.execute("SELECT COUNT(*), MAX(ts) FROM acad_decizii WHERE stare = 'complete' AND h = ? AND model = ? "
                        "AND ts + ? <= ?", (HC, MARTOR, (HC + 1) * H, int(acum))).fetchone()
    cheie = (id(con), cheie[0], cheie[1], con.execute("SELECT MAX(ts) FROM lab_scenarii WHERE h = ? AND ts + ? <= ?",
                                                     (HC, HC * H, int(acum))).fetchone()[0], creat)
    if _CACHE.get("cheie") == cheie:
        return _CACHE["rez"]
    rez = calculeaza(con, acum, creat)
    vechi = con.execute("SELECT rezultat FROM acad_experimente WHERE id = ?", (ID,)).fetchone()
    try:
        v = json.loads(vechi[0]) if vechi and vechi[0] else {}
    except Exception:                                # noqa: BLE001
        v = {}
    if v.get("date_sha") != rez.get("date_sha") or v.get("versiune") != VERSIUNE:
        con.execute("UPDATE acad_experimente SET rezultat = ? WHERE id = ?", (json.dumps(rez, ensure_ascii=False, default=str), ID))
    con.commit()
    _CACHE.update(cheie=cheie, rez=rez)
    return rez
