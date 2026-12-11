"""Administratorul de poziții al firmei (mandatul 04 §3): din propunerile birourilor face O SINGURĂ poziție economică pe
instrument, în contracte, pe un cont virtual marcat la piață — în umbră și simulare; nu trimite ordine către bursă.

Un cont virtual pe fiecare politică evaluată (aceeași bază: 10.000 USD), o singură dată pe firmă. La fiecare decizie:
  1. ideile ajunse la termen (6 h) ies din țintă; ideile noi ale birourilor intră — fiecare propunere rămâne scrisă, cu
     biroul, versiunea și soarta ei (acceptată / compensată / redusă / respinsă);
  2. CIO: ținta semnată pe instrument = Σ ideilor vii (ideile opuse se compensează; cele identice se adună);
  3. CRO (independent): plafon pe poziție și pe expunerea brută; dacă starea contului e necunoscută (lipsește marcajul
     unei poziții vii) nu aprobă nicio CREȘTERE de expunere — reducerile trec; la fel când pierderea zilei sau cea totală
     a contului atinge stopul (3% / 10% certificate sau mai strict al proprietarului; `contabilitate_stop_firma`);
  4. delta = ținta aprobată − poziția efectivă − cantitatea din ordinele active compatibile; ordinele incompatibile se
     anulează (confirmat) înainte să-și elibereze cantitatea; lot minim, cu restul de rotunjire scris;
  5. execuția simulată la cotația disponibilă (cumpărare la ask, vânzare la bid; spreadul traversat e deja în preț),
     comision o singură dată pe cantitatea executată; trecerea LONG -> SHORT se desparte în închidere + deschidere;
  6. marcajul: capital = numerar + Σ cantitate × (mijloc − preț mediu), cu timestamp comun; preț vechi = calificat.
Identificatori stabili: decizie -> propunere -> țintă -> ordin -> execuție -> înregistrare. Aceeași decizie primită de
două ori (reluare, repornire) nu schimbă nimic."""
from __future__ import annotations

import json
import math

H = 3_600_000
VERSIUNE = "pozitii-1"
CAPITAL = 10_000.0
COMISION = 0.0005              # pe noționalul executat, o singură dată pe execuție (ca brokerul de simulare)
LOT_IMPLICIT = 1e-6
TERMEN_IDEE_H = 6
VARSTA_PRET_MAX_MS = 2 * H
TOLERANTA_PLAFON = 1.25
LIMITE = {"pozitie": 0.10, "brut": 1.00}     # din capital; aceleași plafoane ca la CRO-ul companiei

SCHEMA = """
CREATE TABLE IF NOT EXISTS pm_decizii (decizie_id TEXT PRIMARY KEY, cont TEXT, ts INTEGER, creat_la INTEGER, stare_risc TEXT, rezumat TEXT);
CREATE TABLE IF NOT EXISTS pm_propuneri (decizie_id TEXT, desk TEXT, symbol TEXT, sens INTEGER, pondere REAL, cantitate REAL, sursa TEXT,
  stare TEXT, motiv TEXT, termen_ts INTEGER, PRIMARY KEY (decizie_id, desk, symbol, sens)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS pm_idei (idee_id TEXT PRIMARY KEY, cont TEXT, desk TEXT, symbol TEXT, cantitate REAL, intrare_ts INTEGER,
  termen_ts INTEGER, decizie_id TEXT, stare TEXT, inchisa_la INTEGER);
CREATE TABLE IF NOT EXISTS pm_tinte (decizie_id TEXT, symbol TEXT, pozitie_inainte REAL, in_ordine REAL, tinta_cio REAL, tinta_cro REAL,
  delta REAL, de_executat REAL, rest_rotunjire REAL, pret_ref REAL, verdict TEXT, motiv TEXT, PRIMARY KEY (decizie_id, symbol)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS pm_ordine (ordin_id TEXT PRIMARY KEY, decizie_id TEXT, cont TEXT, symbol TEXT, fel TEXT, cantitate REAL,
  executat REAL, stare TEXT, creat_ts INTEGER, inchis_ts INTEGER);
CREATE TABLE IF NOT EXISTS pm_executii (exec_id TEXT PRIMARY KEY, ordin_id TEXT, cont TEXT, symbol TEXT, ts INTEGER, cantitate REAL, pret REAL,
  mijloc REAL, comision_usd REAL, pnl_realizat_usd REAL);
CREATE TABLE IF NOT EXISTS pm_pozitii (cont TEXT, symbol TEXT, cantitate REAL, pret_mediu REAL, actualizat_ts INTEGER, PRIMARY KEY (cont, symbol)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS pm_jurnal (id INTEGER PRIMARY KEY AUTOINCREMENT, cont TEXT, ts INTEGER, tip TEXT, symbol TEXT, suma_usd REAL,
  ordin_id TEXT, exec_id TEXT);
CREATE TABLE IF NOT EXISTS pm_marcaje (cont TEXT, ts INTEGER, capital REAL, numerar REAL, evaluare REAL, brut REAL, net REAL, stare TEXT,
  detalii TEXT, PRIMARY KEY (cont, ts)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS ix_pm_jurnal_cont ON pm_jurnal (cont, ts);
CREATE INDEX IF NOT EXISTS ix_pm_ordine_cont ON pm_ordine (cont, stare);
"""


