"""TAI-SCALP-01 secț. 10 — registrul de predicții cu rezultate întârziate (învățare fără privit în viitor).

  * fiecare predicție se scrie ÎNAINTE de rezultat, cu ID unic, intrările ei și versiunea costurilor;
  * se evaluează O SINGURĂ DATĂ, la scadență, pe barele de 1 minut de după; rândurile nu se pot modifica sau șterge;
  * semnalele refuzate (costul depășește avantajul măsurat) se păstrează și se evaluează la fel — „ce ar fi fost dacă intram”;
  * bază proprie (`date/scalp/registru.db`); memoria aplicației se deschide numai pentru citire; nu trimite ordine, nu
    intră în decizia aplicației, nu rescrie cod și nu-și schimbă singur regulile sau evaluatorul;
  * pornește numai dacă există fișierul `SCALP_REGISTRU` în rădăcina aplicației.
"""
import calendar
import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from . import scalp_reguli as R

VERSIUNE = "scalp-registru-2"
COST_VERSIUNE = "c21-v1"                 # 21 pb dus-întors la piață; 12,5 pb cu intrare pe limită
COST_TAKER, COST_MAKER = 21.0, 12.5
N_PIETE, BARE, INTARZIERE_MAX_S, MIN = 20, 320, 90, 60
SCADENTA_S = (R.MAX_BARE + 3) * MIN
LATENTA_S = 1.0                          # [ASTRA 02 §6] întârzierea de execuție după scrierea predicției
# Felurile evaluării. „taker”/„maker” (versiunea 1) intră la deschiderea barei de după semnal, b.o[1] — un preț de DINAINTEA
# scrierii predicției (ts_scris e cu câteva secunde după închiderea barei), deci neaccesibil atunci; se păstrează pentru istoric.
# „taker_dupa”/„maker_dupa”: numai deschiderea barei care începe după ts_scris + latență (aproximare cu bare, marcată ca atare),
# iar ordinul limită se pune la scriere și se socotește numai în barele de după aceea.
FELURI = {"taker": "taker_dupa", "maker": "maker_dupa", "taker_inainte": "taker", "maker_inainte": "maker"}

_SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS predictii (id TEXT PRIMARY KEY, ts_scris REAL, ts_bara INTEGER, simbol TEXT, regula TEXT, directie INTEGER,
  pret_decizie REAL, bid REAL, ask REAL, spread_pb REAL, stop REAL, raport REAL, prognoza_bruta_pb REAL, cost_pb REAL, cost_versiune TEXT,
  net_estimat_pb REAL, decizie TEXT, motiv TEXT, intrari TEXT, scadenta_ts INTEGER, versiune TEXT, UNIQUE (simbol, regula, ts_bara));
CREATE TABLE IF NOT EXISTS evaluari (id TEXT, fel TEXT, ts_evaluat REAL, executat INTEGER, pret_intrare REAL, brut_pb REAL, cost_pb REAL,
  net_pb REAL, motiv TEXT, bare INTEGER, PRIMARY KEY (id, fel));
