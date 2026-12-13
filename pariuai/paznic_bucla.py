"""Paznicul buclei (13.12.2026): dacă bucla principală a motorului nu mai trece de PRAG_S secunde, scrie stivele TUTUROR
firelor într-un fișier text (fără baza de date: dacă baza e blocată, măsura tot ajunge pe disc). Numai măsură: nu oprește,
nu repornește și nu schimbă nimic din tranzacționare.

Motivul: 12.12, după 18:52, bucla s-a oprit la câteva minute după fiecare pornire (fără bare noi, fără jurnal din buclă),
în timp ce firele de fundal și pagina mergeau. Fără stive, locul exact nu se putea vedea."""
import sys
import threading
import time
import traceback
from pathlib import Path

PRAG_S = 180.0          # o bară completă durează sub 2 min; 3 min fără o trecere = blocaj
PAUZA_DUMP_S = 1800.0   # cel mult o scriere la 30 min (cât timp blocajul continuă)
VERIFICARE_S = 20.0


def stive() -> str:
    nume = {t.ident: t.name for t in threading.enumerate()}
    out = []
    for tid, fr in sys._current_frames().items():
        out.append(f"--- fir {nume.get(tid, '?')} ({tid}) ---")
        out.append("".join(traceback.format_stack(fr)))
    return "\n".join(out)


class Paznic:
    def __init__(self, fisier: Path, ceas=time.time, prag_s: float = PRAG_S, jurnal=None):
        self.fisier = Path(fisier)
        self.ceas = ceas
        self.prag_s = float(prag_s)
        self.jurnal = jurnal          # funcție (mesaj) -> None, apelată în fir separat; poate lipsi
        self.puls = ceas()
        self.ultim_dump = float("-inf")
        self.dumpuri = 0
        self._stop = threading.Event()

    def bate(self):
        self.puls = self.ceas()

    def verifica(self) -> bool:
        """Întoarce True dacă a scris stivele acum."""
        acum = self.ceas()
        blocat = acum - self.puls
        if blocat < self.prag_s or acum - self.ultim_dump < PAUZA_DUMP_S:
            return False
        self.ultim_dump = acum
        self.dumpuri += 1
        text = (f"===== {time.strftime('%Y-%m-%d %H:%M:%S')} bucla fără trecere de {blocat:.0f} s =====\n"
                + stive() + "\n")
        try:
            self.fisier.parent.mkdir(parents=True, exist_ok=True)
            with open(self.fisier, "a", encoding="utf-8") as f:
                f.write(text)
        except Exception:  # noqa: BLE001 — măsura nu are voie să strice nimic
            pass
        if self.jurnal is not None:
            msg = f"Bucla motorului nu a mai trecut de {blocat:.0f} s; stivele firelor sunt în {self.fisier.name}"
            threading.Thread(target=self._jurnal_sigur, args=(msg,), daemon=True).start()
        return True

    def _jurnal_sigur(self, msg):
        try:
            self.jurnal(msg)
        except Exception:  # noqa: BLE001
            pass

    def porneste(self):
        def lucru():
            while not self._stop.wait(VERIFICARE_S):
                try:
                    self.verifica()
                except Exception:  # noqa: BLE001
                    pass
        threading.Thread(target=lucru, name="paznic-bucla", daemon=True).start()
        return self

    def opreste(self):
        self._stop.set()
