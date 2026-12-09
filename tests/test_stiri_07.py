import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[ȘTIRI] 07 — tonul titlului: fraze, negație, propoziția principală (8.12.2026).
Tonul vechi (cuvinte izolate) avea macro-F1 0,546 pe 150 de titluri etichetate orb (polaritatea pentru piața legată);
tonul nou (stiri_ton.ton) 0,706. Vocea știri rămâne pe tonul vechi; scorul cu tonul nou merge în umbră
(`news_score_ton`), pentru că pe 3.872 de momente cu știri IC-ul pe 6 h n-a crescut (0,056 -> 0,028, nesemnificativ).
Rulează: python tests/test_stiri_07.py"""
import os
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_stiri07_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import config  # noqa: E402,F401
from pariuai.news import NewsBrain, lexicon_sentiment  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
T0 = 1_796_000_000_000 - (1_796_000_000_000 % H)
BTC = "BTC/USD:USD"

# Setul de test: 150 de titluri din memoria aplicației (sept.–dec. 2026), alese la întâmplare stratificat pe sursă,
# etichetate de mână ÎNAINTE de a rula tonul nou pe ele (+1 bine / 0 neutru sau amestecat / -1 rău pentru piața legată).
ORB = [
    (+1, 'Cathie Wood Expects Bitcoin to Resume Its Rally Once Investors Grasp the Security Upgrades'),
    (-1, 'FinancialContent - Why Strategy ( MSTR ) Stock Is Down Today'),
    (+1, 'Bitcoin recovers to $84 , 000 while stocks fall on bond market pressure'),
    (+0, 'The Semiconductor ETF Kept Falling After Nvidia Raised Its Forecast . Time to Buy ?'),
    (+1, 'AWS and NVIDIA Expand Partnership to Boost AI Infrastructure with 2 Million GPUs'),
    (+1, 'Quantum-safe bitcoin payments now cost about $1, down from as much as $200'),
    (+0, 'AMD Radeon GPUs Run Nearly Every NVIDIA DLSS Feature With New Mod'),
    (+0, 'Japan’s SBI joins Nasdaq Ventures-led funding round for European tokenized settlement platform Seturion'),
    (+0, 'Nvidia Huang hails Europe AI potential , flanked by robot ducks'),
    (+0, 'Digi Power X ( NASDAQ : DGXX ) CEO Michel Amar Acquires 20 , 000 Shares of Stock'),
    (+0, 'Dell Technologies Advances Enterprise Agentic AI from the Deskside to Data Center with NVIDIA'),
    (+0, 'Can Cardano Reach $1 Before XRP Hits $5 ?'),
    (+0, 'Majestic Gold Announces Third Quarter 2026 Results'),
    (-1, 'Seoul shares up late Thursday morning amid Nvidia controversies'),
    (+0, 'Morning Minute : OKX Raises at $25B From Circle , Ripple , and StanChart'),
    (+0, 'Not Nvidia . Not Micron . This Artificial Intelligence ( AI ) Chip Stock Has the Most Upside Through 2030 .'),
    (+1, 'Dow Jumps 1 , 104 ; Nasdaq Climbs 674 ; S & P 500 Adds 173'),
    (-1, 'SOL Falls 13% This Week Even as BB84 Launches Falcon-512 Quantum Addresses'),
    (+0, 'Bitmine Immersion Technologies ( NASDAQ : BMNR ) Faces Investor Scrutiny As Share Count Surges 164 % Amid Ethereum Treasury Pivot'),
    (-1, 'Gold drops as greenback firms ; US jobs data in focus'),
    (+0, 'Tanium Brings Enterprise - Grade Manageability to NVIDIA Local AI Infrastructure'),
    (-1, 'Peter Tchir: Strategy’s STRC Showing Stress After Quantum Selloff'),
    (-1, 'Nvidia Toughest Competition in 2028 May Be the Chips It Already Sold'),
    (+0, 'Apple and Taiwan Semiconductor Manufacturing Just Announced a Cutting - Edge Chip . 1 Stock Offers Far Greater Upside .'),
    (+0, 'Solana Replaces Its Consensus Engine Tomorrow , Capping Dual Bug - Bounty Sprint'),
    (+0, 'Bitcoin Had 3 Major Upgrades Before: Can SHRINCS Tackle Quantum Risk in 2028?'),
    (+0, 'Crypto News Today: Four Key Economic Events That Could Trigger More Volatility This Week'),
    (+1, 'Live updates: Bitcoin buoyed by hopes for quantum-resistant plan'),
    (+0, 'Cardano Leios Roadmap Stages Capacity Increases'),
    (+0, 'Nvidia Marketing Executive Laura Fay Has Retired After 10 Years'),
    (-1, 'MSCI Is Moving to Drop Strategy From Its Indexes . Could That Hit Bitcoin ?'),
    (-1, 'Crypto News Today : Bitcoin Price Risks a $55K Breakdown , Ethereum Faces RSI Extremes , and XRP Defends $0 . 93 Support'),
    (-1, 'Vance says Jensen Huang hearing shows Congress should strengthen export controls'),
    (+0, 'Grok Predicts Bitcoin $250K Future and Cardano $0 . 49'),
    (-1, 'Cosmos (ATOM) – Emergency Chain Halt and Upgrade'),
    (-1, 'ApeCoin Drops to Record Low After ApeChain Exploit Conjures 268M APE'),
    (-1, 'Nasdaq , S & P 500 close lower , giving up some Nvidia - fueled gains'),
    (+1, '1 Chart That Destroys The Nvidia Bear Thesis'),
    (+1, 'NVIDIA ( NVDA ) $20 Billion Groq Bet Goes Live This Year With New AI Racks'),
    (+1, 'Alphabet drone unit Wing, DoorDash expand partnership for faster deliveries'),
    (+1, "Bitcoin is bottoming. Here's how Mike Khouw is playing it"),
    (-1, "BTC's Crash May Be Near a Bottom After It Broke Below $48,215"),
    (-1, 'Drift Exploiter Sends $61M in Ether to Tornado Cash'),
    (+0, 'NVIDIA , Nokia and Leading Telecom Operators Turn Networks Into Distributed Intelligence Platforms'),
    (+1, 'NVIDIA expands AI infrastructure capacity in partnership with Australiaâ€™s data centre ecosystem'),
    (-1, 'ASX 200 LIVE : ASX to slip , Anthropic shares fall below IPO price , Nvidia slides anew'),
    (+0, 'Satoshi’s Fortune & Bitcoin’s Post-Quantum Debate'),
    (+0, 'XION to VERONA Migration'),
    (+0, 'Lululemon ( NASDAQ : LULU ) Trades At Deep P / E Discount To Peers Even As Earnings Pressure Mounts'),
    (+0, 'If You Only Own Nvidia for AI Exposure , Youre Missing Half the Trade . Here the Other Half .'),
    (+0, 'Crypto News : Pepeto Announces $11 . 25M Raised on the Dogecoin Path While the Bitcoin Price Prediction Tops $340 , 000 for the Bull Run'),
    (+0, 'Commodity Corner : Brent crude breaches $100 / bbl on supply concerns ; gold steady ahead of US inflation data'),
    (+0, 'Who actually panicked when Bitcoin’s cryptography came under threat?'),
    (+1, 'Dow Jones Leader Amazon Stock Eyes Entry ; Ferrari Races Higher On Formula 1 Strength'),
    (+0, 'Nvidia is giving away a custom RTX 5090 and 8 more games join GeForce Now'),
    (+0, 'Wrapped Bitcoin ( WBTC ) Weighs Multiple Custodians for Its Reserves'),
    (+0, 'Tesla Cybercab Strength Comes with Weakness in China : A Tale of Two Growth Stories'),
    (+1, 'Visa Direct Moves USDC Prefunding Into Production : Stablecoin Closes Banking - Hours Gap'),
    (+0, 'With ChatGPT Astra , Human - Level AI Has Arrived , Claims Nvidia CEO - Trak . in - Indian Business of Tech , Mobile & Startups'),
    (-1, 'Morning Minute: Bitcoin Plummets as The NSA Warns Post-Quantum Crypto Needed Now'),
    (+0, 'Scammer who duped job seekers loses $4 . 9 million in bitcoin to Ledger spy - chip exploit'),
    (-1, 'Strategy’s MSTR stock continues fall as unrealized bitcoin losses near $23 billion'),
    (+0, 'Santiment Reports 20 , 338 Bitcoin ( BTC ) Wallets Amid Range Mismatch'),
    (-1, 'US stocks close lower as Nvidia slides , inflation fuels rate - hike fears'),
    (-1, 'This free app tricks DLSS 5 into running on GPUs it not built for , and Nvidia has some explaining to do'),
    (+0, 'Prediction : Nvidia Stock Could Be Worth This Much by January 2028'),
    (-1, 'Has Bitcoin Bottomed ? We Asked Claude AI After Its Dip Below $80 , 000'),
    (+0, 'Espresso clocks 17-second average in quantum-resistant Bitcoin test'),
    (-1, 'Elon Musk Cybercab has no steering wheel , pedals or mirrors ; US safety regulators open audit of about 1 , 000 cars over Tesla self - certification'),
    (+0, 'How did Nvidia RTX 5090 graphics cards worth $470 , 000 disappear : Explained'),
    (-1, 'Tesla Is Down 20 % in 2026 . These Two Other EV Makers Are Doing Even Worse .'),
    (+0, 'Hottest toy for Christmas ? Nvidia CEO plays with adorable Microduck robots , 20 , 000 sell'),
    (+0, 'Head to Head Review : Nebius Group ( NASDAQ : NBIS ) versus Wix . com ( NASDAQ : WIX )'),
    (+0, "Are There Already Too Many Blockchains? Crypto's Infrastructure Dilemma"),
    (+0, 'OpenAI Disclosed Its AI Accessed a Stranger Ethereum Wallet Without Permission , Then Hid It'),
    (+0, 'Vitalik Buterin Reveals Bitcoin Mining Costs as AI Competition Intensifies'),
    (+1, 'Futures Rise As Warsh Stays Mum , Tesla Flying Car Interrupts AI Liquidation'),
    (+1, 'US stocks surge and recover half of last week plunge after Jensen Huang returns as Nvidia CEO'),
    (+0, 'We Asked ChatGPT if Ethereum Can Reach $3 , 000 by March 2027'),
    (-1, 'Zcash Pumps as Bitcoin Crashes, With a Quantum-Safe Upgrade Due in Weeks'),
    (+0, 'What Is Amazon Ergo? The Open-Weights AI Model Built for Coding'),
    (+0, 'ADA Bounces Off Its Lowest Level Since 2020 as Whales Shed $24.5M in Cardano'),
    (-1, 'PYMNTS | Mercado Bitcoin Hack $8 Million Larger Than First Reported'),
    (-1, 'Mercado Bitcoin drain moved $40M in plain transactions'),
    (+1, 'Germany signs AI partnership with Nvidia at Berlin investment summit'),
    (+1, "Elon Musk Says Bitcoin Is 'Safe for Now': What Does That Mean Exactly?"),
    (+0, 'Analyzing Manhattan Associates ( NASDAQ : MANH ) & RTB Digital , Inc . Common Stock ( NASDAQ : RTB )'),
    (+0, 'Solana Price Analysis : What Would It Take for SOL to Reach a New Record High ?'),
    (-1, 'Metaplanet Could Dump 6,600 BTC to Rescue Its Stock'),
    (+0, 'Stock market outlook today , 23 Nov : Sensex , Nifty prediction - DJIA , S & P , NASDAQ , GIFT Nifty , Kospi , Nikkei , Taiwan cues'),
    (-1, 'Ethereum Foundation warns Tornado Cash users to withdraw funds, but $400 million remains'),
    (-1, 'Nasdaq and S & P 500 retreated - Shafaqna English | International Shia News & Fatwas'),
    (+0, 'Coinbase Shares Technical Priorities For Bitcoin ( BTC ) Post - Quantum Computing Transition'),
    (+1, 'Meta Platforms stock rating reiterated by Morgan Stanley on ad growth, Muse opportunity'),
    (-1, 'NVIDIA Has 48 Hours to Address Financial Reporting Delay Before House Hearing'),
    (+0, 'Dense beats sparse : Sipeed and Axera challenge Nvidia DGX Spark with 128GB MaixStation AI computer'),
    (+0, 'Contrasting Teradyne ( NASDAQ : TER ) and First Solar ( NASDAQ : FSLR )'),
    (+0, 'Which AMD Graphics Card Is Equivalent To The NVIDIA RTX 5070 ?'),
    (+1, 'US stocks gained with the Nasdaq outperforming ; META and TSLA firmer post - earnings - Newsquawk Daily Asia - Pac Market Open'),
    (+0, "Ethereum's Vitalik Buterin Criticizes 'Vagueposting' Over AI Threats to Cryptography"),
    (-1, 'ATOM Rebound Stalls Below $1.12 as Binance Futures Traders Turn Defensive'),
    (+0, 'SA Asks : How divided will the FOMC vote be next week on raising rates ? ( SPY : NYSEARCA )'),
    (+0, 'Nvidia eyes major investment in Anthropic mega IPO - The HinduBusinessLine'),
    (+1, 'Vance says US told Nvidia’s Jensen Huang he is not under investigation'),
    (-1, 'Capital B Reports $78M H1 Loss Driven by Bitcoin Impairment Charge'),
    (+1, 'Uber Falls 4 % on Tesla Cybercab Threat as Slovenia Clears Full Self - Driving ; TSLA Stock Rises 4 %'),
    (+0, 'Your Family Can Inherit Your Bitcoin But Can They Actually Access It ?'),
    (-1, 'Dormant Bitcoin Wallets Move 43,079 BTC After 7 Years, but Where Is It Going?'),
    (+0, 'Coinbase Lays Out How It Thinks Bitcoin Should Prepare for the Quantum Threat'),
    (-1, 'Nasdaq futures slide as AI spending concerns grow'),
    (-1, 'Monero Price Prediction: XMR Likely to Offer Another Selling Chance Toward $180'),
    (-1, 'China AI accelerator supplier Biren posts 2 , 000 % year - over - year revenue growth US export controls benefit homegrown chips as Nvidia and AMD exit market'),
    (-1, 'Midday Need to Know : PPI rises , copper stocks tumble & more ( SPY : NYSEARCA )'),
    (+1, 'Red Hat and Nvidia expand their partnership to secure autonomous AI agents'),
    (+1, 'Quantum-exposed Bitcoin supply falls 3.7% as early miner moves $714M'),
    (-1, 'How Far Could Nvidia Stock Fall if Jensen Huang Resigns ?'),
    (+0, 'Nvidia Will Pay Its Next Cash Dividend on Oct . 1 . Here How Many Shares of Nvidia ( NVDA ) Stock Youd Need for $10 , 000 in Yearly Dividends .'),
    (+1, "ADA's Biggest One-Day Gain Since September Still Leaves It 96% Below Its Peak"),
    (+1, 'Bitcoin banking adoption : Strategy CEO predicts historic surge in Bitcoin banking adoption : 7 drivers that could push banks toward BTC USD'),
    (+1, 'Zcash sets a 48-hour target for its post-quantum testnet'),
    (+1, 'Bitcoin Rises 1 . 63 % to US$61 , 482 as Stocks Rally'),
    (-1, 'Bitcoin trades near $76K , Ethereum at $2 , 240 as tech selloff , strong US jobs data weigh on crypto markets'),
    (+0, 'Bitcoin Price Forecast : MSCI Decision and BTC USD Price Impact'),
    (-1, 'Bitcoin and XRP Traders Down Over 30%. Can the Crypto Market Recover?'),
    (+0, 'Crypto News Today : AlphaPepe Presale To Announce 5th CEX Partner as Bitcoin Price Prediction Reaches $175 , 000'),
    (+0, 'Litecoin Just Turned 15 . Has It Kept Up With Bitcoin ?'),
    (+1, 'Gold price correction sparks renewed buying interest'),
    (+0, 'Nvidia launches new open models to run agents in the enterprise and on PCs'),
    (+1, 'Stock Market Falls On Hot Inflation Data , Rate - Hike Fears ; Amazon Rallies'),
    (+0, 'Nestlé Probes Breach as Hackers Demand $80 Million in Bitcoin or Monero'),
    (-1, 'Tornado Cash Leads $27 Million in Net Outflows After Ethereum Warning'),
    (-1, 'Dow Adds 1 , 104 Points Even as Nvidia Sinks : Stock Market Today'),
    (+1, 'Can Solana reclaim $65 after bouncing from $52?'),
    (+1, 'Nvidia Just Gave Its Dividend a Massive Raise but Does It Even Matter ?'),
    (+1, 'Nvidia : Ooredoo - backed Zankore secures $3 . 1 billion financing for Nvidia AI cloud platform'),
    (+0, 'San Jose data hub that is site of Nvidia chip tests wins final city OK'),
    (+0, 'Binance Moves $15.8 Billion in Bitcoin. How Real Is the Quantum Threat?'),
    (+0, 'The letter of Birlik leaders to Javier Solana , Secretary - General of the Council of the European Union HARAKAT'),
    (+0, 'd - Matrix Embraces Nvidia Chip - Linking Tech for Advanced AI Servers , ETTelecom'),
    (+0, 'Uber rival inDrive eyes 2027 robotaxi tests in Central Asia with Pony . ai and Nvidia'),
    (+0, 'No evidence Huang, Nvidia committed a crime but investigation continues, Attorney General Todd Blanche says'),
    (+0, 'NDI , NVIDIA Collaborate On Real - Time AI Multilingual Content'),
    (-1, 'Bitcoin Options Still Favor Downside Protection Near $47,000'),
    (+0, 'S & P 500 gainers : Today top performers ranked by Quant ( SPY : NYSEARCA )'),
    (+0, 'Stop paying for Claude and ChatGPT NVIDIA is offering free models thatre just as good'),
    (+0, 'How To Get The Best Gaming Performance With Nvidia Control Panel'),
    (+0, 'Germany Agile to make up to 2 , 000 humanoid robots with Nvidia , CEO says'),
    (-1, 'Bitcoin ETF assets plunge 21% in a week amid quantum, AI scare'),
    (+1, 'Monero Price Prediction : XMR Topped $600 After Peter Brandt Turned Bullish . Is It Too Late to Buy ?'),
    (+0, 'Gold prices latest update : Dec 2 , 2026'),
]


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _macro_f1(y, p):
    f = []
    for c in (-1, 0, 1):
        tp = sum(1 for a, b in zip(y, p) if a == c and b == c)
        fp = sum(1 for a, b in zip(y, p) if a != c and b == c)
        fn = sum(1 for a, b in zip(y, p) if a == c and b != c)
        f.append(0.0 if tp == 0 else 2 * tp / (2 * tp + fp + fn))
    return sum(f) / 3


def test_fraze_negatie_propozitie():
    from pariuai.stiri_ton import ton
    cazuri = [
        ("Bitcoin exchange inflows reach highest level since FTX collapse", -1),   # vechi: +1 („inflow”)
        ("Gold price eases as strong US jobs data boosts Fed rate-hike bets", -1),  # vechi: +1 („strong”, „boost”)
        ("Bitcoin Whales Fail to Buy the Dip Despite $47K Price Drop", -1),
        ("DeFi Development extends Solana buying streak to 13 weeks as DFDV shares fall", 1),  # vechi: -1
        ("Algorand Bets on Ethereum Coders as ALGO Price Fights Death Cross", -1),
        ("What bitcoin's worst two-day loss on record signals for the S&P 500's next move", -1),  # vechi: 0
        ("Tesla downgraded to underperform by BNP Paribas Exane", -1),
        ("TSLA +5 % after Musk unveiled a flying car", 1),
        ("Franklin Ethereum ETF Stock Price Down 0 . 8 % - What Next?", -1),
        ("Bitcoin recovers to $84 , 000 while stocks fall on bond market pressure", 1),
        ("Solana price forecast as network prepares for quantum security upgrade", 0),  # upgrade de rețea: neutru
        ("Fed cuts rates", 1),
    ]
    for t, s in cazuri:
        assert int(np.sign(ton(t))) == s, (t, ton(t), s)
    ok(f"{len(cazuri)} titluri: fraze („exchange inflows”, „death cross”, „rate-hike bets”), negație, propoziția principală")


def test_setul_orb():
    from pariuai.stiri_ton import ton
    y = [e for e, _ in ORB]
    nou = [int(np.sign(ton(t))) for _, t in ORB]
    vechi = [int(np.sign(lexicon_sentiment(t))) for _, t in ORB]
    f_nou, f_vechi = _macro_f1(y, nou), _macro_f1(y, vechi)
    opus = sum(1 for a, b in zip(y, nou) if a * b == -1)
    assert len(ORB) == 150
    assert f_nou >= 0.70 and f_nou >= f_vechi + 0.12, (f_nou, f_vechi)
    assert opus <= 8, opus
    ok(f"150 de titluri etichetate orb: macro-F1 {f_vechi:.3f} (vechi) -> {f_nou:.3f} (nou); semn opus {opus}")


def test_umbra_in_features():
    import pariuai.news as N
    assert N.TON_DIN_TITLU is False, "vocea știri rămâne pe tonul vechi până când tonul nou dovedește IC pe momente"
    st = Store(Path(TMP) / "m07.db")
    nb = NewsBrain(st, lambda: {})
    t = "Bitcoin exchange inflows reach highest level since FTX collapse"
    av = T0 + 10 * 60_000
    sent_vechi = lexicon_sentiment(t)
    st.execute("INSERT INTO news VALUES (?,?,?,?,?,?,?,?,?,?,?)", ("n1", av, t, "x", "", BTC, sent_vechi, "altele", 0.5, av, av))
    grid = pd.DataFrame({"symbol": [BTC] * 4, "ts": [T0 + k * H for k in range(4)]})
    f = nb.features(grid, {BTC: "crypto"}, H).set_index("ts")
    assert "news_score_ton" in f.columns
    assert f.loc[T0, "news_score"] > 0 and f.loc[T0, "news_score_ton"] < 0, f  # tonul vechi: bun; tonul nou: rău
    assert f.loc[T0 + 2 * H, "news_score_ton"] < 0 and f.loc[T0 + 2 * H, "news_score_ton"] > f.loc[T0, "news_score_ton"]
    r = nb.recent(5)
    assert r and r[0]["ton_titlu"] < 0 and r[0]["ton"] > 0, r
    ok("scorul cu tonul nou e în umbră (news_score_ton) și în lista de știri (ton_titlu); vocea știri neschimbată")


if __name__ == "__main__":
    print("[ȘTIRI] 07 — tonul titlului")
    test_fraze_negatie_propozitie()
    test_setul_orb()
    test_umbra_in_features()
    print(f"OK: {len(PASSED)} verificări")
