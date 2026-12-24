"""24.12.2026. Eticheta cinstită a modelelor: „campion” = votează; „nevalidat” = nu a trecut testul „nu e noroc”. Votul și registrul rămân."""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
T = tempfile.mkdtemp(prefix="eticheta_")
os.environ["PARIUAI_DATA"] = T
from pariuai import statistici_monitor as SM  # noqa: E402
from pariuai.brain import Brain, eticheta_model as E  # noqa: E402
from pariuai.store import Store  # noqa: E402

n = 0


def ok(c, m):
    global n
    assert c, m
    n += 1
    print("ok:", m)


# rânduri ca pe calculator: 18 versiuni „campion”, toate cu încredere aproape zero
SLAB = "trend: AUC=0.509 SR=-0.069 SR(cost x2)=-0.138 DSR=0.00; maestri: AUC=0.519 SR=0.047 SR(cost x2)=-0.122 DSR=0.01"
BUN = "trend: AUC=0.509 SR=-0.069 SR(cost x2)=-0.138 DSR=0.00; ml: AUC=0.560 SR=0.210 SR(cost x2)=0.110 DSR=0.97"
SCUMP = "ml: AUC=0.560 SR=0.210 SR(cost x2)=-0.010 DSR=0.97"
ok(E("campion", 0.0007, SLAB) == "campion nevalidat", "încredere ~0: campion nevalidat")
ok(E("campion", 0.97, BUN) == "campion validat" and E("challenger", 0.97, BUN) == "candidat validat", "un expert trece testul: validat")
ok(E("campion", 0.97, SCUMP) == "campion nevalidat", "câștigul dispare la cost dublu: nevalidat")
ok(E("campion", 0.9499, BUN) == "campion nevalidat" and E("campion", None, None) == "campion nevalidat" and E(None) == "candidat nevalidat", "sub prag sau fără dovadă: nevalidat")
ok(E("campion", 0.0, SLAB, validat=True) == "campion validat", "starea exactă a modelului care votează are întâietate")

st = Store(Path(T) / "memorie.db")
st.executemany("INSERT INTO models VALUES (?,?,?,?,?,?,?,?,?)", [(1, 10, "campion", .51, -.04, .0007, 6, 100, SLAB), (2, 20, "campion", .56, .21, .97, 12, 100, BUN), (3, 30, "challenger", .5, .0, .2, 18, 100, SLAB)])
b = Brain(st, lambda: {})
b.version, b.validated = 2, True
s = b.status()
ok([(m["version"], m["status"], m["eticheta"]) for m in s["modele"]] == [(3, "challenger", "candidat nevalidat"), (2, "campion", "campion validat"), (1, "campion", "campion nevalidat")]
   and s["eticheta"] == "campion validat" and s["validat"] is True, "starea expusă: starea veche rămâne, eticheta se adaugă")
b.version, b.validated = 1, False
ok(b.status()["eticheta"] == "campion nevalidat", "modelul care votează, nevalidat, e numit așa")
w = dict(b.weights)
b.status()
ok(b.weights == w and [r[0] for r in st.query("SELECT status FROM models ORDER BY version")] == ["campion", "campion", "challenger"], "ponderile și registrul: neschimbate")
SM._cache.clear()
d = SM.calculeaza(type("e", (), {"store": st, "broker": type("b", (), {"mode": "simulare"})(), "s": {"mod": "simulare"}})(), Path(T), forteaza=True)
ok([(c["stare"], c["eticheta"]) for c in d["creiere"]] == [("campion", "campion nevalidat"), ("campion", "campion validat"), ("challenger", "candidat nevalidat")], "statisticile monitorului poartă aceeași etichetă")
app = Path(__file__).resolve().parent.parent / "pariuai" / "static"
ok("nevalidat" in (app / "index.html").read_text(encoding="utf-8") and "m.eticheta" in (app / "monitor.js").read_text(encoding="utf-8"), "interfața o arată")
st.conn.close()
print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
