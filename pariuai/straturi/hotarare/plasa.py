"""Partea și adâncimea: aceeași plasă ca a Verei (g1: cât vine la fiecare lățime × scorul ei pe 14 zile), la care se adaugă părerea straturilor. Câștigul așteptat al fiecărei lățimi, pe un USD
umplut, crește cu jumătate din mișcarea așteptată dacă e de partea ordinului și scade cu la fel dacă e împotrivă. Singură nu aduce nimic; împreună cu ieșirea, da: ce se umple e ce merită ținut.
Fără părere, ordinele sunt exact cele de azi. Arată numai ce ar pune; ordinele le pune contul curajos."""
from __future__ import annotations

import numpy as np

from ...creiere import intrari as I, retea as RC
from ...oracol.unelte import cate
from . import parere

ID, NUME = "plasa", "Plasa"
CE = "de ce parte și cât de adânc stau ordinele care așteaptă"
MU_E = 0.5                                                   # cât din părere intră în câștigul unui USD umplut (aceeași ca `mu_e` din Arenă)
Q, PE_PARTE, MINIM, SPREAD_MIN = 1000.0, 15000.0, 10.0, 5.0  # treapta 3: USD pe ordin, USD pe o parte (ordine și stoc la un loc); sub 5 pb spread nu se stă
RETELE = ("rata", "castig", "suma")
_tinut: dict = {}


def model_creiere(Cr) -> dict:
    """Creierul plasei, din forma straturilor în forma pe care o socotește `creiere/retea.py`."""
    if _tinut.get("id") != id(Cr):
        P = Cr["parti"]["rata"]
        ix = np.array([I.IX[n] for n in P["intrari"]])
        m = {"ix": ix, "med": P["med"], "ab": P["ab"], "q_usd": float(Cr["meta"]["q_usd"]), "piete": np.asarray(Cr["meta"]["piete"], str), **{ce: Cr["parti"][ce]["retele"] for ce in RETELE}}
        _tinut.update(id=id(Cr), m=m, Cr=Cr)
    return _tinut["m"]


def valoare(model, X, mu=None) -> tuple:
    """(brațul [M, 2] sau −1, prețul primului USD, suma obișnuită a unei umpleri, câștigul așteptat pb) pentru X [M, 2, 89]; mu [M] = părerea în pb sau None."""
    _v, r, e, u = RC.valori(model, X)
    if mu is not None:
        e = e + MU_E * (np.asarray(mu, float)[:, None] * np.array([1.0, -1.0]))[..., None]
    v = r * e * 1e-4
    k = v.argmax(-1)
    ia = lambda a: np.take_along_axis(a, k[..., None], -1)[..., 0]
    v, u, e = ia(v), ia(u), ia(e)
    return np.where(v > 0, k, -1), np.where(v > 0, v / u, 0.0), u, e


def ordine(model, X, bune, mu=None, stoc=(0.0, 0.0)) -> tuple:
    """(lățimea pb [M, 2], USD [M, 2], câștigul așteptat pb [M, 2]): ordinele de intrare LONG și SHORT sub plafonul pe parte."""
    k, pret, suma, e = valoare(model, X, mu)
    S, sigma = 10 * np.exp(X[:, 0, I.IX["ln_S"]]), 10 * np.exp(X[:, 0, I.IX["ln_sigma"]])
    da = bune & (S >= SPREAD_MIN)
    usd = np.stack([RC.imparte(np.where(da & (k[:, s] >= 0), pret[:, s], 0.0), suma[:, s], np.where(da, Q, 0.0), PE_PARTE - stoc[s], MINIM) for s in (0, 1)], 1)
    w = S[:, None] / 2 + np.array(I.BRATE)[np.maximum(k, 0)] * sigma[:, None]
    return np.where(usd > 0, w, np.nan), usd, e


def pas(modele, S, L, c):
    if ID not in modele or c.ordine is None:
        return None
    X, ok = c.ordine
    m = model_creiere(modele[ID])
    bune = np.asarray(ok, bool) & np.isfinite(X).all((1, 2)) & np.isin([p["simbol"] for p in c.piete], m["piete"])
    X = np.nan_to_num(X)
    mu = parere.acum(c, modele["iesirea"]["parti"]["multime"])["mu"] if "iesirea" in modele else np.zeros(len(X))
    w0, u0, _ = ordine(m, X, bune)
    w1, u1, e1 = ordine(m, X, bune, mu)
    rand, schimbate = [], 0
    for i, s in zip(*np.nonzero((u0 > 0) | (u1 > 0))):
        alt = abs(u1[i, s] - u0[i, s]) > 1 or (u0[i, s] > 0 and u1[i, s] > 0 and abs(w1[i, s] - w0[i, s]) > .05)
        schimbate += alt
        if u1[i, s] > 0:
            r = {"piata": int(i), "parte": 1 - 2 * int(s), "fapta": "asteapta", "pb": float(w1[i, s]), "usd": float(u1[i, s]), "asteptat_pb": float(e1[i, s])}
            if alt:
                r.update(fara_pb=float(w0[i, s]) if u0[i, s] > 0 else None, fara_usd=float(u0[i, s]))
            rand.append(r)
    motive = {int(i): "părerea e împotriva ordinului de azi" for i in np.flatnonzero(((u0 > 0) & ~(u1 > 0)).any(1))}
    n = int((u1 > 0).sum())
    return {"mod": "umbra", "text": f"ar pune {cate(n, 'ordin', 'ordine')}, cu {f'{u1.sum():,.0f}'.replace(',', '.')} USD; {schimbate} altfel decât fără straturi", "randuri": sorted(rand, key=lambda r: -r["usd"]), "motive": motive}


def model_din_fabrica(cale, cale_noua, **meta) -> dict:
    """Trece un creier din fabrică (`creiere/*.npz`, sau din Arenă prin `minte.spre_fabrica`) în forma straturilor, ca pagina să îl deseneze la fel ca pe celelalte."""
    from .. import retea as R
    m = RC.incarca(cale) if not isinstance(cale, dict) else cale
    nume, grup = [I.NUME[i] for i in m["ix"]], {i: g for g, L in I.GRUPURI.items() for i in L}
    iesiri = {"rata": "cat_vine", "castig": "castig", "suma": "suma"}
    parti = {ce: R.parte(nume, [grup[int(i)] for i in m["ix"]], m["med"], m["ab"], m[ce], h=range(5), iesiri=[f"{iesiri[ce]}_k{k:g}" for k in I.BRATE]) for ce in RETELE}
    Cr = R.creier(ID, "hotarare", parti, q_usd=float(m["q_usd"]), piete=[str(p) for p in m["piete"]], **meta)
    R.salveaza(cale_noua, Cr)
    return Cr
