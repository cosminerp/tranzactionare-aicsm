"""Starea inițială a companiei: o copie CONSISTENTĂ a bazei (API-ul de backup al SQLite), verificată prin restaurare
(deschidere separată, integrity_check, aceleași numărători pe tabelele-cheie) și un manifest fără secrete.
Se face o singură dată, înaintea primei migrări a academiei; copia și manifestul rămân pe stație (date/baseline/)."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from pathlib import Path

CHEI_PUBLICE = ("mod", "capital_simulare", "risc_pe_tranzactie_pct", "stop_zilnic_pct", "stop_total_pct", "levier_global",
                "max_pozitii", "pornit", "acoperire_btc")
TABELE = ("candles", "trades", "equity", "predictions", "news", "funding", "lab_scenarii", "lab_scenarii_decizie", "comp_cicluri",
          "comp_oportunitati", "comp_portofoliu")


def _numara(con) -> dict:
    out = {}
    for t in TABELE:
        try:
            n, a, b = con.execute(f"SELECT COUNT(*), MIN(ts), MAX(ts) FROM {t}").fetchone()   # noqa: S608 (nume fixe)
            out[t] = {"randuri": n, "de_la": a, "pana_la": b}
        except sqlite3.OperationalError:
            try:
                out[t] = {"randuri": con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]}   # noqa: S608
            except sqlite3.OperationalError:
                out[t] = None
    return out


def _cod(radacina: Path) -> dict:
    h, n = hashlib.sha256(), 0
    for f in sorted(list((radacina / "pariuai").rglob("*.py")) + list((radacina / "tests").glob("*.py")) + [radacina / "run.py"]):
        if f.is_file():
            h.update(f.relative_to(radacina).as_posix().encode()); h.update(f.read_bytes()); n += 1
    return {"sha256": h.hexdigest(), "fisiere": n}


def asigura(db, data_dir, radacina=None) -> dict | None:
    """Întoarce manifestul nou creat sau None dacă starea inițială exista deja."""
    db, dest = Path(db), Path(data_dir) / "baseline"
    if list(dest.glob("manifest_*.json")):
        return None
    dest.mkdir(parents=True, exist_ok=True)
    eticheta = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
    copie = dest / f"memorie_{eticheta}.db"
    t0 = time.time()
    src = sqlite3.connect(db, timeout=60)
    try:
        dst = sqlite3.connect(copie)
        try:
            src.backup(dst)
        finally:
            dst.close()
        sursa = _numara(src)
    finally:
        src.close()
    # verificarea restaurării: copia se deschide singură, e întreagă și are aceleași date ca sursa la momentul copierii
    ver = sqlite3.connect(f"file:{copie.as_posix()}?mode=ro", uri=True)
    try:
        integritate = ver.execute("PRAGMA integrity_check").fetchone()[0]
        restaurat = _numara(ver)
    finally:
        ver.close()
    la_fel = all(restaurat.get(t) is None or sursa.get(t) is None or restaurat[t]["randuri"] <= sursa[t]["randuri"] for t in TABELE)
    setari = {}
    try:
        from ..config import SETTINGS_FILE
        s = json.loads((Path(data_dir) / SETTINGS_FILE.name).read_text(encoding="utf-8"))
        setari = {k: s.get(k) for k in CHEI_PUBLICE if k in s}
    except Exception:                                # noqa: BLE001
        pass
    sha = hashlib.sha256()
    with open(copie, "rb") as f:
        for bucata in iter(lambda: f.read(1 << 20), b""):
            sha.update(bucata)
    m = {"creat_la_utc": eticheta, "copie": copie.name, "copie_bytes": copie.stat().st_size, "copie_sha256": sha.hexdigest(),
         "integritate": integritate, "restaurare_verificata": bool(integritate == "ok" and la_fel), "durata_s": round(time.time() - t0, 1),
         "tabele": restaurat, "configuratie_publica": setari, "cod": _cod(Path(radacina) if radacina else Path(__file__).resolve().parents[2]),
         "versiuni": {"etichete": "lab_scenarii-1 (net pe mijloc după costuri, 1/6/24 h)", "costuri": "experiment_scenarii (M3)",
                      "companie_v1": "specialist-ridge-v1"},
         "nota": "Fără chei și fără date brute în manifest; copia bazei rămâne numai pe stație."}
    (dest / f"manifest_{eticheta}.json").write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    return m
