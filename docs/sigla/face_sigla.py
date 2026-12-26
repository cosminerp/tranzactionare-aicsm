"""Desenează sigla Pascal și o pune în pagini. Cere fonttools, brotli, playwright și fontul Outfit (npm: @fontsource/outfit, licența OFL) dezarhivat în ./f."""
import re, subprocess
from pathlib import Path
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.boundsPen import BoundsPen
AICI = Path(__file__).resolve().parent; R = AICI.parents[1]; ST = R/"pariuai/static"; DOC = R/"docs/sigla"; DOC.mkdir(parents=True, exist_ok=True)
def cuvant(text, greutate, sp=0.0):
    f = TTFont(f"f/package/files/outfit-latin-{greutate}-normal.woff2"); gs, cm, u = f.getGlyphSet(), f.getBestCmap(), f["head"].unitsPerEm
    x, d = 0, []
    for ch in text:
        g = cm[ord(ch)]; p = SVGPathPen(gs, ntos=lambda v: f"{v:.1f}".rstrip("0").rstrip(".")); gs[g].draw(TransformPen(p, (1, 0, 0, -1, x, 0))); d.append(p.getCommands()); x += gs[g].width + sp * u
    return "".join(d), x - sp * u, u, f["OS/2"].sCapHeight, f["OS/2"].sxHeight
S, H, Y0 = 28.0, 24.6, 12.8
P = [[(50 + (j - i/2)*S, Y0 + i*H) for j in range(i + 1)] for i in range(4)]
DRUM = [(0, 0), (1, 0), (2, 1), (3, 1)]                          # drumul luminat prin cele patru straturi: un fulger
n1 = lambda v: f"{v:.1f}".rstrip("0").rstrip(".")
FIRE = "".join(f"M{n1(x)} {n1(y)}L{n1(P[i+1][k][0])} {n1(P[i+1][k][1])}" for i in range(3) for j, (x, y) in enumerate(P[i]) for k in (j, j+1) if not ((i, j) in DRUM and (i+1, k) in DRUM))
FULG = "M" + "L".join(f"{n1(P[i][j][0])} {n1(P[i][j][1])}" for i, j in DRUM)
NOD = "".join(f'<circle cx="{n1(x)}" cy="{n1(y)}" r="7.5"/>' for i, L in enumerate(P) for j, (x, y) in enumerate(L) if (i, j) not in DRUM)
NODF = "".join(f'<circle cx="{n1(P[i][j][0])}" cy="{n1(P[i][j][1])}" r="10.2"/>' for i, j in DRUM)
def semn(c, uid="sg"):       # c = cinci culori: trei pentru drum, nodurile, firele
    return (f'<defs><linearGradient id="{uid}" gradientUnits="userSpaceOnUse" x1="50" y1="4" x2="42" y2="96"><stop stop-color="{c[0]}"/><stop offset=".5" stop-color="{c[1]}"/><stop offset="1" stop-color="{c[2]}"/></linearGradient></defs>'
            f'<path d="{FIRE}" stroke="{c[4]}" stroke-width="3.8" fill="none"/><g fill="{c[3]}">{NOD}</g><path d="{FULG}" fill="none" stroke="url(#{uid})" stroke-width="8.4" stroke-linejoin="round"/><g fill="url(#{uid})">{NODF}</g>')
ZI = ("#16a0ee", "#1467e0", "#3b46d6", "#8dbcf2", "#b3d2f6"); NOAPTE = ("#5cc4ff", "#4b97ff", "#7d86ff", "#3a6dab", "#2d5587"); AMB = ("#1ba2f0", "#2f7ff0", "#5a63e6", "#6f9fd8", "#86abd9")
d, w, u, cap, xh = cuvant("Pascal", 600, -.012)
nr = [float(v) for v in re.findall(r"-?\d+\.?\d*", d)]
import fontTools.svgLib.path as SP; from fontTools.pens.boundsPen import ControlBoundsPen
bp = ControlBoundsPen(None); SP.parse_path(d, bp); x0, y0, x1, y1 = bp.bounds
VB = f"{x0:.0f} {y0:.0f} {x1-x0:.0f} {y1-y0:.0f}"; RAP = (x1-x0)/(y1-y0)
def intreaga(c, cul, uid):   # sigla întreagă: semnul și numele, în curbe (nu are nevoie de font)
    h = 58; k = h/(y1-y0); W = 118 + (x1-x0)*k + 2
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W:.0f} 100" role="img" aria-label="Pascal">{semn(c, uid)}<path fill="{cul}" transform="translate({118 - x0*k:.2f} {50 - (y0+y1)/2*k:.2f}) scale({k:.5f})" d="{d}"/></svg>\n'
def icoana(uid="fi"):        # pătratul rotunjit: fulgerul alb pe albastru
    a = "rgba(255,255,255,.5)"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><defs><linearGradient id="{uid}" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#1fa8f3"/><stop offset=".55" stop-color="#1a68e4"/><stop offset="1" stop-color="#3a3fce"/></linearGradient></defs><rect width="128" height="128" rx="29" fill="url(#{uid})"/>'
            f'<g transform="translate(15 13.4) scale(.98)"><path d="{FIRE}" stroke="#6ea6f2" stroke-width="4" fill="none"/><g fill="#b4d3fb">{NOD}</g><path d="{FULG}" fill="none" stroke="#fff" stroke-width="9.4" stroke-linejoin="round"/><g fill="#fff">{NODF.replace("10.2", "11")}</g></g></svg>\n')
