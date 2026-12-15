"""Tema nouă (monitor) trebuie să conțină TOT ce are pagina clasică (cerința lui Cosmin, 15.12):
fiecare secțiune de nivel superior din index.html are un id și un loc fix în PANOU din monitor.js.
O secțiune nouă adăugată în pagina clasică fără loc în monitor face testul să cadă."""
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ST = ROOT / "pariuai" / "static"


class Sectiuni(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_main = False
        self.adancime = 0
        self.ids = []

    def handle_starttag(self, tag, attrs):
        if tag == "main":
            self.in_main = True
        elif tag == "section" and self.in_main:
            if self.adancime == 0:
                self.ids.append(dict(attrs).get("id"))
            self.adancime += 1

    def handle_endtag(self, tag):
        if tag == "main":
            self.in_main = False
        elif tag == "section" and self.in_main:
            self.adancime -= 1


p = Sectiuni()
p.feed((ST / "index.html").read_text(encoding="utf-8"))
js = (ST / "monitor.js").read_text(encoding="utf-8")
m = re.search(r"const PANOU = \{(.*?)\n\};", js, re.S)
assert m, "PANOU lipsește din monitor.js"
in_panou = set(re.findall(r"'(sec[A-Za-z0-9]+|jDet|detaliu)'", m.group(1)))

erori = []
if len(p.ids) < 20:
    erori.append(f"prea puține secțiuni găsite în pagina clasică: {len(p.ids)}")
fara_id = [i for i, x in enumerate(p.ids) if not x]
if fara_id:
    erori.append(f"secțiuni fără id în pagina clasică (pozițiile {fara_id})")
lipsa = [x for x in p.ids if x and x not in in_panou]
if lipsa:
    erori.append("secțiuni fără loc în monitor: " + ", ".join(lipsa))
inexistente = sorted(in_panou - set(p.ids))
if inexistente:
    erori.append("PANOU cere secțiuni care nu există: " + ", ".join(inexistente))
html = (ST / "index.html").read_text(encoding="utf-8")
for frag in ("classList.add('inc')", "tai-arata", "inc-on"):
    if frag not in html:
        erori.append("modul încorporat lipsește din index.html: " + frag)
mon = (ST / "monitor.html").read_text(encoding="utf-8")
if 'id="panouCadru"' not in mon:
    erori.append("cadrul panoului lipsește din monitor.html")

if erori:
    print("EȘUAT\n" + "\n".join(erori))
    sys.exit(1)
print(f"OK {len(p.ids)} secțiuni clasice, toate cu loc în tema nouă")
