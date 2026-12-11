"""Știri: căutarea Bing News (flux RSS) după numele monedelor fără acoperire în fluxuri (culoarul Știri, rularea 17,
10.12.2026).

De ce: GDELT DOC 2.0 (rularea 15) nu a adus nicio știre pe calculatorul lui Cosmin. După reparația limitei de timp
(rularea 16), toate cererile GDELT de la 08:55 la 09:23 au primit HTTP 429 („limit requests to one every 5 seconds”),
deși cerem o dată la 2 minute. Nu e frecvența noastră: din octombrie–noiembrie 2026, căutarea GDELT răspunde 429
aproape tuturor (măsurători publice: 0 din 3 cereri la 150 s distanță, 27.07; 4 din 4 refuzate la 30 s, 13.11; „broken
search” la 28.10). Pe memoria de la 10.12, 09:23, 27 din cele 85 de piețe cu volum ≥ 100k USD n-au nicio știre în
24 h (TAO 991 mil. USD, QNT, BCH, LTC, INJ, DOT, ALGO, FET, TIA…).

Bing News dă rezultatele unei căutări ca flux RSS (`format=rss`, ordonate după dată cu `qft=sortbydate="1"`),
gratuit, fără cheie; robots.txt al bing.com nu oprește /news (verificat 10.12). Pe 5 căutări de câte 4 nume
(10.12, ~07:40 UTC), după filtrele de mai jos, au rămas știri noi legate de TRUMP, ALGO, FET, TIA, INJ, piețe fără
nicio știre în 24 h în aplicație.

Reguli:
- aceleași nume ca la GDELT (`stiri_gdelt.termeni`: fără BTC/ETH/SOL/XRP, acțiuni, mărfuri, valute, cuvinte
  obișnuite); câte cel mult 6 nume pe căutare, câte o căutare la ~2 minute, pe rând; niciodată două deodată;
- Bing caută și în textul articolului, deci întoarce și titluri fără legătură („Trump promotes…”, casinouri):
  intră numai titlurile care conțin un nume sau tickerul (cu majuscule) al unei monede din grupul căutat;
- paginile de cotație („Litecoin Price (LTC)”, „United States dollar - Injective (USD - INJ)”, „DOT Price”) nu
  sunt știri: se sar;
- articolele publicațiilor citite deja direct (CoinDesk, Cointelegraph…) se sar, ca să nu intre de două ori;
- adresa reală a articolului se ia din parametrul `url=` al legăturii Bing; sursa știrii = „Bing <domeniu>”;
- ora = pubDate (niciodată în viitor); first_seen = ora citirii (NewsBrain). Articolele mai vechi de 12 h nu intră:
  Bing le poate arăta abia acum, iar o știre de acum trei zile nu e o știre nouă. Prima citire a fiecărui grup
  după pornire intră ca arhivă (+15 min), ca la toate sursele;
- un răspuns care nu e RSS (ex. o pagină de verificare) ridică ValueError, ca eroarea să apară în `surse_stiri`.

(Rularea 18) Bing caută în toată presa, nu doar în cea crypto, deci numele care sunt și cuvinte, locuri, animale
sau oameni aduc titluri fără legătură: „Car crashes into Aptos music store” (orașul Aptos, California), „'Celestia
2026' University Week”, câinele Shiba Inu, hipopotamul Moo Deng, gardul „chainlink”, iedera (Hedera). În fluxurile
crypto aceste nume sunt mereu monedele, de aceea `stiri_alias` le leagă fără condiții. Pentru Bing, un titlu care
numește o monedă DOAR printr-un nume din `NUME_OMONIME` intră numai dacă titlul are și context crypto
(`stiri_alias.are_context_crypto`: crypto, coin, token, price, blockchain…) sau tickerul cu majuscule. Pe 84 de
titluri Bing reale din 11 grupuri (10.12; 53 după cotații și publicațiile citite direct): intră 28 → 24; scoase 3
legături greșite (Aptos ×2, Celestia) și 1 corectă („Aptos Tests Post-Quantum Signatures…”); restul neschimbat.

(Rularea 19) Ora din `pubDate` e ora Pacificului (SUA), deși scrie „GMT”. Măsurat pe 10 perechi în care adresa
articolului are ora reală în UTC (Yahoo „…-173000987.html” = 17:30:00, FXStreet „…-202612100749” = 07:49, The Defiant
văzut de un agregator la 06:38:19 UTC): 9 din 10 sunt exact cu 8 h înainte în decembrie (PST) și cu 7 h în septembrie
(PDT); a 10-a are ora Bing mai târzie. Și pe calculatorul lui Cosmin: „Cardano’s Intersect Discloses Member Portal
Breach” a venit cu 22:37 „GMT”, publicat la 06:37 UTC. Efectele erorii: (1) prima citire a unui grup (arhivă, ora +
15 min) făcea știrea disponibilă cu ~7 h 45 min ÎNAINTE de publicare (informație din viitor: 2 din 2 știri Bing pe
calculator, 10.12); (2) filtrul de 12 h tăia de fapt tot ce era mai vechi de 4 h (pe 5 fluxuri reale cu 59 de
titluri: intrau 0, cu ora corectă intră 4). Acum ora se citește ca oră a Pacificului (ora de vară SUA: a doua
duminică din martie, 02:00 – prima duminică din noiembrie, 02:00) și se trece în UTC; dacă iese în viitor, rămâne
„acum”. Dacă Bing ar da vreodată ora reală, eroarea merge doar spre „mai târziu” (fără informații din viitor).
"""
import calendar
import re
import time
from urllib.parse import parse_qs, urlencode, urlsplit

