"""Agentul de execuție (simulator, 11.12.2026, patch-ul Electric_Wall_TAI_14 + cererea lui Cosmin).

Pentru fiecare decizie a motorului (o intrare deschisă sau un CASH dat de marja la spread dublu) și pentru ACEEAȘI cantitate
autorizată de risc, agentul ține trei alternative și le urmărește pe cotații cu timestamp ULTERIOR deciziei:

  1. imediat  — cumpărare la ask / vânzare la bid, la prima cotație de după decizie;
  2. limită   — ordin pasiv la cel mai bun bid (cumpărare) / ask (vânzare) din momentul deciziei, valabil TERMEN_MS;
  3. numerar  — nimic.

Executarea ordinului pasiv (regulă conservatoare, documentată): o atingere a prețului NU dovedește executarea (coada din fața
noastră poate să nu se fi golit). Se numără executat numai ce dovedește cartea: o cotație ulterioară în care partea opusă a
ajuns la prețul nostru (ask ≤ limita pentru cumpărare, bid ≥ limita pentru vânzare). Cu ordinul nostru în carte, acel vânzător
(cumpărător) s-ar fi potrivit cu noi, cel mult cât cantitatea afișată de el; o episodă continuă de încrucișare se numără o
singură dată (aceeași ofertă afișată în mai multe cotații nu e volum nou). Execuții parțiale = suma acestor cantități, plafonată
la cantitatea cerută; restul expiră. Dacă fluxul are numai lumânări, cotații fără cantități sau găuri > GOL_MAX_S, ordinul pasiv
e „neevaluabil” și NU intră în comparație.

Toate trei se evaluează pe cantitatea CERUTĂ la aceeași oră finală (decizia + orizontul motorului): ieșire la piață (bid pentru
long, ask pentru short) cu comisionul de ieșire; partea neexecutată a ordinului pasiv valorează 0 (ca numerarul). Așa ordinul
pasiv nu pare artificial mai bun numărând doar cazurile executate: expirările și oportunitățile ratate intră cu rezultatul lor.

Învățarea: observațiile maturizate se grupează după lichiditate (volum 24 h), spread, volatilitate (ATR) și vechimea semnalului;
pentru fiecare grupă, din observațiile ANTERIOARE: probabilitatea de executare a ordinului pasiv, rezultatul net condiționat de
executare și rezultatul necondiționat al fiecărei alternative (pb din noționalul cerut). Cu prea puține observații se urcă la o
grupă mai largă; fără niciuna, estimarea de pornire din E_net (explicată). Alegerea = alternativa cu rezultatul așteptat maxim;
sub zero = numerar. Agentul nu schimbă ordinele motorului: alegerile lui se contabilizează în conturi simulate comparabile
(imediat / limită / numerar / agent), cu aceleași cantități autorizate de limitele de risc existente."""
from __future__ import annotations

import json
import math
import time

VERSIUNE = "agent-executie-1"
FEE = 0.0005             # comisionul brokerului simulat, pe ambele laturi (conservator și pentru ordinul pasiv)
TERMEN_MS = 60 * 60_000  # ordinul pasiv expiră după o oră
GOL_MAX_S = 120          # cotații mai rare decât atât cât ordinul pasiv e activ = neevaluabil
PAS_ACTIV_S = 5          # înregistrarea cotațiilor cât ordinul pasiv e activ
PAS_URMARIRE_S = 60      # apoi, până la ora finală
MIN_OBS = 8              # observații minime într-o grupă ca estimarea ei să fie folosită
P0_PASIV = 0.30          # probabilitatea de executare de pornire (fără observații)
DUPA_MIN = (5, 30, 60)   # mișcarea prețului după executarea ordinului pasiv

