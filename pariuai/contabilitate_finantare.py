"""[CONT] Fundingul Kraken pe perioada lui, continuu (protocolul, „Convenții de preț, funding și cost” și „Cazuri de
regresie ale simulatorului”: 1.000 USD noțional, +1 pb/oră, 15 minute → −0,025 USD LONG, +0,025 USD SHORT).

Kraken Futures (perpetue liniare, clienți din afara SUA): rata perioadei [L, L + 1 h) se stabilește la L din ora
precedentă; tickerul arată în perioadă rata ei (`fundingRate`), iar istoricul o etichetează L. Fundingul se acumulează
continuu cât timp poziția e deschisă (cantitate × rată × fracțiunea de oră) și se decontează la capătul orei sau la
modificarea poziției. Tabelul `funding` folosește aceeași etichetă (`Engine._record_funding`: tickerul de la închiderea
barei ts → eticheta ts + 1 bară = începutul perioadei de acum).

Până acum simularea plătea la fiecare bară nouă B poziția ÎNTREAGĂ cu rata din tickerul de la B (eticheta B, adică rata
orei care ABIA începe) pentru ora [B − 1 h, B] care se încheiase, iar fracțiunile de oră (intrare sau ieșire în mijlocul
orei) erau plătite ca oră întreagă sau deloc. Pe cele 51 de tranzacții demo (copia de la 18:51 UTC, 10.12): eroarea
absolută față de formula Kraken 5,80 USD din 58,85 (9,9%), până la 1,46 USD pe o tranzacție (IOTX, 1,3 h ținută, 2 ore
plătite, rata −0,5…−0,9%/h).

Aici: împărțirea unui interval pe perioadele orare și rata fiecărei perioade (întâi `funding` cu eticheta exactă, apoi
rata de acum a tickerului dacă e a aceleiași perioade, altfel ultima rată cunoscută, numărată ca aproximare).
Fără informații din viitor: rata perioadei L e publicată la L, deci e cunoscută cât timp se acumulează."""
import time

H = 3_600_000


def ora(ts_ms: int) -> int:
    """Începutul perioadei de funding care conține ts (eticheta ei)."""
    return (int(ts_ms) // H) * H


def segmente(t0_ms: int, t1_ms: int) -> list:
    """[(eticheta perioadei, fracțiunea de oră)] pentru intervalul [t0, t1]; gol dacă t1 ≤ t0."""
    t0, t1 = int(t0_ms), int(t1_ms)
    out = []
    while t1 > t0:
        L = ora(t0)
        b = min(L + H, t1)
        out.append((L, (b - t0) / H))
        t0 = b
    return out


def suma_usd(unitati_semnate: float, pret: float, segm: list, rata_fn) -> tuple:
    """Fluxul de numerar al fundingului (+ = încasat): −unități × preț × Σ rata_L × fracțiunea_L.
    `rata_fn(L)` → (rata relativă, exactă?) sau (None, False). Întoarce (suma, perioade fără rată exactă)."""
    s, aprox = 0.0, 0
    for L, fr in segm:
        r, exact = rata_fn(L)
        if not exact:
            aprox += 1
        if r:
            s += -float(unitati_semnate) * float(pret) * float(r) * fr
    return s, aprox


class RateFinantare:
    """Rata fiecărei perioade orare, pentru brokerul de simulare. `curente` = ratele tickerului de acum, cu eticheta
    perioadei în care au fost citite. Citește tabelul `funding` (eticheta exactă) prin `store.query`."""

    def __init__(self, store=None):
        self.store = store
        self.curente = {}            # simbol -> (rata relativă, eticheta perioadei)
        self.aproximari = 0          # perioade acumulate fără rata exactă a perioadei (rata cea mai recentă)

    def actualizeaza(self, tickers: dict, acum_ms: int = None):
        L = ora(acum_ms if acum_ms is not None else time.time() * 1000)
        for s, t in (tickers or {}).items():
            f = (t or {}).get("funding")
            if f is not None:
                self.curente[s] = (float(f), L)

    def rata(self, simbol: str, L: int) -> tuple:
        """(rata, exactă?) pentru perioada L. Ordinea: `funding` cu eticheta L; tickerul citit în perioada L; ultima rată
        cunoscută (aproximare, numărată)."""
        if self.store is not None:
            try:
                r = self.store.query("SELECT rate FROM funding WHERE symbol = ? AND ts = ?", (simbol, int(L)))
                if r and r[0][0] is not None:
                    return float(r[0][0]), True
            except Exception:        # noqa: BLE001
                pass
        c = self.curente.get(simbol)
        if c is not None:
            if int(c[1]) == int(L):
                return c[0], True
            self.aproximari += 1
            return c[0], False
        self.aproximari += 1
        return None, False
