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

# 2. llama.cpp oficial deja descărcat (manifest). llama-server.exe a dispărut din dosar după prima rulare (11.12, probabil
#    carantina antivirusului): rulăm fiecare extragere cu llama-completion.exe, o singură instanță, fără port și fără rețea.
lc = MODELE / "llamacpp"
comp = lc / "llama-completion.exe"
if not comp.exists():
    rezultat("qwen", {**R, "stare": "oprit", "motiv": "llama-completion.exe lipsește din dosarul llama.cpp"})
    raise SystemExit(3)
R["executabil"] = comp.name
R["dispozitiv"] = "procesor, 6 fire, llama-completion (o cerere = o rulare, context 2048)"
import re
import subprocess

SCHEMA = {"type": "object", "additionalProperties": False,
          "required": ["entitate", "eveniment", "tip", "stare", "referinta_text", "sursa_id"],
          "properties": {"entitate": {"type": "string"}, "eveniment": {"type": "string"},
                         "tip": {"enum": ["fapt", "prognoza", "negatie", "necunoscut"]},
                         "stare": {"enum": ["anuntat", "confirmat", "corectat", "necunoscut"]},
                         "referinta_text": {"type": "string"}, "sursa_id": {"type": "string"}}}
SIST = ("You extract facts from one news headline. Use ONLY the given text. entitate = the main company/asset/person/"
        "institution; eveniment = what happened, in at most 8 words; tip = fapt (it happened), prognoza (expected/"
        "predicted/may/could), negatie (denied/rejected/did not/not approved/delayed), necunoscut; stare = anuntat, confirmat, "
        "corectat (correction/revision) or necunoscut; referinta_text = an EXACT substring of the text that supports tip; "
        "sursa_id = the given id. If the text does not support a field, write necunoscut. Never give trading advice.")


def extrage(sid, text):
    prompt = (f"<|im_start|>system\n{SIST}<|im_end|>\n<|im_start|>user\nid: {sid}\ntext: {text}<|im_end|>\n"
              f"<|im_start|>assistant\n<think>\n\n</think>\n\n")
    t = time.perf_counter()
    o = subprocess.run([str(comp), "-m", str(p), "-p", prompt, "-n", "160", "-c", "2048", "-t", "6", "--temp", "0", "-no-cnv",
                        "--json-schema", json.dumps(SCHEMA)], capture_output=True, text=True, timeout=180, encoding="utf-8",
                       errors="replace", creationflags=0x08000000)
    dt = time.perf_counter() - t
    out = o.stdout.split("</think>")[-1]
    m = re.findall(r"\{.*\}", out, flags=re.S)
    if not m:
        raise ValueError("fără JSON în ieșire: " + out[-200:])
    d = json.loads(m[-1])
    ref = str(d.get("referinta_text", ""))
    d["referinta_valida"] = ref == "necunoscut" or (ref != "" and ref.lower() in text.lower())
    d["sursa_valida"] = d.get("sursa_id") == sid
    return d, dt, {}


TEST = [("t1", "SEC approves spot Solana ETF", "fapt"), ("t2", "SEC rejects spot Solana ETF", "negatie"),
        ("t3", "SEC has not approved a spot Solana ETF, agency says", "negatie"),
        ("t4", "Analysts expect SEC to approve spot Solana ETF by March", "prognoza"),
        ("t5", "Coinbase denies reports of a hack", "negatie"), ("t6", "Coinbase confirms hack, 10,000 users affected", "fapt"),
        ("t7", "Correction: Tether minted $100 million USDT, not $1 billion", "fapt"),
        ("t8", "SEC delays decision on spot Solana ETF", "negatie"), ("t9", "Bitcoin could hit $150,000 next year, says analyst", "prognoza"),
        ("t10", "Binance to delist PEPE perpetual futures", "fapt")]
rez, lat, ok_tip = [], [], 0
for sid, text, asteptat in TEST:
    try:
        d, dt, _ = extrage(sid, text)
        lat.append(dt)
        ok_tip += d.get("tip") == asteptat
        rez.append({"id": sid, "text": text, "asteptat": asteptat, **d, "s": round(dt, 2)})
    except Exception as e:                                       # noqa: BLE001
        rez.append({"id": sid, "text": text, "eroare": repr(e)[:200]})
    log(sid, rez[-1].get("tip"), rez[-1].get("eroare", ""))
reale = []
for r_ in titluri(30):
    sid, text = str(r_[0]), str(r_[2])
    try:
        d, dt, _ = extrage(sid, text)
        lat.append(dt)
        reale.append({"id": sid, "text": text[:160], **d, "s": round(dt, 2)})
    except Exception as e:                                       # noqa: BLE001
        reale.append({"id": sid, "text": text[:160], "eroare": repr(e)[:200]})
toate = [x for x in rez + reale if "eroare" not in x]
lat.sort()
R.update(stare="gata", test_construit=rez, tip_corect_pe_test=f"{ok_tip}/{len(TEST)}", titluri_reale=reale,
         json_valid=f"{len(toate)}/{len(rez) + len(reale)}",
         referinta_valida=f"{sum(x['referinta_valida'] for x in toate)}/{len(toate)}",
         sursa_valida=f"{sum(x['sursa_valida'] for x in toate)}/{len(toate)}",
         latenta_s={"p50": round(lat[len(lat) // 2], 2), "p95": round(lat[max(int(len(lat) * 0.95) - 1, 0)], 2), "max": round(lat[-1], 2)} if lat else None,
         articole_pe_ora=round(3600 / (sum(lat) / len(lat))) if lat else None,
         erori_care_inverseaza_intelesul=[x for x in rez if x.get("asteptat") == "negatie" and x.get("tip") == "fapt"]
                                         + [x for x in rez if x.get("asteptat") == "fapt" and x.get("tip") == "negatie"],
         nota=("umbră: nicio influență asupra ordinelor; testul construit are etichete știute dinainte și NU înlocuiește lotul "
               "de 200 de perechi; candidatul Qwen din generație rămâne indisponibil până la: JSON ≥ 98%, referință ≥ 95%, tip ≥ 80%"))
rezultat("qwen", R)
log("gata Qwen")
