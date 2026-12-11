"""[RADAR] Pagina CRO / CFO / Audit (MANDAT_COMPANIE §11): „controale, alerte, veto, reconciliere, blocaje, incidente,
status validare. Toate valorile provin din registre, cu timestamp și sursă.”

Ce adună, numai din registre, cu sursa (tabelul / funcția) și ora fiecărui bloc:
- CFO: contul virtual al companiei, exact cum îl calculează [CONT] (`company.finance.situatie` și `verifica`, pe registrul
  append-only `comp_registru`): equity, scăderea maximă, costurile pe tip, netul pe birou / latură / zi, identitățile;
  pentru contul demo: reconcilierea registrului cu numerarul (`reconciliere`);
- CRO: verdictele pe fiecare ciclu al companiei (`comp_cicluri`: aprobat / redus / blocat, motivele, conflictele), pozițiile
  reduse sau blocate (`comp_portofoliu`: w_cro față de w_cio), ultima stare de risc (`comp_risc`: pierdere pe zi / totală,
  stopurile companiei, stresul BTC);
- Audit: toate controalele C0–C12 ale zilei (`controale_test`), cu populația, excepțiile, detaliile și istoricul lor pe zile,
  plus raportul semnat al încercărilor (`comp_audit`: amprentele cod / date / raport, verdictele);
- alerte: avertismentele și erorile din `log` în 24 h, grupate pe mesaj (cifrele înlocuite), cu prima și ultima apariție;
- incidente: evenimentele supraveghetorului (`date/supraveghetor.json`: actualizări instalate, respinse, căderi, porniri)
  și golurile aplicației (C10);
- blocaje: ce oprește acum ceva (stopurile companiei, veto CRO, pauza / oprirea contului demo, poarta pentru bani reali);
- status validare: verificările porții pentru bani reali (`Engine.gate_real`, dat de apelant) și sigiliile testului final.
Controlul paginii (DB = API): fiecare total e renumărat pe alt drum, direct în SQL, și comparat cu cifra din răspuns.
Conexiune read-only: nu creează tabele, nu scrie nimic, nu schimbă decizii, mărimi, limite sau setări. Nu citește chei."""
from __future__ import annotations

import json
import re
import sqlite3
import time
from pathlib import Path

ORA = 3_600_000


def _con(db):
    return sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True, timeout=10)


def _ms(v):
    """ts în ms (unele registre scriu secunde)."""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    if v != v:
        return None
    return int(v if v > 1e11 else v * 1000)


def _f(x, implicit=0.0) -> float:
    try:
        v = float(x)
        return v if v == v else implicit
    except (TypeError, ValueError):
        return implicit


def _r(x, n=2):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if v != v else round(v, n)


def _tabele(con) -> set:
    return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _unu(con, sql, params=()):
    r = con.execute(sql, params).fetchone()
    return r[0] if r else None


def _json(s, implicit=None):
    try:
        return json.loads(s) if isinstance(s, str) and s else implicit
    except Exception:
        return implicit


def clasa_control(rezultat) -> str:
    """eficient → ok; deficiență de proiectare → proiect; deficiență → def; dezactivat (de Cosmin, pe demo) → oprit."""
    r = str(rezultat or "").lower()
    if r.startswith("eficient"):
        return "ok"
    if "proiect" in r:
        return "proiect"
    if r.startswith("deficien"):
        return "def"
    if "dezactivat" in r:
        return "oprit"
    return "alt"


