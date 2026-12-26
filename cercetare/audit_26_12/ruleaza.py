"""Rulare din directorul proiectului, cu Python din mediul de test."""
from pathlib import Path
import tempfile, os, sys, shutil, subprocess
probe=Path(__file__).resolve().parent/'probe'
if not Path('pariuai/curajos/ordine.py').is_file():
    sys.exit('Pornește scriptul din rădăcina copiei Pascal, la versiunea indicată în raport.')
with tempfile.TemporaryDirectory() as td:
    env=dict(os.environ,PYTHONPATH=str(Path.cwd()),TMPDIR=td,TMP=td,TEMP=td,
             EWT_SIMULARE='1',PARIUAI_DATA=str(Path(td)/'date'),OPENBLAS_NUM_THREADS='1',
             MKL_NUM_THREADS='1',OMP_NUM_THREADS='1',PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1')
    for nume in ['bani_directie.py','prudent.py','geo.py','geo2.py','geo3.py','geo6.py','geo7.py','probe_control.py','probe_ecran.js']:
        print('\n==',nume,'==',flush=True)
        cmd=sys.executable if nume.endswith('.py') else shutil.which('node')
        if not cmd:
            print('Node.js indisponibil. Proba ecranului a fost omisă.')
            continue
        subprocess.run([cmd,str(probe/nume)],check=True,env=env)
