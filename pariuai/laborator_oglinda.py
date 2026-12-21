"""Laboratorul-oglindă (mandatul rev. 2, punctele 3–5 și programul 3 / 7): portofolii virtuale separate construite PROSPECTIV
pe intrările contului principal de simulare, de la T0 (prima oră UTC întreagă după prima rulare). SIMULARE, numai citire.

Pentru fiecare intrare nouă a politicii principale (aceeași clipă, aceeași piață, același sens), decizia fiecărui portofoliu
se scrie o dată și nu se mai schimbă; informația folosită e numai cea de la intrare (estimarea dinaintea plafonului M35,
riscul din intenție, prețul și cantitatea primei execuții). Același capital de referință (10.000 USD virtuali) și același buget
de risc pe intrare (riscul pe tranzacție al contului principal); fiecare intrare se scalează k = buget / riscul inițial.
  politica_actuala  martorul înghețat: toate intrările, netul contabil al episodului (net_episod) × k;
  B                 refuză estimarea dinaintea plafonului < −15 pb (fără estimare verificabilă → acceptă, ca regula veche);
                    refuzurile se decontează ipotetic, separat; bugetul eliberat nu se mută;
  A_traseu          aceeași intrare, stopul și mărimea originale, refăcută pe lumânările de 1 minut până la orizont (controlul
                    simulatorului de traseu față de rezultatul real);
  A_mic             stopul original, mărimea EXACTĂ a copiei cu stop larg (izolează efectul mărimii);
  stop_1_25         stop la 1,25 × distanța inițială, mărime redusă cu același risc inițial (cu costuri și rezerva de salt);
                    stop_1_25 − A_mic = mutarea stopului la aceeași mărime; A_mic − A_traseu = mărimea;
  numerar           0 prin construcție.
Traseul: lumânările de 1 minut după minutul intrării, până la intrare + orizont (6 h); stop atins → la stop (gap: deschiderea);
fără minut complet → „date insuficiente”, fără lecție. Comision 5 pb pe latură; finanțarea pe segmente; oră fără rată = incompletă.
v2 (sugestia TAI-10H H02): martorul și B se decontează NUMAI când episodul e eligibil în M43-net (net complet, ore de finanțare
acoperite și recepționate până la ora evaluării, comisioane = execuții etc.), evaluat pe fiecare trade_id la ora evaluării; până
atunci rămâne „în așteptare”, fără credit. Rândul de rezultat poartă ora la care a devenit comparabil (ts); rezumatul la ora T
numără numai rezultatele cu ts ≤ T, deci reluarea la T reproduce aceleași cifre.
Nicio decizie, mărime, stop sau ordin al contului principal nu se schimbă; nu se numără la poartă; nimic nu preia strategia."""
from __future__ import annotations

import json
import math
import sqlite3
import threading
import time
from pathlib import Path

from . import contabilitate_finantare as CF
from . import selectie_m43_net as SN

VERSIUNE = "laborator-oglinda-3"
FISIER_DB, FISIER_JSON = "laborator_oglinda.db", "laborator_oglinda.json"
CAPITAL = 10_000.0
FEE, SLIP, SALT = 0.0005, 0.0003, 0.002
PRAG_B_PB = -15.0
PRAG_NOTIONAL_USD = 500.0          # numai diagnostic (R07/Net §3): grupul intrărilor ≥ 500 USD noțional inițial; NU e prag de decizie
FACTOR_STOP = 1.25
H, M = 3_600_000, 60_000
PORTOFOLII = ("politica_actuala", "B", "A_traseu", "A_mic", "stop_1_25")
SCHEMA = """
CREATE TABLE IF NOT EXISTS lo_meta (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS lo_intrari (trade_id INTEGER PRIMARY KEY, simbol TEXT, sens INTEGER, ts_intrare INTEGER, ts_scriere INTEGER,
  pret_intrare REAL, cantitate REAL, stop_initial REAL, risc_initial REAL, est_inainte_plafon REAL, sursa_est TEXT, clasa TEXT,
  orizont_ms INTEGER, k REAL, motiv_lipsa TEXT);
CREATE TRIGGER IF NOT EXISTS lo_intrari_imuabile BEFORE UPDATE ON lo_intrari BEGIN SELECT RAISE(ABORT, 'intrarea e imuabila'); END;
CREATE TABLE IF NOT EXISTS lo_decizii (trade_id INTEGER, portofoliu TEXT, decizie TEXT, motiv TEXT, ts INTEGER, cantitate REAL, stop REAL,
  PRIMARY KEY (trade_id, portofoliu));
CREATE TRIGGER IF NOT EXISTS lo_decizii_imuabile BEFORE UPDATE ON lo_decizii BEGIN SELECT RAISE(ABORT, 'decizia e imuabila'); END;
CREATE TABLE IF NOT EXISTS lo_rezultate (trade_id INTEGER, portofoliu TEXT, ts INTEGER, stare TEXT, motiv TEXT, ts_iesire INTEGER, pret_iesire REAL,
  brut REAL, comisioane REAL, finantare REAL, net REAL, net_virtual REAL, rezolutie TEXT, PRIMARY KEY (trade_id, portofoliu));
CREATE TABLE IF NOT EXISTS lo_diagnostice (trade_id INTEGER, orizont TEXT, ts INTEGER, miscare_pb REAL, PRIMARY KEY (trade_id, orizont));
"""


