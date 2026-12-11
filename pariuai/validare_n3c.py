"""[LAB] N3c (rularea 30): continuarea preînregistrată a N3 pe E07 / E01 / E03. Versiunea `n3c-1`.

N3 (`validare_n3`, n3-1) a arătat, pe cele 41 de poziții ale martorului `coord-ctl-1` din reluare, că pierderea vine din
DIRECȚIA intrărilor luate în afara sesiunii bursei americane (89,2% mișcare la mijloc, 10,8% execuție). Ipoteza e formată
pe aceleași date, deci aici se îngheață ÎNAINTE de datele noi două variante, măsurate pe aceleași decizii ale martorului:

  * `coord-ctl-3` — intră NUMAI cu intrarea în sesiune (L–V 14:30–21:00 UTC); deciziile din afara ei se refuză.
    Taie tranzacții, deci e o MĂSURĂTOARE (nu o regulă de producție): trebuie să bată tăierea aleatoare la același număr
    (1.000 de refuzuri aleatoare, sămânță fixă, percentila ≤ 5).
  * `coord-ctl-4` — aceleași decizii, aceeași latură și pondere, dar intrarea din afara sesiunii se AMÂNĂ la prima bară
    orară din sesiune (cel mult 72 h: vineri seara → luni 15:00), cu ieșirea după 6 h de la intrarea amânată. Numărul de
    tranzacții NU scade. Eticheta e `lab_scenarii` la (bara amânată, simbol), h = 6 (aceleași cotații Kraken și același
    cost). Fără etichetă la bara amânată → `cotatie_lipsa`: varianta păstrează poziția martorului. Martorul amânării:
    1.000 de amânări aleatoare cu ACELEAȘI întârzieri (aceleași ore, aceeași mulțime), puse pe tot atâtea poziții alese la
    întâmplare dintre toate (sămânță fixă): arată dacă ajută sesiunea sau doar amânarea.

Metrica principală: diferența de P&L net ZILNIC variantă − ctl-1 în USD (capital 10.000, mărimea = ponderea CRO; ziua =
ieșirea fiecărei poziții), bootstrap staționar pe blocuri de 5 zile. Familia {ctl-2 (din N3), ctl-3, ctl-4} se ajustează
Holm (p unilateral din bootstrapul centrat, `validare.spa_holm`; se raportează și SPA Hansen).
Criteriul, fixat acum: o variantă adaugă valoare numai dacă, pe setul `preinregistrat` (decizii prospective cu
T ≥ `creat_la` al rândului ei din `acad_experimente`), are ≥ 14 zile, LCB 95% al diferenței zilnice > 0, p Holm ≤ 0,05 ȘI
percentila față de martorul ei aleator ≤ 5; altfel „neconcludent” (sub 14 zile „insuficient”).
Seturile `prospectiv`, `toate` (cu reluarea) și `toate_birourile` sunt exploratorii. LONG și SHORT separat.

Numai citire din `acad_decizii`, `acad_coord_x`, `lab_scenarii`, `spread_istoric` (prin `validare_n3`); scrie doar
rândurile `ID3` și `ID4` din `acad_experimente` (preînregistrarea o dată, rezultatul când se schimbă datele). Nu schimbă
nicio decizie, poziție, mărime, limită sau cont. Fără viitor: intră numai deciziile cu T + 7 h ≤ acum ȘI, la cele amânate,
bara amânată + 7 h ≤ acum (aceleași decizii pentru toate variantele); etichetele cu ts + 6 h ≤ acum."""
from __future__ import annotations

import hashlib
import json

import numpy as np
import pandas as pd

from . import validare
from . import validare_n3 as n3

