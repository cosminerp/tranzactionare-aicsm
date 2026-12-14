"""M25 §3 — politica de continuare după 6 ore, PARALELĂ cu M22, exclusiv simulare (nicio acțiune asupra conturilor).

Intrările sunt înghețate: predicțiile economice de 24 h ale registrului M21 (strategia „total_logit_economic”, sens ≠ 0), cu
intrarea deja umplută la prima cotație după emitere. Un singur buget: NOMINAL USD pe intrare, identic în toate brațele.

1. La intrare (funcție separată `evaluare_intrare`): probabilitatea de profit net, câștigul mediu dat succes, pierderea medie dat
   eșec, pierderea extremă (cuantila 5%) — din etichetele NETE mature anterioare (costurile nu se scad a doua oară). Comparat cu
   numerarul. Traiectoriile ideilor cu sens 0 (refuzate de model) se păstrează ca referință.
2. După 6 ore (funcție separată `decizie_continuare`): la prima cotație executabilă de după intrare + 6 h, numai cu date deja
   primite: mișcarea latentă, ultimele 2 ore, retragerea de la maxim, mișcarea relativă la BTC, direcția pieței (mediana celor 6
   contracte), volatilitatea, spreadul, lichiditatea, costul rămas. Știrile nu există în registrul M21 cu ora recepției: lipsă
   declarată. Ținta: capitalul la lichidare la 24 h minus capitalul prin ieșire acum (finanțare și execuții incluse; costul
   intrării e comun). Partea pozitivă și cea negativă modelate separat (ridge), banda ±10 pb fixată dinainte (nu reglată).
   Acțiuni: închide (0), păstrează jumătate (0,5), continuă integral (1). Fără adăugare, fără relaxarea stopului.
3. Stop identic pentru toate brațele (prioritar): distanța = K_STOP × volatilitatea orară de la intrare × √24, de la prețul de
   intrare; verificat orar pe cotații, după decizie. Ieșirea de protecție la prima cotație după depășire.
4. Brațe: 6 h fix, 24 h fix, jumătate, durată aleatoare cu aceeași distribuție pe zi și sens (martor exact k/n), adaptiv. Expunere
   în USD-ore, capitalul eliberat la 6 h raportat separat, cost +50% (fără finanțare), fără cele mai bune 5 zile proprii.
5. Antrenare la fiecare termen de 6 h numai pe rezultate mature; o generație (versiune de model) care nu bate referința rămâne în
   cercetare, fără autoritate. Fiecare decizie e scrisă înainte de rezultat, cu manifest (trăsături, model, versiune, ora).
Registru lateral: date/m25/continuare.db (reversibil prin ștergere). Registrul M21 se citește numai-citire.
"""
from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

H = 3_600_000
ZI = 24 * H
VERSIUNE = "m25-continuare-1"
STRATEGIE = "total_logit_economic"
NOMINAL = 1000.0
FEE = 0.0008                 # 5 pb comision + 3 pb alunecare pe latură (convenția registrului M21)
BANDA_PB = 10.0              # fixată dinainte (motor25), nu reglată retrospectiv
MIN_ETICHETE = 60
K_STOP = 1.5
TOL = 120_000


def _sha(o):
    return hashlib.sha256(json.dumps(o, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str).encode()).hexdigest()


def _db(dosar):
    Path(dosar).mkdir(parents=True, exist_ok=True)
    w = sqlite3.connect(str(Path(dosar) / "continuare.db"), timeout=10)
    w.executescript("""
    CREATE TABLE IF NOT EXISTS decizie (k TEXT PRIMARY KEY, t_dec INTEGER, corp TEXT, sha TEXT, scris INTEGER);
    CREATE TABLE IF NOT EXISTS rezultat (k TEXT PRIMARY KEY, corp TEXT, sha TEXT, scris INTEGER);
    CREATE TABLE IF NOT EXISTS model (versiune TEXT PRIMARY KEY, antrenat_la INTEGER, corp TEXT, sha TEXT);
    """)
    return w


def _ro(cale):
    return sqlite3.connect(Path(cale).resolve().as_uri() + "?mode=ro", uri=True, timeout=10)


def _cot(r, simbol, ts, tol=TOL):
    x = r.execute("SELECT ts, bid, ask, bid_size, ask_size FROM inst21 WHERE simbol = ? AND ts > ? AND ts <= ? AND bid > 0 AND ask >= bid "
                  "ORDER BY ts LIMIT 1", (simbol, int(ts), int(ts) + int(tol))).fetchone()
    return None if x is None else dict(ts=x[0], bid=x[1], ask=x[2], bid_size=x[3], ask_size=x[4], mid=(x[1] + x[2]) / 2)


def _cot_pana(r, simbol, ts, vechime=10 * 60_000):
    x = r.execute("SELECT ts, bid, ask FROM inst21 WHERE simbol = ? AND ts <= ? AND bid > 0 AND ask >= bid ORDER BY ts DESC LIMIT 1",
                  (simbol, int(ts))).fetchone()
    if x is None or x[0] < ts - vechime:
        return None
    return dict(ts=x[0], bid=x[1], ask=x[2], mid=(x[1] + x[2]) / 2)


def _fin_usd(fin, simbol, de_la, pana_la, sens, unitati):
    """Finanțarea plătită în USD pe (de_la, pana_la] — None dacă seria e incompletă (lipsă, nu zero)."""
    if fin is None:
        return None
    rate = fin(simbol, int(de_la), int(pana_la))
    if rate is None:
        return None
    return float(sens * unitati * sum(rt * ref for _, rt, ref in rate))


def _iesire(e, q, sens, unitati):
    """Valoarea realizată a unei ieșiri (fără finanțare): brut la execuție − comisionul ieșirii. Costul intrării e comun."""
    px = q["bid"] if sens > 0 else q["ask"]
    pin = e["ask"] if sens > 0 else e["bid"]
    return sens * unitati * (px - pin) - FEE * unitati * px


