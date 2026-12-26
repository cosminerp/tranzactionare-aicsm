"""Zilele vii, păstrate de procesul viu pentru noapte, din ce are deja în memorie. Nicio descărcare, nicio cerere în plus.

`noapte/zile/intrari/AAAA-LL-ZZ.npz`: din sfert în sfert de oră (grila de învățat), chiar intrările pe care le-a văzut fiecare simț (`X`, `Xf`, `ok`), cu amprenta lor. Noaptea învață și judecă din ele, deci ce s-a
    învățat și ce se vede pe viu nu se pot despărți. Ziua de azi stă în bucăți (`AAAA-LL-ZZ/HHMM.npz`); prima bucată a zilei următoare o leagă.
`noapte/zile/bare/AAAA-LL-ZZ.npz`: barele de 5 minute ale zilei încheiate, toate piețele, în unitățile arhivei T1, plus decontările. Din ele se fac țintele; și, dacă un simț își schimbă intrările, tot din ele se
    pot face din nou rândurile lui.
De la 24.12.2026 încolo. Ce a fost între 23.11 și 23.12 nu se scrie: luna aceea e închisă."""
from __future__ import annotations

import shutil
import time
from pathlib import Path

import numpy as np

from .. import comun as K, retea as R, simturi
from ..bare_vii import BARA, TIPURI

VERSIUNE = 1
PLINA, RABDARE_ZILE = 0.98, 3                                # o zi se scrie când se știu aproape toate barele ei; după trei zile, așa cum e
ALTUNDEVA = ("ordine",)                                      # intrările lui Kraken se păstrează deja, brute, în `kraken/` (scor.IntrariKraken)
MINUT_BARE = 1200                                            # la 20 de minute după fiecare oră se vede dacă a rămas vreo zi nescrisă

_zi = lambda t: time.strftime("%Y-%m-%d", time.gmtime(int(t)))


def listele(modul) -> dict:
    """{partea: numele intrărilor}, cu cele din rezervă la urmă, dacă simțurile au așa ceva (`simturi.toate`)."""
    f = getattr(simturi, "toate", None)
    return f(modul) if f else modul.INTRARI


def amprenta(modul) -> str:
    """Ce înseamnă intrările unui simț: numele, ordinea și unitățile lor, la amândouă părțile."""
    V, L = getattr(modul, "VALORI", None) or {}, listele(modul)
    return "-".join(R.amprenta_intrarilor(R.fise_intrari(L.get(p) or [], V.get(p)))[:16] for p in ("propriu", "factor"))


