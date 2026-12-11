"""Diagnostic Qwen 2: llama-server.exe a dispărut din dosar după prima rulare (posibil carantina antivirusului). Probă cu
llama-completion.exe / llama.exe: o completare scurtă fără gramatică și una cu schemă JSON, cu timpii, plus ajutorul binarelor."""
import json
import subprocess
import time

from _comun import MODELE, log, rezultat

lc = MODELE / "llamacpp"
gguf = next((MODELE / "qwen").rglob("*.gguf"))
R = {"exe_prezente": sorted(p.name for p in lc.glob("*.exe")), "server_lipseste": not (lc / "llama-server.exe").exists()}


def ruleaza(args, timp=600):
    t = time.perf_counter()
    try:
        o = subprocess.run(args, capture_output=True, text=True, timeout=timp, encoding="utf-8", errors="replace", creationflags=0x08000000)
        return {"s": round(time.perf_counter() - t, 1), "cod": o.returncode, "out": o.stdout[-700:], "err": o.stderr[-1500:]}
    except Exception as e:                                       # noqa: BLE001
        return {"s": round(time.perf_counter() - t, 1), "eroare": repr(e)[:300]}


R["llama_help"] = ruleaza([str(lc / "llama.exe"), "--help"], 60)
comp = lc / "llama-completion.exe"
R["a_simplu"] = ruleaza([str(comp), "-m", str(gguf), "-p", "The capital of France is", "-n", "8", "-t", "6", "--temp", "0", "-no-cnv"], 600)
log("a", R["a_simplu"].get("s"), R["a_simplu"].get("cod"))
S = json.dumps({"type": "object", "properties": {"tip": {"enum": ["fapt", "negatie"]}}, "required": ["tip"]})
R["b_schema"] = ruleaza([str(comp), "-m", str(gguf), "-p", "Headline: SEC rejects ETF. Answer as JSON, is it fapt or negatie?\n", "-n", "24", "-t", "6",
                         "--temp", "0", "-no-cnv", "--json-schema", S], 600)
log("b", R["b_schema"].get("s"), R["b_schema"].get("cod"))
rezultat("qwen_diag2", R)
log("gata")