def intrari(r) -> list:
    """Intrările înghețate: predicții economice 24 h cu sens și intrare umplută."""
    out = []
    for k, pl, el in r.execute("SELECT p.k, p.payload, e.payload FROM pred21 p JOIN exec21 e ON e.k = p.k AND e.faza = 'intrare' "
                               "WHERE p.strategie = ? AND p.h = 24 ORDER BY p.t, p.k", (STRATEGIE,)):
        p, e = json.loads(pl), json.loads(el)
        if e.get("stare") != "umplut":
            continue
        sens = int(np.sign(p.get("pondere") or 0))
        out.append(dict(k=k, simbol=p["simbol"], t=int(p["t"]), sens=sens, cohorta=p.get("cohorta"), intrare=e,
                        trasaturi=p.get("trasaturi") or {}))
    return out


def trasaturi_6h(r, it, simboluri) -> dict | None:
    """Informațiile cunoscute la prima cotație executabilă de după intrare + 6 h (nimic ulterior)."""
    e, s = it["intrare"], it["sens"]
    q6 = _cot(r, it["simbol"], e["ts"] + 6 * H - 1)
    if q6 is None:
        return None
    m0 = (e["bid"] + e["ask"]) / 2
    traj = []
    for h in range(1, 7):
        q = _cot_pana(r, it["simbol"], min(e["ts"] + h * H, q6["ts"]))
        traj.append(None if q is None else (q["mid"] / m0 - 1) * 1e4 * s)
    t = [v for v in traj if v is not None]
    if len(t) < 4:
        return None
    lat = (q6["mid"] / m0 - 1) * 1e4 * s
    btc0, btc1 = _cot_pana(r, "PF_XBTUSD", e["ts"]), _cot_pana(r, "PF_XBTUSD", q6["ts"])
    piete = []
    for sym in simboluri:
        a, b = _cot_pana(r, sym, e["ts"]), _cot_pana(r, sym, q6["ts"])
        if a and b:
            piete.append((b["mid"] / a["mid"] - 1) * 1e4)
    hr = np.diff([0.0] + t)
    x = dict(latent_pb=lat, ultimele2h_pb=lat - (t[-3] if len(t) >= 3 else 0.0), retragere_pb=max(t) - lat, minim_pb=min(t),
             rel_btc_pb=(lat - s * (btc1["mid"] / btc0["mid"] - 1) * 1e4) if (btc0 and btc1) else None,
             piata_pb=s * float(np.median(piete)) if piete else None, vol_ora_pb=float(np.std(hr)) if len(hr) > 1 else None,
             spread_pb=(q6["ask"] - q6["bid"]) / q6["mid"] * 1e4, lichiditate_usd=((q6.get("bid_size") or 0) + (q6.get("ask_size") or 0)) * q6["mid"],
             cost_ramas_pb=((q6["ask"] - q6["bid"]) / 2 / q6["mid"] + FEE) * 1e4, stiri="indisponibil (fără ora recepției în registrul M21)")
    return dict(q6=q6, x=x, traiectorie=traj)


VARIABILE = ("latent_pb", "ultimele2h_pb", "retragere_pb", "minim_pb", "rel_btc_pb", "piata_pb", "vol_ora_pb", "spread_pb", "cost_ramas_pb")


def antreneaza(etichete: list) -> dict | None:
    """Partea pozitivă și cea negativă a diferenței (pb), ridge pe etichete mature. Fără suficiente etichete: None (încălzire)."""
    rows = [(e["x"], e["delta_pb"]) for e in etichete if e.get("delta_pb") is not None and all(e["x"].get(v) is not None for v in VARIABILE)]
    if len(rows) < MIN_ETICHETE:
        return None
    X = np.array([[x[v] for v in VARIABILE] for x, _ in rows], float)
    y = np.array([d for _, d in rows], float)
    mu, sd = X.mean(0), X.std(0)
    sd[sd < 1e-8] = 1.0
    Z = (X - mu) / sd
    T = np.c_[np.maximum(y, 0), np.maximum(-y, 0)]
    b = T.mean(0)
    W = np.linalg.solve(Z.T @ Z + len(Z) * np.eye(Z.shape[1]), Z.T @ (T - b))
    m = dict(mu=mu.tolist(), sd=sd.tolist(), W=W.tolist(), b=b.tolist(), n=len(rows), banda_pb=BANDA_PB, variabile=list(VARIABILE))
    m["sha"] = _sha(m)[:16]
    return m


def decizie_continuare(model: dict | None, x: dict) -> dict:
    if model is None:
        return dict(pastreaza=None, motiv=f"încălzire (sub {MIN_ETICHETE} etichete mature)")
    if any(x.get(v) is None for v in VARIABILE):
        return dict(pastreaza=None, motiv="trăsături lipsă la decizie")
    z = (np.array([x[v] for v in VARIABILE], float) - np.array(model["mu"])) / np.array(model["sd"])
    g, l = np.maximum(0.0, z @ np.array(model["W"]) + np.array(model["b"]))
    v = float(g - l)
    w = 1.0 if v > model["banda_pb"] else (0.0 if v < -model["banda_pb"] else 0.5)
    return dict(pastreaza=w, castig_pb=float(g), pierdere_pb=float(l), model=model["sha"])


def evaluare_intrare(etichete: list) -> dict:
    """Profilul economic al intrării (netul la 24 h, pb, din etichete mature anterioare): probabilitate, câștig și pierdere
    condiționate, pierderea extremă. Netul e deja după costuri."""
    v = np.array([e["net24_pb"] for e in etichete if e.get("net24_pb") is not None], float)
    if len(v) < 20:
        return dict(stare=f"încălzire ({len(v)} etichete)")
    plus, minus = v[v > 0], v[v <= 0]
    return dict(n=len(v), p_profit=round(float((v > 0).mean()), 4), castig_mediu_pb=round(float(plus.mean()), 2) if len(plus) else None,
                pierdere_medie_pb=round(float(minus.mean()), 2) if len(minus) else None,
                pierdere_extrema_pb=round(float(np.percentile(v, 5)), 2), valoare_asteptata_pb=round(float(v.mean()), 2),
                fata_de_numerar="peste" if v.mean() > 0 else "sub")


def _stop(r, it, q6, x, q24ts):
    """Prima depășire a stopului comun între decizie și 24 h (cotații orare); None dacă nu s-a atins."""
    vol = x.get("vol_ora_pb")
    if not vol:
        return None
    dist = K_STOP * vol * math.sqrt(24) / 1e4
    e, s = it["intrare"], it["sens"]
    m0 = (e["bid"] + e["ask"]) / 2
    nivel = m0 * (1 - s * dist)
    h = q6["ts"]
    while h < q24ts:
        h += H
        q = _cot_pana(r, it["simbol"], min(h, q24ts))
        if q is None:
            continue
        if (s > 0 and q["bid"] <= nivel) or (s < 0 and q["ask"] >= nivel):
            qx = _cot(r, it["simbol"], q["ts"]) or q
            return qx
    return None