NUME_SURSA = "Bing"
URL = "https://www.bing.com/news/search"
PAS_S = 110.0  # cel mult o cerere la ~2 minute (colectarea e la 120 s)
TERMENI_PE_GRUP = 6
MAX_VARSTA_H = 12
MAX_ITEMI = 40

# Pagini de cotație, nu știri: „Bittensor Price (TAO - USD)”, „Litecoin Price (LTC)”, „DOT Price”,
# „Avalanche Price (AVAX INR)”, „United States dollar - Injective (USD - INJ)”, „Euro - Bitcoin Cash (EUR - BCH)”.
COTATIE_RE = re.compile(r"^.{1,40}? Price(?: \([A-Z0-9]{2,10}(?:\s*-?\s*[A-Z]{3})?\))?\s*$"
                        r"|^.{1,40} - .{1,40} \([A-Z0-9]{2,10} - [A-Z0-9]{2,10}\)\s*$")
# (rularea 21) Alte pagini de cotație găsite în căutările pe o singură monedă (10.12): „Litecoin Price (LTC) in US
# Dollars and Euros”, „Litecoin to USD price Chart”, „Lido Staked Ether Price (stETH)”.
COTATIE2_RE = re.compile(r"^.{1,40}? Price \([A-Za-z0-9]{2,10}\)(?: in US Dollars(?: and Euros)?)?\s*$"
                         r"|^.{1,40}? to (?:USD|EUR|USDT|BTC) price chart\s*$", re.I)


def _duminica(an: int, luna: int, a_cata: int) -> int:
    """Ziua lunii pentru a `a_cata` duminică din luna dată."""
    zi1 = calendar.weekday(an, luna, 1)  # luni = 0 … duminică = 6
    return 1 + (6 - zi1) % 7 + 7 * (a_cata - 1)


def decalaj_pacific_h(st) -> int:
    """Câte ore are ora Pacificului (SUA) în urma UTC la ora locală `st` (struct_time sau tuplu): 7 vara, 8 iarna.
    Ora de vară în SUA: din a doua duminică din martie, 02:00, până în prima duminică din noiembrie, 02:00."""
    an, luna, zi, ora = int(st[0]), int(st[1]), int(st[2]), int(st[3])
    if 3 < luna < 11:
        return 7
    if luna == 3:
        z = _duminica(an, 3, 2)
        return 7 if (zi, ora) >= (z, 2) else 8
    if luna == 11:
        z = _duminica(an, 11, 1)
        return 7 if (zi, ora) < (z, 2) else 8
    return 8


def ora_bing_ms(st) -> int:
    """(rularea 19) pubDate Bing („… GMT”, de fapt ora Pacificului) -> ms UTC."""
    return int((calendar.timegm(tuple(st)[:6] + (0, 0, 0)) + decalaj_pacific_h(st) * 3600) * 1000)


