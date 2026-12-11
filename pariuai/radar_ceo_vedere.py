"""[RADAR] Prima vedere a paginii CEO (MANDAT_04 §6, PLAN P5), numai din registre.

Răspunde la patru întrebări, separat pentru trei conturi care NU se amestecă:
    1. Cât avem acum?   2. Ce risc avem?   3. Ce a adăugat AI față de regula simplă?   4. Cât ne-a costat execuția?
- contul primar (motorul, modul din setări: `equity`, `jurnal_contabil`, `executii`, pozițiile brokerului virtual);
- contul virtual al firmei (`companie-v1`: registrul CFO `comp_registru`, CRO `comp_risc`, ciclurile `comp_cicluri`);
- experimentele pe cohorte (coordonatorii de birou, umbră: `acad_decizii` coord-g1 față de coord-ctl-1, E1 în `acad_experimente`).
Fiecare celulă are contul, modul, perioada, ora și sursa; o valoare care nu există apare „lipsă” cu motivul, nu zero.
Plus: limitele efectiv aplicate (proprietar / CRO, cu versiunea scrisă la ultimul verdict), starea workerului academiei
și controlul DB = API (cifrele-cheie renumărate direct în SQL, pe alt drum).
Conexiune read-only: nu creează tabele, nu scrie nimic, nu schimbă decizii, mărimi, limite sau setări. Nu citește chei."""
from __future__ import annotations

import json
import math
import sqlite3
import time
from pathlib import Path

import numpy as np
import pandas as pd

ORA = 3_600_000
ZI = 24 * ORA
INTREBARI = (("cat_avem", "Cât avem acum"), ("ce_risc", "Ce risc avem"),
             ("ai_vs_simplu", "Ce a adăugat AI față de regula simplă"), ("cost_executie", "Cât ne-a costat execuția"))
# câmpurile de setări citite (numai limitele; nicio cheie)
CAMPURI_LIMITE = ("mod", "capital_simulare", "risc_pe_tranzactie_pct", "stop_zilnic_pct", "stop_total_pct",
                  "levier_global", "max_pozitii")
MODEL_AI, MODEL_SIMPLU = "coord-g1", "coord-ctl-1"


def _con(db):
    return sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True, timeout=10)


