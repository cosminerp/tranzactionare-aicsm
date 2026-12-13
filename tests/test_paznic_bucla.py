"""Paznicul buclei: scrie stivele numai după prag, cel mult o dată la 30 min, fără să atingă baza de date."""
import sys, tempfile, threading
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import paznic_bucla as pb

ok = True
def verif(cond, msg):
    global ok
    print(("ok: " if cond else "PICAT: ") + msg)
    ok = ok and bool(cond)

t = [1000.0]
d = Path(tempfile.mkdtemp()) / "fire.txt"
mesaje = []
pz = pb.Paznic(d, ceas=lambda: t[0], jurnal=mesaje.append)
t[0] += 100; verif(not pz.verifica() and not d.exists(), "sub prag: nimic scris")
pz.bate(); t[0] += 181; verif(pz.verifica() and d.exists(), "peste prag: stivele scrise")
txt = d.read_text(encoding="utf-8")
verif("MainThread" in txt and "fără trecere" in txt, "fișierul conține firele")
t[0] += 60; verif(not pz.verifica(), "cel mult o scriere la 30 min")
t[0] += 1800; verif(pz.verifica(), "după 30 min, încă blocat: scrie din nou")
pz.bate(); t[0] += 10; verif(not pz.verifica(), "după o trecere a buclei: nimic")
for th in threading.enumerate():
    if th is not threading.current_thread() and th.daemon:
        th.join(1)
verif(len(mesaje) == 2, "jurnalul anunță fiecare scriere")
print("REZULTAT:", "TOATE OK" if ok else "EȘEC")
sys.exit(0 if ok else 1)
