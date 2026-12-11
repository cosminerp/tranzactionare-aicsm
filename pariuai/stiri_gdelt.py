"""Știri: căutarea GDELT DOC 2.0 după numele monedelor (culoarul Știri, rularea 15, 10.12.2026).

De ce: fluxurile RSS dau ultimele ~40 de titluri ale fiecărei publicații, deci scriu aproape numai despre BTC/ETH/SOL/XRP.
Pe memoria de la 10.12, 07:23 (4.331 de titluri văzute din 8.12): 0 titluri cu „Bittensor” (TAO, 959 mil. USD volum în
24 h pe Kraken), „Bitcoin Cash”, „IoTeX”, „Moonriver”, „Celestia”, „Filecoin”, „LayerZero”, „Raydium”; din cele 97 de
piețe cu volum ≥ 100k USD, 27 n-au avut nicio știre în 24 h. În U6 („Ce a mișcat piața”), 39,4% din mișcările > 2σ
n-aveau nicio știre (IOTX +136%, MOVR ×5, APE ×4). Nu e o problemă de legare: fluxurile nu scriu despre ele.

GDELT DOC 2.0 (api.gdeltproject.org, gratuit, fără cheie, făcut pentru citire automată; aplicația îl folosea deja pentru
arhiva de 90 de zile) caută în presa mondială după cuvinte. Aici: câte o cerere la ~2 minute, pe rând, pentru câte un
grup de nume de monede (`(bittensor OR "quant network" OR ...) sourcelang:english`, ultimele 2 ore, cele mai noi
75 de articole). Un grup revine la ~30 de minute.

Reguli:
- numai numele care nu sunt cuvinte obișnuite („avalanche”, „centrifuge”, „wormhole”, „yearn”, „ripple” ar umple cele
  75 de rezultate cu altceva); cuvintele de 4 litere și cele cu punct nu se trimit (risc de cerere respinsă);
- BTC/ETH/SOL/XRP și stablecoin-urile nu se caută (fluxurile le acoperă din plin), nici acțiunile/mărfurile/valutele;
- articolele publicațiilor pe care le citim deja direct (CoinDesk, Cointelegraph…) se sar: altfel aceeași știre
  ar intra de două ori (ora GDELT e rotunjită la 15 minute, deci alt id);
- titlurile GDELT au spații în jurul semnelor („( NASDAQ : CVLT )”, „$1 . 44”, „U . S .”): se curăță înainte de
  legare, altfel regula „(NASDAQ: X) = bursa de listare” nu se aplică și „Nasdaq” se leagă greșit de QQQX;
- ora articolului = `seendate` (când l-a văzut GDELT, niciodată în viitor); first_seen = ora citirii (NewsBrain);
  prima citire a fiecărui grup după pornire intră ca arhivă (ora + 15 min), ca la toate sursele;
- legarea de piețe e aceeași ca la RSS (numai din titlu, cu excluderile din stiri_alias).
"""
import json
import re
import time
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlencode, urlsplit

NUME_SURSA = "GDELT"
URL = "https://api.gdeltproject.org/api/v2/doc/doc"
PAS_S = 110.0  # cel mult o cerere la ~2 minute (colectarea e la 120 s; GDELT cere pauză între interogări)
TERMENI_PE_GRUP = 8
FEREASTRA = "2h"
MAX_REZ = 75
# (conectare, citire) în secunde. Pe calculator, la 10.12 între 08:03 și 08:13, toate cele 6 cereri au căzut după 6–7 s
# (ReadTimeout „read timeout=5”, deci încă la conectarea TLS, cu limita fluxurilor RSS (5, 10)); arhiva GDELT mergea
# cu 30 s. Cititorul nu așteaptă: bucla principală merge mai departe după 12 s, iar răspunsul se preia la colectarea
# următoare; o cerere durează cel mult 65 s, sub cele 120 s dintre colectări.
TIMEOUT = (20, 45)