# ------------------------------------------------------------------------------------------------ funcții pure
def delta_de_executat(tinta_aprobata: float, pozitie: float, in_ordine_compatibile: float) -> float:
    """Câte contracte mai trebuie cerute: ținta aprobată − poziția efectivă − ce e deja în ordine active compatibile."""
    return tinta_aprobata - pozitie - in_ordine_compatibile


def rotunjeste(cantitate: float, lot: float = LOT_IMPLICIT):
    """Lotul minim: (cantitatea de executat, restul de rotunjire rămas necerut)."""
    if lot <= 0:
        return cantitate, 0.0
    q = math.trunc(round(cantitate / lot, 9)) * lot
    return q, cantitate - q


def desparte_trecerea(pozitie: float, delta: float):
    """La schimbarea de sens ordinul se desparte: (închidere, deschidere). Altfel una dintre ele e zero."""
    if pozitie != 0 and delta != 0 and (pozitie > 0) != (delta > 0):
        inch = -pozitie if abs(delta) >= abs(pozitie) else delta
        return inch, delta - inch
    return 0.0, delta


def compenseaza(idei: list) -> dict:
    """Ținta CIO pe instrument = Σ semnată a ideilor vii. Întoarce {symbol: (tinta, brut_cerut)}."""
    t = {}
    for i in idei:
        a, b = t.get(i["symbol"], (0.0, 0.0))
        t[i["symbol"]] = (a + i["cantitate"], b + abs(i["cantitate"]))
    return t


# ------------------------------------------------------------------------------------------------ registrul
def migreaza(con):
    con.executescript(SCHEMA)


def _numerar(con, cont) -> float:
    return con.execute("SELECT COALESCE(SUM(suma_usd), 0) FROM pm_jurnal WHERE cont = ?", (cont,)).fetchone()[0]


def _pozitii(con, cont) -> dict:
    return {s: (q, pm) for s, q, pm in con.execute("SELECT symbol, cantitate, pret_mediu FROM pm_pozitii WHERE cont = ? AND ABS(cantitate) > 1e-12", (cont,))}


def deschide_cont(con, cont, ts, capital: float = CAPITAL):
    if con.execute("SELECT 1 FROM pm_jurnal WHERE cont = ? AND tip = 'capital_initial'", (cont,)).fetchone() is None:
        con.execute("INSERT INTO pm_jurnal (cont, ts, tip, suma_usd) VALUES (?,?,?,?)", (cont, int(ts), "capital_initial", float(capital)))


def marcheaza(con, cont, ts, cotatii: dict, scrie: bool = True) -> dict:
    """Capitalul marcat la piață, la un timestamp comun. `cotatii`: {symbol: (bid, ask, ts_cotatie)}. O poziție vie fără
    cotație = capital NECUNOSCUT (None), nu zero; o cotație mai veche de 2 h e folosită, dar calificată «preț vechi»."""
    num, poz = _numerar(con, cont), _pozitii(con, cont)
    ev, brut, net, lipsa, vechi = 0.0, 0.0, 0.0, [], []
    for s, (q, pm) in poz.items():
        c = cotatii.get(s)
        if not c or not c[0] or not c[1]:
            lipsa.append(s)
            continue
        mid = (c[0] + c[1]) / 2
        if c[2] is not None and ts - c[2] > VARSTA_PRET_MAX_MS:
            vechi.append(s)
        ev += q * (mid - pm)
        brut += abs(q) * mid
        net += q * mid
    stare = "necunoscut" if lipsa else ("pret_vechi" if vechi else "ok")
    m = {"cont": cont, "ts": int(ts), "numerar": num, "evaluare": None if lipsa else ev, "capital": None if lipsa else num + ev,
         "brut": None if lipsa else brut, "net": None if lipsa else net, "stare": stare, "fara_marcaj": lipsa, "pret_vechi": vechi, "pozitii": len(poz)}
    if scrie:
        con.execute("INSERT OR REPLACE INTO pm_marcaje VALUES (?,?,?,?,?,?,?,?,?)",
                    (cont, int(ts), m["capital"], num, m["evaluare"], m["brut"], m["net"], stare, json.dumps({"fara_marcaj": lipsa, "pret_vechi": vechi})))
    return m


