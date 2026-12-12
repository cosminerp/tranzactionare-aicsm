"""[CONT] Mandatul 10 §2 (partea de bani): „o decizie sosită după schimbarea prețului se evaluează la prima cotație executabilă
ulterioară; dacă o cotație lipsește, marchează estimarea și separ-o de dovada economică”. Versiunea `cotatie-1` (r33).
SIMULARE, în umbră: numai citire din baza aplicației; nu schimbă nicio decizie, ordin, limită sau setare.

Problema (măsurată pe stație, `pereche-4`, r29–r32): emisia prospectivă a politicilor (`pol_decizii`) iese la T + 4,26 minute,
dar `invatare` o evaluează la `ts_intrare` = ora întreagă următoare (T + 60 min), pentru că singurele cotații folosite sunt
orare (`candles`, `spread_istoric`). „Prima cotație executabilă” era deci prima cotație ORARĂ: 111 / 111 decizii L/S
prospective intrau la ~56 de minute după emitere. Iar rezultatele cu intrarea estimată (`pol_rezultate.estimare = 1`: cotația
de intrare lipsea, s-a luat închiderea barei T) se adunau în același total și în aceeași diferență pe zi ca dovezile.

Găsit la construcția controlului (r33): `invatare._maturizeaza` alege lumânările după SFÂRȘITUL barei (`ts + H IN momente`),
dar le pune în dicționar după ÎNCEPUT; ieșirea `px[(simbol, T + h)]` e deci închiderea barei care ÎNCEPE la T + h (prețul de la
T + h + 1 oră, o oră după termen) și există numai dacă T + h + 1 oră e printre momentele aceluiași lot — altfel netul rămâne
NULL pentru totdeauna (rândul nu se mai reface) și `comparatie` îl numără 0. La fel estimarea: închiderea barei care începe la T.
`invatare` e a sesiunii principale: aici se măsoară efectul, fără să se schimbe ceva acolo.

Ce face aici, pe fiecare decizie L/S maturizată (`pol_decizii` × `pol_rezultate`), câte o schimbare pe treaptă:
  1. „ca acum” = `pol_rezultate` (cu estimări); controlul: netul refăcut exact ca `_maturizeaza` = `net_pb` (abaterea max, pb);
  2. „numai dovezi” = fără intrările estimate (`estimare = 1`: cotația de intrare lipsea), raportate separat;
  3. „ieșirea la T + h” = aceeași intrare orară, ieșirea la închiderea barei care se TERMINĂ la T + h, rezultatele goale
     completate (costul de la decizie, finanțarea pe aceeași convenție);
  4. „prima cotație” = intrarea la deschiderea primei lumânări de 1 minut (`candles_1m`, cele mai lichide ~60 de piețe) care
     ÎNCEPE la sau după emitere (minutul în curs la emitere e exclus: deschiderea lui e dinaintea deciziei), cel mult
     MAX_ASTEPTARE_MIN minute după; aceeași ieșire și același cost; finanțarea + intervalul în plus [minut, oră) la rata orei lui
     (convenția Kraken: eticheta L acoperă [L, L + 1 h)), proporțional. Fără minut (piață fără lumânări de 1 minut sau gol >
     MAX_ASTEPTARE_MIN): rămâne intrarea orară („numai ora”, tot o cotație reală).
Raportul (pe proveniență; emisia prospectivă e cea care contează — în reluare emiterea e T prin construcție):
  • acoperirea (minut / numai ora / estimare), rezultatele lipsă și întârzierea intrării după emitere (mediana / p95);
  • pe tranzacții DISTINCTE (instrument, T, orizont, sens): „costul rezoluției orare” = net la oră − net la minut, cu intervalul
    pe zile întregi;
  • diferența pe zi candidat − campion pe oportunitățile comune (regula din `comparatie`) pe aceleași 4 trepte;
  • eticheta orei la finanțare: `generatia._funding` adună ratele cu eticheta în (intrare, ieșire]; Kraken plătește
    [intrare, ieșire) — diferența în pb și USD (numai raport).
Un rând în `cont_cotatie` la fiecare cotație orară nouă (chemat din `contabilitate_pereche.pas`), `/api/cotatie`, cheia
`cotatie` în `/api/firma`."""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

import numpy as np
import pandas as pd

