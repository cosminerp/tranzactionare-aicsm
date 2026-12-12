"""Știri: sursele (fluxuri RSS/Atom gratuite) și citirea lor în paralel, cu limită de timp.

Culoarul Știri, 8.12.2026 (rularea 02). De ce:
- 2 din cele 8 surse vechi nu mai aduceau nimic: CoinDesk `/arc/outboundfeeds/rss/` răspunde cu eroare, iar
  Yahoo `news/rssindex` dă 404 din 6.10.2026 (servea o copie din septembrie). În 36 h: 0 știri de la ambele.
- Știrile despre altcoins veneau aproape numai din Cointelegraph/Decrypt/The Block: în 24 h, 23 din 178 de piețe aveau
  vreo știre. Pe ultimele titluri ale surselor noi (verificate pe 8.12), legarea actuală atinge 31 de piețe, dintre care
  15 noi (XRP, HYPE, DOGE, ALGO, ATOM, DOT, FET, APE, JUP, NEAR, POL, SPCXX…).
- Citirea era secvențială, cu `feedparser.parse(url)` fără limită de timp, în bucla principală (aceeași care ia
  decizia barei): un flux care nu răspunde bloca bucla. Acum fiecare sursă are fir propriu (daemon), cerere cu limită
  de timp, iar bucla așteaptă cel mult TERMEN_S; ce ajunge mai târziu se preia la ciclul următor.

Fiecare sursă: ora publicării (din flux, niciodată în viitor) e separată de ora primei observări (first_seen),
scrisă de NewsBrain la intrare. Starea fiecărei surse (cereri, reușite, eroare, ultima publicare) se ține în
`surse_stiri`, ca măsurătoarea să vadă ce funcționează pe calculatorul lui Cosmin.

Rularea 04 (8.12.2026): 7 fluxuri cu altcoins (crypto.news, CoinGape, Coinpedia, ZyCrypto, CoinJournal, CryptoDaily,
Crypto News Flash). În 24 h, 136 din 178 de piețe nu aveau nicio știre (ADA, AVAX, BNB, SUI, XLM, SHIB, PEPE…): sursele
vechi aproape nu scriu despre ele. Pe titlurile citite pe 8.12 din cele 7 fluxuri, piețele cu știre în 24 h: 45 -> 55
(61 cu titlurile din partea rezumată a fluxurilor lungi). Plus: prima citire reușită a unei surse după pornire
(`prima_citire`) intră ca arhivă (ora = publicare + 15 min), nu ca știre proaspătă: o sursă nouă sau lentă, care nu a
răspuns în primele TERMEN_S secunde de la pornire, ar fi adus știri de acum câteva zile cu ora de acum (și ar fi pornit
calea rapidă pentru știri importante).
"""
import calendar
import re
import threading
import time

import requests

UA = "Mozilla/5.0 PariuAI"  # același antet ca până acum (sursele vechi îl acceptă)
TIMEOUT = (5, 10)  # secunde: conectare, citire
TERMEN_S = 12.0  # cât așteaptă bucla principală, cel mult, la un ciclu de citire
MAX_ITEMI = 40

# Kraken Blog: doar anunțurile de piață (listări, delistări, contracte noi), nu concursurile și promoțiile.
LISTARI_RE = re.compile(r"available for trading|\blist(s|ed|ing)?\b|delist|\bperps?\b|perpetual|futures|margin trading",
                        re.I)