SCHEMA = """
CREATE TABLE IF NOT EXISTS exec_decizii (id TEXT PRIMARY KEY, ts INTEGER, symbol TEXT, sens INTEGER, cantitate REAL, pret_ref REAL,
  bid0 REAL, ask0 REAL, e_net_pb REAL, spread_pb REAL, marja_pb REAL, motor TEXT, sursa TEXT, trade_id INTEGER, de_ce_acum TEXT,
  vol24 REAL, atr_pct REAL, varsta_min REAL, grupa TEXT, alegere TEXT, de_ce_tip TEXT, estimari TEXT, termen_ms INTEGER,
  final_ms INTEGER, stare TEXT, versiune TEXT);
CREATE INDEX IF NOT EXISTS ix_exec_dec_stare ON exec_decizii(stare);
CREATE TABLE IF NOT EXISTS exec_cotatii (symbol TEXT, ts INTEGER, bid REAL, ask REAL, bid_size REAL, ask_size REAL,
  bid_max REAL, bid_max_size REAL, ask_min REAL, ask_min_size REAL, sursa TEXT, PRIMARY KEY (symbol, ts)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS exec_pasiv (decizie_id TEXT PRIMARY KEY, pret_limita REAL, plasat_ts INTEGER, termen_ts INTEGER,
  cantitate REAL, executat REAL, ramas REAL, executii TEXT, in_incrucisare INTEGER, ultim_ts INTEGER, stare TEXT, motiv TEXT);
CREATE TABLE IF NOT EXISTS exec_rezultate (decizie_id TEXT, alternativa TEXT, evaluabil INTEGER, cantitate_ceruta REAL,
  cantitate_exec REAL, pret_mediu REAL, pret_iesire REAL, cost_estimat_usd REAL, cost_efectiv_usd REAL, rezultat_usd REAL,
  rezultat_pb REAL, miscare_dupa TEXT, motiv TEXT, PRIMARY KEY (decizie_id, alternativa)) WITHOUT ROWID;
"""
ALTERNATIVE = ("imediat", "limita", "numerar")


def migreaza(con):
    con.executescript(SCHEMA)


def _f(x, d=None):
    try:
        x = float(x)
        return x if math.isfinite(x) else d
    except (TypeError, ValueError):
        return d


# ---------------------------------------------------------------- grupele de învățare
def grupa(vol24, spread_pb, atr_pct, varsta_min) -> dict:
    v, s, a, g = _f(vol24, 0.0), _f(spread_pb, 0.0), _f(atr_pct, 0.0), _f(varsta_min, 0.0)
    a = a * 100 if a < 0.5 else a            # atr_pct vine ca fracție în motor
    return {"lichiditate": "mica" if v < 1e6 else "medie" if v < 1e7 else "mare",
            "spread": "ingust" if s < 5 else "mediu" if s < 15 else "larg",
            "volatilitate": "mica" if a < 1 else "medie" if a < 3 else "mare",
            "varsta": "proaspat" if g < 5 else "recent" if g < 30 else "vechi"}


def _cheie(gr: dict, nivel: int) -> str:
    k = ["lichiditate", "spread", "volatilitate", "varsta"][: [4, 2, 0][nivel]]
    return "|".join(f"{x}={gr[x]}" for x in k) or "toate"


def sinteza(con, pana_la: int):
    """Un rând pe grupa înscrisă la decizie, fără a materializa toate alternativele în Python.

    Se publică numai după citirea completă. Nu se păstrează conexiunea sau date pe simbol.
    Ponderea nivelurilor mai largi se calculează din sume și numărători, nu din medii.
    """
    grupe = {}
    rows = con.execute("""
        SELECT d.grupa, count(*),
            count(CASE WHEN i.evaluabil THEN i.rezultat_pb - d.e_net_pb END),
            total(CASE WHEN i.evaluabil THEN i.rezultat_pb - d.e_net_pb END),
            count(CASE WHEN i.evaluabil AND l.evaluabil THEN 1 END),
            count(CASE WHEN i.evaluabil AND l.evaluabil AND l.cantitate_exec>0 THEN 1 END),
            total(CASE WHEN i.evaluabil AND l.evaluabil AND l.cantitate_exec>0
                       THEN l.rezultat_pb*l.cantitate_ceruta/l.cantitate_exec-i.rezultat_pb END)
        FROM exec_decizii d
        LEFT JOIN exec_rezultate i ON i.decizie_id=d.id AND i.alternativa='imediat'
        LEFT JOIN exec_rezultate l ON l.decizie_id=d.id AND l.alternativa='limita'
        WHERE d.stare='maturata' AND d.final_ms<=?
          AND (i.decizie_id IS NOT NULL OR l.decizie_id IS NOT NULL OR EXISTS
              (SELECT 1 FROM exec_rezultate n WHERE n.decizie_id=d.id))
        GROUP BY d.grupa""", (int(pana_la),))
    for cheie, *valori in rows:
        # Aceeași descompunere ca _cheie(gr, nivel), de la specific la general.
        for k in (cheie, cheie.split("|volatilitate=", 1)[0], "toate"):
            total = grupe.setdefault(k, [0]*6)
            for j, v in enumerate(valori):
                total[j] += v
    return int(pana_la), grupe


