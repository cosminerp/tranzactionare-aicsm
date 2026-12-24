"""Pagina veche (Arhiva): meniul scurt, legături vii, aceeași versiune peste tot, rapoarte numai pentru fila deschisă, netul contului din registru."""
import re
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
ST = ROOT / "pariuai" / "static"
T = {p.name: p.read_text(encoding="utf-8") for p in ST.iterdir() if p.suffix in (".js", ".html", ".css")}
js, html, clasic = T["monitor.js"], T["monitor.html"], T["index.html"]
n = 0


def ok(c, m):
    global n
    assert c, m
    n += 1


# ---- meniul: cel mult 12 intrări la vedere, dar nicio pagină veche pierdută
m = re.search(r"const menu=\[(.*?)\], rest=\[(.*?)\n\];", js, re.S)
ok(m, "meniul nu are cele două părți: la vedere și „Tot restul”")
rand = lambda s: re.findall(r"\['([\w/]+)','([^']+)'(?:,'(\w+)'(?:,'([\w/]+)')?)?\]", s)
vedere, rest = rand(m.group(1)), rand(m.group(2))
ok(0 < len([x for x in vedere if not x[3]]) <= 12, f"prea multe intrări la vedere: {len(vedere)}")
rute = {x[0] for x in vedere + rest}
VECHI = """monitor piete portofoliu jurnal modele companie/birouri companie/analisti companie/arbore companie/unitati companie/istorie vizual/trend vizual/model vizual/grafic
vizual/decizii vizual/scalp vizual/astra vizual/viu vizual/simplu vizual/organigrama vizual/harta vizual/retea panou/economie panou/decizii panou/invatare panou/firma""".split()
ok(set(VECHI) <= rute, f"pagini scoase de tot: {sorted(set(VECHI) - rute)}")
ok(len(rute) == len(vedere + rest), "aceeași pagină apare de două ori în meniu")
ok({"vizual/viu", "vizual/organigrama", "vizual/grafic", "vizual/trend", "vizual/model"} <= {x[0] for x in vedere}, "ce îi place lui Cosmin trebuie să stea la vedere")
ok(all(x[3] in rute for x in rest if x[3]), "o filă fără pagină-părinte")
icoane = set(re.findall(r"(\w+):'M", js[js.index("const iconPaths"):js.index("const icon =")]))
ok({x[2] or x[0] for x in vedere + rest} <= icoane, f"iconițe care nu există: { {x[2] or x[0] for x in vedere + rest} - icoane}")

# ---- rutele: fiecare legătură internă duce la o pagină care există
pag = set(re.findall(r"(\w+):'", re.search(r"const pages = \{(.*?)\};", js).group(1)))
grup = {k: set(re.findall(r"(\w+):'", v)) for k, v in re.findall(r"^  (companie|modele|portofoliu|jurnal|vizual):\{(.*?)\},?$", js, re.M)}
panou = {k: set(re.findall(r"(\w+):\['", v)) for k, v in re.findall(r"^  (economie|decizii|invatare|firma):\['[^']+',\{(.*)\}\],?$", js, re.M)}
grup["panou"] = set(panou)


def exista(r):
    p = r.split("/")
    return p[0] in pag and (len(p) < 2 or not p[1] or p[0] not in grup or p[1] in grup[p[0]]) and (p[0] != "panou" or len(p) < 3 or p[2] in panou[p[1]])


leg = {(f, x) for f in ("monitor.html", "monitor.js", "studiu.js", "viu.js", "decizii.js", "scalp.js", "astra.js", "model.js", "grafic.js") for x in re.findall(r"""(?:href="|href=\\"|location\.hash ?= ?')#?((?:monitor|piete|companie|modele|portofoliu|jurnal|panou|vizual)(?:/[\w]+)*)""", T[f])}
moarte = sorted(x for x in leg if not exista(x[1]))
ok(len(leg) >= 12 and not moarte, f"legături moarte: {moarte}")
ok(all(exista(r) for r in rute), f"meniul duce la pagini inexistente: {[r for r in rute if not exista(r)]}")

# ---- aceeași versiune peste tot
motor = re.search(r'EDITIE = "([^"]+)"', (ROOT / "pariuai" / "alocare_m32.py").read_text(encoding="utf-8")).group(1)
versiuni = {f: set(re.findall(r"M32-E\d+\.\d+", T[f])) for f in ("monitor.html", "monitor.js", "index.html")}
ok(all(v == {motor} for v in versiuni.values()), f"versiuni diferite pe ecran: {versiuni}, motor {motor}")