# ---------------------------------------------------------------- CFO
def _cfo(con, T: set, acum: int) -> dict:
    if "comp_registru" not in T:
        return {"exista": False, "de_ce": "registrul companiei (comp_registru, K2) nu există încă"}
    from .company import finance
    s = finance.situatie(con, acum)
    v = finance.verifica(con)
    birouri = sorted(({"desk": d, **x} for d, x in (s.get("pe_birou") or {}).items()), key=lambda b: b["net_usd"])
    NUME = {"birouri_egal_total": "Σ pe birouri = total", "pozitie_egal_sursa": "Σ pe poziție = noțional × realizat",
            "ciclu_egal_evaluare": "Σ pe ciclu = tranșa × netul ciclului", "capital_alocat": "capitalul alocat o singură dată",
            "fluxuri_externe": "zero fluxuri externe", "fara_pret_iesire": "poziții fără preț de ieșire"}
    ident = []
    for k, x in v.items():
        if not isinstance(x, dict):
            continue
        det = ", ".join(f"{a} {(_r(b, 4) if isinstance(b, float) else b)}" for a, b in x.items() if a != "ok")
        ident.append({"cheie": k, "nume": NUME.get(k, k), "ok": bool(x.get("ok", True)), "detalii": det})
    ts = _ms(_unu(con, "SELECT MAX(scris_la) FROM comp_registru WHERE model=?", (finance.MODEL,)))
    real = _ms(_unu(con, "SELECT MAX(ts_realizare) FROM comp_registru WHERE model=? AND ts_realizare<=?",
                    (finance.MODEL, acum)))
    return {"exista": True, "sursa": "comp_registru · company.finance.situatie / verifica ([CONT] K2)", "ts": ts,
            "ultima_realizare": real, "capital": s.get("capital"), "transa_usd": _r(s.get("transa_usd"), 2),
            "equity": s.get("equity"), "net_usd": s.get("net_usd"), "net_pct": s.get("net_pct"),
            "dd_max_pct": s.get("dd_max_pct"), "pozitii": s.get("pozitii_inregistrate"), "pe_tip": s.get("pe_tip") or {},
            "expunere_deschisa": s.get("expunere_deschisa"), "pe_latura": s.get("pe_latura") or {},
            "pe_zi": s.get("pe_zi") or [], "birouri": birouri,
            "identitati": ident, "identitati_ok": sum(1 for i in ident if i["ok"]), "identitati_total": len(ident)}


