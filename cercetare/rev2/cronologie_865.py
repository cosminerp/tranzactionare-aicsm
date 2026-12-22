"""Audit 22.12, punctul 2: de ce filtrul temporal strict (ts ≤ intrarea) schimbă 795 din cele 865 de decizii B (226 + 569).
Separă ora CALCULULUI de ora PERSISTĂRII: rândul M23 (estimarea legată de tranzacție) se scrie după deschidere, dar aceeași estimare
există în m19_decizii, scrisă la ora deciziei, înainte de ordin. Pentru fiecare ID: (a) rândul M23 e scris după intrare? cu cât;
(b) există un rând m19 pentru aceeași bară și piață, cu ora ≤ intrarea? (c) decizia B din estimarea m19 = decizia istorică?
Cazurile fără dovadă m19 rămân „cronologie nedemonstrabilă” și se raportează separat. Numai citire; agregate."""
import json, sqlite3, sys
sys.path.insert(0, "/home/claude/tranzactionare-aicsm")
from pariuai import selectie_m43_net as SN
ACUM = 1797881136359; ZI = 86_400_000
c = sqlite3.connect("/home/claude/r07net/copie.db")
E = [e for e in SN.colecteaza(c, ACUM) if e["eligibil_lectie"] and e["R_C"] is not None and e["t_intrare"] >= ACUM - 3 * ZI]
out = {"id_uri": len(E), "ferestre": {}}
def una(sub):
    r = {"intrari": len(sub), "m23_scris_dupa_intrare": 0, "m23_scris_la_sau_inainte": 0, "intarziere_ms": [], "cu_dovada_m19_inainte_de_intrare": 0,
         "fara_dovada_m19": 0, "decizie_m19_egala_cu_istoricul": 0, "decizie_m19_diferita": 0, "estimare_m19_egala_cu_m23_la_0_05_pb": 0,
         "decizii_schimbate_de_filtrul_strict": 0, "din_ele_cu_dovada_m19": 0, "calcul_inainte_de_intrare_ms": []}
    for e in sub:
        m23 = c.execute("SELECT e_net, ts FROM m23_enet WHERE trade_id = ?", (e["id"],)).fetchall()
        it = c.execute("SELECT simbol, bara_ts, sens FROM m15_intentii WHERE trade_id = ?", (e["id"],)).fetchone()
        dupa = bool(m23) and m23[0][1] > e["t_intrare"]
        if m23:
            r["m23_scris_dupa_intrare" if dupa else "m23_scris_la_sau_inainte"] += 1; r["intarziere_ms"].append(m23[0][1] - e["t_intrare"])
        ist = "intrare" if e["est_vechi"] is None or e["est_vechi"] >= -15.0 else "refuz"
        strict = "intrare" if (not m23 or dupa or m23[0][0] is None or m23[0][0] >= -15.0) else "refuz"     # regula oglinzii cu ts ≤ intrarea
        schimbat = strict != ist; r["decizii_schimbate_de_filtrul_strict"] += schimbat
        m19 = c.execute("SELECT e_long_pb, e_short_pb, ts FROM m19_decizii WHERE bara_ts = ? AND simbol = ? AND ts <= ? ORDER BY ts DESC LIMIT 1",
                        (it[1], it[0], e["t_intrare"])).fetchone() if it else None
        if m19 and (m19[0] if e["sens"] > 0 else m19[1]) is not None:
            est = m19[0] if e["sens"] > 0 else m19[1]
            r["cu_dovada_m19_inainte_de_intrare"] += 1; r["din_ele_cu_dovada_m19"] += schimbat
            r["calcul_inainte_de_intrare_ms"].append(e["t_intrare"] - m19[2])
            d19 = "intrare" if est >= -15.0 else "refuz"
            r["decizie_m19_egala_cu_istoricul" if d19 == ist else "decizie_m19_diferita"] += 1
            if m23 and m23[0][0] is not None and abs(est - m23[0][0]) <= 0.05: r["estimare_m19_egala_cu_m23_la_0_05_pb"] += 1
        else: r["fara_dovada_m19"] += 1
    for k in ("intarziere_ms", "calcul_inainte_de_intrare_ms"):
        v = sorted(r[k]); r[k] = {"n": len(v), "min": v[0], "mediana": v[len(v) // 2], "max": v[-1]} if v else None
    return r
for nume, a, z in (("ultimele_24h", ACUM - ZI, ACUM + 1), ("48h_anterioare", ACUM - 3 * ZI, ACUM - ZI)):
    out["ferestre"][nume] = una([e for e in E if a <= e["t_intrare"] < z])
json.dump(out, open(sys.argv[1] if len(sys.argv) > 1 else "/home/claude/rev2/cronologie_865_rezultat.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1))
