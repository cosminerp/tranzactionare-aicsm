"""[RADAR] M6 (mandatul 07 §5 + 08 §5): traseul unei știri reale prin companie, numai citire.

Pentru o poveste nouă (prima recepție, cheia emisiilor specialistului „Știre nouă”, G1-STI din `company/generatia.py`):
- când am primit-o: ora publicării (`news.ts`), ora recepției (`received_ts`, altfel `avail_ts`) și ora emiterii;
- ce alte articole sunt din aceeași poveste: `stiri_poveste.grupare(..., polaritate=True)` pe știrile din jurul ei,
  plus poveștile legate, dar ținute separat pentru că se contrazic (aprobat / neaprobat, negare, dezmințire, corecție);
- ce fapt s-a extras: entitatea și starea faptului din `gen_emisii.cunoscut` (reperul pe reguli `stiri_stare`; Qwen
  rămâne „indisponibil” cât timp `gen_candidati` spune asta);
- cui a fost distribuită: specialistul G1-STI (piețele numite × orizonturile), birourile companiei care acoperă acele
  piețe (decizia barei în care a sosit știrea: `comp_oportunitati`, `comp_portofoliu`) și „Cine urmează?” (primul șoc
  al pieței în cele 6 ore de după recepție, `uf_evenimente`);
- ce a anticipat fiecare: probabilitatea de mișcare a specialistului față de reperul R2, sensul / câștigul așteptat al
  biroului și dacă a ajuns poziție;
- ce s-a observat la termen: `gen_rezultate` (clasa, randamentul) și `comp_oportunitati.realizat_pb`.

Alegerea automată (definiție fixă, scrisă în răspuns): **reușita** = rândul matur (h principal) cu cea mai mare
probabilitate de mișcare dintre cele în care piața s-a mișcat; **contraexemplul** = rândul matur cu cea mai mare
probabilitate dintre cele în care piața NU s-a mișcat; **ultima** = cea mai recentă poveste emisă.

Controlul DB = API: aceleași cifre renumărate cu SQL direct pe registre (alt drum decât construirea traseului).
Influența asupra ordinelor: zero. Nu scrie nimic în bază (conexiune read-only)."""
import json
import sqlite3
from pathlib import Path

H = 3_600_000
ZI = 24 * H
H_PRINCIPAL = 3                      # = generatia.REGULI["orizont_principal"] (preînregistrat)
FEREASTRA_SOC_H = 6                  # „Cine urmează?”: primul șoc al pieței în 6 h de la recepție
MAX_ARTICOLE = 30
CLASE = {0: "fără mișcare", 1: "sus", 2: "jos", 3: "ambele praguri", 9: "indisponibil"}
NOTA_ALEGERE = ("reușita = rândul matur (h {h}) cu cea mai mare probabilitate de mișcare dintre cele în care piața s-a "
                "mișcat; contraexemplul = rândul matur cu cea mai mare probabilitate dintre cele în care piața nu s-a mișcat; "
                "ultima = cea mai recentă poveste emisă")


def _ro(db):
    p = Path(db)
    if not p.exists():
        raise FileNotFoundError(f"baza nu există: {p}")
    con = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True, timeout=10)
    return con


def _tabel(con, nume) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (nume,)).fetchone() is not None


def _r(x, d=4):
    return None if x is None else round(float(x), d)


def _ales(con, h: int = H_PRINCIPAL) -> dict:
    """Cheile alese automat: reușita, contraexemplul și ultima poveste (definiția în NOTA_ALEGERE)."""
    q = ("SELECT g.cheie, g.symbol, g.p FROM gen_emisii g JOIN gen_rezultate r ON r.cand_id = g.cand_id AND r.cheie = g.cheie "
         "AND r.symbol = g.symbol AND r.h = g.h WHERE g.cand_id = 'G1-STI' AND g.h = ? AND g.p IS NOT NULL AND r.y = ? "
         "ORDER BY g.p DESC, COALESCE(g.t_receptie, g.ts_bara) DESC, g.cheie, g.symbol LIMIT 1")
    out = {}
    for nume, y in (("reusita", 1), ("contraexemplu", 0)):
        r = con.execute(q, (int(h), y)).fetchone()
        out[nume] = {"cheie": r[0], "symbol": r[1], "p": _r(r[2])} if r else None
    r = con.execute("SELECT cheie FROM gen_emisii WHERE cand_id = 'G1-STI' AND h > 0 ORDER BY COALESCE(t_receptie, ts_bara) DESC, cheie LIMIT 1").fetchone()
    out["ultima"] = {"cheie": r[0]} if r else None
    return out


