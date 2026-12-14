"""Mandatul 22 §5.2 și §5.4 — controlul duratei și învățarea după intrare, numai în simulare și numai din registrul prospectiv.

- `post22`: la prima rulare orară de după intrare + 6 h, pentru fiecare predicție economică de 24 h (inclusiv abțineri), un instantaneu
  al informațiilor cunoscute ATUNCI: direcția inițială, volatilitatea și beta de la decizie, mișcarea comună BTC de la intrare,
  amplitudinea reziduală (mișcarea activului − β × BTC), spreadul curent, rezultatul latent, ora reală; plus recomandarea modelului de
  continuare (păstrează / redu / ieși), dacă există unul antrenat — scrisă ÎNAINTEA rezultatului. Doar adăugare, cu SHA.
- `durata22`: la maturizare, din cotațiile înghețate: ieșirea ipotetică la +6 h (prima cotație după intrare + 6 h, cu costul ieșirii) și
  la 24 h, excursia favorabilă și adversă pe ore, profitul cedat, costul ieșirii și oportunitatea ratată a abținerilor. Ținta
  învățării: valoarea incrementală a păstrării până la termen față de lichidarea la +6 h, după costurile încă evitabile și finanțarea
  rămasă (comisionul de deschidere, deja plătit în ambele, nu se scade a doua oară).
- modelul de continuare: ridge pe rezultatele mature anterioare (≥ 200), reantrenat săptămânal; recomandările lui rămân
  observaționale (nicio adăugare la pierzătoare, nicio relaxare a stopului, nicio acțiune asupra conturilor) până la validare.
  Modelul de continuare din pachetul M22 (pierdere de 508,43 USD față de referință) e păstrat ca rezultat negativ și NU e activat.
"""
from __future__ import annotations

import json
import math

import numpy as np

from . import registru_m21 as rg

H = rg.H
STRATEGIE = "total_logit_economic"
FX = (rg.COMISION_PB + rg.ALUNECARE_PB) * 1e-4
VARIABILE = ("sens", "vol", "beta", "btc_pb", "rezidual_pb", "spread_pb", "latent_pb")


def init(con):
    con.executescript("""
    CREATE TABLE IF NOT EXISTS post22 (k TEXT PRIMARY KEY, payload TEXT NOT NULL, sha TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS durata22 (k TEXT PRIMARY KEY, payload TEXT NOT NULL, sha TEXT NOT NULL);
    """)
    for t in ("post22", "durata22"):
        for op in ("UPDATE", "DELETE"):
            con.execute(f"CREATE TRIGGER IF NOT EXISTS ban_{op}_{t} BEFORE {op} ON {t} BEGIN SELECT RAISE(ABORT,'registru doar adaugare'); END")


def _mid_dupa(con, simbol, ts, tol=rg.TOLERANTA_COTATIE_MS):
    q = rg.cotatie_dupa(con, simbol, ts, tol)
    return None if q is None else ((q["bid"] + q["ask"]) / 2, q)


def _mid_la(con, simbol, ts):
    r = con.execute("SELECT ts, bid, ask FROM inst21 WHERE simbol = ? AND ts <= ? AND bid > 0 AND ask >= bid ORDER BY ts DESC LIMIT 1",
                    (simbol, int(ts))).fetchone()
    return None if r is None else ((r[1] + r[2]) / 2, {"ts": r[0], "bid": r[1], "ask": r[2]})


