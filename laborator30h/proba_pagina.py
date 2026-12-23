"""H12 — proba paginii „Decizii și dovezi” în Chrome, pe o bază sintetică (nicio dată reală): 390 / 1366 / 1920 px, stări de eroare, tastatură, timpi."""
import json, random, sqlite3, sys, tempfile, threading, time, os
from pathlib import Path
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R))
import uvicorn
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright
from pariuai.company import fise_decizii as f, registry
from pariuai.company.academy import ROLURI
src = (R / "tests" / "test_fise_decizii.py").read_text(encoding="utf-8"); schema = src.split('c.executescript("""')[1].split('""")')[0]
H = 3_600_000; ac = int(time.time() * 1000); T0 = ac // H * H; rnd = random.Random(7); db = Path(tempfile.mkdtemp()) / "s.db"; c = sqlite3.connect(db); c.executescript(schema)
D = [d for d in registry.BIROURI if d not in ("E05", "E06", "S02", "I02")]; SY = "BTC ETH SOL XRP ADA DOGE LTC BCH".split()
for d in registry.BIROURI:
    for r, v in ROLURI.items():
        a = f"{d}-{r}"; c.execute("INSERT INTO acad_roluri VALUES (?,?,?,?,?,0)", (a, d, r, v[0] + " · " + registry.BIROURI[d], v[1])); c.execute("INSERT INTO acad_stare (analyst_id, stare, blocaj, ultima_prognoza) VALUES (?,?,?,?)", (a, "emite", None if d in D else "fără date de piață", T0 if d in D else None))
for k in range(30):
    t = T0 - k * H
    for d in D:
        s = rnd.choice(SY) + "/USD:USD"; se = rnd.choice((1, -1)); p = rnd.random(); are = rnd.random() < .75; intr = are and p > .7; mat = k >= 7; cd = [{"symbol": s, "sens": se, "voturi": 2, "p": p, "cost": 18.4, "fund": .3, "w_cio": .1, **({"w_cro": .1} if intr else {})}]
        fol = {r: "ctl" if rnd.random() < .2 else "birou-g3" for r in ROLURI}; vot = {r: {s: rnd.choice((1, -1))} for r in ("R01", "R02", "R03", "R07")}
        mot = [] if intr else [f"{'LONG' if se > 0 else 'SHORT'} {s[:3]}: 2 voturi, dar specialistul de sens dă {p:.0%} șansă de net pozitiv (< 70%) → CASH"] if are else ["LONG: niciun instrument cu cel puțin 2 voturi ale analiștilor de selecție"]
        c.execute("INSERT INTO acad_decizii VALUES (?,?,'coord-ctl-1',6,?,?,?,?,?,'approved','[]','{}',?,'shadow_prospectiv',?,?,?,?,1,?,1,?)", (t, d, ("LONG" if se > 0 else "SHORT") if intr else "CASH", json.dumps(cd if intr else []), json.dumps(mot), json.dumps({"folosite": fol, "voturi": vot, "pstres": .3}), json.dumps(cd if are and not intr else []), t + 90_000, f"{t}:{d}", rnd.gauss(-1, 9) if mat and intr else 0 if mat else None, None, rnd.gauss(-4, 9) if mat else None, "complete" if mat else "pending", t + 7 * H if mat else t))
        for r in ROLURI:
            c.execute("INSERT INTO acad_prognoze VALUES ('shadow',?,?,?,?,1,6,?,?,'idee',?,NULL,1,?)", (t, f"{d}-{r}", fol[r], s, d, r, p if r in ("R09", "R10") else 12.0, t + 60_000)); c.execute("INSERT INTO acad_decizii_fara VALUES (?,?,'coord-ctl-1',?,?,'CASH','[]',0)", (t, d, r, int(rnd.random() < (.4 if r in ("R09", "R10") else .03))))
            if mat: c.execute("INSERT INTO acad_scor VALUES (?,?,6,?,?,NULL,1,1,'complete',1,?)", (f"{d}-{r}", fol[r], t, rnd.gauss(0, 2), t + 7 * H))
    for i, s in enumerate(SY):
        e = rnd.gauss(-12, 9); c.execute("INSERT INTO m19_decizii VALUES (?,?,?,?,?,0,0,'estimat',-1,'crypto',?,'bara','v1')", (t, s + "/USD:USD", t + 60_000, -30.0, e, int(e > 0)))
        if e > 0: n = k * 10 + i + 1; c.execute("INSERT INTO m15_intentii VALUES (?,?,?,?,-1,1,7,100,'avantaj explicit','executat',?,'','v1')", (f"{s}/USD:USD:{t}:-1", t + 61_000, s + "/USD:USD", t, n)); c.execute("INSERT INTO trades VALUES (?,?,'short',1,1,?,1,1,1,?,1,?,'timp expirat','simulare','')", (n, s, t + 62_000, t + 6 * H if k > 6 else None, rnd.gauss(-.3, 3)))
