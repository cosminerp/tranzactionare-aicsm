"""Mutările uriașe de pe blockchain, din canalul public Telegram al Whale Alert (pagina web t.me/s/whale_alert_io, o cerere pe minut): monede duse la bursă sau scoase din ea, dolari digitali emiși sau arși.
Ora mesajului e la secundă; de la bloc până la mesaj trec de obicei câteva minute (măsurat în s_atentia/livrare/README.md). Portofelele fără nume rămân „portofel necunoscut”: nu căutăm al cui e."""
from __future__ import annotations

import html
import re
from collections import deque

from ..unelte import bani, cifra, din_iso, moneda, nr
from . import Citit, ev

ADRESA = "https://t.me/s/whale_alert_io"
STABILE = {"USDT", "USDC", "DAI", "TUSD", "FDUSD", "BUSD", "USDP", "PYUSD", "USD1", "USDE", "USDS", "RLUSD", "USDG", "USDD", "FRAX", "GUSD"}
BURSE = ("binance", "coinbase", "kraken", "okx", "okex", "bybit", "bitfinex", "kucoin", "huobi", "htx", "gate.io", "gate", "crypto.com", "gemini", "bithumb", "upbit", "bitstamp", "mexc", "bitget", "deribit", "ftx", "bitmex", "poloniex",
         "bittrex", "robinhood", "bitflyer", "coincheck", "coinone", "korbit", "bitvavo", "bitso", "btc markets", "hitbtc", "bingx", "bitbank", "whitebit", "backpack")
CUSTODIE = ("institutional", "prime", "custody")              # „Coinbase Institutional”: păstrare pentru fonduri, nu depozit de vânzare
RE = re.compile(r"([\d,]+(?:\.\d+)?)\s*#\s?([A-Za-z0-9.]+)\s*\(([\d,]+)\s*USD\)\s*(.+)", re.S)


