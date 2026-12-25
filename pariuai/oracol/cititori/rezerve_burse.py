"""Câte monede stau în portofelele burselor pe Ethereum, din jumătate în jumătate de oră: ce se duce la bursă e, de obicei, de vânzare. Un nod public fără cheie (PublicNode), numai întrebări despre starea de acum;
multe întrebări „ce sold are” încap într-una singură (contractul public Multicall3). O dată pe zi se întreabă toate perechile monedă × portofel (vreo 40 de cereri mici); în rest numai cele cu sold care contează (una–trei cereri).
Portofelele și contractele: `rezerve_burse.json`. La prima citire a zilei fiecare contract își spune singur numele și zecimalele; ce nu se potrivește nu se mai citește."""
from __future__ import annotations

import json
from pathlib import Path

from ..unelte import bani, nr, procent
from . import Citit, ev

NOD = "https://ethereum-rpc.publicnode.com"
MULTI = "0xca11bde05977b3631167028862be2a173976ca11"
CATE, ZI = 700, 86400
MIN_PCT, MIN_USD = 4.0, 750_000                               # din rezervă, respectiv în bani, într-o oră: de aici e eveniment


def _w(x) -> str:
    return f"{x:064x}"


def _a(s: str) -> str:
    return s.lower().replace("0x", "").rjust(64, "0")


