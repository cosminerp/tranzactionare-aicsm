"""Ce spune un anunț de bursă, după titlu: reguli simple, fără preț și fără model. O SINGURĂ clasificare pentru tot: Colectorul, istoricul simțului „evenimente” și studiul echipei ANUNȚURI.
Regulile sunt ale lor (`clasificare.py`, varianta 2 din 25.12.2026, amprenta 972c0ebea5eb8f5d), scrise pe titluri de dinainte de 1.10.2026, cu o singură îndreptare făcută aici: numele produselor
(„Binance Alpha”, „Margin”, „Earn”) se caută fără simbolurile monedelor (`_fara_simboluri`). Altfel o monedă numită ALPHA era luată drept produs, iar scoaterea ei de la Binance, Bybit și KuCoin se
pierdea (4 titluri din 18.648; restul, la fel ca la ei). O schimbare de regulă cere
istoricul refăcut și creierul învățat din nou: istoricul își ține amprenta acestui fișier. Numai pentru listele oficiale; canalele au felul lor de a scrie și își spun singure felul (`anunturi.Canal`).

`clasifica({"s": bursa, "titlu", "tip": categoria dată de bursă, "t": ora publicării în ms, "text": corpul, dacă e})` → (felul, {moneda: cum a fost recunoscută}): par = între paranteze, per = pereche
(XUSDT, X-USD), lst = dintr-o listă de scoatere, maj = majuscule simple, numai dacă nu e nimic mai sigur."""
from __future__ import annotations

import re

FELURI = {"spot_krw": "listare cu won (KRW)", "spot_alt": "listare la Upbit / Bithumb fără won", "spot": "listare spot", "perp": "contract perpetuu nou", "lansare": "HODLer Airdrops, Launchpool, Megadrop (cu listare spot)",
          "alpha": "Binance Alpha", "scoate": "moneda e scoasă de pe spot", "scoate_perp": "contractul e scos", "suprav": "pusă la supraveghere", "suprav_prel": "supraveghere prelungită", "suprav_gata": "scoasă de la supraveghere",
          "perechi": "perechi adăugate sau scoase, moneda rămâne", "amanare": "amânare sau oră nouă la o listare știută", "suspenda": "depuneri / retrageri oprite", "retea": "fork, upgrade, schimb de monedă", "arde": "ardere, răscumpărare",
          "tradfi": "acțiuni, indici, mărfuri", "altul": "altceva"}
SENS = {"spot_krw": 1, "spot_alt": 1, "spot": 1, "perp": 1, "lansare": 1, "alpha": 1, "scoate": -1, "scoate_perp": -1, "suprav": -1}
COT = {"TUSD", "GUSD", "PYUSD", "RLUSD", "BFUSD", "SUSD", "LUSD", "XUSD", "CUSD", "AUSD", "USDD", "USDE", "USDP", "EURC", "BTC", "XBT", "ETH", "USDT", "USDC", "USD", "USDⓈ", "BUSD", "EUR", "KRW", "BNB", "TRY", "FDUSD", "TUSD", "DAI", "GBP", "BRL", "JPY", "USD1", "U", "EURI", "AEUR", "UTC", "KST", "MXN", "PLN", "ARS", "COP", "ZAR", "UAH", "CZK", "RON", "IDR", "AUD", "SGD", "AED"}
NU = {"OKX", "EEA", "ERC", "ERC20", "BEP20", "TRC20", "IDO", "TGE", "ADL", "IPO", "CFD", "CFDS", "KYC", "P2P", "FAQ", "IOCO", "AM", "PM"}      # niciodată monede
CUV = NU | {"BSC", "ST", "NFT", "API", "VIP", "APR", "APY", "AMA", "ETF", "CEO", "OTC", "EU", "UK", "DEX", "CEX", "HK", "QR", "TOP", "NEW", "UP", "L2", "POR", "UPDATE", "AI", "ALL", "AND", "THE", "ONE", "KEY", "GAS", "TOKEN", "OPEN", "CORE", "SAFE", "MAGIC", "MOVE", "ORDER", "PERP", "HIGH", "HOT", "SUPER", "CAT", "DOG", "FUN", "SUN", "LAYER", "CLOUD", "BLAST", "MAJOR", "PEOPLE", "ME", "IO", "ID", "IP", "PI", "OG", "T", "G", "H", "M", "Q", "S", "W", "X", "FOR", "TO", "ON", "OF", "IN", "WILL", "LIST", "WITH", "NOT",
             "ACT", "ACE", "ALT", "WIN", "RED", "BIO", "FORM", "HOME", "NIGHT", "POWER", "TREE", "TURBO", "SIGN", "LA", "C", "F", "B", "A", "COIN"}      # majuscule care pot fi și cuvinte: se iau numai din paranteze, perechi sau liste
