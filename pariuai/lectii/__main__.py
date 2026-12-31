"""Lansator separat pentru lecții. Nu importă procesul care ia decizii."""
import argparse
import os
from pathlib import Path

def main():
    parser = argparse.ArgumentParser(description="Pascal · învățare din simulare")
    g = parser.add_mutually_exclusive_group(required=True)
    g.add_argument("--date", type=Path, help="Dosarul de date al simulării")
    g.add_argument("--demo", type=Path, help="Dosar de ieșire pentru exemplul artificial")
    parser.add_argument("--parinte", type=int)
    parser.add_argument("--o-data", action="store_true", help="Procesează restanțele, scrie raportul, apoi iese")
    parser.add_argument("--marcaje", action="store_true", help="Mod redus, separat, fără prețuri de execuție")
    a=parser.parse_args()
    # Matrici mici. Evităm să pornim câte un grup de fire BLAS pentru fiecare nucleu.
    for cheie in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS"):
        os.environ[cheie]="1"
    if os.name!="nt":
        try:
            os.nice(5)
        except OSError:
            pass
    if a.demo:
        from .demonstratie import ruleaza
        ruleaza(a.demo)
        return 0
    from ..paza_proces import Paznic
    Paznic("lectii", memorie_mb=4000).start()
    from .serviciu import executa
    return executa(a.date.resolve(), a.o_data, a.parinte, a.marcaje)

if __name__=="__main__":
    raise SystemExit(main())
