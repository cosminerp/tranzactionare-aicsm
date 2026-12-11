"""[RADAR] S6 (MANDATUL 06 §5): fișa poziției DOMINANTE a fiecărui cont, numai din registre — de ce există și cât
riscăm pe ea, în USD. Poziția dominantă = cea cu cel mai mare noțional marcat la piață din cont (resturile de rotunjire
sub 1 USD nu sunt poziții). Pe fiecare cont, separat (nu se amestecă):

- contul primar (motorul): pozițiile brokerului virtual (aceleași câmpuri pe care le salvează contul), prețul de acum;
  traseul: recomandarea (motivul și vocile scrise la intrare) → ținta (nu există CIO: mărimea vine din formula fixă) →
  reducerea (riscul de învățare scris în motiv) → execuția (`executii`: mijloc, preț, spread, cost) → poziția.
  Riscul: PIERDEREA LA STOP CU COSTURI, cu formula brokerului (`broker.risc_la_stop`: ieșirea la stop la bid/ask cu
  alunecare, comisionul de intrare plătit și cel de ieșire), de la intrare și de la prețul de acum.
- conturile virtuale ale firmei (`company.positions`, `pm_*`: firma:candidat = coord-g1, firma:regula-simpla =
  coord-ctl-1): ideile vii ale birourilor (`pm_idei`, soarta lor în `pm_propuneri`) → ținta CIO (`pm_tinte.tinta_cio`)
  → reducerea CRO (`tinta_cro`, verdictul și motivul) → ordinele și execuțiile (`pm_ordine`, `pm_executii`) → poziția
  (`pm_pozitii`), marcată la cotația ultimei decizii (aceeași cu `pm_marcaje`). Contul firmei NU are stop pe poziție
  (iese la termenul ideii, 6 h): riscul scris e costul ieșirii de acum și scenariul unei mișcări adverse de 2σ până la
  termen (σ orar din cotațiile ultimelor 7 zile, numai de dinaintea marcajului), etichetat ca scenariu, nu ca stop.
Ponderea în noționalul brut al contului și în capital; plafonul CRO pe poziție (10% din capital, toleranța 25%).
Controlul DB = API pe alt drum: brutul refăcut = `pm_marcaje.brut`; poziția = Σ execuții; poziția înainte + execuțiile
deciziei = poziția; delta = ținta CRO − poziția − ordinele compatibile; pozițiile brokerului = tranzacțiile deschise.
Conexiune read-only: nu creează tabele, nu scrie nimic, nu schimbă nicio decizie, mărime, stop, limită sau setare.
Nu citește chei."""
from __future__ import annotations

import json
import math
import sqlite3
import time
from pathlib import Path

H = 3_600_000
ZI = 24 * H
PRAG_PRAF_USD = 1.0          # sub 1 USD noțional = rest de rotunjire (lot 1e-6), nu poziție
SIGMA_K = 2.0                # scenariul de risc al firmei: mișcare adversă de 2σ până la termen
ZILE_SIGMA = 7
FEE = 0.0005                 # broker.FEE_RATE (comision taker pe sens)
SLIP = 0.0003                # broker.SLIPPAGE (alunecare pe sens)
SPREAD_IMPLICIT = 0.0005     # broker._spread_ultim fără date
CONTURI_FIRMA = (("firma:candidat", "coord-g1", "Firma: candidatul învățat"),
                 ("firma:regula-simpla", "coord-ctl-1", "Firma: regula simplă"))


def _con(db):
    return sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True, timeout=10)


def _tabele(con) -> set:
    return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'view')")}


def _f(x, implicit=None):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return implicit
    return v if math.isfinite(v) else implicit


def _r(x, n=2):
    return None if x is None else round(float(x), n)


def _ms(v):
    v = _f(v)
    if v is None or v <= 0:
        return None
    return int(v if v > 1e11 else v * 1000)


def _scurt(sym: str) -> str:
    return str(sym or "").split("/")[0]


def _n(x, d=2) -> str:
    """Număr în formatul panoului (ro-RO): 1.234,56; „—” pentru lipsă."""
    v = _f(x)
    if v is None:
        return "—"
    return f"{v:,.{d}f}".replace(",", "\u00a0").replace(".", ",").replace("\u00a0", ".")