def _ms(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(v) or v <= 0:
        return None
    return int(v if v > 1e11 else v * 1000)


def _f(x, implicit=None):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return implicit
    return v if math.isfinite(v) else implicit


def _r(x, n=2):
    return None if x is None else round(float(x), n)


def _n(x, d=2, semn=False) -> str:
    """Număr în formatul panoului (ro-RO): 9.730,94; „—” pentru lipsă."""
    v = _f(x)
    if v is None:
        return "—"
    t = f"{abs(v):,.{d}f}".replace(",", " ").replace(".", ",").replace(" ", ".")
    return ("−" if v < 0 and round(abs(v), d) > 0 else ("+" if semn and v > 0 and round(v, d) > 0 else "")) + t


def _tabele(con) -> set:
    return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _unu(con, sql, params=()):
    try:
        r = con.execute(sql, params).fetchone()
        return None if r is None else r[0]
    except sqlite3.Error:
        return None


def _celula(intrebare, valoare=None, unitate="", text="", detaliu="", de_la=None, pana_la=None, ts=None, sursa="",
            lipsa=None, semn=None) -> dict:
    et = dict(INTREBARI)[intrebare]
    return {"intrebare": intrebare, "eticheta": et, "valoare": valoare, "unitate": unitate, "text": text,
            "detaliu": detaliu, "perioada": {"de_la": de_la, "pana_la": pana_la}, "ts": ts, "sursa": sursa,
            "lipsa": lipsa, "semn": semn}


def _lipsa(intrebare, motiv, sursa="") -> dict:
    return _celula(intrebare, text="lipsă", detaliu=motiv, sursa=sursa, lipsa=motiv)


def _interval_zile(dif, ts) -> dict:
    """Media pe zile calendaristice și intervalul 95% (aceeași metodă ca E1: `experiment_e1.interval_zile`)."""
    from .company.experiment_e1 import interval_zile
    return interval_zile(np.asarray(dif, float), np.asarray(ts, np.int64))


# ---------------------------------------------------------------- contul primar
def _primar(con, mod, ceo, generatii, acum) -> list:
    T = _tabele(con)
    out = []
    K = (ceo or {}).get("capital") or {}
    cap0 = _f(((ceo or {}).get("setari") or {}).get("capital_simulare"))
    if K.get("exista"):
        t0 = _ms(_unu(con, "SELECT MIN(ts) FROM equity WHERE mode=?", (mod,)))
        start = cap0 if cap0 else _f(K.get("start"))
        net = _f(K.get("capital")) - start
        out.append(_celula("cat_avem", _r(K.get("capital")), "USD", f"{_n(K.get('capital'))} USD",
                           f"net {_n(net, 2, True)} USD ({_n(100 * net / start, 2, True)}%) față de {_n(start, 0)} · scădere acum "
                           f"{_n(K.get('scadere_acum_pct'))}% · maximă {_n(K.get('scadere_max_pct'))}%",
                           t0, K.get("ts"), K.get("ts"), "equity (capitalul la minut, marcat la piață)", semn=net))
    else:
        out.append(_lipsa("cat_avem", "registrul `equity` n-are rânduri pentru acest mod", "equity"))
    Ri, E = (ceo or {}).get("risc") or {}, (ceo or {}).get("expunere") or {}
    cap = _f(K.get("capital")) or _f(cap0) or 0.0
    rd = _f(Ri.get("risc_deschis_usd"))
    if rd is None:      # fără starea brokerului nu știm riscul: lipsă, nu zero
        out.append(_lipsa("ce_risc", "pozițiile brokerului virtual nu sunt disponibile (pagina CEO fără risc)", "radar_ceo.risc"))
    else:
        out.append(_celula("ce_risc", _r(rd), "USD", f"{_n(rd, 2)} USD până la stopuri",
                           f"{_n((100 * rd / cap if cap else 0), 2)}% din capital · expunere {_n(E.get('bruta_pct'), 0)}% brută / "
                           f"{_n(E.get('neta_pct'), 0, True)}% netă · {E.get('pozitii')} poziții · rămas până la stopul zilnic "
                           f"{_n(Ri.get('ramas_zi_usd'))} USD", acum, acum, acum,
                           "pozițiile brokerului virtual × prețul curent; limitele din setări (doar citite)", semn=-rd))
    out.append(_primar_ai(generatii))
    Co = (ceo or {}).get("costuri") or {}
    if Co.get("exista"):
        com = _f(Co.get("comisioane"), 0.0)
        spr = _f(Co.get("spread_alunecare"), 0.0)
        fin = _f(Co.get("finantare"), 0.0)
        est = _f(_unu(con, "SELECT SUM(cost_model_usd) FROM executii WHERE mod=?", (mod,))) if "executii" in T else None
        t0 = _ms(_unu(con, "SELECT MIN(ts) FROM jurnal_contabil WHERE mod=? AND tip!='capital_initial'", (mod,)))
        de24 = acum - ZI
        c24 = _f(_unu(con, "SELECT SUM(suma_usd) FROM jurnal_contabil WHERE mod=? AND tip IN ('comision_intrare',"
                           "'comision_iesire','acoperire_comision') AND ts>=?", (mod, de24)), 0.0)
        s24 = _f(_unu(con, "SELECT SUM(cost_usd) FROM executii WHERE mod=? AND ts>=?", (mod, de24)), 0.0) \
            if "executii" in T else 0.0
        tot = com - spr
        out.append(_celula("cost_executie", _r(tot), "USD", f"{_n(tot, 2)} USD",
                           f"comisioane {_n(com, 2)} · spread + alunecare {_n(-spr, 2)} (estimat {_n(est, 2)}, obținut {_n(spr, 2)}; "
                           f"deja în prețul de execuție) · în 24 h {_n(c24 - s24, 2)} · funding separat {_n(fin, 2, True)}"
                           if est is not None else
                           f"comisioane {_n(com, 2)} · spread + alunecare {_n(-spr, 2)} · funding separat {_n(fin, 2, True)}",
                           t0, Co.get("ts"), Co.get("ts"), "jurnal_contabil (comisioane) + executii (cost_usd, cost_model_usd)",
                           semn=tot))
    else:
        out.append(_lipsa("cost_executie", "registrul `jurnal_contabil` nu există", "jurnal_contabil"))
    return out


def _primar_ai(generatii) -> dict:
    """Regula de decizie a contului primar (generația existentă, ansamblul) față de cea mai bună regulă simplă, pe
    aceleași bare și costuri (`radar_generatii`, ultima valoare calculată de panou; nu se recalculează aici)."""
    g = generatii or {}
    if not g.get("exista"):
        return _lipsa("ai_vs_simplu", "comparația generațiilor (/api/generatii) încă necalculată sau fără bare verificate",
                      "radar_generatii")
    R = g.get("randuri") or []
    ex = next((r for r in R if r.get("cheie") == g.get("existenta")), None)
    simpli = [r for r in R if r.get("rol") == "simplu" and r.get("pb") is not None and (r.get("n") or 0) >= 30
              and r.get("fata_de_existenta")]
    if ex is None or ex.get("pb") is None or not simpli:
        return _lipsa("ai_vs_simplu", "fără regulă simplă cu ≥ 30 de tranzacții pe barele generației existente",
                      "radar_generatii")
    b = max(simpli, key=lambda r: r["pb"])
    f = b["fata_de_existenta"]
    d = -_f(f.get("pb"), 0.0)                      # existentă − simplă, pe barele comune
    ic = _f(f.get("ic95"))
    verdict = "nedovedit" if not f.get("semn") else ("AI mai bun" if f["semn"] < 0 else "AI mai slab")
    return _celula("ai_vs_simplu", _r(d, 1), "pb/tranz.", f"{_n(d, 1, True)} pb/tranz.",
                   f"ansamblul {_n(ex['pb'], 1, True)} față de «{b.get('nume')}» {_n(b['pb'], 1, True)} pb/tranz. · ±{_n(ic, 1)} "
                   f"pe {f.get('bare')} bare · {verdict} · regula top {g.get('k')} pe latură, virtual, după costuri",
                   g.get("de_la"), g.get("pana_la"), g.get("ultima_bara"), "radar_generatii (lab_scenarii, aceleași bare și costuri)",
                   semn=d)


# ---------------------------------------------------------------- contul virtual al firmei
def _firma(con, acum) -> list:
    T = _tabele(con)
    if "comp_registru" not in T:
        m = "registrul CFO `comp_registru` nu există încă"
        return [_lipsa(k, m, "comp_registru") for k, _ in INTREBARI]
    from .company import finance
    s = finance.situatie(con, acum)
    t0 = _ms(_unu(con, "SELECT MIN(ts) FROM comp_registru"))
    t1 = _ms(_unu(con, "SELECT MAX(ts_realizare) FROM comp_registru WHERE ts_realizare<=?", (acum,)))
    scris = _ms(_unu(con, "SELECT MAX(scris_la) FROM comp_registru"))
    out = [_celula("cat_avem", _r(s.get("equity")), "USD", f"{_n(s.get('equity'))} USD",
                   f"net {_n(s.get('net_usd'), 2, True)} USD ({_n(s.get('net_pct'), 2, True)}%) față de {_n(finance.CAPITAL, 0)} · scădere max. "
                   f"{_n(s.get('dd_max_pct'))}% · {s.get('pozitii_inregistrate')} poziții maturizate", t0, t1, scris,
                   "comp_registru (company.finance.situatie, companie-v1)", semn=s.get("net_usd"))]
    if "comp_risc" in T:
        con.row_factory = sqlite3.Row
        r = con.execute("SELECT * FROM comp_risc ORDER BY ts DESC LIMIT 1").fetchone()
        con.row_factory = None
        if r is not None:
            r = dict(r)
            pz, pt = _f(r.get("pierdere_zi_pct"), 0.0), _f(r.get("pierdere_totala_pct"), 0.0)
            out.append(_celula("ce_risc", _r(pt, 2), "%", f"{_n(pt, 2, True)}% total · {_n(pz, 2, True)}% azi",
                               f"limite CRO {_n(r.get('stop_zilnic_pct'), 0)}% / {_n(r.get('stop_total_pct'), 0)}% · expunere deschisă "
                               f"{_n(_f(r.get('expunere_deschisa'), 0.0), 2)} · β net {_n(_f(r.get('beta_net'), 0.0), 2, True)} · stres BTC −10%: "
                               f"{_n(_f(r.get('stres_btc_jos_pct'), 0.0), 2, True)}% · stopuri {int(r.get('stop_zi') or 0) + int(r.get('stop_total') or 0)}"
                               f" · limite v{r.get('limite')}", _ms(r.get("ts")), _ms(r.get("ts")), _ms(r.get("scris_la")),
                               "comp_risc (CRO, ultima bară)", semn=pt))
        else:
            out.append(_lipsa("ce_risc", "CRO n-a scris încă niciun rând în `comp_risc`", "comp_risc"))
    else:
        out.append(_lipsa("ce_risc", "tabelul CRO `comp_risc` nu există încă", "comp_risc"))
    out.append(_firma_ai(con, T))
    pt = s.get("pe_tip") or {}
    com, spr, fun, brut = (_f(pt.get(k), 0.0) for k in ("comision", "spread", "funding", "brut"))
    net = _f(s.get("net_usd"), 0.0)
    cot = (com + spr) / net * 100 if net < 0 else None
    out.append(_celula("cost_executie", _r(com + spr), "USD", f"{_n(com + spr, 2)} USD",
                       f"comision {_n(com, 2)} · spread {_n(spr, 2)} · funding separat {_n(fun, 2, True)} · brut {_n(brut, 2, True)}"
                       + (f" · costul = {_n(cot, 0)}% din pierdere" if cot is not None else ""),
                       t0, t1, scris, "comp_registru, pe tip (company.finance.situatie)", semn=com + spr))
    return out


def _firma_ai(con, T) -> dict:
    if "comp_cicluri" not in T:
        return _lipsa("ai_vs_simplu", "ciclurile companiei (`comp_cicluri`) nu există încă", "comp_cicluri")
    C = pd.read_sql_query("SELECT ts, net_companie_pb AS c, net_generatie_pb AS g, net_aleator_pb AS a, evaluat_la "
                          "FROM comp_cicluri WHERE net_companie_pb IS NOT NULL AND net_generatie_pb IS NOT NULL ORDER BY ts", con)
    if C.empty:
        return _lipsa("ai_vs_simplu", "niciun ciclu evaluat încă (rezultatul vine la T + 6 h)", "comp_cicluri")
    iv = _interval_zile(C["c"] - C["g"], C["ts"])
    m, j, s = iv.get("medie"), iv.get("jos"), iv.get("sus")
    verdict = "nedovedit" if j is None or (j <= 0 <= s) else ("AI mai bun" if j > 0 else "AI mai slab")
    sc, sg, sa = float(C["c"].sum()), float(C["g"].sum()), float(C["a"].fillna(0).sum())
    return _celula("ai_vs_simplu", _r(sc - sg, 1), "pb", f"{_n(sc - sg, 1, True)} pb (Σ pe bare)",
                   f"compania Σ {_n(sc, 1, True)} · regula simplă «top 2 + 2 după ansamblu» (generația existentă, aceeași expunere) Σ "
                   f"{_n(sg, 1, True)} · aleator Σ {_n(sa, 1, True)} pb · pe zi {_n(m, 1, True)} "
                   f"[{_n(j, 1, True)}; {_n(s, 1, True)}] pe {iv.get('zile')} zile · {len(C)} bare · {verdict}",
                   _ms(C["ts"].iloc[0]), _ms(C["ts"].iloc[-1]), _ms(C["evaluat_la"].max()),
                   "comp_cicluri (net pe bară, pb din capital)", semn=sc - sg)


# ---------------------------------------------------------------- experimentele pe cohorte (coordonatorii de birou)
def _pereche(con) -> pd.DataFrame:
    """Deciziile complete ale celor două versiuni pe aceeași bară și același birou (h = 6)."""
    return pd.read_sql_query(
        "SELECT a.ts, a.desk, a.net_pb AS ai, b.net_pb AS simplu, a.decizie AS d_ai, b.decizie AS d_simplu "
        "FROM acad_decizii a JOIN acad_decizii b ON a.ts=b.ts AND a.desk=b.desk AND a.h=b.h "
        "WHERE a.model=? AND b.model=? AND a.h=6 AND a.desk!='-' AND a.stare='complete' AND b.stare='complete' "
        "AND a.net_pb IS NOT NULL AND b.net_pb IS NOT NULL ORDER BY a.ts", con, params=(MODEL_AI, MODEL_SIMPLU))


def _e1(con, T) -> dict:
    if "acad_experimente" not in T:
        return {}
    v = _unu(con, "SELECT rezultat FROM acad_experimente WHERE id='E1-cost-sau-selectie'")
    try:
        return json.loads(v) if v else {}
    except Exception:                                    # noqa: BLE001
        return {}


def _cohorte(con, acum) -> list:
    T = _tabele(con)
    if "acad_decizii" not in T:
        m = "deciziile coordonatorilor (`acad_decizii`) nu există încă"
        return [_lipsa(k, m, "acad_decizii") for k, _ in INTREBARI]
    P = _pereche(con)
    out = []
    if P.empty:
        out.append(_lipsa("cat_avem", "nicio decizie pereche maturizată încă", "acad_decizii"))
    else:
        sa, ss = float(P["ai"].sum()), float(P["simplu"].sum())
        out.append(_celula("cat_avem", _r(sa, 1), "pb", f"{_n(sa, 1, True)} pb (Σ, {MODEL_AI})",
                           f"regula simplă {MODEL_SIMPLU} Σ {_n(ss, 1, True)} pb · cash 0 · {len(P)} decizii pereche, "
                           f"{P['desk'].nunique()} birouri · pb din capitalul virtual al biroului, umbră",
                           _ms(P["ts"].iloc[0]), _ms(P["ts"].iloc[-1]), _ms(P["ts"].iloc[-1] + 7 * ORA),
                           "acad_decizii (stare complete, h 6)", semn=sa))
    # riscul acum: pozițiile coord-g1 nematurizate (T + 7 h > acum), aprobate de CRO
    V = pd.read_sql_query("SELECT ts, desk, pozitii FROM acad_decizii WHERE model=? AND h=6 AND desk!='-' AND ts+?>? "
                          "AND decizie!='CASH'", con, params=(MODEL_AI, 7 * ORA, int(acum)))
    npoz, w, birouri = 0, 0.0, set()
    for ts, dk, pj in V.itertuples(index=False):
        try:
            poz = json.loads(pj or "[]")
        except Exception:                                # noqa: BLE001
            poz = []
        for p in poz:
            if _f(p.get("w_cro"), 0.0) > 0:
                npoz += 1
                w += _f(p.get("w_cro"), 0.0)
                birouri.add(dk)
    ultima = _ms(_unu(con, "SELECT MAX(ts) FROM acad_decizii WHERE model=?", (MODEL_AI,)))
    out.append(_celula("ce_risc", npoz, "poziții", f"{npoz} poziții deschise ({MODEL_AI})",
                       f"Σ pondere CRO {_n(w, 2)} din capitalul birourilor · {len(birouri)} birouri · ultimele 7 h de decizii",
                       _ms(acum - 7 * ORA), ultima, ultima, "acad_decizii (pozitii.w_cro, nematurizate)", semn=-w))
    if P.empty:
        out.append(_lipsa("ai_vs_simplu", "nicio decizie pereche maturizată încă", "acad_decizii"))
    else:
        iv = _interval_zile(P["ai"] - P["simplu"], P["ts"])
        m, j, s = iv.get("medie"), iv.get("jos"), iv.get("sus")
        verdict = "nedovedit" if j is None or (j <= 0 <= s) else ("AI mai bun" if j > 0 else "AI mai slab")
        disc = int((P["d_ai"] != P["d_simplu"]).sum())
        e1 = ((_e1(con, T).get("modele") or {}).get(MODEL_AI) or {}).get("traiectorie") or {}
        extra = (f" · E1 (Σ w × net): {MODEL_AI} {_n(e1.get('model_pb'), 1, True)} pb, regula cost/funding {_n(e1.get('cost_funding_pb'), 1, True)}, "
                 f"percentila față de aleator {_n(e1.get('percentila'), 0)}") if e1 else ""
        out.append(_celula("ai_vs_simplu", _r(float((P["ai"] - P["simplu"]).sum()), 1), "pb",
                           f"{_n(float((P['ai'] - P['simplu']).sum()), 1, True)} pb (Σ pereche)",
                           f"pe zi {_n(m, 1, True)} [{_n(j, 1, True)}; {_n(s, 1, True)}] pb/decizie pe "
                           f"{iv.get('zile')} zile · {disc} decizii diferite din {len(P)} · {verdict}{extra}",
                           _ms(P["ts"].iloc[0]), _ms(P["ts"].iloc[-1]), _ms(P["ts"].iloc[-1] + 7 * ORA),
                           "acad_decizii (aceeași bară și birou) + acad_experimente E1", semn=float((P["ai"] - P["simplu"]).sum())))
    e = _e1(con, T)
    mg = (e.get("modele") or {}).get(MODEL_AI) or {}
    ms_ = (e.get("modele") or {}).get(MODEL_SIMPLU) or {}
    cg = ((mg.get("pe_componente") or {}).get("cost") or {}).get("model")
    if cg is None:
        out.append(_lipsa("cost_executie", "E1 n-are încă poziții maturizate pentru " + MODEL_AI, "acad_experimente"))
    else:
        cs = ((ms_.get("pe_componente") or {}).get("cost") or {}).get("model")
        fg = ((mg.get("pe_componente") or {}).get("funding") or {}).get("model")
        out.append(_celula("cost_executie", _r(cg, 1), "pb/poz.", f"{_n(cg, 1, True)} pb pe poziție",
                           f"spread la intrare + ieșire, alunecare, comisioane · {mg.get('pozitii')} poziții · regula simplă "
                           f"{_n(cs, 1, True)} pb/poz. · funding separat {_n(fg, 1, True)}",
                           mg.get("de_la"), mg.get("pana_la"), _ms(e.get("acum")), "acad_experimente E1 (pe componente, mijloc)",
                           semn=cg))
    return out


# ---------------------------------------------------------------- limitele efective, workerul, controlul
def limite(con, setari: dict) -> list:
    s = setari or {}
    T = _tabele(con)
    out = []
    for k, et in (("risc_pe_tranzactie_pct", "risc pe tranzacție, %"), ("stop_zilnic_pct", "stop zilnic, %"),
                  ("stop_total_pct", "stop total, %"), ("levier_global", "levier global, ×"), ("max_pozitii", "poziții maxime")):
        v = s.get(k)
        nota = "scos pe demo (≥ 100%)" if k.startswith("stop") and _f(v, 0.0) >= 100 else ""
        out.append({"cont": "primar", "limita": et, "valoare": v, "sursa": "setările proprietarului (date/setari.json, doar citite)",
                    "moment": "acum", "nota": nota})
    from .company import risk_control
    ef = risk_control.limite_efective(s)
    ver = risk_control.versiune_limite(ef)
    ult = None
    if "comp_risc" in T:
        r = con.execute("SELECT limite, scris_la, stop_zilnic_pct, stop_total_pct FROM comp_risc ORDER BY ts DESC LIMIT 1").fetchone()
        ult = {"versiune": r[0], "scris_la": _ms(r[1]), "stop_zilnic_pct": r[2], "stop_total_pct": r[3]} if r else None
    for k in ("stop_zilnic_pct", "stop_total_pct"):
        out.append({"cont": "firma", "limita": k.replace("_pct", ", %").replace("_", " "), "valoare": ef[k],
                    "sursa": "CRO: certificat (3% / 10%) sau al proprietarului, dacă e mai strict",
                    "moment": ult["scris_la"] if ult else None,
                    "nota": (f"la ultimul verdict: {ult[k]}" if ult else "CRO n-a scris încă")})
    for k in ("pozitie", "brut", "birou", "clasa_sens", "spread_max"):
        out.append({"cont": "firma", "limita": f"plafon {k.replace('_', ' ')}", "valoare": risk_control.LIMITE[k],
                    "sursa": "risk_control.LIMITE (certificat)", "moment": ult["scris_la"] if ult else None, "nota": ""})
    out.append({"cont": "firma", "limita": "versiunea setului", "valoare": ver,
                "sursa": "risk_control.versiune_limite(limite_efective)", "moment": ult["scris_la"] if ult else None,
                "nota": ("= versiunea scrisă la ultimul verdict" if ult and ult["versiune"] == ver
                         else (f"≠ versiunea scrisă la ultimul verdict ({ult['versiune']})" if ult else "CRO n-a scris încă"))})
    return out


def worker(con, acum: int) -> dict:
    """Workerul academiei (birourile, coordonatorii): `acad_puls`, doar citit."""
    if "acad_puls" not in _tabele(con):
        return {"exista": False, "stare": "lipsă", "motiv": "tabelul `acad_puls` nu există"}
    d = dict(con.execute("SELECT cheie, valoare FROM acad_puls").fetchall())
    t = dict(con.execute("SELECT cheie, scris_la FROM acad_puls").fetchall())
    try:
        p = json.loads(d.get("puls") or "{}")
    except Exception:                                    # noqa: BLE001
        p = {}
    up = _ms(p.get("ultimul_pas"))
    varsta = None if up is None else round((acum - up) / 60000, 1)
    st = "lipsă" if up is None else ("merge" if varsta <= 15 else ("întârziat" if varsta <= 90 else "oprit"))
    er_ts = _ms(t.get("eroare"))
    return {"exista": True, "stare": st, "ultimul_pas": up, "varsta_min": varsta, "ultimul_pas_complet": _ms(p.get("ultimul_pas_complet")),
            "durata_ms": p.get("durata_ms"), "ultima_bara": _ms(p.get("ultima_bara")), "urmatoarea_bara": _ms(p.get("urmatoarea_bara")),
            "versiune": p.get("versiune"), "rezervare": d.get("rezervare"),
            "eroare": ({"mesaj": str(d.get("eroare"))[:160], "ts": er_ts} if d.get("eroare") and er_ts and acum - er_ts <= ZI else None)}


def control(con, mod: str, conturi: list, acum: int) -> dict:
    """DB = API: cifrele-cheie ale primei vederi, renumărate direct în SQL pe alt drum decât funcțiile de mai sus."""
    C = {c["cheie"]: {x["intrebare"]: x for x in c["celule"]} for c in conturi}
    T = _tabele(con)
    rez = []

    def ver(nume, db, api, tol=0.01):
        ok = db is not None and api is not None and abs(float(db) - float(api)) <= tol
        rez.append({"cifra": nume, "db": _r(db, 4) if db is not None else None, "api": api, "ok": bool(ok)})

    if "equity" in T and not C["primar"]["cat_avem"]["lipsa"]:
        ver("primar · capitalul", _f(_unu(con, "SELECT equity FROM equity WHERE mode=? ORDER BY ts DESC LIMIT 1", (mod,))),
            C["primar"]["cat_avem"]["valoare"])
    if "jurnal_contabil" in T and not C["primar"]["cost_executie"]["lipsa"]:
        com = _f(_unu(con, "SELECT SUM(suma_usd) FROM jurnal_contabil WHERE mod=? AND tip LIKE '%comision%'", (mod,)), 0.0)
        spr = _f(_unu(con, "SELECT SUM(cost_usd) FROM executii WHERE mod=?", (mod,)), 0.0) if "executii" in T else 0.0
        ver("primar · costul execuției", com - spr, C["primar"]["cost_executie"]["valoare"])
    if "comp_registru" in T and not C["firma"]["cat_avem"]["lipsa"]:
        from .company import finance
        ver("firmă · equity", finance.CAPITAL + _f(_unu(con, "SELECT SUM(suma_usd) FROM comp_registru WHERE ts_realizare<=?",
                                                        (acum,)), 0.0), C["firma"]["cat_avem"]["valoare"])
        ver("firmă · costul execuției", _f(_unu(con, "SELECT SUM(suma_usd) FROM comp_registru WHERE tip IN ('comision','spread') "
                                                     "AND ts_realizare<=?", (acum,)), 0.0), C["firma"]["cost_executie"]["valoare"])
    if "comp_risc" in T and not C["firma"]["ce_risc"]["lipsa"]:
        ver("firmă · pierderea totală", _f(_unu(con, "SELECT pierdere_totala_pct FROM comp_risc WHERE ts=(SELECT MAX(ts) FROM comp_risc)")),
            C["firma"]["ce_risc"]["valoare"])
    if "comp_cicluri" in T and not C["firma"]["ai_vs_simplu"]["lipsa"]:
        ver("firmă · compania − regula simplă", _f(_unu(con, "SELECT SUM(net_companie_pb - net_generatie_pb) FROM comp_cicluri "
                                                             "WHERE net_companie_pb IS NOT NULL AND net_generatie_pb IS NOT NULL")),
            C["firma"]["ai_vs_simplu"]["valoare"], 0.05)
    if "acad_decizii" in T and not C["cohorte"]["cat_avem"]["lipsa"]:
        q = ("SELECT SUM(x.net_pb) FROM acad_decizii x WHERE x.model=? AND x.h=6 AND x.desk!='-' AND x.stare='complete' AND "
             "x.net_pb IS NOT NULL AND EXISTS (SELECT 1 FROM acad_decizii y WHERE y.model=? AND y.ts=x.ts AND y.desk=x.desk "
             "AND y.h=6 AND y.stare='complete' AND y.net_pb IS NOT NULL)")
        a = _f(_unu(con, q, (MODEL_AI, MODEL_SIMPLU)))
        b = _f(_unu(con, q, (MODEL_SIMPLU, MODEL_AI)))
        ver(f"cohorte · Σ {MODEL_AI}", a, C["cohorte"]["cat_avem"]["valoare"], 0.05)
        if not C["cohorte"]["ai_vs_simplu"]["lipsa"] and a is not None and b is not None:
            ver(f"cohorte · {MODEL_AI} − {MODEL_SIMPLU}", a - b, C["cohorte"]["ai_vs_simplu"]["valoare"], 0.05)
    return {"verificari": rez, "ok": sum(1 for r in rez if r["ok"]), "total": len(rez)}


def vedere(db, mod: str = "simulare", ceo: dict | None = None, generatii: dict | None = None, setari: dict | None = None,
           acum_ms: int | None = None) -> dict:
    """Prima vedere: 3 conturi × 4 întrebări, limitele efective, workerul și controlul DB = API.
    `ceo`: ieșirea `radar_ceo.pagina` (capital, costuri, risc, expunere); `generatii`: ultima `radar_generatii.raport`
    calculată de panou (sau None); `setari`: numai câmpurile din CAMPURI_LIMITE."""
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    if not Path(db).exists():
        return {"exista": False, "as_of": acum}
    setari = {k: (setari or {}).get(k) for k in CAMPURI_LIMITE}
    ceo = dict(ceo or {})
    ceo["setari"] = setari
    con = _con(db)
    try:
        conturi = [
            {"cheie": "primar", "nume": "Contul primar", "mod": mod, "natura": "motorul; bani virtuali, prețuri Kraken reale",
             "celule": _primar(con, mod, ceo, generatii, acum)},
            {"cheie": "firma", "nume": "Contul virtual al firmei", "mod": "umbră", "natura": "companie-v1: birouri → CIO → CRO; "
             "10.000 USD virtuali, fără ordine", "celule": _firma(con, acum)},
            {"cheie": "cohorte", "nume": "Experimente pe cohorte", "mod": "umbră",
             "natura": f"coordonatorii de birou: {MODEL_AI} (învățat) față de {MODEL_SIMPLU} (regula simplă), aceleași decizii",
             "celule": _cohorte(con, acum)}]
        out = {"exista": True, "as_of": acum, "mod": mod, "conturi": conturi, "limite": limite(con, setari),
               "worker": worker(con, acum), "control": control(con, mod, conturi, acum)}
    finally:
        con.close()
    cel = [x for c in conturi for x in c["celule"]]
    out["acoperire"] = {"celule": len(cel), "cu_valoare": sum(1 for x in cel if not x["lipsa"]),
                        "lipsa": sum(1 for x in cel if x["lipsa"]),
                        "cu_provenienta": sum(1 for x in cel if x["lipsa"] or (x["ts"] and x["perioada"]["de_la"] and x["sursa"]))}
    return out
