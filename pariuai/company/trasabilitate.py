"""Mandatul 12 §5 (sesiunea principală, 11.12.2026): reconstituirea integrală a unui eveniment de știri și a unui impuls de preț
prin toată compania, din registrele locale (numai citire):

  sursă → recepție → parsare → asociere poveste/piață → informație disponibilă la T → analiști → coordonator → țintă CIO →
  verdict de risc → ordin simulat sau abținere → execuție → poziție → contabilitate → maturizare → lecție → candidat →
  următoarea decizie.

Fiecare verigă are: prezentă / absentă, tabelul (sursa de adevăr), cheia comună, ceasul ei și detaliul. O verigă absentă e o
deficiență identificabilă (cu motivul). Pentru legăturile cu efect economic se dă și alternativa FĂRĂ acea informație, pe
aceleași prețuri: coordonatorul fără rolul de știri (`acad_decizii_fara`), CIO fără eveniment = CASH (net 0)."""
from __future__ import annotations

import json
import time

H = 3_600_000
VERIGI = ["sursa", "receptie", "parsare", "asociere", "disponibil_la_T", "analisti", "coordonator", "tinta_cio", "verdict_risc",
          "ordin_sau_abtinere", "executie", "pozitie", "contabilitate", "maturizare", "lectie", "candidat", "urmatoarea_decizie"]


def _t(con, nume):
    return con.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (nume,)).fetchone() is not None


def _rows(con, sql, par=()):
    try:
        cur = con.execute(sql, par)
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]
    except Exception:                                   # noqa: BLE001  (tabel lipsă = verigă absentă, nu eroare)
        return []


def _v(veriga, rows, tabel, cheie, ceas=None, detaliu=None, lipsa=None, alternativa=None):
    ok = bool(rows)
    return {"veriga": veriga, "prezenta": ok, "tabel": tabel, "cheie": cheie, "ceas": ceas, "detaliu": detaliu if ok else None,
            "deficienta": None if ok else (lipsa or "nicio înregistrare găsită pentru cheia comună"), "alternativa_fara": alternativa,
            "n": len(rows)}


def _desk(sym):
    from pariuai.company import registry
    return registry.birou(sym)