# nume (rămâne în coloana `source` a știrii), url, interval minim între citiri (s), filtru pe titlu (sau None).
# Verificate pe 8.12.2026 (fluxul răspunde, titluri din 7–8.12): CoinDesk prin FeedBurner (CoinDesk recomandă
# această adresă; /arc/outboundfeeds/rss/ dă eroare), CryptoSlate, Bitcoin Magazine, NewsBTC, CryptoPotato,
# Bitcoinist, Crypto Briefing, BeInCrypto, Kraken Blog, Kraken Status. Respinse: The Defiant (robots.txt
# interzice citirea automată), Yahoo `rssindex` (404), SEC EDGAR (cere User-Agent cu e-mail de contact; nu e încă).
SURSE = [
    ("CoinDesk", "https://feeds.feedburner.com/CoinDesk", 120, None),
    ("Cointelegraph", "https://cointelegraph.com/rss", 120, None),
    ("Decrypt", "https://decrypt.co/feed", 120, None),
    ("The Block", "https://www.theblock.co/rss.xml", 120, None),
    ("CryptoSlate", "https://cryptoslate.com/feed/", 120, None),
    ("Bitcoin Magazine", "https://bitcoinmagazine.com/feed", 120, None),
    ("NewsBTC", "https://www.newsbtc.com/feed/", 120, None),
    ("CryptoPotato", "https://cryptopotato.com/feed/", 120, None),
    ("Bitcoinist", "https://bitcoinist.com/feed/", 120, None),
    ("Crypto Briefing", "https://cryptobriefing.com/feed/", 120, None),
    ("BeInCrypto", "https://beincrypto.com/feed/", 120, None),
    ("CNBC Markets", "https://www.cnbc.com/id/100003114/device/rss/rss.html", 120, None),
    ("MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_topstories", 120, None),
    ("Investing.com", "https://www.investing.com/rss/news.rss", 120, None),
    ("Kraken Blog", "https://blog.kraken.com/feed/", 600, LISTARI_RE),
    ("Kraken Status", "https://status.kraken.com/history.rss", 600, None),
    # Rularea 04 (8.12.2026): altcoins. Fluxurile au fost citite pe 8.12 (titluri din 5–8.12), iar robots.txt nu
    # interzice /feed pentru niciun cititor. Pe titlurile lor din 24 h: 48 din 63 legate, piețe noi ADA, AVAX, BNB, CAKE,
    # CRO, ENA, MORPHO, SHIB, XLM, ZEC (+ ARB, ATOM, KAS, PEPE, SUI, XMR din partea rezumată). CryptoDaily are ~1,4 MB
    # pe citire, deci la 15 min. Respinse: AMBCrypto (robots.txt interzice /feed/), U.Today („Content-signal:
    # ai-input=no”), The Crypto Basic (/feed/ dă pagina HTML), Cryptonews.com (flux oprit în 2021), Daily Hodl
    # Altcoins (ultima știre 16.11), DailyCoin și CoinCentral (nu răspund), Coinspeaker (comunicate de presă).
    ("crypto.news", "https://crypto.news/feed/", 120, None),
    ("CoinGape", "https://coingape.com/feed/", 300, None),
    ("Coinpedia", "https://coinpedia.org/news/feed/", 300, None),
    ("ZyCrypto", "https://zycrypto.com/feed/", 600, None),
    ("CoinJournal", "https://coinjournal.net/feed/", 600, None),
    ("CryptoDaily", "https://cryptodaily.co.uk/feed", 900, None),
    ("Crypto News Flash", "https://www.crypto-news-flash.com/feed/", 600, None),
]

# Yahoo Finance: fluxul de titluri pe simbol (Feeder, verificat 28.09.2026: „a headline feed for every stock”;
# mai multe simboluri cu virgulă). Din cloud nu se poate verifica (robots.txt), deci se urmărește în `surse_stiri`.
YAHOO_URL = "https://feeds.finance.yahoo.com/rss/2.0/headline?s={s}&region=US&lang=en-US"
# (rularea 30, 10.12.2026) 600 -> 240 s. Yahoo aduce 43% din știrile citite live (429 din 1.006 în 24 h) și are cea mai
# mare întârziere: mediana 20,3 min, 105 peste 30 min (din 155 la toate sursele). Colectarea e la 120 s, deci 240 s =
# o cerere la fiecare al doilea ciclu (6 grupuri -> ~90 de cereri pe oră). Pe orele citirilor din 24 h (115 citiri,
# pauza mediană 10,1 min), cu ora apariției în flux uniformă între citirea de dinainte și cea care a adus știrea,
# simularea dă mediana 18,3 -> 16,6 min și 95 -> 89 de știri peste 30 min (restul întârzierii e a Yahoo).
YAHOO_INTERVAL = 240
YAHOO_PE_CERERE = 5
FARA_YAHOO = {"SPCX", "OPENAI", "ANTHROPIC"}  # tokenuri pre-IPO: nu au cotație la bursă


