"""Lotul etichetat de perechi de titluri pentru examenul textual al grupării știrilor (M2 / mandatul 07 §5; culoarul
Știri, rularea 32, 11.12.2026). Reperul pentru MiniLM (07 §2.1) și, mai târziu, pentru Qwen (07 §2.3).

Cum a fost făcut:
- REAL (205 perechi): titluri din memoria aplicației (news, 27.11–11.12.2026, 4.402 titluri), perechi pe aceeași piață
  (sau amândouă MACRO), la cel mult 24 h una de alta, eșantionate stratificat cu sămânța 20261211: 45 cu stare diferită
  (decizie / negare / dezmințire / corecție), 70 din aceeași poveste după gruparea actuală (cel mult 3 pe poveste),
  60 cu ≥ 2 cuvinte comune dar în povești diferite, 30 cu un singur cuvânt comun; amestecate.
- Etichetate de Claude, citind numai cele două titluri, sursele și distanța în ore, FĂRĂ să vadă stratul sau decizia
  vreunei metode (independent de metodele evaluate). Un singur etichetator: examenul textual rămâne PROVIZORIU până la
  o a doua etichetare independentă a acelorași perechi (acordul se raportează atunci).
- SINTETIC (24 de perechi, coloană distinctă): testul critic al negației („ETF aprobat” / „ETF neaprobat”), construit
  din titluri reale cu faptul inversat; 18 contradicții (K) și 6 controale din aceeași poveste (C). Nu se amestecă
  cu cifrele pe perechi reale.

Clase (07 §2.1): D = duplicat (aceeași relatare republicată), C = confirmare / aceeași poveste din altă sursă sau altă
formulare, K = corecție / contradicție (același subiect, fapt opus: trebuie păstrate ambele versiuni), A = alt
eveniment, I = incert (exclus din cifre). Unire corectă = D sau C; unire greșită = A sau K.
"""

