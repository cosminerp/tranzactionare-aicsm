"""Lucrarea 5 (mandatul 07 §2.3): Qwen3-4B-Instruct-2507 (Apache-2.0), cuantizare pe 4 biți cu proveniență verificabilă.
Numai un GGUF publicat de organizația Qwen pe Hugging Face, cu suma sha256 comparată cu cea publicată; rulare locală cu
llama.cpp (versiunea oficială pentru Windows, procesor — placa Maxwell sm_52 nu e în construcțiile CUDA actuale și e ocupată de
Kronos). Un singur lucrător, context 2.048, ieșire JSON constrânsă de schemă, limită de timp, fără unelte, fără acces la bursă.
Extrage: entitate, eveniment, fapt/prognoză/negație, anunțat/confirmat/corectat, referința textuală (validată în textul primit)
și id-ul sursei; „necunoscut” când textul nu susține. NU dă direcție de tranzacționare (tonul pozitiv nu e LONG). Numai citire."""
import io
import json
import os
import subprocess
import time
import urllib.request
import zipfile

from huggingface_hub import HfApi, hf_hub_download

from _comun import MODELE, log, manifest_pune, rezultat, sha256, titluri

R = {"mandat": "07 §2.3", "dispozitiv": "procesor, 4 fire, llama.cpp", "context": 2048}
api = HfApi()

# 1. GGUF oficial (organizația Qwen), varianta Q4_K_M; suma publicată (LFS) trebuie să fie egală cu cea calculată
CANDIDATI = ["Qwen/Qwen3-4B-Instruct-2507-GGUF", "Qwen/Qwen3-4B-GGUF"]
ales = None
for repo in CANDIDATI:
    try:
        info = api.model_info(repo, files_metadata=True)
    except Exception as e:                                       # noqa: BLE001
        log("nu există / inaccesibil:", repo, repr(e)[:120])
        continue
    fis = [s for s in info.siblings if s.rfilename.lower().endswith(".gguf") and "q4_k_m" in s.rfilename.lower()]
    if not fis:
        fis = [s for s in info.siblings if s.rfilename.lower().endswith(".gguf") and "q4" in s.rfilename.lower()]
    if fis:
        ales = (repo, info, fis[0])
        break
if not ales:
    rezultat("qwen", {**R, "stare": "oprit", "motiv": "niciun GGUF pe 4 biți publicat de organizația Qwen; nu folosim conversii de la terți"})
    raise SystemExit(0)
repo, info, f = ales
R.update(depozit=repo, revizie=info.sha, fisier=f.rfilename, licenta=getattr(getattr(info, "card_data", None), "license", None),
         substitut=None if "2507" in repo else "pentru Instruct-2507 nu există GGUF oficial; folosit Qwen3-4B oficial, cu gândirea oprită (/no_think)")
dest = MODELE / "qwen"
p = dest / f.rfilename
_lfs = getattr(f, "lfs", None)
publicat = (_lfs.get("sha256") if isinstance(_lfs, dict) else getattr(_lfs, "sha256", None)) if _lfs else None
if not p.exists():
    t0 = time.time()
    hf_hub_download(repo, f.rfilename, revision=info.sha, local_dir=str(dest))
    R["descarcare_s"] = round(time.time() - t0, 1)
calc = sha256(p)
R.update(sha256=calc, sha256_publicat=publicat, suma_verificata=(publicat == calc) if publicat else None, octeti=p.stat().st_size)
if publicat and publicat != calc:
    rezultat("qwen", {**R, "stare": "oprit", "motiv": "suma sha256 nu corespunde cu cea publicată"})
    raise SystemExit(2)
manifest_pune("qwen", {k: R[k] for k in ("depozit", "revizie", "fisier", "licenta", "sha256", "sha256_publicat", "octeti", "substitut")})