CREATE TABLE IF NOT EXISTS stare (cheie TEXT PRIMARY KEY, valoare TEXT);
CREATE INDEX IF NOT EXISTS ix_predictii_ts ON predictii (ts_bara);
CREATE TRIGGER IF NOT EXISTS predictii_fara_modificare BEFORE UPDATE ON predictii BEGIN SELECT RAISE(ABORT, 'predictiile nu se modifica'); END;
CREATE TRIGGER IF NOT EXISTS predictii_fara_stergere BEFORE DELETE ON predictii BEGIN SELECT RAISE(ABORT, 'predictiile nu se sterg'); END;
CREATE TRIGGER IF NOT EXISTS evaluari_fara_modificare BEFORE UPDATE ON evaluari BEGIN SELECT RAISE(ABORT, 'o predictie se evalueaza o singura data'); END;
CREATE TRIGGER IF NOT EXISTS evaluari_fara_stergere BEFORE DELETE ON evaluari BEGIN SELECT RAISE(ABORT, 'evaluarile nu se sterg'); END;
"""
_lock = threading.Lock()


def activ(radacina) -> bool:
    return (Path(radacina) / "SCALP_REGISTRU").exists()


def _prognoze() -> dict:
    """Mișcarea brută medie măsurată pe fiecare regulă și direcție (dezvoltare, 1 minut) — din fișierul de rezultate."""
    try:
        return json.loads((Path(__file__).parent / "static" / "scalp_rezultate.json").read_text(encoding="utf-8")).get("prognoza_pb", {})
    except Exception:  # noqa: BLE001 — fără fișier: nicio prognoză, deci totul se refuză cu motivul spus
        return {}


def baza(data_dir):
    d = Path(data_dir) / "scalp"; d.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(d / "registru.db"), timeout=10, check_same_thread=False)
    con.executescript(_SCHEMA)
    return con


def _stare(con, cheie, val=None):
    if val is None:
        r = con.execute("SELECT valoare FROM stare WHERE cheie = ?", (cheie,)).fetchone()
        return r[0] if r else None
    con.execute("INSERT INTO stare VALUES (?, ?) ON CONFLICT(cheie) DO UPDATE SET valoare = excluded.valoare", (cheie, str(val)))


def _bare(mem, simbol, de_la_s, pana_la_s):
    rr = mem.execute("SELECT ts, o, h, l, c, v FROM candles_1m WHERE symbol = ? AND ts >= ? AND ts < ? ORDER BY ts", (simbol, de_la_s * 1000, pana_la_s * 1000)).fetchall()
    rr = [r for r in rr if r[1] and r[2] and r[3] and r[4] and r[4] > 0 and r[2] >= r[3]]
    return R.Bare([int(r[0] // 1000) for r in rr], [float(r[1]) for r in rr], [float(r[2]) for r in rr], [float(r[3]) for r in rr],
                  [float(r[4]) for r in rr], [float(r[5] or 0) for r in rr], MIN)


def _cotatie(data_dir, simbol, acum):
    """Ultima cotație a colectorului (cel mult 15 s vechime) → (bid, ask) sau (None, None). Numai citire."""
    f = Path(data_dir) / "scalp" / "zi" / (time.strftime("%Y-%m-%d", time.gmtime(acum)) + ".db")
    if not f.exists(): return None, None
    try:
        c = sqlite3.connect(f"file:{f.as_posix()}?mode=ro", uri=True, timeout=2)
        try:
            r = c.execute("SELECT bid, ask FROM l1 WHERE simbol = ? AND sec <= ? AND sec >= ? ORDER BY sec DESC LIMIT 1", (simbol, int(acum), int(acum) - 15)).fetchone()
        finally:
            c.close()
        return (r[0], r[1]) if r and r[0] and r[1] and r[1] >= r[0] > 0 else (None, None)
    except Exception:  # noqa: BLE001
        return None, None


def _piete(con, mem, acum):
    v = _stare(con, "piete"); la = float(_stare(con, "piete_la") or 0)
    if v and acum - la < 3600: return json.loads(v)
    rr = mem.execute("SELECT symbol, SUM(v > 0) FROM candles_1m WHERE ts >= ? AND symbol NOT LIKE '%-2%' GROUP BY symbol ORDER BY 2 DESC LIMIT ?",
                     (int(acum - 86400) * 1000, N_PIETE)).fetchall()
    p = [r[0] for r in rr if r[1]]
    _stare(con, "piete", json.dumps(p)); _stare(con, "piete_la", acum)
    return p


def pas(con, mem, data_dir, acum: float, prognoze=None) -> dict:
    """Scrie predicțiile barelor de 1 minut abia închise. Nu scrie nimic despre trecut: prima rulare numai notează pornirea."""
    prognoze = _prognoze() if prognoze is None else prognoze
    out = {"scrise": 0, "sarite_intarziate": 0}
    with _lock:
        if _stare(con, "pornit") is None:
            _stare(con, "pornit", acum); con.commit()
        pornit = float(_stare(con, "pornit"))
        for sym in _piete(con, mem, acum):
            b = _bare(mem, sym, int(acum) - BARE * MIN, int(acum))
            ult = int(_stare(con, "ultim:" + sym) or 0)
            for i in range(b.n - 1, 100, -1):                    # numai ultima bară închisă, nevăzută
                if b.ts[i] + MIN > acum: continue
                if b.ts[i] <= ult or b.ts[i] < pornit: break
                _stare(con, "ultim:" + sym, b.ts[i])
                if acum - (b.ts[i] + MIN) > INTARZIERE_MAX_S:    # bara a ajuns târziu: rezultatul poate fi deja cunoscut → nu se scrie
                    out["sarite_intarziate"] += 1; break
                bt = R.Bare(b.ts[:i + 1], b.o[:i + 1], b.h[:i + 1], b.l[:i + 1], b.c[:i + 1], b.v[:i + 1], MIN)
                I = R.Ind(bt); bid = ask = None; citita = False
                for reg, (f, raport, _s) in R.REGULI.items():
                    d, s = f(i, bt, I)
                    if not d: continue
                    if s is None:
                        if not I.atr[i]: continue
                        s = 2 * I.atr[i]
                    if s <= 0: continue
                    if con.execute("SELECT 1 FROM predictii WHERE simbol = ? AND regula = ? AND ts_bara > ? LIMIT 1", (sym, reg, b.ts[i] - R.PAUZA * MIN)).fetchone(): continue
                    if not citita: bid, ask = _cotatie(data_dir, sym, acum); citita = True
                    pr = (prognoze.get(reg) or {}).get("L" if d > 0 else "S")
                    net = None if pr is None else pr - COST_TAKER
                    intra = net is not None and net > 0
                    motiv = ("nu există o prognoză măsurată pentru regulă" if pr is None else
                             f"mișcarea brută măsurată {pr:+.2f} pb − cost {COST_TAKER:.0f} pb = {net:+.2f} pb" + ("" if intra else " → costul nu e acoperit"))
                    intrari = {"stop_pb": round(s / b.c[i] * 1e4, 2), "tinta_pb": round(raport * s / b.c[i] * 1e4, 2), "atr": I.atr[i], "ma20": I.ma20[i], "ma50": I.ma50[i],
                               "ma100": I.ma100[i], "rsi14": I.rsi14[i], "stoh": I.stoh[i], "adx": I.adx[i], "vwap": I.vwap[i], "volum": b.v[i], "intarziere_s": round(acum - b.ts[i] - MIN, 1)}
                    con.execute("INSERT OR IGNORE INTO predictii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                (uuid.uuid4().hex, acum, b.ts[i], sym, reg, d, b.c[i], bid, ask, (ask - bid) / b.c[i] * 1e4 if bid and ask else None, s, raport,
                                 pr, COST_TAKER, COST_VERSIUNE, net, "intra" if intra else "refuzat", motiv, json.dumps(intrari), b.ts[i] + MIN + SCADENTA_S, VERSIUNE))
                    out["scrise"] += 1
                break
        if out["sarite_intarziate"]: _stare(con, "sarite_intarziate", int(_stare(con, "sarite_intarziate") or 0) + out["sarite_intarziate"])
        _stare(con, "ultimul_pas", acum); con.commit()
    return out


def _evalueaza_dupa(b, ts_scris: float, d: int, stop: float, raport: float, pret_decizie: float) -> list:
    """Intrare numai după scriere: deschiderea primei bare care începe la ts_scris + latență sau mai târziu. Limita (prețul deciziei)
    e valabilă 3 bare de atunci și se execută numai la trecere strictă. Niciun maxim/minim de dinainte de intrare."""
    k = next((j for j in range(b.n) if b.ts[j] >= ts_scris + LATENTA_S), None)
    if k is None or k + 6 >= b.n or b.o[k] <= 0:
        return [("taker_dupa", 0, None, None, None, None, "lipsesc barele de după scriere", b.n), ("maker_dupa", 0, None, None, None, None, "lipsesc barele de după scriere", b.n)]
    p = b.o[k]; brut, motiv, nb = R.iesire(b, k, p, d, stop, raport)
    out = [("taker_dupa", 1, p, brut, COST_TAKER, brut - COST_TAKER, f"{motiv} · intrare la deschiderea barei de după scriere (aproximare cu bare)", nb)]
    lim, pa = pret_decizie, None
    for j in range(k, k + 3):
        if (b.l[j] < lim) if d > 0 else (b.h[j] > lim):
            pa = R.iesire(b, j, lim, d, stop, raport, pasiv=True)[0] if j + 1 < b.n else None
            break
    out.append(("maker_dupa", 0, None, None, None, None, "limita nu a fost trecută în 3 minute de la scriere", b.n) if pa is None else
               ("maker_dupa", 1, lim, pa, COST_MAKER, pa - COST_MAKER, "limită executată după scriere", None))
    return out


def evalueaza(con, mem, acum: float) -> int:
    """Evaluează o singură dată, pe fiecare fel, predicțiile ajunse la scadență: la piață (taker) și cu intrare pe limită (maker),
    în varianta corectă (după scriere) și în varianta veche (b.o[1], păstrată pentru istoric)."""
    n = 0
    with _lock:
        rr = con.execute("SELECT p.id, p.ts_bara, p.ts_scris, p.simbol, p.directie, p.stop, p.raport, p.pret_decizie, "
                         "EXISTS (SELECT 1 FROM evaluari v WHERE v.id = p.id AND v.fel = 'taker') FROM predictii p "
                         "LEFT JOIN evaluari e ON e.id = p.id AND e.fel = 'taker_dupa' "
                         "WHERE e.id IS NULL AND p.scadenta_ts <= ? ORDER BY p.ts_bara LIMIT 500", (int(acum),)).fetchall()
        for pid, ts, ts_scris, sym, d, stop, raport, pret_dec, are_vechi in rr:
            b = _bare(mem, sym, ts, ts + SCADENTA_S + 2 * MIN)
            if not are_vechi:
                m = R.masoara(b, [(0, d, stop)], raport) if b.n >= 8 and b.ts[0] == ts and b.ts[1] == ts + MIN else []
                if not m:
                    for fel in ("taker", "maker"):
                        con.execute("INSERT OR IGNORE INTO evaluari VALUES (?,?,?,?,?,?,?,?,?,?)", (pid, fel, acum, 0, None, None, None, None, "lipsesc barele de după semnal", b.n))
                else:
                    x = m[0]
                    con.execute("INSERT OR IGNORE INTO evaluari VALUES (?,?,?,?,?,?,?,?,?,?)", (pid, "taker", acum, 1, b.o[1], x["im"], COST_TAKER, x["im"] - COST_TAKER, x["motiv"], x["bare"]))
                    if x["pa"] is None:
                        con.execute("INSERT OR IGNORE INTO evaluari VALUES (?,?,?,?,?,?,?,?,?,?)", (pid, "maker", acum, 0, None, None, None, None, "limita nu a fost trecută în 3 minute", b.n))
                    else:
                        con.execute("INSERT OR IGNORE INTO evaluari VALUES (?,?,?,?,?,?,?,?,?,?)", (pid, "maker", acum, 1, b.c[0], x["pa"], COST_MAKER, x["pa"] - COST_MAKER, "limită executată", None))
            ok = b.n >= 8 and b.ts[0] == ts
            for fel, ex, pin, brut, cost, net, motiv, nb in (_evalueaza_dupa(b, float(ts_scris), d, stop, raport, pret_dec) if ok else
                                                           [(f, 0, None, None, None, None, "lipsesc barele de după semnal", b.n) for f in ("taker_dupa", "maker_dupa")]):
                con.execute("INSERT OR IGNORE INTO evaluari VALUES (?,?,?,?,?,?,?,?,?,?)", (pid, fel, acum, ex, pin, brut, cost, net, motiv, nb))
            n += 1
        con.commit()
    return n


# ---------------------------------------------------------------- ora României (fără baza de fusuri, care lipsește pe Windows)
def _ultima_duminica(an, luna):
    z = calendar.monthrange(an, luna)[1]
    while calendar.weekday(an, luna, z) != 6: z -= 1
    return calendar.timegm((an, luna, z, 1, 0, 0))               # schimbarea orei: 01:00 UTC


def decalaj_ro(ts: float) -> int:
    an = time.gmtime(ts).tm_year
    return 3 * 3600 if _ultima_duminica(an, 3) <= ts < _ultima_duminica(an, 10) else 2 * 3600


def inceput_zi_ro(ts: float) -> int:
    d = decalaj_ro(ts); return int((ts + d) // 86400 * 86400 - d)


def ora_ro(ts) -> str:
    return time.strftime("%d.%m %H:%M", time.gmtime(ts + decalaj_ro(ts))) if ts else "—"


def rezumat(con, acum: float, perioada="azi", de_la=None, pana_la=None, simbol="", directie="", fel="taker", limita=400) -> dict:
    fel = FELURI.get(fel, "taker_dupa")
    if de_la is None:
        z = inceput_zi_ro(acum); de_la = {"azi": z, "7": z - 6 * 86400, "30": z - 29 * 86400}.get(str(perioada), z)
    pana_la = acum + 1 if pana_la is None else pana_la
    cond, par = ["p.ts_bara >= ?", "p.ts_bara < ?"], [int(de_la), int(pana_la)]
    if simbol: cond.append("p.simbol = ?"); par.append(simbol)
    if directie in ("LONG", "SHORT"): cond.append("p.directie = ?"); par.append(1 if directie == "LONG" else -1)
    unde = " AND ".join(cond)
    baza_sql = f"FROM predictii p LEFT JOIN evaluari e ON e.id = p.id AND e.fel = '{fel}' WHERE {unde}"
    def grup(col):
        return [{"cheie": r[0], "predictii": r[1], "evaluate": r[2] or 0, "executate": r[3] or 0, "castigate": r[4] or 0,
                 "brut_pb": round(r[5], 1) if r[5] is not None else None, "net_pb": round(r[6], 1) if r[6] is not None else None,
                 "net_usd_la_1000": round(r[6] / 10, 2) if r[6] is not None else None}
                for r in con.execute(f"SELECT {col}, COUNT(*), SUM(e.id IS NOT NULL), SUM(e.executat = 1), SUM(e.net_pb > 0), SUM(e.brut_pb), SUM(e.net_pb) {baza_sql} GROUP BY 1 ORDER BY 2 DESC", par)]
    randuri = [dict(zip(("id", "ts_bara", "simbol", "regula", "directie", "pret_decizie", "bid", "ask", "spread_pb", "prognoza_bruta_pb", "cost_pb", "cost_versiune", "net_estimat_pb",
                         "decizie", "motiv", "intrari", "scadenta_ts", "executat", "pret_intrare", "brut_pb", "cost_real_pb", "net_pb", "motiv_iesire", "ts_evaluat"), r))
               for r in con.execute("SELECT p.id, p.ts_bara, p.simbol, p.regula, p.directie, p.pret_decizie, p.bid, p.ask, p.spread_pb, p.prognoza_bruta_pb, p.cost_pb, p.cost_versiune, "
                                    "p.net_estimat_pb, p.decizie, p.motiv, p.intrari, p.scadenta_ts, e.executat, e.pret_intrare, e.brut_pb, e.cost_pb, e.net_pb, e.motiv, e.ts_evaluat "
                                    f"{baza_sql} ORDER BY p.ts_bara DESC LIMIT ?", par + [int(limita)])]
    for r in randuri:
        r["ora"] = ora_ro(r["ts_bara"] + MIN); r["directie"] = "LONG" if r["directie"] > 0 else "SHORT"
        try: r["intrari"] = json.loads(r["intrari"] or "{}")
        except Exception: r["intrari"] = {}  # noqa: BLE001
    return {"de_la": int(de_la), "pana_la": int(pana_la), "de_la_ro": ora_ro(de_la), "pana_la_ro": ora_ro(pana_la), "fel": fel,
            "total": (grup("'toate'") or [{"cheie": "toate", "predictii": 0, "evaluate": 0, "executate": 0, "castigate": 0, "brut_pb": None, "net_pb": None, "net_usd_la_1000": None}])[0],
            "pe_decizie": grup("p.decizie"), "pe_directie": grup("CASE WHEN p.directie > 0 THEN 'LONG' ELSE 'SHORT' END"), "pe_regula": grup("p.regula"),
            "pe_simbol": grup("p.simbol"), "randuri": randuri, "limita": int(limita)}


def raspuns(data_dir, radacina, **filtre) -> dict:
    """Pentru pagina „Scalping”. Numai citire. Când nu sunt date spune cauza exactă."""
    acum = time.time(); out = {"versiune": VERSIUNE, "simulat": True, "acum": acum, "acum_ro": ora_ro(acum), "cost_versiune": COST_VERSIUNE,
                               "cost_taker_pb": COST_TAKER, "cost_maker_pb": COST_MAKER, "activ": activ(radacina)}
    f = Path(data_dir) / "scalp" / "registru.db"
    if not f.exists():
        out["cauza"] = ("Registrul de predicții nu a pornit încă: " + ("aplicația trebuie repornită după instalare." if out["activ"] else "lipsește fișierul SCALP_REGISTRU."))
        return out
    con = sqlite3.connect(f"file:{f.as_posix()}?mode=ro", uri=True, timeout=5)
    try:
        st = dict(con.execute("SELECT cheie, valoare FROM stare WHERE cheie IN ('pornit', 'ultimul_pas', 'piete', 'sarite_intarziate', 'ultima_eroare')").fetchall())
        out["pornit_ro"] = ora_ro(float(st["pornit"])) if st.get("pornit") else None
        out["ultimul_pas_s"] = round(acum - float(st["ultimul_pas"]), 0) if st.get("ultimul_pas") else None
        out["piete"] = json.loads(st.get("piete") or "[]")
        out["sarite_intarziate"] = int(st.get("sarite_intarziate") or 0); out["ultima_eroare"] = st.get("ultima_eroare")
        out["in_asteptare"] = con.execute("SELECT COUNT(*) FROM predictii p LEFT JOIN evaluari e ON e.id = p.id WHERE e.id IS NULL").fetchone()[0]
        out["rezumat"] = rezumat(con, acum, **filtre)
        t = out["rezumat"]["total"]
        if not t["predictii"]:
            out["cauza"] = (f"Nicio predicție în intervalul ales. Registrul a pornit la {out['pornit_ro']}; scrie numai de la pornire încolo, câte o predicție când o regulă dă semnal pe o bară de 1 minut."
                            + (f" Ultimul pas: acum {out['ultimul_pas_s']:.0f} s." if out["ultimul_pas_s"] is not None else "")
                            + (f" {out['sarite_intarziate']} bare au ajuns cu peste {INTARZIERE_MAX_S} s întârziere și nu au fost folosite." if out["sarite_intarziate"] else ""))
        elif not t["evaluate"]:
            out["cauza"] = f"{t['predictii']} predicții scrise, niciuna ajunsă la scadență: fiecare se evaluează o singură dată, la {SCADENTA_S // 60} de minute după semnal."
    finally:
        con.close()
    return out


def ruleaza(engine, data_dir, pauza_s: float = 20.0):
    """Firul registrului. Memoria aplicației se deschide numai pentru citire; orice eroare rămâne aici."""
    con = baza(data_dir)
    try:
        while not engine._stop.wait(pauza_s):
            try:
                mem = sqlite3.connect(f"file:{Path(engine.store.path).as_posix()}?mode=ro", uri=True, timeout=10)
                try:
                    acum = time.time(); pas(con, mem, data_dir, acum); evalueaza(con, mem, acum)
                finally:
                    mem.close()
            except Exception as ex:  # noqa: BLE001 — registrul nu are voie să oprească nimic din aplicație
                try:
                    with _lock: _stare(con, "ultima_eroare", f"{time.time():.0f} {str(ex)[:200]}"); con.commit()
                except Exception:  # noqa: BLE001
                    pass
    finally:
        con.close()