def citeste_sinteza(cale):
    import sqlite3
    from contextlib import closing
    from pathlib import Path
    with closing(sqlite3.connect(Path(cale).resolve().as_uri() + "?mode=ro", uri=True, timeout=2)) as con:
        return sinteza(con, int(time.time()*1000))


def din_sinteza(rezumat, gr: dict, acum: int) -> dict:
    pana_la, grupe = rezumat
    if pana_la > acum:
        raise ValueError("Sinteza este ulterioară deciziei")
    for nivel in range(3):
        k = _cheie(gr, nivel)
        n, ni, si, nl, ne, se = grupe.get(k, (0,)*6)
        if nl >= MIN_OBS or nivel == 2:
            return {"grupa_folosita": k, "nivel": nivel,
                    "imediat": {"n": ni, "abatere_fata_de_semnal_pb": si/ni if ni else None},
                    "limita": {"n": nl, "p_executare": ne/nl if nl else None,
                               "castig_fata_de_imediat_daca_executat_pb": se/ne if ne else None},
                    "numerar": {"n": n, "medie_pb": 0.0}}


def estimari(con, gr: dict, inainte_de: int) -> dict:
    """Din observațiile maturizate ANTERIOARE momentului `inainte_de` (pb din noționalul cerut). [M15 §7] Se învață EFECTUL
    EXECUȚIEI față de semnalul de atunci, nu rezultatul mediu al pieței: abaterea execuției imediate față de E_net-ul deciziei,
    probabilitatea de executare a ordinului pasiv și câștigul lui suplimentar față de execuția imediată, condiționat de
    executare. Așa estimarea curentă (E_net) rămâne cea care decide: +100 pb și −100 pb nu mai dau aceeași alegere.
    Urcă la o grupă mai largă când grupa are sub MIN_OBS ordine pasive evaluabile."""
    rows = con.execute(
        "SELECT d.vol24, d.spread_pb, d.atr_pct, d.varsta_min, d.id, d.e_net_pb, r.alternativa, r.evaluabil, r.rezultat_pb, r.cantitate_exec, "
        "r.cantitate_ceruta FROM exec_rezultate r JOIN exec_decizii d ON d.id = r.decizie_id "
        "WHERE d.stare = 'maturata' AND d.final_ms <= ?", (int(inainte_de),)).fetchall()
    per = {}
    for r in rows:
        x = per.setdefault(r[4], {"g": grupa(*r[:4]), "e_net": r[5]})
        x[r[6]] = (r[7], r[8], r[9], r[10])
    obs = list(per.values())
    for nivel in range(3):
        k = _cheie(gr, nivel)
        sel = [x for x in obs if nivel == 2 or _cheie(x["g"], nivel) == k]
        lim = [x for x in sel if "limita" in x and x["limita"][0] and "imediat" in x and x["imediat"][0]]
        if len(lim) >= MIN_OBS or nivel == 2:
            out = {"grupa_folosita": k, "nivel": nivel}
            im = [x["imediat"][1] - (x["e_net"] or 0) for x in sel if "imediat" in x and x["imediat"][0] and x["imediat"][1] is not None
                  and x["e_net"] is not None]
            out["imediat"] = {"n": len(im), "abatere_fata_de_semnal_pb": (sum(im) / len(im)) if im else None}
            ex = [x for x in lim if (x["limita"][2] or 0) > 0]
            out["limita"] = {"n": len(lim), "p_executare": (len(ex) / len(lim)) if lim else None,
                             "castig_fata_de_imediat_daca_executat_pb": (sum(x["limita"][1] * x["limita"][3] / x["limita"][2] - x["imediat"][1]
                                                                             for x in ex) / len(ex)) if ex else None}
            out["numerar"] = {"n": len(sel), "medie_pb": 0.0}
            return out
    return {"grupa_folosita": "toate", "nivel": 2}


