"""Cititorii colectorului. Unul nou = un fișier nou aici (numele lui fără „_” în față) și un test; nimic altceva de schimbat.

Un cititor are `id`, `nume`, `fel`, `ritm_s`, `gazde` și `citeste(net, acum) -> (evenimente, cifre)`. Merge în două feluri: o clasă `Cititor` (cea mai simplă cale: derivată din `Citit` de mai jos, ține
minte ce vrea între două citiri) sau aceleași nume puse direct în modul. Poate arunca orice eroare: ceilalți nu simt nimic. Toți sunt chemați pe rând, de un singur fir: o citire trebuie să țină
câteva secunde cel mult; o tură lungă se face în felii (`self.continua = 5`: mai cheamă-mă peste 5 secunde).

    class Cititor(Citit):
        id, nume, fel = "exemplu", "Exemplu", "sentiment"      # id: scurt, fără spații, nu se mai schimbă; nume: pentru om
        ritm_s = 300                                           # la câte secunde
        gazde = {"api.exemplu.com": 1.0}                       # gazda -> pauza minimă în secunde între două cereri; numai aici are voie
        serii = {"exemplu_scor": 300}                          # seria -> la câte secunde se păstrează (0 = la fiecare schimbare, 1 = cifre cu dată)
        usor = True                                            # merge și în ferestrele P+V, la jumătate de ritm (o cerere mică); implicit False

        def citeste(self, net, acum):
            d = net.json("https://api.exemplu.com/scor")
            self.text = "scorul e 12"                          # ultimul lucru aflat, o propoziție pentru ecran
            return [ev("sentiment", "Scorul a sărit la 12", ["BTC"], sens=1, tarie=2, t_produs=d["t"], cheie=d["t"])], [("exemplu_scor", "TOATE", d["t"], d["scor"])]

Ce ține un cititor în `self.tine` (dicționar mic, JSON) se păstrează și peste reporniri. `self.comun` e un dicționar comun tuturor (`contracte`: monedele cu contract pe Kraken; `preturi`: moneda ->
prețul de acum pe Kraken Futures). Un modul poate avea și mai mulți cititori: `CITITORI = [UnaClasa, AltaClasa]`. Forma pe larg, seriile și felurile: `../CONTRACT.md`."""
from __future__ import annotations

import importlib
import pkgutil

from ..unelte import curata, nr

# felul unui eveniment -> (la singular, la plural, feminin?), pentru propoziții ca „două anunțuri și un volum de 5 ori mai mare”
FELURI = {"anunț": ("anunț de bursă", "anunțuri de bursă", False), "știre": ("știre", "știri", True), "preț": ("mișcare mare de preț", "mișcări mari de preț", True), "volum": ("volum neobișnuit", "volume neobișnuite", False),
          "poziții": ("schimbare mare de poziții", "schimbări mari de poziții", True), "finanțare": ("finanțare ieșită din comun", "finanțări ieșite din comun", True), "primă": ("primă ieșită din comun", "prime ieșite din comun", True),
          "contract": ("contract schimbat la bursă", "contracte schimbate la bursă", False), "lichidare": ("lichidare mare", "lichidări mari", True), "blockchain": ("mutare mare pe blockchain", "mutări mari pe blockchain", True),
          "maestru": ("tranzacție a unui maestru", "tranzacții ale maeștrilor", True), "predicție": ("salt pe o piață de predicții", "salturi pe piețele de predicții", False), "calendar": ("punct din calendar", "puncte din calendar", False),
          "sentiment": ("semn despre starea oamenilor", "semne despre starea oamenilor", False), "fonduri": ("mișcare a fondurilor", "mișcări ale fondurilor", True), "stabile": ("mișcare a monedelor stabile", "mișcări ale monedelor stabile", True),
          "vogă": ("monedă în vogă", "apariții în vogă", True), "opțiuni": ("semn din opțiuni", "semne din opțiuni", False)}


def ev(fel, titlu, piete=(), sens=None, tarie=None, t_produs=None, cheie=None, t_aflat=None, **date) -> dict:
    """Un eveniment. `titlu`: o propoziție pentru om. `piete`: monede fără „PF_”. `sens`: −1…1 sau None. `tarie`: 0–5. `cheie`: ce îl face unic în sursa lui (același lucru citit din nou nu intră de
    două ori). `date`: cifrele; `pe_scurt` = cum se spune într-o înșirare („un volum de 5 ori mai mare”)."""
    s, t = nr(sens), nr(tarie)
    return {"fel": str(fel), "titlu": curata(titlu, 300), "piete": list(dict.fromkeys(str(p) for p in piete)), "sens": None if s is None else round(max(-1.0, min(1.0, s)), 3),
            "tarie": None if t is None else round(max(0.0, min(5.0, t)), 2), "t_produs": None if nr(t_produs) is None else round(float(t_produs), 3), "t_aflat": t_aflat,
            "cheie": f"{fel}|{titlu}|{t_produs}" if cheie is None else f"{fel}|{cheie}", "date": date}


