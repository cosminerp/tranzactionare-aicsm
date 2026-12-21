"""Regulile din scalp_reguli calculate INCREMENTAL, pe ultima bară completă (mandatul „Tipare” §5; rev. 2 programul 4).
semnale() din studiul în lot omite ultimele două bare ale lotului (ca intrarea teoretică la deschiderea barei următoare să
existe); în flux, regula se cheamă direct pe ultima bară completă, cu aceleași convenții: încălzire 101 bare, stop implicit
2 × ATR când regula nu dă distanță, distanță > 0 și închidere > 0. Pauza de 30 de bare rămâne a apelantului (ca în lot).
Numai trecutul barei i intră (paritatea cu lotul și invarianța la adăugarea viitorului sunt testate). Numai cercetare."""
from __future__ import annotations

from . import scalp_reguli as R

INCALZIRE = 101


def ultima_bara(regula: str, b: "R.Bare", I: "R.Ind | None" = None):
    """→ (sens, distanța) pe bara i = n − 1; (0, None) dacă nu e semnal sau istoricul e prea scurt."""
    i = b.n - 1
    if i < INCALZIRE: return 0, None
    I = I or R.Ind(b)
    d, s = R.REGULI[regula][0](i, b, I)
    if not d: return 0, None
    if s is None:
        a = I.atr[i]
        if not a: return 0, None
        s = 2 * a
    if s <= 0 or b.c[i] <= 0: return 0, None
    return int(d), float(s)


def semnale_flux(regula: str, b: "R.Bare", de_la: int = INCALZIRE, pauza: int = R.PAUZA):
    """Redarea în flux bară cu bară (fiecare pas vede numai prefixul), cu pauza ca în lot. → [(i, sens, distanța)]."""
    out, liber = [], 0
    for k in range(max(de_la, INCALZIRE) + 1, b.n + 1):
        i = k - 1
        if i < liber: continue
        p = R.Bare(b.ts[:k], b.o[:k], b.h[:k], b.l[:k], b.c[:k], b.v[:k], b.pas)
        d, s = ultima_bara(regula, p)
        if d: out.append((i, d, s)); liber = i + pauza
    return out
