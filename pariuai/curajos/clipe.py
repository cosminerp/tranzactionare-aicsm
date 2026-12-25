"""Clipa umplerii: ce era în jur la fiecare umplere vie a plasei mari și a Bătrânului, de la 10 secunde înainte la 120 după, din 250 în 250 ms. Pentru creiere: din mișcarea Binance din secunda umplerii se
vede dacă valul a fost adevărat sau numai al Kraken-ului, iar asta nu se știe din datele pe minut. Formatul e în `CLIPE.md`, copiat și lângă fișiere.

`date/curajos/clipe/<ziua UTC>.jsonl.gz`: un rând pe fereastră. Umplerile apropiate de pe aceeași piață stau în aceeași fereastră. Bucla vie face numai liste scurte; scrisul și comprimarea sunt ale unui fir
separat. O zi are cel mult 20 MB: ce trece peste se numără, nu se scrie."""
from __future__ import annotations

import gzip
import json
import time
import zlib
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PAS_MS, INAINTE, DUPA = 250, 40, 480                         # pasul; câți pași înainte (10 s) și după (120 s)
LUNGIME, TRANZACTII = 2400, 3000                             # o fereastră are cel mult 10 minute și atâtea tranzacții
LIMITA_ZI, ZILE = 20_000_000, 200                            # octeți comprimați pe zi; câte zile se păstrează
CUM = {0: "trecut", 1: "la rând", 2: "atins", 4: "luat", 5: "închis de cont"}
FORMAT = Path(__file__).with_name("CLIPE.md")


def _ferit(f):
    """O greșeală de aici se notează și nu ajunge la cont: umplerea care a chemat-o trebuie să meargă mai departe."""
    def g(self, *a):
        try:
            return f(self, *a)
        except Exception as e:  # noqa: BLE001
            self.P.eroare("clipe", e)
    return g


