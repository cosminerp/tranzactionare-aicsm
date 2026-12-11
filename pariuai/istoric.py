"""Navigarea de la cardurile de sus («Azi», «De la start», «Poziții deschise», «Tranzacții închise») până la banii care le
explică. Numai citire: o conexiune read-only, o singură fotografie (aceeași tranzacție de citire, același `as_of`).

  citeste()  lista pozițiilor filtrată și paginată ÎN SQL (ordine stabilă), cu fluxul contabil al fiecăreia, marcajul și
             P&L-ul latent al celor deschise, reconcilierea cu brokerul și puntea în USD de la reper la capitalul de acum.
  fisa()     extrasul unei poziții: rândul din `trades`, toate înregistrările ei din `jurnal_contabil`, execuțiile, motivul
             deciziei și legătura verificabilă cu biroul și cu decizia academiei de la bara intrării (dacă există).
  sursa()    înregistrările-sursă ale unui agregat din punte (inclusiv cele fără trade_id), paginate.

Puntea (identitatea brokerului: capital = numerar + evaluarea pozițiilor; numerar = Σ jurnal):
  capital acum − reper = fluxuri externe + P&L realizat + comisioane + finanțare + acoperiri + alte înregistrări
                         + variația evaluării pozițiilor + diferența neatribuită.
Fiecare componentă intră o singură dată; ce nu se poate calcula rămâne «necunoscut» (None), niciodată zero."""
from __future__ import annotations

import sqlite3
import time
from contextlib import closing
from pathlib import Path

ZI = 86_400_000
H = 3_600_000
FILTRE = ("azi", "start", "deschise", "inchise")
GRUPE = {  # tipurile din jurnal -> rândul din punte
    "capital_initial": "flux_extern", "resetare": "flux_extern",
    "pnl_realizat": "pnl_realizat",
    "comision_intrare": "comisioane", "comision_iesire": "comisioane",
    "finantare": "finantare",
    "acoperire_pnl": "acoperiri", "acoperire_comision": "acoperiri", "acoperire_finantare": "acoperiri",
}
NUME_GRUPE = {"flux_extern": "Fluxuri externe și resetări", "pnl_realizat": "P&L realizat (la prețul de execuție)", "comisioane": "Comisioane",
              "finantare": "Finanțare (funding)", "acoperiri": "Acoperiri (hedge) realizate", "altele": "Alte înregistrări"}


def _ro(path):
    db = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("BEGIN")                                  # o singură fotografie pentru toate citirile
    return db


def _are(db, tabel) -> bool:
    return db.execute("SELECT 1 FROM sqlite_master WHERE name=?", (tabel,)).fetchone() is not None


def _birou(symbol):
    try:
        from .company import registry
        d = registry.birou(symbol)
        return {"desk": d, "nume": registry.BIROURI.get(d)} if d else None
    except Exception:                                    # noqa: BLE001
        return None


def _pret_la(db, symbol, t):
    """Reperul de evaluare al unei poziții reportate: închiderea ultimei lumânări orare încheiate până la `t`."""
    r = db.execute("SELECT c, ts FROM candles WHERE symbol=? AND ts<=? ORDER BY ts DESC LIMIT 1", (symbol, int(t) - H)).fetchone()
    return (r["c"], r["ts"] + H) if r and r["c"] else (None, None)


def instantaneu(engine) -> dict | None:
    """Ce știe motorul ACUM (capital, referința RiskGuard a zilei, pozițiile brokerului, prețurile de marcaj). Tolerant:
    orice lipsește rămâne None."""
    try:
        b = engine.broker
        preturi = dict(getattr(engine, "prices", {}) or {})
        st = getattr(engine, "state", {}) or {}
        s = getattr(engine, "s", {}) or {}
        cap = None
        try:
            cap = float(b.equity(preturi))
        except Exception:                                # noqa: BLE001
            pass
        return {"capital": cap, "zi": st.get("zi"), "reper_zi": st.get("capital_inceput_zi"), "capital_start": s.get("capital_simulare"),
                "reper_detaliu": st.get("reper_zi_detaliu"),
                "pozitii": {k: dict(v) for k, v in (getattr(b, "positions", {}) or {}).items()},
                "acoperiri": {k: dict(v) for k, v in (getattr(b, "hedges", {}) or {}).items()},
                "preturi": preturi, "numerar": float(getattr(b, "cash", 0) or 0) if hasattr(b, "cash") else None}
    except Exception:                                    # noqa: BLE001
        return None


