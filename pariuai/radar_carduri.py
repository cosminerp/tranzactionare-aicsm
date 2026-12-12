"""[RADAR] N1 (c), mandatul 03 §1 și §4 — controlul celor patru carduri de sus: DB = API = UI (`radar-carduri-1`).

„Compară printr-o interogare independentă numărul și sumele afișate pentru fiecare card.” Cardurile vin din `/api/stare`
(engine.snapshot: capitalul brokerului la prețurile de marcaj, referința RiskGuard a zilei, pozițiile brokerului,
statisticile închise) și din `/api/pnl` (netul din registrul contabil, sub „Tranzacții închise”); clicul pe card deschide
lista `/api/istoric?filtru=…`. Aici aceleași cifre se renumără din registre pe ALT drum:

  * capitalul = Σ `jurnal_contabil` (numerarul, adunat rând cu rând, math.fsum) + evaluarea pozițiilor DESCHISE ÎN
    REGISTRUL `trades` (nu în broker) la prețul de marcaj pe care API-ul l-a folosit pentru aceeași piață + evaluarea
    acoperirii (unitățile ei sunt numai la broker: marcat „din broker”);
  * „Azi” = capitalul din registre − fotografia reperului zilei din `reper_zi` (scrisă de motor când a fixat referința);
  * „De la start” = capitalul din registre − rândul `capital_initial` din registru;
  * „Poziții deschise” / „Tranzacții închise” = rândurile `trades` ale modului citite toate și clasificate în Python
    (fără WHERE, fără COUNT / SUM în SQL); netul din registru refăcut din formula contabilității (brutul la fill din
    `pnl_realizat`, altfel din prețuri, + comisioane + funding), pe trade_id;
  * listele deschise de clic (azi / start / deschise / închise): aceeași clasificare în Python.

Coerența (același `as_of`): amprenta registrelor (rânduri `trades`, închise, ultimul rând din `jurnal_contabil`) se ia
înainte de citirea API și după renumărare; dacă s-a scris ceva între timp, totul se reia (cel mult 3 încercări).
Prețurile: renumărarea folosește prețurile de marcaj din chiar răspunsul API (fiecare poziție are „pret”), deci mișcarea
pieței între două cereri nu apare ca diferență.

Numai citire: conexiune read-only, o singură tranzacție de citire, nicio scriere, nicio cheie. Nu influențează nicio
decizie, mărime sau limită."""
from __future__ import annotations

import math
import sqlite3
import time
from contextlib import closing
from pathlib import Path

VERSIUNE = "radar-carduri-1"
ZI = 86_400_000
INCERCARI = 3
TOL_USD = 0.011           # capitalul brokerului e rotunjit la cent (broker.money); P&L-urile afișate au 2 zecimale


def _ro(path):
    con = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=10)
    con.execute("BEGIN")                                   # o singură fotografie a bazei pentru toată renumărarea
    return con


def _are(con, tabel) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE name=?", (tabel,)).fetchone() is not None


def _f(x):
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def amprenta(path, mod: str) -> tuple:
    """Se schimbă la orice intrare, ieșire sau rând contabil nou al modului."""
    with closing(_ro(path)) as con:
        tr = con.execute("SELECT COUNT(*), COUNT(exit_ts), MAX(id) FROM trades WHERE mode=?", (mod,)).fetchone() \
            if _are(con, "trades") else (0, 0, None)
        j = con.execute("SELECT MAX(id) FROM jurnal_contabil WHERE mod=?", (mod,)).fetchone()[0] \
            if _are(con, "jurnal_contabil") else None
    return tuple(tr) + (j,)


def _sens(side) -> int:
    return 1 if str(side).lower() in ("long", "1", "buy") else -1