def _reconciliere(con, T: set, mod: str, acum: int) -> dict:
    if "reconciliere" not in T:
        return {"exista": False}
    r = con.execute("SELECT ts, sold_registru, numerar, abatere, inregistrari, ok FROM reconciliere WHERE mod=? "
                    "ORDER BY ts DESC LIMIT 1", (mod,)).fetchone()
    if not r:
        return {"exista": False}
    n24, ok24, ab24 = con.execute("SELECT COUNT(*), COALESCE(SUM(ok),0), MAX(ABS(abatere)) FROM reconciliere "
                                  "WHERE mod=? AND ts>=?", (mod, (acum - 24 * ORA) // 1000)).fetchone()
    n, ok = con.execute("SELECT COUNT(*), COALESCE(SUM(ok),0) FROM reconciliere WHERE mod=?", (mod,)).fetchone()
    return {"exista": True, "sursa": "reconciliere (orară, contul demo)", "ts": _ms(r[0]),
            "sold_registru": _r(r[1], 2), "numerar": _r(r[2], 2), "abatere": _r(r[3], 4), "inregistrari": int(_f(r[4])),
            "ok": bool(r[5]), "n_24h": int(n24 or 0), "ok_24h": int(ok24 or 0), "abatere_max_24h": _r(ab24 or 0.0, 4),
            "n": int(n or 0), "ok_n": int(ok or 0)}


# ---------------------------------------------------------------- CRO
VERDICTE = {"approved": "aprobat", "reduced": "redus", "blocked": "blocat"}


def _cro(con, T: set) -> dict:
    if "comp_cicluri" not in T:
        return {"exista": False, "de_ce": "ciclurile companiei (comp_cicluri) nu există încă"}
    ver, motive, conflicte, n = {}, {}, 0, 0
    ultim = None
    for ts, v, m, c, bcio, bcro, sl in con.execute(
            "SELECT ts, verdict, motive, conflicte, brut_cio, brut_cro, scris_la FROM comp_cicluri ORDER BY ts"):
        n += 1
        k = str(v or "—")
        ver[k] = ver.get(k, 0) + 1
        for x in _json(m, []) or []:
            x = str(x)[:80]
            motive[x] = motive.get(x, 0) + 1
        conflicte += len(_json(c, []) or [])
        ultim = {"ts": _ms(ts), "verdict": k, "verdict_ro": VERDICTE.get(k, k), "motive": _json(m, []) or [],
                 "brut_cio": _r(bcio, 4), "brut_cro": _r(bcro, 4), "scris_la": _ms(sl)}
    poz = {"total": 0, "reduse": 0, "blocate": 0}
    if "comp_portofoliu" in T:
        a, b, c = con.execute("SELECT COUNT(*), COALESCE(SUM(w_cro < w_cio - 1e-9 AND w_cro > 0),0), "
                              "COALESCE(SUM(w_cio > 0 AND (w_cro IS NULL OR w_cro <= 0)),0) FROM comp_portofoliu "
                              "WHERE w_cio > 0").fetchone()
        poz = {"total": int(a or 0), "reduse": int(b or 0), "blocate": int(c or 0)}
    risc = None
    if "comp_risc" in T:
        r = con.execute("SELECT ts, equity, varf, pierdere_zi_pct, pierdere_totala_pct, expunere_deschisa, beta_net, "
                        "stres_btc_jos_pct, stres_btc_sus_pct, stop_zi, stop_total, stop_zilnic_pct, stop_total_pct, "
                        "pozitii_vii, limite, scris_la FROM comp_risc ORDER BY ts DESC LIMIT 1").fetchone()
        if r:
            risc = {"ts": _ms(r[0]), "equity": _r(r[1], 2), "varf": _r(r[2], 2), "pierdere_zi_pct": _r(r[3], 3),
                    "pierdere_totala_pct": _r(r[4], 3), "expunere_deschisa": _r(r[5], 4), "beta_net": _r(r[6], 3),
                    "stres_btc_jos_pct": _r(r[7], 3), "stres_btc_sus_pct": _r(r[8], 3), "stop_zi": bool(r[9]),
                    "stop_total": bool(r[10]), "stop_zilnic_pct": _r(r[11], 2), "stop_total_pct": _r(r[12], 2),
                    "pozitii_vii": int(_f(r[13])), "limite": r[14], "scris_la": _ms(r[15])}
    veto = ver.get("blocked", 0) + ver.get("reduced", 0)
    return {"exista": True, "sursa": "comp_cicluri · comp_portofoliu · comp_risc", "ts": (ultim or {}).get("scris_la"),
            "cicluri": n, "verdicte": ver, "veto": veto, "motive": dict(sorted(motive.items(), key=lambda kv: -kv[1])[:8]),
            "conflicte": conflicte, "pozitii": poz, "ultimul": ultim, "risc": risc}


# ---------------------------------------------------------------- Audit
def _audit(con, T: set) -> dict:
    out = {"exista": False, "controale": [], "rezumat": {}, "raport": None}
    if "controale_test" in T:
        zi = _unu(con, "SELECT MAX(zi) FROM controale_test")
        ist = {}
        for z, c, rez in con.execute("SELECT zi, control, rezultat FROM controale_test ORDER BY zi"):
            ist.setdefault(c, []).append({"zi": z, "rezultat": rez, "clasa": clasa_control(rez)})
        rows = con.execute("SELECT control, ts, nume, populatie, exceptii, rezultat, detalii FROM controale_test "
                           "WHERE zi=?", (zi,)).fetchall()
        cs = []
        for c, ts, nume, pop, exc, rez, det in rows:
            d = _json(det, {}) or {}
            dl = d.get("detalii") if isinstance(d, dict) else None
            cs.append({"control": c, "ts": _ms(ts), "nume": nume, "populatie": int(_f(pop)), "exceptii": int(_f(exc)),
                       "rezultat": rez, "clasa": clasa_control(rez), "detalii": [str(x)[:220] for x in (dl or [])[:3]],
                       "n_detalii": len(dl or []), "cifra": d.get("cifra") if isinstance(d, dict) else None,
                       "istoric": ist.get(c, [])[-7:]})
        cs.sort(key=lambda d: int("".join(ch for ch in d["control"] if ch.isdigit()) or 0))
        rez = {}
        for c in cs:
            rez[c["clasa"]] = rez.get(c["clasa"], 0) + 1
        out.update({"exista": True, "sursa": "controale_test ([CONT], zilnic)", "zi": zi,
                    "ts": max((c["ts"] or 0) for c in cs) if cs else None, "controale": cs, "rezumat": rez,
                    "zile": int(_f(_unu(con, "SELECT COUNT(DISTINCT zi) FROM controale_test")))})
    if "comp_audit" in T:
        r = con.execute("SELECT zi, calculat_la, reguli, cod_sha, date_sha, raport_sha, n_incercari, rezumat FROM comp_audit "
                        "ORDER BY zi DESC LIMIT 1").fetchone()
        if r:
            j = _json(r[7], {}) or {}
            rz = j.get("rezumat") or {}
            verd = {}
            for lst in (rz.get("pe_birou") or {}).values():
                for x in lst or []:
                    k = str(x.get("verdict") or "—")
                    verd[k] = verd.get(k, 0) + 1
            out["raport"] = {"sursa": "comp_audit ([LAB] K3, semnat cu amprente)", "zi": r[0], "ts": _ms(r[1]),
                             "reguli": r[2], "cod_sha": r[3], "date_sha": r[4], "raport_sha": (r[5] or "")[:16],
                             "incercari": int(_f(r[6])), "verdicte": verd, "campion": rz.get("campion") or {},
                             "candidati_peste_campion": rz.get("candidati_h6_peste_campion"),
                             "candidati_cu_campion": rz.get("candidati_h6_cu_campion")}
    return out


# ---------------------------------------------------------------- alerte și incidente
def cheie_mesaj(msg) -> str:
    """Mesajul fără cifre (ore, sume, contoare), ca aceeași alertă repetată să fie un singur grup."""
    s = re.sub(r"\d+([.,:]\d+)*", "#", str(msg or ""))
    return re.sub(r"\s+", " ", s).strip()[:90]


def _alerte(con, T: set, acum: int) -> dict:
    de_la = acum - 24 * ORA
    out = {"sursa": "log (nivel warn / error)", "de_la": de_la, "avertismente": 0, "erori": 0, "grupuri": []}
    if "log" not in T:
        return out
    g = {}
    for ts, lvl, msg in con.execute("SELECT ts, level, msg FROM log WHERE ts>=? AND level IN ('warn','error') "
                                    "ORDER BY ts", (de_la // 1000,)):
        out["erori" if lvl == "error" else "avertismente"] += 1
        k = (lvl, cheie_mesaj(msg))
        x = g.get(k)
        t = _ms(ts)
        if x is None:
            g[k] = {"nivel": lvl, "mesaj": str(msg)[:200], "n": 1, "prima": t, "ultima": t}
        else:
            x["n"] += 1
            x["ultima"] = t
            x["mesaj"] = str(msg)[:200]
    out["grupuri"] = sorted(g.values(), key=lambda x: (x["nivel"] != "error", -(x["ultima"] or 0)))
    out["ts"] = max((x["ultima"] or 0) for x in g.values()) if g else None
    return out


TIPURI_SUPRAVEGHETOR = (("respinsa", "Actualizare respinsă"), ("instalata", "Actualizare instalată"),
                        ("buna", "merge bine"), ("cod_nou", "Cod nou detectat"), ("cadere", "Aplicația s-a oprit"),
                        ("cadere_repetata", "a căzut de 5 ori"), ("pornire", "Pornit."))


def tip_eveniment(msg) -> str:
    m = str(msg or "")
    for k, s in TIPURI_SUPRAVEGHETOR:
        if (m.startswith(s) if k == "pornire" else s in m):
            return k
    return "alt"


def citeste_supraveghetor(path) -> dict:
    """date/supraveghetor.json, doar citit: evenimentele (ultimele 100 păstrate de supraveghetor), pe tipuri."""
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return {"exista": False}
    ev = sorted(d.get("evenimente") or [], key=lambda e: e.get("ts", 0))
    tip = {}
    lista = []
    for e in ev:
        k = tip_eveniment(e.get("msg"))
        tip[k] = tip.get(k, 0) + 1
        lista.append({"ts": _ms(e.get("ts")), "tip": k, "mesaj": str(e.get("msg", ""))[:200]})
    inc = [x for x in lista if x["tip"] in ("respinsa", "cadere", "cadere_repetata", "pornire")]
    return {"exista": True, "sursa": "date/supraveghetor.json", "ts": lista[-1]["ts"] if lista else None,
            "de_la": lista[0]["ts"] if lista else None, "n": len(lista), "pe_tip": tip,
            "incidente": inc[-12:][::-1], "ultimele": lista[-6:][::-1], "versiune_buna": d.get("versiune_buna"),
            "in_proba_pana_la": _ms(d.get("proba_pana_la"))}


# ---------------------------------------------------------------- blocaje și validare
def _blocaje(cro: dict, audit: dict, stare: dict, poarta: dict, acum: int) -> list:
    out = []
    rs = (cro or {}).get("risc") or {}
    if rs:
        out.append({"ce": "Stopul zilnic al companiei", "activ": bool(rs.get("stop_zi")), "sursa": "comp_risc",
                    "ts": rs.get("ts"), "detaliu": f"pierderea zilei {rs.get('pierdere_zi_pct')}% (limita "
                                                  f"{rs.get('stop_zilnic_pct')}%)"})
        out.append({"ce": "Stopul total al companiei", "activ": bool(rs.get("stop_total")), "sursa": "comp_risc",
                    "ts": rs.get("ts"), "detaliu": f"pierderea totală {rs.get('pierdere_totala_pct')}% (limita "
                                                  f"{rs.get('stop_total_pct')}%)"})
    if (cro or {}).get("exista"):
        v = cro.get("verdicte") or {}
        out.append({"ce": "Veto CRO (cicluri blocate sau reduse)", "activ": bool(cro.get("veto")), "sursa": "comp_cicluri",
                    "ts": cro.get("ts"), "detaliu": f"{cro.get('veto', 0)} din {cro.get('cicluri', 0)} cicluri "
                                                    f"(blocate {v.get('blocked', 0)}, reduse {v.get('reduced', 0)})"})
    st = stare or {}
    if st:
        pz = _ms(st.get("pauza_pana_la"))
        out.append({"ce": "Pauza contului demo (stop zilnic)", "activ": bool(pz and pz > acum), "sursa": "stare.json",
                    "ts": None, "detaliu": "până la " + time.strftime("%d.%m %H:%M", time.gmtime(pz / 1000)) + " UTC"
                    if pz and pz > acum else "fără pauză"})
        out.append({"ce": "Oprirea contului demo (stop total)", "activ": bool(st.get("oprit_total")), "sursa": "stare.json",
                    "ts": None, "detaliu": "oprit până la rearmare" if st.get("oprit_total") else "nu e oprit"})
    for c in (audit or {}).get("controale") or []:
        if c["clasa"] == "oprit":
            out.append({"ce": f"{c['control']} {c['nume']}", "activ": False, "informativ": True, "sursa": "controale_test",
                        "ts": c.get("ts"), "detaliu": (c.get("detalii") or [c.get("rezultat")])[0]})
    if poarta:
        V = poarta.get("verificari") or []
        out.append({"ce": "Poarta pentru bani reali", "activ": not poarta.get("trecut"), "sursa": "Engine.gate_real",
                    "ts": None, "detaliu": f"{sum(1 for x in V if x.get('ok'))} din {len(V)} verificări trecute"
                                           + ("" if poarta.get("trecut") else " · închisă (modul rămâne simulare)")})
    return out


def _validare(con, T: set, poarta: dict) -> dict:
    out = {"poarta": None, "sigilii": None}
    if poarta:
        V = [{"cerinta": x.get("cerinta"), "valoare": x.get("valoare"), "ok": bool(x.get("ok"))}
             for x in (poarta.get("verificari") or [])]
        coh = poarta.get("cohorta") or {}
        out["poarta"] = {"sursa": "Engine.gate_real (validare_poarta + contabilitate_poarta)", "trecut": bool(poarta.get("trecut")),
                         "verificari": V, "ok": sum(1 for x in V if x["ok"]), "total": len(V),
                         "primare": coh.get("primare"), "minim": coh.get("minim_primare"),
                         "cat_mai_lipseste": poarta.get("cat_mai_lipseste")}
    if "lab_examen2_sigiliu" in T:
        n = int(_f(_unu(con, "SELECT COUNT(*) FROM lab_examen2_sigiliu")))
        v = dict(con.execute("SELECT COALESCE(verdict,'—'), COUNT(*) FROM lab_examen2_sigiliu GROUP BY 1").fetchall())
        out["sigilii"] = {"sursa": "lab_examen2_sigiliu (testul final, folosit o singură dată)", "n": n, "verdicte": v,
                          "ts": _ms(_unu(con, "SELECT MAX(consultat_la) FROM lab_examen2_sigiliu"))}
    return out


# ---------------------------------------------------------------- controlul DB = API
def control(con, T: set, out: dict, mod: str, acum: int) -> dict:
    """Fiecare total din răspuns, renumărat direct în SQL, pe alt drum decât funcțiile care l-au produs."""
    V = []

    def adauga(ce, api, db, tol=0.0):
        ok = api is not None and db is not None and abs(_f(api) - _f(db)) <= tol
        V.append({"ce": ce, "api": api, "db": db, "ok": bool(ok)})

    cfo = out.get("cfo") or {}
    if cfo.get("exista"):
        from .company import finance
        s = _f(_unu(con, "SELECT COALESCE(SUM(suma_usd),0) FROM comp_registru WHERE model=? AND ts_realizare<=?",
                    (finance.MODEL, acum)))
        adauga("CFO: equity = capital + Σ comp_registru", cfo.get("equity"), round(finance.CAPITAL + s, 2), 0.011)
        adauga("CFO: Σ pe birouri = Σ registru", round(sum(_f(b.get("net_usd")) for b in cfo.get("birouri") or []), 2),
               round(s, 2), 0.011 * max(1, len(cfo.get("birouri") or [])))
        adauga("CFO: Σ pe tipuri (brut, comision, spread, funding) = net", round(sum(_f(v) for v in (cfo.get("pe_tip") or {}).values()), 2),
               cfo.get("net_usd"), 0.05)
    cro = out.get("cro") or {}
    if cro.get("exista"):
        adauga("CRO: Σ verdicte = cicluri", sum((cro.get("verdicte") or {}).values()),
               int(_f(_unu(con, "SELECT COUNT(*) FROM comp_cicluri"))))
    au = out.get("audit") or {}
    if au.get("exista"):
        n, e = con.execute("SELECT COUNT(*), COALESCE(SUM(exceptii),0) FROM controale_test WHERE zi=?", (au.get("zi"),)).fetchone()
        adauga("Audit: controalele zilei", len(au.get("controale") or []), int(n or 0))
        adauga("Audit: Σ excepții", sum(c["exceptii"] for c in au.get("controale") or []), int(e or 0))
    al = out.get("alerte") or {}
    if "log" in T:
        adauga("Alerte: Σ grupuri = warn + error în 24 h", sum(g["n"] for g in al.get("grupuri") or []),
               int(_f(_unu(con, "SELECT COUNT(*) FROM log WHERE ts>=? AND level IN ('warn','error')",
                           ((acum - 24 * ORA) // 1000,)))))
    rc = (out.get("cfo_demo") or {}).get("reconciliere") or {}
    if rc.get("exista"):
        adauga("Reconcilierea demo: rânduri ok în 24 h", rc.get("ok_24h"),
               int(_f(_unu(con, "SELECT COUNT(*) FROM reconciliere WHERE mod=? AND ts>=? AND ok=1",
                           (mod, (acum - 24 * ORA) // 1000)))))
    return {"verificari": V, "ok": sum(1 for v in V if v["ok"]), "n": len(V)}


def pagina(db, mod: str = "simulare", poarta: dict = None, stare: dict = None, supraveghetor=None,
           acum_ms: int = None) -> dict:
    """Pagina CRO / CFO / Audit. `poarta`: `Engine.gate_real()` (opțional); `stare`: starea motorului (pauza, oprirea);
    `supraveghetor`: calea către date/supraveghetor.json (opțional)."""
    t0 = time.time()
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    if not Path(db).exists():
        return {"exista": False, "as_of": acum}
    con = _con(db)
    try:
        T = _tabele(con)
        out = {"exista": True, "as_of": acum, "mod": mod}
        out["cfo"] = _cfo(con, T, acum)
        out["cfo_demo"] = {"reconciliere": _reconciliere(con, T, mod, acum)}
        out["cro"] = _cro(con, T)
        out["audit"] = _audit(con, T)
        out["alerte"] = _alerte(con, T, acum)
        out["validare"] = _validare(con, T, poarta)
        out["control"] = control(con, T, out, mod, acum)
    finally:
        con.close()
    sv = citeste_supraveghetor(supraveghetor) if supraveghetor else {"exista": False}
    c10 = next((c for c in out["audit"].get("controale") or [] if c["control"] == "C10"), None)
    out["incidente"] = {"supraveghetor": sv,
                        "goluri_aplicatie": {"sursa": "controale_test C10", "rezultat": c10["rezultat"], "exceptii": c10["exceptii"],
                                             "detalii": c10["detalii"], "ts": c10["ts"]} if c10 else None,
                        "erori_24h": out["alerte"]["erori"]}
    out["blocaje"] = _blocaje(out["cro"], out["audit"], stare, poarta, acum)
    A = out["audit"].get("rezumat") or {}
    out["rezumat"] = {
        "elemente": {"controale": out["audit"].get("exista", False), "alerte": "log" in T,
                     "veto": out["cro"].get("exista", False), "reconciliere": out["cfo_demo"]["reconciliere"].get("exista", False)
                     or out["cfo"].get("exista", False), "blocaje": bool(out["blocaje"]),
                     "incidente": bool(sv.get("exista")) or c10 is not None,
                     "status_validare": bool(out["validare"].get("poarta"))},
        "controale_ok": A.get("ok", 0), "controale_def": A.get("def", 0) + A.get("proiect", 0),
        "controale_total": len(out["audit"].get("controale") or []),
        "blocaje_active": sum(1 for b in out["blocaje"] if b.get("activ")),
        "incidente": len(sv.get("incidente") or []) if sv.get("exista") else 0,
        "alerte_grupuri": len(out["alerte"]["grupuri"]),
    }
    out["durata_s"] = round(time.time() - t0, 3)
    return out
