"""Lucrarea 3 (mandatul 06 §2 + 07 §2.2): mediul separat pentru Kronos. Placa: Quadro M4000 (Maxwell, sm_52), driver 462.96
(CUDA ≤ 11.2). Alegem PyTorch 2.3.1 construit cu CUDA 11.8 (merge cu driverele 11.x prin compatibilitatea între versiuni minore
și conține cod sm_50, rulabil pe sm_52) — NU cu124, care cere un driver mai nou. Codul Kronos: arhiva GitHub la un commit fixat."""
import io
import json
import urllib.request
import zipfile

from _comun import MODELE, creeaza_mediu, log, manifest_pune, sha256

creeaza_mediu("kronos", [
    ["torch==2.3.1", "--index-url", "https://download.pytorch.org/whl/cu118"],
    ["numpy==1.26.4", "pandas==2.2.3", "einops==0.8.0", "safetensors==0.4.5", "huggingface_hub==0.27.0", "tqdm"],
])
dest = MODELE / "kronos_src"
if not (dest / "model").exists():
    req = urllib.request.Request("https://api.github.com/repos/shiyu-coder/Kronos/commits/master",
                                 headers={"User-Agent": "AITrading-ElectricWallTAI", "Accept": "application/vnd.github+json"})
    sha = json.loads(urllib.request.urlopen(req, timeout=60).read())["sha"]
    log("Kronos commit", sha)
    data = urllib.request.urlopen(f"https://codeload.github.com/shiyu-coder/Kronos/zip/{sha}", timeout=300).read()
    z = zipfile.ZipFile(io.BytesIO(data))
    tmp = MODELE / "_kronos_tmp"
    z.extractall(tmp)
    inner = next(tmp.iterdir())
    inner.rename(dest)
    tmp.rmdir()
    manifest_pune("kronos_cod", {"depozit": "github.com/shiyu-coder/Kronos", "commit": sha, "licenta": "MIT (de verificat în LICENSE)",
                                 "sha256_arhiva": __import__("hashlib").sha256(data).hexdigest()})
log("mediul Kronos e gata")
