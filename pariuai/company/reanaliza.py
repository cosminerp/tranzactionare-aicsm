"""Mandatul 15 §5.2–5.3: reanaliza autonomă a fiecărei tranzacții închise (Electric Wall TAI, 12.12.2026).

Rulează din pasul periodic al aplicației (fără sesiunea Claude, fără sarcini pentru proprietar). Pentru fiecare tranzacție
închisă în simulare:

1. eticheta vine din `net_complet.net_tranzactie` (registrul append-only, precizie contabilă); un rând obligatoriu lipsă =
   „in_reconciliere”, cazul se reia automat. Revizia = amprenta rândurilor din registru: o schimbare contabilă face o revizie
   nouă, iar numai ultima e activă pentru antrenare (cheia (trade_id, revizie) previne dublurile);
2. traseul netului REALIZABIL pe minut (lumânările de 1 minut; altfel orare, marcat „aproximativ”): ieșire la bid pentru
   LONG, la ask pentru SHORT (jumătate de spread + alunecare), comisionul de ieșire, comisionul de intrare și finanțarea
   proporțională; maximul, momentul trecerii pe plus, cât s-a cedat, abaterea adversă și acoperirea cu date;
3. alternative FEZABILE la momentul deciziei, câte o singură schimbare: abținerea, sensul invers, intrarea cu o oră mai târziu,
   mărimea pe jumătate, altă piață eligibilă din aceeași oră (etichetele laboratorului), ieșirile de protecție a câștigului
   (activare la 0,5R sau 1R, retragere 40% din câștigul net maxim, executată la PRIMA cotație de după semnal — maximul văzut
   abia ulterior nu poate declanșa nimic) și pragul de echilibru net;
4. cauza: o regulă sau un agent primește eroarea numai cu o diferență reproductibilă față de o alternativă fezabilă, peste
   costuri și peste 0,25R, cu date complete; altfel „cauză nedeterminată” (se reia când sosesc date). Se rețin toate cauzele
   posibile cu efectul lor; câștigurile intră ca grup de control;
5. remedierea: pentru tiparul repetat „profit atins, apoi pierdut” se generează o politică alternativă cu o singură schimbare
   (protecția câștigului), evaluată pe TOATE tranzacțiile (inclusiv profitul tăiat câștigătorilor), pe zile (blocuri), cu
   limita inferioară bootstrap; trece în umbră, apoi — pe episoade NOI — activă în simulare (parametru aprobat, nu cod);
   fiecare declanșare se înregistrează (lecție folosită → decizie schimbată → rezultat); la degradare se retrage automat,
   se restaurează regula precedentă și tiparul se redeschide. Toate versiunile rămân.
Codul, regulile de siguranță și limitele contului nu sunt atinse de acest circuit."""
from __future__ import annotations

import hashlib
import json
import math
import time

VERSIUNE = "reanaliza-2"   # 2: semnul împărțirii la short (intrare_intarziata_1h) + versiunea intră în revizie
FEE = 0.0005
SLIP = 0.0003
LATENTA_MIN = 1                 # ieșirea se execută la cotația minutului următor semnalului
MIN = 60_000
H = 3_600_000
LOT = 200                       # cazuri procesate pe pas (restanța istorică se recuperează treptat)
PRAG_R = 0.25                   # efect minim (în R) ca o alternativă să poată atribui cauza
REGULI_PROTECTIE = {"p05_40": (0.5, 0.40), "p10_40": (1.0, 0.40)}
UMBRA_MIN_CAZURI, UMBRA_MIN_ZILE = 5, 3
ACTIV_MIN_NOI, ACTIV_MIN_ZILE = 10, 3
DEGRADARE_FEREASTRA = 10

