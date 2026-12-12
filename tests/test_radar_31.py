import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[RADAR] 31 — rularea 34: (1) cache-ul „servește valoarea de acum, reface în fundal” al blocurilor grele ale radarului;
(2) graficele desenate în px nu mai ies din celula lor (regula lui Cosmin: fără derulare orizontală).

(1) Pe stație (12.12 11:55–12:05 UTC) pagina cere blocurile radarului la 120 s, cache-ul era de 60 s, deci fiecare cerere refăcea
calculul pe drumul ei (urmeaza_control 8,5 s, carduri 6,3 s, invata 5,2 s, traseu 4,4 s, arbore 4,1 s, organizare 4,0 s).
Acum: proaspăt → din memorie; vechi (sub 30 min) → din memorie IMEDIAT + o singură refacere în fundal; lipsă / foarte vechi /
fișă deschisă de clic → pe loc, ca înainte. Nimic nu se scrie în bază.
(2) Pe stație, la 1.024 → 1.366 px, #cpCh a rămas desenat la 963 px într-o celulă de 418 px: derulare 522 px, încă după 35 s.
Acum: svg-urile #rtCh / #cpCh / #bpCh au max-width:100% + viewBox (se strâng în celulă) și se redesenează la schimbarea lățimii
celulei (ResizeObserver), nu numai la „resize” pe fereastră.
Pică pe codul vechi (lipsește pariuai/radar_cache.py și regulile din pagină); trece pe cel nou."""
import os
import re
import sqlite3
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace

APP = Path(__file__).resolve().parent.parent
sys = _sys
sys.path.insert(0, str(APP))

from pariuai.radar_cache import CacheRadar  # noqa: E402  (pică pe codul vechi: modulul nu există)

n_ok = 0


def ok(c, m):
    global n_ok
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n_ok += 1
    print("ok:", m)


class Ceas:
    def __init__(self, t=1_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


# ---------- 1) regula cache-ului, pe un ceas controlat ----------
ceas = Ceas()
c = CacheRadar(ceas=ceas)
apeluri = []


def fn_lent():
    apeluri.append(1)
    time.sleep(0.4)
    return {"v": len(apeluri)}


v1 = c.get(("a",), fn_lent, proaspat=300, maxim=1800)
ok(v1 == {"v": 1} and len(apeluri) == 1, "fără valoare: calcul pe loc (ca înainte)")
ceas.t += 299
ok(c.get(("a",), fn_lent, proaspat=300, maxim=1800) == {"v": 1} and len(apeluri) == 1, "proaspăt (299 s < 300 s): din memorie, fără calcul")
ceas.t += 2                                                    # 301 s: vechi
t0 = time.perf_counter()
rez = [c.get(("a",), fn_lent, proaspat=300, maxim=1800) for _ in range(5)]
dt = time.perf_counter() - t0
ok(all(r == {"v": 1} for r in rez) and dt < 0.2, f"vechi: 5 cereri servite IMEDIAT cu valoarea veche ({dt*1000:.0f} ms, calculul durează 400 ms)")
ok(c.asteapta(5), "refacerea din fundal s-a terminat (niciun fir rămas)")
ok(len(apeluri) == 2, f"o singură refacere în fundal pentru 5 cereri (apeluri {len(apeluri)})")
ok(c.get(("a",), fn_lent, proaspat=300, maxim=1800) == {"v": 2} and len(apeluri) == 2, "după refacere: valoarea nouă, din memorie")
ok(abs(c.varsta(("a",)) - 0) < 1e-9, "vârsta se numără de la începutul calculului (ceasul n-a mers în timpul refacerii)")

# eroare în fundal: valoarea veche rămâne, eroarea se notează; peste „maxim” eroarea ajunge la cerere
ceas.t += 400


def fn_rau():
    raise RuntimeError("baza ocupată")


ok(c.get(("a",), fn_rau, proaspat=300, maxim=1800) == {"v": 2}, "eroare în fundal: cererea primește valoarea veche")
c.asteapta(5)
s = {r["cheie"]: r for r in c.stare()["chei"]}
ok(s["a"]["eroare"] == "baza ocupată" and s["a"]["in_memorie"], "eroarea din fundal e notată, valoarea veche păstrată")
ceas.t += 1800
try:
    c.get(("a",), fn_rau, proaspat=300, maxim=1800)
    ok(False, "peste maxim ar fi trebuit să ridice eroarea")
except RuntimeError:
    ok(True, "peste „maxim” (30 min): calcul pe loc, eroarea ajunge la cerere (ruta o arată cu 500, ca înainte)")

# fișă deschisă de clic (fundal=False): niciodată valoare veche
n = []
c.get(("g", "X"), lambda: n.append(1) or len(n), proaspat=60, fundal=False)
ceas.t += 61
ok(c.get(("g", "X"), lambda: n.append(1) or len(n), proaspat=60, fundal=False) == 2, "fișă de clic: după 60 s, calcul pe loc (fără valoare veche)")

# limita de chei: se scot cele mai vechi, nu tot cache-ul
c2 = CacheRadar(maxim_chei=3, ceas=ceas)
for i in range(5):
    ceas.t += 1
    c2.get(("k", i), lambda i=i: i)
ok(sorted(r["cheie"] for r in c2.stare()["chei"] if r["in_memorie"]) == ["k/2", "k/3", "k/4"], "peste 3 chei: rămân ultimele 3 (nu se golește tot)")

st = c.stare()
ok(st["cereri"] == st["servite_din_memorie"] + st["calcul_pe_loc"] and st["versiune"] == "radar-cache-1", "stare(): cereri = din memorie + pe loc")

# concurență reală: 8 fire cer aceeași cheie veche → o singură refacere
c3 = CacheRadar(ceas=ceas)
cnt = []
c3.get("z", lambda: cnt.append(1) or 0, proaspat=10)
ceas.t += 11


def lent():
    cnt.append(1)
    time.sleep(0.3)
    return 1


fire = [threading.Thread(target=lambda: c3.get("z", lent, proaspat=10)) for _ in range(8)]
[f.start() for f in fire]
[f.join() for f in fire]
c3.asteapta(5)
ok(len(cnt) == 2 and c3.get("z", lent, proaspat=10) == 1, f"8 fire concurente: o singură refacere (calcule {len(cnt)})")

# ---------- 2) în aplicație: ruta /api/radar/cache, prospețimea pe bloc, numai citire ----------
from pariuai import web  # noqa: E402

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
    db = os.path.join(d, "memorie.db")
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE t(x)")
    con.commit()
    con.close()
    octeti = Path(db).read_bytes()
    eng = SimpleNamespace(store=SimpleNamespace(path=db), broker=SimpleNamespace(mode="simulare"), s={})
    app = web.create_app(eng)
    R = {r.path: r for r in app.routes if hasattr(r, "path")}
    ok("/api/radar/cache" in R and isinstance(app.state.radar_cache, CacheRadar), "ruta /api/radar/cache și cache-ul aplicației")
    rc = app.state.radar_cache
    import json as _j
    a1 = _j.loads(R["/api/radar/arbore"].endpoint().body)
    a2 = _j.loads(R["/api/radar/arbore"].endpoint().body)
    ok(a1 == a2 and "exista" in a1, "arborele: aceeași valoare la a doua cerere (din memorie)")
    t_real = time.time()
    rc.ceas = lambda: t_real + 301                                 # peste 300 s: vechi
    a3 = _j.loads(R["/api/radar/arbore"].endpoint().body)
    ok(rc.asteapta(10) and a3 == a1, "arborele după 301 s: servit din memorie, refăcut în fundal")
    s = {r["cheie"]: r for r in _j.loads(R["/api/radar/cache"].endpoint().body)["chei"]}
    ok(s["a"]["proaspat_s"] == 300 and s["a"]["refaceri_in_fundal"] == 1 and s["a"]["calcul_pe_loc"] == 1 and s["a"]["calcule"] == 2,
       f"arborele: 3 cereri, 1 calcul pe loc, 1 refacere în fundal ({s['a']})")
    rc.ceas = time.time
    _j.loads(R["/api/radar/organizare"].endpoint().body)
    _j.loads(R["/api/radar/invata"].endpoint().body)
    s = {r["cheie"]: r for r in _j.loads(R["/api/radar/cache"].endpoint().body)["chei"]}
    ok(s["o"]["proaspat_s"] == 300 and s["i"]["proaspat_s"] == 240, "prospețimea pe bloc: organizarea 300 s, „Ce învață acum” 240 s")
    rc.asteapta(10)
    ok(Path(db).read_bytes() == octeti, "baza neatinsă (numai citire), octet cu octet")

src = (APP / "pariuai" / "web.py").read_text(encoding="utf-8")
ok("_m6_cache" not in src and "_ufc_cache" not in src, "un singur cache pentru blocurile radarului (cele vechi, de 60 s, scoase)")
for r in ('"/api/radar/urmeaza_control"', '"/api/radar/calibrare"', '"/api/radar/arbore"', '"/api/radar/carduri"'):
    i = src.index(r)
    bloc = src[i:src.index("@app.get", i + 10)]
    ok("_m6(" in bloc, f"{r} trece prin cache-ul radarului")
ok('PE_LOC = ("g", "m", "d", "k")' in src, "fișele de clic (agent, membru, poziție) și controlul cardurilor (comparat cu cardurile vii) rămân pe loc, 60 s")
cod = (APP / "pariuai" / "radar_cache.py").read_text(encoding="utf-8")
ok(not re.search(r"\b(INSERT|UPDATE|DELETE|CREATE|DROP)\b", re.sub(r'"""[\s\S]*?"""', "", cod)) and "keyring" not in cod,
   "radar_cache.py nu scrie nimic și nu atinge cheile")

# ---------- 3) pagina: graficele în px nu ies din celulă și se redesenează la lățimea celulei ----------
H = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
css = "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", H, flags=re.S))
ok(re.search(r"#rtCh svg,#cpCh svg,#bpCh svg\{display:block;max-width:100%\}", css) is not None,
   "#rtCh / #cpCh / #bpCh svg: max-width:100% (nu mai ies din celulă până la redesenare)")
for f in ("reteaGrafic", "cpGrafic", "bpGrafic"):
    corp = H[H.index(f"function {f}(){{"):H.index("\n}\n", H.index(f"function {f}(){{"))]
    ok("urmLatime(el," in corp and 'viewBox="0 0 ${W} ${Hh}"' in corp, f"{f}: viewBox + redesenare la schimbarea lățimii celulei")
u = H[H.index("function urmLatime("):H.index("\n", H.index("new ResizeObserver"))]
ok("ResizeObserver" in u and "el._urmL" in u and "Math.abs(n-w)<2" in u, "urmLatime: un singur observator pe element, numai la schimbarea lățimii")
nou = css[css.index("/* [RADAR] r34"):css.index("max-width:100%}", css.index("/* [RADAR] r34")) + 15]
ok(not re.search(r"#[0-9a-fA-F]{3,6}\b(?![\w-])", nou.replace("#rtCh", "").replace("#cpCh", "").replace("#bpCh", "")) and "rgb" not in nou,
   "CSS-ul nou fără culori scrise de mână")
fn = re.findall(r"\nfunction ([A-Za-z_]\w*)\(|\nasync function ([A-Za-z_]\w*)\(", H)
nume = [a or b for a, b in fn]
ok(len(nume) == len(set(nume)), "nicio funcție dublă în pagină")
ok("ewt-logo.png" in H, "logo-ul Electric Wall TAI rămâne în antet")

print(f"\nTOATE CELE {n_ok} VERIFICĂRI AU TRECUT (test_radar_31)")