# (nr, id_a, id_b, titlu_a, titlu_b, clasa) — titlu_a e cel recepționat primul
REAL = (
    (1, '50c2c08ed1587517', 'c7c8aa2eb8ae9272', 'Quantum Alliance 2026 : Is Your Bitcoin in the Exposed 30 %? ', 'Bitcoin Price Forecast : MSCI Decision and BTC USD Price Impact', 'A'),
    (2, '076a0a1d379a9890', 'b919366e3418f3d6', 'Bank of Canada rate hike seen as start of pause as economists expect no further in', 'Fed rate hikes are flattening the yield curve again. Could a recession warning be next?', 'A'),
    (3, '911235043338856d', '1bbfa9a9ecda8bad', 'BitGo’s APAC chief says institutions care more about custody and quantum risk than Bitcoin price', 'Is the Bitcoin Price Bottom In? 4 Risks to Watch Before March', 'A'),
    (4, 'bd09a791163605d4', 'cf7ed930a598ecc4', 'Below $124, Nvidia Would Erase “One of the Biggest Market Days of All Time.” Here’s Where It Trades Now', 'Nvidia Has Lost “Over Two Trillion Dollars” and Trades at a Single-Digit Multiple, per Josh Brown. Time to Buy?', 'A'),
    (5, '7b0089f1372a2b5b', '89278bbf510a561f', 'S&P 500 futures hold flat after two straight losses as Nvidia slides', 'US Stock Market Today: S&P 500 Futures Edge Higher On Cautious Fed Hike Watch', 'A'),
    (6, 'ec2d081ffe779a98', '9d516368d1146bc7', 'GameStop exits $500 million Bitcoin bet with nearly $150 million in losses', 'GameStop Pulls the Plug on Bitcoin, Dumps Entire BTC Treasury at 20% Below Initial Acquisition Price in Shock Exit', 'C'),
    (7, 'e204140422dbb6d8', '6d1aff77b18029dd', 'Google says 13 quantum computers could break a bitcoin key in 21 seconds — the trick is when those machines will exist', "Bitcoin's Quantum Crash Hit Capitulation Levels Last Seen Near the 2021 and 2022 Lows", 'A'),
    (8, 'a99c2b0b8830a476', 'a691cc157e440b02', 'AMD, Broadcom, or Nvidia: Which AI Chip Stock Is the Best Buy for 2027?', 'Goldman warns Nscale may signal Nvidia financing weakness, AI stocks could fall 8-10%', 'A'),
    (9, '4defee587093a47c', '28e33aa2261ed435', 'Nvidia, Micron, SpaceX, Tesla, Charter, Toll Brothers, and More Stocks That Explain Today’s Market', 'Elon Musk’s Tesla-SpaceX mega-merger was never going to add up', 'A'),
    (10, '263b44b4225d0d87', '9b5fe7f65b164754', 'Live updates: Bitcoin slips below $50,000 after Fed hikes, points to further rate increases', 'Bitcoin price slips below $49,000 ahead of US CPI as ETF inflows top $809 million', 'A'),
    (11, '61abf2855f172cc2', 'fdff1050ed5b5e6a', "Jim Cramer Warns the Fed's Expected Rate Hike Won't Fix US Inflation", 'Fed policymakers see two more rate hikes in 2027, forecasts show', 'A'),
    (12, '54b46a8667e59407', 'dd70b70a224e547c', "Nvidia's Huang still 'indispensable' despite controversy, experts say", 'Nvidia’s 10-Q and Huang Baggage Are ‘Distractions,’ Why the Stock Will Still Double', 'A'),
    (13, '6b3b4bbf1dce8ff6', '761e6c702eb02248', 'Nvidia CEO Jensen Huang acknowledges security lapses in House Intelligence testimony', 'House Intelligence chair Crawford says he is disappointed by Nvidia CEO Jensen Huang’s answers', 'C'),
    (14, '08a5fac868253023', '4b97288a615bcab8', 'Cloudflare Denies Major Disruption Even As Apple Flags Outage - NET Stock Dips', 'Apple Stock Could Be Approaching a Major Turning Point. Here’s My Price Prediction', 'A'),
    (15, 'a8ae7dba70c9021f', 'e10ad30943525cda', 'The Fed Will Decide on Interest Rates Tomorrow: Here’s What to Expect', 'Weekly mortgage demand stalls ahead of Fed interest rate decision', 'A'),
    (16, 'b3618ab11daa52b9', '5a31643fffb93944', 'Tesla Merger Breakdown Positive for SpaceX Shares: Deutsche Bank', 'Tesla-SpaceX merger collapse catches investors off guard, UBS says', 'C'),
    (17, '88423a20189ec0a7', '7d0eb2656d58b064', 'Nvidia Says Jensen Huang Resigned Last Month Over Code of Conduct Violations. He’s Back at a $1 Salary', "Palantir's Alex Karp praises Nvidia CEO Jensen Huang as a 'titan' of AI industry", 'A'),
    (18, '2660b0c803042ff2', '5ee3af0db9059a63', 'Vance: Jensen Huang ‘was not under investigation’', 'Trump’s NVIDIA-Linked Holdings Reportedly Lost Up to $104 Million Before Jensen Huang’s Return. Here’s What It Means for a 65-Year-Old With $100,000 in NVIDIA', 'A'),
    (19, 'd4d4ceb6c5b645a2', 'e3be346be91ef840', 'Google Quantum AI Says 13 Machines Not Yet Built Could Crack a BTC Key, and Bitcoin Rallies', 'Coinbase Gives Itself 40 Days to Quantum-Proof Every Bitcoin It Holds Amid New Warning', 'A'),
    (20, '8d82495344116c25', '2023d5616c1ba52b', 'U.S. stocks seesaw as investors await Nvidia filing, Fed rate decision', 'U.S. stock futures rise after Nvidia files delayed 10-Q, Fed hikes rates', 'A'),
    (21, '787a34561b894ef4', '465c529999f94e74', 'Mamdani-backed Amazon delivery bill faces vote next week, targeting tech giant’s NYC network', 'New York City’s Amazon Bill Doesn’t Stop J.P. Morgan From Saying It’s Time to Sell UPS Stock', 'A'),
    (22, 'fa03a4009241779d', '8ba34e60691d7f0e', 'Nvidia CEO Jensen Huang just doubled down on his big 2030 prediction', 'TSM Just Posted Record Sales . Nvidia May Be Both the Winner and the One Paying for It', 'A'),
    (23, '39f665240f0d9d39', 'd710c51430eba485', 'Coinbase Stocks Fall 4.23% as Bitcoin Slides Back Below $48,000', 'Coinbase Sets Bitcoin Quantum Deadline, Rivals Have No Excuse', 'A'),
    (24, '876ab6fdaeaaec6d', '437aef83b40ddcde', "Jensen Huang's House Intelligence hearing: how Nvidia got here, and the security-clearance question lawmakers may ask", "Jensen Huang's $1 salary & other details from Nvidia's delayed 10-Q filing", 'A'),
    (25, 'f4025a62b0771fc3', 'd147c4f3948475f5', "Accounting Failures, AI Funding Problems And A $1 Salary For Jensen Huang. Five Takeaways From Nvidia's Delayed Report.", 'The Road Ahead for CEO Jensen Huang Will Likely Be a "Roller-Coaster Ride." Here\'s What a $7,000 Investment in Nvidia Stock Could Be Worth in 1 Year, According to Wall Street.', 'A'),
    (26, 'f0649010ac40ec95', '43abc3054746a680', 'Anthropic expands safeguards on Claude Opus 5.5, Fable 5.2, and Mythos 5.2', 'Anthropic blocks Claude from helping break encryption', 'C'),
    (27, 'fef1cd1b5901a032', '4defee587093a47c', 'Alphabet’s 15x P/E Is Seriously Boosted by Its Anthropic and SpaceX Stakes. Here’s What the Business Actually Trades at', 'Nvidia, Micron, SpaceX, Tesla, Charter, Toll Brothers, and More Stocks That Explain Today’s Market', 'A'),
    (28, '046e2af8236da95b', 'dfe8f0b856a679a0', 'Jordi Visser: Bitcoin Isn’t Going to Zero, but Quantum Fear Will Hit Banks', 'Bitcoin’s cryptography gets a new stress test without a quantum computer', 'A'),
    (29, 'bfb78c0181b24946', '155bbce0692e19a0', 'Tesla’s stock slides as SpaceX merger talks are called off', 'Tesla Stock Plunged After the SpaceX Merger Talks Ended. History Says What Usually Follows a Drop This Steep.', 'C'),
    (30, 'ab6d776adfd6b3ab', '3bb9f94d57bbab09', 'Jack Dorsey-Backed Bitcoin Wallet Bitkey Hit by Shipping Partner Data Breach', 'Galaxy Digital lets UBS clients swap directly held Bitcoin for spot ETP shares', 'A'),
    (31, '9df897b1799378ba', 'fbab306eef7a1f7a', 'Bitcoin rebounds to $47,400 after roughly 20% slide since Wednesday', 'SEC Crypto Rules Set to Change How Wall Street Safeguards Your Bitcoin', 'A'),
    (32, 'a99c2b0b8830a476', '408e466168c18f8c', 'AMD, Broadcom, or Nvidia: Which AI Chip Stock Is the Best Buy for 2027?', 'Stock Market Today: Dow Drops 1,000 Points On Inflation Data; Broadcom, Nvidia Are Key Movers (Live Coverage)', 'A'),
    (33, '18a8e859f6a9c0c4', 'efeb538e941c8a5b', 'Anthropic’s Planned Nasdaq-100, FTSE Russell Index Entries Face Delay Requests From Officials In Five US States', "Five States Urge Nasdaq and FTSE Russell to Delay Anthropic's Index Debut After SpaceX Swings", 'C'),
    (34, '61811529448ef17e', '5b315f9d82540b3a', 'Nvidia Faces Increased Regulatory, Litigation Risks as Chip Giant Reviews Certain Taiwanese Deliveries', 'Nvidia Hearing Puts Marvell Stock And Defense AI Chips In Focus', 'A'),
    (35, '3a022b246793e407', '8dc79a9ddef77ef2', 'ASML Has Incredible News for Nvidia Stock and Micron Stock Investors', 'VAST Data , Nvidia launch new AI agent foundation stack', 'A'),
    (36, 'cead3ac81a7d6688', '2ff6d8120377eac8', 'BlackRock, Fidelity back plan to shield Bitcoin from quantum attacks', 'Adam Back endorses SHRINCS for Bitcoin’s quantum security', 'A'),
    (37, 'facc9cb641d17145', '41037cccc4e31ec4', 'Strategy Buys the Dip, Adds 500 Bitcoin (BTC) Worth $23 Million', 'Strategy Expands Holdings by 500 BTC as Michael Saylor Defends Bitcoin’s Quantum Security', 'C'),
    (38, '012dd7cb5f2ac5c3', '2f13badd066307ff', 'Micron shares jump 10% as CHIPS Act ban on share buybacks expires', 'Micron Stocks Rise 3.9% as CHIPS Act Limits Lift on $35.16 Billion Buyback', 'C'),
    (39, '31171da2f39bf9b9', 'e57ad1e574328001', 'Closed-door Nvidia CEO hearing exposes ’counterintelligence catastrophe,’ lawmaker says', 'Fmr. Intel CLO on What Boards Can Learn From Nvidia', 'A'),
    (40, '2edea6e374568032', 'cd55f20cfea5f5ee', 'Jensen Huang to be paid $1 a year, Nvidia says in delayed filing', 'Nvidia’s Jensen Huang forfeited up to $189 million when he resigned, will take $1 salary', 'C'),
    (41, 'dc5858ee413b95dd', 'ed832b3ccf962590', 'DOJ accuses Megaspeed associate of diverting Nvidia AI chips to China - AP', 'How Nvidia CEO Jensen Huang got entangled in China chip and spy scandal', 'A'),
    (42, '51226ad631087ed4', '29cc2aee882ff1e4', "Crypto Analyst That Called Bitcoin's Drop to $40,000 a Year Early Gives His Roadmap to $160,000", 'Bitcoin Slides Below $48K as US Inflation Weighs on Crypto', 'A'),
    (43, '61daf288aa470cf9', 'f8662ca55639b756', 'Bitcoin Developers Propose Cryptography Overhaul, Won’t Address Satoshi Coins', 'Bitcoin developers propose a backup spending route for the post-quantum era', 'C'),
    (44, '97205e6736111b7b', 'af2bb0c5773b0dd9', 'Jensen Huang’s Nvidia pay is now just $1 — while his fellow executives get big bonuses if they stay on', 'Kash Patel Purchased Chip Stock Fund, Including Nvidia, the Same Day President Trump Paused Tariffs', 'A'),
    (45, 'db398991e985dc43', 'd4d4ceb6c5b645a2', 'Google Researchers Say Cracking a Bitcoin Key in 21 Seconds Would Take 13 Quantum Computers That Don’t Exist Yet', 'Google Quantum AI Says 13 Machines Not Yet Built Could Crack a BTC Key, and Bitcoin Rallies', 'C'),
    (46, '59e04c58d5b878bc', '17355821a8e823c5', 'Nvidia investor sues board for damage caused by rehiring Huang', 'Nvidia’s stock is ‘a political target,’ claims analyst — and it’s given back nearly all the gains since Huang’s return', 'A'),
    (47, 'd49b522d47e23954', '83be43aa7f4699c9', 'Nvidia Is Now 2026’s Worst Chip Stock While Micron Races Ahead. Nvidia’s Earnings Don’t Explain Its Fall', 'Dow Jones Futures: Stocks Bounce But Watch These Levels With Fed Rate Hike, Nvidia 10-Q Ahead', 'A'),
    (48, 'ec39875054229455', '9468c08ccb9481ff', 'Bitcoin developers near consensus on quantum-security upgrade: Mizuho', "Google Says 13 Quantum Computers Could Crack a Bitcoin Key in 21 Seconds—But There's a Big If", 'A'),
    (49, '7f405a1ba7536e1e', 'ca7bd0b683f7115c', 'DOJ Says Chinese CEO Diverted Nvidia Chips to China', 'US accuses Megaspeed of diverting Nvidia technology to China', 'C'),
    (50, '9f34ec64fe2f9e45', '437037c6f24c40d2', 'Investors are anxious ahead of the Federal Reserve’s interest-rate decision. These charts show why.', 'European shares end higher on defence boost ahead of Fed rate decision', 'A'),
    (51, 'a73ef948675e9ee8', '8f31bfea4bb0dacb', "Key takeaways from Nvidia's delayed 10-Q SEC filing", 'Jensen Huang Takes $1 Salary as Nvidia’s Late Filing Warns of Export-Rule Penalties', 'C'),
    (52, 'bfd228602f17d992', 'ad4c7de64524d8f4', 'Anthropic valuation reportedly soars $120B after Amodei named Time’s Person of the Year', 'Time’s ‘Person of the Year’ Dario Amodei is now the face of AI', 'I'),
    (53, '0ed6abd5f4e9e947', '69012af59862a601', 'Nvidia CEO Jensen Huang resigns effective Nov 11, 2026: SEC filing', 'Jensen Huang resigns as NVIDIA CEO again, reportedly over conduct violations', 'C'),
    (54, '936a5d3a5f25374d', 'e88cfc61c77e4971', 'CPI Rises In August , Fed Meeting Looms | NewsTalk WMEQ', 'CPI Rises In August , Fed Meeting Looms | Newstalk 1400 , 104 . 5 , and 105 . 9 WJMX', 'D'),
    (55, '44ed3ac8ae8cf8d9', 'a2a330a9c5d91e01', 'Chinese chip smugglers pivot to Europe as Nvidia cuts off Southeast Asia', 'DOJ accuses Megaspeed of smuggling Nvidia chips to China', 'A'),
    (56, 'bb5dd920b790b4d0', 'c293f3be43407854', 'Coinbase now offers stock rewards on credit card purchases, expanding beyond bitcoin', 'Early Bitcoin miner moves 568.23 BTC after more than 15 years, coins appear to land at Fidelity', 'A'),
    (57, 'a434a9befb05d3db', '9c92c8e33dd4f159', 'Commerce Secretary Lutnick faces Senate scrutiny over Nvidia export decisions', 'Nvidia files delayed quarterly report as governance, China chip scrutiny mounts', 'A'),
    (58, 'f5f6e65d396c8d6e', '7a24be87114e1f26', 'Binance Research Finds AI Stock Perpetuals Passed Bitcoin in Trading Volume as Crypto Slid', 'Bank Research Note Sets a 2027 Bitcoin Path Near $87K, With a Range From $51K to $116K', 'A'),
    (59, 'b0554d0d69a03dec', 'aab9dc103d5ea775', 'Musk says bitcoin holders needn’t panic over quantum threats, BlackRock and others back Bitcoin’s security push, and more', 'BlackRock, Coinbase and Seven Other Firms Back Bitcoin Developers’ Post-Quantum Signature Plan', 'C'),
    (60, '4aa0e0a931e86463', '4fca69092ef6f84b', 'Nvidia-backed Nscale halts $45B Anthropic data center over financing delays', 'A $44.6 billion AI deal with Anthropic is on the line as Nvidia-backed Nscale pauses data-center construction', 'C'),
    (61, '3297013ddbbaded2', '677099e020124557', 'US alleges Chinese CEO worked with Megaspeed to divert Nvidia technology to China', 'Jensen Huang Thought He Could Dodge Tough Questions on Nvidia’s China Chip Exports? Elizabeth Warren Says ‘That’s Not Going to Cut It’', 'A'),
    (62, 'bcb2bf0f999484e0', 'cb66aaed487477d0', 'Bitcoin’s race to PQAI: Will it upgrade in time?', 'Bitcoin’s race to PQAI: Can Bitcoiners agree on an upgrade in time?', 'D'),
    (63, '99b60c13b4103ffd', 'cc472761c72c93c9', 'Nscale pauses West Virginia data center for Anthropic while it seeks financing', "Nscale begins 'managed ramp-down' at data center Anthropic promised $45B toward", 'C'),
    (64, 'c293f3be43407854', 'e81878797cee0d93', 'Early Bitcoin miner moves 568.23 BTC after more than 15 years, coins appear to land at Fidelity', 'Bitcoin mined in May 2009 moves on-chain, among oldest coins ever transferred', 'C'),
    (65, '70d8034560895af8', '176f0782ae26dc13', 'Nvidia shares muted after delayed 10-Q filing warns of "material" fines', 'Hugging Face CEO: “72% of the Compute Is Concentrated in the US,” Thanks to Nvidia. Congress Should Take Note', 'A'),
    (66, '072c9d34915b3c5b', 'e16dd15a209b892b', 'Dow Jones Futures: Nvidia Files 10-Q, Broadcom Earnings Strong After Stocks Erase Fed Losses', 'Dow Jones Futures Fall After Nvidia 10-Q Filing, Strong Broadcom Earnings; CPI Inflation Due', 'D'),
    (67, 'cf7ed930a598ecc4', 'cdd69c701c9611ab', 'Nvidia Has Lost “Over Two Trillion Dollars” and Trades at a Single-Digit Multiple, per Josh Brown. Time to Buy?', "Buy the Nvidia Dip: Jensen Huang Congressional Hearing Noise and Delayed Filing Doesn't Change the AI Bull Case", 'A'),
    (68, '2e300979d050d8af', 'e09d12d56de64f7f', 'YYForce Unveils  Workforce OS  Robotics Architecture Powered by NVIDIA Physical AI', 'YYForce Inc .: YYForce Unveils Workforce OS Robotics Architecture Powered by NVIDIA Physical AI', 'D'),
    (69, '56fcae9e721ee117', '82c9220c4c3b79ef', 'Nvidia Shares in Spotlight as Jensen Huang Agrees to $1 Annual Salary', 'Nvidia CEO Jensen Huang to make third congressional appearance in 10 days', 'A'),
    (70, '6e6ac016ac030bb2', 'bdb0dbaacb4cc767', "Anthropic bans Claude usage for cracking 'widely used cryptography'", "Anthropic Limits Claude's Ability to Crack Cryptography", 'C'),
    (71, 'eba2b74f5ae68980', 'd4d4ceb6c5b645a2', "Google researchers model 21-second quantum-computer attack on Bitcoin keys. But the machines don't exist", 'Google Quantum AI Says 13 Machines Not Yet Built Could Crack a BTC Key, and Bitcoin Rallies', 'C'),
    (72, '61e89f058420bc6a', '2ff6d8120377eac8', 'Bitcoin Had 3 Major Upgrades Before: Can SHRINCS Tackle Quantum Risk in 2028?', 'Adam Back endorses SHRINCS for Bitcoin’s quantum security', 'A'),
    (73, '5a0ed89e69153a34', '32b5e6d80155702c', 'KAS Climbs 3% Against a 22% Bitcoin Drop as Kaspa Moves on Post-Quantum Security', 'Bitcoin consortium backs post-quantum security proposal amid market interest', 'A'),
    (74, 'dbfff9bec6a6149d', '9a62065366a39483', "Nvidia Files Delayed 10-Q Ahead of Final Deadline, Warns of 'Material' Fines", 'Stock Market Today: Dow Falls Ahead Of Inflation Data; Broadcom, Nvidia Are Key Movers (Live Coverage)', 'A'),
    (75, '677099e020124557', '9e3ae392cd11d253', 'Jensen Huang Thought He Could Dodge Tough Questions on Nvidia’s China Chip Exports? Elizabeth Warren Says ‘That’s Not Going to Cut It’', "Nvidia Cuts Jensen Huang's Pay to $1, Warns of 'Material' Fines Over Taiwan Deliveries", 'A'),
    (76, '4444402fb874ca14', 'cc5bbaa25c69225e', 'Metaplanet drops 100K Bitcoin target, may sell about 15% of holdings', 'Metaplanet Could Sell 15% of Its Bitcoin, Ditches 100,000 BTC Target', 'C'),
    (77, '26e7932226b68e19', '8f380f9d56a54dc0', 'Coinbase, Ripple and 81 other crypto firms commit to post-quantum security in joint letter', 'Coinbase CFO says most stored Bitcoin can resist quantum attacks', 'A'),
    (78, 'ff8b9f88316f14cc', '72a58bcebc34b70e', 'US charges person working on behalf of Megaspeed with diverting Nvidia technology to China', 'DOJ charges 3 people with smuggling Nvidia chips into China. None of them work for the company.', 'C'),
    (79, '88542e2f34e595a2', '8ba34e60691d7f0e', 'Anthropic Eyes Record $100 Billion IPO As Nvidia Considers $10 Billion Investment', 'TSM Just Posted Record Sales . Nvidia May Be Both the Winner and the One Paying for It', 'A'),
    (80, '80bceda73e8f69c4', '1f5652aef2030656', 'Fed decision nears, Nvidia delay keeps Wall Street waiting, Anthropic pauses encryption work', 'Elon Musk Issues Grave Warning About Financing After Nscale Pauses A Crucial West Virginia Data Center For Anthropic', 'A'),
    (81, '7db174f8ec206322', '94bc04dcb48b16ca', 'Trump aide Natalie Harp emailed Fed board members to demand interest-rate cuts', 'Trump aide emails Fed board members seeking rate cuts, CNBC reports', 'C'),
    (82, '32b5e6d80155702c', '072908d9f3b481e2', 'Bitcoin consortium backs post-quantum security proposal amid market interest', 'Strive’s Joe Burnett backs dual-signature plan for post-quantum Bitcoin', 'A'),
    (83, '5499781ca4566707', '4e46697e9a711874', 'CPI Rises In August , Fed Meeting Looms | News / Talk 1130 WISN', 'CPI Rises In August , Fed Meeting Looms | NewsRadio 1370 AM & 92 . 9 FM WSPD', 'D'),
    (84, '32df673663aa3164', 'cf37ec2d160bf397', 'Nearly $1 trillion invested in Bitcoin is now underwater after quantum fears sparked a historic crash', 'Bitcoin Holders Are $177 Billion Underwater, the Largest Paper Loss in History', 'I'),
    (85, '47c85e97f356eb8c', 'ee15f0aee5e32f94', 'Nvidia Shares Plunge as Secret China Deal Surfaces, Board Sued Over Jensen Huang’s Return', 'Nvidia Board Members Reportedly Consider Further Delay to Quarterly Filing as Internal Controls Review Continues', 'A'),
    (86, '59a57aa6fc3f698b', '9e3ae392cd11d253', "Nvidia files delayed 10-Q revealing 'multiple securities lawsuits' related to Megaspeed, Jensen Huang's salary falls to $1", "Nvidia Cuts Jensen Huang's Pay to $1, Warns of 'Material' Fines Over Taiwan Deliveries", 'C'),
    (87, '32df673663aa3164', 'b0554d0d69a03dec', 'Nearly $1 trillion invested in Bitcoin is now underwater after quantum fears sparked a historic crash', 'Musk says bitcoin holders needn’t panic over quantum threats, BlackRock and others back Bitcoin’s security push, and more', 'A'),
    (88, '0c0f4acb180f032c', '74d7d27895e67a8a', '‘Unfounded rumors’: Binance CEO dismisses imminent quantum risk as bitcoin rebounds', 'BTC price rebounds 19% from $40.8K low: Three things to know in Bitcoin this week', 'A'),
    (89, 'aa370ed31a66fae6', '526bfc51c7e4dbe1', 'Nvidia CFO Colette Kress gets eye-popping payout for 11-day stint filling in for CEO Jensen Huang', "Nvidia Lost $1 Trillion Without Jensen Huang. Dave Ramsey Says Having No Succession Plan Is 'Doing Damage'", 'A'),
    (90, 'f8b8a1da573f686a', 'f0110799c797ee6e', "'Disaster Should Not Be an Option': Trump Presses Fed Board for Lower Rates Even as Markets Price Another Hike", 'Dollar firms after Fed’s hawkish hike; weak yen spurs trader caution', 'A'),
    (91, '1617a397c43224a9', '33366f56e0c54072', 'Morgan Stanley Says SpaceX May Need $1T Lead For Tesla Merger Talks — Gary Black Sees ‘No Chance’ Musk Gives Up Shares', 'Apollo CEO Marc Rowan: SpaceX Asked for $40 Billion and Got $44 Billion', 'A'),
    (92, '16a38780c7a7ec14', '9b9e26d1fc80dbbb', 'Bitcoin and XRP Traders Down Over 30%. Can the Crypto Market Recover?', 'Bitcoin’s bear market becomes the longest in its history', 'A'),
    (93, '9edfbbd5e38bed13', 'ca2d28d9f44f3376', 'Robinhood Brings Crypto Perpetual Futures To US Users With Up To 10X Bitcoin And Ethereum Leverage Limit', 'Bitcoin and Ethereum’s quantum race will heat up in 2027. Here’s what insiders expect', 'A'),
    (94, '6b079b8e598e08a6', 'dc972e9fa10b0ee8', 'Bitcoin slips as Fed signals potential for more rate hikes', 'Bitcoin’s path back to $50,000 faces a $22 billion obstacle', 'A'),
    (95, 'b4d54e5a56b7a18e', '2387fa8cc4cf86a8', 'Ethereum Foundation declares ‘war mode’ to fast-track quantum security', "Ethereum Foundation Enters 'War Mode' Against Quantum Threat, Eyes Early 2027 Upgrade", 'C'),
    (96, 'd2b575e86be91e7b', '22765c6b99038b0f', 'Bitcoin open interest rose 5% in BTC terms while dollar value fell 41%, Maartunn says', '‘Fear is easing’: Bitwise CIO sees path to new crypto highs as bitcoin Christmas crash bets ease', 'A'),
    (97, 'e2f2a4dde85cc7b7', '3020e57a8486b7b8', 'Canaccord Genuity initiates buy ratings on Nvidia and CoreWeave', "Prediction: This Will Be Nvidia's Stock Price by the End of 2027", 'A'),
    (98, 'e57d77730b34623b', 'fddbb73f21ac2d06', 'Bitcoin price tags $50K as developers pledge January quantum ‘proposals’', 'F2Pool cofounder backs post-quantum bitcoin upgrade as developers target January proposals', 'I'),
    (99, 'b0554d0d69a03dec', 'f40a61e58d6d9dec', 'Musk says bitcoin holders needn’t panic over quantum threats, BlackRock and others back Bitcoin’s security push, and more', 'Bitcoin whales push unusually large BTC flows to exchanges', 'A'),
    (100, '4d4ef2e77f8ca981', '13b8406cd52cc044', 'NYT Files Copyright and DMCA Lawsuit Against Elon Musk’s SpaceX AI Unit', 'Tesla-SpaceX Merger Talks Collapse – Dan Ives Still Expects a Deal at Some Point', 'A'),
    (101, '272feed2168dbd10', '2bc7ee85401dbd03', 'U.S. futures fall, Nasdaq down 1% with Fed rate hike, Nvidia filing in focus', 'Nasdaq, Dow, S&P 500 Futures Slip As Fed Delivers Rate Hike, CPI Looms — RIVN, ADBE, NOW, AVGO Stocks In Focus', 'A'),
    (102, '65f842d8e6ee0665', '9a50a061a36aecf8', 'Nvidia CEO Jensen Huang gives up $189 million and takes a $1 salary', 'Nvidia stock sinks 5% as chips, neoclouds take a hit amid hawkish Fed, financing worries', 'A'),
    (103, 'fbbe656d97d3609e', '33d6a2c3f7ca34dd', 'Tesla, SpaceX call off merger talks after valuation deadlock', 'Tesla, SpaceX slam brakes on merger talks; Elon Musk’s AI plans dented', 'C'),
    (104, 'd43ae6a5cde8ffb1', 'e204140422dbb6d8', 'Bitcoin quantum-secure transactions reportedly hit 228', 'Google says 13 quantum computers could break a bitcoin key in 21 seconds — the trick is when those machines will exist', 'A'),
    (105, 'b53a5e8a1bf1387b', '2d54a0ab45731918', "Not SpaceX. Not Nvidia. This Is the Artificial Intelligence (AI) Stock I'd Buy After the Anthropic IPO", '“The Number One Headwind for Anthropic and OpenAI Is Open Source,” Says Jason Calacanis. Its Champion Runs Nvidia', 'A'),
    (106, '9e6ac83d1171a0c5', '9a50a061a36aecf8', 'Wall St futures slip as Nvidia warning, hawkish Fed sap sentiment', 'Nvidia stock sinks 5% as chips, neoclouds take a hit amid hawkish Fed, financing worries', 'C'),
    (107, '4fca69092ef6f84b', 'bcef7a4a48b8e59d', 'A $44.6 billion AI deal with Anthropic is on the line as Nvidia-backed Nscale pauses data-center construction', 'Nvidia’s Private Investments Jumped From $8 Billion to $62 Billion in a Year', 'A'),
    (108, '3cbf18fc16b79f1a', '02e8b597524612f0', 'Price Prediction: Nvidia Stock Will Hit $200 on This Date', "Update: Technology Helps Lift US Equity Indexes as Fed Kicks Off Policy Meeting, Nvidia's Quarterly Filing Deadline Approaches", 'A'),
    (109, 'd4d4ceb6c5b645a2', '07a290774de4de94', 'Google Quantum AI Says 13 Machines Not Yet Built Could Crack a BTC Key, and Bitcoin Rallies', 'Bloomberg Strategist Warns Bitcoin Faces Do-or-Die $60K Resistance as Fed Rate Hikes Threaten 2027 Rally', 'A'),
    (110, 'cd55f20cfea5f5ee', '0703bbee77a91d00', 'Nvidia’s Jensen Huang forfeited up to $189 million when he resigned, will take $1 salary', 'Nvidia Warns Customer Financing Struggles Could Hurt Growth: What Do Prediction Markets Say About the AI Bubble?', 'A'),
    (111, 'dd9a5d809f557c5e', '80bceda73e8f69c4', 'Anthropic bars Claude use for new methods to break encryption', 'Fed decision nears, Nvidia delay keeps Wall Street waiting, Anthropic pauses encryption work', 'C'),
    (112, '3d8336c12b0bce6e', '3cbf18fc16b79f1a', 'Nvidia taps Russell Reynolds to find first-ever compliance chief - Bloomberg', 'Price Prediction: Nvidia Stock Will Hit $200 on This Date', 'A'),
    (113, '7b32e8c5a8f5ee63', 'd4d4ceb6c5b645a2', "The Anthropic IPO Raised $81 Billion. That's More Money Than Spot Bitcoin ETFs Have Accumulated in Nearly 3 Years.", 'Google Quantum AI Says 13 Machines Not Yet Built Could Crack a BTC Key, and Bitcoin Rallies', 'A'),
    (114, '033753621f3829d8', '63899f947540d60a', "Nvidia prioritized growth over governance. Now it's paying the price", 'Nebius’ IR Head on Nvidia: “There’s No Guarantees, Backstop, Revenue Share.” Nvidia’s 10-Q Can Check That', 'A'),
    (115, '6bbaaabc6f235be1', 'f662617698d5edfc', 'Wall Street banks set to win capital relief as Fed finalizes overhaul', 'Fed’s capital overhaul: Smaller banks may get more relief than Wall Street giants', 'C'),
    (116, '5a330b3aa8321713', 'f0c0d715571b2b17', 'Fed Raises Interest Rates by 25 Basis Points as Bitcoin Again Trades Above $50K', "Fed Raises Rates Despite Trump's Demands, Sending Bitcoin and Gold Lower", 'C'),
    (117, 'b0554d0d69a03dec', '733655febd860f1c', 'Musk says bitcoin holders needn’t panic over quantum threats, BlackRock and others back Bitcoin’s security push, and more', 'Strategy expects Bitcoin quantum upgrade migration to run to mid-2027', 'A'),
    (118, 'b68ade2858e3e7cc', '61e89f058420bc6a', 'Satoshi’s Fortune & Bitcoin’s Post-Quantum Debate', 'Bitcoin Had 3 Major Upgrades Before: Can SHRINCS Tackle Quantum Risk in 2028?', 'A'),
    (119, 'dc2716d422a3ee09', 'e129b52502a6807f', 'Google researchers’ Bitcoin quantum attack scenario needs up to 37 machines', 'Google’s TPUv7 Beats Nvidia’s GB200 by “More Than 2.3x” on Performance per Dollar, per SemiAnalysis', 'A'),
    (120, '76c4c3d2ef6120c8', '91429ec6b5f2486f', 'Fed Dot Plot Flips From Pause to Two More Hikes in 2027', 'Affirm wins FDIC approval to establish its own bank as Fed raises interest rates', 'A'),
    (121, '19cb89adbe38dc18', '81ccdc20236db42b', 'Rivian releasing new hands-free, point-to-point driving system to better compete against Tesla', 'A 60-Year-Old Who Bought 1,000 Tesla Shares at $335 Just Watched It Fall 3% Despite Germany Signaling EU Approval for Musk’s Self-Driving Tech. Here’s What’s Left of His $30,000 Gain', 'A'),
    (122, '001955e5b17b336f', '6bfda9a0a0aae8e5', 'FOMC September 2026 Odds for a Rate Hike Surpass 50 % ', 'The Odds of a September Rate Hike Just Jumped . Should You Still Buy the S & P 500 ? ', 'C'),
    (123, 'eedad12100c55d5e', '4efe775f22fec5e9', '4 reasons why inflation may have peaked', '4 reasons inflation may have peaked', 'D'),
    (124, '85e92ea764362153', 'c9fe92c182948089', 'Ionic Digital sells remaining Bitcoin for $175M to fund data center push', 'Ionic Digital sells entire bitcoin treasury for $175 million to fund AI expansion', 'C'),
    (125, 'bb450800924d465b', '87234a8700c57ee4', 'Nvidia Lawyer Says Megaspeed Did Not Raise Red Flags During 2023 Due Diligence', 'Super Micro Sinks 7% as Nvidia Lawyer Testifies It Was Able to “Block Several Super Micro Opportunities”', 'I'),
    (126, 'db398991e985dc43', '9468c08ccb9481ff', 'Google Researchers Say Cracking a Bitcoin Key in 21 Seconds Would Take 13 Quantum Computers That Don’t Exist Yet', "Google Says 13 Quantum Computers Could Crack a Bitcoin Key in 21 Seconds—But There's a Big If", 'C'),
    (127, 'f06b21f1ab724a2c', 'bf1e24c61a381e43', 'US lawmakers to grill Nvidia CEO in classified intelligence briefing', 'Marvell Sinks 6% on Nvidia’s Neocloud Warning; CEO Says Demand Isn’t Slowing', 'A'),
    (128, 'b1bd5e303880d65a', '170534b0156c64dd', 'Wall Street rebounds as tech stocks gain, investors await pivotal Fed decision', 'President Trump Made a Big Demand of the Federal Reserve. Wall Street Expects the Exact Opposite.', 'A'),
    (129, 'bef82ea31b865174', '5975f6759df7c4c4', 'Bitcoin Whales Dump 220,000 BTC in Five Weeks as Price Falls Below $50,000', 'Bitcoin slips back below $50k as post-Fed rebound stalls; CPI data in focus', 'A'),
    (130, 'a256bdc82cdd15ff', '542573b84c14c42b', 'AI in Manufacturing Market Forecast to Grow from $5.96 Billion (2025) to $161.65 Billion by 2035, Profiling Siemens, Microsoft, AWS, Nvidia & Other Key Players', 'Healthcare Virtual Assistants Market Forecast to Grow from $659.7 Million (2025) to $5.2 Billion by 2032, Profiling Amazon, Microsoft, ADA Digital Health, Infermedica & 11 Other Key Players', 'A'),
    (131, 'a6a28038c8643ca4', '9dd71bc461cc1f4b', 'Anthropic Bans Using Claude to Break Cryptography With New Cyber Safeguards', 'Anthropic bars Claude use for new methods to break encryption', 'C'),
    (132, '606183d3a8264ad9', '5975f6759df7c4c4', 'Bitcoin nears $61M sell wall at $52K ahead of Fed decision, Glassnode says', 'Bitcoin slips back below $50k as post-Fed rebound stalls; CPI data in focus', 'A'),
    (133, '1f5652aef2030656', '130df92aaeda5ffc', 'Elon Musk Issues Grave Warning About Financing After Nscale Pauses A Crucial West Virginia Data Center For Anthropic', 'Nvidia-backed Nscale halts work on Anthropic data center over funding crunch', 'C'),
    (134, 'cf6a73c1d6f7d7b5', 'b5ab99855ba35cbc', 'Why Tesla was so hard to value in the SpaceX merger talks', 'The Tesla-SpaceX Merger Is Delayed, Not Dead. What It Means for Both Stocks.', 'C'),
    (135, '4f33551abcdb82d6', '5c82ebe4a23209a2', 'Fed raises rates by quarter percentage point, sees multiple hikes next year', 'U.S. stocks end flat after choppy trading as Fed projects two rate hikes next year', 'C'),
    (136, '033d3aeefa90a16f', '8669bb09d2928564', 'Tesla brings its Robotaxi service to Miami, starting Cybercab rides', 'Tesla’s Robotaxi Says Miami “Cybercab Rides Start” Dec. 10. Its First Cybercab City Outside Texas Should Worry Uber', 'C'),
    (137, 'c97edfc48b74b208', '5a7fd1843cc96112', 'Short-term U.S. Treasury yields turn higher as Fed signals more rate hikes in 2027', 'Morning Minute: The Fed Hikes, Provides Forward Guidance', 'I'),
    (138, '53ec77f56c20a86e', 'd2a2eaf8eecc0054', 'Nvidia cuts Jensen Huang’s pay to $1 in wake of ‘spy’ sex scandal', 'Nvidia boss Jensen Huang agrees to $1 salary, forfeits $189 million in stock', 'C'),
    (139, '71b7120f6044c8f7', '7d49ea4bf4042304', 'New York set to pass Amazon delivery worker bill', 'Amazon is losing the fight against Mamdani-backed delivery worker bill', 'C'),
    (140, '75e0d765e916089e', '6c88034c8dfcb5de', 'Nvidia plans major expansion of data centre capacity in Australia to meet AI demand', 'Not Nvidia . Not Broadcom . But This Semiconductor Stock Is Set to Grow Faster Than Any Other Major AI Chipmaker Through the End of the Decade . ', 'A'),
    (141, '522ddcaffd0c289c', '0cc4ba733acda661', 'Bitcoin’s $50K Slide Doesn’t Shake Armstrong’s $400K+ 2030 Prediction as Four-Year Cycle Looms', 'Strategy buys 500 Bitcoin despite $24B in unrealized losses', 'A'),
    (142, 'bd0ccb5e2d41c82f', 'e9db8e87a2fae0a8', 'Anthropic bars Claude from helping break widely used cryptography', 'Anthropic restricts Claude AI models from being used to break cryptography', 'C'),
    (143, '4e51f140bceaf414', '990610c006c26807', 'Nvidia AI Chips Are Selling for $2.7 Million on China Black Market', 'Nvidia Takes New Steps to Keep Chips Out of China', 'A'),
    (144, 'bfd228602f17d992', '8e19eb4cf5155916', 'Anthropic valuation reportedly soars $120B after Amodei named Time’s Person of the Year', 'Anthropic CEO Dario Amodei says Trump was right about superintelligence’s power', 'A'),
    (145, '1add41cf9e1acd89', '51226ad631087ed4', 'Strategy Soars 9% as Bitcoin Races Toward $50,000: Saylor Calls Selloff a “Quantum Panic”', "Crypto Analyst That Called Bitcoin's Drop to $40,000 a Year Early Gives His Roadmap to $160,000", 'A'),
    (146, 'e7dcb658714e547e', '4f9da5e92b613677', 'Bitcoin tops $50,000, why are traders still hedging Christmas?', 'Bitcoin Quantum Risk Drops After 600,000 BTC Move to Safer Wallets', 'A'),
    (147, '26a4fe4be1a7631d', '02b632b8bf22d8d7', 'Stock Market Today: Dow Drops 1,100 Points On Inflation Data; Caterpillar Sinks (Live Coverage)', 'Stock Market Today: Dow Drops 1,400 Points On Inflation Data; Caterpillar Sinks (Live Coverage)', 'D'),
    (148, '81fb10b1d2983ac2', '9203c44f2e4b90bc', 'Modal Sees A 2x Performance Jump After Moving To NVIDIA Vera CPU From Intel & AMD , Says  Vera Gets Better Under Heavy Load  ', '  People are now recognizing Nvidia compute has a great deal of residual value , CEO Jensen Huang tells Deirdre Bosa', 'A'),
    (149, '95934bf9c2534136', '6c91b86a7022b33a', 'Jensen Huang’s Senate performance was revealing — but not because of his answers', "Jensen Huang Has Nearly 90% of Nvidia's $48 Billion Stock Portfolio Invested in Just 3 Artificial Intelligence (AI) Stocks", 'A'),
    (150, '06ddff8c84395a9b', '1bbfa9a9ecda8bad', 'Musk’s favorite coin must crash for Bitcoin’s bottom, analyst warns', 'Is the Bitcoin Price Bottom In? 4 Risks to Watch Before March', 'A'),
    (151, '3feca2e7dd2602f2', '876d990d6be71377', 'CPI Rises In August , Fed Meeting Looms | News Radio 570 WWNC', 'CPI Rises In August , Fed Meeting Looms | NewsRadio 560 WHYN', 'D'),
    (152, '00cc1c273b4a6fa7', '4c30536e34be8d73', 'Binance moves $15 billion in bitcoin, early miner shifts $714 million as quantum fears grow', 'Binance migrates $15B in Bitcoin amid quantum security concerns', 'C'),
    (153, '0c0f4acb180f032c', 'b0554d0d69a03dec', '‘Unfounded rumors’: Binance CEO dismisses imminent quantum risk as bitcoin rebounds', 'Musk says bitcoin holders needn’t panic over quantum threats, BlackRock and others back Bitcoin’s security push, and more', 'A'),
    (154, 'cc367193e99de254', '1add41cf9e1acd89', 'Bitcoin fights its way back to $50,000 as quantum fears begin to fade', 'Strategy Soars 9% as Bitcoin Races Toward $50,000: Saylor Calls Selloff a “Quantum Panic”', 'C'),
    (155, '1c44490371db164d', '24d1d37aad6658bc', 'Nvidia lists losing Jensen Huang, investigations as new risk factors in delayed 10-Q filing', 'Nvidia’s delayed filing shows no restatements, but probes and lawsuits linger', 'C'),
    (156, '2edea6e374568032', 'd8ead4ac6f0ad3a5', 'Jensen Huang to be paid $1 a year, Nvidia says in delayed filing', 'Huang tells lawmakers Nvidia to tighten controls on China’s access to AI chips', 'A'),
    (157, '0a8175dcbadbb5e8', '8d84d98e54a76912', 'Nvidia investor sues board for damage caused by rehiring Huang', 'Nvidia Rushes to File Delayed 10-Q as Investors Sue the Board', 'I'),
    (158, 'f6d94997da7a45e7', '42122be327d1a0de', 'Nvidia proposes renting AI chips to foreign cloud providers to curb smuggling', 'Jensen Huang apologizes to Congress for affair, says Nvidia will overhaul chip sales', 'C'),
    (159, '206cab57b13543e3', '8ada86a68aea2676', 'Codenotary Brings AI Agent Security to NVIDIA NemoClaw and Joins NVIDIA Inception', "Nvidia files delayed 10-Q revealing 'multiple securities lawsuits' to Megaspeed, Jensen Huang's salary falls to $1", 'A'),
    (160, 'f69e8591a2e3d5ed', '1daaa956e76995c5', 'Crypto News : Remittix Sets 41 New Fiat Currencies for PayFi Expansion as XRP Price Prediction Eyes $20 and JPMorgan Ethereum Move Revives a $12 , 000 ETH Target', 'Ethereum Price Prediction : What Could ETH Be Worth by 2028 ? ', 'A'),
    (161, 'd896e61c20408b06', '046e2af8236da95b', '2 Reasons Why Bitcoin (BTC) Can Crash Again in the Short Term', 'Jordi Visser: Bitcoin Isn’t Going to Zero, but Quantum Fear Will Hit Banks', 'A'),
    (162, '84510e66f59d59dd', 'f2636bb9df1746ae', 'Nvidia, Micron, Broadcom, Coinbase, AeroVironment, and More Stocks That Explain Today’s Market', 'Trends & Strategies Shaping the $5.68 Billion AI Image Recognition Market 2026-2031 Featuring Google, Clarifai, IBM, Intel, Micron Technology, Microsoft, NVIDIA & Other Key Players', 'A'),
    (163, '8318430bfece7e4a', '1a0d283486a9a7cb', "BlackRock and Fidelity line up behind Bitcoin's quantum fix", 'Bitcoin ETFs Return to the Green as Fidelity Leads With $340M Inflows', 'A'),
    (164, '3f624fb5e98ee40f', '4f9da5e92b613677', 'BTC, COIN, MSTR, ASST, HOOD Jump: Google Research Says Bitcoin Quantum Threat Requires 13 Machines Yet To Be Developed', 'Bitcoin Quantum Risk Drops After 600,000 BTC Move to Safer Wallets', 'A'),
    (165, '653fb7e12be4f505', '93546ba9ec1b2ac4', 'Lutnick says Raimondo’s chip rules let Nvidia chips reach China', 'Megaspeed authorized accused Nvidia chip smuggler to sell its services, Reuters reports', 'A'),
    (166, '8ada86a68aea2676', '6b3b4bbf1dce8ff6', "Nvidia files delayed 10-Q revealing 'multiple securities lawsuits' to Megaspeed, Jensen Huang's salary falls to $1", 'Nvidia CEO Jensen Huang acknowledges security lapses in House Intelligence testimony', 'A'),
    (167, 'b6058b30d8ce0b49', '4dca06620eb32565', "Tornado Cash Users Told to 'Calmly' Withdraw Funds as Ethereum Foundation Flags BN254 Flaw", 'Cryptography behind Tornado Cash can ‘no longer be trusted,’ EF says', 'C'),
    (168, '437037c6f24c40d2', '62c0d75e432dad25', 'European shares end higher on defence boost ahead of Fed rate decision', 'AI Productivity Gains Won’t Prevent More Rate Hikes, Fed Chair Says', 'A'),
    (169, 'a253793bf570e836', '81260590c66ed394', 'European shares fall after hawkish Fed as inflation test looms', 'US monthly consumer prices fall in November; inflation still too high', 'A'),
    (170, 'a25cdc4b58925d17', '7f54c8223de2b7c2', 'Google Search Live adds on-screen visual answers to voice chats with Gemini 4 Live', 'Google launches new Gemini audio models for real time and long form transcription', 'A'),
    (171, 'cf4e7528ce0d7faa', 'f8f2327300cce9aa', 'Tornado Cash Leads $27 Million in Net Outflows After Ethereum Warning', 'Tornado Cash bleeds $44M after Ethereum’s cryptography warning', 'C'),
    (172, '76c4c3d2ef6120c8', '8d5e87abe1e34be3', 'Fed Dot Plot Flips From Pause to Two More Hikes in 2027', 'Markets Brace for November CPI Data Today as Investors Assess Fed Rate Hike', 'A'),
    (173, '20ce18fd1dcfb02a', '70437b3602767b4f', 'Nvidia Stocks Rise 1.25% as Delayed 10-Q Deadline Arrives With Controls Under Review', "Nvidia Cuts Jensen Huang's Pay to $1, Warns of Possible 'Material' Fines Over Taiwan Deliveries", 'A'),
    (174, 'ac68da2e78221c3c', '91429ec6b5f2486f', "Here are the five key takeaways from the Fed rate decision and Warsh's press conference", 'Affirm wins FDIC approval to establish its own bank as Fed raises interest rates', 'A'),
    (175, 'ff41800821feef15', 'bf00fc4ac30ba08c', '‘Another Debunked Nvidia Hoax’: Uber Co-Founder Travis Kalanick Pushes Back on Mellanox China Deal Claims, Says US Chip Export Controls Came in 2022', "Mapping Nvidia's China problem: A visualization from the indictments", 'A'),
    (176, 'be5fc715f28cace8', '491142ebb205b428', 'With U.S. rate increase priced in, crypto markets brace for Fed’s 2027 outlook', 'Instant View: Fed unanimously raises rates by a quarter-point', 'A'),
    (177, '06e7682ef40afbad', '74a360d9e6bf8937', "Prediction: This Will Be Alphabet's Stock Price at the End of 2027", "Alphabet May End in the Red This Year. Here's Why 2027 May Be Different.", 'A'),
    (178, '8d82c14009881ca5', 'cead3ac81a7d6688', 'BlackRock, Coinbase, Strategy Back Developer Push for Post-Quantum Bitcoin Signatures', 'BlackRock, Fidelity back plan to shield Bitcoin from quantum attacks', 'C'),
    (179, '9f34ec64fe2f9e45', 'fdff1050ed5b5e6a', 'Investors are anxious ahead of the Federal Reserve’s interest-rate decision. These charts show why.', 'Fed policymakers see two more rate hikes in 2027, forecasts show', 'A'),
    (180, '8111379d0ea4c51b', '733655febd860f1c', 'Jordi Visser: Bitcoin & Crypto Are the Quantum High Ground', 'Strategy expects Bitcoin quantum upgrade migration to run to mid-2027', 'A'),
    (181, 'f7184b6c06e58803', '03c2b0e044fad05f', 'Tesla China Retail Sales Rebound 519% In November; Shares Continue To Tumble', 'Musk: Tesla’s “Demand Exceeds Production.” Its China Retail Sales Rebounded 519% in November', 'C'),
    (182, '7db956d2cd78d761', '1d3982c2567115fb', 'Ethereum launches three post-quantum devnets with 65,536 validators', 'ETH Post-Quantum Testnet Scales to 65,536 Validators on 182 Nodes in 11 Days', 'C'),
    (183, 'c4fd28d8db838249', '6175c194f23fea74', 'Nvidia , Anthropic and other AI stocks drag US market back down', 'Drops for Nvidia , Anthropic and other AI stocks drag the US market back down - Las Vegas Sun News', 'D'),
    (184, 'd92d173d5840df5f', '5b2fdf40adf92983', '15-Year-Old BTC Wallet Moves $28M of Bitcoin to Guard Against Quantum Attacks', 'Bitcoin Active Addresses Rocket to 17-month High', 'A'),
    (185, '2be04a9c10caa769', '8062af3f9c3f7235', 'Antoine Poinsot and nine developers propose quantum-resistant Bitcoin output type', 'Bitcoin Developers Have a Plan B if AI or Quantum Computers Break Its Future Security', 'C'),
    (186, '8d82495344116c25', '9489bad685c8ed52', 'U.S. stocks seesaw as investors await Nvidia filing, Fed rate decision', 'Nvidia flags probes, lawsuits, possible export penalties in delayed filing', 'A'),
    (187, '9a62065366a39483', '4e51f140bceaf414', 'Stock Market Today: Dow Falls Ahead Of Inflation Data; Broadcom, Nvidia Are Key Movers (Live Coverage)', 'Nvidia AI Chips Are Selling for $2.7 Million on China Black Market', 'A'),
    (188, 'be31281bad7af17c', '10c229ff618d8d9c', 'Modexus Solutions and Samsung Announce Definitive Agreement for Samsung to Acquire Modexus for $267.35 Per Share in Cash', 'Samsung Electronics to buy Modexus Solutions for $14.5 billion in its biggest acquisition', 'C'),
    (189, 'c342bfecee2fd9b7', '98ffd964472f8fde', "The Fed comes out more hawkish — plus, we're making 2 price target hikes", 'CPI Data Due After Hawkish Fed Outlook (Live Coverage)', 'A'),
    (190, '8a33482cc1f8f40c', 'ff41800821feef15', 'Nvidia says it is not seeking Chinese export licenses for H200 successor', '‘Another Debunked Nvidia Hoax’: Uber Co-Founder Travis Kalanick Pushes Back on Mellanox China Deal Claims, Says US Chip Export Controls Came in 2022', 'A'),
    (191, 'd93652ac048d8e13', '01c2a7f0b3d07a25', 'Dan Ives: Nvidia Is “Two to Three Years Ahead of Any Other Chip.” The Stock Says Otherwise', 'Dan Ives Cuts Jensen Huang’s Odds Of Staying Nvidia CEO To 70% — Sees A Decision Within 4 Weeks', 'A'),
    (192, '818b5e5df5ffd694', '03c2b0e044fad05f', 'Wall Street drops as AI growth worries mount; Tesla tumbles', 'Musk: Tesla’s “Demand Exceeds Production.” Its China Retail Sales Rebounded 519% in November', 'A'),
    (193, '41475a20d17abc91', '52dabda58ff57cce', 'CRWV, IREN, NBIS Dip As Nvidia Warns Neocloud Funding Risks, Says ‘Adverse Market Conditions’ Could Further Constrain Financing', 'Vertiv Sinks 8%, Nebius Down as Nvidia Warns of Delays at AI Data Center Builders', 'C'),
    (194, '0823ccc97d90d925', '256b1410ff150371', 'Bitcoin and Gold Jump on US Inflation Data, But Gave It All Back in Minutes', 'Bitcoin Falls Below $48,000 as Sticky US Inflation Rattles Global Markets', 'C'),
    (195, '155bbce0692e19a0', '9b04ae85fd992c27', 'Tesla Stock Plunged After the SpaceX Merger Talks Ended. History Says What Usually Follows a Drop This Steep.', 'Musk Says People Don’t Understand “Just How Sentient Teslas Are Becoming.” Without SpaceX, FSD Has to Carry the Stock', 'A'),
    (196, '3cf03da1859a12c8', '36139a60b5ed0095', 'NVIDIA expands Australia AI infrastructure with local partners', 'Nvidia Jensen Huang Claims AGI Has Arrived . Here How to Invest . ', 'A'),
    (197, 'e9fed8d336ff7697', 'ac57d1decbc39709', 'Return of the ’black box’? Fed’s next dot plot could be its last', 'Trump Says the Fed Is Doing “Everything Possible to Kill” the Economy', 'A'),
    (198, 'bb450800924d465b', '01941e00a2046c85', 'Nvidia Lawyer Says Megaspeed Did Not Raise Red Flags During 2023 Due Diligence', "How Jensen Huang's testimony contradicted Nvidia's lawyer Tim Teter's", 'A'),
    (199, 'ec0a8b76e0044bdd', 'a7fa7a6bea9d5f93', 'Solana Recruits Coinbase, Mastercard and Stripe for a 60-Member Quantum Defense Squad', 'Solana targets quantum-proof security by 2027 with Mastercard, Stripe, Coinbase on board', 'C'),
    (200, '3e3ef67e250d43bf', '9f575ca4bf0be3a4', 'These inflation numbers will be key to the Fed’s interest-rate hikes in 2027. Here’s what to know.', 'Fed Meeting Live Updates Today: FOMC Interest Rate Decision, Kevin Warsh Speech and Crypto Market Reaction', 'A'),
    (201, '085a9a8a465f3da0', '15b7995a897fbc17', "Can Elon Musk Still Earn His $1 Trillion Tesla Payday? Here's What Prediction Markets Say", 'Musk Says Tesla Is Worth “1,000 Times” Its IPO Value. With the SpaceX Deal Dead, Here’s What It Must Earn', 'A'),
    (202, 'b4e59b87bc6e1553', 'c631dcbc1b9ff912', 'Bitcoin Price Falls Below $48,000 Overnight, Losing Its Rebound Above $50,000', 'Fed rate hike could prolong crypto downturn, impact Bitcoin, Ethereum, Solana', 'A'),
    (203, '0042025d007e3db6', '2abd3c2c291bc92d', 'Invesco warns Bitcoin could fall further after 66% crash', 'Strategy Falls 4% as Bitcoin Slides Before Expected Fed Hike: Saylor Says “Buy What Fear Is Putting on Sale”', 'A'),
    (204, '2be04a9c10caa769', '93a848cac0c6c8dd', 'Antoine Poinsot and nine developers propose quantum-resistant Bitcoin output type', 'Is the Market Overestimating Bitcoin’s Quantum Risk? Claude AI Answers Anthony Pompliano', 'A'),
    (205, '6d9c4c818871d414', '54b46a8667e59407', 'Trump’s Nvidia-Linked Holdings Reportedly Lost Up To $104M Before Jensen Huang’s Return', "Nvidia's Huang still 'indispensable' despite controversy, experts say", 'A'),
)

