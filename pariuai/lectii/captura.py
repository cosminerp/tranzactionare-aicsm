"""Observatorul contului virtual Curajos. În bucla pieței se copiază numai valori.
Firul separat publică minute complete. La întârziere pierde date și semnalează lipsa,
fără să aștepte după cititor și fără să șteargă vreun minut încă necitit.
"""
import base64
import json
import math
import queue
import threading

import numpy as np

from ..curajos.flux import LIMITE_FLUX

MINUT = 60_000
MAX_CARTE = 15_000
MAX_MARCAJ = LIMITE_FLUX["marcaj_vechi_ms"]
MAX_CADRE = 180
MAX_EVENIMENTE = 4096
SIMTURI = ("grafic", "ordine", "burse", "multime", "evenimente", "lume")
VECHI_S = 180                                                # părerile mai vechi de trei minute nu se mai iau


def cotatie(p, t):
    """Lipsa sau respingerea finanțării nu echivalează cu o rată observată de 0%."""
    c = p.carte
    ts = int(c.ts or 0)
    sursa = getattr(p, "t_marcaj_sursa", p.t_marcaj)
    if not (0 < ts <= t and t - ts <= MAX_CARTE and c.buna and
            p.date_bune and not p.inghetata and 0 < p.t_marcaj <= t and t - p.t_marcaj <= MAX_MARCAJ and
            isinstance(sursa, (int, float)) and 0 < sursa <= t and t - sursa <= MAX_MARCAJ):
        return [None, None, None, None, None, False, ts if 0 < ts <= t else 0]
    preturi = [p.bid, p.ask, c.b.get(c.bb), c.a.get(c.ba)]
    if not all(x is not None and 0 < x < math.inf for x in preturi):
        return [None, None, None, None, None, False, ts]
    r = p.finantare_ora if getattr(p, "rata_observata", False) and not p.finantare_rea else None
    return [*preturi, r if r is not None and math.isfinite(r) else None, True, ts]


