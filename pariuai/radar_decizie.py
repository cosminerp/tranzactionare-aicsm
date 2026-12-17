"""[RADAR] N1 (d) (mandatul 03 §1): în fișa poziției, decizia motorului legată de `predictions` și
`lab_scenarii_decizie` ale barei, printr-un ID stabil.

ID-ul deciziei: D-<T>-<simbol> (T = bara deciziei, ms UTC). Aceeași cheie (ts, symbol) e cheia primară a fotografiei
`lab_scenarii_decizie`, cheia rândurilor din `predictions` (o voce = un rând cu id propriu, prima copie = cea pe care
s-a decis), a scenariilor `lab_scenarii` (ts, symbol, h) și a rândului `ciclu_cauze` (ts_bara, symbol) al ciclului
care a deschis poziția.

Bara T, în ordinea dovezilor:
  1. ciclul de decizie care a deschis poziția (`cicluri` + `ciclu_cauze`, cauza „deschis…”, creat cu cel mult
     10 minute înainte de intrare): T = ts_bara al ciclului (mandatul 11 §1; registrul se păstrează 14 zile);
  2. altfel, ultima bară cu ansamblul scris în `predictions` pentru piață, cu ts ≤ intrare − 1 bară (cel mult 3 bare
     înapoi): regula din brain.explica_tranzactii și radar_tranzactii (rândul barei X se scrie după închiderea ei);
  3. altfel, convenția K0 din experiment_scenarii: T = ora intrării − 1 bară.
Fără informații din viitor: ce a anticipat motorul vine din rândurile scrise la bară (prima copie); ce s-a observat la
termen (predictions.realized, lab_scenarii) se arată separat și numai când există (scris după termen).
`control_db`: pe toate pozițiile modului, aceleași legături refăcute într-o singură interogare SQL (alt drum) și
comparate cu ce dă fișa (DB = API). Numai citire (SQLite mode=ro); nu schimbă nicio decizie, mărime, poziție sau setare."""
from __future__ import annotations

import json
import math
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path

H = 3_600_000
ZI = 86_400_000
VERSIUNE = "radar-decizie-1"
INAINTE_MS = 10 * 60_000          # ciclul care a deschis: creat cu cel mult 10 minute înainte de intrare
DUPA_MS = 5_000                   # toleranța ceasului (ciclul se creează înaintea deschiderii, în același proces)
BARE_INAPOI = 3                   # regula (2): cel mult 3 bare înainte de „intrare − 1 bară”
TOL_CICLU = 6e-5                  # valorile din `ciclu_cauze` sunt rotunjite la 4 zecimale
TOL_MOTIV = 0.0051                # numerele din motiv au 2 zecimale
TOL_EGAL = 1e-9
RETINERE_PRED_ZILE = 60           # engine: predicțiile mai vechi de 60 de zile se șterg (fotografia rămâne)
VOCI_FOTO = ("trend", "revenire", "relatii", "stiri", "maestri", "ml", "istoric")
INVATARE = "[învățare]"
RE_VOCE = re.compile(r"\b(trend|revenire|relatii|stiri|maestri|ml|kronos|istoric) ([+-]?\d+(?:\.\d+)?)")
RE_SEMNAL = re.compile(r"semnal AI ([+-]?\d+(?:\.\d+)?)")
NUME = {"trend": "Trend", "revenire": "Revenire", "relatii": "Relații", "stiri": "Știri", "maestri": "Maeștri",
        "ml": "Model complet", "kronos": "Kronos", "istoric": "15 ani", "ansamblu": "AI (ansamblu)",
        "ansamblu_rang": "Rangul AI (umbră)", "ansamblu_context": "AI pe context (umbră)", "ansamblu_simplu": "AI simplu (umbră)"}
REGULA = ("bara T = ts_bara al ciclului care a deschis poziția (cicluri / ciclu_cauze, cauza „deschis…”, creat cu ≤ 10 min "
          "înainte de intrare); fără ciclu: ultima bară cu ansamblul în predictions ≤ intrare − 1 bară (≤ 3 bare înapoi); "
          "altfel ora intrării − 1 bară (convenția K0). ID = D-<T>-<simbol> = cheia (ts, symbol) din predictions, "
          "lab_scenarii_decizie, lab_scenarii și ciclu_cauze")


