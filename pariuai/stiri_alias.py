"""Știri: legarea unui titlu de piețele Kraken prin alias-uri (nume de proiect, de companie, de marfă, de monedă).

Reguli (culoarul Știri, 8.12.2026):
- fiecare piață are numele ei; potrivirea e pe CUVINTE ÎNTREGI, cea mai lungă formă câștigă
  („bitcoin cash” -> BCH, nu și BTC; „Tether Gold” -> XAUT, nu și USDT);
- numele care sunt și cuvinte obișnuite se caută doar cu majuscula lor („=Jupiter”, „=NEAR”) sau doar în
  context crypto („~OP”); câteva tickere crypto sunt și simboluri bursiere (CAKE, PUMP, STX, CVX, W) și cer și ele
  context crypto sau „$”;
- omonimele se exclud înainte de potrivire: firmele miniere („Gold Fields”, „TRX Gold”, „gold project”),
  bursa Nasdaq ca loc de listare („delisting from Nasdaq”, „(NASDAQ: OPHI)”), indicele australian „S&P/ASX”,
  agenția de rating „S&P downgrades”, sumele în valută („CHF 500 million”), „silver lining”;
- (rularea 08) Nasdaq ca gazdă de conferință, comunicatele de finanțare/explorare ale firmelor mici (mărfurile nu se
  leagă), firmele „<Nume> Gold (CVE: TSG)”, magazinul de aplicații ca loc de distribuție („to the Apple App Store”),
  comparațiile („Looks Like Apple”, „the Next Nvidia”), stablecoin-urile în euro, „supply/bakery chain” (nu e context
  crypto).
Fără informații din viitor: legarea folosește doar textul știrii.
"""
import re
from functools import lru_cache

# baza Kraken -> alias-uri. Litere mici = fără majuscule obligatorii; „=X” = exact cum e scris;
# „~X” = exact cum e scris și numai dacă titlul e despre crypto (sau are „$X”).
ALIAS = {
    # ---- crypto ----
    "AAVE": ["aave"], "ADA": ["cardano"], "ALGO": ["algorand"], "ALICE": ["my neighbor alice"],
    "APE": ["apecoin", "ape coin"], "APT": ["aptos"], "ARB": ["arbitrum"], "ARC": ["ai rig complex"],
    "ASTER": ["aster dex", "=Aster"], "ATOM": ["cosmos hub", "=Cosmos"], "AVAX": ["avalanche", "ava labs"],
    "AXS": ["axie infinity"], "BAT": ["basic attention token"], "BCH": ["bitcoin cash"], "BICO": ["biconomy"],
    "BIO": ["bio protocol"], "BNB": ["bnb chain", "binance coin"], "BOME": ["book of meme"], "BONK": ["bonk"],
    "BRETT": ["based brett"], "BTC": ["bitcoin", "btc", "xbt"], "C98": ["coin98"],
    "CAKE": ["pancakeswap"], "CATI": ["catizen"], "CFG": ["centrifuge"], "CFX": ["conflux"],
    "CHILLGUY": ["chill guy"], "CHZ": ["chiliz", "socios"], "COMP": ["compound finance", "compound protocol", "compound dao"],
    "COOKIE": ["cookie dao"], "CRO": ["cronos", "crypto.com"], "CRV": ["curve finance", "curve dao"],
    "CSPR": ["casper network", "casper labs"], "CTSI": ["cartesi"], "CVX": ["convex finance"], "DEXE": ["dexe"],
    "DOGE": ["dogecoin"], "DOT": ["polkadot"], "DYDX": ["dydx"], "EGLD": ["multiversx", "elrond"],
    "EIGEN": ["eigenlayer", "eigencloud"], "ENA": ["ethena", "usde"], "ENS": ["ethereum name service"],
    "ETC": ["ethereum classic"], "ETH": ["ethereum", "ether", "vitalik buterin", "vitalik"],
    "ETHFI": ["ether.fi", "etherfi"], "FARTCOIN": ["fartcoin"], "FET": ["fetch.ai", "asi alliance"],
    "FIL": ["filecoin"], "FLOKI": ["floki"], "FLOW": ["flow blockchain", "dapper labs"], "GALA": ["gala games"],
    "GOAT": ["goatseus maximus"], "GPS": ["goplus"], "GRT": ["~The Graph"], "HBAR": ["hedera", "hashgraph"],
    "HYPE": ["hyperliquid"], "ICP": ["internet computer", "dfinity"], "IMX": ["immutable x", "immutable zkevm"],
    "INJ": ["injective"], "IOTX": ["iotex"], "JASMY": ["jasmycoin", "jasmy"], "JTO": ["jito"],
    "JUP": ["=Jupiter"], "KAIA": ["kaia"], "KAITO": ["kaito"], "KAS": ["kaspa"], "LDO": ["lido"],
    "LINK": ["chainlink"], "LPT": ["livepeer"], "LTC": ["litecoin"],
    "LUNA2": ["terra luna", "terraform labs", "=LUNA"], "MANA": ["decentraland"],
    "MELANIA": ["melania coin", "melania memecoin"], "MEW": ["cat in a dogs world"], "MNT": ["~Mantle"],
    "MOG": ["mog coin"], "MON": ["monad"], "MOODENG": ["moo deng", "moodeng"], "MORPHO": ["morpho"],
    "MOVR": ["moonriver"], "NEAR": ["near protocol", "near foundation", "=NEAR"], "NEIRO": ["neiro"],
    "NIGHT": ["midnight network", "~NIGHT"], "NOT": ["notcoin"], "ONDO": ["ondo"], "OPEN": ["openledger"],
    "OP": ["optimism network", "optimism foundation", "op mainnet", "superchain", "~OP"],
    "PAXG": ["pax gold", "paxos gold"], "PENDLE": ["pendle"], "PENGU": ["pudgy penguins", "pengu"], "PEPE": ["pepe"],
    "POL": ["polygon", "matic"], "POPCAT": ["popcat"], "PORTAL": ["~PORTAL"], "PUMP": ["pump.fun", "pumpfun"],
    "PYTH": ["pyth network", "pyth"], "QNT": ["quant network", "overledger"], "QTUM": ["qtum"],
    "RAY": ["raydium"], "RENDER": ["render network", "=Render", "rndr"], "RIVER": ["~RIVER"],
    "ROSE": ["oasis network", "oasis protocol"], "RSR": ["reserve rights", "reserve protocol"], "RUNE": ["thorchain"],
    "SAGA": ["~SAGA"], "SAND": ["=The Sandbox"], "SEI": ["sei network", "=Sei"], "SHIB": ["shiba inu"],
    "SNX": ["synthetix"], "SOL": ["solana"], "SOON": ["soon network", "~SOON"], "SPK": ["spark protocol"],
    "SPX": ["spx6900"], "STRK": ["starknet", "starkware"], "STX": ["stacks network", "stacks blockchain"],
    "SUI": ["=Sui"], "SUPER": ["superverse"], "SUSHI": ["sushiswap"], "SYN": ["synapse protocol"],
    "SYRUP": ["maple finance"], "TAO": ["bittensor"], "TIA": ["celestia"], "TLM": ["alien worlds"], "TRB": ["tellor"],
    "TRUMP": ["official trump", "trump memecoin", "trump coin"], "TRX": ["tron", "justin sun"],
    "UNI": ["uniswap"], "USDT": ["tether"], "VIRTUAL": ["virtuals protocol", "virtuals"], "W": ["wormhole"],
    "WIF": ["dogwifhat"], "WLD": ["worldcoin", "tools for humanity"], "WLFI": ["world liberty financial", "world liberty"],
    "XLM": ["stellar lumens", "stellar network", "stellar development foundation"], "XMR": ["monero"],
    "XPL": ["plasma chain", "plasma network"], "XRP": ["xrp", "ripple"], "XTZ": ["tezos"], "YFI": ["yearn finance", "yearn"],
    "ZEC": ["zcash"], "ZEN": ["horizen"], "ZIG": ["zigchain"], "ZK": ["zksync"], "ZRO": ["layerzero"],
    "XAUT": ["tether gold"], "TON": ["toncoin"],
    # ---- acțiuni (xStocks) ----
    "AAPLX": ["apple", "iphone"], "AMZNX": ["amazon", "=AWS"], "COINX": ["coinbase"],
    "CRCLX": ["=Circle", "circle internet"], "GOOGLX": ["google", "alphabet", "waymo", "youtube", "deepmind"],
    "HOODX": ["robinhood"], "METAX": ["meta platforms", "=Meta", "facebook", "instagram", "whatsapp", "zuckerberg"],
    "MSTRX": ["microstrategy", "strategy inc", "saylor", "michael saylor"], "NVDAX": ["nvidia", "jensen huang"],
    "TSLAX": ["tesla"], "OPENAIX": ["openai", "chatgpt", "sam altman"], "SPCXX": ["spacex", "starlink"],
    "MSFTX": ["microsoft"],
    # (rularea 09) acțiunile listate pe Kraken fără „X” (perpetue pe acțiuni). Pe 8.12: SNDK 3,0 mil. USD volum în 24 h,
    # SKHY 1,0, SAMSUNG 0,7, NBIS/MRVL 0,4, INTC/MU 0,35 — niciuna nu avea alias-uri, deci nicio știre legată.
    # „AMD” numai cu majuscule (nu „wet AMD” = degenerescența maculară; vezi EXCLUDERI).
    "AMD": ["=AMD", "advanced micro devices", "lisa su"], "SNDK": ["sandisk"],
    "SKHY": ["sk hynix", "hynix"], "SAMSUNG": ["samsung electronics", "=Samsung"], "MRVL": ["marvell"],
    "INTC": ["=Intel", "intel corp", "intel corporation"], "MU": ["=Micron", "micron technology"],
    "PLTR": ["palantir"], "NBIS": ["nebius"],
    "EWY": ["kospi", "msci korea"], "EWZ": ["bovespa", "ibovespa", "msci brazil"],
    # Anthropic e listată (ANT) din 2026; pe Kraken ANTX. În 72 h: 16 titluri cu „Anthropic”, 1 legat (prin „(ANT)”).
    "ANTX": ["anthropic", "dario amodei"], "OURAX": ["oura ring", "=Oura"],
    # ---- indici, mărfuri, valute ----
    "SPYX": ["s&p 500", "s&p500", "s&p", "=SPX"], "QQQX": ["nasdaq 100", "nasdaq-100", "nasdaq composite", "nasdaq"],
    "US100": ["nasdaq 100", "nasdaq-100", "nasdaq composite", "nasdaq"],
    "GLDX": ["gold", "bullion", "spdr gold"], "XAU": ["gold", "bullion"],
    "XAG": ["silver"], "XCU": ["copper"],
    "BRENTOIL": ["brent", "crude", "oil", "opec", "opec+"], "WTIOIL": ["wti", "west texas", "crude", "oil", "opec", "opec+"],
    "NATGAS": ["natural gas", "natgas", "nat gas", "lng", "henry hub"],
    "EUR": ["euro", "eurozone", "euro zone", "ecb", "lagarde"],
    "GBP": ["sterling", "british pound", "bank of england", "=BoE", "=BOE"],
    "CHF": ["swiss franc", "swiss national bank", "=SNB"],
}
# „gold” se leagă de toate piețele cu același aur: XAU, XAUT, PAXG, GLDX.
for _b in ("XAUT", "PAXG"):
    ALIAS[_b] = ALIAS[_b] + ["gold", "bullion"]

