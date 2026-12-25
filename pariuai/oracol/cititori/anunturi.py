"""Anunțurile oficiale ale burselor mari: listări, scoateri, supraveghere, depuneri oprite. Câte un cititor de fiecare bursă, ca una care cade să nu le oprească pe celelalte; o cerere mică la 15–30 s.
Adresele, citirea și împărțirea pe feluri sunt ale echipei ANUNȚURI (sonda și `_clasificare_anunturi.py`, singura clasificare din aplicație). Sensul (+1 la listări, −1 la scoateri și
supraveghere) e presupunerea scrisă în protocolul lor, încă nejudecată pe TEST: verdictul lor o poate schimba. Titlul original rămâne în `date`."""
from __future__ import annotations

import html
import json
import re

from ..unelte import curata, din_iso, moneda
from . import Asteapta, Citit, ev
from ._clasificare_anunturi import SENS, clasifica

VECHI_S = 7200
SPUS = {"spot_krw": "{b} listează {m}, cu won coreean", "spot_alt": "{b} listează {m}, fără won", "spot": "{b} listează {m}", "perp": "{b} pornește contractul perpetuu pe {m}",
        "lansare": "{b}: program de lansare, apoi listare, pentru {m}", "alpha": "{b} Alpha primește {m}", "scoate": "{b} scoate de la tranzacționare {m}", "scoate_perp": "{b} scoate contractul pe {m}", "suprav": "{b} pune la supraveghere {m}",
        "suprav_prel": "{b} prelungește supravegherea pentru {m}", "perechi": "{b} schimbă perechile de la {m}, moneda rămâne", "amanare": "{b} schimbă ora listării pentru {m}",
        "tradfi": "{b}: contract pe acțiuni, indici sau mărfuri, {m}", "suprav_gata": "{b} ridică supravegherea pentru {m}", "suspenda": "{b}: depuneri și retrageri oprite sau reluate la {m}", "retea": "{b}: schimbare de rețea sau de monedă la {m}",
        "arde": "{b}: ardere sau răscumpărare, {m}", "altul": "{b}: anunț despre {m}"}
SCURT = {"spot_krw": "o listare la {b}", "spot_alt": "o listare la {b}", "spot": "o listare la {b}", "lansare": "o listare la {b}", "perp": "un contract nou la {b}", "scoate": "o scoatere de la {b}", "scoate_perp": "un contract scos la {b}",
         "suprav": "supraveghere la {b}"}
TARIE = {"spot_krw": 5, "spot_alt": 3, "spot": 3, "lansare": 4, "perp": 2.5, "alpha": 2.5, "scoate": 3.5, "scoate_perp": 3, "suprav": 3, "suprav_prel": 1.5, "suprav_gata": 2, "suspenda": 1.5, "retea": 2, "arde": 1.5,
         "perechi": 1, "amanare": 1, "tradfi": 1, "altul": .5}
MARI = {("binance", "spot"): 5, ("binance", "scoate"): 5, ("binance", "perp"): 3.5, ("binance", "scoate_perp"): 4, ("upbit", "scoate"): 5, ("bithumb", "spot_krw"): 4, ("bithumb", "scoate"): 4, ("coinbase", "spot"): 4,
        ("coinbase", "scoate"): 4, ("kucoin", "spot"): 2, ("kucoin", "scoate"): 2.5}


def _gaseste(d, cond, o=None):
    o = [] if o is None else o
    if isinstance(d, dict):
        if cond(d):
            o.append(d)
        for v in d.values():
            _gaseste(v, cond, o)
    elif isinstance(d, list):
        for v in d:
            _gaseste(v, cond, o)
    return o


def _ora(x, fus=0):
    """Ora spusă de bursă; fără fus în text = ora locului (Coreea: +9)."""
    t = din_iso(x)
    return t - fus * 3600 if t and fus and isinstance(x, str) and not re.search(r"\d(Z|[+-]\d\d:?\d\d)$|^\d+$", x.strip()) else t


