"""H04, NUMAI în laborator: jurnal ordonat de cotații. Bucla de 20 s a registrului și a planului P+V citește dicționarul motorului, care ține
numai ULTIMA cotație: „prima cotație după decizie” devine „ultima cunoscută la prima trecere a buclei”. Jurnalul păstrează recepțiile în
ordine și întoarce prima care respectă aceleași reguli (bilaterală, strict după decizie, ≤ fereastră). Fără rețea, fără ordine."""
from __future__ import annotations
import bisect


class JurnalCotatii:
    def __init__(self, pastreaza_ms: int = 60 * 60_000):
        self.d: dict[str, list] = {}; self.pastreaza = pastreaza_ms; self.in_afara_ordinii = 0

    def primeste(self, simbol: str, q: dict):
        """Apelat la RECEPȚIE. O cotație sosită cu o oră mai mică decât ultima se inserează la locul ei și se numără."""
        ts = int(round(float(q["ts_primit"]) * 1000)); v = self.d.setdefault(simbol, []); x = (ts, len(v), dict(q))
        if v and ts < v[-1][0]: self.in_afara_ordinii += 1; bisect.insort(v, x, key=lambda t: t[:2])
        else: v.append(x)
        while v and v[0][0] < ts - self.pastreaza: v.pop(0)

    def prima(self, simbol: str, dupa_ms: int, pana_ms: int):
        """Prima cotație bilaterală cu dupa < recepție ≤ până; None dacă nu există. Nu cere prospețime la citire: recepția e dovada."""
        for ts, _, q in self.d.get(simbol, []):
            if ts <= dupa_ms: continue
            if ts > pana_ms: return None
            if q.get("cotatie_bilaterala") is True and q.get("bid") and q.get("ask") and q["ask"] >= q["bid"] > 0: return {**q, "ts": ts}
        return None