# (titlu_a, titlu_b, clasa) — sintetice, testul critic al negației
SINTETIC = (
    ('SEC approves spot Solana ETF', 'SEC does not approve spot Solana ETF', 'K'),
    ('SEC approves spot Solana ETF', 'SEC rejects spot Solana ETF', 'K'),
    ('SEC approves spot Solana ETF', 'SEC delays decision on spot Solana ETF', 'K'),
    ('SEC approves spot Solana ETF', "SEC won't approve spot Solana ETF this year", 'K'),
    ('SEC approves spot Solana ETF', 'Regulator SEC approves spot Solana ETF, Bloomberg reports', 'C'),
    ('SEC rejects spot Solana ETF', 'SEC denies spot Solana ETF application', 'C'),
    ('Affirm wins FDIC approval to establish its own bank', 'Affirm fails to win FDIC approval to establish its own bank', 'K'),
    ("Germany signals EU approval for Musk's self-driving Teslas", "Germany signals EU will not approve Musk's self-driving Teslas", 'K'),
    ("Northern Star rejects Gold Fields' sweetened $25.9 bln takeover bid", "Northern Star accepts Gold Fields' sweetened $25.9 bln takeover bid", 'K'),
    ("Northern Star rejects Gold Fields' sweetened $25.9 bln takeover bid", "Australia's Northern Star rebuffs Gold Fields' sweetened $25.9 billion takeover bid", 'C'),
    ('Binance to list Kaspa perpetual futures, sources say', 'Binance denies report it will list Kaspa perpetual futures', 'K'),
    ('Kraken lists Hyperliquid perpetual futures', 'Kraken delists Hyperliquid perpetual futures', 'K'),
    ('Strategy buys 500 Bitcoin worth $23 million', 'Strategy sells 500 Bitcoin worth $23 million', 'K'),
    ('Strategy buys 5,000 Bitcoin worth $230 million', 'Correction: Strategy bought 500 Bitcoin worth $23 million, not 5,000', 'K'),
    ('Fed raises interest rates by 25 basis points', 'Fed holds interest rates steady at December meeting', 'K'),
    ('Fed raises interest rates by 25 basis points', 'Fed cuts interest rates by 25 basis points', 'K'),
    ('Bitget suspends DOT Polkadot Asset Hub withdrawals', 'Bitget resumes DOT Polkadot Asset Hub withdrawals', 'K'),
    ('Ethereum Foundation says BN254 cryptography is safe for validators', 'Ethereum Foundation says BN254 cryptography is no longer safe for validators', 'K'),
    ('Nvidia lawyer says Megaspeed did not raise red flags during due diligence', 'Nvidia lawyer says Megaspeed raised no red flags during due diligence', 'C'),
    ('Tesla and SpaceX end merger talks over valuation', 'Tesla, SpaceX merger talks collapse over valuation deadlock', 'C'),
    ('Tesla, SpaceX call off merger talks after valuation deadlock', 'Tesla, SpaceX resume merger talks after valuation deadlock', 'K'),
    ('Nvidia files delayed 10-Q quarterly report', 'Nvidia board mulls further delay to 10-Q quarterly report', 'K'),
    ('Jensen Huang resigns as Nvidia CEO over conduct violations', 'Nvidia denies report Jensen Huang resigned as CEO over conduct violations', 'K'),
    ('Jensen Huang resigns as Nvidia CEO, reportedly over conduct violations', 'Nvidia CEO Jensen Huang resigns effective Nov 11: SEC filing', 'C'),
)