def _deschide(cale_db):
    c = sqlite3.connect(str(cale_db), timeout=30); c.execute("PRAGMA journal_mode=WAL"); c.executescript(SCHEMA); return c


def _meta(c, k, d=None):
    r = c.execute("SELECT v FROM lo_meta WHERE k = ?", (k,)).fetchone(); return json.loads(r[0]) if r else d


def _pune(c, k, v):
    c.execute("INSERT OR REPLACE INTO lo_meta VALUES (?, ?)", (k, json.dumps(v, ensure_ascii=False)))


def _exista(mem, t):
    return mem.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (t,)).fetchone() is not None


def _clasa(why):
    w = (why or "").lstrip()
    for k, v in (("[învățare impusă]", "impusă"), ("[explorare]", "explorare"), ("[avantaj]", "avantaj explicit")):
        if k in w: return v
    return "învățare U1" if w.startswith("[învățare]") else "neclasificat"


def inregistreaza(c, mem, acum_ms, risc_usd, orizont_h) -> int:
    """Intrările noi ale contului principal (de la T0), cu informația de la intrare. Scrise o dată."""
    T0 = _meta(c, "T0")
    if T0 is None:
        T0 = (int(acum_ms) // H + 1) * H; _pune(c, "T0", T0)
        _pune(c, "protocol", {"versiune": VERSIUNE, "T0_ms": T0, "capital": CAPITAL, "risc_usd": risc_usd, "prag_B_pb": PRAG_B_PB,
                              "factor_stop": FACTOR_STOP, "orizont_h": orizont_h, "portofolii": list(PORTOFOLII)})
    n = 0
    for tid, sym, side, ets, stop0, why in mem.execute("SELECT id, symbol, side, entry_ts, stop, why FROM trades WHERE mode = 'simulare' AND entry_ts >= ? "
                                                       "AND entry_ts <= ? ORDER BY id", (T0, int(acum_ms))).fetchall():
        if c.execute("SELECT 1 FROM lo_intrari WHERE trade_id = ?", (tid,)).fetchone(): continue
        sens = 1 if side == "long" else -1
        x = mem.execute("SELECT pret_executie, cantitate FROM executii WHERE mod = 'simulare' AND trade_id = ? AND faza = 'intrare' ORDER BY ts, rowid LIMIT 1",
                        (tid,)).fetchone() if _exista(mem, "executii") else None
        it = mem.execute("SELECT risc_usd, cantitate FROM m15_intentii WHERE trade_id = ?", (tid,)).fetchall() if _exista(mem, "m15_intentii") else []
        est, sursa = None, None
        if _exista(mem, "m43_legatura"):
            r = mem.execute("SELECT e_net_inainte_plafon FROM m43_legatura WHERE trade_id = ?", (tid,)).fetchall()
            if len(r) == 1 and r[0][0] is not None: est, sursa = float(r[0][0]), "m43"
        if est is None and _exista(mem, "m23_enet"):
            r = mem.execute("SELECT e_net, miscare_pb FROM m23_enet WHERE trade_id = ?", (tid,)).fetchall()
            if len(r) == 1 and r[0][0] is not None and r[0][1] is not None: est, sursa = float(r[0][0]), "m23 (cu descompunere)"
        lipsa = None
        if not x or not x[0] or not x[1]: lipsa = "fără execuție de intrare"
        elif len(it) != 1 or not it[0][0] or it[0][0] <= 0: lipsa = "risc inițial nedocumentat (fără intenție unică)"
        elif abs(float(it[0][1]) - float(x[1])) > 1e-9 * max(1.0, float(x[1])): lipsa = "cantitatea inițială ≠ intenția"
        elif not stop0: lipsa = "fără stop inițial"
        risc = float(it[0][0]) if len(it) == 1 and it[0][0] else None
        k = risc_usd / risc if (lipsa is None and risc) else None
        c.execute("INSERT INTO lo_intrari VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (tid, sym, sens, int(ets), int(acum_ms), float(x[0]) if x else None, float(x[1]) if x else None, float(stop0) if stop0 else None,
                   risc, est, sursa, _clasa(why), int(orizont_h * H), k, lipsa))
        for port in PORTOFOLII:
            dec, mot, q, st = "intrare", None, (float(x[1]) if x else None), (float(stop0) if stop0 else None)
            if lipsa: dec, mot = "date insuficiente", lipsa
            elif port == "B" and est is not None and est < PRAG_B_PB: dec, mot = "refuz", f"estimarea dinaintea plafonului {est:+.1f} pb < {PRAG_B_PB:.0f} pb"
            elif port in ("A_mic", "stop_1_25"):
                pin = float(x[0]); d0 = abs(pin - float(stop0)) / pin; cst = 2 * (FEE + SLIP) + SALT
                f = (d0 + cst) / (FACTOR_STOP * d0 + cst) if d0 > 0 else None
                if f is None: dec, mot = "date insuficiente", "distanța stopului nulă"
                else:
                    q = float(x[1]) * f
                    if port == "stop_1_25": st = pin - sens * FACTOR_STOP * d0 * pin
            c.execute("INSERT INTO lo_decizii VALUES (?,?,?,?,?,?,?)", (tid, port, dec, mot, int(acum_ms), q, st))
        n += 1
    c.commit()
    return n


