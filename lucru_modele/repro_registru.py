"""Mandatul 09 §A: reproduce registrul greșelilor (erori-1, rularea 42 [AI]) direct pe baza stației, NUMAI CITIRE.
1) la as_of-ul copiei folosite de culoar (11.12 02:13 UTC): trebuie să dea 799 de afirmații clasificate, 696 utile;
2) acum: aceleași reguli, fereastra mutată; diferența explicată (afirmații intrate / ieșite din fereastră, maturizate între timp);
3) populația fiecărui procent (numitorul = afirmațiile utile) și excluderile (ambigue, indisponibile);
4) sumele contrafactuale la 1.000 USD / afirmație SEPARAT de rezultatul economic al conturilor virtuale ale firmei (pm_marcaje).
Codul registrului se încarcă din fișierul instalat în aplicație (aceeași implementare, fără a doua)."""
import importlib.util
import json
import sqlite3
import time
from datetime import datetime, timezone

import pandas as pd

from _comun import PROIECT, log, rezultat, sha256

f = PROIECT / "pariuai" / "company" / "registru_erori.py"
spec = importlib.util.spec_from_file_location("registru_erori", f)
RE = importlib.util.module_from_spec(spec)
spec.loader.exec_module(RE)
con = sqlite3.connect(f"file:{(PROIECT / 'date' / 'memorie.db').as_posix()}?mode=ro", uri=True, timeout=60)

AS_OF = int(datetime(2026, 12, 11, 2, 13, tzinfo=timezone.utc).timestamp() * 1000)
ACUM = int(time.time() * 1000)


def rezumat(acum):
    r = RE.registru(con, acum)
    m = RE.afirmatii(con, acum)
    util = int(r.get("acoperire", {}).get("mature_utile", 0))
    return r, m, {
        "as_of_utc": datetime.fromtimestamp(acum / 1000, timezone.utc).strftime("%Y-%m-%d %H:%M"),
        "afirmatii_clasificate": r.get("afirmatii"), "utile": util,
        "excluderi": {k: r.get("acoperire", {}).get(k) for k in ("ambigue", "indisponibile")},
        "procente": {c: {"n": v["n"], "din": util, "pct": v["pct"], "zile": v["zile"], "usd_contrafactual": v["usd_contrafactual"]}
                     for c, v in r.get("clase", {}).items()},
        "usd_contrafactual_total": r.get("usd_contrafactual_total"), "abtineri": r.get("abtineri"),
        "provenienta": r.get("acoperire", {}).get("provenienta")}


r0, m0, A = rezumat(AS_OF)
r1, m1, B = rezumat(ACUM)
k = lambda m: set(zip(m["event_id"], m["tinta"], m["h"])) if len(m) else set()
K0, K1 = k(m0), k(m1)
iesite = K0 - K1
intrate = K1 - K0
dif = {"iesite_din_fereastra": len(iesite), "intrate": len(intrate)}
if len(m1):
    nou = m1[[x in intrate for x in zip(m1["event_id"], m1["tinta"], m1["h"])]]
    dif["intrate_emise_dupa_as_of"] = int((nou["t_emitere"] > AS_OF).sum())
    dif["intrate_emise_inainte_dar_maturizate_dupa"] = int((nou["t_emitere"] <= AS_OF).sum())

# rezultatul economic al conturilor virtuale ale firmei (marcaj la piață), aceeași fereastră de 14 zile — NU sume contrafactuale
cont = {}
try:
    mk = pd.read_sql("SELECT cont, ts, net FROM pm_marcaje WHERE ts <= ? ORDER BY ts", con, params=[ACUM])
    for c, g in mk.groupby("cont"):
        g0 = g[g["ts"] >= ACUM - 14 * RE.ZI]
        if len(g0):
            cont[c] = {"net_inceput": round(float(g0["net"].iloc[0]), 2), "net_acum": round(float(g0["net"].iloc[-1]), 2),
                       "variatie_usd": round(float(g0["net"].iloc[-1] - g0["net"].iloc[0]), 2),
                       "de_la_utc": datetime.fromtimestamp(int(g0["ts"].iloc[0]) / 1000, timezone.utc).strftime("%Y-%m-%d %H:%M")}
except Exception as e:                                       # noqa: BLE001
    cont = {"eroare": repr(e)[:200]}

rezultat("registru_erori_repro", {
    "mandat": "09 §A", "cod": str(f), "sha256_cod": sha256(f), "versiune_reguli": RE.REGULI["versiune"],
    "la_as_of_culoar": A, "reprodus": A["afirmatii_clasificate"] == 799 and A["utile"] == 696,
    "acum": B, "diferenta": dif,
    "rezultat_economic_conturi_virtuale": cont,
    "nota": ("sumele „usd_contrafactual” = 1.000 USD noțional pe afirmație, „Cine urmează?” nu trimite ordine; rezultatul economic "
             "este al conturilor virtuale ale firmei (pm_marcaje.net), pe aceeași fereastră; erorile din reluare servesc ipotezelor, "
             "examenul folosește numai date viitoare"),
})
log("gata")