VERSIUNE = "n3c-1"
ID3 = "N3c-ctl3-E07-E01-E03-intrare-in-sesiune-n3c-1"
ID4 = "N3c-ctl4-E07-E01-E03-intrare-amanata-la-sesiune-n3c-1"
H, ZI, HC, CAPITAL = n3.H, n3.ZI, n3.HC, n3.CAPITAL
AMANARE_MAX_H = 72
SEMINTE, SAMANTA = 1000, 20261211
REPLICI, BLOC_ZILE, ZILE_MIN = 4000, 5, 14
ALFA, PERCENTILA_MAX = 0.05, 5.0
FAMILIE = ("ctl2", "ctl3", "ctl4")
REGULI = {"versiune": VERSIUNE, "id3": ID3, "id4": ID4, "martor": n3.MARTOR, "h": HC, "birouri": list(n3.BIROURI),
          "capital": CAPITAL, "sesiune": "L–V 14:30–21:00 UTC (validare_n3.clasa)",
          "ctl3": "refuză intrările cu clasa intrării ≠ sesiune",
          "ctl4": f"intrarea din afara sesiunii amânată la prima bară orară din sesiune (≤ {AMANARE_MAX_H} h), ieșire la +6 h; "
                  "aceeași latură și pondere; fără etichetă → poziția martorului (cotatie_lipsa)",
          "eticheta": "lab_scenarii h=6 la bara intrării (net_long_pb / net_short_pb)",
          "martor_ctl3": f"{SEMINTE} refuzuri aleatoare de același număr, sămânța {SAMANTA}",
          "martor_ctl4": f"{SEMINTE} amânări aleatoare cu aceleași întârzieri pe tot atâtea poziții, sămânța {SAMANTA}",
          "metrica": "P&L net zilnic variantă − ctl-1 (USD), ziua = ieșirea, bootstrap staționar bloc 5 zile",
          "familie": "Holm pe {ctl-2 (N3), ctl-3, ctl-4}, p unilateral din bootstrapul centrat; SPA Hansen raportat",
          "criteriu": f"≥ {ZILE_MIN} zile pe setul preînregistrat, LCB 95% > 0, p Holm ≤ {ALFA:g} și percentila ≤ {PERCENTILA_MAX:g}"}