def _g(x) -> str:
    """6 cifre semnificative, cu virgulă zecimală (prețuri și contracte)."""
    v = _f(x)
    return "—" if v is None else format(v, ".6g").replace(".", ",")


# ------------------------------------------------------------------------------------------------ funcții pure
def pierdere_la_stop(side: int, size: float, entry: float, stop: float, spread: float, notional_intrare: float | None = None,
                     de_la: float | None = None) -> dict:
    """Pierderea dacă poziția se închide la stop, cu formula brokerului (`risc_la_stop`): ieșirea la stop la bid/ask cu
    alunecare, + comisionul de intrare (plătit) + comisionul de ieșire. `de_la` = prețul de acum: cât se mai poate pierde
    de aici până la stop (comisionul de intrare e deja plătit și nu intră). Desfăcută pe componente; Σ = total."""
    side, size, entry, stop, spread = int(side), float(size), float(entry), float(stop), float(spread)
    iesire = stop * (1 - side * (SLIP + spread / 2))
    ref = float(de_la) if de_la is not None else entry
    miscare = side * size * (ref - stop)
    executie = side * size * (stop - iesire)
    com_in = 0.0 if de_la is not None else float(notional_intrare if notional_intrare is not None else entry * size) * FEE
    com_out = iesire * size * FEE
    total = miscare + executie + com_in + com_out
    return {"total_usd": total, "miscare_usd": miscare, "spread_alunecare_usd": executie, "comision_intrare_usd": com_in,
            "comision_iesire_usd": com_out, "pret_iesire": iesire, "distanta_pb": side * (ref - stop) / ref * 1e4 if ref else None}


def scenariu_advers(q: float, mid: float, sigma_h: float | None, ore: float, k: float = SIGMA_K) -> float | None:
    """Pierderea (USD, pozitivă) la o mișcare adversă de k·σ·√ore (log), pe poziția semnată q la prețul mid."""
    if sigma_h is None or not mid or not q:
        return None
    m = k * sigma_h * math.sqrt(max(1.0, ore))
    n = abs(q) * mid
    return n * (1 - math.exp(-m)) if q > 0 else n * (math.exp(m) - 1)


def cost_iesire(q: float, bid: float, ask: float) -> dict:
    """Costul închiderii acum la cotație (vânzare la bid / cumpărare la ask) + comisionul (`positions.COMISION`)."""
    mid = (bid + ask) / 2
    px = bid if q > 0 else ask
    spr = abs(q) * abs(mid - px)
    com = abs(q) * px * FEE
    return {"spread_usd": spr, "comision_usd": com, "total_usd": spr + com}


def dominanta(randuri: list) -> dict | None:
    """Rândul cu cel mai mare noțional (ignoră resturile de rotunjire). La egalitate decide simbolul (stabil)."""
    v = [r for r in randuri if (r.get("notional_usd") or 0) >= PRAG_PRAF_USD]
    if not v:
        return None
    return sorted(v, key=lambda r: (-r["notional_usd"], r["symbol"]))[0]


# ------------------------------------------------------------------------------------------------ cotații
def _cot_la(con, sym: str, ts: int):
    """Cotația barei `ts` din `spread_istoric` (aceeași pe care a folosit-o decizia); altfel ultima de dinainte."""
    r = con.execute("SELECT bid, ask, ts FROM spread_istoric WHERE symbol=? AND ts=? AND bid>0 AND ask>=bid", (sym, int(ts))).fetchone()
    if r is None:
        r = con.execute("SELECT bid, ask, ts FROM spread_istoric WHERE symbol=? AND ts<? AND bid>0 AND ask>=bid ORDER BY ts DESC LIMIT 1",
                        (sym, int(ts))).fetchone()
    return r


def _sigma_orar(con, sym: str, pana_la: int) -> tuple:
    """σ al randamentelor log orare din mijlocul cotațiilor (`spread_istoric`), ultimele 7 zile până la marcaj inclusiv."""
    xs = [((b + a) / 2) for b, a in con.execute(
        "SELECT bid, ask FROM spread_istoric WHERE symbol=? AND ts>? AND ts<=? AND bid>0 AND ask>=bid ORDER BY ts",
        (sym, int(pana_la) - ZILE_SIGMA * ZI, int(pana_la)))]
    r = [math.log(xs[i] / xs[i - 1]) for i in range(1, len(xs)) if xs[i - 1] > 0 and xs[i] > 0]
    if len(r) < 24:
        return None, len(r)
    m = sum(r) / len(r)
    return math.sqrt(sum((x - m) ** 2 for x in r) / (len(r) - 1)), len(r)


