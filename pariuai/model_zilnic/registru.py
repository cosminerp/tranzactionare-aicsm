"""Regula și contabilitatea virtuală a modelului zilnic și a martorului. Numai baza proprie; niciun ordin. Totul e fixat de protocol.json."""
import hashlib
import json
import math
import sqlite3
from contextlib import closing

ZI, ORA = 86_400, 3_600
CAPITAL, ZILE, PRIMELE, SHORT_DIN, MINIM, PARTE = 10_000.0, 7, 40, 30, 15, .20
TAXA = (5.0 + 3.0) * 1e-4             # comision + alunecare, pe latură; spreadul e plătit prin bid/ask
PORNIRE, FEREASTRA = 20 * 60, 6 * ORA
ASTEPTARE_COTATIE = ZI                # o ieșire fără cotație așteaptă o zi, apoi folosește ultima cotație cunoscută
CARTI = ("model", "martor")
SCHEMA = """
CREATE TABLE IF NOT EXISTS zile (zi INTEGER PRIMARY KEY, stare TEXT, scris_la INTEGER, eligibile INTEGER, motiv TEXT, scoruri_sha256 TEXT, amprenta TEXT);
CREATE TABLE IF NOT EXISTS capital (zi INTEGER, carte TEXT, valoare REAL, la INTEGER, PRIMARY KEY (zi, carte));
CREATE TABLE IF NOT EXISTS pozitii (zi INTEGER, carte TEXT, simbol TEXT, unitati REAL, pret_in REAL, cost_in REAL, intrat_la INTEGER, scadenta INTEGER, bid REAL, ask REAL, cotat_la INTEGER,
  pret_out REAL, cost_out REAL, finantare REAL, ore_lipsa INTEGER, brut REAL, net REAL, inchis_la INTEGER, motiv TEXT, PRIMARY KEY (zi, carte, simbol));
CREATE TABLE IF NOT EXISTS scoruri (zi INTEGER, simbol TEXT, scor REAL, vol60 REAL, volum REAL, mid_in REAL, mid_out REAL, cotat_la INTEGER, inchis_la INTEGER, PRIMARY KEY (zi, simbol));
CREATE TABLE IF NOT EXISTS finantare (ora INTEGER, simbol TEXT, rata REAL, PRIMARY KEY (ora, simbol));
"""


def deschide(db):
    c = sqlite3.connect(db, timeout=30); c.executescript(SCHEMA)
    return closing(c)


def cotatii(tickers):
    """{simbol: (bid, ask, rata de finanțare în USD pe unitate și oră sau None)}; contractele suspendate nu au cotație."""
    q = {}
    for t in tickers:
        try:
            b, a = float(t["bid"]), float(t["ask"]); f = t.get("fundingRate"); f = None if f in (None, "") else float(f)
        except (KeyError, TypeError, ValueError):
            continue
        s = str(t.get("symbol", "")).upper()
        if s.startswith("PF_") and 0 < b <= a < math.inf and not t.get("suspended") and not t.get("postOnly"):
            q[s] = (b, a, f if f is not None and math.isfinite(f) else None)
    return q


def alege(P, carte):
    """{simbol: pondere cu semn}, brut 1. P: {simbol: {scor, vol60, volum}}, numai piețe eligibile cu cotație."""
    U = sorted(P, key=lambda s: (-P[s]["volum"], s))[:PRIMELE]
    if len(U) < MINIM:
        return {}
    f = (lambda s: (P[s]["scor"], s)) if carte == "model" else (lambda s: (-P[s]["vol60"], s))
    S = U[:SHORT_DIN]; sh = sorted(S, key=f)[:int(PARTE * len(S))]; lo = sorted((s for s in U if s not in sh), key=f, reverse=True)[:int(PARTE * len(U))]
    w = {}
    for semn, L in ((1, lo), (-1, sh)):
        t = sum(1 / P[s]["vol60"] for s in L)
        w.update({s: semn * .5 / P[s]["vol60"] / t for s in L})
    return w


def finantare(unitati, rate, de_la, pana_la):
    """(USD, ore lipsă): rata pozitivă e plătită de LONG și încasată de SHORT, proporțional cu partea de oră ținută."""
    s, lipsa, t = 0.0, 0, de_la
    while t < pana_la:
        h = t // ORA * ORA; e = min(h + ORA, pana_la); r = rate.get(h)
        if r is None:
            lipsa += 1
        else:
            s -= unitati * r * (e - t) / ORA
        t = e
    return s, lipsa


