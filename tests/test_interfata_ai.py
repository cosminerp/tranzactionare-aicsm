"""Interfața Contului AI: steagul INTERFATA_AI, Arhiva, GET /api/cont-ai și regulile paginii (fără biblioteci externe, fără cuvinte interzise).
Fără motor, fără rețea, cu date temporare. Merge și fără httpx (server uvicorn adevărat) și fără node (partea de JavaScript se sare, spus pe față)."""
import json, os, re, shutil, socket, subprocess, sys, tempfile, threading, time, urllib.error, urllib.request
from pathlib import Path
from types import SimpleNamespace as NS
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R)); DATE = Path(tempfile.mkdtemp(prefix="interfata_ai_")); os.environ["PARIUAI_DATA"] = str(DATE)
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception: pass  # noqa: BLE001
import uvicorn  # noqa: E402
from pariuai import config, web  # noqa: E402

config.DATA_DIR = DATE; AI = R / "pariuai" / "static" / "ai"; n = 0


def ok(c, ce):
    global n
    if not c: print("PICAT:", ce); sys.exit(1)
    n += 1; print("ok:", ce)


with socket.socket() as s: s.bind(("127.0.0.1", 0)); PORT = s.getsockname()[1]
app = web.create_app(NS()); srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="error")); threading.Thread(target=srv.run, daemon=True).start()
for _ in range(200):
    if srv.started: break
    time.sleep(.05)


def ia(cale):
    try: r = urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORT}{cale}", headers={"X-Panou": "monitor"}), timeout=20); return r.status, r.read(), r.headers
    except urllib.error.HTTPError as e: return e.code, e.read(), e.headers


# 1. steagul: citit la fiecare cerere; numai „1” pornește pagina nouă; Arhiva rămâne pagina veche, întreagă
steag, veche, noua = DATE / "INTERFATA_AI", (AI.parent / "monitor.html").read_bytes(), (AI / "ai.html").read_bytes(); vechi_cu = lambda b: b"/static/monitor.js" in b and b'id="overview"' in b
ok(ia("/")[1] == veche and ia("/arhiva")[1] == veche, "fără steag: prima pagină și Arhiva sunt pagina veche, neatinsă")
for continut, nou in ((b"1", 1), (b"0", 0), (b"1 \r\n", 1), (b"", 0), ("da".encode(), 0), ("\ufeff1".encode(), 1), ("\ufeff1\r\n".encode("utf-16-le"), 1), (b"11", 0)):
    steag.write_bytes(continut); c, b, h = ia("/"); ok(c == 200 and b == (noua if nou else veche) and h["Cache-Control"] == "no-cache", f"steagul {continut!r} → pagina {'nouă' if nou else 'veche'}, fără repornire")
steag.write_text("1"); c, b, h = ia("/arhiva"); ok(c == 200 and vechi_cu(b) and h["Cache-Control"] == "no-cache" and re.sub(rb'(<aside>)<a class="mode" href="/"[^>]*>[^<]*</a>', rb"\1", b) == veche != b, "Arhiva = pagina veche plus numai legătura înapoi")
ok(b"Monitor AI" in ia("/clasic")[1] and ia("/static/monitor.js")[0] == 200, "/clasic și fișierele vechi răspund ca înainte")
steag.unlink(); ok(ia("/")[1] == veche, "steagul șters: revenire instantanee")
# steagul din rădăcină contează numai la instalarea reală: altfel supraveghetorul ar respinge actualizările din cauza testelor vechi
rad = Path(tempfile.mkdtemp(prefix="rad_")); (rad / "INTERFATA_AI").write_text("1"); (rad / "date").mkdir(); radacina = config.ROOT; config.ROOT = rad
ok(ia("/")[1] == veche, "cu date temporare, steagul din rădăcină nu schimbă pagina"); config.DATA_DIR = rad / "date"; ok(ia("/")[1] == noua, "la instalarea reală, steagul din rădăcină pornește pagina nouă")
(rad / "date" / "INTERFATA_AI").write_text("0"); ok(ia("/")[1] == veche, "steagul din folderul de date are întâietate"); config.ROOT, config.DATA_DIR = radacina, DATE

# 2. fișierele: fără memorie veche, numai din folderul lor
for f in ("ai.css", "ai.js"): c, b, h = ia(f"/static/ai/{f}"); ok(c == 200 and b == (AI / f).read_bytes() and h["Cache-Control"] == "no-cache", f"{f} se servește cu no-cache")
for f in ("ai.html", "lipsa.js", "..%2Fmonitor.js", "..%2F..%2Fweb.py", "%2E%2E%5Cmonitor.js"): ok(ia(f"/static/ai/{f}")[0] == 404, f"refuzat: {f}")

# 3. citirea stării: nepornit, exact fișierul, NaN făcut null, înlocuire atomică, nimic păstrat, nimic calculat
D = DATE / "cont_ai"; F = D / "stare.json"; c, b, h = ia("/api/cont-ai"); ok(c == 200 and json.loads(b) == {"stare": "nepornit"} and h["Cache-Control"] == "no-cache", "fără fișier: nepornit"); D.mkdir()


def scrie(t): F.with_suffix(".tmp").write_text(t, encoding="utf-8"); os.replace(F.with_suffix(".tmp"), F)


