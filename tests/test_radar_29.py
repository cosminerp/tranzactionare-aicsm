import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[RADAR] 29 — graficul pieței la micșorarea ferestrei (rularea 32, regula lui Cosmin: fără derulare orizontală).

Defectul (măsurat în browser, rularea 32): pagina încărcată la 1.920 px, apoi fereastra micșorată la 1.009 px → derulare
orizontală de 278 px (la 1.024 px: 263 px). Sub 1.100 px, `.g84` trecea pe o singură coloană `1fr` = minmax(auto, 1fr):
lățimea minimă a coloanei = lățimea conținutului, adică graficul `#chPiata` desenat la 1.264 px; containerul nu se mai
micșora, deci nici ResizeObserver-ul lui `autoSize` nu se declanșa (blocaj circular). Reparația: coloanele unice din
media-query-urile de 1.100 px sunt minmax(0, 1fr). În plus, „/” și „/static/*” au Cache-Control: no-cache, ca browserul să ia
scripturile noi după o actualizare. Testul citește CSS-ul și apelează rutele (fără browser): pică pe codul vechi, trece pe cel nou."""
import re
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
HTML = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
n_ok = 0


def ok(c, m):
    global n_ok
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n_ok += 1
    print("ok:", m)


def reguli_media(css, prag):
    """Regulile din blocurile @media (max-width:<prag>px){...} (acolade echilibrate)."""
    out = []
    for m in re.finditer(r"@media\s*\(max-width:\s*%dpx\)\s*\{" % prag, css):
        i, adanc = m.end(), 1
        while adanc and i < len(css):
            adanc += {"{": 1, "}": -1}.get(css[i], 0)
            i += 1
        out.append(css[m.end():i - 1])
    return out


css = "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", HTML, flags=re.S))
ok(len(css) > 10_000, "CSS-ul paginii citit")
m1100 = reguli_media(css, 1100)
ok(len(m1100) >= 3, f"blocurile @media (max-width:1100px) găsite ({len(m1100)})")

# 1) .g84 (detaliul pieței cu #chPiata) pe o singură coloană = minmax(0,1fr), nu 1fr
g84 = [r for bloc in m1100 for r in re.findall(r"([^{}]*\.g84[^{}]*)\{([^}]*)\}", bloc)]
ok(g84, ".g84 are regulă sub 1.100 px")
ok(all("minmax(0,1fr)" in d.replace(" ", "") for _, d in g84),
   ".g84 sub 1.100 px: coloana unică e minmax(0,1fr) (graficul nu mai ține coloana la lățimea lui)")

# 2) nicio coloană unică „1fr” goală în media-query-urile de 1.100 px (aceeași capcană la .g66, .cp2, .cr2, .cr3, .ac2)
goale = [(sel.strip()[-40:], d) for bloc in m1100 for sel, d in re.findall(r"([^{}]*)\{([^}]*)\}", bloc)
         if re.search(r"grid-template-columns:\s*1fr\s*(;|$)", d.strip())]
ok(not goale, f"nicio coloană unică „1fr” sub 1.100 px (rămase: {goale})")

# 3) graficul pieței e în .g84 și urmărește containerul (autoSize), deci reparația CSS ajunge la grafic
i = HTML.index('id="chPiata"')
ok(HTML.rfind('class="g84"', 0, i) > HTML.rfind('id="detaliu"', 0, i) > 0, "#chPiata stă în .g84 din secțiunea #detaliu")
mk = HTML[HTML.index("function mkChart("):HTML.index("function initCharts(")]
ok("autoSize:true" in mk.replace(" ", ""), "graficele se creează cu autoSize:true (urmăresc lățimea containerului)")

# 4) regulile mari rămân: .g84 pe două coloane minmax(0,…) peste 1.100 px; antetul cu logo-ul neatins
ok(re.search(r"\.g84\{display:grid;grid-template-columns:minmax\(0,2\.1fr\) minmax\(0,1fr\)", css) is not None,
   ".g84 peste 1.100 px: două coloane minmax(0,…) neschimbate")
ok("ewt-logo.png" in HTML, "logo-ul Electric Wall TAI rămâne în antet")

# 5) după o actualizare, browserul ia pagina și scripturile noi: „/” și „/static/{nume}” răspund cu Cache-Control: no-cache
#    (pe stație, 12.12 06:40: index.html nou, dar istoric.js vechi din cache, deci fișa fără blocul „Decizia motorului la bară”)
from types import SimpleNamespace  # noqa: E402
sys.path.insert(0, str(APP))
from pariuai import web  # noqa: E402
eng = SimpleNamespace(store=SimpleNamespace(path=str(APP / "nu_exista.db")), broker=SimpleNamespace(mode="simulare"), s={})
R = {r.path: r for r in web.create_app(eng).routes if hasattr(r, "path")}
pag = R["/"].endpoint()
ok("no-cache" in (pag.headers.get("cache-control") or ""), "pagina „/” are Cache-Control: no-cache")
for nume in ("istoric.js", "grafice.js", "ewt-logo.png"):
    r = R["/static/{nume}"].endpoint(nume)
    ok(r.status_code == 200 and "no-cache" in (r.headers.get("cache-control") or ""), f"/static/{nume}: 200 cu Cache-Control: no-cache")
ok(R["/static/{nume}"].endpoint("../web.py").status_code == 404 and R["/static/{nume}"].endpoint("nu.js").status_code == 404,
   "în afara directorului static sau fișier lipsă: tot 404")

print(f"\nTOATE CELE {n_ok} VERIFICĂRI AU TRECUT (test_radar_29)")