def _nume_re(a: str) -> str:
    p = r"\s+".join(re.escape(x) for x in a.split())
    return rf"(?i:(?<![A-Za-z0-9]){p}(?![A-Za-z0-9]))"


def _ticker_re(b: str) -> str:
    return rf"(?<![A-Za-z0-9])\$?{re.escape(b)}(?![A-Za-z0-9])"


# (rularea 18) Nume care în presa generală sunt și altceva (loc, animal, persoană, cuvânt obișnuit): cer context.
NUME_OMONIME = {"aptos", "celestia", "alien worlds", "chill guy", "hedera", "internet computer", "chainlink", "monad",
                "moo deng", "moodeng", "moonriver", "pendle", "shiba inu", "floki", "neiro", "conflux",
                "official trump", "superchain", "world liberty"}


class FiltruGrup:
    """Titlul intră numai dacă numește o monedă din grup: tickerul cu majuscule sau un nume (orice majuscule).
    Un nume din NUME_OMONIME singur ajunge numai cu context crypto în titlu (rularea 18)."""

    def __init__(self, baze, nume):
        sigure = [_nume_re(a) for a in nume if a.lower() not in NUME_OMONIME]
        sigure += [_ticker_re(b) for b in baze if len(b) >= 3 and b.isalnum()]
        omonime = [_nume_re(a) for a in nume if a.lower() in NUME_OMONIME]
        self.sigur = re.compile("|".join(sigure)) if sigure else None
        self.omonim = re.compile("|".join(omonime)) if omonime else None

    def search(self, titlu: str):
        titlu = titlu or ""
        m = self.sigur.search(titlu) if self.sigur is not None else None
        if m:
            return m
        m = self.omonim.search(titlu) if self.omonim is not None else None
        if m:
            from .stiri_alias import are_context_crypto
            return m if are_context_crypto(titlu) else None
        return None


def filtru_grup(baze, nume):
    return FiltruGrup(baze, nume)


def interogare(nume) -> str:
    return " OR ".join(f'"{a}"' if " " in a else a for a in nume)


def grupuri(baze, pe_grup: int = TERMENI_PE_GRUP) -> list:
    """[(baze din grup, interogare, filtru)]; o monedă nu se împarte între grupuri."""
    from .stiri_gdelt import termeni
    out, gb, gt = [], [], []
    for b, t in termeni(baze).items():
        if gt and len(gt) + len(t) > pe_grup:
            out.append((tuple(gb), interogare(gt), filtru_grup(gb, gt)))
            gb, gt = [], []
        gb.append(b)
        gt.extend(t)
    if gt:
        out.append((tuple(gb), interogare(gt), filtru_grup(gb, gt)))
    return out


def url_grup(q: str) -> str:
    return URL + "?" + urlencode({"q": q, "qft": 'sortbydate="1"', "format": "rss"})


def cheie(url: str) -> str:
    """Cheia sursei în `surse_stiri`: câte una pe grup."""
    q = parse_qs(urlsplit(url).query).get("q", [""])[0]
    return f"{NUME_SURSA} ({q[:200]})"


def grup_moneda(b: str):
    """(rularea 21) Căutarea pe O SINGURĂ monedă: (baze, interogare, filtru), sau None dacă moneda n-are nume
    căutabile (PEPE, POL, DASH… sunt și cuvinte obișnuite)."""
    from .stiri_gdelt import termeni
    t = termeni({b}).get(str(b).upper())
    if not t:
        return None
    b = str(b).upper()
    return ((b,), interogare(t), filtru_grup((b,), t))


