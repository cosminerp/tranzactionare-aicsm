"""Contabilitatea Contului AI ca funcție pură de rânduri: aceeași listă de evenimente dă mereu aceeași stare, la cent.
Contul real (virtual) ține pe fiecare piață numai suma surselor; `aloc` spune cât din ea e a fiecărei surse. Suma câștigurilor surselor = câștigul contului.
Cartea-umbră (exercițiul) a fiecărei surse merge separat, pe 10.000 USD, la expunerea ei naturală, fie că sursa e în cont, fie că nu.
Unitățile au semn: plus = LONG, minus = SHORT. Timpul e în milisecunde UTC.
Exercițiile alăturate (perechea neutră, două burse) au aceleași cărți-umbră, dar se mută prin rândurile lor (`alaturi`), niciodată prin decizia contului. Banii se țin și pe burse."""
import datetime as dt

from .instrumente import bursa, e_spot
from .regula import P

FEL = ("in_cont", "in_exercitiu", "oprita")
DEPARTE = .03                                          # cele două laturi ale unei perechi stau la peste 3% una de alta
CAMPURI_SURSA = ("familie", "parte", "reducere", "stare", "reguli")
ALATURATE = ("pereche_neutra", "doua_burse")          # exerciții care nu apar deloc în decizia, în mărimile și în ordinele contului


def _zero(x, fata_de=1.0): return abs(x) <= 1e-9 * max(abs(fata_de), 1e-300)


def _ms(zi) -> int: return (dt.date.fromisoformat(zi) - dt.date(1970, 1, 1)).days * 86_400_000


def _pune(burse, s, x):
    """Banii unei mișcări, la bursa instrumentului"""
    k = bursa(s); burse[k] = burse.get(k, 0.0) + x


def misca(poz, inchise, s, du, p, c, la, motiv=None) -> dict:
    """O mișcare de `du` unități la prețul p, cu costul c, într-o carte de poziții (a contului sau a unui exercițiu). Întoarce rândul de jurnal: ce s-a făcut și cu ce câștig."""
    z = poz.get(s); r = {"la": la, "sim": s, "valoare": abs(du) * p, "pret": p, "cost": c, "castig": None, "motiv": motiv}
    if z is None:
        poz[s] = {"u": du, "mediu": p, "de_la": la, "castig": 0.0, "com": c, "fin": 0.0}
        return {**r, "fel": "deschide", "sens": 1 if du > 0 else -1}
    u0, u1 = z["u"], z["u"] + du; r["sens"] = 1 if u0 > 0 else -1
    if u0 * du > 0:
        z.update(u=u1, mediu=(u0 * z["mediu"] + du * p) / u1); z["com"] += c
        return {**r, "fel": "mărește"}
    inchis = -du if abs(du) <= abs(u0) else u0; g = inchis * (p - z["mediu"]); parte = abs(inchis) / abs(du); z["castig"] += g; z["com"] += c * parte
    if u0 * u1 > 0 and not _zero(u1, u0):
        z["u"] = u1
        return {**r, "fel": "micșorează", "castig": g - c}
    net = z["castig"] + z["fin"] - z["com"]; inchise.append({"sim": s, "sens": r["sens"], "castig": net, "cost": z["com"], "fin": z["fin"], "de_la": z["de_la"], "la": la, "valoare": abs(inchis) * z["mediu"], "motiv": motiv}); del poz[s]; del inchise[:-500]
    if _zero(u1, u0):
        return {**r, "fel": "închide", "castig": net}
    poz[s] = {"u": u1, "mediu": p, "de_la": la, "castig": 0.0, "com": c * (1 - parte), "fin": 0.0}        # sensul s-a întors: restul e o poziție nouă
    return {**r, "fel": "întoarce", "sens": 1 if u1 > 0 else -1, "castig": net}


