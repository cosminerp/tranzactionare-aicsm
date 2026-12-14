"""M24 · C — închiderea zilnică a conturilor de simulare și comparația componentelor (UTC). Trei rapoarte distincte.

1. `reconciliere_zilnica`: variația capitalului la lichidare între două închideri (fotografii ale brokerului simulat) =
   rezultat realizat la prețul de execuție + comisioane + finanțare + hedge + variația pozițiilor deschise (+ hedge deschis)
   + mișcări externe + reziduu. Spreadul e deja în prețul de execuție: nu se mai scade. Reziduu peste 0,01 USD → verdict
   blocat (soldurile nu se ajustează niciodată ca să intre în toleranță). Ziua parțială, zilele fără poziții și închiderile
   absente sunt marcate separat.
2. `componente_episoade`: pentru fiecare episod M15 închis, în ordinea înghețată PIAȚĂ → SELECȚIE → MOMENTUL INTRĂRII →
   DURATĂ → ALOCARE → EXECUȚIE → INTERACȚIUNI (rest), plus comisioane și finanțare separat. Repartizare pe ziua decontării
   (ieșirii); ziua deciziei se arată alături.
3. Contribuția vocilor: din registrul agenților (agenti_m24) și din candidatul M24 — raport separat, nu adunat cu 1 sau 2.
Fotografiile închiderilor se scriu în date/m24/inchideri.db (lateral, reversibil prin ștergere).
"""
from __future__ import annotations

import json
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

H = 3_600_000
ZI = 24 * H
TOLERANTA = 0.01
ORDINE = ("piata", "selectie", "moment_intrare", "durata", "alocare", "executie", "interactiuni")
EXTERNE = ("resetare", "depunere", "retragere", "corectie")


def _zi(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).date().isoformat()


def _db(dosar):
    Path(dosar).mkdir(parents=True, exist_ok=True)
    w = sqlite3.connect(str(Path(dosar) / "inchideri.db"), timeout=5)
    w.execute("CREATE TABLE IF NOT EXISTS inchidere (ts INTEGER PRIMARY KEY, mod TEXT, numerar REAL, capital REAL, deschis_pozitii REAL, "
              "deschis_hedge REAL, pozitii INTEGER, sold_registru REAL, preturi_lipsa INTEGER)")
    # [M24] ora reală a fotografiei: fluxurile din registru se iau până la ea, nu până la ora rotunjită (migrare reversibilă)
    if "ts_real" not in [r[1] for r in w.execute("PRAGMA table_info(inchidere)")]:
        w.execute("ALTER TABLE inchidere ADD COLUMN ts_real INTEGER")
    return w


def fotografie(broker, preturi: dict, dosar, acum_ms: int | None = None) -> dict:
    """Închiderea la ora curentă (idempotentă pe oră): numerar, capital la lichidare, valoarea deschisă a pozițiilor și a hedge-ului."""
    acum_ms = int(acum_ms if acum_ms is not None else time.time() * 1000)
    t = acum_ms // H * H
    lipsa = 0
    dp = 0.0
    for s, p in (broker.positions or {}).items():
        px = preturi.get(s)
        if px is None:
            lipsa += 1
            px = p["entry"]
        dp += float(p["side"]) * float(p["size"]) * (float(px) - float(p["entry"]))
    dh = 0.0
    for s, h in (getattr(broker, "hedges", {}) or {}).items():
        px = preturi.get(s)
        if px is None:
            lipsa += 1
            px = h["entry"]
        dh += float(h["units"]) * (float(px) - float(h["entry"]))
    try:
        sold = float(broker._reg().sold(broker.mode)[0])
    except Exception:  # noqa: BLE001
        sold = None
    cash = float(broker.cash)
    rec = (t, broker.mode, cash, cash + dp + dh, dp, dh, len(broker.positions or {}), sold, lipsa, acum_ms)
    with closing(_db(dosar)) as w:
        w.execute("INSERT OR IGNORE INTO inchidere (ts, mod, numerar, capital, deschis_pozitii, deschis_hedge, pozitii, sold_registru, "
                  "preturi_lipsa, ts_real) VALUES (?,?,?,?,?,?,?,?,?,?)", rec)
        w.commit()
    return dict(zip(("ts", "mod", "numerar", "capital", "deschis_pozitii", "deschis_hedge", "pozitii", "sold_registru", "preturi_lipsa",
                     "ts_real"), rec))


