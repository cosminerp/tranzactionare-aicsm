"""Clasele de piete si legatura fiecarui perpetuu Kraken cu pretul lui de pe bursa (Yahoo). Listele sunt inghetate; o piata noua intra singura in clasa ei dupa categoria data de Kraken."""
CLASE = [('metale', 'Aur, argint, cupru'), ('energie', 'Energie'), ('indici', 'Indici'), ('actiuni_sua', 'Acțiuni SUA'), ('actiuni_asia', 'Acțiuni Asia'), ('valute', 'Valute'), ('monede_mari', 'Monede mari (1–20)'), ('monede_mici', 'Monede mici (21–100)'), ('monede', 'Monede, toate (1–100)')]
NUME_CLASA = dict(CLASE)
STABILE = set("USDT USDC BUSD TUSD USDP DAI FDUSD USDS UST USTC EUR GBP AUD TRY BRL RUB PAX SUSD USDSB USD1 XUSD BFUSD USDE RLUSD AEUR EURI PYUSD USDG USDD USDQ USDR EURT EURC EURQ EURR EUROP FRAX GUSD CHF JPY CAD ZAR UAH NGN IDRT BIDR BVND VAI".split())
NEMONEDE = set("PAXG XAUT XAU XAG XCU XPT XPD XALLOY WTIOIL BRENTOIL NATGAS OIL".split())
_ACT = set("AAPL NVDA TSLA GOOGL AMZN META MSFT SPY QQQ GLD MSTR COIN HOOD CRCL SPC NFLX AMD PLTR AVGO TQQQ SLV IWM VTI TBLL OPENAI ANT".split())
_TRAD = set("AAPL NVDA TSLA GOOGL AMZN META MSFT SPY QQQ GLD MSTR COIN HOOD CRCL SPCX NFLX AMD PLTR AVGO MU SNDK SKHY SAMSUNG NBIS SOXL SOXS EWY EWZ EWJ EWT INTC ORCL US100 US500 US30 DE40 JP225 EUR GBP JPY CHF AUD CAD ANTX OPENAIX SPCXX KORU TSM ARM ASML BABA MRVL SMCI RKLB CRWV IREN LITE HYUNDAI DRAM USO SLV".split())
NU_MONEDA = set("MOONSHOTX OURAX BTCDOM DEFI ALL FOOTBALL BLUEBIRD WBTC WBETH BETH BNSOL STETH".split())
METALE, ENERGIE = set("XAU XAUT PAXG XAG XCU XPT XPD".split()), set("WTIOIL BRENTOIL NATGAS".split())
INDICI, ASIA, VALUTE = set("US100 US500 US30 DE40 JP225 SPYX QQQX IWMX VTIX EWZ".split()), set("SAMSUNG SKHY EWY EWJ EWT HYUNDAI".split()), set("EUR GBP CHF JPY AUD CAD".split())
LEVIER, NELISTATE = set("SOXL SOXS TQQQX TQQQ KORU".split()), set("OPENAIX OURAX MOONSHOTX".split())       # fondurile cu levier intra numai in C3; companiile nelistate, nicaieri
def baza(pf): return pf[3:-3]
def moneda(s):
    s = s.upper()
    if s.startswith('PF_'): s = {'XBT': 'BTC', 'XDG': 'DOGE'}.get(s[3:-3], s[3:-3])
    elif s.endswith('USDT'): s = s[:-4]
    for p in ('1000000', '10000', '1000', '1M'):
        if s.startswith(p) and len(s) > len(p) + 1: s = s[len(p):]
    return s
def e_moneda(pf):
    """La fel ca in studii: True = moneda crypto."""
    m = moneda(pf); return m not in STABILE | NEMONEDE | _TRAD and not (m.endswith('X') and m[:-1] in _ACT)
def clasa(pf, categorie=''):
    """Clasa unui perpetuu Kraken; None = nu se studiaza (stabile, companii nelistate, fonduri cu levier)."""
    b = baza(pf).upper(); c = str(categorie or '')
    if b in LEVIER or b in NELISTATE or c == 'Pre-IPO': return None
    if b in METALE: return 'metale'
    if b in ENERGIE: return 'energie'
    if b in INDICI or c == 'Indices': return 'indici'
    if b in ASIA: return 'actiuni_asia'
    if b in VALUTE or c == 'Forex': return 'valute'
    if b == 'GLDX': return None                                                       # aurul are deja trei perpetue mult mai lichide
    if c in ('xStocks', 'Equities') or not e_moneda(pf): return None if moneda(pf) in STABILE else 'actiuni_sua' if c in ('xStocks', 'Equities') or moneda(pf).rstrip('X') in _TRAD | _ACT else None
    return None if moneda(pf) in NU_MONEDA else 'monede'