AMPRENTA_REGULI = hashlib.sha256(json.dumps(REGULI, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]
IPOTEZA3 = ("Pierderea coord-ctl-1 pe E07/E01/E03 vine din direcția intrărilor luate în afara sesiunii americane: "
            "coord-ctl-3, care intră numai în sesiune, pierde mai puțin decât ctl-1 și decât aceeași tăiere la întâmplare")
IPOTEZA4 = ("Aceleași decizii, cu intrarea din afara sesiunii amânată la prima bară din sesiune (coord-ctl-4), pierd mai "
            "puțin decât ctl-1, fără să taie tranzacții, și mai puțin decât aceleași amânări puse la întâmplare")


def prima_bara_sesiune(ts: int):
    """Prima bară orară ≥ ts aflată în sesiune (L–V 14:30–21:00 UTC), cel mult AMANARE_MAX_H mai târziu; altfel None."""
    t = int(ts)
    for _ in range(AMANARE_MAX_H + 1):
        if n3.clasa(t) == "sesiune":
            return t
        t += H
    return None


def _etichete(con, cerute: pd.DataFrame, acum: int) -> dict:
    """{(ts, symbol): (net_long_pb, net_short_pb)} din `lab_scenarii` h = 6, numai etichete maturizate (ts + 6 h ≤ acum)."""
    if cerute.empty:
        return {}
    t0, t1 = int(cerute["t"].min()), int(cerute["t"].max())
    sy = sorted(cerute["symbol"].unique())
    L = pd.read_sql("SELECT ts, symbol, net_long_pb, net_short_pb FROM lab_scenarii WHERE h = ? AND ts >= ? AND ts <= ? "
                    "AND ts + ? <= ? AND symbol IN (%s)" % ",".join("?" * len(sy)), con,
                    params=(HC, t0, t1, HC * H, int(acum), *sy))
    L = L[np.isfinite(L[["net_long_pb", "net_short_pb"]].astype(float)).all(axis=1)]
    return {(int(t), s): (float(a), float(b)) for t, s, a, b in L.itertuples(index=False)}


def _pozitii(con, acum: int, birouri) -> pd.DataFrame:
    P = n3._pozitii(con, acum, birouri)
    if P.empty:
        return P
    P = P.copy()
    P["t4"] = [int(t) if c == "sesiune" else prima_bara_sesiune(t) for t, c in zip(P["ts"], P["c_in"])]
    # aceleași decizii pentru toate variantele: la cele amânate, bara amânată trebuie să fie maturizată (+ 7 h ≤ acum)
    ok = [t4 is not None and int(t4) + (HC + 1) * H <= int(acum) for t4 in P["t4"]]
    P = P[ok].reset_index(drop=True)
    if P.empty:
        return P
    P["t4"] = P["t4"].astype("int64")
    P["amanare_h"] = (P["t4"] - P["ts"]) // H
    E = _etichete(con, pd.DataFrame({"t": P["t4"], "symbol": P["symbol"]}), acum)
    n4, et4 = [], []
    for t4, s, sens, net, am in zip(P["t4"], P["symbol"], P["sens"], P["net"], P["amanare_h"]):
        if am == 0:
            n4.append(float(net)); et4.append("fara_amanare")
            continue
        e = E.get((int(t4), s))
        if e is None:
            n4.append(float(net)); et4.append("cotatie_lipsa")
        else:
            n4.append(e[0] if sens > 0 else e[1]); et4.append("amanat")
    P["net4"], P["eticheta4"] = n4, et4
    P["ref3"] = P["c_in"] != "sesiune"
    P["usd4"] = CAPITAL * P["w"] * P["net4"] / 1e4
    P["zi4"] = np.where(P["eticheta4"] == "amanat", (P["t4"] + HC * H) // ZI, P["zi"])
    return P


def _r(x, nd=2):
    return n3._r(x, nd)


def _zilnic(P: pd.DataFrame) -> pd.DataFrame:
    """Zile × {ctl1, ctl2, ctl3, ctl4}: P&L net zilnic în USD (ziua = ieșirea fiecărei poziții)."""
    a = pd.DataFrame({"zi": P["zi"], "ctl1": P["usd"], "ctl2": np.where(P["refuz"], 0.0, P["usd"]),
                      "ctl3": np.where(P["ref3"], 0.0, P["usd"]), "ctl4": 0.0})
    b = pd.DataFrame({"zi": P["zi4"], "ctl1": 0.0, "ctl2": 0.0, "ctl3": 0.0, "ctl4": P["usd4"]})
    return pd.concat([a, b]).groupby("zi").sum().sort_index()


def _sens(g: pd.DataFrame) -> dict:
    if g.empty:
        return {"n": 0}
    return {"n": int(len(g)), "ctl1_pb": _r(g["net"].mean(), 1), "ctl4_pb": _r(g["net4"].mean(), 1),
            "ctl3_pastrate": int((~g["ref3"]).sum()),
            "ctl3_pb": _r(g.loc[~g["ref3"], "net"].mean(), 1) if (~g["ref3"]).any() else None,
            "ctl1_usd": _r(g["usd"].sum()), "ctl3_usd": _r(g.loc[~g["ref3"], "usd"].sum()), "ctl4_usd": _r(g["usd4"].sum())}


def _martor_ctl4(con, P: pd.DataFrame, acum: int, seed: int) -> dict:
    """Aceleași întârzieri (mulțimea orelor de amânare a ctl-4) puse pe tot atâtea poziții alese la întâmplare."""
    am = P.loc[P["eticheta4"] == "amanat", "amanare_h"].to_numpy("int64")
    k, n = int(len(am)), int(len(P))
    if k == 0 or n == 0:
        return {"amanate": k, "percentila_fata_de_aleator": None}
    dist = np.unique(am)
    cer = pd.DataFrame([(int(t) + int(d) * H, s) for t, s in zip(P["ts"], P["symbol"]) for d in dist], columns=["t", "symbol"])
    E = _etichete(con, cer, acum)
    di = {int(d): j for j, d in enumerate(dist)}
    M = np.empty((n, len(dist)))                      # USD al poziției i amânate cu dist[j] (fără etichetă → martorul)
    for i, (t, s, sens, w, u) in enumerate(zip(P["ts"], P["symbol"], P["sens"], P["w"], P["usd"])):
        for d, j in di.items():
            e = E.get((int(t) + d * H, s))
            M[i, j] = u if e is None else CAPITAL * w * (e[0] if sens > 0 else e[1]) / 1e4
    usd = P["usd"].to_numpy(float)
    baza = float(usd.sum())
    rng = np.random.default_rng(seed)
    jam = np.array([di[int(d)] for d in am])
    tot = np.empty(SEMINTE)
    for r in range(SEMINTE):
        idx = rng.permutation(n)[:k]
        tot[r] = baza + float((M[idx, rng.permutation(jam)] - usd[idx]).sum())
    obs = float(P["usd4"].sum())
    return {"amanate": k, "aleator_usd_medie": _r(tot.mean()), "ctl4_usd": _r(obs),
            "percentila_fata_de_aleator": _r(float((tot >= obs).mean() * 100), 1)}


def _set(con, P: pd.DataFrame, acum: int, seed: int = SAMANTA) -> dict:
    if P.empty:
        return {"stare": "fara_date"}
    D = _zilnic(P)
    Dif = pd.DataFrame({c: D[c] - D["ctl1"] for c in FAMILIE})
    sh = validare.spa_holm(Dif, reps=REPLICI, bloc=BLOC_ZILE, seed=seed, alfa=ALFA)
    out = {"pozitii": int(len(P)), "zile": int(len(D)), "long": int((P["sens"] > 0).sum()), "short": int((P["sens"] < 0).sum()),
           "ctl1_usd": _r(D["ctl1"].sum()), "ctl1_pb_pozitie": _r(P["net"].mean(), 1),
           "spa_p": _r(sh["spa_p"], 4), "cel_mai_bun": sh["cel_mai_bun"],
           "long_short": {"long": _sens(P[P["sens"] > 0]), "short": _sens(P[P["sens"] < 0])}}
    usd = P["usd"].to_numpy(float)
    # ctl-3: refuză intrările din afara sesiunii; martorul = refuzul aleator de același număr
    R = P[P["ref3"]]
    k = int(len(R))
    c3 = {"refuzate": k, "pastrate": int(len(P) - k), "taie_tranzactii_pct": _r(k / len(P) * 100, 1),
          "ctl3_usd": _r(D["ctl3"].sum()), "ctl3_pb_pozitie": _r(P.loc[~P["ref3"], "net"].mean(), 1) if k < len(P) else None,
          "refuzate_pb": _r(R["net"].mean(), 1) if k else None,
          "evitate_usd": _r(-R.loc[R["net"] < 0, "usd"].sum()), "ratate_usd": _r(R.loc[R["net"] > 0, "usd"].sum())}
    if 0 < k < len(P):
        rng = np.random.default_rng(seed)
        idx = np.argsort(rng.random((SEMINTE, len(P))), axis=1)[:, :k]
        c3["percentila_fata_de_aleator"] = _r(float((usd[idx].sum(axis=1) <= float(R["usd"].sum())).mean() * 100), 1)
    else:
        c3["percentila_fata_de_aleator"] = None
    # ctl-4: intrarea amânată la prima bară din sesiune; martorul = aceleași întârzieri puse la întâmplare
    c4 = {"amanate": int((P["eticheta4"] == "amanat").sum()), "cotatie_lipsa": int((P["eticheta4"] == "cotatie_lipsa").sum()),
          "fara_amanare": int((P["eticheta4"] == "fara_amanare").sum()), "tranzactii": int(len(P)),
          "amanare_mediana_h": _r(P.loc[P["eticheta4"] == "amanat", "amanare_h"].median(), 1),
          "ctl4_usd": _r(D["ctl4"].sum()), "ctl4_pb_pozitie": _r(P["net4"].mean(), 1),
          "amanate_ctl1_pb": _r(P.loc[P["eticheta4"] == "amanat", "net"].mean(), 1),
          "amanate_ctl4_pb": _r(P.loc[P["eticheta4"] == "amanat", "net4"].mean(), 1)}
    c4.update({kk: v for kk, v in _martor_ctl4(con, P, acum, seed).items() if kk not in ("ctl4_usd",)})
    c2 = {"refuzate": int(P["refuz"].sum()), "ctl2_usd": _r(D["ctl2"].sum())}
    for nume, c in (("ctl2", c2), ("ctl3", c3), ("ctl4", c4)):
        c["diferenta_zilnica"] = n3._interval(Dif[nume].to_numpy(float), seed)
        c["p"], c["holm_p"] = _r(sh["p"].get(nume), 4), _r(sh["holm_p"].get(nume), 4)
    for nume, c in (("ctl3", c3), ("ctl4", c4)):
        di, pc = c["diferenta_zilnica"], c.get("percentila_fata_de_aleator")
        if di["stare"] == "insuficient":
            c["verdict"] = f"insuficient ({len(D)} din {ZILE_MIN} zile)"
        elif (di["lcb95"] is not None and di["lcb95"] > 0 and c["holm_p"] is not None and c["holm_p"] <= ALFA
              and pc is not None and pc <= PERCENTILA_MAX):
            c["verdict"] = f"{nume}_adauga_valoare"
        else:
            c["verdict"] = "neconcludent"
    c3["nota"] = "ctl-3 taie tranzacții: e numai măsurătoare; varianta posibilă pentru producție e ctl-4 (amânarea)"
    out["ctl2_minus_ctl1"], out["ctl3_minus_ctl1"], out["ctl4_minus_ctl1"] = c2, c3, c4
    return out


def calculeaza(con, acum: int, creat_la: int = None) -> dict:
    """Calculul complet (funcție pură pe registru; nu scrie nimic)."""
    rez = {"versiune": VERSIUNE, "id3": ID3, "id4": ID4, "reguli": AMPRENTA_REGULI, "acum": int(acum), "creat_la": creat_la,
           "birouri": list(n3.BIROURI), "capital_usd": CAPITAL}
    for t in ("acad_decizii", "acad_coord_x", "lab_scenarii", "spread_istoric"):
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone():
            rez.update(stare="fara_tabele", lipsa=t)
            return rez
    P = _pozitii(con, acum, n3.BIROURI)
    rez["n_pozitii"] = int(len(P))
    rez["date_sha"] = hashlib.sha256(json.dumps([int(len(P)), _r(P["net"].sum(), 4) if len(P) else 0,
                                                 _r(P["net4"].sum(), 4) if len(P) else 0,
                                                 int(P["ts"].max()) if len(P) else 0, creat_la]).encode()).hexdigest()[:12]
    if P.empty:
        rez["toate"] = rez["prospectiv"] = rez["preinregistrat"] = {"stare": "fara_date"}
    else:
        rez["toate"] = _set(con, P, acum)
        pr = P[P["prov"] != "replay"].reset_index(drop=True)
        rez["prospectiv"] = _set(con, pr, acum) if len(pr) else {"stare": "fara_date"}
        pi = pr[pr["ts"] >= int(creat_la)] if creat_la is not None and len(pr) else pr.iloc[0:0]
        rez["preinregistrat"] = _set(con, pi.reset_index(drop=True), acum) if len(pi) else {
            "stare": "fara_date", "nota": "încă nicio decizie maturizată luată după preînregistrare"}
    A = _pozitii(con, acum, None)
    rez["toate_birourile"] = _set(con, A, acum) if len(A) else {"stare": "fara_date"}
    p = rez.get("preinregistrat", {})
    rez["verdict"] = {"ctl3": p.get("ctl3_minus_ctl1", {}).get("verdict", "fara_date"),
                      "ctl4": p.get("ctl4_minus_ctl1", {}).get("verdict", "fara_date")}
    return rez


def preinregistreaza(con, acum: int) -> int:
    """Rândurile `ID3` și `ID4` din `acad_experimente`, scrise O SINGURĂ DATĂ (INSERT OR IGNORE): ipoteza, regulile
    înghețate cu amprenta lor și criteriul. Întoarce `creat_la` (cel mai târziu dintre cele două)."""
    con.execute(n3.DDL)
    comp = (f"coord-ctl-1 față de ctl-3 / ctl-4 pe aceleași decizii E07/E01/E03; familia Holm ctl-2, ctl-3, ctl-4; "
            f"reguli {VERSIUNE} amprenta {AMPRENTA_REGULI}")
    for iid, ip, fac in ((ID3, IPOTEZA3, "intrarea numai în sesiunea americană (refuz în rest)"),
                         (ID4, IPOTEZA4, "intrarea din afara sesiunii amânată la prima bară din sesiune")):
        con.execute("INSERT OR IGNORE INTO acad_experimente VALUES (?,?,?,?,?,?,?,NULL)",
                    (iid, ip, fac, comp, REGULI["criteriu"] + "; altfel neconcludent: varianta rămâne în umbră",
                     int(acum), "in_desfasurare"))
    r = con.execute("SELECT MAX(creat_la) FROM acad_experimente WHERE id IN (?, ?)", (ID3, ID4)).fetchone()
    return int(r[0]) if r and r[0] is not None else int(acum)


_CACHE: dict = {}


def pas(store, acum: int) -> dict:
    """O dată pe bară, din laborator: preînregistrarea (o dată), apoi recalculează numai când s-au maturizat decizii
    sau etichete noi; scrie rezultatul în rândurile `ID3` / `ID4` doar când datele s-au schimbat."""
    lacat = getattr(store, "_lock", None)
    if lacat is None:
        return _pas(getattr(store, "conn", store), acum)
    with lacat:
        return _pas(getattr(store, "conn", store), acum)


def _pas(con, acum: int) -> dict:
    for t in ("acad_decizii", "acad_coord_x", "lab_scenarii", "spread_istoric"):
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone():
            return {"stare": "fara_tabele", "lipsa": t}
    creat = preinregistreaza(con, acum)
    c = con.execute("SELECT COUNT(*), MAX(ts) FROM acad_decizii WHERE stare = 'complete' AND h = ? AND model = ? "
                    "AND ts + ? <= ?", (HC, n3.MARTOR, (HC + 1) * H, int(acum))).fetchone()
    cheie = (id(con), c[0], c[1], con.execute("SELECT MAX(ts) FROM lab_scenarii WHERE h = ? AND ts + ? <= ?",
                                              (HC, HC * H, int(acum))).fetchone()[0], creat)
    if _CACHE.get("cheie") == cheie:
        return _CACHE["rez"]
    rez = calculeaza(con, acum, creat)
    js = json.dumps(rez, ensure_ascii=False, default=str)
    for iid in (ID3, ID4):
        vechi = con.execute("SELECT rezultat FROM acad_experimente WHERE id = ?", (iid,)).fetchone()
        try:
            v = json.loads(vechi[0]) if vechi and vechi[0] else {}
        except Exception:                            # noqa: BLE001
            v = {}
        if v.get("date_sha") != rez.get("date_sha") or v.get("versiune") != VERSIUNE:
            con.execute("UPDATE acad_experimente SET rezultat = ? WHERE id = ?", (js, iid))
    con.commit()
    _CACHE.update(cheie=cheie, rez=rez)
    return rez
