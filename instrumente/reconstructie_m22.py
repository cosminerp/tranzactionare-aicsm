"""Mandatul 22 §1.4 — reconstruirea ultimelor 72 h de termene eligibile, de la înghețarea fiecărei cohorte, numai din probe:
registrul (pred21, lipsa21, inst21, termen21 dacă există), conturile (pas21), supraveghetorul (versiunea instalată). Unde lipsesc
probe: „necunoscut”. Nu fabrică decizii. Numai citire.

Utilizare: python reconstructie_m22.py <director date/m21> <supraveghetor.json> [acum_ms]"""
import json
import sqlite3
import sys
import time
from pathlib import Path

H = 3_600_000
d = Path(sys.argv[1])
sv = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")) if len(sys.argv) > 2 and Path(sys.argv[2]).exists() else {}
acum = int(sys.argv[3]) if len(sys.argv) > 3 else int(time.time() * 1000)
con = sqlite3.connect(f"file:{d / 'registru.db'}?mode=ro", uri=True)
tab = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
coh = [json.loads(p) for (p,) in con.execute("SELECT payload FROM cohorta21")]
J = {}
if "termen21" in tab:
    J = {json.loads(p)["T"]: json.loads(p) for (p,) in con.execute("SELECT payload FROM termen21")}
inst = sorted(t for (t,) in con.execute("SELECT DISTINCT ts FROM inst21"))
out = {"acum_ms": acum, "versiune_care_ruleaza": sv.get("versiune_buna"), "cod_detectat_de_supraveghetor": sv.get("cod"),
       "evenimente_supraveghetor": sv.get("evenimente", [])[:6], "cohorte": []}
for c in sorted(coh, key=lambda c: c["inghetat_la_ms"]):
    t0 = max(c["inghetat_la_ms"], acum - 72 * H)
    termene = []
    for T in range((t0 // (6 * H) + 1) * 6 * H, acum + 1, 6 * H):
        if T <= c["inghetat_la_ms"]:
            continue
        hs = [h for h in (6, 24) if T % (h * H) == 0]
        n_p = con.execute("SELECT COUNT(*), MIN(json_extract(payload,'$.emis')), MAX(json_extract(payload,'$.emis')) FROM pred21 WHERE cohorta = ? AND t = ?",
                          (c["id"], T)).fetchone()
        n_l = con.execute("SELECT COUNT(*) FROM lipsa21 WHERE cohorta = ? AND t = ?", (c["id"], T)).fetchone()[0]
        q = [x for x in inst if T - 10 * 60_000 <= x <= T + 10 * 60_000]
        if n_p[0]:
            st = "emis la timp" if n_p[2] <= T + 60_000 else "emis întârziat (?)"
        elif n_l:
            st = "ratat (înregistrat)"
        elif T > acum - 60_000:
            st = "în viitor / în fereastră"
        else:
            st = "necunoscut (nicio probă: nici predicție, nici lipsă)"
        termene.append({"T": T, "orizonturi": hs, "stare": st, "predictii": n_p[0], "emitere_ms_dupa_T": (n_p[1] - T, n_p[2] - T) if n_p[0] else None,
                        "lipsa": n_l, "instantanee_in_±10min": len(q), "jurnal": (J.get(T) or {}).get("stare", "fără jurnal (versiune fără termen21)")})
    conturi = {}
    for f in [d / f"cont_{c['id']}.db", d / "cont.db"]:
        if f.exists():
            cc = sqlite3.connect(f"file:{f}?mode=ro", uri=True)
            try:
                conturi[f.name] = cc.execute("SELECT varianta, COUNT(*) FROM pas21 GROUP BY varianta").fetchall()
            finally:
                cc.close()
    out["cohorte"].append({"id": c["id"], "sha_model": c["sha_model"], "sha_cod": c.get("sha_cod"), "sha_flux": c.get("sha_flux"),
                           "inghetat_la_ms": c["inghetat_la_ms"], "termene": termene, "pasi_cont": conturi})
for f in sorted((d / "kraken").glob("*_mark_1h.json")):
    m = json.loads(f.read_text())
    out.setdefault("colector_m21", {})[f.stem] = {"ultimul_inchis_s": m.get("ultimul_inchis"), "ore_lipsa": m.get("ore_lipsa")}
print(json.dumps(out, ensure_ascii=False, indent=1))
