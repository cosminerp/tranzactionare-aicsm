"""Noaptea straturilor: mașina care crește creierele. `python -m pariuai.straturi.noapte --dosar <date/straturi> --de-la 22:30 --pana-la 07:00`

Aceeași pentru toate: simțurile, legăturile, îndoiala. La rând, pentru fiecare creier:
  1. un copil: genele părintelui, cu una sau două schimbate (câți neuroni, câte perechi, ce grupuri de intrări vede, ritmul, cât ține minte, cât contează fiecare orizont);
  2. copilul învață din aceleași zile ca părintele și e judecat pe aceleași zile, ascunse pentru amândoi;
  3. duelul, pe zile, în pereche: cât câștigă media lui (judecate amândouă cu abaterea părintelui, ca un copil care prinde mai bine volatilitatea să nu treacă drept unul care știe direcția) și cât
     câștigă cu totul; și cât câștigă corelația lui cu mișcarea întreagă, fiindcă verosimilitatea iartă mișcările mari, iar banii nu. Îi ia locul numai dacă e mai bun la una din cele trei, cu un t
     peste prag, fără să piardă la celelalte (`castiga`);
  4. pragul crește cu numărul copiilor încercați până atunci pentru creierul acela, fiindcă din mulți unul iese bine și din noroc: 2,4 la primul, 3,3 la al douăzecilea, 3,8 la al o sutălea;
  5. cine pierde locul trece în `rezerva/`. După un simț schimbat, legăturile se învață din nou (cu genele lor; asta nu e o încercare), apoi îndoiala.

Zilele ascunse: 1.07–14.10.2026 (nici părintele, nici copilul nu învață din ele), plus zilele vii de la 24.12.2026, dacă sunt cel puțin zece: acolo copilul nu are voie să fie mai slab.
Un singur proces, un singur fir, prioritate mică. Tace în ferestrele P+V. Totul e scris după fiecare copil, deci se reia de unde a rămas; un fișier `OPRESTE` în `<dosar>/noapte` o oprește curat.

În dosar: `tinte/`, `iesiri/<creier>/`, `modele/<creier>.npz`, `piete.json` și rândurile fiecărui simț: `simturi/<id>.py: istoric(dosar, de_la, pana_la, viu) → (propriu, factor)`, dacă modulul o are;
altfel `randuri/<id>/` (comun.scrie_randuri)."""
from __future__ import annotations

import os

for _v in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):      # un singur fir; înainte de numpy
    os.environ.setdefault(_v, "1")

import argparse  # noqa: E402
import importlib  # noqa: E402
import json  # noqa: E402
import shutil  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402
from statistics import NormalDist  # noqa: E402

import numpy as np  # noqa: E402

from . import comun as C, examen as E, indoiala as D, invatare as L, legatura as G, retea as R  # noqa: E402

VERSIUNE = 1
PV0, PV_CICLU, PV_INAINTE, PV_DUPA = 1798074000, 18000, 180, 900      # deciziile P+V: din 5 în 5 ore; se tace de la 3 minute înainte până la 15 după
ZILE_VII = 10
# cine are istorie scurtă (Ordinele: din iulie 2026) învață mers înainte și în lunile de alegere, din lună în lună: fiecare zi e tot a unui model care nu a văzut-o; de la 15.10 modelul rămâne înghețat
MERS = {"ordine": {"prima": C.t_utc("2026-08-01"), "refa": 1, "invata_pana": C.T_HOTARARE}}
RITMURI = {"incet": {"pas": 1e-3, "treceri": 6}, "obisnuit": {"pas": 3e-3, "treceri": 4}, "repede": {"pas": 6e-3, "treceri": 2}}
ALEGERI = {
    "straturi": [[8, 4], [12, 6], [16, 8], [24, 12], [32, 16]], "straturi_ls": [[8, 4], [12, 6], [16, 8], [24, 12]], "perechi": [0, 3, 6, 10], "seminte": [3, 4, 5], "ritm": list(RITMURI),
    "unitate": [0.015, 0.03, 0.06], "strange": [0.5, 1.0, 2.0, 4.0], "amintire_zile": [0, 180, 365, 730], "cozi": [4, 8, 20],
    "gre_orizont": [[0.5, 1, 2, 4, 1], [0.3, 1, 3, 6, 1], [0.5, 1, 1, 1, 0.5], [0.3, 0.5, 2, 6, 3], [1, 2, 2, 2, 0.5]]}