def alege(e_net_pb, spread_pb, est: dict) -> tuple[str, str, dict]:
    """Rezultatul așteptat pe alternativă (pb din noționalul cerut) și alegerea, cu explicația în cuvinte. Semnalul curent
    (E_net, deja după costuri, cu finanțarea modelată) e punctul de plecare; observațiile corectează execuția, nu îl înlocuiesc."""
    e_net, sp = _f(e_net_pb, 0.0), max(_f(spread_pb, 0.0), 0.0)
    im, li = est.get("imediat") or {}, est.get("limita") or {}
    if (im.get("n") or 0) >= MIN_OBS and im.get("abatere_fata_de_semnal_pb") is not None:
        ab = im["abatere_fata_de_semnal_pb"]
        e_im = e_net + ab
        sursa_im = f"E_net {e_net:+.1f} pb corectat cu abaterea execuției imediate {ab:+.1f} pb ({im['n']} observații, grupa {est['grupa_folosita']})"
    else:
        e_im, sursa_im = e_net, "E_net al motorului (după spread, comisioane și alunecare; încă fără observații proprii)"
    if (li.get("n") or 0) >= MIN_OBS and li.get("p_executare") is not None and li.get("castig_fata_de_imediat_daca_executat_pb") is not None:
        p, g = li["p_executare"], li["castig_fata_de_imediat_daca_executat_pb"]
        e_li = p * (e_im + g)
        sursa_li = (f"{p:.0%} executare × (imediat {e_im:+.1f} + câștigul execuției pasive {g:+.1f} pb), neexecutat = 0 "
                    f"({li['n']} ordine, grupa {est['grupa_folosita']})")
    else:
        # pornire: P0 executare; câștigă spreadul întreg față de imediat, minus jumătate de spread pentru selecția adversă
        e_li = P0_PASIV * (e_net + 0.5 * sp)
        sursa_li = (f"estimare de pornire: {P0_PASIV:.0%} șanse de executare × (E_net + ½ spread câștigat după selecția adversă); "
                    "se înlocuiește cu observațiile proprii după primele ordine maturizate")
    asteptat = {"imediat": round(e_im, 2), "limita": round(e_li, 2), "numerar": 0.0}
    alt = max(asteptat, key=lambda k: (asteptat[k], k == "numerar"))
    if asteptat[alt] <= 0:
        alt = "numerar"
    txt = {"imediat": f"Execut acum: rezultatul așteptat {e_im:+.1f} pb e cel mai bun ({sursa_im}); "
                      f"ordinul la limită ar aduce {e_li:+.1f} pb ({sursa_li}).",
           "limita": f"Aștept la limită: {e_li:+.1f} pb așteptat ({sursa_li}), peste execuția imediată {e_im:+.1f} pb "
                     f"({sursa_im}); merită riscul de a nu fi executat.",
           "numerar": f"Păstrez numerarul: nicio alternativă nu are rezultat așteptat pozitiv după costuri "
                      f"(imediat {e_im:+.1f} pb, limită {e_li:+.1f} pb)."}[alt]
    return alt, txt, asteptat