class Arhiva:
    def __init__(self, dosar, simboluri, noteaza=print):
        self.d, self.simboluri, self.noteaza, self.spus = Path(dosar) / "noapte" / "zile", list(simboluri), noteaza, set()

    def pas(self, c, trecere, cinci, finantare, umplut=True):
        """Chemată după fiecare minut. O greșeală de aici se spune o dată și nu oprește nimic."""
        for f, *a in ((self.intrari, c, trecere),) if c.t % K.PAS_S == 0 and c.t >= K.T_VIU else ():
            self._incearca(f, *a)
        if c.t % 3600 == MINUT_BARE:
            self._incearca(self.bare, c.t, cinci, finantare, umplut)

    def _incearca(self, f, *a):
        try:
            f(*a)
        except Exception as e:  # noqa: BLE001
            m = f"zilele nopții ({f.__name__}): {type(e).__name__}: {str(e)[:160]}"
            if m not in self.spus:
                self.spus.add(m)
                self.noteaza(m)

    # ---------- ce a văzut fiecare simț ----------
    def intrari(self, c, trecere):
        d, cine = {}, []
        for cr in trecere.simturi:
            m = cr.modul
            if m is None or cr.id in ALTUNDEVA or not isinstance(getattr(m, "INTRARI", None), dict):
                continue
            X, Xf, ok = cr.X, cr.Xf, None if cr.X is None else np.isfinite(cr.X).any(1)
            if X is None:                                    # fără model (sau cu unul vechi) nu i s-au cerut intrările: noaptea are nevoie de ele ca să-i facă unul
                try:
                    x = m.intrari(c)
                except Exception:  # noqa: BLE001 — dacă nu merge, o spune trecerea
                    continue
                if x is None:
                    continue
                X, Xf, ok = np.concatenate([np.asarray(x[k], "f4") for k in ("X", "rezerva") if x.get(k) is not None], 1), x.get("Xf"), np.asarray(x["ok"]) != 0
                ok = ok if ok.ndim == 1 else ok.any(1)
            if not ok.any() or X.shape[1] != len(listele(m)["propriu"]):      # coloane fără nume: mai bine nimic decât altceva decât scrie amprenta
                continue
            cine.append((cr.id, amprenta(m)))
            d[f"X_{cr.id}"], d[f"ok_{cr.id}"] = np.where(ok[:, None], X, np.nan).astype("f2")[None], ok.astype("u1")[None]
            if Xf is not None:
                d[f"Xf_{cr.id}"] = np.asarray(Xf, "f2")[None]
        if not cine:
            return
        z = time.gmtime(c.t)
        K.scrie_npz(self.d / "intrari" / _zi(c.t) / time.strftime("%H%M.npz", z), {"versiune": VERSIUNE, "t": np.array([c.t], "i8"), "piete": np.array(self.simboluri), "simturi": np.array([i for i, _ in cine]), "amprente": np.array([a for _, a in cine]), **d})
        self._leaga(_zi(c.t))

    def _leaga(self, azi):
        """Bucățile zilelor încheiate, într-un singur fișier. Dacă în zi s-au schimbat piețele, simțurile sau intrările lor, câte unul pentru fiecare formă (`_2`, `_3`…)."""
        for d in sorted(x for x in (self.d / "intrari").glob("20??-??-??") if x.is_dir() and x.name < azi):
            G: dict = {}
            for f in sorted(d.glob("*.npz")):
                x = citeste(f)
                if x is not None:
                    G.setdefault((tuple(x["piete"]), tuple(x["simturi"]), tuple(x["amprente"]), tuple(sorted(x))), []).append(x)
            for i, L in enumerate(G.values()):
                fixe = ("versiune", "piete", "simturi", "amprente")
                K.scrie_npz(self.d / "intrari" / f"{d.name}{f'_{i + 1}' if i else ''}.npz", {**{k: L[0][k] for k in fixe}, **{k: np.concatenate([x[k] for x in L]) for k in L[0] if k not in fixe}})
            shutil.rmtree(d, ignore_errors=True)

    # ---------- barele zilelor încheiate ----------
    def bare(self, t, cinci, finantare, umplut=True):
        """Prima zi încheiată care nu e scrisă încă (una la fiecare chemare, ca minutul să nu țină mult)."""
        azi = int(t) // K.ZI
        for z in range(max(K.T_VIU // K.ZI, azi - 30), azi):
            f = self.d / "bare" / f"{_zi(z * K.ZI)}.npz"
            if f.exists():
                continue
            i, k = cinci.rand(np.arange(z * 288, (z + 1) * 288))
            if not k.all():
                continue
            ok = cinci.A["ok"][i] > 0
            vii = ok.any(0)
            if not vii.any() or ((not umplut or np.median(ok[:, vii].mean(0)) < PLINA) and azi - z < RABDARE_ZILE):
                continue
            F = [np.asarray(x, "f8").reshape(-1, 3) for x in finantare]
            F = [x[(x[:, 0] >= z * K.ZI - 1) & (x[:, 0] < (z + 1) * K.ZI - 1)] for x in F]
            K.scrie_npz(f, {"versiune": VERSIUNE, "t0": z * K.ZI, "piete": np.array(self.simboluri), **{x: np.array(cinci.A[x][i]) for x in TIPURI}, "fin": np.concatenate(F) if F else np.zeros((0, 3)), "fin_n": np.array([len(x) for x in F], "i4")})
            return f


# ---------- citirea ----------
def citeste(f):
    try:
        with np.load(f, allow_pickle=False) as z:
            return {k: z[k] for k in z.files} if int(z["versiune"]) == VERSIUNE else None
    except (OSError, ValueError, KeyError, EOFError):
        return None


def zilele(dosar, ce) -> list:
    """[(ziua „AAAA-LL-ZZ”, fișierul)], în ordine. ce = „intrari” sau „bare”."""
    return [(f.stem[:10], f) for f in sorted((Path(dosar) / "zile" / ce).glob("20??-??-??*.npz"))]


assert BARA * 288 == K.ZI