OM = {"straturi": "alți neuroni", "straturi_ls": "alți neuroni pentru abatere", "perechi": "alt număr de perechi", "seminte": "alt număr de rețele", "ritm": "alt ritm", "unitate": "altă credință despre semnal",
      "strange": "altă strângere", "amintire_zile": "altă memorie", "cozi": "iartă altfel mișcările mari", "gre_orizont": "alte greutăți pe orizonturi", "fara": "alte grupuri de intrări"}


# ---------- când e voie ----------
class Gata(Exception):
    """S-a terminat noaptea sau s-a cerut oprirea."""


def aproape_de_pv(t, rezerva=0.0) -> bool:
    s = (t - PV0) % PV_CICLU
    return s <= PV_DUPA or s >= PV_CICLU - PV_INAINTE - rezerva


class Voie:
    """Cheamă-l des: întoarce numai când e voie de lucru; în ferestrele P+V doarme."""

    def __init__(self, pana_la, opreste=None, de_la=0.0, ceas=time.time, dormi=time.sleep, anunta=lambda m: None):
        self.pana_la, self.opreste, self.de_la, self.ceas, self.dormi, self.anunta, self._t = pana_la, opreste, de_la, ceas, dormi, anunta, -1e9

    def __call__(self):
        spus, t = None, self.ceas()
        if t - self._t < 1.0 and not aproape_de_pv(t):       # chemată la fiecare lot: fișierul de oprire se caută cel mult o dată pe secundă
            return
        while True:
            t = self._t = self.ceas()
            if t >= self.pana_la:
                raise Gata("s-a terminat noaptea")
            if self.opreste and Path(self.opreste).exists():
                raise Gata("oprire cerută")
            m = "așteaptă noaptea" if t < self.de_la else "tace: decizie P+V" if aproape_de_pv(t) else None
            if m is None:
                if spus:
                    self.anunta(None)
                return
            if m != spus:
                self.anunta(m)
                spus = m
            self.dormi(15)


def prioritate_mica():
    try:
        if os.name == "nt":
            import ctypes
            k = ctypes.WinDLL("kernel32", use_last_error=True)
            k.GetCurrentProcess.restype = ctypes.c_void_p
            k.SetPriorityClass.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
            k.SetPriorityClass(k.GetCurrentProcess(), 0x00000040)      # IDLE_PRIORITY_CLASS
        else:
            os.nice(15)
    except (OSError, AttributeError):
        pass


class Lacat:
    """Un singur proces pe dosar. Ține cât trăiește procesul, oricum s-ar opri."""

    def __init__(self, cale):
        Path(cale).parent.mkdir(parents=True, exist_ok=True)
        self.f = open(cale, "a+")
        try:
            if os.name == "nt":
                import msvcrt
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.f.close()
            raise RuntimeError("noaptea straturilor merge deja pe dosarul acesta") from None

    def lasa(self):
        self.f.close()


# ---------- genele ----------
def gene_pline(gene) -> dict:
    """Genele pentru învățat: „ritm” devine pas și treceri."""
    g = dict(gene or {})
    return {**{k: v for k, v in g.items() if k != "ritm"}, **RITMURI.get(g.get("ritm"), {})}