# ---------------------------------------------------------------- decizia
def inregistreaza(con, *, symbol, sens, cantitate, ticker: dict, e_net_pb, spread_pb, marja_pb=None, motor="executat",
                  sursa="normal", trade_id=None, de_ce_acum="", vol24=None, atr_pct=None, semnal_ts=None, orizont_ms=6 * 3_600_000,
                  acum_ms: int | None = None, rezumat=None) -> dict | None:
    migreaza(con)
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    bid, ask = _f((ticker or {}).get("bid")), _f((ticker or {}).get("ask"))
    if bid is None or ask is None:
        mid, sp = _f((ticker or {}).get("mid")), _f((ticker or {}).get("spread"), 0.0)
        last = _f((ticker or {}).get("last"), mid)
        if mid is None or last is None:
            return None
        bid, ask = mid - sp * last / 2, mid + sp * last / 2
    if not (cantitate and cantitate > 0 and bid > 0 and ask >= bid):
        return None
    varsta = (acum - int(semnal_ts)) / 60_000 if semnal_ts else None
    gr = grupa(vol24, spread_pb, atr_pct, varsta)
    est = din_sinteza(rezumat, gr, acum) if rezumat is not None else estimari(con, gr, acum)
    if rezumat is not None:
        est["istoric_pana_la_ms"] = rezumat[0] or None
    alt, txt, asteptat = alege(e_net_pb, spread_pb, est)
    did = f"{symbol}:{acum}"
    con.execute("INSERT OR IGNORE INTO exec_decizii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (did, acum, symbol, int(sens), float(cantitate), (bid + ask) / 2, bid, ask, _f(e_net_pb), _f(spread_pb), _f(marja_pb),
                 motor, sursa, trade_id, de_ce_acum, _f(vol24), _f(atr_pct), varsta, _cheie(gr, 0), alt, txt,
                 json.dumps({"estimari": est, "asteptat_pb": asteptat}, ensure_ascii=False), acum + TERMEN_MS, acum + int(orizont_ms),
                 "deschisa", VERSIUNE))
    lim = bid if sens > 0 else ask
    con.execute("INSERT OR IGNORE INTO exec_pasiv VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (did, lim, acum, acum + TERMEN_MS, float(cantitate), 0.0, float(cantitate), "[]", 0, acum, "activ", ""))
    con.commit()
    return {"id": did, "alegere": alt, "explicatie": txt, "asteptat_pb": asteptat}


# ---------------------------------------------------------------- cotațiile și pasul
def _cotatie(t: dict) -> dict | None:
    bid, ask = _f(t.get("bid")), _f(t.get("ask"))
    if bid is None or ask is None:
        return None
    return {"bid": bid, "ask": ask, "bid_size": _f(t.get("bid_size")), "ask_size": _f(t.get("ask_size")),
            "bid_max": _f(t.get("bid_max"), bid), "bid_max_size": _f(t.get("bid_max_size"), _f(t.get("bid_size"))),
            "ask_min": _f(t.get("ask_min"), ask), "ask_min_size": _f(t.get("ask_min_size"), _f(t.get("ask_size"))),
            "ts": int(_f(t.get("ts"), 0) * 1000) if _f(t.get("ts"), 0) < 1e11 else int(_f(t.get("ts"), 0)),
            # „flux”: fluxul continuu dă și extremele dintre două instantanee (o încrucișare scurtă nu se pierde)
            "sursa": "flux" if "ask_min" in t and "bid_max" in t else "instantaneu"}


def scrie_cotatii(con, tickers: dict, acum_ms: int) -> int:
    """Cotațiile simbolurilor urmărite (decizii deschise), cu pasul des cât ordinul pasiv e activ."""
    rows = {s: a for s, a in con.execute("SELECT d.symbol, MAX(CASE WHEN p.stare = 'activ' THEN 1 ELSE 0 END) FROM exec_decizii d "
                                         "JOIN exec_pasiv p ON p.decizie_id = d.id WHERE d.stare = 'deschisa' GROUP BY d.symbol")}
    n = 0
    for sym, activ in rows.items():
        q = _cotatie((tickers or {}).get(sym) or {})
        if q is None:
            continue
        ts = q["ts"] or acum_ms
        u = con.execute("SELECT MAX(ts) FROM exec_cotatii WHERE symbol = ?", (sym,)).fetchone()[0]
        if u is not None and ts - int(u) < (PAS_ACTIV_S if activ else PAS_URMARIRE_S) * 1000:
            continue
        con.execute("INSERT OR IGNORE INTO exec_cotatii VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (sym, ts, q["bid"], q["ask"], q["bid_size"], q["ask_size"], q["bid_max"], q["bid_max_size"], q["ask_min"],
                     q["ask_min_size"], q["sursa"]))
        n += 1
    return n