SCHEMA = """
CREATE TABLE IF NOT EXISTS rean_cazuri (trade_id INTEGER, revizie TEXT, versiune TEXT, activ INTEGER, ts_intrare INTEGER, ts_iesire INTEGER,
  simbol TEXT, sens INTEGER, net_usd REAL, brut REAL, comision_intrare REAL, comision_iesire REAL, finantare REAL, stare_contabila TEXT,
  clasa TEXT, prioritate INTEGER, risc_usd REAL, traseu TEXT, alternative TEXT, cauze TEXT, verdict TEXT, stare TEXT, creat INTEGER,
  actualizat INTEGER, PRIMARY KEY (trade_id, revizie)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS ix_rean_activ ON rean_cazuri(activ, clasa);
CREATE TABLE IF NOT EXISTS rean_remedii (id TEXT PRIMARY KEY, tipar TEXT, regula TEXT, parametri TEXT, stare TEXT, creat INTEGER,
  activat INTEGER, retras INTEGER, dovada_umbra TEXT, dovada_activ TEXT, motiv TEXT);
CREATE TABLE IF NOT EXISTS rean_parametri (nume TEXT PRIMARY KEY, valoare TEXT, remediu_id TEXT, scris INTEGER);
CREATE TABLE IF NOT EXISTS rean_lectii_folosite (ts INTEGER, trade_id INTEGER, remediu_id TEXT, schimbare TEXT, net_la_iesire REAL,
  PRIMARY KEY (trade_id, remediu_id)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS rean_tipare (tipar TEXT, agent TEXT, cazuri INTEGER, zile INTEGER, efect_mediu_usd REAL, actualizat INTEGER,
  PRIMARY KEY (tipar, agent)) WITHOUT ROWID;
"""


def migreaza(con):
    con.executescript(SCHEMA)


def _t(con, n):
    return con.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (n,)).fetchone() is not None


def revizie(con, tid, mod="simulare") -> str:
    r = con.execute("SELECT COUNT(*), COALESCE(SUM(suma_usd), 0), COALESCE(MAX(rowid), 0) FROM jurnal_contabil WHERE mod = ? AND trade_id = ?",
                    (mod, int(tid))).fetchone()
    return hashlib.sha1(f"{VERSIUNE}|{r[0]}|{round(r[1], 6)}|{r[2]}".encode()).hexdigest()[:12]


# ---------------------------------------------------------------- traseul netului realizabil
def _jumatate_spread(con, tid, sym) -> float:
    if _t(con, "executii"):
        r = con.execute("SELECT spread FROM executii WHERE trade_id = ? AND faza = 'intrare' AND spread IS NOT NULL LIMIT 1", (tid,)).fetchone()
        if r and r[0] is not None and 0 <= r[0] < 0.05:
            return float(r[0]) / 2
    return 0.0005


