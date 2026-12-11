"""[LAB] K3 — registrul încercărilor companiei (ResearchTrial) și campion / candidat pe fiecare birou, cu martor aleator,
martor simplu și cash pe FIECARE birou; raportul zilnic e semnat cu amprentele codului, ale datelor și ale regulilor.

Numai citește registrele companiei (`comp_oportunitati` = campionul v1, `comp_candidati` = candidații v2, `comp_manifest`
= universul biroului la T) și etichetele M3 (`lab_scenarii`). Scrie doar în tabelele lui, toate append-only
(INSERT OR IGNORE): `comp_trials` (identitatea încercării: model × birou × orizont × codul modelului × configurația),
`comp_trial_evaluari` (o fotografie pe zi a cifrelor și a verdictului fiecărei încercări) și `comp_audit` (semnătura
zilnică a raportului: un rezultat slab nu mai poate fi rescris). Nu schimbă nicio decizie, idee, portofoliu sau limită.

Pe fiecare birou, pentru fiecare model și orizont, pe fiecare bară în care modelul are idei cu etichetă:
  - netul modelului = media netă a ideilor lui (toate ideile: selecția biroului; cele „cu avantaj” raportate separat);
  - martorul aleator: aceleași sensuri și același număr de idei, instrumente trase fără înlocuire din universul eligibil
    al biroului la T, 500 de replici cu traiectorii întregi și numere aleatoare comune pe birou × bară × orizont;
  - martorul simplu: generația existentă pe birou (primele K LONG și ultimele K SHORT după ansamblu, același univers);
  - cash: 0; campionul (la candidații cu același orizont): campionul pe aceleași bare ale biroului.
Diferențele se fac pe zile (media barelor zilei), cu bootstrap staționar pe blocuri de zile (lungimea medie 5) și Holm pe
TOATE încercările din registru, separat pe fiecare comparație. Sub 14 zile verdictul e „insuficient”.
Fără viitor: o bară intră numai cu eticheta sosită; universul e cel de la T (manifestul; pentru barele de dinainte de
manifest, reconstituit din fotografia deciziei și cotația M3 a barei, marcat „reconstituit”).

k3-2 (rularea 23 [LAB], K3 partea 2) — fereastra sigilată a fiecărei încercări: dezvoltarea = zilele încheiate ale
încercării (cel puțin 14; cifrele, p-urile Holm și verdictul se calculează NUMAI pe ele). La prima trecere a TUTUROR
comparațiilor, dezvoltarea se îngheață (`comp_trial_dezvoltare`, o singură dată), iar următoarele 7 zile cu etichete devin
fereastra sigilată: nicio cifră din ea până nu s-a maturizat; atunci e consultată o singură dată (`comp_trial_sigiliu`,
INSERT OR IGNORE: a doua rulare citește rezultatul scris) și confirmă semnul pe date nefolosite: net > 0, peste aleator,
peste simplu și, la candidații de 6 h, peste campion. Zilele de după sunt numai monitorizare (fără verdict). O
dezvoltare care nu trece crește zi de zi (mai multă putere statistică); trecerile din noroc ale privirilor repetate le
oprește sigiliul. Regulile k3-1 rămân înghețate (`REGULI_K3_1`), iar
fotografiile vechi rămân pe versiunea lor."""
from __future__ import annotations

import hashlib
import inspect
import json
import time

import numpy as np
import pandas as pd

from .company import desks as _desks
from .company import registry as _registry
from .validare_examen import _df, _exec, _f, _many, bootstrap_zile, holm

H = 3_600_000
ZI = 24 * H
VERSIUNE = "k3-2"
SEED = 20261213
CAMPION = (_desks.MODEL_ID, 6)
COST_FIX_PB = 16.0