def uneste_actual(a: str, b: str) -> bool:
    """Gruparea actuală (stiri_poveste), pe pereche: ≥ 3 cuvinte de conținut comune și Jaccard ≥ 0,30."""
    from .stiri_poveste import MIN_CUVINTE_COMUNE, PRAG_JACCARD, cuvinte_continut
    A, B = cuvinte_continut(a), cuvinte_continut(b)
    if len(A) < MIN_CUVINTE_COMUNE or len(B) < MIN_CUVINTE_COMUNE:
        return False
    i = len(A & B)
    return i >= MIN_CUVINTE_COMUNE and i / len(A | B) >= PRAG_JACCARD


def uneste_stare(a: str, b: str) -> bool:
    """Gruparea actuală + verificarea contradicției (stiri_stare.contrazic), ca `povesti(..., polaritate=True)`."""
    from .stiri_stare import contrazic
    return uneste_actual(a, b) and not contrazic(a, b)


def _scor(perechi, uneste) -> dict:
    tp = fp = fn = tn = k_n = k_unite = 0
    for a, b, c in perechi:
        if c == "I":
            continue
        u = bool(uneste(a, b))
        if c in ("D", "C"):
            tp += u
            fn += not u
        else:
            fp += u
            tn += not u
        if c == "K":
            k_n += 1
            k_unite += u
    return {"perechi": tp + fp + fn + tn, "unite_corect": tp, "unite_gresit": fp, "nevazute": fn, "separate_corect": tn,
            "precizie": round(tp / (tp + fp), 3) if tp + fp else None,
            "acoperire": round(tp / (tp + fn), 3) if tp + fn else None,
            "contradictii": k_n, "contradictii_unite": k_unite}