def traseu(con, T: dict) -> dict:
    """Netul realizabil pe minut între intrare și ieșire (lichidare la bid / ask cu alunecare, ambele comisioane, finanțarea
    proporțională). Fără lumânări de 1 minut: lumânări orare („aproximativ”)."""
    sym, sens, q, e, t0, t1 = T["simbol"], T["sens"], T["unitati"], T["intrare"], T["ts_intrare"], T["ts_iesire"]
    hs = _jumatate_spread(con, T["trade_id"], sym)
    fin = T["finantare"]
    ci = T["comision_intrare"]
    sursa, rows = "1m", []
    if _t(con, "candles_1m"):
        rows = con.execute("SELECT ts, c FROM candles_1m WHERE symbol = ? AND ts >= ? AND ts <= ? ORDER BY ts", (sym, t0, t1)).fetchall()
    asteptate = max(1, (t1 - t0) // MIN)
    if len(rows) < 0.5 * asteptate:
        sursa = "1h (aproximativ)"
        rows = con.execute("SELECT ts + 3600000, c FROM candles WHERE symbol = ? AND ts + 3600000 >= ? AND ts + 3600000 <= ? ORDER BY ts",
                           (sym, t0, t1)).fetchall() if _t(con, "candles") else []
        asteptate = max(1, (t1 - t0) // H)
    puncte = []
    for ts, c in rows:
        px = float(c) * (1 - sens * (hs + SLIP))
        frac = (ts - t0) / max(1, t1 - t0)
        net = sens * q * (px - e) - px * q * FEE + ci + fin * frac
        puncte.append((int(ts), net))
    if not puncte:
        return {"sursa": "lipsă", "acoperire": 0.0, "puncte": []}
    nets = [n for _, n in puncte]
    imax = max(range(len(nets)), key=lambda i: nets[i])
    plus = next((ts for ts, n in puncte if n > 0), None)
    return {"sursa": sursa, "acoperire": round(min(1.0, len(puncte) / asteptate), 3), "jumatate_spread": hs,
            "max_net": round(nets[imax], 6), "ts_max": puncte[imax][0], "ts_trecut_pe_plus": plus,
            "abatere_adversa": round(min(nets), 6), "cedat_de_la_max": round(nets[imax] - T["net"], 6), "puncte": puncte}


def protectie(puncte, R: float, k: float, retragere: float):
    """Prima ieșire posibilă după semnal: odată ce netul maxim VĂZUT PÂNĂ ATUNCI atinge k·R, ieșirea se declanșează când
    netul cade sub (1 − retragere) × acel maxim și se execută la cotația următoare (latență). Întoarce (net, ts) sau None."""
    if R <= 0:
        return None
    mx = -math.inf
    for i, (ts, n) in enumerate(puncte):
        mx = max(mx, n)
        if mx >= k * R and n <= (1 - retragere) * mx:
            j = min(i + LATENTA_MIN, len(puncte) - 1)
            return puncte[j][1], puncte[j][0]
    return None


def echilibru_net(puncte, R: float):
    """Stopul mutat la pragul de echilibru NET (nu la prețul de intrare) după un câștig de 1R: ieșire când netul ajunge la 0."""
    armat = False
    for i, (ts, n) in enumerate(puncte):
        armat = armat or n >= R
        if armat and n <= 0:
            j = min(i + LATENTA_MIN, len(puncte) - 1)
            return puncte[j][1], puncte[j][0]
    return None


def alternative(con, T: dict, tr: dict) -> dict:
    sens, q, e, net, R = T["sens"], T["unitati"], T["intrare"], T["net"], T["risc_usd"]
    hs = tr.get("jumatate_spread", 0.0005)
    out = {"abtinere": 0.0, "marime_jumatate": round(net / 2, 6)}
    mid_in = e / (1 + sens * (hs + SLIP))
    mid_out = T["iesire"] / (1 - sens * (hs + SLIP)) if T["iesire"] else None
    if mid_out:
        cost_ex = q * (mid_in + mid_out) * (hs + SLIP)
        out["sens_invers"] = round(-sens * q * (mid_out - mid_in) - cost_ex + T["comision_intrare"] + T["comision_iesire"] - T["finantare"], 6)
    P = tr.get("puncte") or []
    if P:
        t_int = T["ts_intrare"] + H
        later = [(ts, n) for ts, n in P if ts >= t_int]
        if later and mid_out:
            # intrarea cu o oră mai târziu, aceeași ieșire: prețul executabil de atunci, aceleași costuri
            # netul pe traseu variază cu sens·q·Δpreț → Δpreț = Δnet / (sens·q); împărțirea păstrează semnul (bug v1: max(1e-12, ·) la short)
            px_l = e + (later[0][1] - P[0][1]) / (sens * q) if q and abs(q) > 1e-12 else None
            if px_l and 0.5 * e < px_l < 1.5 * e:
                out["intrare_intarziata_1h"] = round(sens * q * (T["iesire"] - px_l) - px_l * q * FEE - T["iesire"] * q * FEE
                                                     + T["finantare"] * 0.8, 6)
        for nume, (k, r) in REGULI_PROTECTIE.items():
            x = protectie(P, R, k, r)
            out[f"protectie_{nume}"] = round(x[0], 6) if x else round(net, 6)
        x = echilibru_net(P, R)
        out["echilibru_net"] = round(x[0], 6) if x else round(net, 6)
    if _t(con, "rean_lectii_folosite") and con.execute("SELECT 1 FROM rean_lectii_folosite WHERE trade_id = ?", (T["trade_id"],)).fetchone():
        v = fara_remediu(con, T, hs)
        if v is not None:
            out["fara_remediu"] = round(v, 6)
    if _t(con, "lab_scenarii"):
        h0 = T["ts_intrare"] // H * H
        col = "net_long_pb" if sens > 0 else "net_short_pb"
        rows = con.execute(f"SELECT symbol, {col} FROM lab_scenarii WHERE h = 6 AND ts = ? AND {col} IS NOT NULL", (h0,)).fetchall()
        alte = [v for s, v in rows if s != T["simbol"]]
        if len(alte) >= 5:
            alte.sort()
            out["alta_piata_mediana_pb"] = round(alte[len(alte) // 2], 2)
            notional = abs(q * e)
            out["alta_piata_mediana"] = round(alte[len(alte) // 2] * notional / 1e4, 6)
    return out


def fara_remediu(con, T: dict, hs: float, tinere_h: int = 6):
    """Ce ar fi făcut regula veche după o ieșire declanșată de remediu: poziția continuă pe lumânările de 1 minut până la
    stopul inițial sau până la ținerea maximă; netul cu aceleași costuri. Fără date: None (nu se inventează)."""
    if not _t(con, "candles_1m") or not T.get("stop"):
        return None
    sens, q, e = T["sens"], T["unitati"], T["intrare"]
    fin_ = T["ts_intrare"] + tinere_h * H
    rows = con.execute("SELECT ts, l, h, c FROM candles_1m WHERE symbol = ? AND ts > ? AND ts <= ? ORDER BY ts", (T["simbol"], T["ts_iesire"], fin_)).fetchall()
    if len(rows) < 0.5 * max(1, (fin_ - T["ts_iesire"]) // MIN):
        return None
    st = float(T["stop"])
    px = None
    for ts, lo, hi, c in rows:
        if (sens > 0 and lo <= st) or (sens < 0 and hi >= st):
            px = st
            break
        px = c
    px = float(px) * (1 - sens * (hs + SLIP))
    return sens * q * (px - e) - px * q * FEE + T["comision_intrare"] + T["finantare"]


AGENTI = {"sens_invers": "directie", "intrare_intarziata_1h": "moment", "alta_piata_mediana": "selectie",
          "protectie_p05_40": "iesire", "protectie_p10_40": "iesire", "echilibru_net": "iesire", "marime_jumatate": "amplitudine"}


def cauze(con, T: dict, tr: dict, alt: dict) -> tuple[list, str]:
    net, R = T["net"], max(T["risc_usd"], 1e-9)
    complet = T["stare_contabila"] == "complet" and tr.get("acoperire", 0) >= 0.8 and tr.get("sursa") == "1m"
    prag = max(PRAG_R * R, abs(T["comision_intrare"]) + abs(T["comision_iesire"]))
    lista = []
    for k, agent in AGENTI.items():
        if k not in alt:
            continue
        ef = alt[k] - net
        if k == "marime_jumatate" and net > -1.2 * R:
            continue                    # mărimea contează ca eroare numai când pierderea a depășit riscul planificat
        if ef > 0:
            lista.append({"agent": agent, "alternativa": k, "efect_usd": round(ef, 4), "peste_prag": bool(ef >= prag)})
    if _t(con, "executii"):
        r = con.execute("SELECT SUM(cost_usd), SUM(cost_model_usd) FROM executii WHERE trade_id = ?", (T["trade_id"],)).fetchone()
        if r and r[0] is not None and r[1]:
            ex = float(r[0]) - float(r[1])
            if ex > 0:
                lista.append({"agent": "executie", "alternativa": "cost_estimat", "efect_usd": round(ex, 4), "peste_prag": bool(ex >= prag)})
    vec = con.execute("SELECT COUNT(*) FROM trades WHERE mode = 'simulare' AND id != ? AND side = ? AND exit_ts IS NOT NULL AND ABS(entry_ts - ?) <= ? "
                      "AND pnl < 0", (T["trade_id"], "long" if T["sens"] > 0 else "short", T["ts_intrare"], H)).fetchone()[0]
    if vec >= 3 and net < 0:
        lista.append({"agent": "corelatii", "alternativa": "aceeasi_expunere", "efect_usd": round(-net, 4), "peste_prag": False,
                      "nota": f"{vec} alte poziții în același sens, deschise în aceeași oră, au pierdut: risc comun"})
    if "știr" in (T.get("why") or "").lower():
        lista.append({"agent": "stiri", "alternativa": "fara_stire", "efect_usd": None, "peste_prag": False,
                      "nota": "decizia a citat știri; efectul cere varianta fără știre (fără date suficiente aici)"})
    lista.sort(key=lambda c: -(c["efect_usd"] or 0))
    dovezi = [c for c in lista if c["peste_prag"]]
    if not complet:
        return lista, "cauză nedeterminată (date incomplete: se reia automat)"
    if not dovezi:
        return lista, "cauză nedeterminată (nicio alternativă fezabilă nu diferă reproductibil peste prag)"
    return lista, f"determinată: {dovezi[0]['agent']} ({dovezi[0]['alternativa']}, +{dovezi[0]['efect_usd']:.2f} USD)"


# ---------------------------------------------------------------- pasul
def _tranzactii_de_procesat(con, mod, limita):
    rows = con.execute("SELECT id, symbol, side, size, entry, exit, entry_ts, exit_ts, stop, why, pnl FROM trades WHERE mode = ? AND exit_ts IS NOT NULL",
                       (mod,)).fetchall()
    have = {}
    for tid, rev, st in con.execute("SELECT trade_id, revizie, stare FROM rean_cazuri WHERE activ = 1"):
        have[tid] = (rev, st)
    out = []
    for r in rows:
        rev = revizie(con, r[0], mod)
        h = have.get(r[0])
        if h is None or h[0] != rev or h[1] == "incomplet":
            out.append((r, rev, h))
    return out


def _risc_initial(con, tid, entry, stop, size):
    r = None
    if _t(con, "executii"):
        x = con.execute("SELECT SUM(cantitate) FROM executii WHERE trade_id = ? AND faza IN ('intrare','adaugare')", (tid,)).fetchone()
        r = x[0] if x else None
    q = float(r or size or 0)
    return abs(float(entry) - float(stop or entry)) * q, q


def pas(con, acum: int | None = None, mod: str = "simulare") -> dict:
    from ..net_complet import net_tranzactie
    migreaza(con)
    acum = int(acum if acum is not None else time.time() * 1000)
    lista = _tranzactii_de_procesat(con, mod, LOT)
    # prioritate: pierderile întâi (după rezultatul tabelului ca prim indiciu; netul complet decide clasa), cele noi înaintea celor vechi
    lista.sort(key=lambda x: ((x[0][10] or 0) > 0.5, -(x[0][7] or 0)))
    noi = incomplete = 0
    for r, rev, h in lista[:LOT]:
        tid, sym, side, size, entry, ex, t0, t1, stop, why, _pnl = r
        if h is not None and h[0] == rev and h[1] == "incomplet" and acum - (con.execute(
                "SELECT actualizat FROM rean_cazuri WHERE trade_id = ? AND revizie = ?", (tid, rev)).fetchone()[0] or 0) < H:
            continue                                    # cazul incomplet se reîncearcă cel mult o dată pe oră
        n = net_tranzactie(con, tid, mod)
        R, q = _risc_initial(con, tid, entry, stop, size)
        T = {"trade_id": tid, "simbol": sym, "sens": 1 if str(side).startswith("l") else -1, "unitati": q, "intrare": float(entry),
             "iesire": float(ex) if ex is not None else None, "ts_intrare": int(t0), "ts_iesire": int(t1), "net": float(n["net"]),
             "brut": float(n["brut"]), "comision_intrare": float(n["comision_intrare"]), "comision_iesire": float(n["comision_iesire"]),
             "finantare": float(n["finantare"]), "stare_contabila": n["stare"], "risc_usd": R, "why": why, "stop": stop}
        tr = traseu(con, T)
        alt = alternative(con, T, tr)
        cz, verdict = cauze(con, T, tr, alt)
        net = T["net"]
        clasa = ("in_reconciliere" if n["stare"] != "complet" else "pierdere" if net < 0 else "zero" if net == 0 else
                 "castig_peste_risc" if R and T["brut"] < -R else "castig")
        cedat = (tr.get("max_net") or 0) >= 0.5 * R and net <= 0 if R else False
        prio = 0 if net <= 0 else 2
        prio = 0 if cedat else prio
        stare = "incomplet" if verdict.startswith("cauză nedeterminată (date incomplete") or n["stare"] != "complet" else "analizat"
        incomplete += stare == "incomplet"
        tr_pub = {k: v for k, v in tr.items() if k != "puncte"}
        tr_pub["profit_cedat"] = bool(cedat)
        con.execute("UPDATE rean_cazuri SET activ = 0 WHERE trade_id = ? AND revizie != ?", (tid, rev))
        con.execute("INSERT OR REPLACE INTO rean_cazuri VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (tid, rev, VERSIUNE, 1, int(t0), int(t1), sym, T["sens"], net, T["brut"], T["comision_intrare"], T["comision_iesire"],
                     T["finantare"], n["stare"], clasa, prio, R, json.dumps(tr_pub), json.dumps(alt), json.dumps(cz, ensure_ascii=False),
                     verdict, stare, acum if h is None else acum, acum))
        noi += h is None or h[0] != rev
    con.commit()
    tip = tipare(con, acum)
    rem = remedii(con, acum)
    return {"procesate": min(len(lista), LOT), "noi": noi, "incomplete": incomplete, "restanta": max(0, len(lista) - LOT), **tip, **rem}


# ---------------------------------------------------------------- tipare și remedii
def _cazuri(con, de_la=None):
    q = "SELECT trade_id, ts_intrare, ts_iesire, net_usd, risc_usd, alternative, traseu, cauze, stare_contabila FROM rean_cazuri WHERE activ = 1"
    par = ()
    if de_la is not None:
        q += " AND ts_intrare >= ?"
        par = (int(de_la),)
    return [dict(zip(["tid", "t0", "t1", "net", "R", "alt", "tr", "cz", "st"], r)) for r in con.execute(q, par)]


def tipare(con, acum) -> dict:
    agg = {}
    for c in _cazuri(con):
        if c["net"] is None or c["net"] > 0:
            continue
        zi = c["t0"] // (24 * H)
        for x in json.loads(c["cz"] or "[]"):
            if x.get("peste_prag"):
                a = agg.setdefault(("pierdere", x["agent"]), {"n": 0, "zile": set(), "ef": 0.0})
                a["n"] += 1
                a["zile"].add(zi)
                a["ef"] += x["efect_usd"] or 0
        if json.loads(c["tr"] or "{}").get("profit_cedat"):
            a = agg.setdefault(("profit_cedat", "iesire"), {"n": 0, "zile": set(), "ef": 0.0})
            a["n"] += 1
            a["zile"].add(zi)
            a["ef"] += json.loads(c["tr"]).get("cedat_de_la_max") or 0
    con.execute("DELETE FROM rean_tipare")
    for (tp, ag), a in agg.items():
        con.execute("INSERT INTO rean_tipare VALUES (?,?,?,?,?,?)", (tp, ag, a["n"], len(a["zile"]), a["ef"] / max(1, a["n"]), acum))
    con.commit()
    return {"tipare": len(agg)}


def _bootstrap_zile(dif_pe_zi: dict, n=2000, seed=15):
    import random
    v = list(dif_pe_zi.values())
    if len(v) < 2:
        return None, None
    rnd = random.Random(seed)
    m = sorted(sum(rnd.choice(v) for _ in v) / len(v) for _ in range(n))
    return sum(v) / len(v), m[int(0.025 * n)]


def evalueaza_regula(cazuri, regula: str) -> dict:
    """Diferența (regula − ce s-a întâmplat) pe TOATE cazurile complete, câștigurile incluse (profitul tăiat e penalizat),
    agregată pe zile (zilele, nu tranzacțiile, sunt unitatea independentă)."""
    per_zi, n, taiat = {}, 0, 0.0
    for c in cazuri:
        if c["st"] != "complet":
            continue
        alt = json.loads(c["alt"] or "{}")
        k = f"protectie_{regula}"
        if k not in alt:
            continue
        d = alt[k] - c["net"]
        if d < 0:
            taiat += -d
        zi = c["t0"] // (24 * H)
        per_zi[zi] = per_zi.get(zi, 0.0) + d
        n += 1
    media, lim = _bootstrap_zile(per_zi)
    return {"cazuri": n, "zile": len(per_zi), "dif_totala_usd": round(sum(per_zi.values()), 4), "medie_pe_zi": media,
            "limita_inf_95": lim, "profit_taiat_castigatorilor_usd": round(taiat, 4)}


def remedii(con, acum) -> dict:
    out = {"remedii": {}}
    cedate = [c for c in _cazuri(con) if json.loads(c["tr"] or "{}").get("profit_cedat")]
    zile_cedate = {c["t0"] // (24 * H) for c in cedate}
    for regula, (k, r) in REGULI_PROTECTIE.items():
        baza = f"protectie_castig:{regula}"
        row = con.execute("SELECT stare, creat, activat, id FROM rean_remedii WHERE id = ? OR id LIKE ? ORDER BY creat DESC LIMIT 1",
                          (baza, baza + ":v%")).fetchone()
        stare = row[0] if row else None
        versiuni = con.execute("SELECT COUNT(*) FROM rean_remedii WHERE id = ? OR id LIKE ?", (baza, baza + ":v%")).fetchone()[0]
        rid = row[3] if row and stare not in (None, "retras") else (baza if versiuni == 0 else f"{baza}:v{versiuni + 1}")
        if stare == "retras" and acum - int(row[1] or 0) < 0:
            continue
        if stare in (None, "retras"):
            if len(cedate) >= UMBRA_MIN_CAZURI and len(zile_cedate) >= UMBRA_MIN_ZILE:
                ev = evalueaza_regula(_cazuri(con), regula)
                if ev["limita_inf_95"] is not None and ev["limita_inf_95"] > 0:
                    con.execute("INSERT OR IGNORE INTO rean_remedii VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                                (rid, "profit_cedat", "protectia_castigului", json.dumps({"activare_R": k, "retragere": r}), "umbra",
                                 acum, None, None, json.dumps(ev), None, "istoric: îmbunătățire netă pe zile, inclusiv profitul tăiat"))
                    stare = "umbra"
        elif stare == "umbra":
            # numai episoade NOI: de după crearea variantei și de după ultima retragere a familiei (după o degradare, tiparul
            # se redeschide și cere dovezi noi; cel puțin 7 zile nicio variantă a aceleiași reguli nu redevine activă)
            ret = con.execute("SELECT MAX(retras) FROM rean_remedii WHERE id LIKE 'protectie_castig:%'").fetchone()[0] or 0
            if acum - ret < 7 * 24 * H:
                out["remedii"][baza] = stare
                continue
            ev = evalueaza_regula(_cazuri(con, de_la=max(row[1], ret)), regula)
            ocupat = con.execute("SELECT 1 FROM rean_parametri WHERE nume = 'protectie_castig'").fetchone()
            if ocupat is None and ev["cazuri"] >= ACTIV_MIN_NOI and ev["zile"] >= ACTIV_MIN_ZILE and (ev["limita_inf_95"] or 0) > 0:
                # o singură variantă a aceleiași reguli e activă odată; celelalte rămân în umbră și se compară mai departe
                con.execute("UPDATE rean_remedii SET stare = 'activ', activat = ?, dovada_activ = ? WHERE id = ?", (acum, json.dumps(ev), rid))
                con.execute("INSERT INTO rean_parametri VALUES (?,?,?,?)",
                            ("protectie_castig", json.dumps({"activare_R": k, "retragere": r}), rid, acum))
                stare = "activ"
        elif stare == "activ":
            # degradare: pe ultimele tranzacții în care regula a schimbat decizia, comparația cu regula veche (traseul complet)
            L = con.execute("SELECT l.trade_id, l.net_la_iesire, c.alternative, c.net_usd FROM rean_lectii_folosite l JOIN rean_cazuri c "
                            "ON c.trade_id = l.trade_id AND c.activ = 1 WHERE l.remediu_id = ? ORDER BY l.ts DESC LIMIT ?",
                            (rid, DEGRADARE_FEREASTRA)).fetchall()
            if len(L) >= DEGRADARE_FEREASTRA:
                dif = []
                for tid_, _, alt_, net_ in L:
                    a = json.loads(alt_ or "{}")
                    vechi = a.get("fara_remediu")
                    if vechi is not None:
                        dif.append(net_ - vechi)
                if len(dif) >= DEGRADARE_FEREASTRA // 2 and sum(dif) / len(dif) < 0:
                    con.execute("UPDATE rean_remedii SET stare = 'retras', retras = ?, motiv = ? WHERE id = ?",
                                (acum, f"degradare: media {sum(dif) / len(dif):+.2f} USD pe {len(dif)} decizii schimbate", rid))
                    con.execute("DELETE FROM rean_parametri WHERE remediu_id = ?", (rid,))
                    stare = "retras"
        out["remedii"][baza] = stare
    con.commit()
    return out


def parametri_activi(con) -> dict:
    if not _t(con, "rean_parametri"):
        return {}
    return {n: (json.loads(v), rid) for n, v, rid in con.execute("SELECT nume, valoare, remediu_id FROM rean_parametri")}


def lectie_folosita(con, trade_id, remediu_id, schimbare, net_la_iesire):
    migreaza(con)
    con.execute("INSERT OR IGNORE INTO rean_lectii_folosite VALUES (?,?,?,?,?)",
                (int(time.time() * 1000), int(trade_id), remediu_id, schimbare, float(net_la_iesire)))
    con.commit()


def raport(con) -> dict:
    migreaza(con)
    clase = dict(con.execute("SELECT clasa, COUNT(*) FROM rean_cazuri WHERE activ = 1 GROUP BY clasa").fetchall())
    stari = dict(con.execute("SELECT stare, COUNT(*) FROM rean_cazuri WHERE activ = 1 GROUP BY stare").fetchall())
    determ = con.execute("SELECT COUNT(*) FROM rean_cazuri WHERE activ = 1 AND verdict LIKE 'determinată%'").fetchone()[0]
    rem = [dict(zip(["id", "stare", "parametri", "creat", "activat", "retras", "motiv"], r)) for r in
           con.execute("SELECT id, stare, parametri, creat, activat, retras, motiv FROM rean_remedii")]
    tip = [dict(zip(["tipar", "agent", "cazuri", "zile", "efect_mediu_usd"], r)) for r in
           con.execute("SELECT tipar, agent, cazuri, zile, efect_mediu_usd FROM rean_tipare ORDER BY cazuri DESC")]
    lectii = con.execute("SELECT COUNT(*) FROM rean_lectii_folosite").fetchone()[0]
    return {"versiune": VERSIUNE, "clase": clase, "stari": stari, "cauze_determinate": determ, "remedii": rem, "tipare": tip,
            "lectii_folosite": lectii, "reanalizate": sum(clase.values()),
            "corectii_validate": sum(1 for r in rem if r["stare"] == "activ")}
