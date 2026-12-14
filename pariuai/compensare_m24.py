"""M24 · D — compensarea la expirare, în simulare PARALELĂ cu stare persistentă (registru lateral date/m24/compensare.db).

Brațul de referință e portofoliul M15 real (rotație integrală: la expirare se închide, la semnalul nou se redeschide). Brațul
„diferență” păstrează partea comună și tranzacționează numai delta în loturi (nucleul: control_m24.compensare), dacă:
  - ieșirea precedentă a fost „timp expirat” (niciun stop sau ordin de protecție activat — la stop ieșirea de protecție are prioritate);
  - semnalul nou e recunoscut independent (altă intenție M15) pe informație nouă (bară de decizie ulterioară);
  - beneficiul incremental după costuri e pozitiv (tip „avantaj” / E_net > 0) și intrarea a trecut controlul de risc;
  - aceeași piață, aceeași direcție, aceeași cotație executabilă (redeschidere ≤ 120 s după închidere);
  - durata cumulată rămâne în limită (vechimea + orizontul ≤ 24 h); stopul păstrat e cel mai protector dintre cele două.
Altfel: închidere normală (fără compensare). Valoarea delta nu e niciodată instrucțiune pentru broker.
Diferența dintre brațe se raportează separat: brut (mișcarea mijlocului între închidere și redeschidere), cost (execuție +
comisioane pe partea comună), finanțare (aceeași expunere → diferență doar pe intervalul de secunde, raportată 0 dacă lipsește).
Idempotent pe (vechi, nou): un eveniment dublat sau o repornire nu scrie de două ori.
"""
from __future__ import annotations

import sqlite3
import time
from contextlib import closing
from pathlib import Path

from .control_m24 import compensare

COTATIE_MAX_MS = 120_000
LIMITA_MS = 24 * 3_600_000
ORIZONT_MS = 6 * 3_600_000
LOT = 1e-8


def _w(dosar):
    Path(dosar).mkdir(parents=True, exist_ok=True)
    w = sqlite3.connect(str(Path(dosar) / "compensare.db"), timeout=5)
    w.execute("CREATE TABLE IF NOT EXISTS pereche (vechi INTEGER, nou INTEGER, simbol TEXT, actiune TEXT, motiv TEXT, comun REAL, delta REAL, "
              "economie_cost REAL, brut_dif REAL, finantare_dif REAL, gol_ms INTEGER, varsta_ms INTEGER, stop_pastrat REAL, scris INTEGER, "
              "PRIMARY KEY (vechi, nou))")
    w.execute("CREATE TABLE IF NOT EXISTS cursor (id INTEGER PRIMARY KEY, ultim_trade INTEGER)")
    return w


def _lot(x):
    return int(round(float(x) / LOT))