def tickere_actiuni(baze) -> list:
    """xStocks de pe Kraken (AAPLX, NVDAX, QQQX…) -> simbolul de bursă (AAPL, NVDA, QQQ)."""
    from .stiri_alias import e_xstock
    out = []
    for b in sorted(baze):
        if e_xstock(b):  # nu AVAX/DYDX/IOTX: Yahoo ar întoarce Avista (AVA) și Samsara (IOT)
            t = b[:-1]
            if t.isalpha() and len(t) <= 5 and t not in FARA_YAHOO:
                out.append(t)
    return out


# (rularea 09) Acțiunile listate pe Kraken fără „X” (perpetue pe acțiuni): baza Kraken -> simbolul Yahoo.
# Pe 8.12 aveau împreună ~7 mil. USD volum în 24 h și 0 știri legate (nu erau nici în fluxurile Yahoo, nici în alias-uri).
# SOXL/SOXS (ETF-uri pe semiconductori cu levier 3×, SOXS invers) nu se citesc: titlurile despre cipuri ar lega
# SOXS cu semnul greșit. Coreenele (SK Hynix, Samsung) au simbolurile bursei din Seul și o cerere separată, ca o
# eventuală respingere a lor să nu oprească celelalte simboluri.
ACTIUNI_FARA_X = {"AMD": "AMD", "SNDK": "SNDK", "MU": "MU", "INTC": "INTC", "MRVL": "MRVL", "PLTR": "PLTR",
                  "NBIS": "NBIS", "EWY": "EWY", "EWZ": "EWZ"}
ACTIUNI_SEUL = {"SKHY": "000660.KS", "SAMSUNG": "005930.KS"}


def tickere_fara_x(baze) -> tuple:
    """(simboluri Yahoo din SUA, simboluri Yahoo din Seul) pentru acțiunile listate pe Kraken fără „X”."""
    b = {str(x).upper() for x in baze}
    return ([ACTIUNI_FARA_X[k] for k in sorted(ACTIUNI_FARA_X) if k in b],
            [ACTIUNI_SEUL[k] for k in sorted(ACTIUNI_SEUL) if k in b])


def surse_yahoo(baze) -> list:
    def grupuri(t):
        return [("Yahoo Finance", YAHOO_URL.format(s=",".join(t[i:i + YAHOO_PE_CERERE])), YAHOO_INTERVAL, None)
                for i in range(0, len(t), YAHOO_PE_CERERE)]
    sua, seul = tickere_fara_x(baze)
    # grupurile xStocks rămân primele și neschimbate (aceleași chei în `surse_stiri`)
    return grupuri(tickere_actiuni(baze)) + grupuri(sua) + grupuri(seul)


def descarca(url: str, timeout=TIMEOUT):
    """(cod HTTP, conținut, content-type). Separat, ca testele să lucreze fără internet."""
    r = requests.get(url, timeout=timeout, headers={
        "User-Agent": UA, "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*"})
    return r.status_code, r.content, r.headers.get("content-type", "")


