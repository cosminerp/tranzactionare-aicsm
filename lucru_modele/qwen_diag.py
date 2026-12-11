"""Diagnostic Qwen (mandatul 07 §2.3 / 09 §B3): de ce serverul llama.cpp nu răspunde? Trei cereri, de la simplu la complex,
fiecare cu timpul ei: (a) completare fără gramatică, 8 tokeni; (b) chat fără gramatică; (c) chat cu schemă JSON. Jurnalul
serverului (cu timpii) se copiază în rezultat. Numai local (127.0.0.1); fără acces la bursă."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

from _comun import MODELE, log, rezultat

exe = next((MODELE / "llamacpp").rglob("llama-server.exe"))
gguf = next((MODELE / "qwen").rglob("*.gguf"))
PORT = 8792
logf = MODELE / "qwen_diag_server.log"
R = {"exe": str(exe), "gguf": gguf.name, "cpu_count": os.cpu_count()}
try:
    out = subprocess.run([str(exe), "--version"], capture_output=True, text=True, timeout=60)
    R["versiune"] = (out.stdout + out.stderr)[-600:]
except Exception as e:                                           # noqa: BLE001
    R["versiune"] = repr(e)
srv = subprocess.Popen([str(exe), "-m", str(gguf), "-c", "2048", "-t", "6", "-np", "1", "--host", "127.0.0.1", "--port", str(PORT), "-lv", "4"],
                       stdout=open(logf, "wb"), stderr=subprocess.STDOUT, creationflags=0x08000000 if os.name == "nt" else 0)


def cere(cale, corp, timp):
    t = time.perf_counter()
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{PORT}{cale}", data=json.dumps(corp).encode(), headers={"Content-Type": "application/json"})
        r = json.loads(urllib.request.urlopen(req, timeout=timp).read())
        return {"s": round(time.perf_counter() - t, 1), "raspuns": json.dumps(r, ensure_ascii=False)[:800]}
    except Exception as e:                                       # noqa: BLE001
        return {"s": round(time.perf_counter() - t, 1), "eroare": repr(e)[:300]}


try:
    t0 = time.time()
    while time.time() - t0 < 300:
        try:
            if json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=5).read()).get("status") == "ok":
                break
        except Exception:                                        # noqa: BLE001
            pass
        time.sleep(2)
    R["incarcare_s"] = round(time.time() - t0, 1)
    R["a_completare"] = cere("/completion", {"prompt": "The capital of France is", "n_predict": 8, "temperature": 0}, 300)
    log("a", R["a_completare"])
    R["b_chat"] = cere("/v1/chat/completions", {"messages": [{"role": "user", "content": "Say OK. /no_think"}], "max_tokens": 16, "temperature": 0}, 300)
    log("b", R["b_chat"])
    S = {"type": "object", "properties": {"tip": {"enum": ["fapt", "negatie"]}}, "required": ["tip"]}
    R["c_schema"] = cere("/v1/chat/completions", {"messages": [{"role": "user", "content": "Headline: SEC rejects ETF. Is it fapt or negatie? /no_think"}],
                                                   "max_tokens": 32, "temperature": 0, "response_format": {"type": "json_object", "schema": S}}, 300)
    log("c", R["c_schema"])
finally:
    srv.terminate()
    try:
        srv.wait(20)
    except Exception:                                            # noqa: BLE001
        srv.kill()
time.sleep(1)
txt = logf.read_text(encoding="utf-8", errors="replace").splitlines()
R["jurnal_server"] = [x for x in txt if any(k in x for k in ("eval time", "prompt eval", "system_info", "CPU", "backend", "error", "slot", "AVX"))][-60:]
rezultat("qwen_diag", R)
log("gata diagnostic")