def _text(s: str) -> str:
    return re.sub(r"[ \t]+", " ", html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", " | ", s)))).strip()


def pagina(b: bytes) -> list:
    """Pagina web a unui canal public -> [(numărul mesajului, ora în secunde, textul)], de la vechi la nou."""
    L = []
    for bl in b.decode("utf-8", "replace").split("tgme_widget_message_wrap")[1:]:
        m, d = re.search(r'data-post="[^"/]+/(\d+)"', bl), re.findall(r'<time[^>]*datetime="([^"]+)"', bl)
        x = re.search(r'class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', bl, re.S)
        if m and d:
            L.append((int(m.group(1)), din_iso(d[-1]), _text(x.group(1))[:700] if x else ""))
    return sorted(L)


def _cine(s: str) -> tuple:
    """(numele, felul): bursă, custodie, trezorerie, necunoscut sau altul"""
    n = re.sub(r"[#|!.]+$", "", s.strip().lstrip("#")).strip()
    j = n.lower()
    if "unknown" in j:
        return "portofel necunoscut", "necunoscut"
    if "treasury" in j or "minter" in j or "escrow" in j:
        return n, "trezorerie"
    if any(c in j for c in CUSTODIE):
        return n, "custodie"
    return n, "bursă" if any(j == b or j.startswith(b + " ") for b in BURSE) else "altul"


def citeste_mesaj(x: str) -> dict | None:
    """„🚨 1,284 #BTC (99,000,000 USD) transferred from unknown wallet to #Binance | | Details” -> {fel, moneda, cate, usd, de_la, la, sens}. sens: −1 = marfă dusă la bursă, +1 = scoasă; la dolari digitali invers."""
    if "stolen" in x.lower() or "dormant" in x.lower():
        return None
    m = RE.search(x)
    if not m:
        return None
    cate, mon, usd, rest = float(m.group(1).replace(",", "")), moneda(m.group(2)), float(m.group(3).replace(",", "")), re.split(r"\s\|", m.group(4))[0].strip()
    o = {"moneda": mon, "cate": cate, "usd": usd, "sens": 0, "de_la": None, "la": None}
    st = mon in STABILE
    r = rest.lower()
    if r.startswith("minted"):
        return {**o, "fel": "emisă", "la": rest.split(" at ", 1)[-1].lstrip("#"), "sens": 1 if st else 0}
    if r.startswith(("burned", "burnt")):
        return {**o, "fel": "arsă", "de_la": rest.split(" at ", 1)[-1].lstrip("#"), "sens": -1 if st else 0}
    if r.startswith(("locked", "unlocked")):
        return {**o, "fel": "blocată" if r.startswith("locked") else "deblocată"}
    t = re.match(r"transferred from (.+?) to (.+)$", rest, re.I | re.S)
    if not t:
        return None
    (a, fa), (b, fb) = _cine(t.group(1)), _cine(t.group(2))
    fel = "spre bursă" if fb == "bursă" and fa in ("necunoscut", "altul", "trezorerie") else "din bursă" if fa == "bursă" and fb in ("necunoscut", "altul", "trezorerie") else "între burse" if fa == fb == "bursă" else "alta"
    s = {"spre bursă": -1, "din bursă": 1}.get(fel, 0)
    return {**o, "fel": fel, "de_la": a, "la": b, "sens": -s if st else s}


class Cititor(Citit):
    id, nume, fel = "balene", "Mutări uriașe (Whale Alert)", "blockchain"
    ritm_s, usor = 60, True
    oprit = "condițiile Telegram interzic strângerea automată a mesajelor, mai ales pentru modele AI (telegram.org/tos/content-licensing)"
    gazde = {"t.me": 2.0}
    serii = {"balene_net_24h": 600}                          # milioane USD duse pe burse minus scoase, în ultimele 24 de ore, pe monedă

    def __init__(self):
        super().__init__()
        self.zi = deque()

    def citeste(self, net, acum):
        L = pagina(net.ia(ADRESA))
        if not L:
            raise ValueError("pagina canalului nu are niciun mesaj")
        u, E = self.tine.get("ultimul"), []
        for i, t, x in L:
            if t is None or (u is not None and i <= u) or acum - t > 7200:      # la pornire: numai ce e din ultimele două ore
                continue
            d = citeste_mesaj(x)
            if d is None:
                continue
            m, st, ce = d["moneda"], d["moneda"] in STABILE, f"{cifra(d['cate'])} {d['moneda']} ({bani(d['usd'])})"
            if d["fel"] in ("spre bursă", "din bursă", "între burse", "alta"):
                titlu = f"{ce}: din {d['de_la']} în {d['la']}"
            else:
                titlu = f"{ce}: {d['fel']}" + (f" la {d['la'] or d['de_la']}" if d["la"] or d["de_la"] else "")
            tar = (1 if not d["sens"] else 2) + (d["usd"] >= 1e8) + (d["usd"] >= 5e8) + (d["usd"] >= 1e9)
            E.append(ev("blockchain", titlu, ["BTC", "ETH"] if st else [m], None, tar, t, i, pe_scurt="o mutare mare " + d["fel"] if d["sens"] else "o mutare mare pe blockchain",
                        moneda=m, cate=d["cate"], usd=d["usd"], fel_mutare=d["fel"], de_la=d["de_la"], la=d["la"], presupus=d["sens"]))
            if d["sens"] and d["fel"] in ("spre bursă", "din bursă"):
                self.zi.append((t, m, (1 if d["fel"] == "spre bursă" else -1) * d["usd"]))
        self.tine["ultimul"] = max(u or 0, L[-1][0])
        while self.zi and acum - self.zi[0][0] > 86400:
            self.zi.popleft()
        S = {}
        for _t, m, v in self.zi:
            S[m] = S.get(m, 0) + v / 1e6
        for m in self.tine.get("monede", []):
            S.setdefault(m, 0.0)
        self.tine["monede"] = sorted(m for m, v in S.items() if v)
        if E:
            self.text = E[-1]["titlu"]
        return E, [("balene_net_24h", m, None, v) for m, v in S.items() if nr(v) is not None]