def muta(zar, gene: dict, grupuri: list) -> tuple:
    """Copilul: una sau două gene schimbate. → (genele, [ce s-a schimbat])."""
    n = json.loads(json.dumps(gene or {}))
    alte = [k for k in ALEGERI] + (["fara"] if len(grupuri) > 2 else [])
    ce = [str(k) for k in zar.choice(alte, int(zar.integers(1, 3)), replace=False)]
    for k in ce:
        if k == "fara":                                      # un grup de intrări iese sau se întoarce; rămân cel puțin două
            f = set(n.get("fara") or [])
            x = str(zar.choice(grupuri))
            f = f - {x} if x in f else f | {x} if len(set(grupuri) - f) > 2 else f
            n[k] = sorted(f)
        else:
            v = [x for x in ALEGERI[k] if x != n.get(k)]
            n[k] = v[int(zar.integers(len(v)))]
    return n, ce


def prag_t(n: int) -> float:
    """t-ul cerut copilului al n-lea: șansa ca vreunul din n copii să treacă din noroc rămâne sub 5% (trei căi de a trece, deci de trei ori mai aspru)."""
    return NormalDist().inv_cdf(1 - 0.025 / (3 * max(n, 1)))


# ---------- duelul ----------
def duel(T, A, B, h=None) -> dict:
    """Copilul A față de părintele B, pe rândurile unde au vorbit amândoi: zilele, cu cât câștigă media lui (cu abaterea lui B) și cu cât câștigă cu totul, în zecimi de miime de verosimilitate
    pe rând, orizonturile cântărite ca la învățat; și cu cât e mai mare corelația lui cu mișcarea întreagă (`examen.corelatii`), unde o mișcare mare cântărește cât e ea, ca la bani.
    → {"media": (câștigul, t), "tot": (câștigul, t), "cor": (câștigul, t), "abatere": numai din cum spune abaterea, "zile"}."""
    A, B = E.potriveste(T, A), E.potriveste(T, B)
    i, z = E._zi(T["t"])
    g, su = np.asarray(L.GENE["gre_orizont"], float), np.zeros((4, len(z)))
    are = np.zeros(len(z))
    for j in range(C.H) if h is None else h:
        q = (A["ok"][:, j] != 0) & (B["ok"][:, j] != 0) & np.isfinite(T["r0"][:, j]) & (T["s"][:, j] > 0)
        if q.sum() < 100:
            continue
        y = (T["r0"][q, j] / T["s"][q, j]).astype(float)
        ma, mb, la, lb = (x[q, j].astype(float) for x in (A["m"], B["m"], A["ls"], B["ls"]))
        n = np.bincount(i[q], minlength=len(z))
        baza = E.ln_student(y, mb, lb)
        for k, x in ((0, E.ln_student(y, ma, lb) - baza), (1, E.ln_student(y, ma, la) - baza), (3, E.ln_student(y, mb, la) - baza)):
            su[k] += g[j] * np.bincount(i[q], x, len(z)) / np.maximum(n, 1) * 1e4
        ca, cb = (E.corelatii(i[q], len(z), E.fara_trecut(x, i[q], len(z)), np.clip(y, -E.TAIE_Y, E.TAIE_Y)) for x in (ma, mb))
        su[2] += g[j] * (np.nan_to_num(ca) - np.nan_to_num(cb))
        are += g[j] * (n > 0)
    q = are > 0
    su = su[:, q] / are[q]
    return {"media": E.t_zile(su[0]), "tot": E.t_zile(su[1]), "cor": E.t_zile(su[2]), "abatere": E.t_zile(su[3]), "zile": int(q.sum())}


def castiga(d: dict, n: int) -> bool:
    """Trei căi: mai bun la direcție, fără să piardă cu totul; mai bun cu totul, fără să piardă la direcție (amândouă, fără să-i scadă corelația: cine nimerește multe mișcări mici și greșește una
    mare are verosimilitate bună și pierde bani); sau o corelație mai mare cu mișcarea întreagă, cu tot cu cele mari, fără să spună abaterea mai prost."""
    p, (m, tm), (a, ta), (c, tc) = prag_t(n), d["media"], d["tot"], d["cor"]
    return bool((tc > -0.5 and ((m > 0 and tm >= p and ta > -1) or (a > 0 and ta >= p and m >= 0 and tm > -0.5))) or (c > 0 and tc >= p and d["abatere"][1] > -1))