def parseaza(continut, content_type: str, sursa: str, filtru=None, now_ms: int = None) -> list:
    if sursa == "GDELT":  # (rularea 15) căutarea GDELT întoarce JSON, nu RSS
        from .stiri_gdelt import parseaza_gdelt
        return parseaza_gdelt(continut, now_ms)
    if sursa == "Bing":  # (rularea 17) căutarea Bing News: RSS cu filtrul grupului și fără paginile de cotație
        from .stiri_bing import parseaza_bing
        return parseaza_bing(continut, filtru, now_ms)
    if sursa.startswith("Anunț "):  # (rularea 22) anunțurile burselor: JSON (stiri_burse)
        from .stiri_burse import NUME_SURSE, parseaza_anunturi
        if sursa in NUME_SURSE:
            return parseaza_anunturi(continut, sursa, now_ms)
    import feedparser
    now_ms = int(now_ms or time.time() * 1000)
    hdr = {"content-type": content_type} if content_type else None
    feed = feedparser.parse(continut, response_headers=hdr) if hdr else feedparser.parse(continut)
    items = []
    for e in feed.entries[:MAX_ITEMI]:
        title = re.sub(r"\s+", " ", (e.get("title") or "")).strip()
        if not title or (filtru is not None and not filtru.search(title)):
            continue
        st = e.get("published_parsed") or e.get("updated_parsed")
        # ora din flux e în UTC; o dată din viitor (ex. mentenanță programată la Kraken) nu e ora publicării
        ts = int(calendar.timegm(st) * 1000) if st else now_ms
        it = {"title": title, "source": sursa, "url": e.get("link", ""), "ts": min(ts, now_ms),
              "summary": re.sub("<[^>]+>", "", e.get("summary", "") or "")[:300], "sentiment": None}
        it.update(ore_flux(e))  # (rularea 36, S5) publicarea, revizia și identificatorul, separat; `ts` neschimbat
        items.append(it)
    return items


def _ms_struct(st):
    try:
        return int(calendar.timegm(st) * 1000) if st else None
    except (TypeError, ValueError, OverflowError):
        return None


def ore_flux(e) -> dict:
    """(rularea 36, S5 / mandatul 06 §3 P3) Ora publicării (`published`), ora reviziei (`updated` sau `dc:modified`)
    și identificatorul articolului (`guid` / `id`), fiecare numai dacă fluxul o dă cu adevărat. feedparser 6 întoarce
    `published_parsed` sub cheia `updated_parsed` când fluxul nu are `updated` (avertisment de compatibilitate), așa că
    se citesc cheile reale (`dict.get`), nu pe cele mapate. Orele sunt brute (nelimitate la acum): compararea între
    citiri cere aceeași valoare de fiecare dată. Nu schimbă `ts`."""
    pub = _ms_struct(dict.get(e, "published_parsed"))
    rev = _ms_struct(dict.get(e, "updated_parsed"))
    if rev is None:
        mod = dict.get(e, "dc_modified") or dict.get(e, "modified")
        if mod:
            try:
                from feedparser.datetimes import _parse_date
                rev = _ms_struct(_parse_date(str(mod)))
            except Exception:  # noqa: BLE001 — oră nerecunoscută: fără revizie
                rev = None
    return {"pub_flux": pub, "rev_flux": rev, "ghid": str(dict.get(e, "id") or "")[:300]}


# (rularea 23, 10.12.2026) Repornirea nu e o pornire la rece. Aplicația repornește la fiecare actualizare (34 de ori în
# 24 h pe 9–10.12). Până acum, prima citire a fiecărei surse după repornire intra ca arhivă (ora = publicare + 15 min),
# deși aplicația citise aceeași sursă cu 1–3 minute înainte: în 24 h, 124 de știri (12%) au primit astfel o oră de
# disponibilitate dinaintea momentului în care aplicația le-a văzut (la acea oră sursa fusese citită și știrea nu era
# în flux: informație din viitor pentru trăsături), iar 53 au primit o oră din viitor (+15 min față de citire), care
# muta și pragul căii rapide în viitor (18 știri importante live sărite în 24 h).
# Regula: dacă instanța de dinainte a citit cu succes aceeași sursă (cheie) cu cel mult CONTINUARE_MS în urmă (din
# `surse_stiri`, scris la fiecare ciclu), prima citire de acum e o continuare: titlurile pe care sursa nu le-a mai dat
# (nu sunt în `stiri_vazute`) au apărut în flux după ultima citire, deci sunt live (ora = acum), ca în mersul obișnuit.
# 3 h: acoperă rotația Bing (~99 min pe grup) plus repornirea. Pornirea la rece rămâne arhivă.
CONTINUARE_MS = 3 * 3_600_000

# (rularea 30, 10.12.2026) Pauză după HTTP 429 („prea multe cereri”), pentru orice sursă: cheia nu se mai cere
# PAUZA_429_S secunde, apoi se reîncearcă; o citire reușită șterge pauza. Fluxul oficial CoinDesk a răspuns 429 la 3
# cereri din 3 (rularea 29), iar GDELT dă 429 la ~19 din 20 de grupuri: o sursă care refuză nu mai e cerută la 2 min.
# Face sigură și citirea Yahoo la 240 s: dacă Yahoo refuză, cererile lui se răresc singure.
PAUZA_429_S = 900

