"""Observatorii: creiere care gândesc pe viu, se văd și sunt măsurate, dar pe care nu le ascultă nimeni. Plasa, rețetele, `acum.npz` și `parere.npz` rămân cele de fără ei, bit cu bit (test).

Un simț e observator când fișa modelului lui are `umbra` = de ce (nu și-a trecut examenul sau nu l-a dat încă); trecerea îi ține părerea departe de straturile 2 și 3.
O legătură sau îndoiala, la fel. În plus, modelul ei e bun numai lângă creierele din care a învățat: `meta.asculta` = {creierul: amprenta fișierului lui}. Dacă pe viu sunt altele, în locul modelului
gândește o regulă fixă, tot ca observator:
  adunarea        ce spune fiecare simț ascultat, fără media lui din ultimele 30 de zile, adunat; toate au aceeași greutate. La examen (1.07–14.10.2026) legăturile învățate nu au bătut-o
  contrazicerea   q = |Σ m| / Σ |m|: 1 = toate simțurile trag în aceeași parte, 0 = se anulează între ele; rămâne q · ce spune legătura
Când un model de observator își trece examenul, noaptea (`crestere/`) îl pune din nou, fără `umbra`: abia atunci e ascultat."""
from __future__ import annotations

import numpy as np

from . import comun as C, indoiala as I, legatura as G

ADUNAREA = {"amprenta": "regula:adunare:1", "text": "adună simplu ce spun simțurile ascultate"}
CONTRAZICEREA = {"amprenta": "regula:contraz:1", "text": "măsoară cât se contrazic simțurile între ele"}
AMPRENTE = {"ceasul": "regula:ceasul:1"}                     # hotărârile fără model al lor care își dau părerea în forma celorlalte: sub numele acesta li se ține scorul


def se_potriveste(Cr, de_acum: dict) -> bool:
    """Modelul (legătură sau îndoială) a învățat chiar din creierele de acum? de_acum = {creierul: amprenta fișierului lui}: toți cei pe care i-ar asculta."""
    a = ((Cr or {}).get("meta") or {}).get("asculta")
    return isinstance(a, dict) and len(a) > 1 and a == de_acum


def parerile(S, c, implicit=None) -> dict:
    """Ce spun simțurile ascultate, fără media lor obișnuită (`legatura.centreaza`)."""
    return G.centreaza(S, c.t, c.clasa, getattr(c, "dreptate", None), implicit)


def adunarea(leg: str, S, c) -> dict:
    """O legătură fără model potrivit: suma părerilor. Aceeași formă ca la `legatura.pas`; nu are `X`, deci pagina nu are ce rețea să deseneze."""
    P = parerile(S, c)
    ok, bun = P["ok"] != 0, np.zeros(P["m"].shape[1:], bool)
    n, h = ok.sum(0), list(C.LEGATURI[leg])
    bun[:, h] = n[:, h] > 0
    pe = lambda x: np.where(bun, x, 0).astype("f4")
    return {"m": pe(P["m"].sum(0)), "ls": pe(np.where(ok, P["ls"], 0).sum(0) / np.maximum(n, 1)), "ok": bun, "greutati": pe(ok / np.maximum(n, 1)), "X": None, "incredere": None}


def contrazicerea(S, legaturi: dict, c) -> dict:
    """Îndoiala fără model potrivit. Unde vorbește un singur simț nu are cu cine să se contrazică: q = 1."""
    m, L = parerile(S, c)["m"], I._impreuna(legaturi, len(c.s))
    tot = np.abs(m).sum(0)
    q = np.where(L["ok"], np.where(tot > 0, np.abs(m.sum(0)) / np.maximum(tot, 1e-12), 1), 0).astype("f4")
    return {"m": q * L["m"], "ls": L["ls"], "ok": L["ok"], "incredere": q, "X": None}


def indoiala(Cr, S, legaturi: dict, c, medii=None) -> dict:
    """Îndoiala învățată, peste legăturile din care a învățat. medii = părerile obișnuite ținute minte de legătura lungă, ca în `legatura.pas`."""
    return I.pas({I.ID: Cr}, parerile(S, c, medii), legaturi, c)


def eticheta(cr) -> str:
    """Cum stă creierul acesta, pe scurt și cinstit; gol cât nu gândește. cr = `trecere.Creier`."""
    if cr.stare != "gandeste":
        return ""
    nu = "Se vede ce crede, nu îl ascultă nimeni."
    if cr.regula:
        return f"Regulă fixă: {cr.regula['text']}. " + (f"Creierul învățat stă deoparte: {cr.de_ce}. " if cr.de_ce else "") + nu
    if cr.umbra:
        return f"Creier învățat; {cr.umbra.split(' (')[0]}. {nu}"
    if cr.strat == 3:
        return {"plasa": "Creier învățat; arată ce ar face dacă ar asculta straturile.", "iesirea": "Regulă fixă; părerea ei ajunge la contul curajos."}.get(cr.id, "Regulă fixă, în probă, fără bani.")
    return "Creier învățat; și-a trecut examenul" + (", legăturile îl ascultă." if cr.strat == 1 else ".")