# Acoperite din plin de fluxurile directe: ar umple cele 75 de rezultate ale grupului.
FARA_CAUTARE = {"BTC", "ETH", "SOL", "XRP", "USDT", "USDC"}
# Nu sunt monede: acțiuni fără „X”, indici, mărfuri, valute (au Yahoo sau alt drum).
NE_CRYPTO = {"AMD", "SNDK", "MU", "INTC", "MRVL", "PLTR", "NBIS", "EWY", "EWZ", "SKHY", "SAMSUNG", "SOXL", "SOXS",
             "SPYX", "QQQX", "US100", "GLDX", "XAU", "XAG", "XCU", "BRENTOIL", "WTIOIL", "NATGAS", "EUR", "GBP", "CHF",
             "XAUT", "PAXG"}
# Nume care sunt și cuvinte obișnuite sau alte lucruri în presa generală.
AMBIGUE = {"avalanche", "centrifuge", "wormhole", "yearn", "ripple", "ether", "socios", "virtuals", "cronos",
           "polygon", "matic", "tether", "vitalik", "saylor", "kaito", "elrond"}

# Publicații citite deja direct (stiri_surse.SURSE, Yahoo): articolele lor vin pe drumul direct, mai repede.
DOMENII_CITITE = {"coindesk.com", "cointelegraph.com", "decrypt.co", "theblock.co", "cryptoslate.com",
                  "bitcoinmagazine.com", "newsbtc.com", "cryptopotato.com", "bitcoinist.com", "cryptobriefing.com",
                  "beincrypto.com", "cnbc.com", "marketwatch.com", "investing.com", "kraken.com", "blog.kraken.com",
                  "crypto.news", "coingape.com", "coinpedia.org", "zycrypto.com", "coinjournal.net",
                  "cryptodaily.co.uk", "crypto-news-flash.com", "finance.yahoo.com", "yahoo.com"}


def termeni(baze) -> dict:
    """baza -> numele căutate în GDELT (din stiri_alias.ALIAS, doar cele fără ambiguitate)."""
    from .stiri_alias import ALIAS, e_xstock
    out = {}
    for b in sorted({str(x).upper() for x in baze}):
        if b in FARA_CAUTARE or b in NE_CRYPTO or e_xstock(b):
            continue
        t = [a for a in ALIAS.get(b, []) if a[:1] not in "=~" and a not in AMBIGUE and "." not in a
             and re.fullmatch(r"[a-z0-9 ]+", a) and (" " in a or len(a) >= 5)]
        if t:
            out[b] = t
    return out


def _termen(a: str) -> str:
    return f'"{a}"' if " " in a else a


def interogare(nume) -> str:
    nume = list(nume)
    corp = _termen(nume[0]) if len(nume) == 1 else "(" + " OR ".join(_termen(a) for a in nume) + ")"
    return corp + " sourcelang:english"


def grupuri(baze, pe_grup: int = TERMENI_PE_GRUP) -> list:
    """[(baze din grup, interogare)]; o bază nu se împarte între grupuri."""
    out, gb, gt = [], [], []
    for b, t in termeni(baze).items():
        if gt and len(gt) + len(t) > pe_grup:
            out.append((tuple(gb), interogare(gt)))
            gb, gt = [], []
        gb.append(b)
        gt.extend(t)
    if gt:
        out.append((tuple(gb), interogare(gt)))
    return out


def url_grup(q: str) -> str:
    return URL + "?" + urlencode({"query": q, "mode": "ArtList", "format": "json", "maxrecords": MAX_REZ,
                                  "timespan": FEREASTRA, "sort": "DateDesc"})


def cheie(url: str) -> str:
    """Cheia sursei în `surse_stiri`: câte una pe grup (starea și prima citire se țin pe grup)."""
    q = parse_qs(urlsplit(url).query).get("query", [""])[0].replace(" sourcelang:english", "")
    return f"{NUME_SURSA} {q[:200]}" if q.startswith("(") else f"{NUME_SURSA} ({q[:200]})"


