"""Registrul unei piețe (nivelul 2), refăcut din fluxul public Kraken Futures: instantaneu + modificări numerotate. Prețurile se țin în pași întregi.

Un număr de ordine sărit înseamnă că registrul nu mai e de încredere: `ok` devine False până la un instantaneu nou."""
from __future__ import annotations


class Carte:
    __slots__ = ("pas", "b", "a", "bb", "ba", "seq", "ok", "ts", "sarituri")

    def __init__(self, pas: float):
        self.pas = pas
        self.b: dict = {}            # cumpărări: preț în pași -> cantitate
        self.a: dict = {}            # vânzări
        self.bb = self.ba = 0        # cel mai bun preț pe fiecare parte, în pași (0 = lipsește)
        self.seq = None
        self.ok = False
        self.ts = 0
        self.sarituri = 0

    def goleste(self):
        self.b, self.a, self.bb, self.ba, self.seq, self.ok = {}, {}, 0, 0, None, False

    def instantaneu(self, d: dict):
        p = self.pas
        self.b = {round(float(x["price"]) / p): float(x["qty"]) for x in d.get("bids") or () if float(x["qty"]) > 0}
        self.a = {round(float(x["price"]) / p): float(x["qty"]) for x in d.get("asks") or () if float(x["qty"]) > 0}
        self.bb, self.ba = max(self.b, default=0), min(self.a, default=0)
        self.seq, self.ts, self.ok = int(d.get("seq") or 0), int(d.get("timestamp") or 0), True

    def modificare(self, d: dict) -> int:
        """1 = s-a schimbat cel mai bun preț, 0 = nu, -1 = număr de ordine sărit (registrul se cere din nou), -2 = nu avem încă instantaneu."""
        if not self.ok:
            return -2
        seq = d["seq"]
        if seq != self.seq + 1:
            if seq <= self.seq:
                return 0                                      # mesaj vechi, sosit după instantaneul nou
            self.sarituri += 1
            self.ok = False
            return -1
        self.seq, self.ts = seq, d["timestamp"]
        P, q = round(d["price"] / self.pas), d["qty"]
        if d["side"] == "buy":
            if q > 0:
                self.b[P] = q
                if P > self.bb:
                    self.bb = P
                    return 1
            elif self.b.pop(P, None) is not None and P == self.bb:
                self.bb = max(self.b, default=0)
                return 1
        elif q > 0:
            self.a[P] = q
            if P < self.ba or not self.ba:
                self.ba = P
                return 1
        elif self.a.pop(P, None) is not None and P == self.ba:
            self.ba = min(self.a, default=0)
            return 1
        return 0

    @property
    def buna(self) -> bool:
        return self.ok and self.bb > 0 and self.ba > self.bb

    def pret_imediat(self, sens: int, cant: float) -> float | None:
        """Prețul mediu plătit acum de un ordin Market de cantitatea dată (sens +1 cumpără din vânzări, −1 vinde în cumpărări).
        Dacă registrul vizibil nu ajunge, restul se socotește la cel mai prost nivel văzut."""
        niv = sorted(self.a.items()) if sens > 0 else sorted(self.b.items(), reverse=True)
        rest, bani, P = cant, 0.0, None
        for P, q in niv:
            x = q if q < rest else rest
            bani += x * P
            rest -= x
            if rest <= 1e-12:
                break
        if P is None:
            return None
        return (bani + max(rest, 0.0) * P) / cant * self.pas