_COT = r"(?:USDTM|USDT|USDC|BUSD|USDⓈ|USD|KRW|EUR)"
_LISTE = (r"will delist (?:the )?(.+?)(?= on \d| on [A-Z][a-z]{2} |\s*\(20|\s*\(\d|$| from | perpetual| usdⓈ| spot| margin)", r"monitoring tag to include (.+?)(?= on \d|$)", r"delisting of (.+?)(?= on |$| perpetual| spot| usd)",
          r"to delist (.+?)(?= spot| margin| perpetual| expiry| crypto| in eea|$)", r"will remove (.+?)(?= on \d|\s*\(20|$)", r"(?:perpetual(?: futures| trading| swaps?)?|futures) for (.+?)(?= crypto|,|$)")
STABILE = {"TUSD", "FDUSD", "GUSD", "PYUSD", "RLUSD", "BFUSD", "BUSD", "SUSD", "LUSD", "XUSD", "CUSD", "AUSD", "USDD", "USDE", "USDP", "UUSD", "FRXUSD", "CRVUSD", "MUSD", "EURC", "USD"}
def _curat(b):
    if b in STABILE: return b
    b = re.sub(r"^(1000000|100000|10000|1000|1M)(?=[A-Z])", "", b); c = re.sub(_COT + "$", "", b); return c if c else b
def monede(titlu, baze=None, liste=True):
    o = {}
    def pune(b, c, orice=False):
        b = b.upper().strip("$") if c != "maj" else b
        if (baze is None or b in baze) and b not in COT and b not in NU and not b.isdigit() and (orice or b not in CUV): o.setdefault(b, c)
    t = titlu.replace("（", "(").replace("）", ")").replace("COIN-M", "").replace("USDⓈ-M", "").replace("USD-M", "")
    for g in re.findall(r"\(([^()]{1,120})\)", t):
        if re.search(r"마켓|market|원화|added to|update|notice on|공지|안내|완료|completed|시점", g, re.I): g = re.sub(r"거래지원.*|\b(?:KRW|BTC|USDT)\b.*(?:마켓|market).*", "", g, flags=re.I) if re.search(r"거래지원", g) else ""
        if re.search(r"\d{1,4}[/:.\-]\d", g): continue                       # dată sau oră
        for b in re.findall(r"(?<![A-Za-z0-9])\$?([A-Z0-9][A-Za-z0-9]{0,11})(?![A-Za-z0-9])", g):
            if b.upper() == b or re.fullmatch(r"[A-Z]{2,}[a-z]", b): pune(b, "par", True)
    for b in re.findall(r"(?<![A-Za-z0-9/-])([A-Z0-9]{1,14}) ?[-/_] ?" + _COT + r"(?![A-Za-z0-9])", t): pune(re.sub(r"^(1000000|100000|10000|1000|1M)(?=[A-Z])", "", b), "per", True)
    for b in re.findall(r"(?<![A-Za-z0-9/-])([A-Z0-9]{2,18})(?![A-Za-z0-9/-])", t):
        if b not in STABILE and re.fullmatch(r"[A-Z0-9]{1,14}?" + _COT, b): pune(_curat(b), "per", True)
    if liste:
        for x in _LISTE:
            m = re.search(x, t, re.I)
            if not m: continue
            P = [p.strip(" $.:") for p in re.split(r"[,、&/]| and | AND ", re.sub(r"\([^()]*\)", "", m.group(1)))]; P = [p for p in P if p]
            if P and sum(bool(re.fullmatch(r"[A-Z0-9]{1,14}", p)) for p in P) >= .6 * len(P):
                for p in P:
                    if re.fullmatch(r"[A-Z0-9]{1,14}", p): pune(_curat(p), "lst", True)
    for b in re.findall(r"(?<![A-Za-z0-9.])\$?([A-Z][A-Z0-9]{1,11})(?![A-Za-z0-9])", t):
        if not re.search(_COT + "$", b): pune(b, "maj")
    return o