# Firma Strategy (MSTR) apare în titluri ca „Strategy buys …” / „Strategy Buys the Dip” (verbul și cu majusculă) sau ca
# „Strategy” cu majusculă într-un titlu despre bitcoin („BlackRock, Coinbase and Strategy back …”, „Strategy’s STRC”);
# cuvântul „strategy” singur e obișnuit („trading strategy”, „split on strategy”), deci nu se leagă.
STRATEGY_RE = re.compile(r"(?<![A-Za-z])Strategy(?:’s|'s)?(?=\s+(?i:buys|bought|adds|acquires|purchases|sells|sold|reports|"
                         r"stock|shares|holds|now holds|raises|files|MSTR)\b)")
STRATEGY_MAJ = re.compile(r"(?<![A-Za-z])(?:(\w+)[\s-]+)?Strategy(?:’s|'s)?(?![A-Za-z])")
STRATEGY_CTX = re.compile(r"(?<![a-z0-9])(?:bitcoin|btc|saylor|mstr|strc|strk|strf|strd|stretch|treasury)(?![a-z0-9])",
                          re.I)
STRATEGY_GENERIC = {  # „Trading Strategy”, „A Bitcoin Strategy”, „on Strategy”: nu e firma
    "a", "an", "the", "this", "that", "my", "our", "your", "his", "her", "its", "their", "same", "new", "best", "simple",
    "trading", "investment", "investing", "bitcoin", "btc", "crypto", "exit", "entry", "dca", "hedging", "treasury",
    "winning", "long", "short", "term", "portfolio", "accumulation", "growth", "reserve", "on", "for", "of", "in",
    "with", "different", "smart", "key", "core", "ai", "national", "digital", "asset", "allocation", "income"}