# (rularea 27, 10.12.2026) Căutarea pe o singură monedă și pentru monedele ale căror nume sunt cuvinte obișnuite.
# Pe memoria de la 10.12, 19:24: 27 din cele 92 de piețe cu volum ≥ 100k USD n-aveau nicio știre în 24 h, iar 9 dintre
# ele nu puteau fi căutate deloc (`grup_moneda` = None): PEPE 3,4 mil. USD (cea mai mare piață fără știre), RIVER 2,0,
# PORTAL 0,67, POL 0,59, DASH 0,45, MUBARAK 0,30, LDO 0,23, JTO 0,13, JUP 0,11, adică 7,9 din cele 17,2 mil. USD fără
# știre (46%). În toată memoria (8–10.12, 6.625 de titluri distincte) au împreună 6 titluri legate (PEPE 2, POL 3,
# JUP 1); în ultimele 48 h, niciun titlu citit (fluxuri directe și Bing) nu numea PEPE.
# Aici interogarea pune lângă nume un cuvânt crypto („pepe coin”, „POL token”, „Lido DAO”), iar filtrul lasă să intre
# numai titlurile care numesc moneda cum o leagă și `news.tag_symbols` (tickerul cu majuscule sau aliasul din
# stiri_alias.ALIAS) ȘI au context crypto (`stiri_alias.are_context_crypto`), fără omonimele știute (DoorDash are
# simbolul DASH la bursă). „$TICKER” e sigur. Se folosește numai la căutarea pe o singură monedă din lista piețelor cu
# volum fără știre (Rotatie._urmatoarea_lipsa): rotația grupurilor și GDELT rămân neschimbate, iar ritmul e același.
CALIFICATE = {
    # baza: (interogarea Bing, nume în orice majuscule (cer context), nume cu majusculele exacte (cer context),
    #        excluderi, nume fără echivoc (nu cer context))
    "PEPE": ('"pepe coin" OR "pepe memecoin" OR "pepe price" OR "PEPE token"', ("pepe",), (), None, ()),
    "RIVER": ('"RIVER token" OR "RIVER price" OR "River crypto"', (), (), None, ()),
    "PORTAL": ('"PORTAL token" OR "PORTAL price" OR "Portal crypto"', (), (), None, ()),
    "POL": ('"Polygon POL" OR "POL token" OR "POL price" OR "Polygon Labs"', ("polygon", "matic"), (), None,
            (r"(?i:polygon\s+(?:labs|network|pos|zkevm|foundation|agglayer))",)),
    "DASH": ('"Dash crypto" OR "Dash coin" OR "DASH price" OR "Dash network"', (), (), r"(?i:doordash)", ()),
    "MUBARAK": ('"Mubarak memecoin" OR "Mubarak coin" OR "MUBARAK token" OR "MUBARAK price"', (), (), None, ()),
    "LDO": ('"Lido DAO" OR "Lido Finance" OR "LDO token" OR "LDO price"', ("lido",), (), None,
            (r"(?i:lido\s+(?:dao|finance))",)),
    "JTO": ('"Jito Labs" OR "Jito Network" OR "JTO token" OR "JTO price" OR "Jito Solana"', ("jito",), (), None,
            (r"(?i:jito\s+(?:labs|network|foundation))",)),
    "JUP": ('"Jupiter Exchange" OR "Jupiter DEX" OR "JUP token" OR "JUP price" OR "Jupiter Solana"', (), ("Jupiter",),
            None, (r"Jupiter\s+(?i:exchange|dex|aggregator|perps|lend|vaults?)",)),
}


class FiltruCalificat:
    """(rularea 27) Titlul intră dacă numește moneda așa cum o leagă `news.tag_symbols`: „$TICKER”, oricând;
    tickerul cu majuscule exacte, oricând, dacă nu e pe lista tickerelor care cer context (stiri_alias.
    TICKER_CU_CONTEXT: RIVER, PORTAL, DASH), altfel cu context crypto; un nume din `nume` (orice majuscule) sau din
    `nume_cs` (majusculele lui) numai cu context crypto; un nume fără echivoc din `sigure` („Polygon Labs”, „Lido DAO”,
    „Jupiter Exchange”), oricând. O excludere (ex. „DoorDash”) îl oprește."""

    def __init__(self, baza, nume=(), nume_cs=(), exclus=None, sigure=()):
        from .stiri_alias import TICKER_CU_CONTEXT
        b = str(baza).upper()
        self.ticker = re.compile(_ticker_re(b))
        self.ticker_sigur = b not in TICKER_CU_CONTEXT
        alts = [_nume_re(a) for a in nume] + [rf"(?<![A-Za-z0-9]){re.escape(a)}(?![A-Za-z0-9])" for a in nume_cs]
        self.nume = re.compile("|".join(alts)) if alts else None
        self.cashtag = re.compile(rf"(?<![A-Za-z0-9])\${re.escape(b)}(?![A-Za-z0-9])")
        self.exclus = re.compile(exclus) if exclus else None
        self.sigur = re.compile("|".join(rf"(?<![A-Za-z0-9]){p}(?![A-Za-z0-9])" for p in sigure)) if sigure else None

    def search(self, titlu: str):
        titlu = titlu or ""
        if self.exclus is not None and self.exclus.search(titlu):
            return None
        m = self.cashtag.search(titlu)
        if m is None and self.sigur is not None:
            m = self.sigur.search(titlu)
        if m:
            return m
        m = self.ticker.search(titlu)
        if m and self.ticker_sigur:
            return m
        if m is None and self.nume is not None:
            m = self.nume.search(titlu)
        if m is None:
            return None
        from .stiri_alias import are_context_crypto
        return m if are_context_crypto(titlu) else None


