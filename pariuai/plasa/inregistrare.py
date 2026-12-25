"""Înregistrarea datelor de care are nevoie studiul ca să refacă exact zilele live: tranzacțiile, cel mai bun preț la fiecare schimbare, marcajul cu finanțarea și reperul Binance
(cel mult o dată la 100 ms). Câte un fișier comprimat pe oră, `flux/AAAA-LL-ZZ/HH.txt.gz` (după o repornire în aceeași oră: `HH_02.txt.gz`…), cu plafon de zile și de spațiu;
se șterg întâi orele cele mai vechi.

Rândurile sunt text, cu diferențe față de rândul dinainte (dt = ms de la rândul precedent, ora la care am prelucrat mesajul, corectată după ceasul Kraken):
  #{json}                                        antet: versiunea, ora de început, piețele (indice, simbol, pas)
  A,dt,i,bid,ask,marcaj,binance,rata,bune        starea piețelor la începutul fișierului; prețurile bid/ask în pași, celelalte în sutimi de pas; bune = 1 dacă piața avea date bune
  Q,dt,i,dbid,dask                               cel mai bun preț s-a schimbat (pași)
  T,dt,i,parte,pret,cant,intarziere,fel          tranzacție publică: parte 1 = cumpărare grăbită, 0 = vânzare; întârzierea = ms de la ora bursei; fel f normală, l lichidare, p lichidare parțială,
                                                 c lichidare acoperită, b bloc, t terminare, a atribuire, x tip necunoscut (până la 25.12.2026 și „p” se scria „x”), r recuperată după o ruptură
  M,dt,i,dmarcaj,rata                            marcajul (sutimi de pas) și rata de finanțare pe oră (×1e9)
  B,dt,i,dpret                                   prețul Binance adus la unitatea Kraken (sutimi de pas)
  N,dt,i,0|1                                     piața a rămas fără date bune (0) sau le are din nou (1)"""
from __future__ import annotations

import gzip
import json
import shutil
import time
import zlib
from pathlib import Path

VERSIUNE = 1
FELURI = {"fill": "f", "liquidation": "l", "partialLiquidation": "p", "coveredLiquidation": "c", "block": "b", "termination": "t", "assignment": "a"}
PRIN_REGISTRU = "flpc"                                       # numai acestea trec prin registru, deci ne pot umple