def _executa(con, cont, ordin_id, symbol, cantitate, ts, cot, k):
    """O execuție simulată: cumpărare la ask, vânzare la bid; comision o dată; P&L realizat pe partea care închide."""
    bid, ask = cot[0], cot[1]
    px, mid = (ask if cantitate > 0 else bid), (bid + ask) / 2
    q0, pm0 = con.execute("SELECT COALESCE((SELECT cantitate FROM pm_pozitii WHERE cont=? AND symbol=?), 0), "
                          "COALESCE((SELECT pret_mediu FROM pm_pozitii WHERE cont=? AND symbol=?), 0)", (cont, symbol, cont, symbol)).fetchone()
    inchide = min(abs(cantitate), abs(q0)) if q0 != 0 and (q0 > 0) != (cantitate > 0) else 0.0
    pnl = (1 if q0 > 0 else -1) * inchide * (px - pm0) if inchide else 0.0
    q1 = q0 + cantitate
    if abs(q1) < 1e-12:
        q1, pm1 = 0.0, 0.0
    elif inchide and abs(cantitate) > abs(q0):        # nu ar trebui: trecerea de sens vine despărțită în două ordine
        pm1 = px
    elif inchide:
        pm1 = pm0
    else:
        pm1 = (abs(q0) * pm0 + abs(cantitate) * px) / (abs(q0) + abs(cantitate))
    com = abs(cantitate) * px * COMISION
    eid = f"{ordin_id}:x{k}"
    con.execute("INSERT INTO pm_executii VALUES (?,?,?,?,?,?,?,?,?,?)", (eid, ordin_id, cont, symbol, int(ts), cantitate, px, mid, com, pnl))
    con.execute("INSERT OR REPLACE INTO pm_pozitii VALUES (?,?,?,?,?)", (cont, symbol, q1, pm1, int(ts)))
    con.execute("INSERT INTO pm_jurnal (cont, ts, tip, symbol, suma_usd, ordin_id, exec_id) VALUES (?,?,?,?,?,?,?)", (cont, int(ts), "comision", symbol, -com, ordin_id, eid))
    if inchide:
        con.execute("INSERT INTO pm_jurnal (cont, ts, tip, symbol, suma_usd, ordin_id, exec_id) VALUES (?,?,?,?,?,?,?)",
                    (cont, int(ts), "pnl_realizat", symbol, pnl, ordin_id, eid))
    con.execute("UPDATE pm_ordine SET executat = executat + ?, stare = CASE WHEN ABS(executat + ? - cantitate) < 1e-12 THEN 'executat' ELSE 'partial' END, "
                "inchis_ts = CASE WHEN ABS(executat + ? - cantitate) < 1e-12 THEN ? ELSE inchis_ts END WHERE ordin_id = ?",
                (cantitate, cantitate, cantitate, int(ts), ordin_id))
    return eid