def renumara(path, mod: str, acum_ms: int, preturi: dict, acoperiri: dict, zi: str | None) -> dict:
    """Cifrele cardurilor refăcute din registre (vezi docstringul modulului). `preturi`: simbol → prețul de marcaj din
    răspunsul API; `acoperiri`: simbol → {units, entry} de la broker; `zi`: ziua RiskGuard (data UTC a referinței)."""
    acum = int(acum_ms)
    zi0 = acum - acum % ZI
    out = {"note": []}
    with closing(_ro(path)) as con:
        rows = con.execute("SELECT id, symbol, side, size, entry_ts, entry, exit_ts, exit, pnl FROM trades WHERE mode=?",
                           (mod,)).fetchall() if _are(con, "trades") else []
        are_j = _are(con, "jurnal_contabil")
        jur = con.execute("SELECT id, ts, tip, suma_usd, trade_id FROM jurnal_contabil WHERE mod=?", (mod,)).fetchall() \
            if are_j else []
        rep = None
        if zi and _are(con, "reper_zi"):
            rep = con.execute("SELECT capital, ts, motiv FROM reper_zi WHERE mod=? AND zi=? ORDER BY id DESC LIMIT 1",
                              (mod, zi)).fetchone()
    # tranzacțiile, clasificate în Python
    toate, deschise, inchise = [], [], []
    for r in rows:
        tid, sym, side, size, ets, entry, xts, xpx, pnl = r
        if ets is None or int(ets) > acum:
            continue
        toate.append(r)
        (deschise if xts is None else inchise).append(r)
    out["start_lista"] = len(toate)
    out["deschise_nr"] = len(deschise)
    out["inchise_nr"] = len(inchise)
    out["inchise_castigatoare"] = sum(1 for r in inchise if (_f(r[8]) or 0.0) > 0)
    out["inchise_pnl"] = round(math.fsum(_f(r[8]) or 0.0 for r in inchise), 2)
    # netul din registru, ca în contabilitate_pnl (brutul la fill din pnl_realizat, altfel din prețuri) + comisioane + funding
    pe_tid = {}
    for _id, ts, tip, suma, tid in jur:
        if tid is not None:
            d = pe_tid.setdefault(int(tid), {})
            d[tip] = d.get(tip, 0.0) + (_f(suma) or 0.0)
    net, n_net = [], 0
    for tid, sym, side, size, ets, entry, xts, xpx, pnl in inchise:
        q, e, x = abs(_f(size) or 0.0), _f(entry) or 0.0, _f(xpx) or 0.0
        if q <= 0 or e <= 0 or x <= 0:
            continue
        g = pe_tid.get(int(tid), {})
        brut = g["pnl_realizat"] if "pnl_realizat" in g else _sens(side) * q * (x - e)
        net.append(brut + g.get("comision_intrare", 0.0) + g.get("comision_iesire", 0.0) + g.get("finantare", 0.0))
        n_net += 1
    out["registru_n"] = n_net
    out["registru_net"] = round(math.fsum(net), 2)
    # lista „Azi”: deschise acum, închise azi (ziua contabilă UTC) sau cu orice înregistrare contabilă azi
    atinse = {int(tid) for _id, ts, tip, suma, tid in jur if tid is not None and ts is not None and zi0 <= int(ts) <= acum}
    out["azi_lista"] = sum(1 for r in toate if r[6] is None or int(r[6]) >= zi0 or int(r[0]) in atinse)
    # capitalul din registre: numerarul + evaluarea pozițiilor deschise din `trades` + acoperirea
    if not are_j:
        out["capital"] = None
        out["note"].append("registrul contabil lipsește: capitalul nu se poate reface (necunoscut, nu zero)")
    else:
        numerar = math.fsum(_f(x[3]) or 0.0 for x in jur)
        ev, fara = [], []
        for tid, sym, side, size, ets, entry, xts, xpx, pnl in deschise:
            px = _f((preturi or {}).get(sym))
            if px is None:                                  # ca brokerul: fără preț de marcaj, evaluată la intrare (= 0)
                fara.append(str(sym).split("/")[0])
                continue
            ev.append(_sens(side) * (_f(size) or 0.0) * (px - (_f(entry) or 0.0)))
        ev_a = []
        for sym, h in (acoperiri or {}).items():
            px = _f((preturi or {}).get(sym))
            if px is None:
                fara.append(str(sym).split("/")[0] + " (acoperire)")
                continue
            ev_a.append((_f(h.get("units")) or 0.0) * (px - (_f(h.get("entry")) or 0.0)))
        out["numerar"] = round(numerar, 6)
        out["evaluare_pozitii"] = round(math.fsum(ev), 6)
        out["evaluare_acoperiri"] = round(math.fsum(ev_a), 6)
        out["capital"] = numerar + math.fsum(ev) + math.fsum(ev_a)
        if fara:
            out["note"].append("fără preț de marcaj (evaluate la intrare, ca brokerul): " + ", ".join(fara))
        init = sorted((int(x[1] or 0), int(x[0]), _f(x[3])) for x in jur if x[2] == "capital_initial")
        out["capital_initial"] = init[0][2] if init else None
        if not init:
            out["note"].append("rândul «capital_initial» lipsește din registru: „De la start” nu se poate reface")
        if any(x[2] == "resetare" for x in jur):
            out["note"].append("registrul are resetări: „De la start” e măsurat de la capitalul inițial, ca în card")
    out["reper_zi"] = _f(rep[0]) if rep else None
    out["reper_la"] = int(rep[1]) if rep and rep[1] is not None else None
    if rep is None:
        out["note"].append(f"fotografia reperului zilei {zi or '—'} lipsește din `reper_zi`: „Azi” nu se poate reface din registre")
    return out


