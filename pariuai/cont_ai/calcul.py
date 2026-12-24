"""Calculul zilnic, în proces separat (python -m pariuai.cont_ai.calcul <intrare.json> <iesire.json>): aduce datele, cheamă sursele, dă multiplicatorii. Nu deschide registrul contului.
Coduri de ieșire: 0 gata, 3 fereastra orei s-a terminat (se reia la ora următoare), 1 eroare."""
import json
import sys
import threading
import time
from pathlib import Path

import numpy as np

from . import date as D, m2 as M2, ponderi, surse
from .regula import DOSAR, P
from ..model_zilnic import univers


def multiplicatori(a) -> dict:
    """a: zi, m, familii, parti (0 = nu e în cont), exercitiu {id: [[zi, randament]]}, expunere {id: [[zi, expunere]]}, direct, levier. Istoricul înghețat + zilele de exercițiu."""
    I = json.loads((DOSAR / "istoric_surse.json").read_text(encoding="utf-8")); ids = list(a["m"]); z0 = min((I[k]["de_la"] for k in ids if k in I), default=a["zi"]); n = a["zi"] - z0; R, E = np.full((n, len(ids)), np.nan), np.full((n, len(ids)), np.nan)
    for j, k in enumerate(ids):
        x = I.get(k)
        if x:
            i = x["de_la"] - z0; L = min(len(x["net"]), n - i); R[i:i + L, j], E[i:i + L, j] = x["net"][:L], x["expunere"][:L]
        for M, S in ((R, a["exercitiu"].get(k, [])), (E, a["expunere"].get(k, []))):
            for z, v in S:
                if z0 <= z < a["zi"]:
                    M[z - z0, j] = v
    for k, v in P["vol_marime"].items():                       # o sursă socotită mai agitată decât se vede în ultimele luni: randamentele ei se lărgesc numai pentru mărime
        if k in ids:
            j = ids.index(k); h = R[np.isfinite(R[:, j]), j]; s = max(ponderi._sd(h[-P["vol_zile"]:]), P["podea"] * ponderi._sd(h)) * ponderi.AN
            R[:, j] *= v / s if 0 < s < v else 1.0
    fa, pa = [a["familii"][k] for k in ids], [a["parti"][k] for k in ids]
    if a["direct"]:
        m = ponderi.de_la_istoric(list(range(z0, a["zi"])), R, E, fa, pa, a["tinta_vol"], a["levier"])
    else:
        e = np.nan_to_num(E[-60:]).mean(0) if n else np.zeros(len(ids)); m = np.array([a["m"][k] for k in ids]); t = ponderi.tinta(R, fa, pa, a["tinta_vol"])
        m = ponderi.muta(m, t, e, a["levier"]) if a["joi"] else np.where(np.array(pa) > 0, m, 0.0)
    return {k: float(x) for k, x in zip(ids, m)}


class Alaturi(threading.Thread):
    """Datele Binance ale modelului 2 vin în același timp cu lumânările Kraken: amândouă numai așteaptă rețeaua."""

    def __init__(self, f):
        super().__init__(daemon=True); self.f, self.r, self.ex = f, None, None; self.start()

    def run(self):
        try:
            self.r = self.f()
        except Exception as ex:  # noqa: BLE001 — se vede la gata()
            self.ex = ex

    def gata(self):
        self.join()
        if isinstance(self.ex, D.PreaTarziu):
            raise self.ex
        return self.r if self.ex is None else f"{type(self.ex).__name__}: {self.ex}"


def calculeaza(a, kraken=D._kraken, binance=D._binance, dormi=time.sleep, ceas=time.time, http=M2._http) -> dict:
    zi, db = a["zi"], a["db"]; fise = D.contracte(kraken); sim = sorted(s for s in fise if univers.motiv(s) is None); eroare_b, harta = None, {}
    if "finantare" in a["carti"]:                              # întâi lista Binance, cât prețurile Kraken primite sunt proaspete
        try:
            harta = D.contracte_binance({s: p for s, p in a["preturi"].items() if s in sim}, binance)
        except Exception as ex:  # noqa: BLE001 — finanțarea rămâne fără date noi, celelalte surse merg
            eroare_b = f"Binance nu răspunde ({type(ex).__name__})"
    eroare_2, fir, dosar2 = None, None, Path(db).parent / "model2"
    if "model2" in a["carti"]:
        try:
            z0 = M2.capat(M2.istoricul(dosar2)); M2.noteaza_spread(db, zi, a["spreaduri"]); fir = Alaturi(lambda: M2.adu(db, zi, z0, a["pana_la"], http, dormi, ceas))
        except ValueError as ex:
            eroare_2 = str(ex)
    lipsa = D.lumanari(db, zi, sim, a["pana_la"], kraken, dormi, ceas); eroare_2 = fir.gata() if fir else eroare_2
    if fir and eroare_2 and a.get("reia"):                      # modelul 2 își pierde rostul dacă întârzie: până la ora dată se mai încearcă, apoi se alege fără el
        raise RuntimeError(eroare_2)
    if harta:
        d = D.pregateste(db, zi, a["spreaduri"], fise, a["spreaduri"]); eroare_b = D.finantare(db, zi, sorted(set(d["eligibile"]) | (set(a["carti"]["finantare"]["ponderi"]) & set(fise)) | {"PF_XBTUSD"}), harta, a["pana_la"], binance, dormi, ceas)
    d = D.pregateste(db, zi, a["spreaduri"], fise, a["spreaduri"]); R = {}
    if "model2" in a["carti"]:
        try:
            d["model2"] = {"eroare": eroare_2} if eroare_2 else M2.pentru_calcul(dosar2, db, zi)
        except Exception as ex:  # noqa: BLE001 — modelul căzut nu oprește celelalte surse
            d["model2"] = {"eroare": f"{type(ex).__name__}: {ex}"}
    for k, carte in a["carti"].items():
        try:
            R[k] = surse.calculeaza(k, d, zi, carte)
        except Exception as ex:  # noqa: BLE001 — o sursă căzută nu le oprește pe celelalte
            R[k] = {"fel": "eroare", "motiv": (eroare_b if k == "finantare" and eroare_b else f"{type(ex).__name__}: {ex}")[:200]}
    folosite = {s for r in R.values() for s in r.get("ponderi", {})} | {s for c in a["carti"].values() for s in c["ponderi"]} | set(d["eligibile"])
    return {"zi": zi, "surse": R, "m": multiplicatori(a), "piete": {s: d["piete"][s] for s in sorted(folosite) if s in d["piete"]}, "contracte": fise, "regim": d["regim"], "lipsa": lipsa, "eligibile": len(d["eligibile"])}


def main(intrare, iesire, **k) -> int:
    from . import amprenta
    a = json.loads(Path(intrare).read_text(encoding="utf-8"))
    if a.get("amprenta") not in (None, amprenta()):             # o actualizare e în curs: aplicația pornită are altă regulă decât fișierele de pe disc
        print("codul de pe disc are altă regulă decât aplicația pornită; se reia la ora următoare", file=sys.stderr); return 3
    try:
        r = calculeaza(a, **k)
    except D.PreaTarziu as ex:
        print(ex, file=sys.stderr); return 3
    tmp = Path(iesire).with_suffix(".tmp"); tmp.write_text(json.dumps(r, ensure_ascii=False, allow_nan=False), encoding="utf-8"); tmp.replace(iesire); return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
