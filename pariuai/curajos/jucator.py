"""Interfața dintre gazdă (`proces.py`) și jucători. Un jucător numai citește piețele și cere; ordinele, banii, marja și limitele sunt ale gazdei.

Un jucător stă în modulul lui din `pariuai/curajos/` (de exemplu `directie.py`) ca o clasă numită `Jucator` (sau `JUCATOR = ClasaMea`). Gazda îl construiește cu
`Jucator(piete, dosar, config)`, îi dă apoi `self.gazda` și îl cheamă dintr-un singur fir. Cere în două feluri:
  * `convingere.Oportunitate`: o tranzacție cu cap și coadă. Gazda îi socotește mărimea și levierul (`convingere.hotaraste`), o deschide, urmărește stopul, ținta și orizontul, o închide
    și îi spune jucătorului rezultatul (`rezultat`);
  * `Tinta`: poziția pe care jucătorul vrea s-o aibă pe o piață (pentru portofolii, de exemplu direcția). Gazda cumpără sau vinde diferența și o ține până la ținta următoare.
Un jucător care aruncă erori nu oprește nimic; după 20 într-o oră e oprit până la repornirea procesului."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Tinta:
    """Poziția dorită de un jucător pe o piață, în USD cu semn (+ LONG, − SHORT, 0 = închide). Suma se traduce în cantitate o singură dată, la prețul din clipa în care e primită: după ce s-a atins,
    poziția nu se mai ajustează la fiecare mișcare de preț, ci numai la ținta următoare."""
    jucator: str
    piata: str
    usd: float
    t_ms: int = 0
    intrare: str = "imediat"             # „imediat” (merge pe registru, 5 pb) sau „asteptare” (la cel mai bun preț de partea noastră, 2 pb; se mută după piață)
    valabil_ms: int = 600_000            # în așteptare: cât încercăm; ce a rămas neumplut după atât se ia imediat dacă `insista`, altfel se lasă
    insista: bool = True
    pret_max: float | None = None        # nu cumpăra peste / nu vinde sub prețul acesta
    prag_usd: float = 10.0               # diferențele mai mici (sau sub 2% din țintă) nu merită un ordin
    siguranta_pct: float | None = None   # se scriu la poziție, pentru ecran și pentru verificarea siguranței
    risc_pct: float | None = None
    levier: float | None = None
    stop_pb: float | None = None         # față de prețul mediu de intrare; la atingere gazda închide imediat
    orizont_s: int | None = None
    de_ce: str = ""


class Jucator:
    """Baza comună; suprascrie ce ai nevoie. Timpul e în milisecunde UTC (ora bursei Kraken), sumele în USD."""
    id, nume = "?", "?"

    def __init__(self, piete: dict, dosar, config: dict):
        self.piete, self.dosar, self.config = piete, dosar, config
        self.gazda = None                # pusă de gazdă după construcție: gazda.cont (citire), gazda.indrazneala, gazda.ceas_ms()

    # ---------- date care vin ----------
    def la_eveniment(self, t_ms: int, pf: str, fel: str):
        """fel: „carte” (s-a schimbat cel mai bun preț), „tranzactie”, „binance”, „marcaj” (o dată pe secundă). Întoarce o listă (poate fi goală) de Oportunitate / Tinta."""
        return ()

    def la_secunda(self, t_ms: int):
        return ()

    def la_minut(self, t_ms: int):
        return ()

    def cerere(self) -> dict | None:
        """Pentru jucătorii care țin mult: ce ar vrea la mărimea lui, pentru `convingere.imparte`: {jucator, brut_usd, castig_zi_usd, marja_usd, pierdere_soc_usd}. Gazda îi spune în
        `gazda.loc[id]` câți USD de expunere are voie. None = nu cere loc anume."""
        return None

    PLAFON_NEDOVEDITE = 2.0              # de câte ori valoarea contului pot ține împreună toate felurile de semnale care au un plafon al lor

    def plafon_fel(self, fel: str) -> float | None:
        """De câte ori valoarea contului pot ține la un loc tranzacțiile unui fel de semnal (`Oportunitate.fel`); None = fel dovedit, regula obișnuită."""
        return None

    def date_schimbate(self, t_ms: int, pf: str, bune: bool):
        """Datele pieței au devenit bune sau nu mai sunt (legătură ruptă, registru care se reface); cât nu sunt, gazda nu deschide nimic pe ea."""

    # ---------- ce s-a întâmplat ----------
    def la_ordin(self, t_ms: int, loc: tuple, ev: dict):
        """Numai pentru jucătorii care își pun singuri ordinele prin `gazda.bursa` (plasa mare): vezi `ordine.BursaCont`."""

    def refuzat(self, op, de_ce: str):
        """O Oportunitate pe care gazda nu a deschis-o, și de ce."""

    def rezultat(self, op, rez: dict):
        """După închiderea unei Oportunitate: rez = {net_usd, net_pb, usd, durata_s, motiv, alunecare_pb, deschisa_la, inchisa_la}. motiv: „tinta”, „stop”, „orizont”, „viata”, „oprit”, „neumplut”, „cerut” (a vrut jucătorul să iasă),
        „scoasa” (bursa a scos contractul: s-a încheiat la ultimul preț știut)."""

    def piata_scoasa(self, t_ms: int, pf: str):
        """Bursa nu mai are contractul: gazda a încheiat la ultimul preț știut tot ce ținea contul pe el și a scos ordinele."""

    def viata_noua(self, t_ms: int):
        """Gazda a închis toate pozițiile (viața s-a încheiat); se mai cheamă o dată când pornește viața nouă. O ia de la început."""

    # ---------- repornire și ecran ----------
    def stare(self) -> dict:
        return {}

    def reia(self, d: dict):
        pass

    def ecran(self) -> dict:
        """{"text": o propoziție, și orice altceva vrei arătat}. Tranzacțiile și banii îi numără gazda."""
        return {"text": ""}
