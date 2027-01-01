"""Ora creierului geometric: aduce barele încheiate, caută formele, le notează, urmărește ce a ieșit din cele dinainte și scrie ce se vede. O dată pe noapte învață din nou și dă examen.

Examenul nopții sunt douăsprezece, câte unul pe fiecare din ultimele 12 trimestre: de fiecare dată rețeaua învață numai din ce a fost înainte, alege formele cele mai bune (prima zecime) și se vede ce au adus, după
costuri. Un singur trimestru bun poate fi noroc: la studiu, prima rețetă aducea în ultimul trimestru din 2026 +0,6% de formă, dar pe toate la un loc ieșea pe zero. Trece cu două treimi din trimestre pe plus și cu un t
peste un prag care crește cu numărul rețetelor încercate (din multe, una iese bine și din noroc). T-ul se socotește pe bucăți de zece zile, cât ține cea mai lungă formă: zilele vecine văd aceleași mișcări. Dacă lipsește
un trimestru, examenul e incomplet și nu se numără."""
from __future__ import annotations

import json
import math
import shutil
import sqlite3
import time
from collections import Counter
from pathlib import Path
from statistics import NormalDist

import numpy as np

from ..antrenare import pornita
from ..atelier import fereastra
from ..atelier.aduce import Oprit
from ..atelier.panou import INCEPUT, Panou
from ..atelier.registru import citeste_json
from ..dirijor.unelte import scrie_atomic
from . import forme as G, invata as I

VERSIUNE, CERE, INAPOI, PE_ECRAN, USD = 1, 420, 48, 12, 1500  # câte bare se citesc de fiecare piață; cel mult câte ore pierdute se recuperează; câte forme se desenează; cât ar pune pe una
FEREASTRA = {1: 6, 4: 3, 24: 2}                              # câte bare rămâne „proaspătă” o formă
TRIMESTRE, COPII, T_TRECE, MINIM = 12, 2, 2.0, (20_000, 500)   # câte examene, unul pe trimestru; copii pe noapte; cazuri: cel puțin atâtea de învățat, de judecat
RETETA = {"straturi": [96, 32], "treceri": 20, "pas": 4e-3, "strange": 1e-3, "amintire": 0}
GENE = {"straturi": [[24, 12], [48, 16], [96, 32], [128, 48]], "treceri": [10, 15, 20], "pas": [2e-3, 4e-3, 8e-3], "strange": [1e-4, 1e-3, 3e-3], "amintire": [0, 730, 1460]}      # amintire: în câte zile se înjumătățește greutatea unui caz; 0 = nu uită
DEPARTE, VII_MIN = 30, 200                                   # zile între două examene care se numără; forme trimise la timp și încheiate pe viu, de la primul dintre ele
BUCATA, PE_ORA = 240, 3                                      # ore într-o bucată de timp socotită o singură observație; câte forme s-ar trimite spre bani la fiecare oră
INCERCATE = 12                                               # rețetele încercate la studiu, pe aceleași trimestre: și ele ridică pragul copiilor
SCHEMA = """CREATE TABLE IF NOT EXISTS forme (id INTEGER PRIMARY KEY, g INTEGER NOT NULL, tf INTEGER NOT NULL, piata TEXT NOT NULL, tip TEXT NOT NULL, sens INTEGER NOT NULL, pret REAL NOT NULL, atr REAL NOT NULL, vol REAL NOT NULL,
  nivel REAL NOT NULL, puncte TEXT NOT NULL, scor REAL, ales INTEGER NOT NULL DEFAULT 0, r REAL, net REAL, cum TEXT, UNIQUE (g, tf, piata, tip));
CREATE INDEX IF NOT EXISTS forme_deschise ON forme (r, g);"""
secunda = lambda g: (int(g) + INCEPUT) * 3600                # noqa: E731
mic = lambda n: n if n[:2] in ("W ", "M ", "AB") or n.startswith("Gartley") else n[0].lower() + n[1:]      # noqa: E731