# (rularea 33, 11.12.2026; mandatul 10 §2.1) Reluare cu așteptare progresivă. Pe stație, la 11.12 07:06 UTC: 11 grupuri
# GDELT fără nicio reușită (429 / timeout), CoinDesk oficial 429, Decrypt timeout, CoinJournal 502. Până acum, o eroare
# în afară de 429 era reîncercată la fiecare interval (2 min), oricât ar fi durat întreruperea, iar 429 avea mereu
# aceeași pauză (15 min). Acum, după k erori consecutive pe aceeași cheie:
# - 429: PAUZA_429_S · 2^(k−1), cel mult PAUZA_429_MAX_S (15 → 30 → 60 min);
# - altă eroare: prima se reîncearcă la intervalul obișnuit (o cădere scurtă nu întârzie nimic); de la a doua,
#   max(interval, 120 s) · 2^(k−1), cel mult PAUZA_MAX_S (2 min → 4 → 8 → 16 → 30 min).
# O citire reușită șterge erorile și pauza. Erorile și pauza continuă după o repornire (stiri_sanatate).
PAUZA_MAX_S = 1800
PAUZA_429_MAX_S = 3600


def asteptare_s(interval, erori: int, http=None) -> float:
    """Pauza (secunde) după `erori` erori consecutive pe aceeași cheie; 0 = se reîncearcă la intervalul obișnuit."""
    k = int(erori or 0)
    if k <= 0:
        return 0.0
    if http is not None and int(http) == 429:
        return float(min(PAUZA_429_S * 2 ** (k - 1), PAUZA_429_MAX_S))
    if k < 2:
        return 0.0
    return float(min(max(float(interval or 0), 120.0) * 2 ** (k - 1), PAUZA_MAX_S))