def inregistreaza_post(con, acum_ms: int, model: dict | None = None) -> int:
    """Instantaneele +6 h scadente acum (fără informații ulterioare: numai cotații cu ts ≤ acum)."""
    init(con)
    n = 0
    rows = con.execute("SELECT p.k, p.payload, e.payload FROM pred21 p JOIN exec21 e ON e.k = p.k AND e.faza = 'intrare' "
                       "LEFT JOIN post22 x ON x.k = p.k WHERE p.strategie = ? AND p.h = 24 AND x.k IS NULL", (STRATEGIE,)).fetchall()
    for k, pl, el in rows:
        p, e = json.loads(pl), json.loads(el)
        if e.get("stare") != "umplut" or acum_ms < e["ts"] + 6 * H:
            continue
        if acum_ms > e["ts"] + 8 * H:
            continue                                                     # instantaneul trebuia luat la +6 h; nu se retrodatează
        # [M25 §2.7] toate opțiunile se aliniază la PRIMA cotație executabilă de după intrare + 6 h (aceeași ca ieșirea ipotetică
        # din maturizeaza_durata); informațiile sunt luate „la acea oră”, nu la ora rulării (care poate fi până la +8 h)
        q6 = rg.cotatie_dupa(con, p["simbol"], e["ts"] + 6 * H - 1)
        if q6 is None or q6["ts"] > acum_ms:
            continue
        a, qa = (q6["bid"] + q6["ask"]) / 2, q6
        b0, _ = _mid_la(con, "PF_XBTUSD", e["ts"]) or (None, None)
        b1, qb = _mid_la(con, "PF_XBTUSD", q6["ts"]) or (None, None)
        if b0 is None or b1 is None or qb["ts"] < q6["ts"] - 10 * 60_000:
            continue                                                     # fără cotația BTC la aceeași oră: fără instantaneu
        m0 = (e["bid"] + e["ask"]) / 2
        tr = p.get("trasaturi") or {}
        beta = tr.get("beta")                                            # beta = 0 rămâne 0; beta lipsă rămâne lipsă (nu 1)
        sens = int(np.sign(p["pondere"]))
        btc = (b1 / b0 - 1) * 1e4
        mv = (a / m0 - 1) * 1e4
        x = {"sens": sens, "vol": tr.get("vol"), "beta": beta, "btc_pb": btc,
             "rezidual_pb": (mv - beta * btc) if beta is not None else None,
             "spread_pb": (qa["ask"] - qa["bid"]) / a * 1e4, "latent_pb": sens * mv, "ora_informatiei": int(q6["ts"])}
        rec = None
        if model and sens != 0 and all(x.get(v) is not None for v in VARIABILE):
            z = (np.array([x[v] for v in VARIABILE], float) - np.array(model["mu"])) / np.array(model["sd"])
            pred = float(model["w0"] + z @ np.array(model["w"]))
            rec = "păstrează" if pred > model["banda"] else ("ieși" if pred < -model["banda"] else "redu la jumătate")
            rec = {"actiune": rec, "valoare_pastrare_estimata_pb": round(pred, 2), "model": model["sha"]}
        raw = rg.encode(rg._curat({"k": k, "la": int(acum_ms), "intrare_ts": e["ts"], "variabile": x, "recomandare": rec,
                                   "stiri": "indisponibil în emitent (fără sursă cu ora recepției în registrul M21)"}))
        con.execute("BEGIN IMMEDIATE")
        try:
            n += con.execute("INSERT OR IGNORE INTO post22 VALUES (?,?,?)", (k, raw, rg.digest(raw))).rowcount
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
    return n