scrie('{"la":1,"stare":"ruleaza","mesaj":"Bună, ț și ș"}'); c, b, h = ia("/api/cont-ai"); ok(b == F.read_bytes() and h["Content-Type"].startswith("application/json"), "cu fișier: exact conținutul lui")
scrie('{"la":2,"stare":"ruleaza"}'); c, b, h = ia("/api/cont-ai"); ok(json.loads(b)["la"] == 2 and h.get("X-Cache-Varsta") is None and "/api/cont-ai" not in app.state.web_cache.d, "scris din nou: se vede imediat, fără memoria web")
scrie('{"stare":"ruleaza","cont":{"levier":NaN,"azi_usd":-Infinity,"valoare_usd":10042.1},"mesaj":"NaN"}'); c, b, h = ia("/api/cont-ai"); d = json.loads(b, parse_constant=lambda x: 1 / 0); ok(d["cont"] == {"levier": None, "azi_usd": None, "valoare_usd": 10042.1} and d["mesaj"] == "NaN", "NaN și infinit devin null, textul rămâne")
mare = json.dumps({"la": 3, "stare": "ruleaza", "curba": [[1798100000000 + i, 10000.5] for i in range(9000)], "piete": [{"piata": f"M{i}", "motiv": "x" * 80} for i in range(170)]}); scrie(mare); t = []
for _ in range(20): t0 = time.perf_counter(); ia("/api/cont-ai"); t.append(time.perf_counter() - t0)
ok(sorted(t)[10] < .05, f"răspuns sub 50 ms și la {len(mare) // 1024} KB (mediana {sorted(t)[10] * 1000:.0f} ms)")
stop, rele = [False], []
def scriitor():
    i = 0
    while not stop[0]:
        i += 1
        try: scrie(json.dumps({"la": i, "stare": "ruleaza", "x": "y" * (i % 7) * 4000}))
        except PermissionError: pass            # pe Windows, fișierul poate fi citit chiar atunci; scriitorul adevărat reîncearcă
fir = threading.Thread(target=scriitor); fir.start()
for _ in range(120):
    c, b, h = ia("/api/cont-ai")
    if c == 200 and json.loads(b).get("stare") != "ruleaza" or c not in (200, 503): rele.append(b[:80])
stop[0] = True; fir.join(); ok(not rele, "citit în timp ce se rescrie: mereu un răspuns întreg")
# plasa și laboratorul: aceeași citire; fără fișier răspund „nepornit”, iar laboratorul stă lângă aplicație (AITRADING_LUCRU)
lucru = Path(tempfile.mkdtemp(prefix="lucru_")); os.environ["AITRADING_LUCRU"] = str(lucru)
for adr, fis in (("/api/plasa", DATE / "plasa" / "stare.json"), ("/api/laborator", lucru / "laborator" / "stare.json")):
    c, b, h = ia(adr); lipsa = c == 200 and json.loads(b) == {"stare": "nepornit"} and h["Cache-Control"] == "no-cache" and not fis.parent.exists(); fis.parent.mkdir(parents=True); fis.write_text('{"stare":"gata","x":NaN,"text":"ț"}', encoding="utf-8"); c, b, h = ia(adr)
    ok(lipsa and c == 200 and json.loads(b) == {"stare": "gata", "x": None, "text": "ț"} and adr not in app.state.web_cache.d, f"{adr}: „nepornit” fără fișier (și fără să facă dosare), apoi exact fișierul")
srv.should_exit = True

# 4. pagina: nimic din afară, cinci ecrane, „bani virtuali”, fără cuvinte interzise
T = {f: (AI / f).read_text(encoding="utf-8") for f in ("ai.html", "ai.css", "ai.js")}; tot = "\n".join(T.values())
ok(not re.search(r"https?://(?!www\.w3\.org)|@import|//cdn|url\((?!data:|#)", tot), "nicio adresă din afară"); ok('type="module"' not in tot, "scripturi clasice (pe Windows, modulele pot primi alt tip de fișier)")
ok(not re.search(r"ghici|garanta(t|m)|profit sigur", tot, re.I), "fără cuvinte interzise și fără promisiuni"); ok("bani virtuali" in T["ai.html"], "„bani virtuali” e în cadrul paginii, deci pe toate ecranele")
ok([x for x in re.findall(r"\['(\w+)', '(\w+)'\]", re.search(r"const ECRANE = (\[.*?\]);", T["ai.js"]).group(1))] == [("acasa", "Acasă"), ("portofoliu", "Portofoliu"), ("piete", "Piețe"), ("creier", "Creier"), ("companie", "Companie")], "cele cinci ecrane")
viu, veche_js = ((AI.parent / f).read_text(encoding="utf-8") for f in ("viu.js", "monitor.js")); adr = {a.split("?")[0] for a in re.findall(r"fetch\('(/api/[\w/-]+)", T["ai.js"])} | {"/api/" + a for a in re.findall(r"\['(\w+)', \d+\]", re.search(r"function cereCreier.*?\n\}", T["ai.js"], re.S).group(0))} | {"/api/" + a.split("?")[0] for a in re.findall(r"'((?:monitor/|decizii[/?])[^' ]+)'", T["ai.js"]) + re.findall(r"get\('([^']+)'", viu)}
ok(adr == {"/api/cont-ai", "/api/decizii/grafic", "/api/monitor/viu", "/api/monitor/organigrama", "/api/decizii/relatii", "/api/decizii", "/api/plasa", "/api/laborator"} and not re.search(r"method\s*:|sendBeacon|XMLHttpRequest", T["ai.js"] + viu), "citește numai adresele știute; nu trimite nicio comandă")
ok(all("GET" in next((r.methods for r in app.routes if getattr(r, "path", "") == a), ()) for a in adr), "toate adresele citite există în aplicație")
ok("ş" not in tot and "ţ" not in tot, "diacritice corecte (ș, ț cu virgulă)")
ok(not [x for x in re.findall(r"font(?:-size)?:[^;}]*?(\d*\.?\d+)px", T["ai.css"]) if 2 < float(x) < 14], "niciun text sub 14 px în stil")
grup = {k: set(re.findall(r"(\w+):", v)) for k, v in re.findall(r"^  (companie|vizual|panou|portofoliu):\{(.*?)\},?$", veche_js, re.M)}
leg = re.findall(r"\['([\w/]+)', '[^']+', '[^']+'\]", re.search(r"const ARHIVA = (\[.*?\]);", T["ai.js"]).group(1)) + re.findall(r"/arhiva#([\w/]+)", T["ai.js"]); pag = set(re.findall(r"(\w+):'", re.search(r"const pages = \{(.*?)\};", veche_js).group(1)))
ok(len(leg) >= 10 and all(x.split("/")[0] in pag and ("/" not in x or x.startswith("panou/") or x.split("/")[1] in grup[x.split("/")[0]]) for x in leg), "legăturile spre Arhivă duc la pagini care există")