def _r(x, t): return re.search(x, t, re.I) is not None
def _coreea(t, tip):
    if tip in ("NFT", "Event", "Service+", "Maintenance") or _r(r"\bNFT\b", t): return "altul"
    if _r(r"거래지원 종료|거래 지원 종료|거래종료|거래지원 중단|termination of (?:market|trading) support|delist", t) and not _r(r"연기|취소|철회|postpone|cancel", t): return "scoate"
    if _r(r"investment warning|거래 ?유의|유의 ?종목|유의 ?촉구|투자 ?유의|거래 ?주의|attention urged", t):
        if tip == "Notice" or _r(r"보안|이용자 유의", t): return "altul"
        return "suprav_gata" if _r(r"lifted|해제", t) else "suprav_prel" if _r(r"extend|extension|연장", t) else "suprav"
    if tip == "D/W" or _r(r"입출금|입금|출금|suspension of|deposit|withdraw", t) and not _r(r"거래지원 안내|market support for|마켓 추가|디지털 자산 추가", t): return "suspenda"
    if _r(r"하드포크|업그레이드|스왑|리브랜딩|티커 변경|명칭|마이그레이션|hard ?fork|token swap|rebrand|액면|메인넷 전환|token upgrade", t): return "retea"
    if tip == "Notice" or _r(r"에어드랍|airdrop|유통량|circulation|사칭|scam|수수료|allegation|impersonat", t): return "altul"
    if _r(r"market support for|신규 거래지원|디지털 자산 추가|마켓 추가|원화 마켓|new digital assets? added|added to (?:the )?(?:krw|btc|usdt) market|거래지원 안내", t): return "spot_krw" if _r(r"KRW|원화", t) else "spot_alt"
    return "altul"
def _stoc(t): return _r(r"tradfi|equity|equities|\bstocks?\b|bstock|xstock|\bCFDs?\b|pre-?ipo|\bindex\b|commodit|tokenized securit|dividend", t)
def _fara_simboluri(t): return re.sub(r"(?<![A-Za-z0-9])[A-Z0-9]{2,}(?![A-Za-z0-9])", " ", t)      # produsele sunt scrise „Alpha”, „Earn”, „Bot”; monedele, „ALPHA”
def _binance(t, tip):
    if _r(r"monitoring tag", t): return "suprav" if _r(r"extend|include|add", t) and not _r(r"remove the monitoring", t) else "suprav_gata"
    if _r(r"removal of .*(?:pairs?|tokens? from)|removal of (?:isolated |cross )?margin|changes to .* spot trading|pairs? removal", t): return "perechi"
    if _r(r"will delist|to delist|will remove|cease", t):
        p = _fara_simboluri(t)
        if _r(r"alpha", p) or _r(r"margin|loans?|leveraged tokens?|earn|convert|\bbots?\b|copy|options", p) and not _r(r"futures will delist", t): return "altul"
        if _stoc(t): return "tradfi"
        if _r(r"coin-m", t) and not _r(r"usdⓈ-m|[A-Z0-9]USDT\b", t): return "perechi"
        return "scoate_perp" if _r(r"futures|perpetual|usdⓈ-m", t) else "scoate" if _r(r"will delist", t) else "altul"
    if _r(r"discontinue|hard ?fork|network upgrade|token (?:swap|migration|merge)|contract swap|rebrand|redenominat|migration|mainnet|integration", t): return "retea"
    if _r(r"burn|buy ?back", t): return "arde"
    if _r(r"convert .* pre-market|will add .* on |margin (?:will add|adds)|trading pairs?|trading bots|copy trading|competition|collateral|zero (?:maker|trading) fee promotion|vip|earn yield", t) and not _r(r"will list|will be available on binance alpha|introducing", t): return "perechi" if _r(r"pairs?", t) else "altul"
    if _r(r"advanced|postpone|delay|reschedul", t): return "amanare"
    if _r(r"futures will launch|futures to launch", t):
        if _stoc(t): return "tradfi"
        return "perechi" if (_r(r"[A-Z0-9]USDC\b|USDC-Margined|COIN-M|quarterly", t) and not _r(r"[A-Z0-9]USDT\b", t)) else "perp"
    if _r(r"hodler airdrops|launchpool|megadrop|launchpad", t): return "lansare" if _r(r"introducing", t) or _r(r"will list", t) else "altul"
    if _r(r"binance alpha", t): return "alpha" if _r(r"will be available|will be the first|to feature|featured", t) else "altul"
    if _stoc(t): return "tradfi"
    return "spot" if _r(r"will list", t) else "altul"
