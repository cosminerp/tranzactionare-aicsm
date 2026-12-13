"""13.12: firul buclei motorului nu mai moare la o excepție (11:58: „database is locked” + eroare în tratare → fir oprit)."""
import sys, threading, types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai.engine import Engine  # noqa: E402

OK = True
def ok(c, m):
    global OK
    print(("ok: " if c else "PICAT: ") + m); OK = OK and bool(c)

e = Engine.__new__(Engine)
e._stop = threading.Event()
e._bootstrap_ok = True
e._bucla_pregatita = True
jurnal = []
e.store = types.SimpleNamespace(log=lambda m, lvl="info": jurnal.append((lvl, m)))
apeluri = []
def bucla():
    apeluri.append(1)
    if len(apeluri) == 1:
        raise RuntimeError("database is locked")
    if len(apeluri) == 2:
        raise AttributeError("'NoneType' object has no attribute 'write'")   # stderr lipsă sub pythonw
    e._stop.set()
e._bucla = bucla
import pariuai.engine as eng
vechi = e._stop.wait
e._stop.wait = lambda t=None: e._stop.is_set()        # fără așteptarea de 5 s în test
th = threading.Thread(target=e.run, name="Thread-1 (run)")
th.start(); th.join(10)
ok(not th.is_alive() and len(apeluri) == 3, f"bucla repornește după două excepții și se oprește doar la cerere ({len(apeluri)} treceri)")
ok(sum(1 for l, m in jurnal if "Bucla motorului a căzut" in m) == 2 and all(l == "error" for l, m in jurnal), "fiecare cădere e înregistrată, cu stiva")
print("REZULTAT:", "TOATE OK" if OK else "EȘEC")
sys.exit(0 if OK else 1)