# puntea: ce cer componentele împărțite (rețeaua vie, graficul) primesc și în pagina veche, și în cea nouă. Fără `when`, datele pozițiilor din Arhivă se scriau „[object Observable]”
imp = {f: {x for x in ("get", "show", "esc", "when") if re.search(rf"(?<![\w.$]){x}\(", (AI.parent / f).read_text(encoding="utf-8"))} for f in ("viu.js", "grafic.js")}; dat = set(re.search(r"Object\.assign\(window,\{([\w,]+)\}\)", veche_js).group(1).split(","))
ok(imp["viu.js"] == {"get", "show", "esc", "when"} and all(v <= dat and all(f"window.{x} =" in T["ai.js"] for x in v) for v in imp.values()), "rețeaua vie și graficul au în ambele pagini toate uneltele pe care le cheamă")
ok("window.VIU_STIL || {}" in viu and "VIU_STIL" not in veche_js and "VIU_STIL" in T["ai.js"] and re.search(r"VIU_STIL = \{ text: (\d+)", T["ai.js"]).group(1) == "14", "desenul rețelei: cel vechi neatins, cel nou cu scris de minimum 14 px")

# starea contului, versiunea 2 (cifre inventate), cu toate câmpurile din contract; în JavaScript, ca momentele să fie față de „acum”
V2 = r"""
const zi=864e5,az=Date.now(),z=n=>new Date(az+n*zi).toISOString().slice(0,10),fara=h=>h.replace(/<[^>]*>/g,' ').replace(/\u00a0/g,' ').replace(/\s+/g,' ').replace(/ ([.,;])/g,'$1').trim(),jud=(n,ce,s,m,i,p)=>({data:z(n),ce,saptamani:s,sansa_minus_pct:m,interval_pct:i,prag_pct:p,total_pct:null,trece:null,rezultat:null});
const ex=(c,a={})=>({curba:[[az-2*zi,10000],[az-zi,9999],[az,10000+c]],pozitii:[{piata:'BTC',sens:'LONG',motiv:'SOL: LONG la Kraken și SHORT la OKX.'}],inchise:[],...a}),v2=()=>({stare:'ruleaza',la:az-2e4,versiune:'c2',mesaj:'Rulează cu bani virtuali.',
cont:{start_usd:10000,start_la:az-5*zi,valoare_usd:10042.1,azi_usd:12.4,azi_pct:.12,total_usd:42.1,total_pct:.42,scadere_max_pct:.8,expunere_bruta_pct:47.6,expunere_neta_pct:-18.6,levier:.48,risc_tinta_pct:15,risc_tinta_acum_pct:5.5,risc_marime_intreaga_pct:10.1,marime_dupa_frana_pct:100,siguranta_pct:86.8,asteptat_an_pct:7,regula_oprire:'Contul închide tot și se oprește la −20% față de vârf, la 26 de săptămâni dacă e sub −5% și la 52 de săptămâni dacă e sub zero. Repornește numai Cosmin.'},
curba:[[az-zi,10000],[az,10042.1]],btc:[[az-zi,10000],[az,9871]],pozitii:[{piata:'BTC',nume:'Bitcoin',bursa:'Kraken',fel:'perpetuu',sens:'SHORT',valoare_usd:669.08,pondere_pct:6.6,pret_intrare:88449.8,pret:86893.5,castig_usd:11.85,castig_pct:1.74,de_la:az-zi,surse:[['trend',1]],motiv:'Trend: Coboară.'}],ordine:[],inchise:[],jurnal:[{la:az-zi,unde:'cont',piata:'BTC',nume:'Bitcoin',ce:'Deschide SHORT',sens:'SHORT',valoare_usd:669,castig_usd:null,motiv:'Coboară.'}],
surse:[{id:'trend',nume:'Trend',ce_face:'Merge cu piața.',castiga_cand:'piața are direcție',stare:'in_cont',pondere_pct:41,castig_usd:17.84,exercitiu_usd:9,zile_exercitiu:5,exercitiu:ex(9),dovada:{net_an_pct:44.7,scadere_max_pct:56,siguranta_pct:90.3},reguli:'Se mută numai joia.',verdict_la:z(23),verdict:null},
{id:'formator',nume:'Plasa adâncă',ce_face:'x',castiga_cand:'y',stare:'in_exercitiu',pondere_pct:0,castig_usd:12.5,exercitiu_usd:12.5,zile_exercitiu:3,exercitiu:ex(12.5,{azi_usd:1.5,vechi:false}),dovada:{},reguli:'La −5% se oprește.',verdict_la:z(27),verdict:null,mesaj:'Merge: ordine virtuale pe 28 din 30 piețe.'},
{id:'pereche_neutra',nume:'Perechea neutră',ce_face:'Cumpără acțiunea.',castiga_cand:'mulțimea plătește',stare:'in_exercitiu',alaturi:true,pondere_pct:0,castig_usd:-1.87,exercitiu_usd:-1.87,zile_exercitiu:0,exercitiu:ex(-1.87,{cost_usd:2,finantare_usd:.13,dividende_usd:0,capital_folosit_pct:13.5,net_an_capital_pct:null,oprit:false,iesit:null,burse:[],perechi:['AAPL','SNDK'].map(piata=>({piata,sens:'LONG acțiunea, SHORT perpetuul',diferenta_an_pct:null,valoare_usd:500,castig_usd:-.94,finantare_usd:.05,de_la:az-36e5,finantare_an_pct:14.2,finantare_14z_an_pct:12,motiv:'m'}))}),dovada:{inchis_net_an_pct:3.3,scadere_max_pct:.5},reguli:'Intră în cont numai peste 7% pe an pe capitalul folosit.',verdict_la:z(91),verdict:null},
{id:'doua_burse',nume:'Două burse',ce_face:'Ține aceeași monedă la două burse.',castiga_cand:'plătesc diferit',stare:'in_exercitiu',alaturi:true,pondere_pct:0,castig_usd:-1.1,exercitiu_usd:-1.1,zile_exercitiu:2,exercitiu:ex(-1.1,{cost_usd:1.28,finantare_usd:.18,capital_folosit_pct:6.4,oprit:false,iesit:null,burse:[{id:'kraken',nume:'Kraken',bani_usd:1249.54,deschis_usd:800,marja_pct:156.2},{id:'okx',nume:'OKX',bani_usd:1249.36,deschis_usd:800,marja_pct:18}],perechi:[{piata:'NVDA',sens:'SHORT Kraken, LONG OKX',diferenta_an_pct:12.1,valoare_usd:400,castig_usd:-1.84,finantare_usd:-1.2,de_la:az-zi},{piata:'SOL',sens:'LONG Kraken, SHORT OKX',diferenta_an_pct:9.4,valoare_usd:400,castig_usd:.74,finantare_usd:1.38,de_la:az-zi}]}),dovada:{},reguli:'r',verdict_la:z(89),verdict:null}],
piete:[{piata:'BTC',nume:'Bitcoin',clasa:'monede',sens:'LONG',putere:.62,pret:88010,zi_pct:1.2,in_cont:true,motiv:null}],regim:{acum:'lateral',de_la:az-9*zi},executie:{tranzactii:237,asteptare_pct:47.7,cost_mediu_pb:10.35,comisioane_usd:7.85,spread_usd:15.01,finantare_usd:0,economisit_usd:-8.06,ore_finantare_lipsa:0,asteptare:{verificare_la:z(23),economisit_usd:null,propunere:null,text:'Pe 22.01.2027 se vede dacă așteptarea ordinelor aduce sau pierde bani.'}},
decizia:{la:az-zi,intarziere_ore:.3,text:'t'},urmatoarea:{la:az+zi,ce:'Recalculează.'},invatare:{ultima:null,mesaj:'m',campion:'model2 2026-12',candidat:null,jurnal:[]},judecator:[jud(23,'Prima verificare, la 4 săptămâni',4,44,[-2.4,4],null),jud(86,'A doua verificare, la 13 săptămâni',13,36,[-3.9,8],null),jud(177,'Verificarea de la 26 de săptămâni',26,30,[-4.9,12.5],-5),jud(359,'Verdictul de la 52 de săptămâni',52,24,[-5.4,19.9],0)],
burse:[{id:'kraken',nume:'Kraken',bani_usd:10042.1,deschis_usd:4848,marja_pct:210}],inghetate:[{piata:'SNDK spot',simbol:'XS_SNDKxUSD',de_la:az-3*36e5,pret_sigur:767.4,motiv:'Prețul a sărit brusc.'}],note:[{la:az-4*zi,text:'Contul a pornit la circa jumătate din mărimea din protocol, dintr-un defect al primului calcul: ziua dintre istoric și pornire era o joi fără date. Mărimea crește singură.'}]});
"""

