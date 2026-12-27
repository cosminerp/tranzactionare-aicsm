"""Cum învață analistul: pentru fiecare unghi, cinci trepte; fiecare treaptă adună sau scade ceva din rezultatul așteptat față de celelalte piețe din aceeași zi. Toate unghiurile se socotesc odată, deci o piață agitată și mare nu e numărată de două ori.
Ține minte numai sume (XX, Xy), deci poate aduna oricâte tranzacții fără să crească. Ce iese e micșorat (MICSORARE), ca un noroc de câteva zile să nu pară o regulă."""
import numpy as np

from ..minim import factori  # noqa: F401 — cum intră părerea lui în mărimi; stă lângă regula mărimilor
from .unghiuri import SEMN, UNGHIURI

TREPTE, MICSORARE, H = 5, 20_000.0, 7
NU = len(UNGHIURI); K = 1 + NU * TREPTE
# Examenul, scris înainte de prima zi pe viu (27.12.2026). Intră în mărimile conturilor numai dacă, pe zile judecate pe viu: sunt cel puțin atâtea; ordinea dată de el se potrivește cu ce a urmat (t pe săptămâni); iar contul prudent, pe hârtie, a câștigat mai mult cu el decât fără el (t pe săptămâni). Iese la fel cum a intrat.
EXAMEN = {"zile": 90, "t_ordine": 2.5, "t_bani": 1.5, "tarie": 0.5}


def trepte(U, semn, praguri):
    """fiecare caz, scris ca treapta lui la fiecare unghi"""
    X = np.zeros((len(U), K)); X[:, 0] = 1.
    for j in range(NU):
        x = U[:, j] * semn if SEMN[j] else U[:, j]; f = np.flatnonzero(np.isfinite(x)); X[f, 1 + j * TREPTE + np.searchsorted(praguri[j], x[f])] = 1.
    return X


def praguri(U):
    return np.array([np.nanquantile(np.concatenate([U[:, j], -U[:, j]]) if SEMN[j] else U[:, j], np.arange(1, TREPTE) / TREPTE) for j in range(NU)])


def rezultate(misc, vol, cost=0.):
    """(LONG, SHORT): cât a adus fiecare, în abateri ale pieței ei, față de media zilei; tăiat la 4, ca o singură piață să nu hotărască singură"""
    a = [np.clip((s * misc - cost) / (vol * H ** .5), -4, 4) for s in (1, -1)]
    return [x - np.nanmean(x) for x in a]


def rezolva(XX, Xy, micsorare=MICSORARE):
    R = np.eye(K) * micsorare; R[0, 0] = 1e-3
    return np.linalg.solve(XX + R, Xy)


def ordine(a, b):
    """cât de bine se potrivește ordinea lui a cu ordinea lui b: 1 = la fel, 0 = deloc, −1 = pe dos"""
    f = np.isfinite(a) & np.isfinite(b)
    if f.sum() < 8:
        return np.nan
    x, y = (np.argsort(np.argsort(q[f], kind="stable"), kind="stable").astype(float) for q in (a, b))
    x, y = x - x.mean(), y - y.mean(); d = float((x @ x) * (y @ y)) ** .5
    return float(x @ y) / d if d else np.nan


def cincimi(U, misc):
    """(sus, jos) pentru fiecare unghi: din piețele zilei cu cele mai mari cifre la el, și din cele cu cele mai mici (câte o cincime), câte la sută au bătut mijlocul zilei. 50 și 50 = unghiul nu spune nimic"""
    bat, o = 100. * (misc > np.nanmedian(misc)), np.full((2, NU), np.nan)
    for j in range(NU):
        f = np.flatnonzero(np.isfinite(U[:, j]) & np.isfinite(misc))
        if len(f) >= 10 and U[f, j].min() < U[f, j].max():
            k = f[np.argsort(U[f, j], kind="stable")]; n = len(f) // 5; o[:, j] = bat[k[-n:]].mean(), bat[k[:n]].mean()
    return o


def t_saptamani(zile, v):
    """t pe medii de câte 7 zile: rezultatele a două zile vecine se suprapun, deci zilele nu se numără fiecare ca o dovadă"""
    z, v = np.asarray(zile), np.asarray(v, float); f = np.isfinite(v); z, v = z[f], v[f]
    if not len(z):
        return None
    w = np.array([v[z // 7 == k].mean() for k in np.unique(z // 7)])
    return float(w.mean() / w.std(ddof=1) * len(w) ** .5) if len(w) > 3 and w.std(ddof=1) > 0 else None
