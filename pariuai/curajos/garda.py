"""Un proces blocat trebuie să se vadă, nu să tacă (pe 25.12.2026 contul a stat o oră blocat la pornire, fără niciun rând scris).

`Garda` stă în procesul contului: scrie pașii pornirii, iar dacă pornirea trece de 60 de secunde sau, mai târziu, bucla nu mai dă semn atât, scrie în `proces.log` unde a rămas fiecare fir, și iar la fiecare
minut. O face Python din C (`faulthandler`), deci merge și când totul așteaptă după un lacăt. Paznicul din motor (`__init__.py`) se uită la `proces.viu` și repornește un proces care tace cinci minute.
`cu_termen`: o citire care ar putea aștepta oricât (numele unui server, un răspuns care curge picătură cu picătură) primește un termen."""
from __future__ import annotations

import faulthandler
import sys
import threading
import time
from pathlib import Path

LIMITA_S = 60.0
SEMN = "proces.viu"


class Garda:
    def __init__(self, dosar=None, limita_s=LIMITA_S):
        self.viu, self.limita = Path(dosar) / SEMN if dosar else None, limita_s
        self.t0, self.merge, self.t_semn = time.monotonic(), False, 0.0
        self._armeaza()

    def _armeaza(self):
        self.t_semn = time.monotonic()
        try:
            faulthandler.dump_traceback_later(self.limita, repeat=True, file=sys.stderr)
        except (RuntimeError, AttributeError, ValueError, OSError):
            pass                                             # fără ieșire de scris: rămâne paznicul

    def pas(self, text):
        """Un pas al pornirii: dacă se oprește, ultimul rând spune după ce."""
        print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} pornire +{time.monotonic() - self.t0:.1f} s: {text}", flush=True)

    def semn(self):
        """Din bucla vie, la câteva secunde. Primul semn încheie pornirea."""
        if self.viu is not None:
            try:
                self.viu.write_text(str(int(time.time())), encoding="utf-8")
            except OSError:
                pass
        if not self.merge:
            self.merge = True
            self.pas("bucla merge")
        elif time.monotonic() - self.t_semn < self.limita / 6:
            return
        self._armeaza()

    def gata(self):
        faulthandler.cancel_dump_traceback_later()


def cu_termen(f, secunde: float):
    """Rezultatul lui f(), așteptat cel mult atâtea secunde; apoi TimeoutError, iar firul rămas se uită."""
    r: list = []

    def lucru():
        try:
            r.append((True, f()))
        except BaseException as e:  # noqa: BLE001 — se aruncă în firul care așteaptă
            r.append((False, e))
    x = threading.Thread(target=lucru, name="cu-termen", daemon=True)
    x.start()
    x.join(secunde)
    if not r:
        raise TimeoutError(f"fără răspuns în {secunde:g} s")
    if not r[0][0]:
        raise r[0][1]
    return r[0][1]
