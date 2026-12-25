"""Scrie amprenta Contului AI (SHA-256 pe regulă, surse și contabilitate) în pariuai/cont_ai/inghetat.py. Rulează: python3 ingheata.py [--continua [amprente livrate] | --de-la-zero]
--continua: registrele începute cu regula de dinainte (sau cu amprentele date) merg mai departe cu regula nouă, iar schimbarea se scrie în registru. Fiecare versiune livrată trebuie să fie în listă, fiindcă se poate sări peste una.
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
elif "--continua" in sys.argv:
    date = [x for x in sys.argv[1:] if re.fullmatch("[0-9a-f]{64}", x)]
    lista += [x for x in date or [vechi] if x and x != nou and x not in lista]
t = f.read_text(encoding="utf-8"); t = re.sub(r'(?m)^AMPRENTA = .*$', f'AMPRENTA = "{nou}"', t); t = re.sub(r'(?ms)^CONTINUA = \(.*?\)$', "CONTINUA = (" + "".join(f'"{x}", ' for x in lista).rstrip(" ") + ")", t)
f.write_text(t, encoding="utf-8", newline="\n")
for x in (f.parent / "__pycache__").glob("inghetat.*.pyc"):      # aceeași mărime și aceeași secundă: Python ar folosi mai departe varianta veche
    x.unlink(missing_ok=True)
print(nou, "continuă:", len(lista))
