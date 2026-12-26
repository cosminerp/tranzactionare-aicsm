"""Familia: pentru fiecare creier, o linie. Cine e campionul de azi, din cine se trage, câți copii s-au încercat de când există linia (de atâția ține seama pragul duelului), ce s-a schimbat la fiecare și de ce a
câștigat sau a pierdut. Stă în `noapte/familia.json`. Numai biblioteca standard.

Un copil se naște în două feluri:
  - din campion, cu una sau două gene schimbate;
  - din doi frați buni: dacă doi copii ai campionului de azi au ieșit amândoi puțin mai bine decât el, fără să treacă pragul, al treilea ia schimbările amândurora. Așa se adună lucrurile mici.
Aceeași rețetă nu se încearcă de două ori împotriva aceluiași campion."""
from __future__ import annotations

import json
import random
import time
from pathlib import Path

from .unelte import PACHET, citeste, scrie

VERSIUNE = 1
SIMTURI, LEGATURI, INDOIALA = ("burse", "multime", "grafic", "lume"), ("legatura_scurta", "legatura_lunga"), "indoiala"
LINII = (*SIMTURI, *LEGATURI, INDOIALA)
NUME = {"burse": "Celelalte burse", "multime": "Banii mulțimii", "grafic": "Graficul", "lume": "Lumea", "legatura_scurta": "Legătura scurtă", "legatura_lunga": "Legătura lungă", "indoiala": "Îndoiala"}
STAU = {"evenimente": "au o singură deschidere a zilelor de alegere, după ce vin datele pe trei ani", "ordine": "are zile numai din toamna lui 2026; crește când se strâng destule"}
PE_NOAPTE = {**{i: 2 for i in SIMTURI}, **{i: 1 for i in LEGATURI}, INDOIALA: 1}
GENE0 = {"burse": {"cozi": 20}}                              # primul creier al unei linii care nu are niciunul
ALEGERI = {
    "straturi": [[8, 4], [12, 6], [16, 8], [24, 12], [32, 16]], "straturi_ls": [[8, 4], [12, 6], [16, 8], [24, 12]], "perechi": [0, 3, 6, 10], "seminte": [3, 4, 5], "ritm": ["incet", "obisnuit", "repede"], "unitate": [0.015, 0.03, 0.06],
    "strange": [0.5, 1.0, 2.0, 4.0], "amintire_zile": [0, 180, 365, 730], "cozi": [4, 8, 20, 60], "clasa": [True, False], "gre_orizont": [[0.5, 1, 2, 4, 1], [0.3, 1, 3, 6, 1], [0.5, 1, 1, 1, 0.5], [0.3, 0.5, 2, 6, 3], [1, 2, 2, 2, 0.5]]}
ALEGERI_STRAT2 = {"straturi": [[8, 4], [16, 6], [24, 12]], "straturi_ls": [[8, 4], [12, 6], [16, 8]], "seminte": [3, 4, 5], "ritm": ["incet", "obisnuit", "repede"], "unitate": [0.15, 0.3, 0.6], "strange": [0.5, 1.0, 2.0, 4.0],
                  "amintire_zile": [0, 45], "cozi": [4, 8, 20], "desfacut": [True, False]}
REZERVA = PACHET / "simturi" / "rezerva.json"               # {simțul: [{"cod", "om", "propozitie"}]}: intrările pe care un copil le poate primi (gena `cu`); fișierul poate lipsi
IMPLICIT = {"straturi": [16, 8], "straturi_ls": [16, 8], "perechi": 6, "seminte": 4, "ritm": "obisnuit", "unitate": 0.03, "strange": 1.0, "amintire_zile": 0, "cozi": 4, "gre_orizont": [0.5, 1, 2, 4, 1], "fara": [], "cu": [], "clasa": True}
IMPLICIT_STRAT2 = {**IMPLICIT, "straturi": [16, 6], "straturi_ls": [12, 6], "unitate": 0.3, "desfacut": True}
TIN = 60                                                     # câte noduri se țin pe linie: cele mai vechi pierdute se strâng


def primite(id_) -> dict:
    """{codul intrării din rezervă: numele ei pe românește}"""
    return {str(x["cod"]): str(x.get("om") or x["cod"]) for x in (citeste(REZERVA) or {}).get(id_) or ()} if id_ in SIMTURI else {}


def alegeri(id_) -> dict:
    return ALEGERI if id_ in SIMTURI else {**ALEGERI_STRAT2, **({} if id_ in LEGATURI else {"desfacut": [True]})}


def implicit(id_) -> dict:
    return IMPLICIT if id_ in SIMTURI else IMPLICIT_STRAT2 if id_ in LEGATURI else {**IMPLICIT_STRAT2, "straturi": [12, 6], "strange": 2.0}