class Clipe:
    def __init__(self, P):
        self.P, self.dosar = P, P.dosar / "clipe"
        self.inel = {pf: deque(maxlen=INAINTE + 1) for pf in P.fixe}      # piața -> ultimele stări, câte una la fiecare 250 ms
        self.tranz = {pf: deque() for pf in P.fixe}          # piața -> tranzacțiile publice din ultimele 10 secunde
        self.ferestre: dict = {}                             # piața -> fereastra deschisă
        self.g = None                                        # ultimul pas de timp notat (ora / 250 ms)
        self.scrise = self.lasate = 0
        self.fir = ThreadPoolExecutor(1, thread_name_prefix="curajos-clipe")

    # ---------- din bucla vie ----------
    @_ferit
    def bate(self, t):
        """La fiecare trecere a buclei; lucrează numai când începe alt sfert de secundă. Dacă bucla a sărit peste câțiva pași, starea dinainte ține și pentru ei."""
        g = t // PAS_MS
        if g == self.g:
            return
        sarit = min(g - self.g - 1, INAINTE) if self.g is not None else 0
        self.g, piete, F = g, self.P.piete, self.ferestre
        for pf, L in self.inel.items():
            p = piete[pf]
            c = p.carte
            x = (c.bb, c.b.get(c.bb, 0.0), c.ba, c.a.get(c.ba, 0.0), p.pb) if c.buna else (0, 0.0, 0, 0.0, p.pb)
            w = F.get(pf) if F else None
            if sarit and L:
                v = L[-1]
                for _ in range(sarit):
                    L.append(v)
                    if w is not None:
                        w["s"].append(v)
            L.append(x)
            if w is not None:
                w["s"].append(x)
                if g >= w["pana"]:
                    self._inchide(pf)

    @_ferit
    def tranzactie(self, pf, t, cumparare, P, q, ora_bursei):
        L = self.tranz[pf]
        x = (t, t - ora_bursei if ora_bursei else None, 1 if cumparare else -1, P, q)
        L.append(x)
        while L[0][0] < t - 10000:
            L.popleft()
        w = self.ferestre.get(pf)
        if w is not None:
            if len(w["tr"]) < TRANZACTII:
                w["tr"].append(x)
            else:
                w["tr_lasate"] += 1

    @_ferit
    def umplere(self, cine, pf, t, sens, pret, cant, cum, inchide, k):
        """O umplere a noastră, chemată din mijlocul mesajului care a adus-o."""
        L = self.inel.get(pf)
        if L is None or self.g is None:
            return                                           # piață adăugată pe viu: plasa nu stă pe ea
        w, p = self.ferestre.get(pf), self.P.piete[pf]
        if w is not None and self.g - w["g0"] >= LUNGIME:
            self._inchide(pf)
            w = None
        if w is None:
            w = self.ferestre[pf] = {"g0": self.g - len(L) + 1, "s": list(L), "tr": [x for x in self.tranz[pf] if x[0] >= t - 10000], "tr_lasate": 0, "u": [], "pana": 0, "pas": p.pas}
        w["pana"] = self.g + DUPA
        F = p.corect
        w["u"].append({"t": int(t), "cine": cine, "sens": sens, "inchide": int(bool(inchide)), "pret": float(f"{pret:.9g}"), "cant": float(f"{cant:.7g}"), "cum": CUM.get(cum, str(cum)), "k": k,
                       "corect": float(f"{F:.9g}") if F else None, "S": round(p.S, 2) if p.S else None, "sigma": round(p.sigma, 2) if p.sigma else None, "marcaj": p.marcaj})

    @_ferit
    def pas_schimbat(self, pf):
        """Bursa a schimbat pasul de preț: seriile sunt în pași, deci fereastra veche se încheie."""
        if pf in self.inel:
            if pf in self.ferestre:
                self._inchide(pf, "pas de preț nou")
            self.inel[pf].clear()
            self.tranz[pf].clear()

    # ---------- scrisul ----------
    def _inchide(self, pf, taiata=None):
        self.fir.submit(self._scrie, pf, self.ferestre.pop(pf), taiata)

    def _scrie(self, pf, w, taiata):
        """În firul separat."""
        try:
            t0, s, pas = w["g0"] * PAS_MS, w["s"], w["pas"]
            d = {"v": 1, "piata": pf, "pas": pas, "t0": t0, "dt": PAS_MS, "n": len(s), "umpleri": w["u"], "kc": [x[0] for x in s], "qc": [float(f"{x[1]:.6g}") for x in s], "kv": [x[2] for x in s],
                 "qv": [float(f"{x[3]:.6g}") for x in s], "bin": [None if x[4] is None else round(x[4] / pas, 2) for x in s], "tr": [[a - t0, b, c, P, float(f"{q:.6g}")] for a, b, c, P, q in w["tr"]]}
            if w["tr_lasate"]:
                d["tr_lasate"] = w["tr_lasate"]
            if taiata:
                d["taiata"] = taiata
            if not self.dosar.exists():
                self.dosar.mkdir(parents=True)
                (self.dosar / "README.md").write_text(FORMAT.read_text(encoding="utf-8"), encoding="utf-8")
            f = self.dosar / f"{time.strftime('%Y-%m-%d', time.gmtime(w['u'][0]['t'] // 1000))}.jsonl.gz"
            b = gzip.compress((json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\n").encode(), 6)
            if (f.stat().st_size if f.exists() else 0) + len(b) > LIMITA_ZI:
                self.lasate += 1
                return
            with open(f, "ab") as h:
                h.write(b)
            self.scrise += 1
        except Exception as e:  # noqa: BLE001 — ajunge în buclă ca orice altă eroare
            self.P.flux.coada.put(("E", f"clipe: {type(e).__name__}: {e}"[:250]))

    def curata(self):
        self.fir.submit(lambda: [f.unlink(missing_ok=True) for f in sorted(self.dosar.glob("*.jsonl.gz"))[:-ZILE]])

    def inchide(self):
        """La oprire: ferestrele începute se scriu cât au apucat."""
        for pf in list(self.ferestre):
            self._inchide(pf, "oprire")
        self.fir.shutdown(wait=True)


def citeste(cale):
    """Ferestrele dintr-un fișier, pe rând. Un rând rămas neterminat după o oprire bruscă se sare, iar ce s-a scris după el se citește."""
    b, i = Path(cale).read_bytes(), 0
    while i < len(b):
        z, x, j = zlib.decompressobj(31), [], i
        try:
            while not z.eof and j < len(b):
                x.append(z.decompress(b[j:j + 65536]))
                j += 65536
            if not z.eof:
                raise zlib.error("neterminat")
            i = min(j, len(b)) - len(z.unused_data)
        except zlib.error:
            i = b.find(b"\x1f\x8b\x08", i + 1)               # următorul rând comprimat
            if i < 0:
                return
            continue
        yield from (json.loads(r) for r in b"".join(x).splitlines() if r)
