"""PROVIZORIU, până vine varianta agentului CONVINGERE (aceleași nume și semnături): cât punem într-o tranzacție și cu ce levier.

Kelly pe rezultat normal: partea din cont expusă = câștigul așteptat net / varianță, înmulțită cu îndrăzneala; câștigul așteptat se micșorează după câtă dovadă are sursa."""
from __future__ import annotations

import math
from dataclasses import dataclass

KELLY = {1: 0.25, 2: 0.5, 3: 1.0, 4: 1.5, 5: 2.0}


@dataclass
class Oportunitate:
    jucator: str
    piata: str
    sens: int                            # +1 LONG, −1 SHORT
    t_ms: int
    mu_pb: float                         # câștigul așteptat NET de costuri
    sd_pb: float                         # abaterea rezultatului
    orizont_s: float
    stop_pb: float
    tinta_pb: float | None = None
    valabil_ms: int = 1000               # cât e valabilă intrarea
    intrare: str = "imediat"             # sau „asteptare”
    pret_max: float | None = None        # cel mai prost preț acceptat la intrare
    usd_max: float | None = None         # cât duce lichiditatea
    n_dovezi: int = 0
    t_sursa: float | None = None         # t statistic al sursei
    de_ce: str = ""


def siguranta(mu_pb: float, sd_pb: float) -> float:
    """Probabilitatea calculată ca rezultatul să fie pe plus."""
    return 0.5 * (1 + math.erf(mu_pb / max(sd_pb, 1e-9) / math.sqrt(2)))


def hotaraste(op, cont, indrazneala: int, calibrare=None) -> dict:
    """`cont` are `valoare`, `marja_libera`, `levier_max(piata)`. usd = 0 dacă nu merită."""
    s = 1.0 if op.t_sursa is None else max(0.0, 1 - 1 / max(op.t_sursa, 1e-9) ** 2) if op.t_sursa > 1 else 0.0
    mu = op.mu_pb * s * (op.n_dovezi / (op.n_dovezi + 100.0))
    gol = {"usd": 0.0, "levier": 0.0, "marja_usd": 0.0, "risc_pct": 0.0, "siguranta_pct": round(100 * siguranta(mu, op.sd_pb), 1), "taiat_de": None}
    if mu <= 0 or op.sd_pb <= 0 or cont.valoare <= 0:
        return gol
    lev_max = cont.levier_max(op.piata)
    lev = max(1.0, min(lev_max, 1e4 / (2.5 * max(op.stop_pb, 1.0) + 50)))      # lichidarea să vină mult după stop
    usd, taiat = KELLY[int(indrazneala)] * cont.valoare * mu * 1e4 / op.sd_pb ** 2, None
    for prag, nume in ((op.usd_max, "lichiditate"), (cont.marja_libera * lev, "marja"), (cont.valoare * lev, "levier")):
        if prag is not None and usd > prag:
            usd, taiat = max(prag, 0.0), nume
    if usd < 10:
        return gol
    return {**gol, "usd": usd, "levier": round(lev, 1), "marja_usd": usd / lev, "risc_pct": round(100 * usd * op.stop_pb / 1e4 / cont.valoare, 2), "taiat_de": taiat}


def putere_portofoliu(medie_zi: float, abatere_zi: float, n_zile: int, **_k) -> float:
    """Multiplicatorul Kelly al unui portofoliu cu media și abaterea zilnică date (fracții din cont la mărimea 1), micșorat după câte zile le susțin."""
    if n_zile < 5 or abatere_zi <= 0 or medie_zi <= 0:
        return 0.0
    return medie_zi / abatere_zi ** 2 * n_zile / (n_zile + 60.0)
