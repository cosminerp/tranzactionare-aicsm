"""Verificatorul de autonomie (mandatul 10 §4): PROCES SEPARAT, numai citire din memorie.db. Programat de aplicație la 4 ore
prin executantul de lucrări; nu are nevoie de sesiunea de dezvoltare. Un heartbeat arată numai că procesul rulează, de aceea
se verifică fiecare verigă în registre, de la pornirea observației (pol_puls.reper_observatie):
  1 două colectări distincte · 2 o poveste recepționată · 3 prognoză emisă înainte de rezultat (prospectiv)
  4 maturizare la orizontul principal h = 3 · 5 atribuirea erorii (registrul greșelilor) · 6 reantrenare sau motiv de amânare
  7 decizie nouă după reantrenare · 8 rezultat pereche față de campion · plus: dubluri (nu pot exista: chei primare) și goluri."""
import json
import sqlite3
import time

from _comun import LUCRU, PROIECT, log

H, ZI = 3_600_000, 86_400_000
acum = int(time.time() * 1000)
con = sqlite3.connect(f"file:{(PROIECT / 'date' / 'memorie.db').as_posix()}?mode=ro", uri=True, timeout=60)
q1 = lambda sql, p=(): con.execute(sql, p).fetchone()
tab = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
reper = json.loads(q1("SELECT valoare FROM pol_puls WHERE cheie='reper_observatie'")[0]) if "pol_puls" in tab and q1("SELECT 1 FROM pol_puls WHERE cheie='reper_observatie'") else {}
t0 = int(reper.get("pornit_la", acum - ZI))
P = {}


def proba(k, ok, detaliu):
    P[k] = {"trecut": bool(ok), "detaliu": detaliu}


n = q1("SELECT COUNT(DISTINCT first_seen / 60000) FROM stiri_vazute WHERE first_seen >= ?", (t0,))[0] if "stiri_vazute" in tab else 0
proba("1_doua_colectari", n >= 2, f"{n} minute distincte cu titluri noi văzute de la {t0}")
r = q1("SELECT COUNT(DISTINCT cheie), MIN(t_receptie) FROM gen_emisii WHERE cand_id = 'G1-STI' AND t_receptie >= ?", (t0,)) if "gen_emisii" in tab else (0, None)
proba("2_poveste_receptionata", r[0] > 0, f"{r[0]} povești noi emise de specialistul de știri; prima recepție {r[1]}")
r = q1("SELECT COUNT(*), MIN(emis_la) FROM gen_emisii WHERE provenienta = 'shadow_prospectiv' AND h > 0 AND emis_la >= ? AND emis_la < ts_bara + ? + h * ?", (t0, H, H)) if "gen_emisii" in tab else (0, None)
proba("3_prognoza_inainte_de_rezultat", r[0] > 0, f"{r[0]} emisii prospective scrise înainte de maturizare; prima {r[1]}")
r = q1("SELECT COUNT(*) FROM gen_rezultate g JOIN gen_emisii e USING (cand_id, cheie, symbol, h) WHERE e.provenienta = 'shadow_prospectiv' AND g.h = 3 AND e.emis_la >= ?", (t0,)) if "gen_rezultate" in tab else (0,)
proba("4_maturizare_h3", r[0] > 0, f"{r[0]} rezultate mature la h = 3 pentru emisiile prospective")
re = q1("SELECT valoare, scris_la FROM uf_puls WHERE cheie = 'registru_erori'") if "uf_puls" in tab else None
af = json.loads(re[0]).get("afirmatii", 0) if re else 0
proba("5_atribuirea_erorii", bool(re) and int(re[1]) >= t0 and af > 0, f"registrul greșelilor scris la {re[1] if re else None}, {af} afirmații clasificate")
v = q1("SELECT COUNT(*), MAX(pol_id) FROM pol_versiuni WHERE antrenat_pana IS NOT NULL AND creat_la >= ?", (t0,)) if "pol_versiuni" in tab else (0, None)
am = q1("SELECT valoare, scris_la FROM pol_puls WHERE cheie = 'amanare_reantrenare'") if "pol_puls" in tab else None
proba("6_reantrenare_sau_amanare", v[0] > 0 or (am is not None and int(am[1]) >= t0),
      f"candidați noi: {v[0]} ({v[1]}); amânare: {json.loads(am[0]).get('motiv') if am else '—'}")
cand = q1("SELECT pol_id, creat_la FROM pol_versiuni WHERE rol = 'candidat'") if "pol_versiuni" in tab else None
r = q1("SELECT COUNT(*) FROM pol_decizii WHERE pol_id = ? AND emis_la > ? AND provenienta = 'shadow_prospectiv'", (cand[0], cand[1])) if cand else (0,)
proba("7_decizie_dupa_reantrenare", r[0] > 0, f"candidatul {cand[0] if cand else '—'}: {r[0]} decizii prospective după antrenare")
camp = q1("SELECT pol_id FROM pol_versiuni WHERE rol = 'campion'") if "pol_versiuni" in tab else None
r = q1("SELECT COUNT(*) FROM pol_rezultate a JOIN pol_rezultate b ON b.cheie = a.cheie AND b.symbol = a.symbol AND b.h = a.h "
       "JOIN pol_decizii d ON d.pol_id = a.pol_id AND d.cheie = a.cheie AND d.symbol = a.symbol AND d.h = a.h "
       "WHERE a.pol_id = ? AND b.pol_id = ? AND d.provenienta = 'shadow_prospectiv'", (camp[0], cand[0])) if (camp and cand) else (0,)
proba("8_rezultat_pereche", r[0] > 0, f"{r[0]} rezultate pereche campion / candidat pe oportunități prospective")
# goluri: ore fără nicio lumânare nouă de la pornire (feed întrerupt) și ore fără pas al academiei
gol_c = [int(x[0]) for x in con.execute("SELECT DISTINCT ts FROM candles WHERE ts >= ? ORDER BY ts", (t0 - H,))] if "candles" in tab else []
lipsa = [t for t in range(((t0 // H) + 1) * H, (acum // H) * H - H, H) if t not in set(gol_c)]
gol_a = [int(x[0]) for x in con.execute("SELECT ts FROM acad_bare WHERE ts >= ?", (t0,))] if "acad_bare" in tab else []
lipsa_a = [t for t in range(((t0 // H) + 1) * H, (acum // H) * H - 2 * H, H) if t not in set(gol_a)]
puls = q1("SELECT valoare FROM pol_puls WHERE cheie='puls'") if "pol_puls" in tab else None
pu = json.loads(puls[0]) if puls else {}
out = {"scris_la_ms": acum, "observatie": reper, "ore_observate": round((acum - t0) / H, 1), "probe": P,
       "trecute": sum(p["trecut"] for p in P.values()), "total": len(P), "lipsa": [k for k, p in P.items() if not p["trecut"]],
       "goluri": {"ore_fara_lumanari": lipsa[:48], "ore_fara_pas_academie": lipsa_a[:48]},
       "heartbeat": {"ultimul_pas_politica": pu.get("ultimul_pas"), "nota": "heartbeat-ul arată numai că procesul rulează"},
       "observatie_incheiata": (acum - t0) >= 24 * H and P["6_reantrenare_sau_amanare"]["trecut"] and P["8_rezultat_pereche"]["trecut"],
       "proces": "separat (executantul de lucrări), numai citire"}
d = LUCRU / "verificare"
d.mkdir(parents=True, exist_ok=True)
(d / f"verificare_{acum}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
(d / "ultima.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
log("verificare:", out["trecute"], "/", out["total"], "lipsesc", out["lipsa"])