class Inregistrare:
    def __init__(self, dosar, piete: dict, zile=14, plafon_octeti=2 * 1024 ** 3):
        self.dosar, self.piete = Path(dosar), piete
        self.idx = {pf: i for i, pf in enumerate(piete)}
        self.zile, self.plafon = zile, plafon_octeti
        self.f = None
        self.ora = None
        self.buf: list = []
        self.t = 0
        self.ult: dict = {}                                  # simbol -> [bid, ask, marcaj, rata, binance]
        self.t_b: dict = {}
        self.octeti = self.randuri = 0

    def _deschide(self, ora: int):
        self.inchide()
        z = time.gmtime(ora * 3600)
        d = self.dosar / time.strftime("%Y-%m-%d", z)
        d.mkdir(parents=True, exist_ok=True)
        h, n = time.strftime("%H", z), 1
        while (d / (f"{h}.txt.gz" if n == 1 else f"{h}_{n:02d}.txt.gz")).exists():       # fișierul orei există deja (repornire): cel vechi poate fi rupt la capăt, deci nu se continuă în el
            n += 1
        self.f = gzip.open(d / (f"{h}.txt.gz" if n == 1 else f"{h}_{n:02d}.txt.gz"), "wb", compresslevel=6)
        self.ora = ora

    def _antet(self, t: int):
        self.t = t
        self.buf.append("#" + json.dumps({"versiune": VERSIUNE, "t0": t, "piete": [[i, pf, self.piete[pf].pas] for pf, i in self.idx.items()]}, separators=(",", ":")))
        self.ult = {}
        for pf, i in self.idx.items():
            p = self.piete[pf]
            c, u = p.carte, 100.0 / p.pas
            b, a = (c.bb, c.ba) if c.buna else (0, 0)
            mk, bi, r = round((p.marcaj or 0) * u), round((p.pb or 0) * u), round(p.finantare_ora * 1e9)
            self.ult[pf] = [b, a, mk, r, bi]
            self.buf.append(f"A,0,{i},{b},{a},{mk},{bi},{r},{int(p.date_bune)}")

    def _dt(self, t: int) -> int:
        o = t // 3600000
        if o != self.ora:
            self.scrie()
            self._deschide(o)
            self._antet(t)
        d, self.t = t - self.t, t
        return d

    def cotatie(self, t, pf, b, a):
        d = self._dt(t)
        u = self.ult[pf]
        self.buf.append(f"Q,{d},{self.idx[pf]},{b - u[0]},{a - u[1]}")
        u[0], u[1] = b, a

    def tranzactie(self, t, pf, cumparare, P, cant, t_bursa, fel, recuperata=False):
        d = self._dt(t)
        self.buf.append(f"T,{d},{self.idx[pf]},{1 if cumparare else 0},{P},{cant:.12g},{t - t_bursa},{'r' if recuperata else FELURI.get(fel, 'x')}")

    def marcaj(self, t, pf, pret, rata):
        d = self._dt(t)
        u, mk, r = self.ult[pf], round(pret * 100.0 / self.piete[pf].pas), round(rata * 1e9)
        if mk != u[2] or r != u[3]:
            self.buf.append(f"M,{d},{self.idx[pf]},{mk - u[2]},{r}")
            u[2], u[3] = mk, r
        elif d:
            self.t -= d                                      # rând nescris: timpul curge de la ultimul rând scris

    def binance(self, t, pf, pret):
        if t - self.t_b.get(pf, 0) < 100:
            return
        d = self._dt(t)
        u, x = self.ult[pf], round(pret * 100.0 / self.piete[pf].pas)
        if x != u[4]:
            self.buf.append(f"B,{d},{self.idx[pf]},{x - u[4]}")
            u[4] = x
            self.t_b[pf] = t
        elif d:
            self.t -= d

    def date_bune(self, t, pf, bune: bool):
        d = self._dt(t)
        self.buf.append(f"N,{d},{self.idx[pf]},{1 if bune else 0}")

    def scrie(self, sincron=False):
        if self.buf and self.f is not None:
            x = ("\n".join(self.buf) + "\n").encode("ascii")
            self.f.write(x)
            self.octeti += len(x)
            self.randuri += len(self.buf)
            self.buf.clear()
            if sincron:
                self.f.flush()                               # ce e scris până aici se poate citi chiar dacă procesul moare

    def inchide(self):
        if self.f is not None:
            self.scrie()
            self.f.close()
            self.f = None

    def curata(self, acum_s: float) -> dict:
        """Ține cel mult `zile` zile și `plafon` octeți."""
        limita = time.strftime("%Y-%m-%d", time.gmtime(acum_s - self.zile * 86400))
        zile = sorted(p for p in self.dosar.glob("????-??-??") if p.is_dir())
        for z in list(zile):
            if z.name < limita:
                shutil.rmtree(z, ignore_errors=True)
                zile.remove(z)
        fis = sorted((p for z in zile for p in z.glob("*.txt.gz")), key=lambda p: (p.parent.name, p.name))
        marimi = {p: p.stat().st_size for p in fis}
        total = sum(marimi.values())
        sterse = 0
        for p in fis[:-1]:
            if total <= self.plafon:
                break
            try:
                p.unlink()
                total -= marimi[p]
                sterse += 1
            except OSError:
                pass
        return {"octeti": total, "fisiere": len(fis) - sterse, "sterse": sterse}


def citeste(cale):
    """Generator de evenimente dintr-un fișier: (fel, t, simbol, …valori absolute). Un fișier rupt la mijloc (proces oprit brusc) se citește până unde e întreg."""
    try:
        text = zlib.decompressobj(31).decompress(Path(cale).read_bytes()).decode("ascii", "replace")
    except zlib.error:
        return
    pas, nume, u, t = {}, {}, {}, 0
    linii = text.split("\n")
    if not text.endswith("\n"):
        linii.pop()
    for r in linii:
        if not r:
            continue
        if r[0] == "#":
            h = json.loads(r[1:])
            t, nume, pas = h["t0"], {i: pf for i, pf, _p in h["piete"]}, {pf: p for _i, pf, p in h["piete"]}
            continue
        x = r.split(",")
        t += int(x[1])
        pf = nume[int(x[2])]
        c = pas[pf] / 100.0
        if x[0] == "A":
            u[pf] = [int(v) for v in x[3:8]]
            yield "A", t, pf, u[pf][0], u[pf][1], u[pf][2] * c, u[pf][3] * c, u[pf][4] / 1e9, int(x[8])
        elif x[0] == "Q":
            u[pf][0] += int(x[3])
            u[pf][1] += int(x[4])
            yield "Q", t, pf, u[pf][0], u[pf][1]
        elif x[0] == "T":
            yield "T", t, pf, int(x[3]), int(x[4]), float(x[5]), int(x[6]), x[7]
        elif x[0] == "M":
            u[pf][2] += int(x[3])
            yield "M", t, pf, u[pf][2] * c, int(x[4]) / 1e9
        elif x[0] == "B":
            u[pf][3] += int(x[3])
            yield "B", t, pf, u[pf][3] * c
        elif x[0] == "N":
            yield "N", t, pf, int(x[3])