def _la_fel(a, b) -> bool:
    n = lambda v: [float(x) for x in v] if isinstance(v, (list, tuple)) and v and not isinstance(v[0], str) else float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else list(v) if isinstance(v, (list, tuple)) else v
    return n(a) == n(b)


def pline(id_, gene) -> dict:
    """Toate genele, cu cele nespuse la valoarea lor obișnuită: două rețete sunt aceeași dacă ies la fel de aici."""
    d = {**implicit(id_), **{k: v for k, v in (gene or {}).items() if k in implicit(id_)}}
    return {k: d[k] for k in sorted(d)}


def cheia(id_, gene) -> str:
    n = lambda v: [n(x) for x in v] if isinstance(v, (list, tuple)) else float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v
    return json.dumps({k: n(v) for k, v in pline(id_, gene).items()}, ensure_ascii=False)


def scurte(id_, gene) -> dict:
    """Numai genele care se pot schimba și sunt altfel decât de obicei: fișa unui model le poartă pe toate, cu tot cu cele tehnice."""
    g = dict(gene or {})
    for nume, p, t in (("incet", 1e-3, 6), ("repede", 6e-3, 2)):      # „ritm” e scris în fișă ca pas și treceri
        if "ritm" not in g and _la_fel([g.get("pas", 0), g.get("treceri", 0)], [p, t]):
            g["ritm"] = nume
    return {k: v for k, v in g.items() if k in implicit(id_) and not _la_fel(v, implicit(id_)[k])}


# ---------- ce s-a schimbat, pe românește ----------
_n = lambda v: f"{v:g}".replace(".", ",")


def spune_gena(id_, k, vechi, nou) -> str:
    mai = lambda a, b: a if nou > vechi else b
    if k == "straturi":
        return f"{nou[0]} și {nou[1]} neuroni în loc de {vechi[0]} și {vechi[1]}"
    if k == "straturi_ls":
        return f"{nou[0]} și {nou[1]} neuroni pentru cât de mult se mișcă piața, în loc de {vechi[0]} și {vechi[1]}"
    if k == "perechi":
        return f"cel mult {nou} perechi de intrări în loc de {vechi}" if nou else "nicio pereche de intrări"
    if k == "seminte":
        return f"{nou} rețele la un loc în loc de {vechi}"
    if k == "ritm":
        return {"incet": "învață mai încet", "obisnuit": "învață în ritmul obișnuit", "repede": "învață mai repede"}[nou]
    if k == "unitate":
        return mai("pornește de la un semnal mai mare", "pornește de la un semnal mai mic")
    if k == "strange":
        return mai("crede mai greu", "crede mai ușor")
    if k == "amintire_zile":
        return f"un rând vechi de {nou} de zile cântărește jumătate" if nou else "zilele vechi cântăresc cât cele noi"
    if k == "cozi":
        return f"{mai('cântărește mai mult', 'iartă mai mult')} mișcările mari ({_n(vechi)} → {_n(nou)})"
    if k == "gre_orizont":
        return "învață mai mult din orizonturile de " + {2: "o oră", 3: "4 ore", 4: "o zi"}.get(max(range(5), key=lambda i: nou[i]), "un sfert de oră") if max(nou) > 2 else "învață la fel de mult din toate orizonturile"
    if k == "fara":
        a, b = set(nou) - set(vechi), set(vechi) - set(nou)
        return " și ".join(x for x in ("nu mai vede: " + ", ".join(sorted(a)) if a else "", "vede din nou: " + ", ".join(sorted(b)) if b else "") if x) or "vede aceleași intrări"
    if k == "clasa":
        return "spune ceva și despre piața întreagă" if nou else "numai diferențele dintre piețe, nicio părere despre piața întreagă"
    if k == "cu":
        a, b, R = [x for x in nou if x not in vechi], [x for x in vechi if x not in nou], primite(id_)
        return " și ".join(x for x in ("vede în plus: " + ", ".join(R.get(c, c) for c in a) if a else "", "nu mai vede: " + ", ".join(R.get(c, c) for c in b) if b else "") if x) or "vede aceleași intrări"
    if k == "desfacut":
        return "crede fiecare simț de două ori: între piețe și pe clasa întreagă" if nou else "o singură încredere în fiecare simț"
    return f"{k}: {vechi} → {nou}"


def spune_schimbarea(id_, de_la, la) -> str:
    a, b = pline(id_, de_la), pline(id_, la)
    return "; ".join(spune_gena(id_, k, a[k], b[k]) for k in a if not _la_fel(a[k], b[k])) or "aceleași gene"


