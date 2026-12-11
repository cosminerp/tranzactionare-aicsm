"""Registrul companiei: birourile și cărui birou îi aparține fiecare instrument REAL din aplicație.

Un birou e `shadow` doar dacă are destule instrumente cu date; altfel `research_only`. Nu există instrumente inventate:
lista vine din piețele pe care aplicația le vede efectiv (tabelul `lab_scenarii_decizie`)."""
from __future__ import annotations

from ..exchange import asset_class

BIROURI = {
    "C01": "Crypto majors", "C02": "Infrastructură blockchain", "C03": "DeFi", "C04": "Altcoins și active emergente",
    "E01": "AI și semiconductori", "E02": "Software și tehnologie", "E03": "Financiar și fintech", "E04": "Industrie",
    "E05": "Energie – acțiuni", "E06": "Sănătate", "E07": "Consum", "E08": "Comunicații și alte sectoare",
    "R01": "Metale prețioase", "R02": "Metale industriale", "R03": "Petrol și gaze", "R04": "Agricultură",
    "I01": "Indici americani", "I02": "Indici internaționali", "S01": "Macro și cross-asset",
    "S02": "Valoare relativă / arbitraj statistic",
}
CLASA_BIROU = {"C": "crypto", "E": "actiuni", "R": "marfuri", "I": "indici", "S": "special"}
MIN_INSTRUMENTE = 3     # sub atât: research_only (nu se pot alege 2 LONG + 2 SHORT cu sens)

_HARTA = {
    "C01": "BTC ETH SOL XRP BNB DOGE ADA TRX LTC BCH",
    "C02": ("AVAX DOT ATOM NEAR APT SUI SEI ARB OP POL STRK ZK TIA ICP HBAR ALGO EGLD KAS TAO INJ FIL STX XTZ QTUM ETC XLM KAIA "
            "MNT CFX ROSE FLOW MON XMR ZEC DASH ZEN CSPR LUNA2 IOTX MOVR SAGA LINK GRT PYTH QNT RENDER FET ZRO W CTSI EIGEN"),
    "C03": "AAVE UNI COMP CRV CVX SNX SUSHI YFI LDO PENDLE MORPHO DYDX JUP RAY CAKE ENA ETHFI ONDO SYRUP RUNE JTO HYPE ASTER DEXE SYN SPK",
    "E01": "NVDAX NVDA AMD AMDX INTC INTCX MU TSM TSMX SMCI MRVL SNDK SOXL SOXS NBIS SAMSUNG SKHY AVGO",
    "E02": "AAPLX AAPL AMZNX AMZN GOOGLX GOOGL METAX META MSFT MSFTX PLTR PLTRX SHOP UBER NFLX NFLXX",
    "E03": "COINX COIN HOODX HOOD MSTRX MSTR CRCLX CRCL JPM V MA PYPL",
    "E07": "TSLAX TSLA DIS",
    "R01": "XAU XAG PAXG XAUT GLDX GOLD SILVER SLV",
    "R02": "XCU COPPER",
    "R03": "WTIOIL BRENTOIL NATGAS WTI BRENT OIL",
    "I01": "SPYX QQQX US100 US500 US30 NDX DJI ARKK",
    "I02": "EWY EWZ DAX FTSE NIKKEI",
    "S01": "EUR GBP JPY CHF AUD CAD TLT",
}
_BAZA_BIROU = {b: d for d, s in _HARTA.items() for b in s.split()}
# [AI] U5 (11.12.2026): tokenurile pre-IPO NU sunt crypto. `exchange.asset_class` le dă „crypto” (bazele SPCX / OPENAI nu
# sunt în ECHITATI), iar fără o intrare explicită cădeau în C04 („Altcoins”), deci în pilotul crypto al „Cine urmează?”.
# Biroul lor e unul de acțiuni (sectorul companiei); nu au sesiune oficială (sesiune.aplicabil = „fara_bursa”).
PRE_IPO = {"SPCXX": "E04", "OPENAIX": "E01", "ANTHROPICX": "E01"}
_BAZA_BIROU.update(PRE_IPO)
EXCLUSE = {"USDC", "USDT"}            # monede stabile: nu sunt oportunități direcționale
DOAR_CERCETARE = {"S01"}              # FX perpetual: restricții pentru rezidenții UE (Kraken) -> doar cercetare


def baza(symbol: str) -> str:
    return (symbol or "").split("/")[0].upper()


def birou(symbol: str) -> str | None:
    """Biroul primar al unui instrument; None dacă nu e instrument de tranzacționat (monedă stabilă)."""
    b = baza(symbol)
    if b in EXCLUSE:
        return None
    if b in _BAZA_BIROU:
        return _BAZA_BIROU[b]
    c = asset_class(b)
    return {"actiuni": "E08", "traditional": "S01"}.get(c, "C04")


def clasa(desk: str) -> str:
    return CLASA_BIROU.get(desk[:1], "special")


def stare(desk: str, n_instrumente: int) -> str:
    if desk in DOAR_CERCETARE or desk == "S02":
        return "research_only"
    return "shadow" if n_instrumente >= MIN_INSTRUMENTE else "research_only"
