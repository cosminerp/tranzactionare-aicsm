"""Scara Arenei: cine are voie sus.

Fiecare jucător e judecat numai pe zile pe care nu le-a văzut: nici la învățat, nici când a fost ales, nici ziua de lângă ele. Se judecă în condiții aspre (o parte din umpleri nu vin, prețurile sunt puțin
stricate), de trei ori, cu alt zar. Doi jucători stau mereu în joc: Martorul, care nu face nimic (0 USD, mereu), și Bătrânul (regula R5).

Regula, scrisă înainte de prima întrecere:
  1. sus nu urcă nimeni care nu îl bate pe Martor: câștig pe plus cu t de cel puțin 2, pe cel puțin 20 de zile. Dacă nu îl bate nimeni, treapta de sus rămâne GOALĂ;
  2. un creier stă deasupra Bătrânului numai dacă îl bate, pe aceleași zile, cu un t care crește cu numărul creierelor judecate (din multe încercări, una iese bine și din noroc), și rămâne pe plus fără cele
     mai bune trei zile ale lui;
  3. în zilele de prăbușire nu are voie să fie lichidat și nici să piardă cu peste un sfert mai mult decât Bătrânul."""
from __future__ import annotations

from statistics import NormalDist

import numpy as np

from . import motor as Mo

ASPRU = dict(rateaza=.35, zgomot=2.0, scara_q=.8)            # pe registrul adevărat s-au prins între 0,5 și 0,87 din umplerile simulatorului
ZARURI, ZILE_MIN, T_MARTOR, PRABUSIRE = (1, 2, 3), 20, 2.0, 1.25
MARTOR, BATRAN = "martorul", "batranul"


def nw(x, L=3):
    """(media, t) cu eroare Newey-West: zilele vecine seamănă între ele."""
    x = np.asarray(x, float)
    n = len(x)
    if n < 5:
        return (float(x.mean()) if n else 0.0), 0.0
    e = x - x.mean()
    v = e @ e / n
    for i in range(1, L + 1):
        v += 2 * (1 - i / (L + 1)) * (e[i:] @ e[:-i]) / n
    return float(x.mean()), float(x.mean() / np.sqrt(max(v, 1e-18) / n))


def ro(x, z=1) -> str:
    return f"{x:.{z}f}".replace(".", ",").replace("-", "−")


def prag(n_creiere: int) -> float:
    """t-ul cerut față de Bătrânul când se judecă n creiere deodată (Bonferroni, 5% la două capete); niciodată sub 2."""
    return max(2.0, NormalDist().inv_cdf(1 - .025 / max(n_creiere, 1)))


def zile_nevazute(T0, nz, vazut, pauza=1):
    """Zilele lumii (indici) care nu ating, nici cu `pauza` zile, ce a văzut jucătorul: vazut = [(secunda de început, secunda de sfârșit)]."""
    z = []
    for i in range(nz):
        a, b = T0 + (i - pauza) * 86400, T0 + (i + 1 + pauza) * 86400
        if all(b <= x or a >= y for x, y in vazut):
            z.append(i)
    return z


def traieste_pe(L, hotarari, zile, stres=ASPRU, zaruri=ZARURI, **kw):
    """Câștigul pe fiecare zi cerută, media zarurilor; `hotarari` = Creier, matrice de hotărâri gata făcute sau None (Martorul). Întoarce (pe zile, cea mai rea oră, umpleri pe zi, lichidări)."""
    from .invatare import bucati
    if hotarari is None:
        return np.zeros(len(zile)), 0.0, 0.0, 0
    o, ora, um, lich = np.zeros(len(zile)), 0.0, 0.0, 0
    kw = {"mm": .05, **kw}
    for s in zaruri:
        p = 0
        for a, b in bucati(zile, 10 ** 6):
            cr, dat = (hotarari, None) if isinstance(hotarari, Mo.Creier) else (None, hotarari)
            r = Mo.traieste(L, cr, a, b, dat=dat, samanta=s, **stres, **kw)
            o[p:p + b - a] += r["zile"] / len(zaruri)
            p += b - a
            ora, um, lich = min(ora, r["ora_rea"]), um + r["umpleri"] / len(zaruri), lich + (r["lichidat_la"] >= 0)
    return o, ora, um / max(len(zile), 1), lich