def _ro(path):
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"baza nu există: {p}")
    con = sqlite3.connect(p.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("BEGIN")                                  # o singură fotografie a bazei pentru toate citirile
    return con


def _are(con, tabel) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (tabel,)).fetchone() is not None


def _f(x, n=None):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(v):
        return None
    return round(v, n) if n is not None else v


def _sens(side) -> int:
    return 1 if str(side or "").strip().lower() in ("long", "1", "buy") else -1


def _ora(ms) -> str:
    """Ora unui marcaj (ms), lizibilă: „11.12 13:00 UTC” (cu secunde când nu e fix pe minut)."""
    if ms is None:
        return "—"
    fmt = "%d.%m %H:%M" if int(ms) % 60_000 == 0 else "%d.%m %H:%M:%S"
    return time.strftime(fmt, time.gmtime(int(ms) / 1000.0)) + " UTC"


def bara_conventie(entry_ts) -> int:
    return (int(entry_ts) // H) * H - H


def id_decizie(T, simbol) -> str | None:
    return None if T is None or not simbol else f"D-{int(T)}-{simbol}"


def _ciclu(con, sym, entry_ts):
    """Ciclul care a deschis poziția: cel mai recent ciclu creat în [intrare − 10 min, intrare + 5 s] în care piața are
    cauza „deschis” sau „deschis (învățare)”. None = registrul nu are ciclul (înainte de mandatul 11 sau > 14 zile)."""
    if not (_are(con, "cicluri") and _are(con, "ciclu_cauze")):
        return None
    e = int(entry_ts)
    for c in con.execute("SELECT ciclu_id, ts_bara, scris_la, cale FROM cicluri WHERE scris_la >= ? AND scris_la <= ? "
                         "AND ts_bara IS NOT NULL ORDER BY scris_la DESC", (e - INAINTE_MS, e + DUPA_MS)).fetchall():
        cc = con.execute("SELECT cauza, alte, valori, ts_bara FROM ciclu_cauze WHERE ciclu_id = ? AND symbol = ?",
                         (c["ciclu_id"], sym)).fetchone()
        if cc is not None and str(cc["cauza"] or "").startswith("deschis") and c["ts_bara"] is not None:
            try:
                val = json.loads(cc["valori"] or "{}")
            except ValueError:
                val = {}
            try:
                alte = json.loads(cc["alte"] or "[]")
            except ValueError:
                alte = []
            prim = con.execute("SELECT MIN(scris_la) FROM cicluri WHERE ts_bara = ? AND cale = 'bara'", (c["ts_bara"],)).fetchone()[0]
            k = con.execute("SELECT COUNT(*) FROM cicluri WHERE ts_bara = ? AND scris_la <= ?", (c["ts_bara"], c["scris_la"])).fetchone()[0]
            return {"ciclu_id": c["ciclu_id"], "ts_bara": c["ts_bara"], "scris_la": c["scris_la"], "cale": c["cale"],
                    "cauza": cc["cauza"], "alte": alte, "valori": val, "al_catelea": int(k),
                    "primul_al_barei": bool(c["cale"] == "bara" and prim is not None and int(prim) == int(c["scris_la"])),
                    "intarziere_s": round((e - int(c["scris_la"])) / 1000.0, 1)}
    return None


def _bara_din_predictii(con, sym, entry_ts):
    if not _are(con, "predictions"):
        return None
    hi = int(entry_ts) - H
    r = con.execute("SELECT MAX(ts) FROM predictions WHERE evaluated IN (0, 1, 2) AND symbol = ? AND voice = 'ansamblu' "
                    "AND ts <= ? AND ts >= ?", (sym, hi, hi - BARE_INAPOI * H)).fetchone()
    return int(r[0]) if r and r[0] is not None else None


def _predictii(con, T, sym):
    if not _are(con, "predictions"):
        return None, 0
    rows = con.execute("SELECT id, voice, horizon, signal, expected, price, realized, evaluated FROM predictions "
                       "WHERE evaluated IN (0, 1, 2) AND ts = ? AND symbol = ? ORDER BY id", (int(T), sym)).fetchall()
    if not rows:
        return None, 0
    vazute, out, dubluri = set(), [], 0
    for r in rows:
        if r["voice"] in vazute:                         # prima copie = cea pe care s-a decis (brain.log_predictions)
            dubluri += 1
            continue
        vazute.add(r["voice"])
        out.append({"id": int(r["id"]), "voce": r["voice"], "nume": NUME.get(r["voice"], r["voice"]), "orizont": r["horizon"],
                    "semnal": _f(r["signal"]), "asteptat": _f(r["expected"]), "pret": _f(r["price"]),
                    "realizat": _f(r["realized"]) if int(r["evaluated"] or 0) == 1 else None,
                    "evaluat": int(r["evaluated"] or 0)})
    return out, dubluri


def _fotografie(con, T, sym):
    if not _are(con, "lab_scenarii_decizie"):
        return None
    r = con.execute("SELECT * FROM lab_scenarii_decizie WHERE ts = ? AND symbol = ?", (int(T), sym)).fetchone()
    if r is None:
        return None
    r = dict(r)
    return {"mid0": _f(r.get("mid0")), "ansamblu": _f(r.get("ansamblu")), "rang": _f(r.get("rang")), "retea": _f(r.get("retea")),
            "voci": {v: _f(r.get(v)) for v in VOCI_FOTO},
            "exec_latura": None if r.get("exec_latura") is None else int(r["exec_latura"]),
            "exec_invatare": None if r.get("exec_invatare") is None else int(r["exec_invatare"])}


def _scenarii(con, T, sym, sens):
    if not _are(con, "lab_scenarii"):
        return []
    out = []
    for r in con.execute("SELECT h, sp0, sp1, fund_pb, brut_pb, net_long_pb, net_short_pb FROM lab_scenarii "
                         "WHERE ts = ? AND symbol = ? ORDER BY h", (int(T), sym)).fetchall():
        nl, ns = _f(r["net_long_pb"]), _f(r["net_short_pb"])
        out.append({"h": int(r["h"]), "brut_pb": _f(r["brut_pb"], 1), "sp0": _f(r["sp0"]), "sp1": _f(r["sp1"]), "fund_pb": _f(r["fund_pb"], 2),
                    "net_latura_pb": _f(nl if sens > 0 else ns, 1), "net_opus_pb": _f(ns if sens > 0 else nl, 1)})
    return out


def _motiv(why):
    w = str(why or "")
    m = RE_SEMNAL.search(w)
    return (float(m.group(1)) if m else None), {k: float(x) for k, x in RE_VOCE.findall(w)}


def _alta_mai_devreme(con, t, T, sym):
    """Altă tranzacție pe aceeași piață deschisă mai devreme în ora de execuție a barei T (fotografia ține numai prima)."""
    r = con.execute("SELECT id FROM trades WHERE symbol = ? AND entry_ts >= ? AND entry_ts < ? AND (entry_ts < ? OR "
                    "(entry_ts = ? AND id < ?)) ORDER BY entry_ts, id LIMIT 1",
                    (sym, int(T) + H, int(T) + 2 * H, int(t["entry_ts"]), int(t["entry_ts"]), int(t["id"]))).fetchone()
    return int(r[0]) if r else None


def leaga(con, t: dict, acum: int) -> dict:
    """Legătura unei poziții (rând `trades`) cu decizia barei. Funcția folosită de fișă și de partea „API” a controlului."""
    sym, e = t["symbol"], int(t["entry_ts"])
    sens = _sens(t["side"])
    inv = str(t.get("why") or "").startswith(INVATARE)
    conv = bara_conventie(e)
    cy = _ciclu(con, sym, e)
    if cy is not None and cy.get("ts_bara") is not None:
        T, sursa = int(cy["ts_bara"]), "ciclu"
    else:
        bp = _bara_din_predictii(con, sym, e)
        T, sursa = (bp, "predicții") if bp is not None else (conv, "convenție")
    pred, dubluri = _predictii(con, T, sym)
    foto = _fotografie(con, T, sym)
    scen = _scenarii(con, T, sym, sens)
    ans = next((p for p in (pred or []) if p["voce"] == "ansamblu"), None)
    pmap = {p["voce"]: p for p in (pred or [])}
    # ---- de ce lipsește o legătură (necunoscut ≠ zero) ----
    lipsa = {}
    if pred is None:
        if T < acum - RETINERE_PRED_ZILE * ZI:
            lipsa["predictii"] = f"predicțiile se păstrează {RETINERE_PRED_ZILE} de zile; bara e mai veche"
        else:
            lipsa["predictii"] = "nicio predicție scrisă pentru piață la bara T"
    if foto is None:
        if not _are(con, "lab_scenarii_decizie"):
            lipsa["fotografie"] = "tabelul lab_scenarii_decizie lipsește"
        else:
            m0 = con.execute("SELECT MIN(ts) FROM lab_scenarii_decizie").fetchone()[0]
            lipsa["fotografie"] = (f"fotografia deciziei începe la bara {_ora(m0)}" if m0 is not None and T < int(m0)
                                   else "nicio fotografie a pieței la bara T (piață fără cotație Kraken în 72 h sau încă nescrisă)")
    if cy is None:
        if not _are(con, "cicluri"):
            lipsa["ciclu"] = "registrul ciclurilor lipsește"
        else:
            m0 = con.execute("SELECT MIN(scris_la) FROM cicluri").fetchone()[0]
            lipsa["ciclu"] = (f"registrul ciclurilor începe la {_ora(m0)} (mandatul 11, păstrat 14 zile)" if m0 is None or e < int(m0)
                              else "niciun ciclu cu piața „deschis” în cele 10 minute dinaintea intrării")
    # ---- verificările ----
    ver = []

    def v(cheie, nume, ok, detaliu):
        ver.append({"cheie": cheie, "nume": nume, "ok": ok, "detaliu": detaliu})

    v("fara_viitor", "decizia e anterioară intrării (bara T închisă înainte de intrare)", T + H <= e + DUPA_MS,
      f"bara {_ora(T)} închisă la {_ora(T + H)}; intrarea la {_ora(e)}")
    if cy is not None:
        v("bara", "bara ciclului = convenția (ora intrării − 1 bară)", int(cy["ts_bara"]) == conv,
          f"ciclul: bara {_ora(cy['ts_bara'])}; convenția: bara {_ora(conv)}")
    else:
        v("bara", "bara ciclului = convenția (ora intrării − 1 bară)", None, lipsa.get("ciclu"))
    if foto is not None and pred is not None:
        dif = []
        for col, voce in [("ansamblu", "ansamblu"), ("rang", "ansamblu_rang")] + [(x, x) for x in VOCI_FOTO]:
            a = foto["ansamblu"] if col == "ansamblu" else (foto["rang"] if col == "rang" else foto["voci"].get(col))
            b = (pmap.get(voce) or {}).get("semnal")
            if (a is None) != (b is None) or (a is not None and abs(a - b) > TOL_EGAL):
                dif.append(f"{voce}: fotografie {a}, predicții {b}")
        v("fotografie_predictii", "fotografia barei = prima copie din predictions (ansamblu, rang, 7 voci)", not dif,
          "; ".join(dif) if dif else "9/9 valori identice")
    else:
        v("fotografie_predictii", "fotografia barei = prima copie din predictions (ansamblu, rang, 7 voci)", None,
          lipsa.get("fotografie") or lipsa.get("predictii"))
    if foto is not None and foto["exec_latura"] is not None:
        ok = foto["exec_latura"] == sens and int(foto["exec_invatare"] or 0) == int(inv)
        det = f"fotografie: latura {foto['exec_latura']:+d}, învățare {foto['exec_invatare']}; poziția: {sens:+d}, {int(inv)}"
        alta = None if ok else _alta_mai_devreme(con, t, T, sym)
        if alta is not None:
            ok, det = None, det + f" — fotografia ține prima tranzacție a orei (#{alta})"
        v("executie", "execuția scrisă în fotografie = poziția", ok, det)
    else:
        v("executie", "execuția scrisă în fotografie = poziția", None,
          lipsa.get("fotografie") or "execuția barei încă necunoscută (ora ei nu s-a încheiat)")
    if cy is not None and ans is not None and _f(cy["valori"].get("semnal")) is not None:
        d = abs(float(cy["valori"]["semnal"]) - ans["semnal"])
        if cy["primul_al_barei"]:
            v("semnal_ciclu", "semnalul din ciclu = ansamblul scris la bară", d <= TOL_CICLU,
              f"ciclu {cy['valori']['semnal']}, predicții {round(ans['semnal'], 4)} (primul ciclu al barei)")
        else:
            v("semnal_ciclu", "semnalul din ciclu = ansamblul scris la bară", True if d <= TOL_CICLU else None,
              f"ciclu {cy['valori']['semnal']}, predicții {round(ans['semnal'], 4)}; ciclul {cy['al_catelea']} al barei ({cy['cale']}): "
              "semnalul se recalculează în cursul orei, prima copie rămâne cea scrisă la închidere")
    else:
        v("semnal_ciclu", "semnalul din ciclu = ansamblul scris la bară", None, lipsa.get("ciclu") or lipsa.get("predictii"))
    sm, vm = _motiv(t.get("why"))
    if pred is not None and (sm is not None or vm):
        dif = []
        if sm is not None and ans is not None and abs(sm - ans["semnal"]) > TOL_MOTIV:
            dif.append(f"semnal AI: motiv {sm:+.2f}, predicții {ans['semnal']:+.4f}")
        for k, x in vm.items():
            b = (pmap.get(k) or {}).get("semnal")
            if b is None or abs(x - b) > TOL_MOTIV:
                dif.append(f"{k}: motiv {x:+.2f}, predicții {'—' if b is None else f'{b:+.4f}'}")
        n = (1 if sm is not None else 0) + len(vm)
        if dif and cy is not None and not cy["primul_al_barei"]:
            v("motiv", "numerele din motiv = predicțiile barei", None,
              f"{n - len(dif)}/{n} egale; {'; '.join(dif)} — motivul e scris în ciclul {cy['al_catelea']} al barei, după recalculare")
        else:
            v("motiv", "numerele din motiv = predicțiile barei", not dif, f"{n - len(dif)}/{n} egale" + (f"; {'; '.join(dif)}" if dif else ""))
    else:
        v("motiv", "numerele din motiv = predicțiile barei", None, lipsa.get("predictii") or "motivul nu conține numere")
    # ---- ce a anticipat motorul la T și ce s-a observat la termen ----
    termen = {"orizont_bare": (ans or {}).get("orizont"),
              "semnal_ai": (ans or {}).get("semnal"),
              "anticipat_pb": _f((ans or {}).get("asteptat") * 1e4, 1) if (ans or {}).get("asteptat") is not None else None,
              "realizat_pb": _f(ans["realizat"] * 1e4, 1) if ans and ans.get("realizat") is not None else None,
              "realizat_pe_latura_pb": _f(sens * ans["realizat"] * 1e4, 1) if ans and ans.get("realizat") is not None else None,
              "sens_ai_eq_latura": (None if not ans or not ans.get("semnal") else bool((ans["semnal"] > 0) == (sens > 0))),
              "tranzactie_pb": None, "tranzactie_usd": _f(t.get("pnl"), 2) if t.get("exit_ts") else None}
    if t.get("exit_ts") and _f(t.get("entry")) and _f(t.get("exit")) is not None:
        termen["tranzactie_pb"] = _f(sens * (float(t["exit"]) / float(t["entry"]) - 1.0) * 1e4, 1)
        termen["tranzactie_ore"] = _f((int(t["exit_ts"]) - e) / H, 2)
    return {"id_decizie": id_decizie(T, sym), "bara": T, "bara_sursa": sursa, "bara_conventie": conv, "sens": sens, "invatare": inv,
            "ciclu": cy, "predictii": pred, "predictii_dubluri": dubluri, "fotografie": foto, "scenarii": scen, "lipsa": lipsa,
            "termen": termen, "verificari": ver,
            "legat": {"predictii": pred is not None and ans is not None, "fotografie": foto is not None, "ciclu": cy is not None}}


def fisa(path, mod: str, tid: int, acum_ms: int | None = None) -> dict:
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    t0 = time.perf_counter()
    with closing(_ro(path)) as con:
        if not _are(con, "trades"):
            return {"versiune": VERSIUNE, "as_of": acum, "eroare": "tabelul trades lipsește"}
        t = con.execute("SELECT id, symbol, side, entry_ts, entry, exit_ts, exit, pnl, why, mode FROM trades WHERE id = ? AND mode = ?",
                        (int(tid), mod)).fetchone()
        if t is None:
            return {"versiune": VERSIUNE, "as_of": acum, "eroare": "poziția nu există pe modul activ"}
        t = dict(t)
        if t["entry_ts"] is None:
            return {"versiune": VERSIUNE, "as_of": acum, "eroare": "poziția nu are ora intrării"}
        out = leaga(con, t, acum)
    n_ok = sum(1 for x in out["verificari"] if x["ok"] is True)
    n_def = sum(1 for x in out["verificari"] if x["ok"] is False)
    out.update({"versiune": VERSIUNE, "as_of": acum, "mod": mod, "trade_id": int(t["id"]), "simbol": t["symbol"],
                "latura": "LONG" if out["sens"] > 0 else "SHORT", "intrare_ts": int(t["entry_ts"]), "iesire_ts": t["exit_ts"],
                "regula": REGULA, "verificari_ok": n_ok, "verificari_abateri": n_def,
                "verificari_judecate": n_ok + n_def, "durata_s": round(time.perf_counter() - t0, 3),
                "nota": "Numai citire. Anticipat = rândurile scrise la bara T (prima copie); observat la termen = predictions.realized "
                        "(log închidere T + orizont / închidere T) și lab_scenarii (pe mijlocul cotației, după comision, alunecare, "
                        "spread și funding). Influența pe ordine: zero."})
    return out


# ------------------------------------------------------------------------------------------------ controlul DB = API
SQL_CONTROL = """
WITH t0 AS (
  SELECT id, symbol, entry_ts AS e, CASE WHEN lower(side) IN ('long', '1', 'buy') THEN 1 ELSE -1 END AS sens,
         CASE WHEN why LIKE '[învățare]%' THEN 1 ELSE 0 END AS inv,
         (CAST(entry_ts AS INTEGER) / 3600000) * 3600000 - 3600000 AS conv
  FROM trades WHERE mode = :mod AND entry_ts IS NOT NULL),
t1 AS MATERIALIZED (
  SELECT t0.*,
    (SELECT c.ts_bara FROM cicluri c JOIN ciclu_cauze cc ON cc.ciclu_id = c.ciclu_id AND cc.symbol = t0.symbol
      WHERE c.scris_la >= t0.e - :inainte AND c.scris_la <= t0.e + :dupa AND c.ts_bara IS NOT NULL AND cc.cauza LIKE 'deschis%'
      ORDER BY c.scris_la DESC LIMIT 1) AS t_ciclu,
    (SELECT MAX(p.ts) FROM predictions p WHERE p.evaluated IN (0, 1, 2) AND p.symbol = t0.symbol AND p.voice = 'ansamblu'
      AND p.ts <= t0.e - 3600000 AND p.ts >= t0.e - 3600000 - :inapoi) AS t_pred
  FROM t0),
t2 AS MATERIALIZED (SELECT t1.*, COALESCE(t_ciclu, t_pred, conv) AS T FROM t1),
t3 AS MATERIALIZED (
  SELECT t2.*,
    (SELECT p.signal FROM predictions p WHERE p.evaluated IN (0, 1, 2) AND p.ts = t2.T AND p.symbol = t2.symbol
      AND p.voice = 'ansamblu' ORDER BY p.id LIMIT 1) AS ans,
    (SELECT p.realized FROM predictions p WHERE p.evaluated = 1 AND p.ts = t2.T AND p.symbol = t2.symbol
      AND p.voice = 'ansamblu' AND p.id = (SELECT MIN(q.id) FROM predictions q WHERE q.evaluated IN (0, 1, 2) AND q.ts = t2.T
      AND q.symbol = t2.symbol AND q.voice = 'ansamblu')) AS realizat,
    d.ansamblu AS f_ans, d.exec_latura AS f_lat, d.exec_invatare AS f_inv, (d.ts IS NOT NULL) AS are_foto,
    (SELECT s.net_long_pb FROM lab_scenarii s WHERE s.ts = t2.T AND s.symbol = t2.symbol AND s.h = 6) AS nl6,
    (SELECT s.net_short_pb FROM lab_scenarii s WHERE s.ts = t2.T AND s.symbol = t2.symbol AND s.h = 6) AS ns6
  FROM t2 LEFT JOIN lab_scenarii_decizie d ON d.ts = t2.T AND d.symbol = t2.symbol)
SELECT COUNT(*) AS n,
  SUM(t_ciclu IS NOT NULL) AS n_ciclu,
  SUM(t_ciclu IS NULL AND t_pred IS NOT NULL) AS n_bara_pred,
  SUM(ans IS NOT NULL) AS n_pred,
  SUM(are_foto) AS n_foto,
  SUM(are_foto AND ans IS NOT NULL AND f_ans IS NOT NULL AND abs(f_ans - ans) <= 1e-9) AS n_foto_eq,
  SUM(are_foto AND f_lat IS NOT NULL AND f_lat = sens AND COALESCE(f_inv, 0) = inv) AS n_exec_eq,
  SUM(t_ciclu IS NOT NULL AND t_ciclu = conv) AS n_ciclu_conv,
  SUM(nl6 IS NOT NULL) AS n_scen6,
  SUM(CASE WHEN ans IS NOT NULL THEN ans ELSE 0 END) AS suma_ans,
  SUM(CASE WHEN realizat IS NOT NULL THEN sens * realizat ELSE 0 END) AS suma_realizat_latura,
  SUM(CASE WHEN sens > 0 THEN COALESCE(nl6, 0) ELSE COALESCE(ns6, 0) END) AS suma_net6_latura,
  SUM(T + 3600000 <= e + :dupa) AS n_fara_viitor
FROM t3
"""


def _sql_control(con, mod):
    """Drumul DB: aceleași legături într-o singură interogare SQL (bara T cu COALESCE, sumele în SQL)."""
    lips = [x for x in ("trades", "predictions", "lab_scenarii_decizie", "lab_scenarii", "cicluri", "ciclu_cauze") if not _are(con, x)]
    if lips:
        return None, lips
    # Fără materializare, SQLite putea reface subinterogările pe fiecare poziție
    # la fiecare referință din agregările finale. Aceeași fotografie, aceleași sume.
    sql = SQL_CONTROL if sqlite3.sqlite_version_info >= (3, 35, 0) else SQL_CONTROL.replace("AS MATERIALIZED", "AS")
    r = con.execute(sql, {"mod": mod, "inainte": INAINTE_MS, "dupa": DUPA_MS, "inapoi": BARE_INAPOI * H}).fetchone()
    return dict(r), []


def control_db(path, mod: str, acum_ms: int | None = None) -> dict:
    """Pe TOATE pozițiile modului: legăturile date de fișă (funcția `leaga`, rând cu rând) față de aceleași legături
    refăcute pe alt drum (o interogare SQL). Numărătorile și sumele trebuie să fie egale (DB = API)."""
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    t0 = time.perf_counter()
    with closing(_ro(path)) as con:
        if not _are(con, "trades"):
            return {"versiune": VERSIUNE, "as_of": acum, "disponibil": False, "motiv": "tabelul trades lipsește"}
        rows = [dict(r) for r in con.execute("SELECT id, symbol, side, entry_ts, entry, exit_ts, exit, pnl, why FROM trades "
                                             "WHERE mode = ? AND entry_ts IS NOT NULL ORDER BY entry_ts, id", (mod,))]
        api = {"n": 0, "n_ciclu": 0, "n_bara_pred": 0, "n_pred": 0, "n_foto": 0, "n_foto_eq": 0, "n_exec_eq": 0, "n_ciclu_conv": 0,
               "n_scen6": 0, "suma_ans": 0.0, "suma_realizat_latura": 0.0, "suma_net6_latura": 0.0, "n_fara_viitor": 0}
        abateri, pe_tranz = [], []
        for t in rows:
            L = leaga(con, t, acum)
            api["n"] += 1
            api["n_ciclu"] += L["ciclu"] is not None
            api["n_bara_pred"] += L["bara_sursa"] == "predicții"
            ans = next((p for p in (L["predictii"] or []) if p["voce"] == "ansamblu"), None)
            api["n_pred"] += ans is not None
            api["n_foto"] += L["fotografie"] is not None
            if L["fotografie"] is not None and ans is not None and L["fotografie"]["ansamblu"] is not None \
                    and abs(L["fotografie"]["ansamblu"] - ans["semnal"]) <= TOL_EGAL:
                api["n_foto_eq"] += 1
            f = L["fotografie"]
            if f is not None and f["exec_latura"] is not None and f["exec_latura"] == L["sens"] and int(f["exec_invatare"] or 0) == int(L["invatare"]):
                api["n_exec_eq"] += 1
            if L["ciclu"] is not None and int(L["ciclu"]["ts_bara"]) == L["bara_conventie"]:
                api["n_ciclu_conv"] += 1
            s6 = next((s for s in L["scenarii"] if s["h"] == 6), None)
            api["n_scen6"] += s6 is not None
            if ans is not None:
                api["suma_ans"] += ans["semnal"]
                if ans.get("realizat") is not None:
                    api["suma_realizat_latura"] += L["sens"] * ans["realizat"]
            if s6 is not None:
                net = _sc_net(con, L["bara"], t["symbol"], L["sens"])
                api["suma_net6_latura"] += net or 0.0
            api["n_fara_viitor"] += int(L["bara"]) + H <= int(t["entry_ts"]) + DUPA_MS
            for x in L["verificari"]:
                if x["ok"] is False:
                    abateri.append({"trade_id": int(t["id"]), "simbol": t["symbol"], "id_decizie": L["id_decizie"], "verificare": x["cheie"],
                                    "detaliu": x["detaliu"]})
            pe_tranz.append({"trade_id": int(t["id"]), "id_decizie": L["id_decizie"], "bara_sursa": L["bara_sursa"], "legat": L["legat"],
                             "ok": sum(1 for x in L["verificari"] if x["ok"] is True),
                             "abateri": sum(1 for x in L["verificari"] if x["ok"] is False)})
        db, lips = _sql_control(con, mod)
    verif = []
    if db is None:
        verif.append({"nume": "drumul SQL", "ok": None, "db": None, "api": None, "detaliu": "tabele lipsă: " + ", ".join(lips)})
    else:
        for k, nume in [("n", "poziții ale modului"), ("n_ciclu", "legate de ciclul care le-a deschis"),
                        ("n_bara_pred", "bara din predictions (fără ciclu)"), ("n_pred", "legate de ansamblul din predictions"),
                        ("n_foto", "legate de fotografia lab_scenarii_decizie"), ("n_foto_eq", "fotografia = predicții (ansamblu)"),
                        ("n_exec_eq", "execuția din fotografie = poziția"), ("n_ciclu_conv", "bara ciclului = convenția"),
                        ("n_scen6", "cu scenariul de 6 h matur"), ("n_fara_viitor", "decizia anterioară intrării"),
                        ("suma_ans", "Σ semnal AI la bară"), ("suma_realizat_latura", "Σ realizat pe latură (log)"),
                        ("suma_net6_latura", "Σ net 6 h pe latură (pb)")]:
            a, b = api[k], db.get(k) or 0
            ok = abs(float(a) - float(b)) <= (1e-6 * max(1.0, abs(float(b))) if k.startswith("suma") else 0)
            verif.append({"cheie": k, "nume": nume, "ok": bool(ok), "api": round(a, 6) if isinstance(a, float) else a,
                          "db": round(float(b), 6) if k.startswith("suma") else int(b)})
    n_ok = sum(1 for x in verif if x["ok"] is True)
    return {"versiune": VERSIUNE, "as_of": acum, "mod": mod, "disponibil": db is not None, "n": api["n"],
            "legate": {"predictii": api["n_pred"], "fotografie": api["n_foto"], "ciclu": api["n_ciclu"]},
            "verificari": verif, "n_ok": n_ok, "n_verificari": len(verif), "ok": db is not None and n_ok == len(verif),
            "abateri_pe_pozitii": abateri, "pozitii": pe_tranz, "regula": REGULA, "durata_s": round(time.perf_counter() - t0, 3)}


def _sc_net(con, T, sym, sens):
    r = con.execute("SELECT net_long_pb, net_short_pb FROM lab_scenarii WHERE ts = ? AND symbol = ? AND h = 6", (int(T), sym)).fetchone()
    if r is None:
        return None
    return _f(r[0] if sens > 0 else r[1])