class Asteapta(Exception):
    """Nu e o greșeală: îmi lipsește ceva ce aduce alt cititor (de exemplu lista contractelor); întreabă-mă din nou peste `secunde`."""
    def __init__(self, secunde: float = 10, ce: str = ""):
        super().__init__(ce or "aștept alt cititor")
        self.secunde = float(secunde)


class Citit:
    """Baza comună a cititorilor."""
    id, nume, fel = "?", "?", "piață"
    ritm_s = 60
    oprit = ""                                               # motivul pentru care nu se folosește: rămâne în depozit, dar nu e chemat și nu apare între surse
    faza = None                                              # câte secunde după fiecare multiplu al ritmului (cifrele Binance ies la minutele 0, 5, 10…); None = nu contează
    gazde: dict = {}
    serii: dict = {}
    usor = False

    def __init__(self):
        self.tine, self.comun, self.text = {}, {}, ""
        self.date = None                                     # dosarul `date` al aplicației (numai citire), pus de proces
        self.istoric = lambda serie, piata, de_la: []        # [(t_aflat, t_produs, valoare)] din baza colectorului, pus de proces: ca să nu înceapă de la zero după o repornire
        self.continua = None                                 # „mai am de citit în tura asta; cheamă-mă din nou peste atâtea secunde”: o tură lungă se citește în felii, ca să nu îi țină în loc pe ceilalți

    def porneste(self):
        """Chemat o dată, după ce `tine`, `comun`, `date` și `istoric` sunt puse."""

    def citeste(self, net, acum):
        return [], []


class DinModul(Citit):
    """Un modul care are numele puse direct în el (`id`, `nume`, `ritm_s`, `gazde`, `citeste`)."""
    def __init__(self, m):
        super().__init__()
        if not callable(getattr(m, "citeste", None)):
            raise ValueError("nici clasa Cititor, nici funcția citeste(net, acum)")
        for k in ("id", "nume", "fel", "ritm_s", "oprit", "faza", "gazde", "serii", "usor"):
            if hasattr(m, k):
                setattr(self, k, getattr(m, k))
        self._m = m

    def citeste(self, net, acum):
        r = self._m.citeste(net, acum)
        self.text = getattr(self._m, "text", "") or self.text
        return r


def din_modul(m) -> list:
    """Cititorii unui modul, în oricare din cele trei forme: `CITITORI = [...]`, clasa `Cititor`, sau numele puse direct în modul."""
    o = [c() if isinstance(c, type) else DinModul(c) for c in getattr(m, "CITITORI", None) or ([m.Cititor] if hasattr(m, "Cititor") else [m])]
    for c in o:
        if not isinstance(c.gazde, dict):                    # numai numele gazdelor: o secundă între cereri
            c.gazde = {g: 1.0 for g in c.gazde}
    return o


def incarca(pachet=__name__, opriti: list | None = None) -> tuple[list, list]:
    """(cititorii găsiți, [(numele modulului, eroarea)] pentru cei care nu se pot încărca). Cei cu `oprit` nu intră; dacă se dă o listă `opriti`, se strâng acolo."""
    P, bune, rele, vazute = importlib.import_module(pachet), [], [], set()
    for x in sorted(pkgutil.iter_modules(P.__path__), key=lambda x: x.name):
        if x.name.startswith("_"):
            continue
        try:
            m = importlib.import_module(f"{pachet}.{x.name}")
            for o in din_modul(m):
                if o.id in vazute or o.id == "?" or not callable(o.citeste):
                    raise ValueError(f"id lipsă sau folosit de două ori: {o.id}")
                vazute.add(o.id)
                if not o.oprit:
                    bune.append(o)
                elif opriti is not None:
                    opriti.append(o)
        except Exception as e:  # noqa: BLE001 — un cititor stricat nu îi oprește pe ceilalți
            rele.append((x.name, f"{type(e).__name__}: {str(e)[:200]}"))
    return bune, rele
