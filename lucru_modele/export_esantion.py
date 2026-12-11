"""Mandatul 09: o copie REDUSĂ a bazei (numai citire din memorie.db) pentru dezvoltarea în cloud pe date reale:
tabelele „Cine urmează?” (uf_*), academia (acad_puls, acad_trials, acad_roluri), contul firmei (pm_marcaje), știrile din ultimele 21 de
zile, lumânările pieței-pilot din ultimele 80 de zile, cotațiile (inregistrari) și fundingul din ultimele 21 de zile. Fără setări, chei, cont."""
import sqlite3
import time
from pathlib import Path

from _comun import LUCRU, PROIECT, log

dest = LUCRU / "export" / "esantion.db"
dest.parent.mkdir(parents=True, exist_ok=True)
tmp = dest.with_suffix(".tmp")
if tmp.exists():
    tmp.unlink()
src = sqlite3.connect(f"file:{(PROIECT / 'date' / 'memorie.db').as_posix()}?mode=ro", uri=True, timeout=60)
src.execute(f"ATTACH DATABASE '{tmp.as_posix()}' AS e")
acum = int(time.time() * 1000)
Z = 86_400_000
tab = {r[0]: r[1] for r in src.execute("SELECT name, sql FROM sqlite_master WHERE type='table'")}


def copie(nume, where="", params=()):
    if nume not in tab:
        log("lipsește", nume)
        return
    src.execute(tab[nume].replace(f"CREATE TABLE {nume}", f"CREATE TABLE e.{nume}").replace(f"CREATE TABLE IF NOT EXISTS {nume}", f"CREATE TABLE e.{nume}"))
    src.execute(f"INSERT INTO e.{nume} SELECT * FROM main.{nume} {where}", params)
    src.commit()
    log(nume, src.execute(f"SELECT COUNT(*) FROM e.{nume}").fetchone()[0])


for t in sorted(n for n in tab if n.startswith("uf_")):
    copie(t)
for t in ("acad_puls", "acad_trials", "acad_roluri", "pm_marcaje", "uf_puls"):
    if t not in [r[0] for r in src.execute("SELECT name FROM e.sqlite_master")]:
        copie(t)
copie("news", "WHERE COALESCE(received_ts, avail_ts, ts) >= ?", (acum - 21 * Z,))
copie("candles", "WHERE ts >= ?", (acum - 80 * Z,))
copie("inregistrari", "WHERE ts >= ?", (acum - 21 * Z,))
copie("funding", "WHERE ts >= ?", (acum - 30 * Z,))
for t in ("spread_istoric", "lab_scenarii"):
    copie(t, "WHERE ts >= ?", (acum - 21 * Z,))
src.execute("DETACH DATABASE e")
src.close()
c = sqlite3.connect(str(tmp))
c.execute("VACUUM")
c.close()
tmp.replace(dest)
log("gata", dest, round(dest.stat().st_size / 2**20, 1), "MB")