def parerile(date, t):
    """Ce spuneau creierele noastre la ultimul lor minut scris înainte de t: {"simturi": {piața: 18 numere, câte trei termene (15, 60, 240 de minute) la fiecare simț; None = nu știe},
    "forme": {piața: semnul geometriei, −1…1}}. Numai citire, din fișierele lor; ce lipsește, e vechi sau e scris după t nu se ia."""
    o = {}
    try:
        d = json.loads((date / "straturi" / "minut.json").read_bytes())
        if 0 <= t / 1000 - d["t"] <= VECHI_S:
            T = []
            for c in SIMTURI:
                m = (d["creiere"].get(c) or {}).get("m")
                if m is None:
                    T.append(np.full((len(d["piete"]), 3), np.nan))
                    continue
                q = np.frombuffer(base64.b64decode(m["b64"]), "<i2").reshape(m["forma"])
                T.append(np.where(q == -32768, np.nan, q * np.asarray(m["scara"])).reshape(len(d["piete"]), 5)[:, 1:4])
            T = np.concatenate(T, 1)
            o["simturi"] = {p: [None if not math.isfinite(x) else round(float(x), 5) for x in v] for p, v in zip(d["piete"], T) if np.isfinite(v).any()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    try:
        g = json.loads((date / "geometrie" / "stare.json").read_bytes())
        if 0 <= t / 1000 - g["scris_la"] <= 7200:
            o["forme"] = {p: round(float(x), 3) for p, x in g["semne"].items()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return o


def _publica(cale, date):
    temporar = cale.parent / ".captura.tmp"
    temporar.write_text(json.dumps(date, ensure_ascii=False, allow_nan=False, separators=(",", ":")), encoding="utf-8")
    temporar.replace(cale)


class Captura:
    def __init__(self, dosar, parcurs):
        self.dosar, self.parcurs = dosar, parcurs
        self.evenimente = []
        self.t = self.ignorate = self.sarite = 0
        self.coada = queue.Queue(maxsize=3)
        self.stop = threading.Event()
        self.fir = threading.Thread(target=self._scrie, name="captura-lectii", daemon=True)
        self.fir.start()

    def noteaza(self, t, piata, sens, fel, jucator, motiv=""):
        try:
            if len(self.evenimente) >= MAX_EVENIMENTE or sens not in (-1, 1):
                self.ignorate += 1
                return
            self.evenimente.append([int(t), str(piata)[:64], int(sens), fel, str(jucator)[:48], str(motiv or "")[:160]])
        except Exception:
            self.ignorate += 1

    def __call__(self, ce, *a):
        """Ascultă aceleași evenimente ca ecranul. O închidere nu e o intrare inversă."""
        try:
            if ce == "umplere":
                d = a[0]
                if d["sens"] * d["poz_dupa"] > 0:
                    self.noteaza(d["t"], d["piata"], d["sens"], "intrare", d["jucator"])
            elif ce == "refuz":
                op, motiv, _, t = a
                if str(getattr(op, "fel", "")).startswith("lectii."):
                    return self.parcurs(ce, *a)              # ce a ieșit din lecții nu se întoarce în ele ca informație
                self.noteaza(t, op.piata, op.sens, "refuz", op.jucator, motiv)
        except Exception:
            self.ignorate += 1
        return self.parcurs(ce, *a)

    def tinta(self, t, c, casa, banda):
        """Numai ținte care cer expunere suplimentară, peste pragul executantului."""
        try:
            if not c.usd:
                return
            s = 1 if c.usd > 0 else -1
            x, p = casa.cont.poz.get((c.jucator, c.piata)), casa.piete[c.piata]
            if not p.marcaj:
                self.ignorate += 1
                return
            are = max(0, s * x.cant * p.marcaj) if x else 0
            if abs(c.usd) - are >= max(c.prag_usd, banda * abs(c.usd), p.lot * p.marcaj):
                self.noteaza(t, c.piata, s, "cerere", c.jucator, "țintă")
        except Exception:
            self.ignorate += 1

    def minut(self, t, piete, pozitii):
        t = int(t)
        if self.stop.is_set() or (self.t and self.t // MINUT >= t // MINUT):
            return
        anterior, self.t = self.t or t - MINUT, t
        for (j, pf), x in pozitii.items():
            if x.cant:
                self.noteaza(t, pf, 1 if x.cant > 0 else -1, "detine", j)
        acum, apoi = [], []
        for e in self.evenimente:
            if anterior < e[0] <= t:
                acum.append(e)
            elif t < e[0] <= t + MINUT:
                apoi.append(e)  # ceasul executantului poate fi puțin înaintea bătăii de minut
            else:
                self.ignorate += 1
        self.evenimente = apoi
        if self.ignorate:
            self.sarite += 1
            self.ignorate = 0
        try:
            preturi = {}
            for pf, p in piete.items():
                try:
                    preturi[pf] = cotatie(p, t)
                except (TypeError, ValueError, ArithmeticError, AttributeError):
                    preturi[pf] = [None, None, None, None, None, False, 0]
            self.coada.put_nowait(dict(t=t, piete=preturi, evenimente=acum, pierdute=self.sarite))
        except queue.Full:
            self.sarite += 1
        except Exception:
            self.sarite += 1
            raise

    def _scrie(self):
        intrari, stare = self.dosar / "intrari", self.dosar / "captura.json"
        pierdute = ultim = erori = 0
        try:
            d = json.loads(stare.read_text(encoding="utf-8"))
            pierdute, ultim, erori = int(d["pierdute"]), int(d["ultim"]), int(d["erori_disc"])
        except FileNotFoundError:
            pass
        except Exception:
            pierdute = erori = 1
        while True:
            try:
                cadru = self.coada.get(timeout=0.25)
            except queue.Empty:
                if self.stop.is_set() and self.coada.empty():
                    break
                continue
            t = cadru["t"]
            try:
                intrari.mkdir(parents=True, exist_ok=True)
                fisiere = [int(f.stem) for f in intrari.glob("*.json") if f.stem.isdigit()]
                ultim = max(ultim, max(fisiere, default=0))
                if len(fisiere) >= MAX_CADRE or (ultim and t // MINUT <= ultim // MINUT):
                    pierdute += 1
                else:
                    cadru["pierdute"] += pierdute
                    cadru["creiere"] = parerile(self.dosar.parent, t)      # pe firul acesta, nu în bucla pieței
                    _publica(intrari / f"{t}.json", cadru)
                    ultim = t
            except Exception:
                pierdute += 1
                erori += 1
            try:
                _publica(stare, dict(t=t, ultim=ultim, pierdute=pierdute + self.sarite, erori_disc=erori))
            except Exception:
                erori += 1
            self.coada.task_done()
            if self.stop.is_set() and self.coada.empty():
                break

    def inchide(self):
        self.stop.set()
        self.fir.join(timeout=2)