def intreaba(L: list) -> str:
    """[(contract, date hex fără 0x)] -> datele cererii aggregate3 (fiecare are voie să dea greș singură)"""
    C = [_a(c) + _w(1) + _w(96) + _w(len(d) // 2) + d.ljust((len(d) + 63) // 64 * 64, "0") for c, d in L]
    cap, o = "", 32 * len(C)
    for x in C:
        cap, o = cap + _w(o), o + len(x) // 2
    return "0x82ad56cb" + _w(32) + _w(len(C)) + cap + "".join(C)


def raspunsuri(h: str) -> list:
    """rezultatul aggregate3 -> [octeți sau None]"""
    b = bytes.fromhex(h[2:] if h.startswith("0x") else h)
    n = lambda i: int.from_bytes(b[i:i + 32], "big")
    z = n(0)
    k, out = n(z), []
    for i in range(k):
        p = z + 32 + n(z + 32 + 32 * i)
        d = p + n(p + 32)
        m = n(d)
        out.append(b[d + 32:d + 32 + m] if n(p) and m else None)
    return out


def text(b) -> str:
    """symbol(): text (cu lungime) sau 32 de octeți, ca la contractele vechi"""
    if not b:
        return ""
    if len(b) >= 96 and int.from_bytes(b[:32], "big") == 32:
        b = b[64:64 + int.from_bytes(b[32:64], "big")]
    return b.rstrip(b"\0").decode("utf-8", "replace").strip()


class Cititor(Citit):
    id, nume, fel = "rezerve_burse", "Rezervele burselor (Ethereum)", "blockchain"
    ritm_s = 1800
    gazde = {"ethereum-rpc.publicnode.com": 1.0}
    serii = {"rezerve_burse": 1800}                          # bucăți, pe monedă, în portofelele cunoscute ale burselor

    def __init__(self):
        super().__init__()
        d = json.loads((Path(__file__).with_suffix(".json")).read_text(encoding="utf-8"))
        self.jet, self.alt = {m: (a.lower(), int(z)) for m, (a, z) in d["jetoane"].items()}, d.get("alt_nume", {})
        self.port = [(b, p.lower()) for b, L in d["portofele"].items() for p in L]
        self.bune, self.vechi, self.rau = None, [], []
        self.etapa, self.L, self.V, self.P, self.plin = None, [], [], [], False      # tura: întâi (o dată pe zi) numele, apoi soldurile; o cerere pe felie

    def _cere(self, net, L):
        r = net.json(NOD, corp={"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [{"to": MULTI, "data": intreaba(L)}, "latest"]}, timp=20)
        if "result" not in r:
            raise ValueError("nodul: " + str(r.get("error"))[:150])
        x = raspunsuri(r["result"])
        if len(x) != len(L):
            raise ValueError("răspuns trunchiat")
        return x

    def _solduri(self):
        self.P = [(m, p) for m in self.bune for _b, p in self.port] if self.plin or not self.tine.get("perechi") else [(m, p) for m, L in self.tine["perechi"].items() if m in self.bune for p in L]
        self.etapa, self.L, self.V = "solduri", [(self.jet[m][0], "70a08231" + _a(p)) for m, p in self.P], []

    def citeste(self, net, acum):
        try:
            return self._felie(net, acum)
        except Exception:
            self.etapa = None                                # tura următoare o ia de la capăt
            raise

    def _felie(self, net, acum):
        zi = int(acum) // ZI
        if self.etapa is None:
            self.plin = self.bune is None or self.tine.get("zi") != zi
            if self.plin:
                self.etapa, self.L, self.V = "nume", [(a, "95d89b41") for a, _z in self.jet.values()] + [(a, "313ce567") for a, _z in self.jet.values()], []      # symbol(), decimals()
            else:
                self._solduri()
        self.V += self._cere(net, self.L[len(self.V):len(self.V) + CATE])
        if len(self.V) < len(self.L):
            self.continua = 3
            return [], []
        if self.etapa == "nume":
            k, N = len(self.jet), self.V
            zec = {m: int.from_bytes(b[:32], "big") if b else None for m, b in zip(self.jet, N[k:])}
            rau = [m for m, b in zip(self.jet, N) if text(b).upper().lstrip("$") not in {m, *self.alt.get(m, [])} or zec[m] is None or zec[m] > 36]
            self.jet = {m: (a, z if m in rau else zec[m]) for m, (a, z) in self.jet.items()}      # zecimalele spuse de contract, nu cele din listă
            self.bune, self.rau, self.continua = [m for m in self.jet if m not in rau], rau, 3
            self._solduri()
            return [], []
        S, pe, plin, self.etapa = {}, {}, self.plin, None
        for (m, p), b in zip(self.P, self.V):
            v = int.from_bytes(b[:32], "big") / 10 ** self.jet[m][1] if b else 0.0
            S[m] = S.get(m, 0.0) + v
            if v:
                pe.setdefault(m, []).append((v, p))
        if plin:                                             # de mâine înainte: numai portofelele care țin cel puțin a mia parte
            self.tine["perechi"] = {m: [p for v, p in L if v >= .001 * S[m]] for m, L in pe.items()}
            self.tine["zi"] = zi
            S = {m: sum(v for v, p in pe.get(m, []) if v >= .001 * S[m]) for m in S}
        E, preturi = [], self.comun.get("preturi") or {}
        vechi = next((x for x in reversed(self.vechi) if 3000 <= acum - x[0] <= 7800), None)
        if vechi and not plin and not vechi[2]:              # nu se compară liste de portofele diferite
            for m, v in S.items():
                a, pr = vechi[1].get(m), nr(preturi.get(m))
                if not a or not pr or m in ("USDT", "USDC"):
                    continue
                pct, usd = 100 * (v / a - 1), (v - a) * pr
                if abs(pct) >= MIN_PCT and abs(usd) >= MIN_USD:
                    ce = "au intrat pe burse" if usd > 0 else "au ieșit de pe burse"
                    E.append(ev("blockchain", f"{m}: {bani(abs(usd))} {ce} într-o oră ({procent(pct)} din rezerva lor de pe Ethereum)", [m], None, min(5, 2 + abs(pct) / 10), acum, f"{m}|{int(acum) // 7200}|{usd > 0}",
                                pe_scurt="monede duse la bursă" if usd > 0 else "monede scoase de pe burse", usd=round(usd), pct=round(pct, 2), presupus=-1 if usd > 0 else 1))
        self.vechi = [x for x in self.vechi if acum - x[0] < 8000] + [(acum, S, plin)]
        self.text = f"{len(S)} monede în {len(self.port)} de portofele" + (f"; numele nu se potrivește la {', '.join(self.rau[:6])}" if self.rau else "")
        return E, [("rezerve_burse", m, None, v) for m, v in S.items()]