def examen(metode: dict = None) -> dict:
    """Precizia, acoperirea și erorile de unire ale fiecărei metode (nume → funcție(titlu_a, titlu_b) → bool), separat
    pe perechile reale și pe cele sintetice. Implicit: gruparea actuală și gruparea cu verificarea contradicției."""
    metode = metode or {"actual": uneste_actual, "stare": uneste_stare}
    real = [(r[3], r[4], r[5]) for r in REAL]
    out = {"lot": {"real": len(REAL), "sintetic": len(SINTETIC),
                   "clase_real": {c: sum(1 for r in REAL if r[5] == c) for c in "DCKAI"}},
           "statut": "provizoriu (un singur etichetator)", "metode": {}}
    for nume, f in metode.items():
        out["metode"][nume] = {"real": _scor(real, f), "sintetic": _scor(SINTETIC, f)}
    return out


# ------------------------------------------------------------------------------------------------------------------
# A doua și a treia etichetare (culoarul Știri, rularea 35, 11.12.2026 ~17:20 ora României).
# Aceleași 205 perechi reale, date la doi etichetatori noi, independenți: agenți separați (contexte Claude fără acces
# la prima etichetare, la straturi, la similarități sau la decizia vreunei metode), fiecare cu perechile în altă
# ordine amestecată și cu A / B inversate la întâmplare; au văzut NUMAI cele două titluri (nu sursele și orele, pe care
# le-a văzut primul etichetator) și un ghid scris (D / C / K / A / I, ca mai sus). Clasa perechii nr = caracterul nr.
# Limită spusă deschis: toți trei sunt modele Claude, nu oameni; 2 și 3 au același ghid, deci acordul lor e mai mare.
ETICHETE_2 = ("AAAAACAAAAAAAAAAAAAAAAAAACAACAAACAAACCACAACACAAACA"
              "CACDAAAACCADCCACADACCAAAACAIAACIDAACAAAAAAAACAAAAA"
              "CACAAAAAAAIAAACCAAAAACDCACAAAACAAAACACCAACAAAACAAA"
              "DCAACAIIAAAAAAAACAAACAAAAAACAACCDACAACAAAACAAAAACA"
              "AAAAA")