def _pasiv(con, d, p, acum: int) -> None:
    """Avansează ordinul pasiv pe cotațiile de după ultimul pas (strict după plasare)."""
    did, sym, sens = d["id"], d["symbol"], d["sens"]
    lim, plasat, termen, ceruta, exe, executii, incr, ultim = (p["pret_limita"], p["plasat_ts"], p["termen_ts"], p["cantitate"],
                                                               p["executat"], json.loads(p["executii"]), p["in_incrucisare"],
                                                               p["ultim_ts"])
    Q = con.execute("SELECT ts, bid, ask, bid_size, ask_size, bid_max, bid_max_size, ask_min, ask_min_size, sursa FROM exec_cotatii "
                    "WHERE symbol = ? AND ts > ? AND ts > ? AND ts <= ? ORDER BY ts", (sym, ultim, plasat, termen)).fetchall()
    stare, motiv = "activ", ""
    for ts, bid, ask, bs, as_, bmax, bmaxs, amin, amins, sursa in Q:
        if ts - ultim > GOL_MAX_S * 1000:
            stare, motiv = "neevaluabil", f"flux de cotații insuficient: gol de {(ts - ultim) / 1000:.0f} s cât ordinul era activ"
            break
        if sursa != "flux":
            stare, motiv = ("neevaluabil", "numai instantanee de cotație (fără extremele dintre ele): o încrucișare scurtă s-ar "
                            "pierde, deci nici executarea, nici neexecutarea nu se poate dovedi")
            break
        ultim = ts
        if sens > 0:
            prinde, marime = (amin is not None and amin <= lim), amins
        else:
            prinde, marime = (bmax is not None and bmax >= lim), bmaxs
        if prinde and not incr:
            if marime is None:
                stare, motiv = "neevaluabil", "cotația nu are cantitatea afișată: execuția nu se poate dovedi"
                break
            q = min(ceruta - exe, float(marime))
            if q > 0:
                exe += q
                executii.append({"ts": ts, "cantitate": q, "pret": lim})
        incr = 1 if prinde else 0
        if exe >= ceruta - 1e-12:
            stare = "executat"
            break
    if stare == "activ":
        ult = con.execute("SELECT MAX(ts) FROM exec_cotatii WHERE symbol = ?", (sym,)).fetchone()[0] or ultim
        if ult >= termen or acum >= termen + GOL_MAX_S * 1000:
            if termen - ultim > GOL_MAX_S * 1000 and exe < ceruta:
                stare, motiv = "neevaluabil", f"fără cotații în ultimele {(termen - ultim) / 1000:.0f} s ale ordinului"
            else:
                stare = "partial_expirat" if exe > 0 else "expirat"
    con.execute("UPDATE exec_pasiv SET executat = ?, ramas = ?, executii = ?, in_incrucisare = ?, ultim_ts = ?, stare = ?, motiv = ? "
                "WHERE decizie_id = ?", (exe, ceruta - exe, json.dumps(executii), incr, ultim, stare, motiv, did))


def _mid_la(con, sym, t, toleranta_ms=10 * 60_000):
    r = con.execute("SELECT ts, bid, ask FROM exec_cotatii WHERE symbol = ? AND ts >= ? ORDER BY ts LIMIT 1", (sym, int(t))).fetchone()
    if r is None or r[0] - t > toleranta_ms:
        return None
    return r