def maturizeaza_durata(con, finantare=None) -> int:
    """La maturizarea unei predicții economice de 24 h: traiectoria orară din cotații, ieșirea la +6 h vs 24 h, MFE/MAE, profit cedat."""
    init(con)
    n = 0
    rows = con.execute("SELECT p.k, p.payload, o.payload FROM pred21 p JOIN out21 o ON o.k = p.k LEFT JOIN durata22 d ON d.k = p.k "
                       "WHERE p.strategie = ? AND p.h = 24 AND d.k IS NULL", (STRATEGIE,)).fetchall()
    for k, pl, ol in rows:
        p, o = json.loads(pl), json.loads(ol)
        e = rg._exec(con, k, "intrare")
        m0 = (e["bid"] + e["ask"]) / 2
        traiect = []
        for h in range(1, 25):
            x = _mid_dupa(con, p["simbol"], e["ts"] + h * H - 1, 10 * 60_000)
            traiect.append(None if x is None else (x[0] / m0 - 1) * 1e4)
        x6 = _mid_dupa(con, p["simbol"], e["ts"] + 6 * H - 1)
        sens = int(np.sign(p["pondere"]))
        net6 = None
        if x6 is not None:
            q6 = x6[1]
            # [M25 §2.7] finanțarea reală a orelor (intrare, ieșire la +6 h], aceeași convenție ca maturizarea; fără serie completă:
            # ieșirea la +6 h rămâne neevaluată (nu un sfert din finanțarea pe 24 h)
            fin6 = None
            if finantare is not None:
                rate = finantare(p["simbol"], int(e["ts"]), int(q6["ts"]))
                if rate is not None:
                    fin6 = (sum(r[1] * r[2] for r in rate) / m0 if rate and isinstance(rate[0], (tuple, list)) else sum(rate or [])) * 1e4
            brut6 = (x6[0] - m0) / m0 * 1e4
            cl = ((e["ask"] - m0) + (x6[0] - q6["bid"])) / m0 * 1e4 + FX * (e["ask"] + q6["bid"]) / m0 * 1e4
            cs = ((m0 - e["bid"]) + (q6["ask"] - x6[0])) / m0 * 1e4 + FX * (e["bid"] + q6["ask"]) / m0 * 1e4
            if fin6 is not None:
                L6, S6 = brut6 - cl - fin6, -brut6 - cs + fin6
                net6 = {"L_pb": L6, "S_pb": S6, "finantare_long_pb": fin6, "ora_iesire": int(q6["ts"])}
        t = [v for v in traiect if v is not None]
        r = {"k": k, "sens": sens, "traiectorie_pb": traiect, "acoperire_ore": len(t),
             "L24_pb": o["L_pb"], "S24_pb": o["S_pb"], "iesire6": net6,
             "mfe_pb": (max(sens * v for v in t) if t and sens else None), "mae_pb": (min(sens * v for v in t) if t and sens else None)}
        if sens and t:
            fin24 = o["L_pb"] if sens > 0 else o["S_pb"]
            r["profit_cedat_pb"] = r["mfe_pb"] - (sens * o["brut_long_pb"])
            if net6:
                n6 = net6["L_pb"] if sens > 0 else net6["S_pb"]
                r["tinta_pastrare_vs_iesire6_pb"] = fin24 - n6            # valoarea incrementală a păstrării (costuri evitabile incluse)
        elif t:
            r["oportunitate_ratata_pb"] = max(max(t), -min(t))           # abținere: cea mai bună mișcare în oricare sens
        raw = rg.encode(rg._curat(r))
        con.execute("BEGIN IMMEDIATE")
        try:
            n += con.execute("INSERT OR IGNORE INTO durata22 VALUES (?,?,?)", (k, raw, rg.digest(raw))).rowcount
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
    return n


def antreneaza_post(con, banda_pb: float = 10.0, minim: int = 200) -> dict | None:
    """Ridge pe perechile mature (instantaneu +6 h → ținta păstrare vs ieșire). Numai rezultate anterioare; None sub `minim`."""
    init(con)
    X, y = [], []
    for pl, dl in con.execute("SELECT x.payload, d.payload FROM post22 x JOIN durata22 d ON d.k = x.k"):
        a, b = json.loads(pl), json.loads(dl)
        v = a["variabile"]
        if b.get("tinta_pastrare_vs_iesire6_pb") is None or any(v.get(c) is None for c in VARIABILE) or not v["sens"]:
            continue
        X.append([v[c] for c in VARIABILE])
        y.append(b["tinta_pastrare_vs_iesire6_pb"])
    if len(y) < minim:
        return None
    X, y = np.array(X, float), np.array(y, float)
    mu, sd = X.mean(0), X.std(0)
    sd[sd < 1e-9] = 1.0
    Z = (X - mu) / sd
    w0 = float(y.mean())
    w = np.linalg.solve(Z.T @ Z + 0.5 * len(Z) * np.eye(Z.shape[1]), Z.T @ (y - w0))
    m = {"mu": mu.tolist(), "sd": sd.tolist(), "w0": w0, "w": w.tolist(), "banda": banda_pb, "n": len(y), "variabile": list(VARIABILE)}
    m["sha"] = rg.digest(rg.encode(rg._curat(m)))[:12]
    return m