def e_strategy(text: str, context: str = None) -> bool:
    """Firma Strategy (MSTRX) e numită în text; contextul bitcoin se poate lua din `context` (titlu + rezumat)."""
    if STRATEGY_RE.search(text):
        return True
    if not STRATEGY_CTX.search(text if context is None else context):
        return False
    for m in STRATEGY_MAJ.finditer(text):
        if (m.group(1) or "").lower() not in STRATEGY_GENERIC:
            return True
    return False


# „Nasdaq” singur e de obicei indicele („Nasdaq falls 1.5%”, „Where Will the Nasdaq Be in 2036?”), dar uneori firma sau
# bursa („Nasdaq, Morgan Stanley Back Blockchain Plan to Cut Settlement Costs”): în titlurile cu vocabular de firmă/bursă
# și fără niciun cuvânt de piață, „Nasdaq” nu se leagă de indice. „Nasdaq 100”/„Nasdaq Composite” se leagă oricum.
NASDAQ_FIRMA = re.compile(
    r"(?<![a-z0-9])(?:backs?|blockchain|tokeni[sz]\w*|settlement|clearing|ceo|president|operator|partner\w*|launch\w*|"
    r"files?|filing|seeks?|propos\w*|acquir\w*|unveil\w*|overnight|trading hours|23/5|24/5|rules?|"
    r"surveillance|venture\w*|private market|exchange)(?![a-z0-9])", re.I)
NASDAQ_INDICE = re.compile(
    r"(?<![a-z0-9])(?:falls?|fell|rises?|rose|gains?|gained|drops?|dropped|slides?|slid|slumps?|tumbles?|rall(?:y|ies|ied)|"
    r"surges?|jumps?|sinks?|lower|higher|record|futures|index(?:es)?|indices|bear(?:ish)?|bull(?:ish)?|correction|"
    r"sell-?off|rout|loss(?:es)?|clos(?:e|es|ed)|ends?|ended|points?|stocks?|tech|wall street|dow|djia|s\s?&\s?p|"
    r"rebounds?|nears|leads?|outperform\w*|underperform\w*|beat(?:s|ing)?|climbs?|plunges?|slips?|edges?|advances?|"
    r"declines?|retreat\w*|recover\w*|down|up|highs?|lows?|test)(?![a-z0-9])", re.I)

# Monede crypto al căror simbol se termină în X (nu sunt xStocks: AVAX nu e acțiunea „AVA”).
CRYPTO_CU_X = {"AVAX", "DYDX", "IOTX", "FLUX", "ZRX", "IMX", "SNX", "CFX", "CVX", "STX", "TRX", "SPX", "MINX", "ORDX",
               "BLUX", "SAFEX"}


def e_xstock(base: str) -> bool:
    """AAPLX, NVDAX, QQQX… (acțiunea + „X” pe Kraken); nu AVAX, DYDX, IOTX."""
    b = (base or "").upper()
    return len(b) > 3 and b.endswith("X") and b not in CRYPTO_CU_X

# Tickere crypto care sunt și simboluri bursiere sau cuvinte în majuscule: cer context crypto sau „$”.
TICKER_CU_CONTEXT = {"CAKE", "PUMP", "STX", "CVX", "OP", "NIGHT", "SOON", "RIVER", "PORTAL", "SAGA", "COMP", "OPEN",
                     "SUPER", "GRASS", "FLOW", "BIO", "ARC", "MON", "GPS", "GALA", "COOKIE", "TURBO", "ENS", "APE",
                     "DASH", "CRO", "MNT", "TRUMP", "MELANIA", "SYRUP", "SPK", "ZIG", "OPN", "NOT"}

CONTEXT_CRYPTO = re.compile(
    r"(?<![a-z0-9])(crypto\w*|token\w*|coin\w*|blockchain\w*|defi|web3|airdrop\w*|memecoin\w*|staking|stablecoin\w*|"
    r"bitcoin|ethereum|solana|altcoin\w*|nfts?|dex|onchain|on-chain|mainnet|testnet|protocol|wallets?|binance|kraken|"
    r"bybit|okx|upbit|bithumb|hyperliquid|layer[- ]?2|dao|tvl|perps?|whales?|exchanges?|listing|delisting|chain|"
    r"liquidations?|longs?|shorts?|rally|price)(?![a-z0-9])", re.I)

# (rularea 29) Firmele cu piață pe Kraken (xStocks și acțiunile fără „X”), pentru regula „fost angajat”.
_FIRME_RE = (r"(?:apple|google|alphabet|amazon|aws|meta|facebook|microsoft|nvidia|tesla|coinbase|robinhood|palantir|"
             r"intel|amd|openai|anthropic|spacex|circle|micron|samsung|sandisk|marvell|nebius|microstrategy|strategy)")
# (rularea 29) Pentru regula „bursa ca loc al transferului”: verbul transferului și activul mutat.
_TRANSFER_RE = (r"(?<![a-z0-9])(?:mov(?:e|es|ed|ing)|sen(?:t|ds?|ding)|transferr?(?:s|ed|ing)?|deposit(?:s|ed|ing)?|"
                r"withdr(?:aw|aws|awn|ew|awing)|flow(?:s|ed|ing)?)(?![a-z0-9])")
_ACTIV_RE = (r"(?:\$\s?\d[\d,.]*(?:\s*(?:[kmb]|million|billion))?(?![a-z0-9])|(?<![a-z0-9])(?:\d[\d,.]*\s*)?"
             r"(?:bitcoins?|btc|ethereum|eth|ether|usdc|usdt|stablecoins?|tokens?|xrp|sol)(?![a-z0-9]))")

