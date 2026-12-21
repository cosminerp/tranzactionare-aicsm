"""Sugestia TAI-10H H03: B istoric recalculat cu regula EXACTĂ a oglinzii (laborator_oglinda.inregistreaza), pe aceleași ID-uri ca
B la risc egal din instantaneul 21.12 19:25 UTC, cu datele disponibile la intrare (rândurile m43_legatura / m23_enet cu ts ≤ intrarea),
separat pe ultimele 24 h și pe cele 48 h anterioare. „La intrare” = ce vede oglinda la înregistrare: firul rulează la 60 s, deci
rândurile cu ts ≤ intrarea + 60 s (rândurile M23 se scriu la 0–0,74 s după execuția de intrare: estimarea e calculată înainte de ordin,
dar ora rândului e a scrierii). Varianta strictă (ts ≤ intrarea, fără toleranță) e raportată separat ca sensibilitate. Neverificabil = decizia oglinzii depinde de rânduri scrise după intrare (cu ele
și fără ele decizia diferă) sau sursa nu are ora. Paritate acceptată numai cu 0 decizii diferite și 0 neverificabile în fiecare
fereastră; altfel seriile rămân distincte. Numai citire; agregate."""
import json, math, sqlite3, sys
sys.path.insert(0, "/home/claude/tranzactionare-aicsm")
from pariuai import selectie_m43_net as SN, laborator_oglinda as LO
ACUM = 1797881136359; ZI = 86_400_000
c = sqlite3.connect("/home/claude/r07net/copie.db")
E = [e for e in SN.colecteaza(c, ACUM) if e["eligibil_lectie"] and e["R_C"] is not None]
TOL = 60_000
def est_oglinda(tid, pana_la):
    """Exact ordinea din laborator_oglinda.inregistreaza: M43 unic cu e_net_inainte_plafon; altfel M23 unic cu e_net și miscare_pb; altfel None."""
    cond, a = ("", (tid,)) if pana_la is None else (" AND ts <= ?", (tid, pana_la))
    r = c.execute("SELECT e_net_inainte_plafon FROM m43_legatura WHERE trade_id = ?" + cond, a).fetchall()
    if len(r) == 1 and r[0][0] is not None: return float(r[0][0]), "m43"
    r = c.execute("SELECT e_net, miscare_pb FROM m23_enet WHERE trade_id = ?" + cond, a).fetchall()
    if len(r) == 1 and r[0][0] is not None and r[0][1] is not None: return float(r[0][0]), "m23 (cu descompunere)"
    return None, None
dec_o = lambda est: "refuz" if est is not None and est < LO.PRAG_B_PB else "intrare"
dec_h = lambda e: "intrare" if e["est_vechi"] is None or e["est_vechi"] >= -15.0 else "refuz"
def sursa_istorica(e):
    t = e["estimari"]
    if t["sursa"] == "m43" and t["inainte_plafon"] is not None: return "m43"
    l23 = c.execute("SELECT e_net, miscare_pb FROM m23_enet WHERE trade_id = ? AND ts <= ?", (e["id"], ACUM)).fetchall()
    if len(l23) == 1 and l23[0][0] is not None: return "m23 fără miscare_pb" if l23[0][1] is None else "m23 (cu descompunere)"
    return "text" if t["text"] is not None else "lipsă"
lag = sorted(r[0] - r[1] for r in c.execute("SELECT x.ts, t.entry_ts FROM m23_enet x JOIN trades t ON t.id = x.trade_id WHERE t.mode = 'simulare' AND t.entry_ts >= ?", (ACUM - 3 * ZI,)))
fara_ora = sum(1 for _ in c.execute("SELECT 1 FROM m43_legatura WHERE ts IS NULL UNION ALL SELECT 1 FROM m23_enet WHERE ts IS NULL"))
out = {"sursa": "instantaneu 21.12.2026 19:25:36 UTC (sha256 4b2c475c…), copia izolată; aceleași ID-uri ca B la risc egal", "randuri_sursa_fara_ora": fara_ora, "m43_legatura_randuri_in_ferestre": c.execute("SELECT COUNT(*) FROM m43_legatura WHERE ts >= ?", (ACUM - 3 * ZI,)).fetchone()[0],
       "intarziere_rand_m23_dupa_intrare_ms": {"n": len(lag), "min": lag[0], "mediana": lag[len(lag) // 2], "max": lag[-1]} if lag else None, "ferestre": {}}
for nume, a, z in (("ultimele_24h", ACUM - ZI, ACUM + 1), ("48h_anterioare", ACUM - 3 * ZI, ACUM - ZI)):
    sub = [e for e in E if a <= e["t_intrare"] < z]
    dif, nev, motive, Rh, Ro = [], 0, {}, 0.0, 0.0
    strict_dif = 0
    for e in sub:
        est_i, src_i = est_oglinda(e["id"], e["t_intrare"] + TOL); est_t, _ = est_oglinda(e["id"], None); est_1s, _ = est_oglinda(e["id"], e["t_intrare"] + 1000)
        do, dh = dec_o(est_i), dec_h(e)
        if do != dec_o(est_t) or do != dec_o(est_1s): nev += 1
        if dec_o(est_oglinda(e["id"], e["t_intrare"])[0]) != dh: strict_dif += 1
        if dh == "intrare": Rh += e["R_C"]
        if do == "intrare": Ro += e["R_C"]
        if do != dh:
            dif.append(e); k = f"istoric {dh} / oglinda {do}: sursa istorică {sursa_istorica(e)} → oglinda {src_i or 'fără estimare (acceptă)'}"
            motive[k] = motive.get(k, 0) + 1
    out["ferestre"][nume] = {"intrari": len(sub), "decizii_diferite": len(dif), "neverificabile": nev, "motive": motive,
                             "B_istoric_R": round(Rh, 3), "B_regula_oglinzii_R": round(Ro, 3), "diferenta_net_R": round(Ro - Rh, 3),
                             "pastrate_istoric": sum(dec_h(e) == "intrare" for e in sub), "pastrate_oglinda": sum(dec_o(est_oglinda(e["id"], e["t_intrare"] + TOL)[0]) == "intrare" for e in sub),
                             "sensibilitate_stricta_ts_le_intrare_decizii_diferite": strict_dif,
                             "paritate": len(dif) == 0 and nev == 0}
out["verdict"] = "paritate acceptată" if all(v["paritate"] for v in out["ferestre"].values()) else "fără paritate: seriile B istoric și B-oglindă rămân distincte"
json.dump(out, open("/home/claude/tranzactionare-aicsm/cercetare/rev2/paritate_b_oglinda_rezultat.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1))