# ---------- mașina ----------
def _json(cale, implicit=None):
    try:
        return json.loads(Path(cale).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return implicit


def _scrie_json(cale, d):
    c = Path(cale)
    c.parent.mkdir(parents=True, exist_ok=True)
    t = c.with_name(c.name + ".tmp")
    t.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":"), default=float), encoding="utf-8")
    C.inlocuieste(t, c)


class Noapte:
    def __init__(self, dosar, voie=lambda: None, zar=None, spune=print, ceas=time.time, cost_pb=E.COST_PB, spread=None, prima="2025-01-01", refa=3, gene=None, vii=True):
        """gene: {creierul: genele de pornire}, pentru cele care nu au încă fișă. cost_pb, spread: câte unul pe piață, ca la examen."""
        self.d, self.voie, self.zar, self.spune, self.ceas = Path(dosar), voie, np.random.default_rng(zar), spune, ceas
        self.n, self.cost, self.spread, self.prima, self.refa, self.vii = self.d / "noapte", cost_pb, spread, C.t_utc(prima), refa, vii
        self.clasa = C.clase(C.citeste_piete(self.d / "piete.json"))
        r = _json(self.n / "registru.json", {})
        self.F, self.jurnal, self.rand = r.get("creiere") or {}, r.get("jurnal") or [], int(r.get("rand", 0))
        self.gene0, self.sarite = gene or {}, {}             # sarite: {creierul: de ce nu s-a putut face în noaptea asta}
        shutil.rmtree(self.n / "copil", ignore_errors=True)
        for v in (self.n / "vechi").glob("*") if (self.n / "vechi").is_dir() else ():      # oprită chiar între două mutări: ieșirile vechi se întorc la locul lor
            if not (self.d / "iesiri" / v.name).exists():
                os.replace(v, self.d / "iesiri" / v.name)
        shutil.rmtree(self.n / "vechi", ignore_errors=True)

    # ---------- ce știe ----------
    def salveaza(self):
        _scrie_json(self.n / "registru.json", {"versiune": VERSIUNE, "creiere": self.F, "jurnal": self.jurnal[-400:], "rand": self.rand})

    def stare(self, text, creier=None):
        azi = int(self.ceas()) - 86400
        _scrie_json(self.n / "stare.json", {"t": int(self.ceas()), "text": text, "creier": creier, "copii_azi": sum(x["t"] > azi for x in self.jurnal), "schimbari_azi": sum(x["t"] > azi and x["castigat"] for x in self.jurnal),
                                            "creiere": {i: {k: f.get(k) for k in ("incercari", "schimbari", "nascut_la")} for i, f in self.F.items()}, "sarite": self.sarite, "ultimele": self.jurnal[-20:]})
        self.spune(text)

    def _istoric(self, id_):
        try:
            m = importlib.import_module(f"{__package__}.simturi.{id_}")
        except Exception:  # noqa: BLE001 — un modul care lipsește sau e stricat: simțul rămâne pe rândurile de pe disc, dacă le are
            m = None
        return getattr(m, "istoric", None)

    def tipuri(self) -> list:
        """Creierele care pot fi crescute acum: simțurile cu rânduri de învățat, legăturile când cel puțin două simțuri au vorbit, îndoiala după legături. Cele sărite se scot în `pas`."""
        o = [i for i in C.SIMTURI if (self.d / "randuri" / i / "propriu").is_dir() or self._istoric(i)]
        au = [i for i in C.SIMTURI if any((self.d / "iesiri" / i).glob("*.npz"))]
        if len(au) >= 2:
            o += list(C.LEGATURI)
            if all(any((self.d / "iesiri" / f"{i}_x").glob("*.npz")) for i in C.LEGATURI):
                o.append(D.ID)
        return o

    def randuri(self, id_):
        f, p = self._istoric(id_), (C.T_INCEPUT, C.T_PROBA)
        if f:
            return f(self.d, *p, viu=False)
        return C.citeste_randuri(self.d / "randuri", id_, "propriu", *p), C.citeste_randuri(self.d / "randuri", id_, "factor", *p)

    # ---------- o învățătură, oricare ar fi creierul ----------
    def invata(self, id_, gene, unde: Path, zar: int):
        """Creierul întreg, cu genele date, scris în `unde` (iesiri/, modele/)."""
        g, ies, tin, mod = gene_pline(gene), unde / "iesiri", self.d / "tinte", unde / "modele" / f"{id_}.npz"
        if id_ in C.SIMTURI:
            P, F = self.randuri(id_)
            if P is None:
                raise ValueError(f"{id_}: nu are rânduri de învățat")
            return L.simt(id_, P, tin, self.clasa, F, ies, mod, g, **{"prima": self.prima, "refa": self.refa, **MERS.get(id_, {})}, zar=zar, spune=None, perioade=(), incercari=self.F.get(id_, {}).get("incercari", 0) + 1)["creier"]
        kw = {"gene": g, "spread": self.spread, "model": mod, "zar": zar, "spune": None, "perioade": (), "dosar_scris": ies, "incercari": self.F.get(id_, {}).get("incercari", 0) + 1}
        if id_ in C.LEGATURI:
            return G.legatura(id_, tin, self.d / "iesiri", self.clasa, **kw)["creier"]
        return D.indoiala(tin, self.d / "iesiri", self.clasa, **kw)["creier"]

    def _nume_iesiri(self, id_) -> list:
        return [id_] if id_ in C.SIMTURI else [id_, f"{id_}_x"]

    def _instaleaza(self, id_, unde: Path):
        """Copilul ia locul: întâi ieșirile, apoi modelul; cel vechi, în rezervă."""
        m, nr = self.d / "modele" / f"{id_}.npz", self.F.get(id_, {}).get("schimbari", 0)
        m.parent.mkdir(parents=True, exist_ok=True)
        if m.exists():
            (self.n / "rezerva").mkdir(parents=True, exist_ok=True)
            shutil.copy2(m, self.n / "rezerva" / f"{id_}-{nr}.npz")
        for x in self._nume_iesiri(id_):
            if (unde / "iesiri" / x).is_dir():
                a = self.d / "iesiri" / x
                if a.exists():
                    (self.n / "vechi").mkdir(parents=True, exist_ok=True)
                    os.replace(a, self.n / "vechi" / x)
                a.parent.mkdir(parents=True, exist_ok=True)
                os.replace(unde / "iesiri" / x, a)
                shutil.rmtree(self.n / "vechi" / x, ignore_errors=True)
        C.inlocuieste(unde / "modele" / f"{id_}.npz", m)

    def _dupa(self, id_):
        """Ce trebuie învățat din nou după ce s-a schimbat creierul acesta."""
        for x in ((*C.LEGATURI, D.ID) if id_ in C.SIMTURI else (D.ID,) if id_ in C.LEGATURI else ()):
            if x in self.F:
                self.F[x]["de_refacut"] = True

    def parinte(self, id_) -> bool:
        """Creierul de azi există și e la zi? Dacă nu, îl învață (nu e o încercare). → True dacă a trebuit."""
        f = self.F.setdefault(id_, {"gene": self.gene0.get(id_) or {}, "incercari": 0, "schimbari": 0})
        gata = (self.d / "modele" / f"{id_}.npz").exists() and any((self.d / "iesiri" / self._nume_iesiri(id_)[-1]).glob("*.npz"))
        if gata:                                             # intrările lui mai înseamnă același lucru în codul de acum?
            try:
                R.incarca(self.d / "modele" / f"{id_}.npz")
            except R.AlteIntrari as e:
                self.spune(str(e))
                f["de_refacut"] = True
        if gata and not f.get("de_refacut"):
            if "nascut_la" not in f:                         # făcut înainte de prima noapte: genele lui sunt scrise în el
                f.update(gene={k: v for k, v in (R.incarca(self.d / "modele" / f"{id_}.npz", valori=None)["meta"].get("gene") or {}).items() if k in ALEGERI or k in ("fara", "cu", "pas", "treceri")}, nascut_la=int(self.ceas()))
            return False
        self.stare(f"{id_}: învață {'din nou, fiindcă s-a schimbat ce ascultă sau ce vede' if gata else 'pentru prima oară'}", id_)
        self.invata(id_, f["gene"], self.n / "copil", int(self.zar.integers(2 ** 31)))
        self._instaleaza(id_, self.n / "copil")
        f.update(nascut_la=int(self.ceas()), de_refacut=False)
        self._dupa(id_)
        self.salveaza()
        return True

    def ascunse(self, id_, A, B, h):
        """Duelul pe zilele ascunse din contract și, separat, pe zilele vii, dacă sunt destule."""
        nume = self._nume_iesiri(id_)[-1]
        a, b = C.PERIOADE["alegere"]
        T = C.citeste_tinte(self.d / "tinte", a, b, ("r0", "s"))
        d = duel(T, *(C.citeste_iesiri(x, nume, a, b) for x in (A, B)), h)
        v, acum = None, int(self.ceas())
        if self.vii and acum > C.T_VIU + ZILE_VII * C.ZI:
            T = C.citeste_tinte(self.d / "tinte", C.T_VIU, acum, ("r0", "s"), viu=True)
            x = [C.citeste_iesiri(q, id_, C.T_VIU, acum, viu=True) for q in (A, B)]
            if len(T["t"]) and all(len(q["t"]) for q in x):
                v = duel(T, *x, h)
        return d, v

    def incearca(self, id_) -> dict:
        """Un copil. → rândul din jurnal."""
        f, t0 = self.F[id_], self.ceas()
        gr = list(R.grupuri(next(iter(R.incarca(self.d / "modele" / f"{id_}.npz", valori=None)["parti"].values())))) if id_ in C.SIMTURI else []
        gr = sorted(set(gr) | set(f["gene"].get("fara") or []))
        gene, ce = muta(self.zar, f["gene"], gr)
        n = f["incercari"] + 1
        self.stare(f"{id_}: copilul {n} ({', '.join(OM[c] for c in ce)})", id_)
        shutil.rmtree(self.n / "copil", ignore_errors=True)
        r = {"t": int(t0), "creier": id_, "nr": n, "schimbat": {c: gene.get(c) for c in ce}, "castigat": False}
        try:
            self.invata(id_, gene, self.n / "copil", int(self.zar.integers(2 ** 31)))
            h = list(C.ORIZONTURI_SIMT.get(id_, range(C.H))) if id_ in C.SIMTURI else list(C.LEGATURI.get(id_, range(C.H)))
            d, v = self.ascunse(id_, self.n / "copil" / "iesiri", self.d / "iesiri", h)
            bun = castiga(d, n) and (v is None or v["zile"] < ZILE_VII or v["tot"][0] >= 0)
            r.update({"media": d["media"], "tot": d["tot"], "cor": d["cor"], "zile": d["zile"], "prag": prag_t(n), "vii": v, "castigat": bool(bun)})
        except Gata:
            raise
        except Exception as e:  # noqa: BLE001 — un copil care nu poate fi făcut nu oprește noaptea
            r["eroare"] = f"{type(e).__name__}: {str(e)[:200]}"
        f["incercari"] = n
        if r["castigat"]:
            self._instaleaza(id_, self.n / "copil")
            f.update(gene=gene, schimbari=f["schimbari"] + 1, nascut_la=int(self.ceas()))
            self._dupa(id_)
        r["secunde"] = round(self.ceas() - t0)
        self.jurnal.append(r)
        self.salveaza()
        shutil.rmtree(self.n / "copil", ignore_errors=True)
        x = r.get("eroare") or f"direcția {r['media'][0]:+.2f} (t {r['media'][1]:.1f}), cu totul {r['tot'][0]:+.2f} (t {r['tot'][1]:.1f}), prag {r['prag']:.1f}"
        self.stare(f"{id_}: copilul {n} {'îi ia locul părintelui' if r['castigat'] else 'nu trece'}: {x}", id_)
        return r

    def pas(self) -> bool:
        """Un pas: întâi ce trebuie refăcut, apoi un copil pentru următorul creier la rând. False dacă nu e nimic de crescut."""
        t = [i for i in self.tipuri() if i not in self.sarite]
        for i in list(t):                                    # în ordinea straturilor: simțuri, legături, îndoială
            self.voie()
            try:
                if self.parinte(i):
                    return True
            except Gata:
                raise
            except Exception as e:  # noqa: BLE001
                self._sare(i, e)
                t.remove(i)
        if not t:
            return False
        i = t[self.rand % len(t)]
        self.rand += 1
        try:
            self.incearca(i)
        except Gata:
            raise
        except Exception as e:  # noqa: BLE001
            self._sare(i, e)
        return True

    def _sare(self, i, e):
        """Un creier care nu se poate face îl sare numai pe el, până la noaptea următoare; celelalte cresc mai departe."""
        self.sarite[i] = f"{type(e).__name__}: {str(e)[:200]}"
        shutil.rmtree(self.n / "copil", ignore_errors=True)
        self.stare(f"{i}: sărit în noaptea asta ({self.sarite[i]})", i)

    def ruleaza(self, cati=None) -> int:
        """Până se termină noaptea (sau după `cati` pași). → câți pași."""
        L.RESPIRA, n = self.voie, 0
        try:
            while cati is None or n < cati:
                self.voie()
                if not self.pas():
                    self.stare("nu are ce crește: " + ("toate creierele au fost sărite" if self.sarite else "lipsesc rândurile simțurilor"))
                    break
                n += 1
        except Gata as e:
            self.stare(f"se oprește: {e}")
        finally:
            L.RESPIRA = lambda: None
            shutil.rmtree(self.n / "copil", ignore_errors=True)
        return n