def reusite() -> dict:
    """{tf: {tip: [din 100 câte ies pe plus, aceleași intrări la întâmplare, cazuri, net mediu %]}}, din studiul pe toate piețele, martie 2022 – decembrie 2026."""
    return json.loads(Path(__file__).with_name("reusite.json").read_text("utf-8"))


def incarca(f):
    with np.load(f, allow_pickle=False) as z:
        n, m = int(z["seminte"]), int(z["straturi"])
        return {"medie": z["medie"], "abatere": z["abatere"], "retele": [[(z[f"W{s}_{k}"], z[f"B{s}_{k}"]) for k in range(m)] for s in range(n)], "meta": json.loads(str(z["meta"]))}


def pastreaza(f, M, meta):
    o = {"medie": M["medie"], "abatere": M["abatere"], "seminte": len(M["retele"]), "straturi": len(M["retele"][0]), "meta": json.dumps(meta, ensure_ascii=False)}
    for s, Q in enumerate(M["retele"]):
        for k, (W, B) in enumerate(Q):
            o[f"W{s}_{k}"], o[f"B{s}_{k}"] = W, B
    t = Path(f).with_suffix(".nou.npz")
    np.savez_compressed(t, **o)
    t.replace(f)


def sirul(s, trecut, ora) -> dict:
    """Examenele care se numără: primul trecut, apoi câte unul la cel puțin DEPARTE zile de cel dinainte. În nopți vecine examenul vede aproape aceleași forme: trei la rând ar dovedi cât unul singur.
    Un examen picat o ia de la capăt."""
    if not trecut:
        return {"n": 0}
    if not (s or {}).get("n"):
        return {"n": 1, "prima": int(ora), "ultima": int(ora)}
    return {**s, "n": s["n"] + 1, "ultima": int(ora)} if ora - s["ultima"] >= 24 * DEPARTE - 12 else s


def primeste(s, vii) -> bool:
    """Bani de probă numai cu trei examene numărate și cu formele alese pe viu, de la primul examen încoace, pe plus după costuri. `vii` numără numai formele trimise la ora lor; cele recuperate după o pauză nu sunt alegeri
    făcute înaintea rezultatului."""
    return bool((s or {}).get("n", 0) >= 3 and vii["n"] >= VII_MIN and (vii["net_pct"] or 0) > 0)


