"""[AI] M4 (mandatul 08 §1), primul pas: registrul GREȘELILOR mature ale firmei, pe datele existente, fără academie paralelă.

Ce citește (numai citire): afirmațiile firmei din „Cine urmează?” (`uf_evenimente.afisate`: ținta, orizontul, sensul anunțat
la emitere), rezultatele lor mature (`uf_rezultate`), celelalte orizonturi ale aceleiași ținte și știrile legate de
declanșator (`news`). Scrie o singură fotografie JSON în `uf_puls` (cheia `registru_erori`), o dată pe pas; nu rescrie nimic.

Clasele (versiunea `erori-1`, înghețată; se schimbă numai cu versiune nouă). Pentru fiecare afirmație matură (bară, țintă,
orizont h, sens d), cu costul dus-întors C = 16 pb + spreadul median al țintei (ca în restul aplicației):
  corect               ținta a atins pragul în sensul anunțat după prima oră, iar d × r_h − C > 0;
  mișcare consumată    a atins pragul în sensul anunțat, dar în PRIMA oră: o intrare la T + 1 bară (execuția reală) vine
                       după mișcare;
  cost peste avantaj   a atins pragul în sensul anunțat după prima oră, dar d × r_h − C ≤ 0;
  direcție inversă     a atins pragul în sensul opus;
  orizont greșit       la h nu s-a mișcat, dar la alt orizont al aceleiași prognoze a atins pragul în sensul anunțat;
  fără mișcare         la niciun orizont nu a atins pragul în sensul anunțat și la h nu s-a mișcat;
  știre republicată    (se suprapune peste celelalte) declanșatorul avea știri, iar fiecare poveste fusese recepționată
                       deja cu peste 6 h înainte (același titlu) — firma a reacționat la o știre veche;
  ordine ambiguă / indisponibil   intră doar în acoperire.
Abținerea: pe declanșatoarele fără nicio afirmație, „urmarea în sensul sursei” pe toate țintele cu rezultat (d = sensul
șocului), netă după C, e oportunitatea ratată contrafactuală (dacă e pozitivă) sau pierderea evitată (dacă e negativă).
Situațiile corecte se numără ca oricare altă clasă. Toate sumele sunt CONTRAFACTUALE (1.000 USD noțional pe afirmație):
„Cine urmează?” nu trimite ordine, deci pierderile înregistrate sunt 0 USD și se raportează separat.
Prioritatea unei probleme: zilele distincte în care apare, apoi |USD contrafactual|; alături, acoperirea datelor și
costul estimat al cercetării (declarat mai jos, nu măsurat). Fereastra: ultimele 14 zile de declanșatoare cu rezultat matur
(ziua = ziua UTC a barei declanșatoare); nu folosește intervalul sigilat al altor examene."""
from __future__ import annotations

import json
import sqlite3
import time

import numpy as np
import pandas as pd

H = 3_600_000
ZI = 24 * H
REGULI = {"versiune": "erori-1", "fereastra_zile": 14, "cost_fix_pb": 16.0, "spread_implicit": 0.0005,
          "republicata_ore": 6, "notional_usd": 1000.0, "exemple": 3}
CLASE = ("corect", "miscare_consumata", "cost_peste_avantaj", "directie_inversa", "orizont_gresit", "fara_miscare")
NUME = {"corect": "corect", "miscare_consumata": "mișcare deja consumată (prima oră)", "cost_peste_avantaj": "cost mai mare decât avantajul",
        "directie_inversa": "direcție inversă", "orizont_gresit": "țintă corectă, orizont greșit", "fara_miscare": "fără mișcare",
        "stire_republicata": "știre republicată", "abtinere_ratata": "abținere care a ratat o oportunitate"}
# costul estimat al cercetării pentru a ataca problema (declarat, nu măsurat): mic = un parametru / o regulă existentă,
# mediu = o trăsătură nouă din datele existente, mare = o sursă nouă de date sau un model nou
COST_CERCETARE = {"miscare_consumata": "mic (intrare la emitere sau orizont mai scurt)", "cost_peste_avantaj": "mic (prag de cost la emitere)",
                  "directie_inversa": "mare (model de direcție; reperul R2 bate relațiile)", "orizont_gresit": "mediu (orizontul ales pe relație)",
                  "fara_miscare": "mediu (sarcina „activitate”)", "stire_republicata": "mediu (prima recepție a poveștii)",
                  "abtinere_ratata": "mediu (relații pe sensul sursei)", "corect": "—"}