# Omonime: zonele de text care NU sunt despre piață. O potrivire care cade într-o astfel de zonă se ignoră.
# (rularea 29) Dacă regula are grupul numit „z”, zona e numai grupul (ex. numele bursei din „moves to Coinbase”),
# nu toată potrivirea: celelalte piețe din potrivire (moneda mutată) rămân legate.
EXCLUDERI = [re.compile(p, re.I) for p in (
    # firme și proiecte miniere (nu prețul aurului/argintului/cuprului)
    r"(?<![a-z0-9])(?:gold|silver|copper)[\s-]+(?:mines?|miners?|mining|projects?|fields|deposits?|drilling|resources|"
    r"corp(?:oration)?|inc|ltd|limited|exploration|royalt(?:y|ies)|producers?|medals?|standard|cards?|coast|"
    r"stream(?:ing)?|reserves? estimate|bars? found|rush|tier|sponsors?|level)(?![a-z0-9])",
    r"(?<![a-z0-9])(?:trx|western|vista|kinross|barrick|newmont|agnico|iamgold|sibanye|harmony|anglogold|eldorado|"
    r"endeavour|centerra|kirkland|osisko|wheaton|royal|b2|equinox|first majestic|pan american|hecla|"
    r"northern star|evolution|perseus|ramelius)\s+(?:gold|silver|copper|mining|resources)(?![a-z0-9])",
    r"(?<![a-z0-9])(?:silver\s+(?:lining|bullet|lake|screen|spoon|medal|surfer|tsunami)|silvergate)(?![a-z0-9])",
    r"(?<![a-z0-9])(?:olive|palm|essential|cooking|crude palm|fish|motor)\s+oil(?![a-z0-9])",
    # (rularea 16) cuprul din cablurile centrelor de date: „Extend Copper Reach for AI Infrastructure”, „broadening
    # beyond copper”, „stretch copper in AI data centers”: tehnologie de conectare, nu prețul cuprului
    r"(?<![a-z0-9])(?:copper\s+(?:reach|cables?|cabling|interconnects?|wiring|backplanes?|connections?|links?|traces?)|"
    r"(?:beyond|replac(?:e|es|ing)|stretch(?:es|ing)?|extends?|extending)\s+copper)(?![a-z0-9])",
    r"(?<![a-z0-9])oil\s+(?:painting|change|spill cleanup)(?![a-z0-9])",
    # Nasdaq/NYSE ca bursă de listare, nu indicele
    r"(?:NYSE(?:\s+American|\s+Arca)?|NASDAQ|Nasdaq|AMEX|TSXV?|ASX|OTC(?:QB|QX)?|LSE|AIM|CSE|NYSEAMERICAN|NEO)\s*:\s*\$?[A-Za-z.]{1,8}",
    r"(?<![a-z0-9])(?:on|from|to|onto|joins)\s+(?:the\s+)?nasdaq(?!\s*(?:-|\s)?(?:100|composite|index))(?![a-z0-9])",
    r"(?<![a-z0-9])nasdaq[\s-]+(?:listed|listing|listings|notice|notices|compliance|ventures|inc|stockholm|nordic|"
    r"copenhagen|helsinki|london|exchange|rules?|delisting|deficiency|private market|ticker|global select|capital market|"
    r"and nyse|hearing|panel|minimum)(?![a-z0-9])",
    r"(?<![a-z0-9])nyse\s+and\s+nasdaq(?![a-z0-9])",
    r"(?<![a-z0-9])nasdaq\s+and\s+(?:the\s+)?nyse(?:\s+arca)?(?![a-z0-9])",
    r"\(\s*[A-Z.]{1,6}\s*:\s*NASDAQ\s*\)",  # „( NVDA : NASDAQ )”: bursa de listare
    # S&P: indicele australian/canadian/indian și agenția de rating
    r"s&p\s*/\s*(?:asx|tsx|bse|nzx|jse)[\w\s]{0,6}",
    r"(?<![a-z0-9])s&p\s+(?:global|ratings?|downgrades?|upgrades?|cuts|raises|affirms|assigns|revises|lowers|"
    r"places|puts|bse|asx|tsx)(?![a-z0-9])",
    r"(?<![a-z0-9])standard\s*(?:&|and)\s*poor",
    # (rularea 26) S&P ca firmă: „Kalshi and S&P Dow Jones Indices launch …”, „S&P DJI and Kalshi …”, „…, S&P economist
    # says”, „… After S&P Deal on Canton”: nu indicele S&P 500
    r"(?<![a-z0-9])s&p\s+(?:dow\s+jones(?:\s+indices)?|dji|economists?|analysts?|strategists?|deals?|kensho|"
    r"capital\s+iq|market\s+intelligence|platts|mobility)(?![a-z0-9])",
    # (rularea 26) „S&P 500” ca descriere a unei companii: „Broadridge … claiming S&P 500 first”, „Charter’s stock is
    # leading S&P 500 gainers”, „the Second-Best Performing S&P 500 Stock”, „Nvidia took Enron’s place on the S&P 500”
    r"(?<![a-z0-9])s&p\s*500\s+(?:firsts?|company|member|constituent|component|stock|firm|name|inclusion|addition|"
    r"gainers?|losers?|decliners?|advancers?|laggards?|leaderboard)(?![a-z0-9])",
    r"(?<![a-z0-9])(?:place|spot|seat|slot|inclusion|addition|added|join(?:s|ed|ing)?|promot(?:ed|ion))\s+"
    r"(?:(?:in|on|to|into)\s+)?(?:the\s+)?s&p\s*500(?:\s+index)?(?![a-z0-9])",
    # (rularea 26) „S&P 500” ca termen de comparație al unei acțiuni: „$1,000 in the S&P 500? Just $3,324”,
    # „5.7x What the S&P 500 Did”, „…, While the S&P 500 Turned It Into About $21,500”
    r"\$\s?[\d,.]+\s*(?:k|million|billion)?\s+(?:invested\s+)?in\s+the\s+s&p\s*500(?![a-z0-9])",
    r"(?<![a-z0-9])what\s+the\s+s&p\s*500\s+did(?![a-z0-9])",
    r"(?<![a-z0-9])(?:while|whereas)\s+the\s+s&p\s*500\s+(?:turned|grew|returned|gained|made|did)(?![a-z0-9])",
    # (rularea 26) chatbotul ca autor al unei prognoze de preț: „ChatGPT Sees XRP at $1.05 by June 2027”, „We Asked
    # ChatGPT if Ethereum Can Reach $3,000”: nu e știre despre OpenAI (piața prognozată rămâne legată)
    r"(?<![a-z0-9])(?:(?:we|i)\s+asked|asking|asks?|asked|according\s+to)\s+(?:the\s+)?chatgpt(?:\s+ai)?(?![a-z0-9])",
    r"(?<![a-z0-9])chatgpt(?:\s*-?\s*\d[\w.]*)?(?:\s+ai)?(?:'s|’s)?\s+(?:predicts?|predictions?|forecasts?|"
    r"price\s+(?:predictions?|targets?|forecasts?))(?![a-z0-9])",
    r"(?<![a-z0-9])chatgpt(?:\s*-?\s*\d[\w.]*)?(?:\s+ai)?(?=\s+(?:sees|expects|picks|projects|says|thinks|targets)\s+"
    r"[^.!?]{0,60}?(?:\$\s?\d|prices?(?![a-z0-9])))",  # zona = numai „ChatGPT”: moneda prognozată rămâne legată
    # (rularea 21) zăcământul „Tesla” al Eldorado Gold: „… Inaugural Inferred Mineral Resource at Tesla” (10.12)
    r"(?<![a-z0-9])(?:mineral\s+resources?|mineral\s+reserves?|deposits?|projects?|property|prospects?|mines?|claims?|"
    r"drill(?:ing)?|exploration)\s+(?:at|on)\s+(?:the\s+)?tesla(?:\s+(?:project|property|deposit|zone))?(?![a-z0-9])",
    # sume în valută („CHF 500 million”, „EUR 2bn”) nu sunt știri despre valută
    r"(?<![A-Za-z0-9])(?:CHF|EUR|GBP|USD|SFr)\s?\$?\d",
    # alte omonime frecvente
    r"(?<![a-z0-9])(?:big apple|apple watch(?:es)?\s+for\s+kids|amazon\s+(?:rainforest|basin|river|forest)|"
    r"full circle|inner circle|circle k|white circle|meta-\w+|euro\s+stoxx|euro\s+\d{4}|eurovision|brent\s+(?:council|cross)|"
    r"tron:\s*ares|tether(?:ed|ing))(?![a-z0-9])",
    # rezultate de foraj: „196 g/t gold”, „visible gold”
    r"g\s*/\s*t\s+(?:gold|silver|au|ag)|visible\s+gold|gold\s+intercepts?|gold\s+equivalent",
    # (rularea 08) proiecte și acțiuni miniere: „Copper - Gold Development Projects”, „copper stocks tumble”,
    # producția unei mine: „delivers 70,131 ounces of gold”
    r"(?<![a-z0-9])(?:copper|gold|silver)(?:\s*-\s*(?:gold|copper|silver))?[\s-]+(?:development|exploration)[\s-]+"
    r"(?:projects?|assets?|properties|property|stage)(?![a-z0-9])",
    r"(?<![a-z0-9])(?:copper|gold|silver)\s*-\s*(?:gold|copper|silver)[\s-]+(?:projects?|deposits?|porphyry|mines?|"
    r"properties|property|system|discovery|prospects?)(?![a-z0-9])",
    r"(?<![a-z0-9])(?:gold|silver|copper|uranium|oil)[\s-]+(?:stocks|equities|juniors?|explorers?|developers?|"
    r"properties|property|claims?|prospects?|porphyry)(?![a-z0-9])",
    r"(?<![a-z0-9])(?:delivers?|delivered|produced?|produces|production of|pours?|poured|sold)\s+[\d\s,.]*"
    r"(?:k?oz|moz|ounces)\s+(?:of\s+)?(?:gold|silver)(?![a-z0-9])",
    # (rularea 08) Nasdaq ca gazdă a unei conferințe: „at 55th annual Nasdaq London investor conference”
    r"(?<![a-z0-9])nasdaq(?:\s+[\w'’-]+){0,4}?\s+(?:investor\s+|investment\s+|healthcare\s+)?conference(?![a-z0-9])",
    # (rularea 08) magazinul de aplicații ca loc de distribuție: „Takes … to the Apple App Store”, „on Google Play”
    r"(?<![a-z0-9])(?:on|to|in|via|from|through|onto|and)\s+(?:the\s+)?(?:apple\s+)?app\s+store(?![a-z0-9])",
    r"(?<![a-z0-9])(?:on|to|in|via|from|through|onto|and)\s+(?:the\s+)?google\s+play(?:\s+store)?(?![a-z0-9])",
    # (rularea 08) comparații: „Micron Looks ‘Eerily’ Like Apple”, „the Next Nvidia”, „behave more like gold”
    r"(?<![a-z0-9])(?:looks?|looking|behaves?|behaving|acts?|acting|trades?|trading|more|eerily|just|much|feels?)"
    r"[\s'’‘\"]+like\s+(?:an?\s+|the\s+)?(?:apple|nvidia|tesla|amazon|google|meta|microsoft|coinbase|gold|bitcoin|"
    r"ethereum|palantir|micron|intel|amd|samsung|sandisk)(?![a-z0-9])",
    r"(?<![a-z0-9])(?:the|another|a)\s+next\s+(?:apple|nvidia|tesla|amazon|google|meta|microsoft|coinbase|"
    r"bitcoin|ethereum|solana|xrp|palantir|micron|intel|amd|sandisk)(?![a-z0-9])",
    # (rularea 09) „wet AMD” / „AMD drug” = degenerescența maculară legată de vârstă, nu firma AMD
    r"(?<![a-z0-9])(?:wet|dry|neovascular|exudative|nonexudative|non-exudative)[\s-]+amd(?![a-z0-9])",
    r"(?<![a-z0-9])amd\s+(?:drugs?|therapy|therapies|treatments?|patients?|trial)(?![a-z0-9])",
    # (rularea 09) „Forget NVIDIA. 3 Reasons This Storage Giant …”: titlul e despre altă acțiune
    r"(?<![a-z0-9])forget\s+(?:about\s+)?(?:apple|nvidia|tesla|amazon|google|alphabet|meta|microsoft|coinbase|"
    r"palantir|amd|intel|micron|bitcoin|ethereum|solana|xrp|gold)(?![a-z0-9])",
    # „Not Nvidia. Not Micron. This AI Chip Stock …”: numele urmat de punct e exclus, nu subiectul
    r"(?<![a-z0-9])not\s+(?:apple|nvidia|tesla|amazon|google|alphabet|meta|microsoft|coinbase|palantir|amd|intel|"
    r"micron|bitcoin|ethereum|solana|xrp|gold)\s*[.,;:!]",
    # (rularea 09) firmele-soră Samsung (alte acțiuni decât Samsung Electronics)
    r"(?<![a-z0-9])samsung[\s-]+(?:electro[\s-]*mechanics|sdi|biologics|c\s*&\s*t|heavy|life|fire|securities|"
    r"engineering|sds|card)(?![a-z0-9])",
    # (rularea 09) comunicatele partenerilor: „Vaisala Xweather Collaborates with NVIDIA”, „Integration for NVIDIA
    # OpenShell”, „Built on NVIDIA cuDF”, „Powered by NVIDIA Physical AI”, „access to NVIDIA B200”, „at NVIDIA GTC”.
    # Firma care anunță e alta; numele mare e partenerul sau platforma. (Titlurile care încep cu numele rămân legate:
    # „Nvidia partners with …”.)
    r"(?<![a-z0-9])(?:collaborat(?:e|es|ed|ing|ion)|partnership|partners|partnering|teams?|teamed|teaming|integrat(?:es|ed|ing|ion)|"
    r"alliance|works|working|engineering\s+collaboration)(?:\s+[\w-]+){0,3}?\s+(?:with|for|into)\s+(?:the\s+)?"
    r"(?:nvidia|microsoft|google(?:\s+cloud)?|amazon(?:\s+web\s+services)?|aws|openai|anthropic|meta|intel|amd|"
    r"palantir|samsung)(?![a-z0-9])",
    r"(?<![a-z0-9])(?:built|runs?|running|available|deployed|based)\s+on\s+(?:the\s+)?"
    r"(?:nvidia|google\s+cloud|aws|microsoft\s+azure|amd)(?![a-z0-9])",
    r"(?<![a-z0-9])(?:powered|accelerated)\s+by\s+(?:nvidia|amd|intel)(?![a-z0-9])",
    r"(?<![a-z0-9])(?:nvidia|amd|intel)[\s-]+(?:powered|accelerated|certified|based)(?![a-z0-9])",
    r"(?<![a-z0-9])(?:support|integration|access)\s+(?:for|to)\s+(?:the\s+)?(?:nvidia|google(?:'s|’s)?|amd|intel)(?![a-z0-9])",
    r"(?<![a-z0-9])at\s+(?:nvidia\s+gtc|aws\s+re:?invent|google\s+(?:i/o|cloud\s+next)|microsoft\s+(?:build|ignite))",
    r"(?<![a-z0-9])nvidia\s+inception(?![a-z0-9])",
    # (rularea 16) firma care anunță folosește tehnologia NVIDIA: „collaborate on RAN Digital Twin using NVIDIA
    # technology”, „Adopts NVIDIA Alpamayo”, „Scale Agentic AI … with NVIDIA Nemotron”
    r"(?<![a-z0-9])(?:using|uses|adopts?|adopting|leverag(?:es|ing)|deploys|deploying|featuring|with)\s+(?:the\s+)?"
    r"nvidia(?:'s|’s)?\s+(?:technology|technologies|alpamayo|nemotron|omniverse|cosmos|isaac|jetson|nim|dynamo|clara|"
    r"holoscan|metropolis|ai\s+enterprise|accelerated\s+computing|riva|maxine|morpheus|cuopt|aerial)(?![a-z0-9])",
    # (rularea 09) rapoartele de piață („… Market Forecast to Grow … Profiling Arista, Cisco, NVIDIA”): lista de firme
    r"(?<![a-z0-9])(?:profiling|key\s+(?:players|companies|vendors)|companies\s+profiled|major\s+players)\b.*$",
    # (rularea 08) stablecoin-urile în euro nu sunt știri despre cursul EUR/USD: „euro stablecoin EURqi”
    r"(?<![a-z0-9])euro[\s-]+(?:backed\s+|pegged\s+|denominated\s+|based\s+)?stablecoins?(?![a-z0-9])",
    r"(?<![a-z0-9])euro[\s-]+(?:backed|pegged|denominated)(?![a-z0-9])",
    r"(?<![a-z0-9])stablecoins?\s+(?:pegged|tied|linked)\s+to\s+(?:the\s+)?euro(?![a-z0-9])",
    r"(?<![a-z0-9])digital\s+euro(?![a-z0-9])",
    # (rularea 29) Bursa ca LOC, nu ca subiect. Zona e numai numele bursei (grupul „z”, vezi `zone_excluse`), deci
    # moneda mutată rămâne legată. Citite toate cele 90 de legături COINX (8–10.12): 11 greșite, de trei feluri.
    # (a) locul unui transfer: „3,639 Bitcoin worth $170M moved to Coinbase Institutional”, „4,836 Bitcoin … moves from
    # Coinbase to unknown wallet”, „Ireland reportedly moves 500 Bitcoin from seized drug stash to Coinbase Prime”,
    # „Another $24M of … 'Lost' Bitcoin Moves to Coinbase” (×2). „Coinbase moves 100 million USDC …” rămâne legat
    # (Coinbase e subiectul), la fel „From Coinbase to Bitcoin Devs, Crypto Gears Up …” (fără verb de transfer).
    # Regula cere și un activ mutat (sumă, BTC, USDC, tokenuri…) înaintea verbului sau între verb și bursă, ca „SEC sends
    # Wells notice to Coinbase” sau „SEC withdraws from Coinbase case” să rămână legate.
    r"(?:" + _ACTIV_RE + r"[^!?;]{0,60}?" + _TRANSFER_RE + r"|" + _TRANSFER_RE + r"[^!?;]{0,60}?" + _ACTIV_RE + r")"
    r"[^!?;]{0,60}?(?<![a-z0-9])(?:to|into|onto|from|off|out\s+of)\s+(?P<z>(?:coinbase|robinhood)(?:\s+(?:prime|"
    r"institutional|custody|pro|exchange|(?:hot\s+|cold\s+)?wallets?))?)(?![a-z0-9])",
    # (b) creditorul: „Bitcoin Treasury Firm Sells 28% of Its BTC to Escape Coinbase Debt”, „… to clear Coinbase debt”,
    # „… to Repay Coinbase Loan” (×2): știrea e despre firma care vinde, nu despre Coinbase
    r"(?<![a-z0-9])(?:repay(?:s|ing|ment\s+of)?|clear(?:s|ing)?|escape|settle(?:s|d)?|pay(?:s|ing)?\s+(?:off|down|back)|"
    r"refinanc(?:e|es|ed|ing)|reduc(?:e|es|ed|ing)|cut(?:s|ting)?)\s+(?:(?:its|the|a|their)\s+)?(?P<z>coinbase)"
    r"(?:'s|’s)?\s+(?:debt|loans?|credit\s+(?:line|facility)|borrowings?)(?![a-z0-9])",
    # (c) indicatorul de preț al bitcoinului: „U.S. Bitcoin Selling Extends Record 77-day Coinbase Discount”, „CFTC Data
    # Show Split Bitcoin ( BTC ) Futures Positions and Coinbase Discount” (Coinbase Premium Index = BTC, nu COIN)
    r"(?<![a-z0-9])(?P<z>coinbase)\s+(?:premium|discount)(?:\s+(?:index|gap))?(?![a-z0-9])",
    # (rularea 29) fostul angajat: „Intellicheck adds ex-Google, Meta executive to its board”, „… Appoints Former Google
    # Privacy and Data Protection Executive …”, „… Appoints Former Tesla Korea Sales Executive as Co-CEO”, „Former Apple
    # Executive … Elected to Cineverse Board”: știrea e despre altă firmă. „Nvidia … investigates ex-sales chief” rămâne.
    r"(?<![a-z0-9])(?:former|ex)[\s-]+(?P<z>" + _FIRME_RE + r"(?:\s*(?:,|and|&)\s*" + _FIRME_RE + r")*)"
    r"(?=(?:'s|’s)?\s+(?:[\w&-]+\s+){0,5}?(?:executives?|execs?|ceo|cfo|cto|coo|cmo|president|vp|director|chief|head|"
    r"engineers?|employees?|staff(?:ers)?|researchers?|scientists?|managers?|leaders?|officials?|designers?|veterans?|"
    r"alumni|lawyers?|counsel|board\s+members?)(?![a-z0-9]))",
    # (rularea 29) rapoartele de piață cu lista firmelor la sfârșit: „… Market Report 2027-2037 Profiles Cloudflare,
    # Google, IBM & 59 Other Key Players”, „… Market 2026-2031 Featuring Profiles of Microsoft, Google, … & 14 Other Key
    # Players”, „… Market 2026-2031 Featuring Google, Clarifai, …, NVIDIA & Other Key Players”. („Profiling …” era deja.)
    r"(?<![a-z0-9])(?:profil(?:ing|es)(?:\s+of)?|featuring(?:\s+profiles\s+of)?)\s+[^!?]{0,250}?(?:other\s+)?"
    r"key\s+(?:players|companies|vendors)(?![a-z0-9]).*$",
    # (rularea 29) REIT-ul Apple Hospitality (APLE): „BofA lifts Pebblebrook, Apple Hospitality ratings …”
    r"(?<![a-z0-9])apple\s+hospitality(?:\s+reit)?(?![a-z0-9])",
    # (rularea 31) Nasdaq ca BURSĂ / OPERATOR (firma Nasdaq Inc.), nu indicele QQQ / US100. Zona e numai „Nasdaq”, deci
    # celelalte piețe din titlu rămân legate. Pe memoria 8–10.12 erau legate de QQQX și US100: „Nasdaq's tokenized stock
    # market gets 2027 launch target …”, „Nasdaq Tokenized Stocks Plan …”, „Nasdaq Sets 2027 Date for Tokenized Stocks”,
    # „Nasdaq steps up tokenization push …”, „Nasdaq and Cboe unveil new plans …”, „Nasdaq, Cboe accelerate …”, „NYSE
    # picks Clear Street … in race with Nasdaq”, „Nasdaq Leads Investment in Seturion …”, „Nasdaq Takes Stock of a
    # Blockbuster Year for IPOs”, „Five US states urge Nasdaq, FTSE Russell to delay …”. (Regula veche NASDAQ_FIRMA nu
    # le prindea: „stock”, „stocks”, „launch target” sunt și cuvinte de indice.) „Nasdaq-100” / „Nasdaq 100” /
    # „Nasdaq Composite” rămân legate oricum.
    r"(?<![a-z0-9])(?P<z>nasdaq)(?:'s|’s)?(?!\s*(?:-|\s)?(?:100|composite|index|futures))(?:\s+[\w'’-]+){0,5}?\s+"
    r"tokeni[sz]\w*(?![a-z0-9])",
    r"(?<![a-z0-9])(?P<z>nasdaq)\s*(?:,|and|&)\s*(?:the\s+)?(?:cboe|cme|ice|lseg|deutsche\s+b[öo]rse|"
    r"morgan\s+stanley|ftse\s+russell|dtcc)(?![a-z0-9])",
    r"(?<![a-z0-9])(?:race|rivalry|competition|competes?|competing|battle)\s+(?:with|against)\s+(?P<z>nasdaq)"
    r"(?!\s*(?:-|\s)?(?:100|composite|index))(?![a-z0-9])",
    r"(?<![a-z0-9])(?:urges?|urging|asks?|asking|petitions?)\s+(?P<z>nasdaq)(?!\s*(?:-|\s)?(?:100|composite))"
    r"(?![a-z0-9])",
    r"(?<![a-z0-9])(?P<z>nasdaq)(?:\s+ventures)?\s+(?:leads?|led|co-leads?|joins?)\s+(?:a\s+|the\s+)?(?:[\w$.-]+\s+)?"
    r"(?:investments?|funding|round|financing|raise|series\s+[a-z])(?![a-z0-9])",
    r"(?<![a-z0-9])(?P<z>nasdaq)(?:'s|’s)?\s+(?:takes\s+stock\s+of|ipo\s+(?:market|pipeline|calendar|year))(?![a-z0-9])",
    # (rularea 31) sume în dolari australieni/americani scrise „$US100”, „US$100”: „Wall St dips as oil hovers near
    # $US100 on Iran tensions” se lega de US100 (indicele Nasdaq) prin simbolul „US100”
    r"(?:(?<![a-z0-9])\$\s?us|(?<![a-z0-9])us\s?\$)\s?\d[\d,.]*(?![a-z0-9])",
    # (rularea 31) foștii angajați fără „former”: „Palantir alums hit $1.35B valuation …”, „Palantir alums’ startup
    # Conduct raises $100M …”, „Tesla Supercharging veterans raise $20M …”: firma nouă e subiectul, nu Palantir/Tesla.
    # „Bitcoin Veterans Selling …” rămâne legat (bitcoin nu e firmă), la fel „Veteran Bank … Micron” (veteranul e banca).
    r"(?<![a-z0-9])(?P<z>" + _FIRME_RE + r")(?:'s|’s)?(?:\s+[\w-]+){0,2}?\s+(?:alums?|alumni|alumnae|veterans?)"
    r"(?:'|’)?(?![a-z0-9])",
)] + [re.compile(p) for p in (
    # (rularea 08) firmă cu simbol bursier după nume: „TriStar Gold ( CVE : TSG )”, „Tourmaline Oil ( OTCMKTS : TRMLF )”
    r"(?:[A-Z][A-Za-z&.'’-]+\s+){1,3}(?:Gold|Silver|Copper|Oil|Gas|Petroleum)\s*\(\s*(?:[A-Z][A-Z-]*\s*:\s*\$?[A-Z.]{1,8}|"
    r"[A-Z.]{1,8}\s*:\s*[A-Z][A-Z-]*)\s*\)",
    # (rularea 08) firmă numită „Gold <Nume>” urmată de un verb de comunicat: „Gold Runner launches …”
    r"(?<![A-Za-z])(?:Gold|Silver|Copper)\s+[A-Z][a-z]{2,}(?:\s+[A-Z][a-z]+)?(?=\s+(?i:launches|announces|reports|closes|"
    r"completes|files|receives|appoints|signs|secures|acquires|commences|intersects|drills|grants|enters|begins|"
    r"provides|expands|extends|upsizes|ups)\b)",
    # companii miniere numite „<Nume> Gold …” („Banyan Gold Announces …”, „Southern Cross Gold Consolidated Ltd.”)
    r"(?:[A-Z][A-Za-z&.'’-]+\s+){1,3}(?:Gold|Silver|Copper)(?:\s+(?:Corp(?:oration)?\.?|Consolidated|Ltd\.?|Limited|Inc\.?|"
    r"Mining|Mines|Resources|Royalty|Fields|Exploration|Group|Holdings|Company|Co\.))?(?=\s+(?:Announces|Corp|Corporation|"
    r"Consolidated|Ltd|Limited|Inc|Reports|Files|Mining|Mines|Resources|Intersects|Drills|Closes|Completes|Provides|"
    r"Receives|Commences|Grants|Appoints|Enters|Signs|Secures|Acquires|Updates|Begins|Ups|Agrees|Discovers|Identifies|"
    r"Outlines|Releases)\b)",
    # (rularea 16) „Boreal Gold to acquire Cameco’s NPI …”: firma „<Nume> Gold” urmată de „to acquire/buy/sell…”
    r"(?:[A-Z][A-Za-z&.'’-]+\s+){1,3}(?:Gold|Silver|Copper)(?=\s+(?i:to\s+(?:acquire|buy|sell|merge|purchase|raise|"
    r"list|combine|spin\s+out|commence|begin|start\s+drilling|drill))\b)",
    # (rularea 16) rezultate de foraj: „Southern Cross Gold Hits 196 g / t Gold”, „X Copper Intersects 120 m of …”
    r"(?:[A-Z][A-Za-z&.'’-]+\s+){1,3}(?:Gold|Silver|Copper)(?=\s+(?i:hits|intersects|drills|cuts|returns)\s+[\d.,\s]+"
    r"(?i:m\b|metres|meters|g\s*/\s*t|%|ounces|oz))",
)]


