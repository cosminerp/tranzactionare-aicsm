"""Noaptea Arenei, pe stație: `python -m pariuai.arena.noapte --date … --lucru … --piata …`.

Ce face, în ordine, până la ora de oprire:
  1. pregătește lumile care lipsesc (din tranzacțiile deja descărcate);
  2. urcă pe scară creierele înghețate, pe zilele noi pe care nu le-au văzut;
  3. naște rețete: copii ai celor mai buni (una–două gene schimbate, sau genele a doi părinți amestecate) și din când în când una la întâmplare. O rețetă dă examen pe toate zilele vechi, fiecare bucată judecată
     de un creier care nu a învățat din ea; cele slabe pleacă;
  4. din cea mai bună rețetă face un creier învățat din tot, îl îngheață, îl trece pe scară și îl lasă la ușa fabricii (`creiere/din_arena/`). De acolo încolo îl judecă numai zile noi.

Rețeta se alege pe zile vechi; creierul se judecă pe zile noi. Un singur proces, un singur fir, prioritate IDLE. Tace în ferestrele P+V, cât supraveghetorul rulează teste și în afara nopții. Se oprește curat
dacă apare fișierul OPRESTE în dosarul de lucru; tot ce e gata e deja scris, deci se reia de unde a rămas."""
from __future__ import annotations

import os

for _v in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):      # un singur fir; înainte de numpy
    os.environ.setdefault(_v, "1")

import argparse  # noqa: E402
import calendar  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import shutil  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402

from ..creiere import hrana as H, intrari as I, retea as R  # noqa: E402
from . import invatare as In, minte as Mi, motor as Mo, pregatire as Pr, scara as Sc  # noqa: E402

VERSIUNE = 1
ZI = 86400
PV0, PV_CICLU, PV_INAINTE, PV_DUPA = 1798074000, 18000, 180, 900      # deciziile P+V: din 5 în 5 ore; se tace de la 3 minute înainte până la 15 după
ZI0, FALDURI, BLOC = 14, 5, 7                                # primele 14 zile ale unei lumi numai încălzesc scorurile; examenul: bucăți de 7 zile, împărțite în 5 rânduri
POPULATIE, PE_SCARA = 16, 24
PLUS_NOTA = 1.0                                              # USD pe zi: un creier nou se îngheață numai dacă rețeta lui e cu atât peste ale celor de pe scară (cu cât sunt mai mulți, cu atât scara cere mai mult)
GENE_S = {"straturi": [[12], [16], [24], [32], [48], [24, 12]], "rata": [2e-3, 3e-3, 5e-3], "treceri": [6, 8, 10, 14], "dec_rata": [.1, .3, 1.0], "seminte": [1, 2, 3, 4]}
GENE_J = {"judecata": ["r5", "globale", "trasaturi"], "pas": [.5, 1.0]}
SURSE = [g for g in I.GRUPURI if g != "piata"]
USOR = dict(rateaza=.25, zgomot=2.0, samanta=7)              # cât învață: puțin stricat, mereu la fel, ca diferența dintre doi parametri să fie a lor, nu a zarului


class Gata(Exception):
    """S-a terminat noaptea sau s-a cerut oprirea."""


def aproape_de_pv(t, rezerva=0.0) -> bool:
    s = (t - PV0) % PV_CICLU
    return s <= PV_DUPA or s >= PV_CICLU - PV_INAINTE - rezerva


def se_testeaza(cale, acum) -> bool:
    """Supraveghetorul aplicației rulează acum testele unei instalări?"""
    try:
        e = json.loads(Path(cale).read_text(encoding="utf-8"))["evenimente"][0]
        return str(e["msg"]).startswith("Cod nou detectat") and acum - float(e["ts"]) < 3 * 3600
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return False


class Voie:
    """Cheamă-l des: întoarce numai când e voie de lucru; `rezerva` = cât ține pasul următor, ca să nu calce peste o decizie P+V."""

    def __init__(self, pana_la, opreste=None, supraveghetor=None, ceas=time.time, dormi=time.sleep, anunta=lambda m: None, de_la=0.0):
        self.pana_la, self.opreste, self.sup, self.ceas, self.dormi, self.anunta, self.de_la = pana_la, opreste, supraveghetor, ceas, dormi, anunta, de_la
        self._t, self._teste = -1e9, False

    def motiv(self, rezerva=0.0):
        t = self.ceas()
        if t < self.de_la:
            return "așteaptă noaptea"
        if aproape_de_pv(t, rezerva):
            return "tace: decizie P+V"
        if self.sup and t - self._t > 20:
            self._t, self._teste = t, se_testeaza(self.sup, t)
        return "tace: se testează o instalare" if self._teste else None

    def __call__(self, rezerva=0.0):
        spus = None
        while True:
            if self.ceas() + rezerva >= self.pana_la:
                raise Gata("s-a terminat noaptea")
            if self.opreste and Path(self.opreste).exists():
                raise Gata("oprire cerută")
            m = self.motiv(min(rezerva, 600))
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


