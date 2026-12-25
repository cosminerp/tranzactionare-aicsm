"""Cititorii Oracolului: fiecare fișier de aici, `<nume>.py`, cu o clasă `Cititor` care moștenește clasa de mai jos, e o sursă de semnale (anunțuri, știri, momente). Interfața pe scurt: ../README.md."""
from __future__ import annotations

import importlib
import pkgutil

from ..convingere import Oportunitate, din_siguranta


class Cititor:
    """Baza comună. Gazda îl construiește cu `Cititor(piete, dosar, config)` și îl cheamă din firul contului: aici numai se predă ce e deja citit. Citirea din rețea se face în altă parte (un fir sau un
    program separat), care lasă rezultatul într-un fișier din `dosar` sau într-o coadă."""
    id, nume = "?", "?"

    def __init__(self, piete: dict, dosar, config: dict):
        self.piete, self.dosar, self.config = piete, dosar, config      # piete: {„PF_…USD”: PiataVie}, numai de citit
        self.la_bursa = config.get("la_bursa", {})           # toate contractele Kraken, la zi din oră în oră: {„PF_…USD”: {volum_usd (24 h), finantare_ora, spread_pb}}
        self.cerute: dict = {}                               # ce piețe am cerut: {„PF_…USD”: (de la, până la)}, în ms
        self.citite, self.ultima_la = 0, 0                              # câte noutăți a citit de la pornire și secunda ultimei; se văd la „Surse”

    def la_secunda(self, t_ms: int):
        """O dată pe secundă; întoarce o listă (poate fi goală) de semnale făcute cu `self.semnal(...)`."""
        return ()

    def la_eveniment(self, t_ms: int, pf: str, fel: str):
        """Numai dacă îl suprascrii: la fiecare schimbare a pieței `pf` („carte”, „tranzactie”, „binance”, „marcaj”). Trebuie să fie foarte scurt."""
        return ()

    def vreau(self, pf: str, de_la_ms: int, pana_la_ms: int):
        """„Vreau piața asta între orele acestea.” Dacă nu e deja în `piete`, gazda o adaugă fără repornire, cu un minut înainte, și o ține cel puțin până la capăt; dacă încă nu e la bursă, o caută din minut
        în minut. Când e gata, `self.piete[pf].date_bune` e True."""
        self.cerute[pf] = (int(de_la_ms), int(pana_la_ms))

    def opreste(self):
        """La oprirea contului: aici se închid firele proprii."""

    def rezultat(self, op, rez: dict):
        """După închidere: rez = {net_usd, net_pb, usd, durata_s, motiv, …}."""

    def stare(self) -> dict:
        return {}

    def reia(self, d: dict):
        pass

    def semnal(self, fel: str, piata: str, sens: int, t_ms: int, siguranta_pct: float, castig_pb: float, pierdere_pb: float, orizont_s: float, de_ce: str, **k) -> Oportunitate:
        """`fel`: ce soi de semnal e (se verifică separat). `siguranta_pct`: din 100 de semnale ca ăsta, câte ies pe plus după costuri. `castig_pb`, `pierdere_pb`: cât aduce când iese, cât pierde când
        nu, net, în sutimi de procent din preț; tot ele sunt ținta și stopul, dacă nu dai altele. `t_ms`: ora la care se știa. În `k`: stop_pb, tinta_pb, valabil_ms, intrare, pret_max, usd_max și,
        dacă felul a fost studiat pe trecut, n_dovezi (câte tranzacții) și t_sursa."""
        mu, sd = din_siguranta(siguranta_pct / 100, castig_pb, pierdere_pb)
        return Oportunitate("oracol", piata, 1 if sens > 0 else -1, t_ms, mu, sd, orizont_s, **{"stop_pb": pierdere_pb, "tinta_pb": castig_pb, "valabil_ms": 3000, "de_ce": de_ce, **k}, fel=f"{self.id}.{fel}")


def gaseste(eroare) -> list:
    """Clasele din fișierele pachetului; un fișier stricat se notează și nu îi oprește pe ceilalți."""
    o = []
    for m in sorted(x.name for x in pkgutil.iter_modules(__path__)):
        try:
            o.append(importlib.import_module(f"{__name__}.{m}").Cititor)
        except Exception as e:  # noqa: BLE001
            eroare(f"cititorul {m}", e)
    return o
