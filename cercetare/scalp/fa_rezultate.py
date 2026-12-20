"""Strânge pentru pagina „Scalping” catalogul regulilor și rezultatele măsurate (sesiunile 4–5) într-un singur fișier:
pariuai/scalp_rezultate.json. Nu calculează nimic nou; numai copiază cifrele din fișierele de rezultate."""
import json, os, re
AICI = os.path.dirname(os.path.abspath(__file__))
s4 = json.load(open(os.path.join(AICI, "studiu_reguli_rezultat.json"), encoding="utf-8"))
s5 = json.load(open(os.path.join(AICI, "studiu_dovada_rezultat.json"), encoding="utf-8"))
sc = s5["reguli_cu_final"]
COD = {f"R0{i}": f"R0{i}" for i in range(1, 9)}
ALTE = {"R09": "Aplicată: fiecare intrare măsurată are stopul stabilit dinainte.",
        "R10": "Măsurat: în 30 de minute prețul se mișcă median 33 pb; trece de 42 pb (2 × cost) în 41% din ferestre.",
        "R23": "Măsurat: refuzul țintelor sub 2 × cost nu schimbă semnul rezultatului.",
        "R30": "Măsurat: refuzul țintelor sub 2 × cost nu schimbă semnul rezultatului.",
        "R27": "Aplicată: costul se socotește separat de mișcarea brută, în toate măsurătorile.",
        "R32": "Măsurat: stopul mutat la intrare nu schimbă măsurabil rezultatul (varianta „stop mutat”)."}
STARE = {"T1": "măsurabilă pe lumânări", "T2": "așteaptă cotații la secundă (colectorul strânge din 20.12.2026)", "N": "neevaluabilă: cere flux de tranzacții sau carte de ordine",
         "M": "regulă de metodă"}


def cifre(reg):
    o = {}
    for scara, per in (("1_minut", "dezvoltare"), ("1_minut", "final"), ("1_ora", "evaluare"), ("1_ora", "final"), ("nasdaq_5m", "final")):
        for d in ("L", "S"):
            x = sc.get(scara, {}).get("reguli", {}).get(reg, {}).get(per, {}).get(d, {}).get("imediat")
            if x: o[f"{scara}/{per}/{d}"] = [x[0], x[1], x[2], x[4]]
    return o


catalog = []
for linie in open(os.path.join(AICI, "reguli_biblioteca.md"), encoding="utf-8"):
    cel = [a.strip() for a in linie.strip().strip("|").split("|")]
    if len(cel) < 4 or not re.fullmatch(r"R\d\d", cel[0]): continue
    nr, text, sursa, date, stare = (cel[0], cel[1], cel[2], cel[3], cel[4]) if len(cel) >= 5 else (cel[0], cel[1], cel[2], "—", cel[3])
    r = {"nr": nr, "regula": text, "sursa": sursa, "date": date, "stare": stare, "stare_text": STARE.get(re.split(r"[ /(]", stare)[0], stare)}
    if nr in COD:
        r["masurat"] = cifre(nr); r["concluzie"] = "Măsurată pe LONG și SHORT: nu trece pragul după costuri."
    elif nr in ALTE:
        r["concluzie"] = ALTE[nr]
    catalog.append(r)
for cod, text in (("H1", "Continuare după ieșirea din intervalul ultimelor 60 de bare."), ("H1V", "Aceeași ieșire din interval, numai cu volum de cel puțin 1,5 ori media."),
                  ("H2", "Presiune fără progres: volum mare într-un sens, preț care nu înaintează → revenire (partea agresivă e inferată)."),
                  ("VW", "Regula din clip: peste VWAP-ul zilei și peste prețul de acum 60 de bare → LONG; oglindit SHORT."), ("TREND", "Martor: mergi cu mișcarea ultimelor 60 de bare.")):
    catalog.append({"nr": cod, "regula": text, "sursa": "mandat / clip / martor", "date": "lumânări", "stare": "T1", "stare_text": STARE["T1"], "masurat": cifre(cod),
                    "concluzie": "Măsurată pe LONG și SHORT: nu trece pragul după costuri."})
out = {"facut_din": ["studiu_reguli_rezultat.json", "studiu_dovada_rezultat.json", "reguli_biblioteca.md"],
       "verdict": "Pierdere după costuri la 1 și 5 minute pe crypto; avantaj nedovedit pe oră și pe Micro Nasdaq. 0 din 650 de combinații trec pragul fixat dinainte.",
       "legenda_masurat": "scară/perioadă/direcție → [tranzacții, brut pb, net pb, t pe zile]",
       "catalog": catalog, "putere_impuls": s5["putere_impuls"], "marime": s5["marime"], "miscare_obisnuita": s4["miscare_obisnuita"],
       "candidati": [{"nume": "Model pe oră, cele mai clare 10%", "final": "+19,9 pb net pe 475 de tranzacții (1–19.12)", "de_ce_nu": "t 0,44; pe zi între −151 și +298 USD; septembrie −34,8 pb; fără cele mai bune 3 zile −1.475 USD"},
                     {"nume": "Micro Nasdaq 5 min, ieșire din interval cu volum, LONG", "final": "+1,3 pb pe 19 tranzacții", "de_ce_nu": "practic zero (t 0,15)"},
                     {"nume": "Micro Nasdaq 5 min, regula din clip, LONG", "final": "+0,7 pb pe 33 de tranzacții", "de_ce_nu": "practic zero (t 0,10)"}],
       "prognoza_pb": {r: {d: sc["1_minut"]["reguli"][r]["dezvoltare"][d]["imediat"][1] for d in ("L", "S")} for r in sc["1_minut"]["reguli"]}}
json.dump(out, open(os.path.join(AICI, "..", "..", "pariuai", "static", "scalp_rezultate.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
print(len(catalog), "reguli;", os.path.getsize(os.path.join(AICI, "..", "..", "pariuai", "static", "scalp_rezultate.json")), "octeți")