c.commit(); c.close()
X = rnd.choice; _s = lambda: {"sens": X((1, -1)), "p": round(rnd.uniform(.5, .7), 3), "ales": rnd.random() < .3, "masurat_pct": 50.4}
_t = lambda: [{"de_la": a, "pana_la": b, "n": 900, "spus_pct": 60, "nimerit_pct": 50.4} for a, b in ((.5, .55), (.55, .6), (.6, .7), (.7, .8), (.8, 1.0))]
PROG = {"siguranta": {"directia": _t(), "m26": _t()}, "calculat_la": ac // 1000, "zile": 7, "directia_la": T0 // 1000, "m26_la": T0 // 1000, "erori": [], "numarate": {"cu_ambele": 80, "de_acord": 41, "pozitii": 1, "alese_m26": 25}, "contul": {"n": 120, "net_usd": -40.2, "plus_pct": 41.0},
    "urmat": [{"nume": n, "n": k, "corect_pct": 50.4, "net_mediu_pb": -30.5, "net_usd": -k * 3.05} for n, k in (("Direcția calculată, 6 ore", 2300), ("M26, o oră, piețele alese", 900))],
    "piete": [{"piata": f"SINT{i}", "directia": _s(), "m26": _s(), "acord": i % 2 == 0, "pozitie": -1 if i == 0 else 0, "motiv": "poziție deschisă" if i == 0 else "estimarea după costuri e -8,4 pb, deci nu acoperă costul", "estimare_pb": -8.4} for i in range(80)]}
M = {"mod": "normal", "cereri": 0, "paralel": 0, "max_paralel": 0}; app = FastAPI(); app.mount("/static", StaticFiles(directory=R / "pariuai" / "static"))
@app.get("/monitor")
def pag(): return FileResponse(R / "pariuai" / "static" / "monitor.html")
puls = lambda: {"ts": time.time() - (120 if M["mod"] == "vechi" else 0), "mod": "simulare", "pornit": True, "activ": M["mod"] != "oprit", "configurat": True, "pasi": [[time.time() - 60 + i, 300, 2, 40 + i % 9, 0] for i in range(60)], "erori": [], "sarcini": [], "fluxuri": {}, "control": {}, "tic": time.time(), "ratate": 0,
    "pc": {"cpu": 31.0, "proces": 12.0, "ram": 63.8, "ocupat": 30.1, "rss": 2.41, "nuclee": 20, "disc": 400, "gpu": {} if M["mod"] == "nule" else {"util": 44, "ts": time.time(), "vram_folosit_mb": 5120, "vram_total_mb": 24576, "model": "GPU"}}, "invatare": {}, "emis": None, "notat": None}
