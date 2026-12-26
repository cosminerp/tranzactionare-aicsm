"""Clasele de piețe ale Atelierului, aceleași ca la laboratorul lunar: o piață nouă intră singură în clasa ei, după categoria dată de Kraken."""
from __future__ import annotations

CLASE = {"toate": "toate piețele urmărite", "mari": "monedele de pe locurile 1–20 după volum", "mici": "monedele de pe locurile 21–100", "actiuni": "acțiuni", "metale": "aur, argint, cupru, platină", "energie": "petrol și gaz", "indici": "indici"}
STABILE = set("USDT USDC BUSD TUSD USDP DAI FDUSD USDS UST USTC EUR GBP AUD TRY BRL RUB PAX SUSD USDSB USD1 XUSD BFUSD USDE RLUSD AEUR EURI PYUSD USDG USDD USDQ USDR EURT EURC EURQ EURR EUROP FRAX GUSD CHF JPY CAD ZAR UAH NGN IDRT BIDR BVND VAI".split())
METALE, ENERGIE = set("XAU XAUT PAXG XAG XCU XPT XPD".split()), set("WTIOIL BRENTOIL NATGAS".split())
INDICI, VALUTE = set("US100 US500 US30 DE40 JP225 SPYX QQQX IWMX VTIX EWZ EWY EWJ EWT".split()), set("EUR GBP CHF JPY AUD CAD".split())
FARA = set("SOXL SOXS TQQQX TQQQ KORU OPENAIX OURAX MOONSHOTX GLDX BTCDOM DEFI ALL FOOTBALL BLUEBIRD WBTC WBETH BETH BNSOL STETH".split())      # fonduri cu levier, companii nelistate, dubluri
_ACT = set("AAPL NVDA TSLA GOOGL AMZN META MSFT SPY QQQ GLD MSTR COIN HOOD CRCL SPC NFLX AMD PLTR AVGO TQQQ SLV IWM VTI TBLL OPENAI ANT".split())
_TRAD = set("AAPL NVDA TSLA GOOGL AMZN META MSFT MSTR COIN HOOD CRCL SPCX NFLX AMD PLTR AVGO MU SNDK SKHY SAMSUNG NBIS INTC ORCL ANTX SPCXX TSM ARM ASML BABA MRVL SMCI RKLB CRWV IREN LITE HYUNDAI DRAM USO SLV".split())
BTC, ETH, NASDAQ = "PF_XBTUSD", "PF_ETHUSD", "PF_QQQXUSD"
# contracte listate de curând, al căror preț e dovedit același cu al unui activ mai vechi: înaintea contractului, regulile făcute numai din preț și calendar se pot proba pe activ
DE_BAZA = {"PF_XAUUSD": "aurul (PAXG, de pe Binance)", "PF_XAGUSD": "argintul (fondul SLV)", "PF_SPYXUSD": "S&P 500 (contractul futures american)", "PF_QQQXUSD": "Nasdaq 100 (contractul futures american)"}
SEMN_ACTIV = "*"                                             # „PF_XAUUSD*” = activul de bază care ține locul contractului PF_XAUUSD
CU_ACTIV = ("metale", "indici")                              # numai clasele astea îl folosesc; în „toate” rămân numai contracte Kraken
_ACELASI = {"XAUT": "XAU", "PAXG": "XAU", "US100": "QQQX", "US500": "SPYX"}


def moneda(pf: str) -> str:
    s = {"XBT": "BTC", "XDG": "DOGE"}.get(pf[3:-3], pf[3:-3]).upper()
    for p in ("1000000", "10000", "1000", "1M"):
        if s.startswith(p) and len(s) > len(p) + 1:
            s = s[len(p):]
    return s


def activul(pf: str) -> str:
    """Pe ce e contractul: XAU, XAUT, PAXG și aurul de pe Binance sunt același lucru, deci o singură poziție."""
    b = pf.rstrip(SEMN_ACTIV)[3:-3].upper()
    return _ACELASI.get(b, b)


def clasa(pf: str, categorie: str = "") -> str | None:
    """monede | actiuni | metale | energie | indici, sau None = nu se studiază."""
    b, c, m = pf[3:-3].upper(), str(categorie or ""), moneda(pf)
    if b in METALE:                                          # înaintea categoriei: Kraken ține PAXG și XAUT, contracte pe aur, la „Stablecoin”
        return "metale"
    if b in FARA or m in FARA or c in ("Pre-IPO", "Stablecoin", "Forex") or b in VALUTE:
        return None
    if b in ENERGIE:
        return "energie"
    if b in INDICI or c == "Indices":
        return "indici"
    if c in ("xStocks", "Equities") or m in _TRAD or (m.endswith("X") and m[:-1] in _ACT):
        return "actiuni"
    return None if m in STABILE else "monede"


def in_clasa(ceruta: str, a_pietei: str | None, loc: int) -> bool:
    """`loc` = locul după volum între monede (1 = cea mai mare)."""
    if a_pietei is None:
        return False
    if ceruta == "toate":
        return a_pietei != "monede" or loc <= 100
    if ceruta in ("mari", "mici"):
        return a_pietei == "monede" and (loc <= 20 if ceruta == "mari" else 20 < loc <= 100)
    return a_pietei == ceruta