def ciclu_v1(registru, dosar, finantare=None, acum_ms: int | None = None) -> dict:
    """Decizii noi la +6 h, rezultate noi la maturitate, reantrenare la fiecare termen de 6 h. Idempotent."""
    acum = int(acum_ms or time.time() * 1000)
    if not Path(registru).exists():
        return dict(stare="registrul M21 lipsește")
    st = dict(decizii_noi=0, rezultate_noi=0, fara_cotatie=0)
    with closing(_db(dosar)) as w, closing(_ro(registru)) as r:
        simboluri = [s for (s,) in r.execute("SELECT DISTINCT simbol FROM inst21 WHERE ts > ?", (acum - 2 * ZI,))]
        # modelul curent: ultima versiune antrenată (la termenul de 6 h)
        slot = acum // (6 * H) * (6 * H)
        ver = f"{VERSIUNE}@{slot}"
        mrow = w.execute("SELECT corp FROM model WHERE versiune = ?", (ver,)).fetchone()
        if mrow is None:
            et = [json.loads(c) for (c,) in w.execute("SELECT corp FROM rezultat")]
            et = [e for e in et if e.get("matur_la", acum + 1) <= slot]      # numai rezultate mature la termen
            m = antreneaza(et)
            corp = dict(model=m, antrenat_pe=len(et), versiune=ver, intrare=evaluare_intrare(et))
            w.execute("INSERT OR IGNORE INTO model VALUES (?,?,?,?)", (ver, acum, json.dumps(corp, default=str), _sha(corp)))
            w.commit()
            model = m
        else:
            model = json.loads(mrow[0])["model"]
        # un singur set de intrări: cohorta de referință M21 (mai multe cohorte emit aceleași momente)
        ref = None
        try:
            ref = (json.loads((Path(registru).parent / "referinta_m21.json").read_text(encoding="utf-8")) or {}).get("cohorta")
        except Exception:  # noqa: BLE001
            ref = None
        deja_d = {k for (k,) in w.execute("SELECT k FROM decizie")}
        deja_r = {k for (k,) in w.execute("SELECT k FROM rezultat")}
        for it in intrari(r):
            if it["sens"] == 0 or (ref and it["cohorta"] != ref):
                continue
            e = it["intrare"]
            if it["k"] not in deja_d:
                if acum < e["ts"] + 6 * H or acum > e["ts"] + 9 * H:
                    if acum > e["ts"] + 9 * H and it["k"] not in deja_r:
                        pass                                              # fereastra deciziei a trecut: fără decizie retroactivă
                    continue
                f = trasaturi_6h(r, it, simboluri)
                if f is None or f["q6"]["ts"] > acum:
                    st["fara_cotatie"] += 1
                    continue
                d = decizie_continuare(model, f["x"])
                corp = dict(k=it["k"], simbol=it["simbol"], sens=it["sens"], t=it["t"], intrare_ts=e["ts"], decizie_ts=f["q6"]["ts"],
                            x=f["x"], q6=f["q6"], decizie=d, versiune=ver, scris_la=acum)
                w.execute("INSERT OR IGNORE INTO decizie VALUES (?,?,?,?,?)", (it["k"], f["q6"]["ts"], json.dumps(corp, default=str), _sha(corp), acum))
                st["decizii_noi"] += 1
                deja_d.add(it["k"])
            if it["k"] in deja_d and it["k"] not in deja_r:
                dr = w.execute("SELECT corp FROM decizie WHERE k = ?", (it["k"],)).fetchone()
                dec = json.loads(dr[0])
                q24 = _cot(r, it["simbol"], e["ts"] + 24 * H - 1)
                if q24 is None:
                    continue
                if q24["ts"] > acum:
                    continue
                s = it["sens"]
                m0 = (e["bid"] + e["ask"]) / 2
                u = NOMINAL / m0
                q6 = dec["q6"]
                v6 = _iesire(e, q6, s, u)
                qs = _stop(r, it, q6, dec["x"], q24["ts"])
                q_end = qs if qs is not None and qs["ts"] < q24["ts"] else q24
                v24 = _iesire(e, q_end, s, u)
                f6 = _fin_usd(finantare, it["simbol"], e["ts"], q6["ts"], s, u)
                f24 = _fin_usd(finantare, it["simbol"], e["ts"], q_end["ts"], s, u)
                c_in = FEE * u * (e["ask"] if s > 0 else e["bid"])
                # costul de execuție (spread + comision) pentru testul +50%: ieșirea și intrarea, fără finanțare
                cost6 = c_in + FEE * u * q6["mid"] + u * (q6["ask"] - q6["bid"]) / 2 + u * (e["ask"] - e["bid"]) / 2
                cost24 = c_in + FEE * u * q_end["mid"] + u * (q_end["ask"] - q_end["bid"]) / 2 + u * (e["ask"] - e["bid"]) / 2
                rez = dict(k=it["k"], zi=datetime.fromtimestamp(e["ts"] / 1000, timezone.utc).date().isoformat(), sens=s,
                           x=dec["x"], decizie=dec["decizie"], matur_la=q_end["ts"], stop=qs is not None and qs["ts"] < q24["ts"],
                           net6=None if f6 is None else v6 - c_in - f6, net24=None if f24 is None else v24 - c_in - f24,
                           cost6=cost6, cost24=cost24, ore24=(q_end["ts"] - e["ts"]) / H, ore6=(q6["ts"] - e["ts"]) / H,
                           finantare="lipsă (seria incompletă)" if (f6 is None or f24 is None) else "completă")
                if rez["net6"] is not None and rez["net24"] is not None:
                    rez["delta_pb"] = (rez["net24"] - rez["net6"]) / NOMINAL * 1e4
                    rez["net24_pb"] = rez["net24"] / NOMINAL * 1e4
                w.execute("INSERT OR IGNORE INTO rezultat VALUES (?,?,?,?)", (it["k"], json.dumps(rez, default=str), _sha(rez), acum))
                st["rezultate_noi"] += 1
                deja_r.add(it["k"])
        w.commit()
        st["raport"] = raport_w(w)
    return st