def _alte(s, t):
    if s == "coinbase":
        if _r(r"trading suspension|suspend(?:ed)? trading|trading (?:will be )?suspended", t): return "scoate" if _r(r"[A-Z0-9]-USDC?\b", t) and not _r(r"-(?:BTC|ETH|EUR|GBP|USDT)\b", t.split("-USD")[0][-1:]) else "perechi"
        return "spot" if _r(r"mar\w{2,5} open", t) and not _r(r"full|limit|perp", t) else "altul"
    if s == "okx" and _r(r"to list perpetual", t): return "perp"
    if _r(r"margin trading|\bearn\b|trading bot|convert|savings|collateral|lending|launchpool|token splash|byvotes|votes are in|web3|leveraged tokens?|copy trad|innovation zone|main board|giveaway|campaign|\bIDO\b|grid|funding rate|tick size|jumpstart", t) and not _r(r"new listing.*perpetual|will launch usd|futures will delist", t): return "altul"
    if _r(r"pre-?market.*(?:to|into) standard|convert .*pre-", t): return "altul"
    if _r(r"token (?:swap|migration)|migration|rebrand|ticker change|fork|network upgrade", t): return "retea"
    if _r(r"postpone|delay|opening time update|reschedul", t): return "amanare"
    if _r(r"alpha", _fara_simboluri(t)): return "altul"
    if _r(r"inverse|USDC perpetual|usdc-margined|coin.margined", t): return "perechi"
    if s == "okx" and _r(r"discontinue support", t): return "retea"
    if _r(r"delist|discontinu|removal of", t):
        if _stoc(t): return "tradfi"
        if _r(r"trading pair\(s\)|spot pair|USDC spot|/USDC|/EUR|/USDE|certain|relist", t): return "perechi"
        return "scoate_perp" if _r(r"perpetual|futures|swaps?|contract", t) else "scoate"
    if _stoc(t): return "tradfi"
    if _r(r"perpetual|futures|margined .*contract|contract gets online", t): return "perp" if _r(r"list|launch|gets online", t) and not _r(r"quarterly|expiry|delivery|adjust|settlement|index comp", t) else "altul"
    if _r(r"usdc trading pairs?|/(?:USD1|KCS|SOL|BTC|ETH|USDC|EUR|BRL)\b.*trading pairs?|new .*spot trading pairs?|spot trading pairs?|pair tokens|in EUR and USD|/USD and|USDⓈ|on BSC in EEA|new tokens", t): return "perechi"
    if _r(r"gets listed|to list|will list|listed on kucoin|new listing|world premiere|is available for trading", t): return "spot"
    return "altul"
def fel(s, t, tip="", text=""):
    if s in ("upbit", "bithumb"): return _coreea(t, tip)
    if s == "binance": return _binance(t, tip)
    return _alte(s, t)