def _tabel(con, nume) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (nume,)).fetchone() is not None


def _spread_median(con, simboluri, pana_la: int) -> dict:
    """Spreadul median al fiecărei ținte, numai din cotațiile cunoscute la momentul raportului (fără viitor)."""
    if not simboluri or not _tabel(con, "inregistrari"):
        return {}
    q = ",".join("?" * len(simboluri))
    d = pd.read_sql(f"SELECT symbol, spread FROM inregistrari WHERE spread >= 0 AND ts <= ? AND symbol IN ({q})", con,
                    params=[int(pana_la), *simboluri])
    return d.groupby("symbol")["spread"].median().astype(float).to_dict() if len(d) else {}


def _republicate(con, stiri_json: str, t_emitere: int) -> bool | None:
    """True dacă toate poveștile legate de declanșator fuseseră recepționate deja (același titlu) cu > 6 h înainte."""
    try:
        st = json.loads(stiri_json or "[]")
    except ValueError:
        return None
    if not st:
        return None
    if not _tabel(con, "news"):
        return None
    lim = int(t_emitere) - REGULI["republicata_ore"] * H
    for s in st:
        titlu = (s.get("titlu") or "").strip()
        if not titlu:
            return False
        x = con.execute("SELECT 1 FROM news WHERE title LIKE ? AND COALESCE(received_ts, avail_ts, ts) <= ? LIMIT 1",
                        (titlu[:140].replace("%", "") + "%", lim)).fetchone()
        if x is None:
            return False
    return True