def _forma(a: str):
    """Alias -> (text, fără majuscule obligatorii, cere context crypto)."""
    if a.startswith("~"):
        return a[1:], False, True
    if a.startswith("="):
        return a[1:], False, False
    return a, True, False


@lru_cache(maxsize=16)
def _compileaza(baze: frozenset):
    ci, cs = {}, {}
    for base, lst in ALIAS.items():
        if base not in baze:
            continue
        for a in lst:
            t, insens, ctx = _forma(a)
            d = ci if insens else cs
            key = t.lower() if insens else t
            d.setdefault(key, [set(), ctx])
            d[key][0].add(base)
            d[key][1] = d[key][1] or ctx

    def rx(d, flags):
        if not d:
            return None
        alts = sorted(d, key=len, reverse=True)  # cea mai lungă formă câștigă
        return re.compile(r"(?<![A-Za-z0-9])(" + "|".join(re.escape(a) for a in alts) + r")(?![A-Za-z0-9])", flags)

    return rx(ci, re.I), ci, rx(cs, 0), cs


def zone_excluse(text: str) -> list:
    z = []
    for rx in EXCLUDERI:
        g = "z" if "z" in rx.groupindex else 0
        z.extend(m.span(g) for m in rx.finditer(text))
    return z


def _in_zona(span, zone) -> bool:
    a, b = span
    return any(x <= a and b <= y for x, y in zone)