def _api_din(snap: dict, pnl: dict | None, liste: dict) -> dict:
    """Cifrele exact cum le primește pagina (aceleași câmpuri pe care le citește renderState / renderPnl)."""
    s = snap.get("setari") or {}
    st = snap.get("statistici") or {}
    cap, zi, start = _f(snap.get("capital")), _f(snap.get("inceput_zi")), _f(s.get("capital_simulare"))
    tt = (pnl or {}).get("total_tranzactii") or {}
    return {"capital": cap, "inceput_zi": zi, "capital_start": start, "mod": s.get("mod"),
            "azi_usd": (cap - zi) if (cap is not None and zi) else None,
            "start_usd": (cap - start) if (cap is not None and start and s.get("mod") != "real") else None,
            "deschise_nr": len(snap.get("pozitii") or []), "max_pozitii": s.get("max_pozitii"),
            "inchise_nr": int(st.get("nr") or 0), "inchise_castigatoare": int(st.get("castigatoare") or 0),
            "inchise_pnl": _f(st.get("pnl_total")),
            "registru_n": (pnl or {}).get("n_tranzactii"), "registru_net": _f(tt.get("net")),
            "liste": dict(liste or {})}


def compara(api: dict, db: dict) -> list:
    """Verificările, card cu card. `egal` None = nu se poate verifica (lipsește o parte), nu intră în scor."""
    def v(card, cifra, nume, a, d, tol=None, drum=""):
        if a is None or d is None:
            eg = None
        elif tol is None:
            eg = a == d
        else:
            eg = abs(float(a) - float(d)) <= tol
        return {"card": card, "cifra": cifra, "nume": nume, "api": a, "db": d, "egal": eg, "drum": drum}
    cap_db = db.get("capital")
    L = api.get("liste") or {}
    azi_db = (cap_db - db["reper_zi"]) if (cap_db is not None and db.get("reper_zi") is not None) else None
    start_db = (cap_db - db["capital_initial"]) if (cap_db is not None and db.get("capital_initial") is not None) else None
    reg_ok = api.get("registru_n") is not None and api.get("registru_n") == api.get("inchise_nr")
    out = [
        v("Capital", "capital", "Capitalul (numerar + evaluare)", api.get("capital"), cap_db, TOL_USD,
          "Σ jurnal_contabil + pozițiile deschise din `trades` la marcajul API + acoperirea"),
        v("Azi", "reper", "Referința zilei (RiskGuard)", api.get("inceput_zi"), db.get("reper_zi"), 0.006,
          "fotografia din `reper_zi`, ziua UTC a referinței"),
        v("Azi", "suma", "Suma din card (USD)", api.get("azi_usd"), azi_db, 2 * TOL_USD,
          "capitalul din registre − reperul fotografiat"),
        v("Azi", "lista", "Pozițiile din lista „Azi”", L.get("azi"), db.get("azi_lista"), None,
          "deschise + închise azi + cu înregistrare contabilă azi (Python)"),
        v("De la start", "suma", "Suma din card (USD)", api.get("start_usd"), start_db, 2 * TOL_USD,
          "capitalul din registre − rândul capital_initial"),
        v("De la start", "lista", "Pozițiile din lista „De la start”", L.get("start"), db.get("start_lista"), None,
          "toate rândurile `trades` ale modului (Python)"),
        v("Poziții deschise", "nr", "Numărul din card", api.get("deschise_nr"), db.get("deschise_nr"), None,
          "rândurile fără ieșire din `trades` (Python) față de pozițiile brokerului"),
        v("Poziții deschise", "lista", "Pozițiile din listă", L.get("deschise"), db.get("deschise_nr"), None,
          "aceeași clasificare"),
        v("Tranzacții închise", "nr", "Numărul din card", api.get("inchise_nr"), db.get("inchise_nr"), None,
          "rândurile cu ieșire din `trades` (Python, fără COUNT)"),
        v("Tranzacții închise", "castigatoare", "Pe plus", api.get("inchise_castigatoare"), db.get("inchise_castigatoare"), None,
          "P&L > 0, rând cu rând"),
        v("Tranzacții închise", "pnl", "P&L închis (USD)", api.get("inchise_pnl"), db.get("inchise_pnl"), TOL_USD,
          "math.fsum pe rânduri"),
        v("Tranzacții închise", "lista", "Pozițiile din listă", L.get("inchise"), db.get("inchise_nr"), None,
          "aceeași clasificare"),
    ]
    a_net = api.get("registru_net") if reg_ok else None
    out.append(v("Tranzacții închise", "net", "Netul din registru (USD)", a_net, db.get("registru_net") if reg_ok else None,
                 0.02, "pnl_realizat (sau brutul din prețuri) + comisioane + funding, pe trade_id"))
    if not reg_ok:
        out[-1]["nota"] = "situația P&L e în recalculare (cache 60 s): cardul arată P&L-ul din `trades`"
    return out