# pretul de pe bursa al fiecarui activ: (simbol Yahoo, 1/pret?, dividende incluse?) - pentru semnale si pentru lunile dinaintea listarii pe Kraken
YAHOO = {'XAU': 'GC=F', 'XAUT': 'GC=F', 'PAXG': 'GC=F', 'XAG': 'SI=F', 'XCU': 'HG=F', 'WTIOIL': 'USO', 'NATGAS': 'UNG', 'US100': '^NDX', 'QQQX': '^NDX', 'SPYX': '^GSPC', 'US500': '^GSPC', 'EWZ': 'EWZ', 'EWY': 'EWY', 'EWJ': 'EWJ', 'EWT': 'EWT', 'SAMSUNG': '005930.KS', 'SKHY': '000660.KS', 'EUR': 'EURUSD=X', 'GBP': 'GBPUSD=X', 'CHF': 'CHF=X', 'JPY': 'JPY=X', 'AUD': 'AUDUSD=X', 'CAD': 'CAD=X', 'SPCXX': 'SPCX', 'BRENTOIL': None}
INVERS = {'CHF=X', 'JPY=X', 'CAD=X'}
def yahoo(pf):
    b = baza(pf).upper()
    if b in YAHOO: return YAHOO[b]
    return b[:-1] if b.endswith('X') and b[:-1] in _ACT | _TRAD | {'ANT'} else b
# trendul studiului TRADITIONAL: o piata = un activ; LONG si SHORT pe perpetuul mai ieftin de tinut in fiecare sens
TREND_TRAD = {'metale': {'GC=F': ('PF_XAUTUSD', 'PF_XAUUSD'), 'SI=F': ('PF_XAGUSD', 'PF_XAGUSD'), 'HG=F': ('PF_XCUUSD', 'PF_XCUUSD')}, 'energie': {'USO': ('PF_WTIOILUSD', 'PF_WTIOILUSD'), 'UNG': ('PF_NATGASUSD', 'PF_NATGASUSD')},
              'indici': {'^NDX': ('PF_QQQXUSD', 'PF_QQQXUSD'), '^GSPC': ('PF_SPYXUSD', 'PF_SPYXUSD'), 'EWZ': ('PF_EWZUSD', 'PF_EWZUSD')}, 'actiuni_asia': {'EWY': ('PF_EWYUSD',) * 2, '005930.KS': ('PF_SAMSUNGUSD',) * 2, '000660.KS': ('PF_SKHYUSD',) * 2},
              'valute': {'EURUSD=X': ('PF_EURUSD',) * 2, 'GBPUSD=X': ('PF_GBPUSD',) * 2, 'CHF=X': ('PF_CHFUSD',) * 2}}
ISTORIC_INAINTE = {'metale', 'energie', 'indici'}                                   # clase nealese dupa castig: se masoara si inainte de listarea pe Kraken; la actiuni lista Kraken e facuta din castigatori, deci numai de la listare
XSPOT = {'PF_AAPLXUSD': 'AAPLxUSD', 'PF_AMDUSD': 'AMDxUSD', 'PF_AMZNXUSD': 'AMZNxUSD', 'PF_ANTXUSD': 'ANTxUSD', 'PF_COINXUSD': 'COINxUSD', 'PF_CRCLXUSD': 'CRCLxUSD', 'PF_EWYUSD': 'EWYxUSD', 'PF_GLDXUSD': 'GLDxUSD', 'PF_GOOGLXUSD': 'GOOGLxUSD', 'PF_HOODXUSD': 'HOODxUSD', 'PF_INTCUSD': 'INTCxUSD', 'PF_METAXUSD': 'METAxUSD', 'PF_MRVLUSD': 'MRVLxUSD', 'PF_MSTRXUSD': 'MSTRxUSD', 'PF_MUUSD': 'MUxUSD', 'PF_NBISUSD': 'NBISxUSD', 'PF_NVDAXUSD': 'NVDAxUSD', 'PF_PLTRUSD': 'PLTRxUSD', 'PF_QQQXUSD': 'QQQxUSD', 'PF_SKHYUSD': 'SKHYxUSD', 'PF_SNDKUSD': 'SNDKxUSD', 'PF_SOXLUSD': 'SOXLxUSD', 'PF_SPCXXUSD': 'SPCXxUSD', 'PF_SPYXUSD': 'SPYxUSD', 'PF_TSLAXUSD': 'TSLAxUSD'}
