"""[M26 §1, §4] Instantaneul versionat al știrilor și primele metode de text (E26-M25…M28, M34, M35, M40).

Disponibilitatea unei știri pentru model = max(publicarea, recepția, procesarea în instantaneu, ora versiunii). O știre văzută
prima dată de instantaneu acum (inclusiv tot istoricul la prima rulare) devine disponibilă ACUM, nu retroactiv. Fără o recepție
credibilă (lipsă, sau recepție cu mult înaintea publicării) știrea se exclude din proba prospectivă. O corectare (ora, titlul sau
piețele schimbate în baza principală) creează o versiune NOUĂ a aceleiași știri; versiunea veche rămâne neatinsă.

Textul este dată neîncrezătoare: nu dă nicio comandă, nu deschide poziții; numai numărători și etichete.

E26-M25 entități: legăturile existente (news.symbols) primesc o încredere: „mare” (alias-ul sau tickerul exact în titlu), „mică”
  (ticker ambiguu fără context crypto) → entitate necunoscută.
E26-M26 povești: grupare după similitudinea Jaccard a cuvintelor titlului (≥ 0,6, în 48 h); republicările nu sunt confirmări.
E26-M27 noutate: un membru nou al poveștii e „nou” numai dacă aduce o cifră sau o entitate care nu era în versiunile anterioare.
E26-M28 clase: etichete multiple din reguli (listare, incident, reglementare, rezultate, parteneriat, macro, finanțare), cu clasa
  „necunoscut”. Partea învățată cere exemple etichetate cu proveniență: stare „lipsă date” în registrul metodelor.
E26-M34 / M35: studiul zilnic al randamentului rezidual (față de BTC) la 1/6/12/24 h după disponibilitate și al reacției deja
  consumate între publicare și disponibilitate, numai pe știrile cu ceas credibil.
E26-M40: vectorul de text pe simbol (știri noi, credibile, disponibile în ultima oră) pentru ramura „cu text” a prognozei.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import time
import unicodedata
from contextlib import closing
from pathlib import Path

H = 3_600_000
DECALAJ_RECEPTIE_MS = 120_000       # recepția înaintea publicării cu mai mult de 2 min = ceas necredibil
JACCARD = 0.6
FEREASTRA_POVESTE_MS = 48 * H
STOP = set("the a an of to in on for and or is are was were be by with as at from this that its it into over after new says said "
           "will has have had not but how why what who amid vs".split())
CLASE = {
    "listare": r"\b(list(s|ed|ing)?|delist\w*|launch(es|ed)? on)\b",
    "incident": r"\b(hack\w*|exploit\w*|breach\w*|outage|stolen|attack\w*|drain\w*|halt\w*|bug)\b",
    "reglementare": r"\b(sec|cftc|regulat\w*|lawsuit|sue[sd]?|ban(s|ned)?|approv\w*|etf|court|fine[sd]?|license\w*|legislat\w*)\b",
    "rezultate": r"\b(earnings|revenue|quarter\w*|q[1-4]|profit|results|guidance)\b",
    "parteneriat": r"\b(partner\w*|integrat\w*|collaborat\w*|acquir\w*|merger|deal)\b",
    "macro": r"\b(fed|fomc|cpi|inflation|rates?|jobs report|payrolls|gdp|treasury|tariff\w*)\b",
    "finantare": r"\b(raise[sd]?|funding|fund(s|ed)?|invest\w*|backed|treasury reserve|buy(s|back)?)\b",
}
_CLASE = {k: re.compile(v, re.I) for k, v in CLASE.items()}
_NUM = re.compile(r"\d[\d.,]*\s*(%|k|m|bn|b|million|billion)?", re.I)


def _norm(t: str) -> str:
    return unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()


def cuvinte(t: str) -> set:
    return {w for w in re.findall(r"[a-z0-9$]+", _norm(t)) if w not in STOP and len(w) > 1}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if (a or b) else 0.0


def cifre(t: str) -> set:
    return {re.sub(r"\s+", "", m.group(0).lower()) for m in _NUM.finditer(t or "")}


def clase(t: str, categorie: str | None = None) -> list:
    out = [k for k, rx in _CLASE.items() if rx.search(t or "")]
    return out or ["necunoscut"]


def baza(simbol: str) -> str:
    """„BTC/USD:USD” → BTC; „PF_XBTUSD” → BTC."""
    s = simbol.split("/")[0]
    if s.startswith("PF_") or s.startswith("PI_"):
        s = s[3:]
        if s.endswith("USD"):
            s = s[:-3]
    return {"XBT": "BTC"}.get(s.upper(), s.upper())


def incredere(simbol: str, titlu: str) -> str:
    """E26-M25: „mare” dacă un alias sau tickerul exact (ori $TICKER) apare în titlu; „mica” dacă tickerul e ambiguu."""
    from .stiri_alias import ALIAS, TICKER_CU_CONTEXT, are_context_crypto
    b = baza(simbol)
    t = titlu or ""
    tl = _norm(t)
    crypto = bool(are_context_crypto(t)) or bool(re.search(r"\$" + re.escape(b) + r"\b", t))
    for a in ALIAS.get(b, []):
        if a.startswith("=") or a.startswith("~"):
            if re.search(r"\b" + re.escape(a[1:]) + r"\b", t) and (a.startswith("=") or crypto):
                return "mare"
        elif re.search(r"(?<![a-z0-9])" + re.escape(a) + r"(?![a-z0-9])", tl):
            return "mare"
    if re.search(r"\$" + re.escape(b) + r"\b", t):
        return "mare"
    if re.search(r"\b" + re.escape(b) + r"\b", t):
        return "mica" if (b in TICKER_CU_CONTEXT and not crypto) else "mare"
    return "mica"


def _db(dosar):
    Path(dosar).mkdir(parents=True, exist_ok=True)
    w = sqlite3.connect(str(Path(dosar) / "stiri.db"), timeout=10)
    w.executescript("""
    CREATE TABLE IF NOT EXISTS stire (id TEXT, versiune INTEGER, publicat INTEGER, receptie INTEGER, procesare INTEGER,
        disponibil INTEGER, sursa TEXT, titlu TEXT, entitati TEXT, grup TEXT, noutate INTEGER, clase TEXT, ton REAL,
        corectie_de INTEGER, credibil INTEGER, motiv TEXT, hash TEXT, instantaneu INTEGER, PRIMARY KEY (id, versiune));
    CREATE INDEX IF NOT EXISTS ix_stire_disp ON stire(disponibil);
    CREATE TABLE IF NOT EXISTS instantaneu (versiune INTEGER PRIMARY KEY, ts INTEGER, noi INTEGER, corectii INTEGER, sha TEXT);
    CREATE TABLE IF NOT EXISTS cursor (k TEXT PRIMARY KEY, v INTEGER);
    """)
    return w


def _ro(cale):
    return sqlite3.connect(Path(cale).resolve().as_uri() + "?mode=ro", uri=True, timeout=10)


def actualizeaza(memorie_db, dosar, acum_ms: int | None = None, verifica_ore: int = 48) -> dict:
    """Citește știrile noi (și reverifică ultimele `verifica_ore` pentru corecții) și scrie o versiune nouă a instantaneului."""
    acum = int(acum_ms or time.time() * 1000)
    st = dict(noi=0, corectii=0, excluse=0)
    with closing(_db(dosar)) as w, closing(_ro(memorie_db)) as r:
        cur = dict(w.execute("SELECT k, v FROM cursor").fetchall())
        ultimul = cur.get("rowid", 0)
        cols = {c[1] for c in r.execute("PRAGMA table_info(news)")}
        if "received_ts" not in cols:
            return dict(stare="tabelul news fără received_ts")
        rows = r.execute("SELECT rowid, id, ts, title, source, symbols, sentiment, category, avail_ts, received_ts FROM news "
                         "WHERE rowid > ? OR received_ts > ? ORDER BY rowid", (ultimul, acum - verifica_ore * H)).fetchall()
        vers = int(w.execute("SELECT COALESCE(MAX(versiune), 0) FROM instantaneu").fetchone()[0]) + 1
        ex = {}
        for nid, v, h in w.execute("SELECT id, versiune, hash FROM stire WHERE id IN (SELECT id FROM stire WHERE publicat > ?)",
                                   (acum - (verifica_ore + 48) * H,)):
            if nid not in ex or v > ex[nid][0]:
                ex[nid] = (v, h)
        recent = [(g, cuvinte(t), cifre(t), json.loads(e or "[]"), p) for g, t, e, p in w.execute(
            "SELECT grup, titlu, entitati, publicat FROM stire WHERE publicat > ?", (acum - FEREASTRA_POVESTE_MS - 24 * H,))]
        for rid, nid, ts, titlu, sursa, sims, ton, cat, av, rc in rows:
            h = hashlib.sha1(json.dumps([ts, titlu, sims, av, rc]).encode()).hexdigest()[:16]
            vech = ex.get(nid)
            if vech is not None and vech[1] == h:
                ultimul = max(ultimul, rid)
                continue
            versiune_stire = 0 if vech is None else vech[0] + 1
            credibil, motiv = 1, "ceas credibil"
            if rc is None:
                credibil, motiv = 0, "fără ora recepției"
            elif ts is not None and rc < ts - DECALAJ_RECEPTIE_MS:
                credibil, motiv = 0, "recepția înaintea publicării (ceas necredibil)"
            if not credibil:
                st["excluse"] += 1
            disp = max(int(x) for x in (ts or 0, rc or 0, acum, acum))
            ent = []
            for s in json.loads(sims or "[]") if (sims or "").startswith("[") else [x for x in (sims or "").split(",") if x]:
                inc = incredere(s, titlu)
                ent.append({"simbol": s, "baza": baza(s), "incredere": inc})
            cw, cf = cuvinte(titlu), cifre(titlu)
            grup, noutate = nid, 1
            best = None
            for g, w2, f2, e2, p2 in recent:
                if ts is not None and abs((p2 or 0) - ts) <= FEREASTRA_POVESTE_MS:
                    j = jaccard(cw, w2)
                    if j >= JACCARD and (best is None or j > best[0]):
                        best = (j, g)
            if best is not None:
                grup = best[1]
                ant_cif = set().union(*[f2 for g, _, f2, _, _ in recent if g == grup] or [set()])
                ant_ent = {x["baza"] for g, _, _, e2, _ in recent if g == grup for x in e2}
                noutate = int(bool(cf - ant_cif) or bool({x["baza"] for x in ent} - ant_ent))
            w.execute("INSERT OR IGNORE INTO stire VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (nid, versiune_stire, ts, rc, acum, disp, sursa, titlu, json.dumps(ent), grup, noutate,
                       json.dumps(clase(titlu, cat)), ton, None if vech is None else vech[0], credibil, motiv, h, vers))
            recent.append((grup, cw, cf, ent, ts))
            st["noi" if vech is None else "corectii"] += 1
            ultimul = max(ultimul, rid)
        sha = hashlib.sha1(f"{vers}:{st}".encode()).hexdigest()[:16]
        w.execute("INSERT INTO instantaneu VALUES (?,?,?,?,?)", (vers, acum, st["noi"], st["corectii"], sha))
        w.execute("INSERT OR REPLACE INTO cursor VALUES ('rowid', ?)", (ultimul,))
        w.commit()
        st["instantaneu"] = vers
    return st


def _ultima_versiune(rows):
    """Pentru fiecare id, numai versiunea cea mai nouă DISPONIBILĂ la momentul întrebării (corecțiile ulterioare nu se văd)."""
    out = {}
    for x in rows:
        if x[0] not in out or x[1] > out[x[0]][1]:
            out[x[0]] = x
    return out.values()


def numara(dosar, simbol: str, de_la: int, pana_la: int) -> dict:
    """Știri noi (o poveste = o dată), credibile, cu entitatea de încredere mare, disponibile în (de_la, pana_la]."""
    f = Path(dosar) / "stiri.db"
    if not f.exists():
        return {"n": 0, "instantaneu": None, "stare": "instantaneul nu există încă"}
    b = baza(simbol)
    with closing(sqlite3.connect(str(f), timeout=10)) as w:
        rows = w.execute("SELECT id, versiune, grup, noutate, ton, entitati, credibil, instantaneu FROM stire "
                         "WHERE disponibil <= ? AND disponibil > ?", (int(pana_la), int(de_la) - 48 * H)).fetchall()
        vers = w.execute("SELECT MAX(versiune) FROM instantaneu WHERE ts <= ?", (int(pana_la),)).fetchone()[0]
        disp = {i: d for i, d in w.execute("SELECT id, MIN(disponibil) FROM stire GROUP BY id")}
    grupuri, ton = set(), []
    for nid, v, g, nou, t, ent, cred, _ in _ultima_versiune(rows):
        if not cred or not nou or disp.get(nid, 0) <= de_la:
            continue
        if any(e["baza"] == b and e["incredere"] == "mare" for e in json.loads(ent or "[]")) and g not in grupuri:
            grupuri.add(g)
            if t is not None:
                ton.append(float(t))
    return {"n": len(grupuri), "ton": round(sum(ton) / len(ton), 4) if ton else None, "instantaneu": vers}


def vector(dosar, acum_ms: int, fereastra_ms: int = H) -> dict:
    """E26-M40: baza -> (număr de povești noi credibile, tonul însumat) disponibile în ultima fereastră."""
    f = Path(dosar) / "stiri.db"
    if not f.exists():
        return {}
    with closing(sqlite3.connect(str(f), timeout=10)) as w:
        rows = w.execute("SELECT id, versiune, grup, noutate, ton, entitati, credibil, disponibil FROM stire WHERE disponibil <= ? "
                         "AND disponibil > ?", (int(acum_ms), int(acum_ms) - fereastra_ms)).fetchall()
    out, vazute = {}, set()
    for nid, v, g, nou, t, ent, cred, _ in _ultima_versiune(rows):
        if not cred or not nou:
            continue
        for e in json.loads(ent or "[]"):
            if e["incredere"] != "mare" or (e["baza"], g) in vazute:
                continue
            vazute.add((e["baza"], g))
            n, s = out.get(e["baza"], (0, 0.0))
            out[e["baza"]] = (n + 1, s + float(t or 0.0))
    return out


def studiu_durata(memorie_db, dosar, acum_ms: int | None = None, zile: int = 30) -> dict:
    """E26-M34 (durata informației) și E26-M35 (reacția deja consumată) pe lumânările orare, față de BTC, numai ceas credibil.
    Semnul: tonul știrii (fără ton: exclusă). Raportează media randamentului rezidual semnat la 1/6/12/24 h după disponibilitate,
    rata de decădere (timpul de înjumătățire estimat) și legătura dintre mișcarea dinainte de disponibilitate și cea de după."""
    acum = int(acum_ms or time.time() * 1000)
    f = Path(dosar) / "stiri.db"
    if not f.exists():
        return {"stare": "instantaneul nu există încă"}
    with closing(sqlite3.connect(str(f), timeout=10)) as w:
        rows = w.execute("SELECT id, MIN(disponibil), publicat, ton, entitati FROM stire WHERE credibil = 1 AND noutate = 1 "
                         "AND disponibil > ? AND disponibil < ? GROUP BY id", (acum - zile * 24 * H, acum - 25 * H)).fetchall()
    if not rows:
        return {"stare": "lipsă date (nicio știre credibilă maturizată încă)", "n": 0}
    with closing(_ro(memorie_db)) as r:
        def c(sym, t):
            x = r.execute("SELECT c FROM candles WHERE symbol = ? AND ts <= ? ORDER BY ts DESC LIMIT 1", (sym, t)).fetchone()
            return x[0] if x else None
        btc = "BTC/USD:USD"
        curbe = {1: [], 6: [], 12: [], 24: []}
        consum = []
        for _, disp, pub, ton, ent in rows:
            if not ton:
                continue
            sg = 1.0 if ton > 0 else -1.0
            for e in json.loads(ent or "[]"):
                if e["incredere"] != "mare" or e["baza"] == "BTC":
                    continue
                sym = e["simbol"] if "/" in e["simbol"] else f"{e['baza']}/USD:USD"
                p0, b0 = c(sym, disp), c(btc, disp)
                if not p0 or not b0:
                    continue
                for h in curbe:
                    p1, b1 = c(sym, disp + h * H), c(btc, disp + h * H)
                    if p1 and b1:
                        curbe[h].append(sg * (math.log(p1 / p0) - math.log(b1 / b0)) * 1e4)
                pp, bp = c(sym, pub or disp), c(btc, pub or disp)
                p6, b6 = c(sym, disp + 6 * H), c(btc, disp + 6 * H)
                if pp and bp and p6 and b6 and pub and pub < disp:
                    consum.append((sg * (math.log(p0 / pp) - math.log(b0 / bp)) * 1e4, sg * (math.log(p6 / p0) - math.log(b6 / b0)) * 1e4))
    med = {h: (round(sum(v) / len(v), 2) if v else None) for h, v in curbe.items()}
    n = {h: len(v) for h, v in curbe.items()}
    k = None
    if med[6] and med[24] and med[6] > 0 and med[24] > 0 and med[24] <= med[6]:
        k = round(math.log(2) / max(math.log(med[6] / med[24]) / 18, 1e-9), 1) if med[24] < med[6] else None
    cor = None
    if len(consum) >= 10:
        xs, ys = zip(*consum)
        mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
        sx = math.sqrt(sum((x - mx) ** 2 for x in xs)) or 1e-12
        sy = math.sqrt(sum((y - my) ** 2 for y in ys)) or 1e-12
        cor = round(sum((x - mx) * (y - my) for x, y in consum) / (sx * sy), 3)
    return {"stare": "calculat", "n": n, "rezidual_semnat_pb": med, "injumatatire_h": k,
            "consumata": {"n": len(consum), "corelatie_inainte_dupa": cor},
            "nota": "Rezidual față de BTC, semnat cu tonul; numai știri noi, credibile, entitate de încredere mare. Asociere, nu cauzalitate."}


def stare(dosar) -> dict:
    f = Path(dosar) / "stiri.db"
    if not f.exists():
        return {"stare": "încă nu a rulat"}
    with closing(sqlite3.connect(str(f), timeout=10)) as w:
        n, cred, nou = w.execute("SELECT COUNT(*), SUM(credibil), SUM(noutate) FROM stire").fetchone()
        corr = w.execute("SELECT COUNT(*) FROM stire WHERE versiune > 0").fetchone()[0]
        v = w.execute("SELECT versiune, ts FROM instantaneu ORDER BY versiune DESC LIMIT 1").fetchone()
        cl = {}
        for (c,) in w.execute("SELECT clase FROM stire WHERE procesare > ?", (int(time.time() * 1000) - 24 * H,)):
            for k in json.loads(c):
                cl[k] = cl.get(k, 0) + 1
    return {"stiri": n, "credibile": cred or 0, "noi": nou or 0, "corectii": corr, "instantaneu": v[0] if v else None,
            "instantaneu_ts": v[1] if v else None, "clase_24h": cl}