VERSIUNE = "cotatie-1"
H = 3_600_000
ZI = 24 * H
MIN = 60_000
MAX_ASTEPTARE_MIN = 5            # prima lumânare de 1 minut trebuie să înceapă în cel mult 5 minute de la emitere
FEREASTRA_RELUARE_ZILE = 7       # reluarea (reper, nu dovadă): ultimele 7 zile, ca în contabilitate_pereche
SCHEMA = """
CREATE TABLE IF NOT EXISTS cont_cotatie (ts INTEGER PRIMARY KEY, creat_la INTEGER, versiune TEXT, durata_ms INTEGER, raport TEXT);
"""
NOTA = ("SIMULARE: evaluarea deciziilor politicilor la prima cotație executabilă de după emitere, la minut (candles_1m); "
        "estimările separate de dovezi; numai citire, nicio legătură cu ordinele.")


def _exista(con, t) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (t,)).fetchone() is not None


def _r(x, n=2):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return round(x, n) if np.isfinite(x) else None


def _q(v, p):
    v = np.asarray(v, float)
    v = v[np.isfinite(v)]
    return _r(np.percentile(v, p), 2) if len(v) else None


def _boot(zi, x, seed=20261212, reps=2000) -> dict:
    from .validare_urmeaza import _boot_zile
    return _boot_zile(np.asarray(zi), np.asarray(x, float), seed=seed, reps=reps)


# ------------------------------------------------------------------------------------------------ datele
def decizii_mature(con, prov: str | None = None, pol_ids: list | None = None, de_la: int | None = None) -> pd.DataFrame:
    """Deciziile LONG / SHORT cu rezultat matur (`pol_rezultate`)."""
    if not _exista(con, "pol_decizii") or not _exista(con, "pol_rezultate"):
        return pd.DataFrame()
    cond, par = [], []
    if de_la is not None:
        cond.append("d.ts_bara >= ?")
        par.append(int(de_la))
    if prov:
        cond.append("d.provenienta = ?")
        par.append(prov)
    if pol_ids:
        cond.append(f"d.pol_id IN ({','.join('?' * len(pol_ids))})")
        par += list(pol_ids)
    w = (" AND " + " AND ".join(cond)) if cond else ""
    return pd.read_sql("SELECT d.pol_id, d.cheie, d.symbol, d.h, d.ts_bara, d.emis_la, d.provenienta, d.tinta, d.marime, d.ts_intrare, d.cost_pb AS cost_pb_dec, "
                       "r.net_pb, r.net_usd, r.cost_usd, r.funding_pb, r.estimare, r.matur_la FROM pol_decizii d "
                       "JOIN pol_rezultate r ON r.pol_id = d.pol_id AND r.cheie = d.cheie AND r.symbol = d.symbol AND r.h = d.h "
                       f"WHERE d.tinta IN ('LONG', 'SHORT'){w}", con, params=par)


