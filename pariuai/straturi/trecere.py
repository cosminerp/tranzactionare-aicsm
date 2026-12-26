"""Trecerea: toate creierele, strat după strat, prin toate piețele, într-un minut. Un creier = un fișier și un model; cine lipsește, n-are date sau cade nu îi oprește pe ceilalți: ok = 0 și motivul.

Straturile: 1 simțurile (`simturi/<id>.py`: `intrari(c)`), 2 legăturile și îndoiala (`legatura.pas(modele, S, c)`, care o cheamă pe a doua), 3 hotărârea (`hotarare/<ce>.py`: `pas(modele, S, L, c)`). Vezi VIU.md.
Cine nu și-a trecut examenul gândește ca observator (`observatori.py`): ce spune ajunge pe ecran și la scorul viu (`E["O"]` la stratul 2), niciodată la cei care hotărăsc (`E["L"]`)."""
from __future__ import annotations

import hashlib
import importlib
import importlib.util
import json
import pkgutil
import time
from pathlib import Path

import numpy as np

from . import comun as K, observatori as Ob, retea as R
from .simturi import toate

STARI = {"gandeste": "gândește", "fara_date": "fără date acum", "neinvatat": "învață; încă nu spune nimic", "eroare": "s-a oprit într-o eroare", "lipseste": "încă nu e făcut"}
INCET_MS = 1500                                              # un creier mai lent de atât se vede pe ecran
PACHET = Path(__file__).parent


def livrate(pachet=PACHET) -> dict:
    """{creierul: fișierul} pentru modelele care pleacă odată cu codul: `straturi/modele/*.npz` și `straturi/hotarare/modele/*.npz`."""
    return {f.stem: f for d in ("modele", "hotarare/modele") for f in sorted((Path(pachet) / d).glob("*.npz"))}


def _nu_mai_vede(f) -> bool:
    """Modelul acesta a învățat din alte intrări decât cele pe care le dă codul de acum?"""
    from .crestere.arhiva import listele
    try:
        R.incarca(f, listele(importlib.import_module(f"{__package__}.simturi.{Path(f).stem}")))
    except R.AlteIntrari:
        return True
    except Exception:  # noqa: BLE001 — altă greșeală: o spune `Creier.incarca`
        pass
    return False