def urca(J, n_creiere=None) -> dict:
    """J: [{"id", "nume", "fel": "martor" | "regula" | "creier", "zile": {ziua epoch: USD}, "prabusiri": {eticheta: USD}, "lichidari": n, …}]. Întoarce scara, gata de scris."""
    B = next(j for j in J if j["id"] == BATRAN)
    n_cr = max(sum(j["fel"] == "creier" and len(j["zile"]) >= ZILE_MIN for j in J), 1) if n_creiere is None else n_creiere      # câte se judecă de-adevărat: cele cu destule zile
    pr, T = prag(n_cr), []
    for j in J:
        z = sorted(j["zile"])
        x = np.array([j["zile"][d] for d in z])
        r = {k: j[k] for k in ("id", "nume", "fel")} | {"zile": len(z)}
        r["usd_zi"], r["t_martor"] = nw(x) if len(z) else (0.0, 0.0)
        com = [d for d in z if d in B["zile"]]
        d = np.array([j["zile"][k] - B["zile"][k] for k in com])
        r["fata_de_batran"], r["t_batran"] = nw(d) if len(com) else (0.0, 0.0)
        r["fara_3_zile"] = float(np.sort(d)[:-3].mean()) if len(d) > 5 else None
        r["nota"] = r["fata_de_batran"] - (abs(r["fata_de_batran"] / r["t_batran"]) if r["t_batran"] else 0.0)      # media minus o eroare standard
        pb = [(v, B.get("prabusiri", {}).get(k)) for k, v in j.get("prabusiri", {}).items()]
        r["prabusiri_bine"] = not j.get("lichidari") and all(v >= min(PRABUSIRE * w, w - 50) for v, w in pb if w is not None)
        r["bate_martorul"] = j["fel"] != "martor" and len(z) >= ZILE_MIN and r["usd_zi"] > 0 and r["t_martor"] >= T_MARTOR
        r["bate_batranul"] = j["fel"] == "creier" and r["bate_martorul"] and r["fata_de_batran"] > 0 and r["t_batran"] >= pr and (r["fara_3_zile"] or 0) > 0 and r["prabusiri_bine"]
        r.update({k: v for k, v in j.items() if k in ("ora_rea", "umpleri_zi", "lichidari", "nascut_la")})
        T.append(r)
    T.sort(key=lambda r: (r["bate_batranul"], r["bate_martorul"], r["nota"] if r["fel"] == "creier" else 0.0), reverse=True)
    sus = next((r for r in T if r["bate_batranul"]), None) or next((r for r in T if r["id"] == BATRAN and r["bate_martorul"]), None)
    if sus is None:
        de_ce = "Treapta de sus e goală: nimeni nu îl bate încă pe Martorul care nu face nimic" + ("" if any(r["zile"] >= ZILE_MIN for r in T if r["fel"] != "martor") else f", fiindcă nimeni nu are {ZILE_MIN} de zile nevăzute") + "."
    elif sus["id"] == BATRAN:
        de_ce = f"Sus e Bătrânul: niciun creier nu îl bate cu destulă siguranță pe zile nevăzute (cer t de cel puțin {ro(pr)} la {'un creier' if n_cr == 1 else f'{n_cr} creiere'})."
    else:
        de_ce = f"Sus e {sus['nume']}: pe {sus['zile']} de zile nevăzute aduce cu {ro(sus['fata_de_batran'])} USD pe zi mai mult decât Bătrânul (t {ro(sus['t_batran'])}, cerut {ro(pr)})."
    return {"sus": sus["id"] if sus else None, "de_ce": de_ce, "prag_t": round(pr, 2), "trepte": T}