# ------------------------------------------------------------------------------------------------ contul primar
def _spread_ultim(con, sym: str, pana_la: int) -> float:
    """Ca `broker._spread_ultim`: spreadul relativ al ultimei bare din `inregistrari`; 0,0005 fără date."""
    try:
        r = con.execute("SELECT spread FROM inregistrari WHERE symbol=? AND spread IS NOT NULL AND ts<=? ORDER BY ts DESC LIMIT 1",
                        (sym, int(pana_la))).fetchone()
        if r and r[0] is not None and 0 <= float(r[0]) < 1:
            return float(r[0])
    except sqlite3.Error:
        pass
    return SPREAD_IMPLICIT


def _pret_acum(con, sym: str, preturi: dict, pana_la: int):
    p = _f((preturi or {}).get(sym))
    if p:
        return p, "prețul motorului"
    r = con.execute("SELECT COALESCE(mark, last), ts FROM inregistrari WHERE symbol=? AND ts<=? AND COALESCE(mark, last)>0 "
                    "ORDER BY ts DESC LIMIT 1", (sym, int(pana_la))).fetchone()
    if r:
        return float(r[0]), "inregistrari (ultima bară)"
    return None, "lipsă"


def primar(con, mod: str, poz: dict | None, preturi: dict | None, acum: int, T: set) -> dict:
    cont = {"cheie": "primar", "nume": "Contul primar (motorul)", "mod": mod}
    if poz is None:
        # fără broker (citire din afara aplicației): tranzacțiile deschise din registru, cu stopul scris la intrare
        poz = {}
        if "trades" in T:
            for i, s, sd, sz, et, en, st, why in con.execute(
                    "SELECT id, symbol, side, size, entry_ts, entry, stop, why FROM trades WHERE mode=? AND exit_ts IS NULL", (mod,)):
                poz[s] = {"side": 1 if str(sd).lower() == "long" else -1, "size": sz, "entry": en, "stop": st, "entry_ts": et,
                          "why": why, "trade_id": i, "notional": _f(sz, 0) * _f(en, 0)}
        cont["sursa_pozitii"] = "trades (deschise)"
    else:
        cont["sursa_pozitii"] = "brokerul virtual (pozițiile salvate de cont)"
    rand = []
    for s, p in (poz or {}).items():
        side = 1 if str(p.get("side")) in ("1", "long", "LONG") or _f(p.get("side"), 0) > 0 else -1
        size, entry, stop = _f(p.get("size"), 0.0), _f(p.get("entry")), _f(p.get("stop"))
        px, sursa_px = _pret_acum(con, s, preturi or {}, acum)
        rand.append({"symbol": s, "side": side, "size": size, "entry": entry, "stop": stop, "px": px, "sursa_px": sursa_px, "p": p,
                     "notional_usd": abs(size) * (px if px else (entry or 0.0))})
    brut = sum(r["notional_usd"] for r in rand)
    eq = con.execute("SELECT equity, ts FROM equity WHERE mode=? ORDER BY ts DESC LIMIT 1", (mod,)).fetchone() if "equity" in T else None
    cont.update({"pozitii": len(rand), "brut_usd": _r(brut, 2), "capital_usd": _r(eq[0], 2) if eq else None, "capital_ts": _ms(eq[1]) if eq else None,
                 "alte": [{"symbol": r["symbol"], "nume": _scurt(r["symbol"]), "sens": "LONG" if r["side"] > 0 else "SHORT",
                           "notional_usd": _r(r["notional_usd"], 2), "pondere_brut_pct": _r(100 * r["notional_usd"] / brut, 1) if brut else None}
                          for r in sorted(rand, key=lambda r: -r["notional_usd"])]})
    d = dominanta(rand)
    if d is None:
        cont.update({"exista": True, "dominanta": None, "mesaj": "nicio poziție deschisă: contul e pe CASH"})
        return cont
    p, s, side = d["p"], d["symbol"], d["side"]
    spr = _spread_ultim(con, s, acum)
    risc = pierdere_la_stop(side, d["size"], d["entry"], d["stop"], spr, _f(p.get("notional"))) if d["stop"] and d["entry"] else None
    risc_acum = pierdere_la_stop(side, d["size"], d["entry"], d["stop"], spr, de_la=d["px"]) if d["stop"] and d["px"] else None
    why = str(p.get("why") or "")
    parti = [x.strip() for x in why.split("|")]
    reducere = next((x for x in parti if "risc" in x and "%" in x), "")
    ex = []
    if "executii" in T and p.get("trade_id") is not None:
        ex = [{"ts": int(t), "faza": fz, "cantitate": _f(q), "mijloc": _f(m), "pret": _f(pe), "spread_pb": _r(_f(sp, 0) * 1e4, 1),
               "cost_usd": _r(c, 4), "cost_model_usd": _r(cm, 4)}
              for t, fz, q, m, pe, sp, c, cm in con.execute(
                  "SELECT ts, faza, cantitate, mijloc, pret_executie, spread, cost_usd, cost_model_usd FROM executii "
                  "WHERE trade_id=? AND mod=? ORDER BY ts", (int(p["trade_id"]), mod))]
    pnl = side * d["size"] * (d["px"] - d["entry"]) if d["px"] and d["entry"] else None
    cap = cont["capital_usd"]
    cont.update({"exista": True, "dominanta": {
        "symbol": s, "nume": _scurt(s), "sens": "LONG" if side > 0 else "SHORT", "cantitate": _r(side * d["size"], 6),
        "pret_intrare": d["entry"], "pret_acum": d["px"], "sursa_pret": d["sursa_px"], "stop": d["stop"], "intrare_ts": _ms(p.get("entry_ts")),
        "trade_id": p.get("trade_id"), "notional_usd": _r(d["notional_usd"], 2),
        "pondere_brut_pct": _r(100 * d["notional_usd"] / brut, 1) if brut else None,
        "pondere_capital_pct": _r(100 * d["notional_usd"] / cap, 1) if cap else None,
        "pnl_nerealizat_usd": _r(pnl, 2),
        "risc": {"fel": "stop", "spread_pb": _r(spr * 1e4, 1),
                 "pierdere_la_stop_usd": _r(risc["total_usd"], 2) if risc else None,
                 "desfacere": {k: _r(v, 4) for k, v in (risc or {}).items() if k.endswith("_usd")},
                 "distanta_stop_pb": _r(risc["distanta_pb"], 1) if risc else None,
                 "de_acum_la_stop_usd": _r(risc_acum["total_usd"], 2) if risc_acum else None,
                 "risc_scris_broker_usd": _r(_f(p.get("risk_usd")), 2),
                 "nota": "pierderea la stop = mișcarea intrare → stop + spreadul și alunecarea ieșirii + comisioanele (formula broker.risc_la_stop)"},
        "traseu": [
            {"pas": "recomandare", "text": parti[0][:200] if parti else "—", "detaliu": " · ".join(parti[1:3])[:300]},
            {"pas": "țintă", "text": "nu există CIO în contul primar", "detaliu": "mărimea = bugetul de risc ÷ distanța stopului (formula fixă a motorului)"},
            {"pas": "reducere", "text": reducere or "fără reducere scrisă", "detaliu": "riscul scris în motiv la intrare (învățarea are risc redus)"},
            {"pas": "execuție", "text": (f"intrare la {_g(ex[0]['pret'])} față de mijloc {_g(ex[0]['mijloc'])}, spread {_n(ex[0]['spread_pb'], 1)} pb, cost {_n(ex[0]['cost_usd'], 4)} USD"
                                         if ex and ex[0]["pret"] and ex[0]["mijloc"] else "execuția nu e în `executii`"),
             "detaliu": f"{len(ex)} execuții"},
            {"pas": "poziție", "text": f"{'LONG' if side > 0 else 'SHORT'} {_g(d['size'])} × {_g(d['px'])} = {_n(d['notional_usd'])} USD" if d["px"] else "fără preț",
             "detaliu": f"stop {_g(d['stop'])}, intrare {_g(d['entry'])}" if d["stop"] and d["entry"] else ""}],
        "executii": ex}})
    return cont