def _unde(filtru, mod, zi0, acum, are_jurnal):
    w, p = "mode=? AND entry_ts<=?", [mod, acum]
    if filtru == "deschise":
        w += " AND exit_ts IS NULL"
    elif filtru == "inchise":
        w += " AND exit_ts IS NOT NULL"
    elif filtru == "azi":
        # atinse azi: încă deschise, închise azi, sau cu orice înregistrare contabilă azi (de ex. funding pe o poziție veche)
        w += " AND (exit_ts IS NULL OR exit_ts>=?"
        p.append(zi0)
        if are_jurnal:
            w += " OR id IN (SELECT trade_id FROM jurnal_contabil WHERE mod=? AND ts BETWEEN ? AND ? AND trade_id IS NOT NULL)"
            p += [mod, zi0, acum]
        w += ")"
    return w, p


def _punte(db, mod, filtru, acum, zi0, inst, are_jurnal):
    """Puntea în USD de la reper la capitalul de acum, pe intervalul cardului."""
    if filtru not in ("azi", "start") or not inst or not are_jurnal:
        return None
    if mod == "real":
        return {"disponibil": False, "motiv": "pe modul real capitalul vine de la bursă; registrul contabil descris aici e al simulării"}
    cap = inst.get("capital")
    nota = []
    foto = None
    if filtru == "azi":
        ref = inst.get("reper_zi")
        # [CONT] N2: fotografia motorului din clipa în care a fixat referința (ora, numerarul, ultimul rând din registru
        # inclus în numerar, evaluarea fiecărei poziții și a acoperirii la prețurile de atunci) -> puntea se închide la cent
        try:
            from .contabilitate_reper import din_baza, valabila
            foto = din_baza(db, mod, inst.get("zi"), ref)
            if foto is None and valabila(inst.get("reper_detaliu"), mod, inst.get("zi"), ref):
                foto = inst["reper_detaliu"]
        except Exception:                                # noqa: BLE001
            foto = None
        # fără fotografie (zilele dinainte de N2): ora reală a reperului RiskGuard = prima măsurare de capital a zilei UTC
        # egală cu referința (motorul o fixează la prima verificare de risc a zilei; dacă a pornit la prânz, e de la prânz)
        t_ref, sursa = None, None
        if foto is not None:
            t_ref, sursa = int(foto["ts"]), "fotografia motorului în clipa fixării referinței (ora, numerarul, pozițiile și acoperirea)"
        elif ref is not None and _are(db, "equity"):
            mx = db.execute("SELECT MAX(ts) FROM equity WHERE mode=?", (mod,)).fetchone()[0] or 0
            k = 1000 if mx < 10 ** 11 else 1                 # tabelul equity ține timpul în secunde
            r = db.execute("SELECT ts FROM equity WHERE mode=? AND ts>=? AND ts<=? AND ABS(equity-?)<0.006 ORDER BY ts LIMIT 1", (mod, zi0 // k, acum // k, ref)).fetchone()
            if r:
                t_ref, sursa = r["ts"] * k, "prima măsurare a zilei egală cu referința RiskGuard"
            else:
                r = db.execute("SELECT ts, equity FROM equity WHERE mode=? AND ts>=? AND ts<=? ORDER BY ts LIMIT 1", (mod, zi0 // k, acum // k)).fetchone()
                if r:
                    t_ref, sursa = r["ts"] * k, "prima măsurare de capital a zilei (nu coincide la cent cu referința RiskGuard)"
                    nota.append(f"prima măsurare a zilei e {r['equity']:.2f} USD, referința RiskGuard e {ref:.2f} USD")
        if t_ref is None:
            t_ref, sursa = zi0, "începutul zilei UTC (ora exactă a reperului nu e în registre)"
            nota.append("ora la care motorul a fixat referința zilei nu se poate stabili din registre")
        if inst.get("zi") and inst["zi"] != time.strftime("%Y-%m-%d", time.gmtime(acum / 1000)):
            nota.append(f"referința RiskGuard e a zilei {inst['zi']}; motorul nu a trecut încă la ziua nouă")
    else:
        r = db.execute("SELECT ts, suma_usd FROM jurnal_contabil WHERE mod=? AND tip='capital_initial' ORDER BY ts, id LIMIT 1", (mod,)).fetchone()
        ref = r["suma_usd"] if r else inst.get("capital_start")
        t_ref, sursa = (r["ts"] if r else 0), ("capitalul inițial din registru" if r else "capitalul de pornire din setări (registrul nu are rândul inițial)")
        if not r:
            nota.append("rândul «capital_initial» lipsește din registru")
    if cap is None or ref is None:
        return {"disponibil": False, "motiv": "capitalul de acum sau reperul nu sunt disponibile de la motor"}
    # înregistrările intervalului (t_ref, acum]; la «start» rândul inițial e reperul însuși, deci nu se mai adună
    comp, tipuri = {}, []
    if foto is not None and foto.get("jurnal_id_max") is not None:   # exact rândurile care nu erau în numerarul de la reper
        q = ("SELECT tip, SUM(suma_usd), COUNT(*), SUM(trade_id IS NULL) FROM jurnal_contabil WHERE mod=? AND id>? AND ts<=? GROUP BY tip ORDER BY tip",
             (mod, int(foto["jurnal_id_max"]), acum))
    else:
        q = ("SELECT tip, SUM(suma_usd), COUNT(*), SUM(trade_id IS NULL) FROM jurnal_contabil WHERE mod=? AND ts>? AND ts<=? GROUP BY tip ORDER BY tip",
             (mod, t_ref, acum))
    for tip, suma, n, fara in db.execute(*q):
        g = GRUPE.get(tip, "altele")
        comp[g] = comp.get(g, 0.0) + (suma or 0.0)
        tipuri.append({"tip": tip, "grupa": g, "suma_usd": suma or 0.0, "inregistrari": n, "fara_pozitie": fara or 0})
    # evaluarea pozițiilor acum: din pozițiile brokerului și prețurile de marcaj ale motorului
    pr = inst.get("preturi") or {}
    ev_acum, fara_pret = 0.0, []
    for sym, p in (inst.get("pozitii") or {}).items():
        px = pr.get(sym)
        if px is None:
            fara_pret.append(sym)
            continue
        ev_acum += float(p["side"]) * float(p["size"]) * (float(px) - float(p["entry"]))
    ev_acop = 0.0
    for sym, hh in (inst.get("acoperiri") or {}).items():
        px = pr.get(sym)
        if px is None:
            fara_pret.append(sym)
            continue
        ev_acop += float(hh["units"]) * (float(px) - float(hh["entry"]))
    # evaluarea la reper a pozițiilor reportate: cele deschise la t_ref, la prețul de atunci
    ev_ref, reportate, necunoscut = 0.0, [], []
    if foto is not None:                                 # evaluarea la reper = cea folosită de motor pentru referință
        ev_ref = float(foto.get("evaluare_pozitii") or 0.0) + float(foto.get("evaluare_acoperiri") or 0.0)
        for p in foto.get("pozitii") or []:
            reportate.append({"id": p.get("trade_id"), "symbol": p.get("symbol"), "tip": p.get("tip", "pozitie"),
                              "evaluare_la_reper_usd": p.get("evaluare_usd"), "pret_reper": p.get("pret"),
                              "pret_reper_la": int(foto["ts"]), "sursa_pret": p.get("sursa_pret")})
            if p.get("sursa_pret") and p.get("sursa_pret") != "marcaj":
                nota.append(f"{str(p.get('symbol')).split('/')[0]}: fără preț de marcaj la reper, evaluat la intrare (ca brokerul)")
    elif filtru == "azi":
        for r in db.execute("SELECT id, symbol, side, size, entry, entry_ts, exit_ts FROM trades WHERE mode=? AND entry_ts<=? AND (exit_ts IS NULL OR exit_ts>?)",
                            (mod, t_ref, t_ref)):
            px, t_px = _pret_la(db, r["symbol"], t_ref)
            if px is None or not r["size"] or not r["entry"]:
                necunoscut.append(r["id"])
                continue
            sens = 1 if str(r["side"]).upper() in ("LONG", "1", "BUY") else -1
            v = sens * float(r["size"]) * (float(px) - float(r["entry"]))
            ev_ref += v
            reportate.append({"id": r["id"], "symbol": r["symbol"], "evaluare_la_reper_usd": v, "pret_reper": px, "pret_reper_la": t_px})
    total_jurnal = sum(comp.values())
    d_ev = (ev_acum + ev_acop) - ev_ref
    complet = not fara_pret and not necunoscut
    neatribuit = (cap - ref) - total_jurnal - d_ev
    if necunoscut:
        nota.append(f"{len(necunoscut)} poziții reportate nu au preț la reper (lumânarea lipsește): evaluarea lor la reper e necunoscută")
    if fara_pret:
        nota.append("fără preț de marcaj acum: " + ", ".join(s.split("/")[0] for s in fara_pret))
    if filtru == "azi" and foto is None and inst.get("acoperiri"):
        nota.append("evaluarea acoperirii la reper nu e în registre; diferența ei intră în «neatribuit»")
    return {"disponibil": True, "reper_usd": ref, "reper_la": t_ref, "reper_sursa": sursa, "capital_acum_usd": cap, "diferenta_usd": cap - ref,
            "componente": [{"grupa": g, "nume": NUME_GRUPE[g], "suma_usd": comp[g]} for g in NUME_GRUPE if g in comp],
            "tipuri": tipuri, "variatie_evaluare_usd": d_ev, "evaluare_acum_usd": ev_acum, "evaluare_acoperiri_acum_usd": ev_acop,
            "evaluare_la_reper_usd": ev_ref, "pozitii_reportate": reportate, "neatribuit_usd": neatribuit,
            "reper_fotografie": foto is not None, "numerar_la_reper_usd": (foto or {}).get("numerar"),
            "reconciliat_la_cent": bool(complet and abs(neatribuit) <= 0.01), "date_complete": complet, "note": nota}


def citeste(path, mod, filtru, pagina: int = 0, pe_pagina: int = 50, inst: dict | None = None, acum_ms: int | None = None) -> dict:
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    zi0 = acum - acum % ZI
    pe_pagina = max(1, min(int(pe_pagina), 200))
    pagina = max(0, int(pagina))
    with closing(_ro(path)) as db:
        are_jurnal = _are(db, "jurnal_contabil")
        t0 = zi0 if filtru == "azi" else 0
        w, p = _unde(filtru, mod, zi0, acum, are_jurnal)
        total = db.execute(f"SELECT COUNT(*) FROM trades WHERE {w}", p).fetchone()[0]
        rows = [dict(r) for r in db.execute(
            f"SELECT id, symbol, side, size, leverage, entry_ts, entry, exit_ts, exit, pnl, reason FROM trades WHERE {w} "
            "ORDER BY COALESCE(exit_ts, entry_ts) DESC, id DESC LIMIT ? OFFSET ?", p + [pe_pagina, pagina * pe_pagina])]
        ids = [r["id"] for r in rows]
        flux = {}
        if are_jurnal and ids:
            for tid, tip, suma in db.execute(
                    f"SELECT trade_id, tip, SUM(suma_usd) FROM jurnal_contabil WHERE mod=? AND ts BETWEEN ? AND ? AND trade_id IN ({','.join('?' * len(ids))}) "
                    "GROUP BY trade_id, tip", [mod, t0, acum] + ids):
                f = flux.setdefault(tid, {"total": 0.0, "comisioane": 0.0, "finantare": 0.0})
                f["total"] += suma or 0.0
                if tip.startswith("comision"):
                    f["comisioane"] += suma or 0.0
                elif tip == "finantare":
                    f["finantare"] += suma or 0.0
        pr = (inst or {}).get("preturi") or {}
        pb = {v.get("trade_id"): (k, v) for k, v in ((inst or {}).get("pozitii") or {}).items()}
        for r in rows:
            f = flux.get(r["id"])
            r["flux"] = f["total"] if f else None        # None = nicio înregistrare contabilă în interval (nu zero)
            r["comisioane"] = f["comisioane"] if f else None
            r["finantare"] = f["finantare"] if f else None
            r["birou"] = _birou(r["symbol"])
            r["marcaj"], r["pnl_latent"] = None, None
            if r["exit_ts"] is None:
                px = pr.get(r["symbol"])
                if px is not None and r["size"] and r["entry"]:
                    sens = 1 if str(r["side"]).upper() in ("LONG", "1", "BUY") else -1
                    r["marcaj"], r["pnl_latent"] = float(px), sens * float(r["size"]) * (float(px) - float(r["entry"]))
        surse = {}
        if are_jurnal and filtru in ("azi", "start"):
            for tip, suma in db.execute("SELECT tip, SUM(suma_usd) FROM jurnal_contabil WHERE mod=? AND ts BETWEEN ? AND ? GROUP BY tip", (mod, t0, acum)):
                surse[tip] = suma or 0.0
        # reconcilierea cu brokerul activ: pozițiile deschise din registru față de cele ținute de broker
        rec = None
        if inst is not None and filtru in ("deschise", "azi", "start"):
            reg = {r["id"]: r["symbol"] for r in db.execute("SELECT id, symbol FROM trades WHERE mode=? AND exit_ts IS NULL", (mod,))}
            doar_reg = [{"id": i, "symbol": s} for i, s in reg.items() if i not in pb]
            doar_br = [{"id": i, "symbol": k} for i, (k, _) in pb.items() if i not in reg]
            rec = {"in_registru": len(reg), "la_broker": len(pb), "doar_in_registru": doar_reg, "doar_la_broker": doar_br,
                   "egal": not doar_reg and not doar_br}
        punte = _punte(db, mod, filtru, acum, zi0, inst, are_jurnal)
        sume = db.execute(f"SELECT COUNT(*), SUM(pnl), SUM(exit_ts IS NULL) FROM trades WHERE {w}", p).fetchone()
    return {"mod": mod, "ts": acum, "as_of": acum, "filtru": filtru, "zi_utc": time.strftime("%Y-%m-%d", time.gmtime(acum / 1000)), "zi_de_la": zi0,
            "total": total, "pagina": pagina, "pe_pagina": pe_pagina, "randuri": rows, "surse": surse, "are_jurnal": bool(are_jurnal),
            "sume": {"pozitii": sume[0], "pnl_inchis_usd": sume[1], "deschise": sume[2] or 0}, "reconciliere_broker": rec, "punte": punte}


def detalii(path, mod, tid, inceput, sfarsit):
    """Înregistrările contabile ale unei poziții într-un interval (compatibil cu prima variantă a navigării)."""
    with closing(_ro(path)) as db:
        if not _are(db, "jurnal_contabil"):
            return []
        return [dict(r) for r in db.execute("SELECT ts, tip, suma_usd FROM jurnal_contabil WHERE mod=? AND trade_id=? AND ts BETWEEN ? AND ? ORDER BY ts, id",
                                            (mod, tid, inceput, sfarsit))]


def fisa(path, mod, tid: int, inst: dict | None = None, acum_ms: int | None = None) -> dict:
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    with closing(_ro(path)) as db:
        t = db.execute("SELECT * FROM trades WHERE id=? AND mode=?", (tid, mod)).fetchone()
        if not t:
            return {"as_of": acum, "eroare": "poziția nu există pe modul activ"}
        t = dict(t)
        jur = [dict(r) for r in db.execute("SELECT id, ts, tip, suma_usd, nota FROM jurnal_contabil WHERE mod=? AND trade_id=? ORDER BY ts, id", (mod, tid))] \
            if _are(db, "jurnal_contabil") else None
        ex = [dict(r) for r in db.execute("SELECT ts, faza, sens, cantitate, pret_ref, mijloc, pret_executie, spread, cost_usd FROM executii WHERE mod=? AND trade_id=? ORDER BY ts",
                                          (mod, tid))] if _are(db, "executii") else None
        leg = {"birou": _birou(t["symbol"]), "decizie_motor": t.get("why"), "decizie_academie": None,
               "nota": "Poziția e a motorului de producție; birourile academiei lucrează în umbră și nu deschid poziții. Legătura de mai jos e "
                       "numai informativă: ce spunea coordonatorul biroului la bara intrării, pe aceeași piață."}
        if _are(db, "acad_decizii") and t.get("entry_ts"):
            bara = (int(t["entry_ts"]) // H) * H
            d = db.execute("SELECT ts, desk, model, decizie, pozitii, provenienta FROM acad_decizii WHERE ts IN (?, ?) AND desk=? AND model='coord-ctl-1' ORDER BY ts DESC LIMIT 1",
                           (bara, bara - H, (leg["birou"] or {}).get("desk"))).fetchone()
            if d:
                leg["decizie_academie"] = {"bara": d["ts"], "birou": d["desk"], "versiune": d["model"], "decizie": d["decizie"], "provenienta": d["provenienta"],
                                           "aceeasi_piata": t["symbol"] in (d["pozitii"] or "")}
        marcaj = pnl_latent = None
        if t["exit_ts"] is None and inst:
            px = (inst.get("preturi") or {}).get(t["symbol"])
            if px is not None and t["size"] and t["entry"]:
                sens = 1 if str(t["side"]).upper() in ("LONG", "1", "BUY") else -1
                marcaj, pnl_latent = float(px), sens * float(t["size"]) * (float(px) - float(t["entry"]))
        # graficul poziției: lumânările orare din jurul ei, intrarea, stopul și ieșirea planificată / reală
        ORIZONT_H = 6
        poz_br = next((v for v in ((inst or {}).get("pozitii") or {}).values() if v.get("trade_id") == tid), None)
        stop = (poz_br or {}).get("stop") if poz_br else t.get("stop")
        t_in = int(t["entry_ts"] or acum)
        t_plan = t_in + ORIZONT_H * H
        t_sf = int(t["exit_ts"]) if t["exit_ts"] else max(acum, t_plan)
        lum = [[r["ts"], r["o"], r["h"], r["l"], r["c"]] for r in db.execute(
            "SELECT ts, o, h, l, c FROM candles WHERE symbol=? AND ts>=? AND ts<=? ORDER BY ts", (t["symbol"], t_in - 18 * H, t_sf + 2 * H))]
        grafic = {"lumanari": lum, "bara_ms": H, "intrare": {"ts": t_in, "pret": t["entry"]}, "stop": stop, "stop_initial": (poz_br or {}).get("stop0") or t.get("stop"),
                  "iesire_planificata": {"ts": t_plan, "regula": f"cel târziu după {ORIZONT_H} ore de la intrare, dacă prețul nu atinge stopul mai devreme "
                                                                 "(motorul poate amâna ieșirea cât timp semnalul rămâne de aceeași parte)"},
                  "iesire": {"ts": t["exit_ts"], "pret": t["exit"], "motiv": t["reason"]} if t["exit_ts"] else None,
                  "marcaj": {"ts": acum, "pret": marcaj} if marcaj is not None else None,
                  "nota": None if lum else "nu există lumânări orare pentru această piață în intervalul poziției (sursa absentă: candles)"}
        tot = {}
        for j in jur or []:
            tot[j["tip"]] = tot.get(j["tip"], 0.0) + (j["suma_usd"] or 0.0)
    return {"as_of": acum, "mod": mod, "pozitie": t, "marcaj": marcaj, "pnl_latent": pnl_latent, "jurnal": jur, "jurnal_pe_tip": tot,
            "net_din_jurnal_usd": sum(tot.values()) if jur else None, "executii": ex, "legatura": leg, "grafic": grafic}


def sursa(path, mod, grupa_sau_tip: str, filtru: str, de_la: int | None = None, pagina: int = 0, pe_pagina: int = 50, acum_ms: int | None = None) -> dict:
    """Înregistrările-sursă ale unui agregat din punte (o grupă sau un tip), inclusiv cele fără poziție asociată."""
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    t0 = int(de_la) if de_la is not None else (acum - acum % ZI if filtru == "azi" else 0)
    pe_pagina = max(1, min(int(pe_pagina), 200))
    with closing(_ro(path)) as db:
        if not _are(db, "jurnal_contabil"):
            return {"as_of": acum, "are_jurnal": False, "randuri": [], "total": 0}
        cunoscute = [r[0] for r in db.execute("SELECT DISTINCT tip FROM jurnal_contabil WHERE mod=?", (mod,))]
        tipuri = [x for x in cunoscute if GRUPE.get(x, "altele") == grupa_sau_tip] if grupa_sau_tip in NUME_GRUPE else [grupa_sau_tip]
        if not tipuri:
            return {"as_of": acum, "are_jurnal": True, "randuri": [], "total": 0, "suma_usd": 0.0}
        semne = ",".join("?" * len(tipuri))
        par = [mod, t0, acum] + tipuri
        n, s = db.execute(f"SELECT COUNT(*), SUM(suma_usd) FROM jurnal_contabil WHERE mod=? AND ts>? AND ts<=? AND tip IN ({semne})", par).fetchone()
        rows = [dict(r) for r in db.execute(
            f"SELECT id, ts, simbol, tip, suma_usd, trade_id, nota FROM jurnal_contabil WHERE mod=? AND ts>? AND ts<=? AND tip IN ({semne}) "
            "ORDER BY ts DESC, id DESC LIMIT ? OFFSET ?", par + [pe_pagina, max(0, int(pagina)) * pe_pagina])]
    return {"as_of": acum, "are_jurnal": True, "total": n, "suma_usd": s or 0.0, "pagina": int(pagina), "pe_pagina": pe_pagina, "de_la": t0, "randuri": rows}