def _rate(c, de_la):
    R = {}
    for h, s, r in c.execute("SELECT ora, simbol, rata FROM finantare WHERE ora >= ?", (de_la // ORA * ORA,)):
        R.setdefault(s, {})[h] = r
    return R


def deschise(c, acum):
    """Pozițiile deschise, evaluate ca și cum s-ar închide la ultima cotație: bid pentru LONG, ask pentru SHORT, cu costul de ieșire și finanțarea până acum."""
    k = ("zi", "carte", "simbol", "unitati", "pret_in", "cost_in", "intrat_la", "scadenta", "bid", "ask", "cotat_la")
    L = [dict(zip(k, r)) for r in c.execute(f"SELECT {', '.join(k)} FROM pozitii WHERE inchis_la IS NULL")]
    R = _rate(c, min((p["intrat_la"] for p in L), default=acum))
    for p in L:
        u = p["unitati"]; p["pret_out"] = p["bid"] if u > 0 else p["ask"]; p["cost_out"] = abs(u) * p["pret_out"] * TAXA
        p["finantare"], p["ore_lipsa"] = finantare(u, R.get(p["simbol"], {}), p["intrat_la"], acum)
        p["brut"] = u * (p["pret_out"] - p["pret_in"]); p["net"] = p["brut"] - p["cost_in"] - p["cost_out"] + p["finantare"]
    return L


def capital(c, D, carte):
    return CAPITAL + (c.execute("SELECT SUM(net) FROM pozitii WHERE carte = ? AND inchis_la IS NOT NULL", (carte,)).fetchone()[0] or 0.0) + sum(p["net"] for p in D if p["carte"] == carte)


def actualizeaza(db, q, acum):
    """La fiecare 5 minute: cotațiile, rata orei curente, ieșirile scadente, zilele ratate și capitalul zilei. Întoarce ziua de ales acum sau None."""
    zi, h = acum // ZI, acum // ORA * ORA; din_zi = acum - zi * ZI
    with deschide(db) as c, c:
        c.executemany("INSERT OR IGNORE INTO finantare SELECT ?, ?, ? WHERE EXISTS (SELECT 1 FROM pozitii WHERE simbol = ? AND inchis_la IS NULL)", [(h, s, x[2], s) for s, x in q.items() if x[2] is not None])
        c.executemany("UPDATE pozitii SET bid = ?, ask = ?, cotat_la = ? WHERE simbol = ? AND inchis_la IS NULL", [(x[0], x[1], acum, s) for s, x in q.items()])
        c.executemany("UPDATE scoruri SET mid_out = ?, cotat_la = ? WHERE simbol = ? AND inchis_la IS NULL", [((x[0] + x[1]) / 2, acum, s) for s, x in q.items()])
        c.execute("UPDATE scoruri SET inchis_la = ? WHERE inchis_la IS NULL AND (zi + ?) * ? + ? <= ?", (acum, ZILE, ZI, PORNIRE, acum))
        for p in deschise(c, acum):
            are = p["cotat_la"] == acum
            if p["scadenta"] <= acum and (are or acum - p["scadenta"] >= ASTEPTARE_COTATIE):
                m = "ultima cotație cunoscută" if not are else "termen" if acum - p["scadenta"] <= FEREASTRA else "termen, cu întârziere"
                c.execute("UPDATE pozitii SET pret_out = ?, cost_out = ?, finantare = ?, ore_lipsa = ?, brut = ?, net = ?, inchis_la = ?, motiv = ? WHERE zi = ? AND carte = ? AND simbol = ?",
                          (p["pret_out"], p["cost_out"], p["finantare"], p["ore_lipsa"], p["brut"], p["net"], acum, m, p["zi"], p["carte"], p["simbol"]))
        ult = c.execute("SELECT MAX(zi) FROM zile").fetchone()[0]
        if ult is not None:                               # înainte de prima zi scrisă nu există zile ratate
            c.executemany("INSERT INTO zile (zi, stare, scris_la, motiv) VALUES (?, 'ratată', ?, 'aplicația nu a ales în fereastra de 6 ore')", [(z, acum) for z in range(ult + 1, zi + (din_zi >= PORNIRE + FEREASTRA))])
            if din_zi >= PORNIRE:
                D = deschise(c, acum); c.executemany("INSERT OR IGNORE INTO capital VALUES (?,?,?,?)", [(zi, k, capital(c, D, k), acum) for k in CARTI])
        gata = c.execute("SELECT 1 FROM zile WHERE zi = ?", (zi,)).fetchone()
    return None if gata or not PORNIRE <= din_zi < PORNIRE + FEREASTRA else zi


def scrie_zi(db, rezultat, q, acum, amprenta):
    """Scrie alegerea zilei, o singură dată și într-o singură tranzacție; intrarea e la bid/ask citit după calcul."""
    zi = rezultat["zi"]; P = {s: x for s, x in rezultat["piete"].items() if s in q}
    if not zi * ZI + PORNIRE <= acum < zi * ZI + PORNIRE + FEREASTRA:
        return False
    sha = hashlib.sha256(json.dumps(rezultat["piete"], sort_keys=True).encode()).hexdigest()
    with deschide(db) as c, c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT 1 FROM zile WHERE zi = ?", (zi,)).fetchone():
            return False
        W = {k: alege(P, k) for k in CARTI}; ok = bool(W["model"]); D = deschise(c, acum)
        c.execute("INSERT INTO zile VALUES (?,?,?,?,?,?,?)", (zi, "scrisă" if ok else "fără poziții", acum, len(P), None if ok else f"sub {MINIM} piețe eligibile", sha, amprenta))
        for k in CARTI:
            E = capital(c, D, k); c.execute("INSERT OR IGNORE INTO capital VALUES (?,?,?,?)", (zi, k, E, acum))
            for s, w in W[k].items():
                b, a, _ = q[s]; pret = a if w > 0 else b; v = w * E / ZILE
                c.execute("INSERT INTO pozitii (zi, carte, simbol, unitati, pret_in, cost_in, intrat_la, scadenta, bid, ask, cotat_la) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                          (zi, k, s, v / pret, pret, abs(v) * TAXA, acum, (zi + ZILE) * ZI + PORNIRE, b, a, acum))
        if ok:
            for s in sorted(P, key=lambda s: (-P[s]["volum"], s))[:PRIMELE]:
                m = (q[s][0] + q[s][1]) / 2; c.execute("INSERT INTO scoruri VALUES (?,?,?,?,?,?,?,?,NULL)", (zi, s, P[s]["scor"], P[s]["vol60"], P[s]["volum"], m, m, acum))
        c.executemany("INSERT OR IGNORE INTO finantare VALUES (?,?,?)", [(acum // ORA * ORA, s, q[s][2]) for s in {s for w in W.values() for s in w} if q[s][2] is not None])
    return True