class Cont:
    def __init__(self, randuri=()):
        self.nr = 0; self.start = None; self.capital = 0.0; self.amprenta = None; self.numerar = 0.0; self.poz, self.pret, self.aloc, self.num_sursa, self.umbra, self.surse = {}, {}, {}, {}, {}, {}
        self.ordine, self.inchise, self.zile, self.val_zile, self.curba = {}, [], {}, [], []; self.varf = 0.0; self.scadere_max = 0.0; self.oprit = None; self.pauza = None; self.fin_la = None; self.ore_lipsa = 0.0; self.m, self.scala = {}, {}; self.cap_ref = None; self.piete, self.motive, self.refuzuri, self.regim = {}, {}, {}, {}; self.urm_ordin = 1; self.ultima = None; self.versiuni = []; self.jurnal = []; self.alegere_fara_ordine = False; self.verificari = {}; self.note = []; self.burse, self.evenimente, self.zile_alaturi, self.platit, self.extern = {"kraken": 0.0}, [], {}, {}, {}
        self.exec = {"tranzactii": 0, "asteptate": 0, "valoare": 0.0, "cost": 0.0, "comisioane": 0.0, "finantare": 0.0, "economisit": 0.0, "economisit2": 0.0, "dividende": 0.0}
        for r in randuri:
            self.aplica(*r)

    # ---------- citiri ----------
    def valoare(self, pret=None) -> float:
        """Capitalul la mijlocul cotației; o piață fără cotație nouă rămâne la ultimul preț știut."""
        q = self.pret if pret is None else {**self.pret, **pret}
        return self.capital + self.numerar + sum(z["u"] * q[s] for s, z in self.poz.items())

    def castig_sursa(self, id_, pret=None) -> float:
        q = self.pret if pret is None else {**self.pret, **pret}
        return self.num_sursa.get(id_, 0.0) + sum(u * q[s] for s, u in self.aloc.get(id_, {}).items())

    def valoare_umbra(self, id_, pret=None) -> float:
        q = self.pret if pret is None else {**self.pret, **pret}; b = self.umbra[id_]
        return b["num"] + sum(u * q[s] for s, u in b["u"].items() if s in q)

    def pe_burse(self, id_=None, pret=None) -> dict:
        """{bursa: (bani liberi, valoarea tuturor laturilor de acolo, valoarea contului de la bursa aceea)}; id_ None = contul. La pornire toți banii sunt la Kraken."""
        q = self.pret if pret is None else {**self.pret, **pret}; b = self.umbra.get(id_); poz, bani = (b["poz"], b["burse"]) if b else (self.poz, self.burse); o = {}
        for k in dict.fromkeys(["kraken", *bani]):
            p = [z["u"] * q.get(s, z["mediu"]) for s, z in poz.items() if bursa(s) == k]; n = bani.get(k, 0.0) + ((P["baza"] if b else self.capital) if k == "kraken" else 0.0); o[k] = (n, sum(map(abs, p)), n + sum(p))
        return o

    def scadere(self, valoare=None) -> float:
        v = self.valoare() if valoare is None else valoare
        return max(0.0, 1 - v / self.varf) if self.varf > 0 else 0.0

    def piete_tinute(self) -> set:
        return set(self.poz) | {s for a in self.aloc.values() for s in a} | {s for b in self.umbra.values() for s in b["u"]}

    def randamente(self, id_) -> list:
        """[(ziua, randament)] ale exercițiului, de la decizia zilei la decizia următoare, față de baza de 10.000 USD; id_ None = contul, față de capitalul lui de atunci"""
        z = self.val_zile if id_ is None else self.umbra[id_]["zile"]
        return [(a[0], (b[1] - a[1]) / (a[1] if id_ is None else P["baza"])) for a, b in zip(z, z[1:])]

    # ---------- evenimente ----------
    def aplica(self, nr, la, tip, d):
        self.alegere_fara_ordine = tip == "decizie"             # ultimul rând e o alegere: aplicația a căzut înainte de ordine
        if nr != self.nr + 1:
            raise RuntimeError(f"rând lipsă în registru: după {self.nr} vine {nr}")
        getattr(self, "_" + tip)(la, d); self.nr = nr

    def _start(self, la, d):
        self.start, self.capital, self.amprenta, self.varf, self.fin_la, self.cap_ref = la, float(d["capital"]), d["amprenta"], float(d["capital"]), la, float(d["capital"])
        for k, x in d["surse"].items():
            self._sursa(la, {"id": k, **x})
        self.m = dict(d["m"])

    def _versiune(self, la, d):
        self.versiuni.append([la, self.amprenta]); self.amprenta = d["amprenta"]

    def _sursa(self, la, d):
        k = d["id"]; self.surse[k] = {x: d.get(x) for x in CAMPURI_SURSA}; self.aloc.setdefault(k, {}); self.num_sursa.setdefault(k, 0.0)
        self.umbra.setdefault(k, {"u": {}, "transe": [], "num": 0.0, "cost": 0.0, "fin": 0.0, "zile": [], "exp": [], "memorie": {}, "lipsa": 0, "poz": {}, "inchise": [], "curba": [], "miscari": 0, "burse": {"kraken": 0.0}, "div": 0.0, "perechi": {}, "departe": {}}); self.m.setdefault(k, 0.0)

    def _finantare(self, la, d):
        """rate = USD pe unitate și oră; pozitiv = plătește LONG. Se socotește pe timpul de la ultimul rând de finanțare; spotul nu plătește și nu primește."""
        ore = (d["pana_la"] - self.fin_la) / 3.6e6; r = d["rate"]
        for s, z in self.poz.items():
            if s in r:
                x = -z["u"] * r[s] * ore; self.numerar += x; z["fin"] += x; self.exec["finantare"] += x; _pune(self.burse, s, x)
            elif not e_spot(s):
                self.ore_lipsa += ore
        for k, a in self.aloc.items():
            self.num_sursa[k] += sum(-u * r[s] * ore for s, u in a.items() if s in r)
        for b in self.umbra.values():
            for s, z in b["poz"].items():
                if s in r:
                    x = -z["u"] * r[s] * ore; b["num"] += x; b["fin"] += x; z["fin"] += x; _pune(b["burse"], s, x)
        self.fin_la = d["pana_la"]

    def _evaluare(self, la, d):
        self.pret.update(d["pret"]); v = self.valoare(); p = next((x[1] for x in reversed(self.curba) if x[0] < la), None); self.varf = max(self.varf, v if p is None else min(v, p)); self.scadere_max = max(self.scadere_max, self.scadere(v)); self.curba.append([la, round(v, 2), d.get("btc")])
        for k, b in self.umbra.items():
            if b["zile"]:
                b["curba"].append([la, round(self.valoare_umbra(k), 2)])
            if b["perechi"]:                                   # de când stau laturile unei perechi departe una de alta
                b["departe"] = {n: b["departe"].get(n, la) for n, (x, y) in b["perechi"].items() if self.pret.get(x) and self.pret.get(y) and abs(self.pret[y] / self.pret[x] - 1) > DEPARTE}

    def _decizie(self, la, d):
        """Cărțile-umbră se mută la mijlocul cotației, cu costul estimat; multiplicatorii și scara surselor se schimbă."""
        self.pret.update(d["pret"]); zi = d["zi"]; self.val_zile.append([zi, self.valoare()]); self.zile[zi] = "scrisă"; self.ultima = la; self.motive = {**self.motive, **{k: {**{s: t for s, t in self.motive.get(k, {}).items() if s in self.umbra[k]["u"]}, **x} for k, x in d["motive"].items()}}      # între două alegeri ale unei surse rămân motivele ei de atunci
        for k, x in d["umbra"].items():
            self._muta_umbra(la, zi, k, x, d["motive"].get(k, {}))
        self.m, self.scala, self.cap_ref, self.piete, self.refuzuri, self.regim = dict(d["m"]), dict(d["scala"]), d["cap_ref"], d["piete"], {}, d.get("regim") or {}

    def _muta_umbra(self, la, zi, k, x, motive):
        """O carte-umbră se mută la unitățile noi, la mijlocul cotației, cu costul estimat; rezultatul zilei se măsoară înainte de mutare."""
        b = self.umbra[k]; b["zile"].append([zi, self.valoare_umbra(k)])
        for s in sorted(set(x["u"]) | set(b["u"])):
            du = x["u"].get(s, 0.0) - b["u"].get(s, 0.0)
            if du:
                c = x["cost"].get(s, 0.0); b["num"] -= du * self.pret[s] + c; _pune(b["burse"], s, -du * self.pret[s] - c); b["cost"] += c; b["miscari"] += 1; self._scrie_jurnal(k, misca(b["poz"], b["inchise"], s, du, self.pret[s], c, la, motive.get(s)))
        b["u"], b["transe"], b["lipsa"], b["memorie"] = {s: z["u"] for s, z in b["poz"].items()}, x["transe"], x["lipsa"], x.get("memorie") or {}
        b["exp"] = (b["exp"] + [[zi, sum(abs(u) * self.pret[s] for s, u in b["u"].items()) / P["baza"]]])[-90:]

    def _alaturi(self, la, d):
        """Ziua exercițiilor alăturate: aceleași cărți-umbră, fără nicio legătură cu ordinele și cu mărimile contului."""
        self.pret.update(d["pret"]); self.zile_alaturi[d["zi"]] = "scrisă"
        for k, x in d["umbra"].items():
            self._muta_umbra(la, d["zi"], k, {"transe": [], "lipsa": 0, **x}, d["motive"].get(k, {})); b = self.umbra[k]; b["perechi"] = {n: list(q) for n, q in x.get("perechi", {}).items()}; b["departe"] = {n: t for n, t in b["departe"].items() if n in b["perechi"]}
            self.motive[k] = {s: m for s, m in {**self.motive.get(k, {}), **d["motive"].get(k, {})}.items() if s in b["u"]}

    def _mutare(self, la, d):
        """Bani mutați de la o bursă la alta, într-un exercițiu."""
        b = self.umbra[d["sursa"]]["burse"]; b[d["din"]] = b.get(d["din"], 0.0) - d["suma"]; b[d["in"]] = b.get(d["in"], 0.0) + d["suma"]

    def _plata(self, la, d):
        """Finanțarea OKX, plătită de câteva ori pe zi de bursă: `suma` = USD pe unitate, plus = plătește LONG. Se socotește o dată pe zi, înainte de mutare."""
        s = d["sim"]; self.platit[s] = d["pana_la"]
        for b in self.umbra.values():
            z = b["poz"].get(s)
            if z:
                x = -z["u"] * d["suma"]; b["num"] += x; b["fin"] += x; z["fin"] += x; _pune(b["burse"], s, x)

    def _inchidere(self, la, d):
        """Un exercițiu alăturat iese definitiv: tot ce ține se închide, iar de ce rămâne scris."""
        self.pret.update(d["pret"]); k = d["sursa"]; b = self.umbra[k]
        self._muta_umbra(la, d["zi"], k, {"u": {}, "cost": d["cost"], "transe": [], "lipsa": 0, "memorie": {"oprit": True, "iesit": d["motiv"]}}, {s: d["motiv"] for s in b["u"]}); b["perechi"], b["departe"], self.motive[k] = {}, {}, {}

    def _extern(self, la, d):
        """O valoare pe zi dintr-un exercițiu cu procesul lui (plasa adâncă); numai citită."""
        self.extern.setdefault(d["sursa"], []).append([la, d["net_total"]])

    def _eveniment(self, la, d):
        """Împărțirea sau dividendul unei acțiuni, pe toate cărțile care o țin.
        Împărțirea: cantitatea × `factor`, prețul mediu ÷ `factor`; `pret` = ultimul preț sigur, în unitățile noi, deci nu iese nici câștig, nici pierdere.
        Dividendul, `suma` în USD pe unitate: spotul primește partea de după impozit ca jetoane în plus, la prețul `pret`; la perpetuu SHORT-ul plătește suma întreagă, iar LONG-ul o primește."""
        s, jetoane = d["sim"], d["fel"] == "dividend" and e_spot(d["sim"]); f = d["factor"] if d["fel"] == "impartire" else 1 + d["suma"] * (1 - d["impozit"]) / d["pret"] if jetoane else None; self.evenimente.append({"la": la, **d})
        for b in (None, *self.umbra.values()):
            z = (self.poz if b is None else b["poz"]).get(s)
            if z is None or d.get("dupa_zi") and z["de_la"] >= _ms(d["zi"]):      # deschisă după eveniment, deci deja în unitățile noi
                continue
            x = z["u"] * d["suma"] * (1 - d["impozit"] if jetoane else 1.0) if d["fel"] == "dividend" else 0.0
            if f:                                              # banii puși rămân aceiași, se schimbă numai în câte unități stau
                z["u"] *= f; z["mediu"] /= f
                if b is not None:
                    b["u"][s] = z["u"]; b["transe"] = [[t, {q: u * f if q == s else u for q, u in w.items()}, n] for t, w, n in b["transe"]]
            else:
                z["castig"] += x
                if b is None:
                    self.numerar += x; _pune(self.burse, s, x)
                else:
                    b["num"] += x; _pune(b["burse"], s, x)
            if b is None:
                self.exec["dividende"] += x
            else:
                b["div"] += x
            if b is None:
                for k, a in self.aloc.items():
                    if s in a:
                        if f:
                            a[s] *= f
                        else:
                            self.num_sursa[k] += a[s] * d["suma"]
        if d["fel"] == "impartire":
            self.pret[s] = d["pret"]

    def _scrie_jurnal(self, sursa, r):
        """Ultimele rânduri, pentru pagină; tot trecutul rămâne în registru."""
        self.jurnal.append({"sursa": sursa, **r}); del self.jurnal[:-600]

    def _ratata(self, la, d):
        self.zile[d["zi"]] = "ratată"

    def _ordin(self, la, d):
        self.refuzuri = d.get("refuzuri") or {}
        for o in d["ordine"]:
            self.ordine[o["id"]] = {**o, "la": la}; self.urm_ordin = max(self.urm_ordin, o["id"] + 1)

    def _anulare(self, la, d):
        self.ordine.pop(d["id"])

    def _umplere(self, la, d):
        o = self.ordine.pop(d["id"]); p, c = d["pret"], d["comision"]; v = abs(o["du"]) * o["mij"]; e = self.exec; self._misca(la, o["sim"], o["du"], p, c, o["imp"], o.get("motiv"))
        e["tranzactii"] += 1; e["asteptate"] += d["fel"] == "umplut"; e["valoare"] += v; e["cost"] += v * d["cost_pb"] / 1e4; e["comisioane"] += c; x = v * (d["imediat_pb"] - d["cost_pb"]) / 1e4; e["economisit"] += x; e["economisit2"] += x * x

    def _incrucisare(self, la, d):
        """Două surse în sensuri opuse pe aceeași piață: se schimbă între ele, la mijlocul cotației, fără nicio tranzacție și niciun cost."""
        self._misca(la, d["sim"], 0.0, d["pret"], 0.0, d["imp"])

    def _oprire(self, la, d):
        self.oprit = {"la": la, **d}

    def _verificare(self, la, d):
        """Ce era la una dintre datele fixate la pornire (4, 13, 26, 52 de săptămâni); se scrie o singură dată."""
        self.verificari[d["saptamani"]] = {"la": la, **d}

    def _nota(self, la, d):
        """Un fapt despre cont care trebuie să rămână scris, fără nicio urmare asupra banilor."""
        self.note.append({"la": la, **d})

    def _pauza(self, la, d):
        self.pauza = d["zi"]

    def _repornire(self, la, d):
        self.oprit = None; self.varf = self.valoare()

    def _misca(self, la, s, du, p, c, imp, motiv=None):
        tot = sum(abs(x) for x in imp.values()) or 1.0
        for k, x in imp.items():
            a = self.aloc[k]; u = a.get(s, 0.0) + x; self.num_sursa[k] += -x * p - c * abs(x) / tot
            if _zero(u, x):
                a.pop(s, None)
            else:
                a[s] = u
        self.numerar += -du * p - c; _pune(self.burse, s, -du * p - c); self.pret.setdefault(s, p)
        if du:
            self._scrie_jurnal(None, misca(self.poz, self.inchise, s, du, p, c, la, motiv))

    def verifica(self, toleranta=1e-6):
        """Egalități care trebuie să țină mereu: unitățile și banii surselor însumate dau contul."""
        for s in self.piete_tinute():
            a = sum(x.get(s, 0.0) for x in self.aloc.values()); u = self.poz.get(s, {}).get("u", 0.0)
            if abs(a - u) * self.pret.get(s, 0.0) > toleranta:
                raise RuntimeError(f"unitățile surselor nu dau poziția pe {s}: {a} față de {u}")
        d = self.valoare() - self.capital - sum(self.castig_sursa(k) for k in self.surse)
        if abs(d) > toleranta:
            raise RuntimeError(f"câștigurile surselor nu dau câștigul contului: diferență {d}")
