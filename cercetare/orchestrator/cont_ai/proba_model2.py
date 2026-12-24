"""Proba modelului 2 pe calculatorul pe care va lucra: ponderile pentru 24.12.2026, socotite din istoricul copiat și modelul livrat, față de reperul autorului (reper_model2.json). Nu scrie nimic și nu cere nimic de pe rețea.
Rulează din rădăcina aplicației: python cercetare/orchestrator/cont_ai/proba_model2.py [date/cont_ai/model2]"""
import json
import sys
import tempfile
import time
from pathlib import Path

A = Path(__file__).resolve().parent; R = A.parents[2]; sys.path.insert(0, str(R))
from pariuai.cont_ai import m2  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")                 # și când ieșirea e trimisă într-un fișier pe Windows

t = time.time(); dosar = Path(sys.argv[1] if len(sys.argv) > 1 else R / "date" / "cont_ai" / "model2"); e = json.loads((A / "reper_model2.json").read_text(encoding="utf-8")); zi = m2.numar(e["zi"]) + 1
D = m2.panouri(m2.istoricul(dosar), Path(tempfile.mkdtemp()) / "gol.db", zi); q = m2.pregateste(D, zi); m = m2.S.citeste_model(str(m2.PARAMETRI)); w, st = m2.S.calculeaza({"spread": D["spread"]}, m2.ziua(zi - 1), None, m, q=q)
d = {s: abs(w.get(s, 0.0) - e["ponderi"].get(s, 0.0)) for s in set(w) | set(e["ponderi"])}; bun = max(d.values()) < .002 and sum(d.values()) < .05
print(f"{len(w)} de piețe față de {len(e['ponderi'])}; diferența cea mai mare {max(d.values()):.5f}, suma diferențelor {sum(d.values()):.4f}; {time.time() - t:.0f} s"); print("PROBA MODELULUI 2: BUNĂ" if bun else "PROBA MODELULUI 2: DIFERITĂ, modelul nu se pune în cont"); sys.exit(0 if bun else 1)
