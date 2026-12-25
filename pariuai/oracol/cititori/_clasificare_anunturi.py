"""Ce spune un anunț de bursă, după titlu: reguli simple, fără preț și fără model. Regulile sunt ale echipei ANUNȚURI (25.12.2026, `clasificare.py`), neschimbate: aceleași pe care se face studiul.
`clasifica(sursa, titlu)` → (felul, {moneda: cum a fost recunoscută})."""
from __future__ import annotations

import re

COT = {"BTC", "XBT", "ETH", "USDT", "USDC", "USD", "EUR", "KRW", "BNB", "TRY", "FDUSD", "TUSD", "DAI", "GBP", "BRL", "JPY", "USD1", "U", "EURI", "AEUR", "UTC", "KST", "MXN", "PLN", "ARS", "COP", "ZAR", "UAH", "CZK", "RON", "IDR"}
CUV = set("""API NFT VIP APR APY AMA ETF CEO OTC EU UK DEX CEX FAQ NEW ALL AND THE ONE KEY GAS TOKEN OPEN CORE SAFE MAGIC MOVE ORDER PERP HIGH HOT TOP SUPER CAT DOG FUN SUN LAYER CLOUD BLAST MAJOR PEOPLE ME IO AI ID IP PI OG
T G H M Q S W X TGE KYC P2P IEO OKX FOR TO ON OF IN WILL LIST WITH NOT ACT ACE ALT WIN RED BIO FORM HOME NIGHT POWER TREE TURBO SIGN LA C F B""".split())
LISTARI = ("spot", "spot_krw", "spot_alt", "alpha", "perp")


def _r(x, t):
    return re.search(x, t, re.I) is not None


def monede(titlu: str) -> dict:
    """{moneda: cum}: par = între paranteze, per = pereche (XUSDT, X-USD), maj = majuscule simple."""
    o = {}

    def pune(b, c):
        if b not in COT and not b.isdigit():
            o.setdefault(b, c)
    for g in re.findall(r"[(（]([^()（）]{1,80})[)）]", titlu):
        if re.search(r"\d{1,2}[/:.\-]\d", g) and not re.search(r"[A-Z]{3,}", re.sub("UTC|KST|USDT|KRW|BTC", "", g)):
            continue                                         # o dată sau o oră
        if re.search(r"마켓|market|KRW|원화", g, re.I):        # (KRW, BTC, USDT 마켓)
            continue
        for b in re.findall(r"(?<![A-Za-z0-9])\$?([A-Z0-9]{1,12})(?![A-Za-z0-9])", g):
            pune(b, "par")
    for b in re.findall(r"(?<![A-Za-z0-9])(?:1000000|10000|1000|1M)?([A-Z0-9]{1,12}?)[-/_ ]?(?:USDT|USDC|USD|KRW)(?![A-Za-z0-9])", titlu):
        pune(b, "per")
    for b in re.findall(r"(?<![A-Za-z0-9])\$?([A-Z][A-Z0-9]{1,11})(?![A-Za-z0-9])", titlu):
        if b not in CUV and not re.search(r"(USDT|USDC|KRW|USD)$", b):
            pune(b, "maj")
    return o


def fel(s: str, t: str) -> str:
    if s in ("upbit", "bithumb") or (s == "canal" and _r(r"upbit|bithumb|업비트|빗썸", t)):
        if _r(r"거래지원 종료|거래 지원 종료|delist|terminat|거래지원 중단|거래종료", t) and not _r(r"연기|취소|철회", t):
            return "scoate"
        if _r(r"해제|제외|lifted|remov", t) and _r(r"유의|주의|caution|warning", t):
            return "suprav_gata"
        if _r(r"유의|caution|거래 주의|투자주의|투자유의", t) and _r(r"지정|연장|안내|designat|warning|촉구", t):
            return "suprav"
        if _r(r"입출금|입금|출금|deposit|withdraw|지갑|네트워크 점검", t) and not _r(r"거래지원|마켓 추가|신규", t):
            return "suspenda"
        if _r(r"하드포크|업그레이드|스왑|리브랜딩|티커|명칭|전환|마이그레이션|hard ?fork|upgrade|swap|rebrand|액면|분할", t):
            return "retea"
        if _r(r"신규 거래지원|디지털 자산 추가|마켓 추가|원화 마켓|거래지원 안내|거래지원 개시|market support|new listing|listing", t):
            return "spot_krw" if _r(r"KRW|원화", t) or s == "bithumb" else "spot_alt"
        return "altul"
    if s == "coinbase":
        return "spot" if _r(r"market.? open|launch|trading (will|begins)|now live|full.trading|new asset", t) else "scoate" if _r(r"suspend|delist|disable", t) else "altul"
    if s == "canal" and _r(r"coinbase|robinhood", t):
        if _r(r"delist|suspend|disable", t):
            return "scoate"
        return "spot" if _r(r"list|add support|will add|roadmap|launch|now available|going live", t) else "altul"
    if _r(r"delist|removal of|will remove|cease|discontinu|offboard|下架", t):
        if _r(r"monitoring", t):
            return "suprav_gata"
        if _r(r"margin|loan|earn|convert|bot|copy|api|collateral|network|deposit", t) and not _r(r"spot|perpetual|futures", t):
            return "altul"
        return "scoate_perp" if _r(r"perpetual|futures|USDⓈ|COIN-M|contract|swap", t) else "scoate"
    if _r(r"monitoring tag", t):
        return "suprav" if _r(r"extend|include|add", t) else "suprav_gata"
    if _r(r"hard ?fork|network upgrade|migration|token swap|rebrand|redenominat|contract swap|consolidation|token split", t):
        return "retea"
    if _r(r"token burn|burn(ed|s|ing)?\b|buy ?back", t):
        return "arde"
    if _r(r"suspen|resum", t) and _r(r"deposit|withdraw|network", t):
        return "suspenda"
    if _r(r"hodler|launchpool|megadrop|alpha|launchpad|launchx|jumpstart|pre-?market|cryptopedia|gempool|burningdrop", t):
        return "alpha"
    if _r(r"perpetual|futures will launch|USDⓈ-M|USD-M|expiry futures|swap", t) and _r(r"launch|list|new|introduc|add", t):
        return "perp"
    if _r(r"will (open|list)|to list|gets listed|new listing|lists? |listing|is (now )?available for trading|trading (for .* )?starts|will add .*spot|world premiere|开盘", t):
        if _r(r"margin|loan|earn|convert|vip|fee|competition|bot|trading pairs?\b|zero", t) and not _r(r"will list|to list|gets listed", t):
            return "altul"
        return "spot"
    return "altul"


def clasifica(s: str, titlu: str) -> tuple[str, dict]:
    f, m = fel(s, titlu), monede(titlu)
    if f in LISTARI and any(v != "maj" for v in m.values()):      # la listări, moneda principală e cea dintre paranteze sau din pereche
        m = {k: v for k, v in m.items() if v != "maj"}
    return f, m
