"""Proba paginii în Chrome, cu rute false și prețuri INVENTATE: 390 / 1024 / 1500 px, toate stările. Rulează: greu python3 proba_pagina.py <dosar capturi>"""
import json, math, os, random, sys, tempfile, threading, time
from pathlib import Path
R = Path(__file__).resolve().parents[3]; sys.path.insert(0, str(R))
import uvicorn
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright
from pariuai import model_zilnic as M
from pariuai.model_zilnic import univers as U
O = Path(sys.argv[1]); O.mkdir(parents=True, exist_ok=True); ZI = 86400; acum = int(time.time()); azi = acum // ZI; rnd = random.Random(3); db = Path(tempfile.mkdtemp()) / "m.db"
S = [f"PF_{b}USD" for b in "XBT ETH SOL XRP ADA DOGE LTC BCH LINK AVAX DOT UNI AAVE NEAR SUI TAO ENA PEPE INJ QNT ALGO FET BNB XLM ONDO TRUMP ARB CRV DASH WLD FIL HBAR SEI ICP WIF LDO MON NIGHT TRX ZRO TIA FARTCOIN CHILLGUY VIRTUAL".split()]; pr = {s: 10 ** rnd.uniform(-5, 4) for s in S}; ceas = [0]; st = {}
cot = lambda: ({s: (p * .9995, p * 1.0005, p * rnd.gauss(0, 1e-5)) for s, p in pr.items()}, ceas[0])
calc = lambda zi, L: {"zi": zi, "piete": {s: {"scor": rnd.gauss(0, 1), "vol60": .03 + i / 1000, "volum": 1e9 / (i + 1)} for i, s in enumerate(S)}}
def pas(t, a=lambda o: None): ceas[0] = t; return M.pas(db, "s", cot, calc, a)
st["inainte"] = M.rezumat(db, acum); t0 = (azi - 12) * ZI; prim = []; pas(t0 + 1500, prim.append); st["prima"] = {**prim[0], "as_of": acum}
for t in range(t0 + 3600, acum, 3600):
    for s in pr: pr[s] *= math.exp(rnd.gauss(0, .006))
    if t // ZI != azi - 4: ceas[0] = t; pas(t + 1500 if t + 1500 < acum else acum)
st["lucru"] = pas(acum); st["vechi"] = {**st["lucru"], "as_of": acum - 9000}; st["oprit"] = {"stare": "oprit sau la prima pornire"}
mod = ["lucru"]; app = FastAPI(); app.mount("/static", StaticFiles(directory=R / "pariuai/static"))
@app.get("/monitor")
def pag(): return FileResponse(R / "pariuai/static/monitor.html")
@app.get("/api/{cale:path}")
def api(cale: str):
    if cale == "decizii/model": return JSONResponse({"detail": "Not Found"}, 404) if mod[0] == "fara" else st[mod[0]]
    if cale == "decizii/lent": return {"stare": "așteaptă", "as_of": acum, "urmatoarea": acum + 5e5, "capital_initial": 10000, "pozitii": [], "inchise": {"n": 0}}
    return JSONResponse({"eroare": "absent în probă"}, 503)
threading.Thread(target=lambda: uvicorn.run(app, port=8898, log_level="critical"), daemon=True).start(); time.sleep(1.5); pb, er = [], []
CER = {"inainte": "Prima alegere", "prima": "calculează acum prima", "lucru": "poziții deschise", "vechi": "Nu arată starea de acum", "oprit": "oprit", "fara": "fără această pagină"}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    for w, h in ((390, 844), (1024, 768), (1500, 900)):
        for m, cu in CER.items():
            mod[0] = m
            for ruta, sel in (("vizual/model", "#vizCorp"), ("monitor", "#model34")):
                g = b.new_page(viewport={"width": w, "height": h}); g.on("pageerror", lambda e: er.append(str(e))); g.goto(f"http://127.0.0.1:8898/monitor#{ruta}")
                try: g.wait_for_function("([s,t])=>document.querySelector(s)?.innerText.includes(t)", arg=[sel, cu], timeout=8000)
                except Exception: pb.append(f"{m} {ruta} {w}: " + g.inner_text(sel)[:200])
                tx = g.inner_text(sel)
                if "nedovedit pe Kraken" not in tx or "ghic" in tx.lower() or "undefined" in tx or "NaN" in tx: pb.append(f"text {m} {ruta} {w}")
                if not g.query_selector('#nav a[href="#vizual/model"]'): pb.append("meniu")
                x = g.evaluate("s=>[document.documentElement.scrollWidth, innerWidth, [...document.querySelectorAll(s+' *')].filter(e=>e.getBoundingClientRect().right>innerWidth+1||e.scrollWidth>e.clientWidth+1&&getComputedStyle(e).display!=='inline').length]", sel)
                if x[0] > x[1] or x[2]: pb.append(f"derulare laterală {m} {ruta} {w}: {x}")
                if m in ("lucru", "inainte"):
                    n = O / f"{'pagina' if ruta != 'monitor' else 'ansamblu'}_{m}_{w}.png"; g.screenshot(path=str(n), full_page=True) if ruta != "monitor" else g.locator(sel).screenshot(path=str(n))
                g.close()
    b.close()
print(json.dumps({"erori_js": er, "probleme": pb}, ensure_ascii=False, indent=1)); os._exit(bool(er or pb))
