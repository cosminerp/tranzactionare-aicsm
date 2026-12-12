"""Mandatul 15 §2: registrul comun al piețelor Kraken (versionat), alimentat de `kraken_public.descopera` din pasul periodic al
aplicației (un singur colector; la pornire, la reconectare și apoi la 15 minute).

* `kr_instrumente`: o linie pe cheia stabilă (bursa | loc | produs | cod nativ), cu cheia economică separată, statutul curent,
  ultima versiune văzută, „modelat” (produsul are adaptor în simulator) sau motivul pentru care e doar în studiu;
* `kr_statut_istoric`: fiecare schimbare de statut (nimic nu se șterge);
* `kr_surse`: starea fiecărei surse la fiecare citire;
* `kr_versiuni`: fiecare citire: completă sau parțială, numărările, diferențele față de ultima versiune sănătoasă.
Un răspuns parțial sau o eroare NU înlocuiește ultima versiune sănătoasă (vârsta datelor se publică, intrările afectate se
suspendă); o delistare se confirmă după DOUĂ citiri complete consecutive fără cheie; o suspendare declarată se aplică imediat."""
from __future__ import annotations

import json
import time

from . import kraken_public as kp

INTERVAL_MS = 15 * 60_000
SCHEMA = """
CREATE TABLE IF NOT EXISTS kr_instrumente (cheie TEXT PRIMARY KEY, cheie_economica TEXT, loc TEXT, produs TEXT, cod TEXT, clasa TEXT, statut TEXT,
  modelat INTEGER, motiv_studiu TEXT, bilaterala INTEGER, vol_usd_24h REAL, permis_tara INTEGER, primul_vazut INTEGER, ultimul_vazut INTEGER,
  lipsa_citiri INTEGER, delistat INTEGER, versiune INTEGER, date TEXT);
CREATE TABLE IF NOT EXISTS kr_statut_istoric (cheie TEXT, ts INTEGER, de TEXT, la TEXT, PRIMARY KEY (cheie, ts)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS kr_surse (ts INTEGER, sursa TEXT, ok INTEGER, n INTEGER, eroare TEXT, PRIMARY KEY (ts, sursa)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS kr_versiuni (versiune INTEGER PRIMARY KEY, ts INTEGER, complet INTEGER, numarari TEXT, diferente TEXT, acoperire TEXT);
"""


def migreaza(con):
    con.executescript(SCHEMA)


def _modelat(v: dict) -> tuple[int, str | None]:
    if v["loc"] == "derivatives" and v["clasa"] == "perpetuu":
        return 1, None
    motive = {"scadenta": "studiu: scadența (ultima zi, decontarea, trecerea pe contractul următor) încă nemodelată în brokerul fictiv",
              "expirat": "expirat: doar istoric", "suspendat": "suspendat la sursă: fără intrări",
              "indice_informativ": "indice informativ: nu se tranzacționează",
              "necunoscut": "tip necunoscut: în studiu până la identificare"}
    if v["loc"] == "derivatives":
        return 0, motive.get(v["clasa"], "derivat nemodelat")
    if v["loc"] == "bitnomial_exchange":
        return 0, "Bitnomial: același activ ca perechea internațională; o singură expunere, accesul contului necunoscut"
    if v["clasa"] == "tokenized_asset":
        return 0, "studiu: tokenizat (loturi, sesiuni, evenimente corporative) încă nemodelat în brokerul fictiv"
    return 0, "studiu: spot finanțat integral (cumpărare și vânzarea deținerilor, fără împrumut) încă nemodelat în brokerul fictiv"