# ---------- registrul ----------
class Familia:
    def __init__(self, dosar, acum=time.time):
        self.cale, self.acum = Path(dosar) / "familia.json", acum
        self.copie = self.cale.with_name("familia.vechi.json")
        d = citeste(self.cale) or (citeste(self.copie) if self.cale.exists() else None) or {}
        if not d and self.cale.exists():                     # un registru necitit nu e un registru gol: încercările de până acum nu se pierd
            raise RuntimeError(f"registrul familiei nu se poate citi: {self.cale}")
        self.d = d if d.get("versiune") == VERSIUNE else {"versiune": VERSIUNE, "linii": {}, "nopti": 0}
        for i in LINII:
            self.d["linii"].setdefault(i, {"incercari": 0, "urmatorul": 1, "campion": None, "pe_viu": None, "noduri": {}})

    def scrie(self):
        for l in self.d["linii"].values():
            tine = {str(l["campion"])} | {str(n["parinte"]) for n in l["noduri"].values() if n["stare"] in ("campion", "fost")}
            for k in [k for k in sorted(l["noduri"], key=int) if k not in tine][:max(0, len(l["noduri"]) - TIN)]:
                del l["noduri"][k]
        scrie(self.cale, self.d)

    def linia(self, id_) -> dict:
        return self.d["linii"][id_]

    def nod(self, id_, nr) -> dict | None:
        return self.linia(id_)["noduri"].get(str(nr))

    def campion(self, id_) -> dict | None:
        return self.nod(id_, self.linia(id_)["campion"])

    def adauga(self, id_, **k) -> dict:
        l = self.linia(id_)
        n = {"nr": l["urmatorul"], "parinte": l["campion"], "gene": {}, "om": "", "nascut_la": int(self.acum()), "stare": "asteapta", "motiv": "", **k}
        l["urmatorul"] += 1
        l["noduri"][str(n["nr"])] = n
        return n

    def pune_campion(self, id_, nr, motiv=""):
        """Copilul (sau un model venit din altă parte) devine campion; cel dinainte rămâne în arbore."""
        l = self.linia(id_)
        v = self.campion(id_)
        if v and v["nr"] != nr:
            v["stare"] = "fost"
        n = self.nod(id_, nr)
        n.update(stare="campion", **({"motiv": motiv} if motiv else {}))
        l["campion"] = nr
        return n

    def recunoaste(self, id_, sha, meta, cum="venit cu codul") -> dict:
        """Modelul de pe viu e cel știut? Dacă nu (l-a adus o instalare, l-a pus cineva de mână), el e campionul: ce joacă pe viu e mereu capătul liniei."""
        l, c = self.linia(id_), self.campion(id_)
        if c and c.get("sha") == sha:
            return c
        n = next((x for x in l["noduri"].values() if x.get("sha") == sha), None)
        if n is None:
            n = self.adauga(id_, gene=scurte(id_, meta.get("gene")), om=cum, sha=sha, **({"nascut_la": int(meta["nascut_la"])} if isinstance(meta.get("nascut_la"), (int, float)) else {}))
            l["incercari"] = max(l["incercari"], int(meta.get("incercari") or 0))
        return self.pune_campion(id_, n["nr"], cum)

    # ---------- nașterea ----------
    def _frati(self, id_) -> list:
        """Copiii judecați față de rețeta campionului de azi (ai lui sau ai unuia cu aceleași gene), cei mai buni întâi."""
        l, c = self.linia(id_), self.campion(id_)
        k, o = cheia(id_, c["gene"]) if c else "", []
        for n in l["noduri"].values():
            p = l["noduri"].get(str(n["parinte"]))
            d = n.get("duel")
            if d and p and n["stare"] == "pierdut" and not n.get("martor") and cheia(id_, p["gene"]) == k:
                o.append((d["media"][1] + d["cor"][1], d["media"][1] > 0.3 and d["cor"][1] > 0.3 and d["tot"][1] > -1, n))
        return [n for _t, bun, n in sorted(o, key=lambda x: -x[0]) if bun]

    def naste(self, id_, zar: random.Random, grupuri=()) -> dict | None:
        """Un copil nou, scris în arbore cu starea „asteapta”. None dacă nu mai e nimic de încercat."""
        c, l, alg = self.campion(id_), self.linia(id_), alegeri(id_)
        g0 = c["gene"] if c else GENE0.get(id_, {})
        baza = pline(id_, g0)
        facute = {cheia(id_, g0)} | {cheia(id_, n["gene"]) for n in l["noduri"].values() if n["stare"] != "nefacut" and cheia(id_, (l["noduri"].get(str(n["parinte"])) or {"gene": g0})["gene"]) == cheia(id_, g0)}
        F, rez = self._frati(id_)[:4], sorted(primite(id_))
        for a in range(len(F)):                              # doi frați buni care au schimbat lucruri diferite
            for b in range(a + 1, len(F)):
                A, B = ({k: v for k, v in pline(id_, F[x]["gene"]).items() if not _la_fel(v, baza[k])} for x in (a, b))
                if A and B and not set(A) & set(B):
                    g = scurte(id_, {**baza, **A, **B})
                    if cheia(id_, g) not in facute:
                        return self.adauga(id_, gene=g, din_doi=[F[a]["nr"], F[b]["nr"]], om=f"din doi copii buni ({F[a]['nr']} și {F[b]['nr']}): {spune_schimbarea(id_, g0, g)}")
        for _ in range(400):
            g = dict(baza)
            for k in zar.sample([*alg, *(["fara"] if len(grupuri) > 2 else []), *(["cu", "cu"] if rez else [])], zar.choice((1, 1, 2))):      # o intrare nouă aduce mai des ceva decât un neuron în plus
                if k == "fara":                              # un grup de intrări iese sau se întoarce; rămân cel puțin două
                    f, x = set(g["fara"]), zar.choice(sorted(grupuri))
                    g["fara"] = sorted(f - {x} if x in f else f | {x} if len(set(grupuri) - f) > 2 else f)
                elif k == "cu":                              # primește o intrare din rezervă sau renunță la una
                    x = zar.choice(rez)
                    g["cu"] = sorted(set(c for c in g["cu"] if c in rez) ^ {x})
                else:
                    g[k] = zar.choice([v for v in alg[k] if not _la_fel(v, g[k])] or [g[k]])
            if cheia(id_, g) not in facute:
                g = scurte(id_, g)
                return self.adauga(id_, gene=g, om=spune_schimbarea(id_, g0, g))
        return None

    # ---------- moștenirea nopții mari ----------
    def mosteneste(self, J) -> int:
        """Copiii nopții din 25 spre 26 decembrie 2026 (`straturi_noapte_2.json`): și ei sunt încercări ale acelorași linii. → câți au intrat."""
        if self.d.get("mostenit") or not isinstance(J, dict) or not J.get("creiere"):
            return 0
        n0 = 0
        for i, r in [*J["creiere"].items(), *(J.get("strat2") or {}).items()]:
            j = (r or {}).get("judecata_2") or (r or {}).get("judecata_1")
            if i not in LINII or i == INDOIALA or not j:
                continue
            simt, l = i in SIMTURI, self.linia(i)
            par = next((v for v in ("parinte", "e2", "e1") if v in r["plan"]), None)
            puse = ((J.get("livrare") or {}).get("puse") or {}).get(i) or {}
            la = int(time.mktime(time.strptime(J["scris"], "%Y-%m-%d %H:%M")))
            P = self.adauga(i, gene=scurte(i, r["plan"][par].get("gene")), om="părintele nopții din 25 spre 26 decembrie", stare="fost", parinte=None, nascut_la=la, sha=puse.get("sha256") if puse.get("varianta") in ("parinte", "e1", "e2") else None)
            for v, d in (j.get("fata_de_parinte") or {}).items():
                p = r["plan"].get(v) or {}
                g = {**scurte(i, p.get("gene")), **({"clasa": False} if p.get("fara_clasa") else {})}
                self.adauga(i, parinte=P["nr"], gene=g, om=p.get("om") or spune_schimbarea(i, P["gene"], g), stare="fost" if d.get("castiga") else "pierdut", castigat=bool(d.get("castiga")), nascut_la=la, duel={k: d[k] for k in ("media", "tot", "cor", "abatere", "zile")}, prag=j.get("prag_t"),
                            motiv="și-a bătut părintele" if d.get("castiga") else "", sha=puse.get("sha256") if puse.get("varianta") == v else None, **({"martor": True} if v in ("geaman", "iarta_mult") else {}))
                n0 += 1
            l["incercari"] = max(l["incercari"], int(j.get("incercari") or 0))
        self.d["mostenit"] = J.get("arhiva") or True
        return n0

    # ---------- pentru pagină ----------
    def pentru_pagina(self, cati=12) -> dict:
        """{creierul: {incercari, schimbari, campion, nascut_la, arbore: [nodurile, cele mai noi la urmă]}}"""
        o = {}
        for i, l in self.d["linii"].items():
            c, N = self.campion(i), sorted(l["noduri"].values(), key=lambda n: n["nr"])
            if N:
                o[i] = {"nume": NUME[i], "incercari": l["incercari"], "schimbari": sum(n["stare"] in ("campion", "fost") and n.get("castigat", False) for n in N), "campion": l["campion"], "nascut_la": (c or {}).get("nascut_la"), "pe_viu": l.get("pe_viu"),
                        "arbore": [{k: n.get(k) for k in ("nr", "parinte", "om", "stare", "motiv", "nascut_la")} for n in N[-cati:]]}
        return o
