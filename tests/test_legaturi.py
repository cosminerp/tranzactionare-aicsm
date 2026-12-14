"""Legăturile dintre capitole (pariuai/legaturi.py) verificate faptic, înaintea oricărei instalări:
funcțiile există cu parametrii declarați, tabelele au coloanele, fiecare cheie citită de destinație e produsă de sursă,
panoul citește numai chei declarate (în ambele sensuri), rutele există. O legătură ruptă = instalare refuzată."""
import importlib
import inspect
import json
import os
import re
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_leg_")
os.environ["PARIUAI_DATA"] = TMP
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from pariuai import legaturi as L  # noqa: E402

OK = []


def check(n, c, i=""):
    OK.append(bool(c))
    print(("OK  " if c else "EȘEC") + " " + n + " " + str(i)[:400])


# 1. funcțiile și parametrii
rupte = []
for src, dst, mod, fn, params in L.FUNCTII:
    try:
        o = importlib.import_module(mod)
        for p in fn.split("."):
            o = getattr(o, p)
        got = list(inspect.signature(o).parameters)
        if got[:len(params)] != params:
            rupte.append(f"{mod}.{fn}: {got} ≠ {params}")
    except Exception as e:  # noqa: BLE001
        rupte.append(f"{mod}.{fn}: {e}")
check(f"{len(L.FUNCTII)} legături de funcții între capitole: există, cu parametrii declarați", not rupte, rupte)
for cap, mods in L.CAPITOLE.items():
    for m in mods:
        if m.endswith(".js"):
            assert (ROOT / m).exists(), m
        else:
            importlib.import_module(m)
check("toate modulele capitolelor se importă", True)

# 2. un ciclu scurt real: produce tabelele și dicționarele pe care le citesc celelalte capitole
from pariuai.observator_m26 import Observator, _zi  # noqa: E402
from pariuai.generatii_m26 import Generatii, _db as gdb  # noqa: E402
from pariuai import continuare_m25, raport_m26, metode_m26, voci_m49, companie_m26  # noqa: E402
from pariuai.store import SCHEMA  # noqa: E402

d = Path(TMP) / "m26"
o = Observator(d)
rng = np.random.default_rng(1)
syms = ["BTC/USD:USD", "ETH/USD:USD", "X/USD:USD"]
T0 = 1_800_000_000 // 3600 * 3600
p = {s: 100.0 for s in syms}
for t in range(T0, T0 + 3 * 3600 + 120):
    for s in syms:
        p[s] *= float(np.exp(rng.normal(0, 0.0005)))
    o.pas({s: dict(bid=p[s] * 0.9999, ask=p[s] * 1.0001, last=p[s], ts=t, ts_server=t, funding=1e-5) for s in syms}, t)
g = Generatii(d, o)
g.ciclu(T0 + 6 * 3600 + 30, 0.0)


def coloane(db, t):
    return [r[1] for r in sqlite3.connect(db).execute(f"PRAGMA table_info({t})")]


lipsa = []
for t, cols in L.TABELE["observator_zi"]:
    have = coloane(o.p.dosar / f"{_zi(T0)}.db", t)
    lipsa += [f"{t}.{c}" for c in cols if c not in have]
for t, cols in L.TABELE["generatii"]:
    have = coloane(d / "generatii.db", t)
    lipsa += [f"{t}.{c}" for c in cols if c not in have]
continuare_m25._db2(Path(TMP) / "m25").close()
for t, cols in L.TABELE["continuare"]:
    have = coloane(Path(TMP) / "m25" / "continuare.db", t)
    lipsa += [f"{t}.{c}" for c in cols if c not in have]
check("tabelele au toate coloanele declarate", not lipsa, lipsa)

st = o.stare()
st.update(sursa="test", flux=None, cotatii=None, urmatorul_termen=0, scris_la=int(time.time()), erori={})
rc = raport_m26.complet(d)
gr = g.raport()
cr = continuare_m25.raport_w2(continuare_m25._db2(Path(TMP) / "m25"))
db = Path(TMP) / "memorie.db"
c = sqlite3.connect(db)
c.executescript(SCHEMA)
c.executemany("INSERT INTO predictions (ts, symbol, voice, horizon, signal, realized, evaluated) VALUES (?,?,?,?,?,?,1)",
              [(1000 * (T0 + k * 3600), "A", v, 6, float(rng.normal()), float(rng.normal(0, .01))) for k in range(50) for v in ("a", "b")])
c.commit()
vc = voci_m49.calculeaza(db, zile=3650, acum_ms=1000 * (T0 + 60 * 3600))
reg = metode_m26.registru({})
src_cont = inspect.getsource(continuare_m25.raport_w2)
brat = continuare_m25._brate2([])["6h_fix"]
productie = {
    "observator.stare -> panou(m26.js)": st, "companie.stare -> panou(m26.js)": st,
    "raport_m26.complet -> panou(m26.js)": rc, "raport_m26.episoade -> panou(m26.js)": rc["episoade"],
    "generatii.raport -> panou(m26.js)": gr, "generatii.candidat -> panou(m26.js)": gr["candidati"][0],
    "continuare.raport -> panou(m24.js)": cr, "continuare.brat -> panou(m24.js)": brat,
    "voci.calculeaza -> panou(m26.js)": vc, "voci.voce -> panou(m26.js)": next(iter(vc["voci"].values())),
    "metode.registru -> panou(m26.js)": reg[0],
}
lips = []
for k, chei in L.CHEI.items():
    if k == "continuare.decizie -> panou(m24.js)":            # decizia: cheile se construiesc în raport_w2 (verificat în sursă)
        lips += [f"{k}: {x}" for x in chei if not re.search(rf"\b{x}=", src_cont)]
        continue
    have = productie[k]
    lips += [f"{k}: {x}" for x in chei if x not in have]
check("fiecare cheie citită de destinație e produsă de sursă", not lips, lips)

# 3. panoul citește numai chei declarate (cele două sensuri) și rutele există
js26 = (ROOT / "pariuai/static/m26.js").read_text(encoding="utf-8")
cit = set(re.findall(r"\bs\.([a-z_0-9]+)", js26))
decl = set(L.CHEI["observator.stare -> panou(m26.js)"]) | set(L.CHEI["companie.stare -> panou(m26.js)"])
check("m26.js citește din starea M26 numai chei declarate în legături", cit <= decl, sorted(cit - decl))
nefol = [x for k, v in L.CHEI.items() if "m26.js" in k for x in v if x not in js26]
check("nicio cheie declarată pentru panou nu e uitată de panou", not nefol, nefol)
js24 = (ROOT / "pariuai/static/m24.js").read_text(encoding="utf-8")
nef24 = [x for k, v in L.CHEI.items() if "m24.js" in k for x in v if x not in js24]
check("cheile continuării (M25 v2) sunt folosite de m24.js", not nef24, nef24)
web = (ROOT / "pariuai/web.py").read_text(encoding="utf-8")
check("rutele declarate există", all(f'"{r}"' in web for r in L.RUTE))
check("/api/m26 citește exact fișierele declarate", set(companie_m26.stare_api(d)) == set(L.FISIERE))
print("REZULTAT:", "TOATE OK" if all(OK) else f"{OK.count(False)} EȘECURI")
sys.exit(0 if all(OK) else 1)
