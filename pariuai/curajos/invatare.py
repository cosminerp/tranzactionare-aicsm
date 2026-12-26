"""Legătura cu fabrica de creiere (`pariuai/creiere/`). La fiecare minut face intrările, cu funcția ei (`intrari.Colector`); din umplerile celor șase brațe face hrana, un fișier pe oră
(`hrana.Socoteala`); creierele vii hotărăsc în fiecare minut, fiecare pe umbra lui, iar campionul conduce și plasa mare.

Fără modulul ei (nelivrat încă sau stricat) contul merge mai departe, condus de Bătrânul. Fișierele grele se scriu dintr-un fir ajutător; în bucla vie se fac numai copiile."""
from __future__ import annotations

import hashlib
import importlib
import json
from collections import deque
from concurrent.futures import ThreadPoolExecutor

from ..plasa.conturi import MAKER, TAKER
from .brate import BRATE, Q_BRAT, Umbra
from .ordine import JOS, SUS
from .plasa_mare import cate

ORA = 3600
SALVEAZA_MS = 900000
VII_MAX = 24
SPREAD_MIC = "diferența dintre cumpărare și vânzare e prea mică aici: nu se deschide nimic"
MOTIVE = {"încălzire": "încă se adună date despre ea", "pornire": "încă se adună date despre ea", "marcaj vechi": "bursa nu a mai trimis prețul de un timp", "piața tace": "bursa nu a mai trimis nimic despre ea de un timp"}
MINUTE_CREIER = 60                                           # sub o oră de istorie intrările de o oră sunt sărace: creierele nu hotărăsc încă


def semnatura(f) -> tuple:
    """După ce se vede că un fișier s-a schimbat: ora și mărimea lui (numai ora nu ajunge: pe Windows ceasul fișierelor merge în pași)."""
    s = f.stat()
    return s.st_mtime_ns, s.st_size


class CreierViu:
    """Un creier viu: modelul înghețat la naștere, umbra pe care e măsurat și hotărârea din minutul acesta."""

    def __init__(self, id_, nume, model, sha, umbra):
        self.id, self.nume, self.model, self.sha, self.umbra = id_, nume, model, sha, umbra
        self.k = self.pret = self.suma = None
        self.usd, self.stie = ({}, {}), None                 # numai pentru ecran: cât pune în umbra lui, pe parte ({piața: USD}), și pe ce piețe are voie (mască; None = pe toate)

    def hotaraste(self, R, X, bune, piete=None):
        """X [piețe, 2, D] fără lipsuri; bune [piețe]: numai unde datele sunt bune; piete: numele lor (pe o piață din care nu a învățat, creierul nu stă)."""
        k, pret, suma = R.calculeaza(self.model, X, piete)
        self.k, self.pret, self.suma = k * bune[:, None] - ~bune[:, None], pret * bune[:, None], suma

    def alegere(self, R, simboluri, motor, m, plafon, loc_brut=float("inf")):
        """Pentru un motor anume (umbra creierului sau plasa mare), după ce ține el acum: lățimea pe parte, ordinea la locuri și suma fiecărui ordin. plafon = USD pe o parte."""
        stoc, K, Q, O = motor.stoc_parte(), {}, {}, {}
        for s, parte in enumerate((JOS, SUS)):
            loc = [0.0] * len(simboluri)
            for j, pf in enumerate(simboluri):
                x = motor.P[pf]
                if self.k[j, s] >= 0 and motor.poate(x, parte):
                    loc[j] = min(m["usd_pe_ordin"], m["usd_pe_piata"] - abs(x.poz) * motor.F(x))
            q = R.imparte(self.pret[:, s], self.suma[:, s], loc, motor.supra * min(plafon - stoc[parte], loc_brut))
            sus = sorted((j for j in range(len(simboluri)) if q[j] > 0), key=lambda j: -self.pret[j, s])
            O[parte] = [simboluri[j] for j in sus]
            K[parte] = {pf: None for pf in simboluri} | {simboluri[j]: BRATE[int(self.k[j, s])] for j in sus}
            Q[parte] = {simboluri[j]: float(q[j]) for j in sus}
        return K[JOS], K[SUS], O, Q[JOS], Q[SUS]