# ------------------------------------------------------------------------------------------------ conturile firmei
def firma(con, cont: str, model: str, nume: str, acum: int) -> dict:
    from .company import positions as P
    out = {"cheie": cont, "nume": nume, "mod": "umbră", "politica": model}
    m = con.execute("SELECT ts, capital, brut, stare FROM pm_marcaje WHERE cont=? AND ts<=? ORDER BY ts DESC LIMIT 1", (cont, int(acum))).fetchone()
    if not m:
        out.update({"exista": False, "motiv": "contul virtual nu are încă niciun marcaj (`pm_marcaje`)"})
        return out
    M, capital, brut_m, stare = int(m[0]), _f(m[1]), _f(m[2]), m[3]
    # prețul de marcaj = mijlocul pe care l-a folosit decizia (`pm_tinte.pret_ref`, scris atunci). Rândul barei din
    # `spread_istoric` poate fi rescris DUPĂ decizie (cotația vie a barei înlocuită de istoricul orei încheiate): atunci
    # marcajul refăcut din el n-ar mai fi cel din `pm_marcaje`. Rescrierile se numără și se arată.
    ref = {s: _f(p) for s, p in con.execute("SELECT symbol, pret_ref FROM pm_tinte WHERE decizie_id=? AND pret_ref IS NOT NULL",
                                            (f"{cont}:{M}",))}
    rand, rescrise = [], []
    for s, q, pm in con.execute("SELECT symbol, cantitate, pret_mediu FROM pm_pozitii WHERE cont=? AND ABS(cantitate)>1e-12", (cont,)):
        c = _cot_la(con, s, M)
        mid_cot = (c[0] + c[1]) / 2 if c else None
        mid = ref.get(s) or mid_cot
        if ref.get(s) and mid_cot and abs(mid_cot - ref[s]) > 1e-9 * abs(ref[s]):
            rescrise.append({"symbol": s, "pret_decizie": ref[s], "pret_acum_in_tabel": mid_cot, "abatere_pb": _r((mid_cot - ref[s]) / ref[s] * 1e4, 1)})
        rand.append({"symbol": s, "q": float(q), "pm": float(pm), "cot": c, "mid": mid, "notional_usd": abs(q) * mid if mid else 0.0})
    brut = sum(r["notional_usd"] for r in rand)
    praf = [r for r in rand if r["notional_usd"] < PRAG_PRAF_USD]
    out.update({"exista": True, "marcaj_ts": M, "capital_usd": _r(capital, 2), "brut_usd": _r(brut, 2), "brut_marcaj_usd": _r(brut_m, 2),
                "stare_marcaj": stare, "pozitii": len(rand) - len(praf), "resturi_rotunjire": len(praf),
                "sursa_pret": "pm_tinte.pret_ref (mijlocul folosit de decizie)", "cotatii_rescrise": rescrise,
                "varsta_min": _r((acum - M) / 60000, 0),
                "alte": [{"symbol": r["symbol"], "nume": _scurt(r["symbol"]), "sens": "LONG" if r["q"] > 0 else "SHORT",
                          "notional_usd": _r(r["notional_usd"], 2), "pondere_brut_pct": _r(100 * r["notional_usd"] / brut, 1) if brut else None}
                         for r in sorted(rand, key=lambda r: -r["notional_usd"]) if r["notional_usd"] >= PRAG_PRAF_USD]})
    d = dominanta(rand)
    if d is None:
        out.update({"dominanta": None, "mesaj": "nicio poziție vie peste 1 USD: contul e pe CASH"})
        return out
    s, q, mid = d["symbol"], d["q"], d["mid"]
    did = f"{cont}:{M}"
    t = con.execute("SELECT pozitie_inainte, in_ordine, tinta_cio, tinta_cro, delta, de_executat, rest_rotunjire, pret_ref, verdict, motiv "
                    "FROM pm_tinte WHERE decizie_id=? AND symbol=?", (did, s)).fetchone()
    # ideile birourilor care alcătuiesc ținta: vii la marcaj (intrate până la M, cu termenul după M) + propunerile barei M
    idei = []
    for iid, desk, cant, t0, t1, d0 in con.execute(
            "SELECT idee_id, desk, cantitate, intrare_ts, termen_ts, decizie_id FROM pm_idei WHERE cont=? AND symbol=? AND intrare_ts<=? "
            "AND termen_ts>? ORDER BY intrare_ts", (cont, s, M, M)):
        pr = con.execute("SELECT sens, pondere, stare, motiv FROM pm_propuneri WHERE decizie_id=? AND desk=? AND symbol=?", (d0, desk, s)).fetchone()
        idei.append({"desk": desk, "intrare_ts": int(t0), "termen_ts": int(t1), "cantitate": _f(cant), "usd": _r(_f(cant, 0) * mid, 2),
                     "sens": ("LONG" if pr[0] > 0 else "SHORT") if pr else ("LONG" if cant > 0 else "SHORT"),
                     "pondere": _r(pr[1], 4) if pr else None, "soarta": pr[2] if pr else "—", "motiv": (pr[3] or "") if pr else ""})
    respinse = [{"desk": dk, "sens": "LONG" if sn > 0 else "SHORT", "pondere": _r(w, 4), "soarta": st, "motiv": mo or ""}
                for dk, sn, w, st, mo in con.execute("SELECT desk, sens, pondere, stare, motiv FROM pm_propuneri WHERE decizie_id=? AND symbol=? "
                                                     "AND stare='respinsa'", (did, s))]
    # ultima decizie care a mișcat poziția: ordinele și execuțiile ei
    ultima = con.execute("SELECT decizie_id FROM pm_tinte WHERE decizie_id LIKE ? AND symbol=? AND ABS(de_executat)>0 "
                         "ORDER BY CAST(SUBSTR(decizie_id, LENGTH(?) + 2) AS INTEGER) DESC LIMIT 1", (cont + ":%", s, cont)).fetchone()
    ordine, execs = [], []
    if ultima:
        for oid, fel, cant, exe, st, ts in con.execute("SELECT ordin_id, fel, cantitate, executat, stare, creat_ts FROM pm_ordine WHERE decizie_id=? AND symbol=?",
                                                       (ultima[0], s)):
            ordine.append({"ordin_id": oid, "fel": fel, "cantitate": _f(cant), "executat": _f(exe), "stare": st, "ts": int(ts)})
            for eid, ets, eq, epx, emid, ecom, epnl in con.execute("SELECT exec_id, ts, cantitate, pret, mijloc, comision_usd, pnl_realizat_usd FROM pm_executii "
                                                                   "WHERE ordin_id=? ORDER BY ts", (oid,)):
                execs.append({"exec_id": eid, "ts": int(ets), "cantitate": _f(eq), "pret": _f(epx), "mijloc": _f(emid), "comision_usd": _r(ecom, 4),
                              "spread_usd": _r(abs(eq) * abs(epx - emid), 4), "pnl_realizat_usd": _r(epnl, 4),
                              "spread_pb": _r(abs(epx - emid) / emid * 1e4, 1) if emid else None})
    cot = d["cot"]
    ci = cost_iesire(q, cot[0], cot[1]) if cot else None
    sig, n_sig = _sigma_orar(con, s, M)
    termen = max([i["termen_ts"] for i in idei] or [M + P.TERMEN_IDEE_H * H])
    ore = max(1.0, (termen - M) / H)
    sc = scenariu_advers(q, mid, sig, ore)
    plafon = P.LIMITE["pozitie"] * capital if capital else None
    pnl = q * (mid - d["pm"]) if mid else None
    traseu = [
        {"pas": "recomandare", "text": f"{len(idei)} {'idee vie' if len(idei) == 1 else 'idei vii'} ({', '.join(sorted({i['desk'] for i in idei})) or '—'})"
                                       + (f" · {len(respinse)} respinse la bară" if respinse else ""),
         "detaliu": " · ".join(f"{i['desk']} {i['sens']} {_n(i['usd'])} USD ({i['soarta']})" for i in idei)[:300]},
        {"pas": "țintă CIO", "text": f"{_g(t[2])} contracte = {_n(t[2] * mid)} USD" if t else "lipsă (`pm_tinte`)",
         "detaliu": "Σ ideilor vii pe instrument (ideile opuse se compensează)"},
        {"pas": "reducere CRO", "text": (f"{t[8]}: {_g(t[3])} contracte = {_n(t[3] * mid)} USD" + (f" (−{_n((abs(t[2]) - abs(t[3])) * mid)} USD)" if abs(t[2]) > abs(t[3]) + 1e-12 else "")) if t else "lipsă",
         "detaliu": (t[9] or "fără reducere") if t else ""},
        {"pas": "execuție", "text": (f"{len(execs)} {'execuție' if len(execs) == 1 else 'execuții'} la {hhmm(ultima[0])}: spread {_n(sum(e['spread_usd'] or 0 for e in execs), 4)} + comision "
                                     f"{_n(sum(e['comision_usd'] or 0 for e in execs), 4)} USD") if ultima else "nicio execuție",
         "detaliu": " · ".join(f"{o['fel']} {'+' if o['cantitate'] > 0 else ''}{_g(o['cantitate'])} ({o['stare']})" for o in ordine)[:300]},
        {"pas": "poziție", "text": f"{'LONG' if q > 0 else 'SHORT'} {_g(abs(q))} × {_g(mid)} = {_n(abs(q) * mid)} USD",
         "detaliu": f"preț mediu {_g(d['pm'])}; marcaj {hhmm(did)}"}]
    out["dominanta"] = {
        "symbol": s, "nume": _scurt(s), "sens": "LONG" if q > 0 else "SHORT", "cantitate": q, "pret_mediu": d["pm"], "pret_marcaj": mid,
        "cotatie_ts": int(cot[2]) if cot else None, "notional_usd": _r(abs(q) * mid, 2),
        "pondere_brut_pct": _r(100 * abs(q) * mid / brut, 1) if brut else None,
        "pondere_capital_pct": _r(100 * abs(q) * mid / capital, 1) if capital else None,
        "plafon_usd": _r(plafon, 2), "plafon_toleranta_usd": _r(plafon * P.TOLERANTA_PLAFON, 2) if plafon else None,
        "pnl_nerealizat_usd": _r(pnl, 2),
        "idei": idei, "respinse_la_bara": respinse,
        "tinta": ({"pozitie_inainte": t[0], "in_ordine": t[1], "tinta_cio": t[2], "tinta_cro": t[3], "delta": t[4], "de_executat": t[5],
                   "rest_rotunjire": t[6], "pret_ref": t[7], "verdict": t[8], "motiv": t[9] or "",
                   "reducere_cro_usd": _r((abs(t[2]) - abs(t[3])) * mid, 2)} if t else None),
        "ultima_miscare": ultima[0] if ultima else None, "ordine": ordine, "executii": execs,
        "risc": {"fel": "fără stop", "nota": "contul firmei nu are stop pe poziție (pozitii-1): ideea iese la termen (6 h); scenariul nu e un stop",
                 "cost_iesire_acum_usd": _r(ci["total_usd"], 4) if ci else None, "cost_iesire": {k: _r(v, 4) for k, v in (ci or {}).items()},
                 "sigma_orar_pct": _r(100 * sig, 3) if sig is not None else None, "randamente_sigma": n_sig,
                 "ore_pana_la_termen": _r(ore, 1), "termen_ts": int(termen),
                 "scenariu_2sigma_usd": _r(sc, 2), "scenariu_cu_iesire_usd": _r((sc or 0) + (ci["total_usd"] if ci else 0), 2) if sc is not None else None},
        "traseu": traseu}
    return out