def lista(con, n: int = 30, h: int = H_PRINCIPAL) -> list:
    """Ultimele povești emise de G1-STI (numai cele cu piețe în univers), cu starea la termen pe h principal."""
    rows = con.execute(
        "SELECT g.cheie, MIN(COALESCE(g.t_receptie, g.ts_bara)), COUNT(DISTINCT g.symbol), SUM(g.h = ?), "
        "SUM(CASE WHEN g.h = ? AND r.y IS NOT NULL THEN 1 ELSE 0 END), SUM(CASE WHEN g.h = ? AND r.y = 1 THEN 1 ELSE 0 END), "
        "MAX(g.provenienta) FROM gen_emisii g LEFT JOIN gen_rezultate r ON r.cand_id = g.cand_id AND r.cheie = g.cheie "
        "AND r.symbol = g.symbol AND r.h = g.h WHERE g.cand_id = 'G1-STI' AND g.h > 0 GROUP BY g.cheie "
        "ORDER BY MIN(COALESCE(g.t_receptie, g.ts_bara)) DESC, g.cheie LIMIT ?", (int(h), int(h), int(h), int(n))).fetchall()
    tit = {}
    if rows and _tabel(con, "news"):
        q = ",".join("?" * len(rows))
        tit = {i: t for i, t in con.execute(f"SELECT id, title FROM news WHERE id IN ({q})", [r[0] for r in rows])}
    return [{"cheie": k, "receptie": None if t is None else int(t), "titlu": (tit.get(k) or "")[:140], "piete": int(np_), "randuri_h": int(nh or 0),
             "mature_h": int(m or 0), "miscate_h": int(mv or 0), "provenienta": pv} for k, t, np_, nh, m, mv, pv in rows]


def _stire(con, cheie: str) -> dict | None:
    if not _tabel(con, "news"):
        return None
    r = con.execute("SELECT id, ts, title, source, url, symbols, avail_ts, received_ts FROM news WHERE id = ?", (cheie,)).fetchone()
    if not r:
        return None
    rec = r[7] if r[7] is not None else (r[6] if r[6] is not None else r[1])
    return {"id": r[0], "publicat": r[1], "titlu": r[2], "sursa": r[3], "url": r[4], "simboluri": [s for s in str(r[5] or "").split(",") if s],
            "disponibil": r[6], "receptie": int(rec) if rec is not None else None,
            "publicare_receptie_min": _r((rec - r[1]) / 60000, 1) if rec is not None and r[1] is not None else None}


def _poveste(con, cheie: str, tr: int) -> dict:
    """Articolele din aceeași poveste (și poveștile legate, ținute separat pentru contradicție), după regula din
    `stiri_poveste.grupare(polaritate=True)`, aplicată pe știrile din [tr − 48 h, tr + 24 h]."""
    from . import stiri_poveste
    d = con.execute("SELECT id, COALESCE(received_ts, avail_ts, ts) AS t, title, COALESCE(symbols, ''), source FROM news "
                    "WHERE COALESCE(received_ts, avail_ts, ts) >= ? AND COALESCE(received_ts, avail_ts, ts) <= ? ORDER BY t, id",
                    (int(tr) - 2 * ZI, int(tr) + ZI)).fetchall()
    if not d:
        return {"articole": [], "n": 0, "surse": 0, "legate": []}
    g = stiri_poveste.grupare([x[0] for x in d], [x[1] for x in d], [x[2] for x in d], [x[3] for x in d], polaritate=True)
    idx = {x[0]: i for i, x in enumerate(d)}
    if cheie not in idx:
        return {"articole": [], "n": 0, "surse": 0, "legate": []}
    pov = g["pov"][idx[cheie]]
    art = [{"id": x[0], "titlu": (x[2] or "")[:160], "sursa": x[4], "receptie": int(x[1]), "dupa_min": _r((x[1] - tr) / 60000, 1),
            "jaccard": _r(g["jac"][i], 3), "primul": g["pov"][i] == x[0]}
           for i, x in enumerate(d) if g["pov"][i] == pov]
    leg = [{"id": x[0], "titlu": (x[2] or "")[:160], "sursa": x[4], "receptie": int(x[1]), "motiv": g["motiv"][i]}
           for i, x in enumerate(d) if g["legata"][i] == pov and g["pov"][i] != pov]
    return {"id_poveste": pov, "este_prima": pov == cheie, "articole": art[:MAX_ARTICOLE], "n": len(art),
            "surse": len({a["sursa"] for a in art}), "legate": leg[:10], "n_legate": len(leg),
            "regula": "aceeași piață, ≥ 3 cuvinte de conținut comune, Jaccard ≥ 0,30, numai articole anterioare; contradicțiile rămân povești separate, legate"}