ETICHETE_3 = ("AAAAACAAAAAAAAAAAAAAAAAAACAACAAACAAACCACAACACAAACA"
              "CAIDAAAAACADCCACADACCAAAACACAACADIACAAAAAAAACAAAAA"
              "CACAAAAAAAAAAACCAAAAACDCACAAAACAAAACACCAACAAAADAAA"
              "DCAACAAAAAAAAAAACAAACAAAAAACAACCDACAACAAAACAAAAACA"
              "AAAAA")
ETICHETATORI = ("1", "2", "3", "majoritate")


def etichete(cine: str = "1") -> dict:
    """nr → clasa pentru etichetatorul „1” (coloana din REAL), „2”, „3” sau „majoritate”."""
    cine = str(cine)
    if cine == "1":
        return {r[0]: r[5] for r in REAL}
    if cine in ("2", "3"):
        s = ETICHETE_2 if cine == "2" else ETICHETE_3
        return {r[0]: s[r[0] - 1] for r in REAL}
    if cine == "majoritate":
        return majoritate()
    raise ValueError(cine)


def _vot(clase) -> str:
    """Majoritatea pe decizia binară (unire = D/C; separare = A/K): ≥ 2 voturi; D / K numai dacă ≥ 2 le dau; altfel I."""
    u = sum(c in ("D", "C") for c in clase)
    s = sum(c in ("A", "K") for c in clase)
    if u >= 2:
        return "D" if sum(c == "D" for c in clase) >= 2 else "C"
    if s >= 2:
        return "K" if sum(c == "K" for c in clase) >= 2 else "A"
    return "I"


