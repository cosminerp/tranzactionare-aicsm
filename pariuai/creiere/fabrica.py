"""Fabrica de creiere: nașteri, examen, vieți, campion. Un pas durează câteva zecimi de secundă, o naștere câteva zeci de secunde; tot ce știe stă în `date/creiere/`.

Ciclul, pe scurt
  1. La fiecare câteva ore se nasc candidați: trei din patru sunt copiii celor mai buni (una–trei gene schimbate, greutățile moștenite), al patrulea are gene la întâmplare. Învață din
     istoric și din hrana contului curajos, până cu opt zile înainte de ultima zi încheiată. Nicio naștere nu începe în jurul unei decizii P+V.
  2. Examenul: ultimele șapte zile încheiate, pe care nu le-au văzut, față de Bătrânul pe aceleași zile. Cel mai bun candidat trecut primește un nume și intră printre cele vii; restul se resping.
  3. Un creier viu e înghețat. Contul curajos îi dă o umbră (un cont pe hârtie numai al lui), la aceeași mărime ca a Bătrânului. Fiecare zi întreagă intră în dosarul lui.
  4. Campion ajunge numai cine îl bate pe Bătrânul pe zile vii. Până atunci conduce Bătrânul.
Regula e scrisă în `protocol.json`, înainte de prima zi vie, cu amprentă. Nimic de aici nu trimite nimic în afară și nu pune ordine."""
from __future__ import annotations

import calendar
import hashlib
import json
import multiprocessing as mp
import os
import re
import sqlite3
import threading
import time
from concurrent.futures import FIRST_COMPLETED, BrokenExecutor, ProcessPoolExecutor, wait
from pathlib import Path

import numpy as np

from ..plasa.protocol import incarca as _protocol
from . import examen as E, hrana as H, intrari as I, retea as R

VERSIUNE = 1
ORA, ZI = 3600, 86400
BATRANUL = "batranul"
SURSE = tuple(g for g in I.GRUPURI if g != "piata")
PROT = _protocol(Path(__file__).parent)                      # numerele regulii vin din protocolul scris înainte de prima zi vie; dacă fișierul a fost schimbat, fabrica nu pornește
PAUZA, EXAMEN = PROT["examen"]["pauza_zile"], PROT["examen"]["zile"]      # zile: între ce a învățat și examen; examenul
AVANTAJ = PROT["examen"]["avantajul_socotelii_usd_zi"]       # USD pe zi: cu atât îl avantajează pe creier socoteala examenului față de simulatorul întreg
ZILE_CAMPION, UMPLERI_CAMPION = PROT["campion"]["zile_vii_intregi"], PROT["campion"]["umpleri"]      # umplerile arată că umbra lui chiar a mers
LA_INCEPUT, MIN_VII, ZILE_LOC = PROT["locuri"]["vii_la_inceput"], PROT["locuri"]["vii_cel_putin"], PROT["locuri"]["zile_vii_inainte_de_plecare"]
LOCURI_CERUTE = 4                                            # peste vii_max (cel mult 20): contul curajos ține cel mult 24 de umbre
UMPLERI_MIN = 1500                                           # sub atâtea minute cu umpleri nu are din ce învăța
FIRE = {"mica": 1, "medie": 3, "mare": 6}                    # câți candidați se încearcă la o naștere, fiecare în procesul lui
PV_CICLU, PV_DE_LA, PV_PANA_LA = 18000, 900, 17000           # ca în company/orar.py: decizia P+V e la fiecare 5 ore UTC; o naștere începe numai între 15 minute după ea și 16 minute înainte
ALEGERI = {"straturi": [[8], [12], [16], [24], [32], [48], [24, 12], [16, 8]], "zile": [30, 60, 120, 400], "rata": [2e-3, 3e-3, 5e-3], "treceri": [6, 8, 10, 12], "dec_rata": [.1, .3, 1.0],
           "dec_castig": [1.0, 3.0, 10.0], "taie_pb": [100, 150, 200, 300], "amestec": [0.0, .25, .5, .75], "renunta": [0.0, .1, .2], "seminte": [2, 3, 4]}
SCHIMBARI = {"grupuri": "alte intrări", "straturi": "alți neuroni", "zile": "alt număr de zile", "rata": "alt pas", "treceri": "alt număr de treceri", "dec_rata": "altă scădere", "dec_castig": "altă scădere",
             "taie_pb": "altă tăiere a extremelor", "amestec": "alt fel de a socoti câștigul", "renunta": "altă uitare", "seminte": "alt număr de rețele"}
NUME = ("Ada Ion Mara Radu Dora Vlad Ilinca Matei Ana Petru Lia Horia Oana Titu Irina Sorin Zoe Doru Nora Luca Sanda Tudor Eva Nicu Mira Gelu Tina Ilie Iza Relu Alma Barbu Clara Dan Ema Florin Gina "
        "Haralamb Ina Jana Kira Leon Maia Neagu Olga Pavel Ruxa Silviu Teo Una Viorel Adina Bogdan Corina Damian Elena Filip Gavril Ioana Laur Magda Nelu Otilia Pompiliu Raluca Stan Toma Ursu Vera "
        "Anca Costin Delia Emil Flavia Grigore Iris Lazar Miron Natalia Ovidiu Paula Remus Selena Traian Valer Zina Avram Bianca Cezar Doina Eliza Fane Greta Ivo Lidia Marin Nadia Oprea Pia Rada "
        "Sava Tiberiu Veta Zaharia").split()


def roman(n: int) -> str:
    o = ""
    for v, s in ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        o, n = o + s * (n // v), n % v
    return o


def cate(n: int, unu: str, multe: str) -> str:
    """„1 zi”, „7 zile”, „24 de zile”."""
    return f"1 {unu}" if n == 1 else f"{n} {'de ' if n % 100 >= 20 or (n % 100 == 0 and n) else ''}{multe}"


def ro(x, z=1) -> str:
    """−1234,5 cu virgulă și punct la mii."""
    s = f"{abs(x):,.{z}f}".replace(",", "~").replace(".", ",").replace("~", ".")
    return ("−" if x < 0 and s.strip("0.,") else "") + s


def zi_text(z: int) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(z * ZI))