def _brate(rows):
    """Brațele pe aceleași intrări: (ponderea de continuare w) → net = (1−w)·net6 + w·net24."""
    out = {}
    grup = {}
    for x in rows:
        grup.setdefault((x["zi"], x["sens"]), []).append(x)
    unif = {}
    for g, L in grup.items():
        ws = [x["decizie"].get("pastreaza") for x in L if x["decizie"].get("pastreaza") is not None]
        unif[g] = (sum(ws) / len(ws)) if ws else None
    reguli = {"6h_fix": lambda x: 0.0, "24h_fix": lambda x: 1.0, "jumatate": lambda x: 0.5,
              "durata_aleatoare_pe_zi_si_sens": lambda x: unif[(x["zi"], x["sens"])], "adaptiv": lambda x: x["decizie"].get("pastreaza")}
    for nume, f in reguli.items():
        v, zile, c50, usd_ore, elib = [], {}, 0.0, 0.0, 0.0
        for x in rows:
            wv = f(x)
            if wv is None:
                continue
            net = (1 - wv) * x["net6"] + wv * x["net24"]
            v.append(net)
            zile[x["zi"]] = zile.get(x["zi"], 0.0) + net
            c50 += net - 0.5 * ((1 - wv) * x["cost6"] + wv * x["cost24"])
            usd_ore += NOMINAL * ((1 - wv) * x["ore6"] + wv * x["ore24"])
            elib += NOMINAL * (1 - wv) * (x["ore24"] - x["ore6"])
        z = sorted(zile.values())
        out[nume] = dict(n=len(v), net=round(sum(v), 2) if v else None, fara_5_zile_proprii=round(sum(z[:-5]), 2) if len(z) > 5 else None,
                         cost_plus_50=round(c50, 2) if v else None, pierdere_extrema=round(min(v), 2) if v else None,
                         usd_ore=round(usd_ore), net_la_1000_usd_ore=round(sum(v) / usd_ore * 1000, 4) if usd_ore else None,
                         capital_eliberat_usd_ore=round(elib))
    return out


def raport_w(w) -> dict:
    rows = [json.loads(c) for (c,) in w.execute("SELECT corp FROM rezultat")]
    ok = [x for x in rows if x.get("net6") is not None and x.get("net24") is not None]
    cu_model = [x for x in ok if x["decizie"].get("pastreaza") is not None]
    gen = {}
    for x in cu_model:
        gen.setdefault(x["decizie"].get("model"), []).append(x)
    pe_gen = {}
    for g, L in gen.items():
        b = _brate(L)
        a, r24 = b["adaptiv"]["net"], b["24h_fix"]["net"]
        pe_gen[g] = dict(intrari=len(L), adaptiv=a, fix_24h=r24, fix_6h=b["6h_fix"]["net"], aleator=b["durata_aleatoare_pe_zi_si_sens"]["net"],
                         adaugat_fata_de_24h=None if a is None or r24 is None else round(a - r24, 2),
                         adaugat_fata_de_aleator=None if a is None or b["durata_aleatoare_pe_zi_si_sens"]["net"] is None
                         else round(a - b["durata_aleatoare_pe_zi_si_sens"]["net"], 2),
                         autoritate="niciuna (cercetare)")
    decizii = [json.loads(c) for (c,) in w.execute("SELECT corp FROM decizie ORDER BY t_dec DESC LIMIT 12")]
    modele = [json.loads(c) for (c,) in w.execute("SELECT corp FROM model ORDER BY antrenat_la DESC LIMIT 1")]
    alegeri = sum(1 for x in cu_model if x["decizie"]["pastreaza"] not in (None,))
    return dict(versiune=VERSIUNE, rezultate=len(rows), complete=len(ok), cu_model=len(cu_model),
                fara_finantare=len(rows) - len(ok), brate_toate=_brate(ok), brate_cu_model=_brate(cu_model) if cu_model else None,
                pe_generatie=pe_gen, ultimul_model=(modele[0] if modele else None),
                ultimele_decizii=[dict(simbol=d["simbol"], sens=d["sens"], decizie_ts=d["decizie_ts"], latent_pb=round(d["x"]["latent_pb"], 1),
                                       pastreaza=d["decizie"].get("pastreaza"), motiv=d["decizie"].get("motiv")) for d in decizii],
                alegeri=alegeri,
                verdict="nedovedit" if not cu_model else ("adaugă față de 24 h fix" if (pe_gen and all((g["adaugat_fata_de_24h"] or 0) > 0 for g in pe_gen.values())) else "nu bate 24 h fix"),
                nota="Brațe pe ACELEAȘI intrări înghețate (registrul M21), 1.000 USD fiecare; stop comun prioritar; cost +50% fără "
                     "finanțare; durata aleatoare = martorul exact pe zi și sens. Nicio generație nu primește autoritate.")


def raport_v1(dosar) -> dict:
    f = Path(dosar) / "continuare.db"
    if not f.exists():
        return dict(stare="încă nu a rulat")
    with closing(_db(dosar)) as w:
        return raport_w(w)


# ======================================================================================================================
# [M26 §1] Versiunea 2 a politicii de continuare: decizia la timp, revizii append-only, stop de la intrare, M10 și M13.
#
# - Execuția deciziei: prima cotație STRICT după ora scrierii + LATENTA_MS (nu cotația de la +6 h, dacă ciclul a scris mai
#   târziu). Simularea retrospectivă la cotația de +6 h se păstrează separat (`retro`), fără să intre în brațe.
# - Stopul comun pornește de la INTRARE (orele 0–6 incluse), cu distanța din volatilitatea DE LA INTRARE (24 h de cotații orare
#   ÎNAINTE de intrare). Volatilitatea observată în primele 6 ore rămâne trăsătură separată (`vol_ora_pb`). Fără traseu orar
#   suficient (≥ 21 din 24 de ore) sau fără volatilitatea de la intrare: rezultat INCERT, exclus din brațe și din antrenare.
# - Etichetele: tabel append-only `rezultat_rev` (k, revizie, hash inițial, disponibil_la, motiv, versiune). Finanțarea lipsă se
#   reîncearcă la fiecare ciclu cu ACELEAȘI prețuri și ore; eticheta completată devine utilizabilă de la ora completării (nu
#   retroactiv), o singură dată (ultima revizie utilizabilă). Dacă o etichetă folosită de modelul curent primește o revizie,
#   modelul se reconstruiește din lista lui de intrări (checkpoint) cu revizia nouă.
# - Știrile: numărul de știri disponibile pentru simbol între intrare și decizie, din instantaneul versionat (stiri_m26), cu
#   versiunea instantaneului. Înregistrat, NU folosit de model (acoperire insuficientă, verificată separat de E26-M40).
# - `lichiditate_usd`: unitatea `bid_size` din inst21 nu e verificată (contracte vs unități) → rămâne în afara modelului.
# - Brațe noi pe aceleași intrări: E26-M10 (logistică pe P(continuare > banda)), E26-M13 (numai pozițiile negative la decizie,
#   restul păstrate), martori „ieși din toate cele negative” și „păstrează toate” (= 24 h fix). M25 (ridge) rămâne martor.
# Migrare reversibilă: tabelele noi (decizie2, rezultat_rev, model2) se pot șterge; tabelele v1 rămân neatinse.
# ======================================================================================================================
VERSIUNE2 = "m25-continuare-2"
LATENTA_MS = 2_000
TARDIV_MS = 10 * 60_000
MIN_TRASEU = 21
MIN_M13 = 30