def actualizeaza(con, rezultat: dict, acum: int | None = None, analizate: set | None = None) -> dict:
    migreaza(con)
    acum = int(acum if acum is not None else time.time() * 1000)
    for s, v in rezultat["surse"].items():
        con.execute("INSERT OR REPLACE INTO kr_surse VALUES (?,?,?,?,?)", (acum, s, int(bool(v.get("ok"))), v.get("n"), v.get("eroare")))
    ver = (con.execute("SELECT COALESCE(MAX(versiune), 0) FROM kr_versiuni").fetchone()[0] or 0) + 1
    complet = bool(rezultat["complet"])
    vazute = rezultat["instrumente"]
    noi = schimbate = 0
    existente = {k: (st, lc) for k, st, lc in con.execute("SELECT cheie, statut, lipsa_citiri FROM kr_instrumente")}
    for k, v in vazute.items():
        mod, mot = _modelat(v)
        c = v.get("cotatie") or {}
        row = (v.get("cheie_economica"), v["loc"], v["produs"], v["cod"], v["clasa"], v.get("statut"), mod, mot, int(bool(c.get("bilaterala"))),
               v.get("vol_usd_24h"), None if v.get("permis_tara") is None else int(bool(v["permis_tara"])), acum, ver,
               json.dumps({x: v.get(x) for x in ("tick", "multiplicator", "minim", "cost_minim", "lot_zecimale", "expirare_ms", "cotare_norm",
                                                  "conversie", "precizie_cantitate")}, ensure_ascii=False))
        if k not in existente:
            con.execute("INSERT INTO kr_instrumente VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (k, row[0], row[1], row[2], row[3], row[4], row[5], row[6], row[7], row[8], row[9], row[10], acum, acum, 0, 0, ver, row[13]))
            con.execute("INSERT OR IGNORE INTO kr_statut_istoric VALUES (?,?,?,?)", (k, acum, None, v.get("statut")))
            noi += 1
        else:
            if existente[k][0] != v.get("statut"):
                con.execute("INSERT OR IGNORE INTO kr_statut_istoric VALUES (?,?,?,?)", (k, acum, existente[k][0], v.get("statut")))
                schimbate += 1
            con.execute("UPDATE kr_instrumente SET cheie_economica=?, loc=?, produs=?, cod=?, clasa=?, statut=?, modelat=?, motiv_studiu=?, bilaterala=?, "
                        "vol_usd_24h=?, permis_tara=?, ultimul_vazut=?, lipsa_citiri=0, delistat=0, versiune=?, date=? WHERE cheie=?",
                        (*row[:11], acum, ver, row[13], k))
    delistate = 0
    if complet:                                         # o delistare: două citiri COMPLETE consecutive fără cheie
        for k, (st, lc) in existente.items():
            if k in vazute:
                continue
            lc = int(lc or 0) + 1
            if lc >= 2:
                con.execute("UPDATE kr_instrumente SET lipsa_citiri=?, delistat=1, statut='delistat' WHERE cheie=? AND delistat=0", (lc, k))
                if st != "delistat":
                    con.execute("INSERT OR IGNORE INTO kr_statut_istoric VALUES (?,?,?,?)", (k, acum, st, "delistat"))
                    delistate += 1
            else:
                con.execute("UPDATE kr_instrumente SET lipsa_citiri=? WHERE cheie=?", (lc, k))
    acop = acoperire(con, analizate)
    dif = {"noi": noi, "statut_schimbat": schimbate, "delistate_confirmate": delistate}
    con.execute("INSERT INTO kr_versiuni VALUES (?,?,?,?,?,?)", (ver, acum, int(complet), json.dumps(rezultat["numarari"]), json.dumps(dif), json.dumps(acop)))
    con.commit()
    return {"versiune": ver, "complet": complet, **dif, "acoperire": acop}


def acoperire(con, analizate: set | None = None) -> dict:
    tot = con.execute("SELECT COUNT(*) FROM kr_instrumente WHERE delistat = 0").fetchone()[0]
    bil = con.execute("SELECT COUNT(*) FROM kr_instrumente WHERE delistat = 0 AND bilaterala = 1").fetchone()[0]
    eco = con.execute("SELECT COUNT(DISTINCT cheie_economica) FROM kr_instrumente WHERE delistat = 0").fetchone()[0]
    sim = con.execute("SELECT COUNT(*) FROM kr_instrumente WHERE delistat = 0 AND modelat = 1 AND bilaterala = 1 AND statut != 'suspendat' "
                      "AND COALESCE(vol_usd_24h, 0) >= 250000").fetchone()[0]
    permis = dict(con.execute("SELECT COALESCE(permis_tara, -1), COUNT(*) FROM kr_instrumente WHERE delistat = 0 GROUP BY 1").fetchall())
    an = None
    if analizate is not None:
        an = con.execute(f"SELECT COUNT(*) FROM kr_instrumente WHERE delistat = 0 AND cod IN ({','.join('?' * len(analizate))})",
                         [str(x).split("/")[0] for x in analizate]).fetchone()[0] if analizate else 0
    return {"total": tot, "chei_economice": eco, "cotatie_bilaterala": bil, "analizate_de_motor": an, "eligibile_simulare": sim,
            "permise_contului": {"da": permis.get(1, 0), "nu": permis.get(0, 0), "necunoscut": permis.get(-1, 0)}}


def pas(con, acum: int | None = None, fetch=None, analizate: set | None = None) -> dict:
    migreaza(con)
    acum = int(acum if acum is not None else time.time() * 1000)
    u = con.execute("SELECT MAX(ts) FROM kr_versiuni").fetchone()[0]
    if u is not None and acum - int(u) < INTERVAL_MS:
        return {"sarit": "citire recentă"}
    r = kp.descopera(fetch=fetch, country="RO")
    return actualizeaza(con, r, acum, analizate)


def stare(con) -> dict:
    migreaza(con)
    v = con.execute("SELECT versiune, ts, complet, numarari, diferente, acoperire FROM kr_versiuni ORDER BY versiune DESC LIMIT 1").fetchone()
    s = con.execute("SELECT versiune, ts FROM kr_versiuni WHERE complet = 1 ORDER BY versiune DESC LIMIT 1").fetchone()
    if not v:
        return {"stare": "încă nicio citire"}
    return {"ultima_versiune": v[0], "ts": v[1], "completa": bool(v[2]), "numarari": json.loads(v[3]), "diferente": json.loads(v[4]),
            "acoperire": json.loads(v[5]), "ultima_sanatoasa": s[0] if s else None,
            "varsta_sanatoasa_min": round((time.time() * 1000 - s[1]) / 60_000, 1) if s else None,
            "surse": [dict(zip(["sursa", "ok", "n", "eroare"], r)) for r in con.execute("SELECT sursa, ok, n, eroare FROM kr_surse WHERE ts = ?", (v[1],))]}