def reconciliere_zilnica(c, dosar, acum_ms: int | None = None, zile: int = 14) -> dict:
    """c: conexiune numai-citire la baza motorului (registrul contabil)."""
    acum_ms = int(acum_ms if acum_ms is not None else time.time() * 1000)
    f = Path(dosar) / "inchideri.db"
    if not f.exists():
        return {"stare": "fără închideri înregistrate încă", "zile": []}
    with closing(sqlite3.connect(f.resolve().as_uri() + "?mode=ro", uri=True)) as w:
        cols = [r[1] for r in w.execute("PRAGMA table_info(inchidere)")]
        I = w.execute("SELECT ts, numerar, capital, deschis_pozitii, deschis_hedge, pozitii, sold_registru, preturi_lipsa, "
                      + ("COALESCE(ts_real, ts)" if "ts_real" in cols else "ts") + " FROM inchidere WHERE mod = 'simulare' ORDER BY ts").fetchall()
    zi0 = (acum_ms // ZI - zile) * ZI
    out = []
    primele = {}
    for r in I:
        primele.setdefault(r[0] // ZI * ZI, r)          # prima închidere a fiecărei zile UTC (la 00:00 sau cât mai aproape)
    chei = sorted(k for k in primele if k >= zi0)
    for i, z in enumerate(chei):
        a = primele[z]
        nxt = primele.get(z + ZI)
        partial = nxt is None
        if partial:                                       # ziua curentă: până la ultima închidere disponibilă
            b = I[-1]
            if b[0] <= a[0]:
                out.append({"zi": _zi(z), "stare": "parțială, o singură închidere", "partiala": True})
                continue
        else:
            b = nxt
        fl = {}
        for tip, s in c.execute("SELECT tip, COALESCE(SUM(suma_usd), 0) FROM jurnal_contabil WHERE mod = 'simulare' AND ts > ? AND ts <= ? "
                                "GROUP BY tip", (a[8], b[8])):
            fl[tip] = float(s)
        comp = {
            "realizat_la_executie": fl.get("pnl_realizat", 0.0),
            "comisioane": fl.get("comision_intrare", 0.0) + fl.get("comision_iesire", 0.0),
            "finantare": fl.get("finantare", 0.0),
            "hedge_realizat": sum(v for k, v in fl.items() if k.startswith("acoperire")),
            "variatie_pozitii_deschise": b[3] - a[3],
            "variatie_hedge_deschis": b[4] - a[4],
            "externe": sum(v for k, v in fl.items() if k in EXTERNE),
        }
        necunoscute = {k: v for k, v in fl.items() if k not in ("pnl_realizat", "comision_intrare", "comision_iesire", "finantare")
                       and not k.startswith("acoperire") and k not in EXTERNE}
        comp["alte_fluxuri"] = sum(necunoscute.values())
        dcap = b[2] - a[2]
        rez = dcap - sum(comp.values())
        lips = (a[7] or 0) + (b[7] or 0)
        # abaterea constantă registru–numerar (moștenită) nu explică o variație; schimbarea ei, da: e raportată separat
        drn = None if (a[6] is None or b[6] is None) else (b[1] - b[6]) - (a[1] - a[6])
        if drn is not None:
            comp["variatie_abatere_registru_numerar"] = drn
            rez -= drn
        d = {"zi": _zi(z), "de_la": a[8], "pana_la": b[8], "variatie_capital": round(dcap, 6),
             **{k: round(v, 6) for k, v in comp.items()}, "reziduu": round(rez, 6),
             "pozitii_la_inceput": a[5], "pozitii_la_sfarsit": b[5], "partiala": partial,
             "fara_pozitii": a[5] == 0 and b[5] == 0 and not fl, "alte_tipuri": necunoscute or None,
             "registru_vs_numerar_inceput": None if a[6] is None else round(a[1] - a[6], 6),
             "registru_vs_numerar_sfarsit": None if b[6] is None else round(b[1] - b[6], 6)}
        if lips:
            d["stare"] = f"prețuri lipsă la {lips} poziții: valoarea deschisă e la prețul de intrare — verdict blocat"
            d["verdict"] = "blocat"
        elif abs(rez) > TOLERANTA:
            d["stare"] = f"abatere neexplicată {rez:+.4f} USD > {TOLERANTA} — verdict blocat (soldurile nu se ajustează)"
            d["verdict"] = "blocat"
        else:
            d["stare"] = "închisă" if not partial else "parțială (ziua în curs)"
            d["verdict"] = "reconciliat"
        if b[0] - a[0] > ZI + 2 * H:
            d["stare"] += " · închideri lipsă în interval (aplicația oprită)"
        out.append(d)
    return {"zile": out, "toleranta_usd": TOLERANTA,
            "nota": "Capital la lichidare = numerar + valoarea deschisă (preț live) a pozițiilor și a hedge-ului. Spreadul deja plătit e în "
                    "prețul de execuție. Fluxurile se repartizează pe ziua decontării (momentul în registru), nu pe ziua deciziei."}


def _pret(c, sym, ts):
    r = c.execute("SELECT c FROM candles WHERE symbol = ? AND ts = ? ORDER BY ts DESC LIMIT 1", (sym, (int(ts)//H-1)*H)).fetchone()
    return float(r[0]) if r and r[0] else None


def componente_episoade(c, start: int, end: int, orizont_h: int = 6) -> dict:
    """Descompunerea în perechi (ordine înghețată în ORDINE). Fiecare componentă e diferența dintre două variante care diferă
    într-un singur pas; ce rămâne e interacțiunea. Episoadele fără date de preț sunt listate, nu completate."""
    tr = c.execute("SELECT t.id, t.symbol, t.side, t.size, t.entry_ts, t.entry, t.exit_ts, t.exit, i.bara_ts, i.notional, i.risc_usd "
                   "FROM trades t JOIN m15_intentii i ON i.trade_id = t.id AND i.stare = 'executat' WHERE t.mode = 'simulare' "
                   "AND t.exit_ts > ? AND t.exit_ts <= ? ORDER BY t.exit_ts", (start, end)).fetchall()
    if not tr:
        return {"episoade": 0, "zile": {}, "ordine": ORDINE}
    notionale = sorted(float(x[9] or 0) for x in tr)
    n_eq = notionale[len(notionale) // 2]
    syms = [r[0] for r in c.execute("SELECT DISTINCT symbol FROM candles WHERE ts >= ?", (start - 2 * ZI,))]
    zile, lipsa, toate = {}, [], []
    cache = {}

    def pr(s, t):
        k = (s, int(t) // H)
        if k not in cache:
            cache[k] = _pret(c, s, t)
        return cache[k]

    complexe=[]
    for tid, sym, side, size, te, pe, tx, px, bara, nom, risc in tr:
        if c.execute("SELECT 1 FROM executii WHERE trade_id=? AND mod='simulare' AND faza IN ('adaugare','reducere') LIMIT 1",(tid,)).fetchone():
            complexe.append(tid)
            continue
        s = 1 if side == "long" else -1
        ex = {f: (m, p) for f, m, p in c.execute("SELECT faza, mijloc, pret_executie FROM executii WHERE trade_id = ?", (tid,))}
        pd_ = pr(sym, bara + H) if bara is not None else None             # închiderea barei de decizie
        plan = (bara + H if bara is not None else te) + orizont_h * H
        pplan = pr(sym, plan)
        me = (ex.get("intrare") or (None, None))[0]
        mx = (ex.get("iesire") or (None, None))[0]
        if None in (pd_, pplan, me, mx) or not pd_:
            lipsa.append(tid)
            continue
        q = float(size)
        # piața: mediana randamentelor tuturor instrumentelor pe fereastra planificată
        rs = []
        for o in syms:
            a0, a1 = pr(o, (bara if bara is not None else te) + H), pr(o, plan)
            if a0 and a1:
                rs.append(a1 / a0 - 1)
        rm = sorted(rs)[len(rs) // 2] if rs else 0.0
        v_plan = s * q * (pplan - pd_)                    # decizie la închiderea barei, ieșire la orizontul planificat, la mijloc
        piata = s * q * pd_ * rm
        selectie = v_plan - piata
        v_intr = s * q * (pplan - me)                     # aceeași ieșire planificată, intrarea efectivă (mijloc)
        moment = v_intr - v_plan
        v_dur = s * q * (mx - me)                         # ieșirea efectivă (mijloc)
        durata = v_dur - v_intr
        alocare = v_dur * (1 - n_eq / float(nom)) if nom else 0.0     # partea datorată mărimii peste/sub mediana zilei
        brut = s * q * (float(px) - float(pe))            # la prețurile de execuție (spreadul și alunecarea incluse)
        executie = brut - v_dur
        inter = brut - (piata + selectie + moment + durata + executie)   # alocarea e o reîmpărțire, nu un termen aditiv
        j = dict(c.execute("SELECT tip, COALESCE(SUM(suma_usd), 0) FROM jurnal_contabil WHERE trade_id = ? GROUP BY tip", (tid,)).fetchall())
        e = {"id": tid, "zi_decontare": _zi(tx), "zi_decizie": _zi(bara or te), "piata": piata, "selectie": selectie, "moment_intrare": moment,
             "durata": durata, "alocare": alocare, "executie": executie, "interactiuni": inter, "brut_executie": brut,
             "comisioane": float(j.get("comision_intrare", 0) + j.get("comision_iesire", 0)), "finantare": float(j.get("finantare", 0))}
        toate.append(e)
        z = zile.setdefault(e["zi_decontare"], {k: 0.0 for k in ORDINE + ("brut_executie", "comisioane", "finantare")} | {"episoade": 0})
        z["episoade"] += 1
        for k in ORDINE + ("brut_executie", "comisioane", "finantare"):
            z[k] += e[k]
    for z in zile.values():
        for k in z:
            if k != "episoade":
                z[k] = round(z[k], 6)
    return {"episoade": len(toate), "complexe_in_conversie": complexe, "fara_date_pret": lipsa, "zile": zile, "ordine": ORDINE, "notional_mediana": n_eq,
            "nota": "Ordinea intervențiilor e înghețată în cod. Piață = mediana universului pe fereastra planificată; selecție = activul față "
                    "de piață; moment = intrarea efectivă față de închiderea barei de decizie; durată = ieșirea efectivă față de orizontul "
                    "planificat; execuție = prețurile de execuție față de mijloc; episoadele redimensionate sunt analizate separat în M25. Alocarea e raportată față "
                    "de mediana ferestrei (reîmpărțire, nu termen aditiv). Prețurile de referință sunt închideri orare (aproximare declarată). "
                    "Interacțiunile dintre componentele de preț sunt exact 0 (diferențe de preț aditive); interacțiunea reală e cea a alocării "
                    "(multiplicativă), raportată separat."}


def scrie(db, dosar, acum_ms: int | None = None) -> dict:
    from .invata_m24 import ro
    acum_ms = int(acum_ms if acum_ms is not None else time.time() * 1000)
    with closing(ro(db)) as c:
        o = {"calculat_la": acum_ms,
             "reconciliere": reconciliere_zilnica(c, dosar, acum_ms),
             "componente": componente_episoade(c, (acum_ms // ZI - 7) * ZI, acum_ms)}
        try:
            from . import conversie_m25
            o["conversie"]=conversie_m25.raport(c,acum_ms-7*ZI,acum_ms)
            o["intrari_m15"]=conversie_m25.intrari_m15(c,acum_ms-8*ZI,acum_ms)
        except Exception as exc:
            o["conversie"]={"eroare":str(exc)[:180]}
        try:
            from .stop_m24 import compara_reintrari
            o["reintrari"] = compara_reintrari(c, (acum_ms // ZI - 7) * ZI, acum_ms)
        except Exception as ex:  # noqa: BLE001
            o["reintrari"] = {"eroare": str(ex)[:200]}
    p = Path(dosar) / "conturi.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(o, ensure_ascii=False, default=str), encoding="utf-8")
    tmp.replace(p)
    return o
