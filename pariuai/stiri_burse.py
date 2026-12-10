"""Știri: anunțurile oficiale ale burselor (KuCoin, Bitget, Bybit) — listări, delistări, depuneri/retrageri oprite sau
reluate, migrări și schimburi de tokeni, incidente (culoarul Știri, rularea 22, 10.12.2026; protocolul B16).

De ce: pe memoria de la 10.12, 12:24 UTC, 40 din cele 89 de piețe cu volum ≥ 100k USD în 24 h n-au nicio știre în
24 h (ZEC, PEPE, XMR, INJ, TRUMP, RIVER, HBAR…), iar în cele 1.960 de titluri citite în 24 h din toate fluxurile nu e
niciunul despre ele. Evenimentele lor reale apar întâi în anunțurile burselor, nu în presă. Exemplu: KuCoin a anunțat
delistarea contractului perpetuu MOVRUSDT pe 9.12 la 12:34 UTC, Bitget pe 10.12 la 09:48 UTC; în aplicație MOVR are
0 știri în 7 zile, iar pe Kraken bara de după primul anunț a scăzut cu 8,0% (volum ×2–6), cea de după al doilea a
avut volumul ×17.

Sursele (API-uri publice documentate, fără cheie, făcute pentru citire automată; verificate pe 10.12):
- KuCoin `GET /api/v3/announcements` (annId, annTitle, annType[], annDesc, cTime ms, annUrl; greutate 20 din bugetul
  public). Pagina nu e strict în ordinea timpului (primul anunț poate fi unul fixat, mai vechi): ora e `cTime`.
- Bitget `GET /api/v2/public/annoucements` (sic; annId, annTitle, annType, annSubType, annDesc, cTime ms, annUrl;
  20 cereri/s pe IP; 10 anunțuri pe pagină).
- Bybit `GET /v5/announcements/index` (result.list: title, description, type.key, tags, url, publishTime,
  dateTimestamp). Din cloud a răspuns cu eroare (probabil blocarea SUA); pe calculator starea se vede în `surse_stiri`.
Binance cere cheie API pentru anunțuri (WebSocket semnat), OKX la fel: nu se folosesc.

Reguli:
- ora = ora publicării dată de bursă (niciodată în viitor); first_seen = ora citirii (NewsBrain); prima citire a unei
  surse după pornire = arhivă (+15 min), ca la toate sursele;
- se sar promoțiile (concursuri, Earn, campanii, VIP, copy trading, tick size, plăți fiat): nu sunt evenimente ale
  monedei;
- piețele se iau din titlu, ca peste tot (`news.tag_symbols`), plus tickerele scrise ca la burse: „Monero (XMR)”,
  „MOVRUSDT”, „ACE/USDT”, „UNI - Ethereum”, „for NODE and for KAVA”. Stablecoin-urile, valutele și BTC/ETH nu se leagă
  din anunțuri (oprirea depunerilor de USDT pe o rețea nu mișcă prețul);
- categoria: „listare” (listare/delistare), „hack” (incident, emisiune neautorizată), „lansare” (migrare, schimb de
  token, actualizare de rețea), „mentenanta” (depuneri/retrageri oprite sau reluate), „marja” (levier, marjă).
"""
import json
import re
import time

NUME_KUCOIN = "Anunț KuCoin"
NUME_BITGET = "Anunț Bitget"
NUME_BYBIT = "Anunț Bybit"
URL_KUCOIN = "https://api.kucoin.com/api/v3/announcements?currentPage=1&pageSize=20&annType=latest-announcements&lang=en_US"
URL_BITGET = "https://api.bitget.com/api/v2/public/annoucements?language=en_US"
URL_BYBIT = "https://api.bybit.com/v5/announcements/index?locale=en-US&limit=20"
INTERVAL_S = 120

# nume, url, interval (s), filtru (None: filtrarea se face în parseaza_anunturi)
SURSE_BURSE = [
    (NUME_KUCOIN, URL_KUCOIN, INTERVAL_S, None),
    (NUME_BITGET, URL_BITGET, INTERVAL_S, None),
    (NUME_BYBIT, URL_BYBIT, 300, None),
]
NUME_SURSE = {NUME_KUCOIN, NUME_BITGET, NUME_BYBIT}