# literele care pe Binance sunt acțiuni, indici sau mărfuri, nu monede (lista contractelor lor, 24.12.2026): din 2026 un „WEN” sau „COIN” dintr-un anunț de contract poate fi o companie
STOC = frozenset("""AAOI AAPL ABBV ACN ADBE AGPU AKAM ALAB ALL AMAT AMC AMD AMDL AMGN AMZN ANDD ANET ANT ANUU APLD APP ARM ARTY ASE ASML ASTS AVGO AXTI BABA BAC BBX BE BITO BMNR BNC BOT BRKB BSP BTCDOM BWET BX BYD BZ
CAT CBRS CCJ CEG CIEN CL COHR COIN COPPER COST CRCL CRDO CRM CRML CRWD CRWV CSCO CSOPSAMSUNG2L CSOPSKHYNIX2L CVNA CXMT CYPH DAMD DDOG DEFI DELL DIS DJT DKNG DRAM EBAY EIDO EQT ETN EURUSD EWJ EWT
EWY EWZ EWZS FLEX FLNC FOXCONN FRHC FTNT FWDI GBPUSD GDX GEV GIGADEV GLW GME GOOGL GPRO GS GTLB HANMI HD HIMS HK0625 HK0700 HK0992 HK1810 HK1888 HOOD HPE HUT HYUNDAI IBIT IBKR IBM IGV INTC INTW
IONQ IREN IVV IWM JD JNJ JPM KLAC KO KODEX200 KORU KSTR KUAISHOU LGELECTRONICS LITE LLY LRCX LYTE MARA MCD MDB MDT MEDIATEK MEITUAN MELI META MINIMAX MP MRK MRNA MRVL MSFT MSTR MSTU MU MUU MVLL
NATGAS NAVER NBIS NET NFLX NIO NKE NOK NOW NU NVD NVDA NVDL NVO OKLO ONDS ORCL OXY PANW PATH PAYP PDD PENG PFE PLTR POPMART PYPL QCOM QNTX QQQ RAM RBLX RDDT RDW RIVN RKLB RUM SAMSUNG SAMSUNGEM
SECZ SHAZ SHOP SKDD SKHY SKHYNIX SKUU SMCI SMH SMR SNDK SNOW SNPS SNXX SOFI SONY SOXL SOXS SOXX SPCX SPY SQQQ STM STRC STXX TBT TEAM TEM TENCENT TER TMF TQQQ TSLA TSLL TSM TSMC TTWO TWST TXN TZA
UBER UNH UNITREE URNM USAR USDBRL USDEX USDJPY UVXY V VKTX VRT VST WDC WEN WMT XAG XAU XBI XIAOMI XLE XOM XPD XPT ZCSH ZHIPU ZHONGJI ZM ZS""".split())


def clasifica(r, baze=None):
    t = r["titlu"]; f = fel(r["s"], t, r.get("tip", ""), r.get("text", "")); M = monede(t, baze, f in ("scoate", "scoate_perp", "suprav", "perp", "altul"))
    if f == "scoate_perp" and not M and r.get("text"): M = {k: v for k, v in monede(r["text"][:1500], baze, False).items() if v == "per"}
    if any(v != "maj" for v in M.values()): M = {k: v for k, v in M.items() if v != "maj"}             # majusculele simple numai dacă nu e nimic mai sigur
    if f in ("perp", "scoate_perp"):                              # numai perechile în USDT (sau numele simplu): XUSDC și XUSD sunt a doua pereche pe o monedă care rămâne
        T = t + (" " + r["text"][:1500] if f == "scoate_perp" and r.get("text") and not re.search(r"USDT\b", t) else ""); X = {_curat(b) for b in re.findall(r"(?<![A-Za-z0-9])([A-Z0-9]{2,18}(?:USDC|USD))(?![A-Za-z0-9])", T) if b not in STABILE}; Y = {_curat(b) for b in re.findall(r"(?<![A-Za-z0-9])([A-Z0-9]{2,18}(?:USDTM|USDT))(?![A-Za-z0-9])", T)}; M = {k: v for k, v in M.items() if k not in X - Y}
    if r["s"] == "coinbase" and any(v == "per" for v in M.values()): M = {k: v for k, v in M.items() if v == "per"}
    if f in ("perp", "spot", "scoate_perp") and r["s"] not in ("upbit", "bithumb", "coinbase") and (r.get("t") or 2e12) >= 1767225600000:      # din 2026 aceleași litere pot fi o acțiune (WEN, MDT)
        C = {k: v for k, v in M.items() if k not in STOC}; f, M = ("tradfi", M) if M and not C else (f, C)
    return f, M
