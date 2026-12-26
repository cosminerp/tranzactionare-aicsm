"""Un proces blocat trebuie să se vadă, nu să tacă (pe 25.12.2026 contul a stat o oră blocat la pornire, fără niciun rând scris).

`Garda` stă în procesul contului: scrie pașii pornirii, iar dacă un pas trece de 60 de secunde sau, mai târziu, bucla nu mai dă semn atât, scrie în `proces.log` unde a rămas fiecare fir, și iar la fiecare
minut. O face Python din C (`faulthandler`), deci merge și când totul așteaptă după un lacăt. Fiecare pas al pornirii și, apoi, bucla dau semn în `proces.viu`; paznicul din motor (`__init__.py`) repornește
un proces care tace cinci minute, dar numai de două ori la rând: poate doar merge foarte încet.
`cu_termen`: o citire care ar putea aștepta oricât (numele unui server, un răspuns care curge picătură cu picătură) primește un termen."""
from __future__ import annotations

import faulthandler
import sys
import threading
import time
from pathlib import Path

LIMITA_S = 60.0
SEMN = "proces.viu"                                          # „pornire: <ultimul pas>” cât pornește, apoi ora, de la buclă


class Garda:
    def __init__(self, dosar=None, limita_s=LIMITA_S):
        self.viu, self.limita = Path(dosar) / SEMN if dosar else None, limita_s
        self.t0, self.merge, self.t_semn = time.monotonic(), False, 0.0
        self._semnul, self._nou = "", threading.Event()
        self._armeaza()

    def _armeaza(self):
        self.t_semn = time.monotonic()
        try:
            faulthandler.dump_traceback_later(self.limita, repeat=True, file=sys.stderr)
        except (RuntimeError, AttributeError, ValueError, OSError):
            pass                                             # fără ieșire de scris: rămâne paznicul

    def _da_semn(self, text):
        if self.viu is not None:
            try:
                self.viu.write_text(text, encoding="utf-8")
            except OSError:
                pass

    def _scrie(self, text):
        print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} pornire +{time.monotonic() - self.t0:.1f} s: {text}", flush=True)

    def pas(self, text):
        """Un pas al pornirii: dacă se oprește, ultimul rând spune după ce. E și semn de viață, iar limita de 60 de secunde se ia de la capăt."""
        self._scrie(text)
        self._da_semn(f"pornire: {text}")
        self._armeaza()

    def semn(self):
        """Din bucla vie, la câteva secunde. Primul semn încheie pornirea. Fișierul îl scrie un fir al lui: nici discul ocupat nu ține bucla în loc, nici un registru blocat nu pare o buclă blocată."""
        self._semnul = str(int(time.time()))
        self._nou.set()
        if not self.merge:
            self.merge = True
            self._scrie("bucla merge")
            threading.Thread(target=self._semnele, name="curajos-semn", daemon=True).start()
        elif time.monotonic() - self.t_semn < self.limita / 6:
            return
        self._armeaza()

    def _semnele(self):
        while True:
            self._nou.wait()
            self._nou.clear()
            self._da_semn(self._semnul)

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