def hhmm(did_or_ms) -> str:
    try:
        ms = int(str(did_or_ms).rsplit(":", 1)[-1])
    except (TypeError, ValueError):
        return "—"
    return time.strftime("%d.%m %H:%M UTC", time.gmtime(ms / 1000))


# ------------------------------------------------------------------------------------------------ controlul DB = API
def control(con, conturi: list, mod: str, poz_date: bool) -> dict:
    v = []

    def ad(cifra, db, api, tol=1e-6):
        ok = (db is None and api is None) or (db is not None and api is not None and abs(float(db) - float(api)) <= tol * max(1.0, abs(float(db))))
        v.append({"cifra": cifra, "db": None if db is None else round(float(db), 6), "api": None if api is None else round(float(api), 6), "ok": bool(ok)})

    for c in conturi:
        if not c.get("exista"):
            continue
        if c["cheie"] == "primar":
            if poz_date:
                n = con.execute("SELECT COUNT(*) FROM trades WHERE mode=? AND exit_ts IS NULL", (mod,)).fetchone()[0]
                ad("primar: poziții = tranzacții deschise", n, c["pozitii"], 0)
            D = c.get("dominanta")
            if D and D.get("trade_id") is not None:
                r = con.execute("SELECT size, entry, stop FROM trades WHERE id=?", (int(D["trade_id"]),)).fetchone()
                if r:
                    ad(f"primar {D['nume']}: mărimea = trades.size", r[0], abs(D["cantitate"]))
            continue
        cont, D = c["cheie"], c.get("dominanta")
        M = c["marcaj_ts"]
        ad(f"{cont}: brutul refăcut = pm_marcaje.brut", c["brut_marcaj_usd"], c["brut_usd"], 1e-4)
        if not D:
            continue
        s = D["symbol"]
        qx = con.execute("SELECT COALESCE(SUM(cantitate), 0) FROM pm_executii WHERE cont=? AND symbol=?", (cont, s)).fetchone()[0]
        ad(f"{cont} {D['nume']}: poziția = Σ execuții", qx, D["cantitate"])
        mx = con.execute("SELECT symbol FROM pm_pozitii p WHERE cont=? AND ABS(cantitate)>1e-12 ORDER BY ABS(cantitate) * COALESCE("
                         "(SELECT pret_ref FROM pm_tinte t WHERE t.decizie_id=? AND t.symbol=p.symbol), "
                         "(SELECT (bid + ask) / 2 FROM spread_istoric q WHERE q.symbol=p.symbol AND q.ts<=? AND bid>0 ORDER BY ts DESC LIMIT 1), 0) DESC LIMIT 1",
                         (cont, f"{cont}:{int(M)}", int(M))).fetchone()
        v.append({"cifra": f"{cont}: dominanta renumărată în SQL", "db": mx[0] if mx else None, "api": s, "ok": bool(mx and mx[0] == s)})
        t = D.get("tinta")
        if t:
            ex_m = con.execute("SELECT COALESCE(SUM(cantitate), 0) FROM pm_executii WHERE cont=? AND symbol=? AND ts=?", (cont, s, int(M))).fetchone()[0]
            ad(f"{cont} {D['nume']}: poziția înainte + execuțiile marcajului = poziția", t["pozitie_inainte"] + ex_m, D["cantitate"])
            ad(f"{cont} {D['nume']}: delta = ținta CRO − poziția − ordinele", t["tinta_cro"] - t["pozitie_inainte"] - t["in_ordine"], t["delta"])
    ok = sum(1 for x in v if x["ok"])
    return {"ok": ok, "total": len(v), "verificari": v}