def _db2(dosar):
    w = _db(dosar)
    w.executescript("""
    CREATE TABLE IF NOT EXISTS decizie2 (k TEXT PRIMARY KEY, t_dec INTEGER, scris INTEGER, exec_ts INTEGER, corp TEXT, sha TEXT);
    CREATE TABLE IF NOT EXISTS rezultat_rev (k TEXT, revizie INTEGER, sha_initial TEXT, disponibil_la INTEGER, motiv TEXT,
        versiune TEXT, corp TEXT, sha TEXT, PRIMARY KEY (k, revizie));
    CREATE TABLE IF NOT EXISTS model2 (versiune TEXT PRIMARY KEY, antrenat_la INTEGER, corp TEXT, sha TEXT, folosite TEXT);
    CREATE TABLE IF NOT EXISTS executie2 (k TEXT PRIMARY KEY, ts INTEGER, corp TEXT);
    """)
    return w


def vol_intrare_pb(r, simbol, ts) -> float | None:
    """Abaterea standard a randamentelor orare ale mijlocului în cele 24 h DINAINTEA intrării (pb); None sub 18 ore."""
    mids = []
    for h in range(24, -1, -1):
        q = _cot_pana(r, simbol, ts - h * H, vechime=40 * 60_000)
        mids.append(None if q is None else q["mid"])
    rets = [math.log(b / a) * 1e4 for a, b in zip(mids, mids[1:]) if a and b]
    if len(rets) < 18:
        return None
    return float(np.std(rets))


def traseu(r, simbol, de_la, pana_la) -> list:
    """Cotațiile orare (ultima cotație până la fiecare oră) între intrare și sfârșit; None pentru orele fără cotație."""
    out, h = [], de_la
    while h < pana_la:
        h = min(h + H, pana_la)
        out.append(_cot_pana(r, simbol, h, vechime=40 * 60_000))
    return out


def _logistic(X, y, l2=1.0, it=60):
    w = np.zeros(X.shape[1])
    b = 0.0
    for _ in range(it):
        z = X @ w + b
        p = 1 / (1 + np.exp(-np.clip(z, -30, 30)))
        g = X.T @ (p - y) / len(y) + l2 * w / len(y)
        gb = float((p - y).mean())
        Hs = (X * (p * (1 - p))[:, None]).T @ X / len(y) + l2 * np.eye(X.shape[1]) / len(y)
        w = w - np.linalg.solve(Hs + 1e-9 * np.eye(len(w)), g)
        b -= gb / max(float((p * (1 - p)).mean()), 1e-3)
    return w, b


def antreneaza_m10(etichete: list) -> dict | None:
    rows = [(e["x"], e["delta_pb"]) for e in etichete if e.get("delta_pb") is not None and all(e["x"].get(v) is not None for v in VARIABILE)]
    if len(rows) < MIN_ETICHETE:
        return None
    X = np.array([[x[v] for v in VARIABILE] for x, _ in rows], float)
    y = np.array([1.0 if d > BANDA_PB else 0.0 for _, d in rows])
    if y.min() == y.max():
        return None
    mu, sd = X.mean(0), X.std(0)
    sd[sd < 1e-8] = 1.0
    w, b = _logistic((X - mu) / sd, y, l2=float(len(y)) * 0.1)
    m = dict(tip="E26-M10 logistic", mu=mu.tolist(), sd=sd.tolist(), w=w.tolist(), b=b, n=len(rows))
    m["sha"] = _sha(m)[:16]
    return m


def decizie_m10(m, x):
    if m is None:
        return dict(pastreaza=None, motiv="încălzire")
    if any(x.get(v) is None for v in VARIABILE):
        return dict(pastreaza=None, motiv="trăsături lipsă")
    z = (np.array([x[v] for v in VARIABILE], float) - np.array(m["mu"])) / np.array(m["sd"])
    p = float(1 / (1 + math.exp(-max(-30.0, min(30.0, float(z @ np.array(m["w"]) + m["b"]))))))
    return dict(pastreaza=1.0 if p > 0.55 else (0.0 if p < 0.45 else 0.5), p=round(p, 4), model=m["sha"])


def antreneaza_m13(etichete: list) -> dict | None:
    neg = [e for e in etichete if e.get("x", {}).get("latent_pb") is not None and e["x"]["latent_pb"] < 0]
    rows = [(e["x"], e["delta_pb"]) for e in neg if e.get("delta_pb") is not None and all(e["x"].get(v) is not None for v in VARIABILE)]
    if len(rows) < MIN_M13:
        return None
    X = np.array([[x[v] for v in VARIABILE] for x, _ in rows], float)
    y = np.array([d for _, d in rows], float)
    mu, sd = X.mean(0), X.std(0)
    sd[sd < 1e-8] = 1.0
    Z = (X - mu) / sd
    W = np.linalg.solve(Z.T @ Z + len(Z) * np.eye(Z.shape[1]), Z.T @ (y - y.mean()))
    m = dict(tip="E26-M13 ridge (negative)", mu=mu.tolist(), sd=sd.tolist(), W=W.tolist(), b=float(y.mean()), n=len(rows))
    m["sha"] = _sha(m)[:16]
    return m