def scrie_json(cale, d):
    c = Path(cale)
    c.parent.mkdir(parents=True, exist_ok=True)
    t = c.with_name(c.name + ".tmp")
    t.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    H.inlocuieste(t, c)


def citeste_json(cale):
    try:
        return json.loads(Path(cale).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


# ---------- examenul unei rețete ----------
class Scena:
    """Lumile vechi, tăiate în bucăți, și ce a făcut Bătrânul în ele."""

    def __init__(self, lumi, voie=lambda r=0: None, falduri=FALDURI):
        self.L, self.voie, self.falduri = lumi, voie, falduri
        self.norma = np.array(lumi[0].fisa["med"], "f4"), np.array(lumi[0].fisa["ab"], "f4")      # aceeași în toate lumile
        self.B = []                                          # (lumea, de la, până la, faldul)
        for w, L in enumerate(lumi):
            for a in range(ZI0, L.NZ, BLOC):
                if L.NZ - a >= 3:
                    self.B.append((w, a, min(a + BLOC, L.NZ), len(self.B) % falduri))
        self.zi = np.concatenate([L.T0 // ZI + np.arange(a, b) for w, a, b, _f in self.B for L in (lumi[w],)])      # ziua epoch a fiecărei zile judecate
        self.fald = np.concatenate([np.full(b - a, f) for _w, a, b, f in self.B])
        T = []
        for L in lumi:
            with np.load(L.dosar / "randuri.npz", allow_pickle=False) as z:
                r = {k: z[k] for k in ("X", "usd", "gre", "minut", "piata")}
                k = r["minut"] >= L.T0 + 3 * ZI              # în primele trei zile creierul încă nu știe ce e obișnuit
                T.append({c: v[k] for c, v in r.items()})
        self.T = H.uneste(T)
        self.hot = [Pr.batran_dat(L, z["A"], z["loc"]) for L in lumi for z in (np.load(L.dosar / "batran.npz"),)]
        self.r5 = np.concatenate([Sc.traieste_pe(lumi[w], self.hot[w], list(range(a, b)))[0] for w, a, b, _f in self.B])

    def zile_de_invatat(self, fald):
        """[piața-minut] rândurile de învățat pentru un fald: fără zilele lui și fără zilele de lângă ele."""
        rau = {int(z) + d for z in self.zi[self.fald == fald] for d in (-1, 0, 1)}
        return ~np.isin(self.T["minut"] // ZI, sorted(rau))

    def simturi(self, gene, samanta):
        """Ieșirile simțurilor pe bucățile judecate, fiecare de la rețele care nu au învățat din ea."""
        bz = [np.zeros((L.NR, 2, 16), "f4") for L in self.L]
        for f in range(self.falduri):
            self.voie(60)
            k = self.zile_de_invatat(f)
            M = Mi.invata_simturi({c: v[k] for c, v in self.T.items()}, gene, samanta * 100 + f, norma=self.norma, pauza=lambda: self.voie(30))
            for w, a, b, g in self.B:
                if g == f:
                    self.voie(5)
                    r = self.L[w].randuri(a, b)
                    bz[w][r] = Mi.simte(self.L[w], M, [(a, b)])[r]
        return bz

    def pe_zile(self, forma, t, bz, taie=In.TAIE_USD, blocuri=None, **kw):
        med, ab = (np.array(self.L[0].fisa[k]) for k in ("med", "ab"))
        o, cr = [], {}
        for i, (w, a, b, _f) in enumerate(self.B):
            if blocuri is not None and i not in blocuri:
                continue
            if w not in cr:
                cr[w] = forma.creier(t, med, ab, bz[w])
            o.append(In.pe_zile(self.L[w], cr[w], [(a, b)], taie, **kw))
        self.voie()
        return np.concatenate(o)

    def examen(self, gene, samanta=0) -> dict:
        """Câștigul pe zile al rețetei, fiecare zi judecată de un creier care nu a văzut-o, și judecata învățată din toate zilele (pentru creierul care se naște la sfârșit)."""
        bz = self.simturi(gene["simturi"], samanta)
        forma = Mi.Forma(Mi.FETE if gene["judecata"] == "trasaturi" else ())
        ng = len(Mi.GLOBALE)
        TF, t_tot, promis = np.zeros((self.falduri, forma.n)), np.zeros(forma.n), 0.0
        if gene["judecata"] != "r5":
            pas = np.r_[np.full(ng, .2), np.full(forma.n - ng, .15)] * gene["pas"]
            nf = len(forma.fete)
            grup = np.r_[np.arange(ng) + 100, np.zeros(nf, int), np.ones(nf, int)]
            F0, Fp, Fm = In.plimba(lambda t: self.pe_zile(forma, t, bz, **USOR), np.zeros(forma.n), pas)
            for f in range(self.falduri):
                rau = {int(z) + d for z in self.zi[self.fald == f] for d in (-1, 0, 1)}
                k = ~np.isin(self.zi, sorted(rau))
                TF[f] = In.pas_cu_frana(F0[k], Fp[k], Fm[k], pas, grup)[0]
            t_tot, _fr, promis = In.pas_cu_frana(F0, Fp, Fm, pas, grup)
        med, ab = (np.array(self.L[0].fisa[k]) for k in ("med", "ab"))
        x, ora, lich = [], 0.0, 0
        for w, a, b, f in self.B:
            self.voie()
            z, o_, _u, l_ = Sc.traieste_pe(self.L[w], forma.creier(TF[f], med, ab, bz[w]), list(range(a, b)))
            x.append(z)
            ora, lich = min(ora, o_), lich + l_
        x = np.concatenate(x)
        d = x - self.r5
        m, t = Sc.nw(d)
        return {"zile": len(x), "usd_zi": float(x.mean()), "usd_zi_batran": float(self.r5.mean()), "dif": m, "t": t, "nota": m - abs(m / t) if t else m, "fara_3_zile": float(np.sort(d)[:-3].mean()), "ora_rea": ora, "lichidari": lich,
                "t_tot": t_tot.tolist(), "promis": float(promis)}


# ---------- genele ----------
def gene_noi(g) -> dict:
    gr = [s for s in SURSE if g.random() < .8]
    return {"simturi": {"grupuri": gr if len(gr) >= 2 else list(SURSE), **{k: v[g.integers(len(v))] for k, v in GENE_S.items()}}, **{k: v[g.integers(len(v))] for k, v in GENE_J.items()}}


def copil(g, a, b=None) -> dict:
    """Una sau două gene schimbate; cu doi părinți, întâi fiecare genă vine de la unul din ei."""
    c = json.loads(json.dumps(a))
    if b is not None:
        for k in ("grupuri", *GENE_S):
            if g.random() < .5:
                c["simturi"][k] = json.loads(json.dumps(b["simturi"][k]))
        for k in GENE_J:
            if g.random() < .5:
                c[k] = b[k]
    for k in g.choice(["grupuri", *GENE_S, *GENE_J], int(g.integers(1, 3)), replace=False):
        k = str(k)
        if k == "grupuri":
            s = SURSE[g.integers(len(SURSE))]
            y = [x for x in SURSE if (x in c["simturi"][k]) != (x == s)]
            c["simturi"][k] = y if len(y) >= 2 else c["simturi"][k]
        else:
            loc, L = (c["simturi"], GENE_S[k]) if k in GENE_S else (c, GENE_J[k])
            v = [x for x in L if x != loc[k]]
            loc[k] = v[g.integers(len(v))]
    return c


INTAIA = {"simturi": {"grupuri": list(SURSE), "straturi": [24], "rata": 5e-3, "treceri": 10, "dec_rata": .3, "seminte": 3}, "judecata": "r5", "pas": 1.0}      # rețeta de la care s-a pornit


# ---------- noaptea ----------
class Noapte:
    """Starea stă în `date` (mică, o citește ecranul); lumile în `lucru`."""

    def __init__(self, date, lucru, voie, noteaza=print, creiere=None, samanta=None):
        self.date, self.lucru, self.voie, self.creiere = Path(date), Path(lucru), voie, Path(creiere) if creiere else None
        for d in (self.date / "jucatori", self.lucru / "lumi"):
            d.mkdir(parents=True, exist_ok=True)
        self._scrie = noteaza
        self.S = citeste_json(self.date / "arena.json") or {"versiune": VERSIUNE, "nr": 0, "retete": {}, "jucatori": {}, "evenimente": [], "nopti": [], "zile_traite": 0, "scara": None}
        self.zar = np.random.default_rng(samanta)
        self.stare, self.text, self.t0, self._zt = "lucreaza", "Pornește.", int(voie.ceas()), Mo.TRAITE[0]
        self.noaptea = {"de_la": self.t0, "nascute": 0, "zile_traite": 0}
        voie.anunta = lambda m: self.spune("asteapta" if m else "lucreaza", m or "Lucrează din nou.")

    def noteaza(self, m):
        self._scrie(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {m}")

    def spune(self, stare, text):
        if (stare, text) != (self.stare, self.text):
            self.noteaza(text)
        self.stare, self.text = stare, text
        self.scrie_stare()

    def eveniment(self, fel, text):
        self.S["evenimente"] = [{"t": int(self.voie.ceas()), "fel": fel, "text": text[:300]}, *self.S["evenimente"]][:60]
        self.noteaza(text)

    def salveaza(self):
        n = Mo.TRAITE[0] - self._zt
        self._zt += n
        self.S["zile_traite"] += n
        self.noaptea["zile_traite"] += n
        scrie_json(self.date / "arena.json", self.S)
        self.scrie_stare()

    def scrie_stare(self):
        R_ = sorted(self.S["retete"].values(), key=lambda r: -r["examen"]["nota"])
        scrie_json(self.date / "stare.json", {"versiune": VERSIUNE, "scris_la": int(self.voie.ceas()), "simulare": True, "stare": self.stare, "text": self.text, "motor": "repede" if Mo.C is not None else "lent",
                                              "noaptea": self.noaptea, "zile_traite": self.S["zile_traite"], "scara": self.S["scara"],
                                              "retete": [{"id": r["id"], "generatie": r["generatie"], "parinti": r["parinti"], **{k: round(r["examen"][k], 2) for k in ("usd_zi", "usd_zi_batran", "dif", "t", "nota")}, "gene": r["gene"]} for r in R_[:12]],
                                              "evenimente": self.S["evenimente"][:30]})

    # ---------- 2. scara ----------
    def urca_pe_scara(self, lumi, caderi=()):
        """Toate creierele înghețate, pe zilele pe care nu le-au văzut; și prin zilele de prăbușire, unde se judecă numai cât pierd și dacă rămân în viață."""
        J = [{"id": Sc.MARTOR, "nume": "Martorul (nu face nimic)", "fel": "martor", "zile": {}}, {"id": Sc.BATRAN, "nume": "Bătrânul (R5)", "fel": "regula", "zile": {}, "prabusiri": {}, "lichidari": 0}]
        for L in caderi:
            b = np.load(L.dosar / "batran.npz")
            x, _o, _u, lich = Sc.traieste_pe(L, Pr.batran_dat(L, b["A"], b["loc"]), list(range(L.NZ)))
            J[1]["prabusiri"][L.dosar.name] = round(float(x.sum()), 2)
            J[1]["lichidari"] += lich
        for i, j in list(self.S["jucatori"].items()):
            try:
                forma, t, simt, fisa = Mi.citeste_creier(self.date / "jucatori" / f"{i}.npz")
            except (OSError, ValueError, KeyError) as e:
                self.eveniment("eroare", f"{j['nume']} nu se poate citi ({type(e).__name__}); iese de pe scară.")
                del self.S["jucatori"][i]
                continue
            r = {"id": i, "nume": j["nume"], "fel": "creier", "zile": {}, "prabusiri": {}, "ora_rea": 0.0, "lichidari": 0, "nascut_la": j["nascut_la"]}
            for L in caderi:
                self.voie(10)
                x, _o, _u, lich = Sc.traieste_pe(L, forma.creier(t, np.array(L.fisa["med"]), np.array(L.fisa["ab"]), Mi.simte(L, simt)), list(range(L.NZ)))
                r["prabusiri"][L.dosar.name], r["lichidari"] = round(float(x.sum()), 2), r["lichidari"] + lich
            for L in lumi:
                z = [d for d in Sc.zile_nevazute(L.T0, L.NZ, j["vazut"]) if d >= ZI0]
                if not z:
                    continue
                self.voie(20)
                x, ora, _u, lich = Sc.traieste_pe(L, forma.creier(t, np.array(L.fisa["med"]), np.array(L.fisa["ab"]), Mi.simte(L, simt, [(a, b) for a, b in In.bucati(z, 10 ** 6)])), z)
                r["zile"].update({str(L.T0 // ZI + d): round(float(v), 4) for d, v in zip(z, x)})
                r["ora_rea"], r["lichidari"] = min(r["ora_rea"], ora), r["lichidari"] + lich
            J.append(r)
        toate = {d for r in J for d in r["zile"]}
        for L in lumi:                                       # martorul și Bătrânul, pe toate zilele pe care le-a trăit cineva
            z = [d for d in range(ZI0, L.NZ) if str(L.T0 // ZI + d) in toate]
            if z:
                b = np.load(L.dosar / "batran.npz")
                x = Sc.traieste_pe(L, Pr.batran_dat(L, b["A"], b["loc"]), z)[0]
                J[0]["zile"].update({str(L.T0 // ZI + d): 0.0 for d in z})
                J[1]["zile"].update({str(L.T0 // ZI + d): round(float(v), 4) for d, v in zip(z, x)})
        vechi = (self.S["scara"] or {}).get("sus")
        self.S["scara"] = Sc.urca(J)
        if self.S["scara"]["sus"] != vechi:
            self.eveniment("scara", self.S["scara"]["de_ce"])
        if len(self.S["jucatori"]) > PE_SCARA:               # pleacă cel mai slab dintre cei cu destule zile
            T = [r for r in self.S["scara"]["trepte"] if r["fel"] == "creier" and r["zile"] >= Sc.ZILE_MIN]
            for r in sorted(T, key=lambda r: r["nota"])[:len(self.S["jucatori"]) - PE_SCARA]:
                self.S["jucatori"].pop(r["id"], None)
                self.eveniment("plecare", f"{r['nume']} coboară de pe scară: {r['fata_de_batran']:+.1f} USD pe zi față de Bătrânul, pe {r['zile']} zile nevăzute.")
        self.salveaza()

    # ---------- 3. rețetele ----------
    def _alege_parinti(self):
        o = sorted(self.S["retete"].values(), key=lambda r: -r["examen"]["nota"])
        k = lambda: o[min(int(self.zar.integers(0, 4)), int(self.zar.integers(0, len(o))))]
        a = k()
        b = k() if self.zar.random() < .35 else None
        return a, b if b is not None and b["id"] != a["id"] else None

    def naste_reteta(self, sc, amprenta):
        """O rețetă nouă dă examen; dacă e mai bună decât cea mai slabă, intră în locul ei."""
        P = self.S["retete"]
        vechi = [r for r in P.values() if r["amprenta"] != amprenta]
        if vechi:                                            # au apărut zile noi: întâi se refac examenele celor vechi, ca toți să fie judecați pe aceleași zile
            r = max(vechi, key=lambda r: r["examen"]["nota"])
            r["examen"], r["amprenta"] = sc.examen(r["gene"], r["samanta"]), amprenta
            self.salveaza()
            return r
        if not P:
            g, par = INTAIA, []
        elif self.zar.random() < .2:
            g, par = gene_noi(self.zar), []
        else:
            a, b = self._alege_parinti()
            g, par = copil(self.zar, a["gene"], b["gene"] if b else None), [a["id"]] + ([b["id"]] if b else [])
        if any(r["gene"] == g for r in P.values()):
            return None
        s = int(self.zar.integers(1 << 20))
        x = sc.examen(g, s)
        self.S["nr"] += 1
        self.noaptea["nascute"] += 1
        i = f"r{self.S['nr']}"
        P[i] = {"id": i, "gene": g, "parinti": par, "generatie": 1 + max([P[p]["generatie"] for p in par if p in P], default=0), "samanta": s, "examen": x, "amprenta": amprenta, "nascuta_la": int(self.voie.ceas())}
        self.noteaza(f"rețeta {i}: {x['dif']:+.1f} USD pe zi față de Bătrânul (t {x['t']:.1f}), nota {x['nota']:+.1f}")
        while len(P) > POPULATIE:
            del P[min(P, key=lambda k: P[k]["examen"]["nota"])]
        self.salveaza()
        return P.get(i)

    # ---------- 4. creierul nopții ----------
    def ingheata(self, sc, r, lumi):
        """Creierul rețetei r, învățat din toate zilele; de aici încolo nu se mai schimbă și îl judecă numai zile noi."""
        g, x = r["gene"], r["examen"]
        self.spune("lucreaza", f"Îngheață creierul celei mai bune rețete ({r['id']}).")
        M = Mi.invata_simturi(sc.T, g["simturi"], r["samanta"], norma=sc.norma, pauza=lambda: self.voie(30))
        forma = Mi.Forma(Mi.FETE if g["judecata"] == "trasaturi" else ())
        n = 1 + max([int(k[1:]) for k in self.S["jucatori"]] + [self.S.get("nr_jucatori", 0)], default=0)
        i, nume, acum = f"g{n}", f"Gladiatorul {n}", int(self.voie.ceas())
        self.S["nr_jucatori"] = n
        vazut = [[L.T0, L.T0 + L.NZ * ZI] for L in lumi]
        fisa = {"id": i, "nume": nume, "nascut_la": acum, "reteta": r["id"], "vazut": vazut, "examen": {k: x[k] for k in ("zile", "usd_zi", "usd_zi_batran", "dif", "t", "nota")}}
        Mi.scrie_creier(self.date / "jucatori" / f"{i}.npz", forma, x["t_tot"], M, **fisa)
        self.S["jucatori"][i] = {**fisa, "amprenta": r["amprenta"]}
        self.eveniment("nastere", f"{nume} s-a născut din rețeta {r['id']}: la examen {x['dif']:+.1f} USD pe zi față de Bătrânul (t {x['t']:.1f}). De acum îl judecă numai zile noi.")
        if self.creiere is not None and x["nota"] > 0:       # la ușa fabricii: acolo mai dă un examen și stă în umbră
            d = self.creiere / "din_arena"
            d.mkdir(parents=True, exist_ok=True)
            tmp = d / f"{i}.npz.tmp"
            R.salveaza(tmp, Mi.spre_fabrica(forma, x["t_tot"], M), id=i, nume=nume, nascut_la=acum, din="arena")
            sha = hashlib.sha256(tmp.read_bytes()).hexdigest()
            H.inlocuieste(tmp, d / f"{i}.npz")
            scrie_json(d / f"{i}.json", {**fisa, "model": f"{i}.npz", "sha256": sha, "grupuri": g["simturi"]["grupuri"], "straturi": g["simturi"]["straturi"]})
        self.salveaza()
        return i

    def ruleaza(self, lumi, max_retete=None):
        """lumi: [(Lume, „vechi” | „nou” | „cadere”)]: din cele vechi se învață; pe toate se urcă scara (fiecare creier numai pe zilele nevăzute de el); cele de cădere spun numai cât pierde și dacă supraviețuiește."""
        vechi, toate, caderi = [L for L, r in lumi if r == "vechi"], [L for L, r in lumi if r != "cadere"], [L for L, r in lumi if r == "cadere"]
        try:
            self.spune("lucreaza", "Judecă pe scară creierele înghețate.")
            self.urca_pe_scara(toate, caderi)
            if vechi:
                self.spune("lucreaza", "Pregătește examenul: Bătrânul trăiește toate zilele vechi.")
                sc = Scena(vechi, self.voie)
                am = hashlib.sha256(json.dumps([[L.fisa["T0"], L.NZ, L.M, L.NR] for L in vechi]).encode()).hexdigest()[:12]
                k = 0
                while max_retete is None or k < max_retete:
                    self.voie(120)
                    n = len(self.S["retete"])
                    self.spune("lucreaza", f"Naște rețete: {self.noaptea['nascute']} în noaptea asta, {n} în viață.")
                    self.naste_reteta(sc, am)
                    k += 1
        except Gata as e:
            self.noteaza(str(e))
        try:                                                 # creierul nopții: numai dacă rețeta cea mai bună le întrece pe cele deja înghețate sau dacă între timp au apărut zile noi
            P = [r for r in self.S["retete"].values() if vechi and r["amprenta"] == am]
            if P:
                r = max(P, key=lambda r: r["examen"]["nota"])
                if r["examen"]["nota"] > max([j["examen"]["nota"] for j in self.S["jucatori"].values() if j["amprenta"] == am], default=-1e9) + PLUS_NOTA:
                    self.voie.pana_la += 900                 # îngheață și dacă noaptea s-a încheiat între timp: ține sub un sfert de oră
                    self.ingheata(sc, r, vechi)
        except (Gata, UnboundLocalError):
            pass
        self.salveaza()                                      # aduce la zi numărul zilelor trăite
        self.spune("gata", f"Gata pe noaptea asta: {self.noaptea['nascute']} rețete, {self.noaptea['zile_traite']} zile de piață trăite.")
        self.S["nopti"] = [{**self.noaptea, "pana_la": int(self.voie.ceas())}, *self.S["nopti"]][:60]
        self.salveaza()


# ---------- pornirea ----------
def urmatoarea(t, ora) -> float:
    """Prima clipă de după t când ceasul de pe perete arată `ora`."""
    h, m = (int(x) for x in ora.split(":"))
    x = time.localtime(t)
    e = time.mktime((x.tm_year, x.tm_mon, x.tm_mday, h, m, 0, 0, 0, -1))
    return e if e > t else time.mktime((x.tm_year, x.tm_mon, x.tm_mday + 1, h, m, 0, 0, 0, -1))


def noaptea_asta(t, de_la="22:30", pana_la="07:00") -> tuple:
    """(când începe, când se termină) noaptea în care suntem sau, ziua, cea care vine."""
    a, b = urmatoarea(t, de_la), urmatoarea(t, pana_la)
    return (t, b) if b < a else (a, urmatoarea(a, pana_la))


def pregateste_lumile(date_piata, lucru, app, voie, noteaza, iulie=False, luna=False):
    """Lumile care se pot face din ce e descărcat. Luna de probă a fabricii (23.11–23.12) nu se atinge până nu o deschide ea (`luna`); atunci lumea curge neîntrerupt de la 1 octombrie până ieri.
    Iulie–septembrie intră numai după ce a fost deschisă o dată, ca probă (`iulie`)."""
    P, C, aici = Path(date_piata), Path(lucru) / "lumi", Path(__file__).parent
    tick = {x["symbol"]: x["tickSize"] for x in json.loads((P / "kraken_instrumente.json").read_text(encoding="utf-8"))}
    clase = {k: v["clasa"] for k, v in json.loads((Path(app) / "pariuai" / "curajos" / "piete.json").read_text(encoding="utf-8"))["piete"].items()}
    z = json.loads((aici / "norma.json").read_text(encoding="utf-8"))
    if z["nume"] != I.NUME:
        raise ValueError("normalizarea e pentru altă listă de intrări")
    norma, trecut = (np.array(z["med"], "f4"), np.array(z["ab"], "f4")), np.array(z["trecut_mediu"])
    sp = citeste_json(aici / "spread_dev.json") or {}
    L = ([] if luna else [("oct_nov", "formator", 1790812800, 53)]) + ([("iul_sep", "formator_iul_sep", 1782864000, 92)] if iulie else [])
    o = []

    def spread(pf, nz):                                      # spreadul zilnic al piețelor fără cotații la minut; după ultima zi știută rămâne cel de atunci
        x = np.array(sp.get(pf, [None]), float)[:nz]
        return None if pf not in sp else np.r_[x, np.full(nz - len(x), x[np.isfinite(x)][-1] if np.isfinite(x).any() else np.nan)]
    for nume, brut, T0, nz in L:
        d = C / nume
        if not (d / "randuri.npz").exists():
            if len(list((P / brut).glob("PF_*_executii.csv.gz"))) < 40:
                noteaza(f"lumea {nume}: datele nu sunt încă aici ({brut})")
                continue
            voie(300)
            noteaza(f"face lumea {nume}")
            Pr.construieste(P / brut, d, T0, nz, tick, clase, orar=P / "kraken_orar.csv.gz", finantare=P / "kraken_finantare.csv.gz", norma=norma, noteaza=noteaza,
                            spread=(lambda pf, nz=nz: spread(pf, nz)) if T0 == 1790812800 else None)
        o.append((Mo.Lume(d), "vechi"))
    if luna:
        D = zilele_vii(P)
        nz = 84 + len(D)
        voie(600)
        o.append((_lume_care_creste(C, "oct", [P / "formator", *D], 1790812800, nz, tickuri=tick, clase=clase, orar=P / "kraken_orar.csv.gz", finantare=P / "kraken_finantare.csv.gz", norma=norma, noteaza=noteaza,
                                    spread=lambda pf: spread(pf, nz), luna_deschisa=True), "vechi"))
    else:
        v = lumea_vie(P, lucru, tick, clase, norma, voie, noteaza)
        if v:
            o.append(v)
    for z in sorted((P / "caderi").glob("20??-??-??")):      # ziua prăbușirii, împreună cu cea dinainte
        T1 = int(calendar.timegm(time.strptime(z.name, "%Y-%m-%d")))
        ieri, d = z.with_name(time.strftime("%Y-%m-%d", time.gmtime(T1 - ZI))), C / f"cadere_{z.name}"
        if not ieri.is_dir() or min(len(list(x.glob("PF_*_executii.csv.gz"))) for x in (z, ieri)) < 20 or T1 + ZI > Pr.INCHIS[0] and T1 - ZI < Pr.INCHIS[1]:
            continue
        if not (d / "batran.npz").exists():
            voie(120)
            Pr.construieste([ieri, z], d, T1 - ZI, 2, tick, clase, orar=P / "kraken_orar.csv.gz", finantare=P / "kraken_finantare.csv.gz", norma=norma, invata=False, trecut_fix=trecut, noteaza=noteaza)
        o.append((Mo.Lume(d), "cadere"))
    return o


VIU0 = 1798070400                                            # 24.12.2026, prima zi de după luna de probă a fabricii


def zi_text(t):
    return time.strftime("%Y-%m-%d", time.gmtime(t))


def descarca_zilele(date_piata, voie, noteaza, script=None, python=None, acum=None):
    """Zilele încheiate de după 24.12 care nu sunt încă pe disc, cu descărcătorul care e deja pe stație (`date_m.py`: istoria publică Kraken și Binance, numai citire; tace singur în ferestrele P+V)."""
    import subprocess
    P = Path(date_piata)
    script = Path(script) if script else P.parent / "modele" / "lent" / "date_m.py"
    if not script.exists():
        noteaza(f"nu are cu ce lua zilele noi: lipsește {script}")
        return 0
    n = 0
    for t in range(VIU0, int(acum or voie.ceas()) // ZI * ZI, ZI):
        nume = f"arena_{zi_text(t)}"
        if (citeste_json(P / f"stare_m_{nume}.json") or {}).get("GATA"):
            continue
        voie(900)
        noteaza(f"ia ziua {zi_text(t)}")
        r = subprocess.run([python or getattr(sys, "_base_executable", None) or sys.executable, str(script), nume, zi_text(t), zi_text(t + ZI), "toate"], timeout=5400, check=False)
        n += r.returncode == 0
    return n


def zilele_vii(date_piata) -> list:
    """Dosarele zilelor noi, la rând de la 24.12, câte sunt întregi."""
    P, D = Path(date_piata), []
    while (citeste_json(P / f"stare_m_arena_{zi_text(VIU0 + len(D) * ZI)}.json") or {}).get("GATA"):
        D.append(P / f"arena_{zi_text(VIU0 + len(D) * ZI)}")
    return D


def _lume_care_creste(C, nume, brut, T0, nz, **k):
    """O lume care se reface când apar zile noi; cele mai scurte dinainte se șterg."""
    d = C / f"{nume}_{nz}"
    if not (d / "randuri.npz").exists():
        Pr.construieste(brut, d, T0, nz, **k)
        for v in C.glob(f"{nume}_*"):
            if v != d and v.name[len(nume) + 1:].isdigit():
                shutil.rmtree(v, ignore_errors=True)
    return Mo.Lume(d)


def lumea_vie(date_piata, lucru, tick, clase, norma, voie, noteaza):
    """Lumea zilelor noi, singură: (lumea, rolul) sau None cât are sub 15 zile (primele 14 numai încălzesc scorurile). De la trei săptămâni se și învață din ea: fiecare creier e judecat oricum numai pe
    zilele de după înghețarea lui."""
    P, D = Path(date_piata), zilele_vii(date_piata)
    if len(D) <= ZI0:
        noteaza(f"zile noi: {len(D)}; scara are nevoie de cel puțin {ZI0 + 1}")
        return None
    voie(300)
    L = _lume_care_creste(Path(lucru) / "lumi", "viu", D, VIU0, len(D), tickuri=tick, clase=clase, orar=P / "kraken_orar.csv.gz", finantare=P / "kraken_finantare.csv.gz", norma=norma, noteaza=noteaza)
    return L, "vechi" if len(D) >= ZI0 + BLOC else "nou"


def main(argv=None) -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--date", required=True, help="starea mică: D:/AITrading/date/arena")
    a.add_argument("--lucru", required=True, help="lumile: D:/AITrading_lucru/arena")
    a.add_argument("--piata", required=True, help="datele brute: D:/AITrading_lucru/date_piata")
    a.add_argument("--app", required=True, help="D:/AITrading")
    a.add_argument("--fabrica", help="D:/AITrading/date/creiere: aici se lasă creierele bune (în din_arena/); fără el, nu iese nimic din Arenă")
    a.add_argument("--dela", default="22:30", help="ora locală de la care are voie; pornită mai devreme, așteaptă")
    a.add_argument("--pana", default="07:00", help="ora locală de oprire")
    a.add_argument("--descarca", action="store_true", help="ia întâi zilele noi care lipsesc (date_m.py, 5–6 minute pe zi, numai citire publică)")
    a.add_argument("--iulie", action="store_true", help="iulie–septembrie a fost deja deschisă ca probă: se poate învăța din ea")
    a.add_argument("--luna", action="store_true", help="fabrica și-a deschis luna de probă (23.11–23.12): lumea curge de la 1 octombrie până ieri")
    a.add_argument("--durata", type=float, help="secunde (o probă scurtă)")
    a.add_argument("--retete", type=int, help="cel mult atâtea rețete (o probă scurtă)")
    a = a.parse_args(argv)
    prioritate_mica()
    for f in (sys.stdout, sys.stderr):
        if hasattr(f, "reconfigure"):
            f.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    from ..plasa.__main__ import Lacat
    Path(a.lucru).mkdir(parents=True, exist_ok=True)
    lacat = Lacat(Path(a.lucru) / "lacat")
    if not lacat.incuie():
        print("altă Arenă lucrează deja; ies")
        return 3
    from . import proba
    ok, text = proba.verifica_motorul(Path(a.lucru) / "proba")
    print(text)
    if not ok:
        Mo.C = None
    t = time.time()
    de_la, pana_la = (t, t + a.durata) if a.durata else noaptea_asta(t, a.dela, a.pana)
    voie = Voie(pana_la, Path(a.lucru) / "OPRESTE", Path(a.app) / "date" / "supraveghetor.json", de_la=de_la)
    N = Noapte(a.date, a.lucru, voie, creiere=a.fabrica)
    try:
        voie()
        if a.descarca:
            N.spune("lucreaza", "Ia zilele noi.")
            descarca_zilele(a.piata, voie, N.noteaza)
        N.spune("lucreaza", "Pregătește lumile.")
        lumi = pregateste_lumile(a.piata, a.lucru, a.app, voie, N.noteaza, a.iulie, a.luna)
    except Gata as e:
        N.spune("gata", str(e))
        return 0
    if not lumi:
        N.spune("fara_date", "Nu are încă din ce trăi: lipsesc tranzacțiile descărcate.")
        return 0
    N.ruleaza(lumi, a.retete)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