def _traseu(mem, sym, sens, t_in, pin, q, stop, sfarsit, acum_ms):
    """Pe 1 minut, de la primul minut întreg după intrare până la sfârșit. → dict sau None (date insuficiente)."""
    rr = mem.execute("SELECT ts, o, h, l, c FROM candles_1m WHERE symbol = ? AND ts >= ? AND ts + 60000 <= ? ORDER BY ts",
                     (sym, (int(t_in) // M + 1) * M, int(sfarsit))).fetchall()
    if not rr or rr[-1][0] + M < int(sfarsit) - 2 * M: return None
    iesire, ts_x, motiv = None, None, "orizont"
    for ts, o, h, l, cl in rr:
        if (sens > 0 and o <= stop) or (sens < 0 and o >= stop): iesire, ts_x, motiv = o, ts, "stop (gap)"; break
        if (sens > 0 and l <= stop) or (sens < 0 and h >= stop): iesire, ts_x, motiv = stop * (1 - sens * SLIP), ts + M, "stop"; break
    if iesire is None: iesire, ts_x = rr[-1][4], rr[-1][0] + M
    brut = sens * q * (iesire - pin); com = -(q * pin + q * iesire) * FEE
    fin, lipsa = 0.0, 0
    segm = CF.segmente(int(t_in), int(ts_x))
    if segm:
        rates = dict(mem.execute("SELECT ts, rate FROM funding WHERE symbol = ? AND ts BETWEEN ? AND ? AND ts <= ?", (sym, segm[0][0], segm[-1][0], int(acum_ms))).fetchall())
        for L, fr in segm:
            r = rates.get(L)
            if r is None: lipsa += 1
            else: fin += -sens * q * pin * float(r) * fr
    return {"ts_iesire": ts_x, "pret_iesire": iesire, "motiv": motiv, "brut": brut, "comisioane": com, "finantare": fin, "lipsa": lipsa, "rr": rr}


def deconteaza(c, mem, acum_ms) -> int:
    n = 0
    asteapta = [r[0] for r in c.execute("SELECT DISTINCT d.trade_id FROM lo_decizii d LEFT JOIN lo_rezultate r ON r.trade_id = d.trade_id AND r.portofoliu = d.portofoliu "
                                        "WHERE r.trade_id IS NULL AND d.decizie != 'date insuficiente' AND d.portofoliu IN ('politica_actuala', 'B')").fetchall()]
    ep = {e["id"]: e for e in SN.colecteaza(mem, int(acum_ms), set(asteapta))} if asteapta else {}
    for row in c.execute("SELECT i.trade_id, i.simbol, i.sens, i.ts_intrare, i.pret_intrare, i.orizont_ms, i.k, d.portofoliu, d.decizie, d.cantitate, d.stop "
                         "FROM lo_intrari i JOIN lo_decizii d ON d.trade_id = i.trade_id LEFT JOIN lo_rezultate r ON r.trade_id = d.trade_id "
                         "AND r.portofoliu = d.portofoliu WHERE r.trade_id IS NULL AND d.decizie != 'date insuficiente'").fetchall():
        tid, sym, sens, t_in, pin, oriz, k, port, dec, q, st = row
        ipotetic = dec != "intrare"
        if port in ("politica_actuala", "B"):
            e = ep.get(tid)
            if e is None or not e["eligibil_lectie"]: continue                    # deschisă sau încă necomparabilă: fără credit, în așteptare
            net = e["net"]
            c.execute("INSERT OR IGNORE INTO lo_rezultate VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (tid, port, int(acum_ms), "matur" + (" (ipotetic)" if ipotetic else ""), None, e["t_iesire"], None, e["brut"], e["comisioane"], e["finantare"],
                       net, net * k, "M43-net (eligibil la ora evaluării)"))
            n += 1; continue
        sf = int(t_in) + int(oriz)
        if int(acum_ms) < sf + 5 * M: continue
        t = _traseu(mem, sym, sens, t_in, pin, q, st, sf, acum_ms)
        if t is None:
            if int(acum_ms) > sf + 2 * H:
                c.execute("INSERT INTO lo_rezultate (trade_id, portofoliu, ts, stare, motiv) VALUES (?,?,?,?,?)", (tid, port, int(acum_ms), "date insuficiente", "lumânări de 1 minut lipsă"))
            continue
        net = t["brut"] + t["comisioane"] + t["finantare"]
        c.execute("INSERT INTO lo_rezultate VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (tid, port, int(acum_ms), "matur" if not t["lipsa"] else "incomplet", t["motiv"], t["ts_iesire"], t["pret_iesire"], t["brut"], t["comisioane"],
                   t["finantare"], net, net * k, "1 minut"))
        if port == "A_traseu":
            for nume, dt in (("5m", 5 * M), ("15m", 15 * M), ("60m", 60 * M), ("6h", 6 * H)):
                b = [r for r in t["rr"] if r[0] + M >= int(t_in) + dt] or ([t["rr"][-1]] if dt >= int(oriz) - M else [])   # 6 h = ultima bară întreagă
                if b: c.execute("INSERT OR IGNORE INTO lo_diagnostice VALUES (?,?,?,?)", (tid, nume, b[0][0] + M, sens * (b[0][4] - pin) / pin * 1e4))
        n += 1
    c.commit()
    return n


def pas(cale_memorie, cale_db, acum_ms, risc_usd=100.0, orizont_h=6) -> dict:
    c = _deschide(cale_db)
    mem = sqlite3.connect(f"file:{Path(cale_memorie).as_posix()}?mode=ro", uri=True, timeout=30)
    try:
        return {"noi": inregistreaza(c, mem, acum_ms, risc_usd, orizont_h), "decontate": deconteaza(c, mem, acum_ms), "T0": _meta(c, "T0")}
    finally:
        mem.close(); c.close()


def rezumat(cale_db, acum_ms=None) -> dict:
    acum = int(time.time() * 1000) if acum_ms is None else int(acum_ms)
    f = Path(cale_db)
    if not f.exists(): return {"versiune": VERSIUNE, "stare": "neînceput"}
    c = sqlite3.connect(f"file:{f.as_posix()}?mode=ro", uri=True, timeout=30)
    try:
        out = {"versiune": VERSIUNE, "calculat_la": acum, "T0_ms": _meta(c, "T0"), "intrari": c.execute("SELECT COUNT(*) FROM lo_intrari").fetchone()[0],
               "date_insuficiente": c.execute("SELECT COUNT(*) FROM lo_intrari WHERE motiv_lipsa IS NOT NULL").fetchone()[0], "ferestre": {},
               "nota": "Decizii scrise o dată, cu informația de la intrare; rezultate numai mature (jurnal complet / traseu pe 1 minut complet). "
                       "Ipoteticele (refuzurile lui B) sunt separate. Retrospectiv înainte de T0: nimic; totul aici e prospectiv."}
        for nume, de_la in (("de la T0", 0), ("24 h", acum - 24 * H), ("72 h", acum - 72 * H)):
            fer = {}
            for port in PORTOFOLII:
                rr = c.execute("SELECT d.decizie, r.stare, r.net_virtual FROM lo_decizii d JOIN lo_intrari i ON i.trade_id = d.trade_id LEFT JOIN lo_rezultate r "
                               "ON r.trade_id = d.trade_id AND r.portofoliu = d.portofoliu AND r.ts <= ? WHERE d.portofoliu = ? AND i.ts_intrare >= ? AND i.ts_scriere <= ?",
                               (acum, port, de_la, acum)).fetchall()
                acc = [r for r in rr if r[0] == "intrare"]; ref = [r for r in rr if r[0] == "refuz"]
                mat = [r[2] for r in acc if r[1] == "matur" and r[2] is not None]
                mref = [r[2] for r in ref if r[1] and r[1].startswith("matur") and r[2] is not None]
                fer[port] = {"decizii": len(rr), "acceptate": len(acc), "refuzate": len(ref), "mature": len(mat), "in_asteptare": sum(1 for r in acc if r[1] is None),
                             "refuzuri_comparabile": len(mref),
                             "net_virtual_usd": round(math.fsum(mat), 4) if mat else (0.0 if not acc else None),
                             "pe_plus_pct": round(100 * sum(x > 0 for x in mat) / len(mat), 1) if mat else None,
                             "pierderi_evitate_usd": round(-math.fsum(x for x in mref if x < 0), 4) if mref else None,
                             "castiguri_ratate_usd": round(math.fsum(x for x in mref if x > 0), 4) if mref else None}
            ids = lambda p: {t: v for t, v in c.execute("SELECT r.trade_id, r.net_virtual FROM lo_rezultate r JOIN lo_intrari i ON i.trade_id = r.trade_id "
                                                         "WHERE r.portofoliu = ? AND r.stare = 'matur' AND i.ts_intrare >= ? AND r.ts <= ?", (p, de_la, acum))}
            a, am, s = ids("A_traseu"), ids("A_mic"), ids("stop_1_25"); comune = set(a) & set(am) & set(s)
            fer["descompunere_stop"] = {"perechi": len(comune), "marime_usd": round(math.fsum(am[t] - a[t] for t in comune), 4),
                                       "mutarea_stopului_usd": round(math.fsum(s[t] - am[t] for t in comune), 4),
                                       "total_usd": round(math.fsum(s[t] - a[t] for t in comune), 4)} if comune else {"perechi": 0}
            # [R07/Net §3] diagnostic, nu prag: aceleași rezultate mature, separat pentru intrările ≥ 500 USD noțional inițial
            mare = {t for t, n in c.execute("SELECT trade_id, pret_intrare * cantitate FROM lo_intrari WHERE ts_intrare >= ? AND ts_scriere <= ?", (de_la, acum))
                    if n is not None and n >= PRAG_NOTIONAL_USD}
            g5 = {}
            for port in ("politica_actuala", "B"):
                rr = c.execute("SELECT r.trade_id, d.decizie, r.net_virtual FROM lo_rezultate r JOIN lo_decizii d ON d.trade_id = r.trade_id AND d.portofoliu = r.portofoliu "
                               "JOIN lo_intrari i ON i.trade_id = r.trade_id WHERE r.portofoliu = ? AND r.stare LIKE 'matur%' AND r.net_virtual IS NOT NULL "
                               "AND i.ts_intrare >= ? AND r.ts <= ?", (port, de_la, acum)).fetchall()
                for grup, sel in (("ge_500", lambda t: t in mare), ("sub_500", lambda t: t not in mare)):
                    acc = [v for t, dd, v in rr if sel(t) and dd == "intrare"]; ref = [v for t, dd, v in rr if sel(t) and dd == "refuz"]
                    g5.setdefault(grup, {})[port] = {"mature": len(acc), "net_virtual_usd": round(math.fsum(acc), 4) if acc else 0.0, "refuzuri_comparabile": len(ref),
                                                    "net_refuzuri_usd": round(math.fsum(ref), 4) if ref else 0.0}
            # [TAI-10H H03] intrările fără estimare M43 / M23 cu descompunere: B-oglindă le acceptă implicit, B istoric ar fi folosit textul
            # sau M23 fără miscare_pb → pentru ele cele două serii pot diferi; numărul lor arată dacă paritatea se mai ține
            fer["B_fara_estimare"] = c.execute("SELECT COUNT(*) FROM lo_intrari WHERE sursa_est IS NULL AND motiv_lipsa IS NULL AND ts_intrare >= ? AND ts_scriere <= ?",
                                               (de_la, acum)).fetchone()[0]
            fer["grup_notional_500"] = {"prag_usd": PRAG_NOTIONAL_USD, "intrari_ge_500": len(mare), **g5,
                                        "nota": "diagnostic: noționalul inițial = prețul × cantitatea primei execuții; nu schimbă nicio decizie"}
            pa, pt = ids("politica_actuala"), a; cp = set(pa) & set(pt)
            fer["control_simulator"] = {"perechi": len(cp), "real_usd": round(math.fsum(pa[t] for t in cp), 4), "traseu_usd": round(math.fsum(pt[t] for t in cp), 4)} if cp else {"perechi": 0}
            out["ferestre"][nume] = fer
        return out
    finally:
        c.close()


def raspuns(data_dir) -> dict:
    f = Path(data_dir) / FISIER_JSON
    if not f.exists(): return {"versiune": VERSIUNE, "stare": "în așteptare: firul motorului scrie primul rezumat"}
    try: return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError) as ex: return {"versiune": VERSIUNE, "eroare": type(ex).__name__}