def afirmatii(con, acum_ms: int, zile: int | None = None) -> pd.DataFrame:
    """Afirmațiile mature din fereastră, câte un rând pe (eveniment, țintă, orizont), cu clasa greșelii."""
    R = REGULI
    zile = int(zile or R["fereastra_zile"])
    if not (_tabel(con, "uf_evenimente") and _tabel(con, "uf_rezultate")):
        return pd.DataFrame()
    ev = pd.read_sql("SELECT event_id, ts, t_emitere, sursa, sens, afisate, abtinere, stiri, provenienta FROM uf_evenimente "
                     "WHERE ts >= ? AND t_emitere <= ?", con, params=[int(acum_ms) - zile * ZI, int(acum_ms)])
    rows = []
    for e in ev.itertuples(index=False):
        try:
            af = json.loads(e.afisate or "[]")
        except ValueError:
            af = []
        for a in af:
            rows.append({"event_id": e.event_id, "ts": int(e.ts), "t_emitere": int(e.t_emitere), "sursa": e.sursa, "tinta": a.get("tinta"),
                         "h": int(a.get("h")), "d": int(a.get("directie")), "p": float(a.get("p") or np.nan), "stiri": e.stiri,
                         "provenienta": e.provenienta})
    if not rows:
        return pd.DataFrame()
    a = pd.DataFrame(rows)
    ids = sorted(set(a["event_id"]))
    q = ",".join("?" * len(ids))
    rz = pd.read_sql(f"SELECT event_id, tinta, h, clasa, prima_ora, r_pb FROM uf_rezultate WHERE scris_la <= ? AND event_id IN ({q})", con,
                     params=[int(acum_ms), *ids])
    m = a.merge(rz, on=["event_id", "tinta", "h"], how="left")
    m = m[m["clasa"].notna()].copy()                       # numai afirmațiile mature
    if m.empty:
        return m
    # pe aceleași (eveniment, țintă): a atins pragul în sensul anunțat la vreun alt orizont?
    toate = rz.merge(a[["event_id", "tinta", "d"]].drop_duplicates(), on=["event_id", "tinta"])
    toate["in_sens"] = ((toate["d"] == 1) & (toate["clasa"] == 1)) | ((toate["d"] == -1) & (toate["clasa"] == 2))
    alt = toate[toate["in_sens"]].groupby(["event_id", "tinta"])["h"].apply(set).to_dict()
    sp = _spread_median(con, sorted(set(m["tinta"])), int(acum_ms))
    m["cost_pb"] = R["cost_fix_pb"] + m["tinta"].map(lambda s: sp.get(s, R["spread_implicit"])) * 1e4
    m["net_pb"] = m["d"] * m["r_pb"] - m["cost_pb"]
    sus_cod = np.where(m["d"] == 1, 1, 2)
    jos_cod = np.where(m["d"] == 1, 2, 1)
    cl = []
    for r, s_cod, j_cod in zip(m.itertuples(index=False), sus_cod, jos_cod):
        c = int(r.clasa)
        if c in (3, 9):
            cl.append("ambigua" if c == 3 else "indisponibil")
        elif c == s_cod:
            if int(r.prima_ora) <= 1:
                cl.append("miscare_consumata")
            else:
                cl.append("corect" if r.net_pb > 0 else "cost_peste_avantaj")
        elif c == j_cod:
            cl.append("directie_inversa")
        else:  # c == 0: fără mișcare la h
            alte = alt.get((r.event_id, r.tinta), set()) - {int(r.h)}
            cl.append("orizont_gresit" if alte else "fara_miscare")
    m["clasa_eroare"] = cl
    rep = {eid: _republicate(con, st, te) for eid, st, te in m[["event_id", "stiri", "t_emitere"]].drop_duplicates("event_id").itertuples(index=False)}
    m["stire"] = m["event_id"].map(lambda x: rep.get(x) is not None)
    m["stire_republicata"] = m["event_id"].map(lambda x: rep.get(x) is True)
    m["zi"] = (m["ts"] // ZI).astype(int)
    return m.drop(columns=["stiri"])


def abtineri(con, acum_ms: int, zile: int | None = None) -> dict:
    """Declanșatoarele fără afirmație: urmarea în sensul sursei, pe toate țintele cu rezultat matur, netă după cost."""
    R = REGULI
    zile = int(zile or R["fereastra_zile"])
    d = pd.read_sql("SELECT e.ts, e.sens, r.tinta, r.h, r.clasa, r.r_pb FROM uf_evenimente e JOIN uf_rezultate r ON r.event_id = e.event_id "
                    "WHERE e.abtinere = 1 AND e.ts >= ? AND e.t_emitere <= ? AND r.clasa IN (0, 1, 2) AND r.scris_la <= ?", con,
                    params=[int(acum_ms) - zile * ZI, int(acum_ms), int(acum_ms)])
    if d.empty:
        return {"evenimente": 0}
    sp = _spread_median(con, sorted(set(d["tinta"])), int(acum_ms))
    d["net_pb"] = d["sens"] * d["r_pb"] - (R["cost_fix_pb"] + d["tinta"].map(lambda s: sp.get(s, R["spread_implicit"])) * 1e4)
    d["zi"] = (d["ts"] // ZI).astype(int)
    out = {"evenimente": int(d["ts"].nunique()), "perechi": int(len(d)), "zile": int(d["zi"].nunique())}
    for h, g in d.groupby("h"):
        rat, evit = g[g["net_pb"] > 0], g[g["net_pb"] <= 0]
        out[f"h{int(h)}"] = {"perechi": int(len(g)), "net_mediu_pb": round(float(g["net_pb"].mean()), 1),
                             "ratate": int(len(rat)), "usd_ratat": round(float(rat["net_pb"].sum()) * 1e-4 * R["notional_usd"], 2),
                             "evitate": int(len(evit)), "usd_evitat": round(float(-evit["net_pb"].sum()) * 1e-4 * R["notional_usd"], 2)}
    medii = [out[k]["net_mediu_pb"] for k in out if k.startswith("h")]
    out["verdict"] = ("abținerea a ratat (urmarea sursei ar fi câștigat după cost)" if medii and max(medii) > 0 else
                      "abținerea a evitat pierderi (urmarea sursei pierde după cost pe toate orizonturile)")
    return out


def registru(con, acum_ms: int, zile: int | None = None) -> dict:
    """Fotografia registrului: clasele, prioritatea, exemplele datate și abținerile, cu sumele contrafactuale separate."""
    t0 = time.time()
    R = REGULI
    m = afirmatii(con, acum_ms, zile)
    out = {"versiune": R["versiune"], "acum": int(acum_ms), "fereastra_zile": int(zile or R["fereastra_zile"]),
           "sume": "contrafactuale, 1.000 USD noțional pe afirmație (nicio tranzacție trimisă)", "pierderi_inregistrate_usd": 0.0}
    if m is None or m.empty:
        out.update({"afirmatii": 0, "motiv": "nicio afirmație matură în fereastră"})
        out["abtineri"] = abtineri(con, acum_ms, zile) if _tabel(con, "uf_evenimente") else {"evenimente": 0}
        out["durata_ms"] = int((time.time() - t0) * 1000)
        return out
    mat = m[m["clasa_eroare"].isin(CLASE)]
    out["afirmatii"] = int(len(m))
    out["acoperire"] = {"mature_utile": int(len(mat)), "ambigue": int((m["clasa_eroare"] == "ambigua").sum()),
                        "indisponibile": int((m["clasa_eroare"] == "indisponibil").sum()),
                        "pct_utile": round(100.0 * len(mat) / len(m), 1),
                        "cu_stiri": int(m["stire"].sum()), "provenienta": m["provenienta"].value_counts().to_dict()}
    clase = {}
    for c in CLASE + ("stire_republicata",):
        g = mat[mat["stire_republicata"]] if c == "stire_republicata" else mat[mat["clasa_eroare"] == c]
        usd = float(g["net_pb"].sum()) * 1e-4 * R["notional_usd"]
        ex = g.sort_values("net_pb").head(R["exemple"])
        clase[c] = {"nume": NUME[c], "n": int(len(g)), "pct": round(100.0 * len(g) / max(len(mat), 1), 1), "zile": int(g["zi"].nunique()),
                    "net_mediu_pb": (round(float(g["net_pb"].mean()), 1) if len(g) else None), "usd_contrafactual": round(usd, 2),
                    "cost_cercetare": COST_CERCETARE.get(c, "—"),
                    "acoperire": ("fără știri legate în fereastră" if c == "stire_republicata" and not m["stire"].any() else "da"),
                    "exemple": [{"event_id": x.event_id, "tinta": x.tinta, "h": int(x.h), "d": int(x.d), "r_pb": round(float(x.r_pb), 1),
                                 "net_pb": round(float(x.net_pb), 1), "prima_ora": int(x.prima_ora)} for x in ex.itertuples(index=False)]}
    out["clase"] = clase
    gres = [c for c in CLASE if c != "corect"] + ["stire_republicata"]
    out["prioritate"] = [c for c in sorted(gres, key=lambda c: (-clase[c]["zile"], clase[c]["usd_contrafactual"])) if clase[c]["n"] > 0]
    out["pe_orizont"] = {int(h): {c: int((g["clasa_eroare"] == c).sum()) for c in CLASE} for h, g in mat.groupby("h")}
    out["net_total_pb"] = round(float(mat["net_pb"].mean()), 1) if len(mat) else None
    out["usd_contrafactual_total"] = round(float(mat["net_pb"].sum()) * 1e-4 * R["notional_usd"], 2)
    out["abtineri"] = abtineri(con, acum_ms, zile)
    out["durata_ms"] = int((time.time() - t0) * 1000)
    return out


def pas(con, acum_ms: int, emis: int) -> dict:
    """O fotografie pe pas, în `uf_puls` (cheia `registru_erori`); o eroare aici nu oprește nimic (apelantul o prinde)."""
    rez = registru(con, acum_ms)
    con.execute("CREATE TABLE IF NOT EXISTS uf_puls (cheie TEXT PRIMARY KEY, valoare TEXT, scris_la INTEGER)")
    con.execute("INSERT OR REPLACE INTO uf_puls VALUES ('registru_erori', ?, ?)",
                (json.dumps(rez, ensure_ascii=False, default=float), int(emis)))
    con.commit()
    return rez


def citeste(con) -> dict:
    """Ultima fotografie scrisă (pentru panou / API); {} dacă nu există încă."""
    try:
        r = con.execute("SELECT valoare FROM uf_puls WHERE cheie = 'registru_erori'").fetchone()
    except sqlite3.OperationalError:
        return {}
    return json.loads(r[0]) if r else {}