def prima_la_minut(con, d: pd.DataFrame, max_min: int = MAX_ASTEPTARE_MIN) -> pd.DataFrame:
    """Prima lumânare de 1 minut care începe la sau după emitere (minutul în curs la emitere e exclus), cel mult `max_min`
    minute după: `t_min`, `p_min` (deschiderea); altfel NaN. Fără informații din viitor: deschiderea e după decizie."""
    out = pd.DataFrame({"t_min": np.full(len(d), np.nan), "p_min": np.full(len(d), np.nan)}, index=d.index)
    if d.empty or not _exista(con, "candles_1m"):
        return out
    em = d["emis_la"].astype("int64").to_numpy()
    start = ((em + MIN - 1) // MIN) * MIN                                 # primul minut întreg >= emitere
    for sym, idx in d.groupby("symbol").groups.items():
        pos = d.index.get_indexer(idx)
        lo, hi = int(start[pos].min()), int(start[pos].max()) + max_min * MIN
        r = con.execute("SELECT ts, o FROM candles_1m WHERE symbol = ? AND ts >= ? AND ts <= ? AND o > 0 ORDER BY ts", (sym, lo, hi)).fetchall()
        if not r:
            continue
        ts = np.array([x[0] for x in r], dtype="int64")
        o = np.array([x[1] for x in r], dtype=float)
        k = np.searchsorted(ts, start[pos], side="left")
        ok = k < len(ts)
        kk = np.where(ok, k, 0)
        ok &= ts[kk] - start[pos] <= max_min * MIN
        t_m = np.where(ok, ts[kk], np.nan)
        p_m = np.where(ok, o[kk], np.nan)
        out.loc[idx, "t_min"] = t_m
        out.loc[idx, "p_min"] = p_m
    return out


def _lumanari(con, d: pd.DataFrame) -> tuple[dict, dict]:
    """Deschiderile (cheie = începutul barei) și închiderile (cheie = sfârșitul barei) orare necesare."""
    simb = sorted(set(d["symbol"]))
    t0 = int(min(d["ts_bara"].min(), d["ts_intrare"].min())) - H
    t1 = int((d["ts_bara"] + H + d["h"] * H).max())
    o, c = {}, {}
    q = ",".join("?" * len(simb))
    for s, t, op, cl in con.execute(f"SELECT symbol, ts, o, c FROM candles WHERE symbol IN ({q}) AND ts >= ? AND ts <= ?", [*simb, t0, t1]):
        o[(s, int(t))] = op
        c[(s, int(t) + H)] = cl
    return o, c


def _rate(con, d: pd.DataFrame) -> dict:
    if not _exista(con, "funding") or d.empty:
        return {}
    simb = sorted(set(d["symbol"]))
    q = ",".join("?" * len(simb))
    t0 = int(d["ts_bara"].min())
    t1 = int((d["ts_bara"] + H + d["h"] * H).max()) + H
    return {(s, int(t)): float(r) for s, t, r in con.execute(f"SELECT symbol, ts, rate FROM funding WHERE symbol IN ({q}) AND ts >= ? AND ts <= ?",
                                                             [*simb, t0, t1]) if r is not None}


def evalueaza(con, d: pd.DataFrame) -> pd.DataFrame:
    """Pe fiecare decizie:
      • `net_pol_calc` = netul exact cum îl scrie `invatare._maturizeaza` (control față de `pol_rezultate.net_pb`): acolo
        lumânările sunt alese după SFÂRȘIT (`ts + H IN momente`), dar puse în dicționar după ÎNCEPUT, așa că ieșirea
        `px[(simbol, fin)]` e închiderea barei care ÎNCEPE la T + h (prețul de la T + h + 1 oră) și există numai dacă
        T + h + 1 oră e printre momentele lotului; altfel netul rămâne gol (NULL) pentru totdeauna. La fel estimarea:
        închiderea barei care începe la T (prețul de la T + 1 oră), nu închiderea barei declanșatorului;
      • `net_ora_pb` = intrarea orară (deschiderea la `ts_intrare`), ieșirea la T + h (închiderea barei care se TERMINĂ la
        T + h), același cost și aceeași finanțare ca `pol_rezultate`;
      • `net_min_pb` = intrarea la minut, aceeași ieșire și același cost; clasa minut / ora / estimare;
      • costul rezoluției orare = net la oră − net la minut; finanțarea pe convenția Kraken."""
    if d.empty:
        return d
    d = d.copy().reset_index(drop=True)
    d["sens"] = np.where(d["tinta"] == "LONG", 1.0, -1.0)
    d["T"] = d["ts_bara"].astype("int64") + H
    d["fin"] = d["T"] + d["h"].astype("int64") * H
    d["est"] = d["estimare"].fillna(0).astype(int)
    d["cost_pb"] = np.where(d["marime"] > 0, d["cost_usd"].astype(float) / d["marime"].astype(float) * 1e4, np.nan)
    d["cost_pb"] = d["cost_pb"].fillna(d["cost_pb_dec"].astype(float))      # rezultat gol: costul de la decizie
    rate = _rate(con, d)
    fu_g = [sum(rate.get((s, int(L)), 0.0) for L in range(int(a) + H, int(f) + H, H)) * 1e4      # (intrare, ieșire], ca generatia._funding
            for s, a, f in zip(d["symbol"], d["ts_intrare"].astype("int64"), d["fin"].astype("int64"))]
    d["fu_pb"] = d["funding_pb"].astype(float).fillna(pd.Series(fu_g, index=d.index))
    o, c = _lumanari(con, d)
    sy = d["symbol"].to_numpy()
    fin, T, ti = d["fin"].to_numpy("int64"), d["T"].to_numpy("int64"), d["ts_intrare"].to_numpy("int64")
    p_out = np.array([c.get((s, int(t)), np.nan) for s, t in zip(sy, fin)], float)            # închiderea la T + h
    p_out_pol = np.array([c.get((s, int(t) + H), np.nan) for s, t in zip(sy, fin)], float)    # ca în pol_rezultate (T + h + 1 h)
    p_ora = np.array([o.get((s, int(t)), np.nan) for s, t in zip(sy, ti)], float)
    est = d["est"].to_numpy() == 1
    p_in_pol = np.where(est, np.array([c.get((s, int(t) + H), np.nan) for s, t in zip(sy, T)], float), p_ora)
    p_in = np.where(est, np.array([c.get((s, int(t)), np.nan) for s, t in zip(sy, T)], float), p_ora)   # estimarea: închiderea la T
    sens = d["sens"].to_numpy(float)
    cost, fu = d["cost_pb"].to_numpy(float), d["fu_pb"].to_numpy(float)
    d["p_out"], d["p_out_pol"], d["p_ora"] = p_out, p_out_pol, p_in
    d["net_pol_calc"] = sens * (p_out_pol / p_in_pol - 1) * 1e4 - cost - sens * fu
    d["abatere_control_pb"] = d["net_pol_calc"] - d["net_pb"].astype(float)
    d["brut_ora_pb"] = sens * (p_out / p_in - 1) * 1e4
    d["net_ora_pb"] = d["brut_ora_pb"] - cost - sens * fu
    d["rezultat_lipsa"] = d["net_pb"].isna() & d["net_ora_pb"].notna()      # pol_rezultate gol, deși prețurile există
    d["t_min"], d["p_min"] = np.nan, np.nan
    pre = d[(d["emis_la"].astype("int64") < d["ts_intrare"].astype("int64")) & (d["est"] == 0)]   # emisă înaintea intrării orare
    if len(pre):
        m = prima_la_minut(con, pre)
        d.loc[pre.index, "t_min"], d.loc[pre.index, "p_min"] = m["t_min"], m["p_min"]
    # minutul se folosește numai dacă vine înaintea intrării orare (altfel nu e o cotație mai devreme) și nu e estimare
    ok = d["p_min"].notna() & (d["t_min"] < d["ts_intrare"]) & (d["est"] == 0) & np.isfinite(p_out)
    d.loc[~ok, ["t_min", "p_min"]] = np.nan
    extra = np.zeros(len(d))
    for i in np.flatnonzero(ok.to_numpy()):
        t, tin, s = float(d.at[i, "t_min"]), int(d.at[i, "ts_intrare"]), d.at[i, "symbol"]
        L = int(t // H) * H
        while L < tin:                                    # [t_min, ts_intrare): eticheta L acoperă [L, L + 1 h)
            a, b = max(t, L), min(tin, L + H)
            extra[i] += rate.get((s, L), 0.0) * (b - a) / H * 1e4
            L += H
    d["fu_min_pb"] = np.where(ok, d["fu_pb"] + extra, np.nan)
    d["brut_min_pb"] = np.where(ok, sens * (p_out / d["p_min"] - 1) * 1e4, np.nan)
    d["net_min_pb"] = d["brut_min_pb"] - cost - sens * d["fu_min_pb"]
    d["clasa"] = np.where(est, "estimare", np.where(ok, "minut", "ora"))
    d["net_prima_pb"] = np.where(ok, d["net_min_pb"], d["net_ora_pb"])     # intrarea cea mai devreme disponibilă
    mar = d["marime"].astype(float)
    d["net_usd_ora"] = d["net_ora_pb"] * 1e-4 * mar
    d["net_usd_prima"] = d["net_prima_pb"] * 1e-4 * mar
    d["cost_rezolutie_pb"] = np.where(ok, d["net_ora_pb"] - d["net_min_pb"], np.nan)
    d["intarziere_ora_min"] = (d["ts_intrare"].astype(float) - d["emis_la"].astype(float)) / MIN
    d["intarziere_min_min"] = (d["t_min"] - d["emis_la"].astype(float)) / MIN
    # finanțarea: convenția din `generatia._funding` (etichete în (intrare, ieșire]) față de Kraken ([intrare, ieșire))
    kr = np.full(len(d), np.nan)
    if rate:
        for i, (s, a, f) in enumerate(zip(sy, ti, fin)):
            kr[i] = sum(rate.get((s, int(L)), 0.0) for L in range(int(a), int(f), H)) * 1e4
    d["fu_kraken_pb"] = kr
    return d


# ------------------------------------------------------------------------------------------------ raportul
def _bloc_politica(x: pd.DataFrame) -> dict:
    if x.empty:
        return {"decizii": 0}
    cls = x["clasa"].value_counts().to_dict()
    dov = x[x["clasa"] != "estimare"]
    est = x[x["clasa"] == "estimare"]
    mn = x[x["clasa"] == "minut"]
    iz = dov["p_out"].notna() & dov["p_out_pol"].notna()
    out = {"decizii": int(len(x)), "minut": int(cls.get("minut", 0)), "numai_ora": int(cls.get("ora", 0)), "estimare": int(cls.get("estimare", 0)),
           "acoperire_minut_pct": _r(100 * cls.get("minut", 0) / max(len(dov), 1), 1),
           "rezultate_lipsa": int(x["rezultat_lipsa"].sum()),
           "cascada_usd": {"1_ca_acum": _r(x["net_usd"].astype(float).sum()),
                           "2_numai_dovezi": _r(dov["net_usd"].astype(float).sum()),
                           "3_iesirea_la_T_plus_h": _r(dov["net_usd_ora"].sum()),
                           "4_prima_cotatie": _r(dov["net_usd_prima"].sum()),
                           "estimari_separat": _r(est["net_usd"].astype(float).sum()),
                           "nota": "sumă pe decizii ca în invatare.comparatie (se suprapun: nu e un cont). 1 = pol_rezultate cu estimări; "
                                   "2 = fără estimări; 3 = ieșirea la închiderea barei care se termină la T + h (pol_rezultate o ia cu o oră "
                                   "mai târziu) și rezultatele lipsă completate; 4 = intrarea la prima lumânare de 1 minut după emitere"},
           "iesire_pol_rezultate": {"decizii": int(iz.sum()),
                                    "abatere_medie_pb": _r((dov.loc[iz, "net_pol_calc"] - dov.loc[iz, "net_ora_pb"]).mean(), 2) if iz.any() else None,
                                    "nota": "net cu ieșirea la T + h + 1 h (ca în pol_rezultate) − net cu ieșirea la T + h"},
           "intrare_dupa_emitere_min": {"ora": {"mediana": _q(dov["intarziere_ora_min"], 50), "p95": _q(dov["intarziere_ora_min"], 95)},
                                        "minut": {"mediana": _q(mn["intarziere_min_min"], 50), "p95": _q(mn["intarziere_min_min"], 95)}}}
    if len(mn):
        out["pe_decizii_minut"] = {"decizii": int(len(mn)), "net_ora_pb": _r(mn["net_ora_pb"].mean()),
                                   "net_minut_pb": _r(mn["net_min_pb"].mean()), "cost_rezolutie_pb": _r(mn["cost_rezolutie_pb"].mean()),
                                   "net_ora_usd": _r(mn["net_usd_ora"].sum()), "net_minut_usd": _r(mn["net_usd_prima"].sum()),
                                   "nota": "sumă pe decizii, ca în invatare.comparatie (deciziile se suprapun: nu e un cont)"}
    return out


def _distincte(x: pd.DataFrame) -> dict:
    """Tranzacții distincte (instrument, T, orizont, sens), fiecare o dată: net la oră și la minut, costul rezoluției orare."""
    mn = x[x["clasa"] == "minut"]
    if mn.empty:
        return {"tranzactii": 0, "mesaj": "nicio tranzacție matură cu lumânări de 1 minut la emitere"}
    u = mn.groupby(["symbol", "T", "h", "sens"], as_index=False).agg(ora=("net_ora_pb", "mean"), minut=("net_min_pb", "mean"),
                                                                       intarziere_ora=("intarziere_ora_min", "mean"), intarziere_min=("intarziere_min_min", "mean"),
                                                                       decizii=("cheie", "size"))
    dl = u["ora"].astype(float).to_numpy() - u["minut"].to_numpy(float)
    bs = _boot((u["T"] // ZI).to_numpy(), dl)
    return {"tranzactii": int(len(u)), "decizii": int(u["decizii"].sum()), "net_ora_pb": _r(u["ora"].mean()), "net_minut_pb": _r(u["minut"].mean()),
            "cost_rezolutie_pb": _r(dl.mean()), "interval_95": [bs.get("jos"), bs.get("sus")], "zile": bs.get("zile"),
            "intarziere_ora_min": _r(u["intarziere_ora"].mean(), 1), "intarziere_minut_min": _r(u["intarziere_min"].mean(), 2),
            "verdict": ("prea puține zile pentru un interval" if (bs.get("zile") or 0) < 2 else
                        "așteptarea orei costă" if (bs.get("sus") or 0) < 0 else
                        "așteptarea orei câștigă" if (bs.get("jos") or 0) > 0 else "diferență nedeterminată (intervalul conține 0)"),
            "nota": "costul rezoluției orare = net la ora întreagă − net la prima lumânare de 1 minut după emitere; aceeași ieșire și același cost"}


def _pereche_zi(con, e: pd.DataFrame, camp: str, cand: str, prov: str, de_la: int | None = None) -> dict:
    """Diferența pe zi candidat − campion pe oportunitățile comune, cu aceeași regulă ca `invatare.comparatie` (sumă pe zi a
    `net_usd`, zilele cu ceva matur), în trei variante: „ca acum” (estimările incluse, = comparatie), „numai dovezi”
    (intrările estimate scoase) și „dovezi la prima cotație” (intrarea la minut acolo unde există)."""
    cond, par = "", [camp, cand, prov]
    if de_la is not None:
        cond, par = " AND a.ts_bara >= ?", par + [int(de_la)]
    d = pd.read_sql("SELECT a.cheie, a.symbol, a.h, a.ts_bara, ra.net_usd AS u_a, rb.net_usd AS u_b, ra.y_miscare AS ym "
                    "FROM pol_decizii a JOIN pol_decizii b ON b.cheie = a.cheie AND b.symbol = a.symbol AND b.h = a.h "
                    "LEFT JOIN pol_rezultate ra ON ra.pol_id = a.pol_id AND ra.cheie = a.cheie AND ra.symbol = a.symbol AND ra.h = a.h "
                    "LEFT JOIN pol_rezultate rb ON rb.pol_id = b.pol_id AND rb.cheie = b.cheie AND rb.symbol = b.symbol AND rb.h = b.h "
                    f"WHERE a.pol_id = ? AND b.pol_id = ? AND a.provenienta = ?{cond}", con, params=par)
    out = {"oportunitati_comune": int(len(d))}
    m = d[d["ym"].notna() | d["u_a"].notna() | d["u_b"].notna()].copy()
    if m.empty:
        out["zile"] = 0
        return out
    m["zi"] = m["ts_bara"] // ZI
    k = ["cheie", "symbol", "h"]
    for suf, pol in (("a", camp), ("b", cand)):
        x = e[e["pol_id"] == pol][k + ["clasa", "net_usd_ora", "net_usd_prima"]].rename(
            columns={"clasa": "cl_" + suf, "net_usd_ora": "o_" + suf, "net_usd_prima": "p_" + suf})
        m = m.merge(x, on=k, how="left")
    for suf in ("a", "b"):
        u = m["u_" + suf].fillna(0.0).to_numpy(float)
        est = (m["cl_" + suf] == "estimare").to_numpy()
        ora, pr = m["o_" + suf].to_numpy(float), m["p_" + suf].to_numpy(float)
        m["dov_" + suf] = np.where(est, 0.0, u)
        m["ie_" + suf] = np.where(est, 0.0, np.where(np.isfinite(ora), ora, 0.0))
        m["pr_" + suf] = np.where(est, 0.0, np.where(np.isfinite(pr), pr, 0.0))
        m["u_" + suf] = u
    for nume, ca, cb in (("ca_acum", "u_a", "u_b"), ("numai_dovezi", "dov_a", "dov_b"), ("iesirea_la_T_plus_h", "ie_a", "ie_b"),
                         ("dovezi_prima_cotatie", "pr_a", "pr_b")):
        z = m.groupby("zi")[[ca, cb]].sum()
        dif = (z[cb] - z[ca]).to_numpy(float)
        v = {"zile": int(len(dif)), "medie_usd": _r(dif.mean()) if len(dif) else None, "total_usd": _r(dif.sum()),
             "campion_usd": _r(z[ca].sum()), "candidat_usd": _r(z[cb].sum())}
        if len(dif) >= 2:
            bs = _boot(np.arange(len(dif)), dif, seed=20261211)
            v.update({"interval_95": [bs.get("jos"), bs.get("sus")], "p": bs.get("p")})
        out[nume] = v
    out["estimari"] = {"campion": int((m["cl_a"] == "estimare").sum()), "candidat": int((m["cl_b"] == "estimare").sum())}
    out["nota"] = ("candidat − campion pe zi, pe oportunitățile comune (regula din invatare.comparatie), câte o schimbare pe treaptă: "
                   "„ca acum” = pol_rezultate cu estimări (cum intră azi în criteriul de promovare); „numai dovezi” le scoate; "
                   "„ieșirea la T + h” corectează ieșirea și completează rezultatele lipsă; „prima cotație” intră la minut")
    return out


def _rol(con, rol: str):
    r = con.execute("SELECT pol_id FROM pol_versiuni WHERE rol = ?", (rol,)).fetchone() if _exista(con, "pol_versiuni") else None
    return r[0] if r else None


def raport(con, acum_ms: int | None = None, provenienta: tuple = ("shadow_prospectiv", "replay")) -> dict:
    t0 = time.time()
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    camp, cand = _rol(con, "campion"), _rol(con, "candidat")
    out = {"versiune": VERSIUNE, "as_of": acum, "nota": NOTA, "campion": camp, "candidat": cand, "max_asteptare_min": MAX_ASTEPTARE_MIN,
           "lumanari_1m": _exista(con, "candles_1m"), "provenienta": {}}
    if out["lumanari_1m"]:
        r = con.execute("SELECT COUNT(DISTINCT symbol), MAX(ts) FROM candles_1m WHERE ts >= ?", (acum - ZI,)).fetchone()
        out["piete_cu_minut_24h"], out["ultimul_minut"] = int(r[0] or 0), r[1]
    pol = [p for p in (camp, cand) if p]
    if not pol:
        out["mesaj"] = "nicio politică (pol_versiuni) încă"
        return out
    for prov in provenienta:
        de_la = acum - FEREASTRA_RELUARE_ZILE * ZI if prov == "replay" else None
        d = decizii_mature(con, prov, pol, de_la)
        if d.empty:
            out["provenienta"][prov] = {"decizii": 0, "mesaj": "nicio decizie L/S maturizată"}
            continue
        e = evalueaza(con, d)
        bloc = {"politici": {p: _bloc_politica(e[e["pol_id"] == p]) for p in pol}}
        ab = e["abatere_control_pb"].abs()
        bloc["control_pol_rezultate"] = {"decizii": int(ab.notna().sum()), "abatere_max_pb": _r(ab.max(), 6) if ab.notna().any() else None,
                                         "peste_0_01_pb": int((ab > 0.01).sum()), "rezultate_lipsa": int(e["rezultat_lipsa"].sum()),
                                         "rezultate_goale": int(e["net_pb"].isna().sum()),
                                         "nota": "netul refăcut exact ca invatare._maturizeaza (ieșirea = închiderea barei care ÎNCEPE la T + h) "
                                                 "față de pol_rezultate.net_pb; rezultate_lipsa = net gol în pol_rezultate deși prețul la T + h există"}
        bloc["distincte"] = _distincte(e[e["pol_id"] == camp]) if camp else {}
        if cand and cand != camp:
            bloc["distincte_candidat"] = _distincte(e[e["pol_id"] == cand])
            bloc["diferenta_pe_zi"] = _pereche_zi(con, e, camp, cand, prov, de_la)
        fk = e[e["fu_kraken_pb"].notna() & (e["clasa"] != "estimare")]
        if len(fk):
            dpb = (fk["sens"] * (fk["fu_pb"] - fk["fu_kraken_pb"])).to_numpy(float)       # netul Kraken − netul pol_rezultate
            bloc["finantare_eticheta"] = {"decizii": int(len(fk)), "diferenta_pb_medie": _r(dpb.mean(), 3),
                                          "diferenta_usd": _r((dpb * 1e-4 * fk["marime"].to_numpy(float)).sum()),
                                          "decizii_diferite": int((np.abs(dpb) > 1e-9).sum()),
                                          "nota": "generatia._funding adună etichetele în (intrare, ieșire]; Kraken: [intrare, ieșire). "
                                                  "diferenta_usd = netul Kraken − netul din pol_rezultate (numai raport)"}
        if de_la is not None:
            bloc["fereastra"] = {"de_la": int(de_la), "zile": FEREASTRA_RELUARE_ZILE}
        if prov == "replay":
            bloc["nota"] = "în reluare decizia e „la T” prin construcție (emiterea = T): minutul nu schimbă intrarea; contează separarea estimărilor"
        out["provenienta"][prov] = bloc
    out["durata_ms"] = int((time.time() - t0) * 1000)
    out["text"] = text_scurt(out)
    return out


def text_scurt(r: dict | None) -> str:
    if not r:
        return "Prima cotație executabilă: încă nu a rulat."
    b = (r.get("provenienta") or {}).get("shadow_prospectiv") or {}
    p = (b.get("politici") or {}).get(r.get("campion")) or {}
    if not p.get("decizii"):
        return "Prima cotație executabilă: nicio decizie L/S prospectivă maturizată."
    di = b.get("distincte") or {}
    t = (f"campion prospectiv: {p['decizii']} decizii L/S (minut {p['minut']}, numai ora {p['numai_ora']}, estimare {p['estimare']}); "
         f"intrarea după emitere: ora {((p.get('intrare_dupa_emitere_min') or {}).get('ora') or {}).get('mediana')} min → "
         f"minut {((p.get('intrare_dupa_emitere_min') or {}).get('minut') or {}).get('mediana')} min")
    if di.get("tranzactii"):
        t += (f"; distincte {di['tranzactii']}: net la oră {di['net_ora_pb']} pb, la minut {di['net_minut_pb']} pb, "
              f"costul rezoluției orare {di['cost_rezolutie_pb']} pb [{di['interval_95'][0]}; {di['interval_95'][1]}]")
    cu = p.get("cascada_usd") or {}
    t += (f"; USD ca acum {cu.get('1_ca_acum')} → numai dovezi {cu.get('2_numai_dovezi')} → ieșirea la T + h {cu.get('3_iesirea_la_T_plus_h')} "
          f"→ prima cotație {cu.get('4_prima_cotatie')} (estimări separat {cu.get('estimari_separat')}; rezultate lipsă {p.get('rezultate_lipsa')})")
    return t


# ------------------------------------------------------------------------------------------------ rândul și citirea
def pas(con, acum: int, emis: int) -> dict | None:
    """La fiecare cotație orară nouă (chemat din contabilitate_pereche.pas): un rând în `cont_cotatie` (append-only)."""
    con.executescript(SCHEMA)
    if not _exista(con, "pol_decizii") or not _exista(con, "spread_istoric"):
        return None
    u = con.execute("SELECT MAX(ts) FROM spread_istoric").fetchone()[0]
    if u is None or con.execute("SELECT 1 FROM cont_cotatie WHERE ts = ?", (int(u),)).fetchone():
        return None
    r = raport(con, acum_ms=emis)
    con.execute("INSERT OR IGNORE INTO cont_cotatie VALUES (?,?,?,?,?)", (int(u), int(emis), VERSIUNE, int(r.get("durata_ms") or 0),
                                                                     json.dumps(r, default=str, ensure_ascii=False)))
    con.commit()
    return r


def ultimul(con) -> dict | None:
    if not _exista(con, "cont_cotatie"):
        return None
    r = con.execute("SELECT ts, creat_la, raport FROM cont_cotatie ORDER BY ts DESC LIMIT 1").fetchone()
    if not r:
        return None
    d = json.loads(r[2])
    d["rand_ts"], d["scris_la"] = int(r[0]), int(r[1])
    return d


def rezumat(con) -> dict | None:
    """Pentru `/api/firma`: textul ultimului rând."""
    u = ultimul(con)
    return None if u is None else {"versiune": u.get("versiune"), "scris_la": u.get("scris_la"), "text": u.get("text")}


def din_motor(engine, live: bool = False) -> dict:
    """`/api/cotatie`: ultimul rând salvat; `live=1` = raportul calculat acum (numai citire)."""
    db = Path(engine.store.path)
    con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True, timeout=10)
    try:
        out = {"ultimul": ultimul(con)}
        if live:
            out["acum"] = raport(con)
        return out
    finally:
        con.close()