if __name__ == "__main__":
    (DOC/"pascal.svg").write_text(intreaga(ZI, "#0d1b33", "pz")); (DOC/"pascal-noapte.svg").write_text(intreaga(NOAPTE, "#eef4ff", "pn")); (DOC/"pascal-icoana.svg").write_text(icoana())
    (ST/"pascal.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">{semn(AMB, "pa")}</svg>\n')
    V = tuple(f"var(--sg{i})" for i in range(1, 6))
    m = semn(V).replace('stop-color="var', 'style="stop-color:var').replace(')"/><stop', ')"/><stop')
    m = re.sub(r'stroke="(var\(--sg5\))"', r'style="stroke:\1"', m); m = m.replace('<g fill="var(--sg4)">', '<g style="fill:var(--sg4)">')
    t = (ST/"ai/ai.html").read_text()
    t, n = re.subn(r'<svg viewBox="0 0 46 40" aria-hidden="true">.*?</svg>\s*<span class="marca-nume">Pascal</span>|<svg class="semn".*?</svg>\s*<svg class="nume".*?</svg>', lambda _: f'<svg class="semn" viewBox="0 0 100 100" aria-hidden="true">{m}</svg>\n        <svg class="nume" viewBox="{VB}" aria-hidden="true"><path fill="currentColor" d="{d}"/></svg>', t, count=1, flags=re.S); assert n == 1
    (ST/"ai/ai.html").write_text(t)
    c = (ST/"ai/ai.css").read_text()
    if "--sg1" not in c:
        def pune(c, a, b, k): assert c.count(a) == k, (a, c.count(a)); return c.replace(a, b)
        v = lambda C: "".join(f"--sg{i+1}:{x};" for i, x in enumerate(C))
        c = pune(c, "--marca:#035bc7;", "--marca:#035bc7;" + v(ZI), 1); c = pune(c, "--marca:#6ab9ff;", "--marca:#6ab9ff;" + v(NOAPTE), 2)
        c = pune(c, "gap:9px;padding:0 8px;color:inherit;text-decoration:none;font-size:1.5rem;font-weight:650;letter-spacing:-.035em;line-height:1.1}", "gap:10px;padding:0 8px;color:inherit;text-decoration:none}", 1)
        c = pune(c, ".marca svg{width:36px;height:32px;flex:none}", ".marca .semn{width:42px;height:42px;flex:none}.marca .nume{width:96px;height:auto;flex:none}", 1)
        c = pune(c, ".marca{flex-direction:column;text-align:center;font-size:19px;padding:0;gap:5px}", ".marca{flex-direction:column;padding:0;gap:6px}.marca .nume{width:70px}", 1)
        c = pune(c, ".marca{padding:0;font-size:1.3rem}.marca svg{width:30px;height:27px}", ".marca{padding:0;gap:8px}.marca .semn{width:32px;height:32px}.marca .nume{width:72px}", 1)
        (ST/"ai/ai.css").write_text(c)
    q = (ST/"monitor.html").read_text()
    q, n = re.subn(r'(<a class="brand" href="#monitor">)<svg.*?</svg>Pascal', lambda g: g[1] + f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" aria-hidden="true">{semn(AMB, "pm")}</svg>Pascal', q, count=1, flags=re.S); assert n == 1
    (ST/"monitor.html").write_text(q)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        def poza(svg, W, H, cale, transp=True):
            g = b.new_page(viewport={"width": W, "height": H}); g.set_content(f'<style>body{{margin:0}}svg{{display:block;width:{W}px;height:{H}px}}</style>{svg}'); g.screenshot(path=str(cale), omit_background=transp); g.close()
        poza(icoana(), 64, 64, ST/"pascal-favicon.png"); poza(icoana(), 1024, 1024, DOC/"pascal-icoana-1024.png")
        r = float(re.search(r'viewBox="0 0 (\d+) 100"', intreaga(ZI, "#000", "x"))[1])/100
        poza(intreaga(ZI, "#0d1b33", "pz"), int(800*r), 800, DOC/"pascal-3000.png")
        b.close()
    print("gata", VB, round(RAP, 3), [f.name for f in DOC.iterdir()])
