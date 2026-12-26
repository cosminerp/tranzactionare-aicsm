"""Verificare locală după instalare. Folosește doar înregistrarea din tests/date_curajos."""
import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path


def cere(ok, mesaj):
    if not ok:
        raise SystemExit(mesaj)


def citeste(f):
    return json.loads(f.read_text(encoding="utf-8"))


def probeaza(proiect, rad):
    date = rad / "date"
    lectii = date / "lectii"
    lectii.mkdir(parents=True)
    (lectii / "activ").touch()
    os.environ.update(PARIUAI_DATA=str(date), EWT_SIMULARE="1", OPENBLAS_NUM_THREADS="1",
                      OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", NUMEXPR_NUM_THREADS="1")
    sys.dont_write_bytecode = True
    sys.path[:0] = [str(proiect), str(proiect / "tests")]
    tentative = []

    def offline(eveniment, argumente):
        if eveniment in ("socket.connect", "socket.getaddrinfo", "socket.sendto"):
            tentative.append(eveniment)
            raise OSError("Această probă nu folosește rețeaua.")

    sys.addaudithook(offline)
    from flux_curajos import CeasFals, Flux, LIM, piete, reia
    from pariuai.curajos.proces import Proces
    from pariuai.lectii.serviciu import executa, RAPORT
    from pariuai.lectii import serviciu
    serviciu.REZERVA = 0                                     # proba nu depinde de cât loc are discul pe care rulează

    flux = Flux()
    cere(time.time_ns() // 1_000_000 > flux.t1 + 15_000,
         "Ceasul calculatorului nu este după sfârșitul înregistrării. Proba cere date istorice.")
    ceas = CeasFals(flux.t0)
    p = Proces(date / "curajos", date=date, piete=piete(flux), ceas=ceas, lim=LIM,
               jucatori=(), brate=False, prudent=False)
    try:
        reia(p, flux, ceas)
    finally:
        p.inchide()

    cere(not p.erori, f"Procesul a semnalat erori {list(p.erori)}")
    fisiere = sorted((lectii / "intrari").glob("*.json"))
    cadre = [citeste(f) for f in fisiere]
    cap = citeste(lectii / "captura.json")
    cere(len(cadre) == 81 and not cap["pierdute"] and not cap["erori_disc"],
         f"Captură incompletă, {len(cadre)} minute. Detalii {cap}")
    total = sum(len(d["piete"]) for d in cadre)
    bune = sum(q[5] for d in cadre for q in d["piete"].values())
    cere(total == 162 and 0 < bune <= total, "Nu au fost urmărite ambele piețe.")
    cere(executa(date, o_data=True) == 0, "Serviciul de învățare nu a terminat.")
    cere(not any((lectii / "intrari").iterdir()), "Au rămas capturi nepreluate sau izolate.")
    cere(not tentative, f"Au fost blocate încercări de conectare {tentative}")
    cere((lectii / RAPORT).stat().st_size > 0, "Lipsește raportul.")
    stare = citeste(lectii / "stare.json")
    zi = next(x for x in stare["ferestre"] if x["minute"] == 1440)
    cere(zi["cadre"] == len(cadre) and stare["actualizari"] == len(cadre) and not stare["lipsesc_minute"],
         "Serviciul nu a parcurs fiecare minut exact o dată.")
    cere(zi["invatate"] == zi["recuperate"] > 0 and zi["evaluate"] > 0,
         "Lipsesc lecții istorice sau apar predicții înregistrate ca fiind la timp.")
    cere(stare["din_urma"] and not stare["clasament"] and zi["direct_n"] == 0 and zi["brier"] is None
         and all(x["n"] == 0 for x in stare["orizonturi"]),
         "O observație retrospectivă a ajuns în scorul predicțiilor la timp.")
    print(f'{len(cadre)} minute, {len(flux.simboluri)} piețe, {bune} observații valide din {total}.')
    print(f'{zi["recuperate"]} lecții retrospective despre sens. Pentru {zi["evaluate"]} dintre ele '
          f's-a putut estima rezultatul după costuri în cel puțin o direcție.')
    print(f'{zi["estimate_n"]} scenarii pe sens, piață și orizont. '
          f'{zi["plus20"]} de cel puțin +20 USD și {zi["minus20"]} de cel mult -20 USD.')
    print("0 predicții la timp. Scor indisponibil. Clasament gol.")
    print("Jucătorii sunt opriți. Finanțarea din test este simulată. Scenariile se suprapun "
          "și nu sunt tranzacții sau un profit care se poate aduna.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--proiect", required=True, type=Path, help="Dosarul Pascal după instalarea extensiei")
    proiect = parser.parse_args().proiect.resolve()
    cere((proiect / "pariuai/lectii/serviciu.py").is_file(), "Lipsește extensia Lecții din proiect.")
    cere((proiect / "tests/date_curajos/flux_fet_mon.npz").is_file(), "Lipsește înregistrarea FET și MON.")
    with tempfile.TemporaryDirectory(prefix="pascal_flux_") as tmp:
        rad = Path(tmp).resolve()
        vechi, temp = Path.cwd(), tempfile.tempdir
        try:
            os.chdir(rad)
            tempfile.tempdir = str(rad)
            probeaza(proiect, rad)
        finally:
            os.chdir(vechi)
            tempfile.tempdir = temp


if __name__ == "__main__":
    main()
