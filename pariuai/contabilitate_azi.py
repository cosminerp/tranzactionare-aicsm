"""[CONT] S7 (mandatul 06 §5) — fișa cardului „Azi”: la ce se referă suma, din ce e făcută și ce se poate reconstitui.

Cardul „Azi” de pe prima pagină (`index.html`, `renderState`) afișează capital − `inceput_zi`, iar procentul e
(capital − inceput_zi) / inceput_zi. Nimic din pagină nu spunea:
  - ce CONT e (contul principal al motorului; NU firma virtuală `pm_*`, NU contul companiei, NU umbrele m11);
  - ce ZI e: ziua UTC a motorului (RiskGuard fixează referința la prima verificare de risc după 00:00 UTC = 02:00 / 03:00
    ora României), în timp ce secțiunea „Astăzi” de dedesubt (mandatul 13, `raport_astazi`) folosește ziua calendaristică
    Europe/Bucharest (de la 00:00 ora României). Două sume „de azi” pe aceeași pagină, cu începuturi diferite;
  - NUMITORUL procentului (referința zilei, nu capitalul inițial și nici maximul);
  - suma observată într-un moment trecut (ex. „cei 47 USD” din mandatul 06) — se poate reconstitui doar dacă există
    instantaneul.

`fisa()`        contul, modul, instantaneul (capitalul acum), ziua și referința (suma, ora fixării, sursa), numărătorul și
                numitorul procentului, descompunerea cerută de §5 (realizat, comisioane, finanțare, acoperiri, variația
                pozițiilor deschise, diferența de reconciliat — din puntea N2 `istoric._punte`) și legătura cu „Astăzi”
                (aceeași clipă): card − „Azi (calendar)” = capitalul la 00:00 ora României − referința, explicat pe
                fereastra dintre cele două începuturi de zi (registru + variația evaluării).
`reconstituie()` cardul la un moment trecut `la`: numai cu fotografia referinței zilei (`reper_zi`, N2) ȘI un instantaneu
                de capital (`equity`, la minut) în cele `MAX_GOL_S` secunde dinaintea momentului; altfel „insuficient”,
                cu motivul, fără nicio estimare. Cu suma observată, spune dacă coincide și când a fost cardul la acea sumă.

Numai citire (conexiune `mode=ro`); nu schimbă referința, limitele, pozițiile sau deciziile; influență zero pe ordine."""
from __future__ import annotations

import json
import time
from contextlib import closing
from datetime import datetime, timedelta, timezone

VERSIUNE = "azi-1"
ZI = 86_400_000
H = 3_600_000
MAX_GOL_S = 120                 # instantaneul de capital trebuie să fie din cele 2 minute dinaintea momentului
TOL_OBSERVAT_USD = 0.50         # „cardul a fost la suma observată” (afișajul are cenți, dar suma se mișcă în minut)
CATEGORII = {                   # tipurile din `jurnal_contabil` -> rândurile cerute de mandatul 06 §5
    "pnl_realizat": "realizat",
    "comision_intrare": "comisioane", "comision_iesire": "comisioane",
    "finantare": "finantare",
    "acoperire_pnl": "acoperiri", "acoperire_comision": "acoperiri", "acoperire_finantare": "acoperiri",
    "capital_initial": "fluxuri_externe", "resetare": "fluxuri_externe",
}
NUME = {"realizat": "P&L realizat (la prețul de execuție)", "comisioane": "Comisioane (intrare + ieșire)",
        "finantare": "Finanțare (funding)", "acoperiri": "Acoperiri BTC (P&L + comision + finanțare)",
        "fluxuri_externe": "Fluxuri externe și resetări", "alte": "Alte înregistrări",
        "variatia_pozitiilor_deschise": "Variația evaluării pozițiilor deschise (și a acoperirii)",
        "diferenta_de_reconciliat": "Diferența de reconciliat"}
CONT = {"id": "principal", "nume": "contul principal al motorului (cel din cardurile de sus)",
        "nu_include": ["firma virtuală (`pm_*`, `/api/firma`)", "contul companiei (CFO, `comp_registru`)",
                       "conturile pereche și umbrele m11", "pozițiile de studiu ale laboratorului"]}


# ---------------- ora României fără tzdata (pe Windows `zoneinfo` cere pachetul tzdata) ----------------
def _ultima_duminica(an: int, luna: int) -> datetime:
    d = datetime(an, luna + 1, 1, tzinfo=timezone.utc) - timedelta(days=1) if luna < 12 else datetime(an, 12, 31, tzinfo=timezone.utc)
    return d - timedelta(days=(d.weekday() + 1) % 7)