def _spec(dosar):
    try:
        import json as _j
        return _j.loads((Path(dosar) / "specificatii.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _cotatie(c, tid, faza):
    try:
        return c.execute("SELECT ts_cotatie, bid, ask, cantitate, pret_executie FROM executii_cotatie WHERE trade_id = ? AND faza = ? "
                         "ORDER BY ts LIMIT 1", (tid, faza)).fetchone()
    except sqlite3.OperationalError:
        return None


def _lant(c, w, vid):
    """Începutul lanțului de compensări: dacă tranzacția veche a fost ea însăși „nou” într-o pereche compensată, vârsta și stopul
    se cumulează de la începutul lanțului."""
    start, pas = vid, 0
    while w is not None and pas < 50:
        r = w.execute("SELECT vechi FROM pereche WHERE nou = ? AND actiune = 'diferenta'", (start,)).fetchone()
        if not r:
            break
        start, pas = r[0], pas + 1
    return start


def evalueaza_pereche(c, vechi: tuple, nou: tuple, dosar=None, w=None) -> dict:
    """vechi/nou: (id, symbol, side, size, entry_ts, entry, stop, exit_ts, exit, reason). [M25 §2.6] Economia se recunoaște numai
    cu dovezi: același identificator de cotație la ieșire și reintrare, lotul din specificația contractului, semnal nou recalculat
    (E_net salvat, fără avantaj presupus), risc cunoscut, stop și durată cumulate pe lanț. Altfel: „necunoscut” sau fără compensare."""
    vid, sym, sv, qv, tev, pev, stv, txv, pxv, rv = vechi
    nid, sym2, sn, qn, ten, pen, stn, txn, pxn, rn = nou
    s = 1 if sv == "long" else -1
    o = {"vechi": vid, "nou": nid, "simbol": sym, "gol_ms": int(ten - txv) if txv is not None else None}
    it_v = c.execute("SELECT bara_ts, tip, risc_usd FROM m15_intentii WHERE trade_id = ? AND stare = 'executat'", (vid,)).fetchone()
    it_n = c.execute("SELECT bara_ts, tip, risc_usd FROM m15_intentii WHERE trade_id = ? AND stare = 'executat'", (nid,)).fetchone()
    try:
        r = c.execute("SELECT e_net FROM m23_enet WHERE trade_id = ?", (nid,)).fetchone()
        e_n = float(r[0]) if r and r[0] is not None else None
    except sqlite3.OperationalError:
        e_n = None
    qa, qb = _cotatie(c, vid, "iesire"), _cotatie(c, nid, "intrare")
    aceeasi = bool(qa and qb and qa[0] is not None and qa[0] == qb[0] and sym == sym2)
    spec = (_spec(dosar) if dosar else {}).get(sym) or {}
    pas = spec.get("pas_cantitate")
    start = _lant(c, w, vid)
    t0 = c.execute("SELECT entry_ts FROM trades WHERE id = ?", (start,)).fetchone()
    varsta = int(txv - (t0[0] if t0 else tev)) if txv is not None else -1
    confirmat = bool(it_v and it_n and it_n[0] is not None and it_v[0] is not None and it_n[0] > it_v[0])
    lipsuri = []
    if not (qa and qb and qa[0] is not None and qb[0] is not None):
        lipsuri.append("identificatorul cotației lipsește (execuție dinainte de M25)")
    if not pas:
        lipsuri.append("pasul cantității din specificația contractului lipsește")
    if e_n is None and rv == "timp expirat" and confirmat:
        lipsuri.append("estimarea netă a semnalului nou lipsește")
    if it_n is None or it_n[2] is None:
        lipsuri.append("riscul intrării noi necunoscut")
    if lipsuri and rv == "timp expirat" and (sv == sn):
        o.update(actiune="necunoscut", motiv="; ".join(lipsuri), comun=None, delta=None, economie_cost=None, brut_dif=None,
                 finantare_dif=None, varsta_ms=varsta)
        return o
    lot = (lambda x: int(round(float(x) / float(pas)))) if pas else _lot
    lv = lot(qv) * (1 if sv == "long" else -1)
    ln = lot(qn) * (1 if sn == "long" else -1)
    r = compensare(motiv=rv, stop=rv in ("stop-loss", "stop de protecție a profitului"), confirmat=confirmat, aceeasi_cotatie=aceeasi,
                   risc_ok=it_n is not None and it_n[2] is not None, avantaj_pb=e_n if e_n is not None else -1.0, vechi=lv, nou=ln,
                   varsta_ms=max(varsta, 0), extensie_ms=ORIZONT_MS, limita_ms=LIMITA_MS)
    o.update(actiune=r["actiune"], varsta_ms=varsta, lant_de_la=start)
    if r["actiune"] != "diferenta":
        mot = []
        if rv != "timp expirat":
            mot.append(f"ieșirea precedentă: {rv} (protecția are prioritate)" if rv else "fără ieșire")
        if not aceeasi:
            mot.append("altă cotație (identificator diferit)")
        if not confirmat:
            mot.append("fără semnal nou independent pe bară ulterioară")
        if e_n is not None and e_n <= 0:
            mot.append("beneficiu incremental ≤ 0 după costuri")
        if lv * ln <= 0:
            mot.append("reversare de sens")
        if varsta + ORIZONT_MS > LIMITA_MS:
            mot.append("durata cumulată pe lanț ar depăși 24 h")
        o.update(motiv="; ".join(mot) or "condiții neîndeplinite", comun=0.0, delta=None, economie_cost=0.0, brut_dif=0.0, finantare_dif=0.0)
        return o
    unit = float(pas) if pas else LOT
    comun = r["comun"] * unit
    # comisionul și costul de execuție ale ACESTOR două execuții (nu suma comisioanelor tuturor adăugărilor tranzacției)
    from .broker import FEE_RATE
    ex = {}
    for tid, faza, cant, mij, pex, cst in c.execute("SELECT trade_id, faza, cantitate, mijloc, pret_executie, cost_usd FROM executii "
                                                   "WHERE (trade_id = ? AND faza = 'iesire') OR (trade_id = ? AND faza = 'intrare')", (vid, nid)):
        ex.setdefault((tid, faza), (cant, mij, pex, cst))
    a, b = ex.get((vid, "iesire")), ex.get((nid, "intrare"))
    if a is None or b is None:
        o.update(actiune="necunoscut", motiv="execuții lipsă pentru una dintre laturi (se reîncearcă)", comun=comun, delta=r["delta"] * unit,
                 economie_cost=None, brut_dif=None, finantare_dif=None)
        return o
    fee = float(FEE_RATE) * comun * (float(a[2]) + float(b[2]))
    cost = (float(a[3] or 0.0) * comun / float(a[0] or qv)) + (float(b[3] or 0.0) * comun / float(b[0] or qn)) + fee
    brut = s * comun * (float(b[1]) - float(a[1]))    # diferență − rotație pe partea comună = mișcarea mijlocului în gol (ținută în poziție)
    protector = max(float(stv), float(stn)) if s > 0 else min(float(stv), float(stn))
    o.update(motiv="compensat: același identificator de cotație, semnal nou recalculat, E_net > 0, risc cunoscut", comun=comun,
             delta=r["delta"] * unit, economie_cost=cost, brut_dif=brut, finantare_dif=0.0, stop_pastrat=protector)
    return o


def actualizeaza(db, dosar) -> dict:
    """Parcurge tranzacțiile M15 noi (de la cursor), evaluează fiecare redeschidere pe același activ și sens."""
    from .invata_m24 import ro
    with closing(_w(dosar)) as w, closing(ro(db)) as c:
        cur = w.execute("SELECT ultim_trade FROM cursor WHERE id = 1").fetchone()
        ultim = int(cur[0]) if cur else 0
        rows = c.execute("SELECT id, symbol, side, size, entry_ts, entry, stop, exit_ts, exit, reason FROM trades WHERE mode = 'simulare' "
                         "AND id > ? ORDER BY id", (ultim,)).fetchall()
        n = 0
        for r in rows:
            p = c.execute("SELECT id, symbol, side, size, entry_ts, entry, stop, exit_ts, exit, reason FROM trades WHERE mode = 'simulare' "
                          "AND symbol = ? AND id < ? AND exit_ts IS NOT NULL AND exit_ts <= ? ORDER BY exit_ts DESC LIMIT 1",
                          (r[1], r[0], r[4])).fetchone()
            if p is None or r[4] - p[7] > ORIZONT_MS:      # mai departe de 6 h: nu e o redeschidere
                continue
            o = evalueaza_pereche(c, p, r, dosar, w)
            w.execute("INSERT OR IGNORE INTO pereche VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (o["vechi"], o["nou"], o["simbol"], o["actiune"], o["motiv"], o.get("comun"), o.get("delta"), o.get("economie_cost"),
                       o.get("brut_dif"), o.get("finantare_dif"), o.get("gol_ms"), o.get("varsta_ms"), o.get("stop_pastrat"), int(time.time() * 1000)))
            n += 1
        # [M25 §2.6] perechile „necunoscut” din lipsa execuțiilor se reevaluează (fără dubluri: aceeași cheie, înlocuită o singură dată)
        for vid_, nid_ in w.execute("SELECT vechi, nou FROM pereche WHERE actiune = 'necunoscut' AND motiv LIKE '%se reîncearcă%'").fetchall():
            p = c.execute("SELECT id, symbol, side, size, entry_ts, entry, stop, exit_ts, exit, reason FROM trades WHERE id = ?", (vid_,)).fetchone()
            r = c.execute("SELECT id, symbol, side, size, entry_ts, entry, stop, exit_ts, exit, reason FROM trades WHERE id = ?", (nid_,)).fetchone()
            if p and r:
                o = evalueaza_pereche(c, p, r, dosar, w)
                if o["actiune"] != "necunoscut" or "se reîncearcă" not in (o.get("motiv") or ""):
                    w.execute("DELETE FROM pereche WHERE vechi = ? AND nou = ?", (vid_, nid_))
                    w.execute("INSERT INTO pereche VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                              (o["vechi"], o["nou"], o["simbol"], o["actiune"], o["motiv"], o.get("comun"), o.get("delta"), o.get("economie_cost"),
                               o.get("brut_dif"), o.get("finantare_dif"), o.get("gol_ms"), o.get("varsta_ms"), o.get("stop_pastrat"),
                               int(time.time() * 1000)))
        if rows:
            # cursorul avansează numai peste tranzacțiile deja deschise (cele noi intră la ciclul următor)
            w.execute("INSERT OR REPLACE INTO cursor VALUES (1, ?)", (int(rows[-1][0]),))
        w.commit()
        return raport_w(w, n)


def raport_w(w, noi=0) -> dict:
    tot = w.execute("SELECT actiune, COUNT(*), COALESCE(SUM(economie_cost), 0), COALESCE(SUM(brut_dif), 0), COALESCE(SUM(finantare_dif), 0) "
                    "FROM pereche GROUP BY actiune").fetchall()
    d = {a: {"n": n, "economie_cost_usd": round(ec, 6), "brut_dif_usd": round(b, 6), "finantare_dif_usd": round(f, 6)} for a, n, ec, b, f in tot}
    c = d.get("diferenta", {})
    return {"evaluate_noi": noi, "pe_actiune": d,
            "diferenta_minus_rotatie_usd": round(c.get("economie_cost_usd", 0) + c.get("brut_dif_usd", 0) + c.get("finantare_dif_usd", 0), 6) if c else 0.0,
            "nota": "Rotația integrală = portofoliul M15 real; brațul diferență păstrează partea comună. Economia e separată în cost, brut "
                    "(mișcarea mijlocului în gol) și finanțare. Fără ordine către broker."}


def raport(dosar) -> dict:
    f = Path(dosar) / "compensare.db"
    if not f.exists():
        return {"stare": "încă nu a rulat"}
    with closing(_w(dosar)) as w:
        return raport_w(w)
