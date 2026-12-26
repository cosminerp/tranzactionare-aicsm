"""Limita de mesaje a bursei, ținută prin construcție: în orice 10 secunde pleacă mesaje de cel mult `limita` unități, iar un lot de n mesaje costă 9 + n (la Kraken: `batchorder`, cel mult 500 la un lot).

Cât s-a consumat puțin, un mesaj pleacă pe loc; cele hotărâte în aceeași clipă pleacă împreună. Peste `liber` unități loturile se răresc atât cât trebuie ca tot ce se cere să încapă, iar ce se hotărăște între
timp intră în lotul care așteaptă, cu o singură unitate. Rămân mereu unități pentru ce nu poate aștepta (`pe_loc`): ordinele care se retrag când stocul crește.

Poarta dinainte (`plasa.conturi.Poarta`), odată plină, trimitea câte un mesaj la fiecare 10 unități eliberate. La peste 37 de mesaje în 10 secunde coada creștea fără oprire: pe prețurile din octombrie–noiembrie, cu 60 de
ordine, o mutare grabnică ajungea să aștepte și 48 de minute. Aici, pe aceleași prețuri și cu un singur mesaj la rând pentru fiecare ordin (`ordine.BursaCont._pleaca`): în medie 0,1 s la 60 de ordine și 0,2 s la
120, cu 99% din ele sub 0,4 s, respectiv 0,9 s (măsurat pe cele mai agitate șase zile)."""
from __future__ import annotations

from collections import deque

from ..plasa.conturi import PE_LOT

REZERVA, PE_LOC = 45, 30                                     # la un lot nou rămân libere atâtea unități: pentru cine intră mai târziu în el, iar din ele, ultimele 30 numai pentru retragerile pe loc
SECUNDE, MESAJE_MAX, MESAJE_MIN = 3, 250, 20                 # câte mesaje se vor cere în 10 secunde: cât în ultimele, sau în ritmul ultimelor trei; loturile nu se răresc mai mult decât ca și cum ar mai încăpea 20
RAMAN_IMEDIAT = 40                                           # câte unități ale ordinelor imediate nu se ating când se retrag ordinele plasei


class Poarta:
    """`liber` lipsă = se așteaptă numai când chiar nu mai e loc; cât nu e cazul, orele de plecare sunt cele ale porții dinainte."""
    __slots__ = ("limita", "liber", "fereastra", "rezerva", "q", "suma", "asteptari", "intarziere_max", "maxim", "loturi")

    def __init__(self, limita: int, liber: int | None = None, fereastra_ms: int = 10000):
        self.limita, self.fereastra = limita, fereastra_ms
        self.liber, self.rezerva = limita - PE_LOT - 1 if liber is None else liber, min(REZERVA, limita // 4)
        self.q: deque = deque()                              # loturile din ultimele 10 secunde și cele care așteaptă: [ora plecării, câte mesaje], în ordine
        self.suma = self.asteptari = self.intarziere_max = self.maxim = self.loturi = 0

    def _folosit(self, ora) -> int:
        """Câte unități are cea mai plină fereastră de 10 secunde care cuprinde clipa `ora`."""
        L = [x for x in self.q if ora - self.fereastra < x[0] < ora + self.fereastra]
        s, j, m = 0, 0, None
        for a, n in L:
            if a > ora:
                m = s if m is None else m                    # până aici, fereastra care se încheie chiar la `ora`; de aici, cele care se încheie la loturile următoare
                while L[j][0] <= a - self.fereastra:
                    s -= PE_LOT + L[j][1]
                    j += 1
            s += PE_LOT + n
            m = m if m is None or m > s else s
        return s if m is None else m

    def _curata(self, t):
        q = self.q
        while q and q[0][0] <= t - self.fereastra:
            self.suma -= PE_LOT + q.popleft()[1]

    def _adauga(self, x, n):
        x[1] += n
        self.suma += n
        self.maxim = max(self.maxim, self._folosit(x[0]))

    def _lot(self, ora):
        q = self.q
        x, i = [ora, 0], len(q)
        while i and q[i - 1][0] > ora:
            i -= 1
        if i and q[i - 1][0] == ora:
            return q[i - 1]
        q.insert(i, x)
        self.suma += PE_LOT
        self.loturi += 1
        return x

    def pleaca(self, t) -> int:
        """Ora la care poate pleca un mesaj hotărât la ora t."""
        self._curata(t)
        q, plin, intra = self.q, self.suma > self.liber, self.limita - (PE_LOC if self.liber < self.limita - PE_LOT - 1 else 0)
        n = max(self.suma - PE_LOT * len(q), min(self.fereastra / (1000 * SECUNDE) * sum(k for a, k in q if a > t - 1000 * SECUNDE), MESAJE_MAX)) if plin else 0
        rar = self.fereastra * PE_LOT / max(self.limita - self.rezerva - n, MESAJE_MIN) if plin else 0
        asteapta = [x for x in (q[i] for i in range(max(len(q) - 4, 0), len(q))) if x[0] >= t]      # cele dinaintea lor sunt pline
        ora = max(t, int(next((x[0] for x in reversed(q) if x[0] < t), t - self.fereastra) + rar))
        pana_la = ora + rar / 2                              # un lot deja hotărât pentru o clipă apropiată îl ia și pe el
        while True:
            for x in asteapta:
                if x[0] <= pana_la and self._folosit(x[0]) < intra:
                    return self._pleaca(t, x)
            if self._folosit(ora) + PE_LOT + 1 + (self.rezerva if plin else 0) <= self.limita:
                return self._pleaca(t, self._lot(ora))
            ora = pana_la = next(x[0] for x in q if x[0] + self.fereastra > ora) + self.fereastra      # iese din fereastră cel mai vechi lot

    def _pleaca(self, t, x) -> int:
        self._adauga(x, 1)
        if x[0] > t:
            self.asteptari += 1
            self.intarziere_max = max(self.intarziere_max, x[0] - t)
        return x[0]

    def pe_loc(self, t, n: int, raman: int = 0) -> int:
        """Din n mesaje care nu pot aștepta, câte pleacă chiar acum, într-un lot, înaintea celor care așteaptă; `raman`: câte unități nu se ating."""
        self._curata(t)
        x = next((x for x in self.q if x[0] == t), None)
        n = min(n, self.limita - raman - self._folosit(t) - (PE_LOT if x is None else 0))
        if n <= 0:
            return 0
        self._adauga(x or self._lot(t), n)
        return n


def acum(t, n: int, poarta, imediat=None) -> int:
    """Câte din n anulări pleacă chiar acum: din unitățile porții și, dacă e dată și a doua, din ale ordinelor imediate, unde rămân mereu destule pentru o ieșire a direcției."""
    if poarta is None:
        return n
    k = poarta.pe_loc(t, n)
    return k + (imediat.pe_loc(t, n - k, RAMAN_IMEDIAT) if imediat is not None and k < n else 0)