def scrie_json(cale: Path, d):
    tmp = cale.with_name(cale.name + ".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    H.inlocuieste(tmp, cale)


def citeste_json(cale: Path):
    try:
        return json.loads(cale.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def nota(d, minim) -> float:
    """Diferența zilnică față de Bătrânul: media minus o eroare standard; prea puține zile = fără notă."""
    d = np.asarray(d, float)
    return float(d.mean() - d.std(ddof=1) / np.sqrt(len(d))) if len(d) >= max(minim, 2) else -np.inf


def libera(t) -> bool:
    """Începutul unei nașteri la clipa t nu calcă peste o decizie P+V?"""
    return PV_DE_LA <= t % PV_CICLU <= PV_PANA_LA


def prima_libera(t) -> int:
    f = t % PV_CICLU
    return int(t if libera(t) else t - f + PV_DE_LA + (PV_CICLU if f > PV_PANA_LA else 0))


# ---------- candidații, în procese ajutătoare ----------
class Oprit(Exception):
    """Procesul trebuie să se oprească; nașterea în curs se lasă baltă."""


def _munca(a):
    """Un candidat: învață și dă examenul. Fără fișiere; tot ce îi trebuie vine în `a`."""
    T, T2, gene, samanta, parinte, ex, alegeri = a
    t = time.process_time()
    M = R.antreneaza(T, gene, samanta=samanta, parinte=parinte)
    x = E.da_examen(M, T2, ex, alegeri)
    return M, x, time.process_time() - t


def _ajutor():
    """La pornirea unui proces ajutător: dacă moare fabrica, moare și el."""
    p = mp.parent_process()

    def veghe():
        p.join()
        os._exit(1)
    threading.Thread(target=veghe, daemon=True).start()


# ---------- hrana ----------
class Hrana:
    """Tot ce se poate învăța: sămânța din istoric (`samanta/*.npz`) și orele scrise de contul curajos (`curajos/invatare/`).
    Fiecare fișier din sămânță are un rol: „istoric” (rânduri de învățat), „cadere” (zile de prăbușire, intră la învățat oricât de vechi), „examen” (toate piețele, în minutele cu umpleri)."""
    CAMPURI = {"istoric": ("X", "usd", "rez", "rez30", "gre", "minut", "parte"), "cadere": ("X", "usd", "rez", "rez30", "gre", "minut", "parte"), "examen": ("X", "usd", "rez", "minut", "parte")}

    def __init__(self, samanta: Path, invatare: Path, noteaza=lambda m: None):
        self.samanta, self.invatare, self.noteaza = samanta, invatare, noteaza
        self.parti: dict = {}                                # nume -> rânduri (cu „rol”)
        self.ore: dict = {}                                  # nume -> (mtime, ora, rânduri sau None)
        self.alegeri: dict = {}                              # ziua epoch -> {piața: (k, locul)}: ce a ales Bătrânul
        self._ex = None                                      # (zilele, rândurile) ultimului examen
        self._citeste_samanta()

    def _citeste_samanta(self):
        for f in sorted(self.samanta.glob("*.npz")):
            try:
                with np.load(f, allow_pickle=False) as z:
                    if int(z["intrari"]) != I.VERSIUNE or list(z["nume"]) != I.NUME or list(z["brate"]) != list(I.BRATE):
                        raise ValueError("făcută pentru altă versiune a intrărilor")
                    pf, rol = z["piete"], str(z["rol"])
                    self.parti[f.stem] = {"rol": rol, **{c: z[c] for c in self.CAMPURI[rol]}, "piata": pf[z["m"]]}
                    for i, d in enumerate(z["bat_zi"] if "bat_zi" in z.files else ()):
                        self.alegeri[int(d)] = {str(pf[m]): (float(z["bat_k"][i, m]), int(z["bat_loc"][i, m])) for m in np.flatnonzero(z["bat_k"][i] > 0)}
            except Exception as e:  # noqa: BLE001 — o sămânță stricată nu oprește fabrica
                self.noteaza(f"sămânța {f.name} nu se poate folosi ({type(e).__name__}: {str(e)[:120]})")

    def aduna(self) -> bool:
        """Orele noi sau rescrise. True dacă s-a schimbat ceva."""
        schimbat, F = False, {f.name: f for f in self.invatare.glob("*_[0-9][0-9].npz")} if self.invatare.is_dir() else {}
        for n in [n for n in self.ore if n not in F]:
            del self.ore[n]
            schimbat = True
        for n, f in sorted(F.items()):
            try:
                m = f.stat().st_mtime_ns
                if n in self.ore and self.ore[n][0] == m:
                    continue
                p = H.verifica(f)
                z = None if p else H.citeste(f)
            except OSError:
                continue
            if p:
                self.noteaza(f"hrana {n} lăsată afară: {'; '.join(p)[:160]}")
            self.ore[n] = (m, int(z["ora"]) if z else 0, H.randuri(z) if z else None)
            schimbat = True
        if schimbat:
            self._ex = None
        return schimbat

    def _toate(self):
        return [p for p in self.parti.values() if p["rol"] == "istoric"] + [r for _m, _o, r in self.ore.values() if r is not None and len(r["minut"])]

    def zile(self) -> list:
        """Zilele UTC pe care se poate da examenul: cele din sămânța de examen și cele vii cu cel puțin 18 ore de hrană."""
        n: dict = {}
        for _m, o, r in self.ore.values():
            if r is not None:
                n[o // ZI] = n.get(o // ZI, 0) + 1
        s = {int(d) for p in self.parti.values() if p["rol"] == "examen" for d in np.unique(p["minut"] // ZI)}
        return sorted(s | {d for d, x in n.items() if x >= 18})

    def examen(self, zile) -> dict:
        """Rândurile de examen ale zilelor cerute, în ordinea timpului."""
        if self._ex is None or self._ex[0] != tuple(zile):
            L = []
            for p in self.parti.values():
                if p["rol"] == "examen":
                    k = np.isin(p["minut"] // ZI, zile)
                    L.append({c: p[c][k] for c in ("X", "usd", "rez", "minut", "parte", "piata")})
            din_samanta = {int(d) for x in L for d in np.unique(x["minut"] // ZI)}
            for n, (_m, o, r) in sorted(self.ore.items()):
                if r is not None and o // ZI in zile and o // ZI not in din_samanta:
                    try:
                        L.append(H.randuri_examen(H.citeste(self.invatare / n)))
                    except Exception as e:  # noqa: BLE001 — o oră lipsă nu strică examenul
                        self.noteaza(f"hrana {n} nu se poate citi pentru examen ({type(e).__name__})")
            T = H.uneste(L)
            o = np.argsort(T["minut"], kind="stable")
            self._ex = tuple(zile), {c: v[o] for c, v in T.items()}
        return self._ex[1]

    def felie(self, a: int, b: int, caderi=False) -> dict:
        """Rândurile cu a ≤ minut < b; la învățat se adaugă și zilele de cădere puse deoparte pentru asta, oricât de vechi."""
        L = []
        for p in self._toate():
            k = (p["minut"] >= a) & (p["minut"] < b)
            if k.any():
                L.append({c: p[c][k] for c in ("X", "usd", "rez", "rez30", "gre", "minut", "parte", "piata")})
        if caderi:
            L += [{c: p[c] for c in L[0]} for p in self.parti.values() if p["rol"] == "cadere" and L]
        return H.uneste(L)

    def rezumat(self, acum) -> dict:
        P = self._toate()
        if not P:
            return {"minute": 0, "umpleri": 0, "de_la": None, "pana_la": None, "azi_umpleri": 0}
        plin = [(p["usd"] > 0).any(1) for p in P]
        azi = int(acum) // ZI * ZI
        return {"minute": int(sum(len(np.unique(p["minut"] // ORA)) for p in P) * 60), "umpleri": int(sum(k.sum() for k in plin)), "de_la": int(min(p["minut"].min() for p in P)),
                "pana_la": int(max(p["minut"].max() for p in P)) + 60, "azi_umpleri": int(sum((k & (p["minut"] >= azi)).sum() for p, k in zip(P, plin)))}


# ---------- genele ----------
def grupuri_noi(g, surse) -> list:
    while True:
        x = [s for s in surse if g.random() < .75]
        if len(x) >= min(2, len(surse)):
            return x


def gene_noi(g, surse) -> dict:
    return {"grupuri": grupuri_noi(g, surse), **{k: v[g.integers(len(v))] for k, v in ALEGERI.items()}}


def muta(g, gene, surse):
    """Copilul: una până la trei gene schimbate. Întoarce (genele, ce s-a schimbat)."""
    n = json.loads(json.dumps(gene))
    n["grupuri"] = [s for s in n["grupuri"] if s in surse] or grupuri_noi(g, surse)
    ce = [str(k) for k in g.choice(["grupuri", *ALEGERI], int(g.integers(1, 4)), replace=False)]
    for k in ce:
        if k == "grupuri":
            x = surse[g.integers(len(surse))]
            y = [s for s in n[k] if s != x] if x in n[k] else [s for s in surse if s in n[k] or s == x]
            n[k] = y if len(y) >= min(2, len(surse)) else n[k]
        else:
            v = [x for x in ALEGERI[k] if x != n.get(k)]
            n[k] = v[g.integers(len(v))]
    return n, ce


# ---------- comenzile ----------
def comenzi_bune(d) -> dict:
    """Partea „creiere” din comenzi.json, curățată; orice lipsește sau nu e bun rămâne la valoarea obișnuită. `ales`: creierul pus de Cosmin să conducă contul curajos (sau None)."""
    c = (d or {}).get("creiere") if isinstance(d, dict) else None
    c = c if isinstance(c, dict) else {}
    nr = lambda v, a, b, i: int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and a <= v <= b else i
    s = c.get("surse") if isinstance(c.get("surse"), dict) else {}
    surse = [g for g in SURSE if s.get(g, True) is not False]
    j = d.get("curajos") if isinstance(d, dict) else None
    ales = j.get("campion") if isinstance(j, dict) else None
    return {"ales": ales if isinstance(ales, str) and ales not in ("automat", BATRANUL) else None, "pornit": c.get("pornit") is not False, "asteapta_pagina": c.get("asteapta_pagina") is True, "ritm_ore": nr(c.get("ritm_ore"), 1, 24, 6), "putere": c.get("putere") if c.get("putere") in FIRE else "medie", "vii_max": nr(c.get("vii_max"), MIN_VII, 20, 12),
            "surse": surse or list(SURSE), "nasteri": [x for x in c.get("nasteri") or [] if isinstance(x, dict) and isinstance(x.get("id"), str)][:20], "pensionari": [x for x in c.get("pensionari") or [] if isinstance(x, str)][:40]}


def gene_cerute(x: dict, g, surse) -> dict:
    """Genele unui creier cerut de Dirijor: ce scrie el, restul la întâmplare."""
    n = gene_noi(g, surse)
    gr = [s for s in SURSE if s in (x.get("grupuri") or [])]
    a = [int(v) for v in x.get("ascuns") or [] if isinstance(v, (int, float)) and 4 <= v <= 128][:3]
    if gr:
        n["grupuri"] = gr
    if a:
        n["straturi"] = a
    for k, lo, hi, f in (("zile", 3, 60, int), ("rata", 1e-5, 1e-2, float), ("seminte", 1, 5, int)):
        if isinstance(x.get(k), (int, float)) and lo <= x[k] <= hi:
            n[k] = f(x[k])
    return n


class Fabrica:
    def __init__(self, dosar, date=None, acum=time.time, noteaza=print, samanta_zar=None, procese=False):
        self.dosar, self.date = Path(dosar), Path(date) if date else Path(dosar).parent
        self.modele = self.dosar / "modele"
        self.modele.mkdir(parents=True, exist_ok=True)
        self.acum, self._scrie_jurnal = acum, noteaza
        r = citeste_json(self.dosar / "registru.json") or {}
        self.B: dict = r.get("creiere") or {}                # id -> fișa creierului
        self.nr, self.preluate, self.campion = r.get("nr", 0), r.get("preluate") or [], r.get("campion") or BATRANUL
        self.ev, self.urmatoarea, self.familii = r.get("evenimente") or [], r.get("urmatoarea", 0), r.get("familii") or []
        self.numarate = r.get("numarate") or {"nascuti": 0, "respinsi": 0, "pensionati": 0}
        self.sositi = r.get("sositi") or []                  # creierele crescute în altă parte care au trecut deja pe aici: „intemeietori/vera-1”, „din_arena/g1”
        self._necitite: set = set()
        self.zar = np.random.default_rng(samanta_zar)
        self.com, self._com_m = comenzi_bune(None), None
        self.hrana = Hrana(self.dosar / "samanta", self.date / "curajos" / "invatare", self.noteaza)
        self.umbre: dict = {}                                # ce spune contul curajos acum despre fiecare umbră
        self.la_carma = None                                 # creierul care conduce acum plasa mare, oricine l-ar fi ales (fabrica, Cosmin sau hotărârea coordonatorului): cât conduce, nu iese la pensie
        self.zile_vii: dict = {}                             # umbră -> {ziua: (câștig, umpleri)}, numai zile întregi
        self._t = {"hrana": 0.0, "umbre": 0.0, "stare": 0.0}
        self.stare, self.text, self._ultima, self.ratate = "asteapta", "", None, 0
        self.oprire, self.procese = threading.Event(), procese
        self.semn = lambda: None                             # semnul de viață al procesului, pus de `__main__`
        self._rez = None
        self._modele: dict = {}
        for i in [i for i, b in self.B.items() if b["stare"] in ("viu", "campion") and not self._model_bun(b)]:
            self._pleaca(i, "modelul lui nu mai e pe disc sau e stricat", stare="respins")
        self.scrie_vii()

    # ---------- unelte ----------
    def noteaza(self, m):
        self._scrie_jurnal(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {m}")

    def eveniment(self, fel, creier, text):
        self.ev = [{"t": int(self.acum()), "fel": fel, "creier": creier, "text": text[:300]}, *self.ev][:60]
        self.noteaza(text)

    def salveaza(self):
        duse = sorted((i for i, b in self.B.items() if b["stare"] in ("respins", "pensionat")), key=lambda i: -self.B[i]["nascut_la"])
        neam, rest = set(), self.vii()                       # strămoșii celor vii rămân în arbore, oricât de vechi
        while rest:
            i = rest.pop()
            if i in self.B and i not in neam:
                neam.add(i)
                rest += self.B[i]["parinti"]
        for i in [i for i in duse[180:] if i not in neam]:
            del self.B[i]
        scrie_json(self.dosar / "registru.json", {"versiune": VERSIUNE, "creiere": self.B, "nr": self.nr, "preluate": self.preluate[-60:], "campion": self.campion, "evenimente": self.ev, "urmatoarea": self.urmatoarea,
                                                  "familii": self.familii, "numarate": self.numarate, "sositi": self.sositi[-200:]})

    def vii(self) -> list:
        return [i for i, b in self.B.items() if b["stare"] in ("viu", "campion")]

    def _model_bun(self, b) -> bool:
        try:
            return hashlib.sha256((self.dosar / b["model"]).read_bytes()).hexdigest() == b["sha256"]
        except (OSError, KeyError, TypeError):
            return False

    def model(self, i):
        if i not in self._modele:
            if len(self._modele) > 30:
                self._modele.clear()
            self._modele[i] = R.incarca(self.dosar / self.B[i]["model"])
        return self._modele[i]

    # ---------- ce vine de la ceilalți ----------
    def citeste_comenzi(self):
        f = self.date / "dirijor" / "comenzi.json"
        try:
            m = f.stat().st_mtime_ns
        except OSError:
            return
        if m != self._com_m:
            d = citeste_json(f)
            if d is not None:
                self._com_m, self.com = m, comenzi_bune(d)

    def citeste_umbrele(self):
        """Umbrele vii (din starea contului curajos) și zilele lor încheiate (din registrul lui, numai citire). Lipsa lor nu e eroare."""
        s = citeste_json(self.date / "curajos" / "stare.json") or {}
        self.umbre = {str(u["id"]).removeprefix("c:"): u for u in s.get("umbre") or [] if isinstance(u, dict) and u.get("id")}
        if isinstance(s.get("conduce"), dict):
            self.la_carma = s["conduce"].get("creier")
        f = self.date / "curajos" / "curajos.db"
        if not f.exists():
            return
        try:
            c = sqlite3.connect(f.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)
            try:
                bune = {z for z, tot, fara in c.execute("SELECT zi, AVG(ms_total), AVG(ms_fara_date) FROM acoperire GROUP BY zi") if tot and tot - fara >= .75 * ZI * 1000}
                o: dict = {}
                for z, cont, net, n in c.execute("SELECT zi, cont, SUM(net), SUM(umpleri) FROM zile_umbre WHERE cont=? OR cont LIKE 'c:%' GROUP BY zi, cont", (BATRANUL,)):
                    if z in bune:
                        o.setdefault(cont.removeprefix("c:"), {})[z] = (net or 0.0, n or 0)
                b = o.setdefault(BATRANUL, {})
                for z in bune:
                    b.setdefault(z, (0.0, 0))
                self.zile_vii = o
                for z, pf, k, loc in c.execute("SELECT zi, piata, k, loc FROM alegeri WHERE activ=1"):
                    self.hrana.alegeri.setdefault(calendar.timegm(time.strptime(z, "%Y-%m-%d")) // ZI, {})[pf] = (float(k), int(loc))
            finally:
                c.close()
        except sqlite3.Error as e:
            self.noteaza(f"registrul contului curajos nu se poate citi acum ({str(e)[:100]})")

    def dosar_viu(self, i) -> list:
        """[(ziua, câștigul lui, câștigul Bătrânului, umpleri)] pe zilele întregi de după naștere."""
        b, bat = self.B[i], self.zile_vii.get(BATRANUL) or {}
        n0, mele = time.strftime("%Y-%m-%d", time.gmtime(b["nascut_la"])), self.zile_vii.get(i) or {}
        gata = b.get("plecat_la")
        n1 = time.strftime("%Y-%m-%d", time.gmtime(gata)) if gata else "9999"
        return [(z, mele.get(z, (0.0, 0))[0], v[0], mele.get(z, (0.0, 0))[1]) for z, v in sorted(bat.items()) if n0 < z < n1]

    def _dif(self, i, cu_examen=True) -> list:
        """Cu cât l-a întrecut pe Bătrânul în fiecare zi: la examen (fără avantajul socotelii) și pe viu. Examenul din studiu s-a dat în simulatorul întreg, unde nu e niciun avantaj de scăzut."""
        x = (self.B[i]["examen"] or {}) if cu_examen else {}
        return [*(x.get("fata_pe_zile") or [a - b - AVANTAJ for a, b in zip(*(x.get("pe_zile") or ((), ())))]), *(a - b for _z, a, b, _n in self.dosar_viu(i))]

    # ---------- plecări și campion ----------
    def _pleaca(self, i, motiv, stare="pensionat"):
        b = self.B[i]
        b.update(stare=stare, motiv=motiv, plecat_la=int(self.acum()))
        self.numarate["pensionati" if stare == "pensionat" else "respinsi"] += 1
        self.eveniment("pensionare", i, f"{b['nume']} iese la pensie: {motiv}")
        if self.campion == i:
            self.campion = BATRANUL
            self.eveniment("promovare", BATRANUL, "Bătrânul conduce din nou")

    def alege_campionul(self):
        """Numai din zile vii întregi. Conduce creierul cu nota cea mai mare, dacă e pe plus; se schimbă numai dacă altul are și nota, și media mai mari."""
        d = {i: self._dif(i, False) for i in self.vii() if sum(v[3] for v in self.dosar_viu(i)) >= UMPLERI_CAMPION}
        n = {i: nota(x, ZILE_CAMPION) for i, x in d.items()}
        a = self.campion
        if a != BATRANUL and n.get(a, -np.inf) <= 0:
            a = BATRANUL
        if n:
            x = max(n, key=n.get)
            if n[x] > 0 and (a == BATRANUL or (x != a and n[x] > n[a] and np.mean(d[x]) > np.mean(d[a]))):
                a = x
        if a != self.campion:
            vechi, self.campion = self.campion, a
            if vechi in self.B and self.B[vechi]["stare"] == "campion":
                self.B[vechi]["stare"] = "viu"
            if a == BATRANUL:
                self.eveniment("promovare", BATRANUL, f"Bătrânul conduce din nou: {self.B[vechi]['nume'] if vechi in self.B else vechi} nu-l mai bate pe zilele vii")
            else:
                self.B[a].update(stare="campion", motiv=f"îl bate pe Bătrânul cu {ro(np.mean(d[a]))} USD pe zi în {cate(len(d[a]), 'zi vie', 'zile vii')}")
                self.eveniment("promovare", a, f"{self.B[a]['nume']} conduce: {self.B[a]['motiv']}")
        return n

    def pensioneaza_cerute(self) -> bool:
        s = False
        for i in self.com["pensionari"]:
            if i in self.B and self.B[i]["stare"] in ("viu", "campion") and i not in (self.com["ales"], self.la_carma) and len(self.vii()) > MIN_VII:
                self._pleaca(i, "cerut din Dirijor")
                s = True
        return s

    def loc_liber(self, fa=False, cerut=False) -> bool:
        """Mai încape un creier? Dacă nu, îi ia locul celui mai slab dintre cele cu destule zile vii; niciodată campionului, celui ales de Cosmin sau celui care conduce acum plasa mare.
        Pentru un creier cerut (de Cosmin sau de Claude) sunt câteva locuri peste număr, ca să nu aștepte zile întregi."""
        if len(self.vii()) < self.com["vii_max"] + LOCURI_CERUTE * cerut:
            return True
        n = {i: nota(self._dif(i), ZILE_LOC) for i in self.vii() if i not in (self.campion, self.com["ales"], self.la_carma) and len(self.dosar_viu(i)) >= ZILE_LOC}
        if not n:
            return False
        if fa:
            x = min(n, key=n.get)
            self._pleaca(x, f"cel mai slab dintre cele vii după {cate(len(self.dosar_viu(x)), 'zi', 'zile')}: {ro(np.mean([a - b for _z, a, b, _n in self.dosar_viu(x)]))} USD pe zi față de Bătrânul")
        return True

    # ---------- nașteri ----------
    def ferestre(self):
        """(zilele de examen, secunda până la care se învață) sau None dacă nu sunt destule date."""
        z = self.hrana.zile()
        azi = int(self.acum()) // ZI
        ex = [d for d in z if d < azi][-EXAMEN:]
        return (ex, (ex[0] - PAUZA) * ZI) if len(ex) == EXAMEN else None

    def parintele(self):
        """Unul dintre cei mai buni după notă (examen și zile vii), cu preferință pentru vârf."""
        o = sorted((i for i in self.vii() if self.B[i]["cerut_de"] != "arena"), key=lambda i: -nota(self._dif(i), 2))      # cele din Arenă au altfel de greutăți: nu fac copii aici
        return o[min(int(self.zar.integers(0, 3)), int(self.zar.integers(0, len(o))))] if o else None

    def _lucrare(self, gene, parinte, ferestre, T2):
        """Ce primește un proces ajutător pentru un candidat, și ce se scrie în fișa lui despre învățare."""
        ex, u = ferestre
        T = self.hrana.felie(max(u - int(gene["zile"]) * ZI, 0), u, caderi=True)
        n = int((T["usd"] > 0).any(1).sum()) if T else 0
        if n < UMPLERI_MIN:
            raise ValueError(f"are din ce învăța numai {cate(n, 'minut', 'minute')} cu umpleri")
        inv = {"de_la": int(T["minut"].min()), "pana_la": u, "umpleri": n}
        return (T, T2, gene, int(self.zar.integers(1 << 31)), self.model(parinte) if parinte else None, ex, {d: self.hrana.alegeri.get(d) or {} for d in ex}), inv

    def _lucreaza(self, L):
        """Toți candidații: câte un proces pentru fiecare fir din „putere”; pe rând, aici, dacă e unul singur sau dacă procesele ajutătoare nu pornesc."""
        n = min(FIRE[self.com["putere"]], len(L))
        if n < 2 or not self.procese:
            return [_munca(a) for a in L]
        p = None
        try:
            p = ProcessPoolExecutor(n, mp_context=mp.get_context("spawn"), initializer=_ajutor)
            F_ = [p.submit(_munca, a) for a in L]
            lipsa = set(F_)
            while lipsa:
                lipsa = wait(lipsa, 0.5, FIRST_COMPLETED)[1]
                self.semn()
                if self.oprire.is_set():
                    raise Oprit
            return [f.result() for f in F_]
        except (OSError, BrokenExecutor) as e:
            self.noteaza(f"procesele ajutătoare nu merg ({type(e).__name__}: {str(e)[:120]}); lucrez pe rând")
            return [_munca(a) for a in L]
        finally:
            if p is not None:
                vii = list((getattr(p, "_processes", None) or {}).values())
                p.shutdown(wait=False, cancel_futures=True)
                for x in vii if self.oprire.is_set() else ():
                    x.terminate()

    def _nume(self, parinte, cerut=None):
        """(nume, familie, generație): copilul poartă numele familiei; dacă numărul e deja luat de un frate, începe o familie nouă."""
        gen = self.B[parinte]["generatie"] + 1 if parinte else 1
        luate = {b["nume"] for b in self.B.values()}
        if cerut and f"{cerut} {roman(gen)}" not in luate:
            fam = cerut
        else:
            fam = self.B[parinte]["familie"] if parinte else None
            if fam is None or f"{fam} {roman(gen)}" in luate:
                liber = [n for n in NUME if n not in self.familii] or [n for n in NUME if f"{n} {roman(gen)}" not in luate] or [f"{n} {k}" for k in range(2, 9) for n in NUME if f"{n} {k} {roman(gen)}" not in luate]
                fam = liber[0]
        if fam not in self.familii:
            self.familii.append(fam)
        return f"{fam} {roman(gen)}", fam, gen

    def _id(self, fam, gen) -> str:
        import unicodedata
        b = "".join(c for c in unicodedata.normalize("NFKD", fam.lower()) if c.isascii() and (c.isalnum() or c in " -")).strip().replace(" ", "-")[:24] or "creier"
        i, n = f"{b}-{gen}", 2
        while i in self.B or i == BATRANUL:
            i, n = f"{b}-{gen}-{n}", n + 1
        return i

    def naste(self, cerere=None) -> str | None:
        """O rundă: candidații se antrenează și dau examenul; cel mai bun trecut intră printre cele vii. Întoarce identificatorul lui sau None."""
        f = self.ferestre()
        if f is None:
            return None
        ex = f[0]
        T2 = self.hrana.examen(ex)
        C, A = [], []
        for _j in range(1 if cerere else FIRE[self.com["putere"]]):
            if cerere:
                p = cerere.get("parinte") if cerere.get("parinte") in self.B and self._model_bun(self.B[cerere["parinte"]]) else None
                gene, ce = gene_cerute(cerere, self.zar, self.com["surse"]), []
            else:
                p = self.parintele() if self.zar.random() < .75 else None
                gene, ce = muta(self.zar, self.B[p]["gene"], self.com["surse"]) if p else (gene_noi(self.zar, self.com["surse"]), [])
            a, inv = self._lucrare(gene, p, f, T2)
            A.append(a)
            C.append((inv, gene, p, ce))
        L = []
        for (M, x, cpu), (inv, gene, p, ce) in zip(self._lucreaza(A), C):
            x["trecut"] = x["usd_zi"] > 0 and x["usd_zi"] - AVANTAJ > x["usd_zi_batran"]
            L.append((x["trecut"], x["usd_zi"] - x["usd_zi_batran"], len(L), M, x, {**inv, "minute_calcul": round(cpu / 60, 2)}, gene, p, ce))
        L.sort(key=lambda v: (not v[0], -v[1], v[2]))
        ales = None
        for trecut, dif, _n, M, x, inv, gene, p, ce in L:
            self.nr += 1
            self.numarate["nascuti"] += 1
            bun = trecut and ales is None and self.loc_liber(True, cerere is not None)
            t = int(self.acum())
            b = {"specie": "pescar", "parinti": [p] if p else [], "nascut_la": t, "gene": gene, "schimbat": ce, "grupuri": gene["grupuri"], "straturi": gene["straturi"], "parametri": R.parametri(M), "invatat": inv, "examen": x,
                 "cerut_de": str(cerere.get("cerut_de") or "claude")[:20] if cerere else "fabrica", "generatie": self.B[p]["generatie"] + 1 if p else 1}
            fata = f"{ro(x['usd_zi'])} USD pe zi la examen, Bătrânul {ro(x['usd_zi_batran'])}"
            if bun:
                nume, fam, gen = self._nume(p, (cerere or {}).get("nume"))
                i = ales = self._id(fam, gen)
                b.update(nume=nume, familie=fam, stare="viu", model=f"modele/{i}.npz", motiv=fata)
                tmp = self.modele / f"{i}.npz.tmp"
                R.salveaza(tmp, M, id=i, nume=nume, nascut_la=t, invatat=inv)
                b["sha256"] = hashlib.sha256(tmp.read_bytes()).hexdigest()
                H.inlocuieste(tmp, self.modele / f"{i}.npz")
                self.B[i] = b
                self._modele[i] = M
                din = f", copilul lui {self.B[p]['nume']} ({', '.join(dict.fromkeys(SCHIMBARI[c] for c in ce)) or 'aceleași gene'})" if p else ""
                self.eveniment("nastere", i, f"S-a născut {nume}{din}: {fata}")
            else:
                i = f"candidat-{self.nr}"
                motiv = "nu a trecut examenul: " + fata if not trecut else "un frate a fost mai bun la examen" if ales else "nu era loc liber printre cele vii"
                b.update(nume=f"Candidatul {self.nr}", familie=self.B[p]["familie"] if p else None, stare="respins", motiv=motiv, plecat_la=t)
                self.B[i] = b
                self.numarate["respinsi"] += 1
        if ales is None:
            self.eveniment("examen", None, f"{'Creierul cerut' if cerere else cate(len(L), 'candidat', 'candidați')}: nimeni nu a trecut examenul" if not L[0][0] else "Un candidat a trecut examenul, dar toate locurile sunt ale unor creiere prea tinere")
        return ales

    # ---------- creiere crescute în altă parte ----------
    def _citeste_sosit(self, c):
        """(fișa, modelul încărcat, fișierul lui): modelul stă lângă fișă și are exact amprenta scrisă în ea."""
        d = citeste_json(c)
        m = (c.parent / str(d["model"])).resolve()
        if m.parent != c.parent.resolve() or hashlib.sha256(m.read_bytes()).hexdigest() != d["sha256"]:
            raise ValueError("modelul nu e cel din fișă")
        return d, R.incarca(m), m

    def _rand_sosit(self, d, M, x, nume, familie) -> dict:
        gr, st = [g for g in SURSE if g in (d.get("grupuri") or [])], [int(v) for v in d.get("straturi") or []]
        return {"specie": "pescar", "parinti": [], "nascut_la": int(self.acum()), "gene": {"grupuri": gr, "straturi": st}, "schimbat": [], "grupuri": gr, "straturi": st, "parametri": R.parametri(M), "examen": x,
                "cerut_de": "arena", "generatie": 1, "nume": nume, "familie": familie, "invatat": {"de_la": int(min(v[0] for v in d["vazut"])), "pana_la": int(max(v[1] for v in d["vazut"])), "umpleri": None, "minute_calcul": None}}

    def _aseaza(self, i, b, d, M, m):
        """Modelul se copiază lângă celelalte; abia apoi creierul e viu și e numărat (o copiere blocată se reia la pasul următor)."""
        tmp = self.modele / f"{i}.npz.tmp"
        tmp.write_bytes(m.read_bytes())
        H.inlocuieste(tmp, self.modele / f"{i}.npz")
        self.B[i], self._modele[i] = {**b, "stare": "viu", "model": f"modele/{i}.npz", "sha256": d["sha256"]}, M
        self.nr += 1
        self.numarate["nascuti"] += 1

    def primeste_intemeietori(self) -> bool:
        """Creierele aduse la instalare (`intemeietori/`: fișa .json și modelul lângă ea). Examenul lor s-a dat în studiu și e scris în fișă. Intră o singură dată, fără să atingă ce e deja în registru; de aici
        încolo trăiesc ca toate: umbră, dosar viu, aceeași regulă pentru conducere. True = a venit cineva."""
        s = False
        for c in sorted((self.dosar / "intemeietori").glob("*.json")):
            cheie = f"intemeietori/{c.stem}"
            if cheie in self.sositi or not self.loc_liber(cerut=True):
                continue
            try:
                d, M, m = self._citeste_sosit(c)
                x = {**{k: d["examen"][k] for k in ("zile", "usd_zi", "usd_zi_batran", "t", "trecut")}, "din_studiu": True,       # l-au dat surorile lui, care nu văzuseră zilele acelea; pagina o spune
                     "fata_pe_zile": [float(v) for v in d["examen"]["fata_pe_zile"]]}                                  # intră în nota de la locuri, ca la toate; fără ele ar pleca primul
                if x["trecut"] is not True or not d["vazut"] or not np.isfinite(x["fata_pe_zile"]).all() or len(x["fata_pe_zile"]) != x["zile"]:
                    raise ValueError("fără examen trecut în studiu")
            except Exception as e:  # noqa: BLE001 — poate fișierele se copiază chiar acum: se mai încearcă, dar se scrie o singură dată
                if cheie not in self._necitite:
                    self._necitite.add(cheie)
                    self.noteaza(f"{cheie} nu se poate folosi încă ({type(e).__name__}: {str(e)[:120]})")
                continue
            nume, fam, gen = self._nume(None, str(d.get("nume") or "") or None)
            i = self._id(fam, gen)
            self._aseaza(i, {**self._rand_sosit(d, M, x, nume, fam), "motiv": str(d.get("motiv") or "adus la instalare")[:300]}, d, M, m)
            self.sositi.append(cheie)
            self.eveniment("nastere", i, f"A venit {nume}. {self.B[i]['motiv']}")
            s = True
        return s

    def primeste_din_arena(self) -> bool:
        """Un creier lăsat noaptea de Arenă în `din_arena/` (fișa .json și modelul lângă ea) dă același examen ca orice candidat; dacă trece, primește o umbră. Cel care a văzut zilele de examen
        așteaptă până se adună altele. Cel mult unul pe pas. True = s-a schimbat ceva."""
        f = self.ferestre()
        for c in sorted((self.dosar / "din_arena").glob("*.json")) if f else ():
            d, ex = citeste_json(c), f[0]
            n = str(d.get("id") or "") if isinstance(d, dict) else ""
            if not re.fullmatch(r"[a-z0-9_-]{1,30}", n) or f"din_arena/{n}" in self.sositi:
                continue
            if any(a < (ex[-1] + 1 + PAUZA) * ZI and b > (ex[0] - PAUZA) * ZI for a, b in d.get("vazut") or [(0, 1 << 62)]):
                continue
            if not self.loc_liber():
                return False
            self.sositi.append(f"din_arena/{n}")
            i, nume = f"arena-{n}", str(d.get("nume") or n)[:40]
            try:
                d, M, m = self._citeste_sosit(c)
                x = E.da_examen(M, self.hrana.examen(ex), ex, {z: self.hrana.alegeri.get(z) or {} for z in ex})
            except Exception as e:  # noqa: BLE001 — un fișier stricat nu oprește fabrica
                self.eveniment("eroare", None, f"{nume}, din Arenă, nu se poate folosi: {type(e).__name__}: {str(e)[:120]}")
                return True
            x["trecut"] = x["usd_zi"] > 0 and x["usd_zi"] - AVANTAJ > x["usd_zi_batran"]
            bun, fata = x["trecut"] and self.loc_liber(fa=True), f"{ro(x['usd_zi'])} USD pe zi la examen, Bătrânul {ro(x['usd_zi_batran'])}"
            b = self._rand_sosit(d, M, x, nume, nume)
            if bun:
                self._aseaza(i, {**b, "motiv": "din Arenă; " + fata}, d, M, m)
                self.eveniment("nastere", i, f"A venit {nume}, crescut în Arenă: {fata}")
            else:
                motiv = "nu a trecut examenul: " + fata if not x["trecut"] else "nu era loc liber printre cele vii"
                self.B[i] = {**b, "stare": "respins", "motiv": "din Arenă; " + motiv, "plecat_la": int(self.acum())}
                self.nr += 1
                self.numarate["nascuti"] += 1
                self.numarate["respinsi"] += 1
                self.eveniment("examen", None, f"{nume}, crescut în Arenă: {motiv}")
            return True
        return False

    # ---------- pasul ----------
    def _citeste(self, t) -> bool:
        """Hrana la cinci minute, umbrele la un minut. True dacă s-a schimbat campionul."""
        if not 0 <= t - self._t["hrana"] < 300:
            self._t["hrana"] = t
            if self.hrana.aduna() or self._rez is None:
                self._rez = self.hrana.rezumat(t)
        if 0 <= t - self._t["umbre"] < 60:
            return False
        self._t["umbre"] = t
        self.citeste_umbrele()
        c = self.campion
        self.alege_campionul()
        return self.campion != c

    def _runda(self, cerere):
        """O naștere, cu tot ce poate merge prost; apoi se hotărăște când e următoarea."""
        self._spune("antreneaza", f"Se naște {'creierul cerut de ' + str(cerere.get('cerut_de') or 'Claude') if cerere else 'un creier nou'}: învață, apoi dă examenul.")
        self.scrie_stare(forta=True)
        ales = None
        try:
            ales = self.naste(cerere)
        except Oprit:
            return
        except Exception as e:  # noqa: BLE001 — o naștere ratată nu oprește fabrica
            self.eveniment("eroare", None, f"Nașterea nu a reușit: {type(e).__name__}: {str(e)[:160]}")
        if cerere:
            self.preluate.append(cerere["id"])
            return
        self.ratate = 0 if ales else self.ratate + 1
        putine = len(self.vii()) < min(LA_INCEPUT, self.com["vii_max"])      # la prima pornire se nasc unul după altul
        self.urmatoarea = prima_libera(self.acum() + (60 if putine and ales else 600 if putine and self.ratate < 6 else self.com["ritm_ore"] * ORA))

    def _spune(self, stare, text):
        self.stare, self.text = stare, text

    def pas(self) -> bool:
        """Un pas al buclei. True = s-a schimbat ceva printre creiere."""
        t = self.acum()
        self.citeste_comenzi()
        s = self._citeste(t)
        s |= self.pensioneaza_cerute()
        vii = cate(len(self.vii()), "creier viu", "creiere vii")
        if not self.com["pornit"]:
            if self.com["asteapta_pagina"]:                  # Cosmin a ales „cât e pagina închisă”: nu e oprită, deci nici defectă
                self._spune("asteapta", f"Așteaptă să fie închisă pagina; {vii} pe umbrele lor.")
            else:
                self._spune("oprit", f"Oprită din Dirijor; {vii} pe umbrele lor.")
        elif self.primeste_intemeietori():
            s = True
            self._spune("asteapta", f"{cate(len(self.vii()), 'creier viu', 'creiere vii')}; a venit unul nou.")
        elif self.ferestre() is None:
            self._spune("fara_date", f"Așteaptă hrană: îi trebuie {cate(EXAMEN, 'zi întreagă', 'zile întregi')} pentru examen și cele dinainte, din care să învețe.")
        else:
            cerere = next((x for x in self.com["nasteri"] if x["id"] not in self.preluate), None)
            self.urmatoarea = min(self.urmatoarea, int(t) + self.com["ritm_ore"] * ORA)      # dacă ritmul s-a scurtat între timp
            if not libera(t):
                self.urmatoarea = max(self.urmatoarea, prima_libera(t))
            elif not cerere and self.primeste_din_arena():
                s = True
            elif cerere or (t >= self.urmatoarea and self.loc_liber()):
                self._runda(cerere)
                s = True
            elif t >= self.urmatoarea:
                self.urmatoarea = int(t) + ORA               # toate locurile sunt ale unor creiere tinere: se mai uită peste o oră
            c = self.B[self.campion]["nume"] if self.campion in self.B else "Bătrânul"
            self._spune("asteapta", f"{cate(len(self.vii()), 'creier viu', 'creiere vii')}; conduce {c}.")
        if s:
            self.salveaza()
            self.scrie_vii()
        self.scrie_stare(forta=s)
        return s

    # ---------- ce se scrie ----------
    def scrie_vii(self):
        scrie_json(self.dosar / "vii.json", {"versiune": 1, "scris_la": int(self.acum()), "campion": self.campion,
                                             "vii": [{"id": i, "nume": self.B[i]["nume"], "specie": self.B[i]["specie"], "model": self.B[i]["model"], "sha256": self.B[i]["sha256"]} for i in self.vii()]})

    def fisa(self, i) -> dict:
        b, d, u = self.B[i], self.dosar_viu(i), self.umbre.get(i) or {}
        x = b["examen"] or {}
        viu = {"zile": len(d), "net_usd": round(sum(v[1] for v in d), 2), "usd_zi": round(float(np.mean([v[1] for v in d])), 2), "umpleri": int(sum(v[3] for v in d)), "usd_zi_batran": round(float(np.mean([v[2] for v in d])), 2)} if d \
            else {"zile": 0, "net_usd": u.get("net_usd"), "usd_zi": None, "umpleri": u.get("umpleri"), "usd_zi_batran": None}
        return {"id": i, "nume": b["nume"], "specie": b["specie"], "generatie": b["generatie"], "parinti": b["parinti"], "copii": sum(i in c["parinti"] and c["stare"] != "respins" for c in self.B.values()), "nascut_la": b["nascut_la"], "plecat_la": b.get("plecat_la"),
                "stare": b["stare"], "motiv": b.get("motiv"), "grupuri": b["grupuri"], "straturi": b["straturi"], "parametri": b["parametri"], "invatat": b["invatat"],
                "examen": {"zile": x.get("zile"), "usd_zi": round(x["usd_zi"], 2), "usd_zi_batran": round(x["usd_zi_batran"], 2), "t": round(x["t"], 2), "trecut": bool(x["trecut"]), **({"din_studiu": True} if x.get("din_studiu") else {})} if x else None, "viu": viu, "cerut_de": b["cerut_de"]}

    def scrie_stare(self, forta=False):
        t = self.acum()
        if not forta and 0 <= t - self._t["stare"] < 60 and self._ultima == (self.stare, self.text):
            return
        self._t["stare"], self._ultima = t, (self.stare, self.text)
        ord_ = {"campion": 0, "viu": 1}
        ids = sorted(self.B, key=lambda i: (ord_.get(self.B[i]["stare"], 2), -self.B[i]["nascut_la"], i))[:200]
        scrie_json(self.dosar / "stare.json", {"versiune": 1, "scris_la": int(t), "simulare": True, "stare": self.stare, "text": self.text, "regula": PROT["pe_ecran"], "protocol": PROT["amprenta"][:12], "campion": self.campion,
                                               "urmatoarea_nastere_la": int(self.urmatoarea) if self.stare in ("asteapta", "antreneaza") and self.urmatoarea else None, "preluate": self.preluate[-60:],
                                               "date": self._rez or {"minute": None, "umpleri": None, "de_la": None, "pana_la": None, "azi_umpleri": None},
                                               "specii": [{"id": "pescar", "nume": "Pescari", "ce_fac": "aleg în fiecare minut unde stau ordinele plasei și cât de adânc", "nascuti": self.numarate["nascuti"], "vii": len(self.vii()),
                                                           "pensionati": self.numarate["pensionati"], "respinsi": self.numarate["respinsi"]}],
                                               "creiere": [self.fisa(i) for i in ids], "evenimente": self.ev})

    def ruleaza(self, oprire, durata=None, pas_s=5.0):
        t0, self.oprire = time.monotonic(), oprire
        while not oprire.is_set() and (durata is None or time.monotonic() - t0 < durata):
            try:
                self.semn()
                self.pas()
            except Exception as e:  # noqa: BLE001 — se scrie și se reia; paznicul repornește numai dacă moare procesul
                self.noteaza(f"eroare în buclă: {type(e).__name__}: {str(e)[:200]}")
                oprire.wait(30)
            oprire.wait(pas_s)
        self.stare, self.text = "oprit", "Procesul s-a oprit."
        self.salveaza()
        self.scrie_stare(forta=True)