# ---- paginile din fișiere separate primesc uneltele lor (Chrome are un „when” propriu, care scria „[object Observable]”)
ok(re.search(r"Object\.assign\(window,\{[^}]*\bwhen\b", js), "viu.js nu primește funcția when")

# ---- Ansamblu: fiecare casetă lată are locul ei în ordine și niciun nume din ordine nu e învechit
ordine = re.findall(r"'([^']+)'", re.search(r"const ORDINE_LATE=\[(.*?)\];", js).group(1))
titluri = set(re.findall(r"""<div class="scard wide"><small>([^<'+(]+)""", js)) | set(re.findall(r"asteapta\('([^']+)'", js))
ok(len(titluri) >= 14 and not [t for t in titluri if not any(t.startswith(o) for o in ordine)], f"casete fără loc: {[t for t in titluri if not any(t.startswith(o) for o in ordine)]}")
ok(not [o for o in ordine if not any(t.startswith(o) for t in titluri)], f"nume învechite în ordine: {[o for o in ordine if not any(t.startswith(o) for t in titluri)]}")

# ---- panoul încorporat citește numai rapoartele filei deschise: fiecare raport pornit singur are secțiunea lui, iar secțiunile există
harta = dict(re.findall(r"'?([\w/]+)'?:'((?:sec\w+|detaliu| )+)'", re.search(r"const sectiuni=\{(.*?)\};", clasic, re.S).group(1)))
ids = set(re.findall(r'<section[^>]*id="(\w+)"', clasic))
ok(len(harta) >= 40 and {s for v in harta.values() for s in v.split()} <= ids, "harta rapoartelor cere secțiuni care nu există")
cerute = {x.split("?")[0].strip("/") for x in re.findall(r"""(?:get|fetch)\(['"`]/api/([\w/?]+)""", clasic + T["m24.js"] + T["m26.js"])}
CLIC = {"stare", "piata", "academie/birou", "academie/analist", "academie/lant", "academie/decizie"}  # starea motorului (mereu) și fișele deschise la clic
fara = sorted(x for x in cerute if x not in CLIC and "/".join(x.split("/")[:2]) not in harta and (x.split("/")[0] not in harta or x.split("/")[0] == "radar") and not re.search(r"^(radar|urmeaza|generatia|ceo|m2\d|ciclu|autonomie|trasabilitate|receptie)", x))
ok(not fara, f"rapoarte fără secțiune (s-ar cere la orice filă): {fara}")
ok("window.raportAscuns(x.u)" in clasic and "window.rapoarteDeschise?.()" in clasic, "coada panoului nu ține cont de fila deschisă")

# ---- netul contului pe 7 zile: din registru (ambele comisioane și finanțarea), nu numai ultima închidere
from pariuai import prognoze_pozitii as P  # noqa: E402

d = Path(tempfile.mkdtemp())
z = 1_798_000_000
with sqlite3.connect(d / "m.db") as c:
    c.executescript("CREATE TABLE trades(id INTEGER, symbol TEXT, side TEXT, entry_ts INTEGER, exit_ts INTEGER, pnl REAL, mode TEXT); CREATE TABLE jurnal_contabil(ts INTEGER, tip TEXT, suma_usd REAL, simbol TEXT, trade_id INTEGER, mod TEXT)")
    c.executemany("INSERT INTO trades VALUES(?,?,?,?,?,?,'simulare')", [(1, "A", "long", (z - 7200) * 1000, (z - 3600) * 1000, 5.0), (2, "B", "short", (z - 7200) * 1000, (z - 3600) * 1000, 9.0)])
    c.executemany("INSERT INTO jurnal_contabil VALUES(?,?,?,?,?,'simulare')", [((z - 3600) * 1000, t, s, "A", 1) for t, s in (("pnl_realizat", 6.0), ("comision_intrare", -1.0), ("comision_iesire", -1.0), ("finantare", -.5))])
tr = P._motor(d / "m.db", z - 86400, z)[2]
ok([(x[0], round(x[3], 6)) for x in tr] == [("A", 3.5)], f"netul nu vine din registru sau un episod fără registru a primit credit: {tr}")

print(f"OK Arhiva: {n} verificări, {len([x for x in vedere if not x[3]])} intrări la vedere, {len([x for x in rest if not x[3]])} sub „Tot restul”, {len(leg)} legături vii")
