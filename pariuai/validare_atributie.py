"""[LAB] P4 (mandatul 04, §5) partea 1 — atribuția „cine adaugă efectiv valoare”, pe aceleași oportunități, la capital
inițial identic. Versiunea `p4-2` (partea 2: martorul „politica întreagă” și scăderea marcată orar la mijloc).

Ce îngheață înainte de evaluare (`REGULI`, cu amprenta lor): capitalul inițial (10.000 USD pentru fiecare politică),
orizontul (6 h), eticheta (netul pe mijloc din `lab_scenarii`, cu costul laboratorului și fundingul), universul fiecărui
birou la T (`acad_coord_x`), mărimea (ponderea CRO a poziției), ziua (ziua ieșirii, T + 6 h), tratamentul datelor lipsă
(o poziție fără etichetă nu intră la NICIO politică) și semințele (1.000 de traiectorii, fiecare cu sămânța fixată pe
bară, birou, model și tipul reperului; o bară nouă nu schimbă tragerile vechi).

Politicile, pe exact aceleași decizii maturizate (`acad_decizii`, stare `complete`, h = 6):
    martor          politica instalată (`coord-ctl-1`, regula simplă a companiei), cum a decis;
    g1              candidatul învățat (`coord-g1`), cum a decis;
    cost_funding    pozițiile fiecărei politici mutate pe instrumentul biroului cu povara cea mai mică la T
                    (R04 + s × R05, cunoscute la decizie), același sens, aceeași mărime;
    cash            0;
    aleator_activ   1.000 de traiectorii: același birou, bară, sens și mărime, instrument tras din universul la T
                    (fără înlocuire în aceeași decizie) — potrivit ca frecvență, expunere și sesiune;
    aleator_directie 1.000 de traiectorii: același instrument și aceeași mărime, sensul tras la întâmplare.
    aleator_politica (p4-2) 1.000 de traiectorii ale POLITICII ÎNTREGI: pe fiecare bară × birou decis de ambele modele
                    (inclusiv cele unde politica s-a abținut), intrarea se trage cu probabilitatea p = pozițiile politicii pe
                    birou / barele biroului (potrivit ca frecvență, deci și abținerea e trasă), instrumentul din universul la
                    T, sensul LONG cu ponderea LONG a politicii pe birou, mărimea = mărimea medie a politicii pe birou.
                    Sămânța e fixată pe bară, birou, model („politica”); p se recalculează pe setul evaluat.

Scăderea maximă marcată ORAR la mijloc (p4-2): fiecare poziție e marcată în fiecare oră din cele 6 la mijlocul Kraken
(`lab_scenarii` h = 1, cumulat), cu costul întreg la intrare (valoarea de lichidare) și fundingul pro rata; la ora 6
intră netul exact. O oră fără etichetă h = 1 → interpolare liniară a mișcării de 6 h (numărată în `fara_traseu`).

Atribuția: întâi SELECȚIA (aceeași execuție, aceeași etichetă), apoi separat EXECUȚIA: netul se descompune exact în
mișcare (direcția, pe mijloc) + funding + cost (spread, alunecare, comision), iar costul se mai aplică o dată la 1,5× și
2× (numai componenta de cost, fără dubla scădere a spreadului). Metrica principală: diferența de P&L net ZILNIC în USD la
capital inițial identic, cu intervalul 95% din bootstrap staționar pe blocuri de zile (5); sub 14 zile „insuficient”.
Separat: profitul absolut, randamentul, scăderea maximă pe P&L-ul realizat zilnic, expunerea, rotația, LONG / SHORT.
E07 / E01 / E03 (acțiuni tokenizate): orizontul care atinge sesiunea bursei americane (L–V 14:30–21:00 UTC) față de cel
din afara ei, cu pierderea descompusă în direcție, cost și funding. Contribuția fiecărui birou: contrafactual „cu / fără
birou” pe aceleași oportunități (aditiv la ponderi fixe, fără realocarea CRO), afișat separat de contribuțiile contabile.

Setul `prospectiv` exclude deciziile de reluare (`provenienta = 'replay'`, barele reluării din 10.12), cum cere
mandatul 03 pentru examenul final; `toate` le include. O fotografie pe fiecare stare nouă a datelor se scrie în
`lab_atributie` (append-only, INSERT OR IGNORE). Nu schimbă nicio decizie, nicio poziție, niciun cont; nu citește viitorul:
intră doar deciziile cu T + (h + 1) h ≤ acum, iar eticheta doar dacă ts + h ≤ acum."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
import zlib

import numpy as np
import pandas as pd

from . import validare

VERSIUNE = "p4-2"
H = 3_600_000
ZI = 24 * H
HC = 6
SEMINTE = 1000
CAPITAL = 10_000.0
BLOC_ZILE = 5
ZILE_MIN = 14
SOCURI = (1.5, 2.0)
MARTOR = "coord-ctl-1"
CANDIDAT = "coord-g1"
BIROURI_SESIUNE = ("E07", "E01", "E03")
SESIUNE_UTC = (14.5, 21.0)        # bursa americană, ora de iarnă (decembrie): 9:30–16:00 ET
REPLICI = 4000
REGULI = {"versiune": VERSIUNE, "h": HC, "seminte": SEMINTE, "capital": CAPITAL, "bloc_zile": BLOC_ZILE,
          "zile_min": ZILE_MIN, "socuri_cost": list(SOCURI), "martor": MARTOR, "candidat": CANDIDAT,
          "ziua": "ieșirea (T + h)", "eticheta": "lab_scenarii h=6, mijloc, cost laborator + funding",
          "lipsa": "fără etichetă → poziția nu intră la nicio politică", "sesiune_utc": list(SESIUNE_UTC),
          "birouri_sesiune": list(BIROURI_SESIUNE), "replici_bootstrap": REPLICI,
          "aleator_politica": "p = poziții / bare pe birou, sens după ponderea LONG, mărimea medie; sămânța pe bară",
          "scadere_orara": "mijloc h=1 cumulat, cost întreg la intrare, funding pro rata, netul exact la ora 6"}
AMPRENTA_REGULI = hashlib.sha256(json.dumps(REGULI, sort_keys=True).encode()).hexdigest()[:12]

DDL = ["""CREATE TABLE IF NOT EXISTS lab_atributie (zi TEXT, date_sha TEXT, versiune TEXT, reguli TEXT, calculat_la INTEGER,
          n_decizii INTEGER, n_pozitii INTEGER, zile INTEGER, rezultat TEXT, PRIMARY KEY (zi, date_sha))"""]


def _samanta(ts: int, desk: str, model: str, tip: str) -> list[int]:
    return [int(ts) // H, zlib.crc32(desk.encode()), zlib.crc32(model.encode()), zlib.crc32(tip.encode())]


def in_sesiune(ts: int, h: int = HC) -> bool:
    """Orizontul [T, T + h] atinge sesiunea bursei americane (L–V, 14:30–21:00 UTC)?"""
    a, b = int(ts), int(ts) + h * H
    z0 = a // ZI
    for z in range(z0, b // ZI + 1):
        if (z + 3) % 7 >= 5:                         # 1.1.1970 a fost joi: (z + 3) % 7 → 0 luni … 6 duminică
            continue
        s0, s1 = z * ZI + int(SESIUNE_UTC[0] * H), z * ZI + int(SESIUNE_UTC[1] * H)
        if a < s1 and b > s0:
            return True
    return False


def descompune(s: int, brut: float, fund: float, net: float) -> tuple:
    mis = s * float(brut)
    fun = -s * float(fund)
    return mis, fun, float(net) - mis - fun


def _date(con, acum: int):
    D = pd.read_sql("SELECT ts, desk, model, pozitii, provenienta FROM acad_decizii WHERE stare = 'complete' AND desk != '-' "
                    "AND h = ? AND ts + ? <= ? AND model IN (?, ?)", con,
                    params=(HC, (HC + 1) * H, int(acum), MARTOR, CANDIDAT))
    if D.empty:
        return D, pd.DataFrame(), pd.DataFrame()
    t0, t1 = int(D["ts"].min()), int(D["ts"].max())
    L = pd.read_sql("SELECT ts, symbol, brut_pb, fund_pb, net_long_pb, net_short_pb FROM lab_scenarii WHERE h = ? AND ts >= ? "
                    "AND ts <= ? AND ts + ? <= ?", con, params=(HC, t0, t1, HC * H, int(acum)))
    X = pd.read_sql("SELECT ts, desk, symbol, cost, fund FROM acad_coord_x WHERE ts >= ? AND ts <= ?", con, params=(t0, t1))
    return D, L, X


def _pozitii(D, lab, univ, seminte):
    """Pentru fiecare poziție aprobată și etichetată: componentele politicii, ale regulii cost/funding și ale celor două
    repere aleatoare (seminte × 3: mișcare, funding, cost)."""
    P, RA, RD = [], [], []
    for ts, desk, model, pj, prov in D.itertuples(index=False):
        try:
            poz = json.loads(pj or "[]")
        except Exception:                            # noqa: BLE001
            poz = []
        poz = [p for p in poz if float(p.get("w_cro", 0) or 0) > 0 and (int(ts), p.get("symbol")) in lab]
        g = univ.get((int(ts), desk))
        if not poz or g is None or g.empty:
            continue
        sy = g["symbol"].tolist()
        E = np.array([lab[(int(ts), s)] for s in sy], float)                    # brut, fund, nl, ns
        k = len(poz)
        rng = np.random.default_rng(_samanta(ts, desk, model, "activ"))
        idx = (np.argsort(rng.random((seminte, len(sy))), axis=1)[:, :k] if k <= len(sy)
               else rng.integers(0, len(sy), size=(seminte, k)))
        rngd = np.random.default_rng(_samanta(ts, desk, model, "directie"))
        sd = np.where(rngd.random((seminte, k)) < 0.5, 1, -1)
        cst = pd.to_numeric(g["cost"], errors="coerce")
        cst = cst.fillna(cst.median() if cst.notna().any() else 0.0).to_numpy(float)
        fnd = pd.to_numeric(g["fund"], errors="coerce").fillna(0.0).to_numpy(float)
        for q, p in enumerate(poz):
            s, w = (1 if int(p["sens"]) > 0 else -1), float(p["w_cro"])
            b, f, nl, ns = lab[(int(ts), p["symbol"])]
            mis, fun, cos = descompune(s, b, f, nl if s > 0 else ns)
            j = int(np.lexsort((np.array(sy), cst + s * fnd))[0])
            cb, cf, cnl, cns = E[j]
            cmis, cfun, ccos = descompune(s, cb, cf, cnl if s > 0 else cns)
            P.append({"ts": int(ts), "desk": desk, "model": model, "symbol": p["symbol"], "sens": s, "w": w,
                      "prov": prov or "", "zi": (int(ts) + HC * H) // ZI, "sesiune": in_sesiune(int(ts)),
                      "mis": mis, "fun": fun, "cost": cos, "cf_mis": cmis, "cf_fun": cfun, "cf_cost": ccos})
            a = E[idx[:, q]]
            net_a = np.where(s > 0, a[:, 2], a[:, 3])
            RA.append(np.column_stack([s * a[:, 0], -s * a[:, 1], net_a - s * a[:, 0] + s * a[:, 1]]))
            sdq = sd[:, q]
            net_d = np.where(sdq > 0, nl, ns)
            RD.append(np.column_stack([sdq * b, -sdq * f, net_d - sdq * b + sdq * f]))
    if not P:
        return pd.DataFrame(), None, None
    return pd.DataFrame(P), np.stack(RA, axis=1), np.stack(RD, axis=1)        # seminte × poziții × 3


def _traseu(con, D, acum: int) -> dict:
    """Etichetele de 1 h (mijloc) pentru marcajul orar al pozițiilor: (ts, symbol) → brut_pb, doar cele încheiate."""
    if D.empty:
        return {}
    t0, t1 = int(D["ts"].min()), int(D["ts"].max()) + (HC - 1) * H
    L1 = pd.read_sql("SELECT ts, symbol, brut_pb FROM lab_scenarii WHERE h = 1 AND ts >= ? AND ts <= ? AND ts + ? <= ?",
                     con, params=(t0, t1, H, int(acum)))
    return {(int(t), s): float(b) for t, s, b in L1.itertuples(index=False) if b is not None and np.isfinite(b)}


def _sloturi(D, lab, univ) -> list:
    """Barele × birourile decise de ambele modele, cu universul etichetat la T: locurile unde politica putea intra sau
    se putea abține (martorul „politica întreagă”)."""
    S = []
    for (ts, desk), g in D.groupby(["ts", "desk"], sort=True):
        u = univ.get((int(ts), desk))
        if u is None or u.empty:
            continue
        E = np.array([lab[(int(ts), s)] for s in u["symbol"].tolist()], float)
        prov = str(g["provenienta"].iloc[0] or "")
        S.append({"ts": int(ts), "desk": desk, "prov": prov, "zi": (int(ts) + HC * H) // ZI, "E": E})
    return S


def _aleator_politica(Pm, S, model: str, zi0: int, T: int, seminte: int):
    """1.000 de traiectorii ale politicii întregi pe aceleași locuri (inclusiv abținerea): seminte × T în USD și
    numărul de intrări pe traiectorie."""
    xr = np.zeros((seminte, T))
    cnt = np.zeros(seminte)
    par = {}
    nloc = {}
    for sl in S:
        nloc[sl["desk"]] = nloc.get(sl["desk"], 0) + 1
    for dk, gi in Pm.groupby("desk"):
        n = int(len(gi))
        if n and nloc.get(dk):
            par[dk] = (min(1.0, n / nloc[dk]), float((gi["sens"] > 0).mean()), float(gi["w"].mean()))
    for sl in S:
        pr = par.get(sl["desk"])
        if pr is None:
            continue
        p, q, w = pr
        rng = np.random.default_rng(_samanta(sl["ts"], sl["desk"], model, "politica"))
        u, j, v = rng.random(seminte), rng.integers(0, len(sl["E"]), size=seminte), rng.random(seminte)
        intra = u < p
        net = np.where(v < q, sl["E"][j, 2], sl["E"][j, 3])
        t = int(sl["zi"]) - zi0
        if 0 <= t < T:
            xr[:, t] += np.where(intra, CAPITAL * w * net / 1e4, 0.0)
        cnt += intra
    return xr, cnt, par


def scadere_orara(Pm, traseu: dict) -> tuple:
    """Scăderea maximă (%) a capitalului marcat ORAR la mijloc: costul întreg la intrare, mișcarea cumulată din
    etichetele h = 1, fundingul pro rata, netul exact la ora 6. Întoarce (scăderea %, poziții fără traseu complet)."""
    if Pm is None or len(Pm) == 0:
        return 0.0, 0
    ts = Pm["ts"].to_numpy(np.int64)
    t_start = int(ts.min())
    N = int((ts.max() - t_start) // H) + HC + 1
    inc = np.zeros(N)
    fara = 0
    for t, sym, s, w, mis, fun, cos in Pm[["ts", "symbol", "sens", "w", "mis", "fun", "cost"]].itertuples(index=False):
        cum, m = 0.0, []
        for k in range(HC - 1):
            b1 = traseu.get((int(t) + k * H, sym))
            if b1 is None:
                break
            cum += s * b1
            m.append(cum)
        if len(m) < HC - 1:
            fara += 1
            m = [mis * (k + 1) / HC for k in range(HC - 1)]
        v = [cos] + [cos + m[k - 1] + fun * k / HC for k in range(1, HC)] + [mis + fun + cos]
        i0 = int((int(t) - t_start) // H)
        f = CAPITAL * float(w) / 1e4
        prev = 0.0
        for k, val in enumerate(v):
            inc[i0 + k] += f * (val - prev)
            prev = val
    eq = CAPITAL + np.cumsum(inc)
    varf = np.maximum.accumulate(np.concatenate([[CAPITAL], eq]))[1:]
    return float(((varf - eq) / varf).max() * 100), fara


def _usd(w, pb) -> np.ndarray:
    return CAPITAL * np.asarray(w, float) * np.asarray(pb, float) / 1e4


def _zilnic(zi_idx: np.ndarray, usd: np.ndarray, T: int) -> np.ndarray:
    """P&L zilnic în USD (T zile; zilele fără poziții = 0, politica întreagă, inclusiv abținerea). usd: (..., poziții)."""
    usd = np.asarray(usd, float)
    if usd.ndim == 1:
        return np.bincount(zi_idx, weights=usd, minlength=T)
    out = np.zeros(usd.shape[:-1] + (T,))
    for t in range(T):
        m = zi_idx == t
        if m.any():
            out[..., t] = usd[..., m].sum(axis=-1)
    return out


def _metrici(x: np.ndarray, w: np.ndarray, sens: np.ndarray, usd: np.ndarray, T: int, ore: float) -> dict:
    cum = CAPITAL + np.cumsum(x)
    varf = np.maximum.accumulate(np.concatenate([[CAPITAL], cum]))[1:]
    mdd = float(((varf - cum) / varf).max() * 100) if len(cum) else 0.0
    return {"total_usd": round(float(x.sum()), 2), "randament_pct": round(float(x.sum()) / CAPITAL * 100, 3),
            "medie_zi_usd": round(float(x.mean()), 2) if T else None, "scadere_max_pct_realizat": round(mdd, 3),
            "pozitii": int(len(w)), "expunere_medie": round(float((w * HC).sum() / ore), 4) if ore > 0 else None,
            "rotatie_zi": round(float(2 * w.sum() / T), 4) if T else None,
            "long": {"pozitii": int((sens > 0).sum()), "usd": round(float(usd[sens > 0].sum()), 2)},
            "short": {"pozitii": int((sens < 0).sum()), "usd": round(float(usd[sens < 0].sum()), 2)}}


def _interval(d: np.ndarray, seed: int) -> dict:
    d = np.asarray(d, float)
    T = len(d)
    if T < 2:
        return {"medie_zi_usd": round(float(d.mean()), 2) if T else None, "jos": None, "sus": None, "lcb95": None,
                "zile": T, "stare": "insuficient"}
    mb = validare.medii_bootstrap(d, REPLICI, BLOC_ZILE, seed)[:, 0]
    return {"medie_zi_usd": round(float(d.mean()), 2), "jos": round(float(np.percentile(mb, 2.5)), 2),
            "sus": round(float(np.percentile(mb, 97.5)), 2), "lcb95": round(float(np.percentile(mb, 5)), 2),
            "total_usd": round(float(d.sum()), 2), "zile": T, "zile_pozitive": int((d > 0).sum()),
            "zile_negative": int((d < 0).sum()), "stare": "insuficient" if T < ZILE_MIN else "evaluabil"}


def _set(P: pd.DataFrame, RA, RD, S=None, traseu=None) -> dict:
    """Atribuția pe un set de poziții (ambele modele pe aceleași decizii și aceeași perioadă). S = locurile (bară ×
    birou) ale setului, pentru martorul „politica întreagă”; traseu = etichetele h = 1, pentru marcajul orar."""
    if P.empty:
        return {"stare": "fara_date"}
    S = S or []
    traseu = traseu or {}
    zs = [int(x) for x in P["zi"]] + [int(sl["zi"]) for sl in S]
    zile = np.arange(min(zs), max(zs) + 1)
    T = len(zile)
    ore = float(T * 24)
    out = {"de_la_zi": str(pd.Timestamp(int(zile[0]) * ZI, unit="ms").date()), "zile": T, "politici": {}, "diferente": {},
           "aleator": {}, "executie": {}, "sesiune": {}, "birouri": {}}
    serii = {}
    for model, cheie in ((MARTOR, "martor"), (CANDIDAT, "g1")):
        ii = np.flatnonzero(P["model"].to_numpy() == model)
        Pm = P.iloc[ii]
        zi_idx = (Pm["zi"].to_numpy() - zile[0]).astype(int)
        w = Pm["w"].to_numpy(float)
        sens = Pm["sens"].to_numpy()
        net = (Pm["mis"] + Pm["fun"] + Pm["cost"]).to_numpy(float)
        usd = _usd(w, net)
        x = _zilnic(zi_idx, usd, T)
        serii[cheie] = x
        out["politici"][cheie] = {"model": model, **_metrici(x, w, sens, usd, T, ore)}
        dd_h, fara = scadere_orara(Pm, traseu)
        out["politici"][cheie]["scadere_max_pct_orar_mijloc"] = round(dd_h, 3)
        out["politici"][cheie]["fara_traseu"] = int(fara)
        cf_net = (Pm["cf_mis"] + Pm["cf_fun"] + Pm["cf_cost"]).to_numpy(float)
        cf_usd = _usd(w, cf_net)
        serii[f"cost_funding_{cheie}"] = _zilnic(zi_idx, cf_usd, T)
        out["politici"][f"cost_funding_{cheie}"] = _metrici(serii[f"cost_funding_{cheie}"], w, sens, cf_usd, T, ore)
        # execuția separat de selecție: aceleași poziții, pe mijloc fără cost, apoi costul la 1×, 1,5× și 2×
        ex = {"miscare_usd": round(float(_usd(w, Pm["mis"]).sum()), 2), "funding_usd": round(float(_usd(w, Pm["fun"]).sum()), 2),
              "cost_usd": round(float(_usd(w, Pm["cost"]).sum()), 2),
              "cost_mediu_pb": round(float(Pm["cost"].mean()), 2) if len(Pm) else None}
        for k in SOCURI:
            soc = _usd(w, (Pm["mis"] + Pm["fun"] + k * Pm["cost"]).to_numpy(float))
            serii[f"{cheie}_cost_{k}"] = _zilnic(zi_idx, soc, T)
            ex[f"net_usd_cost_x{k}"] = round(float(soc.sum()), 2)
        out["executie"][cheie] = ex
        # reperele aleatoare: 1.000 de traiectorii, aceleași bare, birouri, mărimi (și sensuri / instrumente)
        for nume, R in (("activ", RA), ("directie", RD)):
            Rm = R[:, ii, :]
            usd_r = _usd(w, Rm.sum(axis=2))
            xr = _zilnic(zi_idx, usd_r, T)                          # seminte × T
            tot = xr.sum(axis=1)
            serii[f"aleator_{nume}_{cheie}"] = xr.mean(axis=0)
            out["aleator"][f"{nume}_{cheie}"] = {
                "traiectorii": int(len(tot)), "medie_usd": round(float(tot.mean()), 2),
                "p5_usd": round(float(np.quantile(tot, 0.05)), 2), "p95_usd": round(float(np.quantile(tot, 0.95)), 2),
                "percentila_politicii": round(float((tot < x.sum()).mean() * 100 + (tot == x.sum()).mean() * 50), 1),
                "miscare_usd": round(float(_usd(w, Rm[:, :, 0]).sum(axis=1).mean()), 2),
                "cost_usd": round(float(_usd(w, Rm[:, :, 2]).sum(axis=1).mean()), 2)}
        # p4-2: martorul „politica întreagă” (aceeași frecvență de intrare, abținerea trasă și ea)
        sem = int(RA.shape[0]) if RA is not None else SEMINTE
        xp, cnt, par = _aleator_politica(Pm, S, model, int(zile[0]), T, sem)
        totp = xp.sum(axis=1)
        serii[f"aleator_politica_{cheie}"] = xp.mean(axis=0)
        out["aleator"][f"politica_{cheie}"] = {
            "traiectorii": int(len(totp)), "medie_usd": round(float(totp.mean()), 2),
            "p5_usd": round(float(np.quantile(totp, 0.05)), 2), "p95_usd": round(float(np.quantile(totp, 0.95)), 2),
            "percentila_politicii": round(float((totp < x.sum()).mean() * 100 + (totp == x.sum()).mean() * 50), 1),
            "intrari_politica": int(len(Pm)), "intrari_medii": round(float(cnt.mean()), 1),
            "locuri": int(len(S)), "birouri": int(len(par))}
        # E07 / E01 / E03: orizont în sesiune față de în afara ei; pierderea pe direcție, cost și funding
        for ses, gi in Pm[Pm["desk"].isin(BIROURI_SESIUNE)].groupby("sesiune"):
            wg = gi["w"].to_numpy(float)
            out["sesiune"].setdefault(cheie, {})["in_sesiune" if ses else "in_afara"] = {
                "pozitii": int(len(gi)), "net_usd": round(float(_usd(wg, gi["mis"] + gi["fun"] + gi["cost"]).sum()), 2),
                "directie_usd": round(float(_usd(wg, gi["mis"]).sum()), 2), "cost_usd": round(float(_usd(wg, gi["cost"]).sum()), 2),
                "funding_usd": round(float(_usd(wg, gi["fun"]).sum()), 2),
                "net_pb_pozitie": round(float((gi["mis"] + gi["fun"] + gi["cost"]).mean()), 1)}
        # contribuția fiecărui birou: contabil (suma = total) și contrafactual cu / fără birou pe aceleași oportunități
        tot_pol = float(usd.sum())
        bir = {}
        for dk, gi in Pm.groupby("desk"):
            c = float(_usd(gi["w"], gi["mis"] + gi["fun"] + gi["cost"]).sum())
            bir[dk] = {"pozitii": int(len(gi)), "contabil_usd": round(c, 2), "fara_birou_usd": round(tot_pol - c, 2),
                       "marginal_usd": round(c, 2)}
        out["birouri"][cheie] = {"pe_birou": bir, "suma_contabila_usd": round(sum(v["contabil_usd"] for v in bir.values()), 2),
                                 "total_usd": round(tot_pol, 2),
                                 "nota": "marginal = cu − fără birou, la ponderi fixe (fără realocarea CRO); efectele pot interacționa"}
    perechi = [("g1_minus_martor", "g1", "martor"), ("g1_minus_cost_funding", "g1", "cost_funding_g1"),
               ("g1_minus_cash", "g1", None), ("g1_minus_aleator_activ", "g1", "aleator_activ_g1"),
               ("g1_minus_aleator_directie", "g1", "aleator_directie_g1"), ("martor_minus_cash", "martor", None),
               ("martor_minus_cost_funding", "martor", "cost_funding_martor"),
               ("martor_minus_aleator_activ", "martor", "aleator_activ_martor")]
    for k in SOCURI:
        perechi.append((f"g1_minus_martor_cost_x{k}", f"g1_cost_{k}", f"martor_cost_{k}"))
    perechi += [("g1_minus_aleator_politica", "g1", "aleator_politica_g1"),          # p4-2, la final: semințele vechi rămân
                ("martor_minus_aleator_politica", "martor", "aleator_politica_martor")]
    for i, (nume, a, b) in enumerate(perechi):
        d = serii[a] - (serii[b] if b else 0.0)
        out["diferente"][nume] = _interval(d, validare.SEED + i)
    out["politici"]["cash"] = {"total_usd": 0.0, "randament_pct": 0.0, "pozitii": 0}
    gm = out["diferente"]["g1_minus_martor"]
    if gm["stare"] == "insuficient":
        out["verdict"] = f"insuficient: {T} din {ZILE_MIN} zile"
    elif (gm["lcb95"] is not None and gm["lcb95"] > 0 and (out["diferente"]["g1_minus_aleator_activ"]["lcb95"] or 0) > 0
          and (out["diferente"]["g1_minus_aleator_politica"]["lcb95"] or 0) > 0):
        out["verdict"] = "g1_adauga_valoare: limita inferioară 95% peste martor, peste aleator și peste politica aleatoare"
    elif gm["sus"] is not None and gm["sus"] < 0:
        out["verdict"] = "g1_sub_martor: intervalul 95% sub 0"
    else:
        out["verdict"] = "neconcludent"
    if out["politici"]["g1"]["total_usd"] < 0 < gm["medie_zi_usd"]:
        out["nota"] = "îmbunătățire relativă cu pierdere absolută"
    return out


def calculeaza(con, acum: int, seminte: int = SEMINTE) -> dict:
    """Calculul complet (funcție pură pe registru; nu scrie nimic)."""
    D, L, X = _date(con, acum)
    rez = {"versiune": VERSIUNE, "reguli": AMPRENTA_REGULI, "acum": int(acum), "n_decizii": int(len(D)),
           "seminte": seminte, "capital_usd": CAPITAL}
    if D.empty or L.empty:
        rez["toate"] = rez["prospectiv"] = {"stare": "fara_date"}
        return rez
    lab = {(int(t), s): (b, f, nl, ns) for t, s, b, f, nl, ns in L.itertuples(index=False)}
    X = X[[(int(t), s) in lab for t, s in zip(X["ts"], X["symbol"])]]
    univ = {(int(t), d): g.sort_values("symbol") for (t, d), g in X.groupby(["ts", "desk"])}
    # aceleași decizii pentru ambele politici: doar barele × birourile decise de AMBELE modele
    ambele = D.groupby(["ts", "desk"])["model"].nunique()
    ambele = set(ambele[ambele == 2].index)
    D = D[[(int(t), d) in ambele for t, d in zip(D["ts"], D["desk"])]]
    P, RA, RD = _pozitii(D, lab, univ, seminte)
    S = _sloturi(D, lab, univ)
    traseu = _traseu(con, D, acum)
    rez["n_pozitii"] = int(len(P))
    rez["n_locuri"] = int(len(S))
    rez["date_sha"] = hashlib.sha256(json.dumps([rez["n_decizii"], int(len(P)), round(float((P["mis"] + P["cost"]).sum()), 4)
                                                 if len(P) else 0]).encode()).hexdigest()[:12]
    if P.empty:
        rez["toate"] = rez["prospectiv"] = {"stare": "fara_date"}
        return rez
    rez["toate"] = _set(P, RA, RD, S, traseu)
    m = (P["prov"] != "replay").to_numpy()
    Sp = [sl for sl in S if sl["prov"] != "replay"]
    rez["prospectiv"] = _set(P[m].reset_index(drop=True), RA[:, m, :], RD[:, m, :], Sp, traseu) if m.any() else {
        "stare": "fara_date", "nota": "toate deciziile maturizate sunt din reluarea din 10.12 (excluse din examenul final)"}
    return rez


def _db(store):
    """Conexiunea sqlite: `Store.conn` (aplicația) sau o conexiune dată direct (teste)."""
    return getattr(store, "conn", store)


def pas(store, acum: int, seminte: int = SEMINTE) -> dict:
    """O dată pe bară, din laborator: recalculează numai când s-au maturizat decizii sau etichete noi și scrie
    fotografia stării noi în `lab_atributie` (append-only).

    [23.12] Calculul (minute întregi pe istoricul crescut) ținea lacătul bazei: până la 492 s în care niciun alt fir nu putea scrie.
    Acum citește pe o conexiune proprie, numai-citire, într-o singură tranzacție (aceeași fotografie coerentă a datelor), iar lacătul se
    ia numai pentru inserarea finală. Conexiunile date direct și bazele din memorie păstrează drumul vechi."""
    lacat = getattr(store, "_lock", None); cale = str(getattr(store, "path", "") or "")
    if lacat is None:
        return _pas(_db(store), acum, seminte)
    if not cale or cale == ":memory:" or not Path(cale).exists():
        with lacat:
            return _pas(_db(store), acum, seminte)
    r = sqlite3.connect(cale, timeout=30, isolation_level=None)
    try:
        r.execute("PRAGMA query_only = 1"); r.execute("BEGIN")
        rez, cheie = _calcul(r, acum, seminte, cale)
        r.execute("ROLLBACK")
    finally:
        r.close()
    if cheie is not None:
        with lacat:
            _scrie(_db(store), acum, rez)
        _CACHE.update(cheie=cheie, rez=rez)
    return rez


_CACHE: dict = {}


def pas_separat(store, acum: int, seminte: int = SEMINTE) -> dict:
    """Ca `pas`, dar calculul rulează într-un proces separat (`atributie_separata`): firul care cheamă nu ține interpretorul motorului.
    Scrierea rămâne aici, scurtă, sub lacăt."""
    from . import atributie_separata
    cale = str(store.path)
    rez, cheie = atributie_separata.calculeaza(cale, acum, seminte, _CACHE.get("cheie") if _CACHE.get("rez") is not None else None)
    if rez is None:
        return _CACHE["rez"]
    if cheie is not None:
        with store._lock:
            _scrie(_db(store), acum, rez)
        _CACHE.update(cheie=cheie, rez=rez)
    return rez


def _calcul(con, acum: int, seminte: int, ident):
    """Numai citire. → (rezultat, cheie nouă) sau (rezultat, None) când nu e nimic de scris."""
    for t in ("acad_decizii", "acad_coord_x", "lab_scenarii"):
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone():
            return {"stare": "fara_tabele", "lipsa": t}, None
    cheie = con.execute("SELECT COUNT(*), MAX(ts) FROM acad_decizii WHERE stare = 'complete' AND h = ? AND ts + ? <= ?",
                        (HC, (HC + 1) * H, int(acum))).fetchone()
    cheie = (ident, cheie[0], cheie[1], con.execute("SELECT MAX(ts) FROM lab_scenarii WHERE h = ? AND ts + ? <= ?",
                                                    (HC, HC * H, int(acum))).fetchone()[0], seminte)
    if _CACHE.get("cheie") == cheie:
        return _CACHE["rez"], None
    return calculeaza(con, acum, seminte), cheie


def _scrie(con, acum: int, rez: dict):
    for d in DDL:
        con.execute(d)
    zi = str(pd.Timestamp(int(acum), unit="ms").date())
    tot = rez.get("toate") or {}
    con.execute("INSERT OR IGNORE INTO lab_atributie (zi, date_sha, versiune, reguli, calculat_la, n_decizii, n_pozitii, zile, "
                "rezultat) VALUES (?,?,?,?,?,?,?,?,?)",
                (zi, rez.get("date_sha", "-"), VERSIUNE, AMPRENTA_REGULI, int(acum), rez["n_decizii"], int(rez.get("n_pozitii", 0)),
                 int(tot.get("zile", 0) or 0), json.dumps(rez, ensure_ascii=False)))
    con.commit()


def _pas(con, acum: int, seminte: int) -> dict:
    rez, cheie = _calcul(con, acum, seminte, id(con))
    if cheie is not None:
        _scrie(con, acum, rez); _CACHE.update(cheie=cheie, rez=rez)
    return rez