class Geometru:
    def __init__(self, dosar, net, oprire=None, ceas=time.time, fus=None):
        self.d, self.net, self.oprire, self.ceas = Path(dosar), net, oprire, ceas
        if fus is None:
            from ..oracol.unelte import fus_ro as fus
        self.fus = fus
        self.d.mkdir(parents=True, exist_ok=True)
        self.c = sqlite3.connect(self.d / "geometrie.db", timeout=20)
        self.c.executescript("PRAGMA journal_mode=WAL;" + SCHEMA)
        if "trimis" not in [x[1] for x in self.c.execute("PRAGMA table_info(forme)")]:
            self.c.execute("ALTER TABLE forme ADD COLUMN trimis INTEGER NOT NULL DEFAULT 0")      # 1 = aleasă la ora ei, între primele trei pe piețe lichide: exact ce ar fi primit bani
        self.stare = citeste_json(self.d / "stare.json", {}) or {}
        self.pe_ecran = lambda: None

    def voie(self):
        """Chemată la fiecare pas lung: în ferestrele P+V și la oprire se lasă totul; ce era început se reia data viitoare."""
        if self.oprire is not None and self.oprire.is_set() or fereastra(self.ceas()):
            raise Oprit()

    # ---------- datele ----------
    def panoul(self) -> Panou:
        """Istoricul Atelierului, copiat o dată; coada lui de la capăt e a noastră."""
        a, p = self.d.parent / "atelier" / "panou", self.d / "panou"
        p.mkdir(exist_ok=True)
        for f in a.glob("baza_*.npz"):
            g = p / f.name
            if not g.is_file() or g.stat().st_size != f.stat().st_size:
                shutil.copyfile(f, g.with_suffix(".nou"))
                g.with_suffix(".nou").replace(g)
                (p / "coada.npz").unlink(missing_ok=True)    # istoric nou: coada pornește din nou de la a lui
        c = a / "coada.npz"                                  # capătul se ia mereu de la el (acolo sunt și finanțarea, pozițiile deschise, conturile LONG); orele de după le aducem noi
        semn = f"{c.stat().st_mtime_ns}" if c.is_file() else ""
        if semn and (semn != self.stare.get("coada_atelier") or not (p / "coada.npz").is_file()):
            shutil.copyfile(c, p / "coada.nou")
            (p / "coada.nou").replace(p / "coada.npz")
            self.stare["coada_atelier"] = semn
        return Panou(p)

    def aduce(self, P, ora) -> int:
        """Barele încheiate până la `ora`, pentru toate piețele care se tranzacționează. Întoarce câte piețe au răspuns."""
        from ..atelier.clase import clasa
        vii, n = self.net.piete(), 0
        if not vii:
            raise ConnectionError("lista piețelor a venit goală")
        P.vii = np.array([s in vii for s in P.S])
        for s in sorted(vii):
            m = P.nr.get(s)
            capat = ora - 24 * 300 if m is None else int(P.t0[m]) + len(P.c[m])
            L = self.net.lumanari(s, max(min(capat, ora) - 2, 0), ora)
            if L is not None:
                if m is None:
                    m = P.piata_noua(s, clasa(s, vii[s]))
                P.adauga(m, *L)
                n += 1
            if m is not None:
                P.intinde(m, ora)
        P.aseaza()
        P.scrie_coada()
        return n

    def model(self):
        for f in (self.d / "model.npz", Path(__file__).with_name("model.npz")):
            try:
                M = incarca(f)
                if M["medie"].shape == (len(I.NUME),):
                    return M
            except (OSError, ValueError, KeyError):
                continue
        return None

    # ---------- o oră ----------
    def lucreaza(self):
        ora = int(self.ceas() // 3600) - INCEPUT             # prima oră încă neîncheiată
        P = self.panoul()
        n = self.aduce(P, ora)
        B, M, lume = I.btc(P), self.model(), I.lumea(P)
        prag = float((M or {}).get("meta", {}).get("prag", 0.0))
        de_la = max(int(self.stare.get("privit_pana") or ora - 1) + 1, ora - INAPOI)
        vazute, vii = 0, [m for m in range(len(P.S)) if P.vii[m] and not P.activ[m]]
        for m in vii:
            for tf in I.TF:
                L, X, _q = I.cazuri(P, m, tf, B, de_la, CERE, lume)
                p = I.spune(M, X) if M and len(L) else [None] * len(L)
                for (t, g, _i, pct, nv, a, vol), s in zip(L, p):
                    sens = 1 if G.TIPURI[t][0] == "LONG" else -1
                    b0 = g - tf * (_i + 1)                   # ora la care începe bara 0 a feliei citite
                    self.c.execute("INSERT OR IGNORE INTO forme (g, tf, piata, tip, sens, pret, atr, vol, nivel, puncte, scor, ales) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                                   (g, tf, P.S[m], t, sens, float(P.c[m][g - 1 - int(P.t0[m])]), a, vol, nv, json.dumps([[b0 + tf * (x + 1), float(f"{y:.7g}")] for x, y in pct]), None if s is None else round(float(s), 4),
                                    int(s is not None and s >= prag)))
                    vazute += 1
        for id_, g, tf, s, sens, a, vol in self.c.execute("SELECT id, g, tf, piata, sens, atr, vol FROM forme WHERE r IS NULL").fetchall():
            m = P.nr.get(s)
            r = I.rezultat(P, m, g, sens, a, vol, tf) if m is not None else None
            if r:
                self.c.execute("UPDATE forme SET net=?, r=?, cum=? WHERE id=?", (round(r[0], 4), round(r[1], 4), r[2], id_))
            elif ora - g > 24 * 40:
                self.c.execute("DELETE FROM forme WHERE id=?", (id_,))      # contract scos: nu se mai află niciodată
        if self.ceas() - secunda(ora) <= 900:                # cât mai e valabil un semnal; ce s-a văzut mai târziu e numai recuperare
            self.c.execute(f"UPDATE forme SET trimis=1 WHERE id IN (SELECT id FROM forme WHERE ales=1 AND g=? AND vol>=1000000 AND r IS NULL ORDER BY scor DESC LIMIT {PE_ORA})", (ora,))
        self.c.commit()
        self.stare.update(privit_pana=ora, ora_facuta=ora + INCEPUT, piete=len(vii), au_raspuns=n)
        self.scrie(P, ora, len(vii), M)
        t = self.ceas()
        zi = time.strftime("%Y-%m-%d", time.gmtime(t + self.fus(t)))
        if self.stare.get("noaptea") != zi and time.gmtime(t + self.fus(t)).tm_hour >= 1 and pornita(self.d.parent):      # cu antrenarea oprită, ora se face ca de obicei, numai lecția așteaptă
            self.pe_ecran = lambda: self.scrie(P, ora, len(vii), self.model())
            self.invata(P, ora, zi)
            self.scrie(P, ora, len(vii), self.model())

    # ---------- noaptea ----------
    def cazurile(self, P, ora):
        """Toate cazurile încheiate, de la începutul istoricului."""
        B, X, A, lume = I.btc(P), [], [], I.lumea(P)
        for m in range(len(P.S)):
            if P.activ[m]:
                continue
            self.voie()
            for tf in I.TF:
                L, x, _ = I.cazuri(P, m, tf, B, lume=lume)
                for j, (t, g, _i, _p, _nv, a, vol) in enumerate(L):
                    r = I.rezultat(P, m, g, 1 if G.TIPURI[t][0] == "LONG" else -1, a, vol, tf)
                    if r:
                        X.append(x[j])
                        A.append((g, tf, r[0], r[1]))
        A = np.array(A, "f8")
        o = np.argsort(A[:, 0], kind="stable")
        return np.array(X, "f4")[o], A[o]

    def mers(self, X, A, y, w0, r, ora):
        """Examenul: câte unul pe fiecare din ultimele TRIMESTRE bucăți de 91 de zile. Pentru fiecare, rețeaua învață numai din ce a fost înainte, iar pragul (prima zecime) vine din cele 180 de zile dinaintea ei.
        Întoarce (cazurile alese, [(începutul, câte, net mediu %)])."""
        g, L, T = A[:, 0], [], []
        for k in range(TRIMESTRE, 0, -1):
            a, b = ora - 91 * 24 * k, ora - 91 * 24 * (k - 1)
            inv, ale, exa = g < a - 240, (g >= a - 180 * 24) & (g < a - 240), np.flatnonzero((g >= a) & (g < b))
            self.voie()
            if inv.sum() < MINIM[0] or ale.sum() < MINIM[1] or len(exa) < MINIM[1]:
                continue
            M = self.face(X, y, w0, g, inv, r)
            s = exa[I.spune(M, X[exa]) >= np.quantile(I.spune(M, X[ale]), .9)]
            L.append(s)
            T.append((a, len(s), float(A[s, 2].mean()) if len(s) else 0.0))
        return (np.concatenate(L) if L else np.zeros(0, int)), T

    @staticmethod
    def face(X, y, w0, g, i, r):
        w = w0[i] * (.5 ** ((g[i].max() - g[i]) / 24 / r["amintire"]) if r["amintire"] else 1)
        return I.antreneaza(X[i], y[i], w, tuple(r["straturi"]), treceri=r["treceri"], pas=r["pas"], strange=r["strange"])

    def invata(self, P, ora, zi, spune=lambda m: print(m, flush=True)):
        """Noaptea: examenul părintelui și al câtorva copii cu altă rețetă, pe aceleași trimestre. Un copil îi ia locul numai dacă aduce mai mult, zi cu zi, cu un t peste un prag care crește cu numărul copiilor
        încercați: din mulți, unul iese bine și din noroc. Apoi rețeaua de mâine învață din toate."""
        X, A = self.cazurile(P, ora)
        g, y, w0 = A[:, 0], np.clip(A[:, 3], -1.4, 1.7).astype("f4"), np.where(A[:, 1] == 24, 4, np.where(A[:, 1] == 4, 2, 1)).astype("f4")
        ales = {**RETETA, **((self.model() or {}).get("meta", {}).get("reteta") or {})}
        z, inc, castigat = np.random.default_rng(ora), int(self.stare.get("incercari") or INCERCATE), None
        E_ = self.mers(X, A, y, w0, ales, ora)
        if not E_[1]:
            return
        gata = lambda: self.incheie(X, A, y, w0, ales, E_, ora, zi, inc, castigat, spune)  # noqa: E731
        gata()                                               # nota părintelui se vede imediat; copiii vin după
        pe_zi = lambda q: np.bincount(g[q].astype(int) // 24, A[q, 2], minlength=ora // 24 + 1) / max(len(q), 1)  # noqa: E731
        for _ in range(COPII):
            r = dict(ales)
            for k in z.choice(list(GENE), 2, replace=False):
                r[k] = GENE[k][int(z.integers(len(GENE[k])))]
            C = self.mers(X, A, y, w0, r, ora) if r != ales else None
            if C is None:
                continue
            inc += 1
            dif = pe_zi(C[0]) - pe_zi(E_[0])
            dif = dif[ora // 24 - 91 * TRIMESTRE:]
            t = float(dif.mean() / (dif.std(ddof=1) / math.sqrt(len(dif)))) if dif.std() > 0 else 0.0
            if t >= NormalDist().inv_cdf(1 - .025 / inc) and A[C[0], 2].mean() > A[E_[0], 2].mean():
                ales, E_, castigat = r, C, f"copilul {inc}"
        if castigat:
            gata()
        self.stare["incercari"] = inc
        spune(f"copii încercați: {inc}" + (f"; a câștigat {castigat}" if castigat else ""))

    def incheie(self, X, A, y, w0, ales, E_, ora, zi, inc, castigat, spune):
        """Nota nopții și rețeaua de mâine, cu rețeta dată, învățată din toate cazurile."""
        g, (k, T) = A[:, 0], E_
        net = A[k, 2]
        m, t = I.pe_zile(net, g[k] // BUCATA)
        plus, prag, intreg = sum(x[2] > 0 for x in T), max(T_TRECE, NormalDist().inv_cdf(1 - .025 / max(inc, 1))), len(T) == TRIMESTRE
        trecut = bool(intreg and m > 0 and t >= prag and plus >= 2 * len(T) / 3)
        ist = [x for x in self.stare.get("examene") or [] if x["zi"] != zi][-59:]
        ex = {"zi": zi, "la": int(self.ceas()), "nota": min(10.0 if trecut else 9.9, round(min(10, max(1, 5 + 5 * t / prag)), 1)), "trecut": trecut, "prag_t": round(prag, 2), "intreg": intreg, "n": int(len(net)), "net_pct": round(float(m), 3), "toate_pct": round(float(A[g >= T[0][0], 2].mean()), 3), "t": round(float(t), 2), "plus": plus,
              "trimestre": [{"de_la": secunda(a), "n": n, "net_pct": round(q, 2)} for a, n, q in T], "cazuri": int(len(g)), "castigat": castigat}
        V = self.face(X, y, w0, g, np.ones(len(g), bool), ales)
        pastreaza(self.d / "model.npz", V, {"reteta": ales, "prag": float(np.quantile(I.spune(V, X[g >= ora - 180 * 24]), .9)), "medie": float(y.mean()), "cazuri": int(len(g)), "pana_la": int(g.max()), "zi": zi})
        self.stare.update(noaptea=zi, examene=[*ist, ex], incercari=inc, sir=sirul({} if castigat else self.stare.get("sir"), trecut, ora) if intreg or castigat else self.stare.get("sir") or {"n": 0})      # altă rețetă o ia de la capăt; un examen incomplet nu schimbă nimic
        self.pe_ecran()
        spune(f"examenul din {zi}: nota {ex['nota']}; {plus} din {len(T)} trimestre pe plus; {ex['n']} forme alese, net {ex['net_pct']:+.3f}% (t {ex['t']:+.1f}), toate {ex['toate_pct']:+.3f}%")

    # ---------- ce se vede ----------
    def scrie(self, P, ora, piete, M):
        R, L = reusite(), []
        proaspete = [dict(zip(("g", "tf", "piata", "tip", "sens", "pret", "atr", "vol", "nivel", "puncte", "scor", "ales", "r"), r)) for r in
                     self.c.execute("SELECT g, tf, piata, tip, sens, pret, atr, vol, nivel, puncte, scor, ales, r FROM forme WHERE g>? ORDER BY scor DESC", (ora - 24 * FEREASTRA[24],))]
        proaspete = [x for x in proaspete if ora - x["g"] < x["tf"] * FEREASTRA[x["tf"]]]
        baza = float((M or {}).get("meta", {}).get("medie", -.15))
        semne, scurte = {}, {}
        for x in proaspete:
            if x["scor"] is not None and x["r"] is None:
                semne[x["piata"]] = semne.get(x["piata"], 0.0) + x["sens"] * max(0.0, x["scor"] - baza) * {1: 2, 4: 3, 24: 4}[x["tf"]]
                scurte.setdefault(x["piata"], f"{'▲' if x['sens'] > 0 else '▼'} {mic(G.TIPURI[x['tip']][1])}, {I.NUME_TF[x['tf']]}")
        feluri, vazute = Counter(), set()
        rand = sorted(proaspete, key=lambda x: -((x["scor"] or -9) + (.25 if len(json.loads(x["puncte"])) > 2 else 0) + {1: 0, 4: .05, 24: .05}[x["tf"]]))
        for k, x in [(k, x) for k in (1, 2) for x in rand]:  # întâi câte una de fiecare fel, apoi încă una
            fel, m = G.FEL[x["tip"]], P.nr.get(x["piata"])
            if len(L) >= PE_ECRAN or feluri[fel] >= k or x["piata"] in vazute or m is None or x["r"] is not None or x["vol"] < 1e6:
                continue
            q = I.bare(P, m, x["tf"])
            pct = json.loads(x["puncte"])
            i0 = int(np.searchsorted(q[0], pct[0][0]))
            i0 = max(0, min(i0 - 8, len(q[0]) - 40), len(q[0]) - 130)
            f = lambda v: float(f"{v:.6g}")  # noqa: E731
            r = (R.get(str(x["tf"])) or {}).get(x["tip"])
            acum = float(q[4][-1])
            L.append({"piata": x["piata"], "tf": x["tf"], "ceas": I.NUME_TF[x["tf"]], "tip": x["tip"], "nume": G.TIPURI[x["tip"]][1], "sens": G.TIPURI[x["tip"]][0], "la": secunda(x["g"]), "pret": x["pret"], "acum": acum,
                      "stop": f(x["pret"] - x["sens"] * I.STOP * x["atr"]), "tinta": f(x["pret"] + x["sens"] * I.TINTA * x["atr"]), "scor": x["scor"], "ales": bool(x["ales"]), "reusita": r, "misca_pct": round(100 * x["sens"] * (acum / x["pret"] - 1), 2),
                      "puncte": [[int(np.searchsorted(q[0], u)) - i0, w] for u, w in pct if np.searchsorted(q[0], u) >= i0], "bare": [[f(v) for v in b] for b in zip(q[1][i0:], q[2][i0:], q[3][i0:], q[4][i0:])]})
            feluri[fel] += 1
            vazute.add(x["piata"])
        zi = self.c.execute("SELECT tip, tf, COUNT(*) FROM forme WHERE g>? GROUP BY tip, tf", (ora - 24,)).fetchall()
        dese = Counter()
        for t, _tf, n in zi:
            dese[G.TIPURI[t][1]] += n
        coapte = f"g<={ora}-CASE tf WHEN 1 THEN {I.TINE[1]} WHEN 4 THEN {I.TINE[4]} ELSE {I.TINE[24]} END"      # numai cele cărora li s-a încheiat termenul: altfel s-ar număra întâi stopurile, care vin mai repede
        viu = lambda unde: (lambda n, plus, net: {"n": n, "plus": plus or 0, "net_pct": round(net, 3) if net is not None else None})(*self.c.execute("SELECT COUNT(*), SUM(r>0), AVG(net) FROM forme WHERE r IS NOT NULL AND " + coapte + unde).fetchone())  # noqa: E731
        ale = viu(" AND ales=1")
        ale["usd"] = round((self.c.execute(f"SELECT SUM(net) FROM forme WHERE r IS NOT NULL AND ales=1 AND {coapte}").fetchone()[0] or 0) * USD / 100, 2)
        vii = viu(f" AND trimis=1 AND g>{int((self.stare.get('sir') or {}).get('prima') or ora)}")
        total, ex = sum(dese.values()), (self.stare.get("examene") or [None])[-1]
        self.stare.update(versiune=VERSIUNE, scris_la=int(self.ceas()), simulare=True, stare="merge", piete=piete, forme_24h=total, pe_ceas={I.NUME_TF[tf]: sum(n for _t, u, n in zi if u == tf) for tf in I.TF}, dese=dese.most_common(6),
                          text=f"Caută {len(G.TIPURI)} de forme pe {piete} de piețe, pe trei ceasuri: o oră, 4 ore, o zi. În ultimele 24 de ore a văzut {total}.", acum=L, semne={k: round(math.tanh(v), 3) for k, v in semne.items() if v}, scurte=scurte,
                          viu=viu(""), alese=ale, examen=ex, invatat_din=int((M or {}).get("meta", {}).get("cazuri") or 0), bani=primeste(self.stare.get("sir"), vii))
        scrie_atomic(self.d / "stare.json", json.dumps(self.stare, ensure_ascii=False, allow_nan=False).encode("utf-8"))
        self.semnale(ora)

    def semnale(self, ora):
        """Pentru Oracolul contului curajos: gol până când primește bani de probă (`primeste`)."""
        S = []
        if self.stare.get("bani"):
            for id_, g, tf, s, t, sens, pret, a, sc in self.c.execute("SELECT id, g, tf, piata, tip, sens, pret, atr, scor FROM forme WHERE ales=1 AND g>=? AND vol>=1000000 ORDER BY scor DESC LIMIT 3", (ora,)):
                st = 100 * I.STOP * a / pret
                S.append({"id": f"geo-{id_}", "piata": s, "sens": sens, "pret": pret, "stop_pct": round(st, 3), "tinta_pct": round(st * I.TINTA / I.STOP, 3), "mu_pb": round(100 * st * max(sc, .02), 1), "sd_pb": round(100 * st * 1.2, 1),
                          "valabil_pana": 1000 * (secunda(g) + 900), "tine_pana": 1000 * secunda(g + I.TINE[tf]), "de_ce": f"{G.TIPURI[t][1]}, pe {I.NUME_TF[tf]}"})
        scrie_atomic(self.d / "semnale.json", {"versiune": 1, "scris_la": int(self.ceas()), "semnale": S})