def verificare(path, mod: str, citeste_api, acum_ms: int | None = None) -> dict:
    """`citeste_api()` întoarce (snap, inst, pnl, liste): exact ce servesc /api/stare, istoric.instantaneu, /api/pnl și
    totalurile /api/istoric. Citirea API și renumărarea se fac între două amprente egale ale registrelor."""
    t_start = time.time()
    if mod == "real":
        return {"versiune": VERSIUNE, "disponibil": False,
                "motiv": "pe modul real capitalul vine de la bursă; registrul descris aici e al simulării"}
    incercari = 0
    while True:
        incercari += 1
        a0 = amprenta(path, mod)
        snap, inst, pnl, liste = citeste_api()
        acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
        preturi = {p.get("simbol"): p.get("pret") for p in (snap.get("pozitii") or [])}
        preturi.update({p.get("simbol"): p.get("pret") for p in (snap.get("acoperire") or [])})
        acop = {k: {"units": v.get("units"), "entry": v.get("entry")} for k, v in ((inst or {}).get("acoperiri") or {}).items()}
        db = renumara(path, mod, acum, preturi, acop, (inst or {}).get("zi"))
        a1 = amprenta(path, mod)
        if a0 == a1 or incercari >= INCERCARI:
            break
    api = _api_din(snap, pnl, liste)
    ver = compara(api, db)
    jud = [x for x in ver if x["egal"] is not None]
    db_pub = {k: v for k, v in db.items() if k != "note"}
    return {"versiune": VERSIUNE, "disponibil": True, "as_of": acum, "mod": mod, "incercari": incercari,
            "coerent": a0 == a1, "api": api, "db": db_pub, "verificari": ver, "n_ok": sum(1 for x in jud if x["egal"]),
            "n": len(jud), "nejudecate": len(ver) - len(jud), "ok": all(x["egal"] for x in jud) and a0 == a1,
            "note": db.get("note", []), "durata_s": round(time.time() - t_start, 3),
            "regula": "aceleași cifre ca în carduri, renumărate din registre pe alt drum, între două amprente egale"}