def _comun_cio(con, cheie, sym, T, lant):
    """Verigile CIO → … → următoarea decizie, comune ambelor trasee (cheia evenimentului din gen_emisii / pol_decizii)."""
    camp = (_rows(con, "SELECT pol_id FROM pol_versiuni WHERE rol = 'campion' ORDER BY promovat_la DESC LIMIT 1") or [{"pol_id": "pol-0"}])[0]["pol_id"]
    d = _rows(con, "SELECT * FROM pol_decizii WHERE pol_id = ? AND cheie = ? AND symbol = ? ORDER BY h LIMIT 1", (camp, cheie, sym)) if cheie else []
    if not d and T is not None:
        d = _rows(con, "SELECT * FROM pol_decizii WHERE pol_id = ? AND symbol = ? AND ts_bara BETWEEN ? AND ? ORDER BY ts_bara LIMIT 1",
                  (camp, sym, int(T) - H, int(T) + 6 * H))
    x = d[0] if d else {}
    lant.append(_v("tinta_cio", d, "pol_decizii", f"{camp}:{x.get('cheie')}:{sym}", x.get("emis_la"),
                   {"politica": camp, "tinta": x.get("tinta"), "marime_usd": x.get("marime"), "p_miscare": x.get("p_miscare"), "p_sus": x.get("p_sus"),
                    "avantaj_pb": x.get("avantaj_pb"), "provenienta": x.get("provenienta")},
                   "CIO nu a decis pe această cheie (oportunitate fără activitate + direcție emise)"))
    lant.append(_v("verdict_risc", d, "pol_decizii.veto", f"{camp}:{x.get('cheie')}", x.get("emis_la"),
                   {"veto": x.get("veto") or "aprobat (fără veto)"}, "fără decizie CIO nu există verdict CRO"))
    lant.append(_v("ordin_sau_abtinere", d, "pol_decizii.tinta", x.get("cheie"), x.get("ts_intrare"),
                   {"actiune": "abținere (CASH)" if x.get("tinta") in (None, "CASH") else f"ordin simulat {x.get('tinta')} {x.get('marime')} USD",
                    "intrare_la_prima_cotatie": x.get("ts_intrare")}, "fără decizie"))
    exe = [x] if x and x.get("tinta") not in (None, "CASH") and x.get("ts_intrare") else []
    lant.append(_v("executie", exe, "pol_decizii.ts_intrare (contul virtual al firmei)", x.get("cheie"), x.get("ts_intrare"),
                   {"pret": "prima cotație executabilă după emitere"}, "abținere: nicio execuție" if x else "fără decizie"))
    lant.append(_v("pozitie", exe, "pol_decizii (poziție virtuală, ținută h ore)", x.get("cheie"), x.get("ts_intrare"),
                   {"orizont_h": x.get("h"), "marime_usd": x.get("marime")}, "abținere: nicio poziție" if x else "fără decizie"))
    r = _rows(con, "SELECT * FROM pol_rezultate WHERE pol_id = ? AND cheie = ? AND symbol = ?", (camp, x.get("cheie"), sym)) if x else []
    rr = r[0] if r else {}
    alt = None
    if rr:
        alt = {"fara_informatie": "CASH (nicio poziție)", "net_usd_cu": rr.get("net_usd"), "net_usd_fara": 0.0,
               "diferenta_usd": rr.get("net_usd")}
    lant.append(_v("contabilitate", r, "pol_rezultate", f"{camp}:{x.get('cheie')}", rr.get("scris_la"),
                   {"net_usd": rr.get("net_usd"), "cost_usd": rr.get("cost_usd"), "funding_pb": rr.get("funding_pb")},
                   "rezultatul nu e încă matur" if x else "fără decizie", alt))
    lant.append(_v("maturizare", r, "pol_rezultate.matur_la", x.get("cheie"), rr.get("matur_la"),
                   {"y_miscare": rr.get("y_miscare"), "y_sus": rr.get("y_sus"), "net_pb": rr.get("net_pb")}, "nematur"))
    st = json.loads(x.get("stiut") or "{}") if x else {}
    les = _rows(con, "SELECT lectie_id, creat_la, text, pol_id FROM pol_lectii WHERE conditie = ? ORDER BY creat_la DESC LIMIT 1",
                (str(st.get("celula")),)) if st.get("celula") is not None else []
    lant.append(_v("lectie", les, "pol_lectii", f"celula {st.get('celula')}", les[0]["creat_la"] if les else None,
                   {"text": les[0]["text"] if les else None, "ajustare_aplicata_la_decizie": st.get("ajustare_lectie")},
                   "nicio lecție pentru celula acestei decizii (populație matură insuficientă sau fără câștig pe cazuri ținute deoparte)"))
    cand = _rows(con, "SELECT pol_id, creat_la, antrenat_pana, n_date, motiv FROM pol_versiuni WHERE antrenat_pana >= ? ORDER BY creat_la LIMIT 1",
                 (rr.get("matur_la"),)) if rr.get("matur_la") else []
    lant.append(_v("candidat", cand, "pol_versiuni", cand[0]["pol_id"] if cand else None, cand[0]["creat_la"] if cand else None,
                   {"antrenat_pana": cand[0]["antrenat_pana"] if cand else None, "n_date": cand[0]["n_date"] if cand else None},
                   "niciun candidat antrenat încă pe date care includ acest rezultat (următoarea reantrenare zilnică)"))
    urm = _rows(con, "SELECT pol_id, cheie, tinta, marime, emis_la FROM pol_decizii WHERE pol_id = ? AND symbol = ? AND emis_la > ? ORDER BY emis_la LIMIT 1",
                (cand[0]["pol_id"], sym, cand[0]["creat_la"])) if cand else []
    lant.append(_v("urmatoarea_decizie", urm, "pol_decizii", urm[0]["cheie"] if urm else None, urm[0]["emis_la"] if urm else None,
                   urm[0] if urm else None, "candidatul nu a decis încă pe această piață"))


