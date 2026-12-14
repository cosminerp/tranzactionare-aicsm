"""[M26 §4] Registrul celor 72 de metode (metode.json din pachet). O intrare în registru NU este o implementare: starea
„implementat / testat / activ în umbră” vine numai din codul și testele de mai jos, iar „activ în umbră” numai dacă stația a
produs efectiv un rezultat recent. Stările: propus, lipsă date, implementat, testat, activ în umbră, respins, retras.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

CATALOG = Path(__file__).resolve().parent / "date_m26" / "metode.json"

# id -> (modul.funcție, teste, metrică, date necesare, semnal de activitate în stare)
IMPLEMENTARI = {
    "E26-M01": ("model_m26.prag_pb + observator_m26._sesiune", "test_m26_ciclu", "stabilitatea frecvenței salturilor pe monede",
                "bare de minut 24 h", "prognoze"),
    "E26-M02": ("model_m26.prezice (wj) / antreneaza_lot", "test_m26_ciclu", "Brier și pierderea log. pe 3 clase vs frecvență",
                "bare de minut", "prognoze"),
    "E26-M03": ("model_m26.prezice (wd, numai pe salturi mature)", "test_m26_ciclu", "pierderea log. pe toate oportunitățile",
                "salturi mature", "prognoze"),
    "E26-M09": ("model_m26 (regresie cuantilă 10/50/90, IRLS și pinball online)", "test_m26_ciclu", "pierderea pinball / acoperire",
                "etichete mature", "prognoze"),
    "E26-M10": ("continuare_m25.antreneaza_m10 / decizie_m10", "test_m26_continuare", "net vs 6 h, 24 h, M25 pe aceleași intrări",
                "registrul M21 (≥ 60 etichete)", "continuare"),
    "E26-M13": ("continuare_m25.antreneaza_m13 / decizie_m13", "test_m26_continuare", "net pe negativele de la ora 6 vs ieși/păstrează toate",
                "registrul M21 (≥ 30 negative)", "continuare"),
    "E26-M18": ("generatii_m26 (copil „lider” + martor „lider permutat”)", "test_m26_generatii", "Brier pereche vs părinte",
                "fișe recurente cu ipoteza „lider”", "generatii"),
    "E26-M22": ("wsfeed.dezechilibru_carte → trăsătura „carte” (copil)", "test_m26_cotatii", "Brier pereche după latență",
                "cartea de ordine (10 piețe abonate) — se acumulează", None),
    "E26-M25": ("stiri_m26.incredere", "test_m26_stiri", "precizia pe simboluri omonime", "știri cu recepție credibilă", "stiri"),
    "E26-M26": ("stiri_m26 (Jaccard ≥ 0,6 în 48 h)", "test_m26_stiri", "precizia / acoperirea grupării", "știri", "stiri"),
    "E26-M27": ("stiri_m26 (cifre și entități noi în poveste)", "test_m26_stiri", "noutatea pe actualizări", "știri", "stiri"),
    "E26-M28": ("stiri_m26.clase (reguli; partea învățată: lipsă exemple etichetate)", "test_m26_stiri", "F1 macro vs reguli", "știri", "stiri"),
    "E26-M34": ("stiri_m26.studiu_durata", "test_m26_stiri", "rezidual semnat 1/6/12/24 h, înjumătățire", "știri maturizate 25 h", "studiu_stiri"),
    "E26-M35": ("stiri_m26.studiu_durata (consumata)", "test_m26_stiri", "corelația înainte/după disponibilitate", "știri cu ceas credibil", "studiu_stiri"),
    "E26-M40": ("stiri_m26.vector + copil cu text (generatii_m26)", "test_m26_generatii", "net / Brier suplimentar al ramurii cu text",
                "știri disponibile la emitere", "generatii"),
    "E26-M41": ("model_m26.actualizeaza + observator_m26._etichete (cursor atomic)", "test_m26_ciclu", "online vs înghețat (candidatul „inghetat”)",
                "etichete mature", "prognoze"),
    "E26-M43": ("generatii_m26._deriva (Page–Hinkley)", "test_m26_generatii", "alarme false pe schimbări simulate", "scoruri orare", "generatii"),
    "E26-M49": ("voci_m49.calculeaza", "test_m26_generatii", "USD cu/fără fiecare voce, eroare standard, decizii schimbate",
                "predicții evaluate (orizont 6)", "voci"),
    "E26-M57": ("generatii_m26._specialisti", "test_m26_generatii", "avantaj față de părinte pe zile noi", "fișe în ≥ 3 zile", "generatii"),
    "E26-M58": ("generatii_m26._alege_mutatii / _aplica / valideaza_config", "test_m26_generatii", "Brier pereche cu părintele",
                "o generație", "generatii"),
    "E26-M64": ("generatii_m26._alege_mutatii (activ după ≥ 20 candidați încheiați)", "test_m26_generatii", "îmbunătățire pe oră de calcul",
                "≥ 20 de candidați încheiați", None),
}
LIPSA_DATE = {
    "E26-M22": "cartea de ordine se colectează numai pentru 10 piețe; fără istoric suficient",
    "E26-M33": "nu există consens datat arhivat pentru evenimente programate",
    "E26-M65": "numai execuții simulate; fără execuții reale nu se poate învăța alunecarea",
    "E26-M66": "fără date de coadă a ordinelor",
    "E26-M64": "se activează după ≥ 20 de candidați încheiați",
}
DEPENDENTE = {"E26-M04": ["E26-M02"], "E26-M05": ["E26-M01"], "E26-M06": ["E26-M01"], "E26-M07": ["E26-M02"], "E26-M11": ["E26-M09"],
              "E26-M12": ["E26-M10"], "E26-M14": ["E26-M10"], "E26-M15": ["E26-M10"], "E26-M16": ["E26-M10"], "E26-M17": ["E26-M02"],
              "E26-M19": ["E26-M18"], "E26-M20": ["E26-M02"], "E26-M21": ["E26-M43"], "E26-M23": ["E26-M02"], "E26-M24": ["E26-M02"],
              "E26-M29": ["E26-M28"], "E26-M30": ["E26-M28"], "E26-M31": ["E26-M26"], "E26-M32": ["E26-M26"], "E26-M36": ["E26-M34"],
              "E26-M37": ["E26-M26"], "E26-M38": ["E26-M28"], "E26-M39": ["E26-M34"], "E26-M42": ["E26-M41"], "E26-M44": ["E26-M41"],
              "E26-M45": ["E26-M41"], "E26-M46": ["E26-M09"], "E26-M47": ["E26-M57"], "E26-M48": ["E26-M02"], "E26-M50": ["E26-M49"],
              "E26-M51": ["E26-M49"], "E26-M52": ["E26-M49"], "E26-M53": ["E26-M49"], "E26-M54": ["E26-M49"], "E26-M55": ["E26-M57"],
              "E26-M56": ["E26-M49"], "E26-M59": ["E26-M58"], "E26-M60": ["E26-M58"], "E26-M61": ["E26-M58"], "E26-M62": ["E26-M58"],
              "E26-M63": ["E26-M49"], "E26-M67": ["E26-M65"], "E26-M68": ["E26-M17"], "E26-M69": ["E26-M09"], "E26-M70": ["E26-M10"],
              "E26-M71": ["E26-M10"], "E26-M72": ["E26-M04"]}


def registru(activitate: dict | None = None, acum: float | None = None, teste_dir: Path | None = None) -> list:
    """activitate: semnal -> ultima oră (s) la care stația a produs un rezultat (prognoze, continuare, stiri, generatii, voci)."""
    acum = acum or time.time()
    activitate = activitate or {}
    teste_dir = teste_dir or (Path(__file__).resolve().parents[1] / "tests")
    out = []
    for m in json.loads(CATALOG.read_text(encoding="utf-8")):
        mid = m["id"]
        x = dict(id=mid, grupa=m["grupa"], nume=m["nume"], verificare=m["verificare"], dependente=DEPENDENTE.get(mid, []))
        impl = IMPLEMENTARI.get(mid)
        if impl is None:
            x.update(stare="propus", modul=None, motiv="neimplementat încă; ordinea dependențelor: " + (", ".join(DEPENDENTE.get(mid, [])) or "—"))
            if mid in LIPSA_DATE:
                x.update(stare="lipsă date", motiv=LIPSA_DATE[mid])
        else:
            modul, test, metrica, date, semnal = impl
            testat = (teste_dir / f"{test}.py").exists()
            st = "testat" if testat else "implementat"
            ult = activitate.get(semnal) if semnal else None
            if ult and acum - ult < 26 * 3600:
                st = "activ în umbră"
            if mid in LIPSA_DATE and st != "activ în umbră":
                st = "lipsă date"
            x.update(stare=st, modul=modul, test=test, metrica=metrica, date_necesare=date, ultima_activitate=ult,
                     motiv=LIPSA_DATE.get(mid) if st == "lipsă date" else None, proprietar="Claude (M26)")
        out.append(x)
    return out


def sumar(reg: list) -> dict:
    s = {}
    for x in reg:
        s[x["stare"]] = s.get(x["stare"], 0) + 1
    return s