# 2. llama.cpp oficial (ggml-org), construcția pentru procesor pe Windows x64, la o versiune fixată în manifest
lc = MODELE / "llamacpp"
exe = next(lc.rglob("llama-server.exe"), None) if lc.exists() else None
if exe is None:
    H = {"User-Agent": "AITrading-ElectricWallTAI", "Accept": "application/vnd.github+json"}
    rels = json.loads(urllib.request.urlopen(urllib.request.Request("https://api.github.com/repos/ggml-org/llama.cpp/releases?per_page=10",
                                                                    headers=H), timeout=60).read())
    ALTE = ("cuda", "cudart", "vulkan", "sycl", "hip", "kompute", "opencl", "arm64", "rpc", "musa")

    def _bun(n):
        n = n.lower()
        return n.endswith(".zip") and "win" in n and "x64" in n and ("cpu" in n or "avx2" in n) and not any(x in n for x in ALTE)
    rel, a = None, None
    for r_ in rels:
        if r_.get("draft"):                             # versiunile llama.cpp sunt marcate „prerelease”: le acceptăm, versiunea e fixată în manifest
            continue
        c = sorted([x for x in r_.get("assets", []) if _bun(x["name"])], key=lambda x: ("cpu" not in x["name"].lower(), x["name"]))
        if c:
            rel, a = r_, c[0]
            break
    if a is None:
        log("arhive găsite:", [x["name"] for r_ in rels[:2] for x in r_.get("assets", [])])
        rezultat("qwen", {**R, "stare": "oprit", "motiv": "nicio arhivă llama.cpp pentru Windows x64 procesor în ultimele 10 versiuni"})
        raise SystemExit(3)
    log("llama.cpp", rel["tag_name"], a["name"])
    data = urllib.request.urlopen(urllib.request.Request(a["browser_download_url"], headers={"User-Agent": H["User-Agent"]}), timeout=600).read()
    import hashlib
    h = hashlib.sha256(data).hexdigest()
    dig = (a.get("digest") or "").replace("sha256:", "") or None
    if dig and dig != h:
        rezultat("qwen", {**R, "stare": "oprit", "motiv": "suma arhivei llama.cpp nu corespunde"})
        raise SystemExit(2)
    zipfile.ZipFile(io.BytesIO(data)).extractall(lc)
    manifest_pune("llamacpp", {"depozit": "github.com/ggml-org/llama.cpp", "versiune": rel["tag_name"], "fisier": a["name"],
                               "sha256": h, "sha256_publicat": dig, "licenta": "MIT"})
    exe = next(lc.rglob("llama-server.exe"))
R["llamacpp"] = str(exe)

# 3. un singur lucrător local (127.0.0.1), context 2.048, 4 fire, prioritate scăzută
PORT = 8791
t0 = time.time()
srv = subprocess.Popen([str(exe), "-m", str(p), "-c", "2048", "-t", "4", "-np", "1", "--host", "127.0.0.1", "--port", str(PORT)],
                       stdout=open(MODELE / "qwen_server.log", "wb"), stderr=subprocess.STDOUT,
                       creationflags=(0x00004000 | 0x08000000) if os.name == "nt" else 0)