def decide(con, cont: str, ts: int, propuneri: list, cotatii: dict, loturi: dict | None = None, umplere: float = 1.0,
           capital: float = CAPITAL, limite_stop: dict | None = None) -> dict:
    """O decizie de portofoliu a firmei pe contul `cont`, la bara `ts`.
    propuneri: [{desk, symbol, sens (+1/−1), pondere (din capital), sursa, termen_ts?}] — ideile NOI ale birourilor;
    cotatii:   {symbol: (bid, ask, ts_cotatie)} disponibile la trimitere; umplere: fracția executată (simulare).
    Idempotentă: aceeași (cont, ts) a doua oară întoarce rezultatul scris, fără ordine sau fluxuri noi."""
    did = f"{cont}:{int(ts)}"
    vechi = con.execute("SELECT rezumat FROM pm_decizii WHERE decizie_id = ?", (did,)).fetchone()
    if vechi:
        r = json.loads(vechi[0]); r["repetata"] = True
        return r
    loturi = loturi or {}
    deschide_cont(con, cont, ts, capital)
    # ordinele rămase active de la deciziile anterioare: continuă să se execute la cotația de acum (partea rămasă)
    m0 = marcheaza(con, cont, ts, cotatii, scrie=False)
    necunoscut = m0["stare"] == "necunoscut"
    baza = m0["capital"] if m0["capital"] is not None else capital
    try:  # [CONT] P2b (c): pierderea zilei / totală a contului (marcat, înainte de decizie) ca stop la CRO; atins = fără creșteri
        from .. import contabilitate_stop_firma as _sf
        stop = _sf.stare(con, cont, ts, m0["capital"], capital, limite_stop or _sf.limite(con=con))
    except Exception as e:  # noqa: BLE001 — scris în rezumat; o eroare de calcul nu inventează un stop
        stop = {"atins": False, "eroare": repr(e)[:200]}
    # 1) ideile ajunse la termen ies din țintă
    con.execute("UPDATE pm_idei SET stare = 'expirata', inchisa_la = ? WHERE cont = ? AND stare = 'vie' AND termen_ts <= ?", (int(ts), cont, int(ts)))
    vii = [{"symbol": s, "cantitate": q, "desk": d} for s, q, d in con.execute("SELECT symbol, cantitate, desk FROM pm_idei WHERE cont = ? AND stare = 'vie'", (cont,))]
    # 2) propunerile noi -> contracte; toate rămân scrise
    noi, rp = [], []
    for p in propuneri:
        c = cotatii.get(p["symbol"])
        if not c or not c[0] or not c[1]:
            rp.append((did, p["desk"], p["symbol"], int(p["sens"]), float(p["pondere"]), None, p.get("sursa"), "respinsa", "fără cotație bid/ask la trimitere",
                       int(p.get("termen_ts") or ts + TERMEN_IDEE_H * H)))
            continue
        q = p["sens"] * p["pondere"] * baza / ((c[0] + c[1]) / 2)
        noi.append({"symbol": p["symbol"], "cantitate": q, "desk": p["desk"], "p": p})
    poz = _pozitii(con, cont)
    cio = compenseaza(vii + noi)
    cu_ordine = {r[0] for r in con.execute("SELECT DISTINCT symbol FROM pm_ordine WHERE cont = ? AND stare IN ('activ', 'partial')", (cont,))}
    simboluri = sorted(set(cio) | set(poz) | cu_ordine)
    # 3) CRO: plafoane pe capitalul marcat; stare necunoscută = nicio creștere de expunere
    tinte, brut_aprobat, motive_p = {}, 0.0, {}
    for s in simboluri:
        t, _ = cio.get(s, (0.0, 0.0))
        q0 = poz.get(s, (0.0, 0.0))[0]
        c = cotatii.get(s)
        motiv, verdict, t_cro = "", "aprobat", t
        if not c or not c[0] or not c[1]:
            t_cro, verdict, motiv = q0, "blocat", "fără cotație: poziția rămâne neschimbată"
        else:
            mid = (c[0] + c[1]) / 2
            plafon = LIMITE["pozitie"] * baza / mid
            # plafonul se aplică la CREȘTERI; o poziție deja deținută nu e tăiată la fiecare bară doar pentru că prețul a
            # împins-o puțin peste plafon (ar fi rotație fără rost) — decât dacă depășește toleranța de 25%
            mentine = abs(t_cro) <= abs(q0) + 1e-12 and (t_cro > 0) == (q0 > 0) and abs(q0) <= TOLERANTA_PLAFON * plafon
            if abs(t_cro) > plafon + 1e-12 and not mentine:
                t_cro, verdict, motiv = math.copysign(plafon, t_cro), "redus", f"plafonul pe poziție ({LIMITE['pozitie']:.0%} din capital)"
            ramas = max(0.0, LIMITE["brut"] * baza - brut_aprobat) / mid
            if abs(t_cro) > ramas + 1e-12 and not (abs(t_cro) <= abs(q0) + 1e-12 and (t_cro > 0) == (q0 > 0)):
                t_cro, verdict, motiv = math.copysign(max(ramas, abs(q0) if (t_cro > 0) == (q0 > 0) else 0.0), t_cro), "redus", "plafonul expunerii brute"
            creste = abs(t_cro) > abs(q0) + 1e-12 or (q0 != 0 and t_cro != 0 and (t_cro > 0) != (q0 > 0))
            if necunoscut and creste:
                # reducerea riscului existent trece; creșterea nu
                t_cro = q0 if (t_cro > 0) == (q0 > 0) or q0 == 0 else 0.0
                verdict, motiv = "blocat", "starea contului e necunoscută (lipsește marcajul unei poziții vii): nicio creștere de expunere"
            elif stop.get("atins") and creste:
                t_cro = q0 if (t_cro > 0) == (q0 > 0) or q0 == 0 else 0.0
                verdict, motiv = "blocat", _sf.motiv(stop)
            brut_aprobat += abs(t_cro) * mid
        tinte[s] = (q0, t, t_cro, verdict, motiv)
        motive_p[s] = (verdict, motiv)
    # 4) ordinele active: cele incompatibile cu noua diferență se anulează (confirmat) înainte să-și elibereze cantitatea
    ordine_noi, rez_t = [], []
    k_ord = 0
    for s in simboluri:
        q0, t_cio, t_cro, verdict, motiv = tinte[s]
        active = con.execute("SELECT ordin_id, cantitate - executat FROM pm_ordine WHERE cont = ? AND symbol = ? AND stare IN ('activ', 'partial')", (cont, s)).fetchall()
        brut_delta = t_cro - q0
        in_ordine = 0.0
        for oid, rest in active:
            if rest != 0 and brut_delta != 0 and (rest > 0) == (brut_delta > 0) and abs(rest) <= abs(brut_delta) + 1e-12:
                in_ordine += rest                                    # compatibil: rămâne în lucru
            else:
                con.execute("UPDATE pm_ordine SET stare = 'anulat', inchis_ts = ? WHERE ordin_id = ?", (int(ts), oid))
        d = delta_de_executat(t_cro, q0, in_ordine)
        q, rest_r = rotunjeste(d, loturi.get(s, LOT_IMPLICIT))
        c = cotatii.get(s)
        con.execute("INSERT INTO pm_tinte VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (did, s, q0, in_ordine, t_cio, t_cro, d, q, rest_r, None if not c else (c[0] + c[1]) / 2, verdict, motiv))
        rez_t.append({"symbol": s, "pozitie_inainte": q0, "in_ordine": in_ordine, "tinta_cio": t_cio, "tinta_cro": t_cro, "delta": d, "de_executat": q,
                      "rest_rotunjire": rest_r, "verdict": verdict, "motiv": motiv})
        # ordinele compatibile rămase își continuă execuția la cotația de acum
        for oid, rest in active:
            st = con.execute("SELECT stare FROM pm_ordine WHERE ordin_id = ?", (oid,)).fetchone()[0]
            if st in ("activ", "partial") and c and c[0] and c[1]:
                n = con.execute("SELECT COUNT(*) FROM pm_executii WHERE ordin_id = ?", (oid,)).fetchone()[0]
                _executa(con, cont, oid, s, rest, ts, c, n)
        if abs(q) > 0 and c and c[0] and c[1]:
            inch, desc = desparte_trecerea(q0 + in_ordine, q)
            for fel, cant in (("inchidere", inch), ("deschidere" if inch else "ajustare", desc)):
                if abs(cant) < 1e-12:
                    continue
                oid = f"{did}:{s}:{k_ord}"; k_ord += 1
                con.execute("INSERT INTO pm_ordine VALUES (?,?,?,?,?,?,0,'activ',?,NULL)", (oid, did, cont, s, fel, cant, int(ts)))
                ex, _ = rotunjeste(cant * umplere, loturi.get(s, LOT_IMPLICIT))
                if abs(ex) > 0:
                    _executa(con, cont, oid, s, ex, ts, c, 0)
                ordine_noi.append({"ordin_id": oid, "symbol": s, "fel": fel, "cantitate": cant, "executat": ex})
    # 5) propunerile: soarta fiecăreia; ideile acceptate devin tranșe vii cu termen propriu
    for i in noi:
        p, s = i["p"], i["symbol"]
        q0, t_cio, t_cro, verdict, motiv = tinte[s]
        contra = any(v["symbol"] == s and (v["cantitate"] > 0) != (i["cantitate"] > 0) for v in vii + [x for x in noi if x is not i])
        if verdict == "blocat":
            stare, mot = "respinsa", motiv
        elif verdict == "redus":
            stare, mot = "redusa", motiv
        elif contra:
            stare, mot = "compensata", "altă idee vie a firmei e pe sensul opus pe același instrument: se execută numai diferența netă"
        else:
            stare, mot = "acceptata", ""
        termen = int(p.get("termen_ts") or ts + TERMEN_IDEE_H * H)
        # tranșa vie a ideii = partea ei din ce a aprobat CRO (o idee redusă nu se «completează» mai târziu, la alt preț)
        alocat = i["cantitate"]
        if stare == "redusa":
            vii_s = sum(v["cantitate"] for v in vii if v["symbol"] == s)
            noi_s = sum(x["cantitate"] for x in noi if x["symbol"] == s)
            parte = (t_cro - vii_s) / noi_s if abs(noi_s) > 1e-12 else 0.0
            alocat = i["cantitate"] * min(1.0, max(0.0, parte))
            if abs(alocat) < 1e-12:
                stare, mot = "respinsa", mot + " — nu a mai rămas loc sub plafon"
        rp.append((did, p["desk"], s, int(p["sens"]), float(p["pondere"]), alocat, p.get("sursa"), stare, mot, termen))
        if stare != "respinsa":
            con.execute("INSERT OR IGNORE INTO pm_idei VALUES (?,?,?,?,?,?,?,?,'vie',NULL)",
                        (f"{did}:{p['desk']}:{s}:{int(p['sens'])}", cont, p["desk"], s, alocat, int(ts), termen, did))
    con.executemany("INSERT OR IGNORE INTO pm_propuneri VALUES (?,?,?,?,?,?,?,?,?,?)", rp)
    m1 = marcheaza(con, cont, ts, cotatii)
    rez = {"decizie_id": did, "cont": cont, "ts": int(ts), "stare_risc": "necunoscuta" if necunoscut else "cunoscuta", "tinte": rez_t,
           "ordine": ordine_noi, "propuneri": len(rp), "capital": m1["capital"], "numerar": m1["numerar"], "stare_marcaj": m1["stare"], "repetata": False,
           "stop_cont": stop}
    con.execute("INSERT INTO pm_decizii VALUES (?,?,?,?,?,?)", (did, cont, int(ts), int(ts), rez["stare_risc"], json.dumps(rez)))
    return rez


def aplica_finantare(con, cont, ts, cotatii: dict) -> dict:
    """Fundingul orei pe pozițiile vii (convenția brokerului de simulare: −cantitate × preț × rata cu eticheta barei; rata
    pozitivă o plătește LONG-ul). O singură dată pe (cont, bară, instrument). Rata lipsă = necunoscut (se numără), nu zero."""
    aplicat, lipsa = 0.0, []
    try:
        con.execute("SELECT 1 FROM funding LIMIT 1")
    except Exception:                                # noqa: BLE001
        return {"aplicat_usd": 0.0, "fara_rata": sorted(_pozitii(con, cont))}
    for s, (q, _) in _pozitii(con, cont).items():
        if con.execute("SELECT 1 FROM pm_jurnal WHERE cont = ? AND ts = ? AND tip = 'finantare' AND symbol = ?", (cont, int(ts), s)).fetchone():
            continue
        r = con.execute("SELECT rate FROM funding WHERE symbol = ? AND ts = ?", (s, int(ts))).fetchone()
        c = cotatii.get(s)
        if r is None or r[0] is None or not c or not c[0]:
            lipsa.append(s)
            continue
        suma = -q * ((c[0] + c[1]) / 2) * r[0]
        con.execute("INSERT INTO pm_jurnal (cont, ts, tip, symbol, suma_usd) VALUES (?,?,?,?,?)", (cont, int(ts), "finantare", s, suma))
        aplicat += suma
    return {"aplicat_usd": aplicat, "fara_rata": lipsa}


def reconciliaza(con, cont, cotatii: dict | None = None, ts: int | None = None) -> dict:
    """Citire independentă: numerar = capital inițial + Σ P&L realizat − Σ comisioane (din execuții); pozițiile = Σ execuții."""
    num = _numerar(con, cont)
    ci = con.execute("SELECT COALESCE(SUM(suma_usd), 0) FROM pm_jurnal WHERE cont = ? AND tip = 'capital_initial'", (cont,)).fetchone()[0]
    pnl, com = con.execute("SELECT COALESCE(SUM(pnl_realizat_usd), 0), COALESCE(SUM(comision_usd), 0) FROM pm_executii WHERE cont = ?", (cont,)).fetchone()
    din_ex = {s: q for s, q in con.execute("SELECT symbol, SUM(cantitate) FROM pm_executii WHERE cont = ? GROUP BY symbol", (cont,)) if abs(q) > 1e-9}
    poz = {s: q for s, (q, _) in _pozitii(con, cont).items() if abs(q) > 1e-9}
    dif_poz = {s: poz.get(s, 0.0) - din_ex.get(s, 0.0) for s in set(poz) | set(din_ex) if abs(poz.get(s, 0.0) - din_ex.get(s, 0.0)) > 1e-9}
    fin = con.execute("SELECT COALESCE(SUM(suma_usd), 0) FROM pm_jurnal WHERE cont = ? AND tip = 'finantare'", (cont,)).fetchone()[0]
    abatere = num - (ci + pnl - com + fin)
    r = {"cont": cont, "numerar": num, "numerar_rotunjit": round(num, 2), "rotunjire": num - round(num, 2), "capital_initial": ci, "pnl_realizat": pnl,
         "comisioane": com, "finantare": fin, "abatere_numerar": abatere, "pozitii_diferite": dif_poz, "ok": abs(abatere) < 0.005 and not dif_poz}
    if cotatii is not None and ts is not None:
        r["marcaj"] = marcheaza(con, cont, ts, cotatii, scrie=False)
    return r


# ------------------------------------------------------------------------------------------------ integrarea în umbră
CONTURI = {"coord-ctl-1": "firma:regula-simpla", "coord-g1": "firma:candidat"}


def pas(con, acum: int, emis: int, max_bare: int = 400) -> int:
    """Pe fiecare bară cu decizii ale coordonatorilor și cu cotația barei disponibilă: consolidează ideile aprobate ale
    tuturor birourilor într-un singur cont virtual pe politică (regula simplă / candidatul învățat), marcat la piață.
    Execuția simulată folosește cotația barei (aceeași cu prețul de intrare al etichetelor); în ordine cauzală."""
    migreaza(con)
    n = 0
    try:  # [CONT] P2b (c): stopurile contului (certificate sau ale proprietarului, dacă sunt mai stricte), citite o dată pe pas
        from ..contabilitate_stop_firma import limite as _limite_stop
        lim_stop = _limite_stop(con=con)
    except Exception:  # noqa: BLE001 — decide le citește singur
        lim_stop = None
    for model, cont in CONTURI.items():
        facute = {r[0] for r in con.execute("SELECT ts FROM pm_decizii WHERE cont = ?", (cont,))}
        ult = max(facute) if facute else -1
        bare = [r[0] for r in con.execute("SELECT DISTINCT d.ts FROM acad_decizii d WHERE d.model = ? AND d.desk != '-' AND d.ts > ? AND d.ts <= ? "
                                          "AND EXISTS (SELECT 1 FROM spread_istoric q WHERE q.ts = d.ts) ORDER BY d.ts LIMIT ?", (model, ult, int(acum), max_bare))]
        for T in bare:
            cot = {s: (b, a, T) for s, b, a in con.execute("SELECT symbol, bid, ask FROM spread_istoric WHERE ts = ? AND bid > 0 AND ask >= bid", (int(T),))}
            # pozițiile vii fără cotație la această bară: ultima cotație cunoscută, cu vârsta ei (calificată «preț vechi»)
            for s in _pozitii(con, cont):
                if s not in cot:
                    r = con.execute("SELECT bid, ask, ts FROM spread_istoric WHERE symbol = ? AND ts < ? AND bid > 0 ORDER BY ts DESC LIMIT 1", (s, int(T))).fetchone()
                    if r:
                        cot[s] = (r[0], r[1], r[2])
            prop = []
            for desk, pj in con.execute("SELECT desk, pozitii FROM acad_decizii WHERE ts = ? AND model = ? AND desk != '-'", (int(T), model)):
                for p in json.loads(pj or "[]"):
                    if p.get("w_cro", 0) > 0:
                        prop.append({"desk": desk, "symbol": p["symbol"], "sens": p["sens"], "pondere": p["w_cro"], "sursa": model, "termen_ts": int(T) + TERMEN_IDEE_H * H})
            aplica_finantare(con, cont, int(T), cot)      # pe pozițiile ținute până la această bară, înaintea deciziei
            decide(con, cont, int(T), prop, cot, limite_stop=lim_stop)
            n += 1
        con.commit()
    return n


def sumar(db, acum_ms: int | None = None) -> dict:
    """Citire pentru panou (read-only): conturile virtuale ale firmei — capital, risc, costuri, ultima decizie."""
    import sqlite3
    import time
    from pathlib import Path
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    con = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True, timeout=10)
    try:
        if con.execute("SELECT 1 FROM sqlite_master WHERE name = 'pm_marcaje'").fetchone() is None:
            return {"as_of": acum, "pornit": False, "mesaj": "Contul virtual al firmei nu a făcut încă primul pas."}
        out = []
        for model, cont in CONTURI.items():
            m = con.execute("SELECT ts, capital, numerar, evaluare, brut, net, stare, detalii FROM pm_marcaje WHERE cont = ? ORDER BY ts DESC LIMIT 1", (cont,)).fetchone()
            if not m:
                continue
            prima = con.execute("SELECT MIN(ts) FROM pm_marcaje WHERE cont = ?", (cont,)).fetchone()[0]
            vf = con.execute("SELECT MAX(capital) FROM pm_marcaje WHERE cont = ? AND capital IS NOT NULL", (cont,)).fetchone()[0]
            # drawdownul maxim marcat la piață, din șirul de capital
            dd, varf = 0.0, None
            for (c,) in con.execute("SELECT capital FROM pm_marcaje WHERE cont = ? AND capital IS NOT NULL ORDER BY ts", (cont,)):
                varf = c if varf is None else max(varf, c)
                dd = min(dd, c - varf)
            pnl, com, nex, rot = con.execute("SELECT COALESCE(SUM(pnl_realizat_usd),0), COALESCE(SUM(comision_usd),0), COUNT(*), COALESCE(SUM(ABS(cantitate)*pret),0) "
                                             "FROM pm_executii WHERE cont = ?", (cont,)).fetchone()
            fin = con.execute("SELECT COALESCE(SUM(suma_usd), 0), COUNT(*) FROM pm_jurnal WHERE cont = ? AND tip = 'finantare'", (cont,)).fetchone()
            spread_cost = con.execute("SELECT COALESCE(SUM(ABS(cantitate) * ABS(pret - mijloc)), 0) FROM pm_executii WHERE cont = ?", (cont,)).fetchone()[0]
            st = {r[0]: r[1] for r in con.execute("SELECT p.stare, COUNT(*) FROM pm_propuneri p JOIN pm_decizii d ON d.decizie_id = p.decizie_id WHERE d.cont = ? GROUP BY 1", (cont,))}
            poz = [{"symbol": s, "cantitate": q, "pret_mediu": pm} for s, q, pm in con.execute(
                "SELECT symbol, cantitate, pret_mediu FROM pm_pozitii WHERE cont = ? AND ABS(cantitate) > 1e-12 ORDER BY symbol", (cont,))]
            zile = con.execute("SELECT COUNT(DISTINCT ts / 86400000) FROM pm_marcaje WHERE cont = ?", (cont,)).fetchone()[0]
            out.append({"cont": cont, "politica": model, "capital_initial": CAPITAL, "capital": m[1], "numerar": m[2], "evaluare": m[3], "expunere_bruta": m[4],
                        "expunere_neta": m[5], "stare_marcaj": m[6], "detalii_marcaj": json.loads(m[7] or "{}"), "la": m[0], "de_la": prima, "zile": zile,
                        "varf": vf, "drawdown_max_usd": dd, "pnl_realizat": pnl, "comisioane": com, "cost_spread": spread_cost, "finantare": fin[0], "finantare_inregistrari": fin[1], "executii": nex, "rotatie_usd": rot,
                        "propuneri": st, "pozitii": poz,
                        "decizii": con.execute("SELECT COUNT(*) FROM pm_decizii WHERE cont = ?", (cont,)).fetchone()[0],
                        "blocate_stare_necunoscuta": con.execute("SELECT COUNT(*) FROM pm_decizii WHERE cont = ? AND stare_risc = 'necunoscuta'", (cont,)).fetchone()[0]})
            try:  # [CONT] P2b (c): stopul zilnic / total al contului la ultima decizie și câte creșteri a blocat
                from ..contabilitate_stop_firma import sumar_cont
                out[-1]["stop_cont"] = sumar_cont(con, cont)
            except Exception as e:  # noqa: BLE001
                out[-1]["stop_cont"] = {"eroare": repr(e)[:200]}
        return {"as_of": acum, "pornit": True, "versiune": VERSIUNE, "limite": LIMITE, "comision": COMISION,
                "nota": "Conturi virtuale (umbră): același capital de pornire pe fiecare politică; execuție simulată la cotația barei; reluarea istoricului NU e dovadă.",
                "conturi": out}
    finally:
        con.close()
