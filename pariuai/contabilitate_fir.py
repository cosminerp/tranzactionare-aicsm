"""[CONT] A8, pasul 2 — Firul secundar: un pas lent al buclei principale (citirea știrilor) rulează în firul lui, ca
verificarea stopurilor (`Engine.tick`, la ~2 s) să nu mai aștepte după el.

De ce (10.12, cifrele pasului 1 de pe stație, ferestrele 12:30–13:40 UTC, 1.603 verificări ale stopurilor cu poziții
deschise): `news.collect` ținea bucla 10,9 s în medie (p50 12,3 s, max 13,5 s) la fiecare 2 minute, deci stopurile stăteau
neverificate 361 s din 80 de minute (7,5% din timp). 34 de intervale dintre verificări au trecut de 10 s (max 44,8 s, bara
+ știrile în aceeași trecere); 33 dintre ele aveau o citire de știri. Un stop atins în acest timp se execută la prețul de
la verificarea următoare (`fill = min(px, stop)`), deci mai prost.

Ce face: `FirSecundar(nume, functie, interval_s).pas()` se cheamă la fiecare trecere a buclei. Dacă a trecut intervalul și
nu e deja o citire în curs, pornește `functie()` într-un fir daemon (cel mult una deodată: o citire lentă nu se dublează).
Rezultatele terminate (reușită, valoare sau excepție, durata) se întorc buclei la trecerea următoare, iar efectele
(mesajul „N știri noi”, calea rapidă `check_important_news`) rămân în firul buclei, ca înainte. Citirea în sine
(`news.collect`: fluxuri, `stiri_vazute`, `news`) scrie prin `Store` (blocare comună), ca orice alt fir al aplicației.

Nu schimbă nicio decizie, tranzacție, mărime, limită, sursă de știri, oră de disponibilitate sau setare; cadența rămâne
o citire la cel mult 120 s de la pornirea celei precedente. O excepție a citirii nu mai oprește bucla 5 s
(`time.sleep(5)` din `Engine.run`): se raportează în log ca înainte („Eroare temporară …”).
"""
import threading
import time


class FirSecundar:
    """Un pas periodic al buclei mutat într-un fir propriu, cu cel mult o rulare deodată (single-flight)."""

    def __init__(self, nume: str, functie, interval_s: float, ceas=None):
        self.nume = str(nume)
        self.functie = functie
        self.interval_s = float(interval_s)
        self.ceas = ceas or time.time
        self._lock = threading.Lock()
        self._fir = None
        self._gata = []                # (reusit, valoare_sau_exceptie, durata_s, terminat_la)
        self.ultima_pornire = 0.0      # ca `last_news = 0` din `Engine.run`: prima citire pornește imediat
        self.porniri = 0
        self.terminate = 0
        self.erori = 0
        self.amanate = 0               # intervalul a trecut, dar citirea precedentă era încă în curs
        self._amanat_marcat = False
        self.durata_max_s = 0.0
        self.ultima_durata_s = None

    def in_curs(self) -> bool:
        f = self._fir
        return f is not None and f.is_alive()

    def _ruleaza(self):
        t0 = time.perf_counter()
        try:
            r = (True, self.functie())
        except Exception as e:  # noqa: BLE001 — excepția ajunge în bucla principală, ca mesaj
            r = (False, e)
        d = time.perf_counter() - t0
        with self._lock:
            self._gata.append((r[0], r[1], d, self.ceas()))
            self.terminate += 1
            self.erori += 0 if r[0] else 1
            self.durata_max_s = max(self.durata_max_s, d)
            self.ultima_durata_s = d

    def porneste(self, acum: float = None):
        """Pornește o rulare acum (fără să verifice intervalul); întoarce firul sau None dacă una e deja în curs."""
        acum = self.ceas() if acum is None else float(acum)
        if self.in_curs():
            return None
        self.ultima_pornire = acum
        self.porniri += 1
        self._amanat_marcat = False
        f = threading.Thread(target=self._ruleaza, name=f"pariuai-{self.nume}", daemon=True)
        self._fir = f
        f.start()
        return f

    def pas(self, acum: float = None) -> list:
        """La fiecare trecere a buclei: rezultatele terminate de la trecerea precedentă și, la nevoie, o rulare nouă."""
        acum = self.ceas() if acum is None else float(acum)
        with self._lock:
            gata, self._gata = self._gata, []
        if acum - self.ultima_pornire > self.interval_s:
            if self.in_curs():
                if not self._amanat_marcat:
                    self.amanate += 1
                    self._amanat_marcat = True
            else:
                self.porneste(acum)
        return gata

    def stare(self) -> dict:
        return {"nume": self.nume, "interval_s": self.interval_s, "in_curs": self.in_curs(), "porniri": self.porniri,
                "terminate": self.terminate, "erori": self.erori, "amanate": self.amanate,
                "durata_max_s": round(self.durata_max_s, 2),
                "ultima_durata_s": None if self.ultima_durata_s is None else round(self.ultima_durata_s, 2)}
