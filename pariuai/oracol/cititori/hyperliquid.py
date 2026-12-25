"""Hyperliquid, starea tuturor contractelor, o cerere pe minut (greutate 20 din 1.200 pe minut): poziții deschise, finanțare, primă, volum. Bursa e pe blockchain, deci tot ce arată e public.
Adresa: hyperliquid.gitbook.io, info endpoint, `metaAndAssetCtxs` (întrebare POST cu JSON, fără cont)."""
from __future__ import annotations

from ..masuri import Miscari, finantare
from ..unelte import bani, cate, moneda, nr
from . import Citit, ev


class Cititor(Citit):
    id, nume, fel = "hyperliquid", "Hyperliquid, toate contractele", "piață"
    ritm_s = 60
    gazde = {"api.hyperliquid.xyz": 1.0}
    serii = {"hl_pozitii": 300, "hl_finantare": 300, "hl_prima": 300, "hl_volum24": 300}

    def __init__(self):
        super().__init__()
        self.m = Miscari("pe Hyperliquid", volum_min=300_000, pozitii_min=500_000)

    def citeste(self, net, acum):
        meta, ctx = net.json("https://api.hyperliquid.xyz/info", corp={"type": "metaAndAssetCtxs"})
        if len(meta["universe"]) != len(ctx):
            raise ValueError("listele nu au aceeași lungime")
        E, C, P, tot = [], [], {}, 0.0
        cu = self.comun.get("contracte") or set()
        for u, x in zip(meta["universe"], ctx):
            v = nr(x.get("markPx"))
            if u.get("isDelisted") or not v:
                continue
            p, poz, vol, fin, prima = moneda(u["name"]), nr(x.get("openInterest")), nr(x.get("dayNtlVlm")), nr(x.get("funding")), nr(x.get("premium"))
            P[p] = (v, vol, poz)
            tot += (poz or 0) * v
            C += [("hl_pozitii", p, None, None if poz is None else poz * v), ("hl_finantare", p, None, fin), ("hl_prima", p, None, prima), ("hl_volum24", p, None, vol)]
            if fin is not None and (vol or 0) >= 200_000:
                e = finantare(p, fin, "pe Hyperliquid", acum)
                E += [e] if e else []
        E = self.m.vezi(acum, P, lambda p: p not in cu) + E  # prețul îl spune Kraken, dacă are contractul
        stiu = self.tine.get("contracte")
        for p in sorted(set(P) - set(stiu)) if stiu else ():
            E.append(ev("contract", f"Hyperliquid a pornit un contract nou: {p}", [p], None, 3, acum, f"nou|{p}|{int(acum) // 86400}", pe_scurt="un contract nou pe Hyperliquid"))
        self.tine["contracte"] = sorted(set(P) | set(stiu or ()))
        self.text = f"{cate(len(P), 'contract', 'contracte')}, poziții deschise de {bani(tot)}"
        return E, C