def traseu(con, cheie: str | None = None, alegere: str | None = None, h: int = H_PRINCIPAL) -> dict:
    """Traseul complet al unei povești. `cheie` = id-ul știrii (prima recepție); fără cheie, `alegere` ∈
    {reusita, contraexemplu, ultima} (implicit: reușita, altfel ultima)."""
    if not _tabel(con, "gen_emisii") or not _tabel(con, "news"):
        return {"exista": False, "motiv": "registrele generației (gen_*) sau tabelul news lipsesc încă: specialistul „Știre nouă” nu a emis nimic"}
    ales = _ales(con, h)
    if not cheie:
        alegere = alegere or ("reusita" if ales.get("reusita") else "ultima")
        a = ales.get(alegere)
        if not a:
            return {"exista": False, "alese": ales, "nota_alegere": NOTA_ALEGERE.format(h=h),
                    "motiv": f"nicio poveste pentru „{alegere}” încă (lipsesc rânduri mature pe h {h})" if alegere != "ultima"
                    else "specialistul „Știre nouă” nu a emis încă nicio poveste cu piețe în univers"}
        cheie = a["cheie"]
    else:
        alegere = alegere or "aleasa"
    st = _stire(con, cheie)
    em = con.execute("SELECT g.symbol, g.h, g.p, g.ref_r2, g.actiune, g.emis_la, g.t_receptie, g.ts_bara, g.provenienta, g.cunoscut, "
                     "r.y, r.clasa, r.r_pb, r.matur_la FROM gen_emisii g LEFT JOIN gen_rezultate r ON r.cand_id = g.cand_id "
                     "AND r.cheie = g.cheie AND r.symbol = g.symbol AND r.h = g.h WHERE g.cand_id = 'G1-STI' AND g.cheie = ? "
                     "ORDER BY g.symbol, g.h", (cheie,)).fetchall()
    if not em and not st:
        return {"exista": False, "cheie": cheie, "motiv": "nu există nici știrea, nici emisii G1-STI cu această cheie", "alese": ales}
    tr = (st or {}).get("receptie") or (em[0][6] if em else None) or (em[0][7] if em else None)
    ts_bara = em[0][7] if em else ((int(tr) // H) * H if tr else None)
    emis_la = min(x[5] for x in em) if em else None
    # faptul extras (același pentru toate piețele poveștii; se ia de pe primul rând care îl are)
    cun = {}
    for x in em:
        try:
            c = json.loads(x[9] or "{}")
        except ValueError:
            c = {}
        if c.get("stare") or c.get("titlu"):
            cun = c
            break
    q = con.execute("SELECT stare, motiv FROM gen_candidati WHERE cand_id = 'G1-STI-QWEN'").fetchone() if _tabel(con, "gen_candidati") else None
    fapt = {"entitati": sorted({x[0] for x in em if x[0] != "-"}), "stare": cun.get("stare"), "extragere": cun.get("extragere"),
            "entitate_validata": cun.get("entitate_validata"), "model": cun.get("model"),
            "qwen": {"stare": q[0], "motiv": q[1]} if q else None}
    # piețele: specialistul, biroul, „Cine urmează?”, termenul
    piete = []
    simb = sorted({x[0] for x in em if x[0] != "-"})
    for s in simb:
        sp = [{"h": int(x[1]), "p": _r(x[2]), "r2": _r(x[3]), "actiune": x[4], "emis_la": int(x[5]), "provenienta": x[8],
               "matur": x[11] is not None,
               "rezultat": None if x[11] is None else {"clasa": int(x[11]), "text": CLASE.get(int(x[11]), str(x[11])),
                                                       "y": None if x[10] is None else int(x[10]), "r_pb": _r(x[12], 1), "matur_la": x[13]}}
              for x in em if x[0] == s]
        birou = None
        if ts_bara is not None and _tabel(con, "comp_oportunitati"):
            o = con.execute("SELECT desk, sens, mu_pb, p_net_pozitiv, realizat_pb, experiment FROM comp_oportunitati WHERE ts = ? AND symbol = ? "
                            "ORDER BY desk, sens", (int(ts_bara), s)).fetchall()
            desk = o[0][0] if o else None
            if desk is None and _tabel(con, "comp_instrumente"):
                r = con.execute("SELECT desk FROM comp_instrumente WHERE symbol = ?", (s,)).fetchone()
                desk = r[0] if r else None
            poz = []
            if _tabel(con, "comp_portofoliu"):
                poz = [{"sens": int(a), "w_cio": _r(b), "w_cro": _r(c), "realizat_pb": _r(d, 1)} for a, b, c, d in con.execute(
                    "SELECT sens, w_cio, w_cro, realizat_pb FROM comp_portofoliu WHERE ts = ? AND symbol = ? ORDER BY sens", (int(ts_bara), s))]
            birou = {"desk": desk, "ts": int(ts_bara),
                     "idei": [{"sens": int(b), "mu_pb": _r(c, 1), "p_net_pozitiv": _r(d, 3), "realizat_pb": _r(e, 1), "experiment": bool(f)}
                              for _, b, c, d, e, f in o],
                     "pozitie": poz}
        soc = None
        if tr is not None and _tabel(con, "uf_evenimente"):
            r = con.execute("SELECT event_id, ts, sens, z, r_pb, t_emitere FROM uf_evenimente WHERE sursa = ? AND ts >= ? AND ts < ? "
                            "ORDER BY ts LIMIT 1", (s, int(ts_bara), int(tr) + FEREASTRA_SOC_H * H)).fetchone()
            if r:
                soc = {"event_id": r[0], "ts": int(r[1]), "sens": int(r[2]), "z": _r(r[3], 2), "r_pb": _r(r[4], 1),
                       "dupa_receptie_min": _r((int(r[1]) + H - int(tr)) / 60000, 0)}
        piete.append({"symbol": s, "specialist": sp, "birou": birou, "soc_urmator": soc})
    # verdictul pe h principal: Brier al specialistului față de R2, pe rândurile mature
    m = [(x[2], x[3], x[10]) for x in em if int(x[1]) == int(h) and x[10] is not None and x[2] is not None]
    verdict = {"h": int(h), "n_mature": len(m), "miscate": sum(1 for _, _, y in m if y == 1)}
    if m:
        verdict["brier"] = _r(sum((p - y) ** 2 for p, _, y in m) / len(m))
        r2 = [(b, y) for _, b, y in m if b is not None]
        verdict["brier_r2"] = _r(sum((b - y) ** 2 for b, y in r2) / len(r2)) if len(r2) == len(m) else None
        b, b2 = verdict["brier"], verdict["brier_r2"]
        verdict["fata_de_r2"] = None if b2 is None else ("egal" if abs(b - b2) < 5e-5 else ("mai_bun" if b < b2 else "mai_slab"))
    distr = [{"cui": "G1-STI · Știre nouă (specialist în umbră)", "ce": f"{len(simb)} piețe × {len({int(x[1]) for x in em if int(x[1]) > 0})} orizonturi = {sum(1 for x in em if int(x[1]) > 0)} prognoze",
              "la": emis_la}]
    birouri = sorted({p["birou"]["desk"] for p in piete if p["birou"] and p["birou"]["desk"]})
    if birouri:
        distr.append({"cui": "birourile companiei: " + ", ".join(birouri), "ce": "decizia barei în care a sosit știrea (în umbră)", "la": ts_bara + H if ts_bara is not None else None})
    socuri = [p for p in piete if p["soc_urmator"]]
    distr.append({"cui": "„Cine urmează?”", "ce": (f"{len(socuri)} din {len(piete)} piețe au avut un șoc propriu în {FEREASTRA_SOC_H} h de la recepție"
                                                   if piete else "nicio piață în univers"), "la": None})
    if fapt["qwen"]:
        distr.append({"cui": "G1-STI-QWEN · extragerea cu Qwen", "ce": f"nu a primit-o: {fapt['qwen']['stare']}", "la": None})
    fara = [x for x in em if x[0] == "-"]
    out = {"exista": True, "cheie": cheie, "alegere": alegere, "alese": ales, "nota_alegere": NOTA_ALEGERE.format(h=h),
           "stire": st, "emis_la": emis_la, "ts_bara": ts_bara,
           "receptie_emitere_min": _r((emis_la - tr) / 60000, 1) if emis_la is not None and tr is not None else None,
           "provenienta": em[0][8] if em else None, "fara_piata_in_univers": bool(fara) and not simb,
           "poveste": _poveste(con, cheie, tr) if tr is not None else {"articole": [], "n": 0, "surse": 0, "legate": []},
           "fapt": fapt, "distributie": distr, "piete": piete, "verdict": verdict,
           "influenta_ordine": "zero: specialistul și birourile companiei sunt în umbră"}
    out["control"] = control(con, out)
    return out


def control(con, T: dict) -> dict:
    """DB = API: cifrele traseului renumărate cu SQL direct pe registre (alt drum decât construirea lui)."""
    k = T["cheie"]
    v = []

    def chk(nume, db, api):
        v.append({"verificare": nume, "db": db, "api": api, "ok": db == api})

    chk("prognoze G1-STI ale poveștii (h > 0)", con.execute("SELECT COUNT(*) FROM gen_emisii WHERE cand_id='G1-STI' AND cheie=? AND h>0", (k,)).fetchone()[0],
        sum(len(p["specialist"]) for p in T["piete"]))
    chk("prognoze mature", con.execute("SELECT COUNT(*) FROM gen_rezultate WHERE cand_id='G1-STI' AND cheie=? AND h>0", (k,)).fetchone()[0],
        sum(1 for p in T["piete"] for s in p["specialist"] if s["matur"]))
    chk("piețe numite în univers", con.execute("SELECT COUNT(DISTINCT symbol) FROM gen_emisii WHERE cand_id='G1-STI' AND cheie=? AND symbol<>'-'", (k,)).fetchone()[0],
        len(T["piete"]))
    h = T["verdict"]["h"]
    r = con.execute("SELECT COUNT(*), SUM(r.y), SUM((g.p - r.y) * (g.p - r.y)) FROM gen_emisii g JOIN gen_rezultate r ON r.cand_id=g.cand_id "
                    "AND r.cheie=g.cheie AND r.symbol=g.symbol AND r.h=g.h WHERE g.cand_id='G1-STI' AND g.cheie=? AND g.h=? AND r.y IS NOT NULL "
                    "AND g.p IS NOT NULL", (k, h)).fetchone()
    chk(f"rânduri mature pe h {h}", r[0], T["verdict"]["n_mature"])
    chk(f"piețe mișcate pe h {h}", int(r[1] or 0), T["verdict"]["miscate"])
    chk(f"Brier pe h {h}", _r(r[2] / r[0]) if r[0] else None, T["verdict"].get("brier"))
    if T["ts_bara"] is not None and _tabel(con, "comp_oportunitati") and T["piete"]:
        q = ",".join("?" * len(T["piete"]))
        chk("ideile birourilor la bara recepției", con.execute(f"SELECT COUNT(*) FROM comp_oportunitati WHERE ts=? AND symbol IN ({q})",
                                                               [T["ts_bara"], *[p["symbol"] for p in T["piete"]]]).fetchone()[0],
            sum(len(p["birou"]["idei"]) for p in T["piete"] if p["birou"]))
    if T["stire"]:
        chk("titlul știrii", con.execute("SELECT title FROM news WHERE id=?", (k,)).fetchone()[0], T["stire"]["titlu"])
    return {"verificari": v, "ok": sum(x["ok"] for x in v), "total": len(v)}


# ------------------------------------------------------------------------------------------------ intrarea din web.py
def traseu_db(db, cheie: str | None = None, alegere: str | None = None, n: int = 30) -> dict:
    con = _ro(db)
    try:
        out = traseu(con, cheie or None, alegere or None)
        out["lista"] = lista(con, n) if _tabel(con, "gen_emisii") else []
        return out
    finally:
        con.close()