TIPURI_PROMO = {"activities", "vip", "api-campaigns", "copy_trading", "latest_activities", "new_fiat_listings"}
PROMO_RE = re.compile(
    r"(?<![a-z])(?:earn|giveaway|campaign|contest|challenge|prize|rewards?|promotions?|bonus|showdown|competition|"
    r"tick\s+size|copy\s+trad\w*|content\s+mining|grid\s+bot|trading\s+bot|vip|apr|airdrops?|launchpool|launchpad|"
    r"candybomb|poolx|savings|referral|zero\s+fees?|fee\s+discount|pix|sepa|kucoin\s+pay|p2p|deposit\s+to\s+share|"
    r"win|kumining|lucky|red\s+packet|quiz|tournament|carnival|festival|celebrat\w*)(?![a-z])", re.I)

# tickere care nu se leagă din anunțuri: stablecoin-uri, valute, BTC/ETH (oprirea depunerilor pe o rețea nu le mișcă)
NU_DIN_ANUNT = {"USDT", "USDC", "USD", "EUR", "GBP", "CHF", "BTC", "XBT", "ETH", "DAI", "FDUSD", "PYUSD", "USDE"}
# cuvinte cu majuscule care nu sunt tickere în titlurile burselor
NU_TICKER = {"API", "UTA", "VIP", "EU", "KYC", "AML", "P2P", "OTC", "BSC", "EVM", "NFT", "ETF", "FAQ", "UTC", "USA",
             "US", "UK", "ID", "IP", "AI", "NOT", "ALL", "NEW", "NOW", "TOP", "WIN", "HOT", "KEY", "BIG", "RED", "ONE",
             "ANY", "CAT", "DOG", "TRUE", "REAL", "HIGH", "LOW", "PROOF", "PERP", "SPOT", "ST", "TGE", "TVL", "APR",
             "APY", "CEO", "SEC", "DEX", "CEX", "TON"}

_PARANTEZA = re.compile(r"[(（]\s*([A-Z0-9]{1,12})\s*[)）]")
_PERECHE = re.compile(r"(?<![A-Za-z0-9])([A-Z0-9]{2,12})(?:USDT|USDC|PERP)(?![A-Za-z0-9])")
_PERECHE_SLASH = re.compile(r"(?<![A-Za-z0-9])([A-Z0-9]{1,12})\s*/\s*(?:USDT|USDC|USD|BTC|ETH|EUR)(?![A-Za-z0-9])")
_RETEA = re.compile(r"(?<![A-Za-z0-9])([A-Z0-9]{2,12}) - [A-Z][a-z]")
_MAJUSCULE = re.compile(r"(?<![A-Za-z0-9$])([A-Z][A-Z0-9]{2,11})(?![A-Za-z0-9])")

CATEGORII_ANUNT = [
    ("hack", re.compile(r"unauthori[sz]ed|exploit|hack|incident|security\s+breach|abnormal\s+(?:minting|issuance)|"
                        r"attack", re.I)),
    ("listare", re.compile(r"delist|de-list|list(?:s|ed|ing)?(?![a-z])|launch(?:es|ed)?\s+.{0,40}(?:perpetual|futures|"
                           r"contract|margin|trading)|will\s+add|now\s+(?:available|supports?)\s+.{0,30}(?:trading|"
                           r"perpetual|futures)|remove\s+.{0,40}\s+from|suspension\s+of\s+.{0,40}trading|cease\s+trading",
                           re.I)),
    ("lansare", re.compile(r"migrat|swap|rebrand|merge|hard\s*fork|network\s+upgrade|mainnet|redenominat|"
                           r"integration|token\s+split|airdrop\s+for\s+holders", re.I)),
    ("mentenanta", re.compile(r"deposit|withdraw|discontinu\w*\s+support|suspend|resum|maintenance", re.I)),
    ("marja", re.compile(r"margin|leverage|risk\s+limit|collateral|discount\s+rate|borrow", re.I)),
]


def categorie_anunt(titlu: str) -> str:
    for cat, rx in CATEGORII_ANUNT:
        if rx.search(titlu or ""):
            return cat
    return "altele"


def e_promo(titlu: str, tipuri=()) -> bool:
    """Concursuri, Earn, campanii, VIP, copy trading, tick size, plăți: nu sunt evenimente ale unei monede."""
    if any(str(t).lower() in TIPURI_PROMO for t in (tipuri or ())):
        return True
    return PROMO_RE.search(titlu or "") is not None