def grup_calificat(b: str):
    """(rularea 27) Căutarea pe o singură monedă cu numele calificat (CALIFICATE): (baze, interogare, filtru) sau
    None. Pentru monedele pe care `grup_moneda` nu le poate căuta (numele lor sunt cuvinte obișnuite)."""
    b = str(b).upper()
    c = CALIFICATE.get(b)
    if c is None:
        return None
    q, nume, nume_cs, exclus, sigure = c
    return ((b,), q, FiltruCalificat(b, nume, nume_cs, exclus, sigure))


class Rotatie:
    """Câte o căutare la fiecare apel, cel mult o dată la PAS_S secunde și niciodată două cereri Bing deodată.

    (rularea 21) Un flux Bing are doar ~12 articole (`count=50` nu schimbă nimic: 14 în loc de 12, verificat 10.12),
    deci într-un grup de 6 nume cele populare (dogecoin) le acoperă pe celelalte: din 18 grupuri citite pe calculator
    după repornirea de la 13:04, 13 au dat 0 titluri. Pe 10.12, 45 din cele 89 de piețe cu volum ≥ 100k USD n-aveau
    nicio știre în 24 h (ZEC 40 mil. USD, NEAR, TAO…), deși căutarea pe un singur nume găsește articole din ultimele
    12 h (bittensor: „Bittensor (TAO) Price Prediction…”, „near protocol”, litecoin: 2). Așa că, dacă știrile primesc
    lista `lipsa` (piețele cu volum fără știre în 24 h, după volum), apelurile alternează: o căutare pe o singură
    monedă din `lipsa` (cel mult o dată la REVENIRE_LIPSA_S pe aceeași monedă), apoi un grup obișnuit. Ritmul total
    rămâne același (o cerere la ~2 minute)."""

    REVENIRE_LIPSA_S = 3600.0

    def __init__(self, pas_s: float = PAS_S):
        self.pas_s = pas_s
        self.i = 0
        self.ultima = 0.0
        self._baze = None
        self.grupuri = []
        self._chei = []
        self.pas = 0
        self.ultima_moneda = {}  # baza -> ora ultimei căutări pe ea singură
        # (rularea 25) cheie -> ultima încercare (s) a instanțelor de dinainte, din `surse_stiri` (o pune NewsBrain)
        self.inainte = {}
        self._pornit = False

    def _urmatoarea_lipsa(self, lipsa, now: float):
        """Moneda din `lipsa` căutată cel mai demult (niciodată = prima), la egalitate cea cu volumul mai mare.
        (rularea 25) „Cel mai demult” ține cont și de căutările de dinainte de repornire."""
        cand = []
        for k, b in enumerate(lipsa or ()):
            b = str(b).upper()
            if b not in self._baze:
                continue
            g = grup_moneda(b) or grup_calificat(b)  # (rularea 27) și monedele cu nume obișnuite: PEPE, POL…
            if g is None:
                continue
            u = self.ultima_moneda.get(b, -1e18)
            u2 = self.inainte.get(cheie(url_grup(g[1])))
            if u2 is not None:
                u = max(u, float(u2))
            if now - u >= self.REVENIRE_LIPSA_S:
                cand.append((u, k, b, g))
        for _, _, b, g in sorted(cand, key=lambda c: c[:3]):
            return b, g
        return None

    def _pozitia_de_start(self) -> int:
        """(rularea 25) Poziția rotației la prima cerere după pornire: grupul căutat cel mai demult de instanțele de
        dinainte (niciodată = primul), pornind de la `i`. Aplicația repornește la fiecare actualizare (41 de porniri în
        24 h, mediana 22 min între ele), iar rotația pornea de fiecare dată de la primul grup: pe 10.12, 9 din cele 27
        de grupuri Bing (TAO, TIA, TRUMP, UNI, WIF, WLD, XMR, ZEC, ZRO…) nu fuseseră căutate niciodată de la
        introducerea Bing, iar alte 6 de 5 h. De aici înainte rotația merge pe rând, ca până acum; fără istoric
        (prima pornire, teste), poziția rămâne `i`."""
        n = len(self.grupuri)
        best, best_u = self.i % n, None
        for d in range(n):
            j = (self.i + d) % n
            u = self.inainte.get(self._chei[j])
            u = float("-inf") if u is None else float(u)
            if best_u is None or u < best_u:
                best, best_u = j, u
        return best

    def surse(self, baze, ocupat: bool = False, now: float = None, lipsa=None) -> list:
        now = time.time() if now is None else now
        b = frozenset(str(x).upper() for x in baze)
        if b != self._baze:
            self._baze, self.grupuri = b, grupuri(b)
            self._chei = [cheie(url_grup(g[1])) for g in self.grupuri]
        if not self.grupuri or ocupat or now - self.ultima < self.pas_s:
            return []
        if len(self._chei) != len(self.grupuri):  # grupuri puse din afară (teste)
            self._chei = [cheie(url_grup(g[1])) for g in self.grupuri]
        self.pas += 1
        if self.pas % 2 == 1:
            x = self._urmatoarea_lipsa(lipsa, now)
            if x is not None:
                self.ultima_moneda[x[0]] = now
                self.ultima = now
                return [(NUME_SURSA, url_grup(x[1][1]), 0, x[1][2])]
        if not self._pornit:  # (rularea 25) prima cerere de grup după pornire: continuă rotația de dinainte
            self._pornit = True
            if self.inainte:
                self.i = self._pozitia_de_start()
        g = self.grupuri[self.i % len(self.grupuri)]
        self.i += 1
        self.ultima = now
        return [(NUME_SURSA, url_grup(g[1]), 0, g[2])]


