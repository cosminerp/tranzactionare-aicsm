"""Banii intrați și ieșiți din fondurile americane Bitcoin și Ethereum (Farside Investors), pe zile de bursă; o cerere pe oră. O zi intră abia când aproape toate fondurile au raportat; o corectură e o cifră nouă."""
from __future__ import annotations

import re
import time
from datetime import datetime, timezone
from html.parser import HTMLParser

from ..unelte import bani, data_ro
from . import Citit, ev

PAGINI = (("BTC", "Bitcoin", "https://farside.co.uk/btc/"), ("ETH", "Ethereum", "https://farside.co.uk/eth/"))


class _Tabel(HTMLParser):
    """Rândurile tuturor tabelelor, ca liste de texte."""
    def __init__(self):
        super().__init__()
        self.randuri, self._r, self._c = [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self._r = []
        elif tag in ("td", "th") and self._r is not None:
            self._c = []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._c is not None:
            self._r.append(re.sub(r"\s+", " ", "".join(self._c)).strip())
            self._c = None
        elif tag == "tr" and self._r is not None:
            self.randuri.append(self._r)
            self._r = None

    def handle_data(self, data):
        if self._c is not None:
            self._c.append(data)


def cifra_etf(x):
    """„(119.6)” → −119,6; „1,373.8” → 1373,8; „-” sau gol → None (încă neraportat)"""
    x = x.replace(",", "").replace("\xa0", "").strip()
    m = re.fullmatch(r"\((\d+(?:\.\d+)?)\)|(-?\d+(?:\.\d+)?)", x)
    return None if not m else -float(m.group(1)) if m.group(1) else float(m.group(2))


def citeste_tabel(html: str) -> list:
    """[(ziua, secunde epoch la închiderea bursei americane, milioane USD)], numai zilele raportate"""
    p = _Tabel()
    p.feed(html)
    o = {}
    for r in p.randuri:
        m = re.fullmatch(r"(\d{1,2}) ([A-Z][a-z]{2}) (20\d\d)", r[0]) if len(r) > 3 else None
        if not m:
            continue
        L, tot = [cifra_etf(x) for x in r[1:-1]], cifra_etf(r[-1])
        if tot is None or not L or L[0] is None or sum(x is None for x in L) > max(1, len(L) // 4):      # primul fond e cel mai mare; fără el ziua nu e gata
            continue
        z = datetime(int(m.group(3)), time.strptime(m.group(2), "%b").tm_mon, int(m.group(1)), 21, tzinfo=timezone.utc)
        o[z.strftime("%Y-%m-%d")] = (z.timestamp(), tot)
    return [(k, *o[k]) for k in sorted(o)]


class Cititor(Citit):
    id, nume, fel = "fonduri_etf", "Fondurile americane (ETF)", "bani noi"
    ritm_s = 3600
    gazde = {"farside.co.uk": 10.0}
    serii = {"etf_flux": 1}

    def __init__(self):
        super().__init__()
        self.pagina, self.spus = 0, {}                       # o pagină pe citire: gazda cere răgaz între ele, iar ceilalți cititori nu au de ce să aștepte

    def citeste(self, net, acum):
        (p, nume, url), E, C = PAGINI[self.pagina], [], []
        try:
            Z = citeste_tabel(net.ia(url).decode("utf-8", "replace"))
        except Exception:
            self.pagina = 0
            raise
        if not Z:
            self.pagina = 0
            raise ValueError(f"tabelul {nume} nu se mai poate citi")
        self.pagina = (self.pagina + 1) % len(PAGINI)
        self.continua = 12 if self.pagina else None
        stiu = dict(self.tine.get(p) or {})
        for i, (zi, t, v) in enumerate(Z[-5:], max(0, len(Z) - 5)):
            if stiu.get(zi) == v:
                continue
            corectura = zi in stiu
            stiu[zi] = v
            if zi == Z[-1][0]:                               # seria merge numai înainte: o corectură la o zi mai veche se spune ca eveniment
                C.append(("etf_flux", p, t, v * 1e6))
            sir = 1
            while i - sir >= 0 and (Z[i - sir][2] > 0) == (v > 0) and Z[i - sir][2]:
                sir += 1
            if acum - t < 5 * 86400:
                E.append(ev("fonduri", f"Fondurile {nume}: {'+' if v > 0 else ''}{bani(v * 1e6)} pe {data_ro(t)}" + (f", a {sir}-a zi la rând {'pe plus' if v > 0 else 'pe minus'}" if sir > 1 and v else "")
                            + (" (cifră corectată)" if corectura else ""), [p], 1 if v > 0 else -1 if v < 0 else 0, 4 if abs(v) >= 500 else 3 if abs(v) >= 200 else 2 if abs(v) >= 50 else 1, t, f"{p}|{zi}|{v}",
                            pe_scurt=f"fonduri {'pe plus' if v > 0 else 'pe minus'}", milioane=v, zi=zi, zile_la_rand=sir))
        self.tine[p] = {k: stiu[k] for k in sorted(stiu)[-15:]}
        self.spus[p] = f"{nume}, {data_ro(Z[-1][1])}: {'+' if Z[-1][2] > 0 else ''}{bani(Z[-1][2] * 1e6)}"
        self.text = "; ".join(self.spus.values())
        return E, C