def decizie_m13(m, x):
    if x.get("latent_pb") is None:
        return dict(pastreaza=None, motiv="trăsături lipsă")
    if x["latent_pb"] >= 0:
        return dict(pastreaza=1.0, motiv="nu e negativă (păstrată ca la 24 h)")
    if m is None:
        return dict(pastreaza=None, motiv=f"încălzire (sub {MIN_M13} negative mature)")
    if any(x.get(v) is None for v in VARIABILE):
        return dict(pastreaza=None, motiv="trăsături lipsă")
    z = (np.array([x[v] for v in VARIABILE], float) - np.array(m["mu"])) / np.array(m["sd"])
    v = float(z @ np.array(m["W"]) + m["b"])
    return dict(pastreaza=1.0 if v > BANDA_PB else 0.0, delta_pb=round(v, 2), model=m["sha"])


def _ultimele_rev(w, pana_la=None):
    """k -> (revizie, corp) pentru ultima revizie UTILIZABILĂ (disponibilă până la `pana_la`); fără dubluri."""
    out = {}
    for k, rv, disp, c in w.execute("SELECT k, revizie, disponibil_la, corp FROM rezultat_rev ORDER BY k, revizie"):
        if disp is None or (pana_la is not None and disp > pana_la):
            continue
        out[k] = (rv, json.loads(c))
    return out


def _antreneaza_toate(w, slot, ver, acum, motiv="termen de 6 h"):
    u = _ultimele_rev(w, slot)
    et = [c for _, c in u.values() if c.get("stare") == "complet"]
    corp = dict(m25=antreneaza(et), m10=antreneaza_m10(et), m13=antreneaza_m13(et), antrenat_pe=len(et), versiune=ver,
                intrare=evaluare_intrare(et), motiv=motiv, taiere=slot)
    folosite = sorted(f"{k}:{rv}" for k, (rv, c) in u.items() if c.get("stare") == "complet")
    w.execute("INSERT OR IGNORE INTO model2 VALUES (?,?,?,?,?)", (ver, acum, json.dumps(corp, default=str), _sha(corp), json.dumps(folosite)))
    w.commit()
    return corp


def _model_curent(w, slot, acum):
    ver = f"{VERSIUNE2}@{slot}"
    rows = w.execute("SELECT versiune, corp, folosite FROM model2 WHERE versiune = ? OR versiune LIKE ? ORDER BY antrenat_la DESC, versiune DESC",
                     (ver, ver + "#%")).fetchall()
    if not rows:
        return _antreneaza_toate(w, slot, ver, acum), ver
    v0, c0, fol = rows[0]
    # o etichetă folosită a primit între timp o revizie (corectare) → reconstruire din lista intrărilor, cu revizia nouă
    folosite = {x.rsplit(":", 1)[0]: int(x.rsplit(":", 1)[1]) for x in json.loads(fol or "[]")}
    u = _ultimele_rev(w, acum)
    corectate = [k for k, rv in folosite.items() if k in u and u[k][0] > rv]
    if corectate:
        nv = f"{ver}#c{len(rows)}"
        return _antreneaza_toate(w, acum, nv, acum, motiv=f"reconstruit: {len(corectate)} etichete corectate"), nv
    return json.loads(c0), v0


def _net_iesire(e, q, s, u, fin_usd):
    """Net realizat la ieșirea pe cotația q (comision intrare + ieșire + finanțare); None dacă finanțarea lipsește."""
    if fin_usd is None:
        return None
    return _iesire(e, q, s, u) - FEE * u * (e["ask"] if s > 0 else e["bid"]) - fin_usd


def _calculeaza(r, it, dec, finantare):
    """Rezultatul unei intrări cu decizie: aceleași prețuri și ore la fiecare reîncercare (deterministe din registru)."""
    e, s = it["intrare"], it["sens"]
    m0 = (e["bid"] + e["ask"]) / 2
    u = NOMINAL / m0
    q24 = _cot(r, it["simbol"], e["ts"] + 24 * H - 1)
    if q24 is None:
        return None
    qx = dec["q_exec"]
    vol0 = dec["x"].get("vol_intrare_pb")
    tr = traseu(r, it["simbol"], e["ts"], q24["ts"])
    acop = sum(1 for q in tr if q is not None)
    baza = dict(k=it["k"], zi=datetime.fromtimestamp(e["ts"] / 1000, timezone.utc).date().isoformat(), sens=s, x=dec["x"],
                decizie=dec["decizie"], d10=dec.get("d10"), d13=dec.get("d13"), la_timp=dec["la_timp"], traseu_ore=acop,
                q24_ts=q24["ts"], q_exec_ts=qx["ts"])
    if vol0 is None or acop < MIN_TRASEU:
        return dict(baza, stare="incert", motiv=("fără volatilitatea de la intrare" if vol0 is None else f"traseu orar insuficient ({acop}/24)"),
                    matur_la=q24["ts"])
    nivel = m0 * (1 - s * K_STOP * vol0 * math.sqrt(24) / 1e4)
    q_stop = None
    for q in tr:
        if q is not None and ((s > 0 and q["bid"] <= nivel) or (s < 0 and q["ask"] >= nivel)):
            q_stop = _cot(r, it["simbol"], q["ts"]) or q
            break
    if q_stop is not None and q_stop["ts"] >= q24["ts"]:
        q_stop = None
    stop_inainte = q_stop is not None and q_stop["ts"] <= qx["ts"]
    q6e = q_stop if stop_inainte else qx                      # partea închisă la decizie (sau la stop, dacă a venit înainte)
    q_end = q_stop if q_stop is not None else q24
    f6 = _fin_usd(finantare, it["simbol"], e["ts"], q6e["ts"], s, u)
    f24 = _fin_usd(finantare, it["simbol"], e["ts"], q_end["ts"], s, u)
    q6r = dec["q6"]
    f6r = _fin_usd(finantare, it["simbol"], e["ts"], q6r["ts"], s, u)
    c_in = FEE * u * (e["ask"] if s > 0 else e["bid"])
    cost = lambda q: c_in + FEE * u * q["mid"] + u * (q["ask"] - q["bid"]) / 2 + u * (e["ask"] - e["bid"]) / 2
    rez = dict(baza, matur_la=q_end["ts"], stop=q_stop is not None, stop_inainte_decizie=stop_inainte, stop_ts=q_stop["ts"] if q_stop else None,
               net6=_net_iesire(e, q6e, s, u, f6), net24=_net_iesire(e, q_end, s, u, f24),
               net6_retro=_net_iesire(e, q6r, s, u, f6r), cost6=cost(q6e), cost24=cost(q_end),
               ore6=(q6e["ts"] - e["ts"]) / H, ore24=(q_end["ts"] - e["ts"]) / H,
               preturi=dict(q6e=q6e, q_end=q_end, q6r=q6r))
    if rez["net6"] is None or rez["net24"] is None:
        rez.update(stare="provizoriu", motiv="finanțare lipsă (seria incompletă) — se reîncearcă")
    else:
        rez.update(stare="complet", delta_pb=(rez["net24"] - rez["net6"]) / NOMINAL * 1e4, net24_pb=rez["net24"] / NOMINAL * 1e4)
    return rez


