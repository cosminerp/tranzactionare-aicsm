"""Toate contractele Kraken Futures dintr-o singură cerere pe minut: preț de marcaj, volum, poziții deschise, finanțare. Ce iese din comun devine eveniment; la fel contractele apărute, scoase sau oprite.
Adresa: docs.kraken.com/api/docs/futures-api/trading/get-tickers"""
from __future__ import annotations

from ..masuri import Miscari, finantare
from ..unelte import cate, din_iso, moneda, nr, procent
from . import Citit, ev

ADRESA = "https://futures.kraken.com/derivatives/api/v3/tickers"


class Cititor(Citit):
    id, nume, fel = "kraken_tickere", "Kraken, toate contractele", "piață"
    ritm_s, usor = 60, True
    gazde = {"futures.kraken.com": 1.0}
    serii = {"kraken_pret": 60, "kraken_volum24": 300, "kraken_pozitii": 300, "kraken_finantare": 0}

    def __init__(self):
        super().__init__()
        self.m, self.incalzit = Miscari("pe Kraken"), False
        self.lipsa = {}

    def porneste(self):
        if self.tine.get("contracte"):                       # până la prima citire, ceilalți se iau după lista rulării trecute
            self.comun["contracte"] = {moneda(s) for s in self.tine["contracte"]}

    def citeste(self, net, acum):
        d = net.json(ADRESA)
        t = din_iso(d.get("serverTime")) or acum
        T = {x["symbol"]: x for x in d["tickers"] if str(x.get("symbol", "")).startswith("PF_") and nr(x.get("markPrice"))}
        if not T:
            raise ValueError("răspuns fără contracte")
        E, C, P = [], [], {}
        for s, x in T.items():
            p, m, vol, poz, fr = moneda(s), nr(x["markPrice"]), nr(x.get("volumeQuote")), nr(x.get("openInterest")), nr(x.get("fundingRate"))
            C += [("kraken_pret", p, t, m), ("kraken_volum24", p, t, vol), ("kraken_pozitii", p, t, None if poz is None else poz * m)]
            if fr is not None:
                C.append(("kraken_finantare", p, t, fr / m))
                if vol and vol >= 20_000:                    # pe un contract pe care nu se tranzacționează, finanțarea nu spune nimic
                    e = finantare(p, fr / m, "pe Kraken", t)
                    E += [e] if e else []
            if not x.get("suspended"):
                P[p] = (m, vol, poz)
        if not self.incalzit:
            self.incalzit = True
            for p in P:
                self.m.reia(p, self.istoric("kraken_pret", p, acum - 8 * 3600))
        E = self.m.vezi(acum, P) + E + self._contracte(T, acum)
        self.comun["contracte"] = {moneda(s) for s in T}
        self.comun["preturi"] = {p: v[0] for p, v in P.items()}
        r, top = max(((nr(x.get("change24h")) or 0, moneda(s)) for s, x in T.items() if (nr(x.get("volumeQuote")) or 0) >= 100_000), key=lambda q: abs(q[0]), default=(0, None))
        self.text = cate(len(T), "contract", "contracte") + (f"; cel mai mișcat pe 24 de ore: {top}, {procent(r)}" if top else "")
        return E, C

    def _contracte(self, T, acum):
        """Contracte noi, scoase, oprite sau pornite din nou, față de ce țineam minte."""
        stiu, E = self.tine.get("contracte"), []
        acumul = {s: int(bool(x.get("suspended"))) + 2 * int(bool(x.get("postOnly"))) for s, x in T.items()}
        if stiu is None:
            self.tine["contracte"] = acumul
            return []
        for s in sorted(set(acumul) - set(stiu)):
            E.append(ev("contract", f"Kraken a pornit un contract nou: {moneda(s)}", [moneda(s)], None, 4, acum, f"nou|{s}|{int(acum) // 86400}", pe_scurt="un contract nou pe Kraken", simbol=s))
        for s in sorted(set(stiu) - set(acumul)):
            self.lipsa[s] = self.lipsa.get(s, 0) + 1
            if self.lipsa[s] < 5:                            # o listă trunchiată o dată nu înseamnă că l-a scos
                acumul[s] = stiu[s]
            else:
                E.append(ev("contract", f"Kraken a scos contractul {moneda(s)}", [moneda(s)], None, 4, acum, f"scos|{s}|{int(acum) // 86400}", pe_scurt="scos de pe Kraken", simbol=s))
        self.lipsa = {s: n for s, n in self.lipsa.items() if s not in T and s in acumul}
        L = [(s, stiu[s], v) for s, v in acumul.items() if s in stiu and v != stiu[s] and s in T]
        if len(L) > 5:
            opr = sum(v & 1 for _, _, v in L)
            E.append(ev("contract", f"Kraken Futures: {cate(len(L), 'contract', 'contracte')} și-au schimbat deodată starea ({opr} oprite)", [], None, 4, acum, f"toate|{int(acum) // 60}", cate=len(L), oprite=opr))
        else:
            for s, a, b in L:
                ce = "a oprit tranzacționarea pe" if b & 1 else "primește numai ordine care așteaptă pe" if b & 2 else "a pornit din nou tranzacționarea pe"
                E.append(ev("contract", f"Kraken {ce} {moneda(s)}", [moneda(s)], None, 3, acum, f"stare|{s}|{b}|{int(acum) // 60}", pe_scurt="contract oprit pe Kraken" if b & 1 else None, simbol=s))
        self.tine["contracte"] = acumul
        return E