@app.get("/api/{cale:path}")
def api(cale: str, request: __import__("fastapi").Request):
    q = dict(request.query_params)
    if cale == "monitor/puls": return puls()
    if not cale.startswith("decizii"): return JSONResponse({"eroare": "absent în probă"}, 503)
    M["cereri"] += 1; m = M["mod"]
    if m == "api_vechi": return JSONResponse({"detail": "Not Found"}, 404)
    if m == "oprit": return JSONResponse({}, 500)
    if cale == "decizii/prognoze": return PROG
    if cale == "decizii/lent": return {"stare": "lucrează", "as_of": int(time.time()), "urmatoarea": int(time.time()) + 500000, "scris_la": int(time.time()) - 9000, "capital_initial": 10000, "capital": 10042.5, "deschise_net_usd": 42.5, "expunere_pct": 47, "inchise": {"n": 0, "plus": 0}, "istoric": json.loads((R / "pariuai/directia_lenta_istoric.json").read_text()), "pozitii": [{"moneda": f"SINT{i}", "sens": X(("LONG", "SHORT")), "valoare_usd": 120.5, "trend": .5, "pret_in": .012345, "pret_acum": .0125, "net_usd": round(rnd.gauss(0, 4), 2)} for i in range(38)]}
    dt = {"vechi": 9 * H, "viitor": -2 * H}.get(m, 0)
    if cale == "decizii/fisa": return f.fisa(db, q["id"], q.get("la"))
    x = f.relatii(db, 24) if cale == "decizii/relatii" else f.lista(db, **{k: v for k, v in q.items()})
    if m == "nule" and "randuri" in x: x["randuri"] = [{k: (v if k in ("id", "ts") else None) for k, v in r.items()} for r in x["randuri"]]; x["optiuni"] = None
    if dt: x["as_of"] += dt
    return x