def ciclu(registru, dosar, finantare=None, acum_ms: int | None = None, stiri=None) -> dict:
    """V2: decizii la timp, rezultate cu revizii, reîncercarea finanțării, reantrenare la 6 h și la corectare. Idempotent."""
    acum = int(acum_ms or time.time() * 1000)
    if not Path(registru).exists():
        return dict(stare="registrul M21 lipsește")
    st = dict(decizii_noi=0, rezultate_noi=0, revizii_noi=0, fara_cotatie=0, tardive=0, incerte=0)
    with closing(_db2(dosar)) as w, closing(_ro(registru)) as r:
        simboluri = [s for (s,) in r.execute("SELECT DISTINCT simbol FROM inst21 WHERE ts > ?", (acum - 2 * ZI,))]
        slot = acum // (6 * H) * (6 * H)
        model, ver = _model_curent(w, slot, acum)
        try:
            ref = (json.loads((Path(registru).parent / "referinta_m21.json").read_text(encoding="utf-8")) or {}).get("cohorta")
        except Exception:  # noqa: BLE001
            ref = None
        deja_d = {k for (k,) in w.execute("SELECT k FROM decizie2")}
        exe = {k: json.loads(c) for k, c in w.execute("SELECT k, corp FROM executie2")}
        ult = {}
        for k, rv, c in w.execute("SELECT k, revizie, corp FROM rezultat_rev ORDER BY k, revizie"):
            ult[k] = (rv, json.loads(c))
        for it in intrari(r):
            if it["sens"] == 0 or (ref and it["cohorta"] != ref):
                continue
            e = it["intrare"]
            if it["k"] not in deja_d:
                if acum < e["ts"] + 6 * H or acum > e["ts"] + 9 * H:
                    continue                                      # fără decizie retroactivă
                f = trasaturi_6h(r, it, simboluri)
                if f is None or f["q6"]["ts"] > acum:
                    st["fara_cotatie"] += 1
                    continue
                x = dict(f["x"])
                x["vol_intrare_pb"] = vol_intrare_pb(r, it["simbol"], e["ts"])
                x["lichiditate_unitate"] = "neverificată (bid_size: contracte sau unități) — în afara modelului"
                if stiri is not None:
                    try:
                        x["stiri"] = stiri(it["simbol"], e["ts"], acum)
                    except Exception as exc:  # noqa: BLE001
                        x["stiri"] = {"eroare": str(exc)[:120]}
                d = decizie_continuare(model.get("m25"), x)
                corp = dict(k=it["k"], simbol=it["simbol"], sens=it["sens"], t=it["t"], intrare_ts=e["ts"], decizie_ts=f["q6"]["ts"],
                            scris_la=acum, la_timp=acum <= f["q6"]["ts"] + TARDIV_MS, x=x, q6=f["q6"], decizie=d,
                            d10=decizie_m10(model.get("m10"), x), d13=decizie_m13(model.get("m13"), x), versiune=ver)
                w.execute("INSERT OR IGNORE INTO decizie2 VALUES (?,?,?,?,?,?)", (it["k"], f["q6"]["ts"], acum, None,
                                                                                 json.dumps(corp, default=str), _sha(corp)))
                st["decizii_noi"] += 1
                st["tardive"] += 0 if corp["la_timp"] else 1
                deja_d.add(it["k"])
            if it["k"] not in deja_d:
                continue
            if it["k"] not in exe:                                # execuția: prima cotație STRICT după scriere + latență, deja sosită
                sc = w.execute("SELECT scris FROM decizie2 WHERE k = ?", (it["k"],)).fetchone()[0]
                qx = _cot(r, it["simbol"], sc + LATENTA_MS, tol=2 * H)
                if qx is None or qx["ts"] > acum:
                    continue
                w.execute("INSERT OR IGNORE INTO executie2 VALUES (?,?,?)", (it["k"], qx["ts"], json.dumps(qx)))
                w.execute("UPDATE decizie2 SET exec_ts = ? WHERE k = ? AND exec_ts IS NULL", (qx["ts"], it["k"]))
                exe[it["k"]] = qx
            prev = ult.get(it["k"])
            if prev is not None and prev[1].get("stare") != "provizoriu":
                continue
            if e["ts"] + 24 * H > acum:
                continue
            dec = json.loads(w.execute("SELECT corp FROM decizie2 WHERE k = ?", (it["k"],)).fetchone()[0])
            dec["q_exec"] = exe[it["k"]]
            rez = _calculeaza(r, it, dec, finantare)
            if rez is None or rez["matur_la"] > acum:
                continue
            if prev is not None and rez.get("stare") == "provizoriu":
                continue                                          # tot fără finanțare: nicio revizie nouă
            rv = 0 if prev is None else prev[0] + 1
            sha0 = _sha(rez) if prev is None else w.execute("SELECT sha_initial FROM rezultat_rev WHERE k = ? AND revizie = 0",
                                                             (it["k"],)).fetchone()[0]
            disp = acum if rez["stare"] in ("complet", "incert") else None
            motiv = "prima maturizare" if prev is None else "finanțare sosită (aceleași prețuri și ore)"
            if rez["stare"] == "incert":
                st["incerte"] += 1
            w.execute("INSERT OR IGNORE INTO rezultat_rev VALUES (?,?,?,?,?,?,?,?)",
                      (it["k"], rv, sha0, disp, motiv, VERSIUNE2, json.dumps(rez, default=str), _sha(rez)))
            st["rezultate_noi" if prev is None else "revizii_noi"] += 1
            ult[it["k"]] = (rv, rez)
        w.commit()
        st["raport"] = raport_w2(w, acum)
    return st