def _maturizeaza(con, d, p) -> bool:
    sym, sens, q, final = d["symbol"], d["sens"], d["cantitate"], d["final_ms"]
    iesire = _mid_la(con, sym, final)
    if iesire is None:
        return False
    px_ies = iesire[1] if sens > 0 else iesire[2]                 # ieșire la piață: bid pentru long, ask pentru short
    rez = []
    first = con.execute("SELECT ts, bid, ask FROM exec_cotatii WHERE symbol = ? AND ts > ? ORDER BY ts LIMIT 1",
                        (sym, d["ts"])).fetchone()
    notional = q * d["pret_ref"]
    if first is not None and first[0] - d["ts"] <= GOL_MAX_S * 1000:
        px_in = first[2] if sens > 0 else first[1]
        cost = q * px_in * FEE + q * px_ies * FEE + q * abs(px_in - d["pret_ref"])
        r_usd = sens * q * (px_ies - px_in) - q * px_in * FEE - q * px_ies * FEE
        rez.append(("imediat", 1, q, q, px_in, px_ies, d["pret_ref"] * q * (FEE * 2) + q * (d["ask0"] - d["bid0"]) / 2, cost, r_usd,
                    r_usd / notional * 1e4, None, ""))
    else:
        rez.append(("imediat", 0, q, 0.0, None, px_ies, None, None, None, None, None, "nicio cotație în 2 minute de la decizie"))
    if p["stare"] == "neevaluabil":
        rez.append(("limita", 0, q, p["executat"], None, px_ies, None, None, None, None, None, p["motiv"]))
    else:
        ex = json.loads(p["executii"])
        qe = sum(x["cantitate"] for x in ex)
        pm = (sum(x["cantitate"] * x["pret"] for x in ex) / qe) if qe else None
        if qe:
            r_usd = sens * qe * (px_ies - pm) - qe * pm * FEE - qe * px_ies * FEE
            cost = qe * pm * FEE + qe * px_ies * FEE - qe * abs(pm - d["pret_ref"])   # spreadul câștigat scade costul
            t1 = max(x["ts"] for x in ex)
            dupa = {}
            for m in DUPA_MIN:
                z = _mid_la(con, sym, t1 + m * 60_000, 5 * 60_000)
                if z is not None:
                    dupa[f"{m}min_pb"] = round(sens * (((z[1] + z[2]) / 2) / pm - 1) * 1e4, 1)
        else:
            r_usd, cost, dupa = 0.0, 0.0, {}
        motiv = {"executat": "executat integral", "partial_expirat": f"executat parțial {qe:.6g} din {q:.6g}, restul a expirat",
                 "expirat": "a expirat neexecutat: oportunitate ratată (0 USD)"}.get(p["stare"], p["stare"])
        rez.append(("limita", 1, q, qe, pm, px_ies, q * d["pret_ref"] * FEE * 2 - q * (d["ask0"] - d["bid0"]) / 2, cost, r_usd,
                    r_usd / notional * 1e4, json.dumps(dupa), motiv))
    rez.append(("numerar", 1, q, 0.0, None, px_ies, 0.0, 0.0, 0.0, 0.0, None, "numerar"))
    for r in rez:
        con.execute("INSERT OR REPLACE INTO exec_rezultate VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (d["id"], *r))
    con.execute("UPDATE exec_decizii SET stare = 'maturata' WHERE id = ?", (d["id"],))
    return True


def pas(con, tickers: dict | None = None, acum_ms: int | None = None) -> dict:
    """Pasul agentului, din bucla motorului (la fiecare tick): cotații, ordinele pasive, maturizarea la ora finală."""
    migreaza(con)
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    n_cot = scrie_cotatii(con, tickers or {}, acum) if tickers else 0
    col = ["id", "ts", "symbol", "sens", "cantitate", "pret_ref", "bid0", "ask0", "final_ms"]
    D = [dict(zip(col, r)) for r in con.execute(f"SELECT {', '.join(col)} FROM exec_decizii WHERE stare = 'deschisa'").fetchall()]
    pc = ["decizie_id", "pret_limita", "plasat_ts", "termen_ts", "cantitate", "executat", "ramas", "executii", "in_incrucisare",
          "ultim_ts", "stare", "motiv"]
    mat = expirate = 0
    for d in D:
        p = dict(zip(pc, con.execute(f"SELECT {', '.join(pc)} FROM exec_pasiv WHERE decizie_id = ?", (d["id"],)).fetchone()))
        if p["stare"] == "activ":
            _pasiv(con, d, p, acum)
            p = dict(zip(pc, con.execute(f"SELECT {', '.join(pc)} FROM exec_pasiv WHERE decizie_id = ?", (d["id"],)).fetchone()))
        if acum >= d["final_ms"] and p["stare"] != "activ" and _maturizeaza(con, d, p):
            mat += 1
        elif acum >= d["final_ms"] + 30 * 60_000:           # nicio cotație la ora finală: rămâne neevaluabil, nu se inventează
            expirate += 1
            con.execute("UPDATE exec_decizii SET stare = 'maturata' WHERE id = ?", (d["id"],))
            for a in ALTERNATIVE:
                con.execute("INSERT OR IGNORE INTO exec_rezultate (decizie_id, alternativa, evaluabil, cantitate_ceruta, motiv) "
                            "VALUES (?,?,0,?,?)", (d["id"], a, d["cantitate"], "nicio cotație la ora finală"))
    con.commit()
    return {"cotatii": n_cot, "deschise": len(D), "maturizate": mat, "expirate": expirate}


# ---------------------------------------------------------------- raportul
def raport(con, limita: int = 40) -> dict:
    migreaza(con)
    col = ["id", "ts", "symbol", "sens", "cantitate", "pret_ref", "bid0", "ask0", "e_net_pb", "spread_pb", "marja_pb", "motor", "sursa",
           "trade_id", "de_ce_acum", "grupa", "alegere", "de_ce_tip", "estimari", "final_ms", "stare"]
    D = [dict(zip(col, r)) for r in con.execute(f"SELECT {', '.join(col)} FROM exec_decizii ORDER BY ts DESC LIMIT ?", (limita,))]
    for d in D:
        d["estimari"] = json.loads(d["estimari"] or "{}")
        p = con.execute("SELECT pret_limita, termen_ts, executat, ramas, stare, motiv FROM exec_pasiv WHERE decizie_id = ?", (d["id"],)).fetchone()
        d["pasiv"] = dict(zip(["pret_limita", "termen_ts", "executat", "ramas", "stare", "motiv"], p)) if p else None
        d["rezultate"] = {r[0]: dict(zip(["evaluabil", "cantitate_exec", "pret_mediu", "pret_iesire", "cost_estimat_usd", "cost_efectiv_usd",
                                       "rezultat_usd", "rezultat_pb", "miscare_dupa", "motiv"], r[1:]))
                          for r in con.execute("SELECT alternativa, evaluabil, cantitate_exec, pret_mediu, pret_iesire, cost_estimat_usd, "
                                               "cost_efectiv_usd, rezultat_usd, rezultat_pb, miscare_dupa, motiv FROM exec_rezultate "
                                               "WHERE decizie_id = ?", (d["id"],))}
        notional = d["cantitate"] * d["pret_ref"]
        d["notional_usd"] = round(notional, 2)
        if d["trade_id"] is not None:          # costul efectiv al poziției reale a motorului: comisioane + spread / alunecare plătite
            try:
                com = con.execute("SELECT COALESCE(-SUM(suma_usd), 0) FROM jurnal_contabil WHERE trade_id = ? AND tip IN "
                                  "('comision_intrare', 'comision_iesire')", (d["trade_id"],)).fetchone()[0]
                sl = con.execute("SELECT COALESCE(SUM(cost_usd), 0) FROM executii WHERE trade_id = ?", (d["trade_id"],)).fetchone()[0]
                d["cost_efectiv_pozitie_usd"] = round(float(com) + float(sl), 2)
                d["pozitie_deschisa"] = con.execute("SELECT exit_ts IS NULL FROM trades WHERE id = ?", (d["trade_id"],)).fetchone()[0] == 1
            except Exception:                   # noqa: BLE001 — tabelele contabile lipsesc (teste)
                d["cost_efectiv_pozitie_usd"] = None
        d["cost_estimat_usd"] = round(notional * (2 * FEE) + d["cantitate"] * (d["ask0"] - d["bid0"]) / 2, 2)
    # conturi comparabile: aceleași semnale, aceeași cantitate cerută, aceeași oră finală; numai unde toate trei sunt evaluabile
    R = con.execute("SELECT d.id, d.alegere, r.alternativa, r.rezultat_usd FROM exec_decizii d JOIN exec_rezultate r ON r.decizie_id = d.id "
                    "WHERE d.stare = 'maturata' AND r.evaluabil = 1").fetchall()
    per = {}
    for did, ales, alt, usd in R:
        per.setdefault(did, {"alegere": ales})[alt] = usd or 0.0
    complete = {k: v for k, v in per.items() if all(a in v for a in ALTERNATIVE)}
    conturi = {a: round(sum(v[a] for v in complete.values()), 2) for a in ALTERNATIVE}
    conturi["agent"] = round(sum(v[v["alegere"]] for v in complete.values()), 2)
    total = con.execute("SELECT COUNT(*), SUM(stare = 'maturata') FROM exec_decizii").fetchone()
    nee = con.execute("SELECT COUNT(*) FROM exec_rezultate WHERE alternativa = 'limita' AND evaluabil = 0").fetchone()[0]
    alegeri = dict(con.execute("SELECT alegere, COUNT(*) FROM exec_decizii GROUP BY alegere").fetchall())
    pas_ = con.execute("SELECT stare, COUNT(*) FROM exec_pasiv GROUP BY stare").fetchall()
    return {"versiune": VERSIUNE, "decizii": D, "conturi_usd": conturi, "semnale_comparate": len(complete),
            "decizii_total": total[0], "maturizate": total[1] or 0, "pasiv_neevaluabil": nee, "alegeri": alegeri,
            "ordine_pasive": dict(pas_),
            "regula": ("Ordinul pasiv se socotește executat numai când o cotație ulterioară arată partea opusă la prețul nostru, cel mult "
                       "cât cantitatea afișată; o atingere nu e executare. Toate trei alternativele: aceeași cantitate cerută, aceeași oră "
                       "finală; partea neexecutată = 0 USD. Comisionul 0,05% pe ambele laturi, și la ordinul pasiv (conservator).")}
