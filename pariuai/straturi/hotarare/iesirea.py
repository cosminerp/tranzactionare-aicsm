"""Ieșirea: cât ținem o poziție după ce ordinul din plasă s-a umplut. De aici vin banii: așteptarea nu costă comision.

Regula, în fiecare minut, pentru fiecare poziție:
  * părerea (parere.py) e de partea poziției: ordinul de ieșire se retrage, poziția așteaptă;
  * altfel ordinul de ieșire stă în repaus, la 3 jumătăți din spreadul obișnuit de prețul corect, și se strânge drept la prețul corect în două ore de la umplere;
  * după 24 de ore se închide imediat, ca azi.
Fără părere (m = 0 sau ok = 0) rămâne numai ordinul mai îndepărtat. Cifrele (Arena, 15.10–22.11.2026, condiții aspre): ordinul mai îndepărtat singur +11,5 USD/zi peste nou-născut (t 3,0)."""
from __future__ import annotations

import numpy as np

from .. import comun as C
from . import parere

ID, NUME = "iesirea", "Ieșirea"
CE = "cât ținem o poziție după ce ordinul din plasă s-a umplut"
SPREADURI, STRANS_MIN = 3.0, 120.0                           # la câte jumătăți de spread pornește ordinul de ieșire și în câte minute ajunge la prețul corect
ORIZONT_MIN, CEL_MULT = 240, 40


def distanta(jumatate_pb, varsta_min):
    """La câți pb de prețul corect stă ordinul de ieșire."""
    return SPREADURI * np.asarray(jumatate_pb, float) * np.clip(1 - np.asarray(varsta_min, float) / STRANS_MIN, 0, 1)


def hotaraste(mu_pb, parte, jumatate_pb, varsta_min) -> tuple:
    """O poziție (parte: 1 LONG, −1 SHORT): (așteaptă?, la câți pb stă ordinul de ieșire; None când e retras)."""
    if mu_pb * parte > 0:
        return True, None
    return False, float(distanta(jumatate_pb, varsta_min))


def pas(modele, S, L, c):
    """`c.pozitii`, dacă există: pozițiile deschise ale plasei [{"piata", "parte", "usd", "varsta_min", "pb", "jumatate_pb"}]. Fără ele se arată ce ar face cu o poziție de fiecare parte."""
    if ID not in modele:
        return None
    o = parere.acum(c, modele[ID]["parti"]["multime"])
    mu, ok = o["mu"], o["ok"]
    poz = getattr(c, "pozitii", None)
    rand = []
    if poz is None:
        for i in np.argsort(-np.abs(mu))[:CEL_MULT]:
            if mu[i] != 0:
                rand.append({"piata": int(i), "parte": 1 if mu[i] > 0 else -1, "fapta": "tine", "asteptat_pb": float(abs(mu[i])), "tine_min": ORIZONT_MIN})
        n = (int((mu > 0).sum()), int((mu < 0).sum()))
        text = f"o poziție LONG ar aștepta pe {n[0]} piețe, una SHORT pe {n[1]}; restul ies la {SPREADURI:g} jumătăți de spread, strânse în două ore"
    else:
        tine = 0
        for p in poz:
            i = int(p["piata"])
            asteapta, la = hotaraste(float(mu[i]), int(p["parte"]), float(p.get("jumatate_pb") or 0.0), float(p.get("varsta_min") or 0.0))
            tine += asteapta
            rand.append({"piata": i, "parte": int(p["parte"]), "fapta": "tine" if asteapta else "inchide", "usd": p.get("usd"), "pb": p.get("pb"), "asteptat_pb": float(mu[i] * p["parte"]), "tine_min": ORIZONT_MIN if asteapta else None, "ordin_la_pb": la})
        text = f"{tine} din {len(poz)} poziții așteaptă; celelalte ies cu ordin în repaus" if poz else "nicio poziție deschisă"
    m = np.zeros((len(mu), C.H), "f4")                       # părerea în forma celorlalte creiere (în abateri, la 240 de minute), ca să se poată păstra și judeca pe viu la fel
    bun = np.zeros((len(mu), C.H), bool)
    bun[:, parere.H240] = ok & (o["s240"] > 0)
    m[:, parere.H240] = np.where(bun[:, parere.H240], mu / np.where(o["s240"] > 0, o["s240"], 1), 0)
    r = {"mod": "umbra", "text": text, "randuri": rand, "mu_pb": mu, "m": m, "ls": np.zeros_like(m), "ok": bun}
    if not ok.any():
        r["text"] = "niciun simț nu are date acum: ieșirea rămâne cea de azi"
    return r