class Bursa(Citit):
    fel, usor, ritm_s = "anunțuri", True, 15
    bursa, cai, antete, limita_s = "", (), None, 86400

    def __init__(self):
        super().__init__()
        self.vazute, self.rand, self.ultim, self.asteptat = set(), 0, None, 0

    def lista(self, b: bytes) -> list:
        """[(id, ora publicării, titlul, adresa pentru om, și categoria dată de bursă, unde clasificarea o folosește)]"""
        return []

    def citeste(self, net, acum):
        K = self.comun.get("contracte")
        if K is None and self.asteptat < 12:                 # la prima pornire: ce are contract pe Kraken se află în primele secunde
            self.asteptat += 1
            raise Asteapta(5, "aștept lista contractelor Kraken")
        cale, E = self.cai[self.rand % len(self.cai)], []
        self.rand += 1
        L = self.lista(net.ia(f"https://{next(iter(self.gazde))}{cale}", antete=self.antete))
        if not L:
            raise ValueError("răspuns fără anunțuri")
        for i, t, titlu, adresa, *tip in L:
            if i in self.vazute:
                continue
            self.vazute.add(i)
            t = min(t, acum) if t else None
            if t and acum - t > self.limita_s:
                continue
            e = self._eveniment(i, t, curata(titlu, 300), adresa, K, *tip)
            if e:
                if t and acum - t > VECHI_S:                 # aflat târziu (prima pornire, sursă revenită): se știe, dar nu mai e o noutate de urmat
                    e["tarie"] = min(e["tarie"], 2.0)
                E.append(e)
                if t and (self.ultim is None or t >= self.ultim[0]):
                    self.ultim = (t, e["titlu"])
        if len(self.vazute) > 5000:
            self.vazute = {x[0] for x in L}
        self.text = self.ultim[1] if self.ultim else "niciun anunț despre o monedă în ultima zi"
        return E, []

    def _fel(self, titlu, t, tip):
        """(felul, {moneda: cum a fost recunoscută})"""
        return clasifica({"s": self.bursa, "titlu": titlu, "tip": tip, "t": t and int(t * 1000)})

    def _eveniment(self, i, t, titlu, adresa, K, tip=""):
        f, M = self._fel(titlu, t, tip)
        piete = list(dict.fromkeys(moneda(x) for x in M))
        pe_kraken = piete if K is None else [p for p in piete if p in K]
        if not piete or (f == "altul" and not pe_kraken):
            return None
        bursa, nume = self._cine(titlu)
        tar = MARI.get((bursa, f), TARIE[f]) * (1 if pe_kraken else .5)      # ce nu are contract pe Kraken ne interesează pe jumătate
        m = ", ".join(piete[:6]) + (f" și încă {len(piete) - 6}" if len(piete) > 6 else "")
        return ev("anunț", SPUS[f].format(b=nume, m=m), piete[:30], SENS.get(f), tar, t, f"{self.bursa}|{i}", pe_scurt=SCURT[f].format(b=nume) if f in SCURT else None, ce=f, bursa=bursa, pe_kraken=pe_kraken[:30],
                  titlu_original=titlu, adresa=adresa)

    def _cine(self, titlu):
        return self.bursa, NUME[self.bursa]


NUME = {"binance": "Binance", "upbit": "Upbit", "bithumb": "Bithumb", "okx": "OKX", "bybit": "Bybit", "kucoin": "KuCoin", "coinbase": "Coinbase", "robinhood": "Robinhood"}


class Binance(Bursa):
    id, nume, bursa = "anunturi_binance", "Anunțuri Binance", "binance"
    gazde, antete = {"www.binance.com": 5.0}, {"clienttype": "web", "lang": "en"}
    _A = "/bapi/apex/v1/public/apex/cms/article/list/query?type=1&pageNo=1&pageSize=10&catalogId="
    cai = (_A + "48", _A + "161", _A + "48", _A + "49")      # listări, scoateri, listări, noutăți

    def lista(self, b):
        return [(str(r.get("code") or r.get("id")), _ora(r["releaseDate"]), r["title"], f"https://www.binance.com/en/support/announcement/{r.get('code') or ''}") for r in _gaseste(json.loads(b), lambda x: "title" in x and "releaseDate" in x)]


class Upbit(Bursa):
    id, nume, bursa = "anunturi_upbit", "Anunțuri Upbit (Coreea)", "upbit"
    gazde, cai = {"api-manager.upbit.com": 12.0}, ("/api/v1/announcements?os=web&page=1&per_page=20&category=all",)

    def lista(self, b):
        return [(str(r["id"]), _ora(r.get("first_listed_at") or r.get("listed_at"), 9), r["title"], f"https://upbit.com/service_center/notice?id={r['id']}", r.get("category") or "")
                for r in _gaseste(json.loads(b), lambda x: "title" in x and "id" in x and "listed_at" in x)]


class Bithumb(Bursa):
    id, nume, bursa = "anunturi_bithumb", "Anunțuri Bithumb (Coreea)", "bithumb"
    gazde, cai = {"api.bithumb.com": 5.0, "feed-api.bithumb.com": 5.0}, ("/v1/notices?page=1&count=20",)
    ORE = ("published_at", "publicationDateTime", "publishedAt")

    def lista(self, b):
        return [(str(r.get("id") or r.get("pc_url") or r["title"]), _ora(next(r[k] for k in self.ORE if r.get(k)), 9), r["title"], r.get("pc_url") or "")
                for r in _gaseste(json.loads(b), lambda x: "title" in x and any(x.get(k) for k in self.ORE))]