def stire(con, news_id: str | None = None) -> dict:
    if not _t(con, "news"):
        return {"exista": False, "mesaj": "nicio știre în bază"}
    if news_id is None:      # cea mai nouă poveste cu piață al cărei orizont principal (6 h după T) s-a maturizat deja
        lim = int(time.time() * 1000) - 8 * H
        r = _rows(con, "SELECT g.cheie FROM gen_emisii g WHERE g.cand_id = 'G1-STI' AND g.symbol != '-' AND g.t_receptie <= ? "
                       "ORDER BY g.t_receptie DESC LIMIT 1", (lim,)) if _t(con, "gen_emisii") else []
        if not r:
            r = _rows(con, "SELECT id AS cheie FROM news WHERE symbols IS NOT NULL AND symbols != '' ORDER BY COALESCE(received_ts, ts) DESC LIMIT 1")
        if not r:
            return {"exista": False, "mesaj": "nicio știre asociată unei piețe"}
        news_id = r[0]["cheie"]
    n = _rows(con, "SELECT id, ts, title, source, url, symbols, sentiment, category, importance, avail_ts, received_ts FROM news WHERE id = ?", (news_id,))
    x = n[0] if n else {}
    lant = []
    lant.append(_v("sursa", n, "news.source", news_id, x.get("ts"), {"sursa": x.get("source"), "titlu": (x.get("title") or "")[:160],
                                                                    "domeniu": (x.get("url") or "").split("/")[2] if (x.get("url") or "").count("/") >= 2 else None}))
    rec = x.get("received_ts") or x.get("avail_ts")
    lant.append(_v("receptie", n if rec else [], "news.received_ts", news_id, rec, {"publicat": x.get("ts"), "prima_receptie": rec,
                   "intarziere_min": round((rec - x["ts"]) / 60000, 1) if rec and x.get("ts") else None},
                   "prima recepție neînregistrată (publicarea nu ține loc de recepție)"))
    sy = [s for s in (x.get("symbols") or "").split(",") if s and "/" in s]
    lant.append(_v("parsare", n if sy else [], "news.symbols / category / sentiment", news_id, rec, {"simboluri": sy, "categorie": x.get("category"),
                   "sentiment": x.get("sentiment")}, "nicio piață extrasă din știre"))
    g = _rows(con, "SELECT symbol, h, ts_bara, t_receptie, emis_la, provenienta, p, actiune, cunoscut FROM gen_emisii WHERE cand_id = 'G1-STI' AND cheie = ? "
                   "ORDER BY h", (news_id,)) if _t(con, "gen_emisii") else []
    sym = next((r["symbol"] for r in g if r["symbol"] != "-"), sy[0] if sy else None)
    lant.append(_v("asociere", [r for r in g if r["symbol"] != "-"], "gen_emisii (G1-STI, prima poveste)", news_id, g[0]["emis_la"] if g else None,
                   {"piata": sym, "emisii": [{k: r[k] for k in ("symbol", "h", "p", "actiune", "provenienta")} for r in g[:6]]},
                   "știrea nu e prima recepție a unei povești sau piața nu e în universul-pilot (specialistul o sare)"))
    T = (int(rec) // H + 1) * H if rec else None
    lant.append(_v("disponibil_la_T", [1] if T else [], "regula: prima bară care se închide după recepție", news_id, T, {"T": T}))
    an = _rows(con, "SELECT analyst_id, model, sens, tip, valoare, ales FROM acad_prognoze WHERE ts = ? AND symbol = ? AND rol = 'R06' AND h = 6",
               (T, sym)) if T and sym and _t(con, "acad_prognoze") else []
    lant.append(_v("analisti", an, "acad_prognoze (R06, h 6)", f"{T}:{sym}", T, {"voturi": an[:6]},
                   "analistul de știri al biroului nu a votat piața la T (alte piețe mai bune sau fără date)"))
    desk = _desk(sym) if sym else None
    cd = _rows(con, "SELECT decizie, pozitii, provenienta, net_pb FROM acad_decizii WHERE ts = ? AND desk = ? AND model = 'coord-ctl-1'",
               (T, desk)) if T and desk and _t(con, "acad_decizii") else []
    fr = _rows(con, "SELECT schimbat, decizie, net_pb FROM acad_decizii_fara WHERE ts = ? AND desk = ? AND model = 'coord-ctl-1' AND rol = 'R06'",
               (T, desk)) if T and desk and _t(con, "acad_decizii_fara") else []
    alt = None
    if cd and fr:
        alt = {"fara_informatie": "biroul fără rolul de știri, aceleași reguli și prețuri", "decizie_fara": fr[0]["decizie"],
               "schimbat": bool(fr[0]["schimbat"]), "net_pb_cu": cd[0]["net_pb"], "net_pb_fara": fr[0]["net_pb"],
               "diferenta_pb": (cd[0]["net_pb"] - fr[0]["net_pb"]) if cd[0]["net_pb"] is not None and fr[0]["net_pb"] is not None else None}
    lant.append(_v("coordonator", cd, "acad_decizii (coord-ctl-1)", f"{T}:{desk}", T, {"birou": desk, "decizie": cd[0]["decizie"] if cd else None},
                   "coordonatorul biroului nu a decis la T", alt))
    _comun_cio(con, news_id if any(r["symbol"] == sym for r in g) else None, sym, T, lant)
    return _incheie("stire", news_id, sym, T, lant)


def impuls(con, event_id: str | None = None) -> dict:
    if not _t(con, "uf_evenimente"):
        return {"exista": False, "mesaj": "niciun impuls de preț înregistrat"}
    if event_id is None:     # întâi un impuls pe care campionul a deschis o poziție virtuală cu rezultat matur (lanțul complet)
        r = _rows(con, "SELECT d.cheie AS event_id FROM pol_decizii d JOIN pol_rezultate r ON r.pol_id = d.pol_id AND r.cheie = d.cheie AND "
                       "r.symbol = d.symbol AND r.h = d.h WHERE d.pol_id = 'pol-0' AND d.tinta != 'CASH' AND r.net_usd IS NOT NULL AND "
                       "d.provenienta = 'shadow_prospectiv' ORDER BY d.ts_bara DESC LIMIT 1") or _rows(
            con, "SELECT e.event_id FROM uf_evenimente e WHERE e.abtinere = 0 AND EXISTS (SELECT 1 FROM pol_rezultate r WHERE r.cheie = e.event_id) "
                 "ORDER BY e.ts DESC LIMIT 1") or _rows(con, "SELECT event_id FROM uf_evenimente WHERE abtinere = 0 ORDER BY ts DESC LIMIT 1")
        if not r:
            return {"exista": False, "mesaj": "niciun impuls cu ținte"}
        event_id = r[0]["event_id"]
    e = _rows(con, "SELECT * FROM uf_evenimente WHERE event_id = ?", (event_id,))
    x = e[0] if e else {}
    lant = []
    lant.append(_v("sursa", e, "candles (piața sursă) → uf_evenimente", event_id, x.get("ts"), {"piata": x.get("sursa"), "r_pb": x.get("r_pb"), "z": x.get("z")}))
    lant.append(_v("receptie", e, "uf_evenimente.emis_la", event_id, x.get("emis_la"), {"bara": x.get("ts"), "emis_la": x.get("emis_la"),
                   "provenienta": x.get("provenienta")}))
    lant.append(_v("parsare", e, "uf_evenimente (factor / rezidual)", event_id, x.get("emis_la"), {"factor_pb": x.get("factor_pb"),
                   "rezidual_pb": x.get("rezidual_pb"), "sens": x.get("sens")}))
    p = _rows(con, "SELECT tinta, h, p_sus, p_jos, cu_relatie FROM uf_prognoze WHERE event_id = ? ORDER BY cu_relatie DESC, p_sus DESC LIMIT 20", (event_id,))
    g = _rows(con, "SELECT cand_id, symbol, h, p, sens, actiune FROM gen_emisii WHERE cheie = ? AND cand_id IN ('G1-ACT', 'G1-DIR', 'G1-EXE')", (event_id,))
    sym = None
    if _t(con, "pol_decizii"):
        d = _rows(con, "SELECT symbol FROM pol_decizii WHERE cheie = ? ORDER BY CASE WHEN tinta = 'CASH' THEN 1 ELSE 0 END, avantaj_pb DESC LIMIT 1", (event_id,))
        sym = d[0]["symbol"] if d else None
    sym = sym or (p[0]["tinta"] if p else None)
    lant.append(_v("asociere", p, "uf_prognoze (relațiile „Cine urmează?”)", event_id, x.get("emis_la"), {"tinte": len(p), "tinta_urmarita": sym,
                   "stiri_legate": x.get("stiri")}, "nicio țintă (abținere sau fără relații)"))
    T = x.get("ts")
    lant.append(_v("disponibil_la_T", e, "uf_evenimente.ts", event_id, T, {"T": T, "n_deja_miscate": x.get("n_deja"), "fara_date": x.get("n_fara_date")}))
    gs = [r for r in g if r["symbol"] == sym]
    lant.append(_v("analisti", gs, "gen_emisii (G1-ACT / DIR / EXE)", f"{event_id}:{sym}", T, {"emisii": gs[:6]}, "generația nu a emis pe această țintă"))
    lant.append(_v("coordonator", gs, "invatare (CIO combină ACT + DIR)", f"{event_id}:{sym}", T,
                   {"nota": "pe impulsuri, coordonatorul e CIO-ul firmei (o singură țintă incl. CASH)"}, "fără emisii nu există oportunitate"))
    _comun_cio(con, event_id, sym, T, lant)
    return _incheie("impuls", event_id, sym, T, lant)


def _incheie(tip, cheie, sym, T, lant):
    acum = int(time.time() * 1000)
    for v in lant:                       # verigile care depind de un moment încă neajuns nu sunt deficiențe, ci așteptări
        if not v["prezenta"] and T is not None and acum < int(T) + 7 * H and v["veriga"] not in ("sursa", "receptie", "parsare", "asociere"):
            v["deficienta"] = f"în așteptare: T + 7 h nu a sosit încă ({v['deficienta']})"
            v["in_asteptare"] = True
    pre = [v for v in lant if v["prezenta"]]
    lips = [v for v in lant if not v["prezenta"]]
    return {"exista": True, "tip": tip, "cheie": cheie, "piata": sym, "T": T, "verigi": lant, "n_verigi": len(lant), "prezente": len(pre),
            "deficiente": [{"veriga": v["veriga"], "motiv": v["deficienta"]} for v in lips if not v.get("in_asteptare")],
            "in_asteptare": [v["veriga"] for v in lips if v.get("in_asteptare")],
            "complet": not lips, "verificat_la": int(time.time() * 1000)}


def sumar(con) -> dict:
    return {"stire": stire(con), "impuls": impuls(con)}
