"""Modelul antrenat pe tot istoricul (varianta A), în probă cu bani virtuali pe perpetuele Kraken, alături de un martor simplu.
Regula și modelul sunt înghețate (protocol.json, amprenta.json). Numai date publice; niciun ordin, nicio cheie; contul și alegerile motorului nu sunt atinse."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

VERSIUNE = "model-zilnic-1"
FISIER_DB, FISIER_JSON, STEAG = "model_zilnic.db", "model_zilnic.json", "MODEL_ZILNIC"
DOSAR = Path(__file__).resolve().parent
INGHETATE = ("model.json", "protocol.json", "univers.py", "trasaturi.py", "calcul.py", "registru.py", "evaluare.py")
LIMITA_CALCUL_S = 35 * 60


def amprenta() -> str:
    """SHA-256 pe model și regulă; sfârșitul de linie Windows nu contează."""
    h = hashlib.sha256()
    for f in INGHETATE:
        h.update(f.encode() + b"\0" + (DOSAR / f).read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()


def verifica(db) -> str:
    from . import registru
    a = amprenta()
    if a != json.loads((DOSAR / "amprenta.json").read_text(encoding="utf-8"))["sha256"]:
        raise RuntimeError("amprenta modelului sau a regulii nu se potrivește")
    with registru.deschide(db) as c:
        if c.execute("SELECT 1 FROM zile WHERE amprenta IS NOT NULL AND amprenta != ?", (a,)).fetchone():
            raise RuntimeError("baza a fost începută cu altă regulă; ceasul trebuie pornit de la zero")
    return a


def _cotatii():
    """(cotațiile perpetuelor, ora serverului Kraken)"""
    from ..kraken_public_m31 import FUT, citeste
    from . import registru
    d, la = citeste(FUT + "tickers")
    return registru.cotatii(d["tickers"]), int(la)


def _calcul(zi, simboluri) -> dict:
    r = subprocess.run([sys.executable, "-X", "utf8", "-m", "pariuai.model_zilnic.calcul"], input=json.dumps({"zi": zi, "simboluri": simboluri}).encode(), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       cwd=str(DOSAR.parents[1]), timeout=LIMITA_CALCUL_S, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0)
    if r.returncode:
        raise RuntimeError("calculul zilnic a eșuat: " + (r.stderr.decode("utf-8", "replace").strip().splitlines() or ["fără mesaj"])[-1][:200])
    return json.loads(r.stdout)


def rezumat(db, acum, alege=False, afara=()) -> dict:
    from . import evaluare, registru as R
    from .univers import moneda
    o = {"versiune": VERSIUNE, "as_of": acum, "capital_initial": R.CAPITAL, "urmatoarea": (acum - R.PORNIRE) // R.ZI * R.ZI + R.ZI + R.PORNIRE, "alege_acum": alege, "necunoscute": sorted(afara)}
    with R.deschide(db) as c:
        D = R.deschise(c, acum)
        o["zile"] = [dict(zip(("zi", "stare", "scris_la", "eligibile", "motiv"), r)) for r in c.execute("SELECT zi, stare, scris_la, eligibile, motiv FROM zile ORDER BY zi DESC LIMIT 14")]
        o["scris_la"] = c.execute("SELECT MAX(scris_la) FROM zile WHERE stare = 'scrisă'").fetchone()[0]
        for k in R.CARTI:
            n, plus, net, fin, lipsa, ore = c.execute("SELECT COUNT(*), COALESCE(SUM(net > 0), 0), COALESCE(SUM(net), 0), COALESCE(SUM(finantare), 0), COALESCE(SUM(ore_lipsa), 0), COALESCE(SUM(inchis_la - intrat_la), 0) / 3600.0 FROM pozitii WHERE carte = ? AND inchis_la IS NOT NULL", (k,)).fetchone()
            L, G = [p for p in D if p["carte"] == k], {}
            for p in L:                                   # aceeași piață aleasă în mai multe zile apare o dată pe sens
                g = G.setdefault((p["simbol"], p["unitati"] > 0), {"moneda": moneda(p["simbol"]), "sens": "LONG" if p["unitati"] > 0 else "SHORT", "zile": 0, "valoare_usd": 0.0, "net_usd": 0.0, "fara_pret": False})
                g["zile"] += 1; g["valoare_usd"] += abs(p["unitati"]) * p["pret_out"]; g["net_usd"] += p["net"]; g["fara_pret"] |= acum - p["cotat_la"] > 900
            o[k] = {"capital": round(R.capital(c, D, k), 2), "deschise": len(L), "deschise_net_usd": round(sum(p["net"] for p in L), 2), "inchise": {"n": n, "plus": plus, "net_usd": round(net, 2)},
                    "finantare_usd": round(fin + sum(p["finantare"] for p in L), 2), "ore_lipsa_pct": round(100 * (lipsa + sum(p["ore_lipsa"] for p in L)) / max(ore + sum(acum - p["intrat_la"] for p in L) / 3600, 1), 1),
                    "pozitii": sorted(({**g, "valoare_usd": round(g["valoare_usd"], 2), "net_usd": round(g["net_usd"], 2)} for g in G.values()), key=lambda g: -g["net_usd"])}
    o["evaluare"] = evaluare.evalueaza(db, acum)
    o["stare"] = "calculează alegerea de azi" if alege else "lucrează" if o["scris_la"] else "așteaptă prima alegere"
    return o


def scrie(f, o):
    tmp = Path(f).with_suffix(".tmp")
    tmp.write_text(json.dumps(o, ensure_ascii=False), encoding="utf-8")
    tmp.replace(f)


def pas(db, semn, cotatii=_cotatii, calcul=_calcul, anunta=lambda o: None) -> dict:
    """Un pas: evaluează, închide ce a ajuns la termen și, o dată pe zi, alege. Ora e cea a serverului Kraken."""
    from . import registru as R, univers
    q, acum = cotatii()
    if len(q) < R.MINIM:
        raise RuntimeError(f"numai {len(q)} cotații Kraken")
    M = {s: univers.motiv(s) for s in q}; afara = [univers.moneda(s) for s, m in M.items() if m == "necunoscut"]
    zi = R.actualizeaza(db, q, acum)
    if zi is not None:
        anunta(rezumat(db, acum, True, afara))
        r = calcul(zi, [s for s, m in M.items() if m is None])
        q, acum = cotatii()
        R.scrie_zi(db, r, q, acum, semn)
    return rezumat(db, acum, False, afara)


def raspuns(data_dir) -> dict:
    f = Path(data_dir) / FISIER_JSON
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"versiune": VERSIUNE, "stare": "oprit sau la prima pornire"}
    except (OSError, ValueError) as ex:
        return {"versiune": VERSIUNE, "stare": "indisponibil", "motiv": type(ex).__name__}


def ruleaza(engine, data_dir, perioada_s: float = 300.0, oprire: threading.Event | None = None):
    """Pornit de motor numai cu steagul MODEL_ZILNIC. Un pas la 5 minute; erorile merg numai în jurnalul local."""
    db, js, vazute, semn = Path(data_dir) / FISIER_DB, Path(data_dir) / FISIER_JSON, {}, None
    while not (oprire and oprire.is_set()):
        try:
            semn = semn or verifica(db)                   # fără amprenta corectă nu se alege și nu se evaluează nimic
            scrie(js, pas(db, semn, anunta=lambda o: scrie(js, o)))
        except Exception as ex:  # noqa: BLE001
            k = f"{type(ex).__name__}: {str(ex)[:160]}"
            if time.time() - vazute.get(k, 0) > 1800:
                vazute[k] = time.time()
                try:
                    engine.store.log(f"modelul zilnic: {k}", "warn")
                except Exception:  # noqa: BLE001
                    pass
        oprire.wait(perioada_s) if oprire else time.sleep(perioada_s)
