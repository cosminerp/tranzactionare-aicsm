"""La ce se uită acum fiecare creier și ce a văzut, în propoziții scurte, cu cifrele minutului. Pentru om, nu pentru calcul: nimic de aici nu intră în vreo hotărâre.

    T = Texte(dosar, date); T.pozitii(c) înainte de trecere (pozițiile deschise ale plasei, pentru Ieșirea); T.fa(c, E, trecere, scor) după ea → {creierul: {"scurt": câteva cuvinte, "vede": una–trei propoziții}}

Ce nu se știe se spune: „nu se știe”. Un text care cade nu le ia pe celelalte cu el. Ce trebuie ținut minte între minute (ultima intrare a Săgeții, ultima poziție păzită) stă în `amintiri.json`."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from ..creiere import intrari as I
from ..oracol.unelte import bani, cifra, data_ro, ora_ro
from . import comun as K
from .bare_vii import pret

PESTE = {5: "5 minute", 15: "un sfert de oră", 60: "o oră", 240: "4 ore", 1440: "o zi"}
VECHI_S = 300                                                # starea contului curajos mai veche de atât nu mai e „acum”
CICLU_S, ZILE_CEAS = 14400, 30                               # ora fixă a ceasului; câte zile vii cere protocolul lui (`hotarare/protocol_ceas.json`)
CALENDAR = {"fed": "hotărârea Fed", "cpi": "inflația din SUA", "munca": "locurile de muncă din SUA", "optiuni": "expirarea opțiunilor"}
NU = "Nu se știe acum."


def cate(n, unul, multe) -> str:
    """„o piață”, „3 piețe”, „23 de piețe”"""
    return unul if n == 1 else f"{n} {'de ' if n >= 20 and (n % 100 == 0 or n % 100 >= 20) else ''}{multe}"


def proc(x, z=2) -> str:
    """0,0123 → „+1,23%”"""
    x = 100 * float(x)
    return "pe loc" if abs(x) < .5 * 10 ** -z else ("+" if x > 0 else "−") + cifra(abs(x), z) + "%"


def _parte(x) -> str:
    return f"{100 * float(np.mean(x)):.0f}%"


def _peste(s) -> str:
    """Cât mai e până atunci."""
    m = max(0, int(round(s / 60)))
    o, m = divmod(m, 60)
    return " și ".join(x for x in (cate(o, "o oră", "ore") if o else "", cate(m, "un minut", "minute") if m or not o else "") if x)


class Texte:
    def __init__(self, dosar, date, noteaza=lambda m: None):
        self.d, self.cont_f, self.noteaza = Path(dosar), Path(date) / "curajos" / "stare.json", noteaza
        self.semn, self.cont, self.spus = None, {}, set()
        try:
            self.tine = json.loads((self.d / "amintiri.json").read_text(encoding="utf-8"))
            self.tine = self.tine if isinstance(self.tine, dict) else {}
        except (OSError, ValueError):
            self.tine = {}

    # ---------- contul curajos: ce poziții ține plasa ----------
    def _contul(self, t) -> dict | None:
        """Ce a scris contul curajos pentru ecran; None dacă lipsește sau e vechi. Numai citit."""
        try:
            st = self.cont_f.stat()
            if self.semn != (st.st_mtime_ns, st.st_size):
                q = json.loads(self.cont_f.read_text(encoding="utf-8"))
                self.cont, self.semn = q if isinstance(q, dict) else {}, (st.st_mtime_ns, st.st_size)
        except (OSError, ValueError):
            pass                                             # chiar se înlocuiește: rămâne cel citit înainte, cât nu e vechi
        v = self.cont.get("scris_la")
        return self.cont if isinstance(v, (int, float)) and -60 <= t - v <= VECHI_S else None

    def pozitii(self, c) -> list | None:
        """Pozițiile deschise ale plasei, în forma cerută de `hotarare/iesirea.py` (`c.pozitii`); None = nu se știe."""
        q = self._contul(c.t)
        if q is None:
            return None
        ix, S = {p["simbol"]: i for i, p in enumerate(c.piete)}, np.asarray(getattr(c, "spread", np.full(len(c.piete), np.nan)), float)
        o = []
        for x in q.get("pozitii") or ():
            if isinstance(x, dict) and x.get("jucator") == "plasa" and x.get("piata") in ix:
                i = ix[x["piata"]]
                o.append({"piata": i, "parte": 1 if x.get("sens") == "LONG" else -1, "usd": x.get("usd"), "varsta_min": max(0.0, (c.t - float(x.get("deschisa_la") or c.t)) / 60), "jumatate_pb": float(S[i]) / 2 if np.isfinite(S[i]) else 0.0,
                          "pb": round(1e4 * x["net"] / x["usd"], 1) if x.get("usd") and isinstance(x.get("net"), (int, float)) else None})
        return o

    # ---------- toate ----------
    def fa(self, c, E, trecere, scor=None) -> dict:
        o, L = {}, {**E["L"], **(E.get("O") or {})}
        for cr in trecere.toate:
            try:
                x = getattr(self, cr.id, None)
                q = x(c, E, L, cr, scor) if callable(x) and cr.id in (*K.SIMTURI, *K.STRAT2, "plasa", "iesirea", "sageata", "ceasul") else None
            except Exception as e:  # noqa: BLE001
                m = f"textul creierului {cr.nume}: {type(e).__name__}: {str(e)[:120]}"
                if m not in self.spus:
                    self.spus.add(m)
                    self.noteaza(m)
                q = None
            o[cr.id] = {"scurt": q[0], "vede": q[1]} if q else {"scurt": "", "vede": NU}
        return o

    def _tine_minte(self, ce, v):
        if self.tine.get(ce) != v:
            self.tine[ce] = v
            try:
                self.d.mkdir(parents=True, exist_ok=True)
                tmp = self.d / "amintiri.json.tmp"
                tmp.write_text(json.dumps(self.tine, ensure_ascii=False), encoding="utf-8")
                K.inlocuieste(tmp, self.d / "amintiri.json")
            except OSError:
                pass                                         # se ține minte în memorie; pe disc, data viitoare

    @staticmethod
    def _nume(c, i) -> str:
        return str(c.piete[int(i)].get("baza") or c.piete[int(i)]["simbol"])

    def _crede(self, c, m, ok, h) -> str:
        """Ce spune un creier despre toate piețele: „Peste o oră crede că urcă 48% din piețe; cel mai apăsat DOGE, +0,12%.”"""
        h = next((x for x in h if np.asarray(ok)[:, x].any()), None)
        if h is None:
            return ""
        q, s = np.asarray(ok)[:, h] != 0, np.asarray(c.s, float)[:, h]
        v = np.where(q & np.isfinite(s), np.asarray(m, float)[:, h] * s, 0.0)
        i = int(np.argmax(np.abs(v)))
        tare = f"; cel mai apăsat {self._nume(c, i)}, {proc(v[i])}" if abs(v[i]) >= 5e-5 else "; nicăieri apăsat"
        return f"Peste {PESTE[K.ORIZONTURI[h]]} crede că urcă {_parte(v[q] > 0)} din piețe{tare}."

    def _simt(self, c, E, cr) -> str:
        i = K.SIMTURI.index(cr.id)
        return self._crede(c, E["S"]["m"][i], E["S"]["ok"][i], (2, 1, 0, 3, 4))

    @staticmethod
    def _miscari(c, bare):
        """Cât s-a mișcat prețul fiecărei piețe în ultimele `bare` bare de 5 minute [M]; NaN unde nu se știe."""
        p = pret(c.bare(bare + 1)["c"])
        with np.errstate(all="ignore"):
            return p[-1] / p[0] - 1 if len(p) == bare + 1 else np.full(len(c.piete), np.nan)

    # ---------- simțurile ----------
    def grafic(self, c, E, L, cr, scor):
        r = self._miscari(c, 48)
        q = np.flatnonzero(np.isfinite(r))
        if not len(q):
            return "", "Se uită la forma prețului. Nu are încă destule lumânări."
        a, b = q[np.argmax(r[q])], q[np.argmin(r[q])]
        return f"în 4 ore au urcat {_parte(r[q] > 0)}", f"Se uită la forma prețului pe {cate(len(q), 'o piață', 'piețe')}. În ultimele 4 ore au urcat {_parte(r[q] > 0)} din ele: cel mai mult {self._nume(c, a)}, {proc(r[a], 1)}, cel mai puțin {self._nume(c, b)}, {proc(r[b], 1)}. {self._simt(c, E, cr)}"

    def ordine(self, c, E, L, cr, scor):
        if c.ordine is None:
            return "", "Se uită la cei grăbiți de pe Kraken. Contul curajos nu a scris minutul acesta, deci nu are ce vedea."
        X, ok = np.asarray(c.ordine[0], float), np.asarray(c.ordine[1], bool)
        usd = lambda n, parte: float(np.nansum(100 * np.expm1(X[ok][:, parte, I.IX[n]])))      # coloana LONG = vânzările, coloana SHORT = cumpărările
        cu, va, sh, lo = usd("adanc_n60", 1), usd("adanc_n60", 0), usd("lichid_n60", 1), usd("lichid_n60", 0)
        t = f"cumpără {100 * cu / (cu + va):.0f}%, vând {100 * va / (cu + va):.0f}%" if cu + va > 0 else "nimeni grăbit"
        return t, (f"Se uită la cei grăbiți de pe Kraken, pe {cate(int(ok.sum()), 'o piață', 'piețe')}. În ultima oră, în valuri adânci, au cumpărat de {bani(cu)} și au vândut de {bani(va)}; "
                   + (f"s-au închis cu forța LONG de {bani(lo)} și SHORT de {bani(sh)}. " if lo + sh >= 1 else "nicio poziție închisă cu forța. ") + self._simt(c, E, cr))

    def burse(self, c, E, L, cr, scor):
        r, w = self._miscari(c, 12), [i for i, p in enumerate(c.piete) if p.get("baza") in ("BTC", "ETH")]
        o = ", ".join(f"{self._nume(c, i)} {proc(r[i])}" for i in w if np.isfinite(r[i]))
        t, d = "", None
        if cr.X is not None:
            d = np.where(np.asarray(c.clasa) == 0, cr.X[:, list(cr.modul.INTRARI["propriu"]).index("dep_240")], np.nan)
            d = None if not np.isfinite(d).any() else d
        if d is not None:
            n, i = int((np.abs(np.nan_to_num(d)) >= 2).sum()), int(np.nanargmax(np.abs(d)))
            t = (f"{cate(n, 'O monedă s-a depărtat', 'monede s-au depărtat')} de suratele {'ei' if n == 1 else 'lor'} de peste două ori mai mult ca de obicei, în 4 ore; " if n else "Nicio monedă nu e departe de suratele ei; ") + f"cel mai mult {self._nume(c, i)}, {'în sus' if d[i] > 0 else 'în jos'}. "
        return f"în ultima oră {o}" if o else "", f"Se uită la Binance, la spot și la suratele fiecărei monede. În ultima oră: {o or 'nu se știe'}. {t}{self._simt(c, E, cr)}"

    def multime(self, c, E, L, cr, scor):
        z, vine = np.full(len(c.piete), np.nan), []
        for j, f in enumerate(c.finantare):
            if len(f) and len(f[0]):
                ore = float(f[1][-1]) or 8.0
                if c.t - f[0][-1] <= 2 * 86400:
                    z[j] = float(f[2][-1]) * 24 / ore
                    vine.append(float(f[0][-1]) + 3600 * ore)
        q = np.flatnonzero(np.isfinite(z))
        if not len(q):
            return "", f"Se uită la finanțare, la pozițiile deschise și la câți sunt LONG. Finanțarea nu se știe încă. {self._simt(c, E, cr)}"
        i, u = q[np.argmax(np.abs(z[q]))], [x for x in vine if x > c.t]
        return f"plătesc LONG la {_parte(z[q] > 0)}", (f"Se uită la finanțare, la pozițiile deschise și la câți sunt LONG. Pe {_parte(z[q] > 0)} din {cate(len(q), 'o piață', 'piețe')} plătesc cei LONG; cea mai mare plată: {self._nume(c, i)}, {proc(z[i])} pe zi, "
                                                       f"dată de cei {'LONG' if z[i] > 0 else 'SHORT'}. " + (f"Următoarea plată, peste {_peste(min(u) - c.t)}. " if u else "") + self._simt(c, E, cr))

    def evenimente(self, c, E, L, cr, scor):
        if c.oracol is None:
            return "", "Se uită la anunțurile burselor, la deblocări și la calendar. Colectorul nu a scris încă nimic."
        Z = c.oracol.evenimente(ore=15 * 24, feluri=("anunț", "calendar", "știre"))
        azi = [e for e in Z if e["t_aflat"] > c.t - 86400]
        a, s = sum(e["fel"] == "anunț" for e in azi), sum(e["fel"] == "știre" for e in azi)
        ult = next((e for e in reversed(Z) if e["fel"] == "anunț" and (e.get("titlu") or "").strip()), None)
        P = sorted({(int(e["date"]["t_punct"]), CALENDAR.get(e["date"].get("ce")) or f"deblocarea {'/'.join(e['piete'][:1])}") for e in Z if e["fel"] == "calendar" and (e.get("date") or {}).get("t_punct", 0) > c.t and (e["date"].get("ce") in CALENDAR or e["date"].get("ce") == "deblocare" and e["piete"])})
        n = int(E["S"]["ok"][K.SIMTURI.index(cr.id)].any(1).sum())
        o = f"Se uită la anunțurile burselor, la deblocări și la calendar. În ultima zi: {cate(a, 'un anunț', 'anunțuri') if a else 'niciun anunț'} și {cate(s, 'o știre', 'știri') if s else 'nicio știre'}. "
        if ult:
            t = " ".join(ult["titlu"].split())
            o += f"Ultimul anunț, {ora_ro(ult['t_aflat'], c.t)}: „{t[:87] + '…' if len(t) > 88 else t}”. "
        if P:
            o += f"Urmează {P[0][1]}, {data_ro(P[0][0])}. "
        return f"{cate(a, 'un anunț', 'anunțuri') if a else 'niciun anunț'} într-o zi", o + (f"Are ceva de zis despre {cate(n, 'o piață', 'piețe')}. {self._simt(c, E, cr)}" if n else "Nicio piață nu are acum un eveniment, deci tace.")

    def lume(self, c, E, L, cr, scor):
        if c.oracol is None:
            return "", "Se uită la aur, la petrol, la acțiuni și la teama din piață. Colectorul nu a scris încă nimic."
        o, la = [], c.oracol.la
        for nume, piata in (("aurul", "PAXG"), ("petrolul", "WTIOIL"), ("S&P 500", "SPYX")):
            a, b = la("kraken_pret", piata, 7200), la("kraken_pret", piata, 7200, 86400)
            if a and b:
                o.append(f"{nume} {proc(a / b - 1, 1)}")
        f, v = la("frica_lacomie", "TOATE", 3 * 86400), la("dvol", "BTC", 10800)
        t = f"Teama și lăcomia: {f:.0f} din 100 ({'teamă' if f < 45 else 'lăcomie' if f > 55 else 'la mijloc'}). " if f is not None else ""
        t += f"Opțiunile așteaptă la Bitcoin o mișcare de {cifra(v / 365 ** .5, 1)}% pe zi. " if v is not None else ""
        return f"teama {f:.0f} din 100" if f is not None else (o[0] if o else ""), f"Se uită la aur, la petrol, la acțiuni și la teama din piață. În ultima zi: {', '.join(o) or 'nu se știe'}. {t}{self._simt(c, E, cr)}"

    # ---------- legăturile și îndoiala ----------
    def _legatura(self, c, L, cr, h):
        d = L.get(cr.id)
        if d is None or not np.asarray(d["ok"]).any():
            return "", "Ascultă simțurile care și-au trecut examenul. Acum niciunul nu are ce spune."
        g = np.asarray(d["greutati"], float)[:, :, list(K.LEGATURI[cr.id])]
        w = g.sum((1, 2)) / max(g.sum(), 1e-9)
        A = [(K.SIMTURI_OM[K.SIMTURI[i]], w[i]) for i in np.argsort(-w) if w[i] > .005]
        cum = "Le adună simplu" if cr.regula else "Le cântărește cu modelul învățat"
        return f"{A[0][0]} {100 * A[0][1]:.0f}%", f"Ascultă {cate(len(A), 'un simț', 'simțuri')}: {', '.join(f'{n} {100 * x:.0f}%' for n, x in A)}. {cum}. {self._crede(c, d['m'], d['ok'], h)}"

    def legatura_scurta(self, c, E, L, cr, scor):
        return self._legatura(c, L, cr, (1, 2, 0))

    def legatura_lunga(self, c, E, L, cr, scor):
        return self._legatura(c, L, cr, (3, 4))

    def indoiala(self, c, E, L, cr, scor):
        d = L.get(cr.id)
        if d is None or not np.asarray(d["ok"]).any():
            return "", "Judecă ce spun legăturile. Acum nu au spus nimic."
        i, ok, q = [k for k, s in enumerate(K.SIMTURI) if any((L.get(g) or {}).get("greutati") is not None and np.asarray(L[g]["greutati"])[k].any() for g in K.LEGATURI)], np.asarray(d["ok"]) != 0, np.asarray(d["incredere"], float)
        h = next((x for x in (2, 1, 3, 0, 4) if ok[:, x].any()))
        m = E["S"]["m"][i][:, :, h]
        doua = (m != 0).sum(0) > 1
        contra = int((doua & (m > 0).any(0) & (m < 0).any(0)).sum())
        o = f"Caută unde se contrazic simțurile. Peste {PESTE[K.ORIZONTURI[h]]} trag în părți opuse la {contra} din {cate(int(doua.sum()), 'o piață', 'piețe')}. " if doua.any() else "Caută unde se contrazic simțurile. Acum vorbește unul singur, deci nu are ce compara. "
        return f"crede {100 * q[ok[:, h], h].mean():.0f}%", o + f"Crede legăturile, în medie, {100 * q[ok[:, h], h].mean():.0f}%."

    # ---------- hotărârea ----------
    @staticmethod
    def _spus(E, cr) -> dict:
        r = E["H"].get(cr.id)
        return r if isinstance(r, dict) else {}

    def plasa(self, c, E, L, cr, scor):
        t = str(self._spus(E, cr).get("text") or "")
        return "", (f"Alege unde stau ordinele care așteaptă. Acum {t.rstrip('.')}." if t else "Alege unde stau ordinele care așteaptă. Contul curajos nu a scris minutul acesta.")

    def iesirea(self, c, E, L, cr, scor):
        poz, q = getattr(c, "pozitii", None), self._contul(c.t)
        cum = {"umbra": "Contul o încearcă pe hârtie.", "jumatati": "Contul o folosește pe jumătate din piețe.", "tot": "Contul o folosește pe toate piețele."}.get(((q or {}).get("reteta") or {}).get("mod"), "Contul nu o folosește încă.")
        if poz is None:
            return "", "Păzește pozițiile deschise ale plasei. Contul curajos nu a scris de câteva minute, deci nu se știe câte sunt."
        if poz:
            R = [x for x in self._spus(E, cr).get("randuri") or () if x.get("fapta") in ("tine", "inchide")]
            tine, v = sum(x["fapta"] == "tine" for x in R), max(poz, key=lambda x: x["varsta_min"])
            self._tine_minte("iesirea", {"t": c.t, "piata": self._nume(c, v["piata"]), "parte": v["parte"], "cate": len(poz)})
            return f"păzește {cate(len(poz), 'o poziție', 'poziții')}", f"Păzește {cate(len(poz), 'o poziție a plasei', 'poziții ale plasei')}: la {tine} ar aștepta, la {len(R) - tine} ar ieși cu ordin în repaus. Cea mai veche: {'LONG' if v['parte'] > 0 else 'SHORT'} pe {self._nume(c, v['piata'])}, de {_peste(60 * v['varsta_min'])}. {cum}"
        u = next((x for x in q.get("ultimele") or () if x.get("jucator") == "plasa" and x.get("ce") == "inchide"), None)
        m, ix = self.tine.get("iesirea"), {p["simbol"]: i for i, p in enumerate(c.piete)}
        if u:
            ult = f"Ultima: {u.get('sens')} pe {self._nume(c, ix[u['piata']]) if u.get('piata') in ix else u.get('piata')}, închisă la {ora_ro(u['t'], c.t)}" + (f", cu {'+' if u['net'] >= 0 else '−'}{cifra(abs(u['net']), 2)} USD" if isinstance(u.get("net"), (int, float)) else "") + ". "
        else:
            ult = f"Ultima păzită: {'LONG' if m['parte'] > 0 else 'SHORT'} pe {m['piata']}, la {ora_ro(m['t'], c.t)}. " if m else "Încă nu a păzit niciuna. "
        return "nicio poziție acum", f"Plasa nu are acum nicio poziție deschisă. {ult}{cum}"

    def sageata(self, c, E, L, cr, scor):
        r = self._spus(E, cr)
        if "sageata_de_la" not in self.tine:
            self._tine_minte("sageata_de_la", c.t)
        intra = [x for x in r.get("randuri") or () if x.get("fapta") == "intra"]
        if intra:
            x = max(intra, key=lambda x: x["asteptat_pb"] - x["cost_pb"])
            self._tine_minte("sageata", {"t": c.t, "piata": self._nume(c, x["piata"]), "parte": x["parte"], "asteptat_pb": x["asteptat_pb"], "cost_pb": x["cost_pb"]})
        u = self.tine.get("sageata")
        ult = f"Ultima intrare: {'LONG' if u['parte'] > 0 else 'SHORT'} pe {u['piata']}, {ora_ro(u['t'], c.t)}, aștepta {proc(u['asteptat_pb'] / 1e4)}." if u else f"Nicio intrare de când ține minte ({ora_ro(self.tine['sageata_de_la'], c.t)})."
        a = r.get("aproape")
        if intra:
            return f"ar intra pe {cate(len(intra), 'o piață', 'piețe')}", f"Pândește mișcările care trec de costul întreg. Acum ar intra pe {cate(len(intra), 'o piață', 'piețe')}, fără bani. {ult}"
        if not a:
            return "", f"Pândește mișcările care trec de costul întreg. Contul curajos nu a scris minutul acesta, deci nu știe costul. {ult}"
        return f"pândește {self._nume(c, a['piata'])}", f"Pândește mișcările care trec de costul întreg. Cel mai aproape e {self._nume(c, a['piata'])}: așteaptă {cifra(a['asteptat_pb'] / 100, 2)}%, iar dus-întors costă {cifra(a['cost_pb'] / 100, 2)}%. {ult}"

    def ceasul(self, c, E, L, cr, scor):
        u = c.t % CICLU_S
        urm = c.t - u + CICLU_S
        r, F = self._spus(E, cr), scor.fisa(cr.id, cr.amprenta) if scor is not None and cr.amprenta else []
        if u < 3600 or u >= CICLU_S - 3600:
            m, fix = (np.asarray(r["m"])[:, 2] * (np.asarray(r["ok"])[:, 2] != 0) if r.get("m") is not None else np.zeros(1)), urm if u >= 3600 else urm - CICLU_S
            acum = f"Fereastra orei {ora_ro(fix)} e deschisă până la {ora_ro(fix + 3600)}: ar ține {int((m > 0).sum())} LONG și {int((m < 0).sum())} SHORT. "
            s = f"deschis până la {ora_ro(fix + 3600)}"
        else:
            acum, s = f"Fereastra se deschide la {ora_ro(urm - 3600)}. ", f"decontare la {ora_ro(urm)}"
        x = next((x for x in F if x["orizont"] == 60 and x.get("dreptate_pct") is not None), None)
        proba = f"Proba: {x['zile']} din {ZILE_CEAS} de zile; s-a potrivit direcția de {cifra(x['dreptate_pct'], 0)} de ori din 100{', prea devreme ca să însemne ceva' if x['zile'] < 7 else ''}." if x else f"Proba: 0 din {ZILE_CEAS} de zile; prima fereastră nu s-a judecat încă."
        return s, f"Următoarea decontare e la {ora_ro(urm)}, peste {_peste(urm - c.t)}. {acum}{proba}"