try:
    while True:
        try:
            if json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=5).read()).get("status") == "ok":
                break
        except Exception:                                        # noqa: BLE001
            pass
        if time.time() - t0 > 600 or srv.poll() is not None:
            raise SystemExit("serverul llama.cpp nu a pornit (vezi qwen_server.log)")
        time.sleep(2)
    R["incarcare_s"] = round(time.time() - t0, 1)
    try:
        import psutil
        R["ram_server_mb"] = round(psutil.Process(srv.pid).memory_info().rss / 2**20)
    except Exception:                                            # noqa: BLE001
        pass

    SCHEMA = {"type": "object", "additionalProperties": False,
              "required": ["entitate", "eveniment", "tip", "stare", "referinta_text", "sursa_id"],
              "properties": {"entitate": {"type": "string"}, "eveniment": {"type": "string"},
                             "tip": {"enum": ["fapt", "prognoza", "negatie", "necunoscut"]},
                             "stare": {"enum": ["anuntat", "confirmat", "corectat", "necunoscut"]},
                             "referinta_text": {"type": "string"}, "sursa_id": {"type": "string"}}}
    SIST = ("You extract facts from one news headline. Use ONLY the given text. entitate = the main company/asset/person/"
            "institution; eveniment = what happened, in at most 8 words; tip = fapt (it happened), prognoza (expected/"
            "predicted/may), negatie (denied/rejected/did not/not approved), necunoscut; stare = anuntat, confirmat, corectat "
            "(correction/revision) or necunoscut; referinta_text = an EXACT substring of the text that supports tip; "
            "sursa_id = the given id. If the text does not support a field, write necunoscut. Never give trading advice.")

    def extrage(sid, text):
        corp = {"messages": [{"role": "system", "content": SIST},
                             {"role": "user", "content": f"id: {sid}\ntext: {text}" + ("" if "2507" in repo else " /no_think")}],
                "temperature": 0, "max_tokens": 160,
                "response_format": {"type": "json_schema", "json_schema": {"name": "extragere", "schema": SCHEMA, "strict": True}}}
        t = time.perf_counter()
        req = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions", data=json.dumps(corp).encode(),
                                     headers={"Content-Type": "application/json"})
        r = json.loads(urllib.request.urlopen(req, timeout=90).read())
        dt = time.perf_counter() - t
        txt = r["choices"][0]["message"]["content"]
        txt = txt.split("</think>")[-1].strip()
        d = json.loads(txt)
        ref = str(d.get("referinta_text", ""))
        d["referinta_valida"] = ref == "necunoscut" or (ref != "" and ref.lower() in text.lower())
        d["sursa_valida"] = d.get("sursa_id") == sid
        return d, dt, r.get("usage", {})

    TEST = [("t1", "SEC approves spot Solana ETF", "fapt"), ("t2", "SEC rejects spot Solana ETF", "negatie"),
            ("t3", "SEC has not approved a spot Solana ETF, agency says", "negatie"),
            ("t4", "Analysts expect SEC to approve spot Solana ETF by March", "prognoza"),
            ("t5", "Coinbase denies reports of a hack", "negatie"), ("t6", "Coinbase confirms hack, 10,000 users affected", "fapt"),
            ("t7", "Correction: Tether minted $100 million USDT, not $1 billion", "fapt"),
            ("t8", "Fed holds rates steady", "fapt"), ("t9", "Bitcoin could hit $150,000 next year, says analyst", "prognoza"),
            ("t10", "Binance to delist PEPE perpetual futures", "fapt")]
    rez, lat, ok_tip = [], [], 0
    for sid, text, asteptat in TEST:
        try:
            d, dt, _ = extrage(sid, text)
            lat.append(dt)
            ok_tip += d.get("tip") == asteptat
            rez.append({"id": sid, "text": text, "asteptat": asteptat, **d, "s": round(dt, 2)})
        except Exception as e:                                   # noqa: BLE001
            rez.append({"id": sid, "text": text, "eroare": repr(e)[:200]})
    reale = []
    for r_ in titluri(40):
        sid, text = str(r_[0]), str(r_[2])
        try:
            d, dt, _ = extrage(sid, text)
            lat.append(dt)
            reale.append({"id": sid, "text": text[:160], **d, "s": round(dt, 2)})
        except Exception as e:                                   # noqa: BLE001
            reale.append({"id": sid, "text": text[:160], "eroare": repr(e)[:200]})
    toate = [x for x in rez + reale if "eroare" not in x]
    lat.sort()
    R.update(stare="gata", test_construit=rez, tip_corect_pe_test=f"{ok_tip}/{len(TEST)}", titluri_reale=reale,
             json_valid=f"{len(toate)}/{len(rez) + len(reale)}",
             referinta_valida=f"{sum(x['referinta_valida'] for x in toate)}/{len(toate)}",
             sursa_valida=f"{sum(x['sursa_valida'] for x in toate)}/{len(toate)}",
             latenta_s={"p50": round(lat[len(lat) // 2], 2), "p95": round(lat[int(len(lat) * 0.95) - 1], 2), "max": round(lat[-1], 2)} if lat else None,
             articole_pe_ora=round(3600 / (sum(lat) / len(lat))) if lat else None,
             nota=("umbră: nicio influență asupra ordinelor; testul construit are etichete știute dinainte și NU înlocuiește "
                   "lotul de 200 de perechi etichetate independent; legarea la uf_evenimente urmează după acest rezultat"))
finally:
    srv.terminate()
    try:
        srv.wait(20)
    except Exception:                                            # noqa: BLE001
        srv.kill()
rezultat("qwen", R)
log("gata Qwen")