def raport(con) -> dict:
    """Rezumatul duratei pe predicțiile mature: câte câștigătoare la 6 h devin pierzătoare la 24 h și invers, câștigurile mari."""
    init(con)
    R = [json.loads(p) for (p,) in con.execute("SELECT payload FROM durata22")]
    A = [r for r in R if r["sens"] and r.get("iesire6")]
    if not A:
        return {"mature": len(R), "stare": "încă nicio predicție economică de 24 h maturizată"}
    n24 = np.array([r["L24_pb"] if r["sens"] > 0 else r["S24_pb"] for r in A])
    n6 = np.array([r["iesire6"]["L_pb"] if r["sens"] > 0 else r["iesire6"]["S_pb"] for r in A])
    return {"mature": len(R), "active": len(A), "net_mediu_24h_pb": round(float(n24.mean()), 2), "net_mediu_6h_pb": round(float(n6.mean()), 2),
            "verzi_la_6h_rosii_la_24h": int(((n6 > 0) & (n24 < 0)).sum()), "rosii_la_6h_verzi_la_24h": int(((n6 < 0) & (n24 > 0)).sum()),
            "castiguri_mari_24h_peste_100pb": int((n24 >= 100).sum()), "mfe_mediu_pb": round(float(np.mean([r["mfe_pb"] for r in A if r.get("mfe_pb") is not None])), 2),
            "profit_cedat_mediu_pb": round(float(np.mean([r["profit_cedat_pb"] for r in A if r.get("profit_cedat_pb") is not None])), 2)}


def episoade_panou(con, cohorta: str | None, capital: float = 10_000.0) -> dict:
    """Rândurile paginii M22 (același format ca reluarea istorică): [zi, activ, sens, nominal, [USD la ieșire după 0..24 h]] din
    registrul prospectiv (predicții emise la timp, maturizate). Ora 24 = rezultatul exact decontat; orele intermediare = traiectoria
    din cotații minus costul complet (intrare + ieșire), cu finanțarea pro rata. Conexiune doar-citire: tabelele trebuie să existe."""
    rows = []
    sql = ("SELECT p.payload, o.payload, d.payload FROM pred21 p JOIN out21 o ON o.k = p.k JOIN durata22 d ON d.k = p.k "
           "WHERE p.strategie = ? AND p.h = 24" + (" AND p.cohorta = ?" if cohorta else ""))
    for pl, ol, dl in con.execute(sql, (STRATEGIE,) + ((cohorta,) if cohorta else ())):
        p, o, d = json.loads(pl), json.loads(ol), json.loads(dl)
        w = float(p["pondere"])
        if not w:
            continue
        nom = abs(w) * capital / 6
        sens = 1 if w > 0 else -1
        cost = o["cost_long_pb"] if sens > 0 else o["cost_short_pb"]
        fin = o.get("finantare_long_pb", 0.0)
        traiect = [0.0] + list(d["traiectorie_pb"])
        val, ultim = [], 0.0
        for h, v in enumerate(traiect):
            v = ultim if v is None else v
            ultim = v
            val.append(round((sens * v - cost - sens * fin * h / 24) * nom / 1e4, 6))
        val[24] = round((o["L_pb"] if sens > 0 else o["S_pb"]) * nom / 1e4, 6)
        zi = __import__("datetime").datetime.utcfromtimestamp(p["t"] / 1000).strftime("%Y-%m-%d")
        rows.append([zi, p["simbol"][3:-3], sens, round(nom, 4), val])
    rows.sort(key=lambda r: r[0])
    days = sorted({r[0] for r in rows})
    tot = {z: sum(r[4][24] for r in rows if r[0] == z) for z in days}
    exc = sorted(tot, key=lambda z: -tot[z])[:5]
    return {"eticheta": "simulare prospectivă: predicții scrise în registru înaintea rezultatului, cotații înghețate atunci", "rows": rows,
            "days": days, "exc": exc}
