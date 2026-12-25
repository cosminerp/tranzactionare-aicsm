"""Paza „fără LONG”: piețele pe care plasa mare nu pune acum ordine LONG. Lista vine de la Oracol (`oracol.citire.fara_long`): patru ore după ce Binance anunță că scoate moneda de la tranzacționare.
Nu închide nimic și nu oprește ordinele SHORT: o poziție LONG deschisă deja iese după regula ei. Se aplică peste tot unde se joacă plasa (contul, varianta prudentă, umbrele Bătrânului și ale creierelor), ca
ele să se poată compara; cele șase brațe din care se învață rămân neatinse. Baza Oracolului se citește dintr-un fir separat, la 20 de secunde."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

PAS_MS = 20000


class FaraLong:
    def __init__(self, P):
        self.P = P
        self.piete: set = set()                              # aceeași mulțime la toate motoarele
        self.lista: dict = {}                                # moneda -> {"pana_la", "de_ce", "de_la"}, ultima citită
        self.acum: dict = {}                                 # piața -> ce scrie în listă despre moneda ei
        self._monede: dict = {}
        self._t, self._lucru = None, None
        self.fir = ThreadPoolExecutor(1, thread_name_prefix="curajos-paza")

    def _citeste(self, t):
        """În firul separat."""
        try:
            from ..oracol import citire
            self.lista = citire.fara_long(t / 1000, self.P.date / "oracol")
        except Exception as e:  # noqa: BLE001 — ajunge în buclă ca orice altă eroare; rămâne lista dinainte, cât mai ține
            self.P.flux.coada.put(("E", f"paza fără LONG: {type(e).__name__}: {e}"[:250]))

    def _moneda(self, pf) -> str:
        if pf not in self._monede:
            from ..oracol.unelte import moneda
            self._monede[pf] = moneda(pf)
        return self._monede[pf]

    def secunda(self, t):
        if (self._t is None or t - self._t >= PAS_MS) and (self._lucru is None or self._lucru.done()):
            self._t, self._lucru = t, self.fir.submit(self._citeste, t)
        vii = {m: x for m, x in self.lista.items() if t < 1000 * x["pana_la"]}
        nou = {pf: vii[self._moneda(pf)] for pf in self.P.piete if self._moneda(pf) in vii} if vii else {}
        if nou.keys() != self.acum.keys():
            for pf in nou.keys() - self.acum.keys():
                self.P.eveniment(t, "paza", f"{pf}: plasa nu mai pune ordine LONG o vreme. {nou[pf]['de_ce']}")
            for pf in self.acum.keys() - nou.keys():
                self.P.eveniment(t, "paza", f"{pf}: plasa poate pune din nou ordine LONG")
            self.piete.clear()
            self.piete.update(nou)
        self.acum = nou

    def ecran(self) -> list:
        return [{"piata": pf, "pana_la": int(x["pana_la"]), "de_ce": x["de_ce"]} for pf, x in sorted(self.acum.items())]

    def inchide(self):
        self.fir.shutdown(wait=False, cancel_futures=True)