def ruleaza(engine, data_dir, perioada_s: float = 60.0, oprire: threading.Event | None = None):
    """Pornit de motor (steagul LABORATOR_OGLINDA): un pas pe minut, rezumatul la 5 minute; erorile se notează local."""
    db = Path(data_dir) / FISIER_DB; vazute = {}; ultim = 0.0
    s = getattr(engine, "s", None) or {}
    try: risc_usd = CAPITAL * float(s.get("risc_pe_tranzactie_pct", 1.0)) / 100.0
    except Exception: risc_usd = 100.0  # noqa: BLE001
    try: oriz = int(s.get("orizont_bare", 6) or 6)
    except Exception: oriz = 6  # noqa: BLE001
    while not (oprire and oprire.is_set()):
        try:
            pas(engine.store.path, db, int(time.time() * 1000), risc_usd, oriz)
            if time.time() - ultim >= 300:
                r = rezumat(db); f = Path(data_dir) / FISIER_JSON; tmp = f.with_suffix(".tmp")
                tmp.write_text(json.dumps(r, ensure_ascii=False, default=str), encoding="utf-8"); tmp.replace(f); ultim = time.time()
        except Exception as ex:  # noqa: BLE001
            k = f"{type(ex).__name__}: {str(ex)[:160]}"
            if time.time() - vazute.get(k, 0) > 600:
                vazute[k] = time.time()
                try: engine.store.log(f"laborator_oglinda: {k}", "warn")
                except Exception: pass  # noqa: BLE001
        if oprire: oprire.wait(perioada_s)
        else: time.sleep(perioada_s)
