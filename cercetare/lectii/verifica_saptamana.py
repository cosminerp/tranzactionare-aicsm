"""Verificare completă a maturizării tuturor orizonturilor. Exclusiv date artificiale."""
import argparse
import os
import sys
import tempfile
from pathlib import Path

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--proiect",type=Path,required=True)
    arg=parser.parse_args()
    sys.path.insert(0,str(arg.proiect.resolve()))
    sys.dont_write_bytecode=True
    os.environ.update(OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",OMP_NUM_THREADS="1",EWT_SIMULARE="1")
    from pariuai.lectii.motor import Motor,M,H
    with tempfile.TemporaryDirectory() as tmp:
        cale=Path(tmp)/"s.db"
        a=Motor(cale)
        try:
            for i in range(10082):
                t=1800000000000+M*i
                if not a.pas(dict(t=t,piete={'X':[100.,100.,20.,20.,0.,True,t]})):
                    raise RuntimeError(f"Minut refuzat {i}")
                if i and i%1000==0:
                    a.inchide()
                    a=Motor(cale)
            for k,h in enumerate(H):
                if list(a.r.n[k])!=[10081-h]*3:
                    raise RuntimeError(f"Număr greșit de exemple la {h} minute")
            z=a.raport()['ferestre'][3]
            if z["invatate"]!=113539 or z["brier"]!=.25 or z["brier_fix"]!=.25:
                raise RuntimeError(z)
            print("Verificat pe preț constant. 10.082 minute, 10 reporniri, 113.539 cazuri, 13 orizonturi. "
                  "Prima lecție de 7 zile apare numai după intrarea decalată și 10.080 de minute.")
        finally:
            a.inchide()

if __name__=="__main__":
    main()
