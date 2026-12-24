"""Scrie amprenta Contului AI (SHA-256 pe regulă, surse și contabilitate) în pariuai/cont_ai/inghetat.py. Rulează: python3 ingheata.py [--continua | --de-la-zero]
--continua: regula de dinainte a fost livrată; registrele începute cu ea merg mai departe cu regula nouă, iar schimbarea se scrie în registru.
Fără nimic: se schimbă numai amprenta (în timpul lucrului, până la livrare); regulile de dinainte trecute deja în CONTINUA rămân.
--de-la-zero: niciun registru vechi nu mai merge mai departe."""
import re
import sys
from pathlib import Path

R = Path(__file__).resolve().parents[3]; sys.path.insert(0, str(R))
from pariuai import cont_ai as M  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

f = M.DOSAR / "inghetat.py"; vechi, lista, nou = M.inghetat.AMPRENTA, list(M.inghetat.CONTINUA), M.amprenta()
if "--de-la-zero" in sys.argv:
    lista = []
elif "--continua" in sys.argv and vechi and vechi != nou and vechi not in lista:
    lista.append(vechi)
t = f.read_text(encoding="utf-8"); t = re.sub(r'(?m)^AMPRENTA = .*$', f'AMPRENTA = "{nou}"', t); t = re.sub(r'(?ms)^CONTINUA = \(.*?\)$', "CONTINUA = (" + "".join(f'"{x}", ' for x in lista).rstrip(" ") + ")", t)
f.write_text(t, encoding="utf-8", newline="\n"); print(nou, "continuă:", len(lista))
