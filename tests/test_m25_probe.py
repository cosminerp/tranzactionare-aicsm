"""M25 §2.1–2.2: dovezile porții sunt calculate (nu constante), progresul cumulativ și termenele ratate apar separat."""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pariuai import progres_m24 as pm  # noqa: E402

ZI = 24 * 3_600_000
H = 3_600_000
OK = []


def check(n, c, i=""):
    OK.append(bool(c)); print(("OK  " if c else "EȘEC") + " " + n + " " + str(i))


acum = 21000 * ZI + 5 * H
fin = acum // ZI * ZI


def ist(n150=2.0, risc=1.0, sha=True, termene=360):
    out = []
    for i in range(termene):
        m = fin - 90 * ZI + i * 6 * H + H
        out.append(dict(t=m - 7 * H, stare="evaluat", matur_la=m, net=3.0, n=1, selectie=1.0, net150=n150, risc_raport=risc,
                        lipsa_martor=0, sha_slot="a" if sha else None, sha_scor="b", medii={"long": 0, "short": 0}, sensuri=["long"]))
    return out


bun = pm.probe_perechi_90z({"istoric_evaluare": ist()}, acum)
check("toate dovezile adevărate pe date complete și favorabile", bun["cost_150"] and bun["risc_comparabil"] and bun["registru_reconciliat"], bun)
r = pm.probe_perechi_90z({"istoric_evaluare": ist(n150=-1.0)}, acum)
check("cost +50% negativ → cost_150 fals", not r["cost_150"])
r = pm.probe_perechi_90z({"istoric_evaluare": ist(risc=3.0)}, acum)
check("risc ex ante de 3× universul → risc_comparabil fals", not r["risc_comparabil"])
r = pm.probe_perechi_90z({"istoric_evaluare": ist(), "termene_ratate": [dict(t=fin - 10 * ZI, motiv="repornire")]}, acum)
check("un termen ratat (și după repornire) → registru nereconciliat", not r["registru_reconciliat"] and r["registru_detalii"]["ratate"] == 1)
r = pm.probe_perechi_90z({"istoric_evaluare": ist(sha=False)}, acum)
check("amprentă lipsă → registru nereconciliat", not r["registru_reconciliat"])
c = pm.curba({"istoric_evaluare": ist(termene=40), "termene_ratate": [dict(t=fin - 2 * ZI, motiv="x")], "politica": "p"}, acum)
check("progres cumulativ separat de ferestre și termenele ratate listate", c["cumulativ"]["termene"] == 40 and len(c["termene_ratate"]) == 1)
check("verdict nedovedit cu dovezile lipsă", c["verdict"] == "nedovedit" and "cost_150" in c["lipsuri"])
print("REZULTAT:", "TOATE OK" if all(OK) else f"{OK.count(False)} EȘECURI")
sys.exit(0 if all(OK) else 1)