# (rularea 08) „chain” e context crypto, dar nu în „supply chain”, „bakery chain”, „chain stores”.
LANT_NECRYPTO = re.compile(
    r"(?<![a-z0-9])(?:(?:supply|value|cold|food|restaurant|bakery|hotel|retail|grocery|coffee|pharmacy|drugstore|"
    r"fast[\s-]?food|store|supermarket|burger|pizza|fitness|gym|department[\s-]store|discount|convenience)[\s-]+chains?|"
    r"chain\s+(?:stores?|restaurants?|of\s+(?:stores|restaurants|hotels|command|events|custody)))(?![a-z0-9])", re.I)

# (rularea 08) Comunicatele de finanțare ale firmelor mici („Gold Runner launches $1M private placement at $0.35 per
# unit”, „Western Gold ups private placement … for drilling”) nu sunt știri despre prețul mărfii: în titlurile cu
# vocabular de finanțare/explorare, numele mărfurilor nu se leagă (celelalte piețe, da).
FINANTARE_RE = re.compile(
    r"(?<![a-z0-9])(?:private\s+placements?|flow[\s-]+through|non[\s-]?brokered|brokered|bought\s+deal|per\s+unit|"
    r"units?\s+at\s+\$|warrants?|drill(?:ing)?\s+(?:program(?:me)?|results?|holes?)|assays?|ni\s*43[\s-]*101|"
    r"mineral\s+resources?\s+estimate|feasibility\s+study|preliminary\s+economic\s+assessment)(?![a-z0-9])", re.I)
