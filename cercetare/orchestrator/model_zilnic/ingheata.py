"""Scrie amprenta SHA-256 a modelului și a regulii. Se rulează o singură dată, înainte de prima zi; după aceea orice schimbare cere bază nouă."""
import json, sys
from pathlib import Path
R = Path(__file__).resolve().parents[3]; sys.path.insert(0, str(R))
from pariuai import model_zilnic as M  # noqa: E402
(M.DOSAR / "amprenta.json").write_text(json.dumps({"versiune": M.VERSIUNE, "fisiere": M.INGHETATE, "sha256": M.amprenta()}, indent=1) + "\n", encoding="utf-8", newline="\n"); print(M.amprenta())