BRATE2 = {
    "6h_fix": lambda x: 0.0, "24h_fix": lambda x: 1.0, "jumatate": lambda x: 0.5,
    "adaptiv_M25": lambda x: x["decizie"].get("pastreaza"),
    "E26_M10": lambda x: (x.get("d10") or {}).get("pastreaza"),
    "E26_M13": lambda x: (x.get("d13") or {}).get("pastreaza"),
    "iesi_din_negative": lambda x: 0.0 if (x["x"].get("latent_pb") or 0) < 0 else 1.0,
}


def _brate2(rows, cheie_net6="net6"):
    out = {}
    grup = {}
    for x in rows:
        grup.setdefault((x["zi"], x["sens"]), []).append(x)
    unif = {}
    for g, L in grup.items():
        ws = [x["decizie"].get("pastreaza") for x in L if x["decizie"].get("pastreaza") is not None]
        unif[g] = (sum(ws) / len(ws)) if ws else None
    reguli = dict(BRATE2, durata_aleatoare_pe_zi_si_sens=lambda x: unif[(x["zi"], x["sens"])])
    for nume, f in reguli.items():
        v, zile, c50, usd_ore = [], {}, 0.0, 0.0
        for x in rows:
            wv = f(x)
            if wv is None or x.get(cheie_net6) is None:
                continue
            net = (1 - wv) * x[cheie_net6] + wv * x["net24"]
            v.append(net)
            zile[x["zi"]] = zile.get(x["zi"], 0.0) + net
            c50 += net - 0.5 * ((1 - wv) * x["cost6"] + wv * x["cost24"])
            usd_ore += NOMINAL * ((1 - wv) * x["ore6"] + wv * x["ore24"])
        z = sorted(zile.values())
        out[nume] = dict(n=len(v), net=round(sum(v), 2) if v else None, fara_5_zile_proprii=round(sum(z[:-5]), 2) if len(z) > 5 else None,
                         cost_plus_50=round(c50, 2) if v else None, pierdere_extrema=round(min(v), 2) if v else None,
                         usd_ore=round(usd_ore), net_la_1000_usd_ore=round(sum(v) / usd_ore * 1000, 4) if usd_ore else None)
    return out


def raport_w2(w, acum=None) -> dict:
    u = _ultimele_rev(w, None)
    toate = {}
    for k, rv, c in w.execute("SELECT k, revizie, corp FROM rezultat_rev ORDER BY k, revizie"):
        toate[k] = (rv, json.loads(c))
    stari = {}
    for _, c in toate.values():
        stari[c.get("stare")] = stari.get(c.get("stare"), 0) + 1
    ok = [c for _, c in u.values() if c.get("stare") == "complet"]
    neg = [x for x in ok if (x["x"].get("latent_pb") or 0) < 0]
    decizii = []
    for c, ex in w.execute("SELECT corp, exec_ts FROM decizie2 ORDER BY t_dec DESC LIMIT 12"):
        d = json.loads(c)
        d["exec_ts"] = ex
        decizii.append(d)
    nd = w.execute("SELECT COUNT(*) FROM decizie2").fetchone()[0]
    tard = sum(1 for (c,) in w.execute("SELECT corp FROM decizie2") if not json.loads(c).get("la_timp"))
    m = w.execute("SELECT versiune, corp FROM model2 ORDER BY antrenat_la DESC LIMIT 1").fetchone()
    mc = json.loads(m[1]) if m else {}
    b = _brate2(ok)
    verdict = "nedovedit"
    if b["adaptiv_M25"]["n"] >= 60 and b["24h_fix"]["net"] is not None:
        verdict = "nu bate 24 h fix" if (b["adaptiv_M25"]["net"] or 0) <= b["24h_fix"]["net"] else "peste 24 h fix (nedovedit statistic)"
    return dict(versiune=VERSIUNE2, decizii=nd, decizii_tardive=tard, rezultate=len(toate), stari=stari, complete=len(ok),
                revizii=w.execute("SELECT COUNT(*) FROM rezultat_rev WHERE revizie > 0").fetchone()[0],
                brate=b, brate_negative_la_decizie=_brate2(neg) if neg else None, brate_retro=_brate2(ok, "net6_retro"),
                model=dict(versiune=m[0] if m else None, antrenat_pe=mc.get("antrenat_pe"), motiv=mc.get("motiv"),
                           m25=(mc.get("m25") or {}).get("sha"), m10=(mc.get("m10") or {}).get("sha"), m13=(mc.get("m13") or {}).get("sha"),
                           intrare=mc.get("intrare")),
                ultimele_decizii=[dict(simbol=d["simbol"], sens=d["sens"], decizie_ts=d["decizie_ts"], scris_la=d["scris_la"],
                                       executie_ts=d["exec_ts"], la_timp=d["la_timp"], latent_pb=round(d["x"]["latent_pb"], 1),
                                       pastreaza=d["decizie"].get("pastreaza"), m10=(d.get("d10") or {}).get("pastreaza"),
                                       m13=(d.get("d13") or {}).get("pastreaza"), motiv=d["decizie"].get("motiv"),
                                       stiri=(d["x"].get("stiri") or {}).get("n") if isinstance(d["x"].get("stiri"), dict) else None)
                                  for d in decizii],
                verdict=verdict,
                nota="Execuția deciziei la prima cotație după scriere + 2 s (retrospectiva la +6 h separat, „brate_retro”); stop comun de la "
                     "intrare, cu volatilitatea dinaintea intrării; incertele (traseu sau volatilitate lipsă) excluse; finanțarea lipsă "
                     "se reîncearcă (revizii); nicio generație nu primește autoritate.")


def raport(dosar) -> dict:
    f = Path(dosar) / "continuare.db"
    if not f.exists():
        return dict(stare="încă nu a rulat")
    with closing(_db2(dosar)) as w:
        out = raport_w2(w)
        try:
            v1 = raport_w(w)
            out["istoric_v1"] = dict(rezultate=v1["rezultate"], complete=v1["complete"], brate=v1["brate_toate"])
        except Exception:  # noqa: BLE001
            pass
        return out