# Regulile, înghețate ÎNAINTEA primei evaluări; amprenta e verificată de test (o schimbare cere versiune nouă: k3-2 …)
REGULI_K3_1 = {
    "versiune": "k3-1",
    "unitatea": "birou × model × orizont; pe bară, media netă a ideilor modelului cu etichetă (toate ideile)",
    "etichete": "lab_scenarii: net pe mijloc după costuri, la orizontul ideii",
    "campion": "specialist-ridge-v1, 6 h, pe fiecare birou",
    "martori": {
        "aleator": "aceleași sensuri și număr, LONG și SHORT separat, fără înlocuire din universul eligibil al biroului la T; "
                   "500 de replici; numere aleatoare comune pe birou × bară × orizont; fără alegere = nu se aplică",
        "simplu": "generația existentă pe birou: primele K LONG și ultimele K SHORT după ansamblu (sensuri separate), același univers",
        "cash": "0",
        "campion": "candidații cu același orizont: campionul pe aceleași bare ale biroului",
    },
    "replici_aleator": 500,
    "bootstrap": 2000,
    "bloc_zile_medie": 5,
    "alfa": 0.05,
    "corectie": "Holm pe toate încercările registrului, separat pe fiecare comparație",
    "zile_minime": 14,
    "campion_cu_avantaj": "față de aleator, de simplu și de cash: toate cu p Holm < alfa",
    "promovabil_pe_birou": "candidat: față de campion, de aleator, de simplu și de cash, toate cu p Holm < alfa",
}
AMPRENTA_K3_1 = hashlib.sha1(json.dumps(REGULI_K3_1, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]

# k3-2: aceleași martori și aceeași statistică, plus fereastra sigilată a fiecărei încercări (înghețate înaintea primei
# ferestre maturizate: azi cea mai veche încercare are 4 din cele 14 zile de dezvoltare)
REGULI_K3 = {
    **{k: v for k, v in REGULI_K3_1.items() if k not in ("campion_cu_avantaj", "promovabil_pe_birou")},
    "versiune": VERSIUNE,
    "zile_minime": 14,
    "zile_sigilate": 7,
    "zi_incheiata": "zi UTC cu bare etichetate, urmată de o zi cu etichete sau trecută de h + 30 h (etichetele sosesc în ordine)",
    "dezvoltare": "toate zilele încheiate ale încercării (cel puțin 14), până la prima trecere a tuturor comparațiilor; "
                  "la prima trecere fereastra se îngheață (comp_trial_dezvoltare, o singură dată)",
    "fereastra_sigilata": "următoarele 7 zile cu etichete de după dezvoltarea înghețată; nicio cifră din ele înainte de consultare",
    "maturizare_sigiliu_h": "h + 30 (sau etichete într-o zi de după fereastra sigilată)",
    "campion_cu_avantaj": "dezvoltarea: față de aleator, de simplu și de cash, toate cu p Holm < alfa; sigiliul confirmă: "
                          "net > 0, Δ față de aleator > 0 și față de simplu > 0",
    "promovabil_pe_birou": "candidat: dezvoltarea față de campion, de aleator, de simplu și de cash, toate cu p Holm < alfa; "
                           "sigiliul confirmă: net > 0 și Δ > 0 față de fiecare comparație aplicabilă",
    "sigiliu": "consultat o singură dată (INSERT OR IGNORE), numai după ce dezvoltarea trece toate comparațiile",
    "dupa_sigiliu": "numai monitorizare, fără verdict",
}
AMPRENTA = hashlib.sha1(json.dumps(REGULI_K3, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]
_REGULI = {"k3-1": (REGULI_K3_1, AMPRENTA_K3_1), VERSIUNE: (REGULI_K3, AMPRENTA)}
COMPARATII = ("aleator", "simplu", "cash", "campion")

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS comp_trials (trial_id TEXT PRIMARY KEY, parent_trial TEXT, model TEXT, desk TEXT, h INTEGER, "
    "rol TEXT, ipoteza TEXT, hiperparametri TEXT, cod_sha TEXT, config_sha TEXT, date_def TEXT, reguli TEXT, seed INTEGER, "
    "de_la INTEGER, inregistrat_la INTEGER)",
    "CREATE TABLE IF NOT EXISTS comp_trial_evaluari (trial_id TEXT, zi TEXT, calculat_la INTEGER, de_la INTEGER, "
    "pana_la INTEGER, zile INTEGER, bare INTEGER, idei INTEGER, date_sha TEXT, metrici TEXT, verdict TEXT, motiv TEXT, "
    "PRIMARY KEY (trial_id, zi))",
    "CREATE TABLE IF NOT EXISTS comp_audit (zi TEXT PRIMARY KEY, calculat_la INTEGER, reguli TEXT, cod_sha TEXT, "
    "date_sha TEXT, raport_sha TEXT, n_incercari INTEGER, rezumat TEXT)",
    "CREATE TABLE IF NOT EXISTS comp_trial_dezvoltare (trial_id TEXT PRIMARY KEY, versiune TEXT, reguli TEXT, "
    "trecut_la INTEGER, de_la INTEGER, pana_la INTEGER, zile INTEGER, bare INTEGER, rezultat TEXT)",
    "CREATE TABLE IF NOT EXISTS comp_trial_sigiliu (trial_id TEXT PRIMARY KEY, versiune TEXT, reguli TEXT, "
    "consultat_la INTEGER, de_la INTEGER, pana_la INTEGER, zile INTEGER, bare INTEGER, verdict TEXT, rezultat TEXT)",
)

_V1 = ("_x", "_fit", "Specialisti", "propune")
_V2 = ("ranguri_bara", "cost_estimat_pb", "treapta_rata", "transmisie_invatata", "funding_estimat_pb", "SpecialistV2",
       "prag_invatat", "propune_v2")
_HP_V1 = ("INTRARI", "K_CONTRACTIE", "RIDGE", "TOP", "SPREAD_MAX")
_HP_V2 = ("VOCI_V2", "COST_FIX_PB", "FUNDING_TRANSMIS", "RIDGE_V2", "PRAGURI_V2", "MIN_IDEI_PRAG", "MIN_BARE_PRAG", "T_PRAG",
          "MIN_BARE_V2", "CLIP_V2", "TOP", "SPREAD_MAX")


def asigura(src) -> None:
    for s in SCHEMA:
        _exec(src, s)


def _sha(b) -> str:
    return hashlib.sha256(b if isinstance(b, bytes) else str(b).encode("utf-8")).hexdigest()


def _sursa(nume) -> str:
    out = []
    for n in nume:
        o = getattr(_desks, n, None)
        if o is None:
            continue
        try:
            out.append(inspect.getsource(o))
        except (OSError, TypeError):
            out.append(repr(o))
    return "\n".join(out)


def identitate(model: str, desk: str, h: int) -> dict:
    """Identitatea încercării: codul modelului (sursa funcțiilor lui), configurația (hiperparametrii) și ipoteza."""
    v1 = model == _desks.MODEL_ID
    hp = {k: getattr(_desks, k, None) for k in (_HP_V1 if v1 else _HP_V2)}
    hp = {k: (list(v) if isinstance(v, tuple) else v) for k, v in hp.items()}
    hp.update({"orizont_h": int(h), "antrenare": "walk-forward: la T, numai scenarii cu ts + h ≤ T",
               "validare": "umbră live, din prima bară cu idei", "test": "nesigilat (sigiliul companiei: pasul următor)"})
    cod = _sha(_sursa(_V1 if v1 else _V2))[:16]
    cfg = _sha(json.dumps({"model": model, "desk": desk, "h": int(h), "hp": hp}, sort_keys=True, ensure_ascii=False,
                          default=str))[:16]
    if v1:
        ip = ("Specialistul ridge al biroului (ansamblu, rang, rețea; contracție spre companie) alege 2 LONG + 2 SHORT "
              "cu netul după costuri pozitiv la 6 h.")
    elif model.startswith("specialist-v2"):
        ip = (f"Selecția pe mișcarea relativă (fără factorul comun), net așteptat = selecție − cost − funding cunoscute "
              f"la decizie; prag «nu intra» învățat; orizont {int(h)} h.")
    else:
        ip = f"Modelul {model} pe biroul {desk}, orizont {int(h)} h."
    tid = _sha(f"{model}|{desk}|{int(h)}|{cod}|{cfg}")[:16]
    return {"trial_id": tid, "model": model, "desk": desk, "h": int(h),
            "rol": "campion" if (model, int(h)) == CAMPION else "candidat", "ipoteza": ip,
            "hiperparametri": json.dumps(hp, ensure_ascii=False, sort_keys=True, default=str), "cod_sha": cod,
            "config_sha": cfg}


# ------------------------------------------------------------------------------------------------ datele
def _idei(src) -> pd.DataFrame:
    cols = ["ts", "model", "desk", "symbol", "sens", "h", "experiment"]
    parti = []
    for sql in ("SELECT ts, ? AS model, desk, symbol, sens, h, experiment FROM comp_oportunitati",
                "SELECT ts, model, desk, symbol, sens, h, experiment FROM comp_candidati"):
        try:
            d = _df(src, sql, (_desks.MODEL_ID,) if "?" in sql else ())
        except Exception:                                  # noqa: BLE001 (tabelul nu există încă)
            continue
        if len(d):
            parti.append(d[cols])
    if not parti:
        return pd.DataFrame(columns=cols)
    d = pd.concat(parti, ignore_index=True)
    d = d[d["desk"].notna() & d["symbol"].notna()].copy()
    for c in ("ts", "sens", "h", "experiment"):
        d[c] = pd.to_numeric(d[c], errors="coerce").fillna(0).astype(np.int64)
    return d


def _etichete(src, t0: int, t1: int, ore) -> pd.DataFrame:
    q = ",".join("?" * len(ore))
    e = _df(src, f"SELECT ts, symbol, h, sp0, sp1, net_long_pb, net_short_pb FROM lab_scenarii WHERE ts BETWEEN ? AND ? "
                 f"AND h IN ({q}) AND net_long_pb IS NOT NULL AND net_short_pb IS NOT NULL", (int(t0), int(t1), *ore))
    for c in ("ts", "h"):
        e[c] = e[c].astype(np.int64)
    return e


def _univers(src, bare) -> pd.DataFrame:
    """Universul eligibil al fiecărui birou la T: `comp_manifest` (scris la bară) sau, pentru barele de dinainte,
    reconstituit din fotografia deciziei (ansamblul) și cotația M3 a barei (spreadul la intrare), ca la orchestrare."""
    bare = sorted({int(b) for b in bare})
    if not bare:
        return pd.DataFrame(columns=["ts", "symbol", "desk", "ansamblu", "sursa"])
    t0, t1 = bare[0], bare[-1]
    try:
        m = _df(src, "SELECT ts, symbol, desk, ansamblu FROM comp_manifest WHERE eligibil = 1 AND ts BETWEEN ? AND ?",
                (t0, t1))
    except Exception:                                      # noqa: BLE001
        m = pd.DataFrame(columns=["ts", "symbol", "desk", "ansamblu"])
    m["ts"] = m["ts"].astype(np.int64)
    m["sursa"] = "la T"
    lipsa = sorted(set(bare) - set(m["ts"].unique().tolist()))
    if lipsa:
        r = _df(src, "SELECT d.ts, d.symbol, d.ansamblu, s.sp0 FROM lab_scenarii_decizie d LEFT JOIN lab_scenarii s "
                     "ON s.ts = d.ts AND s.symbol = d.symbol AND s.h = 1 WHERE d.ts BETWEEN ? AND ? AND d.ansamblu IS NOT NULL",
                (lipsa[0], lipsa[-1]))
        r["ts"] = r["ts"].astype(np.int64)
        r = r[r["ts"].isin(lipsa) & (pd.to_numeric(r["sp0"], errors="coerce") < _desks.SPREAD_MAX)].copy()
        r["desk"] = r["symbol"].map(_registry.birou)
        r = r[r["desk"].notna()]
        r["sursa"] = "reconstituit"
        m = pd.concat([m, r[["ts", "symbol", "desk", "ansamblu", "sursa"]]], ignore_index=True)
    return m


# ------------------------------------------------------------------------------------------------ evaluarea
def _rng(desk: str, ts: int, h: int):
    s = int(hashlib.sha1(f"{SEED}|{desk}|{int(ts)}|{int(h)}".encode()).hexdigest()[:8], 16)
    return np.random.default_rng(s)


def _serii(idei: pd.DataFrame, et: pd.DataFrame, univ: pd.DataFrame, R: int) -> dict:
    """Pe fiecare încercare (model, birou, h): seria pe bare a modelului și a martorilor (aleator: medie + replici).
    Martorii aleg ca biroul: LONG și SHORT separat, fiecare fără înlocuire din universul eligibil la T (un instrument poate
    fi și în LONG, și în SHORT, ca la `desks.propune`). Fără alegere (universul ≤ ideile pe un sens): martor „nu se aplică”."""
    if idei.empty or et.empty:
        return {}
    E = et.set_index(["ts", "symbol", "h"])
    nl, ns = E["net_long_pb"].to_dict(), E["net_short_pb"].to_dict()
    cost = (COST_FIX_PB + 1e4 * (E["sp0"].astype(float) + E["sp1"].astype(float)) / 2).to_dict()
    eth = {k: dict(zip(g["symbol"], zip(g["net_long_pb"].astype(float), g["net_short_pb"].astype(float))))
           for k, g in et.groupby(["ts", "h"])}
    u0 = univ.assign(_a=pd.to_numeric(univ["ansamblu"], errors="coerce")).drop_duplicates(["ts", "desk", "symbol"])
    u0 = u0.sort_values(["ts", "desk", "_a", "symbol"], kind="mergesort", na_position="last")
    U = {(int(k[0]), k[1]): g["symbol"].tolist() for k, g in u0.groupby(["ts", "desk"], sort=False)}
    cache: dict = {}

    def martori(ts, desk, h):
        k = (ts, desk, h)
        if k not in cache:
            u, e = U.get((ts, desk)), eth.get((ts, h))
            if u is None or e is None:
                cache[k] = None
            else:
                sym = [x for x in u if x in e]
                L = np.array([e[x][0] for x in sym], float)
                S = np.array([e[x][1] for x in sym], float)
                rng = _rng(desk, ts, h)
                n = len(sym)
                pL = np.argsort(rng.random((R, n)), axis=1)
                pS = np.argsort(rng.random((R, n)), axis=1)
                cache[k] = (L, S, pL, pS)              # L, S în ordinea crescătoare a ansamblului
        return cache[k]

    out = {}
    for (model, desk, h), g in idei.groupby(["model", "desk", "h"]):
        h = int(h)
        rows = []
        for ts, b in g.groupby("ts"):
            ts = int(ts)
            v, sens, cst, exp = [], [], [], []
            for sym, s, x in zip(b["symbol"], b["sens"], b["experiment"]):
                k = (ts, sym, h)
                val = (nl if s > 0 else ns).get(k)
                if val is None or val != val:
                    continue
                v.append(float(val)); sens.append(1 if s > 0 else -1); cst.append(cost.get(k, np.nan)); exp.append(int(x))
            if not v:
                continue
            v, sens = np.array(v), np.array(sens)
            kl, ks = int((sens > 0).sum()), int((sens < 0).sum())
            r = {"ts": ts, "net": float(v.mean()), "n": len(v), "kl": kl, "ks": ks,
                 "sum_l": float(v[sens > 0].sum()), "sum_s": float(v[sens < 0].sum()),
                 "cost": float(np.nanmean(cst)) if np.isfinite(cst).any() else None,
                 "n_av": int(len(exp) - sum(exp)), "sum_av": float(v[np.array(exp) == 0].sum()),
                 "aleator": None, "rep": None, "simplu": None}
            mt = martori(ts, desk, h)
            if mt is not None and len(mt[0]) > max(kl, ks):
                L, S, pL, pS = mt
                rep = (L[pL[:, :kl]].sum(axis=1) + S[pS[:, :ks]].sum(axis=1)) / (kl + ks)
                r["rep"] = rep
                r["aleator"] = float(rep.mean())
                r["simplu"] = float((L[::-1][:kl].sum() + S[:ks].sum()) / (kl + ks))
            rows.append(r)
        if rows:
            out[(model, desk, h)] = rows
    return out


def _zilnic(ts, v) -> np.ndarray:
    s = pd.Series(np.asarray(v, float), index=np.asarray(ts, np.int64) // ZI)
    return s.groupby(level=0).mean().to_numpy(float)


def _metrici(rows: list, camp: dict | None, seed: int) -> dict:
    ts = np.array([r["ts"] for r in rows], np.int64)
    net = np.array([r["net"] for r in rows], float)
    n_idei = int(sum(r["n"] for r in rows))
    kl, ks = sum(r["kl"] for r in rows), sum(r["ks"] for r in rows)
    zile = len(np.unique(ts // ZI))
    m = {"zile": zile, "bare": int(len(rows)), "idei": n_idei, "de_la": int(ts.min()), "pana_la": int(ts.max()),
         "net_pb_idee": _f(sum(r["net"] * r["n"] for r in rows) / n_idei),
         "net_pb_bara": _f(net.mean()),
         "long": {"idei": int(kl), "net_pb": _f(sum(r["sum_l"] for r in rows) / kl) if kl else None},
         "short": {"idei": int(ks), "net_pb": _f(sum(r["sum_s"] for r in rows) / ks) if ks else None},
         "cost_pb": _f(np.nanmean([r["cost"] for r in rows if r["cost"] is not None])) if any(
             r["cost"] is not None for r in rows) else None}
    nav = sum(r["n_av"] for r in rows)
    m["cu_avantaj"] = {"idei": int(nav), "net_pb": _f(sum(r["sum_av"] for r in rows) / nav) if nav else None}
    z = _zilnic(ts, net)
    zz = pd.Series(z)
    m["top5_zile_pb"] = [_f(x) for x in zz.sort_values(ascending=False).head(5)]
    b = bootstrap_zile(z, seed)
    m["cash"] = {"zile": b["zile"], "dif": _f(b["medie"]), "lim_jos": _f(b["lim_jos"]), "p": b["p"]}
    # aleator și simplu: pe barele cu martor
    for nume in ("aleator", "simplu"):
        idx = [i for i, r in enumerate(rows) if r[nume] is not None]
        if not idx:      # universul biroului nu lasă nicio alegere (≤ ideile pe un sens): martorul nu se aplică
            m[nume] = {"zile": 0, "dif": None, "lim_jos": None, "p": None, "nu_se_aplica": True}
            continue
        d = np.array([rows[i]["net"] - rows[i][nume] for i in idx], float)
        b = bootstrap_zile(_zilnic(ts[idx], d), seed + (1 if nume == "aleator" else 2))
        m[nume] = {"zile": b["zile"], "bare": len(idx), "dif": _f(b["medie"]), "lim_jos": _f(b["lim_jos"]), "p": b["p"],
                   "net_martor_pb": _f(np.mean([rows[i][nume] for i in idx]))}
        if nume == "aleator":
            # percentila pe traiectoria întreagă (fiecare zi cântărește la fel), față de cele 500 de replici
            zi = ts[idx] // ZI
            c = pd.Series(zi).map(pd.Series(zi).value_counts()).to_numpy(float)
            w = 1.0 / (len(np.unique(zi)) * c)
            rep = np.vstack([rows[i]["rep"] for i in idx])          # bare × replici
            traj = w @ rep
            mod = float(w @ net[idx])
            m[nume]["percentila"] = _f(100.0 * float(np.mean(traj < mod)), 1)
    if camp:
        idx = [i for i, r in enumerate(rows) if r["ts"] in camp]
        if idx:
            d = np.array([rows[i]["net"] - camp[rows[i]["ts"]] for i in idx], float)
            b = bootstrap_zile(_zilnic(ts[idx], d), seed + 3)
            m["campion"] = {"zile": b["zile"], "bare": len(idx), "dif": _f(b["medie"]), "lim_jos": _f(b["lim_jos"]),
                            "p": b["p"]}
    return m


def _ferestre(rows: list, acum: int, h: int, pana_la: int | None = None) -> tuple:
    """(dezvoltarea, fereastra sigilată, toate zilele) ale încercării, în zile UTC. Fără dezvoltare înghețată: toate
    zilele încheiate, fără sigiliu. Cu dezvoltarea înghețată la `pana_la`: zilele dinainte și următoarele 7 zile."""
    z = np.sort(np.unique(np.array([r["ts"] for r in rows], np.int64) // ZI))
    if pana_la is None:
        dev = {int(d) for d in z if (z > d).any() or int(acum) >= (int(d) + 1) * ZI + (int(h) + 30) * H}
        return dev, set(), z
    e = int(pana_la) // ZI
    return {int(d) for d in z if d < e}, {int(d) for d in z[z >= e][:int(REGULI_K3["zile_sigilate"])]}, z


def _gata(zile: set, toate: np.ndarray, n: int, acum: int, h: int) -> bool:
    """Fereastra (dezvoltarea sau sigiliul) are toate zilele și e maturizată: etichete într-o zi de după ea sau
    h + 30 h trecute de la sfârșitul ei (etichetele sosesc în ordine, cu descărcarea orară)."""
    if len(zile) < n:
        return False
    ultima = max(zile)
    return bool((toate > ultima).any()) or int(acum) >= (ultima + 1) * ZI + (int(h) + 30) * H


def _consulta_sigiliul(x: dict, rows: list, sig: set, camp: dict | None, seed: int, acum: int) -> dict:
    """Singura consultare a ferestrei sigilate: semnul pe date nefolosite la dezvoltare (estimări punctuale, ca la
    examen-2: 7 zile nu dau semnificație, dau confirmarea semnului)."""
    rs = [r for r in rows if r["ts"] // ZI in sig]
    m = _metrici(rs, camp, seed + 7) if rs else None
    cond = {}
    if m:
        cond["net"] = (m["cash"].get("dif") or 0) > 0
        for c in ("aleator", "simplu") + (("campion",) if x["rol"] == "candidat" and x["h"] == CAMPION[1] else ()):
            r = m.get(c)
            if r is None or r.get("nu_se_aplica"):
                continue
            cond[c] = (r.get("dif") or 0) > 0
    ok = bool(m) and all(cond.values())
    if x["rol"] == "candidat":
        verdict = "promovabil_pe_birou" if ok else "respins_la_sigiliu"
    else:
        verdict = "campion_cu_avantaj" if ok else "campion_fara_avantaj_la_sigiliu"
    return {"versiune": VERSIUNE, "reguli": AMPRENTA, "consultat_la": int(acum), "de_la": int(min(sig)) * ZI,
            "pana_la": (int(max(sig)) + 1) * ZI, "zile": len(sig), "bare": len(rs), "conditii": cond, "verdict": verdict,
            "metrici": m}


def evalueaza(src, acum: int | None = None, versiune: str = VERSIUNE, sigilii: dict | None = None,
              dezvoltari: dict | None = None) -> dict:
    """Toate încercările (model × birou × orizont) cu cifrele lor, p-urile Holm pe tot registrul și verdictele.
    k3-2: cifrele și verdictul numai pe dezvoltare (zilele încheiate; înghețată la prima trecere). `dezvoltari` și
    `sigilii` = ce s-a scris deja (trial_id → rezultat); trecerile și consultările noi sunt în `dezvoltari_noi` și
    `sigilii_noi` (le scrie `pas`, o singură dată)."""
    acum = int(acum if acum is not None else time.time() * 1000)
    reguli, amprenta = _REGULI[versiune]
    k1 = versiune == "k3-1"
    sigilii, dezvoltari = dict(sigilii or {}), dict(dezvoltari or {})
    idei = _idei(src)
    idei = idei[idei["ts"] + idei["h"] * H <= acum]
    if idei.empty:
        return {"versiune": versiune, "amprenta": amprenta, "incercari": [], "date_sha": None, "sigilii_noi": [],
                "dezvoltari_noi": []}
    et = _etichete(src, int(idei["ts"].min()), int(idei["ts"].max()), sorted(idei["h"].unique().tolist()))
    univ = _univers(src, idei["ts"].unique())
    seri = _serii(idei, et, univ, int(reguli["replici_aleator"]))
    toate = {(r.model, r.desk, int(r.h)) for r in idei[["model", "desk", "h"]].drop_duplicates().itertuples()}
    tid = {k: identitate(*k) for k in toate}
    # ferestrele fiecărei încercări (k3-1: toate zilele sunt „dezvoltare”, fără sigiliu)
    fer = {}
    for key, rows in seri.items():
        if k1:
            z = np.unique(np.array([r["ts"] for r in rows], np.int64) // ZI)
            fer[key] = (set(z.tolist()), set(), z)
        else:
            dz = dezvoltari.get(tid[key]["trial_id"])
            fer[key] = _ferestre(rows, acum, key[2], dz["pana_la"] if dz else None)
    camp = {}
    for (model, desk, h), rows in seri.items():
        if (model, h) == CAMPION:
            camp[desk] = {r["ts"]: r["net"] for r in rows}
    inc = []
    for key in sorted(toate):
        model, desk, h = key
        idt = tid[key]
        rows = [r for r in seri[key] if r["ts"] // ZI in fer[key][0]] if key in seri else None
        seed = int(idt["trial_id"][:8], 16)
        cmp_c = camp.get(desk) if (idt["rol"] == "candidat" and h == CAMPION[1]) else None
        met = _metrici(rows, cmp_c, seed) if rows else None
        x = {**idt, "metrici": met}
        if not k1:
            dev, sig, zile = fer.get(key, (set(), set(), np.array([], np.int64)))
            dz = dezvoltari.get(idt["trial_id"])
            x["fereastra"] = {"zile_dezvoltare": len(dev), "inghetata": dz is not None,
                              "dezvoltare": [int(min(dev)) * ZI, (int(max(dev)) + 1) * ZI] if dev else None,
                              "zile_sigilate_disponibile": len(sig),
                              "zile_dupa_sigiliu": int((zile > max(sig)).sum()) if sig else 0}
        inc.append(x)
    # Holm pe tot registrul, separat pe fiecare comparație (încercările fără cifre intră cu p = 1)
    m = len(inc)
    for c in COMPARATII:
        p = {i: x["metrici"][c]["p"] for i, x in enumerate(inc)
             if x["metrici"] and c in x["metrici"] and x["metrici"][c].get("p") is not None}
        adj = holm(p, m)
        for i in p:
            inc[i]["metrici"][c]["p_holm"] = _f(adj.get(i, 1.0), 4)
    a = reguli["alfa"]
    noi_sig, noi_dev = [], []
    for x in inc:
        x["verdict"], x["motiv"] = _verdict(x, a, reguli)
        if k1:
            continue
        key, t = (x["model"], x["desk"], x["h"]), x["trial_id"]
        if t in sigilii:                                   # consultat deja: se citește rezultatul scris, nu se recalculează
            s = sigilii[t]
            x["sigiliu"] = s
            x["verdict"], x["motiv"] = s["verdict"], "fereastra sigilată (consultată o singură dată): " + json.dumps(
                s.get("conditii"), ensure_ascii=False, sort_keys=True)
            continue
        if t in dezvoltari:                                # trecută și înghețată: Holm pe un registru mai mare nu o redeschide
            x["verdict"], x["motiv"] = ("trece_dezvoltarea_asteapta_sigiliul", "dezvoltarea a trecut toate comparațiile "
                                        f"({dezvoltari[t].get('zile')} zile, înghețată); urmează fereastra sigilată")
        if x["verdict"] != "trece_dezvoltarea_asteapta_sigiliul":
            x["sigiliu"] = {"stare": "sigilat (necitit)"}
            continue
        if t not in dezvoltari:                            # prima trecere: dezvoltarea se îngheață aici, o singură dată
            met = x["metrici"]
            pana = (int(max(fer[key][0])) + 1) * ZI
            dz = {"versiune": VERSIUNE, "reguli": AMPRENTA, "trecut_la": int(acum), "de_la": int(min(fer[key][0])) * ZI,
                  "pana_la": pana, "zile": int(met["zile"]), "bare": int(met["bare"]), "metrici": met}
            dezvoltari[t] = dz
            noi_dev.append((t, dz))
            fer[key] = _ferestre(seri[key], acum, x["h"], pana)
            x["fereastra"].update({"inghetata": True, "zile_sigilate_disponibile": len(fer[key][1])})
        dev, sig, zile = fer[key]
        if len(sig) >= int(reguli["zile_sigilate"]) and _gata(sig, zile, int(reguli["zile_sigilate"]), acum, x["h"]):
            cmp_c = camp.get(x["desk"]) if (x["rol"] == "candidat" and x["h"] == CAMPION[1]) else None
            s = _consulta_sigiliul(x, seri[key], sig, cmp_c, int(t[:8], 16), acum)
            noi_sig.append((t, s))
            sigilii[t] = s
            x["sigiliu"] = s
            x["verdict"], x["motiv"] = s["verdict"], "fereastra sigilată (prima și singura consultare): " + json.dumps(
                s["conditii"], ensure_ascii=False, sort_keys=True)
        else:
            x["sigiliu"] = {"stare": f"sigilat (necitit), {len(sig)}/{int(reguli['zile_sigilate'])} zile"}
    # amprenta datelor: ideile și etichetele folosite (aceleași date → aceeași amprentă)
    h1 = pd.util.hash_pandas_object(idei.sort_values(["ts", "model", "desk", "symbol", "sens"]).reset_index(drop=True),
                                    index=False).to_numpy()
    h2 = pd.util.hash_pandas_object(et.sort_values(["ts", "symbol", "h"])[["ts", "symbol", "h", "net_long_pb", "net_short_pb"]]
                                    .reset_index(drop=True), index=False).to_numpy()
    date_sha = _sha(h1.tobytes() + h2.tobytes())[:16]
    return {"versiune": versiune, "amprenta": amprenta, "incercari": inc, "date_sha": date_sha, "sigilii_noi": noi_sig,
            "dezvoltari_noi": noi_dev,
            "univers_reconstituit_bare": int(univ.loc[univ["sursa"] == "reconstituit", "ts"].nunique()),
            "univers_la_T_bare": int(univ.loc[univ["sursa"] == "la T", "ts"].nunique())}


def _verdict(x: dict, a: float, reguli: dict = None) -> tuple[str, str]:
    reguli = reguli or REGULI_K3
    met = x["metrici"]
    if not met:
        return "fara_date", "nicio idee cu etichetă încă"
    zmin = int(reguli["zile_minime"])
    k2 = reguli["versiune"] != "k3-1"
    if met["zile"] < zmin:
        return "insuficient", f"{met['zile']}/{zmin} zile" + (" încheiate de dezvoltare" if k2 else "")
    nevoie = ["aleator", "simplu", "cash"] + (["campion"] if x["rol"] == "candidat" else [])
    for c in nevoie:
        r = met.get(c)
        if r is not None and r.get("nu_se_aplica"):
            continue
        if r is None:
            return ("respins" if x["rol"] == "candidat" else "campion_fara_avantaj"), f"fără comparația «{c}»"
        if not (r.get("p_holm", 1.0) < a):
            return (("respins" if x["rol"] == "candidat" else "campion_fara_avantaj"),
                    f"nu bate «{c}»: Δ {r.get('dif')} pb/zi, limita de jos {r.get('lim_jos')}, p Holm {r.get('p_holm')}")
    if k2:
        return "trece_dezvoltarea_asteapta_sigiliul", "dezvoltarea trece toate comparațiile; urmează fereastra sigilată"
    return ("promovabil_pe_birou", "trece toate comparațiile") if x["rol"] == "candidat" else (
        "campion_cu_avantaj", "trece aleatorul, simplul și cash-ul")


# ------------------------------------------------------------------------------------------------ registrul și semnătura
def _cod_sha() -> str:
    return _sha(_sursa(_V1 + _V2) + "\n" + inspect.getsource(inspect.getmodule(evalueaza)))[:16]


def _rezumat(ev: dict) -> dict:
    inc = ev["incercari"]
    pe_birou = {}
    for x in inc:
        met = x["metrici"] or {}
        rand = {"model": x["model"], "h": x["h"], "trial_id": x["trial_id"], "rol": x["rol"], "verdict": x["verdict"],
                "motiv": x["motiv"], "zile": met.get("zile"), "idei": met.get("idei"), "net_pb_idee": met.get("net_pb_idee"),
                "long_pb": (met.get("long") or {}).get("net_pb"), "short_pb": (met.get("short") or {}).get("net_pb"),
                "cost_pb": met.get("cost_pb"),
                "vs_aleator_pb": (met.get("aleator") or {}).get("dif"),
                "percentila_aleator": (met.get("aleator") or {}).get("percentila"),
                "vs_simplu_pb": (met.get("simplu") or {}).get("dif"),
                "vs_campion_pb": (met.get("campion") or {}).get("dif")}
        if "fereastra" in x:
            rand["zile_dezvoltare"] = x["fereastra"]["zile_dezvoltare"]
            rand["sigiliu"] = (x.get("sigiliu") or {}).get("verdict") or (x.get("sigiliu") or {}).get("stare")
        pe_birou.setdefault(x["desk"], []).append(rand)
    cu_date = [x for x in inc if x["metrici"]]
    camp = [x for x in cu_date if x["rol"] == "campion"]
    cand6 = [x for x in cu_date if x["rol"] == "candidat" and x["metrici"].get("campion")]
    verd = {}
    for x in inc:
        verd[x["verdict"]] = verd.get(x["verdict"], 0) + 1
    pct = [x["metrici"]["aleator"].get("percentila") for x in camp if x["metrici"]["aleator"].get("percentila") is not None]
    fer = [x["fereastra"] for x in inc if "fereastra" in x]
    sg = [x.get("sigiliu") or {} for x in inc if "fereastra" in x]
    ferestre = {"incercari_cu_fereastra": len(fer),
                "dezvoltare_inghetata": sum(1 for f in fer if f["inghetata"]),
                "dezvoltari_inghetate_acum": len(ev.get("dezvoltari_noi") or []),
                "zile_dezvoltare_max": max((f["zile_dezvoltare"] for f in fer), default=0),
                "asteapta_sigiliul": sum(1 for x in inc if x["verdict"] == "trece_dezvoltarea_asteapta_sigiliul"),
                "sigilii_consultate": sum(1 for s in sg if s.get("verdict")),
                "sigilii_consultate_acum": len(ev.get("sigilii_noi") or []),
                "confirmate_la_sigiliu": sum(1 for s in sg if s.get("verdict") in ("promovabil_pe_birou", "campion_cu_avantaj")),
                "zile_sigilate_necitite": sum(f["zile_sigilate_disponibile"] for f, s in zip(fer, sg) if not s.get("verdict"))}
    return {
        "versiune": ev.get("versiune", VERSIUNE), "amprenta_reguli": ev.get("amprenta", AMPRENTA), "incercari": len(inc),
        "cu_cifre": len(cu_date), "ferestre": ferestre,
        "birouri_cu_martori": len({x["desk"] for x in cu_date if (x["metrici"].get("aleator") or {}).get("zile")}),
        "birouri_fara_alegere": sorted({x["desk"] for x in cu_date if (x["metrici"].get("aleator") or {}).get("nu_se_aplica")}),
        "verdicte": verd,
        "campion": {"birouri": len(camp),
                    "peste_aleator": sum(1 for x in camp if (x["metrici"]["aleator"].get("dif") or 0) > 0),
                    "peste_simplu": sum(1 for x in camp if (x["metrici"]["simplu"].get("dif") or 0) > 0),
                    "net_pozitiv": sum(1 for x in camp if (x["metrici"]["cash"].get("dif") or 0) > 0),
                    "percentila_mediana_aleator": _f(np.median(pct), 1) if pct else None},
        "candidati_h6_peste_campion": sum(1 for x in cand6 if (x["metrici"]["campion"].get("dif") or 0) > 0),
        "candidati_h6_cu_campion": len(cand6),
        "pe_birou": pe_birou,
        "date_sha": ev.get("date_sha"),
        "univers": {"la_T_bare": ev.get("univers_la_T_bare"), "reconstituit_bare": ev.get("univers_reconstituit_bare")},
    }


def inregistreaza(src, ev: dict, acum: int) -> int:
    """`comp_trials`: o încercare nouă = rând nou (INSERT OR IGNORE); `parent_trial` = încercarea anterioară a aceluiași
    model × birou × orizont (alt cod sau altă configurație). Întoarce câte încercări noi au intrat."""
    try:
        vechi = _df(src, "SELECT trial_id, model, desk, h, inregistrat_la FROM comp_trials")
    except Exception:                                      # noqa: BLE001
        vechi = pd.DataFrame(columns=["trial_id", "model", "desk", "h", "inregistrat_la"])
    ex = set(vechi["trial_id"])
    rows = []
    for x in ev["incercari"]:
        if x["trial_id"] in ex:
            continue
        v = vechi[(vechi["model"] == x["model"]) & (vechi["desk"] == x["desk"]) & (vechi["h"] == x["h"])]
        parinte = str(v.sort_values("inregistrat_la")["trial_id"].iloc[-1]) if len(v) else None
        de_la = (x["metrici"] or {}).get("de_la")
        rows.append((x["trial_id"], parinte, x["model"], x["desk"], int(x["h"]), x["rol"], x["ipoteza"], x["hiperparametri"],
                     x["cod_sha"], x["config_sha"], "lab_scenarii-1 (net pe mijloc după costuri)", ev.get("amprenta", AMPRENTA),
                     int(x["trial_id"][:8], 16), de_la, int(acum)))
    if rows:
        _many(src, "INSERT OR IGNORE INTO comp_trials VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    return len(rows)


def semneaza(src, ev: dict, acum: int) -> dict:
    """Fotografia zilei: cifrele fiecărei încercări (`comp_trial_evaluari`) și semnătura raportului (`comp_audit`), o
    singură dată pe zi UTC (INSERT OR IGNORE): o a doua rulare în aceeași zi nu poate rescrie un rezultat slab."""
    zi = time.strftime("%Y-%m-%d", time.gmtime(int(acum) / 1000))
    rez = _rezumat(ev)
    cod = _cod_sha()
    amp = ev.get("amprenta", AMPRENTA)
    corp = json.dumps({"rezumat": rez, "cod_sha": cod, "reguli": amp,
                       "metrici": {x["trial_id"]: x["metrici"] for x in ev["incercari"]}},
                      sort_keys=True, ensure_ascii=False, default=str)
    rows = []
    for x in ev["incercari"]:
        met = x["metrici"] or {}
        rows.append((x["trial_id"], zi, int(acum), met.get("de_la"), met.get("pana_la"), met.get("zile"), met.get("bare"),
                     met.get("idei"), ev.get("date_sha"), json.dumps(met, ensure_ascii=False, sort_keys=True, default=str),
                     x["verdict"], x["motiv"]))
    if rows:
        _many(src, "INSERT OR IGNORE INTO comp_trial_evaluari VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    _exec(src, "INSERT OR IGNORE INTO comp_audit VALUES (?,?,?,?,?,?,?,?)",
          (zi, int(acum), amp, cod, ev.get("date_sha"), _sha(corp), len(ev["incercari"]), corp))
    r = _df(src, "SELECT zi, calculat_la, raport_sha, date_sha, cod_sha FROM comp_audit WHERE zi = ?", (zi,))
    return {k: (None if v != v else v) for k, v in r.iloc[0].to_dict().items()} if len(r) else {}


def verifica_semnatura(src, zi: str) -> dict:
    """Auditul: raportul păstrat are aceeași amprentă ca la semnare (nu a fost rescris)."""
    r = _df(src, "SELECT raport_sha, rezumat FROM comp_audit WHERE zi = ?", (zi,))
    if r.empty:
        return {"zi": zi, "exista": False}
    return {"zi": zi, "exista": True, "intact": bool(_sha(str(r["rezumat"].iloc[0])) == str(r["raport_sha"].iloc[0]))}


def citeste_sigilii(src) -> dict:
    """Consultările ferestrei sigilate deja scrise (trial_id → rezultat): nu se mai recalculează niciodată."""
    try:
        d = _df(src, "SELECT trial_id, rezultat FROM comp_trial_sigiliu")
    except Exception:                                      # noqa: BLE001 (tabelul nu există încă)
        return {}
    return {str(t): json.loads(r) for t, r in zip(d["trial_id"], d["rezultat"])}


def citeste_dezvoltari(src) -> dict:
    """Dezvoltările înghețate la prima trecere (trial_id → rezultat): fereastra sigilată vine după `pana_la`."""
    try:
        d = _df(src, "SELECT trial_id, rezultat FROM comp_trial_dezvoltare")
    except Exception:                                      # noqa: BLE001 (tabelul nu există încă)
        return {}
    return {str(t): json.loads(r) for t, r in zip(d["trial_id"], d["rezultat"])}


def scrie_dezvoltari(src, noi: list) -> int:
    rows = [(tid, d["versiune"], d["reguli"], d["trecut_la"], d["de_la"], d["pana_la"], d["zile"], d["bare"],
             json.dumps(d, ensure_ascii=False, sort_keys=True, default=str)) for tid, d in noi]
    if rows:
        _many(src, "INSERT OR IGNORE INTO comp_trial_dezvoltare VALUES (?,?,?,?,?,?,?,?,?)", rows)
    return len(rows)


def scrie_sigilii(src, noi: list) -> int:
    """Prima și singura consultare (INSERT OR IGNORE): o a doua scriere a aceleiași încercări nu schimbă nimic."""
    rows = [(tid, s["versiune"], s["reguli"], s["consultat_la"], s["de_la"], s["pana_la"], s["zile"], s["bare"],
             s["verdict"], json.dumps(s, ensure_ascii=False, sort_keys=True, default=str)) for tid, s in noi]
    if rows:
        _many(src, "INSERT OR IGNORE INTO comp_trial_sigiliu VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
    return len(rows)


_CACHE: dict = {}


def pas(src, acum: int | None = None) -> dict:
    """O dată pe bară, din laborator: evaluarea (numai când s-au schimbat ideile sau etichetele), registrul, semnătura
    zilei. Întoarce rezumatul pentru `laborator.validare.k3`."""
    acum = int(acum if acum is not None else time.time() * 1000)
    asigura(src)
    cheie = None
    try:
        a = _df(src, "SELECT (SELECT COUNT(*) FROM comp_oportunitati) AS a, (SELECT COUNT(*) FROM comp_candidati) AS b, "
                     "(SELECT MAX(ts) FROM lab_scenarii) AS c, (SELECT COUNT(*) FROM lab_scenarii) AS d")
        cheie = tuple(None if v != v else v for v in a.iloc[0].tolist()) + (acum // ZI,)
    except Exception:                                      # noqa: BLE001
        pass
    if cheie is not None and _CACHE.get("cheie") == (id(src), cheie) and _CACHE.get("rez") is not None:
        return _CACHE["rez"]
    t0 = time.time()
    sig, dzv = citeste_sigilii(src), citeste_dezvoltari(src)
    ev = evalueaza(src, acum, VERSIUNE, sig, dzv)
    scrie_dezvoltari(src, ev.get("dezvoltari_noi") or [])
    scrie_sigilii(src, ev.get("sigilii_noi") or [])
    noi = inregistreaza(src, ev, acum)
    sem = semneaza(src, ev, acum) if ev["incercari"] else {}
    rez = {**_rezumat(ev), "incercari_noi": noi, "semnatura_zi": sem, "durata_s": round(time.time() - t0, 2),
           "calculat_la": acum}
    _CACHE.update({"cheie": (id(src), cheie), "rez": rez})
    return rez