def tickere_anunt(titlu: str) -> list:
    """Tickerele scrise ca la burse în titlul unui anunț, în ordinea apariției: „Monero (XMR)”, „MOVRUSDT”,
    „ACE/USDT”, „UNI - Ethereum”, „NODE and KAVA” (cuvinte numai cu majuscule, ≥ 3 caractere). Fără stablecoin-uri,
    valute, BTC/ETH și fără cuvintele care nu sunt tickere (API, UTA, VIP…)."""
    t = titlu or ""
    out = []

    def add(k):
        k = k.upper()
        if k and k not in NU_DIN_ANUNT and k not in NU_TICKER and k not in out:
            out.append(k)

    for rx in (_PARANTEZA, _PERECHE, _PERECHE_SLASH, _RETEA):
        for m in rx.finditer(t):
            add(m.group(1))
    litere = re.sub(r"[^A-Za-z]", "", t)
    if litere and litere.upper() != litere:  # un titlu scris tot cu majuscule nu spune nimic despre tickere
        for m in _MAJUSCULE.finditer(t):
            k = m.group(1)
            if re.fullmatch(r"\d+[A-Z]?", k) or re.fullmatch(r"20\d\d", k):
                continue
            add(k)
    return out


def baze_anunt(tickere, baze) -> set:
    """Tickerele unui anunț -> bazele Kraken existente (xStocks: GOOGLX; BTC poate fi XBT, dar nu se leagă)."""
    baze = set(baze)
    return {k for k in (tickere or ()) if k in baze and k not in NU_DIN_ANUNT}


def _ms(v):
    try:
        x = int(float(v))
    except (TypeError, ValueError):
        return None
    if x <= 0:
        return None
    return x * 1000 if x < 10_000_000_000 else x  # secunde -> ms


def _item(sursa, titlu, desc, url, ts, tipuri, now_ms):
    titlu = re.sub(r"\s+", " ", str(titlu or "")).strip()
    if not titlu or e_promo(titlu, tipuri):
        return None
    ts = now_ms if ts is None else min(int(ts), now_ms)  # ora publicării nu poate fi în viitor
    return {"title": titlu[:300], "source": sursa, "url": str(url or ""), "ts": ts,
            "summary": re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", str(desc or ""))).strip()[:300],
            "sentiment": None, "category": categorie_anunt(titlu), "tickere": tickere_anunt(titlu),
            "tip_anunt": ",".join(str(x) for x in (tipuri or ()) if x)[:120]}


def parseaza_anunturi(continut, sursa: str, now_ms: int = None) -> list:
    """Răspunsul JSON al unei burse -> știri (fără promoții). Un răspuns care nu e JSON sau are cod de eroare ridică
    ValueError, ca eroarea să apară în `surse_stiri`."""
    now_ms = int(now_ms or time.time() * 1000)
    text = continut.decode("utf-8", "replace") if isinstance(continut, (bytes, bytearray)) else str(continut or "")
    if not text.strip():
        return []
    try:
        js = json.loads(text)
    except ValueError:
        raise ValueError(f"{sursa}: nu e JSON: " + re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text))[:150])
    items = []
    if sursa == NUME_KUCOIN:
        if str(js.get("code", "200000")) != "200000":
            raise ValueError(f"KuCoin: cod {js.get('code')}: {str(js.get('msg', ''))[:100]}")
        for a in ((js.get("data") or {}).get("items") or []):
            items.append(_item(sursa, a.get("annTitle"), a.get("annDesc"), a.get("annUrl"), _ms(a.get("cTime")),
                               a.get("annType") or [], now_ms))
    elif sursa == NUME_BITGET:
        if str(js.get("code", "00000")) != "00000":
            raise ValueError(f"Bitget: cod {js.get('code')}: {str(js.get('msg', ''))[:100]}")
        for a in (js.get("data") or []):
            items.append(_item(sursa, a.get("annTitle"), a.get("annDesc"), a.get("annUrl"), _ms(a.get("cTime")),
                               [a.get("annType"), a.get("annSubType")], now_ms))
    elif sursa == NUME_BYBIT:
        if int(js.get("retCode", 0) or 0) != 0:
            raise ValueError(f"Bybit: retCode {js.get('retCode')}: {str(js.get('retMsg', ''))[:100]}")
        for a in ((js.get("result") or {}).get("list") or []):
            tip = (a.get("type") or {}).get("key") if isinstance(a.get("type"), dict) else a.get("type")
            ts = _ms(a.get("publishTime")) or _ms(a.get("dateTimestamp"))
            items.append(_item(sursa, a.get("title"), a.get("description"), a.get("url"), ts,
                               [tip] + list(a.get("tags") or []), now_ms))
    return [i for i in items if i]