class Rotatie:
    """Câte un grup la fiecare apel, cel mult o dată la PAS_S secunde și niciodată două cereri GDELT deodată."""

    def __init__(self, pas_s: float = PAS_S):
        self.pas_s = pas_s
        self.i = 0
        self.ultima = 0.0
        self._baze = None
        self.grupuri = []
        self._chei = []
        # (rularea 25) cheie -> ultima încercare (s) a instanțelor de dinainte, din `surse_stiri` (o pune NewsBrain)
        self.inainte = {}
        self._pornit = False

    def _pozitia_de_start(self) -> int:
        """(rularea 25) Poziția rotației la prima cerere după pornire: grupul căutat cel mai demult de instanțele de
        dinainte (niciodată = primul), ca rotația să continue după o repornire (până acum pornea de la primul grup: pe
        10.12, 3 din 20 de grupuri GDELT nu fuseseră căutate niciodată, iar fereastra căutării e de 2 h). Fără istoric,
        poziția rămâne `i`."""
        n = len(self.grupuri)
        best, best_u = self.i % n, None
        for d in range(n):
            j = (self.i + d) % n
            u = self.inainte.get(self._chei[j])
            u = float("-inf") if u is None else float(u)
            if best_u is None or u < best_u:
                best, best_u = j, u
        return best

    def surse(self, baze, ocupat: bool = False, now: float = None) -> list:
        now = time.time() if now is None else now
        b = frozenset(str(x).upper() for x in baze)
        if b != self._baze:
            self._baze, self.grupuri = b, grupuri(b)
            self._chei = [cheie(url_grup(g[1])) for g in self.grupuri]
        if not self.grupuri or ocupat or now - self.ultima < self.pas_s:
            return []
        if len(self._chei) != len(self.grupuri):
            self._chei = [cheie(url_grup(g[1])) for g in self.grupuri]
        if not self._pornit:  # (rularea 25) prima cerere după pornire: continuă rotația de dinainte
            self._pornit = True
            if self.inainte:
                self.i = self._pozitia_de_start()
        g = self.grupuri[self.i % len(self.grupuri)]
        self.i += 1
        self.ultima = now
        return [(NUME_SURSA, url_grup(g[1]), 0, None)]


def curata_titlu(t) -> str:
    """Spațiile puse de GDELT în jurul semnelor: „( NASDAQ : CVLT )” -> „(NASDAQ: CVLT)”, „$1 . 44” -> „$1.44”."""
    t = re.sub(r"\s+", " ", str(t or "")).strip()
    t = re.sub(r"(\d) ([.,]) (?=\d)", r"\1\2", t)
    t = re.sub(r"(?<![A-Za-z])([A-Z]) \.", r"\1.", t)
    t = re.sub(r"(?<![A-Za-z])([A-Z])\. (?=[A-Z]\.)", r"\1.", t)
    t = re.sub(r"\( ", "(", t)
    t = re.sub(r" \)", ")", t)
    t = re.sub(r" ([:,;!?%])", r"\1", t)
    t = re.sub(r" ([’']) ?s\b", r"\1s", t)
    t = re.sub(r" \.(?= |$)", ".", t)
    return re.sub(r"\s+", " ", t).strip()


def _ora(s) -> int:
    try:
        return int(datetime.strptime(str(s), "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).timestamp() * 1000)
    except Exception:
        return 0


def _domeniu(d) -> str:
    d = str(d or "").strip().lower()
    return d[4:] if d.startswith("www.") else d


def parseaza_gdelt(continut, now_ms: int = None) -> list:
    """Răspunsul JSON al GDELT -> știri. Un răspuns care nu e JSON (ex. mesajul de pauză între cereri) ridică
    ValueError, ca eroarea să apară în `surse_stiri`."""
    now_ms = int(now_ms or time.time() * 1000)
    text = continut.decode("utf-8", "replace") if isinstance(continut, (bytes, bytearray)) else str(continut or "")
    text = text.strip()
    if not text:
        return []
    if not text.startswith("{"):
        raise ValueError("GDELT: " + re.sub(r"\s+", " ", text)[:150])
    js = json.loads(text, strict=False)
    items = []
    for a in (js.get("articles") or [])[:MAX_REZ]:
        dom = _domeniu(a.get("domain"))
        if dom in DOMENII_CITITE or any(dom.endswith("." + d) for d in DOMENII_CITITE):
            continue
        titlu = curata_titlu(a.get("title"))
        if not titlu:
            continue
        ts = _ora(a.get("seendate")) or now_ms
        items.append({"title": titlu, "source": f"{NUME_SURSA} {dom}"[:80], "url": a.get("url", ""),
                      "ts": min(ts, now_ms), "summary": "", "sentiment": None})
    return items