ALIAS_MARFURI = {"gold", "bullion", "silver", "copper", "oil", "crude", "brent", "wti", "west texas", "natural gas",
                 "natgas", "nat gas", "lng", "henry hub"}


def are_context_crypto(text: str) -> bool:
    return CONTEXT_CRYPTO.search(LANT_NECRYPTO.sub(" ", text or "")) is not None


def baze_din_text(text: str, baze, zone=None, context: str = None) -> set:
    """Bazele Kraken (din `baze`) numite în text prin alias-uri. `baze`: mulțimea bazelor disponibile.
    `context` (titlu + rezumat): doar pentru confirmarea contextului crypto/bitcoin; piețele se caută numai în `text`."""
    baze = frozenset(baze)
    if not text or not baze:
        return set()
    rci, dci, rcs, dcs = _compileaza(baze)
    zone = zone_excluse(text) if zone is None else zone
    ctx = None
    finantare = FINANTARE_RE.search(text) is not None
    gasite = set()
    for rx, d, low in ((rci, dci, True), (rcs, dcs, False)):
        if rx is None:
            continue
        for m in rx.finditer(text):
            if _in_zona(m.span(), zone):
                continue
            key = m.group(1).lower() if low else m.group(1)
            ent = d.get(key)
            if ent is None:
                continue
            if finantare and low and key in ALIAS_MARFURI:
                continue  # comunicat de finanțare/explorare al unei firme, nu prețul mărfii
            if ent[1]:
                if ctx is None:
                    ctx = are_context_crypto(text if context is None else context)
                if not ctx:
                    continue
            if key == "nasdaq" and NASDAQ_FIRMA.search(text) and not NASDAQ_INDICE.search(text):
                continue  # firma sau bursa Nasdaq, nu indicele
            gasite |= ent[0]
    if "MSTRX" in baze and e_strategy(text, context):
        gasite.add("MSTRX")
    return gasite


_CASHTAG = re.compile(r"(?<![A-Za-z0-9])\$([A-Za-z][A-Za-z0-9]{0,9})(?![A-Za-z0-9])")


def cashtaguri(text: str, keys: dict, zone=None) -> set:
    """„$SOL”, „$TRUMP”, „$GOAT”: cu „$” în față, tickerul e sigur (și pentru cele de pe lista de excepții).
    (rularea 31) `zone` (din `zone_excluse`): un „$TICKER” dintr-o zonă exclusă nu se leagă („near $US100” = 100 de
    dolari, nu indicele US100)."""
    out = set()
    for m in _CASHTAG.finditer(text or ""):
        if zone and _in_zona(m.span(1), zone):
            continue
        k = m.group(1).upper()
        if k in keys:
            out.add(keys[k])
    return out