# ------------------------------------------------------------------------------------------------ pagina
def fisa(db, mod: str = "simulare", poz: dict | None = None, preturi: dict | None = None, acum_ms: int | None = None) -> dict:
    """Poziția dominantă pe fiecare cont: contul primar, apoi conturile virtuale ale firmei. Numai citire."""
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    if not Path(db).exists():
        return {"exista": False, "as_of": acum, "motiv": "baza de date nu există"}
    t0 = time.time()
    con = _con(db)
    try:
        T = _tabele(con)
        conturi = [primar(con, mod, poz, preturi, acum, T)]
        if {"pm_marcaje", "pm_pozitii", "pm_tinte", "spread_istoric"} <= T:
            for cont, model, nume in CONTURI_FIRMA:
                conturi.append(firma(con, cont, model, nume, acum))
        else:
            for cont, model, nume in CONTURI_FIRMA:
                conturi.append({"cheie": cont, "nume": nume, "mod": "umbră", "politica": model, "exista": False,
                                "motiv": "contul virtual al firmei (`pm_*`) nu există încă"})
        ctl = control(con, conturi, mod, poz is not None)
    finally:
        con.close()
    return {"exista": True, "as_of": acum, "mod": mod, "conturi": conturi, "control": ctl, "durata_s": round(time.time() - t0, 3),
            "nota": "Poziția dominantă = cel mai mare noțional marcat la piață din cont. Numai citire; nu schimbă nicio mărime, stop sau limită.",
            "sursa": "broker / trades · executii · inregistrari · pm_marcaje · pm_pozitii · pm_idei · pm_propuneri · pm_tinte · pm_ordine · pm_executii · spread_istoric"}