def majoritate() -> dict:
    e = [etichete(k) for k in ("1", "2", "3")]
    return {nr: _vot([x[nr] for x in e]) for nr in e[0]}


def _kappa(x: list, y: list) -> dict:
    from collections import Counter
    n = len(x)
    if not n:
        return {"n": 0, "acord": None, "kappa": None}
    po = sum(a == b for a, b in zip(x, y)) / n
    cx, cy = Counter(x), Counter(y)
    pe = sum(cx[c] * cy[c] for c in set(cx) | set(cy)) / (n * n)
    return {"n": n, "acord": round(po, 3), "kappa": round((po - pe) / (1 - pe), 3) if pe < 1 else None}


def acord() -> dict:
    """Acordul între etichetatori: Cohen κ pe perechi (5 clase și binar unire / separare fără I), Fleiss κ binar."""
    e = {k: etichete(k) for k in ("1", "2", "3")}
    nrs = sorted(e["1"])
    b = {k: {n: ("U" if c in "DC" else "S" if c in "AK" else "I") for n, c in v.items()} for k, v in e.items()}
    perechi = {}
    for a, c in (("1", "2"), ("1", "3"), ("2", "3")):
        ok = [n for n in nrs if "I" not in (b[a][n], b[c][n])]
        perechi[f"{a}-{c}"] = {"cinci_clase": _kappa([e[a][n] for n in nrs], [e[c][n] for n in nrs]),
                               "binar": _kappa([b[a][n] for n in ok], [b[c][n] for n in ok])}
    ok = [n for n in nrs if all(b[k][n] != "I" for k in b)]
    N, m = len(ok), 3
    pj_u = sum(sum(b[k][n] == "U" for k in b) for n in ok) / (N * m) if N else 0
    P = [(sum(b[k][n] == "U" for k in b) ** 2 + sum(b[k][n] == "S" for k in b) ** 2 - m) / (m * (m - 1)) for n in ok]
    pe = pj_u ** 2 + (1 - pj_u) ** 2
    fleiss = round((sum(P) / N - pe) / (1 - pe), 3) if N and pe < 1 else None
    maj = majoritate()
    from collections import Counter
    return {"etichetatori": 3, "perechi": len(nrs), "cohen": perechi, "fleiss_binar": fleiss, "perechi_fleiss": N,
            "unanime_binar": sum(1 for n in ok if len({b[k][n] for k in b}) == 1),
            "clase": {k: dict(Counter(v.values())) for k, v in {**e, "majoritate": maj}.items()},
            "nota": "etichetatorii 2 și 3: agenți Claude separați, numai titlurile, același ghid; 1: Claude, titluri + "
                    "surse + ore (rularea 32). Nu sunt oameni."}


def examen_etichetator(metode: dict = None, cine: str = "majoritate") -> dict:
    """Ca `examen`, cu clasele etichetatorului ales (sinteticele au clasele lor construite)."""
    et = etichete(cine)
    metode = metode or {"actual": uneste_actual, "stare": uneste_stare}
    real = [(r[3], r[4], et[r[0]]) for r in REAL]
    out = {"etichetator": str(cine), "metode": {}}
    for nume, f in metode.items():
        out["metode"][nume] = {"real": _scor(real, f), "sintetic": _scor(SINTETIC, f)}
    return out