def decalaj_ro_ms(t_ms: int) -> int:
    """Europe/Bucharest: UTC+3 între ultima duminică din martie 01:00 UTC și ultima duminică din octombrie 01:00 UTC
    (regula UE), altfel UTC+2."""
    t = datetime.fromtimestamp(t_ms / 1000, timezone.utc)
    vara0 = _ultima_duminica(t.year, 3).replace(hour=1)
    vara1 = _ultima_duminica(t.year, 10).replace(hour=1)
    return 3 * H if vara0 <= t < vara1 else 2 * H


def miezul_noptii_ro(t_ms: int) -> int:
    """Clipa (ms UTC) în care a început ziua calendaristică a României care conține `t_ms`."""
    t_ms = int(t_ms)
    d = decalaj_ro_ms(t_ms)
    loc = t_ms + d
    m = loc - loc % ZI - d
    d2 = decalaj_ro_ms(m)                         # schimbarea orei e la 03:00 / 04:00 local, deci nu la miezul nopții
    return loc - loc % ZI - d2 if d2 != d else m


def _ora_ro(t_ms) -> str | None:
    if t_ms is None:
        return None
    t = int(t_ms)
    return datetime.fromtimestamp((t + decalaj_ro_ms(t)) / 1000, timezone.utc).strftime("%d.%m %H:%M:%S")


# ---------------- citiri ----------------
def _ro(path):
    from .istoric import _ro as ro
    return ro(path)


def _are(db, tabel) -> bool:
    return db.execute("SELECT 1 FROM sqlite_master WHERE name=?", (tabel,)).fetchone() is not None