class Okx(Bursa):
    id, nume, bursa, ritm_s = "anunturi_okx", "Anunțuri OKX", "okx", 20
    gazde, cai = {"www.okx.com": 5.0}, ("/api/v5/support/announcements?annType=announcements-new-listings", "/api/v5/support/announcements?annType=announcements-delistings")

    def lista(self, b):
        return [(r.get("url") or r["title"], _ora(r["pTime"]), r["title"], r.get("url") or "") for r in _gaseste(json.loads(b), lambda x: "title" in x and "pTime" in x)]


class Bybit(Bursa):
    id, nume, bursa, ritm_s = "anunturi_bybit", "Anunțuri Bybit", "bybit", 20
    gazde, cai = {"api.bybit.com": 5.0}, ("/v5/announcements/index?locale=en-US&type=new_crypto&page=1&limit=10", "/v5/announcements/index?locale=en-US&type=delistings&page=1&limit=10")

    def lista(self, b):
        return [(r["url"], _ora(r.get("publishTime") or r.get("dateTimestamp")), r["title"], r["url"]) for r in _gaseste(json.loads(b), lambda x: "title" in x and "url" in x and ("dateTimestamp" in x or "publishTime" in x))]


class KuCoin(Bursa):
    id, nume, bursa, ritm_s = "anunturi_kucoin", "Anunțuri KuCoin", "kucoin", 30
    _A = "/api/v3/announcements?currentPage=1&pageSize=20&lang=en_US&annType="
    gazde, cai = {"api.kucoin.com": 5.0}, (_A + "new-listings", _A + "delistings")

    def lista(self, b):
        return [(str(r["annId"]), _ora(r.get("cTime")), r["annTitle"], r.get("annUrl") or "") for r in _gaseste(json.loads(b), lambda x: "annTitle" in x)]


class Coinbase(Bursa):
    id, nume, bursa, ritm_s = "anunturi_coinbase", "Pagina de stare Coinbase", "coinbase", 20
    gazde, cai = {"status.exchange.coinbase.com": 5.0}, ("/api/v2/incidents.json",)

    def lista(self, b):
        return [(str(r["id"]), _ora(r.get("created_at")), r["name"], r.get("shortlink") or "") for r in _gaseste(json.loads(b), lambda x: "name" in x and "incident_updates" in x)]


class Canal(Bursa):
    """Un canal public de știri rapide despre listări (pagina lui publică, fără cont): de aici se află întâi ce pun pe listă Coinbase și Robinhood."""
    id, nume, bursa, ritm_s = "anunturi_bwenews", "Canalul BWEnews", "bwenews", 30
    gazde, cai = {"t.me": 2.0}, ("/s/BWEnews",)
    oprit = "condițiile Telegram interzic strângerea automată a mesajelor, mai ales pentru modele AI (telegram.org/tos/content-licensing)"
    BURSE = (("upbit", r"upbit|업비트"), ("bithumb", r"bithumb|빗썸"), ("coinbase", r"coinbase"), ("robinhood", r"robinhood"), ("binance", r"binance"), ("okx", r"\bokx\b"), ("bybit", r"bybit"), ("kucoin", r"kucoin"))

    def lista(self, b):
        o = []
        for bl in b.decode("utf-8", "replace").split("tgme_widget_message_wrap")[1:]:
            m, d = re.search(r'data-post="([^"]+)"', bl), re.search(r'<time[^>]*datetime="([^"]+)"', bl)
            x = re.search(r'class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', bl, re.S)
            if m and x:
                o.append((m.group(1), _ora(d.group(1)) if d else None, html.unescape(re.sub(r"<[^>]+>", " ", re.split(r"<br\s*/?>\s*<br", x.group(1))[0]))[:300].strip(), "https://t.me/" + m.group(1)))
        return o

    def _cine(self, titlu):
        b = next((b for b, x in self.BURSE if re.search(x, titlu, re.I)), None)
        return b or "bwenews", NUME.get(b, "Canalul BWEnews")

    def _fel(self, titlu, t, tip):                           # canalul scrie altfel decât bursele: la Coinbase și Robinhood vorbele lui; majusculele simple („UPBIT LISTING”) sunt cuvinte, nu monede
        b = self._cine(titlu)[0]
        f, M = clasifica({"s": b, "titlu": titlu, "tip": tip, "t": t and int(t * 1000)})
        if b in ("coinbase", "robinhood"):
            f = "scoate" if re.search(r"delist|suspend|disable", titlu, re.I) else "spot" if re.search(r"list|add support|will add|roadmap|launch|now available|going live", titlu, re.I) else "altul"
        return f, {k: v for k, v in M.items() if v != "maj"}

    def _eveniment(self, i, t, titlu, adresa, K, tip=""):
        return super()._eveniment(i, t, titlu, adresa, K, tip) if self._cine(titlu)[0] != "bwenews" else None      # restul canalului sunt știri obișnuite: le are aplicația


CITITORI = [Binance, Upbit, Bithumb, Okx, Bybit, KuCoin, Coinbase, Canal]
