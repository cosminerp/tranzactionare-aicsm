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


def ciclu(registru, dosar, finantare=None, acum_ms: int | None = None) -> dict:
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


def raport(dosar) -> dict:
    f = Path(dosar) / "continuare.db"
    if not f.exists():
        return dict(stare="încă nu a rulat")
    with closing(_db(dosar)) as w:
        return raport_w(w)