def _ora(text, acum, dupa=None) -> float:
    """„22:30” → secunda epoch a următoarei ore locale de felul acesta (după `dupa`)."""
    o, m = (int(x) for x in text.split(":"))
    z = time.localtime(acum)
    t = time.mktime((z.tm_year, z.tm_mon, z.tm_mday, o, m, 0, 0, 0, -1))
    while t <= (acum if dupa is None else dupa):
        t += 86400
    return t


def main(argv=None):
    a = argparse.ArgumentParser(description="Noaptea straturilor: copiii creierelor")
    a.add_argument("--dosar", required=True)
    a.add_argument("--de-la", default=None, help="ora locală; fără ea, începe acum")
    a.add_argument("--pana-la", default="07:00")
    a.add_argument("--pasi", type=int, default=None)
    x = a.parse_args(argv)
    d, acum = Path(x.dosar), time.time()
    lacat = Lacat(d / "noapte" / "LACAT")
    prioritate_mica()

    def spune(m):
        r = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {m}"
        print(r, flush=True)
        with open(d / "noapte" / "jurnal.txt", "a", encoding="utf-8") as f:
            f.write(r + "\n")
    de = 0.0 if x.de_la is None else _ora(x.de_la, acum)
    if x.de_la is not None and _ora(x.pana_la, acum) < de:   # pornită în toiul nopții
        de = 0.0
    voie = Voie(_ora(x.pana_la, acum, de or None), d / "noapte" / "OPRESTE", de, anunta=lambda m: m and spune(m))
    cost, spread = (_json(d / f"{n}.json") for n in ("cost_pb", "spread_pb"))
    N = Noapte(d, voie, spune=spune, **({} if cost is None else {"cost_pb": np.asarray(cost, float)}), spread=spread)
    try:
        spune(f"gata: {N.ruleaza(x.pasi)} pași")
    finally:
        lacat.lasa()


if __name__ == "__main__":
    main()