def aduce_modelele(dosar, pachet=PACHET, noteaza=print) -> list:
    """Pune modelele livrate cu codul în `date/straturi/modele`, la pornire. Unul care lipsește se copiază; unul venit tot din cod, la o versiune dinainte, se înlocuiește; unul schimbat între timp
    (crescut noaptea sau pus de mână) rămâne, afară de cel de simț care nu mai vede intrările codului de acum: acela ar tăcea până la noapte, deci îi ia locul cel livrat, iar el trece în `inlocuite/`.
    În `livrate.json` se ține minte ce a venit din cod. → numele celor puse acum."""
    d, puse = Path(dosar), []
    d.mkdir(parents=True, exist_ok=True)
    try:
        tinute = json.loads((d / "livrate.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        tinute = {}
    for i, f in livrate(pachet).items():
        b, t = f.read_bytes(), d / f"{i}.npz"
        nou, vechi = hashlib.sha256(b).hexdigest(), hashlib.sha256(t.read_bytes()).hexdigest() if t.exists() else None
        if vechi is not None and vechi != nou and vechi != tinute.get(i):
            if i in K.SIMTURI and _nu_mai_vede(t) and not _nu_mai_vede(f):
                (d / "inlocuite").mkdir(exist_ok=True)
                (d / "inlocuite" / f"{i}-{vechi[:12]}.npz").write_bytes(t.read_bytes())
                noteaza(f"modelul {i} crescut pe calculatorul acesta vede alte intrări decât codul nou; îi ia locul cel venit cu codul")
            else:
                noteaza(f"modelul {i} s-a schimbat pe calculatorul acesta; rămâne al lui, nu cel venit cu codul")
                continue
        if vechi != nou:
            tmp = t.with_name(t.name + ".tmp")
            tmp.write_bytes(b)
            K.inlocuieste(tmp, t)
            puse.append(i)
        tinute[i] = nou
    if puse or not (d / "livrate.json").exists():
        tmp = d / "livrate.json.tmp"
        tmp.write_text(json.dumps(tinute, indent=1), encoding="utf-8")
        K.inlocuieste(tmp, d / "livrate.json")
    return puse


class Creier:
    """Un creier viu: modulul care îi dă intrările, modelul de pe disc (reîncărcat când se schimbă) și ce s-a întâmplat ultima oară."""

    def __init__(self, id_, nume, strat, modul=None):
        self.id, self.nume, self.strat, self.modul = id_, nume, strat, modul
        self.C = self.sha = self._semn = self.X = self.Xf = self.varsta = None
        self.stare, self.text, self.ms, self.erori, self.cate, self.straine = "lipseste" if modul is None and strat == 1 else "neinvatat", "", None, 0, 0, []
        self.regula, self.de_ce = None, ""                   # la stratul 2, când gândește o regulă fixă (`observatori`), și de ce nu modelul învățat

    def incarca(self, dosar):
        """Modelul din `modele/<id>.npz`, dacă e nou. Un model stricat sau făcut pentru alte intrări lasă creierul fără model și spune de ce."""
        f = Path(dosar) / f"{self.id}.npz"
        try:
            st = f.stat()
        except OSError:
            self.C = self.sha = self._semn = None
            if self.stare != "lipseste":
                self.stare, self.text = "neinvatat", ""
            return
        semn = (st.st_mtime_ns, st.st_size)
        if semn == self._semn:
            return
        try:
            b = f.read_bytes()
            try:
                C = R.incarca(f, toate(self.modul))
            except R.AlteIntrari:
                # un model de strat 3 plecat odată cu codul acesta (același fișier, octet cu octet): unitățile intrărilor lui le păzește testul din același cod
                if self.strat != 3 or b not in [x.read_bytes() for x in livrate().values()]:
                    raise
                C = R.incarca(f, toate(self.modul), valori=None)
        except PermissionError:
            return                                           # e scris chiar acum
        except R.AlteIntrari as e:                           # un creier vechi: intrările lui nu mai înseamnă același lucru. Nu e o defecțiune: tace până se învață din nou
            self.C, self.sha, self._semn = None, None, semn
            self.stare, self.text = "neinvatat", f"creierul vechi vedea alte intrări și se învață din nou ({str(e)[:160]})"
            return
        except Exception as e:  # noqa: BLE001
            self.C, self.sha, self._semn = None, None, semn
            self.stare, self.text = "eroare", f"modelul nu se poate folosi: {type(e).__name__}: {str(e)[:120]}"
            return
        self.C, self.sha, self._semn, self.stare, self.text = C, hashlib.sha256(b).hexdigest(), semn, "gandeste", ""

    @property
    def orizonturi(self) -> tuple:
        return K.ORIZONTURI_SIMT.get(self.id, K.LEGATURI.get(self.id, tuple(range(K.H))))

    @property
    def umbra(self) -> str:
        """De ce stă un creier în umbră (din fișa modelului: nu și-a trecut examenul); gol = e ascultat ca oricare altul. În umbră se socotește, se vede și se judecă pe viu, dar straturile de după el nu îl aud."""
        return str(((self.C or {}).get("meta") or {}).get("umbra") or "") if self.strat < 3 else ""

    @property
    def amprenta(self) -> str | None:
        """Sub ce nume se ține scorul viu: amprenta modelului sau, când gândește o regulă fixă, a ei."""
        return self.regula["amprenta"] if self.regula else self.sha or Ob.AMPRENTE.get(self.id)


def module_simturi(noteaza=print) -> dict:
    """{id: modulul} pentru fișierele din `simturi/` care au ID și `intrari`. Unul care nu se poate importa e spus și sărit."""
    o, dosar = {}, Path(__file__).with_name("simturi")
    if not dosar.is_dir():
        return o
    for m in pkgutil.iter_modules([str(dosar)]):
        try:
            x = importlib.import_module(f"{__package__}.simturi.{m.name}")
        except Exception as e:  # noqa: BLE001
            noteaza(f"simturi/{m.name}.py nu se încarcă: {type(e).__name__}: {str(e)[:160]}")
            continue
        if getattr(x, "ID", None) in K.SIMTURI and callable(getattr(x, "intrari", None)):
            o[x.ID] = x
    return o


def modul(nume):
    """Un fișier al pachetului care poate lipsi încă (legătura, hotărârea). Lipsa lui nu e o eroare; o eroare din el, da."""
    if importlib.util.find_spec(f"{__package__}.{nume}") is None:
        return None
    return importlib.import_module(f"{__package__}.{nume}")


def lipite(m):
    """Ce au spus cele două legături [2, …, 5] → capătul lor [1, …, 5]: fiecare la orizonturile ei."""
    o = np.array(m[:1])
    for i, h in enumerate(K.LEGATURI.values()):
        o[0][..., list(h)] = m[i][..., list(h)]
    return o


class Dreptate:
    """Cât a avut dreptate fiecare creier, pe zile: tabelul din `legatura.tabel_dreptate`, făcut din ce s-a spus pe viu (`c.trecut`), cu intrare la un minut după t, ca scorul. La fiecare sfert de
    oră se refac zilele de după ultima socoteală și cele două dinaintea ei: atunci se încheie orizonturile lor. La prima pornire e gol; legătura știe ce să facă fără el."""

    def __init__(self, leg, alege=lambda m: m):
        self.fa, self.lipeste, self.alege, self.T, self.t = getattr(leg, "tabel_dreptate", None), getattr(leg, "lipeste_tabele", None), alege, None, None

    def __call__(self, v, clasa):
        """v = `c.trecut` sau `c.trecut_legaturi`; clasa [M]: părerile se adună pe clase, ca legătura să scoată din fiecare media ei (un „SHORT la toate monedele”, zile la rând, nu e știință)."""
        if self.fa is None or self.lipeste is None or v is None or not len(v["t"]) or int(v["t"][-1]) == self.t:
            return self.T
        t, M = v["t"], v["r"].shape[1]
        zile = np.unique(t // K.ZI)
        for z in zile if self.T is None else zile[zile >= self.t // K.ZI - 2]:
            q = slice(*np.searchsorted(t, (z * K.ZI, (z + 1) * K.ZI)))
            m = self.alege(np.moveaxis(v["m"][q], 1, 0))
            m = m.reshape(len(m), -1, K.H).astype("f4")
            ok = np.isfinite(m)
            B = self.fa({"t": np.repeat(t[q], M), "clasa": np.tile(np.asarray(clasa), len(t[q])), "r0": (v["r"][q] - v["e"][q][..., None]).reshape(-1, K.H), "s": v["s"][q].reshape(-1, K.H)}, {"m": np.where(ok, m, 0), "ok": ok})
            self.T = B if self.T is None else self.lipeste(self.T, B)
        self.t = int(t[-1])
        return self.T


class Trecere:
    def __init__(self, dosar_modele, M, simturi=None, legatura=None, hotarari=None, noteaza=print):
        """simturi: {id: modul} (testele pun module false); implicit, ce se găsește în `simturi/`."""
        self.d, self.M, self.noteaza = Path(dosar_modele), M, noteaza
        self.d.mkdir(parents=True, exist_ok=True)
        X = module_simturi(noteaza) if simturi is None else simturi
        self.simturi = [Creier(i, K.SIMTURI_OM[i], 1, X.get(i)) for i in K.SIMTURI]
        self.leg = self._optional("legatura") if legatura is None else legatura
        self.legaturi = [Creier(i, n, 2, self.leg) for i, n in (("legatura_scurta", "Legătura scurtă"), ("legatura_lunga", "Legătura lungă"), ("indoiala", "Îndoiala"))]
        self.hot = hotarari if hotarari is not None else self._hotarari()
        self.hotarari = [Creier(i, getattr(m, "NUME", i), 3, m) for i, m in self.hot.items()]
        self.dreptate, self.dreptate_leg = Dreptate(self.leg), Dreptate(self.leg, lipite)
        self._spus: dict = {}

    def _optional(self, nume):
        try:
            return modul(nume)
        except Exception as e:  # noqa: BLE001
            self.noteaza(f"{nume}.py nu se încarcă: {type(e).__name__}: {str(e)[:160]}")
            return None

    def _hotarari(self) -> dict:
        p, o = self._optional("hotarare"), {}
        for m in pkgutil.iter_modules(getattr(p, "__path__", [])) if p is not None else ():
            x = self._optional(f"hotarare.{m.name}")
            if x is not None and callable(getattr(x, "pas", None)):
                o[getattr(x, "ID", m.name)] = x
        return o

    @property
    def toate(self) -> list:
        return [*self.simturi, *self.legaturi, *self.hotarari]

    def modele(self) -> dict:
        """Modelele pe care le primește stratul 3: fără observatorii din stratul 2."""
        return {c.id: c.C for c in self.toate if c.C is not None and not (c.strat == 2 and c.umbra)}

    def bare_cerute(self) -> int:
        return max([0] + [int(getattr(c.modul, "BARE", 0) or 0) for c in self.simturi if c.modul is not None])

    def _greseala(self, cr, e):
        cr.stare, cr.text, cr.erori = "eroare", f"{type(e).__name__}: {str(e)[:160]}", cr.erori + 1
        if self._spus.get(cr.id) != cr.text:                 # aceeași eroare se scrie o singură dată în jurnal
            self._spus[cr.id] = cr.text
            self.noteaza(f"{cr.nume}: {cr.text}")

    def _un_simt(self, cr, c):
        m, ls, ok = np.full((self.M, K.H), np.nan, "f4"), np.full((self.M, K.H), np.nan, "f4"), np.zeros((self.M, K.H), bool)
        cr.X = cr.Xf = cr.varsta = None
        cr.cate, cr.straine = 0, []
        if cr.modul is None or cr.C is None:
            return m, ls, ok
        t = time.perf_counter()
        try:
            d = cr.modul.intrari(c)
            if d is None:
                cr.stare, cr.text = "fara_date", ""
                return m, ls, ok
            X, bun = np.asarray(d["X"], "f4"), np.asarray(d["ok"]) != 0
            if d.get("rezerva") is not None:                 # intrările de rezervă, după cele obișnuite: le folosește numai un creier care le-a primit, dar noaptea are nevoie de ele din fiecare zi
                X = np.concatenate([X, np.asarray(d["rezerva"], "f4")], 1)
            if X.shape != (self.M, len((toate(cr.modul) or {}).get("propriu") or cr.C["parti"]["propriu"]["intrari"])) or bun.shape not in ((self.M,), (self.M, K.H)):
                raise ValueError(f"intrări de forma {X.shape}, ok {bun.shape}")
            a, b, o = R.calculeaza(cr.C, X, bun, d.get("Xf"), c.clasa, c.beta, c.s, c.sf)
            o &= np.isin(np.arange(K.H), cr.orizonturi) & np.isfinite(a) & np.isfinite(b)
            stiute = cr.C["meta"].get("piete")               # un creier care a învățat numai din unele piețe tace pe celelalte
            if stiute is not None:
                o &= np.isin([p["simbol"] for p in c.piete], stiute)[:, None]
            m, ls, ok = np.where(o, a, np.nan), np.where(o, b, np.nan), o
            cr.X, cr.Xf, cr.varsta, cr.cate = X, d.get("Xf"), d.get("varsta"), int(ok.any(1).sum())
            cr.stare, cr.text = ("gandeste", "") if cr.cate else ("fara_date", str(d.get("text") or ""))
            cr.straine = R.intrari_straine(cr.C["parti"]["propriu"], X[bun if bun.ndim == 1 else bun.any(1)])      # departe de tot ce a văzut la învățat: se spune pe ecran
            self._spus.pop(cr.id, None)
        except Exception as e:  # noqa: BLE001 — un simț căzut nu îi oprește pe ceilalți
            self._greseala(cr, e)
        cr.ms = 1000 * (time.perf_counter() - t)
        return m, ls, ok

    def treci(self, c) -> dict:
        """→ {"S": simțurile {m, ls, ok [6, M, 5]}, "L": ce a întors stratul 2, "O": ce spun observatorii din stratul 2 (numai pentru ecran și pentru scor), "H": {id: hotărârile}}"""
        for cr in self.toate:
            cr.incarca(self.d)
        P = [self._un_simt(cr, c) for cr in self.simturi]
        ok = np.stack([p[2] for p in P])
        S = {"m": np.where(ok, np.stack([p[0] for p in P]), 0), "ls": np.where(ok, np.stack([p[1] for p in P]), 0), "ok": ok}      # unde un simț tace: 0 și ok = 0, ca în fișierele de la învățat
        A, u = S, np.array([bool(cr.umbra) for cr in self.simturi])
        if u.any():                                          # ce aud legăturile și hotărârea: simțurile din umbră tac
            A = {"m": S["m"].copy(), "ls": S["ls"].copy(), "ok": S["ok"].copy()}
            for x in A.values():
                x[u] = 0
        c.varsta = np.stack([self._varsta(cr, A["ok"][i]) for i, cr in enumerate(self.simturi)])
        L = self._strat2(A, c)
        return {"S": S, "L": L, "O": self._observa(A, c, L), "H": {cr.id: self._strat3(cr, A, L, c) for cr in self.hotarari}}

    def _varsta(self, cr, ok):
        v = np.zeros(self.M) if cr.varsta is None else np.asarray(cr.varsta, "f8")
        return np.where(ok.any(1) & np.isfinite(v), v, np.nan)

    def _strat2(self, S, c) -> dict:
        mod, ind = {cr.id: cr.C for cr in self.legaturi if cr.C is not None and not cr.umbra}, self.legaturi[2]
        for cr in self.legaturi:
            cr.X, cr.cate, cr.regula, cr.de_ce = None, 0, None, ""
        if self.leg is None or not callable(getattr(self.leg, "pas", None)) or not mod:
            return {}
        t = time.perf_counter()
        try:
            self._dreptatile(c)
            try:
                L = self._cheama(mod, S, c)
            except Exception as e:  # noqa: BLE001 — poate a căzut numai îndoiala: legăturile se cheamă o dată și fără ea
                if ind.id not in mod:
                    raise
                L = self._cheama({i: m for i, m in mod.items() if i != ind.id}, S, c)
                self._greseala(ind, e)
        except Exception as e:  # noqa: BLE001 — fără stratul 2, simțurile se văd și se judecă mai departe
            for cr in self.legaturi:
                if cr.id in mod:
                    self._greseala(cr, e)
            return {}
        ms = 1000 * (time.perf_counter() - t)
        self._mediile(L, mod, c)
        for cr in self.legaturi:
            if cr.id in mod and (cr is not ind or ind.id in L or ind.stare != "eroare"):
                self._a_mers(cr, L.get(cr.id), ms)
        return L

    def _dreptatile(self, c):
        c.dreptate, c.dreptate_legaturi = self.dreptate(getattr(c, "trecut", None), c.clasa), self.dreptate_leg(getattr(c, "trecut_legaturi", None), c.clasa)

    def _mediile(self, L, mod, c):
        """Media scoasă din părerea fiecărui simț, pe clase: pagina are nevoie de ea ca să refacă suma."""
        if not callable(getattr(self.leg, "centreaza", None)):
            return
        k, n = len(K.CLASE), len(self.simturi)
        unu = {"m": np.zeros((n, k, K.H), "f4"), "ls": np.zeros((n, k, K.H), "f4"), "ok": np.ones((n, k, K.H), bool)}
        for i in K.LEGATURI:
            if i in L:
                L[i]["medii"] = -np.moveaxis(self.leg.centreaza(unu, c.t, np.arange(k), c.dreptate, (mod.get(i) or {"meta": {}})["meta"].get("medii"))["m"], 1, 2)      # [6, 5, clase]

    def _observa(self, S, c, L) -> dict:
        """Legăturile și îndoiala pe care nu le ascultă nimeni: modelul învățat, dacă a învățat chiar din creierele de acum; altfel regula fixă (`observatori.py`). S = ce aud legăturile, L = ce spun cele
        ascultate. Fără niciun simț ascultat nu au ce lega: rămân „neînvățate”."""
        de_vazut = [cr for cr in self.legaturi if cr.C is None or cr.umbra]
        auziti = {cr.id: cr.sha for cr in self.simturi if cr.C is not None and not cr.umbra}
        if not de_vazut or not auziti or not callable(getattr(self.leg, "centreaza", None)):      # (testele pun și legături false)
            return {}
        O, mod, ind = {}, {}, self.legaturi[2]
        self._dreptatile(c)
        for cr in de_vazut:
            t, d, leg = time.perf_counter(), None, cr is not ind
            de_acum = auziti if leg else {x.id: x.sha for x in self.legaturi[:2] if x.id in L or x.id in mod}
            if not leg and not {**L, **O}:
                cr.stare, cr.text = "fara_date", ""
                continue
            cr.de_ce = cr.text.split(" (")[0].split(": ")[0] if cr.C is None else "a învățat din alte creiere decât cele de acum"
            if cr.C is not None and Ob.se_potriveste(cr.C, de_acum):
                try:
                    d = self._cheama({cr.id: cr.C}, S, c)[cr.id] if leg else Ob.indoiala(cr.C, S, {**L, **O}, c, self.legaturi[1].C["meta"].get("medii"))
                    mod[cr.id], cr.de_ce = cr.C, ""
                except Exception as e:  # noqa: BLE001 — un observator căzut nu ia nimic cu el: rămâne regula
                    m, cr.erori, cr.de_ce = f"{cr.nume}, modelul învățat: {type(e).__name__}: {str(e)[:160]}", cr.erori + 1, "s-a oprit într-o eroare"
                    if self._spus.get(f"{cr.id}/model") != m:
                        self._spus[f"{cr.id}/model"] = m
                        self.noteaza(m)
            try:
                if d is None:
                    d = Ob.adunarea(cr.id, S, c) if leg else Ob.contrazicerea(S, {**L, **O}, c)
                    cr.regula = Ob.ADUNAREA if leg else Ob.CONTRAZICEREA
                O[cr.id] = d
                self._a_mers(cr, d, 1000 * (time.perf_counter() - t))
            except Exception as e:  # noqa: BLE001
                self._greseala(cr, e)
        self._mediile(O, mod, c)
        return O

    def _cheama(self, mod, S, c) -> dict:
        L = self.leg.pas(mod, S, c) or {}
        for i, d in L.items():
            for x in ("m", "ls", "ok"):
                if np.shape(d[x]) != (self.M, K.H):
                    raise ValueError(f"{i}: {x} de forma {np.shape(d[x])}")
        return L

    def _a_mers(self, cr, d, ms):
        cr.ms, cr.cate = ms, 0 if d is None else int(np.asarray(d["ok"]).any(1).sum())
        cr.stare, cr.text = ("gandeste", "") if cr.cate else ("fara_date", "")
        cr.X = (d or {}).get("X")                            # intrările lui, dacă le dă: pagina reface din ele calculul
        self._spus.pop(cr.id, None)

    def _strat3(self, cr, S, L, c):
        t = time.perf_counter()
        try:
            M = self.modele()
            r = cr.modul.pas(M, S, L, c)
            cr.cate = len({v.get("piata") for v in ((r.get("randuri") if isinstance(r, dict) else r) or ())})
            # nimic de spus: ori îi lipsește modelul (al lui sau cel pe care îl împrumută: `MODEL` din modul), ori datele minutului
            cr.stare, cr.text = "gandeste" if r is not None else "fara_date" if getattr(cr.modul, "MODEL", cr.id) in M else "neinvatat", ""
            self._spus.pop(cr.id, None)
        except Exception as e:  # noqa: BLE001
            self._greseala(cr, e)
            r = None
        cr.ms = 1000 * (time.perf_counter() - t)
        return r


def aduna_legaturile(L, M) -> dict | None:
    """Capătul stratului 2: (m, ls, ok, încredere) [M, 5]; None cât timp el lipsește. Cu îndoiala: ce spune ea (media legăturilor, deja micșorată cu cât nu merită crezute). Fără ea: cele două legături,
    fiecare la orizonturile ei, cu încrederea 1 unde ok."""
    if not any(i in L for i in K.LEGATURI):
        return None
    if "indoiala" in L:
        d = L["indoiala"]
        ok = np.asarray(d["ok"]) != 0
        q = np.ones((M, K.H)) if d.get("incredere") is None else np.asarray(d["incredere"])
        return {"m": np.where(ok, d["m"], 0).astype("f4"), "ls": np.where(ok, d["ls"], 0).astype("f4"), "ok": ok, "incredere": np.where(ok, q, 0).astype("f4")}
    o = {"m": np.zeros((M, K.H), "f4"), "ls": np.zeros((M, K.H), "f4"), "ok": np.zeros((M, K.H), bool), "incredere": np.zeros((M, K.H), "f4")}
    for i, h in K.LEGATURI.items():
        d = L.get(i)
        if d is None:
            continue
        h = list(h)
        ok = np.asarray(d["ok"])[:, h] != 0
        o["ok"][:, h] = ok
        inc = np.asarray(d["incredere"])[:, h] if d.get("incredere") is not None else 1.0
        for x, v in (("m", d["m"]), ("ls", d["ls"])):
            o[x][:, h] = np.where(ok, np.nan_to_num(np.asarray(v)[:, h]), 0)
        o["incredere"][:, h] = np.where(ok, inc, 0)
    return o