def adresa_reala(link: str) -> str:
    """Legătura Bing (…/news/apiclick.aspx?…&url=https%3a%2f%2f…) -> adresa articolului."""
    try:
        u = parse_qs(urlsplit(link).query).get("url", [""])[0]
        return u or link
    except Exception:
        return link


def _domeniu(u: str) -> str:
    try:
        d = urlsplit(u).netloc.lower().split("@")[-1].split(":")[0]
    except Exception:
        return ""
    return d[4:] if d.startswith("www.") else d


def parseaza_bing(continut, filtru=None, now_ms: int = None) -> list:
    import feedparser
    from .stiri_gdelt import DOMENII_CITITE
    now_ms = int(now_ms or time.time() * 1000)
    text = continut.decode("utf-8", "replace") if isinstance(continut, (bytes, bytearray)) else str(continut or "")
    if not text.strip():
        return []
    if "<rss" not in text[:2000].lower():
        raise ValueError("Bing: nu e RSS: " + re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text))[:150])
    feed = feedparser.parse(continut if isinstance(continut, (bytes, bytearray)) else text.encode("utf-8"))
    prag = now_ms - MAX_VARSTA_H * 3_600_000
    items = []
    for e in feed.entries[:MAX_ITEMI]:
        titlu = re.sub(r"\s+", " ", e.get("title") or "").strip()
        if not titlu or COTATIE_RE.match(titlu) or COTATIE2_RE.match(titlu):
            continue
        if filtru is not None and not filtru.search(titlu):
            continue
        st = e.get("published_parsed") or e.get("updated_parsed")
        ts = min(ora_bing_ms(st), now_ms) if st else now_ms  # (rularea 19) ora Pacificului -> UTC
        if ts < prag:
            continue
        url = adresa_reala(e.get("link", ""))
        dom = _domeniu(url)
        if dom in DOMENII_CITITE or any(dom.endswith("." + d) for d in DOMENII_CITITE):
            continue
        items.append({"title": titlu, "source": f"{NUME_SURSA} {dom or 'bing.com'}"[:80], "url": url, "ts": ts,
                      "summary": "", "sentiment": None})
    return items
