"""Scrie amprenta Contului AI (SHA-256 pe regulă, surse și contabilitate). Rulează: python3 ingheata.py [--continua]
--continua: registrele începute cu amprenta de dinainte merg mai departe cu regula nouă, iar schimbarea se scrie în registru; fără el, un registru vechi e refuzat."""
import json
import sys
from pathlib import Path

R = Path(__file__).resolve().parents[3]; sys.path.insert(0, str(R))
from pariuai import cont_ai as M  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

f = M.DOSAR / "amprenta.json"; vechi = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}; nou = M.amprenta(); lista = vechi.get("continua", [])
if vechi and vechi["sha256"] != nou:
    lista = lista + [vechi["sha256"]] if "--continua" in sys.argv else []
f.write_text(json.dumps({"versiune": M.VERSIUNE, "fisiere": list(M.INGHETATE), "sha256": nou, "continua": lista}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n"); print(nou, "continuă:", len(lista))