class Cititor:
    """Citește sursele în paralel. `citeste()` întoarce știrile gata în cel mult `termen_s` secunde;
    o sursă lentă continuă în fundal, iar rezultatul ei se preia la apelul următor."""

    def __init__(self):
        self.stare = {}  # cheie -> dict (cereri, reusite, ultima_incercare, ultima_reusita, http, eroare, itemi, ...)
        self._gata = []  # (cheie, items) terminate, încă nepreluate
        self._in_curs = {}  # cheie -> thread
        self._lock = threading.Lock()
        # (rularea 23) cheie -> ultima citire reușită a instanței de dinainte (ms), încărcată de NewsBrain din
        # `surse_stiri`; folosită numai la prima citire după pornire (continuare vs. pornire la rece)
        self.inainte = {}

    def continuare(self, cheie, acum_ms: int) -> bool:
        """Prima citire după pornire continuă citirile instanței de dinainte (repornire), nu o pornire la rece."""
        try:
            prev = int(self.inainte.get(cheie) or 0)
        except (TypeError, ValueError):
            return False
        return prev > 0 and 0 <= int(acum_ms) - prev <= CONTINUARE_MS

    @staticmethod
    def cheie(sursa, url):
        if sursa == "GDELT":  # câte o cheie pe grupul de nume căutat (stiri_gdelt)
            from .stiri_gdelt import cheie
            return cheie(url)
        if sursa == "Bing":  # (rularea 17) câte o cheie pe grupul de nume căutat (stiri_bing)
            from .stiri_bing import cheie as cheie_bing
            return cheie_bing(url)
        return sursa if sursa != "Yahoo Finance" else f"{sursa} ({url.split('s=')[1].split('&')[0]})"

    def in_curs(self, prefix: str) -> bool:
        """O cerere a unei surse cu acest început de cheie încă așteaptă răspunsul."""
        with self._lock:
            return any(k.startswith(prefix) for k in self._in_curs)

    def _o_sursa(self, cheie, sursa, url, filtru, interval=0):
        t0 = time.time()
        rec = {"sursa": sursa, "url": url, "ultima_incercare": int(t0 * 1000)}
        items = []
        with self._lock:  # nicio citire reușită de la pornire: ce aduce acum e arhivă, nu știre proaspătă
            prima = not self.stare.get(cheie, {}).get("ultima_reusita")
            erori_inainte = int(self.stare.get(cheie, {}).get("erori_consecutive") or 0)
        try:
            if sursa == "GDELT":  # (rularea 15) căutarea GDELT răspunde în 5–30 s: altă limită de timp
                from .stiri_gdelt import TIMEOUT as T_GDELT
                cod, continut, ctype = descarca(url, timeout=T_GDELT)
            else:
                cod, continut, ctype = descarca(url)
            rec["http"] = int(cod)
            if cod >= 400:
                rec["eroare"] = f"HTTP {cod}"
            else:
                items = parseaza(continut, ctype, sursa, filtru)
                if not items and not (continut or b"").strip():
                    rec["eroare"] = "răspuns gol"
                else:
                    rec["eroare"] = ""
                    rec["pauza_pana"] = 0
                    rec["ultima_reusita"] = int(time.time() * 1000)
                    rec["itemi"] = len(items)
                    if prima:
                        cont = self.continuare(cheie, int(t0 * 1000))  # (rularea 23) repornire, nu pornire la rece
                        for it in items:
                            it["prima_citire"] = True
                            if cont:
                                it["continuare"] = True
                    if items:
                        rec["cea_mai_noua_pub"] = max(i["ts"] for i in items)
        except Exception as e:  # rețea, certificat, flux stricat: sursa se sare, celelalte merg mai departe
            rec["eroare"] = f"{type(e).__name__}: {str(e)[:150]}"
        if rec.get("eroare"):  # (rularea 33) erorile consecutive și pauza progresivă (asteptare_s); 429 ca în rularea 30
            rec["erori_consecutive"] = erori_inainte + 1
            p = asteptare_s(interval, rec["erori_consecutive"], rec.get("http"))
            rec["pauza_pana"] = int((time.time() + p) * 1000) if p > 0 else 0
        else:
            rec["erori_consecutive"] = 0
        for it in items:  # (rularea 33) cheia sursei pe fiecare titlu: sănătatea se ține pe cheie (stiri_sanatate)
            it["cheie"] = cheie
        rec["ms"] = int((time.time() - t0) * 1000)
        with self._lock:
            st = self.stare.setdefault(cheie, {"cereri": 0, "reusite": 0})
            st["cereri"] += 1
            st["reusite"] += 1 if not rec.get("eroare") else 0
            st.update(rec)
            self._gata.append((cheie, items))
            self._in_curs.pop(cheie, None)

    def citeste(self, surse, termen_s: float = TERMEN_S, now: float = None) -> tuple:
        """surse: [(nume, url, interval_s, filtru)]. Întoarce (items, chei citite în acest ciclu)."""
        now = time.time() if now is None else now
        porniti = []
        with self._lock:
            for sursa, url, interval, filtru in surse:
                k = self.cheie(sursa, url)
                if k in self._in_curs:
                    continue  # încă așteaptă răspunsul de data trecută; nu pornim a doua cerere
                ult = self.stare.get(k, {}).get("ultima_incercare", 0) / 1000.0
                if now - ult < interval - 5:
                    continue
                if now * 1000 < (self.stare.get(k, {}).get("pauza_pana") or 0):
                    continue  # (rularea 30) a răspuns 429: pauză PAUZA_429_S secunde
                self.stare.setdefault(k, {"cereri": 0, "reusite": 0})["ultima_incercare"] = int(now * 1000)
                th = threading.Thread(target=self._o_sursa, args=(k, sursa, url, filtru, interval), daemon=True)
                self._in_curs[k] = th
                porniti.append(th)
        for th in porniti:
            th.start()
        limita = time.time() + termen_s
        for th in porniti:
            th.join(max(0.0, limita - time.time()))
        with self._lock:
            gata, self._gata = self._gata, []
        items = [i for _, its in gata for i in its]
        return items, [k for k, _ in gata]