# 5. calculele paginii, rulate în node (cifre, plural, durate, adrese vechi)
node = shutil.which("node")
if node:
    ruleaza = lambda cod: subprocess.run([node, "-", str(AI)], input=cod.replace("/*V2*/", V2), capture_output=True, text=True, encoding="utf-8")
    js = r"""
const fs=require('fs'),vm=require('vm'),A=process.argv[process.argv.length-1];const el=()=>({addEventListener(){},dataset:{},style:{},setAttribute(){},getAttribute(){},children:[],childNodes:[]});
const doc={...el(),documentElement:el(),createElement:()=>({...el(),content:el()}),getElementById:()=>null,querySelectorAll:()=>[],hidden:false};
const w={document:doc,addEventListener(){},matchMedia:()=>({matches:false,addEventListener(){}}),setInterval(){},setTimeout(){},localStorage:{getItem(){},setItem(){}},location:{hash:'',replace(u){w.dus=u}},Intl,Date,Math,Number,String,Object,Array,Set,Map,JSON,console,isNaN};w.window=w;vm.createContext(w);
const html=fs.readFileSync(A+'/ai.html','utf8'),cap=html.match(/<script>([\s\S]*?)<\/script>/)[1];const R={};
for(const h of ['','#acasa','#monitor','#piete','#piete/BTC','#portofoliu','#companie','#main','#vizual/trend','#companie/birouri','#portofoliu/inchise','#panou/economie','#modele','#jurnal']){w.dus=null;w.location.hash=h;vm.runInContext(cap,w);R[h]=w.dus}
vm.runInContext(fs.readFileSync(A+'/ai.js','utf8'),w);const c=w.contAI,Z=864e5;/*V2*/
console.log(JSON.stringify({adrese:R,c:[c.cifre(10042.1),c.cifre(null),c.cifre(undefined),c.cifre(NaN),c.cifre('5'),c.cifre(-0.001),c.cifre(-1234.5)],s:[c.semnat(3.3),c.semnat(-3.3),c.semnat(0),c.semnat(-0.004),c.semnat(null)],
n:[0,1,2,19,20,43,100,101,119,120,2915].map(x=>c.numar(x,'o poziție','poziții')),o:[c.numar(0,'un ordin','ordine'),c.numar(1,'un ordin','ordine')],d:[c.durata(45e3),c.durata(45e3,1),c.durata(12*6e4),c.durata(3*36e5+12*6e4),c.durata(36*36e5,1),c.durata(3*Z),c.durata(29*Z),c.durata(null)],
m:(()=>{const d={surse:[{id:'t',nume:'Trend X'},{id:'m',nume:'Modelul zilnic 2'}]},p=(motiv,surse)=>c.pescurt(d,{motiv,surse});return [p('Trend X: Coboară: −7% în 4 săptămâni, −32% în 16; 3 din 4 ferestre spun SHORT. Modelul zilnic 2: Locul 34 din 46 în clasamentul pe 7 zile (scor −0,7): se așteaptă, deci SHORT.',[['t',.7],['m',.3]]),p('Trend X: Urcă de 4 săptămâni.',[['t',.7],['m',.3]]),p('Motiv simplu.',[['t',1]]),p(null,null)]})(),
pl:(()=>{const s=Date.now()/1000,P=x=>({stare:'merge',scris_la:s,text:'Merge',verdict_intermediar_la:s+9*86400,verdict_final_la:s+20*86400,cont:{net_azi:3.18,net_total:-7.42,umpleri_azi:26,ordine_deschise:61},...x}),a=x=>{c.LUAT.plasa={t:Date.now(),d:x};return c.plasa()},b=a(P({}));return [a({stare:'nepornit'}),a(P({cont:null})),/\+3,18/.test(b)&&/−7,42/.test(b)&&/>26</.test(b)&&/>61</.test(b)&&/Primul verdict/.test(b)&&/Merge\./.test(b),/Nu a mai scris date de/.test(a(P({scris_la:s-300}))),/Verdictul final/.test(a(P({verdict_intermediar_la:s-5}))),/Prea devreme/.test(a(P({verdict:{text:'Prea devreme'}}))),/undefined|NaN|null/.test(b+a({stare:'incalzire',cont:{}}))]})(),
v2:(()=>{const d=v2(),R={},f=(k,q=d)=>{c.S.d=q;return fara(c.FA[k](q))};const S=fara(c.siguranta(d)),L=c.siguranta(d).split('<li').slice(1).map(x=>fara('<li'+x));R.patru=[L.length,...L.map(x=>/(\d+) din 100 pe minus/.exec(x)[1]),/−2,4%.*\+4,0%/.test(L[0]),/Sub −5%, contul se oprește/.test(L[2]),/Sub zero, contul se oprește/.test(L[3]),/oprește/.test(L[0]+L[1]),/la −20% față de vârf, contul se oprește\. Îl repornești numai tu/.test(S),/Cosmin/.test(S),/acum pozițiile sunt mai mici/.test(S)];
const p=v2();Object.assign(p.judecator[0],{data:z(-1),total_pct:3.1,trece:true,rezultat:'+3,1% de la pornire. Siguranță 88%: merge mai departe.'});const P=c.siguranta(p).split('<li').slice(1).map(x=>fara('<li'+x));R.dupa=[P[0],/36 din 100 pe minus/.test(P[1])];const o=v2();o.stare='oprit';o.mesaj='Oprit: la 26 de săptămâni. Repornește numai Cosmin.';Object.assign(o.judecator[2],{data:z(-1),total_pct:-6.2,trece:false,rezultat:'−6,2% de la pornire, sub pragul de −5%: contul s-a oprit.'});R.oprit=fara(c.siguranta(o)).match(/−6,2%.*?oprit\./)[0];
const v1=v2();for(const j of v1.judecator)for(const k of ['sansa_minus_pct','interval_pct','prag_pct','total_pct','trece'])delete j[k];delete v1.cont.asteptat_an_pct;R.v1=[/din 100 pe minus|Bara arată/.test(fara(c.siguranta(v1))),/Prima verificare, la 4 săptămâni/.test(fara(c.siguranta(v1))),/așteptat/.test(c.catDeSigur(v1))];R.an=/Cinstit de așteptat: circa 7% pe an/.test(fara(c.catDeSigur(d)));
c.LUAT.plasa={t:az,d:{stare:'merge',scris_la:az/1000,zile_de_la_pornire:3.2,text:'Merge: ordine virtuale pe 28 din 30 piețe',verdict_intermediar_la:az/1000+7*86400,verdict_final_la:az/1000+27*86400,cont:{net_azi:1.5,net_total:12.5,umpleri_azi:26,ordine_deschise:61,piete_active:30}}};const C=f('creier'),E=fara(c.exercitii(d));delete c.LUAT.plasa;const E2=fara(c.exercitii(d)),nr=(t,x)=>t.split(x).length-1;
R.ex=[nr(C,'Plasa adâncă'),nr(E,'+12,50 USD'),nr(E2,'+12,50 USD'),/28 din 30 de piețe/.test(E)&&/28 din 30 de piețe/.test(E2),/fără bani din cont/.test(E),/2 perechi deschise, fiecare LONG acțiunea/.test(E)&&/AAPL 500 USD −0,94 USD \+0,05 USD 14,2%/.test(E),/NVDA SHORT Kraken, LONG OKX 400 USD −1,84 USD −1,20 USD 12,1%/.test(E),/Kraken 1\.249,54 USD 800 USD în poziții OKX 1\.249,36 USD 800 USD în poziții; puțini bani/.test(E),nr(E,'Verdict pe'),/Primul verdict pe/.test(E),/A început azi\. Din care finanțare \+0,13, costuri −2,00\./.test(E),nr(C,'SNDK spot stă la 767,4 USD, prețul de')];
const i=v2(),D=i.surse[3];D.verdict='A ieșit singură: netul pe ultimele 8 săptămâni e −3,41 USD, sub zero.';Object.assign(D.exercitiu,{iesit:'netul',oprit:true,perechi:[]});Object.assign(i.surse[2].exercitiu,{oprit:true,perechi:[],net_an_capital_pct:8.2});i.inghetate=[];const I=fara(c.exercitii(i));R.iesit=[/oprit definitiv/.test(I)&&/A ieșit singură: netul pe ultimele 8 săptămâni e −3,41 USD, sub zero\./.test(I),/Nicio pereche deschisă: câștigul din finanțare e prea mic acum/.test(I),/\+8,2%; îi trebuie peste 7%/.test(I),/stă la/.test(I)];
const B=v2();B.burse.push({id:'okx',nume:'OKX',bani_usd:2086.25,deschis_usd:746});R.burse=[/Banii pe burse/.test(f('portofoliu')),/Banii pe burse Kraken 10\.042 USD OKX 2\.086 USD/.test(f('portofoliu',B)),/Risc acum 5,5%.*la mărime întreagă ar fi circa 10%/.test(f('portofoliu')),/jumătate din mărimea din protocol/.test(f('portofoliu')),/Pe 22\.01\.2027 se vede dacă/.test(f('portofoliu')),/SNDK/.test(f('portofoliu'))];
const M=(m,v)=>c.inProba({mesaj:m,la:az-v*6e4}),mp='Versiunea nouă a aplicației e în proba de 10 minute. Contul își păstrează pozițiile și continuă îndată după ea.';R.proba=[M(mp,8),M(mp,40),M('Rulează cu bani virtuali.',1),/proba de 10 minute/.test(f('acasa',{...v2(),mesaj:mp}))];R.motiv=c.motivPiata({surse:d.surse.slice(1)},{piata:'BTC',sens:'LONG',motiv:null});
const rele=[],cai=[],umbla=(x,k)=>{for(const i in x)if(x&&typeof x==='object'){cai.push([...k,i]);umbla(x[i],[...k,i])}};umbla(d,[]);let nd=0;for(const cale of cai)for(const nul of [0,1]){const q=JSON.parse(JSON.stringify(d));let o=q;for(const k of cale.slice(0,-1))o=o[k];const k=cale[cale.length-1];if(nul)o[k]=null;else if(Array.isArray(o))o.splice(k,1);else delete o[k];for(const e in c.FA){nd++;let t;try{t=f(e,q)}catch(x){t='undefined '+x.message}if(/undefined|\bNaN\b|\bnull\b|\[object|Infinity/.test(t))rele.push(cale.join('.')+(nul?' null ':' șters ')+e)}}R.lipsa=[nd>2000,rele.slice(0,5)];return R})(),
bal:[[-5.7,4.4,10.1],[-2,20,22],[3,22,19]].map(([n,l,s])=>{const D={cont:{valoare_usd:1000,expunere_neta_pct:n},pozitii:[{sens:'LONG',valoare_usd:l*10},{sens:'SHORT',valoare_usd:s*10}]};return /(Înclinat spre coborâre cu 6% din cont|aproape egale)/.exec(c.balanta(D))[1]}),g:[null,20,60,70,84.6,99].map(c.sigur),p:[['SHORT','Trage în jos.'],['SHORT','LONG e plătit, deci LONG.'],['LONG','Cade, deci SHORT.']].map(([sens,motiv],i)=>c.motivPiata({surse:i<2?[]:[{id:'t',nume:'Trend X',stare:'in_exercitiu',exercitiu:{pozitii:[{piata:'A',sens:'LONG',motiv:'Urcă.'}]}}]},{piata:'A',sens,motiv})),
org:(()=>{const S=c.S,A=c.rolurile({stare:'nepornit'}),B=c.rolurile({stare:'ruleaza',ordine:[{}],pozitii:[{piata:'BTC',de_la:Date.now()-1000},{piata:'ETH',de_la:5}],inchise:[{piata:'ADA',deschis:5,inchis:Date.now()-2000}],piete:[{sens:'LONG'},{}],judecator:[{data:'2099-01-23',ce:'x',rezultat:null}]});const J=c.rolurile({stare:'ruleaza',jurnal:[{la:Date.now()-1000,unde:'cont',piata:'BTC',ce:'Micșorează SHORT'},{la:Date.now()-2000,unde:'cont',piata:'ADA',ce:'Închide LONG'},{la:Date.now()-2000,unde:'exercitiu',piata:'X',ce:'Deschide LONG'}]});const N=k=>Object.values(k).reduce((o,r)=>(o[r[0]]=(o[r[0]]||0)+1,o),{});
return {echipe:N(A),goale:Object.entries({...A,...B}).filter(([k,r])=>r.slice(0,7).some(x=>typeof x!=='string')||/undefined|NaN|null/.test(JSON.stringify(r.slice(1,7)))||!r[1]||!r[2]||!r[3]).map(x=>x[0]),oprit:A.manager[3],jurnal:J.manager[3],jurnalLarg:J.manager[8],manager:B.manager[3],larg:B.manager[8],surse:B.surse[3],executia:B.executia[3],analisti:A.analisti[3]}})(),
v:(()=>{const L=[];for(let i=0;i<9000;i++)L.push([i,i===4321?50:i===7777?150:100+Math.sin(i/300)]);const P=c.puncte(L,0,8999,1000),y=P.map(p=>p[1]);return [P.length<=1002,Math.min(...y),Math.max(...y),P.every((p,i)=>!i||p[0]>=P[i-1][0]),P[0][0],P[P.length-1][0]]})()}));"""
    r = ruleaza(js); ok(r.returncode == 0, "ai.js se încarcă fără erori " + r.stderr[-300:]); J = json.loads(r.stdout)
    ok(J["c"] == ["10.042,10", "—", "—", "—", "—", "0,00", "−1.234,50"], "un câmp lipsă se arată „—”, niciodată 0 fals"); ok(J["s"] == ["+3,30", "−3,30", "0,00", "0,00", "—"], "câștigul și pierderea au mereu semn")
    ok(J["n"] == ["nicio poziție", "o poziție", "2 poziții", "19 poziții", "20 de poziții", "43 de poziții", "100 de poziții", "101 poziții", "119 poziții", "120 de poziții", "2.915 poziții"] and J["o"] == ["niciun ordin", "un ordin"], "pluralul românesc")
    ok(J["d"] == ["45 s", "sub 1 min", "12 min", "3 h 12 min", "36 h", "3 zile", "29 de zile", "—"], "duratele în cuvinte"); ok(J["v"] == [True, 50, 150, True, 0, 8999], "curba lungă se subțiază fără să piardă vârfurile")
    ok(J["m"] == ["Coboară: −7% în 4 săptămâni, −32% în 16. Modelul zilnic 2 e de acord.", "Urcă de 4 săptămâni. Modelul zilnic 2 crede invers.", "Motiv simplu.", ""], "motivul unei poziții, pe scurt: sursa cea mai mare, apoi cine e de acord și cine nu")
    ok(J["bal"] == ["Înclinat spre coborâre cu 6% din cont", "aproape egale", "aproape egale"], f"egalitatea celor două părți se judecă față de cât ține contul {J['bal']}"); ok(J["g"] == ["Încă nu se știe", "Mai degrabă noroc", "Încă nu se știe", "Semne bune", "Destul de sigur", "Foarte sigur"] and J["p"] == ["Trage în jos.", "", "Trend X, în exercițiu: Urcă."], "siguranța are nume, iar un motiv care spune invers decât părerea nu se arată")
    ok(J["pl"] == ["", "", True, True, True, True, False], "Plasa adâncă: ascunsă fără date, apoi cifrele contului ei; tace mai mult de un minut = se spune")
    v = J["v2"]; ok(v["patru"] == [4, "44", "36", "30", "24", True, True, True, False, True, False, True], f"când aflăm sigur: patru verificări cu dată, câte din 100 pe minus, interval și prag {v['patru']}"); ok(v["dupa"][0].endswith("+3,1% 8 din 10 ajung între −2,4% +4,0% Siguranță 88 din 100: merge mai departe.") and v["dupa"][1] and v["oprit"].endswith("Sub pragul de −5%: contul s-a oprit."), f"după dată: rezultatul, o singură dată {v['dupa'], v['oprit']}"); ok(v["v1"] == [False, True, False] and v["an"], "fără câmpurile noi rămâne lista de dinainte; cu ele se vede și cât e cinstit de așteptat")
    ok(v["ex"] == [1, 1, 1, True, True, True, True, True, 2, True, True, 1], f"exercițiile, într-un singur loc: perechile, cele două burse, plasa o singură dată, cu sau fără fișierul ei {v['ex']}"); ok(v["iesit"] == [True, True, True, False], f"un exercițiu ieșit sau care așteaptă spune de ce {v['iesit']}"); ok(v["burse"] == [False, True, True, True, True, False], f"banii pe burse numai când sunt la mai multe; riscul de acum, nota și ce urmează la costuri {v['burse']}")
    ok(v["proba"] == [True, False, False, False] and v["motiv"] == "", f"o actualizare nu arată a eroare, iar un exercițiu cu perechi nu trece drept părere {v['proba'], v['motiv']}"); ok(v["lipsa"] == [True, []], f"orice câmp poate lipsi sau fi null: toate ecranele se desenează {v['lipsa']}")
    o = J["org"]; ok(o["echipe"] == {"": 1, "cont": 6, "firma": 6, "motor": 6} and not o["goale"], "organigrama: trei echipe a câte șase roluri, fiecare cu nume, treabă și rând de stare, și fără date"); ok(o["oprit"] == "va împărți banii" and o["analisti"] == "se citește…" and o["manager"] == "a deschis o poziție, a închis una" and o["jurnal"] == "a făcut 2 mișcări" and o["jurnalLarg"] == "A cumpărat BTC. A vândut ADA." and o["larg"] == "A deschis BTC. A închis ADA." and o["surse"] == "păreri despre o piață" and o["executia"] == "un ordin în așteptare", "organigrama: ce a făcut fiecare în 24 de ore, numărat din datele contului")
    ok({k for k, v in J["adrese"].items() if v} == {"#vizual/trend", "#companie/birouri", "#portofoliu/inchise", "#panou/economie", "#modele", "#jurnal"} and J["adrese"]["#vizual/trend"] == "/arhiva#vizual/trend", "adresele vechi duc în Arhivă, cele noi rămân")
    js2 = js.split("vm.runInContext(fs.readFileSync(A+'/ai.js'")[0] + r"""
let cereri=0,acum=1e12,rasp={ok:true,json:async()=>({x:1})};w.AbortController=AbortController;w.clearTimeout=()=>{};w.Date=class extends Date{static now(){return acum}};w.fetch=async()=>{cereri++;return rasp};w.location.hash='';
vm.runInContext(fs.readFileSync(A+'/ai.js','utf8'),w);(async()=>{const R=[];const g=async()=>{try{return await w.get('monitor/viu')}catch(e){return e.message}};await g();await g();R.push(cereri);acum+=18000;await g();R.push(cereri);acum+=2000;await g();R.push(cereri);
rasp={ok:true,json:async()=>({se_calculeaza:true})};acum+=20000;await g();await g();R.push(cereri);rasp={ok:false,status:500};R.push(await g());rasp={ok:true,json:async()=>null};R.push(await g());console.log(JSON.stringify(R))})();"""
    r = ruleaza(js2); ok(r.returncode == 0 and json.loads(r.stdout) == [1, 1, 2, 4, "cod 500", "răspuns gol"], "rețeaua vie: cel mult o citire la 19 s, oricâte schimbări de ecran; erorile se spun " + r.stderr[-200:])
    js3 = js.split("vm.runInContext(fs.readFileSync(A+'/ai.js'")[0] + r"""
let e='"a"',camp=null,dusa=0,pica=false,cai=[];w.location.hash='';w.location.reload=()=>{dusa++};doc.querySelector=()=>camp;w.fetch=async(u)=>{cai.push(u);if(pica)throw new Error('oprit');return {ok:true,headers:{get:k=>k==='etag'?e:null},body:null}};
vm.runInContext(fs.readFileSync(A+'/ai.js','utf8'),w);(async()=>{const v=w.contAI.versiuneaPaginii,R=[];await v();await v();R.push(dusa);pica=true;e='"b"';await v();R.push(dusa);pica=false;camp={};await v();R.push(dusa);camp=null;doc.hidden=true;await v();R.push(dusa);doc.hidden=false;await v();R.push(dusa,cai.every(x=>/^\/static\/ai\/ai\.(js|css)$/.test(x)));console.log(JSON.stringify(R))})();"""
    r = ruleaza(js3); ok(r.returncode == 0 and json.loads(r.stdout) == [0, 0, 0, 0, 1, True], "o versiune nouă a paginii se încarcă singură; nu la o cădere, nu cât scrii și nu în fundal " + r.stdout[-100:] + r.stderr[-200:])
else: print("node lipsește: calculele din pagină nu s-au verificat aici")
print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
