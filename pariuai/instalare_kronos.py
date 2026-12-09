"""Descarcă modelul open-source Kronos (codul de pe GitHub; greutățile se descarcă automat la prima folosire)."""
import io
import shutil
import subprocess
import sys
import urllib.request
import zipfile

from .config import ROOT

DEST = ROOT / "kronos"
URLS = ["https://github.com/shiyu-coder/Kronos/archive/refs/heads/master.zip",
        "https://github.com/shiyu-coder/Kronos/archive/refs/heads/main.zip"]


def pip(*args):
    subprocess.check_call([sys.executable, "-m", "pip", "install", *args])


def main():
    print("1/3 Descarc codul Kronos de pe GitHub...")
    data = None
    for u in URLS:
        try:
            data = urllib.request.urlopen(u, timeout=120).read()
            break
        except Exception:
            continue
    if not data:
        print("Nu am putut descărca Kronos. Verifică internetul și încearcă din nou.")
        return
    tmp = ROOT / "_kronos_tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    zipfile.ZipFile(io.BytesIO(data)).extractall(tmp)
    inner = next(tmp.iterdir())
    shutil.rmtree(DEST, ignore_errors=True)
    shutil.move(str(inner), str(DEST))
    shutil.rmtree(tmp, ignore_errors=True)

    print("2/3 Instalez PyTorch (pe placa video NVIDIA dacă există, altfel pe procesor)...")
    has_nvidia = shutil.which("nvidia-smi") is not None
    if has_nvidia:
        pip("torch", "--index-url", "https://download.pytorch.org/whl/cu124")
    else:
        pip("torch", "--index-url", "https://download.pytorch.org/whl/cpu")
    print("3/3 Instalez restul componentelor Kronos...")
    pip("einops", "huggingface_hub", "safetensors", "tqdm")
    print("\nGata. Repornește Pariu AI: vocea Kronos va apărea ca „activ” în panoul Creierul AI.")
    print("La prima folosire, modelul (Kronos-small) se descarcă automat de pe Hugging Face.")


if __name__ == "__main__":
    main()