def _equity_la(db, mod, t_ms):
    """Ultimul instantaneu de capital ≤ t (`equity`: ts în SECUNDE, la minut) -> (ts_ms, capital) sau None."""
    if not _are(db, "equity"):
        return None
    r = db.execute("SELECT ts, equity FROM equity WHERE mode=? AND ts<=? ORDER BY ts DESC LIMIT 1", (mod, int(t_ms) // 1000)).fetchone()
    return (int(r[0]) * 1000, float(r[1])) if r and r[1] is not None else None


def _categorii(rows) -> dict:
    out = {}
    for tip, suma in rows:
        c = CATEGORII.get(tip, "alte")
        out[c] = out.get(c, 0.0) + float(suma or 0.0)
    return out


def _jurnal_fereastra(db, mod, de_la_excl, pana_la_incl) -> dict:
    if not _are(db, "jurnal_contabil"):
        return {}
    return _categorii(db.execute("SELECT tip, SUM(suma_usd) FROM jurnal_contabil WHERE mod=? AND ts>? AND ts<=? GROUP BY tip",
                                 (mod, int(de_la_excl), int(pana_la_incl))).fetchall())


def _numerar_la(db, mod, t_ms) -> float | None:
    """Numerarul brokerului după registru la clipa t = Σ jurnal_contabil cu ts ≤ t (include capitalul inițial)."""
    if not _are(db, "jurnal_contabil"):
        return None
    r = db.execute("SELECT SUM(suma_usd), COUNT(*) FROM jurnal_contabil WHERE mod=? AND ts<=?", (mod, int(t_ms))).fetchone()
    return float(r[0]) if r and r[1] else None


def _reper_zi(db, mod, zi, pana_la_ms=None) -> dict | None:
    """Ultima fotografie a referinței zilei `zi` (N2) făcută până la `pana_la_ms`."""
    if not _are(db, "reper_zi"):
        return None
    q, p = "SELECT zi, ts, capital, numerar, evaluare_pozitii, evaluare_acoperiri, jurnal_id_max, pozitii, motiv FROM reper_zi WHERE mod=? AND zi=?", [mod, zi]
    if pana_la_ms is not None:
        q += " AND ts<=?"
        p.append(int(pana_la_ms))
    r = db.execute(q + " ORDER BY ts DESC, id DESC LIMIT 1", p).fetchone()
    if r is None:
        return None
    return {"zi": r[0], "ts": int(r[1]), "capital": float(r[2]), "numerar": None if r[3] is None else float(r[3]),
            "evaluare_pozitii": float(r[4] or 0.0), "evaluare_acoperiri": float(r[5] or 0.0),
            "jurnal_id_max": None if r[6] is None else int(r[6]), "pozitii": json.loads(r[7] or "[]"), "motiv": r[8]}


def _r(x, n=2):
    return None if x is None else round(float(x), n)


# ---------------- legătura cu „Astăzi” (mandatul 13) ----------------
def fata_de_astazi(db, mod, acum, cap, ref, t_ref, numerar_ref=None) -> dict:
    """Cardul (ziua UTC, de la referință) față de „Azi (calendar)” din „Astăzi” (de la 00:00 ora României), în ACEEAȘI clipă:
    card − calendar = A(00:00 RO) − referința. Explicat pe fereastra dintre cele două începuturi de zi:
    registrul din fereastră + variația evaluării pozițiilor (evaluarea = capital − numerar, la fiecare capăt)."""
    L = miezul_noptii_ro(acum)
    eL = _equity_la(db, mod, L)
    out = {"inceput_calendar_ms": L, "inceput_calendar_ro": _ora_ro(L), "inceput_card_ms": t_ref, "inceput_card_ro": _ora_ro(t_ref)}
    if cap is None or ref is None or t_ref is None:
        return {**out, "disponibil": False, "motiv": "capitalul de acum sau referința zilei lipsesc"}
    if eL is None:
        return {**out, "disponibil": False, "motiv": "niciun instantaneu de capital la începutul zilei calendaristice"}
    tL, AL = eL
    card = cap - ref
    cal = cap - AL
    dif = card - cal                                    # = AL − ref
    a, b = (L, t_ref) if L <= t_ref else (t_ref, L)
    jur = _jurnal_fereastra(db, mod, a, b)
    nL = _numerar_la(db, mod, L)
    nR = numerar_ref if numerar_ref is not None else _numerar_la(db, mod, t_ref)
    ev_L = None if nL is None else AL - nL
    ev_R = None if nR is None else ref - nR
    # mișcarea din fereastră (de la capătul ei de jos la cel de sus) = Σ registru + Δ evaluare
    if L <= t_ref:      # fereastra 00:00 RO → referință: e în „Astăzi”, nu în card; card − calendar = −mișcarea
        semn, sens = -1.0, "fereastra de la 00:00 ora României până la referința motorului e în „Astăzi (calendar)”, nu în card"
        d_ev = None if ev_L is None or ev_R is None else ev_R - ev_L
    else:               # între 00:00 RO și referința zilei UTC următoare: cardul ține încă ziua UTC trecută
        semn, sens = 1.0, "fereastra de la referința motorului până la 00:00 ora României e în card, nu în „Astăzi (calendar)”"
        d_ev = None if ev_L is None or ev_R is None else ev_L - ev_R
    misc = sum(jur.values()) + (d_ev or 0.0)
    rest = dif - semn * misc if d_ev is not None else None
    return {**out, "disponibil": True, "card_usd": _r(card), "azi_calendar_usd": _r(cal),
            "capital_la_inceput_calendar_usd": _r(AL), "instantaneu_la_inceput_calendar_ms": tL,
            "diferenta_card_minus_calendar_usd": _r(dif), "fereastra": {"de_la_ms": a, "pana_la_ms": b, "de_la_ro": _ora_ro(a),
            "pana_la_ro": _ora_ro(b), "durata_min": round((b - a) / 60000, 1), "sens": sens},
            "explicatie_usd": {**{k: _r(v) for k, v in sorted(jur.items())}, "variatia_pozitiilor_deschise": _r(d_ev),
                               "miscarea_ferestrei": _r(misc), "rest": _r(rest)},
            "formula": "card − „Azi (calendar)” = capitalul la 00:00 ora României − referința zilei UTC"}


def _raport_astazi(db, acum, cap, mod) -> dict | None:
    """Ce arată acum secțiunea „Astăzi” (raportul arhivat orar) și de ce diferă de card: fereastra dintre începuturi
    + mișcarea capitalului de la ora raportului până acum."""
    try:
        if not _are(db, "rap_astazi"):
            return None
        r = db.execute("SELECT ts, json FROM rap_astazi ORDER BY ts DESC LIMIT 1").fetchone()
        if r is None:
            return None
        d = json.loads(r[1])
        z = ((d.get("ferestre") or {}).get("zi_calendaristica") or {}).get("reconciliere") or {}
        A = (z.get("capital") or {}).get("A_instantanee_motor") or {}
        B = (z.get("capital") or {}).get("B_registru_plus_evaluare") or {}
        as_of = int(d.get("as_of") or r[0])
        e = _equity_la(db, mod, as_of)
        return {"as_of": as_of, "as_of_ro": _ora_ro(as_of), "de_la_ms": z.get("de_la"), "A_motor_usd": A.get("diferenta"),
                "B_registru_usd": B.get("diferenta"), "aceeasi_zi_calendaristica": z.get("de_la") == miezul_noptii_ro(acum),
                "miscarea_de_la_raport_usd": _r(cap - e[1]) if (e and cap is not None) else None}
    except Exception:                                    # noqa: BLE001
        return None


# ---------------- fișa cardului ----------------
def fisa(path, mod, inst: dict | None, acum_ms: int | None = None, setari: dict | None = None) -> dict:
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    zi0 = acum - acum % ZI
    setari = setari or {}
    out = {"versiune": VERSIUNE, "as_of": acum, "as_of_ro": _ora_ro(acum),
           "cont": {**CONT, "mod": mod, "broker": "simulare (PaperBroker, numerar + evaluarea pozițiilor la prețurile motorului)"
                    if mod == "simulare" else "bursa (soldul raportat de Kraken)"}}
    if not inst or inst.get("capital") is None:
        return {**out, "disponibil": False, "motiv": "motorul nu a dat capitalul de acum"}
    cap, ref = float(inst["capital"]), inst.get("reper_zi")
    with closing(_ro(path)) as db:
        from .istoric import _punte
        P = _punte(db, mod, "azi", acum, zi0, inst, _are(db, "jurnal_contabil")) or {}
        t_ref = P.get("reper_la") if P.get("disponibil") else None
        foto = _reper_zi(db, mod, inst.get("zi"), acum) if inst.get("zi") else None
        if foto is not None and (ref is None or abs(foto["capital"] - float(ref)) > 0.006):
            foto = None
        out["instantaneu"] = {"ts": acum, "ts_ro": _ora_ro(acum), "capital_usd": _r(cap),
                              "sursa": "motorul acum: numerarul brokerului + evaluarea pozițiilor și a acoperirii la prețurile live "
                                       "(aceeași formulă ca `/api/stare`, care reîmprospătează cardul la 3 s)",
                              "pozitii_deschise": len(inst.get("pozitii") or {}), "acoperiri": len(inst.get("acoperiri") or {})}
        if ref is None:
            return {**out, "disponibil": False, "motiv": "motorul nu a fixat încă referința zilei"}
        ref = float(ref)
        card = cap - ref
        stop = setari.get("stop_zilnic_pct")
        out["zi"] = {"definitie": "ziua UTC a motorului: RiskGuard fixează referința la prima verificare de risc după 00:00 UTC",
                     "zi_utc": inst.get("zi"), "de_la_ms": zi0, "de_la_ro": _ora_ro(zi0),
                     "motorul_a_trecut_la_ziua_noua": inst.get("zi") == time.strftime("%Y-%m-%d", time.gmtime(acum / 1000))}
        out["referinta"] = {"usd": _r(ref), "la_ms": t_ref, "la_ro": _ora_ro(t_ref), "sursa": P.get("reper_sursa"),
                            "fotografie": foto is not None, "numerar_usd": _r(foto["numerar"]) if foto else _r(P.get("numerar_la_reper_usd")),
                            "evaluare_pozitii_usd": _r(foto["evaluare_pozitii"]) if foto else None,
                            "evaluare_acoperiri_usd": _r(foto["evaluare_acoperiri"]) if foto else None}
        out["procent"] = {"numarator_usd": _r(card), "numitor_usd": _r(ref), "valoare_pct": _r(100.0 * card / ref, 3) if ref else None,
                          "formula": "(capitalul acum − referința zilei) / referința zilei × 100",
                          "numitorul_este": "referința zilei (capitalul în clipa fixării ei), nu capitalul inițial de "
                                            f"{float(setari.get('capital_simulare') or 10000):,.0f} USD și nici maximul atins"}
        if stop is not None:
            out["prag_pauza"] = {"usd": _r(ref * (1 - float(stop) / 100)), "stop_zilnic_pct": float(stop),
                                 "nota": "textul de sub card: „pauză automată sub …” = referința × (1 − stopul zilnic); limita e a lui Cosmin"}
        out["card_usd"] = _r(card)
        if P.get("disponibil"):
            comp = {}
            for t in P.get("tipuri") or []:
                c = CATEGORII.get(t["tip"], "alte")
                comp[c] = comp.get(c, 0.0) + float(t["suma_usd"] or 0.0)
            ci = sum(float(t["suma_usd"] or 0) for t in P.get("tipuri") or [] if t["tip"] == "comision_intrare")
            ce = sum(float(t["suma_usd"] or 0) for t in P.get("tipuri") or [] if t["tip"] == "comision_iesire")
            dv, na = P.get("variatie_evaluare_usd"), P.get("neatribuit_usd")
            desc = {k: _r(comp.get(k, 0.0)) for k in ("realizat", "comisioane", "finantare", "acoperiri", "fluxuri_externe", "alte")}
            desc.update({"comision_intrare": _r(ci), "comision_iesire": _r(ce), "variatia_pozitiilor_deschise": _r(dv),
                         "diferenta_de_reconciliat": _r(na)})
            suma = sum(comp.values()) + (dv or 0.0) + (na or 0.0)
            out["descompunere"] = {**desc, "control": {"suma_randurilor_usd": _r(suma), "card_usd": _r(card),
                                   "abatere_usd": _r(suma - card, 6)}, "nume": NUME,
                                   "reconciliat_la_cent": bool(P.get("reconciliat_la_cent")), "date_complete": bool(P.get("date_complete")),
                                   "note": P.get("note") or []}
        out["fata_de_astazi"] = fata_de_astazi(db, mod, acum, cap, ref, t_ref,
                                               numerar_ref=foto["numerar"] if foto else P.get("numerar_la_reper_usd"))
        ra = _raport_astazi(db, acum, cap, mod)
        if ra is not None:
            fa = out["fata_de_astazi"]
            if ra.get("A_motor_usd") is not None and ra.get("aceeasi_zi_calendaristica"):
                ra["card_minus_raport_usd"] = _r(card - float(ra["A_motor_usd"]))
                if fa.get("disponibil") and ra.get("miscarea_de_la_raport_usd") is not None:
                    ra["explicat_usd"] = _r(float(fa["diferenta_card_minus_calendar_usd"]) + float(ra["miscarea_de_la_raport_usd"]))
            out["raport_astazi_afisat"] = ra
        out["disponibil"] = True
        return out


# ---------------- reconstituirea unei sume observate ----------------
def reconstituie(path, mod, la_ms: int, observat_usd: float | None = None, acum_ms: int | None = None) -> dict:
    """Cardul „Azi” la momentul `la`: capitalul (instantaneul ≤ la, din cele MAX_GOL_S s) − referința fotografiată a zilei
    UTC. Fără fotografie sau fără instantaneu: „insuficient”, cu motivul; NU se estimează."""
    la = int(la_ms)
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    zi = time.strftime("%Y-%m-%d", time.gmtime(la / 1000))
    out = {"versiune": VERSIUNE, "la_ms": la, "la_ro": _ora_ro(la), "zi_utc": zi, "mod": mod, "cont": CONT["id"],
           "observat_usd": observat_usd, "max_gol_s": MAX_GOL_S}
    if la > acum:
        return {**out, "suficient": False, "motiv": "momentul e în viitor"}
    with closing(_ro(path)) as db:
        foto = _reper_zi(db, mod, zi, la)
        if foto is None:
            prima = db.execute("SELECT MIN(zi) FROM reper_zi WHERE mod=?", (mod,)).fetchone()[0] if _are(db, "reper_zi") else None
            return {**out, "suficient": False,
                    "motiv": f"referința zilei {zi} nu a fost fotografiată (fotografiile `reper_zi` încep cu ziua {prima or '—'}); "
                             "suma referinței de atunci nu e în registre, deci cardul nu se poate reconstitui la cent",
                    "lipseste": ["reper_zi"]}
        e = _equity_la(db, mod, la)
        gol = None if e is None else (la - e[0]) / 1000
        if e is None or gol > MAX_GOL_S or e[0] < foto["ts"] - foto["ts"] % 60000:
            cel = None if e is None else {"ts": e[0], "ts_ro": _ora_ro(e[0]), "gol_s": round(gol, 1)}
            return {**out, "suficient": False, "referinta": {"usd": _r(foto["capital"]), "la_ro": _ora_ro(foto["ts"])},
                    "motiv": f"niciun instantaneu de capital în cele {MAX_GOL_S} s dinaintea momentului, după referința zilei",
                    "cel_mai_apropiat": cel, "lipseste": ["equity"]}
        A = e[1]
        card = A - foto["capital"]
        rows = []
        if _are(db, "jurnal_contabil"):
            q = "SELECT tip, SUM(suma_usd) FROM jurnal_contabil WHERE mod=? AND ts<=?"
            p = [mod, la]
            if foto["jurnal_id_max"] is not None:
                q += " AND id>?"
                p.append(foto["jurnal_id_max"])
            else:
                q += " AND ts>?"
                p.append(foto["ts"])
            rows = db.execute(q + " GROUP BY tip", p).fetchall()
        comp = _categorii(rows)
        ev_ref = foto["evaluare_pozitii"] + foto["evaluare_acoperiri"]
        num_t = None if foto["numerar"] is None else foto["numerar"] + sum(comp.values())
        d_ev = None if num_t is None else (A - num_t) - ev_ref
        dif = None if d_ev is None else card - sum(comp.values()) - d_ev
        ctrl = None
        if foto["jurnal_id_max"] is not None and foto["numerar"] is not None and _are(db, "jurnal_contabil"):
            s = db.execute("SELECT SUM(suma_usd) FROM jurnal_contabil WHERE mod=? AND id<=?", (mod, foto["jurnal_id_max"])).fetchone()[0]
            ctrl = {"numerar_registru_la_reper_usd": _r(s), "numerar_fotografie_usd": _r(foto["numerar"]),
                    "abatere_usd": _r((s or 0.0) - foto["numerar"], 6)}
        out.update({"suficient": True, "card_usd": _r(card), "pct": _r(100.0 * card / foto["capital"], 3) if foto["capital"] else None,
                    "instantaneu": {"ts": e[0], "ts_ro": _ora_ro(e[0]), "capital_usd": _r(A), "gol_s": round(gol, 1),
                                    "sursa": "tabelul `equity` (un rând pe minut, capitalul motorului la prețurile live)"},
                    "referinta": {"usd": _r(foto["capital"]), "la_ms": foto["ts"], "la_ro": _ora_ro(foto["ts"]),
                                  "sursa": "fotografia motorului în clipa fixării referinței (`reper_zi`)"},
                    "descompunere": {**{k: _r(comp.get(k, 0.0)) for k in ("realizat", "comisioane", "finantare", "acoperiri",
                                                                            "fluxuri_externe", "alte")},
                                     "variatia_pozitiilor_deschise": _r(d_ev), "diferenta_de_reconciliat": _r(dif)},
                    "control_registru_la_reper": ctrl,
                    "fata_de_astazi": fata_de_astazi(db, mod, la, A, foto["capital"], foto["ts"], numerar_ref=foto["numerar"]),
                    "precizie": "la minut: cardul se reîmprospătează la 3 s, instantaneul păstrat e primul din minut"})
        if observat_usd is not None:
            ob = float(observat_usd)
            out["fata_de_observat"] = {"abatere_usd": _r(card - ob), "coincide": abs(card - ob) <= TOL_OBSERVAT_USD,
                                       "toleranta_usd": TOL_OBSERVAT_USD}
            sf = min(acum, (la - la % ZI) + ZI) // 1000
            m = db.execute("SELECT ts, equity FROM equity WHERE mode=? AND ts>=? AND ts<? ORDER BY ts",
                           (mod, (foto["ts"] - foto["ts"] % 60000) // 1000, sf)).fetchall()
            hit = [(int(t) * 1000, float(v) - foto["capital"]) for t, v in m if abs(float(v) - foto["capital"] - ob) <= TOL_OBSERVAT_USD]
            out["momente_la_suma_observata"] = {"n": len(hit), "primul_ro": _ora_ro(hit[0][0]) if hit else None,
                                                "ultimul_ro": _ora_ro(hit[-1][0]) if hit else None,
                                                "cel_mai_apropiat_de_moment_ro": _ora_ro(min(hit, key=lambda h: abs(h[0] - la))[0]) if hit else None}
        return out


def din_motor(engine, la: int | None = None, observat: float | None = None) -> dict:
    """Pentru `/api/azi`: fișa cardului acum sau, cu `la`, reconstituirea la momentul acela."""
    mod = engine.broker.mode
    path = engine.store.path
    if la is not None:
        return reconstituie(path, mod, int(la), observat)
    from .istoric import instantaneu
    return fisa(path, mod, instantaneu(engine), setari=getattr(engine, "s", {}) or {})