class Invatare:
    def __init__(self, P):
        self.P, self.creiere, self.campion, self.motiv = P, {}, None, None
        self.I = self.H = self.R = self.N = self.X = None
        self._vii_semn, self._respinse = None, {}
        self.fir = None
        self.nr_brat = {u.nume: b for b, u in enumerate(P.brate.values())}
        try:
            self.I = importlib.import_module("..creiere.intrari", __package__)
            self.H = importlib.import_module("..creiere.hrana", __package__)
            if tuple(self.I.BRATE) != BRATE:
                raise ValueError("alte brațe decât ale contului")
        except Exception as e:  # noqa: BLE001
            self.I = self.H = None
            self.motiv = f"fabrica de creiere lipsește ({type(e).__name__}: {str(e)[:100]})"
            return
        try:
            self.R = importlib.import_module("..creiere.retea", __package__)
        except Exception as e:  # noqa: BLE001 — hrana se face și fără rețele
            self.motiv = f"rețelele lipsesc ({type(e).__name__}: {str(e)[:100]})"
        try:
            self.N = importlib.import_module("..creiere.neuroni", __package__)
        except Exception as e:  # noqa: BLE001 — numai ecranul rămâne fără creierul la vedere
            P.eroare("creierul la vedere", e)
        import numpy as np
        self.np = np
        self.simboluri = sorted(P.fixe)
        self.M = len(self.simboluri)
        self.fisa = self.I.fisa_piete(self.simboluri, {pf: p.clasa for pf, p in P.fixe.items()}, [pf for pf, p in P.fixe.items() if p.binance])
        self.col, self.soc = self.I.Colector(self.fisa), self.H.Socoteala(self.simboluri, Q_BRAT)
        self.ore: dict = {}                                  # ora (secunde) -> 0 nescrisă, 1 scrisă cu poziții încă deschise, 2 scrisă definitiv
        self.X_ore: dict = {}                                # ora -> [intrările pe minute, minutele bune]
        self._fara: list = []
        self.t_salvat = 0
        self.dosar = P.dosar / "invatare"
        self.fir = ThreadPoolExecutor(1, thread_name_prefix="curajos-hrana")
        self._reia()

    # ---------- ce vine din buclă ----------
    def tranzactie(self, p, cumparare, P, q, ora_bursei, fel):
        if self.I is not None:
            pret = P * p.pas
            self.col.tranzactie(p.simbol, int(ora_bursei), 1 if cumparare else -1, pret, pret * q, p.marcaj or 0.0, "iquid" in (fel or ""))

    def umplere(self, u, pf, t, sens, pret, cant, com):
        if self.I is not None and u.nume in self.nr_brat:
            self.soc.umplere(self.nr_brat[u.nume], pf, int(t), sens, pret, cant, com)

    def zi_noua(self, zi):
        """Înainte de primul minut al zilei: trecutul brațelor pe ultimele 14 zile calendaristice; ziua fără date rămâne lipsă."""
        if self.I is None:
            return
        np, zile = self.np, self.P.zile_dinainte(zi, 14)
        net, n = np.full((self.M, len(BRATE), 14), np.nan), np.zeros((self.M, len(BRATE), 14))
        for j, pf in enumerate(self.simboluri):
            for b, k in enumerate(BRATE):
                d = self.P.trecut_brate[pf][k]
                for i, z in enumerate(zile):
                    if z in d:
                        net[j, b, i], n[j, b, i] = d[z][0] * 100.0 / Q_BRAT, d[z][1]
        self.col.pune_trecut(self.I.trecut(net, n))

    def minut(self, t):
        if self.I is None or not self.simboluri:
            return
        np, P, T = self.np, self.P, t // 60000 * 60
        stari, bune, L = {}, np.zeros(self.M, bool), [P.piete[pf] for pf in self.simboluri]
        for j, p in enumerate(L):
            if p.date_bune and p.sigma:
                dif = (p.obs_minut - p.baza) if p.cu_binance and p.obs_minut is not None else 0.0
                stari[p.simbol] = (p.corect, dif, p.S, p.sigma, p.finantare_ora, p.adv)
                bune[j] = p.simbol not in P.inchise
        pret = lambda pf: P.piete[pf].pb if pf in P.piete else None
        X = self.col.minut(T, stari, pret("PF_XBTUSD"), pret("PF_ETHUSD"))
        if X is None:                                        # repornire în același minut: minutul e deja în istoria reluată
            X = self.col.X = self.I.calculeaza(self.col.Z, self.col.BE, self.col.T0, self.fisa, self.col.tr)[0]
        bune &= np.isfinite(X).all((1, 2))
        self.X, self.bune, self.stiute = np.nan_to_num(X), bune, [pf in stari for pf in self.simboluri]
        ora, m = T // ORA * ORA, T % ORA // 60
        if ora not in self.X_ore and ora not in self.ore:
            self.X_ore[ora], self.ore[ora] = [np.zeros((60, self.M, 2, self.I.D), "f2"), np.zeros((60, self.M), "u1")], 0
        fara = [p.ms_fara_date for p in L]
        trecut = T - 60                                      # o piață care a rămas fără date în minutul încheiat nu e bună în el
        v = self.X_ore.get(trecut // ORA * ORA)
        if v is not None and self._fara:
            v[1][trecut % ORA // 60] *= np.array([b <= a or b < a for a, b in zip(self._fara, fara)], "u1")
        self._fara = fara
        if ora in self.X_ore:
            self.X_ore[ora][0][m], self.X_ore[ora][1][m] = np.clip(self.X, -100, 100), bune
        self.soc.minut(T, {p.simbol: p.marcaj for p in L if p.marcaj}, {p.simbol: p.finantare_ora for p in L})
        self._scrie_orele()
        if t - self.t_salvat >= SALVEAZA_MS:
            if self.t_salvat:
                self.salveaza(t)
            self.t_salvat = t
        self._hotarasc()
        self._arata(T)

    # ---------- hrana ----------
    def _in_fir(self, ce, f, *a):
        def lucru():
            try:
                f(*a)
            except Exception as e:  # noqa: BLE001 — ajunge în buclă ca orice altă eroare
                self.P.flux.coada.put(("E", f"{ce}: {type(e).__name__}: {e}"[:250]))
        self.fir.submit(lucru)

    def _scrie_orele(self):
        for ora, st in list(self.ore.items()):
            if st == 0 and self.soc.gata(ora):
                d, (X, ok) = self.soc.ia(ora), self.X_ore.pop(ora, (None, None))
                self.ore[ora] = 2 if not d["deschise"] else 1
                if X is None or not ok.any():
                    self.ore[ora] = 2
                else:
                    self._in_fir("hrana", self.H.scrie, self.dosar, ora, self.fisa, X.astype("f4"), ok, d, Q_BRAT)
            elif st and self.soc.gata(ora, final=True):
                d = self.soc.ia(ora, sterge=True)
                del self.ore[ora]
                if st == 1:
                    self._in_fir("hrana", self._scrie_final, ora, d)

    def _scrie_final(self, ora, d):
        """A doua scriere a orei: intrările se iau din fișierul scris prima oară, rezultatele au acum toate ieșirile adevărate."""
        cale = self.dosar / self.H.nume_fisier(ora)
        if not cale.exists():
            return
        z = self.H.citeste(cale)
        if [str(x) for x in z["piete"]] == self.simboluri:   # după o repornire cu altă listă de piețe rămâne prima scriere
            self.H.scrie(self.dosar, ora, self.fisa, z["X"].astype("f4"), z["ok"], d, Q_BRAT)

    def curata(self):
        if self.I is not None:
            self._in_fir("hrana", self.H.curata, self.dosar)

    # ---------- creierele ----------
    def citeste_vii(self, t):
        """`date/creiere/vii.json`: cine trăiește și cine e campion."""
        if self.R is None:
            return
        P, dos = self.P, self.P.date / "creiere"
        f = dos / "vii.json"
        try:
            m = semnatura(f)
            if m == self._vii_semn:
                return
            d = json.loads(f.read_text(encoding="utf-8"))
            vii = {str(v["id"]): v for v in d["vii"][:VII_MAX]}
        except (OSError, ValueError, KeyError, TypeError):
            return                                           # lipsește sau e pe jumătate scris: rămân cei știuți
        self._vii_semn, schimbat = m, False
        for i in [i for i in self.creiere if i not in vii]:
            del self.creiere[i]
            schimbat = True
            P.eveniment(t, "creier", f"{i} nu mai e printre cele vii")
        for i, v in vii.items():
            if i in self.creiere or self._respinse.get(i) == v.get("sha256", ""):
                continue
            try:
                cale = (dos / v["model"]).resolve()
                if dos.resolve() not in cale.parents:
                    raise ValueError("cale în afara dosarului creierelor")
                sha = hashlib.sha256(cale.read_bytes()).hexdigest()
                if v.get("sha256") and v["sha256"] != sha:
                    raise ValueError("amprenta nu se potrivește")
                model = self.R.incarca(cale)
                u = Umbra("c:" + i, str(v.get("nume") or i), P.fixe, P.lat, P.cota, la_umplere=P._la_umplere_umbra, **P.marime_umbra)
                P.reia_umbra(u)
                P.arata_umbrei(u, t)
                c = self.creiere[i] = CreierViu(i, u.titlu, model, sha, u)
                c.stie = None if model.get("piete") is None else self.np.isin(self.simboluri, model["piete"])
                schimbat = True
                P.eveniment(t, "creier", f"{u.titlu} ({i}) stă pe umbra lui")
            except Exception as e:  # noqa: BLE001 — un model stricat nu oprește nimic
                self._respinse[i] = v.get("sha256", "")
                P.eroare(f"creierul {i}", e)
        self.campion = str(d["campion"]) if d.get("campion") else None
        if schimbat:
            P.leaga_umbrele()

    def _hotarasc(self):
        for c in list(self.creiere.values()):
            try:
                if self.col.minute < MINUTE_CREIER:
                    c.k = None
                    continue
                c.hotaraste(self.R, self.X, self.bune, self.simboluri)
                ales = c.alegere(self.R, self.simboluri, c.umbra.motor, self.P.marimi_plasa[3], c.umbra.plafon_parte)
                c.umbra.condu(*ales)
                c.usd = ales[3:]
            except Exception as e:  # noqa: BLE001
                c.k = None
                self.P.eroare(f"creierul {c.nume}", e)

    # ---------- creierul la vedere ----------
    def _arata(self, T):
        """`neuroni.json`, o dată pe minut: intrările și ce a ales fiecare creier viu, ca pagina să refacă și să deseneze calculul. Aici se strâng numai referințe (matricele sunt noi în fiecare minut);
        fișierul se face în firul ajutător. Tot acolo, `ordine_minut.npz`: aceleași intrări, pentru simțul „Ordinele” din straturi."""
        if (self.P.date.parent / "STRATURI").exists() or (self.P.date / "straturi").is_dir():
            self._in_fir("intrările pentru straturi", self._scrie_ordinele, T, self.X, self.bune)
        if self.N is None:
            return
        P, motive = self.P, {}
        for j in self.np.flatnonzero(~self.bune):
            p = P.piete[self.simboluri[j]]
            motive[p.simbol] = f"lăsată deoparte acum: {p.afara}" if p.afara else SPREAD_MIC if self.stiute[j] else MOTIVE.get(p.motiv, p.motiv) or "fără date bune acum"
        C = {c.id: (c.k, c.usd, c.stie, c.sha) for c in self.creiere.values() if c.k is not None}
        sef, text = P.conducerea.sef(), None
        if not C:
            lipsa = MINUTE_CREIER - self.col.minute
            text = self.motiv or ("Niciun creier nu trăiește încă; conduce Bătrânul, regula fixă." if not self.creiere else
                                  f"Creierele încep să hotărască după o oră de date: mai {'e' if lipsa == 1 else 'sunt'} {cate(lipsa, 'un minut', 'minute')}." if lipsa > 0 else "Niciun creier nu a putut hotărî în minutul acesta.")
        self._in_fir("creierul la vedere", self._scrie_neuronii, T, self.X, self.bune, self.stiute, C, sef.id if sef else None, P.casa.piete_oprite, motive, text)

    def _scrie_ordinele(self, T, X, bune):
        cale = self.P.dosar / "ordine_minut.npz"
        tmp = cale.with_suffix(".tmp")
        with open(tmp, "wb") as f:
            self.np.savez(f, t=int(T), piete=self.np.array(self.simboluri), X=X.astype("f4"), ok=bune.astype("u1"))
        self.H.inlocuieste(tmp, cale)

    def _scrie_neuronii(self, T, X, bune, stiute, C, sef, oprite, motive, text):
        np = self.np
        D = {i: (k, np.array([[q.get(pf, 0.0) for q in u] for pf in self.simboluri]), stie, sha) for i, (k, u, stie, sha) in C.items()}
        self.N.scrie(self.P.dosar / "neuroni.json", T, self.simboluri, np.where(np.array(stiute)[:, None, None], X, np.nan), bune, D, sef, oprite, motive, text)

    def conducator(self, id_):
        """Creierul care conduce plasa mare acum, sau None (Bătrânul)."""
        c = self.creiere.get(self.campion if id_ == "automat" else id_)
        return c if c is not None and c.k is not None else None

    # ---------- siguranța ----------
    def castigate(self, de_la_s, pana_la_s) -> dict:
        """{(piață, k): [minute cu umpleri, din care pe plus]} între două ore, din socoteala brațelor."""
        o: dict = {}
        if self.I is not None:
            for (m, j, _p, b), (usd, rez, _r30) in self.soc.rez.items():
                if de_la_s <= m < pana_la_s and usd > 0:
                    x = o.setdefault((self.simboluri[j], BRATE[b]), [0, 0])
                    x[0] += 1
                    x[1] += int(rez > 0)                     # rezultatul vine din numpy, iar suma ajunge în starea scrisă
        return o

    # ---------- repornire ----------
    def salveaza(self, t, asteapta=False):
        """Istoria intrărilor (24 h), orele nescrise încă și socoteala loturilor, într-un singur fișier; umplerile de după el se iau la pornire din registru."""
        if self.I is None:
            return
        np, s = self.np, self.col.stare()
        J = {"soc": self.soc.stare(), "ore": [[o, st] for o, st in self.ore.items()], "nr": {u.nume: u.nr for u in self.P.brate.values()}, "t": int(t)}
        d = {**s, "Z": s["Z"].astype("f4"), "BE": s["BE"].copy(), "json": np.array(json.dumps(J))}
        for ora, (X, ok) in self.X_ore.items():
            d[f"x_{ora}"], d[f"ok_{ora}"] = X.copy(), ok.copy()
        self._in_fir("starea intrărilor", self._scrie_starea, d)

    def _scrie_starea(self, d):
        cale = self.P.dosar / "invatare_stare.npz"
        tmp = cale.with_suffix(".tmp")
        with open(tmp, "wb") as f:
            self.np.savez_compressed(f, **d)
        self.H.inlocuieste(tmp, cale)

    def _muta(self, a, src, axa):
        """Rearanjează o matrice salvată după lista de piețe de acum; piețele noi pornesc fără istorie."""
        np = self.np
        a = np.moveaxis(np.asarray(a), axa, 0)
        o = np.full((self.M, *a.shape[1:]), np.nan if a.dtype.kind == "f" else 0, a.dtype)
        for n, v in enumerate(src):
            if v >= 0:
                o[n] = a[v]
        return np.moveaxis(o, 0, axa)

    def _reia(self):
        np, P, cale = self.np, self.P, self.P.dosar / "invatare_stare.npz"
        nr = {}
        try:
            with np.load(cale, allow_pickle=False) as z:
                sim = [str(x) for x in z["simboluri"]]
                ix = {s: i for i, s in enumerate(sim)}
                src, nou = [ix.get(s, -1) for s in self.simboluri], {ix[s]: n for n, s in enumerate(self.simboluri) if s in ix}
                self.col.reia({"versiune": z["versiune"], "T0": z["T0"], "Z": self._muta(z["Z"], src, 1).astype("f8"), "BE": z["BE"], "simboluri": np.array(self.simboluri)})
                J = json.loads(str(z["json"]))
                d = J["soc"]
                k = lambda c: [c[0], nou[c[1]], *c[2:]]
                d.update(simboluri=self.simboluri, fin=[d["fin"][v] if v >= 0 else 0.0 for v in src], mk=[d["mk"][v] if v >= 0 else None for v in src],
                         loturi=[[nou[j], b, [[k(x[0]), *x[1:]] for x in L]] for j, b, L in d["loturi"] if j in nou], rez=[[k(c), v] for c, v in d["rez"] if c[1] in nou],
                         dup30=[[x[0], k(x[1]), *x[2:]] for x in d["dup30"] if x[1][1] in nou])
                if self.soc.reia(d):
                    nr = J["nr"]
                    self.ore = {int(o): st for o, st in J["ore"]}
                    for n in z.files:
                        if n.startswith("x_"):
                            o = int(n[2:])
                            self.X_ore[o] = [np.nan_to_num(self._muta(z[n], src, 1)), self._muta(z[f"ok_{o}"], src, 1)]
        except FileNotFoundError:
            pass
        except Exception as e:  # noqa: BLE001 — se pornește fără istorie, nu se cade
            P.eroare("starea intrărilor", e)
        L = []
        for u in P.brate.values():
            if u.nume in nr:                                 # umplerile de după ultima salvare sunt în registru
                L += [(t, u.nume, pf, sens, fel, pret, cant) for pf, t, sens, fel, pret, cant in
                      P.reg.c.execute("SELECT piata, t, sens, fel, pret, cant FROM umpleri_umbre WHERE cont=? AND nr>? ORDER BY nr", (u.nume, nr[u.nume]))]
            else:                                            # poziții de dinainte de a începe socoteala: ieșirile lor nu sunt intrări noi
                b = self.nr_brat[u.nume]
                for pf, x in u.motor.ocupate.items():
                    if x.poz and pf in self.soc.ix:
                        j, c = self.soc.ix[pf], (int(x.t_poz) // 60000 * 60, self.soc.ix[pf], 0 if x.poz > 0 else 1, self.nr_brat[u.nume])
                        self.soc.rez.setdefault(c, [0.0, 0.0, 0.0])
                        self.soc.loturi.setdefault((j, b), deque()).append([c, c[2], abs(x.poz), P.piete[pf].marcaj or 0.0, 0.0])
        for t, cont, pf, sens, fel, pret, cant in sorted(L, key=lambda v: v[0]):
            if pf in self.soc.ix:
                self.soc.umplere(self.nr_brat[cont], pf, t, sens, pret, cant, pret * cant * (TAKER if fel == 4 else MAKER))

    def inchide(self, t):
        if self.fir is not None:
            self.salveaza(t)
            self.fir.shutdown(wait=True)

    def ecran(self) -> dict:
        n = self.col.minute if self.I is not None else None
        return {"merge": self.I is not None and self.R is not None, "motiv": self.motiv, "minute_istorie": n, "ore_nescrise": sum(st == 0 for st in self.ore.values()) if self.I is not None else None, "creiere_vii": len(self.creiere)}