threading.Thread(target=lambda: uvicorn.run(app, port=8899, log_level="critical"), daemon=True).start(); time.sleep(1.5)
O = R / "laborator30h" / "capturi"; O.mkdir(exist_ok=True); rez = {}; pb = []; er = []
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    for w, h in ((390, 844), (1366, 768), (1920, 1080)):
        g = b.new_page(viewport={"width": w, "height": h}); g.on("pageerror", lambda e: er.append(str(e))); M["mod"] = "normal"
        t = time.perf_counter(); g.goto("http://127.0.0.1:8899/monitor#vizual/decizii"); g.wait_for_selector(".dz-cifre"); rez[f"deschidere_{w}_ms"] = round((time.perf_counter() - t) * 1000)
        def lat(n):
            x = g.evaluate("[document.documentElement.scrollWidth, innerWidth, [...document.querySelectorAll('.dz *')].filter(e=>e.getBoundingClientRect().right>innerWidth+1).length]")
            if x[0] > x[1] or x[2]: pb.append(f"{n} {w}: derulare orizontală {x}")
            if w != 1366 or n == "fisa": g.screenshot(path=str(O / f"{n}_{w}.png"), full_page=w == 390)
        lat("rezultat")
        g.click("[data-dz-sect=companie] >> nth=0"); g.wait_for_selector(".dz-mat button"); lat("companie")
        g.click(".dz-mat button.dec >> nth=0"); g.click("#dzAgent a >> nth=0"); g.wait_for_selector(".dz-titlu"); lat("fisa")                      # 3 interacțiuni: Companie, agent, decizie
        n1 = g.inner_text("#dzCorp"); g.click("[data-dz-la=emitere]"); g.wait_for_function("document.querySelector('[data-dz-la=emitere]').getAttribute('aria-pressed')==='true' && document.querySelector('.dz-titlu')"); n2 = g.inner_text("#dzCorp")
        if "nota " in n2 or "ar fi făcut" in n2: pb.append(f"{w}: rezultat din viitor vizibil la emitere")
        g.keyboard.press("Escape"); g.wait_for_selector(".dz-mat"); g.click(".dz-sect [data-dz-sect=decizii]"); g.wait_for_selector("#dzQ"); g.wait_for_selector(".dz-tab"); lat("decizii")
        g.select_option("[data-dz-f=tip]", "refuz"); g.fill("#dzQ", "infrastructura"); g.wait_for_timeout(700); tx = g.inner_text(".dz-tab")
        if "intrare" in tx.lower().replace("intrări", "") or "Infrastructură" not in tx: pb.append(f"{w}: filtrele combinate")
        g.click(".dz-tab a >> nth=0"); g.wait_for_selector(".dz-titlu"); g.go_back(); g.wait_for_selector(".dz-tab")
        if g.input_value("#dzQ") != "infrastructura" or g.input_value("[data-dz-f=tip]") != "refuz": pb.append(f"{w}: filtrele nu s-au păstrat")
        g.fill("#dzQ", "zzzz"); g.wait_for_selector(".dz-gol"); g.click("[data-dz-reset]"); g.wait_for_selector(".dz-tab")
        g.select_option("[data-dz-f=sursa]", "motor"); g.wait_for_function("document.querySelector('.dz-tab')?.innerText.includes('necunoscut')"); g.keyboard.press("Tab")
        for s in ("lent", "prognoze", "invatare", "calculator"): g.click(f".dz-sect [data-dz-sect={s}]"); g.wait_for_timeout(400); lat(s)
        if w == 1366:
            for m, cu in (("api_vechi", "fără această pagină"), ("oprit", "nu răspunde"), ("vechi", "Date vechi"), ("viitor", "oră din viitor"), ("nule", "")):
                M["mod"] = m; g.click(".dz-sect [data-dz-sect=rezultat]"); g.click(".dz-sect [data-dz-sect=decizii]"); g.wait_for_timeout(900); tx = g.inner_text("#dzCorp")
                if cu not in tx: pb.append(f"starea {m}: {tx[-300:]}")
                if m in ("vechi", "viitor", "oprit") and "Date actuale" in tx: pb.append(f"{m} prezentată ca actuală")
                if m == "oprit": g.locator(".dz").screenshot(path=str(O / "stare_sursa_oprita.png"))
                if m == "vechi": g.locator(".dz").screenshot(path=str(O / "stare_date_vechi.png"))
                g.click(".dz-sect [data-dz-sect=calculator]"); g.wait_for_timeout(3300 if m in ("vechi", "nule") else 100); tx = g.inner_text("#dzCorp")
                if m == "nule" and "indisponibil" not in tx: pb.append("senzor lipsă")
            M["mod"] = "normal"
        g.goto("http://127.0.0.1:8899/monitor#piete"); g.reload(); g.wait_for_selector("#masurat31:not([hidden])"); g.screenshot(path=str(O / f"piete_{w}.png")); g.click("#spreProg"); g.wait_for_selector(".dz-tab"); 
        if "Ce spun prognozele" not in g.inner_text("#dzCorp"): pb.append(f"{w}: legătura din Piețe")
        slab = g.evaluate("""()=>{const L=c=>{const v=c.match(/[\\d.]+/g).map(Number);const f=v.slice(0,3).map(x=>{x/=255;return x<=.03928?x/12.92:((x+.055)/1.055)**2.4});return .2126*f[0]+.7152*f[1]+.0722*f[2]};
          return [...document.querySelectorAll('.dz *')].filter(e=>e.childNodes.length&&[...e.childNodes].some(n=>n.nodeType===3&&n.textContent.trim())&&!e.disabled).map(e=>{let b=e;while(b&&/rgba\\(0, 0, 0, 0\\)|transparent/.test(getComputedStyle(b).backgroundColor))b=b.parentElement;const x=L(getComputedStyle(e).color),y=L(b?getComputedStyle(b).backgroundColor:'rgb(255,255,255)');return [(Math.max(x,y)+.05)/(Math.min(x,y)+.05),e.className,e.textContent.slice(0,30)]}).filter(x=>x[0]<4.5)}""")
        if slab: pb.append(f"contrast {w}: {slab[:4]}")
        g.close()
    b.close()
n = 40; t = time.perf_counter(); [f.lista(db, "birou", 24) for _ in range(n)]; rez["lista_ms"] = round((time.perf_counter() - t) * 1000 / n, 1)
rez.update(erori_js=er, probleme=pb, capturi=sorted(x.name for x in O.glob("*.png"))); (R / "laborator30h" / "rezultate" / "proba_pagina.json").write_text(json.dumps(rez, ensure_ascii=False, indent=1), encoding="utf-8"); print(json.dumps(rez, ensure_ascii=False, indent=1)); os._exit(bool(er or pb))
